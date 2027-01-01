"""Section extraction for white papers laid out as the numbered fields of
Implementing Regulation (EU) 2024/2984 ("A.1 Name", "A.2 Legal form", ...).

Notified white papers follow that template rather than prose headings, so the
heading-based loader finds little in them. Field numbers vary between authors;
lettered fields are mapped to sections by their part letter, not their number,
though the point rules (ADR 0005) read their fields by number (field_answers).
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, replace
from functools import cache
from itertools import islice
from pathlib import Path

from lxml import etree

from micar_linter.placeholders import (
    declined,
    is_not_applicable,
    is_placeholder,
    not_known,
    opens_not_applicable,
    without_declined_lines,
)
from micar_linter.sub_headings import without_sub_headings
from micar_linter.template_fields import FIELD_NAMES
from micar_linter.template_types import FIELD_TYPES
from micar_linter.whitepaper import WhitepaperType
from micar_linter.xhtml_parser import element_text, parse_html, text_fragments

# A layout counts as numbered once fields from this many distinct parts carry content.
MIN_PARTS = 3

_FIELD_ID = re.compile(
    r"^(?:(?P<part>[A-Z]{1,2})\.(?P<number>\d{1,2})|(?P<summary>\d{2}))(?![\d.]*\d)[.:)]?(?:\s+(?P<rest>.*))?$",
    re.S,
)
# A part title of the template, whatever its length ("Part C- Information about the operator of the trading
# platform ..." runs to 40 words), also in German ("Teil B \u2013 Informationen über den Emittenten, ...").
# Table 3 prints Part AA without "Part" ("AA- information on other persons ...", "AA \u2013 Gemäß Artikel 19
# ..."), so that form needs the first word of the title: "AA-rated bonds" is body text.
# "Gemäß", also as Swiss and Liechtenstein German and capitals write it ("Gemäss", "GEMÄSS").
_GEMAESS = r"gem(?:ä|ae)(?:ß|ss)"
_PART_TITLE = re.compile(
    r"^(?:(?:part|teil)\s+(?:[A-Z]|(?-i:AA))\s*[.:)\u2013\u2014-]\s*\S"
    rf"|(?-i:AA)\s*[.:)\u2013\u2014-]\s*(?:information|{_GEMAESS}))",
    re.I,
)
# A short line that opens a part without a dash ("Part B", "Part AA", "B. Issuer"); a longer line that starts
# with a letter and a full stop is body text.
_PART_HEADING = re.compile(r"^(?:(?:part|teil)\s+(?:[A-Z]|(?-i:AA))\b|[A-Z]\.\s+\S)", re.I)
# A block that opens a part and so ends the field before it: a bare "Part B" or "Teil AA", or a title worded
# as the template words it ("Part B - Information about ...", "Teil B \u2013 Informationen ...",
# "AA \u2013 Gemäß ..."), the letter in capitals. It must fill its block (_part_opening): "Part E" in "see
# <b>Part E</b> of this white paper" is a cross-reference, as is a line "Part E of this white paper ..." or
# "Teil G gemäß Anhang I".
_PART_OPENING = re.compile(
    r"^(?:(?:part|teil)\s+(?P<letter>(?-i:AA|[A-Z]))"
    rf"(?:\W*$|\s*[.:)\u2013\u2014-]?\s*information|\s*[.:)\u2013\u2014-]\s*{_GEMAESS})"
    rf"|(?P<aa>(?-i:AA))\s*[.:)\u2013\u2014-]\s*(?:information|{_GEMAESS}))",
    re.I,
)
# Some authors run several fields together in one paragraph ("A.1 Name: N/A A.2 Legal form: N/A").
# The colon requirement keeps cross-references such as "see F.14" from opening a field. A part title of the
# template's wording run into such a paragraph is split off too, as the opening of its part.
_INLINE_FIELD = re.compile(
    r"(?<=\s)(?=[A-Z]\.\d{1,2}\s+(?:(?![A-Z]\.\d)[^:]){1,120}:"
    rf"|(?:Part|Teil)\s+(?:AA|[A-Z])\s*[.:)\u2013\u2014-]\s*(?:Information|{_GEMAESS.capitalize()}))"
)
# Elements that hold a block of text, and the field number a part opening never contains.
_TEXT_BLOCKS = {
    "p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "td", "th", "dt", "dd", "caption", "pre"
}
_LETTERED_NUMBER = re.compile(r"(?<![\w.])[A-Z]{1,2}\.\d{1,2}(?![\w.])")
# nav and footer hold site chrome when a white paper is published as a web page.
_SKIPPED_TAGS = {"head", "script", "style", "noscript", "ix:header", "nav", "footer"}

# The data types that ESMA's Excel show case for iXBRL white papers prints in a column of their own between a
# field's label and its answer, as notified white papers read on 2026-11-25 show them ("enumeration", "boolean
# true" for a field that only takes true). EMT white papers notified to ESMA's register and read on 2026-12-16
# add "LEI" for an LEI field and the units of the sustainability indicators ("percent", "energy (kWh)"). A
# cell that holds nothing but one of them is no answer. The same export ends a row answered "N/A" with a cell
# holding a lone full stop.
_DATA_TYPE_CELLS = frozenset(
    {
        "text",
        "textBlock",
        "enumeration",
        "enumerationSet",
        "boolean",
        "boolean true",
        "boolean false",
        "date",
        "id",
        "monetary",
        "decimal",
        "integer",
        "LEI",
        "percent",
        "energy (kWh)",
        "GHG emissions (tCO2e)",
        "mass (tonnes)",
        "volume (m3)",
    }
)
_ROW_END_MARK = "."
# Before each printing of a field that holds no answer, where the field is printed more than once
# (_answers_first).
_LINE = "\n"
# A layout prints that column when at least this many fields, and this share of the fields with content, carry
# such a cell.
_TYPE_COLUMN_MIN = 5
_TYPE_COLUMN_SHARE = 0.5

# Running headers and footers that a layout for print repeats on every page (the date, the title, the page
# number), which the extractor would otherwise append to the field before each page break. A block counts as
# one where its class names a header or footer and its text, numbers aside, is the text of at least three and
# of most blocks of that class (field labels in such a class differ from field to field), or where it holds a
# page number beside text that recurs and the page number changes from one repetition to the next; never
# where it holds a tagged fact, a field number or a part title, or sits in a table, whose rows are the
# template's fields and their sub-rows ("Member #1 | id | 1" in ESMA's show case export).
_PAGE_NUMBER = re.compile(r"^(?:(?:page|seite)\s+)?\d{1,4}(?:\s*(?:/|of|von)\s*\d{1,4})?$", re.I)
_RUNNING_CLASS = re.compile(r"header|footer", re.I)
_REPEATS = 3
_RUNNING_MAX_BLOCKS = 6
_FACT_TAGS = {"nonnumeric", "nonfraction"}
_TABLE_TAGS = {"table", "thead", "tbody", "tfoot", "tr", "td", "th"}
_DIGITS = re.compile(r"\d+")
# A table cell that holds only a number, as a balance-sheet or financial-statement row does.
_NUMERIC_CELL = re.compile(r"^[\d\s.,'\u00a0\u202f]+$")
_HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}

# Part letter -> section keys, from Tables 2, 3 and 4 of the Annex to Implementing
# Regulation (EU) 2024/2984 (OJ text read on 2026-10-09). Fields S.1 to S.36 are the
# sustainability indicators of Delegated Regulation (EU) 2025/422.
# Tables 2 and 4 have been run against real white papers. Table 3 follows the OJ text only.
_PART_SECTIONS: dict[WhitepaperType, dict[str, tuple[str, ...]]] = {
    WhitepaperType.OTHER: {
        "A": ("offeror",),
        "B": ("issuer",),
        "C": ("trading_platform_operator",),
        "D": ("project",),
        "E": ("offer_or_admission",),
        "F": ("crypto_asset",),
        "G": ("rights_and_obligations",),
        "H": ("technology",),
        "I": ("risks",),
        "J": ("environmental_impact",),
        "S": ("environmental_impact",),
    },
    WhitepaperType.ART: {
        "A": ("issuer",),
        # Part AA names the persons other than the issuer who offer the token, seek its admission to trading
        # or draw up the white paper (Art. 19(1), second subparagraph, MiCAR), as the offeror section does.
        "AA": ("offeror",),
        "B": ("art",),
        "C": ("offer_or_admission",),
        # ANNEX_II.I reads the redemption items of Part D and Part G.
        "D": ("rights_and_obligations", "redemption"),
        "E": ("technology",),
        "F": ("risks",),
        "G": ("reserve_of_assets", "redemption"),
        "H": ("environmental_impact",),
        "S": ("environmental_impact",),
    },
    WhitepaperType.EMT: {
        "A": ("issuer",),
        "B": ("emt",),
        "C": ("offer_or_admission",),
        "D": ("rights_and_obligations",),
        "E": ("technology",),
        "F": ("risks",),
        "G": ("environmental_impact",),
        "S": ("environmental_impact",),
    },
}

# Leading fields -> section key. Table 2 numbers them 00 to 10; Tables 3 and 4 print
# I.00 to I.07 and I.00 to I.08, which _field_id reduces to the two digits. Field 02 of
# Table 2 and I.02 of Table 4 hold the Art. 6(3) and Art. 51(3) statement; I.02 of
# Table 3 is the Art. 19(4) statement: Art. 19 MiCAR prescribes no first-page statement for an ART.
_SUMMARY_SECTIONS: dict[WhitepaperType, dict[str, tuple[str, ...]]] = {
    WhitepaperType.OTHER: {
        "01": ("notification_date",),
        "02": ("not_approved_statement",),
        "03": ("management_statement",),
        "04": ("risk_warning",),
        "05": ("risk_warning",),
        "06": ("risk_warning",),
        "07": ("summary",),
        "08": ("summary",),
        "09": ("summary",),
        "10": ("summary",),
    },
    WhitepaperType.ART: {
        "01": ("notification_date",),
        "02": ("risk_warning",),
        "03": ("management_statement",),
        "04": ("summary",),
        "05": ("summary",),
        "06": ("summary", "redemption"),
        "07": ("summary",),
    },
    WhitepaperType.EMT: {
        "01": ("notification_date",),
        "02": ("not_approved_statement",),
        "03": ("management_statement",),
        "04": ("risk_warning",),
        "05": ("summary",),
        "06": ("summary",),
        "07": ("summary",),
        "08": ("summary",),
    },
}

# The language field sits at F.12, B.14 or B.11 depending on the table, and authors
# renumber, so it is found by its label ("Language or languages of the ... white paper",
# in the German text "Sprache oder Sprachen des Kryptowerte-Whitepapers" or "... des Whitepaper").
_LANGUAGE_LABEL = re.compile(r"\blanguages?\b|\bsprachen?\b", re.I)
# Where the label shares a cell or paragraph with its answer, the field has no separate label and its
# content opens with the template label ("Language or languages of the white paper English", "Sprache
# oder Sprachen des Whitepaper Deutsch"), or with its first words where the columns of the table run into
# each other ("Language or languages of English the white paper").
_LANGUAGE_CONTENT = re.compile(
    r"^\W*(?:languages?(?:\s+or\s+languages)?\s+of\s+the\s+(?:crypto-?\s*assets?\s+)?white\s+paper"
    r"|sprachen?(?:\s+oder\s+sprachen)?\s+des\s+(?:kryptowerte-?\s*)?whitepapers?"
    r"|languages?\s+or\s+languages\s+of|sprachen?\s+oder\s+sprachen\s+des)\b",
    re.I,
)
# Table 4 has no field for the safeguarding of funds received (Art. 54 MiCAR), so for an EMT the
# safeguarding section collects the answered lettered fields that describe it, also in the words of
# Art. 54: "separate accounts", "besichert", "gesonderten Konten".
_SAFEGUARDING_TEXT = re.compile(
    r"\bsafeguard\w*|\bsegregat\w*|\bseparate\s+(?:\w+\s+)?accounts?\b|\babsicherung\w*|\bbesichert\w*"
    r"|\bgesondert\w*\s+\w*kont(?:o|os|en)\b|\bsicherung\w*.*\bgelder\w*",
    re.I,
)


def _is_language_field(field: NumberedField) -> bool:
    if field.label:
        return bool(_LANGUAGE_LABEL.search(field.label))
    return bool(_LANGUAGE_CONTENT.match(field.content))


@dataclass(frozen=True)
class NumberedField:
    field_id: str
    label: str
    content: str

    @property
    def part(self) -> str:
        return self.field_id.split(".")[0]

    @property
    def placeholder(self) -> bool:
        """The content is a placeholder such as "TBD", "TBC", "[●]" or "to be confirmed"."""
        return is_placeholder(self.content) or all(map(is_placeholder, self._lines))

    @property
    def answered(self) -> bool:
        """One line of the content is neither "N/A" nor a placeholder: a field printed in several rows has a
        line for each row without an answer (_answers_first)."""
        if is_not_applicable(self.content) or self.placeholder:
            return False
        return not all(is_not_applicable(line) or is_placeholder(line) for line in self._lines)

    @property
    def open_row(self) -> bool:
        """One row of the field holds only a placeholder beside a row with an answer."""
        return self.answered and any(map(is_placeholder, self._lines))

    @property
    def _lines(self) -> list[str]:
        return [line for line in self.content.split(_LINE) if line.strip()]


def _tag(element: etree._Element) -> str:
    return element.tag.lower() if isinstance(element.tag, str) else ""


def _template_label(field_id: str, label: str) -> bool:
    """Whether the label is a template name of this field number in any of the three tables."""
    if not label.strip():
        return False
    names = []
    for regime in WhitepaperType:
        if name := FIELD_NAMES[regime].get(field_id):
            names.append(name)
        if field := FIELD_TYPES[regime].get(field_id):
            names.append(field.name_de)
    if not names:
        return False
    from micar_linter.template_checks import label_fits

    return label_fits(label, tuple(names))


def _table_field(row: etree._Element) -> NumberedField | None:
    cells = [element_text(cell) for cell in row.xpath("./td | ./th")]
    if len(cells) < 2:
        return None
    match = _FIELD_ID.match(cells[0])
    if not match or match.group("rest"):
        return None
    field_id = _field_id(match)
    label = cells[1] if len(cells) > 2 else ""
    content = cells[-1]
    if _financial_row(row, cells, field_id, label, content):
        return None
    return NumberedField(field_id, label, content)


def _financial_row(
    row: etree._Element, cells: list[str], field_id: str, label: str, content: str
) -> bool:
    """A financial-statement row that opens with a field number of the template ("C.1") and a figure.

    Sustainability indicators (S.1 and the rest) are left out: their answers are dates and amounts, and
    their names are not in FIELD_NAMES.
    """
    return (
        "." in field_id
        and not field_id.startswith("S.")
        and len(cells) > 2
        and bool(_NUMERIC_CELL.match(content.strip()))
        and not _template_label(field_id, label)
        and not _holds_fact(row)
    )


def _field_id(match: re.Match[str]) -> str:
    if match.group("summary"):
        return match.group("summary")
    number = match.group("number")
    # "I.01" is a leading field of Table 3 or 4; "I.1" is a risk field of Table 2.
    if match.group("part") == "I" and len(number) == 2 and number.startswith("0"):
        return number
    return f"{match.group('part')}.{int(number)}"


@dataclass(frozen=True)
class _PartOpening:
    """A block that opens the part with this letter ("B", "AA")."""

    letter: str


def _part_opening(element: etree._Element) -> _PartOpening | None:
    """The part a block of text opens, if its whole text is a part opening (_PART_OPENING) and it holds no
    other block and no field number."""
    if _tag(element) not in _TEXT_BLOCKS:
        return None
    if any(_tag(inner) in _TEXT_BLOCKS for inner in element.iterdescendants()):
        return None
    text = element_text(element)
    match = _PART_OPENING.match(text)
    if match is None or _LETTERED_NUMBER.search(text):
        return None
    return _PartOpening(match["letter"] or match["aa"])


def _local_name(element: etree._Element) -> str:
    """The tag without namespace or prefix, in lower case ("ix:nonNumeric" and "{...}nonNumeric" give
    "nonnumeric")."""
    return _tag(element).rsplit("}", 1)[-1].rsplit(":", 1)[-1]


def _holds_fact(element: etree._Element) -> bool:
    """True if the element is, holds or sits inside an Inline XBRL fact."""
    return any(_local_name(node) in _FACT_TAGS for node in element.iter()) or any(
        _local_name(node) in _FACT_TAGS for node in element.iterancestors()
    )


def _innermost_blocks(element: etree._Element) -> Iterator[etree._Element]:
    """The text blocks under the element (itself included) that hold no other text block, in document
    order."""
    for node in element.iter():
        if _tag(node) not in _TEXT_BLOCKS:
            continue
        if not any(_tag(inner) in _TEXT_BLOCKS for inner in node.iterdescendants()):
            yield node


def _structural_text(text: str) -> bool:
    """Text that belongs to the template's structure: a field number or a part title or opening."""
    return bool(_LETTERED_NUMBER.search(text) or _FIELD_ID.match(text) or _is_part_heading(text))


