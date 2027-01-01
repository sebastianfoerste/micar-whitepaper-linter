"""Fields that print sub-headings and answer none of them.

A white paper prints "Identity", "Business address" and "Function" under the field for the members of the
management body (A.12, B.10, C.10 of Table 2), and an address or an amount in parts too. A field that says
under each of them only "N/A", "Unknown" or "TBD" holds words, but no answer.

The reading is closed: every word of the field must be a sub-heading listed here, a row count or a mark with
its time or reason. One other word can be the answer, and the field then stays as it is.
"""

from __future__ import annotations

import itertools
import re
from functools import lru_cache

from micar_linter.placeholders import _CANNOT_BE, _SAYS_UNKNOWN, declined, is_placeholder, not_known

# The columns of the table of persons, the parts of an address and of an amount, as ESMA's Excel show case and
# published white papers word them ("Registered addess" and "Goasl" are the show case's own spelling), and the
# German words for persons and addresses.
_HEADING = (
    r"(?:(?:full\s+|first\s+|last\s+|family\s+)?names?(?:\s+of\s+(?:the\s+)?(?:company|entity|member|person))?"
    r"|surname|identity|functions?|roles?|positions?|type\s+of\s+person|domicile(?:\s+of\s+(?:the\s+)?company)?"
    r"|(?:business\s+|head\s+office\s+|postal\s+|registered\s+)?add?r?esse?s?"
    r"(?:\s+of\s+(?:the\s+)?(?:company|person))?"
    r"|country(?:\s+of\s+(?:domicile|incorporation|registration|residence))?|sub-?\s?division|city|street"
    r"|(?:post|postal|zip)\s?code"
    r"|(?:fees?|goals?|goasl|targets?)\s+expressed\s+in\s+(?:currency|units|digital\s+token\s+identifier)"
    r"|(?:vor|nach)?name|identit(?:ä|ae)t|funktion|rolle|stellung|art\s+der\s+person|land|sitz|ort|region"
    r"|(?:eingetragene\s+)?anschrift|gesch(?:ä|ae)ftsa(?:nschrift|dresse)|stra(?:ß|ss)e|postleitzahl|plz"
    r")(?![\w-])"
)
# "Line ID", "Line ID: 1", "Member #1", "Person 2". "Member" without a number can be the answer to "Function".
_ROW = (
    r"(?:line\s+id(?:(?:\s*[:#])?\s*(\d{1,3})(?![\w%]|[.,]\d))?"
    r"|(?:member|person|mitglied|zeile)(?:\s*#)?\s*(\d{1,3}))(?!\w)"
)
_ROW_NUMBER = re.compile(r"(\d{1,3})(?![\w%]|[.,]\d)")
# "NA" in capitals only; beside "Country" it can be the code of Namibia (_COUNTRY).
_NOT_APPLICABLE = (
    r"(?:n\s?/\s?a|n\.\s?a|k\.\s?a|(?-i:NA)|not\s+(?:applicable|available)"
    r"|(?:this\s+(?:field|item)\s+)?does\s+not\s+apply|none|nil|entf(?:ä|ae)llt"
    r"|nicht\s+(?:anwendbar|zutreffend|verf(?:ü|ue)gbar)|keine(?:\s+angaben?)?)(?![\w/])"
)
_BLANK = re.compile(
    r"\[\s*(?:[●•…]|\.{3}|insert\b[^\]]*)\s*\]|[●•…]|\.{3}|n\.\s?n\."
    r"|(?:t\.?\s?b\.?\s?[acd]|x{2,}|noch\s+offen|folgt|wird\s+nachgereicht"
    r"|to\s+be\s+(?:announced|advised|confirmed|determined|provided))(?!\w)",
    re.I,
)
_COUNTRY = re.compile(r"(?<!\w)(?:country|domicile|land|sitz)(?!\w)", re.I)
# The country codes "IT", "NO" and "ES" and the answer "No" in the cell before a mark are not its first word.
_OTHER_CELL = re.compile(r"(?:ES|IT|NO)\s+\S*[a-z]|[Nn]o\s+[Ii]nformation\s+not\b")

