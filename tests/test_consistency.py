"""Tests for ITS.CROSS_FIELD_CONSISTENCY (cross-field & MiCAR statutory timeline checks)."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

from micar_linter.ci_outputs import build_sarif, render_annotations, render_summary
from micar_linter.consistency import cross_field_issues, weekdays_between
from micar_linter.lei import check_digits_for
from micar_linter.linter import lint_whitepaper
from micar_linter.template_fields import FIELD_NAMES
from micar_linter.template_types import SUSTAINABILITY_FIELDS
from micar_linter.whitepaper import WhitepaperType, load_whitepaper

OTHER, ART, EMT = WhitepaperType.OTHER, WhitepaperType.ART, WhitepaperType.EMT
SYNTH_LEI = "9999SYNTH0000ZZQ01" + check_digits_for("9999SYNTH0000ZZQ01")
OTHER_LEI = "9999SYNTH0000ZZQ02" + check_digits_for("9999SYNTH0000ZZQ02")
UTILITY_EN = (
    "The utility token referred to in this white paper may not be exchangeable against the good or service "
    "promised in this white paper, especially in the case of a failure or discontinuation of the crypto-asset "
    "project."
)


def _label(number: str, regime: WhitepaperType, is_de: bool = False) -> str:
    if number in SUSTAINABILITY_FIELDS:
        return SUSTAINABILITY_FIELDS[number][1 if is_de else 0]
    return FIELD_NAMES[regime].get(number, number)


def _lint_numbered(
    tmp_path: Path, rows: dict[str, str], regime: WhitepaperType = OTHER, *, is_de: bool = False
):
    cells = "".join(
        f"<tr><td>{num}</td><td>{_label(num, regime, is_de)}</td><td>{ans}</td></tr>"
        for num, ans in rows.items()
    )
    path = tmp_path / "consistency.xhtml"
    path.write_text(f"<html><body><table>{cells}</table></body></html>", encoding="utf-8")
    wp = load_whitepaper(path, regime)
    report = lint_whitepaper(wp)
    finding = next(f for f in report.findings if f.rule.rule_id == "ITS.CROSS_FIELD_CONSISTENCY")
    return finding, report, path


def test_weekdays_between_exact_vs_calendar_loop():
    samples = [
        (date(2026, 3, 2), date(2026, 3, 2)),
        (date(2026, 3, 2), date(2026, 3, 3)),
        (date(2026, 3, 6), date(2026, 3, 9)),
        (date(2026, 3, 2), date(2026, 3, 30)),
        (date(2026, 3, 30), date(2026, 3, 2)),
        (date(2026, 1, 1), date(2026, 12, 31)),
    ]
    for start, end in samples:
        if end >= start:
            expected = sum(1 for d in range(1, (end - start).days + 1) if (start + timedelta(days=d)).weekday() < 5)
        else:
            expected = -sum(1 for d in range(1, (start - end).days + 1) if (end + timedelta(days=d)).weekday() < 5)
        assert weekdays_between(start, end) == expected


def test_missing_when_no_comparable_pair():
    status, issues = cross_field_issues({"A.1": "Synthetic Issuer AG"}, OTHER, False)
    assert status == "missing"
    assert len(issues) == 1
    status_de, issues_de = cross_field_issues({"A.1": "Synthetisch AG"}, OTHER, True)
    assert status_de == "missing"
    assert "Keine vergleichbaren" in issues_de[0]


def _issues_and_note(result: tuple[str, tuple[str, ...]]) -> tuple[str, tuple[str, ...], str]:
    """A finding's status, its issues and the closing note that names the compared field groups."""
    status, entries = result
    assert entries[-1].startswith(("Compared field groups: ", "Verglichene Feldgruppen: ")), entries
    return status, entries[:-1], entries[-1]