def _in_table(element: etree._Element) -> bool:
    return _tag(element) in _TABLE_TAGS or any(_tag(node) in _TABLE_TAGS for node in element.iterancestors())


def _shape(text: str) -> str:
    """The text with every number replaced, so that "2026-03-02 3" and "2026-03-02 4" read alike."""
    return " ".join(_DIGITS.sub("#", text).split())


def _running_blocks(root: etree._Element) -> set[etree._Element]:
    """The running headers and footers of a layout for print (_PAGE_NUMBER, _RUNNING_CLASS)."""
    running: set[etree._Element] = set()
    elements = [node for node in root.iter() if isinstance(node.tag, str)]
    # Blocks whose class names a header or footer and whose text, numbers aside, most blocks of that class
    # share, as page-header and page-footer do on every page.
    class_counts: Counter[str] = Counter()
    for node in elements:
        for token in set((node.get("class") or "").split()):
            if _RUNNING_CLASS.search(token):
                class_counts[token] += 1
    candidates: list[tuple[etree._Element, set[str], str]] = []
    for node in elements:
        classes = (node.get("class") or "").split()
        tokens = {t for t in classes if _RUNNING_CLASS.search(t) and class_counts[t] >= _REPEATS}
        if not tokens or _holds_fact(node) or _in_table(node):
            continue
        text = element_text(node)
        if text and not _structural_text(text):
            candidates.append((node, tokens, _shape(text)))
    shapes: dict[str, Counter[str]] = {}
    for _, tokens, shape in candidates:
        for token in tokens:
            shapes.setdefault(token, Counter())[shape] += 1

    def repeats(token: str, shape: str) -> bool:
        count = shapes[token][shape]
        return count >= _REPEATS and 2 * count >= shapes[token].total()

    running.update(node for node, tokens, shape in candidates if any(repeats(t, shape) for t in tokens))
    # Small containers that hold a page number beside text that recurs, where the page number changes from one
    # repetition to the next.
    blocks = list(_innermost_blocks(root))
    texts = {block: element_text(block) for block in blocks}
    counts = Counter(text for text in texts.values() if text)
    checked: set[etree._Element] = set()
    groups: dict[tuple[str, ...], list[tuple[etree._Element, tuple[str, ...]]]] = {}
    for block in blocks:
        container = block.getparent()
        if container is None or container in checked or container in running:
            continue
        checked.add(container)
        if _in_table(container):
            continue
        inner = list(islice(_innermost_blocks(container), _RUNNING_MAX_BLOCKS + 1))
        if len(inner) > _RUNNING_MAX_BLOCKS or _holds_fact(container):
            continue
        shown = [text for text in (texts.get(node, "") for node in inner) if text]
        numbers = tuple(text for text in shown if _PAGE_NUMBER.match(text))
        repeated = tuple(text for text in shown if counts[text] >= _REPEATS and not _PAGE_NUMBER.match(text))
        if (
            numbers
            and repeated
            and len(numbers) + len(repeated) == len(shown)
            and not any(_structural_text(text) for text in repeated)
        ):
            groups.setdefault(repeated, []).append((container, numbers))
    for members in groups.values():
        if len(members) >= _REPEATS and len({numbers for _, numbers in members}) > 1:
            running.update(container for container, _ in members)
    return running


