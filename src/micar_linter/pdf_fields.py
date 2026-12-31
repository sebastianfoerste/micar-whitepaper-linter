"""The numbered fields of Implementing Regulation (EU) 2024/2984 in the text of a PDF.

A white paper drawn up on the template and printed to PDF keeps its field numbers ("A.1 Name", "04 Statement
in accordance with ..."), but a PDF has no table rows: its text comes line by line, a number may stand on a
line of its own, and a narrow label column breaks a field name over several lines. The heading rules of
document.py therefore cut such a paper at the wrong places, and a check reports text as missing that the
paper holds. read_pdf_fields finds the fields by their number together with the template's name for them
and gives them to the same section mapping as a numbered-field XHTML white paper (numbered_fields.py).

A number alone never opens a field unless it is the next one of its part: text cites fields ("see H.4") and
numbers its own lists. The reading counts only where it finds enough of the template (is_field_layout); any
other PDF is read by its headings as before.

The answers are good enough to fill sections, not to check single fields: text of one cell can run into the
next, and authors renumber fields. The loader therefore keeps no field answers for a PDF, and the point rules
and the field-only template rules do not run on it (ADR 0005, owner decision of 2026-11-10).
"""

from __future__ import annotations

import re
from bisect import bisect_right
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from functools import cache
from typing import NamedTuple

from micar_linter.document import TextLine
from micar_linter.linter import EU_LANGUAGES
from micar_linter.numbered_fields import (
    _NAME_GOES_ON,
    _PART_OPENING,
    _PART_SECTIONS,
    NumberedField,
    _leading_name,
    _name_pattern,
    _with_template_label,
)
from micar_linter.placeholders import is_not_applicable, is_placeholder, not_known, opens_not_applicable
from micar_linter.template_checks import has_calendar_date
from micar_linter.template_fields import FIELD_NAMES, field_order
from micar_linter.template_types import (
    AMOUNT,
    DECIMAL,
    DURATION,
    FIELD_TYPES,
    INTEGER,
    SUSTAINABILITY_FIELDS,
)
from micar_linter.whitepaper import WhitepaperType

# Letters that a font joins into one character ("notiﬁcation"), and characters that show nothing. Only these
# are replaced: a full compatibility normalisation would also turn a footnote mark into a digit.
_JOINED_LETTERS = str.maketrans(
    {
        "\ufb00": "ff",
        "\ufb01": "fi",
        "\ufb02": "fl",
        "\ufb03": "ffi",
        "\ufb04": "ffl",
        "\ufb05": "st",
        "\ufb06": "st",
        "\u00ad": None,
        "\u200b": None,
        "\u2060": None,
        "\ufeff": None,
    }
)

