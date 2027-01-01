"""Field-level checks of the numbered templates: predefined texts, data types, code lists and the
sustainability indicators of Delegated Regulation (EU) 2025/422.

The checks read the answers of a numbered-field draft (metadata key numbered_fields, with each field's label
under numbered_field_labels) and return issues; linter.py turns them into findings. They read the text a
reader sees. An Inline XBRL document can show a tagged value in another form than the value it reports (a
transformation turns "2 March 2026" into 2026-03-02), so a format issue here asks a reviewer to confirm the
tagged value; the checks do not read the tags. No issue quotes text from the draft.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Mapping
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import cache

from micar_linter.lei import has_valid_check_digits
from micar_linter.placeholders import (
    declined,
    is_not_applicable,
    is_placeholder,
    not_known,
    not_stated,
    opens_not_applicable,
)
from micar_linter.predefined_texts import (
    HEADINGS,
    PREDEFINED_TEXTS,
    UTILITY_FIELD,
    UTILITY_FLAG_FIELDS,
    UTILITY_STATEMENT,
)
from micar_linter.template_fields import FIELD_NAMES
from micar_linter.template_types import (
    AMOUNT,
    CODE_LIST_KINDS,
    CODE_NAMES,
    CODES,
    CURRENCY,
    CURRENCY_OR_DTI,
    DATE,
    DECIMAL,
    DTI,
    DURATION,
    ENERGY_KWH,
    ENERGY_OR_PERCENTAGE,
    ENERGY_THRESHOLD_KWH,
    FIELD_TYPES,
    FLAG,
    INTEGER,
    ISO_4217,
    LEI,
    MANDATORY_INDICATORS,
    MEMBER_STATES,
    MEMBER_STATES_BY_CODE,
    MIC,
    OPTIONAL_INDICATORS,
    OPTIONAL_SOURCE_GROUPS,
    PERCENTAGE,
    QUANTITY,
    SUPPLEMENTARY_INDICATORS,
    SUPPLEMENTARY_SOURCE_GROUPS,
    SUSTAINABILITY_FIELDS,
    FieldType,
)
from micar_linter.whitepaper import WhitepaperType

# --- Reading answers -------------------------------------------------------------------------------------

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
_INVISIBLE = re.compile(r"[\u00ad\u200b\u200c\u200d\u2060\ufeff]")


def _words(text: str) -> list[str]:
    """The words of a text in lower case, with umlauts written out and every other character a separator."""
    text = _INVISIBLE.sub("", unicodedata.normalize("NFKC", text)).casefold().translate(_UMLAUTS)
    return re.findall(r"[^\W_]+", text)


def _stems(text: str) -> Counter[str]:
    return Counter(word.rstrip("s") for word in _words(text))


def label_fits(label: str, names: tuple[str, ...]) -> bool:
    """True if a field has no label of its own, or its label is one of the names in other words: three in five
    of the longer one's words are shared."""
    if not label.strip():
        return True
    have = _stems(label)
    for name in names:
        want = _stems(name)
        if (have & want).total() >= 0.6 * max(have.total(), want.total()):
            return True
    return False


@cache
def _name_start(name: str) -> re.Pattern[str]:
    words = re.findall(r"[^\W_]+", name)
    body = r"[\W_]*".join(map(re.escape, words))
    # "... code (MIC): N/A": the bracket that ends the name is no part of the answer.
    close = r"\s*\)?" if name.rstrip().endswith(")") else ""
    return re.compile(r"^\W*" + body + r"(?![^\W_])" + close + r"[\s:.\-\u2013\u2014|]*", re.I)


def strip_name(answer: str, names: tuple[str, ...]) -> str:
    """The answer without a field name it starts with, as where a label runs into the answer in German."""
    answer = answer.strip()
    for name in sorted(names, key=len, reverse=True):
        if match := _name_start(name).match(answer):
            return answer[match.end() :].strip()
    return answer


_QUOTES = "'\"\u2018\u2019\u201a\u201c\u201d\u201e\u00ab\u00bb"


def _bare(answer: str) -> str:
    """The answer without surrounding quotation marks and a final full stop."""
    return answer.strip().strip(_QUOTES).strip().rstrip(".").strip().strip(_QUOTES).strip()


def _blank(answer: str) -> bool:
    return not answer.strip() or is_placeholder(answer)


# --- Predefined texts ------------------------------------------------------------------------------------


def _squeezed(text: str) -> str:
    return "".join(_words(text))


@cache
def _sentence_pattern(sentence: str) -> re.Pattern[str]:
    """A pattern over squeezed text for one template sentence: "[...]" optional, "{a|b}" alternatives."""
    parts = []
    for piece in re.split(r"(\[[^\]]*\]|\{[^}]*\})", sentence):
        if piece.startswith("["):
            parts.append(f"(?:{re.escape(_squeezed(piece[1:-1]))})?")
        elif piece.startswith("{"):
            parts.append("(?:" + "|".join(re.escape(_squeezed(alt)) for alt in piece[1:-1].split("|")) + ")")
        else:
            parts.append(re.escape(_squeezed(piece)))
    return re.compile("".join(parts))


def _matched(answer: str, sentences: tuple[str, ...]) -> tuple[list[int], str]:
    """The indexes of the sentences found in the answer, and the squeezed answer without them."""
    text = _squeezed(answer)
    found = []
    for index, sentence in enumerate(sentences):
        pattern = _sentence_pattern(sentence)
        if pattern.search(text):
            found.append(index)
            text = pattern.sub("", text)
    for heading in HEADINGS:
        text = _sentence_pattern(heading).sub("", text)
    return found, text


# Extra characters a predefined text may carry besides its sentences and headings, such as a field label
# that the loader could not split off; more counts as added text.
_EXTRA_CHARACTERS = 20


def _start(sentence: str) -> str:
    """The first words of a template sentence, with the optional words left out and the first alternative."""
    text = re.sub(r"\[[^\]]*\]", "", sentence)
    text = re.sub(r"\{([^|}]*)[^}]*\}", r"\1", text)
    words = text.split()
    return " ".join(words[:10]) + (" ..." if len(words) > 10 else "")


def _field_name(number: str, regime: WhitepaperType, is_de: bool) -> str:
    """How a finding names a field: by number in German, with the template's English name in English."""
    if is_de:
        return number
    name = FIELD_NAMES[regime].get(number) or SUSTAINABILITY_FIELDS.get(number, ("",))[0]
    return f"{number} ({name})" if name else number


def _text_issue(
    number: str,
    answer: str,
    texts: tuple[tuple[str, ...], tuple[str, ...]],
    free: bool,
    regime: WhitepaperType,
    is_de: bool,
) -> str | None:
    """The issue of a field whose answer must hold a predefined text, or None."""
    name = _field_name(number, regime, is_de)
    results = [_matched(answer, sentences) for sentences in texts]
    # Compare with the wording that matches more sentences; on a tie, the draft's language.
    order = (1, 0) if is_de else (0, 1)
    best = max(order, key=lambda language: len(results[language][0]))
    found, rest = results[best]
    sentences = texts[best]
    missing = [index for index in range(len(sentences)) if index not in found]
    if missing:
        starts = "; ".join(f"\u201c{_start(sentences[index])}\u201d" for index in missing)
        count = f"{len(missing)}/{len(sentences)}"
        if is_de:
            return (
                f"Feld {name} gibt den vorgegebenen Text nicht wieder; nicht gefunden oder anders gefasst "
                f"({count} Sätzen): {starts}."
            )
        return (
            f"Field {name} does not hold the predefined text; not found or worded otherwise ({count} "
            f"sentences): {starts}."
        )
    if not free and len(rest) > _EXTRA_CHARACTERS:
        if is_de:
            return f"Feld {name} enthält neben dem vorgegebenen Text weiteren Text."
        return (
            f"Field {name} holds text besides the predefined text, which the template does not provide for."
        )
    return None


_TRUE = re.compile(r"^(?:true|richtig)\b", re.I)
_FALSE = re.compile(r"^(?:false|falsch)\b", re.I)


def _is_flag(answer: str, pattern: re.Pattern[str]) -> bool:
    return bool(pattern.match(_bare(answer)))


