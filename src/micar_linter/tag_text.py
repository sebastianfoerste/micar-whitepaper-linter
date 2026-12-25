"""Tagged facts compared with the answers a reader sees (ITS.TAG_TEXT_CONSISTENCY, ADR 0015).

Art. 2(1) of Implementing Regulation (EU) 2024/2984 has the fields of the template marked with Inline XBRL,
and its recital 6 gives the reason: one XHTML document that is machine-readable and human-readable at once. A
fact whose value differs from the answer its field shows gives the two readers two different white papers. The
loader reads the facts of a numbered-field draft with lxml (tagged_facts.py) and keeps them under the reserved
metadata key ``tagged_facts``; this module compares them with the field answers (``numbered_fields``) on the
standard library alone, so the playground's JSON path can import it.

Each fact belongs to the field that CONCEPT_FIELDS in mica_taxonomy.py gives its concept. The checks:

- a fact a reader sees shows text that its field's answer holds, so the tag sits on that field;
- a hidden fact (in ix:hidden or styled display:none) holds a value that its field's answer shows: its text or
  LEI, its true or false, its date, its codes, or the digits of its number;
- a fact a reader sees gives the value its text shows: true or false, a date, codes, a number (its text read
  as the draft writes it, times ten to its @scale); a number scaled by a thousand or more has a word for that
  magnitude in its answer, and a negative number a minus sign;
- an answered field has a fact, and a nil fact marks no answered field;
- the text facts of a field with text facts only cover at least half of a longer answer.

A hidden true or false value, date or code counts as shown only where the answer shows the same value in a
form this module reads: since 2026-12-16 the format checks judge the value of a field's facts in place of its
answer (tagged_values), so a hidden value that the answer does not show must give an issue here.

No message quotes the draft: issues name field numbers and the kind of value, and for an answered field
without a fact the elements that the regime's table has for that field (CONCEPT_FIELDS, TABLE_CONCEPTS).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from functools import cache

from micar_linter.mica_taxonomy import CONCEPT_FIELDS, TABLE_CONCEPTS
from micar_linter.placeholders import is_placeholder, opens_not_applicable
from micar_linter.predefined_texts import UTILITY_FIELD
from micar_linter.template_checks import (
    calendar_date_readings,
    comparable_value,
    field_codes,
    field_flag,
    iso_dates_in,
    number_readings,
)
from micar_linter.template_fields import FIELD_NAMES, field_order
from micar_linter.template_types import (
    AMOUNT,
    CODES,
    CURRENCY,
    CURRENCY_OR_DTI,
    DECIMAL,
    DURATION,
    ENERGY_KWH,
    ENERGY_OR_PERCENTAGE,
    FIELD_TYPES,
    FLAG,
    INTEGER,
    MEMBER_STATES,
    NOTIFICATION_DATE_FIELDS,
    PERCENTAGE,
    QUANTITY,
    SUSTAINABILITY_FIELDS,
)
from micar_linter.template_types import DATE as DATE_FIELD
from micar_linter.whitepaper import WhitepaperType

# The kinds of value a fact holds, by the type of its concept.
TEXT = "text"
LEI = "lei"
BOOLEAN = "boolean"
DATE = "date"
ENUMERATION = "enumeration"
NUMBER = "number"


@dataclass(frozen=True)
class TaggedFact:
    """One ix:nonNumeric or ix:nonFraction fact of the regime's table, as the comparison needs it.

    ``value`` is read from the fact: its text with continuations (TEXT), the LEI in capitals, "true" or
    "false", an ISO date, the template codes of its members separated by spaces (sorted), or the number in
    plain notation; None where the fact's format or members leave it unread. ``shown`` is the text a reader
    sees of the fact and its continuations, "" for a hidden fact.
    """

    concept: str
    field: str
    kind: str
    value: str | None
    shown: str
    hidden: bool
    nil: bool = False
    scale: int = 0
    negative: bool = False


_MAX_LISTED = 10
# The start of a fact's text, in letters and digits, that places it in a field's answer, and the least start
# that counts: a shorter text ("1", "EUR") can stand in any answer.
_START_CHARS = 60
_MIN_START_CHARS = 3
# Text concepts that hold a code where the answer can give the name: the ISO 3166-2 subdivision of an address.
_CODED_TEXT = "CountrySubdivision"
# The least an answer must hold, in letters and digits, before the share of it that facts cover is read.
_COVERAGE_MIN_CHARS = 80
_COVERAGE_SHARE = 0.5
_INVISIBLE = re.compile(r"[\u00ad\u200b\u200c\u200d\u2060\ufeff]")
_DIGIT_RUN = re.compile(r"\d+(?:[.,'\u00a0\u202f]\d+)*")
# The words for a thousand, a million and a billion that a number's answer can show, in English and German,
# and the unit prefixes k, M, G and T before Wh, t, g, l and m3.
_MAGNITUDE_WORDS = {
    3: re.compile(r"(?i:\b(?:thousands?|tsd|tausend)\b|(?<![\w.,])\d+\s?k\b|(?<![A-Za-z])k(?:wh|t|g|l)\b)"),
    6: re.compile(
        r"(?i:\b(?:millions?|mio|mn|mill|millionen)\b|(?<![\w.,])\d+\s?m\b)|(?<![A-Za-z])(?:MWh|Mt|Ml)\b"
    ),
    9: re.compile(r"(?i:\b(?:billions?|bn|mrd|milliarden?)\b)|(?<![A-Za-z])(?:GWh|Gt|Gl)\b"),
    12: re.compile(r"(?i:\b(?:trillions?|billionen)\b)|(?<![A-Za-z])TWh\b"),
}
_MINUS = re.compile(r"[-\u2212\u2012\u2013\u2014(]")


def _squeezed(text: str) -> str:
    """The letters and digits of a text in lower case, without accents' combining marks, spaces or signs, so
    that spacing, line breaks, hyphenation and markup inside a word do not count."""
    text = unicodedata.normalize("NFKC", _INVISIBLE.sub("", text)).casefold()
    return "".join(char for char in text if char.isalnum())


# An answer that opens by declining the field ("Not applicable, as ...", "Entfällt, da ...", "This field does
# not apply.", opens_not_applicable) gives no value.
_DECLINES = re.compile(r"^\W*(?:not\s+applicable|n/?a|nicht\s+anwendbar|entf(?:ä|ae)llt|none)\b", re.I)


def _answered(answer: str) -> bool:
    text = " ".join(answer.split())
    if not text or is_placeholder(text):
        return False
    return not opens_not_applicable(text) and not _DECLINES.match(text)


def _digits(number: str) -> str:
    """The significant digits of a number however it is written: "1.000,50", "1000.5" and "10005e-1" give
    "10005"; zero gives "0"."""
    digits = re.sub(r"\D", "", number.split("e")[0].split("E")[0]).strip("0")
    return digits or "0"


def _answer_digits(answer: str) -> set[str]:
    return {_digits(run) for run in _DIGIT_RUN.findall(answer)}


def _haystack(number: str, answer: str, labels: Mapping[str, str], regime: WhitepaperType) -> str:
    """The squeezed text of a field as a reader sees it: number, label, template name and answer, so a fact
    that also tags the label or the template name the loader split off its answer still counts as shown."""
    name = FIELD_NAMES[regime].get(number, "")
    return _squeezed(" ".join((number, labels.get(number, ""), name, answer)))


def _flag_field(number: str, regime: WhitepaperType) -> bool:
    """Whether the answer of the field is a true or false value that field_flag reads."""
    field = FIELD_TYPES[regime].get(number)
    if number == UTILITY_FIELD and regime is WhitepaperType.OTHER:
        return True
    return field is not None and (field.kind == FLAG or "true" in field.codes)


def _answer_codes(number: str, answer: str, regime: WhitepaperType) -> set[str] | None:
    """The codes the answer of a closed-list, Member State or currency field gives, "ERROR" read as "EROR",
    and "ALL" for all Member States; None where the field has no such list or the answer gives none."""
    field = FIELD_TYPES[regime].get(number)
    if field is None:
        return None
    if field.kind == CODES:
        codes = {"EROR" if code == "ERROR" else code for code in field_codes(number, answer, regime)}
        return codes or None
    if field.kind in (MEMBER_STATES, CURRENCY, CURRENCY_OR_DTI):
        value = comparable_value(number, answer, regime)
        if value is None:
            return None
        return {code for readings in value for code in readings}
    return None


def _value_issue(fact: TaggedFact, answer: str, regime: WhitepaperType) -> str | None:
    """The kind of value in which the fact differs from its field's answer, or None. A hidden fact also
    differs where the answer shows no value of its kind that this module reads: the format checks judge its
    value (tagged_values), so a value the reader never sees would otherwise pass unnoticed. A fact a reader
    sees reports a value read from its own text, so an answer in a form this module does not read is no
    issue."""
    if fact.value is None:
        return None
    number = fact.field
    if fact.kind == BOOLEAN and _flag_field(number, regime):
        flag = field_flag(number, answer, regime)
        if flag is None:
            return BOOLEAN if fact.hidden else None
        if fact.value != ("true" if flag else "false"):
            return BOOLEAN
    elif fact.kind == DATE:
        dates = {day.isoformat() for day in iso_dates_in(answer)}
        if fact.hidden:
            dates |= {day.isoformat() for day in calendar_date_readings(answer)}
            if fact.value not in dates:
                return DATE
        elif dates and fact.value not in dates:
            return DATE
    elif fact.kind == ENUMERATION:
        field = FIELD_TYPES[regime].get(number)
        if field is None:
            return None
        codes = _answer_codes(number, answer, regime)
        if codes is None:
            return ENUMERATION if fact.hidden else None
        if "ALL" in codes:
            # "All Member States" is not compared with the list of members a fact names.
            return None
        mine = set(fact.value.split())
        differs = not mine <= codes if field.kind in (CURRENCY, CURRENCY_OR_DTI) else mine != codes
        if differs:
            return ENUMERATION
    elif fact.kind == NUMBER:
        if fact.hidden:
            return NUMBER if _digits(fact.value) not in _answer_digits(answer) else None
        return None if _shown_number_matches(fact) else NUMBER
    return None


def _shown_number_matches(fact: TaggedFact) -> bool:
    """Whether the number a reader sees in the fact's text, times ten to its @scale and with its @sign, is a
    value the fact reports. A transformation format that reads the decimal separator otherwise than the text
    writes it ("0.05" read with a comma as decimal separator) gives another value. A text that is no number
    this module reads counts as a match."""
    readings = number_readings(fact.shown)
    if not readings or len(readings) != 1 or fact.value is None:
        return True
    try:
        value = Decimal(fact.value)
    except InvalidOperation:
        return True
    factor = Decimal(10) ** fact.scale * (-1 if fact.negative else 1)
    return any(Decimal(reading) * factor == value for reading in readings[0])


# The kinds of fact whose value a format check reads in place of the answer, by the kind of the field
# (template_types.py). Text and LEI facts are left out: they report the text the page shows, which the loader
# reads with the line breaks of the layout and the fact reader without them, so the answer serves better.
_VALUE_FACTS: dict[str, tuple[str, ...]] = {
    DATE_FIELD: (DATE,),
    FLAG: (BOOLEAN,),
    CODES: (ENUMERATION, BOOLEAN),
    MEMBER_STATES: (ENUMERATION,),
    CURRENCY: (ENUMERATION,),
    CURRENCY_OR_DTI: (ENUMERATION,),
    DURATION: (NUMBER,),
    AMOUNT: (NUMBER,),
    INTEGER: (NUMBER,),
    DECIMAL: (NUMBER,),
    ENERGY_KWH: (NUMBER,),
    PERCENTAGE: (NUMBER,),
    QUANTITY: (NUMBER,),
    ENERGY_OR_PERCENTAGE: (NUMBER,),
}
_CODE_FIELDS = (CODES, MEMBER_STATES, CURRENCY, CURRENCY_OR_DTI)


def _value_kind(number: str, regime: WhitepaperType) -> str | None:
    """The data type of a field that a format check reads: the date of notification, a typed field of the
    regime's table or a sustainability indicator."""
    if number == NOTIFICATION_DATE_FIELDS[regime]:
        return DATE_FIELD
    if field := FIELD_TYPES[regime].get(number):
        return field.kind
    if number in SUSTAINABILITY_FIELDS:
        return SUSTAINABILITY_FIELDS[number][2]
    return None