# What may follow a mark: the sources searched, the time, one of these in brackets, a reason. All but the
# reason are written out, so that the answer in the next cell is not taken for a part of them.
_DATE = (
    r"(?:\d{4}-\d\d-\d\d|\d{1,2}[./]\d{1,2}[./]\d{2,4}"
    r"|(?:\d{1,2}\.?\s+)?(?:jan|feb|mar|mär|apr|may|mai|jun|jul|aug|sep|oct|okt|nov|dec|dez)[a-z]*\.?,?\s+"
    r"(?:\d{1,2},\s+)?\d{4})"
)
_PAPER = r"(?:\s+(?:of\s+)?(?:the|this)\s+(?:crypto-?asset\s+)?(?:white\s?paper|document))"
_TIME = (
    r"(?:at\s+present|(?:at|by)\s+(?:the|this)\s+(?:(?:current|present)\s+)?(?:date|moment|point|stage|time)"
    r"(?:\s+in\s+time)?(?:\s+of\s+(?:the\s+)?(?:drafting|drawing\s+up|notification|preparation|preparing"
    rf"|publication|writing))?{_PAPER}?"
    rf"|as\s+(?:of|at)\s+(?:now|today|(?:the|this)\s+date{_PAPER}?|{_DATE})|as\s+(?:of\s+)?yet|so\s+far|yet"
    rf"|for\s+(?:now|the\s+(?:moment|present|time\s+being))|until\s+(?:now|today|{_DATE})"
    rf"|(?:during|when|while)(?:\s+the)?\s+(?:drafting|drawing\s+up|preparation|preparing|writing){_PAPER}?"
    r"|bislang|bisher|derzeit|zurzeit|zur\s+zeit|zum\s+(?:\w+\s+)?(?:stichtag|zeitpunkt)"
    r"(?:\s+der\s+(?:ausarbeitung|erstellung|veröffentlichung)(?:\s+(?:des|dieses)\s+white\s?papers?)?)?)(?![\w-])"
)
_SOURCE = r"(?:(?!(?:information|quellen|sources)\b)[\w-]+\s+){0,3}(?:information|quellen|sources)(?![\w-])"
_SOURCES = rf"(?:aus|based\s+on|from|in)\s+{_SOURCE}"
_CAPITALS = r"(?-i:White\s?[Pp]aper|WHITE\s?PAPER)"
_BRACKET = (
    rf"\(\s*(?:n/a|{_DATE}|{_TIME}|{_SOURCES}|{_SOURCE}"
    r"|(?:see|siehe)\s+(?:abschnitt|feld|field|item|part|section|teil)\s+[\w.]+)\s*\)"
)
_DETAILS = (
    rf"(?:\s+{_SOURCES})?(?:,?\s+{_TIME}){{0,3}}(?:\s+(?:available|bekannt|verf(?:ü|ue)gbar|vorhanden)(?!\w))?"
    rf"(?:\s*{_BRACKET})?"
)
_REASON = (
    r"(?:\s*,|\s+[-\u2013\u2014])?\s+(?:as|because|da|due|given|mangels|see|siehe|since|wegen|weil)(?![\w-])"
)
_MARK = re.compile(rf"(?P<mark>(?:{_SAYS_UNKNOWN}|{_CANNOT_BE})(?!\w)|{_NOT_APPLICABLE}){_DETAILS}", re.I)
_REASON_OPENS = re.compile(_REASON, re.I)
# A reason runs to the next full stop, sub-heading or row. "The position is vacant" in it is no sub-heading.
_REASON_ENDS = rf"[;|]|\.(?!\w)|(?<!\w)(?:{_HEADING}|{_ROW})"
_NAMED = (
    r"(?<!\w)(?:an?|any|its|no|the|their|this|das|dem|den|der|die|eine?|ihre?|keinen?|seine?)"
    rf"\s+{_HEADING}"
)
_REASON_TEXT = re.compile(rf"(?:{_NAMED}|(?!{_REASON_ENDS}).)*", re.I)
# In a row of cells without sub-headings between them, the next mark and a capital, as a name has, end it too.
_CELL_REASON_TEXT = re.compile(
    rf"(?:(?!{_REASON_ENDS}|(?<!\w)(?:{_SAYS_UNKNOWN}|{_NOT_APPLICABLE}))"
    rf"(?:(?-i:[^A-ZÄÖÜ])|{_CAPITALS}))*",
    re.I,
)
_HEADING_HERE = re.compile(_HEADING, re.I)
_ROW_HERE = re.compile(_ROW, re.I)
# Punctuation between the parts, but no blank: "[●]", "[insert name]", "...".
_BETWEEN = re.compile(
    r"(?:[\s:|,;()\]•·/\-\u2013\u2014]|\.(?!\.\.)|\[(?!\s*(?:insert\b|[●•…]|\.{3})))*", re.I
)
_COLON_OR_DASH = re.compile(r"[\s|]*(?::|[-\u2013\u2014](?:[\s|]|$))")