def _utility_issues(
    answers: Mapping[str, str], labels: Mapping[str, str], regime: WhitepaperType, is_de: bool
) -> tuple[list[str], bool]:
    """Field 05 of Table 2: false, or true with the utility-token statement. Returns the issues and whether
    the field holds an answer."""
    answer = str(answers.get(UTILITY_FIELD, "")).strip()
    name = _field_name(UTILITY_FIELD, regime, is_de)
    has_statement = _text_issue(UTILITY_FIELD, answer, UTILITY_STATEMENT, True, regime, is_de) is None
    flagged = [
        number
        for number in UTILITY_FLAG_FIELDS
        if _is_flag(str(answers.get(number, "")), _TRUE)
        and label_fits(labels.get(number, ""), (FIELD_NAMES[regime][number], "Utility-Token-Einstufung"))
    ]
    issues: list[str] = []
    if _blank(answer):
        issues.append(
            f"Feld {name} ist leer oder enthält nur einen Platzhalter; die Vorlage verlangt richtig "
            "oder falsch."
            if is_de
            else f"Field {name} is empty or holds only a placeholder; the template asks for true or false."
        )
        return issues, False
    is_false = _is_flag(answer, _FALSE) and not has_statement
    if has_statement:
        pass
    elif _is_flag(answer, _TRUE):
        issues.append(
            f"Feld {name} ist richtig (true), enthält aber nicht den vorgegebenen Text zum Utility-Token "
            "(Art. 6 Abs. 5 Buchst. d MiCAR)."
            if is_de
            else f"Field {name} is true but does not hold the predefined utility-token statement "
            "(Art. 6(5), point (d), MiCAR)."
        )
    elif not is_false:
        issues.append(
            f"Feld {name} enthält weder falsch (false) noch den vorgegebenen Text zum Utility-Token; die "
            "Vorlage kennt nur richtig mit diesem Text oder falsch."
            if is_de
            else f"Field {name} holds neither false nor the predefined utility-token statement; the template "
            "provides only for true with that statement, or false."
        )
    if is_false and flagged:
        fields = ", ".join(flagged)
        issues.append(
            f"Feld {fields} stuft den Token als Utility-Token ein, Feld {name} enthält aber nicht den Text "
            "zum Utility-Token."
            if is_de
            else f"Field {fields} classifies the token as a utility token, but field {name} does not hold "
            "the utility-token statement."
        )
    return issues, True


def predefined_text_issues(
    answers: Mapping[str, str], labels: Mapping[str, str], regime: WhitepaperType, is_de: bool
) -> tuple[list[str], bool]:
    """The issues of the predefined-text fields of the regime's table, and whether any of them holds an answer
    (not empty and not only a placeholder)."""
    issues: list[str] = []
    answered = False
    for number, (english, german, free) in PREDEFINED_TEXTS[regime].items():
        if number == "06" and regime is WhitepaperType.OTHER:
            # Field 05, the utility-token switch, sits between 04 and 06.
            utility, has_answer = _utility_issues(answers, labels, regime, is_de)
            issues.extend(utility)
            answered = answered or has_answer
        answer = str(answers.get(number, "")).strip()
        name = _field_name(number, regime, is_de)
        if _blank(answer):
            issues.append(
                f"Feld {name} ist leer, fehlt oder enthält nur einen Platzhalter."
                if is_de
                else f"Field {name} is empty, not in the draft or holds only a placeholder."
            )
            continue
        answered = True
        if is_not_applicable(answer):
            issues.append(
                f"Feld {name} ist als nicht anwendbar markiert; die Vorlage gibt den Text ohne Bedingung vor."
                if is_de
                else f"Field {name} is marked not applicable; the template prescribes its text without "
                "a condition."
            )
            continue
        if issue := _text_issue(number, answer, (english, german), free, regime, is_de):
            issues.append(issue)
    return issues, answered


# --- Data types and code lists ---------------------------------------------------------------------------

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def is_iso_date(text: str) -> bool:
    """True if the text is exactly a calendar date written YYYY-MM-DD."""
    text = _bare(text)
    if not _ISO_DATE.match(text):
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def iso_dates_in(text: str) -> list[date]:
    """The calendar dates written YYYY-MM-DD anywhere in the text."""
    found = []
    for match in re.finditer(r"(?<![\d-])\d{4}-\d{2}-\d{2}(?![\d-])", text):
        try:
            found.append(date.fromisoformat(match.group()))
        except ValueError:
            continue
    return found


# Since 23 December 2025, Implementing Regulation (EU) 2024/2984 has white papers report the date of
# notification as YYYY-MM-DD (field 01 of Table 2, I.01 of Tables 3 and 4). Drafts also write 02.03.2026,
# 2 March 2026 or 2. März 2026.
_CAL_MONTH_NAMES: dict[int, tuple[str, ...]] = {
    1: ("january", "januar", "jänner", "jan", "jän"),
    2: ("february", "februar", "feber", "feb"),
    3: ("march", "märz", "maerz", "mar", "mär", "mrz"),
    4: ("april", "apr"),
    5: ("may", "mai"),
    6: ("june", "juni", "jun"),
    7: ("july", "juli", "jul"),
    8: ("august", "aug"),
    9: ("september", "sept", "sep"),
    10: ("october", "oktober", "oct", "okt"),
    11: ("november", "nov"),
    12: ("december", "dezember", "dec", "dez"),
}
_CAL_MONTHS = {name: number for number, names in _CAL_MONTH_NAMES.items() for name in names}
_CAL_MONTH = "(?P<name>" + "|".join(sorted(_CAL_MONTHS, key=len, reverse=True)) + r")\.?"
_CAL_YEAR = r"(?P<year>(?:19|20)\d{2})(?!\d)"
_CAL_ISO_DATE = re.compile(
    r"(?<![\w.])(?P<year>(?:19|20)\d{2})(?P<sep>[-/])(?P<month>\d{1,2})(?P=sep)(?P<day>\d{1,2})(?!\d)"
)
_CAL_NUMERIC_DATE = re.compile(
    r"(?<![\w./-])(?P<day>\d{1,2})(?P<sep>[./-])(?P<month>\d{1,2})(?P=sep)" + _CAL_YEAR
)
_CAL_WRITTEN_DATES = (
    # 2 March 2026, 2nd of March 2026, 2. März 2026, 2 Mar. 2026
    re.compile(
        r"(?<![\w.])(?P<day>\d{1,2})(?:st|nd|rd|th)?\.?\s*(?:of\s+)?" + _CAL_MONTH + r",?\s+" + _CAL_YEAR,
        re.I,
    ),
    # March 2, 2026
    re.compile(r"\b" + _CAL_MONTH + r"\s+(?P<day>\d{1,2})(?:st|nd|rd|th)?,?\s+" + _CAL_YEAR, re.I),
)


def _calendar_candidates(text: str) -> list[tuple[int, int, int]]:
    """Year, month and day of each date the text writes, a numeric date in both orders."""
    candidates = [(int(m["year"]), int(m["month"]), int(m["day"])) for m in _CAL_ISO_DATE.finditer(text)]
    for m in _CAL_NUMERIC_DATE.finditer(text):
        day, month, year = int(m["day"]), int(m["month"]), int(m["year"])
        candidates += [(year, month, day), (year, day, month)]
    for pattern in _CAL_WRITTEN_DATES:
        candidates += [
            (int(m["year"]), _CAL_MONTHS[m["name"].lower()], int(m["day"])) for m in pattern.finditer(text)
        ]
    return candidates


def has_calendar_date(text: str) -> bool:
    """True if the text names a day, month and year that exist: 2026-03-02, 02.03.2026 or 2 March 2026.

    A numeric date reads day first, and month first where only that order exists (03/31/2026). A month
    without a day ("March 2026") or a two-digit year ("02.03.26") is no calendar date.
    """
    return any(_date_exists(*candidate) for candidate in _calendar_candidates(text))


def calendar_date_readings(text: str) -> set[date]:
    """Every date the text can mean, in the forms has_calendar_date reads: 02.03.2026 gives 2 March and
    3 February, since a numeric date that exists in both orders could mean either."""
    return {date(*candidate) for candidate in _calendar_candidates(text) if _date_exists(*candidate)}


def _date_exists(year: int, month: int, day: int) -> bool:
    try:
        date(year, month, day)
    except ValueError:
        return False
    return True


def calendar_dates_in(text: str) -> list[date]:
    """Every calendar date the text names, in the forms has_calendar_date reads: a numeric date day first, and
    month first only where the day-first reading does not exist."""
    found: list[tuple[int, int, int]] = []
    for m in _CAL_ISO_DATE.finditer(text):
        found.append((int(m["year"]), int(m["month"]), int(m["day"])))
    for m in _CAL_NUMERIC_DATE.finditer(text):
        day, month, year = int(m["day"]), int(m["month"]), int(m["year"])
        found.append((year, month, day) if _date_exists(year, month, day) else (year, day, month))
    for pattern in _CAL_WRITTEN_DATES:
        found += [
            (int(m["year"]), _CAL_MONTHS[m["name"].lower()], int(m["day"])) for m in pattern.finditer(text)
        ]
    dates: list[date] = []
    for year, month, day in found:
        if _date_exists(year, month, day) and date(year, month, day) not in dates:
            dates.append(date(year, month, day))
    return dates


