"""Inline XBRL and ESMA Reporting Manual format checks.

Art. 2 of Implementing Regulation (EU) 2024/2984 requires a single XHTML file whose
fields are marked up in Inline XBRL 1.1 with the elements of ESMA's MiCA taxonomy.
This module checks format preconditions, closed-taxonomy vocabulary and table entry
points from ESMA's MiCA White Papers Taxonomy 2025, and the offline machine-checkable
rules of ESMA's MiCA Reporting Manual v1.0 (ESMA65-55014868-14829, July 2025).
Existence and value assertions of the taxonomy's formula linkbase are not evaluated
here, so a file never passes on this check alone.
"""

from __future__ import annotations

import base64
import binascii
import re
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import unquote, urlparse

from lxml import etree

from micar_linter.lei import has_valid_check_digits
from micar_linter.mica_taxonomy import (
    ABSTRACT_CONCEPTS,
    CONCEPT_TYPES,
    ENTRY_POINT_BY_HREF,
    ENTRY_POINT_HREFS,
    NUMERIC_TYPES,
    TABLE_CONCEPTS,
    TECHNICAL_ALL_HREF,
    TEXT_BLOCK_TYPE,
)
from micar_linter.whitepaper import WhitepaperType

# Inline XBRL 1.1. The 1.0 namespace (2008) does not satisfy Art. 2(1).
IX_NAMESPACE = "http://www.xbrl.org/2013/inlineXBRL"
IX_LEGACY_NAMESPACE = "http://www.xbrl.org/2008/inlineXBRL"
# targetNamespace of mica_cor.xsd in ESMA's "MiCA White Papers Taxonomy 2025".
ESMA_MICA_NAMESPACE = "https://www.esma.europa.eu/taxonomy/2025-03-31/mica/"
KNOWN_MICA_NAMESPACES = (ESMA_MICA_NAMESPACE,)
# Section 3.5.1 of ESMA's taxonomy documentation (ESMA65-55014868-14829, July 2025): taxonomy releases
# carry a date component in the namespace URI.
_DATED_MICA_NAMESPACE = re.compile(r"https://www\.esma\.europa\.eu/taxonomy/(\d{4}-\d{2}-\d{2})/mica/?")

XBRLI_NAMESPACE = "http://www.xbrl.org/2003/instance"
XBRLDI_NAMESPACE = "http://xbrl.org/2006/xbrldi"
LINK_NAMESPACE = "http://www.xbrl.org/2003/linkbase"
XLINK_NAMESPACE = "http://www.w3.org/1999/xlink"
XSI_NAMESPACE = "http://www.w3.org/2001/XMLSchema-instance"
XHTML_NAMESPACE = "http://www.w3.org/1999/xhtml"
XML_NAMESPACE = "http://www.w3.org/XML/1998/namespace"

ISO_17442_HTTP = "http://standards.iso.org/iso/17442"
ISO_17442_HTTPS = "https://standards.iso.org/iso/17442"

_LEI_SHAPE = re.compile(r"^[A-Z0-9]{18}[0-9]{2}$")
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_PART = re.compile(r"[T ]\d{2}:\d{2}")
_TZ_PART = re.compile(r"(?:Z|[+-]\d{2}:\d{2})$")
_CSS_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_IX_HIDDEN_PROP = re.compile(r"(?:^|[;{\s])-ix-hidden\s*:\s*([^;\s}\"']+)", re.IGNORECASE)
_DISPLAY_NONE_PROP = re.compile(
    r"(?:^|;)\s*display\s*:\s*none(?:\s*!important)?\s*(?:;|$)", re.IGNORECASE
)
_EVENT_ATTR = re.compile(r"^on[a-z]{3,}$", re.IGNORECASE)
_URI_ATTRS = frozenset(
    {"href", "src", "action", "data", "poster", "formaction", f"{{{XLINK_NAMESPACE}}}href"}
)
_EXECUTABLE_TAGS = frozenset({"script", "applet", "object", "embed"})
_SUPPORTED_IMAGE_MIMES = frozenset({"image/png", "image/gif", "image/jpeg", "image/svg+xml"})
_SUPPORTED_IMAGE_SUFFIXES = frozenset({".png", ".gif", ".jpg", ".jpeg", ".svg"})
_SVG_TAG = re.compile(r"<(?:[a-z0-9_+-]+:)?svg\b", re.IGNORECASE)