def without_sub_headings(text: str) -> str:
    """What a field says where none of its sub-headings has an answer, and any other text as it is.

    "Identity N/A Function N/A" gives "N/A": each mark once, on a line of its own, so that the other checks
    read the field as they read the bare mark. A placeholder under one sub-heading leaves the field open, so
    it alone is given where the others hold "N/A" or "Unknown". Sub-headings and row counts with nothing under
    them give an empty text, or "-" where a dash stands there. A mark after a row count ("Line ID 1: N/A") and
    one mark repeated ("N/A N/A N/A") are read in the same way. A field with an answer under one sub-heading
    ("Address Unknown Country Malta") stays as it is. unanswered_required_headings names the printed
    required sub-headings of such a field that still hold no answer."""
    start = _end(_BETWEEN, text, 0)
    if any(pattern.match(text, start) for pattern in (_HEADING_HERE, _MARK, _BLANK, _ROW_HERE)):
        return _marks_only(text)
    return text


def _end(pattern: re.Pattern[str], text: str, position: int) -> int:
    found = pattern.match(text, position)
    return found.end() if found else position


@lru_cache(maxsize=512)  # every rule asks for every field (_answers in linter.py)
def _marks_only(text: str) -> str:
    flat = " ".join(text.replace("\n", " | ").split())
    marks: list[str] = []
    headings = marked = rows = 0  # sub-headings, those followed by a colon or dash, and row counts
    columns = cells = 0  # the sub-headings of a table's head, and the marks since the last row number
    row: int | None = None
    counts_rows = punctuated = False
    last = ""
    position = _end(_BETWEEN, flat, 0)
    while position < len(flat):
        if heading := _HEADING_HERE.match(flat, position):
            columns = columns + 1 if last in ("heading", "row") and not punctuated else 1
            headings, cells, last, position = headings + 1, 0, "heading", heading.end()
            punctuated = bool(_COLON_OR_DASH.match(flat, position))
            marked += punctuated
        elif mark := _mark(flat, position, in_table=columns > 1):
            marks.append(mark[0])
            cells, last, position = cells + 1, "mark", mark[1]
        elif found := _ROW_HERE.match(flat, position):
            in_cell = columns > 1 and last in ("mark", "number") and cells < columns
            if found[2] and (last == "heading" or in_cell):
                return text  # "Function: Member", with the number of the next row after it
            number = found[1] or found[2]
            row, counts_rows = int(number) if number else None, True
            rows, columns, punctuated, last, position = rows + 1, 0, False, "row", found.end()
        elif counts_rows and (found := _ROW_NUMBER.match(flat, position)):
            number = int(found[1])
            in_head = last == "row" and row in (None, number)
            full = last == "heading" or (last == "mark" and cells == columns)
            next_row = columns > 1 and full and number == (row or 0) + 1
            if not in_head and not next_row:
                return text
            row, cells, last, position = number, 0, "number" if next_row else "row", found.end()
        else:
            return text
        position = _end(_BETWEEN, flat, position)
    if "NA" in marks and _COUNTRY.search(flat):
        return text
    if marks and (headings or rows or (len(marks) > 1 and len(set(marks)) == 1)):
        kept = [mark for mark in marks if is_placeholder(mark)] or marks
        return "\n".join(dict.fromkeys(kept))
    if marks or not (rows or headings > 1) or "," in flat:
        return text
    # "Functions: identity" is an answer; "Identity Function", "Identity: Function:" and "Identity Function -"
    # are none.
    dash = bool(re.search(r"[-\u2013\u2014]$", flat))
    if marked in (0, headings) or (dash and columns == headings):
        return "-" if dash else ""
    return text