# A number as a draft writes it: digits with commas, full stops or spaces between groups.
_NUMBER_TOKEN = re.compile(r"(?<![\w.,])[+-]?\d(?:[\d.,]|[ \u00a0\u202f'](?=\d{3}(?!\d)))*(?<![.,])")


def read_number(token: str) -> tuple[Decimal | None, str | None]:
    """The value of a number token and why its form departs from the template's decimal, if it does.

    The template's decimal has a full stop as decimal separator. Commas, spaces or apostrophes between groups
    of three digits before a full stop pass, as a rendering may set them. A comma before the decimals, or full
    stops between groups of three digits, is the German form; the value is read but the form is reported.
    """
    text = re.sub(r"[ \u00a0\u202f']", " ", token)
    sign = "-" if text.startswith("-") else ""
    body = text.lstrip("+-")
    if re.fullmatch(r"\d+(?:\.\d+)?", body):
        plain, problem = body, None
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", body) or re.fullmatch(
        r"\d{1,3}(?: \d{3})+(?:\.\d+)?", body
    ):
        plain, problem = body.replace(",", "").replace(" ", ""), None
    elif re.fullmatch(r"\d{1,3}(?:[. ]\d{3})+(?:,\d+)?", body) or re.fullmatch(r"\d+,\d+", body):
        plain = body.replace(".", "").replace(" ", "").replace(",", ".")
        problem = "comma"
    else:
        return None, "unreadable"
    try:
        return Decimal(sign + plain), problem
    except InvalidOperation:
        return None, "unreadable"


def _digits(value: Decimal) -> tuple[int, int]:
    """The digits in total and the fraction digits of a value as written, without leading zeros."""
    _, digits, exponent = value.as_tuple()
    fraction = -exponent if isinstance(exponent, int) and exponent < 0 else 0
    whole = len(digits) - fraction
    significant_whole = len("".join(map(str, digits[:whole])).lstrip("0")) if whole > 0 else 0
    return significant_whole + fraction, fraction


_CURRENCY_SYMBOLS = "€$£¥"
_UNIT_WORDS = 2


def _number_issue(answer: str, total: int, fraction: int, *, integer: bool, currency: bool) -> str | None:
    """Why the answer is not one number of the given size, or None. Up to two words besides the number (a
    unit such as "tokens") and, for an amount, a currency code or sign pass."""
    numbers = _NUMBER_TOKEN.findall(answer)
    if not numbers:
        return "no_number"
    if len(numbers) > 1:
        return "several"
    value, problem = read_number(numbers[0])
    if value is None:
        return "unreadable"
    if problem:
        return problem
    rest = _NUMBER_TOKEN.sub(" ", answer)
    words = [word for word in re.findall(r"[^\W\d_]+", rest) if not (currency and word.upper() in ISO_4217)]
    if len(words) > _UNIT_WORDS:
        return "text"
    digits, decimals = _digits(value)
    if integer and decimals:
        return "fraction"
    if digits > total or decimals > fraction:
        return "size"
    if currency is False and any(sign in rest for sign in _CURRENCY_SYMBOLS):
        return "text"
    return None


_NUMBER_REASONS = {
    "no_number": ("no number was found", "keine Zahl gefunden"),
    "several": ("it holds more than one number", "es enthält mehr als eine Zahl"),
    "unreadable": ("the number cannot be read", "die Zahl ist nicht lesbar"),
    "comma": (
        "the decimal separator is a comma or full stops separate the thousands; the template's decimal "
        "separator is a full stop",
        "Dezimaltrennzeichen ist ein Komma oder Punkte trennen die Tausender; die Vorlage verlangt einen "
        "Punkt als Dezimaltrennzeichen",
    ),
    "text": ("it holds text besides the number", "es enthält neben der Zahl weiteren Text"),
    "fraction": ("it has decimals", "es hat Nachkommastellen"),
    "size": ("it has more digits than the type allows", "es hat mehr Stellen, als der Typ erlaubt"),
}

_DURATION = re.compile(r"^\d{1,3}(?:\s*(?:calendar\s+)?days?|\s*(?:kalender)?tag(?:e|en)?)?$", re.I)
# A flag may be followed by its reason: "False - not operated", "false (no)", "False. DLT is not operated".
# A second flag in place of the reason ("true, false") answers both ways and does not count.
# The form column glosses true and false as Yes and No (Ja and Nein); a draft that writes the gloss gives
# the same value. "No" counts only as the whole answer or with a reason after a separator, so "No
# information available" stays no flag.
_FLAG = re.compile(
    r"^(?:true|false|richtig|falsch|yes|ja|no|nein)\b"
    r"(?!\s*[-\u2013\u2014:(.,;]\s*(?:true|false|richtig|falsch)\b)"
    r"(?:\s*[-\u2013\u2014:(.,;].*)?$",
    re.I | re.S,
)
# The data-type words ESMA's Excel show case prints before an answer, also where they stand in the answer
# cell rather than in a column of their own ("date 2026-03-02", "boolean true").
_TYPE_PREFIX = re.compile(
    r"^(?:boolean(?:\s+(?:true|false))?|textBlock|enumerationSet|enumeration|text|date|id|"
    r"monetary|decimal|integer|LEI|percent)\s*[:\-]?\s+",
    re.I,
)


def without_type_prefix(answer: str) -> str:
    """The answer without a leading data-type word of the show case export, or the answer as it is."""
    stripped = _TYPE_PREFIX.sub("", answer.strip(), count=1).strip()
    return stripped or answer
# A code of 18 to 22 letters and digits with at least one digit: an LEI, or a code meant as one.
_LEI_LIKE = re.compile(r"(?<![A-Za-z0-9])(?=[A-Za-z]*\d)[A-Za-z0-9]{18,22}(?![A-Za-z0-9])")
_LEI = re.compile(r"^[A-Z0-9]{18}[0-9]{2}$")
# A DTI (ISO 24165-1) is eight characters and a check character: digits and consonants without Y, never a
# vowel, and no leading zero, so an ordinary word such as "requested" is none. The standard itself was not
# read: a web search on 2026-12-25 gave this form from summaries of its 2021 and 2025 editions, and of the
# 1 038 distinct nine-character entries in the DTI columns of ESMA's interim register (files read in December
# 2026) all but two have it: a word and a code with the letter O. Capitals are not asked for, as the register
# gives one code in small letters. The check character is not tested: two codes in that register, Bitcoin's
# among them, do not follow the scheme that fits all the others (ISO/IEC 7064, hybrid MOD 31,30).
_DTI_FORM = r"(?!0)[0-9B-DF-HJ-NP-TV-XZ]{9}"
_DTI = re.compile(rf"^{_DTI_FORM}$", re.I)
_MIC = re.compile(r"^[A-Z0-9]{4}$")
_ITEM_SEPARATOR = re.compile(r"\s*(?:[,;/&\n]|\band\b|\bund\b|\bor\b|\boder\b)\s*", re.I)
_LABEL_WORDS = re.compile(r"^(?:(?:ffg\s+)?dti|code|mic|iso\s*\d+)\b\s*[:\-]?\s*", re.I)
_ALL_STATES = re.compile(
    r"^(?:all\b.*\bmember\s+states?\b|all\s+(?:eu|eea)\b.*|alle\b.*\bmitgliedstaaten\b|(?:eu|ewr|eea)-?weit)",
    re.I,
)


def _items(answer: str) -> list[str]:
    return [item for item in (_bare(part) for part in _ITEM_SEPARATOR.split(answer)) if item]


@cache
def _state_names() -> frozenset[str]:
    names = {" ".join(_words(name)) for names in MEMBER_STATES_BY_CODE.values() for name in names}
    return frozenset(names | {" ".join(_words(name.removeprefix("The "))) for name in names})


def _state_ok(item: str) -> bool:
    if item.upper() in MEMBER_STATES_BY_CODE and item.isupper():
        return True
    words = _words(item)
    if words and words[0] == "the":
        words = words[1:]
    return " ".join(words) in _state_names()


# A description after a code: in brackets ("ZHSMZL7F9 (ISO 24165 DTI)", "EUR (Euro)") or after a spaced dash
# ("XMIC - Example venue"), which runs to the next comma, semicolon or line end.
_BRACKETED = re.compile(r"\s*\([^()]*\)")
_SPACED_DASH = re.compile(r"\s[-\u2013\u2014]\s")
_SEGMENT_END = re.compile(r"\s*[,;\n]\s*")


def _described_items(answer: str) -> list[str]:
    """The codes of an answer, each without the description that follows it: "EUR (Euro), USD - US dollar"
    gives ["EUR", "USD"]. Every code of a list is kept, so a wrong code after a description is still read."""
    segments = _SEGMENT_END.split(_BRACKETED.sub("", answer))
    return [item for segment in segments for item in _items(_SPACED_DASH.split(segment, maxsplit=1)[0])]


