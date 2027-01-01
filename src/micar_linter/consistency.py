"""Cross-field checks and MiCAR time limits on numbered template drafts (ITS.CROSS_FIELD_CONSISTENCY).

The checks compare fields of Tables 2 to 4 of the Annex to Implementing Regulation (EU) 2024/2984 with each
other and with the time limits of MiCAR. No issue quotes an answer of the draft: the messages name field
numbers, counts, ISO codes and fixed text only. The module uses the Python standard library only, so the
browser playground's JSON path never imports lxml.

Sources, read on 2026-12-03 in the English and German Official Journal text as the Publications Office
Cellar served it:

- Regulation (EU) 2023/1114 (MiCAR, OJ L 150, 9.6.2023): Art. 3(1), point (34), Art. 8(5), Art. 9(1),
  Art. 12(2), Art. 28 and Art. 51(11) and (13). English text
  https://publications.europa.eu/resource/cellar/01d55833-0660-11ee-b12e-01aa75ed71a1.0006.03/DOC_1, German
  text .0004.03/DOC_1 of the same work. Each of these paragraphs reads the same, word for word, in the English
  consolidated text of 9 January 2024
  (https://publications.europa.eu/resource/cellar/92d9c8a8-b47a-11ee-b164-01aa75ed71a1.0006.02/DOC_2), as a
  paragraph-level comparison of 2026-12-05 over the texts served on 2026-12-03 found. The Publications Office
  notice served on 2026-12-03 lists six corrigenda (32023R1114R(01) to R(06)) and one amending act (Regulation
  (EU) 2023/2869). The record of 2026-10-31 (docs/research/2026-10-31-oj-verification.md) names the two
  corrigenda that exist in English or German and what they correct: R(03) of 2 May 2024 (English and German:
  Art. 45(4), Art. 81(15), point (a), Art. 92(2) and Art. 111(1)) and R(04) of 30 October 2024 (German:
  Art. 20(3) and the term "Krypto-Dienstleistung"). Neither names a provision cited here. The German
  Art. 8(5), 9(1), 12(2), 28 and 51(11) and (13) in the text read on 2026-12-03 hold no form of that term
  (Art. 28 and 51(13) were checked for it on 2026-12-06); the German Art. 3(1), point (34), holds
  "Kryptowerte-Dienstleistungen" and is not quoted here. The corrigenda themselves were not reread on
  2026-12-03.
- Implementing Regulation (EU) 2024/2984 (OJ L, 2024/2984, 3.12.2024): the numbers and the English and German
  names of the fields read here in Tables 2 to 4 of its Annex, and the fundraising targets E.3 and C.2 and the
  subscription goals E.4, E.5, C.3 and C.4, whose descriptions take an amount "in an official currency or any
  other crypto-assets" (C.2: "or in any other crypto-asset") in the format "Amount in monetary value
  {DECIMAL-18/3}" or "Numerical {INTEGER-n}". English text
  http://publications.europa.eu/resource/cellar/6e4786f3-b117-11ef-acb1-01aa75ed71a1.0006.03/DOC_1, German
  text .0004.03/DOC_1 of the same work. The Publications Office notice served that day lists no amendment and
  no corrigendum.

Art. 8(5) and Art. 51(11) MiCAR ask for notification at least 20 working days before publication, Art. 12(2)
at least seven working days. The linter counts weekdays (Monday to Friday) from the day after notification up
to and including the publication day and deducts no public holiday. Whether the publication day counts toward
the working days is left open, so a count from the minimum up to the margin in `_LEAD_MARGIN` goes to review.
The margin is the linter's own allowance for public holidays and for that open question; no provision sets it.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from functools import cache

from micar_linter.placeholders import declined, is_placeholder, not_known
from micar_linter.predefined_texts import UTILITY_FIELD
from micar_linter.template_checks import (
    field_codes,
    field_flag,
    is_iso_date,
    read_number,
    strip_name,
)
from micar_linter.template_fields import FIELD_NAMES
from micar_linter.template_types import (
    FIELD_TYPES,
    ISO_4217,
    MEMBER_STATES_BY_CODE,
    NOTIFICATION_DATE_FIELDS,
    NOTIFICATION_DATE_NAMES,
)
from micar_linter.whitepaper import WhitepaperType

_SUBMISSION_FIELDS = {
    WhitepaperType.OTHER: "F.5",
    WhitepaperType.ART: "B.8",
    WhitepaperType.EMT: "B.5",
}
_PUBLICATION_FIELDS = {
    WhitepaperType.OTHER: "F.10",
    WhitepaperType.ART: "B.12",
    WhitepaperType.EMT: "B.9",
}
_START_FIELDS = {
    WhitepaperType.OTHER: "F.9",
    WhitepaperType.ART: "B.11",
    WhitepaperType.EMT: "B.8",
}
_REGISTRATION_FIELDS = {
    WhitepaperType.OTHER: ("A.5", "B.6", "C.5"),
    WhitepaperType.ART: ("A.6",),
    WhitepaperType.EMT: ("A.6",),
}
_SUBSCRIPTION_FIELDS = {
    WhitepaperType.OTHER: ("E.20", "E.21", "E.22"),
    WhitepaperType.ART: ("C.15", "C.16", "C.17"),
}
_GOAL_FIELDS = {
    WhitepaperType.OTHER: ("E.4", "E.3", "E.5"),
    WhitepaperType.ART: ("C.3", "C.2", "C.4"),
}
_STATE_FIELDS = {
    WhitepaperType.OTHER: ("F.18", "F.19"),
    WhitepaperType.ART: ("B.19", "B.20"),
    WhitepaperType.EMT: ("B.16", "B.17"),
}

# The minimum lead times in working days (Art. 8(5) and Art. 51(11) MiCAR: 20; Art. 12(2): seven) and the
# linter's own margin above them: a count from the minimum up to minimum + margin weekdays goes to review.
_LEAD_DAYS = 20
_MODIFIED_LEAD_DAYS = 7
_LEAD_MARGIN = {_LEAD_DAYS: 4, _MODIFIED_LEAD_DAYS: 2}

# The groups of fields the rule compares, named in every finding: English, German.
_GROUPS = {
    "lead": ("notification and publication dates", "Datum der Mitteilung und Datum der Veröffentlichung"),
    "start": (
        "publication date and starting date",
        "Datum der Veröffentlichung und Beginn des Angebots oder der Zulassung",
    ),
    "registration": ("registration and notification dates", "Registrierungsdatum und Datum der Mitteilung"),
    "period": ("start and end of the subscription period", "Beginn und Ende der Zeichnungsfrist"),
    "time_limited": ("time-limited offer and subscription period", "befristetes Angebot und Zeichnungsfrist"),
    "goals": ("subscription goals", "Zeichnungsziele"),
    "utility": ("utility-token flags", "Angaben zum Utility-Token"),
    "issuer": ("issuer flag and Part B", "Angabe zum abweichenden Emittenten und Teil B"),
    "states": ("home and host Member States", "Herkunftsmitgliedstaat und Aufnahmemitgliedstaaten"),
}

_NUMBER_TOKEN = re.compile(
    r"(?<![\w.,])[+-]?\d(?:[\d.,]|[ \u00a0\u202f'](?=\d{3}(?!\d)))*(?<![.,])"
)
_CURRENCY_SYMBOLS = {"€": "EUR", "$": "USD", "£": "GBP", "¥": "JPY"}
# The token directly before and directly after a goal's number, with only spaces between: a currency sign or
# a word (a trailing full stop, as in "ca.", belongs to the word).
_TOKEN_BEFORE = re.compile(r"(?:(?P<sign>[€$£¥])|(?P<word>[^\W\d_]+)\.?)\s*$")
_TOKEN_AFTER = re.compile(r"^\s*(?:(?P<sign>[€$£¥])|(?P<word>[^\W\d_]+))")
# Words that qualify a goal and name no unit, in English and German ("up to", "at least", "bis zu", "ca."),
# casefolded; a phrase counts by its last word, the one next to the number.
_QUALIFIERS = frozenset(
    {
        "up", "to", "at", "least", "most", "approximately", "approx", "about", "around", "circa", "ca",
        "minimum", "maximum", "min", "max", "target", "bis", "zu", "mindestens", "höchstens", "maximal",
        "minimal", "etwa", "rund", "ungefähr", "zirka",
    }
)
# Words that scale the number ("10 million EUR"); a goal written with one is not read.
_MAGNITUDES = frozenset(
    {
        "k", "m", "bn", "mn", "thousand", "million", "millions", "billion", "billions", "tsd", "tausend",
        "mio", "millionen", "mrd", "milliarde", "milliarden",
    }
)
_ITEM_SEPARATOR = re.compile(r"\s*(?:[,;/&\n]|\band\b|\bund\b|\bor\b|\boder\b)\s*", re.I)
_ALL_STATES = re.compile(
    r"^(?:all\b.*\bmember\s+states?\b|all\s+(?:eu|eea)\b.*|alle\b.*\bmitgliedstaaten\b|(?:eu|ewr|eea)-?weit)",
    re.I,
)
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def weekdays_between(start: date, end: date) -> int:
    """Signed weekday (Monday to Friday) count from `start` (exclusive) to `end` (inclusive)."""
    if end < start:
        return -weekdays_between(end, start)
    total_days = (end - start).days
    full_weeks, extra_days = divmod(total_days, 7)
    start_wd = start.weekday()
    extra_weekdays = sum(1 for offset in range(1, extra_days + 1) if (start_wd + offset) % 7 < 5)
    return full_weeks * 5 + extra_weekdays


def _weekdays(count: int, is_de: bool) -> str:
    if is_de:
        return f"{count} Wochentag{'' if count == 1 else 'e'} (Montag bis Freitag)"
    return f"{count} weekday{'' if count == 1 else 's'} (Monday to Friday)"


def _and(items: list[str], is_de: bool) -> str:
    word = " und " if is_de else " and "
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + word + items[-1]


def _field_names(number: str, regime: WhitepaperType) -> tuple[str, ...]:
    names: list[str] = []
    if number in ("01", "I.01"):
        names.extend(NOTIFICATION_DATE_NAMES)
    if number in FIELD_NAMES[regime]:
        names.append(FIELD_NAMES[regime][number])
    if number in FIELD_TYPES[regime]:
        names.append(FIELD_TYPES[regime][number].name_de)
    return tuple(dict.fromkeys(names))


def _label(number: str, regime: WhitepaperType, is_de: bool) -> str:
    if is_de:
        return number
    name = FIELD_NAMES[regime].get(number, "")
    return f"{number} ({name})" if name else number


def _clean_answer(answers: Mapping[str, str], number: str, regime: WhitepaperType) -> str:
    raw = str(answers.get(number, ""))
    stripped = strip_name(raw, _field_names(number, regime))
    return stripped.strip(" \t\r\n'\"\u201c\u201d\u201e\u201a\u2018\u2019")


def _is_answered(cleaned: str) -> bool:
    return bool(cleaned) and not (is_placeholder(cleaned) or declined(cleaned) or not_known(cleaned))


def _parse_iso(answers: Mapping[str, str], number: str, regime: WhitepaperType) -> date | None:
    """The field's date when it is written YYYY-MM-DD; any other form is skipped here, and ITS.FIELD_FORMATS
    and ITS.NOTIFICATION_DATE_FORMAT report it."""
    cleaned = _clean_answer(answers, number, regime)
    if not _is_answered(cleaned) or not is_iso_date(cleaned):
        return None
    try:
        return date.fromisoformat(cleaned)
    except ValueError:
        return None


def _parse_amount(
    answers: Mapping[str, str], number: str, regime: WhitepaperType
) -> tuple[Decimal, str | None] | None:
    """The amount of a subscription goal and its unit, or None when the field holds no single amount.

    The template takes a goal in an official currency or in another crypto-asset. The unit is read only from
    the token directly before or directly after the number. A currency sign is that currency. After the
    number, an ISO 4217 code in capitals is a currency and any other word (a ticker such as ETH or USDC,
    "tokens", "Euro") is a unit of its own; before the number, only a word in capitals counts (EUR, USDC), so
    lead-in words such as "Goal of" are no unit. Qualifiers such as "up to", "at least", "approximately",
    "bis zu", "mindestens" or "ca." name no unit, and words further away (a parenthetical such as "(five
    hundred thousand)") are not read. An answer with two different units next to its number, a scaling word
    such as "million", or more than one number gives no amount.
    """
    cleaned = _clean_answer(answers, number, regime)
    if not _is_answered(cleaned):
        return None
    tokens = list(_NUMBER_TOKEN.finditer(cleaned))
    if len(tokens) != 1:
        return None
    token = tokens[0]
    value, _ = read_number(token.group())
    if value is None:
        return None
    units: set[str] = set()
    before = _TOKEN_BEFORE.search(cleaned[: token.start()])
    after = _TOKEN_AFTER.match(cleaned[token.end() :])
    for found, is_before in ((before, True), (after, False)):
        if found is None:
            continue
        if found["sign"]:
            units.add(_CURRENCY_SYMBOLS[found["sign"]])
            continue
        word = found["word"]
        folded = word.casefold()
        if folded in _MAGNITUDES:
            return None
        if folded in _QUALIFIERS or (is_before and not word.isupper()):
            continue
        units.add(word if word in ISO_4217 else folded)
    if len(units) > 1:
        return None
    return value, next(iter(units), None)


def _norm_words(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text).casefold().translate(_UMLAUTS)
    return " ".join(re.findall(r"[^\W_]+", folded))


@cache
def _state_name_to_code() -> dict[str, str]:
    mapping: dict[str, str] = {}
    for code, names in MEMBER_STATES_BY_CODE.items():
        canonical = "GR" if code == "EL" else code
        for name in names:
            norm = _norm_words(name)
            mapping[norm] = canonical
            if norm.startswith("the "):
                mapping[norm.removeprefix("the ")] = canonical
    return mapping


def _parse_state_codes(cleaned: str) -> set[str]:
    lookup = _state_name_to_code()
    codes: set[str] = set()
    for part in _ITEM_SEPARATOR.split(cleaned):
        item = part.strip(" \t\r\n.;:'\"“”„()")
        if not item:
            continue
        upper = item.upper()
        if upper in MEMBER_STATES_BY_CODE:
            codes.add("GR" if upper == "EL" else upper)
            continue
        norm = _norm_words(item)
        if norm.startswith("the "):
            norm = norm.removeprefix("the ")
        if norm in lookup:
            codes.add(lookup[norm])
    return codes


class _Compared:
    """The field groups a finding compared, in check order, each with the fields it read."""

    def __init__(self) -> None:
        self.groups: dict[str, list[str]] = {}

    def add(self, group: str, *fields: str) -> None:
        known = self.groups.setdefault(group, [])
        known.extend(field for field in fields if field not in known)

    def note(self, is_de: bool) -> str:
        parts = [
            f"{_GROUPS[group][1 if is_de else 0]} ({', '.join(fields)})"
            for group, fields in self.groups.items()
        ]
        return ("Verglichene Feldgruppen: " if is_de else "Compared field groups: ") + "; ".join(parts) + "."


def lead_time_issue(
    wd: int, minimum: int, article: tuple[str, str], labels: tuple[str, str], is_modi: bool, is_de: bool
) -> str | None:
    """Below the minimum: too short. From the minimum up to the margin: review with the linter's allowance."""
    margin = _LEAD_MARGIN[minimum]
    if wd > minimum + margin:
        return None
    notif_lbl, pub_lbl = labels
    art_en, art_de = article
    counted = (
        "gezählt vom Tag nach der Mitteilung bis einschließlich des Tages der Veröffentlichung"
        if is_de
        else "counted from the day after notification up to and including the publication day"
    )
    modi = (" bei einer Änderung (MODI)" if is_de else " for a modification (MODI)") if is_modi else ""
    lie = ("liegt" if is_de else "lies") if wd == 1 else ("liegen" if is_de else "lie")
    if wd < minimum:
        return (
            f"Zwischen Mitteilungsdatum ({notif_lbl}) und Veröffentlichungsdatum ({pub_lbl}) {lie}{modi} "
            f"nur {_weekdays(wd, True)}, {counted}; {art_de} MiCAR verlangt mindestens {minimum} Arbeitstage."
            if is_de
            else f"Only {_weekdays(wd, False)} {lie} between notification ({notif_lbl}) and publication "
            f"({pub_lbl}){modi}, {counted}; {art_en} MiCAR requires at least {minimum} working days."
        )
    return (
        f"Zwischen Mitteilungsdatum ({notif_lbl}) und Veröffentlichungsdatum ({pub_lbl}) {lie}{modi} "
        f"{_weekdays(wd, True)}, {counted}. {art_de} MiCAR verlangt mindestens {minimum} Arbeitstage. "
        f"{minimum} bis {minimum + margin} Wochentage legt der Linter zur Prüfung vor: Dieser Spielraum ist "
        "seine eigene Reserve für Feiertage, die er nicht abzieht, und für die offene Frage, ob der Tag der "
        "Veröffentlichung mitzählt."
        if is_de
        else f"{_weekdays(wd, False)} {lie} between notification ({notif_lbl}) and publication "
        f"({pub_lbl}){modi}, {counted}. {art_en} MiCAR requires at least {minimum} working days. The linter "
        f"sends {minimum} to "
        f"{minimum + margin} weekdays to review as its own allowance for public holidays, which it does not "
        "deduct, and for the open question whether the publication day counts."
    )