_ALLOWED_SCENARIO_CHILDREN = frozenset({f"{{{XBRLDI_NAMESPACE}}}typedMember"})
_EXPLICIT_MEMBER_TAG = f"{{{XBRLDI_NAMESPACE}}}explicitMember"

_REGIME_LABELS = {
    WhitepaperType.OTHER: "Table 2 (other crypto-assets)",
    WhitepaperType.ART: "Table 3 (asset-referenced tokens)",
    WhitepaperType.EMT: "Table 4 (e-money tokens)",
}

COMPLETENESS_NOTE = (
    "Tag completeness is not checked here. Validate the file against the ESMA MiCA taxonomy "
    "(existence and value assertions of the applicable table) before notification."
)


def _local_name(tag: str) -> str:
    """XML local name without `{namespace}` prefix."""
    return tag.rsplit("}", 1)[-1]


def _is_nil(element: etree._Element) -> bool:
    """Whether `xsi:nil` marks this element as nil."""
    return (element.get(f"{{{XSI_NAMESPACE}}}nil") or "").strip().lower() in {"true", "1"}


def _qname_parts(element: etree._Element) -> tuple[str, str]:
    """Resolve `(namespace_uri, local_name)` from a fact's `@name` QName."""
    qname = (element.get("name") or "").strip()
    if ":" in qname:
        prefix, _, local = qname.partition(":")
        return element.nsmap.get(prefix, ""), local
    return element.nsmap.get(None, ""), qname


def _element_lang(element: etree._Element) -> str:
    """Inherited or direct non-empty `xml:lang`, or empty string when unset."""
    attr = f"{{{XML_NAMESPACE}}}lang"
    current: etree._Element | None = element
    while current is not None:
        if attr in current.attrib:
            return (current.get(attr) or "").strip()
        current = current.getparent()
    return ""


def _fact_text_parts(
    element: etree._Element,
    continuations: dict[str, etree._Element],
    visited: set[str],
) -> list[str]:
    """Raw concatenated text of a fact and its `ix:continuation` chain, skipping `ix:exclude`."""
    exclude_tag = f"{{{IX_NAMESPACE}}}exclude"
    parts: list[str] = []

    def _collect(node: etree._Element) -> None:
        if node.tag == exclude_tag:
            return
        if node.text:
            parts.append(node.text)
        for child in node:
            if not isinstance(child.tag, str):
                continue
            _collect(child)
            if child.tail:
                parts.append(child.tail)

    _collect(element)
    cont_id = (element.get("continuedAt") or "").strip()
    while cont_id and cont_id not in visited:
        visited.add(cont_id)
        cont = continuations.get(cont_id)
        if cont is None:
            break
        _collect(cont)
        cont_id = (cont.get("continuedAt") or "").strip()
    return parts


def _parse_numeric_value(element: etree._Element) -> Decimal | None:
    """Numeric value of an `ix:nonFraction` taking `@format`, `@sign` and `@scale` into account."""
    fmt = (element.get("format") or "").strip().lower()
    fmt_local = fmt.rsplit(":", 1)[-1]
    if "zerodash" in fmt_local:
        value = Decimal(0)
    else:
        raw = re.sub(r"[\s\u00a0\u202f]", "", "".join(_fact_text_parts(element, {}, set())))
        if not raw:
            return None
        cleaned = raw.replace(".", "").replace(",", ".") if "comma" in fmt_local else raw.replace(",", "")
        try:
            value = Decimal(cleaned)
        except InvalidOperation:
            return None
    if (element.get("sign") or "").strip() == "-":
        value = -value
    scale_raw = (element.get("scale") or "").strip()
    if scale_raw:
        try:
            scale = int(scale_raw)
        except ValueError:
            return None
        value *= Decimal(10) ** scale
    return value


def _decimals_interval_half(decimals_raw: str) -> Decimal | None:
    """Half the rounding interval implied by `@decimals`, or 0 for INF, or None when invalid."""
    cleaned = decimals_raw.strip()
    if cleaned.upper() == "INF":
        return Decimal(0)
    try:
        dec = int(cleaned)
    except ValueError:
        return None
    return Decimal("0.5") * (Decimal(10) ** (-dec))


def _strip_css_comments(text: str) -> str:
    return _CSS_COMMENT.sub("", text)