# Several DTIs, each with the name of the network that carries the token before or after it, as an issuer
# lists them for a token on several networks: "Ethereum: 81PTSP744 Polygon: JVM0S87GB", "Ethereum G8GJ8R47H
# Polygon DRVJRN9WZ", "Flow (deprecated) P7H2X1B9H", "8F9FV1RW0 Ethereum, Polygon, Base 4T8Q7PXDR Stellar".
# Here a code has the form of a DTI in capitals, and the text before, between and after the codes holds
# network names only: up to _NETWORK_WORDS words, or a list of names of up to _NAME_WORDS words each, set
# apart by commas or semicolons, so a sentence with a code in it is no such list. White papers notified to
# ESMA's register and read on 2026-12-16 list DTIs this way; the template asks for the code of "each of the
# several crypto assets". An answer that describes a code after a spaced dash ("S9NTH0001 - token") is a list
# of described codes (_described_items), whose every item must be a code. Nine capitals and digits that are no
# DTI ("S9NTH0OT1", the letter O for a zero) are a mistyped code, not a network's name; nine letters alone may
# be a name.
_LISTED_DTI = re.compile(rf"(?<![\w-]){_DTI_FORM}(?![\w-])")
_MISTYPED_DTI = re.compile(r"(?<![\w-])(?=[A-Z]*\d)[A-Z0-9]{9}(?![\w-])")
_NETWORK_WORDS = 5
_NAME_WORDS = 3


def _network_names(text: str) -> bool:
    """Whether a text between the codes of a DTI list holds network names only (_LISTED_DTI)."""
    text = _BRACKETED.sub(" ", text)
    if len(re.findall(r"[^\W_]+", text)) <= _NETWORK_WORDS:
        return True
    return all(len(re.findall(r"[^\W_]+", name)) <= _NAME_WORDS for name in re.split(r"[,;]", text))


def _network_dtis(answer: str, mistyped: bool = False) -> tuple[str, ...]:
    """The DTIs of an answer that lists them with the names of their networks (_LISTED_DTI), or (). A list
    with a mistyped code gives none, unless ``mistyped`` asks for the others all the same."""
    codes = _LISTED_DTI.findall(answer)
    if not codes or _SPACED_DASH.search(answer):
        return ()
    between = _LISTED_DTI.split(answer)
    if not mistyped and any(_MISTYPED_DTI.search(text) for text in between):
        return ()
    if not all(_network_names(text) for text in between):
        return ()
    return tuple(codes)


def extract_dti_codes(answer: str) -> tuple[str, ...]:
    """Return normalized 9-character ISO 24165 DTI codes parsed from a DTI field answer, also from a list
    that names each code's network (_network_dtis). A mistyped code beside them is left out."""
    bare = _bare(answer)
    if not bare:
        return ()
    items = _described_items(_LABEL_WORDS.sub("", bare))
    return tuple(item.upper() for item in items if _DTI.match(item)) or _network_dtis(bare, mistyped=True)


def _code_head(answer: str) -> list[str]:
    """The codes an answer opens with, before a description: "ATTR - admission to trading" gives ["ATTR"]."""
    head = re.split(r"\s[-\u2013\u2014]\s|\s?[:(\u2013\u2014]", _bare(answer), maxsplit=1)[0]
    return _items(head)


@cache
def _codes_by_name() -> dict[str, str]:
    """Each name of a code (CODE_NAMES), as its words, with the code it stands for."""
    return {" ".join(_words(name)): code for code, names in CODE_NAMES.items() for name in names}


def _code_of(item: str, allowed: set[str]) -> str | None:
    """The code of the closed list that an item gives, written as the code or as one of its names ("Modify",
    "offer to the public"), in capitals; None for any other item."""
    if item.upper() in allowed:
        return item.upper()
    code = _codes_by_name().get(" ".join(_words(item)))
    return code if code in allowed else None


def type_issue(field: FieldType, answer: str) -> str | None:
    """Why an answer is not of the field's type, as a reason code, or None. The answer is neither empty nor
    a placeholder nor marked not applicable."""
    kind = field.kind
    answer = without_type_prefix(answer)
    bare = _bare(answer)
    if kind == DATE:
        return None if is_iso_date(bare) else "date"
    if kind == FLAG:
        return None if _FLAG.match(bare) else "flag"
    if kind == DURATION:
        return None if _DURATION.match(bare) else "duration"
    if kind == LEI:
        codes = _LEI_LIKE.findall(answer)
        if not codes:
            return "lei_none"
        if any(not _LEI.match(code) for code in codes):
            return "lei_malformed"
        if any(not has_valid_check_digits(code) for code in codes):
            return "lei_check_digits"
        return None
    if kind == DTI:
        items = _described_items(_LABEL_WORDS.sub("", bare))
        listed = items and all(_DTI.match(item) for item in items)
        return None if listed or _network_dtis(bare) else "dti"
    if kind == CURRENCY:
        items = _described_items(bare)
        return None if items and all(item in ISO_4217 for item in items) else "currency"
    if kind == CURRENCY_OR_DTI:
        items = _described_items(bare)
        return (
            None
            if items and all(item in ISO_4217 or _DTI.match(item) for item in items)
            else "currency_or_dti"
        )
    if kind == MIC:
        items = _described_items(_LABEL_WORDS.sub("", bare))
        return None if items and all(_MIC.match(item) for item in items) else "mic"
    if kind in (AMOUNT, INTEGER, DECIMAL):
        return _number_issue(answer, 18, 3, integer=kind == INTEGER, currency=kind == AMOUNT)
    if kind == CODES:
        allowed = {code.upper() for code in field.codes}
        if {"TRUE", "FALSE"} <= allowed:
            allowed |= {"RICHTIG", "FALSCH"}
        items = _code_head(answer)
        return None if items and all(_code_of(item, allowed) for item in items) else "codes"
    if kind == MEMBER_STATES:
        if _ALL_STATES.match(bare):
            return None
        items = _described_items(bare)
        return None if items and all(_state_ok(item) for item in items) else "member_states"
    return None


def _expected(field: FieldType, is_de: bool) -> str:
    kind = field.kind
    english, german = {
        DATE: ("a date in the format YYYY-MM-DD", "ein Datum im Format JJJJ-MM-TT"),
        FLAG: ("true or false", "richtig oder falsch (true oder false)"),
        DURATION: ("a number of days of up to three digits", "eine Anzahl von Tagen mit bis zu drei Ziffern"),
        LEI: (
            "an LEI of 20 characters with valid check digits (ISO 17442)",
            "eine LEI aus 20 Zeichen mit gültigen Prüfziffern (ISO 17442)",
        ),
        DTI: (
            "a digital token identifier of nine digits or consonants other than Y that does not open with 0 "
            "(ISO 24165)",
            "einen Digital Token Identifier aus neun Ziffern oder Konsonanten außer Y ohne 0 am Anfang "
            "(ISO 24165)",
        ),
        CURRENCY: ("an ISO 4217 currency code such as EUR", "einen Währungscode nach ISO 4217 wie EUR"),
        CURRENCY_OR_DTI: (
            "an ISO 4217 currency code or a digital token identifier (ISO 24165)",
            "einen Währungscode nach ISO 4217 oder einen Digital Token Identifier (ISO 24165)",
        ),
        MIC: (
            "a market identifier code of four capital letters or digits (ISO 10383)",
            "einen Marktidentifikationscode aus vier Großbuchstaben oder Ziffern (ISO 10383)",
        ),
        AMOUNT: (
            "an amount of up to 18 digits with up to 3 decimals (DECIMAL-18/3) or a whole number",
            "einen Betrag mit bis zu 18 Stellen und bis zu 3 Nachkommastellen (DECIMAL-18/3) oder eine "
            "ganze Zahl",
        ),
        INTEGER: ("a whole number (INTEGER-n)", "eine ganze Zahl (INTEGER-n)"),
        DECIMAL: (
            "a number of up to 18 digits with up to 3 decimals (DECIMAL-18/3)",
            "eine Zahl mit bis zu 18 Stellen und bis zu 3 Nachkommastellen (DECIMAL-18/3)",
        ),
        MEMBER_STATES: (
            "EU Member States by name or two-letter code",
            "EU-Mitgliedstaaten mit Namen oder zweistelligem Code",
        ),
    }.get(kind, ("", ""))
    if kind == CODES:
        listed = ", ".join(code for code in field.codes if code not in ("ERROR",))
        english, german = (
            f"a code of the template's list ({listed})",
            f"einen Code der Liste der Vorlage ({listed})",
        )
    return german if is_de else english