def _check_timelines(
    answers: Mapping[str, str],
    regime: WhitepaperType,
    is_de: bool,
    compared: _Compared,
    *,
    check_lead: bool = True,
) -> list[str]:
    issues: list[str] = []

    notif_field = NOTIFICATION_DATE_FIELDS[regime]
    pub_field = _PUBLICATION_FIELDS[regime]
    start_field = _START_FIELDS[regime]
    sub_field = _SUBMISSION_FIELDS[regime]

    notif_date = _parse_iso(answers, notif_field, regime)
    pub_date = _parse_iso(answers, pub_field, regime)
    start_date = _parse_iso(answers, start_field, regime)

    raw_codes = (
        field_codes(sub_field, str(answers.get(sub_field, "")), regime) if sub_field in answers else set()
    )
    codes = {"EROR" if c == "ERROR" else c for c in raw_codes}
    is_corr = bool(codes & {"CORR", "EROR"}) and not (codes - {"CORR", "EROR"})
    is_modi = codes == {"MODI"}
    is_non_initial = bool(codes & {"MODI", "CORR", "EROR"})

    notif_lbl = _label(notif_field, regime, is_de)
    pub_lbl = _label(pub_field, regime, is_de)
    start_lbl = _label(start_field, regime, is_de)

    # 1. Notification to publication lead time (MiCAR Art. 8(5), 12(2), 51(11))
    if check_lead and notif_date is not None and pub_date is not None and not is_corr:
        compared.add("lead", notif_field, pub_field)
        lead: tuple[int, tuple[str, str]] | None = None
        if regime is WhitepaperType.OTHER:
            lead = (
                (_MODIFIED_LEAD_DAYS, ("Art. 12(2)", "Art. 12 Abs. 2"))
                if is_modi
                else (_LEAD_DAYS, ("Art. 8(5)", "Art. 8 Abs. 5"))
            )
        elif regime is WhitepaperType.EMT and not is_modi:
            lead = (_LEAD_DAYS, ("Art. 51(11)", "Art. 51 Abs. 11"))
        # Compare the dates themselves: a publication on a Saturday and a notification on the next Sunday have
        # no weekday between them, and the publication is still earlier.
        if pub_date < notif_date:
            issues.append(
                f"Das Datum der Veröffentlichung ({pub_lbl}) liegt vor dem Datum der Mitteilung "
                f"({notif_lbl})."
                if is_de
                else f"The publication date ({pub_lbl}) is earlier than the date of notification "
                f"({notif_lbl})."
            )
        elif lead is not None:
            minimum, article = lead
            wd = weekdays_between(notif_date, pub_date)
            issue = lead_time_issue(wd, minimum, article, (notif_lbl, pub_lbl), is_modi, is_de)
            if issue:
                issues.append(issue)

    # 2. Publication against the starting date of the offer or admission (Art. 9(1), Art. 28, Art. 51(13))
    if pub_date is not None and start_date is not None and not is_non_initial:
        compared.add("start", pub_field, start_field)
        if regime is WhitepaperType.OTHER and pub_date >= start_date:
            # The English text of Art. 9(1) asks for publication "in any event before the starting date of,
            # the offer to the public of those crypto-assets or the admission to trading of those
            # crypto-assets"; the German text reads "bzw. zum Startdatum der Zulassung" for admission. The
            # check follows the English text in both languages and quotes the German wording in German.
            issues.append(
                f"Das Datum der Veröffentlichung ({pub_lbl}) fällt auf den Beginn des öffentlichen Angebots "
                f"oder der Zulassung zum Handel ({start_lbl}) oder danach. Art. 9 Abs. 1 MiCAR verlangt die "
                "Veröffentlichung „in jedem Fall vor dem Startdatum des öffentlichen Angebots dieser "
                "Kryptowerte bzw. zum Startdatum der Zulassung“. Die Prüfung folgt der englischen "
                "Fassung, die in beiden Fällen eine Veröffentlichung vor dem Startdatum verlangt, und legt "
                "daher auch eine Veröffentlichung am Startdatum der Zulassung zur Prüfung vor."
                if is_de
                else f"The publication date ({pub_lbl}) falls on or after the starting date of the offer to "
                f"the public or admission to trading ({start_lbl}). The English text of Art. 9(1) MiCAR "
                "requires publication before that starting date. The check follows the English text; the "
                "German text reads differently for admission to trading (see the rule page)."
            )
        elif regime is WhitepaperType.EMT and pub_date > start_date:
            # Art. 51(13) asks for publication "Before offering the e-money token to the public in the Union
            # or seeking an admission to trading", a sequence of acts that one day can hold: a publication on
            # the starting date can still precede the offer, so only a later date is reported.
            issues.append(
                f"Das Datum der Veröffentlichung ({pub_lbl}) liegt nach dem Beginn des öffentlichen Angebots "
                f"oder der Zulassung zum Handel ({start_lbl}). Nach Art. 51 Abs. 13 MiCAR muss der "
                "Emittent das Kryptowerte-Whitepaper veröffentlichen, bevor der E-Geld-Token öffentlich "
                "angeboten oder seine Zulassung zum Handel beantragt wird."
                if is_de
                else f"The publication date ({pub_lbl}) is later than the starting date of the offer to the "
                f"public or admission to trading ({start_lbl}). Art. 51(13) MiCAR requires the issuer to "
                "publish the crypto-asset white paper before offering the e-money token to the public or "
                "seeking its admission to trading."
            )
        elif regime is WhitepaperType.ART and pub_date > start_date:
            issues.append(
                f"Das Datum der Veröffentlichung ({pub_lbl}) liegt nach dem Beginn des öffentlichen Angebots "
                f"oder der Zulassung zum Handel ({start_lbl}); nach Art. 28 MiCAR muss das Whitepaper "
                "spätestens zum Beginn öffentlich zugänglich sein."
                if is_de
                else f"The publication date ({pub_lbl}) is later than the starting date of the offer to the "
                f"public or admission to trading ({start_lbl}); Art. 28 MiCAR requires public access no "
                "later than the starting date."
            )

    # 3. Registration dates on or before the notification date
    if notif_date is not None:
        for reg_field in _REGISTRATION_FIELDS[regime]:
            reg_date = _parse_iso(answers, reg_field, regime)
            if reg_date is None:
                continue
            compared.add("registration", reg_field, notif_field)
            if reg_date > notif_date:
                reg_lbl = _label(reg_field, regime, is_de)
                issues.append(
                    f"Das Registrierungsdatum in Feld {reg_lbl} liegt nach dem Datum der Mitteilung "
                    f"({notif_lbl})."
                    if is_de
                    else f"The registration date in field {reg_lbl} is later than the date of notification "
                    f"({notif_lbl})."
                )

    return issues