# A field number at the start of a line, as authors print it: "A.1", "A.1.", "A 1", "B4.", "C. 14", "D-2",
# "S.8", and a leading field "01", "1", "I.01". What follows it decides whether it opens a field.
_LETTERED = re.compile(
    r"^(?P<part>AA|[A-JS])(?:\.\s?|\s|(?P<dash>-))?(?P<number>\d{1,2})(?![\d%]|\.\d)\s?[.:)]?"
    r"(?=\s|$|[^\w.,])"
)
_LEADING = re.compile(r"^(?:I\.)?(?P<number>0?\d|10)(?![\d%]|\.\d)\s?[.:)]?(?=\s|$)")
# The leading fields that a paper may print with their number and the statement alone, without a name.
_STATEMENTS = ("02", "03", "04", "05", "06", "07", "08")
# A date written out after a leading field starts like one of their numbers ("02 March 2026").
_WRITTEN_DATE = re.compile(r"\d{1,2}\.?\s+[^\W\d_]+[.,]?\s+\d{4}(?![\d/])")
# A field number that a narrow column or a wide font pulls apart: "A." over "1", "I" over ".1", "F. 1 2".
_LONE_LETTER = re.compile(r"^(?P<part>AA|[A-JS])\s?(?P<stop>\.)?$")
_LONE_NUMBER = re.compile(r"^(?P<stop>\.\s?)?(?P<number>\d{1,2})[.)]?(?=\s|$)")
_SPACED_NUMBER = re.compile(r"^(?P<part>AA|[A-JS])\s?\.?\s?(?P<tens>[1-9])\s(?P<ones>\d)(?![\d.,%])(?=\s|$)")
# The numbering an author may set before a part title of the template ("V. Part C- Information about ...", "C.
# PART C - Information about ...").
_BEFORE_PART_TITLE = re.compile(
    r"^(?:(?:[IVX]{1,5}|\d{1,2})[.)]\s+|(?P<own>AA|[A-J])[.)]?\s+(?=(?:part|teil)\s+(?P=own)\b))"
    r"(?=(?:part|teil)\s)",
    re.I,
)
# A part title without the word "Part" ("J - Information on the sustainability indicators ...", "J.
# INFORMATION ON ...").
_BARE_PART_TITLE = re.compile(r"^(?P<letter>[A-J])\s*[.\u2013\u2014:-]\s*information(?:en)?\b", re.I)
# A line that starts as a part title in the author's own words ("Part H: Underlying technology"). It may be
# the rest of a sentence, so it ends no field by itself.
_LOOSE_PART_TITLE = re.compile(r"^(?:part|teil)\s+(?P<letter>(?-i:AA|[A-J]))\b", re.I)
# Titles that end a field only where the paper numbers no field of the part that comes next (_unread_part):
# one in the author's own words with a mark or nothing after its letter, and one without its letter.
_OWN_PART_TITLE = re.compile(r"^(?:part|teil)\s+(?P<letter>(?-i:[A-J]))\s*(?:[:.)\u2013\u2014-]|$)", re.I)
_TITLE_WITHOUT_LETTER = re.compile(
    r"^(?:(?:section\s+)?(?:[A-J]|\d{1,2})[.:)]?\s+)?(?-i:I)nformation\s+(?:about|on)\s+(?:the\s+)?"
    r"(?:issuer|offeror|operator|crypto-asset|asset-referenced|e-money|offer|rights|underlying|risks|reserve"
    r"|sustainability)\b(?!.*[.;,]$)",
    re.I,
)
# The title of Part C of Table 2 is long enough to read as an answer: its lines are left out of the text under
# a heading.
_LONG_PART_TITLE = (
    "Information about the operator of the trading platform in cases where it draws up the crypto-asset "
    "white paper and information about other persons drawing the crypto-asset white paper pursuant to "
    "Article 6(1), second subparagraph, of Regulation (EU) 2023/1114"
)
# The titles that may go on over further lines before the words that a part does not apply.
_PART_TITLES = (
    "Information about the offeror or the person seeking admission to trading",
    "Information about the issuer, if different from the offeror or person seeking admission to trading",
    _LONG_PART_TITLE,
)
# The column heads of the template's table, which a layout for print repeats on every page.
_COLUMN_HEADS = re.compile(
    r"^(?:(?:no|nr|n)\s?[.\u00b0]?\s+)?(?:field|feld)\s+(?:content|inhalt)\b.{0,80}$", re.I
)
_SUMMARY_TITLE = re.compile(
    r"^(?:(?:[IVX]{1,4}|\d{1,2}|[A-Z])[.)]?\s+)?(?:executive\s+)?(?:summary|zusammenfassung)$", re.I
)
# What stands after a field name in a table of contents: dot leaders, a page number ("7", "p. 7", "Seite 7"),
# or nothing. A list of contents is a run of at least _CONTENTS_RUN such entries.
_PAGE_NUMBER = r"(?:(?:p|pp|page|s|seite)\b\.?\s*)?(?P<page>\d{0,3})"
_CONTENTS_ENTRY = re.compile(rf"^[\s.\u2026\u00b7_\-]*{_PAGE_NUMBER}$", re.I)
_LEADERS_FIRST = re.compile(
    rf"^[.\u2026\u00b7_][\s.\u2026\u00b7_]{{3,}}{_PAGE_NUMBER}(?=\s|$)", re.I
)
_LEADERS_LAST = re.compile(
    rf"(?<![.\u2026\u00b7_])[.\u2026\u00b7_]{{4,}}\s*{_PAGE_NUMBER}$", re.I
)
_CONTENTS_RUN = 5
# The fields that a number alone can answer; after any other field name it is a page number.
_NUMBER_KINDS = {AMOUNT, DECIMAL, DURATION, INTEGER}
# A short text after a field number that ends in such a marker is a name and no answer.
_NOT_ANSWERED = re.compile(
    r"(?<!\w)(?:N/A|n\.\s?a\.|not applicable|nicht zutreffend|entf\u00e4llt)(?!\w)\.?", re.I
)
_UNANSWERED_WORDS = 30
# The columns that the template's fields for addresses and members of the management body are divided into.
# With "N/A" in each of them the field is not answered.
_COLUMNS = re.compile(
    r"\b(?:member\s*(?:#\s*)?\d*|identity|business address|functions?|country|sub-?division"
    r"|registered add?r?ess|head office)(?!\w)",
    re.I,
)
# The rest of a field name that an author makes longer than the template's ("Name of the issuer"), with at
# most the page number of a table of contents after it.
_OF_PARTY = (
    r"(?:of|for)\s+(?:the\s+)?(?:issuer|offeror|parent company|person seeking admission to trading"
    r"|operator(?: of the trading platform)?)(?:\s+or\s+(?:the\s+)?person seeking admission to trading)?"
)
_NAME_OF_PARTY = re.compile(rf"^{_OF_PARTY}(?=\s*(?:\d{{1,3}})?$)", re.I)
_AFTER_NAME = re.compile(rf"(?:\s*{_OF_PARTY}(?!\w))?(?:\s*\d{{1,3}}(?=\s|$))?\s*", re.I)
# A field name may run over this many lines of a narrow label column.
_NAME_LINES = 12
# The share of a field name's letters that a damaged copy must keep ("oâeror" for "offeror").
_DAMAGED_SHARE = 0.8
_DAMAGED_MIN_LETTERS = 8
# More characters than any field name of the template has.
_LONGEST_NAME = 600
# Words that a damaged name may run over although they answer the field ("Language or languages of the
# English. crypto-asset white paper", "Any other services No provided by the issuer").
_ANSWERING_WORDS = {
    *("yes", "no", "true", "false", "not", "none", "new", "na"),
    *("ja", "nein", "wahr", "falsch", "nicht", "keine", "neu"),
    *(name.casefold() for names in EU_LANGUAGES for name in names),
}
# A running page header or footer stands among this many lines at the top or foot of its page, on this many
# pages. An answer that repeats is none.
_EDGE_LINES = 3
_MIN_REPEATS = 3
_ANSWER = re.compile(r"(?:true|false|yes|no|ja|nein|wahr|falsch)\W*", re.I)
# A line repeats on every page of the paper, or of a long part of it: on this share of all pages.
_MIN_PAGES_SHARE = 1 / 3
# The layout counts as the template's where this many lettered fields stand with the template's name for them,
# in at least this many parts, and make up this share of the lettered fields found.
_MIN_NAMED_FIELDS = 25
_MIN_PARTS = 4
_MIN_NAMED_SHARE = 0.5
# This many leading fields with a name that cites the Article of one regime show its table too.
_MIN_NAMED_LEADING = 3
# The leading fields that a paper may print with their name and without their number.
_UNNUMBERED_LEADING = ("01", "02", "03", "04", "05", "06", "07")
# Field 01 holds a date, with a sentence at most, and ends before the line that goes beyond this many words.
# What follows is text that belongs to no field, such as the statements of a paper that numbers them in a list
# of its own, and a date in it is not that of notification.
_DATE_WORDS = 40