def tagged_values(
    facts: tuple[TaggedFact, ...], answers: Mapping[str, str], regime: WhitepaperType
) -> dict[str, str]:
    """The value each typed field reports in its Inline XBRL facts, in the form the format checks read in
    place of the answer (owner decision of 2026-12-16): an ISO date, true or false, the template codes
    separated by commas, or the number in plain notation with @scale and @sign applied.

    A field counts only where its answer gives a value a reader sees (not empty, a placeholder or not
    applicable, which the presence checks report), every fact of a kind that fits its data type is read, and
    those facts report one value (codes: one list). Where no fact fits, a fact is unread or nil, or the facts
    report different values, the field is left out and the format checks read its answer."""
    by_field: dict[str, list[TaggedFact]] = {}
    for fact in facts:
        by_field.setdefault(fact.field, []).append(fact)
    values: dict[str, str] = {}
    for number, field_facts in by_field.items():
        kind = _value_kind(number, regime)
        fitting = _VALUE_FACTS.get(kind or "", ())
        given = [fact for fact in field_facts if fact.kind in fitting and not fact.nil]
        if not given or any(fact.value is None for fact in given):
            continue
        if not _answered(str(answers.get(number, ""))):
            continue
        if kind in _CODE_FIELDS:
            values[number] = ", ".join(sorted({code for fact in given for code in str(fact.value).split()}))
            continue
        distinct = {str(fact.value) for fact in given}
        if len(distinct) == 1:
            values[number] = distinct.pop()
    return values