def _check_subscription_and_goals(
    answers: Mapping[str, str], regime: WhitepaperType, is_de: bool, compared: _Compared
) -> list[str]:
    issues: list[str] = []

    # 4. Subscription period start on or before its end, and the time-limited offer flag
    if regime in _SUBSCRIPTION_FIELDS:
        flag_f, start_f, end_f = _SUBSCRIPTION_FIELDS[regime]
        start_sub = _parse_iso(answers, start_f, regime)
        end_sub = _parse_iso(answers, end_f, regime)
        if start_sub is not None and end_sub is not None:
            compared.add("period", start_f, end_f)
            if start_sub > end_sub:
                issues.append(
                    f"Der Beginn der Zeichnungsfrist ({_label(start_f, regime, is_de)}) liegt nach deren "
                    f"Ende ({_label(end_f, regime, is_de)})."
                    if is_de
                    else f"The subscription period start ({_label(start_f, regime, is_de)}) is later than "
                    f"its end ({_label(end_f, regime, is_de)})."
                )
        time_limited = field_flag(flag_f, str(answers.get(flag_f, "")), regime) if flag_f in answers else None
        if time_limited is not None:
            start_clean = _clean_answer(answers, start_f, regime)
            end_clean = _clean_answer(answers, end_f, regime)
            start_ans, end_ans = _is_answered(start_clean), _is_answered(end_clean)
            # A date field counts when it holds a date or is marked not applicable ("N/A, ..."); an empty,
            # absent or placeholder field is no answer, so a lone flag compares nothing.
            given = [
                field
                for field, clean, answered in ((start_f, start_clean, start_ans), (end_f, end_clean, end_ans))
                if answered or declined(clean)
            ]
            if given:
                compared.add("time_limited", flag_f, *given)
            # A true flag with a date empty or marked not applicable is left to the point rules
            # (ANNEX_I.E.P9, ANNEX_II.C.P7), which report the field; only a false flag with dates is new here.
            if time_limited is False and (start_ans or end_ans):
                flag_lbl = _label(flag_f, regime, is_de)
                issues.append(
                    f"Feld {flag_lbl} gibt kein befristetes Angebot an (false), während die "
                    f"Zeichnungsfristfelder ({start_f}/{end_f}) Daten enthalten."
                    if is_de
                    else f"Field {flag_lbl} states the offer is not time-limited (false), while "
                    f"subscription period fields ({start_f}/{end_f}) contain dates."
                )

    # 5. Subscription goals: minimum <= target <= maximum, for goals in the same unit or all without one
    if regime in _GOAL_FIELDS:
        min_f, target_f, max_f = _GOAL_FIELDS[regime]
        min_val = _parse_amount(answers, min_f, regime)
        target_val = _parse_amount(answers, target_f, regime)
        max_val = _parse_amount(answers, max_f, regime)

        min_gt_target = False
        target_gt_max = False
        if min_val is not None and target_val is not None and min_val[1] == target_val[1]:
            compared.add("goals", min_f, target_f)
            if min_val[0] > target_val[0]:
                min_gt_target = True
                issues.append(
                    f"Das Mindestziel ({_label(min_f, regime, is_de)}) übersteigt das Ziel der "
                    f"Mittelbeschaffung ({_label(target_f, regime, is_de)})."
                    if is_de
                    else f"The minimum subscription goal ({_label(min_f, regime, is_de)}) exceeds the "
                    f"target goal ({_label(target_f, regime, is_de)})."
                )
        if target_val is not None and max_val is not None and target_val[1] == max_val[1]:
            compared.add("goals", target_f, max_f)
            if target_val[0] > max_val[0]:
                target_gt_max = True
                issues.append(
                    f"Das Ziel der Mittelbeschaffung ({_label(target_f, regime, is_de)}) übersteigt "
                    f"das Höchstziel ({_label(max_f, regime, is_de)})."
                    if is_de
                    else f"The target goal ({_label(target_f, regime, is_de)}) exceeds the maximum "
                    f"subscription goal ({_label(max_f, regime, is_de)})."
                )
        if (
            min_val is not None
            and max_val is not None
            and min_val[1] == max_val[1]
            and not (min_gt_target and target_gt_max)
        ):
            compared.add("goals", min_f, max_f)
            if min_val[0] > max_val[0]:
                issues.append(
                    f"Das Mindestziel ({_label(min_f, regime, is_de)}) übersteigt das Höchstziel "
                    f"({_label(max_f, regime, is_de)})."
                    if is_de
                    else f"The minimum subscription goal ({_label(min_f, regime, is_de)}) exceeds the "
                    f"maximum goal ({_label(max_f, regime, is_de)})."
                )

    return issues


