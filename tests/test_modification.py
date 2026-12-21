"""Modified white paper comparison (modification.py): changed fields and the form checks of Art. 12 MiCAR."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from micar_linter import consistency
from micar_linter.cli import main
from micar_linter.modification import (
    MODIFICATION_SCHEMA,
    PUBLICATION_FIELDS,
    SUBMISSION_FIELDS,
    build_modification_report,
)
from micar_linter.predefined_texts import PREDEFINED_TEXTS
from micar_linter.whitepaper import WhitepaperType

OTHER = WhitepaperType.OTHER
NOT_APPROVED = PREDEFINED_TEXTS[OTHER]["02"][0][0]

PREVIOUS = [
    ("01", "Date of notification", "2026-03-02"),
    ("02", "Statement in accordance with Article 6(3) of Regulation (EU) 2023/1114", NOT_APPROVED),
    ("A.1", "Name", "Synthetic Labs GmbH (fictional)"),
    ("A.5", "Registration date", "2020-01-15"),
    ("B.1", "Issuer different from offeror or person seeking admission to trading", "false"),
    ("D.1", "Crypto-asset project name", "Meadow"),
    ("E.3", "Fundraising target", "EUR 1,000,000"),
    ("F.5", "The type of submission", "NEWT"),
    ("F.10", "Publication date", "2026-04-01"),
]
REASON = (
    "This modified crypto-asset white paper describes a significant new factor: the fictional project moved "
    "its ledger to another network."
)


def _rows(rows, **answers):
    changed = {number.replace("_", "."): answer for number, answer in answers.items()}
    return [(n, label, changed.get(n, answer)) for n, label, answer in rows]


def _current(**answers):
    base = {"F_5": "MODI", "_01": "2026-08-03", "F_10": "2026-08-14", "D_1": f"Meadow. {REASON}"}
    base.update(answers)
    return _rows(PREVIOUS, **{key.lstrip("_"): value for key, value in base.items()})


def _xhtml(rows) -> str:
    cells = "".join(f"<tr><td>{n}</td><td>{label}</td><td>{answer}</td></tr>" for n, label, answer in rows)
    return (
        '<?xml version="1.0" encoding="UTF-8"?><html xmlns="http://www.w3.org/1999/xhtml" xml:lang="en">'
        f"<head><title>Synthetic</title></head><body><table>{cells}</table></body></html>"
    )


def _files(tmp_path: Path, current_rows, previous_rows=PREVIOUS) -> tuple[Path, Path]:
    current, previous = tmp_path / "current.xhtml", tmp_path / "previous.xhtml"
    current.write_text(_xhtml(current_rows), encoding="utf-8")
    previous.write_text(_xhtml(previous_rows), encoding="utf-8")
    return current, previous


def _report(tmp_path, current_rows, previous_rows=PREVIOUS, regime=OTHER):
    current, previous = _files(tmp_path, current_rows, previous_rows)
    return build_modification_report(current, previous, whitepaper_type=regime)


def _status(report) -> dict[str, str]:
    return {check["check"]: check["status"] for check in report["checks"]}


def test_the_field_maps_agree_with_the_cross_field_checks():
    assert SUBMISSION_FIELDS == consistency._SUBMISSION_FIELDS
    assert PUBLICATION_FIELDS == consistency._PUBLICATION_FIELDS


def test_a_well_formed_modification_passes_every_check(tmp_path):
    report = _report(tmp_path, _current(E_3="EUR 2,000,000"))
    assert report["schema"] == MODIFICATION_SCHEMA
    assert _status(report) == {
        "regime": "pass",
        "submission_type": "pass",
        "notification_date_later": "pass",
        "publication_date_later": "pass",
        "order_of_information": "pass",
        "predefined_texts_unchanged": "pass",
        "reasons_stated": "pass",
        "machine_readable_format": "pass",
    }
    assert report["changes"]["changed"] == ["01", "D.1", "E.3", "F.5", "F.10"]
    assert report["changes"]["answered_now"] == report["changes"]["no_longer_answered"] == []
    assert report["summary"]["checks_review"] == 0


@pytest.mark.parametrize(("code", "codes"), [("NEWT", ["NEWT"]), ("CORR", ["CORR"]), ("ERROR", ["EROR"])])
def test_a_submission_type_other_than_modi_goes_to_review(tmp_path, code, codes):
    check = next(c for c in _report(tmp_path, _current(F_5=code))["checks"] if c["check"] == "submission_type")
    assert check["status"] == "review" and check["codes"] == codes


def test_dates_that_are_not_later_go_to_review(tmp_path):
    report = _report(tmp_path, _current(_01="2026-03-02", F_10="2026-03-30"))
    assert _status(report)["notification_date_later"] == "review"
    assert _status(report)["publication_date_later"] == "review"


def test_a_date_that_cannot_be_read_is_not_checked(tmp_path):
    report = _report(tmp_path, _current(F_10="3 August 2026"))
    assert _status(report)["publication_date_later"] == "not_checked"


def test_a_changed_order_of_information_goes_to_review(tmp_path):
    rows = _current()
    rows[3], rows[4] = rows[4], rows[3]  # B.1 before A.5
    check = next(c for c in _report(tmp_path, rows)["checks"] if c["check"] == "order_of_information")
    assert check["status"] == "review"
    assert check["basis"] == "Art. 12(4) MiCAR"
    assert check["keys"][0] == "B.1"


def test_the_order_is_not_checked_for_an_e_money_token(tmp_path):
    report = _report(tmp_path, _current(), regime=WhitepaperType.EMT)
    assert _status(report)["order_of_information"] == "not_checked"
    assert report["legal_context"] == "Art. 51(12) MiCAR"


def test_a_changed_predefined_text_goes_to_review(tmp_path):
    check = next(
        c for c in _report(tmp_path, _current(_02="Approved by BaFin."))["checks"]
        if c["check"] == "predefined_texts_unchanged"
    )
    assert check["status"] == "review" and check["fields"] == ["02"]


def test_no_wording_on_the_reasons_goes_to_review(tmp_path):
    assert _status(_report(tmp_path, _current(D_1="Meadow")))["reasons_stated"] == "review"


@pytest.mark.parametrize(
    "wording",
    [
        "Reasons for the modification: the token moved network.",
        "Gründe für diese Änderung: Der Token wechselt das Netzwerk.",
        "Ein wesentlicher neuer Faktor ist eingetreten.",
        "A material inaccuracy in Part E is corrected.",
    ],
)
def test_listed_wording_on_the_reasons_is_found(tmp_path, wording):
    assert _status(_report(tmp_path, _current(D_1=wording)))["reasons_stated"] == "pass"


def test_added_and_removed_answers_are_listed(tmp_path):
    previous = [*PREVIOUS, ("G.1", "Purchaser rights and obligations", "N/A")]
    current = [*_current(A_5="TBD"), ("G.1", "Purchaser rights and obligations", "Holders may redeem.")]
    changes = _report(tmp_path, current, previous)["changes"]
    assert changes["answered_now"] == ["G.1"]
    assert changes["no_longer_answered"] == ["A.5"]


def test_the_report_holds_no_draft_text(tmp_path):
    text = json.dumps(_report(tmp_path, _current(E_3="EUR 2,000,000", A_1="Renamed Synthetic AG")))
    for value in ("Synthetic", "Meadow", "1,000,000", "2,000,000", "significant new factor:", "2026-08-03"):
        assert value not in text


# --- Drafts without field numbers --------------------------------------------------------------------------


def _json(tmp_path: Path, name: str, sections: dict[str, str], kind: str = "other") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps({"title": "Synthetic", "type": kind, "sections": sections}), encoding="utf-8")
    return path


def test_json_drafts_are_compared_by_known_section(tmp_path):
    previous = _json(tmp_path, "previous.json", {"summary": "A summary.", "risks": "Risks.", "secret key": "x"})
    current = _json(
        tmp_path,
        "current.json",
        {"summary": "A new summary. Reasons for the modification: none.", "risks": "Risks.", "secret key": "y"},
    )
    report = build_modification_report(current, previous)
    assert report["changes"]["changed"] == ["summary"]
    assert report["changes"]["unrecognised_sections"] == {"previous": 1, "current": 1}
    assert "secret key" not in json.dumps(report)
    status = _status(report)
    assert status["submission_type"] == status["predefined_texts_unchanged"] == "not_checked"
    assert status["machine_readable_format"] == "review"
    assert status["reasons_stated"] == "pass"


def test_a_notification_before_the_templates_applied_leaves_the_format_unchecked(tmp_path):
    previous = _json(tmp_path, "previous.json", {"notification_date": "2025-06-02"})
    current = _json(tmp_path, "current.json", {"notification_date": "2025-11-03"})
    assert _status(build_modification_report(current, previous))["machine_readable_format"] == "not_checked"


def test_versions_under_different_regimes_go_to_review(tmp_path):
    previous = _json(tmp_path, "previous.json", {"summary": "A summary."}, kind="art")
    current = _json(tmp_path, "current.json", {"summary": "A summary."})
    assert _status(build_modification_report(current, previous))["regime"] == "review"


# --- Command line ------------------------------------------------------------------------------------------


def test_cli_writes_the_report_and_exits_by_strict(tmp_path, capsys):
    current, previous = _files(tmp_path, _current(F_5="NEWT"))
    out = tmp_path / "modification.json"
    args = [str(current), "--previous", str(previous), "--type", "other", "--modification-output", str(out)]
    assert main(args) == 0
    printed = capsys.readouterr().out
    assert "[review] submission_type" in printed and "Changed: 01, D.1, F.10" in printed
    assert json.loads(out.read_text())["summary"]["checks_review"] == 1
    assert main([*args, "--strict"]) == 1
    capsys.readouterr()
    assert main([*args, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["schema"] == MODIFICATION_SCHEMA


def test_cli_strict_passes_a_well_formed_modification(tmp_path, capsys):
    current, previous = _files(tmp_path, _current())
    out = tmp_path / "m.json"
    args = [str(current), "--previous", str(previous), "--type", "other", "--modification-output", str(out)]
    assert main([*args, "--strict"]) == 0


@pytest.mark.parametrize(
    "extra",
    [["--previous", "p.json"], ["--modification-output", "m.json"], ["--sarif-output", "x.sarif"]],
)
def test_cli_needs_both_flags_and_no_other_output(tmp_path, capsys, extra):
    current, previous = _files(tmp_path, _current())
    both = ["--previous", str(previous), "--modification-output", str(tmp_path / "m.json")]
    args = [str(current), *(both if extra[0] == "--sarif-output" else []), *extra]
    assert main(args) == 2
    assert "--modification-output" in capsys.readouterr().err


def test_cli_reports_a_file_that_cannot_be_loaded(tmp_path, capsys):
    current, _ = _files(tmp_path, _current())
    args = [str(current), "--previous", str(tmp_path / "missing.json"), "--type", "other"]
    assert main([*args, "--modification-output", str(tmp_path / "m.json")]) == 1
    assert "error:" in capsys.readouterr().err
