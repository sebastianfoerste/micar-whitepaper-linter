"""The tagged facts of an Inline XBRL white paper, read for ITS.TAG_TEXT_CONSISTENCY (ADR 0015).

The XHTML loader calls read_tagged_facts for a numbered-field draft that is no saved viewer page and keeps the
result under the reserved metadata key ``tagged_facts``; tag_text.py compares it with the field answers. The
file is parsed as XML, as validate_ixbrl parses it, so the ix: elements keep their namespace. The text a
reader sees of a fact is joined as xhtml_parser joins the text of the fields (spacer gaps marked, text run on
across inline elements), so the two compare alike. The value of a fact follows the Inline XBRL 1.1 rules that
ixbrl.py applies: ix:exclude left out, ix:continuation followed, @format, @sign and @scale applied. A format
this module does not read (other than the fixed values, the numeric date formats and the month-name formats in
English and German) leaves the value unread, and the comparison then skips it.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from lxml import etree

from micar_linter.ixbrl import (
    KNOWN_MICA_NAMESPACES,
    _FactTexts,
    _is_nil,
    _parse_numeric_value,
    _qname_parts,
    _walk,
)
from micar_linter.mica_taxonomy import (
    CONCEPT_FIELDS,
    CONCEPT_TYPES,
    COUNTRY_NAMESPACE,
    CURRENCY_NAMESPACE,
    ENTRY_POINT_BY_HREF,
    ENUMERATION_CODES,
    NUMERIC_TYPES,
    TABLE_CONCEPTS,
    TEXT_FACT_TYPES,
)
from micar_linter.tag_text import BOOLEAN, DATE, ENUMERATION, LEI, NUMBER, TEXT, TaggedFact
from micar_linter.whitepaper import WhitepaperType
from micar_linter.xhtml_parser import element_text, mark_spacer_gaps

_IX = "http://www.xbrl.org/2013/inlineXBRL"
_FACT_TAGS = (f"{{{_IX}}}nonNumeric", f"{{{_IX}}}nonFraction")
_NON_FRACTION = f"{{{_IX}}}nonFraction"
_CONTINUATION = f"{{{_IX}}}continuation"
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_NUMERIC_DATE = re.compile(r"^date-(day|month|year)-(day|month|year)-(day|month|year)$")
_MONTH_NAME_DATE = re.compile(
    r"^date-(day-monthname-year|monthname-day-year|year-monthname-day)(?:-(?:en|de))?$"
)
_MONTHS = {
    name: number
    for number, names in enumerate(
        (
            ("january", "jan", "januar", "jänner", "jaenner"),
            ("february", "feb", "februar"),
            ("march", "mar", "märz", "maerz", "mär", "mrz"),
            ("april", "apr"),
            ("may", "mai"),
            ("june", "jun", "juni"),
            ("july", "jul", "juli"),
            ("august", "aug"),
            ("september", "sep", "sept"),
            ("october", "oct", "oktober", "okt"),
            ("november", "nov"),
            ("december", "dec", "dezember", "dez"),
        ),
        start=1,
    )
    for name in names
}


def _kind(concept_type: str) -> str:
    if concept_type == "lei:leiItemType":
        return LEI
    if concept_type in TEXT_FACT_TYPES:
        return TEXT
    if concept_type == "xbrli:booleanItemType":
        return BOOLEAN
    if concept_type == "xbrli:dateItemType":
        return DATE
    if concept_type.startswith("enum2:"):
        return ENUMERATION
    if concept_type in NUMERIC_TYPES:
        return NUMBER
    return TEXT


def _format(element: etree._Element) -> str:
    """The local name of the fact's @format, in lower case ("" without one)."""
    return (element.get("format") or "").strip().rpartition(":")[2].lower()