def _hidden_fact_refs(tree: etree._ElementTree) -> set[str]:
    """Fact IDs linked into the human-readable layer via `-ix-hidden` in `@style` or `<style>`."""
    refs: set[str] = set()
    hidden_elements = set(tree.xpath("//ix:hidden", namespaces={"ix": IX_NAMESPACE}))
    style_tag_local = "style"
    for el in tree.iter():
        if not isinstance(el.tag, str):
            continue
        # Elements inside ix:hidden cannot link a fact into the visible report.
        if any(anc in hidden_elements for anc in (el, *el.iterancestors())):
            continue
        style_attr = el.get("style")
        if style_attr:
            cleaned = _strip_css_comments(style_attr)
            for match in _IX_HIDDEN_PROP.finditer(cleaned):
                ref = match.group(1).strip("'\"")
                if ref:
                    refs.add(ref)
        if _local_name(el.tag).lower() == style_tag_local and el.text:
            cleaned = _strip_css_comments(el.text)
            for match in _IX_HIDDEN_PROP.finditer(cleaned):
                ref = match.group(1).strip("'\"")
                if ref:
                    refs.add(ref)
    return refs


def _check_schema_refs(
    tree: etree._ElementTree,
    whitepaper_type: WhitepaperType | None,
    taxonomy_facts: int,
    unknown_versions: set[str],
) -> tuple[list[str], WhitepaperType | None]:
    """Validate `ix:header/ix:references/link:schemaRef` and infer the declared table regime."""
    if unknown_versions and taxonomy_facts == 0:
        return [], None

    refs = tree.xpath(
        "//ix:header/ix:references/link:schemaRef",
        namespaces={"ix": IX_NAMESPACE, "link": LINK_NAMESPACE},
    )
    hrefs = [
        href
        for el in refs
        if (href := (el.get(f"{{{XLINK_NAMESPACE}}}href") or "").strip())
    ]

    issues: list[str] = []
    if taxonomy_facts > 0 and not hrefs:
        issues.append(
            "Missing <link:schemaRef> inside <ix:header>/<ix:references> referencing the "
            "ESMA MiCA taxonomy entry point."
        )
        return issues, None

    if any(h == TECHNICAL_ALL_HREF or h.endswith("/mica_all.xsd") for h in hrefs):
        issues.append(
            "The filing references mica_all.xsd, which ESMA marks as a technical schema not "
            "intended for reporting entities; reference the table entry point instead "
            "(mica_entry_table_2.xsd, _3.xsd or _4.xsd)."
        )

    matched_regimes = {ENTRY_POINT_BY_HREF[h] for h in hrefs if h in ENTRY_POINT_BY_HREF}
    inferred_regime = next(iter(matched_regimes)) if len(matched_regimes) == 1 else None

    if whitepaper_type is not None and hrefs:
        expected = ENTRY_POINT_HREFS[whitepaper_type]
        if expected not in hrefs:
            issues.append(
                f"Expected schemaRef '{expected}' for {_REGIME_LABELS[whitepaper_type]}, "
                f"found {', '.join(hrefs)}."
            )

    return issues, inferred_regime


