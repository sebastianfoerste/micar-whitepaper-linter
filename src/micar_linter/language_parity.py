"""Language-version parity: compare the language versions of one white paper.

Where a crypto-asset is offered in a host Member State, the white paper is also drawn up in a language of that
Member State or in a language customary in international finance (Art. 6(9), 19(8) and 51(8) MiCAR).
Guidance 1.1.2 of ESMA's MiCA Reporting Manual v1.0 (ESMA65-55014868-14829, July 2025; the file ixbrl.py
names, read again on 2026-12-15 with the same SHA-256) treats each language version as a separate iXBRL
file and requires that the files be "tagged in the exact same way", that they be "consistent in terms of
the iXBRL file's contents" and that the contents be "tagged with the use of the same taxonomy elements".

This module compares two or more files of one white paper and reports where they differ:

- the regime under which they load;
- which template fields (numbered-field layout) or sections (any other layout) each answers, leaves empty or
  marks not applicable;
- the value of every field with a data type or closed list (dates, LEIs, DTIs, codes, flags, amounts and the
  sustainability indicators), read in a form that does not depend on the language (comparable_value);
- for Inline XBRL files, how often each ESMA MiCA taxonomy element is tagged, the values of the tagged facts
  that are no text, and the entity identifiers and periods of the contexts.

Free text is compared by presence only: a translation is not checked for meaning, and a figure in free text
is not compared. The output holds file paths and hashes, regimes, languages, field numbers, section keys,
taxonomy element names, data types and counts; it never holds draft text or a value from the draft.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Any

from micar_linter.artifact_manifest import file_sha256
from micar_linter.lei import PARTY_SECTIONS
from micar_linter.mica_taxonomy import CONCEPT_TYPES
from micar_linter.placeholders import is_not_applicable, is_placeholder
from micar_linter.template_checks import comparable_value, same_value
from micar_linter.template_types import FIELD_TYPES, SUSTAINABILITY_FIELDS
from micar_linter.whitepaper import Whitepaper, WhitepaperType, load_whitepaper

PARITY_SCHEMA = "micar-whitepaper-linter.language-parity.v1"

LEGAL_CONTEXT = (
    "Art. 6(9), 19(8) and 51(8) MiCAR (a white paper also drawn up in a language of a host Member State); "
    "ESMA MiCA Reporting Manual v1.0, Guidance 1.1.2 (each language version a separate iXBRL file, "
    "consistent in content and tagged with the same taxonomy elements)"
)
REVIEW_NOTICE = (
    "First-pass comparison of language versions for lawyer review. It reads field states, typed values and "
    "Inline XBRL tags; it does not compare the meaning of free text or the figures in it. Not legal advice, "
    "a signature, or filing approval."
)

ANSWERED = "answered"
NOT_APPLICABLE = "not_applicable"
EMPTY = "empty"
ABSENT = "absent"

# A language tag as BCP 47 writes it; any other xml:lang value is reported as unreadable, never echoed.
_XHTML_SUFFIXES = (".xhtml", ".html", ".htm")
# The Inline XBRL transformations that give a fixed value whatever the text shown.
_FIXED_VALUES = {"fixed-true": "TRUE", "fixed-false": "FALSE", "fixed-zero": "0", "fixed-empty": ""}
_LANGUAGE_TAG = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{1,8}){0,3}$")


def answer_state(text: str | None) -> str:
    """Whether a field or section is answered, marked not applicable, empty (or a placeholder) or absent."""
    if text is None:
        return ABSENT
    plain = " ".join(str(text).split())
    if not plain or is_placeholder(plain):
        return EMPTY
    if is_not_applicable(plain):
        return NOT_APPLICABLE
    return ANSWERED


def _field_kind(number: str, regime: WhitepaperType) -> str | None:
    field = FIELD_TYPES[regime].get(number)
    if field is not None:
        return field.kind
    if number in SUSTAINABILITY_FIELDS:
        return SUSTAINABILITY_FIELDS[number][2]
    return None


def field_order(key: str) -> tuple:
    """Field numbers in table order: the leading fields, then the lettered parts, then S.1 to S.36."""
    part, _, rest = key.partition(".")
    if not rest:
        return (0, "", int(part) if part.isdigit() else 0, key)
    if part == "S":
        return (2, "", int(rest) if rest.isdigit() else 0, key)
    if part == "I" and len(rest) == 2 and rest.startswith("0"):
        # The leading fields of Tables 3 and 4 (I.00 to I.08); Part I of Table 2 numbers I.1, I.2 and on.
        return (0, "", int(rest), key)
    return (1, part, int(rest) if rest.isdigit() else 0, key)


# --- Inline XBRL tags --------------------------------------------------------------------------------------


def _read_tags(path: Path) -> dict[str, Any]:
    """The tagged facts and contexts of an Inline XBRL file, reduced to what the comparison needs: the count
    of each known taxonomy element, the values of facts that are no text (or None where a value cannot be
    compared), the number of facts with an element outside the known taxonomy, and digests of the entity
    identifiers and periods. Raises ValueError where the file is not well-formed XML."""
    from lxml import etree

    from micar_linter.ixbrl import IX_NAMESPACE, KNOWN_MICA_NAMESPACES, XBRLI_NAMESPACE, _parse_numeric_value
    from micar_linter.mica_taxonomy import TEXT_FACT_TYPES

    parser = etree.XMLParser(recover=False, huge_tree=True, resolve_entities=False, no_network=True)
    try:
        tree = etree.parse(str(path), parser)
    except etree.XMLSyntaxError as exc:
        raise ValueError("the file is not well-formed XML") from exc

    nil = "{http://www.w3.org/2001/XMLSchema-instance}nil"
    counts: Counter[str] = Counter()
    values: dict[str, list[str | None]] = {}
    unknown = 0
    for element in tree.iter(f"{{{IX_NAMESPACE}}}nonNumeric", f"{{{IX_NAMESPACE}}}nonFraction"):
        qname = (element.get("name") or "").strip()
        prefix, _, local = qname.rpartition(":")
        namespace = element.nsmap.get(prefix or None, "")
        if namespace not in KNOWN_MICA_NAMESPACES or local not in CONCEPT_TYPES:
            unknown += 1
            continue
        counts[local] += 1
        concept_type = CONCEPT_TYPES[local]
        text = "".join(element.itertext())
        value: str | None
        if (element.get(nil) or "").strip() == "true":
            value = "nil"
        elif element.tag.endswith("}nonFraction"):
            try:
                number = _parse_numeric_value(element, text)
            except ArithmeticError:
                number = None
            value = None if number is None else format(number.normalize(), "f")
        elif concept_type in TEXT_FACT_TYPES and concept_type != "lei:leiItemType":
            continue
        elif element.get("format"):
            # A transformation turns the text shown into the value reported ("2 March 2026" into
            # 2026-03-02). Only the fixed values are applied here; any other leaves the value unread.
            value = _FIXED_VALUES.get(element.get("format", "").strip().rpartition(":")[2].lower())
        else:
            value = " ".join(text.split()).upper()
        values.setdefault(local, []).append(value)

    identifiers = []
    periods = []
    for context in tree.iter(f"{{{XBRLI_NAMESPACE}}}context"):
        for identifier in context.iter(f"{{{XBRLI_NAMESPACE}}}identifier"):
            identifiers.append(
                f"{(identifier.get('scheme') or '').strip()} {''.join(identifier.itertext()).strip()}"
            )
        for tag in ("instant", "startDate", "endDate", "forever"):
            for period in context.iter(f"{{{XBRLI_NAMESPACE}}}{tag}"):
                periods.append(f"{tag} {''.join(period.itertext()).strip()}")
    return {
        "counts": counts,
        "values": values,
        "unknown": unknown,
        "identifiers": _set_digest(identifiers),
        "periods": _set_digest(periods),
        "language": (tree.getroot().get("{http://www.w3.org/XML/1998/namespace}lang") or "").strip(),
    }


def _set_digest(items: list[str]) -> str:
    return hashlib.sha256("\n".join(sorted(set(items))).encode("utf-8")).hexdigest()


# --- Loading -----------------------------------------------------------------------------------------------


def _load(path: Path, regime: WhitepaperType | None) -> tuple[Whitepaper, dict[str, Any] | None, str]:
    whitepaper = load_whitepaper(path, regime)
    tags = None
    tag_note = ""
    if path.suffix.lower() in _XHTML_SUFFIXES:
        if whitepaper.metadata.get("script_packed_source"):
            tag_note = "saved iXBRL viewer page: its tags are not the white paper's own"
        else:
            try:
                tags = _read_tags(path)
            except ValueError as exc:
                tag_note = str(exc)
    else:
        tag_note = "not an XHTML file"
    return whitepaper, tags, tag_note


def _language(whitepaper: Whitepaper, tags: dict[str, Any] | None) -> tuple[str, str]:
    declared = tags["language"] if tags else ""
    if declared:
        return (declared.lower(), "xml:lang") if _LANGUAGE_TAG.match(declared) else ("unreadable", "xml:lang")
    return whitepaper.language, "wording (English or German only)"


# --- Comparison --------------------------------------------------------------------------------------------


@cache
def known_sections() -> frozenset[str]:
    """The section keys a rule reads or a loader fills. A JSON draft can name any key; the others are left out
    of a comparison, so that a key the draft supplies is never echoed."""
    from micar_linter.document import SECTION_PATTERNS
    from micar_linter.rules import MARKETING_RULESETS, RULESETS

    sections = {
        rule.section for rules in (*RULESETS.values(), *MARKETING_RULESETS.values()) for rule in rules
    }
    return frozenset(sections | set(SECTION_PATTERNS) | set(PARTY_SECTIONS))


def answers_of(whitepaper: Whitepaper, fields: bool) -> dict[str, str]:
    """The answer of each field by number (numbered-field layout) or the text of each known section, in
    document order."""
    if fields:
        return {str(key): str(value) for key, value in whitepaper.metadata["numbered_fields"].items()}
    return {key: whitepaper.section(key) for key in whitepaper.sections if key in known_sections()}


def unknown_section_count(whitepaper: Whitepaper) -> int:
    """How many sections of the draft have a key that no rule reads and no loader fills."""
    return sum(1 for key in whitepaper.sections if key not in known_sections())


def _compare_answers(
    loaded: list[tuple[int, Whitepaper]], regime: WhitepaperType, fields: bool
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int, int]:
    answers = {index: answers_of(whitepaper, fields) for index, whitepaper in loaded}
    keys = sorted({key for each in answers.values() for key in each}, key=field_order if fields else str)
    differences: list[dict[str, Any]] = []
    not_compared: list[dict[str, Any]] = []
    values_compared = 0
    label = "field" if fields else "section"
    for key in keys:
        states = {str(index): answer_state(answers[index].get(key)) for index, _ in loaded}
        if len(set(states.values())) > 1:
            differences.append({"kind": "answer_state", label: key, "states": states})
            continue
        if not fields or next(iter(states.values())) != ANSWERED:
            continue
        kind = _field_kind(key, regime)
        if kind is None or kind == "text":
            continue
        readings = {index: comparable_value(key, answers[index][key], regime) for index, _ in loaded}
        unread = sorted(str(index) for index, value in readings.items() if value is None)
        if unread:
            not_compared.append({"field": key, "data_type": kind, "unreadable_in": unread})
            continue
        values_compared += 1
        reference, first = next(iter(readings.items()))
        differing = sorted(
            str(index)
            for index, value in readings.items()
            if index != reference and not same_value(first, value)
        )
        if differing:
            differences.append(
                {
                    "kind": "field_value",
                    "field": key,
                    "data_type": kind,
                    "reference_file": str(reference),
                    "differing_files": differing,
                }
            )
    return differences, not_compared, len(keys), values_compared


def _compare_tags(
    tagged: list[tuple[int, dict[str, Any]]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    differences: list[dict[str, Any]] = []
    not_compared: list[dict[str, Any]] = []
    concepts = sorted({concept for _, tags in tagged for concept in tags["counts"]})
    for concept in concepts:
        counts = {str(index): tags["counts"].get(concept, 0) for index, tags in tagged}
        if len(set(counts.values())) > 1:
            differences.append({"kind": "tagged_element_count", "element": concept, "counts": counts})
            continue
        if concept not in tagged[0][1]["values"]:
            continue
        lists = {index: sorted(tags["values"][concept], key=str) for index, tags in tagged}
        unread = sorted(str(index) for index, each in lists.items() if None in each)
        if unread:
            not_compared.append(
                {"element": concept, "data_type": CONCEPT_TYPES[concept], "unreadable_in": unread}
            )
            continue
        reference = tagged[0][0]
        differing = sorted(str(index) for index, each in lists.items() if each != lists[reference])
        if differing:
            differences.append(
                {
                    "kind": "tagged_value",
                    "element": concept,
                    "data_type": CONCEPT_TYPES[concept],
                    "reference_file": str(reference),
                    "differing_files": differing,
                }
            )
    unknown = {str(index): tags["unknown"] for index, tags in tagged}
    if len(set(unknown.values())) > 1:
        differences.append({"kind": "untagged_or_unknown_element_count", "counts": unknown})
    reference = tagged[0][0]
    for aspect, kind in (("identifiers", "context_entity_identifiers"), ("periods", "context_periods")):
        digests = {index: tags[aspect] for index, tags in tagged}
        differing = sorted(str(index) for index, digest in digests.items() if digest != digests[reference])
        if differing:
            differences.append({"kind": kind, "reference_file": str(reference), "differing_files": differing})
    return differences, not_compared, len(concepts)


def build_parity_report(
    paths: list[Path],
    *,
    whitepaper_type: WhitepaperType | None = None,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    """Compare the language versions of one white paper, given as two or more local files."""
    timestamp = generated_at or datetime.now(UTC)
    files: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    loaded: list[tuple[int, Whitepaper]] = []
    tagged: list[tuple[int, dict[str, Any]]] = []
    notes: list[str] = []
    for index, path in enumerate(paths, start=1):
        try:
            whitepaper, tags, tag_note = _load(path, whitepaper_type)
        except SystemExit as exc:
            failed.append({"file": str(index), "path": str(path), "error": str(exc)})
            continue
        language, source = _language(whitepaper, tags)
        record: dict[str, Any] = {
            "file": str(index),
            "path": str(path),
            "sha256": file_sha256(path),
            "regime": whitepaper.type.value,
            "language": language,
            "language_source": source,
            "layout": "numbered_fields" if "numbered_fields" in whitepaper.metadata else "sections",
            "tags_read": tags is not None,
        }
        if tags is None:
            record["tags_not_read"] = tag_note
        files.append(record)
        loaded.append((index, whitepaper))
        if tags is not None:
            tagged.append((index, tags))

    differences: list[dict[str, Any]] = []
    not_compared: list[dict[str, Any]] = []
    mode = "none"
    compared_keys = values_compared = elements = 0
    if len(loaded) >= 2:
        regimes = {str(index): whitepaper.type.value for index, whitepaper in loaded}
        if len(set(regimes.values())) > 1:
            differences.append({"kind": "regime", "regimes": regimes})
            notes.append(
                "The files load under different regimes, so their fields and sections were not compared. "
                "State the regime with --type where a file declares none or declares a wrong one."
            )
        else:
            fields = all("numbered_fields" in whitepaper.metadata for _, whitepaper in loaded)
            mode = "fields" if fields else "sections"
            if not fields:
                notes.append(
                    "At least one file is not in the numbered-field layout, so sections were compared. "
                    "Sections are found by English and German headings only, so a version in another "
                    "language can show every section as absent."
                )
            found, unread, compared_keys, values_compared = _compare_answers(
                loaded, loaded[0][1].type, fields
            )
            unknown = {str(index): unknown_section_count(whitepaper) for index, whitepaper in loaded}
            if not fields and any(unknown.values()):
                notes.append(
                    "Sections whose key no rule reads were left out of the comparison: "
                    + ", ".join(f"file {index}: {count}" for index, count in unknown.items())
                    + "."
                )
            differences.extend(found)
            not_compared.extend(unread)
        if len(tagged) >= 2:
            found, unread, elements = _compare_tags(tagged)
            differences.extend(found)
            not_compared.extend(unread)
        elif any(path.suffix.lower() in _XHTML_SUFFIXES for path in paths):
            notes.append("Fewer than two files carry readable Inline XBRL tags, so tags were not compared.")
        languages = Counter(record["language"] for record in files)
        repeated = sorted(language for language, count in languages.items() if count > 1)
        if repeated:
            notes.append(
                "More than one file has the language " + ", ".join(repeated) + "; check that each file is a "
                "different language version of the same white paper."
            )
    else:
        notes.append("Fewer than two files could be loaded, so nothing was compared.")

    payload: dict[str, Any] = {
        "schema": PARITY_SCHEMA,
        "generated_at": timestamp.isoformat(),
        "legal_context": LEGAL_CONTEXT,
        "summary": {
            "files": len(paths),
            "loaded_files": len(loaded),
            "failed_files": len(failed),
            "comparison": mode,
            "compared_fields" if mode == "fields" else "compared_sections": compared_keys,
            "compared_values": values_compared,
            "values_not_compared": len(not_compared),
            "tagged_files": len(tagged),
            "compared_tagged_elements": elements,
            "differences": len(differences),
        },
        "files": files,
        "failed_files": failed,
        "differences": differences,
        "values_not_compared": not_compared,
        "notes": notes,
        "review_notice": REVIEW_NOTICE,
    }
    return payload


def render_parity_report(payload: dict[str, Any]) -> str:
    """Serialize a language-parity report to formatted JSON."""
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def render_parity_summary(payload: dict[str, Any], path: Path) -> str:
    """A short console summary of a language-parity report: counts and field numbers, no draft text."""
    summary = payload["summary"]
    lines = [
        f"Language-version comparison written to {path}. Files: {summary['loaded_files']} of "
        f"{summary['files']} loaded. Comparison: {summary['comparison']}. "
        f"Differences: {summary['differences']}. Values not compared: {summary['values_not_compared']}."
    ]
    for difference in payload["differences"]:
        subject = difference.get("field") or difference.get("section") or difference.get("element") or ""
        lines.append(f"  - {difference['kind']}{': ' + subject if subject else ''}")
    for failure in payload["failed_files"]:
        lines.append(f"  - file {failure['file']} not loaded: {failure['error']}")
    for note in payload["notes"]:
        lines.append(f"Note: {note}")
    lines.append(REVIEW_NOTICE)
    return "\n".join(lines) + "\n"