def _text_nodes(
    element: etree._Element,
    table_rows: dict[etree._Element, NumberedField],
    running: set[etree._Element] | frozenset[etree._Element] = frozenset(),
) -> Iterator[str | NumberedField | _PartOpening]:
    """Yield text fragments in document order, with each table field row as one item and each block that
    opens a part as a _PartOpening, leaving out the running headers and footers in ``running``.

    Fragments break where text_fragments breaks them, so a word that a PDF conversion split with an
    empty spacer span comes out whole.
    """
    openings: dict[etree._Element, _PartOpening] = {}
    headings: dict[etree._Element, str] = {}

    def stop(child: etree._Element) -> bool:
        if child in table_rows or child in running or _tag(child) in _SKIPPED_TAGS:
            return True
        if opening := _part_opening(child):
            openings[child] = opening
            return True
        if _tag(child) in _HEADING_TAGS:
            headings[child] = element_text(child)
            return True
        return False

    for node in text_fragments([element], stop):
        if isinstance(node, str):
            for index, piece in enumerate(_INLINE_FIELD.split(node)):
                # A part title that the split set apart from the fields run together before it.
                opening = _PART_OPENING.match(piece) if index else None
                yield _PartOpening(opening["letter"] or opening["aa"]) if opening else piece
        elif node in table_rows:
            yield table_rows[node]
        elif node in openings:
            yield openings[node]
        elif node in headings:
            text = headings[node].strip()
            # A heading that opens a field still starts it; any other heading ends the field before it
            # and does not join that field's answer.
            if text and (_FIELD_ID.match(text) or _is_part_heading(text)):
                yield text