def _check_contexts(
    tree: etree._ElementTree,
    all_facts: list[etree._Element],
) -> list[str]:
    """Check Reporting Manual Sections 2.1.1-2.1.4 on `xbrli:context` elements and `@contextRef`."""
    ns = {"xbrli": XBRLI_NAMESPACE}
    contexts = tree.xpath("//xbrli:context", namespaces=ns)
    context_ids = {c.get("id") for c in contexts if c.get("id")}

    missing_refs = sorted(
        {
            (f.get("contextRef") or "").strip() or "(missing)"
            for f in all_facts
            if not f.get("contextRef") or f.get("contextRef") not in context_ids
        }
    )
    issues: list[str] = []
    if missing_refs:
        issues.append(
            f"One or more iXBRL facts reference an undefined or missing contextRef "
            f"({len(missing_refs)} distinct reference(s))."
        )

    identifiers: set[tuple[str, str]] = set()
    https_scheme = False
    invalid_lei_contexts: list[str] = []
    time_periods = 0
    tz_periods = 0
    bad_dates = 0
    inverted_ranges = 0
    segment_used = False
    explicit_dim_used = False
    non_dim_scenario = False

    for ctx in contexts:
        ctx_id = ctx.get("id") or "(no id)"
        for ident_el in ctx.xpath("./xbrli:entity/xbrli:identifier", namespaces=ns):
            scheme = (ident_el.get("scheme") or "").strip()
            ident = "".join(ident_el.itertext()).strip()
            identifiers.add((scheme, ident))
            if scheme == ISO_17442_HTTPS:
                https_scheme = True
            if scheme in (ISO_17442_HTTP, ISO_17442_HTTPS) and (
                not _LEI_SHAPE.fullmatch(ident) or not has_valid_check_digits(ident)
            ):
                invalid_lei_contexts.append(ctx_id)

        if ctx.xpath("./xbrli:entity/xbrli:segment", namespaces=ns):
            segment_used = True

        for scenario in ctx.xpath("./xbrli:scenario", namespaces=ns):
            for child in scenario:
                if not isinstance(child.tag, str):
                    continue
                if child.tag == _EXPLICIT_MEMBER_TAG:
                    explicit_dim_used = True
                elif child.tag not in _ALLOWED_SCENARIO_CHILDREN:
                    non_dim_scenario = True

        for period in ctx.xpath("./xbrli:period", namespaces=ns):
            parsed_dates: dict[str, date] = {}
            for kind in ("instant", "startDate", "endDate"):
                for el in period.xpath(f"./xbrli:{kind}", namespaces=ns):
                    raw = "".join(el.itertext()).strip()
                    has_time = bool(_TIME_PART.search(raw))
                    has_tz = bool(_TZ_PART.search(raw))
                    if has_time:
                        time_periods += 1
                    if has_tz:
                        tz_periods += 1
                    if _ISO_DATE.fullmatch(raw):
                        try:
                            parsed_dates[kind] = date.fromisoformat(raw)
                        except ValueError:
                            bad_dates += 1
                    elif not has_time and not has_tz:
                        bad_dates += 1
            if (
                "startDate" in parsed_dates
                and "endDate" in parsed_dates
                and parsed_dates["startDate"] > parsed_dates["endDate"]
            ):
                inverted_ranges += 1

    if len(identifiers) > 1:
        issues.append(
            "Contexts carry multiple distinct entity identifiers or schemes "
            "(Reporting Manual Guidance 2.1.4: multipleIdentifiers)."
        )
    if https_scheme:
        issues.append(
            f"An xbrli:identifier uses 'https://' in its ISO 17442 scheme; "
            f"Reporting Manual Guidance 2.1.1 specifies '{ISO_17442_HTTP}'."
        )
    if invalid_lei_contexts:
        issues.append(
            f"ISO 17442 identifier fails LEI format or check digits in {len(invalid_lei_contexts)} "
            "context(s) (Reporting Manual Guidance 2.1.1: invalidIdentifierFormat / invalidIdentifier)."
        )
    if time_periods:
        issues.append(
            f"{time_periods} xbrli:period date(s) include a time component; whole dates "
            "(YYYY-MM-DD) are required (Reporting Manual Guidance 2.1.2: periodWithTimeContent)."
        )
    if tz_periods:
        issues.append(
            f"{tz_periods} xbrli:period date(s) include a timezone indicator "
            "(Reporting Manual Guidance 2.1.2: periodWithTimeZone)."
        )
    if bad_dates:
        issues.append(
            f"{bad_dates} xbrli:period element(s) do not hold a valid YYYY-MM-DD date."
        )
    if inverted_ranges:
        issues.append(
            f"{inverted_ranges} xbrli:period element(s) have a startDate later than endDate."
        )
    if segment_used:
        issues.append(
            "Context uses xbrli:segment container; MiCA contexts must place typed dimensions in "
            "xbrli:scenario only (Reporting Manual Guidance 2.1.3: segmentUsed)."
        )
    if explicit_dim_used or non_dim_scenario:
        issues.append(
            "Context xbrli:scenario contains non-dimensional content or explicit dimensions not "
            "defined in the ESMA MiCA taxonomy (Reporting Manual Guidance 2.1.3: "
            "scenarioContainsNonDimensionalContent)."
        )
    return issues