# Added to an issue on a field whose value the check read from its Inline XBRL facts (tagged_values in
# tag_text.py, owner decision of 2026-12-16).
TAGGED_VALUE_NOTE = (
    " The value was read from the field's Inline XBRL fact.",
    " Der Wert wurde aus dem Inline-XBRL-Fakt des Felds gelesen.",
)


def _tagged_note(number: str, tagged: frozenset[str], is_de: bool) -> str:
    return TAGGED_VALUE_NOTE[1 if is_de else 0] if number in tagged else ""


_LEI_REASONS = {
    "lei_none": ("no LEI-shaped code was found", "kein Code in LEI-Form gefunden"),
    "lei_malformed": (
        "a code is not 18 capital letters or digits followed by two check digits",
        "ein Code besteht nicht aus 18 Großbuchstaben oder Ziffern und zwei Prüfziffern",
    ),
    "lei_check_digits": (
        "a code fails the ISO/IEC 7064 MOD 97-10 check digits",
        "ein Code hat ungültige Prüfziffern (ISO/IEC 7064 MOD 97-10)",
    ),
}


def field_type_issues(
    answers: Mapping[str, str],
    labels: Mapping[str, str],
    regime: WhitepaperType,
    is_de: bool,
    *,
    code_lists: bool,
    tagged: Mapping[str, str] | None = None,
) -> tuple[list[str], int]:
    """The issues of the typed fields of the regime's table, either the code lists or the other data types,
    and how many such fields the draft carries under their number and template name.

    A field whose label is not the template's name for its number is skipped: the draft numbers its fields
    otherwise. A field that is empty, holds only a placeholder or is marked not applicable, also where it
    gives the reason after the mark ("N/A - no cap", "This field does not apply.", "Not available.";
    opens_not_applicable), is not checked; the other checks report a missing answer.

    ``tagged`` holds the value that the Inline XBRL facts of a field report (tagged_values in tag_text.py);
    for such a field that value is checked in place of the answer, and an issue says so.
    """
    tagged = tagged or {}
    names = FIELD_NAMES[regime]
    issues: list[str] = []
    present = 0
    for number, field in FIELD_TYPES[regime].items():
        if (field.kind in CODE_LIST_KINDS) is not code_lists or number not in answers:
            continue
        own_names = (names.get(number, ""), field.name_de)
        if not label_fits(labels.get(number, ""), own_names):
            continue
        present += 1
        text = tagged.get(number, str(answers[number]))
        given = False
        name = _field_name(number, regime, is_de)
        for line in text.split("\n"):
            answer = without_type_prefix(strip_name(line, own_names))
            if _blank(answer) or opens_not_applicable(answer):
                continue
            reason = type_issue(field, answer)
            if not_known(answer) and (given or reason is None):
                # Beside a row of the type, or with a code of someone else after it ("Unknown; the parent's
                # LEI is ..."), which is not the field's answer (field_holds).
                english = f"One of the rows of field {name}" if given else f"Field {name}"
                issues.append(
                    f"In Feld {name} gibt eine Zeile an, dass die Angabe nicht bekannt ist."
                    if is_de and given
                    else f"Feld {name} gibt an, dass die Angabe nicht bekannt ist."
                    if is_de
                    else f"{english} says that the information is not known."
                )
                break
            if reason is None:
                given = True
                continue
            expected = _expected(field, is_de)
            detail = _NUMBER_REASONS.get(reason) or _LEI_REASONS.get(reason)
            suffix = f": {detail[1] if is_de else detail[0]}" if detail else ""
            note = _tagged_note(number, frozenset(tagged), is_de)
            issues.append(
                f"Feld {name} entspricht nicht dem Typ der Vorlage, die {expected} verlangt{suffix}.{note}"
                if is_de
                else f"Field {name} does not hold {expected}{suffix}.{note}"
            )
            break
    return issues, present


# --- Conditions of the point rules (point_fields.py) --------------------------------------------------------


# The form column glosses true and false as Yes and No; a draft that writes the gloss gives the same value.
_YES = re.compile(r"^(?:yes|ja)\b", re.I)
_NO = re.compile(r"^(?:no|nein)\b", re.I)


def _own_lines(number: str, answer: str, regime: WhitepaperType) -> list[str]:
    """The lines of a field's answer without its English or German template name, without blank and N/A lines
    and without lines that say "Unknown" (not_known) beside another. "Not applicable" stays where it is the
    name of a code of the field (NTAV)."""
    field = FIELD_TYPES[regime].get(number)
    own = (FIELD_NAMES[regime].get(number), field.name_de if field else None)
    names = tuple(name for name in own if name)
    lines = [strip_name(line, names) for line in answer.split("\n")]
    coded = field is not None and "NTAV" in field.codes
    kept = [
        line
        for line in lines
        if not _blank(line) and (not is_not_applicable(line) or (coded and _ntav(line)))
    ]
    return [line for line in kept if not not_known(line)] or kept


def _ntav(line: str) -> bool:
    """Whether a line opens with the code NTAV or its name ("Not applicable", "Nicht zutreffend")."""
    return any(_code_of(item, {"NTAV"}) for item in _code_head(line)[:1])


def names_not_applicable_code(number: str, answer: str, regime: WhitepaperType) -> bool:
    """Whether the answer gives NTAV, the template's own code for "not applicable", in a field whose closed
    list holds it: such an answer is one, although it reads like a field marked not applicable."""
    field = FIELD_TYPES[regime].get(number)
    return field is not None and "NTAV" in field.codes and any(map(_ntav, _own_lines(number, answer, regime)))


def field_holds(number: str, kind: str, answer: str, regime: WhitepaperType) -> bool:
    """True if the field gives a code of the kind (LEI or DTI) that passes its format check, with valid check
    digits for an LEI: a template field filled in "only if an LEI [a DTI] is not provided" then does not
    apply. A code in the text after a not-applicable mark ("N/A; the parent's LEI is ...") or after "Unknown"
    (not_known) is not the field's answer."""
    field = FieldType(kind, "")
    return any(
        type_issue(field, line) is None
        for line in _own_lines(number, answer, regime)
        if not opens_not_applicable(line) and not not_known(line)
    )


# A code in the form of a DTI anywhere in a text, in capitals or small letters, set apart from other letters
# and digits. Only plain ones count, so a raised footnote figure ("S9NTH0001\u00b9") does not hide the code.
_PRINTED_DTI = re.compile(rf"(?<![A-Za-z0-9]){_DTI_FORM}(?![A-Za-z0-9])", re.I)


def field_dtis(number: str, answer: str, regime: WhitepaperType) -> frozenset[str]:
    """Every code in the form of a DTI that a field holds, in capitals, the rows it marks not applicable or
    not known left out. Unlike field_holds and extract_dti_codes it asks for no layout: a code in a sentence,
    after a network's name and a dash or beside a mistyped one is held all the same, so an issue never says of
    such a field that it holds none, and no code of a list is overlooked. Whether the answer as a whole has
    the form the template asks for is ITS.FIELD_FORMATS'."""
    return frozenset(
        code.upper()
        for line in _own_lines(number, answer, regime)
        if not opens_not_applicable(line) and not not_known(line)
        for code in _PRINTED_DTI.findall(line)
    )


def field_flag(number: str, answer: str, regime: WhitepaperType) -> bool | None:
    """The value of a true/false field, or None when it gives neither. Field 05 of Table 2 reads true with the
    utility-token statement and false when marked not applicable ("'false' - Not applicable"), but neither
    when it says only that the information is missing ("Not available", not_stated); NTAV, the code for not
    applicable of C.5 of Table 3, reads false. Yes and No, the form column's glosses, read as true and
    false."""
    if number == UTILITY_FIELD and regime is WhitepaperType.OTHER:
        text = answer.strip()
        if _blank(text):
            return None
        if _is_flag(text, _TRUE) or _text_issue(number, text, UTILITY_STATEMENT, True, regime, False) is None:
            return True
        if _is_flag(text, _FALSE) or (declined(text) and not not_stated(text)):
            return False
        return None
    for line in _own_lines(number, answer, regime):
        if not_known(line):
            continue  # "No information available" is no "No"
        line = without_type_prefix(line)
        if _is_flag(line, _TRUE) or _is_flag(line, _YES):
            return True
        if _is_flag(line, _FALSE) or _is_flag(line, _NO):
            return False
        if number in FIELD_TYPES[regime] and "NTAV" in FIELD_TYPES[regime][number].codes and _ntav(line):
            return False
    return None


def field_codes(number: str, answer: str, regime: WhitepaperType) -> set[str]:
    """The codes of the field's closed list that its answer opens with, in capitals, each written as the code
    or as one of its names (CODE_NAMES)."""
    allowed = {code.upper() for code in FIELD_TYPES[regime][number].codes}
    return {
        code
        for line in _own_lines(number, answer, regime)
        for item in _code_head(without_type_prefix(line))
        if (code := _code_of(item, allowed))
    }


