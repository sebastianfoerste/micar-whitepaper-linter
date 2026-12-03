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


def test_notification_to_publication_lead_times_and_submission_codes():
    # OTHER initial (NEWT): 19 weekdays -> flagged under Art. 8(5); 20 weekdays -> pass
    status, issues = cross_field_issues({"01": "2026-03-02", "F.5": "NEWT", "F.10": "2026-03-27"}, OTHER, False)
    assert status == "review" and "Art. 8(5)" in issues[0]
    status, issues = cross_field_issues({"01": "2026-03-02", "F.5": "NEWT", "F.10": "2026-03-30"}, OTHER, False)
    assert status == "pass" and issues == ()

    # OTHER MODI: 6 weekdays -> Art. 12(2) violation; 7 weekdays -> pass
    status, issues = cross_field_issues({"01": "2026-03-02", "F.5": "MODI", "F.10": "2026-03-10"}, OTHER, True)
    assert status == "review" and "Art. 12 Abs. 2" in issues[0]
    assert cross_field_issues({"01": "2026-03-02", "F.5": "MODI", "F.10": "2026-03-11"}, OTHER, True)[0] == "pass"

    # CORR / EROR skips lead time check
    for code in ("CORR", "EROR", "ERROR"):
        assert cross_field_issues({"01": "2026-03-10", "F.5": code, "F.10": "2026-03-02"}, OTHER, False)[0] == "missing"

    # EMT NEWT: 20 weekdays under Art. 51(11)
    status, issues = cross_field_issues({"I.01": "2026-03-02", "B.5": "NEWT", "B.9": "2026-03-16"}, EMT, False)
    assert status == "review" and "Art. 51(11)" in issues[0]
    assert cross_field_issues({"I.01": "2026-03-02", "B.5": "NEWT", "B.9": "2026-03-30"}, EMT, False)[0] == "pass"

    # ART publication earlier than notification -> review; same day -> pass
    status, issues = cross_field_issues({"I.01": "2026-03-10", "B.8": "NEWT", "B.12": "2026-03-02"}, ART, False)
    assert status == "review" and "earlier than" in issues[0]
    assert cross_field_issues({"I.01": "2026-03-10", "B.8": "NEWT", "B.12": "2026-03-10"}, ART, False)[0] == "pass"


def test_publication_vs_offer_start_dates():
    # OTHER Art. 9(1): pub >= start fails; pub < start passes
    status, issues = cross_field_issues(
        {"01": "2026-03-02", "F.5": "NEWT", "F.10": "2026-03-30", "F.9": "2026-03-30"}, OTHER, False
    )
    assert status == "review" and "Art. 9(1)" in issues[0]
    assert cross_field_issues(
        {"01": "2026-03-02", "F.5": "NEWT", "F.10": "2026-03-30", "F.9": "2026-03-31"}, OTHER, False
    )[0] == "pass"

    # EMT Art. 51(13): pub >= start fails
    status, issues = cross_field_issues(
        {"I.01": "2026-03-02", "B.5": "NEWT", "B.9": "2026-03-30", "B.8": "2026-03-30"}, EMT, True
    )
    assert status == "review" and "Art. 51 Abs. 13" in issues[0]

    # ART Art. 28: pub == start passes; pub > start fails
    assert cross_field_issues({"B.8": "NEWT", "B.12": "2026-04-01", "B.11": "2026-04-01"}, ART, False)[0] == "pass"
    status, issues = cross_field_issues({"B.8": "NEWT", "B.12": "2026-04-02", "B.11": "2026-04-01"}, ART, False)
    assert status == "review" and "Art. 28" in issues[0]

    # Skips MODI / CORR / EROR
    assert cross_field_issues({"B.5": "MODI", "B.9": "2026-04-02", "B.8": "2026-04-01"}, EMT, False)[0] == "missing"


def test_registration_date_and_subscription_window():
    status, issues = cross_field_issues({"01": "2026-03-02", "A.5": "2026-03-03", "B.6": "2020-01-01"}, OTHER, False)
    assert status == "review" and len(issues) == 1 and "A.5" in issues[0]

    status, issues = cross_field_issues({"E.20": "false", "E.21": "2026-05-01", "E.22": "2026-04-01"}, OTHER, False)
    assert status == "review" and len(issues) == 2

    status, issues = cross_field_issues({"C.15": "true", "C.16": "N/A", "C.17": "N/A"}, ART, True)
    assert status == "review" and "nicht anwendbar" in issues[0]

    assert cross_field_issues({"E.20": "true", "E.21": "2026-04-01", "E.22": "2026-05-01"}, OTHER, False)[0] == "pass"


def test_fundraising_goals_and_currency_conflict():
    status, issues = cross_field_issues({"E.4": "300 EUR", "E.3": "200 EUR", "E.5": "100 EUR"}, OTHER, False)
    assert status == "review" and len(issues) == 2

    status, issues = cross_field_issues({"C.3": "500 USD", "C.2": "200 EUR"}, ART, False)
    assert status == "missing" and issues != ()

    assert cross_field_issues({"E.4": "100 EUR", "E.3": "200 EUR", "E.5": "300 EUR"}, OTHER, True)[0] == "pass"


def test_utility_flags_b1_states_and_s2_lei():
    # 05=false + D.6=true stays in ITS.PREDEFINED_TEXT without duplication here.
    status, issues = cross_field_issues({"05": "false", "D.6": "true", "G.6": "true"}, OTHER, False)
    assert status == "pass" and issues == ()

    # D.6 != G.6 and 05=true while G.6=false are caught here.
    status, issues = cross_field_issues({"05": f"true {UTILITY_EN}", "D.6": "true", "G.6": "false"}, OTHER, False)
    assert status == "review" and len(issues) == 2

    # B.1=false with Part B entries fails; N/A in Part B passes.
    status, issues = cross_field_issues({"B.1": "false", "B.2": "Other Co.", "B.7": SYNTH_LEI}, OTHER, True)
    assert status == "review" and "B.2" in issues[0] and "B.7" in issues[0]
    assert cross_field_issues({"B.1": "false", "B.2": "N/A", "B.7": "N/A"}, OTHER, False)[0] == "pass"

    # Home vs Host Member States overlap; EL == GR normalized; All EU Member States skipped.
    status, issues = cross_field_issues({"F.18": "EL", "F.19": "Greece, France"}, OTHER, False)
    assert status == "review" and "GR" in issues[0]
    assert cross_field_issues({"F.18": "Germany", "F.19": "All EU Member States"}, OTHER, False)[0] == "pass"
    assert cross_field_issues({"B.16": "DE", "B.17": "FR, AT"}, EMT, True)[0] == "pass"

    # S.2 LEI vs party LEIs
    status, issues = cross_field_issues({"A.6": SYNTH_LEI, "S.2": OTHER_LEI}, OTHER, False)
    assert status == "review" and "Art. 6(2)" in issues[0]
    assert cross_field_issues({"A.7": SYNTH_LEI, "S.2": SYNTH_LEI}, ART, False)[0] == "pass"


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
        "assert len(r.findings) == 21 and len(r.not_run) == 71"
    )
    res = subprocess.run([sys.executable, "-c", code], check=False, capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
