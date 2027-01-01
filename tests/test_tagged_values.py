"""The format checks read the value a field's Inline XBRL facts report (owner decision of 2026-12-16).

ITS.FIELD_FORMATS, ITS.CODE_LISTS, ITS.NOTIFICATION_DATE_FORMAT and the indicator forms of
RTS.SUSTAINABILITY_INDICATORS judge the tagged value of a date, flag, code or number where the facts report
one (tag_text.tagged_values), and the answer a reader sees where they do not. ITS.TAG_TEXT_CONSISTENCY then
reports a hidden value that the answer does not show, and a shown number whose fact reports another value, so
a tagged value that passes a format check cannot differ unnoticed from the page. Synthetic drafts only.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_tag_text import AGREEING, AGREEING_HIDDEN, _load, _member, _nn

from micar_linter.linter import lint_whitepaper
from micar_linter.tag_text import BOOLEAN, DATE, ENUMERATION, NUMBER, TEXT, TaggedFact, tagged_values
from micar_linter.template_checks import (
    TAGGED_VALUE_NOTE,
    calendar_date_readings,
    field_type_issues,
    sustainability_issues,
)
from micar_linter.template_fields import FIELD_NAMES
from micar_linter.whitepaper import WhitepaperType

OTHER = WhitepaperType.OTHER
NOTE = TAGGED_VALUE_NOTE[0].strip()


def _findings(tmp_path: Path, rows: dict[str, str], hidden: str = AGREEING_HIDDEN) -> dict[str, object]:
    report = lint_whitepaper(_load(tmp_path, rows, hidden))
    return {finding.rule.rule_id: finding for finding in report.findings}


def _issues(finding) -> str:
    return " ".join(finding.issues)


def _hidden(concept: str, value: str, fact_id: str) -> str:
    return _nn(concept, value, f' id="{fact_id}"')


def _shown(fact_id: str, text: str) -> str:
    return f'<span style="-ix-hidden: {fact_id}">{text}</span>'


# --- Format checks read the tagged value --------------------------------------------------------------------------


def test_a_flag_shown_as_no_passes_on_its_tagged_value(tmp_path: Path):
    rows = {**AGREEING, "A.15": _shown("h2", "No")}
    hidden = AGREEING_HIDDEN + _hidden("NewlyEstablishedOfferorsIndicator", "false", "h2")
    found = _findings(tmp_path, rows, hidden)
    assert "A.15" not in _issues(found["ITS.FIELD_FORMATS"])
    assert found["ITS.TAG_TEXT_CONSISTENCY"].status == "pass", found["ITS.TAG_TEXT_CONSISTENCY"].issues
    # Without a fact the gloss "No" is read as false, as the form column writes it.
    untagged = _findings(tmp_path, {**AGREEING, "A.15": "No"})
    assert "A.15" not in _issues(untagged["ITS.FIELD_FORMATS"])


def test_a_date_written_out_passes_on_its_transformed_value(tmp_path: Path):
    shown = _nn("OfferorsRegistrationDate", "15 January 2020", ' format="ixt:date-day-monthname-year-en"')
    found = _findings(tmp_path, {**AGREEING, "A.5": shown})
    assert "A.5" not in _issues(found["ITS.FIELD_FORMATS"])
    assert found["ITS.TAG_TEXT_CONSISTENCY"].status == "pass", found["ITS.TAG_TEXT_CONSISTENCY"].issues
    untagged = _findings(tmp_path, {**AGREEING, "A.5": "15 January 2020"})
    assert "A.5" in _issues(untagged["ITS.FIELD_FORMATS"])


def test_the_date_of_notification_is_read_from_its_fact(tmp_path: Path):
    shown = _nn("DateOfNotificationForOtherTokenWhitePaper", "02.03.2026", ' format="ixt:date-day-month-year"')
    found = _findings(tmp_path, {**AGREEING, "01": shown})
    assert found["ITS.NOTIFICATION_DATE_FORMAT"].status == "pass"
    untagged = _findings(tmp_path, {**AGREEING, "01": "02.03.2026"})
    assert untagged["ITS.NOTIFICATION_DATE_FORMAT"].status == "review"
    assert NOTE not in _issues(untagged["ITS.NOTIFICATION_DATE_FORMAT"])
    hidden = _nn("DateOfNotificationForOtherTokenWhitePaper", "02.03.2026")
    found = _findings(tmp_path, {**AGREEING, "01": "02.03.2026"}, hidden)
    assert found["ITS.NOTIFICATION_DATE_FORMAT"].status == "pass"


def test_a_code_list_field_passes_on_its_member(tmp_path: Path):
    rows = {**AGREEING, "E.13": _shown("h6", "PROF")}
    hidden = AGREEING_HIDDEN + _hidden("TargetedHoldersForOtherToken", _member("ProfessionalInvestors"), "h6")
    found = _findings(tmp_path, rows, hidden)
    assert "E.13" not in _issues(found["ITS.CODE_LISTS"])
    assert "E.13" not in _issues(found["ITS.TAG_TEXT_CONSISTENCY"])


def test_a_tagged_value_that_breaks_the_type_is_reported_with_a_note(tmp_path: Path):
    fact = (
        '<ix:nonFraction name="mica:TotalNumberOfOfferedOrTradedOtherTokens" contextRef="c" decimals="1">'
        "1000.5</ix:nonFraction>"
    )
    found = _findings(tmp_path, {**AGREEING, "E.12": fact})
    text = _issues(found["ITS.FIELD_FORMATS"])
    assert "E.12" in text and "it has decimals" in text and NOTE in text


def test_the_note_is_german_in_a_german_draft():
    name = FIELD_NAMES[OTHER]["E.12"]
    issues, present = field_type_issues(
        {"E.12": "12"}, {"E.12": name}, OTHER, True, code_lists=False, tagged={"E.12": "12.5"}
    )
    assert present == 1
    assert issues and issues[0].endswith(TAGGED_VALUE_NOTE[1].strip())


# --- The tag check covers what the format checks no longer see ---------------------------------------------------


def test_a_hidden_code_the_answer_does_not_show_is_reported(tmp_path: Path):
    rows = {**AGREEING, "E.1": _shown("h1", "The token is to be listed on a trading venue.")}
    found = _findings(tmp_path, rows)
    assert "E.1" not in _issues(found["ITS.CODE_LISTS"])
    assert "E.1 (code)" in _issues(found["ITS.TAG_TEXT_CONSISTENCY"])


def test_a_hidden_flag_the_answer_does_not_show_is_reported(tmp_path: Path):
    rows = {**AGREEING, "A.15": _shown("h2", "The offeror was founded some years ago.")}
    hidden = AGREEING_HIDDEN + _hidden("NewlyEstablishedOfferorsIndicator", "false", "h2")
    found = _findings(tmp_path, rows, hidden)
    assert "A.15" not in _issues(found["ITS.FIELD_FORMATS"])
    assert "A.15 (true or false)" in _issues(found["ITS.TAG_TEXT_CONSISTENCY"])


@pytest.mark.parametrize(
    ("answer", "reported"),
    [
        ("15.01.2020", False),
        ("15 January 2020", False),
        ("15. Januar 2020", False),
        ("1 April 2020", True),
        ("The offeror was registered some years ago.", True),
    ],
)
def test_a_hidden_date_counts_as_shown_in_any_written_form(tmp_path: Path, answer: str, reported: bool):
    rows = {**AGREEING, "A.5": _shown("h7", answer)}
    hidden = AGREEING_HIDDEN + _hidden("OfferorsRegistrationDate", "2020-01-15", "h7")
    found = _findings(tmp_path, rows, hidden)
    assert "A.5" not in _issues(found["ITS.FIELD_FORMATS"])
    assert ("A.5 (date)" in _issues(found["ITS.TAG_TEXT_CONSISTENCY"])) is reported


@pytest.mark.parametrize(
    ("text", "fmt", "reported"),
    [
        ("0.05", "ixt:num-comma-decimal", True),
        ("0,05", "ixt:num-comma-decimal", False),
        ("1,000", "ixt:num-comma-decimal", False),
        ("12,500", "ixt:num-dot-decimal", False),
        ("12.5", "ixt:num-dot-decimal", False),
    ],
)
def test_a_shown_number_whose_fact_reports_another_value_is_reported(
    tmp_path: Path, text: str, fmt: str, reported: bool
):
    fact = (
        '<ix:nonFraction name="mica:FundraisingTargetExpressedInCurrency" contextRef="c" unitRef="u_eur" '
        f'decimals="2" format="{fmt}">{text}</ix:nonFraction>'
    )
    found = _findings(tmp_path, {**AGREEING, "E.3": f"EUR {fact}"})
    assert ("E.3 (number)" in _issues(found["ITS.TAG_TEXT_CONSISTENCY"])) is reported


# --- tagged_values on its own ------------------------------------------------------------------------------------


def _fact(field: str, kind: str, value: str | None, *, hidden: bool = True, nil: bool = False) -> TaggedFact:
    return TaggedFact("Concept", field, kind, value, "" if hidden else str(value), hidden, nil)


def test_tagged_values_reads_dates_flags_codes_and_numbers():
    facts = (
        _fact("01", DATE, "2026-03-02"),
        _fact("A.15", BOOLEAN, "false"),
        _fact("F.19", ENUMERATION, "DE"),
        _fact("F.19", ENUMERATION, "AT FR"),
        _fact("E.12", NUMBER, "1000"),
        _fact("S.8", NUMBER, "235.5"),
    )
    answers = {number: "an answer" for number in ("01", "A.15", "F.19", "E.12", "S.8")}
    assert tagged_values(facts, answers, OTHER) == {
        "01": "2026-03-02",
        "A.15": "false",
        "F.19": "AT, DE, FR",
        "E.12": "1000",
        "S.8": "235.5",
    }


@pytest.mark.parametrize(
    ("facts", "answer"),
    [
        ((_fact("E.12", NUMBER, "1000"), _fact("E.12", NUMBER, "2000")), "1000 or 2000"),
        ((_fact("E.12", NUMBER, None),), "1000"),
        ((_fact("E.12", NUMBER, None, nil=True),), "1000"),
        ((_fact("E.12", NUMBER, "1000"),), "N/A"),
        ((_fact("E.12", NUMBER, "1000"),), "Not applicable, as the supply is not fixed."),
        ((_fact("E.12", NUMBER, "1000"),), ""),
        ((_fact("F.13", TEXT, "S9NTH0DT1"),), "S9NTH0DT1"),
        ((_fact("A.15", NUMBER, "1"),), "true"),
    ],
)
def test_tagged_values_leaves_the_answer_to_be_read(facts: tuple[TaggedFact, ...], answer: str):
    """Facts that disagree, an unread or nil fact, an answer that is empty or not applicable, a text fact and
    a fact of a kind that does not fit the field leave the answer to the format checks."""
    field = facts[0].field
    assert tagged_values(facts, {field: answer}, OTHER) == {}


# --- The energy threshold reads both values ----------------------------------------------------------------------


def _indicators(energy: str) -> dict[str, str]:
    answers = {f"S.{number}": "Synthetic answer" for number in range(1, 10)}
    answers.update({"S.6": "2025-01-01", "S.7": "2025-12-31", "S.8": energy})
    return answers


@pytest.mark.parametrize(
    ("shown", "tagged", "which"),
    [
        ("400000 kWh", "600000", "The tagged value of field S.8 exceeds 500 000 kWh"),
        ("600000 kWh", "400000", "The amount the answer to field S.8 shows exceeds 500 000 kWh"),
    ],
)
def test_s10_to_s16_are_required_where_either_value_exceeds_the_threshold(shown: str, tagged: str, which: str):
    issues, answered = sustainability_issues(_indicators(shown), False, {"S.8": tagged})
    assert answered
    text = " ".join(issues)
    assert which in text and "ITS.TAG_TEXT_CONSISTENCY" in text
    assert "Field S.10 (Renewable energy consumption) is empty or not in the draft." in text


def test_a_comma_decimal_shown_with_its_tagged_value_passes_the_indicator_form():
    answers = {**_indicators("235,5 kWh"), "S.11": "0,00004"}
    issues, _ = sustainability_issues(answers, False, {"S.8": "235.5", "S.11": "0.00004"})
    assert not any("S.8" in issue or "S.11" in issue for issue in issues), issues
    untagged, _ = sustainability_issues(answers, False)
    assert any("S.11" in issue and "comma" in issue for issue in untagged)


def test_a_tagged_percentage_is_read_as_its_ratio():
    """A percentage tagged with @scale -2 reports the ratio, whose decimals count against {DECIMAL-11/10}."""
    answers = {**_indicators("235 kWh"), "S.10": "35.2505327512 %"}
    issues, _ = sustainability_issues(answers, False, {"S.10": "0.352505327512"})
    assert any("S.10" in issue and NOTE in issue for issue in issues)
    issues, _ = sustainability_issues(answers, False, {"S.10": "0.3525053275"})
    assert not any("S.10" in issue for issue in issues)


def test_calendar_date_readings_give_both_orders_of_a_numeric_date():
    readings = {day.isoformat() for day in calendar_date_readings("02.03.2026")}
    assert readings == {"2026-03-02", "2026-02-03"}
    assert {day.isoformat() for day in calendar_date_readings("2 March 2026")} == {"2026-03-02"}
    assert calendar_date_readings("March 2026") == set()