_OTPC = re.compile(r"(?<![^\W\d_])OTPC(?![^\W\d_])", re.I)
_EMPTY_BOX = re.compile(r"[\u2610\u25a1\u25a2\u274f\u2751]|\[ ?\]")
# What speaks of admission to trading beside OTPC: the code ATTR, or an English or German word for admission,
# trading or a listing. "Zulassung", "zugelassen" and "admitted" alone do not count, as they also stand for
# the authorisation of an issuer or a service provider; "Zulassung zum Handel" counts by its last word. Left
# out are "trading as Example", trading days and names, company names such as "Example Trading Ltd", and what
# is listed in a part of the document.
_COMPANY = r"(?:ltd|limited|llc|inc|gmbh|ag|ug|kg|se)\b"
_TRADING = re.compile(
    r"(?<![^\W\d_])ATTR(?![^\W\d_])|\badmissions?\b|\blistings?\b"
    rf"|\btrading\b(?! (?:names?|days?|hours?)\b| {_COMPANY}| as\b(?! (?:of|from|soon|at)\b))"
    r"|\btrad(?:e?able|ed)\b"
    r"|(?<!white-)(?<!allow-)(?<!block-)\blisted\b"
    r"(?! (?:above|below|here|herein|(?:eu |eea |eu/eea |host )?(?:member )?(?:states|countries))\b"
    r"| (?:in|under|on|at) (?:the |this |our )?(?:summary|white paper|document|annex|sections?|tables?"
    r"|fields?|parts?|pages?|items?|points?|[a-s]\.\d))"
    r"|\bon (?:[\w-]+ ){0,3}(?<!\bin )exchanges?\b(?! rates?\b)"
    rf"|\bhandels?\b(?! {_COMPANY})|\bhandels(?:aufnahme|beginn|er(?:ö|oe)ffnung|plat|plät|start|zulassung)"
    r"|\bsekund(?:ä|ae)rhandel|\bgehandelt|\bhandelbar|(?<!geld)b(?:ö|oe)rse|(?<!de)notier",
    re.I,
)


def _cleaned(text: str) -> str:
    """The text without invisible characters and with single spaces."""
    return " ".join(_INVISIBLE.sub("", unicodedata.normalize("NFKC", text)).split())


def offer_codes(number: str, answer: str, regime: WhitepaperType) -> set[str]:
    """OTPC and ATTR as the offer field (E.1 of Table 2, C.1 of Tables 3 and 4) gives them. Beside the codes
    that field_codes reads, OTPC counts wherever it stands, and the template's name of it where the answer
    opens with it ("Offer to the public in Germany"). ATTR is added only where nothing but its name ("ATTR
    Admission to trading", two paragraphs that the loader joins) or a footnote figure follows it: other text,
    or an empty box before it, can deny it ("ATTR is not sought")."""
    codes = field_codes(number, answer, regime)
    offer, admission = ([_words(name) for name in CODE_NAMES[code]] for code in ("OTPC", "ATTR"))
    for line in map(_cleaned, _own_lines(number, answer, regime)):
        words = _words(line)
        if _OTPC.search(line) or any(words[: len(name)] == name for name in offer):
            codes.add("OTPC")
        elif (
            words
            and re.fullmatch(r"attr\d?", words[0])
            and words[1:] in ([], *admission)
            and not _EMPTY_BOX.search(line)
        ):
            codes.add("ATTR")
    return codes


def mentions_trading(number: str, answer: str, regime: WhitepaperType) -> bool:
    """Whether an answer holds ATTR or a listed word for admission, trading or a listing anywhere, its own
    field name aside (_TRADING), as "OTPC (offer to the public), ATTR (admission to trading)" does."""
    return any(_TRADING.search(_cleaned(line)) for line in _own_lines(number, answer, regime))


def field_answered(number: str, answer: str, regime: WhitepaperType) -> bool:
    """Whether a field holds more than its own English or German name, a placeholder or a mark that it does
    not apply, as the type checks read it (field_type_issues)."""
    return any(not opens_not_applicable(line) for line in _own_lines(number, answer, regime))


# --- Values for comparing language versions ----------------------------------------------------------------

# A number whose one separator stands before exactly three digits: "1.000" is one thousand in a German draft
# and one in an English one, so both readings count.
_AMBIGUOUS_GROUP = re.compile(r"^[+-]?\d{1,3}[.,]\d{3}$")


@cache
def _state_codes() -> dict[str, str]:
    codes = {}
    for code, names in MEMBER_STATES_BY_CODE.items():
        for name in names:
            words = _words(name)
            codes[" ".join(words[1:] if words[:1] == ["the"] else words)] = "GR" if code == "EL" else code
    return codes


def _plain(value: Decimal) -> str:
    return format(value.normalize(), "f")


def number_readings(text: str) -> list[frozenset[str]] | None:
    """The readings of each number the text writes, in plain notation: "1.000" gives one thousand and one, as
    a group of three digits after one separator could be either. None where a number cannot be read or the
    text writes none."""
    readings = []
    for token in _NUMBER_TOKEN.findall(text):
        value, _problem = read_number(token)
        if value is None:
            return None
        options = {_plain(value)}
        if _AMBIGUOUS_GROUP.match(token):
            sign = "-" if token.startswith("-") else ""
            options.add(_plain(Decimal(sign + re.sub(r"[^\d]", "", token))))
            options.add(_plain(Decimal(sign + re.sub(r"[^\d]", ".", token.lstrip("+-")))))
        readings.append(frozenset(options))
    return readings or None


def _single(values) -> list[frozenset[str]] | None:
    return [frozenset({value}) for value in values] or None


def comparable_value(number: str, answer: str, regime: WhitepaperType) -> tuple[frozenset[str], ...] | None:
    """The value of a typed field in a form that does not depend on the language of the draft: one set of
    readings per item (a code, an ISO date, a number, a flag), sorted. Two language versions give the same
    value where their items pair off with a reading in common; a number such as "1.000" has two readings.
    None where the field has neither a data type nor a closed list (free text, the predefined texts, the
    languages), or where the answer is empty, unanswered or cannot be read as its type, which
    ITS.FIELD_FORMATS and ITS.CODE_LISTS report.

    The sustainability indicators of Delegated Regulation (EU) 2025/422 count with their dates, amounts of
    energy (in kWh) and other figures.
    """
    field = FIELD_TYPES[regime].get(number)
    indicator = SUSTAINABILITY_FIELDS.get(number)
    if field is None and indicator is not None:
        english, german, kind = indicator
        text = strip_name(answer, (english, german))
        if _blank(text) or is_placeholder(text) or is_not_applicable(text):
            return None
        if kind == DATE:
            readings = _single(sorted(day.isoformat() for day in iso_dates_in(text)))
        elif kind in (ENERGY_KWH, ENERGY_OR_PERCENTAGE) and _UNIT.search(text):
            kwh, _reasons = energy_kwh(text)
            readings = None if kwh is None else _single([_plain(kwh)])
        elif kind in (ENERGY_KWH, ENERGY_OR_PERCENTAGE, PERCENTAGE, QUANTITY):
            readings = number_readings(text)
        else:
            return None
        return None if readings is None else tuple(sorted(readings, key=sorted))
    utility = number == UTILITY_FIELD and regime is WhitepaperType.OTHER
    if field is None and not utility:
        return None
    lines = _own_lines(number, answer, regime)
    if not lines and not utility:
        return None
    text = "\n".join(lines)
    kind = FLAG if field is None else field.kind
    readings: list[frozenset[str]] | None
    if kind == FLAG:
        flag = field_flag(number, answer, regime)
        readings = None if flag is None else _single(["true" if flag else "false"])
    elif kind in (AMOUNT, INTEGER, DECIMAL):
        # A German version may write the German number form, which ITS.FIELD_FORMATS reports; its value is
        # still read.
        readings = number_readings(text)
    elif any(type_issue(field, line) for line in lines):
        return None
    elif kind == DATE:
        readings = _single(sorted(day.isoformat() for day in iso_dates_in(text)))
    elif kind == DURATION:
        readings = _single(str(int(days)) for days in re.findall(r"\d+", text))
    elif kind == LEI:
        readings = _single(sorted({code.upper() for code in _LEI_LIKE.findall(text)}))
    elif kind == DTI:
        readings = _single(sorted({code for line in lines for code in extract_dti_codes(line)}))
    elif kind in (CURRENCY, CURRENCY_OR_DTI):
        readings = _single(sorted({item.upper() for line in lines for item in _described_items(_bare(line))}))
    elif kind == MIC:
        items = (_described_items(_LABEL_WORDS.sub("", _bare(line))) for line in lines)
        readings = _single(sorted({item.upper() for group in items for item in group}))
    elif kind == CODES:
        readings = _single(sorted(field_codes(number, answer, regime)))
    elif kind == MEMBER_STATES:
        if all(_ALL_STATES.match(_bare(line)) for line in lines):
            readings = _single(["ALL"])
        else:
            codes = set()
            for item in (item for line in lines for item in _described_items(_bare(line))):
                words = _words(item)
                name = " ".join(words[1:] if words[:1] == ["the"] else words)
                code = item.upper() if item.isupper() and item.upper() in MEMBER_STATES_BY_CODE else None
                code = code or _state_codes().get(name)
                if code is None:
                    return None
                codes.add("GR" if code == "EL" else code)
            readings = _single(sorted(codes))
    else:
        return None
    return None if readings is None else tuple(sorted(readings, key=sorted))