@dataclass(frozen=True)
class _Opener:
    """A line that may open a field: its place, the field, where its text starts on the line, whether the
    template's name for the field follows the number, and how many lines further down the text starts."""

    index: int
    field_id: str
    start: int
    named: bool
    skipped: int = 0


class PdfFields(NamedTuple):
    """The numbered fields of a PDF, the lines of its text that belong to none of them, and the text of each
    part that says under its title that it does not apply, by the letter of the part."""

    fields: list[NumberedField]
    outside: tuple[str, ...]
    declined: dict[str, str]


class _Piece(NamedTuple):
    """The text of one field number in the paper: its label, its answer and the lines it was read from."""

    field_id: str
    label: str
    answer: str
    first: int
    end: int


@cache
def _names_of(field_id: str) -> tuple[str, ...]:
    """The English and German names the three tables give a field number."""
    names: list[str] = []
    if field_id in SUSTAINABILITY_FIELDS:
        names.extend(SUSTAINABILITY_FIELDS[field_id][:2])
    for regime, table in FIELD_NAMES.items():
        for number in (field_id, f"I.{field_id}"):
            if number in table:
                names.append(table[number])
            if number in FIELD_TYPES[regime]:
                names.append(FIELD_TYPES[regime][number].name_de)
    return tuple(dict.fromkeys(names))


def _letters(text: str) -> str:
    return "".join(character for character in text.casefold() if character.isalnum())


@cache
def _counted_letters(name: str) -> tuple[str, Counter[str]]:
    """The letters of a field name, and how often each occurs."""
    letters = _letters(name)
    return letters, Counter(letters)


def _lead(text: str) -> int:
    """Where the text starts after the marks that may stand between a field number and its name."""
    marks = re.match(r"[\s:|.)\-\u2013\u2014]*", text)
    return marks.end() if marks else 0


def _exact_name(text: str, field_id: str) -> tuple[str, int] | None:
    """The template's name for the field at the start of the text, word for word in any case and spacing, and
    where it ends."""
    offset = _lead(text)
    body = text[offset:]
    found: tuple[str, int] | None = None
    for name in _names_of(field_id):
        match = _name_pattern(name).match(body)
        if match and (found is None or offset + match.end() > found[1]):
            found = (name, offset + match.end())
    return found