def _is_part_heading(text: str) -> bool:
    """A part title, or a line of under 20 words that opens a part: neither belongs to the field before it."""
    return bool(_PART_TITLE.match(text)) or (bool(_PART_HEADING.match(text)) and len(text.split()) < 20)


def extract_numbered_fields(source: Path | bytes) -> list[NumberedField]:
    """Read the numbered fields of a white paper, merging repeated field numbers.

    source is the file, or markup unpacked from a saved iXBRL viewer page.
    """
    tree = parse_html(source)
    root = tree.getroot()
    if root is None:
        return []
    table_rows: dict[etree._Element, NumberedField] = {}
    skipped_rows: set[etree._Element] = set()
    for row in root.iter("tr"):
        cells = [element_text(cell) for cell in row.xpath("./td | ./th")]
        if field := _table_field(row):
            table_rows[row] = field
        elif len(cells) >= 2 and (match := _FIELD_ID.match(cells[0])) and not match.group("rest"):
            field_id = _field_id(match)
            label = cells[1] if len(cells) > 2 else ""
            if _financial_row(row, cells, field_id, label, cells[-1]):
                skipped_rows.add(row)
    running = _running_blocks(root)
    labels, contents = _collect(root, table_rows, running | skipped_rows)
    if _prints_data_types(contents):
        if structure := _export_structure_rows(root):
            labels, contents = _collect(root, table_rows, running | skipped_rows | structure)
        contents = {field_id: _without_type_cells(parts) for field_id, parts in contents.items()}
    return [
        NumberedField(field_id, labels.get(field_id, ""), " ".join(parts).replace(f" {_LINE} ", _LINE))
        for field_id, parts in contents.items()
    ]