def same_value(first: tuple[frozenset[str], ...], second: tuple[frozenset[str], ...]) -> bool:
    """True if the items of two values from comparable_value pair off, each pair with a reading in common."""
    if len(first) != len(second):
        return False
    partner: dict[int, int] = {}

    def place(index: int, seen: set[int]) -> bool:
        for other, readings in enumerate(second):
            if other in seen or not first[index] & readings:
                continue
            seen.add(other)
            if other not in partner or place(partner[other], seen):
                partner[other] = index
                return True
        return False

    return all(place(index, set()) for index in range(len(first)))


# --- Sustainability indicators (Delegated Regulation (EU) 2025/422) ----------------------------------------

_KWH_UNITS = {
    "wh": Decimal("0.001"),
    "kwh": Decimal(1),
    "mwh": Decimal(1000),
    "gwh": Decimal(1000000),
    "twh": Decimal(1000000000),
}
_UNIT = re.compile(
    r"\b(?P<unit>[kmgt]?wh|kilowatt[\s-]*hours?|kilowattstunden?|megawatt[\s-]*hours?|megawattstunden?"
    r"|gigawatt[\s-]*hours?|gigawattstunden?)\b",
    re.I,
)
_PER_YEAR = re.compile(
    r"(?:\s*(?:/|per|pro|je)\s*(?:calendar\s+|kalender)?(?:year|yr|jahr)"
    r"|\s*p\.?\s?a\.?|\s*jährlich|\s*annually)",
    re.I,
)


def _unit_factor(unit: str) -> Decimal:
    unit = unit.lower()
    if unit.startswith(("kilo", "kwh")):
        return Decimal(1)
    if unit.startswith(("mega", "mwh")):
        return Decimal(1000)
    if unit.startswith(("giga", "gwh")):
        return Decimal(1000000)
    return _KWH_UNITS.get(unit, Decimal(1))


def energy_kwh(answer: str) -> tuple[Decimal | None, list[str]]:
    """The energy consumption of field S.8 in kWh, and the reason codes where its form departs from "Amount in
    kilowatt-hours (kWh) {DECIMAL-18/5}"."""
    numbers = _NUMBER_TOKEN.findall(answer)
    if not numbers:
        return None, ["no_number"]
    if len(numbers) > 1:
        return None, ["several"]
    value, problem = read_number(numbers[0])
    if value is None:
        return None, ["unreadable"]
    reasons = [problem] if problem else []
    units = _UNIT.findall(answer)
    factor = Decimal(1)
    if units:
        factor = _unit_factor(units[0])
        if units[0].lower() not in ("kwh",) and not units[0].lower().startswith("kilowatt"):
            reasons.append("unit")
    rest = _PER_YEAR.sub(" ", _UNIT.sub(" ", _NUMBER_TOKEN.sub(" ", answer)))
    if re.search(r"[^\W\d_]", rest):
        reasons.append("text")
    digits, decimals = _digits(value)
    if digits > 18 or decimals > 5:
        reasons.append("size")
    return value * factor, reasons


_ENERGY_REASONS = {
    **_NUMBER_REASONS,
    "unit": ("it is not given in kWh", "die Angabe ist nicht in kWh"),
    "text": (
        "it holds text besides the amount and its unit",
        "es enthält neben Menge und Einheit weiteren Text",
    ),
}


def _indicator_answer(answers: Mapping[str, str], number: str) -> str:
    english, german, _ = SUSTAINABILITY_FIELDS[number]
    return strip_name(str(answers.get(number, "")), (english, german))


def _indicator_name(number: str, is_de: bool) -> str:
    return number if is_de else f"{number} ({SUSTAINABILITY_FIELDS[number][0]})"


def _presence_issue(number: str, answer: str, is_de: bool, basis_en: str, basis_de: str) -> str | None:
    name = _indicator_name(number, is_de)
    if not answer.strip():
        return f"Feld {name} ist leer oder fehlt." if is_de else f"Field {name} is empty or not in the draft."
    if is_placeholder(answer):
        return (
            f"Feld {name} enthält nur einen Platzhalter wie TBD."
            if is_de
            else f"Field {name} holds only a placeholder such as TBD."
        )
    if declined(answer):
        return (
            f"Feld {name} ist als nicht anwendbar markiert; {basis_de} verlangt die Angabe."
            if is_de
            else f"Field {name} is marked not applicable; {basis_en} asks for it."
        )
    if not_known(answer):
        return (
            f"Feld {name} gibt an, dass die Angabe nicht bekannt ist; {basis_de} verlangt sie."
            if is_de
            else f"Field {name} says that the information is not known; {basis_en} asks for it."
        )
    return None


def _is_indicator_answered(answer: str) -> bool:
    return bool(answer.strip()) and not is_placeholder(answer) and not declined(answer)


def _is_indicator_disclosed(answer: str) -> bool:
    """Whether a voluntary indicator is given, so that its source is asked for. "Unknown" gives none, although
    its form is still checked."""
    return _is_indicator_answered(answer) and not not_known(answer)


def _format_issue(number: str, answer: str, is_de: bool, tagged: frozenset[str] = frozenset()) -> str | None:
    """The format issue of an answered indicator S.6, S.7, S.10 to S.14, or S.17 to S.32, with the note of
    TAGGED_VALUE_NOTE where the value was read from the field's facts."""
    issue = _plain_format_issue(number, answer, is_de)
    return None if issue is None else issue + _tagged_note(number, tagged, is_de)


def _plain_format_issue(number: str, answer: str, is_de: bool) -> str | None:
    kind = SUSTAINABILITY_FIELDS[number][2]
    name = _indicator_name(number, is_de)
    if kind == DATE:
        if is_iso_date(without_type_prefix(answer)):
            return None
        return (
            f"Feld {name} enthält kein Datum im Format JJJJ-MM-TT ({{DATEFORMAT}})."
            if is_de
            else f"Field {name} does not hold a date in the format YYYY-MM-DD ({{DATEFORMAT}})."
        )
    if kind == ENERGY_OR_PERCENTAGE:
        has_energy_unit = bool(_UNIT.search(answer))
        _kwh, energy_reasons = energy_kwh(answer)
        pct_cleaned = re.sub(
            r"\b(?:percent(?:age)?|prozent(?:satz)?|annually|jährlich|p\.?\s?a\.?|per\s+year|pro\s+jahr)\b",
            " ",
            answer.replace("%", " "),
            flags=re.I,
        )
        pct_reason = _number_issue(pct_cleaned, 11, 10, integer=False, currency=False)
        if pct_reason is None and re.findall(r"[^\W\d_]+", _NUMBER_TOKEN.sub(" ", pct_cleaned)):
            pct_reason = "text"
        if not energy_reasons or (not has_energy_unit and pct_reason is None):
            return None
        if not has_energy_unit and (
            "%" in answer or re.search(r"\b(?:percent(?:age)?|prozent(?:satz)?)\b", answer, re.I)
        ):
            detail = _NUMBER_REASONS[pct_reason][1 if is_de else 0]
        elif energy_reasons:
            detail = _ENERGY_REASONS[energy_reasons[0]][1 if is_de else 0]
        else:
            detail = _NUMBER_REASONS[pct_reason or "text"][1 if is_de else 0]
        if is_de:
            return (
                f"Feld {name} enthält weder eine Menge in kWh {{DEZIMALWERT-18/5}} noch einen "
                f"Prozentsatz {{DEZIMALWERT-11/10}}: {detail}."
            )
        return (
            f"Field {name} does not hold an amount in kilowatt-hours (kWh) {{DECIMAL-18/5}} or a "
            f"percentage {{DECIMAL-11/10}}: {detail}."
        )
    if kind == PERCENTAGE:
        reason = _number_issue(answer.replace("%", " "), 11, 10, integer=False, currency=False)
        expected = ("a percentage {DECIMAL-11/10}", "keinen Prozentsatz {DEZIMALWERT-11/10}")
    elif kind == QUANTITY:
        reason = _number_issue(answer, 18, 5, integer=False, currency=False)
        expected = ("an amount {DECIMAL-18/5}", "keine Menge {DEZIMALWERT-18/5}")
        if reason == "text" and len(re.findall(r"[^\W\d_]+", answer)) <= 5:
            # The unit may take several words: "kg CO2e per transaction".
            reason = None
    else:
        return None
    if reason is None:
        return None
    detail = _NUMBER_REASONS[reason]
    if is_de:
        return f"Feld {name} enthält {expected[1]}: {detail[1]}."
    return f"Field {name} does not hold {expected[0]}: {detail[0]}."