def _name_end(text: str, field_id: str) -> tuple[str, int] | None:
    """The template's name for the field at the start of the text, and where it ends: word for word, or with a
    few letters damaged as a font without a character table leaves them."""
    if found := _exact_name(text, field_id):
        return found
    offset = _lead(text)
    body = text[offset:]
    best = _DAMAGED_SHARE
    for name in _names_of(field_id):
        wanted, counted = _counted_letters(name)
        if len(wanted) < _DAMAGED_MIN_LETTERS:
            continue
        got = ""
        for word in re.finditer(r"\S+", body[: 2 * len(name) + 20]):
            got += _letters(word[0])
            if len(got) - len(wanted) > max(2, len(wanted) // 8):
                break
            if len(wanted) - len(got) > max(2, len(wanted) // 8):
                continue
            # The letters that the two have in common bound their likeness, and are quick to count.
            if 2 * (Counter(got) & counted).total() < best * (len(got) + len(wanted)):
                continue
            share = SequenceMatcher(None, got, wanted, autojunk=False).ratio()
            if share >= best:
                best, found = share, (name, offset + word.end())
    return found


def _join(lines: Sequence[str]) -> str:
    """Lines as running text: a word or number broken after its hyphen is joined with it."""
    return re.sub(r"\s+", " ", re.sub(r"(?<=[^\W_])-\n(?=[^\W_])", "-", "\n".join(lines))).strip()


def _first_word(text: str) -> str:
    return text.split(maxsplit=1)[0].casefold() if text.strip() else ""


def _following(lines: Sequence[TextLine], index: int, start: int) -> str:
    """The text from a place on a line over the lines that a field name may take."""
    below = lines[index + 1 : index + 1 + _NAME_LINES]
    return _join([lines[index].text[start:], *(line.text for line in below)])


def _with_joined_numbers(lines: Sequence[TextLine]) -> list[TextLine]:
    """The lines with a field number that is pulled apart ("A." over "1 Name", "F. 1 2 Language ...") written
    in one piece, where the template's name for that field follows."""
    joined: list[TextLine] = []
    index = 0
    while index < len(lines):
        line, step = lines[index], 1
        letter = _LONE_LETTER.match(line.text)
        below = _LONE_NUMBER.match(lines[index + 1].text) if letter and index + 1 < len(lines) else None
        if letter and below and bool(letter["stop"]) != bool(below["stop"]):
            field_id = f"{letter['part']}.{int(below['number'])}"
            if _names_of(field_id) and _name_end(_following(lines, index + 1, below.end()), field_id):
                rest = lines[index + 1].text[below.end() :].strip()
                line, step = line._replace(text=f"{field_id} {rest}".strip()), 2
        elif spaced := _SPACED_NUMBER.match(line.text):
            single = f"{spaced['part']}.{spaced['tens']}"
            field_id = f"{single}{spaced['ones']}"
            if (
                _names_of(field_id)
                and _name_end(_following(lines, index, spaced.end()), field_id)
                and not _name_end(_following(lines, index, spaced.end("tens")), single)
            ):
                line = line._replace(text=f"{field_id} {line.text[spaced.end() :].strip()}".strip())
        joined.append(line)
        index += step
    return joined


def _continues(lines: Sequence[TextLine], index: int) -> bool:
    """Whether the line is a further line of a reason why a field does not apply ("Not applicable, as this
    paper supports ..."), or of a template field name that opens above it on its page."""
    above = lines[index - 1] if index else None
    if (
        above
        and above.page == lines[index].page
        and opens_not_applicable(above.text)
        and not is_not_applicable(above.text)
        and not above.text.endswith((".", "!", "?"))
    ):
        return True
    for first in range(index - 1, max(index - _NAME_LINES, 0) - 1, -1):
        if lines[first].page != lines[index].page:
            return False
        number = _LETTERED.match(lines[first].text) or _LEADING.match(lines[first].text)
        if number is None:
            continue
        if "part" in number.groupdict():
            field_id = f"{number['part']}.{int(number['number'])}"
        else:
            field_id = f"{int(number['number']):02d}"
        texts = [lines[first].text[number.end() :], *(line.text for line in lines[first + 1 : index + 1])]
        found = _exact_name(_join(texts), field_id)
        return found is not None and found[1] > len(_join(texts[:-1]))
    return False


def _without_page_furniture(lines: Sequence[TextLine]) -> list[TextLine]:
    """The lines without running page headers and footers: lines at the top or foot of at least three pages
    that are the same, numbers aside, and either count the pages (one of their numbers grows with the page) or
    hold words and stand on at least half of the pages from the first of them to the last and on a third of
    all pages. A line that starts with the number of a lettered field, one that continues a field name or a
    reason (_continues), a line of numbers alone that does not count the pages, and an answer such as "N/A",
    "Not applicable, as ..." or "false" may stand at the edge of several pages by chance and stay."""
    pages: dict[int, list[int]] = {}
    for index, line in enumerate(lines):
        if line.page is not None:
            pages.setdefault(line.page, []).append(index)
    groups: dict[str, list[int]] = {}
    for indices in pages.values():
        for index in sorted({*indices[:_EDGE_LINES], *indices[-_EDGE_LINES:]}):
            if _LETTERED.match(lines[index].text):
                continue
            shape = re.sub(r"\d+", "#", " ".join(lines[index].text.casefold().split()))
            groups.setdefault(shape, []).append(index)
    dropped: set[int] = set()
    for shape, indices in groups.items():
        # The pages a line is on, less each of its numbers: the same difference on three pages counts them.
        offsets: dict[tuple[int, int], list[int]] = {}
        for index in indices:
            page = lines[index].page or 0
            for place, number in enumerate(re.findall(r"\d+", lines[index].text)):
                if len(number) <= 4:
                    offsets.setdefault((place, int(number) - page), []).append(index)
        counting = {
            index
            for found in offsets.values()
            if len({lines[index].page for index in found}) >= _MIN_REPEATS
            for index in found
        }
        words = re.sub(r"[#\W]", "", shape)
        on_pages = {lines[index].page or 0 for index in indices}
        span = max(on_pages) - min(on_pages) + 1
        repeated = (
            len(on_pages) >= _MIN_REPEATS
            and 2 * len(on_pages) >= span
            and len(on_pages) >= _MIN_PAGES_SHARE * len(pages)
        )
        answer = _ANSWER.fullmatch(shape) or opens_not_applicable(shape) or is_placeholder(shape)
        if words and repeated and not answer:
            dropped.update(indices)
        else:
            dropped.update(counting)
    return [line for index, line in enumerate(lines) if index not in dropped or _continues(lines, index)]


def _broken_number(lines: Sequence[TextLine], index: int, field_id: str, start: int) -> _Opener | None:
    """The field whose number a narrow column breaks after its first digit ("E.2" over "0 Time-limited
    offer"), where the template's name for that field follows."""
    if lines[index].text[start:].strip() or index + 1 == len(lines) or re.search(r"[1-9]\d$", field_id):
        return None
    digit = re.match(r"(\d)(?=\s|$)", lines[index + 1].text)
    if digit is None:
        return None
    number = f"0{digit[1]}" if field_id == "00" else f"{field_id.lstrip('0')}{digit[1]}"
    if _names_of(number) and _name_end(_following(lines, index + 1, digit.end()), number):
        return _Opener(index, number, digit.end(), True, 1)
    return None


def _openers(lines: Sequence[TextLine]) -> list[_Opener]:
    """The lines that start with a field number, or with the name of a leading field printed without one."""
    found: list[_Opener] = []
    for index, line in enumerate(lines):
        if found and found[-1].index + found[-1].skipped >= index:
            continue
        lettered = _LETTERED.match(line.text)
        leading = None if lettered else _LEADING.match(line.text)
        if lettered:
            field_id = f"{lettered['part']}.{int(lettered['number'])}"
            start = lettered.end()
            summary = f"{int(lettered['number']):02d}"
            if lettered["part"] == "I" and _names_of(summary):
                # Tables 3 and 4 number the leading fields I.01 to I.08 and Table 2 has a Part I, so the name
                # decides.
                text = _following(lines, index, start)
                if not _exact_name(text, field_id) and _name_end(text, summary):
                    field_id = summary
        elif leading:
            field_id, start = f"{int(leading['number']):02d}", leading.end()
        else:
            continue
        dash = bool(lettered and lettered["dash"])
        if not dash and (joined := _broken_number(lines, index, field_id, start)):
            found.append(joined)
            continue
        # Tables 3 and 4 number two leading fields I.07 and I.08, and no table has a field I.7 or I.8.
        leading_alone = bool(lettered and lettered["part"] == "I" and _names_of(summary))
        if field_id == "00" or not (_names_of(field_id) or field_id == "09" or leading_alone):
            continue
        if leading and _WRITTEN_DATE.match(_following(lines, index, 0)):
            continue
        text = _following(lines, index, start)
        named = _name_end(text, field_id) is not None
        if not named and lettered:
            # Authors renumber: the template's name for another field of the table counts too.
            other = _leading_name(text[_lead(text) :])
            named = other is not None and len(_letters(other[0])) >= _DAMAGED_MIN_LETTERS
        statement = (
            leading is not None
            and leading["number"].startswith("0")
            and field_id in ("01", *_STATEMENTS)
        )
        if named or (lettered and not dash) or field_id == "09" or statement:
            found.append(_Opener(index, field_id, start, named))
    first_lettered = next((o.index for o in found if o.named and "." in o.field_id), len(lines))
    numbered = {o.field_id for o in found if o.named and "." not in o.field_id}
    openers = {o.index for o in found}
    # A paper that prints the numbers prints them on every leading field.
    unnumbered = [field_id for field_id in _UNNUMBERED_LEADING if field_id not in numbered]
    first_words = {_first_word(name) for field_id in unnumbered for name in _names_of(field_id)}
    for index, line in enumerate(lines[:first_lettered]):
        if index in openers or not line.text[:1].isupper() or _first_word(line.text) not in first_words:
            continue
        text = _following(lines, index, 0)
        for field_id in unnumbered:
            if any(_name_pattern(name).match(text) for name in _names_of(field_id)):
                found.append(_Opener(index, field_id, 0, True))
                break
    return sorted(found, key=lambda opener: opener.index)


def _accepted(openers: list[_Opener], lines: Sequence[TextLine]) -> list[_Opener]:
    """The openers that open a field: those the template's name follows, and those with a number alone that is
    the next one of its part, or the first one after the title of its part. A named one out of order between
    two that are in order is a citation, unless it is the first one after the title of its part."""
    kept: list[_Opener] = []
    # The place in the table of the next named opener after each.
    next_named: list[tuple | None] = [None] * len(openers)
    for position in range(len(openers) - 2, -1, -1):
        below = openers[position + 1]
        next_named[position] = field_order(below.field_id) if below.named else next_named[position + 1]
    titles: dict[str, list[int]] = {}
    for index, line in enumerate(lines):
        if title := _LOOSE_PART_TITLE.match(_BEFORE_PART_TITLE.sub("", line.text)):
            titles.setdefault(title["letter"], []).append(index)
    # Whether the paper numbers its statements by a list of its own, which starts at 01 again.
    own_list = False
    for opener, after in zip(openers, next_named, strict=True):
        previous = kept[-1] if kept else None
        if not opener.named and previous and previous.field_id.isdigit():
            # Tables 3 and 4 number the leading fields I.01 to I.08: "I.2" after field 01 is field 02.
            following = int(previous.field_id) + 1
            if opener.field_id == f"I.{following}":
                opener = replace(opener, field_id=f"{following:02d}")
        if "." in opener.field_id and not _names_of(opener.field_id):
            continue
        order = field_order(opener.field_id)
        before = field_order(previous.field_id) if previous else None
        part, _, number = opener.field_id.partition(".")
        above = titles.get(part, [])
        titled = (
            number == "1"
            and previous is not None
            and before < order
            and bisect_right(above, previous.index) < bisect_right(above, opener.index)
        )
        if opener.named:
            out_of_order = before and after and before < after and not before < order <= after
            if out_of_order and order != before and not titled:
                continue
        elif opener.field_id == "09":
            # The template leaves field 09 without a name.
            if previous is None or previous.field_id not in ("07", "08"):
                continue
        elif "." not in opener.field_id:
            own_list = own_list or opener.field_id == "01"
            follows = previous and previous.field_id.isdigit() and int(previous.field_id) + 1
            if own_list or follows != int(opener.field_id) or (after and after <= order):
                continue
        else:
            if previous is None or (after and after <= order):
                continue
            if previous.field_id != f"{part}.{int(number) - 1}" and not titled:
                continue
        kept.append(opener)
    return kept


def _opened_part(text: str) -> str | None:
    """The letter of the part whose title the line is."""
    text = _BEFORE_PART_TITLE.sub("", text)
    if title := _PART_OPENING.match(text):
        return (title["letter"] or title["aa"]).upper()
    bare = _BARE_PART_TITLE.match(text)
    return bare["letter"].upper() if bare else None


def read_pdf_fields(lines: Sequence[TextLine], unread: Sequence[int] = ()) -> list[NumberedField]:
    """The numbered fields in the text lines of a PDF (read_pdf)."""
    return read_pdf(lines, unread).fields


def _unread_part(text: str, part: str, read_parts: set[str], field_follows: bool) -> bool:
    """Whether the line is the title of the part after this one, none of whose fields the paper numbers: the
    author's text under it would otherwise run into the last field before it."""
    following = "A" if part.isdigit() else chr(ord(part[0]) + 1)
    if part == "S" or following in read_parts:
        return False
    title = _OWN_PART_TITLE.match(_BEFORE_PART_TITLE.sub("", text))
    if title:
        return title["letter"] == following
    return field_follows and _TITLE_WITHOUT_LETTER.match(text) is not None


def _as_read(text: str) -> str:
    """A line as the reader compares it: joined letters taken apart, one space between words."""
    return " ".join(text.translate(_JOINED_LETTERS).split())


def read_pdf(lines: Sequence[TextLine], unread: Sequence[int] = ()) -> PdfFields:
    """The numbered fields in the text lines of a PDF, in the order they first occur, repeated numbers merged,
    and the lines outside them, without page headers and footers.

    unread holds the pages, counted from 0, whose text could not be read: such a page may hold fields, so the
    field open before it ends there.
    """
    lines = [line._replace(text=line.text.translate(_JOINED_LETTERS).strip()) for line in lines]
    lines = _without_page_furniture(_with_joined_numbers(lines))
    accepted = _accepted(_openers(lines), lines)
    read_parts = {opener.field_id.split(".")[0] for opener in accepted}
    pieces: list[_Piece] = []
    for position, opener in enumerate(accepted):
        end = accepted[position + 1].index if position + 1 < len(accepted) else len(lines)
        first = opener.index + opener.skipped
        texts = [lines[first].text[opener.start :]]
        page = lines[first].page
        part = opener.field_id.split(".")[0]
        for index in range(first + 1, end):
            line = lines[index]
            if page is not None and line.page is not None and any(page < gap < line.page for gap in unread):
                end = index
                break
            page = line.page if line.page is not None else page
            if opened := _opened_part(line.text):
                # The title of another part ends the field. The title of its own part is a page header, and
                # the sustainability fields follow the title of the last part, whatever its letter.
                if opened == part or part == "S":
                    continue
                end = index
                break
            if _unread_part(line.text, part, read_parts, position + 1 < len(accepted)):
                end = index
                break
            if _COLUMN_HEADS.match(line.text):
                continue
            if opener.field_id == "01" and len(" ".join([*texts, line.text]).split()) > _DATE_WORDS:
                end = index
                break
            texts.append(line.text)
        if len(texts) > 1 and _SUMMARY_TITLE.match(texts[-1]):
            texts.pop()
        pieces.append(
            _Piece(opener.field_id, *_labelled(opener.field_id, _join(texts)), opener.index, end)
        )
    contents: dict[str, list[str]] = {}
    labels: dict[str, str] = {}
    inside: set[int] = set()
    for piece in _without_contents(pieces):
        labels[piece.field_id] = labels.get(piece.field_id) or piece.label
        contents.setdefault(piece.field_id, []).append(piece.answer)
        end = piece.end
        if piece.field_id == "01":
            # The date answers the field. What stands after it on the cover may be a statement of its own.
            end = next((i + 1 for i in range(piece.first, end) if has_calendar_date(lines[i].text)), end)
        inside.update(range(piece.first, end))
    fields = [
        NumberedField(field_id, labels[field_id], _merged(answers)) for field_id, answers in contents.items()
    ]
    outside = [None if index in inside else _as_read(line.text) for index, line in enumerate(lines)]
    return PdfFields(fields, tuple(line for line in outside if line is not None), _declined_parts(outside))


def _declined_parts(lines: Sequence[str | None]) -> dict[str, str]:
    """The text of each part whose title stands above "Not applicable" and a few lines at most, up to the
    title of the next part or the next field (given as None). Only the rest of the title may stand between
    them: below any other line, the words answer one item of the part. A title that repeats further down, as
    in a page header, declines nothing."""
    under_titles: list[tuple[str, list[str]]] = []
    part = None
    for line in lines:
        if line is None:
            part = None
        elif opened := _opened_part(line):
            part = opened
            under_titles.append((part, []))
        elif part:
            under_titles[-1][1].append(line)
    declined = {}
    with_text: set[str] = set()
    for letter, texts in under_titles:
        first = next((i for i, text in enumerate(texts) if not _goes_on_title(text)), None)
        if first is None or letter in with_text:
            continue
        with_text.add(letter)
        if len(texts) <= _NAME_LINES and opens_not_applicable(texts[first]):
            declined[letter] = "\n".join(texts[first:])
    return declined


@cache
def _title_words() -> frozenset[str]:
    """The words of the part titles, and "up", with which authors quote that of Part C ("drawing up")."""
    return frozenset({"up", *(_letters(word) for title in _PART_TITLES for word in title.split())})


def _goes_on_title(text: str) -> bool:
    """Whether a line under a part title holds nothing but further words of a title, or the dot leaders and
    page number of a table of contents."""
    if text and is_not_applicable(text):
        return False
    words = [_letters(word) for word in text.split()]
    return all(not word or word.isdigit() or word in _title_words() for word in words)


def text_outside_fields(text: str, outside: Sequence[str]) -> str:
    """The lines of a text that belong to no field, without part titles, with all lines of that of Part C, and
    without the entries of a table of contents: those that end in dot leaders, and a run of field names that
    hold nothing but a page number. A text of field names alone is none. A line of a few letters, such as
    "N/A", may be left out as part of that title too, so that the names of the fields above such answers stay
    a run of names."""
    kept, title = set(outside), _letters(_LONG_PART_TITLE)
    lines = [
        line
        for line in map(_as_read, text.splitlines())
        if line in kept
        and not is_contents_line(line)
        and _opened_part(line) is None
        and _letters(line) not in title
    ]
    listed: set[int] = set()
    start = index = 0
    while start < len(lines):
        entries, index = 0, start
        while index < len(lines) and (end := _contents_entry_end(lines, index)):
            entries, index = entries + 1, end
        if entries >= _CONTENTS_RUN:
            listed.update(range(start, index))
        start = max(index, start + 1)
    left = [line for index, line in enumerate(lines) if index not in listed]
    return "" if _only_names(_join(left)) else "\n".join(left)


def _only_names(text: str) -> bool:
    """Whether a text holds nothing but names of fields, each with at most the party it is about and a page
    number after it."""
    start = 0
    while start < len(text):
        body = text[start : start + _LONGEST_NAME]
        lead = _lead(body)
        name = _leading_name(body[lead:])
        if name is None:
            return False
        start += lead + name[1]
        rest = _AFTER_NAME.match(text[start : start + _LONGEST_NAME])
        start += rest.end() if rest else 0
    return True


def _contents_entry_end(lines: Sequence[str], index: int) -> int | None:
    """The line after an entry of a table of contents that starts on a line: the template's name for a field,
    with or without its number, and at most a page number after it."""
    number = _LETTERED.match(lines[index]) or _LEADING.match(lines[index])
    start = number.end() if number else 0
    text = ""
    for end in range(index, min(index + _NAME_LINES, len(lines))):
        text = _join([text, lines[end][start if end == index else 0 :]])
        body = text[_lead(text) :]
        if (name := _leading_name(body)) and _CONTENTS_ENTRY.match(body[name[1] :]):
            return end + 1
    return None


def _merged(answers: Sequence[str]) -> str:
    """The answers of a number that occurs more than once as one: two copies of the template that both decline
    ("N/A", "Not available") count as one of them, and a placeholder in one of them stays a placeholder. A
    copy that says "Unknown" follows one with an answer, or the whole would read as not known."""
    given = [answer for answer in answers if answer]
    if all(opens_not_applicable(a) or is_placeholder(a) or not_known(a) for a in given):
        return next((answer for answer in given if is_placeholder(answer)), given[0] if given else "")
    return "; ".join(sorted(given, key=not_known))


def _labelled(field_id: str, text: str) -> tuple[str, str]:
    """The label and the answer in the text after a field number. Columns that all hold "N/A", and the rest of
    a name longer than the template's, are no answer."""
    label, answer = _split_name(field_id, text)
    marker = _NOT_ANSWERED.search(answer)
    if marker and not re.search(r"\w", _COLUMNS.sub("", _NOT_ANSWERED.sub(" ", answer))):
        return label, marker[0]
    return label, _NAME_OF_PARTY.sub("", answer).strip() if label else answer


def _split_name(field_id: str, text: str) -> tuple[str, str]:
    """The text after a field number, split after the name of the field."""
    split = _with_template_label(NumberedField(field_id, "", text))
    if split.label:
        return split.label, split.content
    if found := _name_end(text, field_id):
        name, end = found
        answer = re.sub(r"^[\s:|)\]]+", "", text[end:])
        answer = " ".join([*_answering_words(text[:end], name), answer]).strip()
        if _NAME_GOES_ON.match(answer) and len(answer.split()) <= _UNANSWERED_WORDS:
            # A longer name than the template's, and no answer ("... of the operator of the trading platform
            # Not applicable").
            marker = next((m for m in _NOT_ANSWERED.finditer(answer) if m.end() == len(answer)), None)
            if marker:
                return f"{name} {answer[: marker.start()]}".strip(), marker[0]
        return name, answer
    if len(text.split()) <= _UNANSWERED_WORDS and (marker := _NOT_ANSWERED.search(text)):
        # A name the template does not use, or one that the two columns of the table run through ("Another
        # identifier Not applicable. required pursuant to applicable law"): the field is not answered.
        name = _join([text[: marker.start()], text[marker.end() :]])
        if marker.end() == len(text) or _similar_name(name, field_id):
            return name, marker[0]
    return "", text


def _answering_words(printed: str, name: str) -> list[str]:
    """The words of a damaged field name as printed that answer the field: a number or date that the name does
    not hold, "no" or "false", a language."""
    own = {_letters(word) for word in name.split()}
    numbers = re.sub(r"\D", "", name)
    taken = []
    for word in printed.split():
        letters = _letters(word)
        digits = re.sub(r"\D", "", letters)
        if letters not in own and (letters in _ANSWERING_WORDS or (digits and digits not in numbers)):
            taken.append(word)
    return taken


def _similar_name(text: str, field_id: str) -> bool:
    """Whether the text is close to the template's name for the field, or for another field of its part: a
    number that a narrow column breaks after its first digit reads as that of another field."""
    letters = _letters(text)
    part = field_id.split(".")[0]
    numbers = {field_id, *(n for table in FIELD_NAMES.values() for n in table if n.split(".")[0] == part)}
    return any(
        SequenceMatcher(None, letters, _letters(name), autojunk=False).ratio() >= _DAMAGED_SHARE
        for number in sorted(numbers)
        for name in _names_of(number)
    )


def _without_contents(pieces: list[_Piece]) -> list[_Piece]:
    """The fields without the entries of a table of contents, whose names would otherwise stand for a part
    that the paper itself leaves out.

    An entry is dropped where it holds dot leaders, where a page number stands after the name of a field that
    no number answers or in a list of contents (page numbers that never fall, over a run of fields), and where
    the field is answered elsewhere or the numbering of its part starts again later. A field without an answer
    that is none of these is printed blank and stays."""
    entries: list[tuple[_Piece, bool, int | None]] = []
    for piece in pieces:
        answer = piece.answer
        leaders = _LEADERS_FIRST.match(answer)
        if leaders:
            answer = answer[leaders.end() :].strip()
        elif last := _LEADERS_LAST.search(answer):
            leaders, before = last, answer[: last.start()].strip()
            answer = before if len(before.split()) > _UNANSWERED_WORDS else ""
        if leaders and not answer:
            continue
        bare = _CONTENTS_ENTRY.match(answer)
        page = int(bare["page"]) if bare and bare["page"] else None
        if page and not _takes_number(piece.field_id):
            continue
        entries.append((piece._replace(answer=answer), bool(bare), page))
    answered = {piece.field_id for piece, bare, _ in entries if not bare}
    listed = _contents_run([page for *_, page in entries])
    # The lowest place in the table that each part takes from here to the end of the paper.
    lowest: dict[str, tuple] = {}
    kept: list[_Piece] = []
    for index in range(len(entries) - 1, -1, -1):
        piece, bare, _ = entries[index]
        field_id = piece.field_id
        part, order = field_id.split(".")[0] if "." in field_id else "", field_order(field_id)
        starts_again = part in lowest and lowest[part] <= order
        lowest[part] = min(lowest.get(part, order), order)
        if not bare or not (field_id in answered or starts_again or index in listed):
            kept.append(piece)
    return kept[::-1]


def is_contents_line(text: str) -> bool:
    """Whether a line is an entry of a table of contents: it ends in dot leaders and a page number."""
    return bool(_LEADERS_LAST.search(text))


def _takes_number(field_id: str) -> bool:
    """Whether a number alone can answer the field in one of the tables."""
    if field_id in SUSTAINABILITY_FIELDS:
        return True
    return any(field_id in table and table[field_id].kind in _NUMBER_KINDS for table in FIELD_TYPES.values())


def _contents_run(pages: Sequence[int | None]) -> set[int]:
    """The places of the page numbers of a table of contents: in a run of fields that hold a number above zero
    and nothing else, none of them lower than the one before."""
    found: set[int] = set()
    start = 0
    for index in range(len(pages) + 1):
        page = pages[index] if index < len(pages) else None
        if page and (index == start or page >= (pages[index - 1] or 0)):
            continue
        if index - start >= _CONTENTS_RUN:
            found.update(range(start, index))
        start = index if page else index + 1
    return found


def is_field_layout(fields: Sequence[NumberedField], whitepaper_type: WhitepaperType) -> bool:
    """Whether the fields read from a PDF are the template's: enough of them carry its names, in enough of the
    parts of the regime's table."""
    parts = _PART_SECTIONS[whitepaper_type]
    lettered = [field for field in fields if "." in field.field_id and field.part in parts]
    named = [field for field in lettered if field.label]
    return (
        len(named) >= _MIN_NAMED_FIELDS
        and len({field.part for field in named}) >= _MIN_PARTS
        and len(named) >= _MIN_NAMED_SHARE * len(lettered)
    )


@cache
def _table_names() -> dict[WhitepaperType, dict[str, str]]:
    """The letters of each field name by table and field number, the leading fields by their two digits."""
    return {
        regime: {
            number.removeprefix("I.") if number.startswith("I.0") else number: _letters(name)
            for number, name in table.items()
        }
        for regime, table in FIELD_NAMES.items()
    }


def table_regime(fields: Sequence[NumberedField]) -> WhitepaperType | None:
    """The regime whose table the PDF prints: the one that gives at least 25 of the fields the name they
    carry, or at least three of the leading fields a name that cites the Article of its regime, and at least
    twice as many as any other table does. None where no table does."""
    tables = _table_names()
    named = {
        regime: {f.field_id for f in fields if f.label and table.get(f.field_id) == _letters(f.label)}
        for regime, table in tables.items()
    }
    statements = {}
    for regime, table in tables.items():
        others = {name for other, names in tables.items() if other is not regime for name in names.values()}
        statements[regime] = {n for n in named[regime] if "article" in table[n] and table[n] not in others}
    for least, found in ((_MIN_NAMED_FIELDS, named), (_MIN_NAMED_LEADING, statements)):
        (best, numbers), (_, second), *_ = sorted(found.items(), key=lambda item: -len(item[1]))
        if len(numbers) >= max(least, 2 * len(second)):
            return best
    return None
