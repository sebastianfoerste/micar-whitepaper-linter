"""Modified white paper comparison: a draft modified white paper against the version it modifies.

Art. 12 MiCAR has offerors, persons seeking admission to trading and operators of trading platforms modify a
published white paper for a crypto-asset other than an ART or EMT on a significant new factor, material
mistake or material inaccuracy: the modified white paper is notified with the reasons for the modification at
least seven working days before publication (Art. 12(2)), keeps the order of the information of the published
white paper (Art. 12(4)), is published with the reasons (Art. 12(6)) and is time-stamped (Art. 12(7)). Art.
25(2) asks the issuer of an ART for a draft modified white paper whose order of information is consistent with
the original, which the competent authority approves; Art. 51(12) has the issuer of an EMT describe the
factor, mistake or inaccuracy in a modified white paper. The templates of Implementing Regulation (EU)
2024/2984 code the submission as NEWT (new), MODI (modify), EROR (error) or CORR (correction) in field F.5,
B.8 or B.5 and give the publication date "of the crypto-asset white paper or of the modified white paper" in
F.10, B.12 or B.9. ESMA's Q&A 2845 (12 May 2026) has a modified white paper notified since 23 December 2025
prepared in the machine-readable format, also where the original predates that date. Read on 2026-12-15: MiCAR
in the Official Journal text in English and German, the Implementing Regulation in English through the
Publications Office's Cellar, the Q&A on ESMA's site.

The comparison lists the fields or sections that changed, were added or were removed, and runs these checks,
each with the status pass, review or not checked: the regime, the submission type, later notification and
publication dates, the order of information, unchanged predefined texts, a statement of the reasons for the
modification, and the machine-readable format. Whether a change is significant, and whether a modified white
paper is required at all, stays the reviewer's call. The output holds file paths and hashes, regimes, field
numbers, section keys, codes of the submission type and statuses; it never holds draft text or a value from
the draft other than those codes.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from micar_linter.artifact_manifest import file_sha256
from micar_linter.language_parity import (
    ANSWERED,
    answer_state,
    answers_of,
    field_order,
    unknown_section_count,
)
from micar_linter.predefined_texts import PREDEFINED_TEXTS
from micar_linter.template_checks import field_codes, iso_dates_in
from micar_linter.template_types import NOTIFICATION_DATE_FIELDS
from micar_linter.whitepaper import Whitepaper, WhitepaperType, load_whitepaper

MODIFICATION_SCHEMA = "micar-whitepaper-linter.modification-report.v1"

PASS = "pass"
REVIEW = "review"
NOT_CHECKED = "not_checked"

# The type of submission and the publication date of each table (Implementing Regulation (EU) 2024/2984).
SUBMISSION_FIELDS = {WhitepaperType.OTHER: "F.5", WhitepaperType.ART: "B.8", WhitepaperType.EMT: "B.5"}
PUBLICATION_FIELDS = {WhitepaperType.OTHER: "F.10", WhitepaperType.ART: "B.12", WhitepaperType.EMT: "B.9"}

LEGAL_CONTEXT = {
    WhitepaperType.OTHER: "Art. 12(1), (2), (4), (6) and (7) MiCAR",
    WhitepaperType.ART: (
        "Art. 25(1) and (2) MiCAR (approval of the modified white paper by the competent authority)"
    ),
    WhitepaperType.EMT: "Art. 51(12) MiCAR",
}
REVIEW_NOTICE = (
    "First-pass comparison of a modified white paper with the version it modifies, for lawyer review. It "
    "lists changed fields and sections and checks form; whether a change is significant, and whether a "
    "modification is required, stays the reviewer's call. Not legal advice, a signature, or filing approval."
)

# Wording that states the reasons for a modification, or names its trigger, in English and German (Art. 12(1)
# and (2) MiCAR: "significant new factor, material mistake or material inaccuracy", "Gründe für diese
# Änderung").
_REASONS = re.compile(
    r"\breasons?\s+for\s+(?:the\s+|this\s+|such\s+)?modification"
    r"|\bmodified\s+(?:crypto-asset\s+)?white\s+paper"
    r"|\bsignificant\s+new\s+factor"
    r"|\bmaterial\s+(?:mistake|inaccuracy)"
    r"|\bGr(?:u|ü)nde?\s+(?:für\s+)?(?:die|diese|der|dieser)\s+Änderung"
    r"|\bgeänderte[nsm]?\s+(?:Kryptowerte-)?Whitepaper"
    r"|\bwesentliche[rn]?\s+(?:neue[rn]?\s+Faktor|Fehler|Ungenauigkeit|Unrichtigkeit)",
    re.IGNORECASE,
)
# The date from which the templates apply (Art. 3 of Implementing Regulation (EU) 2024/2984; ESMA Q&A 2845).
_FORMAT_DATE = date(2025, 12, 23)


def _normalised(text: str) -> str:
    return " ".join(str(text).split()).casefold()


def _date(answers: dict[str, str], number: str) -> date | None:
    days = iso_dates_in(answers.get(number, ""))
    return days[0] if len(days) == 1 else None


def _check(name: str, status: str, basis: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"check": name, "status": status, "basis": basis, "message": message, **extra}


def _changes(previous: dict[str, str], current: dict[str, str], fields: bool) -> dict[str, Any]:
    keys = sorted(previous.keys() | current.keys(), key=field_order if fields else str)
    changed, added, removed, states = [], [], [], []
    unchanged = 0
    for key in keys:
        before, after = answer_state(previous.get(key)), answer_state(current.get(key))
        if before == after == ANSWERED:
            if _normalised(previous[key]) != _normalised(current[key]):
                changed.append(key)
            else:
                unchanged += 1
        elif after == ANSWERED:
            added.append(key)
        elif before == ANSWERED:
            removed.append(key)
        elif before != after:
            states.append({"key": key, "previous": before, "current": after})
        else:
            unchanged += 1
    return {
        "changed": changed,
        "answered_now": added,
        "no_longer_answered": removed,
        "other_state_changes": states,
        "unchanged": unchanged,
    }


def _order_check(
    previous: dict[str, str], current: dict[str, str], regime: WhitepaperType, unit: str
) -> dict[str, Any]:
    basis = {WhitepaperType.OTHER: "Art. 12(4) MiCAR", WhitepaperType.ART: "Art. 25(2) MiCAR"}.get(regime)
    if basis is None:
        return _check(
            "order_of_information",
            NOT_CHECKED,
            "Art. 51(12) MiCAR",
            "MiCAR prescribes no order of information for a modified e-money token white paper.",
        )
    common = [key for key in previous if key in current]
    later = [key for key in current if key in previous]
    if common == later:
        return _check(
            "order_of_information",
            PASS,
            basis,
            f"The {len(common)} {unit}s that both versions hold stand in the same order.",
        )
    moved = [key for position, key in enumerate(later) if common[position] != key]
    return _check(
        "order_of_information",
        REVIEW,
        basis,
        f"The order of the information differs from the version modified, from {unit} {moved[0]} on.",
        keys=moved,
    )


def build_modification_report(
    current_path: Path,
    previous_path: Path,
    *,
    whitepaper_type: WhitepaperType | None = None,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    """Compare a modified white paper (current_path) with the version it modifies (previous_path). Raises
    SystemExit where a file cannot be loaded."""
    timestamp = generated_at or datetime.now(UTC)
    previous = load_whitepaper(previous_path, whitepaper_type)
    current = load_whitepaper(current_path, whitepaper_type)
    regime = current.type
    fields = "numbered_fields" in previous.metadata and "numbered_fields" in current.metadata
    unit = "field" if fields else "section"
    before, after = answers_of(previous, fields), answers_of(current, fields)

    checks: list[dict[str, Any]] = []
    same_regime = previous.type is regime
    checks.append(
        _check("regime", PASS, "Art. 12, 25 and 51(12) MiCAR", "Both versions load under the same regime.")
        if same_regime
        else _check(
            "regime",
            REVIEW,
            "Art. 12, 25 and 51(12) MiCAR",
            f"The versions load under different regimes ({previous.type.value}, {regime.value}); a "
            "modification keeps the type of white paper. State the regime with --type where a file declares "
            "none.",
        )
    )

    # The type of submission.
    number = SUBMISSION_FIELDS[regime]
    basis = f"Field {number}, Implementing Regulation (EU) 2024/2984"
    if not fields:
        checks.append(
            _check(
                "submission_type",
                NOT_CHECKED,
                basis,
                "The template's type of submission is read only in the numbered-field layout (XHTML).",
            )
        )
    else:
        codes = sorted(
            {
                "EROR" if code == "ERROR" else code
                for code in field_codes(number, after.get(number, ""), regime)
            }
        )
        if codes == ["MODI"]:
            checks.append(
                _check("submission_type", PASS, basis, f"Field {number} gives MODI (modify).", codes=codes)
            )
        elif codes:
            checks.append(
                _check(
                    "submission_type",
                    REVIEW,
                    basis,
                    f"Field {number} gives {', '.join(codes)}; a modified white paper is submitted as MODI "
                    "(modify). EROR and CORR mark an error or a correction; check which applies.",
                    codes=codes,
                )
            )
        else:
            checks.append(
                _check(
                    "submission_type",
                    REVIEW,
                    basis,
                    f"Field {number} gives no code of the type of submission (NEWT, MODI, EROR, CORR).",
                    codes=[],
                )
            )

    # Later notification and publication dates: the time stamp of Art. 12(7) and the template's publication
    # date of the modified white paper.
    for name, numbers, label in (
        ("notification_date_later", NOTIFICATION_DATE_FIELDS, "date of notification"),
        ("publication_date_later", PUBLICATION_FIELDS, "publication date"),
    ):
        field = numbers[regime]
        basis = (
            f"Art. 12(7) MiCAR; field {field}, Implementing Regulation (EU) 2024/2984"
            if regime is WhitepaperType.OTHER
            else f"Field {field}, Implementing Regulation (EU) 2024/2984"
        )
        if not fields or not same_regime:
            checks.append(
                _check(
                    name,
                    NOT_CHECKED,
                    basis,
                    f"The {label} is read only in the numbered-field "
                    "layout (XHTML), in two versions under the same regime.",
                )
            )
            continue
        old, new = _date(before, field), _date(after, field)
        if old is None or new is None:
            checks.append(
                _check(
                    name,
                    NOT_CHECKED,
                    basis,
                    f"Field {field} does not give one date written YYYY-MM-DD in both versions.",
                )
            )
        elif new > old:
            checks.append(
                _check(
                    name, PASS, basis, f"The {label} in field {field} is later than in the version modified."
                )
            )
        else:
            checks.append(
                _check(
                    name,
                    REVIEW,
                    basis,
                    f"The {label} in field {field} is not later than in the version "
                    "modified; a modified white paper carries its own date.",
                )
            )

    checks.append(_order_check(before, after, regime, unit))

    # The predefined texts of the template do not change with a modification.
    predefined = [key for key in PREDEFINED_TEXTS[regime] if key in before or key in after] if fields else []
    if fields and same_regime and predefined:
        changed = [
            key for key in predefined if _normalised(before.get(key, "")) != _normalised(after.get(key, ""))
        ]
        basis = "Implementing Regulation (EU) 2024/2984, predefined texts"
        checks.append(
            _check(
                "predefined_texts_unchanged",
                REVIEW if changed else PASS,
                basis,
                f"The predefined text of {len(changed)} field(s) differs from the version modified; check "
                "that each still gives the template's wording."
                if changed
                else "The predefined texts are unchanged.",
                **({"fields": changed} if changed else {}),
            )
        )
    else:
        checks.append(
            _check(
                "predefined_texts_unchanged",
                NOT_CHECKED,
                "Implementing Regulation (EU) 2024/2984",
                "The predefined texts are compared only in the numbered-field layout (XHTML), where a "
                "version holds a field with one, in two versions under the same regime.",
            )
        )

    # The reasons for the modification (Art. 12(2) and (6)) or the factor it describes (Art. 51(12)).
    texts = [*current.sections.values(), str(current.metadata.get("document_text", ""))]
    found = any(_REASONS.search(str(text)) for text in texts)
    reasons_basis = {
        WhitepaperType.OTHER: "Art. 12(2), (3) and (6) MiCAR",
        WhitepaperType.ART: "Art. 25(1) and (2) MiCAR",
        WhitepaperType.EMT: "Art. 51(12) MiCAR",
    }[regime]
    checks.append(
        _check(
            "reasons_stated",
            PASS if found else REVIEW,
            reasons_basis,
            "The draft holds wording on the reasons for the modification or its trigger (listed wording "
            "only)."
            if found
            else "The draft holds no listed wording on the reasons for the modification or on the "
            "significant new factor, material mistake or material inaccuracy behind it. The reasons go with "
            "the notification and the publication and may stand outside the white paper; check that they "
            "are given.",
        )
    )

    # The machine-readable format (ESMA Q&A 2845).
    from micar_linter.linter import calendar_dates_in

    xhtml = current_path.suffix.lower() in (".xhtml", ".html", ".htm") and not current.metadata.get(
        "script_packed_source"
    )
    notified = calendar_dates_in(current.section("notification_date"))
    format_basis = "Art. 6(10), 19(9) and 51(9) MiCAR; Implementing Regulation (EU) 2024/2984; ESMA Q&A 2845"
    if xhtml:
        checks.append(
            _check(
                "machine_readable_format",
                PASS,
                format_basis,
                "The modified white paper is an XHTML file; COMMON.IXBRL_TAGGING checks its Inline XBRL.",
            )
        )
    elif len(notified) == 1 and notified[0] < _FORMAT_DATE:
        checks.append(
            _check(
                "machine_readable_format",
                NOT_CHECKED,
                format_basis,
                f"The draft gives a date of notification before {_FORMAT_DATE.isoformat()}, when the format "
                "requirements of Implementing Regulation (EU) 2024/2984 started to apply.",
            )
        )
    else:
        checks.append(
            _check(
                "machine_readable_format",
                REVIEW,
                format_basis,
                f"A modified white paper notified since {_FORMAT_DATE.isoformat()} is prepared in the "
                "machine-readable format of Implementing Regulation (EU) 2024/2984 (Inline XBRL in XHTML), "
                "also where the version modified predates that date (ESMA Q&A 2845). This file is not an "
                "XHTML white paper.",
            )
        )

    changes = _changes(before, after, fields)
    if not fields:
        changes["unrecognised_sections"] = {
            "previous": unknown_section_count(previous),
            "current": unknown_section_count(current),
        }
    payload: dict[str, Any] = {
        "schema": MODIFICATION_SCHEMA,
        "generated_at": timestamp.isoformat(),
        "legal_context": LEGAL_CONTEXT[regime],
        "summary": {
            "regime": regime.value,
            "comparison": "fields" if fields else "sections",
            "changed": len(changes["changed"]),
            "answered_now": len(changes["answered_now"]),
            "no_longer_answered": len(changes["no_longer_answered"]),
            "checks_review": sum(1 for check in checks if check["status"] == REVIEW),
            "checks_pass": sum(1 for check in checks if check["status"] == PASS),
            "checks_not_checked": sum(1 for check in checks if check["status"] == NOT_CHECKED),
        },
        "files": {
            "previous": _record(previous_path, previous),
            "current": _record(current_path, current),
        },
        "changes": changes,
        "checks": checks,
        "review_notice": REVIEW_NOTICE,
    }
    return payload


def _record(path: Path, whitepaper: Whitepaper) -> dict[str, Any]:
    return {
        "path": str(path),
        "sha256": file_sha256(path),
        "regime": whitepaper.type.value,
        "layout": "numbered_fields" if "numbered_fields" in whitepaper.metadata else "sections",
    }


def render_modification_report(payload: dict[str, Any]) -> str:
    """Serialize a modification report to formatted JSON."""
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def render_modification_summary(payload: dict[str, Any], path: Path) -> str:
    """A short console summary of a modification report: counts, keys and check statuses, no draft text."""
    summary, changes = payload["summary"], payload["changes"]
    lines = [
        f"Modified white paper comparison written to {path}. Comparison: {summary['comparison']}. "
        f"Changed: {summary['changed']}. Answered now: {summary['answered_now']}. No longer answered: "
        f"{summary['no_longer_answered']}. Checks for review: {summary['checks_review']}."
    ]
    for label, keys in (
        ("Changed", changes["changed"]),
        ("Answered now", changes["answered_now"]),
        ("No longer answered", changes["no_longer_answered"]),
    ):
        if keys:
            lines.append(f"  {label}: {', '.join(keys)}")
    for check in payload["checks"]:
        lines.append(f"  [{check['status']}] {check['check']} ({check['basis']}): {check['message']}")
    lines.append(REVIEW_NOTICE)
    return "\n".join(lines) + "\n"