def test_notification_to_publication_lead_times_and_submission_codes():
    # OTHER initial (NEWT): 19 weekdays -> below Art. 8(5); 20 to 24 -> review margin; 25 -> pass
    status, issues, _ = _issues_and_note(
        cross_field_issues({"01": "2026-03-02", "F.5": "NEWT", "F.10": "2026-03-27"}, OTHER, False)
    )
    assert status == "review" and issues[0].startswith("Only 19 weekdays (Monday to Friday)")
    assert "Art. 8(5)" in issues[0]
    for pub, count in (("2026-03-30", 20), ("2026-04-03", 24)):
        status, issues, _ = _issues_and_note(
            cross_field_issues({"01": "2026-03-02", "F.5": "NEWT", "F.10": pub}, OTHER, False)
        )
        assert status == "review" and len(issues) == 1, issues
        assert issues[0].startswith(f"{count} weekdays (Monday to Friday) lie between")
        assert "20 to 24 weekdays to review as its own allowance for public holidays" in issues[0]
        assert "whether the publication day counts" in issues[0]
    status, issues, note = _issues_and_note(
        cross_field_issues({"01": "2026-03-02", "F.5": "NEWT", "F.10": "2026-04-06"}, OTHER, False)
    )
    assert status == "pass" and issues == ()
    assert note == "Compared field groups: notification and publication dates (01, F.10)."

    # OTHER MODI: 6 weekdays -> Art. 12(2) violation; 7 to 9 -> review margin; 10 -> pass
    status, issues, _ = _issues_and_note(
        cross_field_issues({"01": "2026-03-02", "F.5": "MODI", "F.10": "2026-03-10"}, OTHER, True)
    )
    assert status == "review" and "Art. 12 Abs. 2" in issues[0]
    assert "nur 6 Wochentage (Montag bis Freitag)" in issues[0] and "Werktag" not in issues[0]
    for pub in ("2026-03-11", "2026-03-13"):
        status, issues, _ = _issues_and_note(
            cross_field_issues({"01": "2026-03-02", "F.5": "MODI", "F.10": pub}, OTHER, False)
        )
        assert status == "review" and "7 to 9 weekdays to review" in issues[0], issues
    assert cross_field_issues({"01": "2026-03-02", "F.5": "MODI", "F.10": "2026-03-16"}, OTHER, True)[0] == "pass"

    # CORR / EROR skips lead time check
    for code in ("CORR", "EROR", "ERROR"):
        assert cross_field_issues({"01": "2026-03-10", "F.5": code, "F.10": "2026-03-02"}, OTHER, False)[0] == "missing"

    # EMT NEWT: 20 weekdays under Art. 51(11), with the same margin
    status, issues, _ = _issues_and_note(
        cross_field_issues({"I.01": "2026-03-02", "B.5": "NEWT", "B.9": "2026-03-16"}, EMT, False)
    )
    assert status == "review" and "Art. 51(11)" in issues[0]
    status, issues, _ = _issues_and_note(
        cross_field_issues({"I.01": "2026-03-02", "B.5": "NEWT", "B.9": "2026-03-30"}, EMT, True)
    )
    assert status == "review" and "20 bis 24 Wochentage legt der Linter zur Prüfung vor" in issues[0]
    assert "eigene Reserve für Feiertage" in issues[0] and "Werktag" not in issues[0]
    assert cross_field_issues({"I.01": "2026-03-02", "B.5": "NEWT", "B.9": "2026-04-06"}, EMT, False)[0] == "pass"

    # ART publication earlier than notification -> review; same day -> pass
    status, issues, _ = _issues_and_note(
        cross_field_issues({"I.01": "2026-03-10", "B.8": "NEWT", "B.12": "2026-03-02"}, ART, False)
    )
    assert status == "review" and "earlier than" in issues[0]
    assert cross_field_issues({"I.01": "2026-03-10", "B.8": "NEWT", "B.12": "2026-03-10"}, ART, False)[0] == "pass"


