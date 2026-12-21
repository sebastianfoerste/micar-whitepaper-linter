"""Language-version parity (language_parity.py): fields, typed values and Inline XBRL tags across versions."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from micar_linter.cli import main
from micar_linter.language_parity import PARITY_SCHEMA, build_parity_report
from micar_linter.template_checks import comparable_value, same_value
from micar_linter.template_types import FIELD_TYPES, MEMBER_STATES
from micar_linter.whitepaper import WhitepaperType

MICA = "https://www.esma.europa.eu/taxonomy/2025-03-31/mica/"
LEI = "9999SYNTHMESHCMP0151"  # fictional, from examples/other-crypto-asset.json
OTHER = WhitepaperType.OTHER

EN_ROWS = [
    ("A.1", "Name", "Synthetic Labs GmbH (fictional)"),
    ("A.5", "Registration date", "2020-01-15"),
    ("A.6", "Legal entity identifier", LEI),
    ("B.1", "Issuer different from offeror or person seeking admission to trading", "false"),
    ("C.1", "Name", "N/A"),
    ("D.1", "Crypto-asset project name", "Meadow"),
    ("D.6", "Utility Token Classification", "true"),
    ("E.1", "Public offering or admission to trading", "OTPC"),
    ("E.3", "Fundraising target", "EUR 1,000,000"),
    ("F.12", "Language or languages of the crypto-asset white paper", "English, German"),
]
DE_ROWS = [
    ("A.1", "Name", "Synthetic Labs GmbH (fiktiv)"),
    ("A.5", "Registrierungsdatum", "2020-01-15"),
    ("A.6", "Rechtsträgerkennung", LEI),
    ("B.1", "Abweichender Emittent", "falsch"),
    ("C.1", "Name", "entfällt"),
    ("D.1", "Projektname", "Meadow"),
    ("D.6", "Utility-Token-Einstufung", "richtig"),
    ("E.1", "Öffentliches Angebot oder Zulassung zum Handel", "OTPC"),
    ("E.3", "Ziel der Mittelbeschaffung", "1.000.000 EUR"),
    ("F.12", "Sprache oder Sprachen", "Englisch, Deutsch"),
]
EN_FACTS = (
    '<ix:nonFraction name="mica:FundraisingTargetExpressedInCurrency" contextRef="c" unitRef="u" '
    'decimals="0">1,000,000</ix:nonFraction>'
    '<ix:nonNumeric name="mica:IssuersRegistrationDate" contextRef="c">2020-01-15</ix:nonNumeric>'
    '<ix:nonNumeric name="mica:NameOfOtherTokenProject" contextRef="c">Meadow</ix:nonNumeric>'
)
DE_FACTS = (
    '<ix:nonFraction name="mica:FundraisingTargetExpressedInCurrency" contextRef="c" unitRef="u" '
    'decimals="0" format="ixt:num-comma-decimal">1.000.000</ix:nonFraction>'
    '<ix:nonNumeric name="mica:IssuersRegistrationDate" contextRef="c">2020-01-15</ix:nonNumeric>'
    '<ix:nonNumeric name="mica:NameOfOtherTokenProject" contextRef="c">Meadow</ix:nonNumeric>'
)


def _xhtml(lang: str, rows: list[tuple[str, str, str]], facts: str = "", identifier: str = LEI) -> str:
    cells = "".join(f"<tr><td>{n}</td><td>{label}</td><td>{answer}</td></tr>" for n, label, answer in rows)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:ix="http://www.xbrl.org/2013/inlineXBRL" '
        f'xmlns:mica="{MICA}" xmlns:xbrli="http://www.xbrl.org/2003/instance" xml:lang="{lang}">'
        "<head><title>Synthetic</title></head><body>"
        '<div style="display:none"><ix:header><ix:resources><xbrli:context id="c"><xbrli:entity>'
        f'<xbrli:identifier scheme="http://standards.iso.org/iso/17442">{identifier}</xbrli:identifier>'
        "</xbrli:entity><xbrli:period><xbrli:instant>2026-03-02</xbrli:instant></xbrli:period>"
        "</xbrli:context></ix:resources></ix:header></div>"
        f"<table>{cells}</table><p>{facts}</p></body></html>"
    )


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def _pair(tmp_path: Path, de_rows=DE_ROWS, de_facts=DE_FACTS, identifier=LEI) -> list[Path]:
    return [
        _write(tmp_path, "en.xhtml", _xhtml("en", EN_ROWS, EN_FACTS)),
        _write(tmp_path, "de.xhtml", _xhtml("de", de_rows, de_facts, identifier)),
    ]


def _replace(rows, number, answer):
    return [(n, label, answer if n == number else value) for n, label, value in rows]


def _kinds(report) -> list[tuple[str, str]]:
    return [
        (item["kind"], item.get("field") or item.get("section") or item.get("element") or "")
        for item in report["differences"]
    ]


# --- Values that do not depend on the language --------------------------------------------------------------


@pytest.mark.parametrize(
    ("number", "first", "second"),
    [
        ("E.3", "EUR 1,000,000", "1.000.000 EUR"),
        ("E.3", "1,000", "1.000"),
        ("E.3", "1000.50", "1.000,50"),
        ("B.1", "false", "falsch"),
        ("D.6", "True - the token gives access to a service", "richtig"),
        ("A.5", "2020-01-15", "2020-01-15"),
        ("A.6", LEI, f"LEI: {LEI}"),
        ("E.1", "OTPC - offer to the public", "OTPC (öffentliches Angebot)"),
    ],
)
def test_the_same_value_written_in_two_languages_matches(number, first, second):
    one, two = comparable_value(number, first, OTHER), comparable_value(number, second, OTHER)
    assert one is not None and two is not None
    assert same_value(one, two)


@pytest.mark.parametrize(
    ("number", "first", "second"),
    [
        ("E.3", "EUR 1,000,000", "2.000.000 EUR"),
        ("E.3", "1,000", "10.000"),
        ("B.1", "false", "richtig"),
        ("A.5", "2020-01-15", "2020-01-16"),
        ("E.1", "OTPC", "ATTR"),
    ],
)
def test_a_different_value_does_not_match(number, first, second):
    one, two = comparable_value(number, first, OTHER), comparable_value(number, second, OTHER)
    assert one is not None and two is not None
    assert not same_value(one, two)


def test_member_states_match_by_code_and_by_english_or_german_name():
    field = next(number for number, field in FIELD_TYPES[OTHER].items() if field.kind == MEMBER_STATES)
    english = comparable_value(field, "Germany, Austria", OTHER)
    german = comparable_value(field, "Deutschland und Österreich", OTHER)
    codes = comparable_value(field, "AT, DE", OTHER)
    assert english and german and codes
    assert same_value(english, german) and same_value(english, codes)
    assert not same_value(english, comparable_value(field, "Germany", OTHER))


def test_energy_consumption_matches_across_units():
    assert same_value(comparable_value("S.8", "1,500 MWh", OTHER), comparable_value("S.8", "1.500.000 kWh", OTHER))


@pytest.mark.parametrize(
    ("number", "answer"),
    [("A.1", "Synthetic Labs GmbH"), ("F.12", "English"), ("A.5", "TBD"), ("A.5", "N/A"), ("A.5", "")],
)
def test_free_text_and_unanswered_fields_give_no_value(number, answer):
    assert comparable_value(number, answer, OTHER) is None


# --- Numbered-field versions --------------------------------------------------------------------------------


def test_versions_that_agree_give_no_difference(tmp_path):
    report = build_parity_report(_pair(tmp_path), whitepaper_type=OTHER)
    assert report["schema"] == PARITY_SCHEMA
    assert report["differences"] == []
    summary = report["summary"]
    assert summary["comparison"] == "fields"
    assert summary["compared_values"] == 6  # A.5, A.6, B.1, D.6, E.1, E.3; F.12 lists languages
    assert summary["tagged_files"] == 2 and summary["compared_tagged_elements"] == 3
    assert [record["language"] for record in report["files"]] == ["en", "de"]


def test_a_changed_amount_and_an_answered_na_field_are_reported(tmp_path):
    de_rows = _replace(_replace(DE_ROWS, "E.3", "2.000.000 EUR"), "C.1", "Beispiel AG")
    report = build_parity_report(_pair(tmp_path, de_rows), whitepaper_type=OTHER)
    assert _kinds(report) == [("answer_state", "C.1"), ("field_value", "E.3")]
    state, value = report["differences"]
    assert state["states"] == {"1": "not_applicable", "2": "answered"}
    assert value == {
        "kind": "field_value",
        "field": "E.3",
        "data_type": "amount",
        "reference_file": "1",
        "differing_files": ["2"],
    }


def test_an_empty_or_missing_field_is_reported(tmp_path):
    de_rows = [row for row in _replace(DE_ROWS, "A.5", "TBD") if row[0] != "D.1"]
    report = build_parity_report(_pair(tmp_path, de_rows), whitepaper_type=OTHER)
    states = {item["field"]: item["states"] for item in report["differences"]}
    assert states["A.5"] == {"1": "answered", "2": "empty"}
    assert states["D.1"] == {"1": "answered", "2": "absent"}


def test_the_report_holds_no_draft_text_or_value(tmp_path):
    de_rows = _replace(_replace(DE_ROWS, "E.3", "2.000.000 EUR"), "A.1", "Andere Synthetic AG")
    report = build_parity_report(_pair(tmp_path, de_rows, identifier="9999SYNTHOTHERLEI0000"), whitepaper_type=OTHER)
    text = json.dumps(report)
    for value in ("Synthetic Labs", "Andere", "1,000,000", "2.000.000", "Meadow", LEI, "SYNTHOTHER", "2020-01-15"):
        assert value not in text


def test_a_value_that_cannot_be_read_is_listed_as_not_compared(tmp_path):
    de_rows = _replace(DE_ROWS, "A.5", "15. Januar 2020")
    report = build_parity_report(_pair(tmp_path, de_rows), whitepaper_type=OTHER)
    assert report["differences"] == []
    assert report["values_not_compared"] == [{"field": "A.5", "data_type": "date", "unreadable_in": ["2"]}]


# --- Inline XBRL tags ---------------------------------------------------------------------------------------


def test_a_tagged_value_that_differs_is_reported(tmp_path):
    report = build_parity_report(
        _pair(tmp_path, de_facts=DE_FACTS.replace("2020-01-15", "2020-01-16")), whitepaper_type=OTHER
    )
    assert _kinds(report) == [("tagged_value", "IssuersRegistrationDate")]
    assert report["differences"][0]["data_type"] == "xbrli:dateItemType"


def test_an_element_tagged_in_one_version_only_is_reported(tmp_path):
    facts = DE_FACTS + '<ix:nonNumeric name="mica:NameOfOtherTokenProject" contextRef="c">x</ix:nonNumeric>'
    facts += '<ix:nonNumeric name="mica:NoSuchElement" contextRef="c">x</ix:nonNumeric>'
    report = build_parity_report(_pair(tmp_path, de_facts=facts), whitepaper_type=OTHER)
    kinds = _kinds(report)
    assert ("tagged_element_count", "NameOfOtherTokenProject") in kinds
    assert ("untagged_or_unknown_element_count", "") in kinds
    assert "NoSuchElement" not in json.dumps(report)


def test_a_different_entity_identifier_is_reported_without_its_value(tmp_path):
    report = build_parity_report(_pair(tmp_path, identifier="9999SYNTHOTHERLEI0000"), whitepaper_type=OTHER)
    assert _kinds(report) == [("context_entity_identifiers", "")]


def test_a_transformed_value_is_not_compared(tmp_path):
    facts = DE_FACTS.replace(
        '<ix:nonNumeric name="mica:IssuersRegistrationDate" contextRef="c">2020-01-15',
        '<ix:nonNumeric name="mica:IssuersRegistrationDate" contextRef="c" format="ixt:date-day-monthname-year-de">'
        "15. Januar 2020",
    )
    report = build_parity_report(_pair(tmp_path, de_facts=facts), whitepaper_type=OTHER)
    assert report["differences"] == []
    assert {"element": "IssuersRegistrationDate", "data_type": "xbrli:dateItemType", "unreadable_in": ["2"]} in (
        report["values_not_compared"]
    )


# --- Other layouts, regimes and files -----------------------------------------------------------------------


def _json_draft(tmp_path: Path, name: str, kind: str, sections: dict[str, str]) -> Path:
    return _write(tmp_path, name, json.dumps({"title": "Synthetic", "type": kind, "sections": sections}))


def test_json_drafts_are_compared_by_section(tmp_path):
    first = _json_draft(tmp_path, "en.json", "other", {"summary": "A summary.", "risks": "Risks."})
    second = _json_draft(tmp_path, "de.json", "other", {"summary": "Eine Zusammenfassung.", "risks": "TBD"})
    report = build_parity_report([first, second])
    assert report["summary"]["comparison"] == "sections"
    assert _kinds(report) == [("answer_state", "risks")]
    assert report["files"][0]["tags_not_read"] == "not an XHTML file"


def test_versions_under_different_regimes_are_not_compared_field_by_field(tmp_path):
    first = _json_draft(tmp_path, "en.json", "other", {"summary": "A summary."})
    second = _json_draft(tmp_path, "de.json", "art", {"summary": "Eine Zusammenfassung."})
    report = build_parity_report([first, second])
    assert _kinds(report) == [("regime", "")]
    assert report["summary"]["comparison"] == "none"


def test_two_files_in_the_same_language_get_a_note(tmp_path):
    paths = [
        _write(tmp_path, "a.xhtml", _xhtml("en", EN_ROWS, EN_FACTS)),
        _write(tmp_path, "b.xhtml", _xhtml("en", EN_ROWS, EN_FACTS)),
    ]
    report = build_parity_report(paths, whitepaper_type=OTHER)
    assert any("language en" in note for note in report["notes"])


# --- Command line -------------------------------------------------------------------------------------------


def test_cli_writes_the_report_and_exits_by_strict(tmp_path, capsys):
    paths = [str(path) for path in _pair(tmp_path, _replace(DE_ROWS, "E.3", "2.000.000 EUR"))]
    out = tmp_path / "parity.json"
    assert main([*paths, "--type", "other", "--parity-output", str(out)]) == 0
    assert "field_value: E.3" in capsys.readouterr().out
    assert json.loads(out.read_text())["summary"]["differences"] == 1
    assert main([*paths, "--type", "other", "--parity-output", str(out), "--strict"]) == 1
    capsys.readouterr()
    assert main([*paths, "--type", "other", "--parity-output", str(out), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["schema"] == PARITY_SCHEMA


def test_cli_strict_passes_versions_that_agree(tmp_path, capsys):
    paths = [str(path) for path in _pair(tmp_path)]
    assert main([*paths, "--type", "other", "--parity-output", str(tmp_path / "p.json"), "--strict"]) == 0


def test_cli_reports_a_file_that_cannot_be_loaded(tmp_path, capsys):
    paths = [str(path) for path in _pair(tmp_path)]
    out = tmp_path / "p.json"
    assert main([*paths, str(tmp_path / "missing.json"), "--type", "other", "--parity-output", str(out)]) == 0
    assert json.loads(out.read_text())["summary"]["failed_files"] == 1
    assert main([*paths, str(tmp_path / "missing.json"), "--parity-output", str(out), "--strict"]) == 1


@pytest.mark.parametrize(
    "extra",
    [[], ["--sarif-output", "x.sarif"], ["--lang", "de"], ["--review-bundle-dir", "b"]],
)
def test_cli_refuses_one_file_and_other_outputs(tmp_path, capsys, extra):
    paths = [str(path) for path in _pair(tmp_path)]
    args = [paths[0]] if not extra else paths
    assert main([*args, "--type", "other", "--parity-output", str(tmp_path / "p.json"), *extra]) == 2
    assert "--parity-output" in capsys.readouterr().err


def test_section_keys_that_no_rule_reads_are_counted_not_named(tmp_path):
    first = _json_draft(tmp_path, "en.json", "other", {"summary": "A summary.", "secret key": "x"})
    second = _json_draft(tmp_path, "de.json", "other", {"summary": "Eine Zusammenfassung."})
    report = build_parity_report([first, second])
    assert report["differences"] == []
    assert "secret key" not in json.dumps(report)
    assert any("file 1: 1, file 2: 0" in note for note in report["notes"])