def _magnitude_shown(scale: int, answer: str) -> bool:
    pattern = _MAGNITUDE_WORDS.get(scale)
    return pattern is not None and bool(pattern.search(answer))


def _sign_shown(fact: TaggedFact, answer: str) -> bool:
    """Whether a minus sign or an opening bracket stands right before the fact's text in its answer."""
    shown = " ".join(fact.shown.split())
    text = " ".join(answer.split())
    start = text.find(shown) if shown else -1
    while start >= 0:
        if _MINUS.search(text[max(0, start - 3) : start]):
            return True
        start = text.find(shown, start + 1)
    return False


# The number of each regime's table in the Annex to Implementing Regulation (EU) 2024/2984.
_TABLE_NUMBERS = {WhitepaperType.OTHER: 2, WhitepaperType.ART: 3, WhitepaperType.EMT: 4}


@cache
def table_elements(regime: WhitepaperType) -> Mapping[str, frozenset[str]]:
    """The elements that the regime's table has for each of its fields: CONCEPT_FIELDS read the other way
    round, for the elements in TABLE_CONCEPTS alone. A field has one to four elements (an address with its
    country and subdivision, a target in a currency or in units); which of them an answer needs is for the
    taxonomy's own assertions, which are not evaluated here (ADR 0004)."""
    elements: dict[str, set[str]] = {}
    for concept in TABLE_CONCEPTS[regime]:
        elements.setdefault(CONCEPT_FIELDS[concept], set()).add(concept)
    return {number: frozenset(names) for number, names in elements.items()}


