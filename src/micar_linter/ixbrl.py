"""Inline XBRL and ESMA Reporting Manual format checks.

Art. 2 of Implementing Regulation (EU) 2024/2984 requires a single XHTML file whose
fields are marked up in Inline XBRL 1.1 with the elements of ESMA's MiCA taxonomy.
This module checks format preconditions, closed-taxonomy vocabulary and table entry
points from ESMA's MiCA White Papers Taxonomy 2025, and the offline machine-checkable
rules of ESMA's MiCA Reporting Manual v1.0 (ESMA65-55014868-14829, July 2025).
Existence and value assertions of the taxonomy's formula linkbase are not evaluated
here, so a file never passes on this check alone.

Source of the Guidance numbers and violation codes cited below: the Reporting Manual v1.0
in English, https://www.esma.europa.eu/sites/default/files/2025-08/mica_taxonomy_reporting_manual_v1.0.pdf
(SHA-256 f812adae55255c34875dc8a8ce8ead76ecfe6e0280d415f602971619de678f8b), read on 2026-12-03.
ESMA's document page https://www.esma.europa.eu/document/mica-taxonomy-2025 linked it that day.

Every walk over the document is iterative and visits each element a bounded number of times, at any
depth. The text of each fact is built once, but a fact nested in another holds its own copy of the inner
text (_FactTexts), so facts nested around a long text cost time and memory in proportion to the nesting
depth times the length of that text. A value the checks cannot compute is reported as an issue instead of
ending the run.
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
    TEXT_FACT_TYPES,
)
from micar_linter.whitepaper import WhitepaperType

# Inline XBRL 1.1. The 1.0 namespace (2008) does not satisfy Art. 2(1).
IX_NAMESPACE = "http://www.xbrl.org/2013/inlineXBRL"
IX_LEGACY_NAMESPACE = "http://www.xbrl.org/2008/inlineXBRL"
# targetNamespace of mica_cor.xsd in ESMA's "MiCA White Papers Taxonomy 2025",
# the only taxonomy version published when this was checked on 2026-10-09. In the package
# published on 5 August 2025 (mica_taxonomy_2025.zip, read on 2026-10-31) mica_cor.xsd declares
# every fact concept (719 xbrli:item elements); the entry-point schemas of Tables 2 to 4
# (targetNamespaces .../mica/table2, table3, table4) and mica_all.xsd (.../mica/all) declare no
# element and import the core, so a fact named in an entry-point namespace is no taxonomy fact.
# Read again on 2026-12-03 in the package whose address and SHA-256 mica_taxonomy.py records: the
# counts and namespaces are the same, the three entry points import mica_cor.xsd, and mica_all.xsd
# imports the three entry points.
ESMA_MICA_NAMESPACE = "https://www.esma.europa.eu/taxonomy/2025-03-31/mica/"
# The taxonomy versions this module knows. On 2026-11-10 the ESMA MiCA page and the document page of the
# 2025 taxonomy still linked mica_taxonomy_2025.zip only, so 2025-03-31 was the newest version.
KNOWN_MICA_NAMESPACES = (ESMA_MICA_NAMESPACE,)
# Section 3.5.1 of ESMA's taxonomy documentation (ESMA65-955014868-14829, July 2025): "Taxonomy releases
# will be distinguished using a date component on the root folder and in the taxonomy namespace". A fact in
# a namespace of that shape with another date is tagged with a release this module has not read; it is
# named as such instead of as an untagged file, and the gate still does not pass. The documentation v1.0
# was read again on 2026-12-03 in English at
# https://www.esma.europa.eu/sites/default/files/2025-08/mica_taxonomy_2025_documentation_v1.0.pdf
# (SHA-256 8a6d9636f248c1402833d84d78ca66751c06ae89c74146c74c8a916201e5ec9f). The Reporting Manual
# carries the number ESMA65-55014868-14829, and the documentation carries ESMA65-955014868-14829.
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

_FACT_TAGS = frozenset({f"{{{IX_NAMESPACE}}}nonNumeric", f"{{{IX_NAMESPACE}}}nonFraction"})
_HIDDEN_TAG = f"{{{IX_NAMESPACE}}}hidden"
_NON_FRACTION_TAG = f"{{{IX_NAMESPACE}}}nonFraction"
_EXCLUDE_TAG = f"{{{IX_NAMESPACE}}}exclude"
_CONTINUATION_TAG = f"{{{IX_NAMESPACE}}}continuation"
_XML_LANG = f"{{{XML_NAMESPACE}}}lang"
# The largest absolute @scale or @decimals value the duplicate comparison computes with. A fact with a
# larger one is named in an issue and left out of the comparison, so no exponent can overflow the decimal
# arithmetic and end the run.
_EXPONENT_LIMIT = 1000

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


def _walk(tree: etree._ElementTree) -> list[tuple[etree._Element, bool, bool, str]]:
    """Every element in document order, each with three values carried down from its ancestors.

    The values are whether the element is ix:hidden or inside it, whether it or an ancestor is styled
    display:none, and its own or inherited xml:lang ("" when none is set). The walk is iterative and
    reads each element's attributes once, so its cost grows with the number of elements, at any depth.
    """
    nodes: list[tuple[etree._Element, bool, bool, str]] = []
    stack: list[tuple[etree._Element, bool, bool, str]] = [(tree.getroot(), False, False, "")]
    while stack:
        element, hidden, styled_none, lang = stack.pop()
        hidden = hidden or element.tag == _HIDDEN_TAG
        if not styled_none:
            style = element.get("style")
            styled_none = bool(style) and bool(_DISPLAY_NONE_PROP.search(_strip_css_comments(style)))
        if _XML_LANG in element.attrib:
            lang = (element.get(_XML_LANG) or "").strip()
        nodes.append((element, hidden, styled_none, lang))
        children = element.iterchildren(etree.Element, reversed=True)
        stack.extend([(child, hidden, styled_none, lang) for child in children])
    return nodes


class _FactTexts:
    """The raw text of each fact, without its ix:exclude content, each element read once.

    Facts are read in reverse document order, so a fact nested in another is read first and the outer
    fact takes its text instead of reading its subtree again. Each ix:continuation is read for the first
    fact whose chain reaches it. A later fact whose chain reaches the same continuation is marked, and its
    caller leaves it out of the duplicate comparison, so a crafted file cannot multiply the work.
    """

    def __init__(self, facts: list[etree._Element], continuations: dict[str, etree._Element]) -> None:
        self._continuations = continuations
        self._own: dict[etree._Element, str] = {}
        self._claimed: set[str] = set()
        for fact in reversed(facts):
            self._own[fact] = self._read(fact)

    def own(self, fact: etree._Element) -> str:
        """The text inside the fact element itself."""
        return self._own[fact]

    def with_continuations(self, fact: etree._Element) -> tuple[str, bool]:
        """The text of the fact followed by the text of its ix:continuation chain, and whether the chain
        reaches a continuation that an earlier fact's chain already took (the text then stops there).

        Only a continuation that exists is claimed, so two facts whose continuedAt names the same missing
        id stay in the duplicate comparison with their own text."""
        parts = [self._own[fact]]
        taken: set[str] = set()
        cont_id = (fact.get("continuedAt") or "").strip()
        while cont_id and cont_id not in taken:
            cont = self._continuations.get(cont_id)
            if cont is None:
                break
            if cont_id in self._claimed:
                return "".join(parts), True
            taken.add(cont_id)
            parts.append(self._read(cont))
            cont_id = (cont.get("continuedAt") or "").strip()
        self._claimed |= taken
        return "".join(parts), False

    def _read(self, root: etree._Element) -> str:
        parts: list[str] = []
        stack: list[etree._Element | str] = [root]
        while stack:
            item = stack.pop()
            if isinstance(item, str):
                parts.append(item)
                continue
            if item.tag == _EXCLUDE_TAG:
                continue
            if item is not root and item in self._own:
                parts.append(self._own[item])
                continue
            if item.text:
                parts.append(item.text)
            pending: list[etree._Element | str] = []
            # A comment or processing instruction contributes no text of its own, but the text after it (its
            # tail) belongs to the fact, so "A<!-- c -->B" reads as "AB", as xhtml_parser._text_flow reads it.
            for child in item:
                if isinstance(child.tag, str):
                    pending.append(child)
                if child.tail:
                    pending.append(child.tail)
            stack.extend(reversed(pending))
        return "".join(parts)


class _OutOfRange(ArithmeticError):
    """A @scale or @decimals value beyond _EXPONENT_LIMIT in absolute value."""


def _parse_numeric_value(element: etree._Element, text: str) -> Decimal | None:
    """Numeric value of an `ix:nonFraction` taking `@format`, `@sign` and `@scale` into account.

    None when the text or `@scale` is no number. Raises ArithmeticError (`_OutOfRange` among them) when
    `@scale` is beyond the limit or the value cannot be computed.
    """
    fmt = (element.get("format") or "").strip().lower()
    fmt_local = fmt.rsplit(":", 1)[-1]
    if "zerodash" in fmt_local:
        value = Decimal(0)
    else:
        raw = re.sub(r"[\s\u00a0\u202f]", "", text)
        if not raw:
            return None
        cleaned = raw.replace(".", "").replace(",", ".") if "comma" in fmt_local else raw.replace(",", "")
        try:
            value = Decimal(cleaned)
        except InvalidOperation:
            return None
        if not value.is_finite():
            return None
    if (element.get("sign") or "").strip() == "-":
        value = -value
    scale_raw = (element.get("scale") or "").strip()
    if scale_raw:
        try:
            scale = int(scale_raw)
        except ValueError:
            return None
        if abs(scale) > _EXPONENT_LIMIT:
            raise _OutOfRange(scale_raw)
        value *= Decimal(10) ** scale
    return value


def _decimals_interval_half(decimals_raw: str) -> Decimal | None:
    """Half the rounding interval implied by `@decimals`, 0 for INF, or None when invalid.

    Raises `_OutOfRange` when the value is beyond the limit.
    """
    cleaned = decimals_raw.strip()
    if cleaned.upper() == "INF":
        return Decimal(0)
    try:
        dec = int(cleaned)
    except ValueError:
        return None
    if abs(dec) > _EXPONENT_LIMIT:
        raise _OutOfRange(cleaned)
    return Decimal("0.5") * (Decimal(10) ** (-dec))


def _strip_css_comments(text: str) -> str:
    """The text without CSS comments, in one pass.

    A comment runs from "/*" to the next "*/". An unclosed "/*" and the text after it stay in place, so a
    property written after it still counts.
    """
    parts: list[str] = []
    pos = 0
    while True:
        start = text.find("/*", pos)
        if start < 0:
            parts.append(text[pos:])
            break
        end = text.find("*/", start + 2)
        if end < 0:
            parts.append(text[pos:])
            break
        parts.append(text[pos:start])
        pos = end + 2
    return "".join(parts)


def _ix_hidden_refs(css: str) -> set[str]:
    """Fact IDs that a `-ix-hidden` property in this CSS text links into the human-readable layer."""
    refs: set[str] = set()
    for match in _IX_HIDDEN_PROP.finditer(_strip_css_comments(css)):
        ref = match.group(1).strip("'\"")
        if ref:
            refs.add(ref)
    return refs


def _check_schema_refs(
    tree: etree._ElementTree,
    whitepaper_type: WhitepaperType | None,
    taxonomy_facts: int,
    unknown_versions: set[str],
    worded_type: WhitepaperType | None = None,
) -> tuple[list[str], WhitepaperType | None]:
    """Validate `ix:header/ix:references/link:schemaRef` and infer the table regime the file names.

    `whitepaper_type` is a stated or declared regime, and `worded_type` one read only from the wording of
    the draft (see `validate_ixbrl`).
    """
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

    # A regime read from the wording yields to the one entry point the file names.
    expected_regime = whitepaper_type
    if expected_regime is None and inferred_regime is None:
        expected_regime = worded_type
    if expected_regime is not None and hrefs:
        expected = ENTRY_POINT_HREFS[expected_regime]
        if expected not in hrefs:
            issues.append(
                f"Expected schemaRef '{expected}' for {_REGIME_LABELS[expected_regime]}, "
                f"found {', '.join(hrefs)}."
            )
    if (
        whitepaper_type is None
        and worded_type is not None
        and inferred_regime is not None
        and inferred_regime is not worded_type
    ):
        issues.append(
            f"The schemaRef names the entry point of {_REGIME_LABELS[inferred_regime]}, while the regime "
            "taken from the wording of the draft (Table 2 when the wording names no asset-referenced or "
            f"e-money token) is {_REGIME_LABELS[worded_type]} and the content checks ran under that regime. "
            "The taxonomy checks here follow the entry point. Check which regime applies, and state it or "
            "declare it in the type field of the template."
        )

    return issues, inferred_regime


def _check_contexts(
    tree: etree._ElementTree,
    all_facts: list[etree._Element],
) -> list[str]:
    """Check Reporting Manual Guidance 1.3.1 and 2.1.1 to 2.1.4 on `xbrli:context` and `@contextRef`."""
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
    if explicit_dim_used:
        issues.append(
            "Context xbrli:scenario uses an explicit dimension (xbrldi:explicitMember); the ESMA MiCA "
            "taxonomy applies no explicit dimensions (Reporting Manual Guidance 1.3.1)."
        )
    if non_dim_scenario:
        issues.append(
            "Context xbrli:scenario contains content that the XBRL Dimensions specification does not define "
            "(Reporting Manual Guidance 2.1.3: scenarioContainsNonDimensionalContent)."
        )
    return issues


def _check_facts(
    mica_facts: list[tuple[etree._Element, str]],
    active_regime: WhitepaperType | None,
    langs: dict[etree._Element, str],
    texts: _FactTexts,
    *,
    report_lang: str = "",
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
    uncomputable: set[str] = set()
    shared_chain: set[str] = set()
    report_primary = report_lang.lower().split("-", 1)[0] if report_lang else ""
    text_fact_langs: dict[tuple[str, str], set[str]] = defaultdict(set)

    # Collect across all known MiCA facts for duplicate detection.
    numeric_groups: dict[tuple[str, str, str], list[tuple[Decimal, Decimal | None]]] = defaultdict(list)
    nonnumeric_groups: dict[tuple[str, str, str], set[str]] = defaultdict(set)

    for fact, local in mica_facts:
        is_numeric = fact.tag == _NON_FRACTION_TAG
        nil = _is_nil(fact)
        ctx_ref = (fact.get("contextRef") or "").strip()
        concept_type = CONCEPT_TYPES.get(local)

        if fact.get("precision") is not None:
            precision_count += 1
        if is_numeric and not nil and not (fact.get("decimals") or "").strip():
            missing_decimals += 1

        if local in ABSTRACT_CONCEPTS:
            abstract_concepts.add(local)
        elif concept_type is None:
            unknown_concepts.add(local)
        else:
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
            lang = langs.get(fact, "")
            # Guidance 2.4.2 asks xml:lang of text facts only, and only a text fact has a language
            # (TEXT_FACT_TYPES). A concept outside the taxonomy keeps its language in the duplicate key.
            is_text_fact = concept_type in TEXT_FACT_TYPES
            if is_text_fact:
                if not lang:
                    missing_lang += 1
                else:
                    text_fact_langs[(local, ctx_ref)].add(lang.lower().split("-", 1)[0])
            key_lang = lang.lower() if is_text_fact or concept_type is None else ""
            text, shared = texts.with_continuations(fact)
            if shared:
                shared_chain.add(local)
            else:
                nonnumeric_groups[(local, ctx_ref, key_lang)].add(" ".join(text.split()))
        elif is_numeric and not nil:
            unit_ref = (fact.get("unitRef") or "").strip()
            decimals_raw = (fact.get("decimals") or "").strip()
            try:
                val = _parse_numeric_value(fact, texts.own(fact))
                half = _decimals_interval_half(decimals_raw) if decimals_raw else Decimal(0)
            except ArithmeticError:
                uncomputable.add(local)
                continue
            if val is not None:
                numeric_groups[(local, ctx_ref, unit_ref)].append((val, half))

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
            "textBlockItemType and 'false' otherwise, Reporting Manual Guidance 2.2.6: "
            "improperApplicationOfEscapeAttribute): "
            + ", ".join(sorted(bad_escape)[:10])
            + ("." if len(bad_escape) <= 10 else " (and more).")
        )
    if missing_lang:
        issues.append(
            f"{missing_lang} non-nil text fact(s) (string, text block or LEI concepts) lack an inherited or "
            "element xml:lang attribute (Reporting Manual Guidance 2.4.2: undefinedLanguageForTextFact)."
        )
    if report_primary:
        foreign_only = {
            local
            for (local, _ctx), fact_langs in text_fact_langs.items()
            if report_primary not in fact_langs
        }
        if foreign_only:
            issues.append(
                "Text fact(s) are tagged only in a language other than the report language "
                f"('{report_lang}') (Reporting Manual Guidance 2.4.2: "
                "taggedTextFactOnlyInLanguagesOtherThanLanguageOfAReport): "
                + ", ".join(sorted(foreign_only)[:10])
                + ("." if len(foreign_only) <= 10 else " (and more).")
            )

    inconsistent_numeric: set[str] = set()
    for (local, _ctx, _unit), entries in numeric_groups.items():
        if len(entries) < 2:
            continue
        base_val, base_half = entries[0]
        for other_val, other_half in entries[1:]:
            try:
                if base_half is not None and other_half is not None:
                    differs = abs(base_val - other_val) > (base_half + other_half)
                else:
                    differs = base_val != other_val
            except ArithmeticError:
                uncomputable.add(local)
                break
            if differs:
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
    if uncomputable:
        issues.append(
            "Numeric fact(s) left out of the duplicate comparison, because their @scale or @decimals is "
            f"beyond {_EXPONENT_LIMIT} in absolute value or their value is too large to compute: "
            + ", ".join(sorted(uncomputable)[:10])
            + ("." if len(uncomputable) <= 10 else " (and more).")
        )

    if shared_chain:
        issues.append(
            "Non-numeric fact(s) left out of the duplicate comparison, because their continuedAt chain "
            "reaches an ix:continuation that an earlier fact's chain already continues: "
            + ", ".join(sorted(shared_chain)[:10])
            + ("." if len(shared_chain) <= 10 else " (and more).")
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


def _check_image_bytes(kind: str, raw: bytes) -> tuple[bool, bool]:
    """Return `(mismatch, has_executable_svg)` for PNG/GIF/JPEG/SVG bytes against MIME or suffix."""
    if kind in ("image/png", ".png"):
        return not raw.startswith(b"\x89PNG\r\n\x1a\n"), False
    if kind in ("image/gif", ".gif"):
        return not raw.startswith((b"GIF87a", b"GIF89a")), False
    if kind in ("image/jpeg", ".jpg", ".jpeg"):
        return not raw.startswith(b"\xff\xd8\xff"), False
    svg_text = raw.decode("utf-8", errors="ignore")
    bad_svg = not _SVG_TAG.search(svg_text)
    has_exec = bool(
        re.search(r"<\s*(?:[a-z0-9_+-]+:)?script\b", svg_text, re.IGNORECASE)
        or re.search(r"\bon[a-z]{3,}\s*=", svg_text, re.IGNORECASE)
        or re.search(r"(?:javascript|vbscript):", svg_text, re.IGNORECASE)
    )
    return bad_svg, has_exec


def _check_img_element(
    img: etree._Element,
    *,
    base_dir: Path | None = None,
) -> tuple[bool, bool, bool, bool, bool]:
    """Return `(missing_mime, bad_mime_bytes, unsupported_format, bad_extension, has_exec)` for `<img>`."""
    src = (img.get("src") or "").strip()
    if not src:
        return False, False, False, False, False
    if not src.lower().startswith("data:"):
        try:
            parsed = urlparse(src)
            url_path = parsed.path
            scheme = parsed.scheme
            netloc = parsed.netloc
        except ValueError:
            # urlparse rejects some addresses, such as an unclosed IPv6 host. The part before "?" or "#"
            # stands in for the path.
            url_path = re.split(r"[?#]", src, maxsplit=1)[0]
            scheme = ""
            netloc = ""
        decoded_path = unquote(url_path)
        suffix = Path(decoded_path).suffix.lower()
        if suffix and suffix not in _SUPPORTED_IMAGE_SUFFIXES:
            return False, False, True, False, False
        if (
            suffix in _SUPPORTED_IMAGE_SUFFIXES
            and base_dir is not None
            and not scheme
            and not netloc
            and decoded_path
            and not decoded_path.startswith(("/", "\\"))
            and not Path(decoded_path).is_absolute()
        ):
            base_resolved = base_dir.resolve()
            try:
                candidate = (base_resolved / decoded_path).resolve()
            except (OSError, ValueError):
                return False, False, False, False, False
            if candidate.is_relative_to(base_resolved) and candidate.is_file():
                try:
                    with candidate.open("rb") as fh:
                        raw = fh.read(524288 if suffix == ".svg" else 32)
                except OSError:
                    return False, False, False, False, False
                bad_ext, has_exec = _check_image_bytes(suffix, raw)
                return False, False, False, bad_ext, has_exec
        return False, False, False, False, False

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

    bad_mime, has_exec = _check_image_bytes(mime, decoded_raw)
    return False, bad_mime, False, False, has_exec


def _check_restrictions(
    nodes: list[tuple[etree._Element, bool, bool, str]],
    *,
    base_dir: Path | None = None,
) -> list[str]:
    """Check Reporting Manual Guidance 2.3.1, 2.3.2, 2.4.1, 2.4.3 and 2.4.4 in one pass over `_walk`."""
    issues: list[str] = []
    hidden_refs: set[str] = set()
    hidden_facts: list[etree._Element] = []
    xml_base_attr = f"{{{XML_NAMESPACE}}}base"
    base_used = False
    exec_code = False
    inline_svg = False
    target_used = False
    external_css = False
    missing_mime = False
    bad_mime = False
    unsupported_img = False
    bad_ext = False
    hidden_by_css = 0

    for el, in_hidden, styled_none, _lang in nodes:
        local = _local_name(el.tag).lower()

        # Elements inside ix:hidden cannot link a fact into the visible report.
        if not in_hidden:
            style_attr = el.get("style")
            if style_attr:
                hidden_refs |= _ix_hidden_refs(style_attr)
            if local == "style" and el.text:
                hidden_refs |= _ix_hidden_refs(el.text)
        if el.tag in _FACT_TAGS:
            if in_hidden:
                hidden_facts.append(el)
            elif styled_none:
                hidden_by_css += 1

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
            m_mime, b_mime, u_fmt, b_ext, img_exec = _check_img_element(el, base_dir=base_dir)
            missing_mime = missing_mime or m_mime
            bad_mime = bad_mime or b_mime
            unsupported_img = unsupported_img or u_fmt
            bad_ext = bad_ext or b_ext
            exec_code = exec_code or img_exec

        for attr_name, attr_val in el.attrib.items():
            if "{" not in attr_name and _EVENT_ATTR.fullmatch(attr_name):
                exec_code = True
            if attr_name in _URI_ATTRS and _has_executable_uri(attr_val):
                exec_code = True

        if el.tag.startswith(f"{{{IX_NAMESPACE}}}") and el.get("target") is not None:
            target_used = True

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

    if base_used:
        issues.append(
            "Document uses <base> or xml:base, which is prohibited "
            "(Reporting Manual Guidance 2.3.2: htmlOrXmlBaseUsed)."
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
    if bad_ext:
        issues.append(
            "A referenced image file's content does not match its file extension "
            "(Reporting Manual Guidance 2.4.1: imageDoesNotMatchItsFileExtension)."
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


def _report_language(tree: etree._ElementTree) -> str:
    """Return the document's primary language (`xml:lang` on root, else consistent `ix:references`)."""
    root_lang = (tree.getroot().get(_XML_LANG) or "").strip()
    if root_lang:
        return root_lang
    ref_langs: list[str] = []
    for el in tree.xpath("//ix:header/ix:references", namespaces={"ix": IX_NAMESPACE}):
        lang = (el.get(_XML_LANG) or "").strip()
        if lang:
            ref_langs.append(lang)
    if ref_langs:
        primaries = {val.lower().split("-", 1)[0] for val in ref_langs}
        if len(primaries) == 1:
            return ref_langs[0]
    return ""