def _iso(year: int, month: int, day: int) -> str | None:
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def date_value(fmt: str, text: str) -> str | None:
    """The ISO date a date fact reports, or None where its format or text cannot be read."""
    text = " ".join(text.split())
    if not fmt:
        if _ISO_DATE.match(text) and _iso(*map(int, text.split("-"))):
            return text
        # A display date written DD.MM.YYYY, day first, as European drafts print it.
        if numeric := re.fullmatch(r"(\d{1,2})[./-](\d{1,2})[./-]((?:19|20)\d{2})", text):
            day, month, year = map(int, numeric.groups())
            return _iso(year, month, day) or _iso(year, day, month)
        return None
    if numeric := _NUMERIC_DATE.match(fmt):
        parts = re.findall(r"\d+", text)
        order = numeric.groups()
        if len(parts) != 3 or len(set(order)) != 3:
            return None
        found = dict(zip(order, map(int, parts), strict=True))
        if len(parts[order.index("year")]) != 4:
            return None
        return _iso(found["year"], found["month"], found["day"])
    if named := _MONTH_NAME_DATE.match(fmt):
        words = re.findall(r"[^\W\d_]+\.?|\d+", text.casefold())
        month = next((_MONTHS.get(word.rstrip(".")) for word in words if not word.isdigit()), None)
        numbers = [word for word in words if word.isdigit()]
        if month is None or len(numbers) != 2:
            return None
        day, year = reversed(numbers) if named.group(1) == "year-monthname-day" else numbers
        return _iso(int(year), month, int(day)) if len(year) == 4 else None
    return None


def boolean_value(fmt: str, text: str) -> str | None:
    """ "true" or "false" as a boolean fact reports it, or None where its format or text cannot be read."""
    if fmt in ("fixed-true", "fixed-false"):
        return fmt.removeprefix("fixed-")
    if fmt:
        return None
    plain = text.strip().lower()
    return {"true": "true", "1": "true", "false": "false", "0": "false"}.get(plain)


def enumeration_value(text: str) -> str | None:
    """The template codes of the members an enumeration fact names, sorted and separated by spaces, or None
    where a member has no code this linter knows."""
    codes = set()
    for item in text.split():
        namespace, _, local = item.rpartition("#")
        if namespace in KNOWN_MICA_NAMESPACES:
            code = ENUMERATION_CODES.get(local)
        elif namespace == COUNTRY_NAMESPACE and re.fullmatch(r"[A-Z]{2}", local):
            code = "GR" if local == "EL" else local
        elif namespace == CURRENCY_NAMESPACE and re.fullmatch(r"[A-Z]{3}", local):
            code = local
        else:
            code = None
        if code is None:
            return None
        codes.add(code)
    return " ".join(sorted(codes)) or None


def _parse(source: Path | bytes) -> etree._ElementTree:
    parser = etree.XMLParser(recover=False, huge_tree=True, resolve_entities=False, no_network=True)
    if isinstance(source, bytes):
        return etree.ElementTree(etree.fromstring(source, parser))
    return etree.parse(str(source), parser)