def _check_facts(
    tree: etree._ElementTree,
    mica_facts: list[tuple[etree._Element, str]],
    active_regime: WhitepaperType | None,
) -> list[str]:
    """Check concept membership, element types, decimals, @escape, xml:lang and duplicates."""
    issues: list[str] = []
    abstract_concepts: set[str] = set()
    unknown_concepts: set[str] = set()
    wrong_table_concepts: set[str] = set()
    type_mismatches: set[str] = set()
    precision_count = 0
    missing_decimals = 0
    bad_escape: set[str] = set()
    missing_lang = 0

    continuations = {
        el.get("id"): el
        for el in tree.xpath("//ix:continuation[@id]", namespaces={"ix": IX_NAMESPACE})
        if el.get("id")
    }
    numeric_tag = f"{{{IX_NAMESPACE}}}nonFraction"

    # Collect across all known MiCA facts for duplicate detection.
    numeric_groups: dict[tuple[str, str, str], list[tuple[Decimal, str]]] = defaultdict(list)
    nonnumeric_groups: dict[tuple[str, str, str], set[str]] = defaultdict(set)

    for fact, local in mica_facts:
        is_numeric = fact.tag == numeric_tag
        nil = _is_nil(fact)
        ctx_ref = (fact.get("contextRef") or "").strip()

        if fact.get("precision") is not None:
            precision_count += 1
        if is_numeric and not nil and not (fact.get("decimals") or "").strip():
            missing_decimals += 1

        if local in ABSTRACT_CONCEPTS:
            abstract_concepts.add(local)
        elif local not in CONCEPT_TYPES:
            unknown_concepts.add(local)
        else:
            concept_type = CONCEPT_TYPES[local]
            if active_regime is not None and local not in TABLE_CONCEPTS[active_regime]:
                wrong_table_concepts.add(local)

            if (concept_type in NUMERIC_TYPES and not is_numeric and not nil) or (
                concept_type not in NUMERIC_TYPES and is_numeric
            ):
                type_mismatches.add(local)

            if not is_numeric:
                escape_val = fact.get("escape")
                if concept_type == TEXT_BLOCK_TYPE:
                    if escape_val not in ("true", "1"):
                        bad_escape.add(local)
                elif escape_val not in ("false", "0"):
                    bad_escape.add(local)

        if not is_numeric and not nil:
            lang = _element_lang(fact)
            if not lang:
                missing_lang += 1
            normalized = " ".join("".join(_fact_text_parts(fact, continuations, set())).split())
            nonnumeric_groups[(local, ctx_ref, lang.lower())].add(normalized)
        elif is_numeric and not nil:
            unit_ref = (fact.get("unitRef") or "").strip()
            val = _parse_numeric_value(fact)
            if val is not None:
                numeric_groups[(local, ctx_ref, unit_ref)].append(
                    (val, (fact.get("decimals") or "").strip())
                )

    if abstract_concepts:
        issues.append(
            "Abstract ESMA taxonomy concept(s) used on facts instead of concrete concepts: "
            + ", ".join(sorted(abstract_concepts)[:10])
            + ("." if len(abstract_concepts) <= 10 else " (and more).")
        )
    if unknown_concepts:
        issues.append(
            "Fact(s) use concept name(s) absent from ESMA MiCA Taxonomy 2025: "
            + ", ".join(sorted(unknown_concepts)[:10])
            + ("." if len(unknown_concepts) <= 10 else " (and more).")
        )
    if wrong_table_concepts and active_regime is not None:
        issues.append(
            f"Fact(s) use ESMA MiCA concept(s) outside {_REGIME_LABELS[active_regime]}: "
            + ", ".join(sorted(wrong_table_concepts)[:10])
            + ("." if len(wrong_table_concepts) <= 10 else " (and more).")
        )
    if type_mismatches:
        issues.append(
            "Fact(s) mismatch iXBRL element and ESMA taxonomy data type (ix:nonFraction vs "
            "ix:nonNumeric): "
            + ", ".join(sorted(type_mismatches)[:10])
            + ("." if len(type_mismatches) <= 10 else " (and more).")
        )
    if precision_count:
        issues.append(
            f"{precision_count} numeric fact(s) use @precision instead of @decimals "
            "(Reporting Manual Guidance 2.2.1: precisionAttributeUsed)."
        )
    if missing_decimals:
        issues.append(
            f"{missing_decimals} non-nil numeric fact(s) lack the required @decimals attribute "
            "(Reporting Manual Guidance 2.2.1)."
        )
    if bad_escape:
        issues.append(
            "Improper @escape attribute on ix:nonNumeric fact(s) (must be 'true' for "
            "textBlockItemType and 'false' otherwise, Guidance 2.2.6 / 2.3.1: "
            "improperApplicationOfEscapeAttribute): "
            + ", ".join(sorted(bad_escape)[:10])
            + ("." if len(bad_escape) <= 10 else " (and more).")
        )
    if missing_lang:
        issues.append(
            f"{missing_lang} non-nil ix:nonNumeric taxonomy fact(s) lack an inherited or element "
            "xml:lang attribute (Reporting Manual Guidance 2.4.2: undefinedLanguageForTextFact)."
        )

    inconsistent_numeric: set[str] = set()
    for (local, _ctx, _unit), entries in numeric_groups.items():
        if len(entries) < 2:
            continue
        base_val, base_dec = entries[0]
        base_half = _decimals_interval_half(base_dec) if base_dec else Decimal(0)
        for other_val, other_dec in entries[1:]:
            other_half = _decimals_interval_half(other_dec) if other_dec else Decimal(0)
            if base_half is not None and other_half is not None:
                if abs(base_val - other_val) > (base_half + other_half):
                    inconsistent_numeric.add(local)
                    break
            elif base_val != other_val:
                inconsistent_numeric.add(local)
                break
    if inconsistent_numeric:
        issues.append(
            "Inconsistent duplicate numeric fact(s) for the same concept, context and unit "
            "(Reporting Manual Guidance 2.2.4: "
            "inconsistentDuplicateNumericFactInInlineXbrlDocument): "
            + ", ".join(sorted(inconsistent_numeric)[:10])
            + ("." if len(inconsistent_numeric) <= 10 else " (and more).")
        )

    inconsistent_nonnumeric = {
        local for (local, _ctx, _lang), values in nonnumeric_groups.items() if len(values) > 1
    }
    if inconsistent_nonnumeric:
        issues.append(
            "Inconsistent duplicate non-numeric fact(s) for the same concept, context and language "
            "(Reporting Manual Guidance 2.2.4: "
            "inconsistentDuplicateNonnumericFactInInlineXbrlDocument): "
            + ", ".join(sorted(inconsistent_nonnumeric)[:10])
            + ("." if len(inconsistent_nonnumeric) <= 10 else " (and more).")
        )
    return issues