def validate_ixbrl(
    path: Path,
    whitepaper_type: WhitepaperType | None = None,
    *,
    worded_type: WhitepaperType | None = None,
) -> list[str]:
    """Check Inline XBRL, taxonomy vocabulary and Reporting Manual preconditions.

    Never returns an empty list: when all offline checks pass, returns `[COMPLETENESS_NOTE]`
    because ESMA taxonomy formula assertions (existence and value assertions) are not evaluated.

    `whitepaper_type` is a regime that was stated or that the draft declares in its type field (ADR 0011);
    the table checks run under it. A caller whose regime came from the wording of the draft alone passes
    None and that regime as `worded_type`: the table checks then follow the one table entry point the
    schemaRef names, and an issue names any disagreement with the wording. Where the schemaRef names no
    single entry point, they run under `worded_type`.
    """
    try:
        tree = etree.parse(str(path), etree.XMLParser(recover=False, huge_tree=True))
    except etree.XMLSyntaxError as exc:
        return [f"XHTML is not well-formed XML: {exc}"]
    except Exception as exc:
        return [f"Failed to parse XHTML file: {exc}"]

    # Most files declare the namespaces on the root element; the others are read element by element.
    declared = set(tree.getroot().nsmap.values())
    if IX_NAMESPACE not in declared:
        declared = {uri for element in tree.iter(etree.Element) for uri in element.nsmap.values()}
    if IX_NAMESPACE not in declared:
        if IX_LEGACY_NAMESPACE in declared:
            return [
                "The file declares Inline XBRL 1.0 (2008 namespace). "
                f"Inline XBRL 1.1 is required: xmlns:ix='{IX_NAMESPACE}'."
            ]
        return [f"Missing Inline XBRL (iXBRL) namespace declaration. Expected xmlns:ix='{IX_NAMESPACE}'."]

    nodes = _walk(tree)
    all_facts = [el for el, _hidden, _none, _lang in nodes if el.tag in _FACT_TAGS]
    langs = {el: lang for el, _hidden, _none, lang in nodes if el.tag in _FACT_TAGS}
    continuations = {
        el.get("id"): el
        for el, _hidden, _none, _lang in nodes
        if el.tag == _CONTINUATION_TAG and el.get("id")
    }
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
        tree, whitepaper_type, len(mica_facts), unknown_versions, worded_type
    )
    issues.extend(schema_issues)
    issues.extend(_check_contexts(tree, all_facts))
    active_regime = whitepaper_type or schema_regime or worded_type
    report_lang = _report_language(tree)
    issues.extend(
        _check_facts(
            mica_facts,
            active_regime,
            langs,
            _FactTexts(all_facts, continuations),
            report_lang=report_lang,
        )
    )
    issues.extend(_check_restrictions(nodes, base_dir=path.resolve().parent))

    issues.append(COMPLETENESS_NOTE)
    return issues