def _check_utility_and_issuer(answers: Mapping[str, str], is_de: bool, compared: _Compared) -> list[str]:
    """Table 2 only: the utility-token flags and B.1 against Part B."""
    regime = WhitepaperType.OTHER
    issues: list[str] = []

    # 6. Utility-token flags (05=false with D.6 or G.6 true stays in ITS.PREDEFINED_TEXT)
    flags = {
        number: field_flag(number, str(answers.get(number, "")), regime) if number in answers else None
        for number in (UTILITY_FIELD, "D.6", "G.6")
    }
    if sum(value is not None for value in flags.values()) >= 2:
        compared.add("utility", *(number for number, value in flags.items() if value is not None))
        fd6, fg6 = flags["D.6"], flags["G.6"]
        if fd6 is not None and fg6 is not None and fd6 != fg6:
            issues.append(
                "Die Utility-Token-Einstufungen in D.6 und G.6 widersprechen einander."
                if is_de
                else "The utility-token classifications in D.6 and G.6 contradict each other."
            )
        false_fields = [number for number in ("D.6", "G.6") if flags[number] is False]
        if flags[UTILITY_FIELD] is True and false_fields:
            listed = _and(false_fields, is_de)
            plural = len(false_fields) > 1
            issues.append(
                f"Feld {UTILITY_FIELD} ist true (Utility-Token), während {listed} false "
                f"{'sind' if plural else 'ist'}."
                if is_de
                else f"Field {UTILITY_FIELD} is true (utility token), while {listed} "
                f"{'are' if plural else 'is'} false."
            )

    # 7. B.1 (issuer different from the offeror) false against Part B fields B.2 and B.7
    b1 = field_flag("B.1", str(answers.get("B.1", "")), regime) if "B.1" in answers else None
    if b1 is not None:
        filled_part_b = [num for num in ("B.2", "B.7") if _is_answered(_clean_answer(answers, num, regime))]
        if b1 is False or filled_part_b:
            compared.add("issuer", "B.1", "B.2", "B.7")
        if b1 is False and filled_part_b:
            listed = _and([_label(num, regime, is_de) for num in filled_part_b], is_de)
            issues.append(
                f"Feld {_label('B.1', regime, is_de)} ist verneint (false), und Teil B enthält Angaben in "
                f"{listed}. Die Antworten wirken widersprüchlich; ob Teil B leer bleiben muss, wenn B.1 "
                "false ist, ist von Hand zu prüfen."
                if is_de
                else f"Field {_label('B.1', regime, is_de)} is false, while Part B holds entries in "
                f"{listed}. The answers read as incoherent; whether Part B must stay empty when B.1 is false "
                "needs checking by hand."
            )

    return issues