def _has_executable_uri(uri: str) -> bool:
    cleaned = re.sub(r"[\x00-\x20]+", "", uri).lower()
    return cleaned.startswith(("javascript:", "vbscript:"))


def _check_img_element(img: etree._Element) -> tuple[bool, bool, bool, bool, bool]:
    """Return `(missing_mime, bad_mime_bytes, unsupported_format, bad_extension, has_exec)` for `<img>`."""
    src = (img.get("src") or "").strip()
    if not src:
        return False, False, False, False, False
    if not src.lower().startswith("data:"):
        suffix = Path(urlparse(src).path).suffix.lower()
        return False, False, bool(suffix and suffix not in _SUPPORTED_IMAGE_SUFFIXES), False, False

    if "," not in src:
        return True, False, False, False, False
    header, payload = src.split(",", 1)
    parts = [p.strip().lower() for p in header[5:].split(";")]
    mime = parts[0] if parts else ""
    if not mime:
        return True, False, False, False, False
    if mime not in _SUPPORTED_IMAGE_MIMES:
        return False, False, True, False, False
    if "base64" not in parts[1:]:
        return False, False, False, False, False

    decoded_raw: bytes
    try:
        b64_text = re.sub(r"\s+", "", unquote(payload))
        decoded_raw = base64.b64decode(b64_text, validate=True)
    except (ValueError, binascii.Error):
        return False, True, False, False, False

    if mime == "image/png":
        return False, not decoded_raw.startswith(b"\x89PNG\r\n\x1a\n"), False, False, False
    if mime == "image/gif":
        return False, not decoded_raw.startswith((b"GIF87a", b"GIF89a")), False, False, False
    if mime == "image/jpeg":
        return False, not decoded_raw.startswith(b"\xff\xd8\xff"), False, False, False

    # image/svg+xml
    svg_text = decoded_raw.decode("utf-8", errors="ignore")
    bad_svg = not _SVG_TAG.search(svg_text)
    has_exec = bool(
        re.search(r"<\s*(?:[a-z0-9_+-]+:)?script\b", svg_text, re.IGNORECASE)
        or re.search(r"\bon[a-z]{3,}\s*=", svg_text, re.IGNORECASE)
        or re.search(r"(?:javascript|vbscript):", svg_text, re.IGNORECASE)
    )
    return False, bad_svg, False, False, has_exec