def _listed(fields: set[str] | Mapping[str, set[str] | frozenset[str]], is_de: bool) -> str:
    """At most _MAX_LISTED field numbers in table order, each with the kinds of value a mapping gives it."""
    ordered = sorted(fields, key=field_order)
    items = [
        f"{number} ({', '.join(sorted(fields[number]))})" if isinstance(fields, Mapping) else number
        for number in ordered[:_MAX_LISTED]
    ]
    rest = len(ordered) - _MAX_LISTED
    more = (f" und {rest} weitere" if is_de else f" and {rest} more") if rest > 0 else ""
    return ", ".join(items) + more


def _field_word(count: int, is_de: bool) -> str:
    if is_de:
        return "Feld" if count == 1 else "Felder"
    return "Field" if count == 1 else "Fields"


_KIND_NAMES = {
    BOOLEAN: ("true oder false", "true or false"),
    DATE: ("Datum", "date"),
    ENUMERATION: ("Code", "code"),
    NUMBER: ("Zahl", "number"),
}


def _typed_value_shown(number: str, answer: str, regime: WhitepaperType) -> bool:
    """Whether the answer of a field with a data type, a closed list or an indicator type gives a value of
    that type, which a nil fact then leaves out of the machine-readable data."""
    if number not in FIELD_TYPES[regime] and number not in SUSTAINABILITY_FIELDS:
        return False
    return comparable_value(number, answer, regime) is not None