def test_a_publication_before_notification_across_a_weekend_goes_to_review():
    # No weekday lies between Saturday 2026-03-07 and Sunday 2026-03-08, or between Friday 2026-03-06 and
    # Saturday 2026-03-07, so the signed weekday count is 0. The dates themselves show the publication first:
    # ART and EMT MODI, which count no lead time, gave a pass, and Title II gave "Only 0 weekdays".
    assert weekdays_between(date(2026, 3, 8), date(2026, 3, 7)) == 0
    assert weekdays_between(date(2026, 3, 7), date(2026, 3, 6)) == 0
    cases = (
        (ART, {"I.01": "2026-03-08", "B.8": "NEWT", "B.12": "2026-03-07"}, "I.01", "B.12"),
        (EMT, {"I.01": "2026-03-08", "B.5": "MODI", "B.9": "2026-03-07"}, "I.01", "B.9"),
        (OTHER, {"01": "2026-03-08", "F.5": "NEWT", "F.10": "2026-03-07"}, "01", "F.10"),
        (OTHER, {"01": "2026-03-07", "F.5": "NEWT", "F.10": "2026-03-06"}, "01", "F.10"),
        (OTHER, {"01": "2026-03-08", "F.5": "MODI", "F.10": "2026-03-07"}, "01", "F.10"),
    )
    for regime, rows, notif, pub in cases:
        notif_name, pub_name = FIELD_NAMES[regime][notif], FIELD_NAMES[regime][pub]
        status, issues, note = _issues_and_note(cross_field_issues(rows, regime, False))
        assert status == "review", (regime, rows)
        assert issues == (
            f"The publication date ({pub} ({pub_name})) is earlier than the date of notification "
            f"({notif} ({notif_name})).",
        ), (regime, rows)
        assert note == f"Compared field groups: notification and publication dates ({notif}, {pub})."
        status_de, issues_de, _ = _issues_and_note(cross_field_issues(rows, regime, True))
        assert status_de == "review"
        assert issues_de == (f"Das Datum der Veröffentlichung ({pub}) liegt vor dem Datum der Mitteilung ({notif}).",)
    # CORR and EROR still skip the order check, as they skip the lead time.
    for code in ("CORR", "EROR"):
        assert cross_field_issues({"01": "2026-03-08", "F.5": code, "F.10": "2026-03-07"}, OTHER, False)[0] == "missing"


def test_lead_time_across_public_holidays_goes_to_review():
    # 2026-03-16 to 2026-04-13 counts 20 weekdays across Good Friday and Easter Monday 2026; holidays are not
    # deducted, so the count stays within the review margin and never passes.
    assert weekdays_between(date(2026, 3, 16), date(2026, 4, 13)) == 20
    status, issues, _ = _issues_and_note(
        cross_field_issues({"01": "2026-03-16", "F.5": "NEWT", "F.10": "2026-04-13"}, OTHER, False)
    )
    assert status == "review" and "allowance for public holidays" in issues[0]


def test_dates_in_another_form_are_skipped():
    # The template asks for YYYY-MM-DD; ITS.NOTIFICATION_DATE_FORMAT and ITS.FIELD_FORMATS report another form.
    assert cross_field_issues({"01": "2 March 2026", "F.5": "NEWT", "F.10": "2026-03-03"}, OTHER, False)[0] == "missing"


def test_publication_vs_offer_start_dates():
    # OTHER Art. 9(1): pub >= start fails; pub < start passes (lead time above the margin)
    status, issues, _ = _issues_and_note(
        cross_field_issues({"01": "2026-03-02", "F.5": "NEWT", "F.10": "2026-04-15", "F.9": "2026-04-15"}, OTHER, False)
    )
    assert status == "review" and len(issues) == 1 and "Art. 9(1)" in issues[0]
    # The English message says which language version the requirement and the check follow, as the German
    # message does.
    assert issues[0].endswith(
        "The English text of Art. 9(1) MiCAR requires publication before that starting date. The check follows "
        "the English text; the German text reads differently for admission to trading (see the rule page)."
    )
    assert cross_field_issues(
        {"01": "2026-03-02", "F.5": "NEWT", "F.10": "2026-04-15", "F.9": "2026-04-16"}, OTHER, False
    )[0] == "pass"

    # The German message quotes the German wording of Art. 9(1) and says the check follows the English text.
    status, issues, _ = _issues_and_note(
        cross_field_issues({"F.5": "NEWT", "F.10": "2026-04-15", "F.9": "2026-04-15"}, OTHER, True)
    )
    assert status == "review"
    assert (
        "„in jedem Fall vor dem Startdatum des öffentlichen Angebots dieser Kryptowerte bzw. zum Startdatum der "
        "Zulassung“" in issues[0]
    )
    assert "Die Prüfung folgt der englischen Fassung" in issues[0]

    # EMT Art. 51(13) asks for publication before offering the token, which one day can hold: a publication on
    # the starting date passes, a later one goes to review.
    assert cross_field_issues(
        {"I.01": "2026-03-02", "B.5": "NEWT", "B.9": "2026-04-15", "B.8": "2026-04-15"}, EMT, True
    )[0] == "pass"
    status, issues, _ = _issues_and_note(
        cross_field_issues({"I.01": "2026-03-02", "B.5": "NEWT", "B.9": "2026-04-16", "B.8": "2026-04-15"}, EMT, True)
    )
    assert status == "review" and len(issues) == 1 and "Art. 51 Abs. 13" in issues[0]
    assert "bevor der E-Geld-Token öffentlich angeboten" in issues[0]
    status, issues, _ = _issues_and_note(
        cross_field_issues({"I.01": "2026-03-02", "B.5": "NEWT", "B.9": "2026-04-16", "B.8": "2026-04-15"}, EMT, False)
    )
    assert "is later than the starting date" in issues[0] and "Art. 51(13) MiCAR" in issues[0]
    # A modification written as the template's name of its code ("Modify") skips the comparison like MODI.
    assert cross_field_issues(
        {"I.01": "2026-03-02", "B.5": "Modify", "B.9": "2026-04-16", "B.8": "2025-04-15"}, EMT, False
    )[0] == "pass"

    # ART Art. 28: pub == start passes; pub > start fails
    assert cross_field_issues({"B.8": "NEWT", "B.12": "2026-04-01", "B.11": "2026-04-01"}, ART, False)[0] == "pass"
    status, issues, _ = _issues_and_note(
        cross_field_issues({"B.8": "NEWT", "B.12": "2026-04-02", "B.11": "2026-04-01"}, ART, False)
    )
    assert status == "review" and "Art. 28" in issues[0]

    # Skips MODI / CORR / EROR
    assert cross_field_issues({"B.5": "MODI", "B.9": "2026-04-02", "B.8": "2026-04-01"}, EMT, False)[0] == "missing"