def _mark(text: str, position: int, *, in_table: bool) -> tuple[str, int] | None:
    """The mark at this place with its time or reason, and where it ends."""
    if blank := _BLANK.match(text, position):
        return blank[0], blank.end()
    found = _MARK.match(text, position)
    if not found or _OTHER_CELL.match(text, position):
        return None
    end = found.end()
    if opens := _REASON_OPENS.match(text, end):
        end = _end(_CELL_REASON_TEXT if in_table else _REASON_TEXT, text, opens.end())
    said = text[position:end].strip(" ,")
    if end > found.end("mark") and (declined(said) or not_known(said)):
        return (found["mark"] if re.sub(r"\W", "", said[len(found["mark"]) :]).lower() == "na" else said), end
    return found["mark"], found.end("mark")


# Required parts of the table of persons and of an address. Amount parts are alternatives (currency, units
# or a digital token identifier), so an unanswered one beside an answered one is no gap. Sub-division, city,
# street and postcode of an address are optional.
_PERSON_HEADING = re.compile(
    r"(?:(?:full\s+|first\s+|last\s+|family\s+)?names?(?:\s+of\s+(?:the\s+)?(?:company|entity|member|person))?"
    r"|surname|identity|functions?|roles?|positions?"
    r"|(?:business\s+|head\s+office\s+|postal\s+|registered\s+)?add?r?esse?s?"
    r"(?:\s+of\s+(?:the\s+)?(?:company|person))?"
    r"|(?:vor|nach)?name|identit(?:ä|ae)t|funktion|rolle|stellung"
    r"|(?:eingetragene\s+)?anschrift|gesch(?:ä|ae)ftsa(?:nschrift|dresse))",
    re.I,
)
_ADDRESS_HEADING = re.compile(
    r"(?:(?:business\s+|head\s+office\s+|postal\s+|registered\s+)?add?r?esse?s?"
    r"(?:\s+of\s+(?:the\s+)?(?:company|person))?"
    r"|country(?:\s+of\s+(?:domicile|incorporation|registration|residence))?|land|sitz"
    r"|(?:eingetragene\s+)?anschrift|gesch(?:ä|ae)ftsa(?:nschrift|dresse))",
    re.I,
)
_AMOUNT_HEADING = re.compile(
    r"(?:fees?|goals?|goasl|targets?)\s+expressed\s+in\s+(?:currency|units|digital\s+token\s+identifier)",
    re.I,
)


def unanswered_required_headings(text: str) -> tuple[str, ...]:
    """The printed required sub-headings of a field that hold no answer, when another part answers.

    Empty where the field prints no such headings, where every required printed heading answers, where
    none of them answers (without_sub_headings then reads the field as the mark), or where the text cannot
    be split into the closed list of headings. Heading names are the template's words, never the answer.
    """
    parts = _heading_parts(text)
    if not parts:
        return ()
    required = [
        (heading, content)
        for heading, content in parts
        if not _AMOUNT_HEADING.fullmatch(heading)
        and (_PERSON_HEADING.fullmatch(heading) or _ADDRESS_HEADING.fullmatch(heading))
    ]
    if len({heading.casefold() for heading, _ in required}) < 2:
        return ()
    answered = {heading.casefold() for heading, content in required if _part_answers(content)}
    open_heads = [
        heading
        for heading, content in required
        if not _part_answers(content) and heading.casefold() not in answered
    ]
    if not answered or not open_heads:
        return ()
    return tuple(dict.fromkeys(open_heads))


def _part_answers(content: str) -> bool:
    text = content.strip(" \t:|-—,;")
    if not text or text in {"-", "\u2013", "\u2014"}:
        return False
    if is_placeholder(text) or declined(text) or not_known(text):
        return False
    return not (_BLANK.fullmatch(text) or _MARK.fullmatch(text))


_HEADING_FIND = re.compile(rf"(?<!\w)(?:{_HEADING})", re.I)


def _heading_parts(text: str) -> list[tuple[str, str]] | None:
    """Each printed sub-heading with the text under it, or None where the field is not in that layout.

    Pair and stacked layouts ("Identity: Alex Function: N/A", "Identity\\nAlex\\nFunction\\nN/A") are read.
    A table whose headings stand together as a head ("Identity Function Business address" then a row of
    cells) is not split: the cells cannot be assigned without guessing, so the field stays as it is.
    """
    flat = " ".join(text.replace("\n", " | ").split())
    matches = list(_HEADING_FIND.finditer(flat))
    if len(matches) < 2:
        return None
    for left, right in itertools.pairwise(matches):
        if _BETWEEN.fullmatch(flat[left.end() : right.start()]):
            return None
    parts = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(flat)
        parts.append((match.group(), flat[match.end() : end]))
    return parts