def tag_text_issues(
    facts: tuple[TaggedFact, ...],
    answers: Mapping[str, str],
    labels: Mapping[str, str],
    regime: WhitepaperType,
    is_de: bool,
    visible_text: str = "",
) -> tuple[str, tuple[str, ...]]:
    """The status and issues of ITS.TAG_TEXT_CONSISTENCY for the facts of a numbered-field draft: missing
    without a fact of the regime's table, review where a fact and the answers differ, pass otherwise.

    ``visible_text`` is the whole text of the file as a reader sees it. The field answers come from the
    layout, which can lose or move text; a hidden text found anywhere in the visible text counts as shown, and
    a fact a reader sees counts as misplaced only where its text starts in the answer to another field."""
    if not facts:
        table = _TABLE_NUMBERS[regime]
        return "missing", (
            f"Kein Fakt in der Datei ist mit einem Element der Tabelle {table} der ESMA-Taxonomie für MiCA "
            "ausgezeichnet, sodass kein Tag mit einer Antwort verglichen werden kann; COMMON.IXBRL_TAGGING "
            "prüft das Format."
            if is_de
            else f"No fact in the file is tagged with an element of Table {table} of the ESMA MiCA taxonomy, "
            "so no tag can be compared with an answer; COMMON.IXBRL_TAGGING checks the format.",
        )

    haystacks = {number: _haystack(number, str(answer), labels, regime) for number, answer in answers.items()}
    visible = _squeezed(visible_text)
    elsewhere: set[str] = set()
    hidden_text: set[str] = set()
    values: dict[str, set[str]] = {}
    scaled: set[str] = set()
    unsigned: set[str] = set()
    nil_answered: set[str] = set()
    by_field: dict[str, list[TaggedFact]] = {}
    for fact in facts:
        by_field.setdefault(fact.field, []).append(fact)
        answer = str(answers.get(fact.field, ""))
        answered = _answered(answer)
        if fact.nil:
            if answered and _typed_value_shown(fact.field, answer, regime):
                nil_answered.add(fact.field)
            continue
        haystack = haystacks.get(fact.field) or _haystack(fact.field, answer, labels, regime)
        if not fact.hidden and fact.kind != BOOLEAN:
            # A true or false fact can wrap any text (a statement, a table of contents) with a fixed format.
            start = _squeezed(fact.shown)[:_START_CHARS]
            if len(start) >= _MIN_START_CHARS and start not in haystack:
                if any(start in other for number, other in haystacks.items() if number != fact.field):
                    elsewhere.add(fact.field)
                continue
        elif (
            fact.hidden and fact.kind in (TEXT, LEI) and fact.value and not fact.concept.endswith(_CODED_TEXT)
        ):
            wanted = _squeezed(fact.value)
            if wanted and wanted not in haystack and wanted not in visible:
                hidden_text.add(fact.field)
                continue
        if fact.field not in answers:
            # A hidden value for a field the draft does not show at all is a value the reader never sees.
            if fact.hidden and fact.kind not in (TEXT, LEI) and fact.value:
                values.setdefault(fact.field, set()).add(fact.kind)
            continue
        if not answered:
            continue
        if kind := _value_issue(fact, answer, regime):
            values.setdefault(fact.field, set()).add(kind)
        if fact.kind == NUMBER and not fact.hidden:
            if fact.scale > 0 and not _magnitude_shown(fact.scale, answer):
                scaled.add(fact.field)
            if fact.negative and not _sign_shown(fact, answer):
                unsigned.add(fact.field)

    elements = table_elements(regime)
    untagged = {
        number
        for number, answer in answers.items()
        if number in elements and number not in by_field and _answered(str(answer))
    }
    # The elements of the table for each untagged field, so the issue names the tags that are missing. Where
    # a listed field has several, the issue says that it does not decide which of them the answer needs.
    untagged_elements = {number: elements[number] for number in untagged}
    several = any(
        len(untagged_elements[number]) > 1 for number in sorted(untagged, key=field_order)[:_MAX_LISTED]
    )
    table = _TABLE_NUMBERS[regime]
    untagged_german = (
        "Das Feld ist beantwortet, aber kein Fakt zeichnet die Antwort aus. Elemente der Tabelle "
        f"{table} der ESMA-Taxonomie für MiCA zu dem Feld: {_listed(untagged_elements, True)}."
    )
    untagged_english = (
        "The field is answered, but no fact tags the answer. Elements of Table "
        f"{table} of the ESMA MiCA taxonomy for the field: {_listed(untagged_elements, False)}."
    )
    if several:
        untagged_german += (
            " Wo mehrere Elemente genannt sind, wird hier nicht geprüft, welche davon die Antwort braucht."
        )
        untagged_english += (
            " Where more than one element is named, which of them the answer needs is not checked here."
        )
    partial = set()
    for number, field_facts in by_field.items():
        answer = str(answers.get(number, ""))
        given = [fact for fact in field_facts if not fact.nil]
        shown = [fact for fact in given if not fact.hidden]
        if not _answered(answer) or not shown or any(fact.kind != TEXT for fact in given):
            continue
        whole = len(_squeezed(answer))
        covered = sum(len(_squeezed(fact.shown)) for fact in shown)
        if whole >= _COVERAGE_MIN_CHARS and covered < _COVERAGE_SHARE * whole:
            partial.add(number)

    kinds = {
        number: {_KIND_NAMES[kind][0 if is_de else 1] for kind in found} for number, found in values.items()
    }
    # Each issue type: the fields it names, then its German and its English sentence after the list.
    messages = (
        (
            elsewhere,
            "Der ausgezeichnete Text eines Fakts steht nicht in der Antwort auf das Feld; der Tag kann auf "
            "der Antwort eines anderen Felds liegen.",
            "The tagged text of a fact does not appear in the answer to the field; the tag may sit on the "
            "answer to another field.",
        ),
        (
            hidden_text,
            "Ein verborgener Fakt enthält einen Text oder ein LEI, den die Antwort nicht zeigt.",
            "A hidden fact holds a text or LEI that the answer does not show.",
        ),
        (
            kinds,
            "Der ausgezeichnete Wert weicht von dem Wert ab, den die Antwort zeigt, oder die Antwort zeigt "
            "keinen.",
            "The tagged value differs from the value the answer shows, or the answer shows none.",
        ),
        (
            scaled,
            "Die ausgezeichnete Zahl ist mit @scale vervielfacht (um tausend oder mehr), die Antwort nennt "
            "aber kein Wort für diese Größenordnung (Tausend, Millionen, Milliarden).",
            "The tagged number is multiplied by @scale (by a thousand or more), but the answer gives no word "
            "for that magnitude (thousand, million, billion).",
        ),
        (
            unsigned,
            "Die ausgezeichnete Zahl ist negativ (@sign), die Antwort zeigt aber kein Minuszeichen davor.",
            "The tagged number is negative (@sign), but the answer shows no minus sign before it.",
        ),
        (
            nil_answered,
            "Das Feld ist beantwortet, sein Fakt ist aber nil, sodass die maschinenlesbaren Daten keinen "
            "Wert enthalten.",
            "The field is answered, but its fact is nil, so the machine-readable data hold no value for it.",
        ),
        (untagged, untagged_german, untagged_english),
        (
            partial,
            "Die Textfakten decken weniger als die Hälfte der Antwort ab; der Rest ist nicht ausgezeichnet.",
            "The text facts cover less than half of the answer; the rest is not tagged.",
        ),
    )
    issues = tuple(
        f"{_field_word(len(fields), is_de)} {_listed(fields, is_de)}: {german if is_de else english}"
        for fields, german, english in messages
        if fields
    )
    return ("review" if issues else "pass"), issues