def cross_field_issues(
    answers: Mapping[str, str], regime: WhitepaperType, is_de: bool, *, check_lead: bool = True
) -> tuple[str, tuple[str, ...]]:
    """Run all cross-field and MiCAR time-limit checks on a numbered-field draft.

    Missing when no field group could be compared. Otherwise review with the issues, or pass; either way the
    last entry names the compared field groups, so a pass shows what it rests on. ``check_lead`` is false
    when COMMON.NOTIFICATION_LEAD_TIME reports the same dates, so the defect is reported once.
    """
    compared = _Compared()
    issues = _check_timelines(answers, regime, is_de, compared, check_lead=check_lead)
    issues += _check_subscription_and_goals(answers, regime, is_de, compared)
    if regime is WhitepaperType.OTHER:
        issues += _check_utility_and_issuer(answers, is_de, compared)

    # 8. Home Member State repeated among the host Member States (Art. 3(1), point (34), MiCAR)
    home_f, host_f = _STATE_FIELDS[regime]
    home_clean = _clean_answer(answers, home_f, regime)
    host_clean = _clean_answer(answers, host_f, regime)
    if _is_answered(home_clean) and _is_answered(host_clean):
        if _ALL_STATES.match(host_clean):
            compared.add("states", home_f, host_f)
        else:
            home_codes = _parse_state_codes(home_clean)
            host_codes = _parse_state_codes(host_clean)
            if home_codes and host_codes:
                compared.add("states", home_f, host_f)
                overlap = sorted(home_codes & host_codes)
                if overlap:
                    codes_str = ", ".join(overlap)
                    issues.append(
                        f"Die Aufnahmemitgliedstaaten ({_label(host_f, regime, is_de)}) wiederholen den "
                        f"Herkunftsmitgliedstaat ({_label(home_f, regime, is_de)}: {codes_str})."
                        if is_de
                        else f"Host Member States ({_label(host_f, regime, is_de)}) repeat the Home "
                        f"Member State ({_label(home_f, regime, is_de)}: {codes_str})."
                    )

    if not compared.groups:
        msg = (
            "Keine vergleichbaren Feldpaare für frist- oder feldübergreifende Konsistenzprüfungen gefunden."
            if is_de
            else "No comparable field pairs were found for cross-field and statutory timeline checks."
        )
        return "missing", (msg,)
    return ("review" if issues else "pass"), (*issues, compared.note(is_de))