def read_tagged_facts(source: Path | bytes, regime: WhitepaperType) -> tuple[TaggedFact, ...]:
    """The facts of the file whose concept belongs to the regime's table, in document order. Raises ValueError
    where the file is not well-formed XML (validate_ixbrl reports that)."""
    try:
        tree = _parse(source)
    except etree.XMLSyntaxError as exc:
        raise ValueError("the file is not well-formed XML") from exc
    mark_spacer_gaps(tree.getroot())
    nodes = _walk(tree)
    facts = [element for element, _hidden, _none, _lang in nodes if element.tag in _FACT_TAGS]
    unseen = {element for element, hidden, styled_none, _lang in nodes if hidden or styled_none}
    continuations = {
        element.get("id"): element
        for element, _hidden, _none, _lang in nodes
        if element.tag == _CONTINUATION and element.get("id")
    }
    texts = _FactTexts(facts, continuations)
    concepts = TABLE_CONCEPTS[regime]
    read = []
    for fact in facts:
        namespace, concept = _qname_parts(fact)
        if namespace not in KNOWN_MICA_NAMESPACES or concept not in concepts:
            continue
        kind = _kind(CONCEPT_TYPES[concept])
        hidden = fact in unseen
        chain = [fact]
        seen: set[str] = set()
        cont_id = (fact.get("continuedAt") or "").strip()
        while cont_id and cont_id not in seen and cont_id in continuations:
            seen.add(cont_id)
            chain.append(continuations[cont_id])
            cont_id = (continuations[cont_id].get("continuedAt") or "").strip()
        shown = "" if hidden else element_text(*chain)
        if _is_nil(fact):
            read.append(TaggedFact(concept, CONCEPT_FIELDS[concept], kind, None, shown, hidden, nil=True))
            continue
        text, _shared = texts.with_continuations(fact)
        fmt = _format(fact)
        value: str | None
        scale = 0
        negative = (fact.get("sign") or "").strip() == "-"
        if kind == NUMBER and fact.tag == _NON_FRACTION:
            try:
                number = _parse_numeric_value(fact, texts.own(fact))
            except ArithmeticError:
                number = None
            value = None if number is None else format(number.normalize(), "f")
            scale_raw = (fact.get("scale") or "").strip()
            scale = int(scale_raw) if re.fullmatch(r"-?\d{1,4}", scale_raw) else 0
        elif kind in (TEXT, LEI):
            value = " ".join(text.split())
            value = value.upper() if kind == LEI else value
        elif kind == BOOLEAN:
            value = boolean_value(fmt, text)
        elif kind == DATE:
            value = date_value(fmt, text)
        elif kind == ENUMERATION:
            value = enumeration_value(text)
        else:
            value = None
        read.append(
            TaggedFact(concept, CONCEPT_FIELDS[concept], kind, value, shown, hidden, False, scale, negative)
        )
    return tuple(read)


# The type-of-white-paper concept of each table, and the member each table's one code uses.
_TYPE_CONCEPTS = {
    "OtherTokenTypeOfWhitePaper": WhitepaperType.OTHER,
    "AssetreferencedTokenTypeOfWhitePaper": WhitepaperType.ART,
    "EmoneyTokenTypeOfWhitePaper": WhitepaperType.EMT,
}
_REGIME_OF_TYPE_CODE = {"OTHR": WhitepaperType.OTHER, "ARTW": WhitepaperType.ART, "EMTW": WhitepaperType.EMT}
_LINK = "http://www.xbrl.org/2003/linkbase"
_XLINK = "http://www.w3.org/1999/xlink"


def read_ixbrl_regime(source: Path | bytes) -> WhitepaperType | None:
    """The regime an Inline XBRL file names, or None where it names none or names two.

    The tagged type-of-white-paper fact (OtherTokenTypeOfWhitePaper and the ART and EMT counterparts) and
    the table entry point of link:schemaRef each name a regime. Where both are present they must agree.
    Hidden facts count: the type is typically tagged in ix:hidden. A file that is not well-formed XML
    names none.
    """
    try:
        tree = _parse(source)
    except etree.XMLSyntaxError:
        return None
    root = tree.getroot()
    if root is None:
        return None
    tagged: set[WhitepaperType] = set()
    for fact in root.iter(f"{{{_IX}}}nonNumeric"):
        name = (fact.get("name") or "").rpartition(":")[2]
        if name not in _TYPE_CONCEPTS:
            continue
        codes = enumeration_value(" ".join("".join(fact.itertext()).split()))
        if codes and (regime := _REGIME_OF_TYPE_CODE.get(codes)):
            tagged.add(regime)
        else:
            tagged.add(_TYPE_CONCEPTS[name])
    hrefs = {
        href
        for element in root.iter(f"{{{_LINK}}}schemaRef")
        if (href := (element.get(f"{{{_XLINK}}}href") or "").strip())
    }
    schemas = {ENTRY_POINT_BY_HREF[href] for href in hrefs if href in ENTRY_POINT_BY_HREF}
    tagged_regime = next(iter(tagged)) if len(tagged) == 1 else None
    schema_regime = next(iter(schemas)) if len(schemas) == 1 else None
    if tagged_regime and schema_regime and tagged_regime is not schema_regime:
        return None
    if len(tagged) > 1 or len(schemas) > 1:
        return None
    return tagged_regime or schema_regime