def _export_structure_rows(root: etree._Element) -> set[etree._Element]:
    """The rows of a layout that prints data types (_prints_data_types) that hold no answer: the headings of
    the table's own structure ("Mandatory key indicator", "Trading platforms characteristics"), which hold
    text in one cell and no field number, part title, data type or tagged fact, and the sub-rows of a field
    whose data type cell has only empty cells after it ("Energy use reduction target (percentage) | percent
    |"). ESMA's show case export sets both between the fields, where their text would run into the answer of
    the field before them."""
    rows: set[etree._Element] = set()
    for row in root.iter("tr"):
        texts = [element_text(cell).strip() for cell in row.xpath("./td | ./th")]
        filled = [text for text in texts if text]
        if not filled or _holds_fact(row) or any(_structural_text(text) for text in filled):
            continue
        typed = [index for index, text in enumerate(texts) if text in _DATA_TYPE_CELLS]
        if (typed and not any(texts[typed[0] + 1 :])) or (not typed and len(filled) == 1):
            rows.add(row)
    return rows


def _collect(
    root: etree._Element,
    table_rows: dict[etree._Element, NumberedField],
    skipped: set[etree._Element],
) -> tuple[dict[str, str], dict[str, list[str]]]:
    """The label and the text blocks of each field number, leaving out the blocks in ``skipped``. Where a
    field is printed more than once, the answers follow each other and the printings without one come after
    them, each on a line of its own (_answers_first)."""
    labels: dict[str, str] = {}
    contents: dict[str, list[str]] = {}
    # Where in the text blocks of a field each printing of its number starts.
    starts: dict[str, list[int]] = {}
    current: str | None = None
    # The number of the last list item ("9. ...") in the answer of each field, so "10. ..." after it reads as
    # the next item instead of field 10.
    last_item: dict[str, int] = {}
    for node in _text_nodes(root, table_rows, skipped):
        if isinstance(node, _PartOpening):
            # The opening of another part ends the field before it, so an introduction between the title
            # and the part's first field does not answer that field. The title of the field's own part, a
            # page header that a PDF conversion repeats between a label and its answer, does not. The S
            # fields come after the title of the last part, whatever its letter.
            if current and current.split(".")[0] not in {node.letter, "S"}:
                current = None
            continue
        if isinstance(node, NumberedField):
            labels.setdefault(node.field_id, node.label)
            parts = contents.setdefault(node.field_id, [])
            starts.setdefault(node.field_id, []).append(len(parts))
            parts.append(node.content)
            current = None
            continue
        node = node.strip()
        match = _FIELD_ID.match(node)
        if match and _list_item_number(match, current, last_item):
            match = None
        if current and (item := _LIST_ITEM.match(node)):
            last_item[current] = int(item.group(1))
        if match:
            current = _field_id(match)
            # "A.1 Name: Example AG" carries its answer after the colon; otherwise the node is a label.
            label, _, inline = (match.group("rest") or "").partition(":")
            if label.strip():
                labels.setdefault(current, label.strip())
            starts.setdefault(current, []).append(len(contents.setdefault(current, [])))
            if inline.strip():
                contents[current].append(inline.strip())
        elif current and not _is_part_heading(node):
            contents[current].append(node)
    return labels, {
        number: _answers_first(number, labels.get(number, ""), parts, starts[number])
        for number, parts in contents.items()
    }


def _answers_first(field_id: str, label: str, parts: list[str], starts: list[int]) -> list[str]:
    """The text blocks of a field printed more than once, so that they read as an answer when one printing
    holds one and as none otherwise. A table can repeat a row per network, unit or part of an address.

    The printings that hold an answer follow each other. Each that holds only "N/A", with or without a reason,
    "Unknown" (not_known) or a placeholder comes after them on a line of its own (_LINE), the marks before the
    placeholders and without the field's name: joined to the rest, "N/A" before an answer would read as a
    field marked not applicable, after a date or code as part of it, and "TBD" and "N/A" together as an
    answer. Only a printing that gives a reason ("Not applicable, as ...") before the first answer stays in
    front of it on the same line, so a reviewer sees the field. No answer, mark or placeholder is left out, as
    each can carry a tagged fact of its own."""
    if len(starts) < 2:
        return parts
    printings = [parts[start:end] for start, end in zip(starts, [*starts[1:], len(parts)], strict=True)]
    # The printings with an answer and those that hold nothing or the field's name alone, which is split off
    # the start of the text later.
    answers: list[str] = []
    answered = reasoned = False
    lines: list[tuple[int, list[str], str]] = []
    for printing in printings:
        text = _printed_answer(field_id, label, printing)
        if text and (is_not_applicable(text) or not_known(text)):
            lines.append((1, printing, text))
        elif text and declined(text):
            lines.append((0, printing, text))
        elif text and is_placeholder(text):
            lines.append((2, printing, text))
        else:
            if text and not answered:
                answered = True
                if reason := next((line for line in lines if line[0] == 0), None):
                    lines.remove(reason)
                    answers.extend(reason[1])
                    reasoned = True
            answers.extend(printing)
    if reasoned:
        # The line opens with the reason, so "Unknown" on a line of its own would read as all the field says.
        # The type checks skip the whole line, as they do without the "Unknown" row.
        answers.extend(text for _, _, text in lines if not_known(text))
        lines = [line for line in lines if not not_known(line[2])]
    if not lines:
        return answers
    lines.sort(key=lambda line: line[0])
    # Without an answer the first line keeps its blocks, the field's name among them.
    head = answers if answered else lines.pop(0)[1]
    return [*head, *(part for _, _, text in lines for part in (_LINE, text))]


def _printed_answer(field_id: str, label: str, printing: list[str]) -> str:
    """What one printing of a field says, without data type cells, row-end marks and the field's name."""
    kept = (part for part in printing if part not in _DATA_TYPE_CELLS and part != _ROW_END_MARK)
    text = " ".join(kept).strip()
    if not text or is_not_applicable(text) or is_placeholder(text):
        return text
    return _with_template_label(NumberedField(field_id, label, text)).content.strip()