def test_registration_date_and_subscription_window():
    status, issues, _ = _issues_and_note(
        cross_field_issues({"01": "2026-03-02", "A.5": "2026-03-03", "B.6": "2020-01-01"}, OTHER, False)
    )
    assert status == "review" and len(issues) == 1 and "A.5" in issues[0]

    status, issues, _ = _issues_and_note(
        cross_field_issues({"E.20": "false", "E.21": "2026-05-01", "E.22": "2026-04-01"}, OTHER, False)
    )
    assert status == "review" and len(issues) == 2

    assert cross_field_issues({"E.20": "true", "E.21": "2026-04-01", "E.22": "2026-05-01"}, OTHER, False)[0] == "pass"


def test_true_time_limited_flag_without_dates_is_left_to_the_point_rules():
    # ANNEX_I.E.P9 and ANNEX_II.C.P7 report an empty or N/A subscription date under a true flag; this rule
    # compares the group without a second issue and names only the date fields that hold an answer.
    for answers, regime, fields in (
        ({"C.15": "true", "C.16": "N/A", "C.17": "N/A"}, ART, "C.15, C.16, C.17"),
        ({"E.20": "true", "E.21": "N/A", "E.22": "N/A"}, OTHER, "E.20, E.21, E.22"),
        ({"E.20": "true", "E.21": "N/A, open", "E.22": "Not applicable, open"}, OTHER, "E.20, E.21, E.22"),
        ({"E.20": "true", "E.21": "2026-05-01", "E.22": "N/A"}, OTHER, "E.20, E.21, E.22"),
        ({"E.20": "true", "E.21": "2026-05-01"}, OTHER, "E.20, E.21"),
        ({"E.20": "true", "E.21": "TBD", "E.22": "N/A"}, OTHER, "E.20, E.22"),
    ):
        status, issues, note = _issues_and_note(cross_field_issues(answers, regime, False))
        assert status == "pass" and issues == (), answers
        assert note == f"Compared field groups: time-limited offer and subscription period ({fields}).", answers

    # A flag whose date fields are absent, empty or hold a placeholder compares nothing, so no pass rests on it.
    for answers in ({"E.20": "true"}, {"E.20": "true", "E.21": "TBD"}, {"E.20": "false", "E.21": "", "E.22": ""}):
        assert cross_field_issues(answers, OTHER, False)[0] == "missing", answers
    status, issues, note = _issues_and_note(
        cross_field_issues({"E.20": "true", "F.18": "DE", "F.19": "FR"}, OTHER, False)
    )
    assert status == "pass" and note == "Compared field groups: home and host Member States (F.18, F.19)."


