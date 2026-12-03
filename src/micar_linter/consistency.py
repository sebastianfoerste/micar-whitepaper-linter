"""Cross-field and MiCAR statutory timeline checks on numbered template drafts.

Evaluates relationships across multiple numbered fields of Implementing Regulation (EU)
2024/2984 and Delegated Regulation (EU) 2025/422 without quoting raw draft text in any issue.
Uses the Python standard library only so the browser playground's JSON path never imports lxml.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from functools import cache

from micar_linter.lei import has_valid_check_digits
from micar_linter.placeholders import is_not_applicable, is_placeholder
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
    SUSTAINABILITY_FIELDS,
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
_PARTY_LEI_FIELDS = {
    WhitepaperType.OTHER: ("A.6", "B.7", "C.6"),
    WhitepaperType.ART: ("A.7", "AA.1", "AA.3"),
    WhitepaperType.EMT: ("A.7", "A.27"),
}

_NUMBER_TOKEN = re.compile(
    r"(?<![\w.,])[+-]?\d(?:[\d.,]|[ \u00a0\u202f'](?=\d{3}(?!\d)))*(?<![.,])"
)
_LEI_CODE = re.compile(r"(?<![A-Za-z0-9])[A-Z0-9]{18}[0-9]{2}(?![A-Za-z0-9])")
_CURRENCY_WORDS = re.compile(r"\b[A-Z]{3}\b")
_CURRENCY_SYMBOLS = {"€": "EUR", "$": "USD", "£": "GBP", "¥": "JPY"}
_ITEM_SEPARATOR = re.compile(r"\s*(?:[,;/&\n]|\band\b|\bund\b|\bor\b|\boder\b)\s*", re.I)
_ALL_STATES = re.compile(
    r"^(?:all\b.*\bmember\s+states?\b|all\s+(?:eu|eea)\b.*|alle\b.*\bmitgliedstaaten\b|(?:eu|ewr|eea)-?weit)",
    re.I,
)
_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def weekdays_between(start: date, end: date) -> int:
    """Signed weekday (Monday-Friday) count from `start` (exclusive) to `end` (inclusive)."""
    if end < start:
        return -weekdays_between(end, start)
    total_days = (end - start).days
    full_weeks, extra_days = divmod(total_days, 7)
    start_wd = start.weekday()
    extra_weekdays = sum(1 for offset in range(1, extra_days + 1) if (start_wd + offset) % 7 < 5)
    return full_weeks * 5 + extra_weekdays


def _field_names(number: str, regime: WhitepaperType) -> tuple[str, ...]:
    names: list[str] = []
    if number in ("01", "I.01"):
        names.extend(NOTIFICATION_DATE_NAMES)
    if number in FIELD_NAMES[regime]:
        names.append(FIELD_NAMES[regime][number])
    if number in FIELD_TYPES[regime]:
        names.append(FIELD_TYPES[regime][number].name_de)
    if number in SUSTAINABILITY_FIELDS:
        names.extend(SUSTAINABILITY_FIELDS[number][:2])
    return tuple(dict.fromkeys(names))


def _label(number: str, regime: WhitepaperType, is_de: bool) -> str:
    if is_de:
        return number
    name = FIELD_NAMES[regime].get(number) or SUSTAINABILITY_FIELDS.get(number, ("",))[0]
    return f"{number} ({name})" if name else number


def _clean_answer(answers: Mapping[str, str], number: str, regime: WhitepaperType) -> str:
    raw = str(answers.get(number, ""))
    stripped = strip_name(raw, _field_names(number, regime))
    return stripped.strip(" \t\r\n'\"\u201c\u201d\u201e\u201a\u2018\u2019")


def _is_answered(cleaned: str) -> bool:
    return bool(cleaned) and not is_placeholder(cleaned) and not is_not_applicable(cleaned)


def _parse_iso(answers: Mapping[str, str], number: str, regime: WhitepaperType) -> date | None:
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
    cleaned = _clean_answer(answers, number, regime)
    if not _is_answered(cleaned):
        return None
    numbers = _NUMBER_TOKEN.findall(cleaned)
    if len(numbers) != 1:
        return None
    value, _ = read_number(numbers[0])
    if value is None:
        return None
    rest = _NUMBER_TOKEN.sub(" ", cleaned)
    found_currencies = {word for word in _CURRENCY_WORDS.findall(rest) if word in ISO_4217}
    for sym, iso in _CURRENCY_SYMBOLS.items():
        if sym in rest:
            found_currencies.add(iso)
    if len(found_currencies) > 1:
        return None
    currency = next(iter(found_currencies)) if found_currencies else None
    return value, currency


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


def _valid_leis(answers: Mapping[str, str], number: str, regime: WhitepaperType) -> set[str]:
    cleaned = _clean_answer(answers, number, regime)
    if not _is_answered(cleaned):
        return set()
    return {code for code in _LEI_CODE.findall(cleaned) if has_valid_check_digits(code)}


def _check_timelines(
    answers: Mapping[str, str], regime: WhitepaperType, is_de: bool
) -> tuple[list[str], int]:
    issues: list[str] = []
    comparable = 0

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

    # 1. Notification-to-publication lead time (MiCAR Art. 8(5), 12(2), 51(11))
    if notif_date is not None and pub_date is not None and not is_corr:
        comparable += 1
        wd = weekdays_between(notif_date, pub_date)
        if wd < 0:
            issues.append(
                f"Das Datum der Veröffentlichung ({pub_lbl}) liegt vor dem Datum der Mitteilung "
                f"({notif_lbl})."
                if is_de
                else f"The publication date ({pub_lbl}) is earlier than the date of notification "
                f"({notif_lbl})."
            )
        elif regime is WhitepaperType.OTHER:
            if is_modi and wd < 7:
                issues.append(
                    f"Zwischen Mitteilungsdatum ({notif_lbl}) und Veröffentlichungsdatum ({pub_lbl}) liegen "
                    f"bei einer Änderung (MODI) nur {wd} Werktage; Art. 12 Abs. 2 MiCAR verlangt mindestens "
                    "7 Arbeitstage (ohne Abzug landesspezifischer Feiertage)."
                    if is_de
                    else f"Only {wd} weekday(s) lie between notification ({notif_lbl}) and publication "
                    f"({pub_lbl}) for a modification (MODI); Art. 12(2) MiCAR requires at least 7 working "
                    "days (national public holidays not deducted)."
                )
            elif not is_modi and wd < 20:
                issues.append(
                    f"Zwischen Mitteilungsdatum ({notif_lbl}) und Veröffentlichungsdatum ({pub_lbl}) liegen "
                    f"nur {wd} Werktage; Art. 8 Abs. 5 MiCAR verlangt mindestens 20 Arbeitstage "
                    "(ohne Abzug landesspezifischer Feiertage)."
                    if is_de
                    else f"Only {wd} weekday(s) lie between notification ({notif_lbl}) and publication "
                    f"({pub_lbl}); Art. 8(5) MiCAR requires at least 20 working days (national public "
                    "holidays not deducted)."
                )
        elif regime is WhitepaperType.EMT and not is_modi and wd < 20:
            issues.append(
                f"Zwischen Mitteilungsdatum ({notif_lbl}) und Veröffentlichungsdatum ({pub_lbl}) liegen "
                f"nur {wd} Werktage; Art. 51 Abs. 11 MiCAR verlangt mindestens 20 Arbeitstage "
                "(ohne Abzug landesspezifischer Feiertage)."
                if is_de
                else f"Only {wd} weekday(s) lie between notification ({notif_lbl}) and publication "
                f"({pub_lbl}); Art. 51(11) MiCAR requires at least 20 working days (national public "
                "holidays not deducted)."
            )

    # 2. Publication vs starting date of public offer / admission to trading (Art. 9(1), 28, 51(13))
    if pub_date is not None and start_date is not None and not is_non_initial:
        comparable += 1
        if regime is WhitepaperType.OTHER and pub_date >= start_date:
            issues.append(
                f"Das Datum der Veröffentlichung ({pub_lbl}) muss gemäß Art. 9 Abs. 1 MiCAR vor dem Beginn "
                f"des öffentlichen Angebots oder der Zulassung zum Handel ({start_lbl}) liegen."
                if is_de
                else f"The publication date ({pub_lbl}) must precede the starting date of the offer to "
                f"the public or admission to trading ({start_lbl}) under Art. 9(1) MiCAR."
            )
        elif regime is WhitepaperType.EMT and pub_date >= start_date:
            issues.append(
                f"Das Datum der Veröffentlichung ({pub_lbl}) muss gemäß Art. 51 Abs. 13 MiCAR vor dem Beginn "
                f"des öffentlichen Angebots oder der Zulassung zum Handel ({start_lbl}) liegen."
                if is_de
                else f"The publication date ({pub_lbl}) must precede the starting date of the offer to "
                f"the public or admission to trading ({start_lbl}) under Art. 51(13) MiCAR."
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

    # 3. Registration dates <= notification date
    if notif_date is not None:
        for reg_field in _REGISTRATION_FIELDS[regime]:
            reg_date = _parse_iso(answers, reg_field, regime)
            if reg_date is None:
                continue
            comparable += 1
            if reg_date > notif_date:
                reg_lbl = _label(reg_field, regime, is_de)
                issues.append(
                    f"Das Registrierungsdatum in Feld {reg_lbl} liegt nach dem Datum der Mitteilung "
                    f"({notif_lbl})."
                    if is_de
                    else f"The registration date in field {reg_lbl} is later than the date of notification "
                    f"({notif_lbl})."
                )

    return issues, comparable


def _check_subscription_and_goals(
    answers: Mapping[str, str], regime: WhitepaperType, is_de: bool
) -> tuple[list[str], int]:
    issues: list[str] = []
    comparable = 0

    # 4. Subscription period start <= end & time-limited flag
    if regime in _SUBSCRIPTION_FIELDS:
        flag_f, start_f, end_f = _SUBSCRIPTION_FIELDS[regime]
        start_sub = _parse_iso(answers, start_f, regime)
        end_sub = _parse_iso(answers, end_f, regime)
        if start_sub is not None and end_sub is not None:
            comparable += 1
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
            start_na, end_na = is_not_applicable(start_clean), is_not_applicable(end_clean)
            flag_lbl = _label(flag_f, regime, is_de)
            if time_limited is False and (start_ans or end_ans):
                comparable += 1
                issues.append(
                    f"Feld {flag_lbl} gibt kein befristetes Angebot an (false), während die "
                    f"Zeichnungsfristfelder ({start_f}/{end_f}) Daten enthalten."
                    if is_de
                    else f"Field {flag_lbl} states the offer is not time-limited (false), while "
                    f"subscription period fields ({start_f}/{end_f}) contain dates."
                )
            elif time_limited is True and (start_na or end_na):
                comparable += 1
                issues.append(
                    f"Feld {flag_lbl} gibt ein befristetes Angebot an (true), während ein Datum der "
                    f"Zeichnungsfrist ({start_f}/{end_f}) als nicht anwendbar markiert ist."
                    if is_de
                    else f"Field {flag_lbl} states the offer is time-limited (true), while a subscription "
                    f"period field ({start_f}/{end_f}) is marked not applicable."
                )
            elif (time_limited is True and (start_ans or end_ans)) or (
                time_limited is False and (start_na or end_na)
            ):
                comparable += 1

    # 5. Fundraising / subscription goals min <= target <= max
    if regime in _GOAL_FIELDS:
        min_f, target_f, max_f = _GOAL_FIELDS[regime]
        min_val = _parse_amount(answers, min_f, regime)
        target_val = _parse_amount(answers, target_f, regime)
        max_val = _parse_amount(answers, max_f, regime)

        def _compatible(a: tuple[Decimal, str | None], b: tuple[Decimal, str | None]) -> bool:
            return not a[1] or not b[1] or a[1] == b[1]

        min_gt_target = False
        target_gt_max = False
        if min_val is not None and target_val is not None and _compatible(min_val, target_val):
            comparable += 1
            if min_val[0] > target_val[0]:
                min_gt_target = True
                issues.append(
                    f"Das Mindestziel ({_label(min_f, regime, is_de)}) übersteigt das Ziel der "
                    f"Mittelbeschaffung ({_label(target_f, regime, is_de)})."
                    if is_de
                    else f"The minimum subscription goal ({_label(min_f, regime, is_de)}) exceeds the "
                    f"target goal ({_label(target_f, regime, is_de)})."
                )
        if target_val is not None and max_val is not None and _compatible(target_val, max_val):
            comparable += 1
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
            and _compatible(min_val, max_val)
            and not (min_gt_target and target_gt_max)
        ):
            comparable += 1
            if min_val[0] > max_val[0]:
                issues.append(
                    f"Das Mindestziel ({_label(min_f, regime, is_de)}) übersteigt das Höchstziel "
                    f"({_label(max_f, regime, is_de)})."
                    if is_de
                    else f"The minimum subscription goal ({_label(min_f, regime, is_de)}) exceeds the "
                    f"maximum goal ({_label(max_f, regime, is_de)})."
                )

    return issues, comparable


def cross_field_issues(
    answers: Mapping[str, str], regime: WhitepaperType, is_de: bool
) -> tuple[str, tuple[str, ...]]:
    """Run all cross-field coherence and MiCAR timeline checks on a numbered-field draft."""
    issues: list[str] = []
    comparable = 0

    t_issues, t_comp = _check_timelines(answers, regime, is_de)
    issues.extend(t_issues)
    comparable += t_comp

    s_issues, s_comp = _check_subscription_and_goals(answers, regime, is_de)
    issues.extend(s_issues)
    comparable += s_comp

    # 6. Utility-token flag coherence (OTHER only; 05=false + D.6/G.6=true stays in ITS.PREDEFINED_TEXT)
    if regime is WhitepaperType.OTHER:
        f05 = (
            field_flag(UTILITY_FIELD, str(answers.get(UTILITY_FIELD, "")), regime)
            if UTILITY_FIELD in answers
            else None
        )
        fd6 = field_flag("D.6", str(answers.get("D.6", "")), regime) if "D.6" in answers else None
        fg6 = field_flag("G.6", str(answers.get("G.6", "")), regime) if "G.6" in answers else None
        if sum(v is not None for v in (f05, fd6, fg6)) >= 2:
            comparable += 1
            if fd6 is not None and fg6 is not None and fd6 != fg6:
                issues.append(
                    "Die Utility-Token-Einstufungen in D.6 und G.6 widersprechen einander."
                    if is_de
                    else "The utility-token classifications in D.6 and G.6 contradict each other."
                )
            if f05 is True and (fd6 is False or fg6 is False):
                false_fields = ", ".join(
                    num for num, val in (("D.6", fd6), ("G.6", fg6)) if val is False
                )
                issues.append(
                    f"Feld {UTILITY_FIELD} enthält den vorgegebenen Text für Utility-Token (true), "
                    f"während {false_fields} die Einstufung verneint (false)."
                    if is_de
                    else f"Field {UTILITY_FIELD} holds the utility-token statement (true), while "
                    f"{false_fields} is false."
                )

        # 7. B.1=false vs Part B fields B.2 / B.7
        b1 = field_flag("B.1", str(answers.get("B.1", "")), regime) if "B.1" in answers else None
        if b1 is not None:
            b2_ans = _clean_answer(answers, "B.2", regime)
            b7_ans = _clean_answer(answers, "B.7", regime)
            filled_part_b = [
                num
                for num, txt in (("B.2", b2_ans), ("B.7", b7_ans))
                if _is_answered(txt)
            ]
            if b1 is False:
                comparable += 1
                if filled_part_b:
                    listed = ", ".join(_label(num, regime, is_de) for num in filled_part_b)
                    issues.append(
                        f"Feld {_label('B.1', regime, is_de)} ist verneint (false), dennoch enthält Teil B "
                        f"Angaben in {listed}."
                        if is_de
                        else f"Field {_label('B.1', regime, is_de)} is false, yet Part B holds entries in "
                        f"{listed}."
                    )
            elif filled_part_b:
                comparable += 1

    # 8. Home vs Host Member States overlap
    home_f, host_f = _STATE_FIELDS[regime]
    home_clean = _clean_answer(answers, home_f, regime)
    host_clean = _clean_answer(answers, host_f, regime)
    if _is_answered(home_clean) and _is_answered(host_clean):
        if _ALL_STATES.match(host_clean):
            comparable += 1
        else:
            home_codes = _parse_state_codes(home_clean)
            host_codes = _parse_state_codes(host_clean)
            if home_codes and host_codes:
                comparable += 1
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

    # 9. Sustainability indicator S.2 LEI vs party LEIs (Art. 6(2) VO (EU) 2025/422)
    s2_leis = _valid_leis(answers, "S.2", regime)
    party_fields = _PARTY_LEI_FIELDS[regime]
    party_leis = {lei for pf in party_fields for lei in _valid_leis(answers, pf, regime)}
    if s2_leis and party_leis:
        comparable += 1
        if not (s2_leis & party_leis):
            party_list = ", ".join(party_fields)
            issues.append(
                f"Die in S.2 gemeldete LEI stimmt mit keiner der Partei-LEIs ({party_list}) überein "
                "(Art. 6 Abs. 2 VO (EU) 2025/422)."
                if is_de
                else f"The LEI in S.2 matches none of the party LEIs ({party_list}) "
                "(Art. 6(2) of Delegated Regulation (EU) 2025/422)."
            )

    if not comparable:
        msg = (
            "Keine vergleichbaren Feldpaare für frist- oder feldübergreifende Konsistenzprüfungen gefunden."
            if is_de
            else "No comparable field pairs were found for cross-field and statutory timeline checks."
        )
        return "missing", (msg,)
    return ("review" if issues else "pass"), tuple(issues)