def _check_restrictions(tree: etree._ElementTree) -> list[str]:
    """Check Reporting Manual Sections 2.3.1, 2.3.2, 2.4.1, 2.4.3 and 2.4.4."""
    issues: list[str] = []
    hidden_refs = _hidden_fact_refs(tree)

    hidden_elements = set(tree.xpath("//ix:hidden", namespaces={"ix": IX_NAMESPACE}))
    hidden_facts = tree.xpath(
        "//ix:hidden//ix:nonNumeric | //ix:hidden//ix:nonFraction",
        namespaces={"ix": IX_NAMESPACE},
    )
    hidden_text_blocks = 0
    unlinked_hidden = 0
    for fact in hidden_facts:
        if _is_nil(fact):
            continue
        ns_uri, local = _qname_parts(fact)
        if ns_uri in KNOWN_MICA_NAMESPACES and CONCEPT_TYPES.get(local) == TEXT_BLOCK_TYPE:
            hidden_text_blocks += 1
        fact_id = (fact.get("id") or "").strip()
        if not fact_id or fact_id not in hidden_refs:
            unlinked_hidden += 1

    if hidden_text_blocks:
        issues.append(
            f"{hidden_text_blocks} non-nil textBlockItemType fact(s) appear inside <ix:hidden> "
            "(Reporting Manual Guidance 2.3.1: transformableElementIncludedInHiddenSection)."
        )
    if unlinked_hidden:
        issues.append(
            f"{unlinked_hidden} non-nil fact(s) inside <ix:hidden> are not linked to visible text "
            "via CSS '-ix-hidden' (Reporting Manual Guidance 2.3.1: "
            "factInHiddenSectionNotInReport)."
        )

    xml_base_attr = f"{{{XML_NAMESPACE}}}base"
    base_used = False
    exec_code = False
    inline_svg = False
    target_used = False
    external_css = False
    missing_mime = False
    bad_mime = False
    unsupported_img = False
    hidden_by_css = 0

    for el in tree.iter():
        if not isinstance(el.tag, str):
            continue
        local = _local_name(el.tag).lower()

        if local == "base" or xml_base_attr in el.attrib or "xml:base" in el.attrib:
            base_used = True
        if local in _EXECUTABLE_TAGS:
            exec_code = True
        if local == "svg":
            inline_svg = True
        if local == "link":
            rel_tokens = set((el.get("rel") or "").lower().split())
            href = (el.get("href") or "").strip()
            if "stylesheet" in rel_tokens and href and not href.lower().startswith("data:"):
                external_css = True
        if local == "img":
            m_mime, b_mime, u_fmt, _b_ext, img_exec = _check_img_element(el)
            missing_mime = missing_mime or m_mime
            bad_mime = bad_mime or b_mime
            unsupported_img = unsupported_img or u_fmt
            exec_code = exec_code or img_exec

        for attr_name, attr_val in el.attrib.items():
            if "{" not in attr_name and _EVENT_ATTR.fullmatch(attr_name):
                exec_code = True
            if attr_name in _URI_ATTRS and _has_executable_uri(attr_val):
                exec_code = True

        if el.tag.startswith(f"{{{IX_NAMESPACE}}}") and el.get("target") is not None:
            target_used = True

    for fact in tree.xpath("//ix:nonNumeric | //ix:nonFraction", namespaces={"ix": IX_NAMESPACE}):
        if any(anc in hidden_elements for anc in fact.iterancestors()):
            continue
        for node in (fact, *fact.iterancestors()):
            style = node.get("style")
            if style and _DISPLAY_NONE_PROP.search(_strip_css_comments(style)):
                hidden_by_css += 1
                break

    if base_used:
        issues.append(
            "Document uses <base> or xml:base, which is prohibited "
            "(Reporting Manual Guidance 2.3.2 / 2.4.1: htmlOrXmlBaseUsed)."
        )
    if exec_code:
        issues.append(
            "Document contains executable code (<script>, <applet>, <object>, <embed>, inline "
            "event handler or javascript:/vbscript: URI) (Reporting Manual Guidance 2.4.1: "
            "executableCodePresent)."
        )
    if inline_svg:
        issues.append(
            "Document embeds an inline <svg> element directly instead of referencing an SVG "
            "through <img> (Reporting Manual Guidance 2.4.1: imageFormatNotSupported)."
        )
    if missing_mime:
        issues.append(
            "An embedded data: <img> omits its MIME type "
            "(Reporting Manual Guidance 2.4.1: MIMETypeNotSpecified)."
        )
    if bad_mime:
        issues.append(
            "An embedded base64 <img> payload does not match its declared MIME type "
            "(Reporting Manual Guidance 2.4.1: incorrectMIMETypeSpecified)."
        )
    if unsupported_img:
        issues.append(
            "Document includes an image outside PNG, GIF, JPEG and SVG formats "
            "(Reporting Manual Guidance 2.4.1: imageFormatNotSupported)."
        )
    if target_used:
        issues.append(
            "An iXBRL element uses the @target attribute; ESMA requires a single default target "
            "document (Reporting Manual Guidance 2.4.3: targetAttributeUsedForMiCAContents)."
        )
    if external_css:
        issues.append(
            "Document references an external stylesheet via <link>; CSS should be embedded inside "
            "the XHTML file (Reporting Manual Guidance 2.4.4: externalCssFile)."
        )
    if hidden_by_css:
        issues.append(
            f"{hidden_by_css} visible iXBRL fact(s) are inside an element styled with "
            "display:none (Reporting Manual Guidance 2.4.4)."
        )
    return issues