# A numbered list item at the start of a text block: "9. London upgrade", "10) Paris upgrade".
_LIST_ITEM = re.compile(r"^(\d{1,2})[.)]\s")
# The highest number of a leading field: Table 2 numbers its leading fields 00 to 10, Tables 3 and 4 theirs
# I.00 to I.08.
_LAST_LEADING_FIELD = 10


def _list_item_number(match: re.Match[str], current: str | None, last_item: dict[str, int]) -> bool:
    """Whether a two-digit number at the start of a text block numbers a list item instead of a leading
    field: a number above 10, which no table gives a leading field, or 10 right after item 9 of a list in the
    answer of a lettered field (the ten upgrades of a project, the risks of a part)."""
    summary = match.group("summary")
    if summary is None:
        return False
    if int(summary) > _LAST_LEADING_FIELD:
        return True
    lettered = current is not None and "." in current
    return int(summary) == _LAST_LEADING_FIELD and lettered and last_item.get(current or "") == 9


def _without_type_cells(parts: list[str]) -> list[str]:
    """A field's text without its data type cells and row-end marks. Each value of a field that takes several
    (enumerationSet, such as the host Member States) has a type cell of its own; its values stay apart as a
    list."""
    kept = [part for part in parts if part not in _DATA_TYPE_CELLS and part != _ROW_END_MARK]
    if sum(part == "enumerationSet" for part in parts) > 1 and kept:
        end = kept.index(_LINE) if _LINE in kept else len(kept)
        return ["; ".join(kept[:end]), *kept[end:]]
    return kept


def _prints_data_types(contents: dict[str, list[str]]) -> bool:
    """Whether the layout prints each field's data type in a cell of its own (_DATA_TYPE_CELLS)."""
    with_content = [parts for parts in contents.values() if any(part.strip() for part in parts)]
    typed = sum(1 for parts in with_content if any(part in _DATA_TYPE_CELLS for part in parts))
    return typed >= _TYPE_COLUMN_MIN and typed >= _TYPE_COLUMN_SHARE * len(with_content)


# Before a label: spaces, a colon, a dash or a bullet. Between a label and its answer the same, but a dash
# or bullet only before more text: a lone dash answers "not applicable" and a lone bullet is a placeholder.
_LEAD = re.compile(r"^[\s:|\-\u2013\u2014\u2022\u00b7]+")
_JOINT = re.compile(r"^(?:[\s:|)\]]|[-\u2013\u2014\u2022\u00b7](?=\s))+")
# Text that goes on from a field name with "of", "'s" or the like makes a longer label than the
# template's ("Name of the token N/A"), so the field keeps its text.
_NAME_GOES_ON = re.compile(r"(?:of|for|and|or)\b|['\u2019]s\b")
# The CoreFiling rendering prints a field's name twice and can word one copy differently
# ("Financial condition over the past three years Financial condition for the past three years").
# Words before a name count as another wording of it when three in five of them are its words; words
# after a name, which no second name bounds, when three in four are.
_VARIANT_WORDS = 30
_VARIANT_SHARE = 0.6
_OTHER_WORDING_SHARE = 0.75
# A number or a negation that the name does not hold belongs to the answer: "Response time (Days) Response
# time: 7 days", "Conflicts of Interest Disclosure No conflict of interest detected".
_ANSWERING_WORD = re.compile(r"\b(?:no|not|none|never|kein\w*|nicht)\b|\d+", re.I)
# Copies of a name that are taken off one answer; a text that repeats a name further is no field name.
_NAME_COPIES = 10
# An acronym in brackets after a name ("Distributed ledger technology (DLT)").
_ACRONYM = re.compile(r"\(([A-Z]{2,6})\)")
_LISTED_FIELDS = 10


@cache
def _name_pattern(name: str) -> re.Pattern[str]:
    """Match a template field name at the start of a text, in any case and spacing.

    A PDF conversion can split a word with an empty span ("accor dance"), so a word may hold gaps;
    between words any spacing or punctuation passes ("E-mail", "Email", "6(5)").
    """
    words = re.findall(r"[^\W_]+", name)
    body = r"[\W_]*".join(r"\s*".join(map(re.escape, word)) for word in words)
    tail = r"(?:\s*\))?" if name.endswith(")") else ""
    return re.compile(rf"{body}{tail}(?![^\W_])", re.I)


@cache
def _field_names() -> tuple[str, ...]:
    # The names of all three tables: a white paper can print a name in another table's wording.
    return tuple(dict.fromkeys(name for table in FIELD_NAMES.values() for name in table.values()))


def _leading_name(text: str) -> tuple[str, int] | None:
    """The longest template field name the text starts with, and where it ends in the text."""
    found = None
    for name in _field_names():
        if name[0].lower() != text[:1].lower():
            continue
        if (match := _name_pattern(name).match(text)) and (found is None or match.end() > found[1]):
            found = (name, match.end())
    return found


def _stems(text: str) -> Counter[str]:
    return Counter(stem for word in re.findall(r"[^\W_]+", text.lower()) if (stem := word.rstrip("s")))


def _name_after_variant(text: str) -> tuple[str, int] | None:
    """A template field name that follows another wording of itself, and where it ends in the text."""
    for word in islice(re.finditer(r"\S+", text), 1, _VARIANT_WORDS + 1):
        found = _leading_name(text[word.start() :])
        if found is None:
            continue
        before, name = _stems(text[: word.start()]), _stems(found[0])
        if (before & name).total() >= _VARIANT_SHARE * max(before.total(), name.total()):
            return found[0], word.start() + found[1]
    return None