def test_true_time_limited_flag_with_na_date_is_reported_once(tmp_path: Path):
    finding, report, _ = _lint_numbered(
        tmp_path,
        {"A.1": "Acme", "C.1": "Operator", "D.1": "Project", "E.20": "true", "E.21": "N/A", "E.22": "N/A"},
        OTHER,
    )
    assert finding.status == "pass"
    point = next(f for f in report.findings if f.rule.rule_id == "ANNEX_I.E.P9")
    assert point.status == "review" and any("E.21" in issue for issue in point.issues)


def test_fundraising_goals_and_currency_conflict():
    status, issues, _ = _issues_and_note(
        cross_field_issues({"E.4": "300 EUR", "E.3": "200 EUR", "E.5": "100 EUR"}, OTHER, False)
    )
    assert status == "review" and len(issues) == 2

    status, issues = cross_field_issues({"C.3": "500 USD", "C.2": "200 EUR"}, ART, False)
    assert status == "missing" and issues != ()

    assert cross_field_issues({"E.4": "100 EUR", "E.3": "200 EUR", "E.5": "300 EUR"}, OTHER, True)[0] == "pass"


def test_subscription_goals_in_crypto_assets_are_their_own_unit():
    # Table 2 E.3 to E.5 and Table 3 C.2 to C.4 take amounts "in an official currency or any other
    # crypto-assets" (Implementing Regulation (EU) 2024/2984). A ticker is a unit of its own.
    for answers, regime in (
        ({"E.4": "1000 ETH", "E.3": "500 EUR"}, OTHER),
        ({"E.4": "2000000 USDC", "E.3": "1500000 EUR"}, OTHER),
        ({"E.5": "50 BTC", "E.3": "1000000 EUR"}, OTHER),
        ({"C.3": "1000 ETH", "C.2": "500 EUR"}, ART),
        ({"C.2": "1000000 EUR", "C.4": "40 BTC"}, ART),
        ({"E.4": "1000", "E.3": "500 EUR"}, OTHER),
    ):
        assert cross_field_issues(answers, regime, False)[0] == "missing", answers

    # Goals in the same crypto-asset are compared.
    status, issues, note = _issues_and_note(cross_field_issues({"E.4": "1000 ETH", "E.3": "500 ETH"}, OTHER, False))
    assert status == "review" and "exceeds the target goal" in issues[0]
    assert note == "Compared field groups: subscription goals (E.4, E.3)."
    status, issues, _ = _issues_and_note(
        cross_field_issues({"C.3": "10 BTC", "C.2": "5 BTC", "C.4": "20 BTC"}, ART, False)
    )
    assert status == "review" and len(issues) == 1 and "C.3" in issues[0]
    assert cross_field_issues({"C.3": "5 BTC", "C.2": "10 BTC", "C.4": "20 BTC"}, ART, False)[0] == "pass"

    # Only the pair in one unit is compared: E.4 against E.5 in ETH, E.3 in EUR is left out.
    status, issues, note = _issues_and_note(
        cross_field_issues({"E.4": "100 ETH", "E.3": "50 EUR", "E.5": "300 ETH"}, OTHER, False)
    )
    assert status == "pass" and issues == ()
    assert note == "Compared field groups: subscription goals (E.4, E.5)."


