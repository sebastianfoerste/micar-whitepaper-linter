"""Portfolio mode for trading-platform operators across multiple white papers (Art. 143(2)(b) MiCAR).

Standard library and stdlib-only package helpers only, so importing this module never pulls in lxml,
pypdf or python-docx. No raw draft prose is included in the generated JSON output.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from micar_linter.artifact_manifest import file_sha256
from micar_linter.citations import to_english
from micar_linter.contact import extract_contact_values
from micar_linter.lei import find_leis
from micar_linter.linter import Report, lint_whitepaper
from micar_linter.placeholders import declined, is_not_applicable, is_placeholder, not_known
from micar_linter.predefined_texts import PREDEFINED_TEXTS
from micar_linter.template_checks import extract_dti_codes
from micar_linter.template_fields import FIELD_NAMES
from micar_linter.whitepaper import Whitepaper, WhitepaperType, load_whitepaper

PORTFOLIO_SCHEMA = "micar-whitepaper-linter.portfolio-report.v1"
SUPPORTED_SUFFIXES = {".json", ".pdf", ".docx", ".xhtml", ".html", ".md"}

# Item 27 of Delegated Regulation (EU) 2025/421: primary Digital Token Identifier field per template table.
_PRIMARY_DTI_FIELDS: dict[WhitepaperType, str] = {
    WhitepaperType.OTHER: "F.13",
    WhitepaperType.ART: "B.15",
    WhitepaperType.EMT: "B.12",
}
_OPERATOR_LEI_FIELD = "C.6"
# Operator identity fields in Table 2 Part C (excluding preparation reason C.9 and Art. 6(1) C.13/C.14).
_OPERATOR_IDENTITY_FIELDS = ("C.1", "C.2", "C.3", "C.4", "C.5", "C.6", "C.7", "C.8", "C.10", "C.11", "C.12")
_LABELED_DTI = re.compile(
    r"\b(?:digital\s+token\s+identifier|dti)\b[^A-Za-z0-9\n]{0,12}((?=[A-Za-z0-9]*\d)[A-Za-z0-9]{9})\b",
    re.IGNORECASE,
)


# The fields of Part C that differ from token to token, by the start of their line ("label: answer") in a
# section read from the field numbers a PDF prints (pdf_fields.py), which keeps no single answers.
_TOKEN_LINES = tuple(
    f"{FIELD_NAMES[WhitepaperType.OTHER][number]}:".casefold() for number in ("C.9", "C.13", "C.14")
)


def _norm_hash(text: str) -> str:
    normalized = " ".join(text.split()).lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def _digest(payload: dict[str, Any]) -> str:
    body = {key: value for key, value in payload.items() if key != "digest"}
    serialized = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def _answered(value: Any) -> str:
    text = " ".join(str(value or "").split()).strip()
    if not text or is_placeholder(text) or is_not_applicable(text):
        return ""
    return text


def _extract_operator_profile(whitepaper: Whitepaper) -> dict[str, Any]:
    op_section = whitepaper.section("trading_platform_operator")
    numbered = whitepaper.metadata.get("numbered_fields")
    has_numbered_part_c = isinstance(numbered, dict) and any(
        _answered(numbered.get(f)) for f in _OPERATOR_IDENTITY_FIELDS
    )
    has_disclosure = bool(_answered(op_section) or has_numbered_part_c)

    if isinstance(numbered, dict):
        lei_source = _answered(numbered.get(_OPERATOR_LEI_FIELD))
        leis = find_leis(lei_source, party=True) if lei_source else find_leis(op_section, party=True)
        identity_parts = [
            f"{f}={value}"
            for f in _OPERATOR_IDENTITY_FIELDS
            if (value := _answered(numbered.get(f)))
        ]
        if identity_parts:
            section_fp = _norm_hash("\n".join(identity_parts))
        else:
            section_fp = _norm_hash(op_section) if _answered(op_section) else None
        contact_text = op_section
    else:
        leis = find_leis(op_section, party=True) if _answered(op_section) else ()
        identity = op_section
        if whitepaper.metadata.get("printed_field_numbers") is True:
            lines = op_section.splitlines()
            # A line without an answer bears no field name (sections_from_numbered_fields), so the fields of
            # the single token cannot be told apart there.
            identity = "\n".join(
                line
                for line in lines
                if not (line.casefold().startswith(_TOKEN_LINES) or declined(line) or not_known(line))
            )
        section_fp = _norm_hash(identity) if _answered(identity) else None
        contact_text = op_section

    contact = extract_contact_values(contact_text) if _answered(contact_text) else {
        "emails": (),
        "phones": (),
        "response_days": (),
    }
    return {
        "has_disclosure": has_disclosure,
        "leis": tuple(dict.fromkeys(leis)),
        "section_fingerprint": section_fp,
        "contact_hashes": {
            dim: _norm_hash("|".join(vals)) if vals else None
            for dim, vals in contact.items()
        },
    }


def _extract_primary_dtis(whitepaper: Whitepaper) -> tuple[str, ...]:
    numbered = whitepaper.metadata.get("numbered_fields")
    if isinstance(numbered, dict):
        field_num = _PRIMARY_DTI_FIELDS[whitepaper.type]
        answer = _answered(numbered.get(field_num))
        if not answer:
            return ()
        return tuple(dict.fromkeys(extract_dti_codes(answer)))
    found: list[str] = []
    for section_key in ("crypto_asset", "art", "emt", "offer_or_admission", "summary"):
        text = whitepaper.section(section_key)
        if not text:
            continue
        for match in _LABELED_DTI.finditer(text):
            code = match.group(1).upper()
            if code not in found:
                found.append(code)
    return tuple(found)


def _extract_predefined_hashes(whitepaper: Whitepaper) -> dict[str, str]:
    numbered = whitepaper.metadata.get("numbered_fields")
    if not isinstance(numbered, dict):
        return {}
    hashes: dict[str, str] = {}
    for field_num, (_en, _de, free_text) in PREDEFINED_TEXTS[whitepaper.type].items():
        if free_text:
            continue
        answer = _answered(numbered.get(field_num))
        if answer:
            hashes[field_num] = _norm_hash(answer)
    return hashes


def scan_directory(root: Path) -> tuple[list[tuple[Path, str, Whitepaper, Report]], list[str]]:
    """Load and lint every supported white paper under `root`, collecting warnings cleanly."""
    entries: list[tuple[Path, str, Whitepaper, Report]] = []
    warnings: list[str] = []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        if path.suffix.lower() not in SUPPORTED_SUFFIXES:
            warnings.append(f"unsupported-file:{path}")
            continue
        try:
            whitepaper = load_whitepaper(path)
            report = lint_whitepaper(whitepaper)
            entries.append((path, file_sha256(path), whitepaper, report))
        except SystemExit as exc:
            warnings.append(f"lint-failed:{path}:{exc}")
    return entries, warnings


def build_portfolio_report(
    root: Path,
    *,
    generated_at: datetime | None = None,
    precollected: tuple[list[tuple[Path, str, Whitepaper, Report]], list[str]] | None = None,
) -> dict[str, Any]:
    """Screen a directory of white papers for cross-file consistency under Art. 143(2)(b) MiCAR."""
    timestamp = generated_at or datetime.now(UTC)
    entries, warnings = precollected if precollected is not None else scan_directory(root)

    file_records: list[dict[str, Any]] = []
    regime_counts: Counter[str] = Counter()
    blocker_files: dict[str, list[str]] = defaultdict(list)
    blocker_citations: dict[str, str] = {}
    dti_files: dict[str, list[str]] = defaultdict(list)

    op_lei_groups: dict[str, list[str]] = defaultdict(list)
    op_missing_lei_files: list[str] = []
    op_with_lei_files: list[str] = []
    op_section_groups: dict[str, list[str]] = defaultdict(list)
    op_contact_groups: dict[str, dict[str, list[str]]] = {
        "emails": defaultdict(list),
        "phones": defaultdict(list),
        "response_days": defaultdict(list),
    }
    predefined_groups: dict[tuple[str, str, str], dict[str, list[str]]] = defaultdict(
        lambda: defaultdict(list)
    )

    for path, source_hash, whitepaper, report in entries:
        path_str = str(path)
        regime = report.whitepaper_type.value
        regime_counts[regime] += 1

        blocker_ids = [finding.rule.rule_id for finding in report.blockers]
        for finding in report.blockers:
            rid = finding.rule.rule_id
            blocker_files[rid].append(path_str)
            blocker_citations.setdefault(rid, to_english(finding.rule.citation))

        op = _extract_operator_profile(whitepaper)
        if op["has_disclosure"]:
            if op["leis"]:
                op_with_lei_files.append(path_str)
                for code in op["leis"]:
                    op_lei_groups[code].append(path_str)
            else:
                op_missing_lei_files.append(path_str)
            if op["section_fingerprint"] is not None:
                op_section_groups[op["section_fingerprint"]].append(path_str)
            for dim, fp in op["contact_hashes"].items():
                if fp is not None:
                    op_contact_groups[dim][fp].append(path_str)

        dtis = _extract_primary_dtis(whitepaper)
        for dti in dtis:
            dti_files[dti].append(path_str)

        for field_num, fp in _extract_predefined_hashes(whitepaper).items():
            predefined_groups[(regime, whitepaper.language, field_num)][fp].append(path_str)

        file_records.append(
            {
                "path": path_str,
                "source_hash": source_hash,
                "whitepaper_type": regime,
                "language": whitepaper.language,
                "operator_leis": list(op["leis"]),
                "primary_dtis": list(dtis),
                "summary_counts": {
                    "pass": len(report.passed),
                    "review": len(report.needs_review),
                    "missing": len(report.missing),
                    "blockers": len(report.blockers),
                    "total": len(report.findings),
                },
                "blocker_rule_ids": blocker_ids,
            }
        )

    cross_findings: list[dict[str, Any]] = []

    if len(op_lei_groups) > 1:
        cross_findings.append(
            {
                "check_id": "OPERATOR_LEI_MISMATCH",
                "citation": "Art. 143(2)(b) in conjunction with Annex I Part C point 5 MiCAR",
                "message": (
                    f"Operator disclosures carry {len(op_lei_groups)} distinct LEIs across the portfolio."
                ),
                "groups": {lei: sorted(paths) for lei, paths in sorted(op_lei_groups.items())},
            }
        )
    if op_with_lei_files and op_missing_lei_files:
        cross_findings.append(
            {
                "check_id": "OPERATOR_LEI_MISSING_IN_SUBSET",
                "citation": "Art. 143(2)(b) in conjunction with Annex I Part C point 5 MiCAR",
                "message": (
                    f"{len(op_missing_lei_files)} file(s) with an operator disclosure omit the LEI stated in "
                    f"{len(op_with_lei_files)} other file(s)."
                ),
                "files_with_lei": sorted(op_with_lei_files),
                "files_missing_lei": sorted(op_missing_lei_files),
            }
        )
    if len(op_section_groups) > 1:
        cross_findings.append(
            {
                "check_id": "OPERATOR_SECTION_DIVERGENCE",
                "citation": "Art. 143(2)(b) in conjunction with Annex I Part C MiCAR",
                "message": (
                    f"Operator disclosures diverge across {len(op_section_groups)} distinct normalized texts."
                ),
                "fingerprints": {fp: sorted(paths) for fp, paths in sorted(op_section_groups.items())},
            }
        )
    for dim in ("emails", "phones", "response_days"):
        groups = op_contact_groups[dim]
        if len(groups) > 1:
            cross_findings.append(
                {
                    "check_id": "OPERATOR_CONTACT_DIVERGENCE",
                    "dimension": dim,
                    "citation": "Art. 143(2)(b) in conjunction with Annex I Part A point 6 and Part C MiCAR",
                    "message": (
                        f"Operator contact {dim.replace('_', ' ')} diverge across "
                        f"{len(groups)} distinct sets."
                    ),
                    "fingerprints": {fp: sorted(paths) for fp, paths in sorted(groups.items())},
                }
            )
    for (regime, lang, field_num), groups in sorted(predefined_groups.items()):
        if len(groups) > 1:
            cross_findings.append(
                {
                    "check_id": "PREDEFINED_TEXT_DIVERGENCE",
                    "whitepaper_type": regime,
                    "language": lang,
                    "field": field_num,
                    "citation": "Implementing Regulation (EU) 2024/2984",
                    "message": (
                        f"Field {field_num} ({regime}, {lang}) carries {len(groups)} distinct answers across "
                        "numbered-field files."
                    ),
                    "fingerprints": {fp: sorted(paths) for fp, paths in sorted(groups.items())},
                }
            )

    duplicate_dtis = [
        {"dti": dti, "files": sorted(paths)}
        for dti, paths in sorted(dti_files.items())
        if len(paths) > 1
    ]
    for dup in duplicate_dtis:
        cross_findings.append(
            {
                "check_id": "DUPLICATE_DTI",
                "dti": dup["dti"],
                "citation": "Art. 143(2)(b) MiCAR; Art. 3 Delegated Regulation (EU) 2025/421",
                "message": f"Multiple files ({len(dup['files'])}) declare primary DTI {dup['dti']}.",
                "files": dup["files"],
            }
        )

    blockers_by_rule = [
        {
            "rule_id": rid,
            "citation": blocker_citations[rid],
            "count": len(paths),
            "files": sorted(paths),
        }
        for rid, paths in sorted(blocker_files.items(), key=lambda item: (-len(item[1]), item[0]))
    ]

    payload: dict[str, Any] = {
        "schema": PORTFOLIO_SCHEMA,
        "generated_at": timestamp.isoformat(),
        "root": str(root),
        "legal_context": (
            "Art. 143(2), point (b), MiCAR (31 December 2027 deadline for legacy Title II crypto-assets "
            "admitted to trading before 30 December 2024)"
        ),
        "summary": {
            "supported_files": len(file_records),
            "unsupported_files": len(
                [warning for warning in warnings if warning.startswith("unsupported-file:")]
            ),
            "failed_files": len([warning for warning in warnings if warning.startswith("lint-failed:")]),
            "blocked_files": sum(1 for item in file_records if item["blocker_rule_ids"]),
            "regimes": dict(sorted(regime_counts.items())),
            "cross_file_findings": len(cross_findings),
            "duplicate_dtis": len(duplicate_dtis),
            "distinct_operator_leis": len(op_lei_groups),
            "open_blocker_rules": len(blockers_by_rule),
        },
        "files": file_records,
        "cross_file_findings": cross_findings,
        "duplicate_dtis": duplicate_dtis,
        "blockers_by_rule": blockers_by_rule,
        "warnings": warnings,
        "review_notice": (
            "First-pass screening for lawyer review across a directory of drafts; contains metadata, hashes, "
            "fingerprints and cross-file counts only. Not legal advice, a signature, or filing approval."
        ),
    }
    payload["digest"] = _digest(payload)
    return payload


def render_portfolio_report(payload: dict[str, Any]) -> str:
    """Serialize a portfolio report payload to formatted JSON."""
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