def sustainability_issues(
    answers: Mapping[str, str], is_de: bool, tagged: Mapping[str, str] | None = None
) -> tuple[list[str], bool]:
    """The issues of the indicators S.1 to S.36, and whether any of S.1 to S.9 holds an answer.

    S.1 to S.9 are mandatory (Art. 4(1) and Table 2 of the Annex to Delegated Regulation (EU) 2025/422).
    S.10 to S.16 are required where S.8 exceeds 500 000 kWh (Art. 4(2) and Table 3); below that threshold,
    voluntary disclosure of S.10-S.11 requires S.15 and S.12-S.14 requires S.16 (Art. 4(2) subpara. 2), and
    forms are checked wherever answered. Table 4 (S.17 to S.36) is optional (Art. 4(3)), with source fields
    S.33 to S.36 required for any disclosed optional group.

    ``tagged`` holds the value that the Inline XBRL facts of an answered indicator report (tagged_values in
    tag_text.py); the forms, the order of S.6 and S.7 and the threshold of S.8 are read from it, and an issue
    on such a field says so. Whether a field is answered is read from the answer a reader sees.
    """
    read = frozenset(tagged or {})
    shown = answers
    answers = {**answers, **(tagged or {})}
    issues: list[str] = []
    answered = False
    basis_en, basis_de = "Art. 4(1) of Delegated Regulation (EU) 2025/422", "Art. 4 Abs. 1 VO (EU) 2025/422"
    for number in MANDATORY_INDICATORS:
        answer = _indicator_answer(answers, number)
        presence = _presence_issue(number, answer, is_de, basis_en, basis_de)
        if presence:
            issues.append(presence)
            if answer.strip() and not is_placeholder(answer):
                answered = True
            continue
        answered = True
        if issue := _format_issue(number, answer, is_de, read):
            issues.append(issue)
    start, end = (_indicator_answer(answers, number) for number in ("S.6", "S.7"))
    if (
        is_iso_date(start)
        and is_iso_date(end)
        and date.fromisoformat(_bare(start)) > date.fromisoformat(_bare(end))
    ):
        note = _tagged_note("S.6", read, is_de) or _tagged_note("S.7", read, is_de)
        issues.append(
            f"Der Beginn des Zeitraums (S.6) liegt nach seinem Ende (S.7).{note}"
            if is_de
            else f"The beginning of the period (S.6) is later than its end (S.7).{note}"
        )

    energy = _indicator_answer(answers, "S.8")
    kwh: Decimal | None = None
    # Where the tagged value of S.8 is read, the answer's amount also counts for the threshold, so that S.10
    # to S.16 are required where either exceeds it (the tag check reports where the two differ).
    shown_kwh = energy_kwh(_indicator_answer(shown, "S.8"))[0] if "S.8" in read else None
    if not _presence_issue("S.8", energy, is_de, basis_en, basis_de):
        kwh, reasons = energy_kwh(energy)
        if reasons:
            name = _indicator_name("S.8", is_de)
            details = "; ".join(_ENERGY_REASONS[reason][1 if is_de else 0] for reason in reasons)
            note = _tagged_note("S.8", read, is_de)
            issues.append(
                f"Feld {name} enthält keine Menge in Kilowattstunden (kWh) {{DEZIMALWERT-18/5}}: "
                f"{details}.{note}"
                if is_de
                else f"Field {name} does not hold an amount in kilowatt-hours (kWh) {{DECIMAL-18/5}}: "
                f"{details}.{note}"
            )

    supplementary = {number: _indicator_answer(answers, number) for number in SUPPLEMENTARY_INDICATORS}
    basis_en, basis_de = "Art. 4(2) of Delegated Regulation (EU) 2025/422", "Art. 4 Abs. 2 VO (EU) 2025/422"
    over = any(value is not None and value > ENERGY_THRESHOLD_KWH for value in (kwh, shown_kwh))
    if kwh is not None and shown_kwh is not None and (kwh > ENERGY_THRESHOLD_KWH) != (
        shown_kwh > ENERGY_THRESHOLD_KWH
    ):
        tagged_over = kwh > ENERGY_THRESHOLD_KWH
        if is_de:
            which = (
                "Der getaggte Wert von Feld S.8 überschreitet 500 000 kWh, die Menge in der Antwort nicht"
                if tagged_over
                else "Die Menge in der Antwort auf Feld S.8 überschreitet 500 000 kWh, ihr getaggter Wert "
                "nicht"
            )
            issues.append(
                f"{which}; die Felder S.10 bis S.16 werden als erforderlich geprüft (Art. 4 Abs. 2 VO (EU) "
                "2025/422), und ITS.TAG_TEXT_CONSISTENCY meldet die Abweichung."
            )
        else:
            which = (
                "The tagged value of field S.8 exceeds 500 000 kWh, the amount its answer shows does not"
                if tagged_over
                else "The amount the answer to field S.8 shows exceeds 500 000 kWh, its tagged value does "
                "not"
            )
            issues.append(
                f"{which}; fields S.10 to S.16 are checked as required (Art. 4(2) of Delegated Regulation "
                "(EU) 2025/422), and ITS.TAG_TEXT_CONSISTENCY reports the difference."
            )
    if over:
        for number, answer in supplementary.items():
            if presence := _presence_issue(number, answer, is_de, basis_en, basis_de):
                issues.append(presence)
    elif kwh is None and any(
        _presence_issue(number, a, is_de, "", "") for number, a in supplementary.items()
    ):
        issues.append(
            "Ob die Felder S.10 bis S.16 anzugeben sind (Energieverbrauch über 500 000 kWh, Art. 4 Abs. 2 "
            "VO (EU) 2025/422), lässt sich nicht bestimmen, weil Feld S.8 keine lesbare Menge enthält."
            if is_de
            else "Whether fields S.10 to S.16 are required (energy consumption above 500 000 kWh, Art. 4(2) "
            "of Delegated Regulation (EU) 2025/422) cannot be decided, because field S.8 holds no readable "
            "amount."
        )
    if not over:
        for source_num, triggers in SUPPLEMENTARY_SOURCE_GROUPS:
            if any(_is_indicator_disclosed(supplementary[t]) for t in triggers) and (
                presence := _presence_issue(source_num, supplementary[source_num], is_de, basis_en, basis_de)
            ):
                issues.append(presence)
    for number, answer in supplementary.items():
        if over and not_known(answer):
            continue  # reported above
        if _is_indicator_answered(answer) and (issue := _format_issue(number, answer, is_de, read)):
            issues.append(issue)

    optional = {number: _indicator_answer(answers, number) for number in OPTIONAL_INDICATORS}
    opt_basis_en = "Art. 4(3) of Delegated Regulation (EU) 2025/422"
    opt_basis_de = "Art. 4 Abs. 3 VO (EU) 2025/422"
    for source_num, triggers in OPTIONAL_SOURCE_GROUPS:
        if any(_is_indicator_disclosed(optional[t]) for t in triggers) and (
            presence := _presence_issue(source_num, optional[source_num], is_de, opt_basis_en, opt_basis_de)
        ):
            issues.append(presence)
    for number, answer in optional.items():
        if _is_indicator_answered(answer) and (issue := _format_issue(number, answer, is_de, read)):
            issues.append(issue)
    return issues, answered


# Which kinds a regime's table types, for the rule pages.
def typed_fields(regime: WhitepaperType, code_lists: bool) -> dict[str, FieldType]:
    return {
        number: field
        for number, field in FIELD_TYPES[regime].items()
        if (field.kind in CODE_LIST_KINDS) is code_lists
    }


__all__ = [
    "CODES",
    "calendar_date_readings",
    "calendar_dates_in",
    "field_codes",
    "field_flag",
    "field_holds",
    "ENERGY_KWH",
    "energy_kwh",
    "field_type_issues",
    "has_calendar_date",
    "is_iso_date",
    "iso_dates_in",
    "label_fits",
    "number_readings",
    "predefined_text_issues",
    "read_number",
    "strip_name",
    "sustainability_issues",
    "type_issue",
    "typed_fields",
    "without_type_prefix",
]