def _other_wording_end(text: str, name: str) -> int | None:
    """Where another wording of the name ends, if the text starts with one: the closest of the
    text's first words, up to two more than the name has, before any that answers (_ANSWERING_WORD)."""
    target = _stems(name)
    own = {word.casefold() for word in _ANSWERING_WORD.findall(name)}
    best, end = 0.0, None
    for word in islice(re.finditer(r"\S+", text), target.total() + 2):
        if any(found.casefold() not in own for found in _ANSWERING_WORD.findall(word[0])):
            break
        start = _stems(text[: word.end()])
        share = (start & target).total() / max(start.total(), target.total())
        if share > best:
            best, end = share, word.end()
    return end if best >= _OTHER_WORDING_SHARE else None


def _answer_after(rest: str, name: str) -> str:
    """The text after a field name without the further copies of the name, in its own words or
    others, or the acronym of the name in brackets."""
    answer = _JOINT.sub("", rest)
    for _ in range(_NAME_COPIES):
        acronym = _ACRONYM.match(answer)
        initials = "".join(word[0] for word in re.findall(r"[^\W_]+", name)).upper()
        if acronym and initials.endswith(acronym.group(1)):
            end = acronym.end()
        elif match := _name_pattern(name).match(answer):
            end = match.end()
        elif not (end := _other_wording_end(answer, name)):
            break
        answer = _JOINT.sub("", answer[end:])
    return answer


def _with_template_label(field: NumberedField) -> NumberedField:
    """Split the template's field name off the start of the field's text.

    A field without a label of its own takes the name its content starts with: "Legal form Legal
    form N/A" after a dash gives the label "Legal form" and the answer "N/A", also where a PDF
    conversion split a word, printed the name twice or worded one copy differently, or where an
    acronym in brackets follows the name. A label cut off inside a word takes the rest of the name
    from the content. A field keeps its text when no name fits, when a name covers only the start of
    its label, or when the text after the name goes on with "of" and the like.
    """
    label = _LEAD.sub("", field.label).rstrip(" .:")
    text = _LEAD.sub("", f"{label} {field.content}" if label else field.content)
    for find in (_leading_name, _name_after_variant):
        found = find(text)
        if found is None or found[1] < len(label):
            continue
        name, end = found
        answer = _answer_after(text[end:], name)
        if _NAME_GOES_ON.match(answer) and not (is_not_applicable(answer) or is_placeholder(answer)):
            continue
        new_label = name if not label or end > len(label) else label
        if (new_label, answer) == (field.label, field.content):
            return field
        return NumberedField(field.field_id, new_label, answer)
    return field


MERGED_LABELS_NOTE = (
    "Most numbered fields in this layout have no separate label, and their text does not start with a "
    "field name of the template, so a label can run into its answer: a field answered only \"N/A\" or "
    "\"TBD\" then reads as answered, and the template's label wording can count toward a check. "
    "Check each Pass against the white paper."
)


def _unlabelled_fields_note(field_ids: list[str]) -> str:
    listed = ", ".join(field_ids[:_LISTED_FIELDS])
    if len(field_ids) > _LISTED_FIELDS:
        listed += f" and {len(field_ids) - _LISTED_FIELDS} more"
    if len(field_ids) == 1:
        subject, fields = f"Field {listed} has no separate label, and its text", "the field"
    else:
        subject, fields = f"Fields {listed} have no separate label, and their text", "those fields"
    return (
        f"{subject} does not start with a field name of the template, so a label can run into the answer: "
        "such a field answered only \"N/A\" or \"TBD\" reads as answered. "
        f"Check {fields} against the white paper."
    )


def labels_run_into_answers(fields: list[NumberedField]) -> bool:
    """True if four in five lettered fields carry no label of their own.

    A rendering converted from PDF can split field number, label and answer into separate text runs,
    and some tables set the label in the answer cell. The label then reads as part of the answer,
    so "Legal form N/A" counts as answered, unless the template's field name is split off first.
    """
    lettered = [field for field in fields if "." in field.field_id and field.content.strip()]
    return bool(lettered) and 5 * sum(not field.label for field in lettered) >= 4 * len(lettered)


def is_numbered_layout(fields: list[NumberedField]) -> bool:
    return (
        len({field.part for field in fields if "." in field.field_id and field.content.strip()}) >= MIN_PARTS
    )


NO_LEADING_FIELDS_NOTE = (
    "No leading numbered fields were found. The summary, statements, warning and notification date "
    "may sit under other headings; those checks report Missing because of the layout."
)
NO_LANGUAGE_FIELD_NOTE = (
    "No answered field labelled as the language of the white paper was found; "
    "the language check reports Missing because of the layout."
)
NO_SAFEGUARDING_FIELD_NOTE = (
    "The template has no numbered field for the safeguarding of funds, and no answered field "
    "mentions safeguarding or segregated funds; the safeguarding check reports Missing."
)


def section_keys(field: NumberedField, whitepaper_type: WhitepaperType) -> tuple[str, ...]:
    """The sections a field fills by its number and, for the language, by its label, answered or not."""
    parts = _PART_SECTIONS[whitepaper_type]
    keys = parts.get(field.part) or _SUMMARY_SECTIONS[whitepaper_type].get(field.field_id, ())
    return (*keys, "language") if field.part in parts and _is_language_field(field) else keys