def test_subscription_goals_with_qualifiers_are_compared():
    # The unit is read only next to the number, so a qualifier ("up to", "at least", "approximately", "bis zu",
    # "mindestens", "ca.") or a parenthetical in words does not stop the comparison, as it did when every word
    # of the answer counted as a unit.
    for answers, regime, is_de, expected in (
        ({"E.4": "10,000,000 EUR", "E.5": "up to 5,000,000 EUR"}, OTHER, False, "exceeds the maximum goal"),
        ({"E.4": "at least 10,000,000 EUR", "E.3": "8,000,000 EUR"}, OTHER, False, "exceeds the target goal"),
        ({"E.4": "1,000,000 EUR", "E.3": "approximately 500,000 EUR"}, OTHER, False, "exceeds the target goal"),
        ({"E.4": "Minimum: 1,000,000 EUR", "E.3": "Target: 500,000 EUR"}, OTHER, False, "exceeds the target"),
        ({"E.4": "1,000,000 EUR", "E.3": "500,000 EUR (five hundred thousand)"}, OTHER, False, "exceeds the"),
        ({"E.4": "A minimum of 2,000,000 EUR", "E.3": "EUR 1,500,000"}, OTHER, False, "exceeds the target"),
        ({"C.3": "at least 1000 ETH", "C.2": "up to 500 ETH"}, ART, False, "exceeds the target goal"),
        ({"E.4": "mindestens 10.000.000 EUR", "E.5": "bis zu 5.000.000 EUR"}, OTHER, True, "übersteigt das Höchstziel"),
        ({"E.4": "1.000.000 EUR", "E.3": "ca. 500.000 EUR"}, OTHER, True, "übersteigt das Ziel"),
        ({"C.3": "mindestens 1000 ETH", "C.2": "etwa 500 ETH"}, ART, True, "übersteigt das Ziel"),
    ):
        status, issues, _ = _issues_and_note(cross_field_issues(answers, regime, is_de))
        assert status == "review" and len(issues) == 1 and expected in issues[0], answers

    # Qualifiers do not make different units comparable; a ticker before the number is a unit; a scaling word
    # makes the goal unreadable.
    for answers in (
        {"E.4": "up to 1000 ETH", "E.3": "approximately 500 EUR"},
        {"E.4": "mindestens 1000 ETH", "E.3": "bis zu 500 EUR"},
        {"E.4": "USDC 2,000,000", "E.3": "1,500,000 EUR"},
        {"E.4": "10 million EUR", "E.3": "500 million USDC"},
    ):
        assert cross_field_issues(answers, OTHER, False)[0] == "missing", answers


def test_qualified_goals_report_through_the_linter(tmp_path: Path):
    # A qualified goal above the maximum gets a review although another group is compared too.
    finding, report, _ = _lint_numbered(
        tmp_path,
        {
            "A.1": "Acme",
            "C.1": "Operator",
            "D.1": "Project",
            "E.4": "10,000,000 EUR",
            "E.5": "up to 5,000,000 EUR",
            "F.18": "DE",
            "F.19": "FR",
        },
        OTHER,
    )
    assert finding.status == "review"
    assert any("exceeds the maximum goal" in issue for issue in finding.issues)
    formats = next(f for f in report.findings if f.rule.rule_id == "ITS.FIELD_FORMATS")
    assert formats.status == "pass"


def test_utility_flags_b1_and_states():
    # 05=false + D.6=true stays in ITS.PREDEFINED_TEXT without duplication here.
    status, issues, _ = _issues_and_note(
        cross_field_issues({"05": "false", "D.6": "true", "G.6": "true"}, OTHER, False)
    )
    assert status == "pass" and issues == ()

    # D.6 != G.6 and 05=true while G.6=false are caught here.
    status, issues, _ = _issues_and_note(
        cross_field_issues({"05": f"true {UTILITY_EN}", "D.6": "true", "G.6": "false"}, OTHER, False)
    )
    assert status == "review" and len(issues) == 2
    assert issues[1] == "Field 05 is true (utility token), while G.6 is false."
    status, issues, _ = _issues_and_note(
        cross_field_issues({"05": f"true {UTILITY_EN}", "D.6": "false", "G.6": "false"}, OTHER, True)
    )
    assert issues == ("Feld 05 ist true (Utility-Token), während D.6 und G.6 false sind.",)

    # B.1=false with Part B entries is named as an incoherence for the reviewer; N/A in Part B passes.
    status, issues, _ = _issues_and_note(
        cross_field_issues({"B.1": "false", "B.2": "Other Co.", "B.7": SYNTH_LEI}, OTHER, True)
    )
    assert status == "review" and "B.2" in issues[0] and "B.7" in issues[0]
    assert "widersprüchlich" in issues[0] and "von Hand zu prüfen" in issues[0]
    status, issues, _ = _issues_and_note(cross_field_issues({"B.1": "false", "B.2": "Other Co."}, OTHER, False))
    assert "read as incoherent" in issues[0] and "needs checking by hand" in issues[0]
    assert cross_field_issues({"B.1": "false", "B.2": "N/A", "B.7": "N/A"}, OTHER, False)[0] == "pass"
    # Field 05 marked not applicable reads false, with or without a reason, so D.6 true contradicts nothing
    # that was compared before but is compared now.
    for mark in ("N/A", "N/A, as the synthetic token is no utility token"):
        _, _, note = _issues_and_note(cross_field_issues({"05": mark, "D.6": "true"}, OTHER, False))
        assert "(05, D.6)" in note
    # A reason after the mark names no issuer either.
    reasoned = {"B.1": "false", "B.2": "Not applicable, see Part A", "B.7": "N/A as the LEI is in A.6"}
    assert cross_field_issues(reasoned, OTHER, False)[0] == "pass"

    # "Unknown" is no entry of Part B, and no date or state that could contradict another field.
    unknown = {"B.1": "false", "B.2": "Unknown", "B.7": "No information available", "F.18": "DE", "F.19": "Unknown"}
    assert cross_field_issues(unknown, OTHER, False)[0] == "pass"

    # Home vs Host Member States overlap; EL == GR normalized; All EU Member States skipped.
    status, issues, _ = _issues_and_note(cross_field_issues({"F.18": "EL", "F.19": "Greece, France"}, OTHER, False))
    assert status == "review" and "GR" in issues[0]
    assert cross_field_issues({"F.18": "Germany", "F.19": "All EU Member States"}, OTHER, False)[0] == "pass"
    assert cross_field_issues({"B.16": "DE", "B.17": "FR, AT"}, EMT, True)[0] == "pass"