def validate_ixbrl(path: Path, whitepaper_type: WhitepaperType | None = None) -> list[str]:
    """Check Inline XBRL, taxonomy vocabulary and Reporting Manual preconditions.

    Never returns an empty list: when all offline checks pass, returns `[COMPLETENESS_NOTE]`
    because ESMA taxonomy formula assertions (existence and value assertions) are not evaluated.
    """
    try:
        tree = etree.parse(str(path), etree.XMLParser(recover=False, huge_tree=True))
    except etree.XMLSyntaxError as exc:
        return [f"XHTML is not well-formed XML: {exc}"]
    except Exception as exc:
        return [f"Failed to parse XHTML file: {exc}"]

    declared = {
        uri for element in tree.iter() if isinstance(element.tag, str) for uri in element.nsmap.values()
    }
    if IX_NAMESPACE not in declared:
        if IX_LEGACY_NAMESPACE in declared:
            return [
                "The file declares Inline XBRL 1.0 (2008 namespace). "
                f"Inline XBRL 1.1 is required: xmlns:ix='{IX_NAMESPACE}'."
            ]
        return [f"Missing Inline XBRL (iXBRL) namespace declaration. Expected xmlns:ix='{IX_NAMESPACE}'."]

    all_facts = tree.xpath("//ix:nonNumeric | //ix:nonFraction", namespaces={"ix": IX_NAMESPACE})
    mica_facts: list[tuple[etree._Element, str]] = []
    unknown_versions: set[str] = set()
    other_namespaces: set[str] = set()
    for fact in all_facts:
        namespace, local = _qname_parts(fact)
        dated = _DATED_MICA_NAMESPACE.fullmatch(namespace)
        if namespace in KNOWN_MICA_NAMESPACES:
            mica_facts.append((fact, local))
        elif dated:
            unknown_versions.add(dated.group(1))
        elif namespace:
            other_namespaces.add(namespace)

    issues: list[str] = []
    if unknown_versions:
        issues.append(
            "Facts are tagged with an ESMA MiCA taxonomy version this linter does not know ("
            + ", ".join(sorted(unknown_versions))
            + f"; it knows {', '.join(KNOWN_MICA_NAMESPACES)}). Check that ESMA has published that version "
            "and validate the file against it."
        )
    if not mica_facts and not unknown_versions:
        issues.append(f"No fact is tagged with an element of the ESMA MiCA taxonomy ({ESMA_MICA_NAMESPACE}).")
    if not mica_facts and other_namespaces:
        issues.append("Facts use other namespaces: " + ", ".join(sorted(other_namespaces)) + ".")

    schema_issues, schema_regime = _check_schema_refs(
        tree, whitepaper_type, len(mica_facts), unknown_versions
    )
    issues.extend(schema_issues)
    issues.extend(_check_contexts(tree, all_facts))
    active_regime = whitepaper_type if whitepaper_type is not None else schema_regime
    issues.extend(_check_facts(tree, mica_facts, active_regime))
    issues.extend(_check_restrictions(tree))

    issues.append(COMPLETENESS_NOTE)
    return issues