def sections_from_numbered_fields(
    fields: list[NumberedField], whitepaper_type: WhitepaperType, reasons_unanswered: bool = False
) -> tuple[dict[str, str], tuple[str, ...], dict[str, tuple[str, ...]]]:
    """Map numbered fields to section texts, extraction notes and placeholder fields.

    An answered field contributes "label: answer". A field answered "N/A" contributes
    "N/A" and a placeholder field ("TBD", "[●]") its placeholder, both without the label,
    so a part of unanswered fields cannot satisfy a rule through the wording of the
    template alone. In a part with no answered field, the "N/A" fields contribute nothing
    when another field holds a placeholder, so a part of placeholders and "N/A" reads as
    placeholders only and is reported missing. A field whose text starts with the template's
    field name has that name split off as its label first, so the safeguards also hold
    where a layout runs labels into answers. The third value lists, per section, the fields
    that hold only a placeholder, as the table prints their numbers ("A.10", "08", "I.05"),
    so a section with answered fields beside them is not read as complete.

    An answer that says that the information is not known ("Unknown", not_known) contributes its text without
    the label too, and counts with the fields marked not applicable for the note on a part. With
    reasons_unanswered (a PDF, on which no point rule reads the single fields), so does an answer that opens
    by saying the field does not apply and gives a reason ("Not applicable, as ..."). A field that prints
    sub-headings and says only such things under them counts as they do (without_sub_headings).
    """
    parts = _PART_SECTIONS[whitepaper_type]
    summary = _SUMMARY_SECTIONS[whitepaper_type]
    # The layout notes read the fields as found: a field holding only its name still counts as present.
    merged_layout = labels_run_into_answers(fields)
    has_leading_fields = any(field.field_id in summary and field.content.strip() for field in fields)
    fields = [_with_template_label(field) for field in fields]
    fields = [replace(field, content=without_sub_headings(field.content)) for field in fields]
    if not reasons_unanswered:
        # The lines of a PDF are those of its layout, not the rows of a table.
        fields = [replace(field, content=without_declined_lines(field.content)) for field in fields]
    lettered = [field for field in fields if field.part in parts and field.content.strip()]

    def declines(field: NumberedField) -> bool:
        text = field.content.strip()
        return field.answered and (not_known(text) or (reasons_unanswered and opens_not_applicable(text)))

    def says_unknown(field: NumberedField) -> bool:
        return field.answered and not_known(field.content)

    answered_parts = {field.part for field in lettered if field.answered}
    placeholder_parts = {field.part for field in lettered if field.placeholder} - answered_parts

    sections: dict[str, list[str]] = {}
    placeholders: dict[str, list[str]] = {}
    safeguarding_fields: list[str] = []
    for field in fields:
        keys = parts.get(field.part) or summary.get(field.field_id, ())
        if not keys or not field.content.strip():
            continue
        # A placeholder language field still names the language field, so its check reports the placeholder.
        if field.part in parts and (field.answered or field.placeholder) and _is_language_field(field):
            keys = (*keys, "language")
        if field.placeholder:
            line = field.content
        elif not field.answered:
            if field.part in placeholder_parts:
                continue
            line = "N/A"
        elif field.label and ("language" in keys or not declines(field)):
            line = f"{field.label}: {field.content}"
        else:
            line = field.content
        for key in keys:
            sections.setdefault(key, []).append(line)
            if field.placeholder or (field.open_row and not reasons_unanswered):
                placeholders.setdefault(key, []).append(_printed_number(field.field_id, whitepaper_type))
        if (
            whitepaper_type is WhitepaperType.EMT
            and field.part in parts
            and field.answered
            and _SAFEGUARDING_TEXT.search(field.content)
        ):
            sections.setdefault("safeguarding", []).append(line)
            safeguarding_fields.append(field.field_id)

    notes = []
    # Where labels run into answers, the fields whose label could not be split off stay at risk.
    unlabelled = [field.field_id for field in lettered if field.answered and not field.label]
    if labels_run_into_answers(fields):
        notes.append(MERGED_LABELS_NOTE)
    elif merged_layout and unlabelled:
        notes.append(_unlabelled_fields_note(unlabelled))
    if not has_leading_fields:
        notes.append(NO_LEADING_FIELDS_NOTE)
    if "language" not in sections:
        notes.append(NO_LANGUAGE_FIELD_NOTE)
    if whitepaper_type is WhitepaperType.EMT:
        if safeguarding_fields:
            notes.append(
                "The template has no numbered field for the safeguarding of funds; the safeguarding check "
                f"reads the fields that mention it: {', '.join(safeguarding_fields)}."
            )
        else:
            notes.append(NO_SAFEGUARDING_FIELD_NOTE)
    for part in sorted({field.part for field in lettered}):
        in_part = [field for field in lettered if field.part == part]
        if all(not (field.answered or field.placeholder) or declines(field) for field in in_part):
            unknown = " or say that the information is not known" if any(map(says_unknown, in_part)) else ""
            notes.append(
                f"Part {part}: all {len(in_part)} numbered fields are marked not applicable{unknown}. "
                "Confirm that the part does not apply."
            )
    return (
        {key: "\n".join(lines) for key, lines in sections.items()},
        tuple(notes),
        {key: tuple(dict.fromkeys(numbers)) for key, numbers in placeholders.items()},
    )


def field_answers(fields: list[NumberedField], whitepaper_type: WhitepaperType) -> dict[str, str]:
    """The answer of each field by its number as the table prints it, with the template's name split off.

    The point rules read the fields that carry their Annex point here (ADR 0005). A field printed more than
    once gives one answer, its printings one after another (_answers_first); an empty field gives an empty
    answer.
    """
    answers: dict[str, list[str]] = {}
    for field in map(_with_template_label, fields):
        content = field.content.strip()
        lines = answers.setdefault(_printed_number(field.field_id, whitepaper_type), [])
        if content:
            lines.append(content)
    return {number: "\n".join(lines) for number, lines in answers.items()}


def _printed_number(field_id: str, whitepaper_type: WhitepaperType) -> str:
    """The field number as its table prints it: Tables 3 and 4 number the leading fields I.00 to I.08."""
    return f"I.{field_id}" if whitepaper_type is not WhitepaperType.OTHER and field_id.isdigit() else field_id


def field_labels(fields: list[NumberedField], whitepaper_type: WhitepaperType) -> dict[str, str]:
    """The label of each field by its number as the table prints it, with the template's name split off as in
    field_answers; "" where the field has no label. The first label of a field that occurs twice counts.

    The checks of the template's data types read a field only where its label is the template's name for its
    number, or where it has none, so a draft that numbers its fields otherwise is not checked against the
    wrong type.
    """
    labels: dict[str, str] = {}
    for field in map(_with_template_label, fields):
        labels.setdefault(_printed_number(field.field_id, whitepaper_type), field.label.strip())
    return labels