def test_a_pass_names_the_compared_field_groups():
    # A single comparable group can give a pass; the note says which group the pass rests on.
    status, issues, note = _issues_and_note(cross_field_issues({"B.1": "false"}, OTHER, False))
    assert status == "pass" and issues == ()
    assert note == "Compared field groups: issuer flag and Part B (B.1, B.2, B.7)."
    status, issues, note = _issues_and_note(
        cross_field_issues(
            {"01": "2026-03-02", "F.5": "NEWT", "F.10": "2026-04-15", "F.9": "2026-04-20", "A.5": "2021-04-01",
             "F.18": "DE", "F.19": "FR"},
            OTHER,
            True,
        )
    )
    assert status == "pass"
    assert note == (
        "Verglichene Feldgruppen: Datum der Mitteilung und Datum der Veröffentlichung (01, F.10); Datum der "
        "Veröffentlichung und Beginn des Angebots oder der Zulassung (F.10, F.9); Registrierungsdatum und Datum "
        "der Mitteilung (A.5, 01); Herkunftsmitgliedstaat und Aufnahmemitgliedstaaten (F.18, F.19)."
    )


def test_s2_lei_is_left_to_lei_consistency(tmp_path: Path):
    # ITS.CROSS_FIELD_CONSISTENCY no longer reads S.2: COMMON.LEI_CONSISTENCY reports an LEI in S.2 that no party
    # section gives, so the defect is reported once.
    assert cross_field_issues({"A.6": SYNTH_LEI, "S.2": OTHER_LEI}, OTHER, False)[0] == "missing"
    finding, report, _ = _lint_numbered(
        tmp_path,
        {"A.1": "Acme", "A.6": SYNTH_LEI, "B.1": "false", "F.18": "DE", "F.19": "FR", "S.2": OTHER_LEI},
        OTHER,
    )
    assert finding.status == "pass"
    assert not any("S.2" in issue or "2025/422" in issue for issue in finding.issues)
    lei = next(f for f in report.findings if f.rule.rule_id == "COMMON.LEI_CONSISTENCY")
    assert lei.status == "review" and any(OTHER_LEI in issue for issue in lei.issues)


def test_ci_outputs_never_echo_draft_text_for_consistency(tmp_path: Path):
    secret = "SECRET_SYNTHETIC_DRAFT_MARKER"
    finding, report, path = _lint_numbered(
        tmp_path,
        {"A.1": "Acme", "B.1": "false", "B.2": secret, "F.18": "DE", "F.19": "DE"},
        OTHER,
    )
    assert finding.status == "review"
    sarif = json.dumps(build_sarif(report, path))
    summary = render_summary(report, path)
    ann = render_annotations(report, path)
    assert secret not in sarif
    assert secret not in summary
    assert secret not in ann


def test_json_path_imports_no_lxml():
    code = (
        "import sys; sys.modules['lxml'] = None; "
        "from pathlib import Path; "
        "from micar_linter.whitepaper import load_whitepaper; "
        "from micar_linter.linter import lint_whitepaper; "
        "r = lint_whitepaper(load_whitepaper(Path('examples/incomplete.json'))); "
        "assert len(r.findings) == 22 and len(r.not_run) == 72"
    )
    res = subprocess.run([sys.executable, "-c", code], check=False, capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
