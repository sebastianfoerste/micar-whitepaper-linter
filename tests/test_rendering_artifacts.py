"""Renderings of numbered-field white papers that put layout text into answers (validation run of 2026-11-25).

Every fixture is synthetic. Each mirrors a layout seen in notified white papers: ESMA's Excel show case export,
which prints each field's data type in a cell of its own; a template for print that repeats a header and a footer
on every page; and descriptions written after a code or a flag.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from micar_linter.linter import lint_whitepaper
from micar_linter.numbered_fields import extract_numbered_fields
from micar_linter.template_checks import extract_dti_codes, type_issue
from micar_linter.template_fields import FIELD_NAMES
from micar_linter.template_types import (
    CURRENCY,
    DTI,
    FLAG,
    MEMBER_STATES,
    MIC,
    SUSTAINABILITY_FIELDS,
    FieldType,
)
from micar_linter.whitepaper import WhitepaperType, load_whitepaper

NAMES = FIELD_NAMES[WhitepaperType.OTHER]


def _write(tmp_path: Path, body: str, name: str = "draft") -> Path:
    path = tmp_path / f"{name}.xhtml"
    path.write_text(f"<html><body>{body}</body></html>", encoding="utf-8")
    return path


def _showcase_row(number: str, kind: str, value: str) -> str:
    """A row of the show case export: an empty cell, number and label, an empty cell, the data type, the
    answer and an empty cell."""
    return (
        f"<tr><td></td><td>{number} {NAMES[number]}</td><td></td><td>{kind}</td>"
        f"<td><div>{value}</div></td><td></td></tr>"
    )


def _showcase_not_applicable(number: str) -> str:
    return f'<tr><td></td><td>{number} {NAMES[number]}</td><td></td><td colspan="2">N/A</td><td>.</td></tr>'


def _showcase_value(kind: str, value: str) -> str:
    """A further value of the field above, as the export writes each value of an enumerationSet field."""
    return f"<tr><td></td><td></td><td></td><td>{kind}</td><td><div>{value}</div></td><td></td></tr>"


SHOWCASE = "<table>{}</table>".format(
    "".join(
        [
            _showcase_row("01", "date", "2026-03-02"),
            _showcase_row("A.1", "text", "Synthetic Offeror GmbH"),
            _showcase_row("A.5", "date", "2020-01-15"),
            _showcase_not_applicable("B.6"),
            _showcase_row("D.6", "boolean", "false"),
            _showcase_row("F.4", "enumeration", "OTHR"),
            _showcase_row("F.5", "enumeration", "NEWT"),
            _showcase_row("F.13", "text", "S9NTH0001"),
            _showcase_row("F.19", "enumerationSet", "Austria"),
            _showcase_value("enumerationSet", "Belgium"),
            _showcase_value("enumerationSet", "Czechia"),
            _showcase_row("F.10", "date", "2026-04-15"),
        ]
    )
)


def test_showcase_type_cells_and_row_end_marks_are_no_answer(tmp_path: Path):
    fields = {field.field_id: field.content for field in extract_numbered_fields(_write(tmp_path, SHOWCASE))}
    assert fields["01"] == "2026-03-02"
    assert fields["A.1"] == "Synthetic Offeror GmbH"
    assert fields["B.6"] == "N/A"
    assert fields["D.6"] == "false"
    assert fields["F.4"] == "OTHR"
    assert fields["F.13"] == "S9NTH0001"
    # Each value of an enumerationSet field stays apart.
    assert fields["F.19"] == "Austria; Belgium; Czechia"


def test_showcase_answers_pass_the_template_format_and_code_checks(tmp_path: Path):
    whitepaper = load_whitepaper(_write(tmp_path, SHOWCASE), WhitepaperType.OTHER)
    findings = {f.rule.rule_id: f for f in lint_whitepaper(whitepaper).findings}
    assert findings["ITS.NOTIFICATION_DATE_FORMAT"].status == "pass"
    for rule_id in ("ITS.FIELD_FORMATS", "ITS.CODE_LISTS"):
        named = " ".join(findings[rule_id].issues)
        for number in ("01", "A.5", "D.6", "F.4", "F.5", "F.13", "F.19", "F.10"):
            assert f"Field {number} " not in named, (rule_id, number, named)


def test_a_field_that_holds_only_its_type_cell_reads_empty(tmp_path: Path):
    body = SHOWCASE.replace(_showcase_row("A.5", "date", "2020-01-15"), _showcase_row("A.5", "date", ""))
    fields = {field.field_id: field.content for field in extract_numbered_fields(_write(tmp_path, body))}
    assert fields["A.5"] == ""


def test_an_export_row_of_na_does_not_hide_the_answer_of_another_row(tmp_path: Path):
    # The export ends its "N/A" row with a full stop in a cell of its own, which is no answer either.
    for rows, answer in (
        ((_showcase_not_applicable("B.2"), _showcase_row("B.2", "text", "Synthetic Labs GmbH")), True),
        ((_showcase_not_applicable("B.2"), _showcase_not_applicable("B.2")), False),
    ):
        path = tmp_path / "draft.xhtml"
        table = SHOWCASE.replace("</table>", "".join((_showcase_row("B.1", "boolean", "true"), *rows)) + "</table>")
        path.write_text(f"<html><body>{table}</body></html>", encoding="utf-8")
        draft = load_whitepaper(path, WhitepaperType.OTHER)
        finding = next(f for f in lint_whitepaper(draft).findings if f.rule.rule_id == "ANNEX_I.B.P1")
        assert finding.status == ("pass" if answer else "review"), draft.metadata["numbered_fields"]["B.2"]


def test_type_words_stay_where_the_layout_prints_no_type_column(tmp_path: Path):
    # One answer that happens to be a type word in a plain three-column table is an answer.
    rows = [
        ("A.1", NAMES["A.1"], "Synthetic Offeror GmbH"),
        ("A.2", NAMES["A.2"], "text"),
        ("F.4", NAMES["F.4"], "OTHR"),
    ]
    body = (
        "<table>"
        + "".join(f"<tr><td>{n}</td><td>{label}</td><td>{a}</td></tr>" for n, label, a in rows)
        + "</table>"
    )
    fields = {field.field_id: field.content for field in extract_numbered_fields(_write(tmp_path, body))}
    assert fields["A.2"] == "text"


def _member_rows(number: str, names: list[str]) -> str:
    """A field of the show case export that lists persons: a row with the number and label, then for each
    person a row that numbers it and a row with its identity."""
    rows = [f'<tr><td></td><td>{number} {NAMES[number]}</td><td colspan="2"></td><td></td><td></td></tr>']
    for index, name in enumerate(names, 1):
        rows.append(
            f"<tr><td></td><td>Member #{index}</td><td></td><td>id</td><td>{index}</td><td></td></tr>"
        )
        rows.append(
            f"<tr><td></td><td>Identity</td><td></td><td>text</td><td><div>{name}</div></td><td></td></tr>"
        )
    return "".join(rows)


def test_numbered_sub_rows_that_recur_with_the_same_number_stay(tmp_path: Path):
    # "Member #1 | id | 1" recurs in every field that lists persons, always with the same number, which a running
    # footer's page number would not do. The rows are part of the answer.
    body = "<table>{}</table>".format(
        "".join(
            [
                _showcase_row("01", "date", "2026-03-02"),
                _showcase_row("A.1", "text", "Synthetic Offeror GmbH"),
                _member_rows("A.12", ["Synthetic Director A", "Synthetic Officer A"]),
                _showcase_not_applicable("B.6"),
                _member_rows("B.10", ["Synthetic Director B", "Synthetic Officer B"]),
                _member_rows("C.10", ["Synthetic Director C", "Synthetic Officer C"]),
                _showcase_row("D.6", "boolean", "false"),
                _showcase_row("F.4", "enumeration", "OTHR"),
            ]
        )
    )
    fields = {field.field_id: field.content for field in extract_numbered_fields(_write(tmp_path, body))}
    for number, letter in (("A.12", "A"), ("B.10", "B"), ("C.10", "C")):
        assert fields[number] == (
            f"Member #1 1 Identity Synthetic Director {letter} Member #2 2 Identity Synthetic Officer {letter}"
        )


def test_field_labels_set_in_a_header_class_stay(tmp_path: Path):
    # A class that names a header marks a running header only where most blocks of that class share one text.
    # Field labels differ, though "Name", "Legal form" and "Registered address" each recur in Parts A, B and C.
    def item(number: str, answer: str) -> str:
        return (
            f'<div class="item-entry"><span class="item-no">{number}</span>'
            f'<span class="field-header">{NAMES[number]}</span><div class="item-content">{answer}</div></div>'
        )

    numbers = ("A.1", "A.2", "A.3", "B.2", "B.3", "B.4", "C.1", "C.2", "C.3")
    body = "".join(item(number, f"Synthetic answer {number}") for number in numbers)
    fields = {field.field_id: field.content for field in extract_numbered_fields(_write(tmp_path, body))}
    for number in numbers:
        assert fields[number] == f"{NAMES[number]} Synthetic answer {number}"


def _item(number: str, answer: str) -> str:
    return (
        f'<div class="item-entry"><span class="item-no">{number}</span>'
        f'<span class="item-field">{NAMES[number]}</span><div class="item-content">{answer}</div></div>'
    )


def _print_page(items: str, page: int) -> str:
    return (
        '<div class="page"><div class="page-header"><div class="page-header-left"></div>'
        '<div class="page-header-right">Synthetic Token White Paper</div></div>'
        f'<div class="page-content">{items}</div>'
        '<div class="page-footer"><div class="page-footer-left">2026-03-02</div>'
        f'<div class="page-footer-right">{page}</div></div></div>'
    )


PRINT_LAYOUT = "".join(
    [
        _print_page(
            _item("01", "2026-03-02") + _item("A.1", "Synthetic Offeror GmbH") + _item("A.17", "N/A"), 1
        ),
        _print_page(_item("B.1", "false") + _item("B.2", "N/A"), 2),
        _print_page(_item("D.1", "Synthetic project") + _item("D.2", "Synthetic Token"), 3),
        _print_page(_item("E.1", "OTPC") + _item("F.4", "OTHR"), 4),
    ]
)


def test_running_headers_and_footers_stay_out_of_the_field_before_a_page_break(tmp_path: Path):
    fields = {
        field.field_id: field.content for field in extract_numbered_fields(_write(tmp_path, PRINT_LAYOUT))
    }
    for number in ("A.17", "B.2", "D.2"):
        assert "Synthetic Token White Paper" not in fields[number]
        assert not fields[number].endswith(("1", "2", "3", "4"))
    assert fields["A.17"].endswith("N/A")
    assert "2026-03-02" not in fields["A.17"]
    # The notification date repeats in every footer, but as an answer it stays.
    assert fields["01"].endswith("2026-03-02")


def test_a_page_number_beside_repeated_text_marks_a_running_line_without_class_names(tmp_path: Path):
    def page(items: str, number: int) -> str:
        return f"<div>{items}<div><div>Synthetic Token White Paper</div><div>Page {number}</div></div></div>"

    body = (
        page(_item("A.1", "Synthetic Offeror GmbH") + _item("A.17", "N/A"), 1)
        + page(_item("B.1", "false") + _item("B.2", "N/A"), 2)
        + page(_item("D.1", "Synthetic project") + _item("F.4", "OTHR"), 3)
    )
    fields = {field.field_id: field.content for field in extract_numbered_fields(_write(tmp_path, body))}
    assert fields["A.17"].endswith("N/A")
    assert fields["B.2"].endswith("N/A")
    assert "Synthetic Token White Paper" not in fields["A.17"] + fields["B.2"]


def test_repeated_answers_without_a_page_number_or_header_class_stay(tmp_path: Path):
    body = "".join(_item(number, "See the synthetic offer terms") for number in ("A.1", "B.2", "D.1", "E.1"))
    fields = {field.field_id: field.content for field in extract_numbered_fields(_write(tmp_path, body))}
    for number in ("A.1", "B.2", "D.1", "E.1"):
        assert fields[number].endswith("See the synthetic offer terms")


@pytest.mark.parametrize(
    ("kind", "answer"),
    [
        (DTI, "S9NTH0001 (ISO 24165 DTI)"),
        (DTI, "S9NTH0001 (token), S9NTH0002 (group)"),
        (MIC, "XSYN (Synthetic venue)"),
        (MIC, "XSYN - Synthetic venue"),
        (MIC, "MIC - XSYN"),
        (DTI, "DTI - S9NTH0001"),
        # Several DTIs with the names of their networks before or after them (validation run of 2026-12-16).
        (DTI, "Examplechain: S9NTH0001 Second Net: S9NTH0002"),
        (DTI, "Examplechain S9NTH0001 Second Net S9NTH0002 Third (legacy) S9NTH0003."),
        (DTI, "S9NTH0001 Examplechain, Second Net, Third Net, Fourth Net, Fifth Net, Sixth Net S9NTH0002 Seventh"),
        (CURRENCY, "EUR (Euro)"),
        (CURRENCY, "EUR (Euro), USD - US dollar"),
        (MEMBER_STATES, "FI (Finland)"),
        (MEMBER_STATES, "AT - Austria, BE - Belgium"),
        (FLAG, "False. The synthetic ledger is not operated by the issuer"),
        (FLAG, "true, as the synthetic token is a utility token"),
    ],
)
def test_a_description_after_a_code_or_flag_is_accepted(kind, answer):
    assert type_issue(FieldType(kind, ""), answer) is None


@pytest.mark.parametrize(
    ("kind", "answer"),
    [
        (DTI, "SYNT"),
        (MIC, "Synthetic venue: XSYN"),
        (CURRENCY, "Euro"),
        (FLAG, "Falsehood"),
        (FLAG, "true, false"),
        (FLAG, "False - true"),
        (MEMBER_STATES, "XX (Finland)"),
        # Every code of a list is read, also one after another code's description.
        (DTI, "S9NTH0001 - token, S9NT - group"),
        # A network name is no DTI, and a sentence around a code is no list of networks.
        (DTI, "Examplechain ERC-20 Example Standard Asset (ESA"),
        (DTI, "The code S9NTH0001 will be assigned after the listing on the synthetic venue next year"),
        (CURRENCY, "EUR (Euro), Dollar"),
        (MEMBER_STATES, "AT - Austria, XX - Synthetia"),
    ],
)
def test_codes_and_flags_that_do_not_open_the_answer_still_fail(kind, answer):
    assert type_issue(FieldType(kind, ""), answer) is not None


def test_a_dti_list_with_network_names_gives_each_code():
    assert extract_dti_codes("Examplechain: S9NTH0001 Second Net: S9NTH0002") == ("S9NTH0001", "S9NTH0002")
    # A mistyped code fails the format check of the list and leaves the other code readable.
    assert extract_dti_codes("Examplechain: S9NTH0001 Second Net: S9NTH0OT1") == ("S9NTH0001",)
    assert extract_dti_codes("Examplechain ERC-20 Example Standard Asset (ESA") == ()


# --- ESMA's show case export for Table 4 (validation run of 2026-12-16) ---------------------------------------
#
# EMT white papers in the export print "LEI" and the units of the sustainability indicators as data types, set
# headings of the taxonomy's structure in rows of their own between the fields, give the sub-rows of S.18 a type
# cell each, and write the taxonomy's label of a code ("Modify", "Offer to public") in place of the code.

EMT = WhitepaperType.EMT


def _emt_name(number: str) -> str:
    return FIELD_NAMES[EMT].get(number) or SUSTAINABILITY_FIELDS[number][0]


def _emt_row(number: str, kind: str, value: str) -> str:
    return (
        f"<tr><td></td><td>{number} {_emt_name(number)}</td><td></td><td>{kind}</td>"
        f"<td><div>{value}</div></td><td></td></tr>"
    )


def _export_heading(text: str) -> str:
    return f'<tr><td></td><td>{text}</td><td colspan="2"></td><td></td><td></td></tr>'


def _export_sub_row(label: str, kind: str, value: str = "") -> str:
    return f"<tr><td></td><td>{label}</td><td></td><td>{kind}</td><td>{value}</td><td></td></tr>"


EMT_SHOWCASE = "<table>{}</table>".format(
    "".join(
        [
            _emt_row("I.01", "date", "2026-03-02"),
            _emt_row("A.18", "boolean", "true"),
            _export_heading("E-money token issuer and DLT business association"),
            _emt_row("A.19", "boolean", "false"),
            _emt_row("A.27", "LEI", ""),
            _emt_row("B.4", "enumeration", "E-money token white paper"),
            _emt_row("B.5", "enumeration", "New"),
            _emt_row("B.12", "text", "Examplechain: S9NTH0001 Second Net: S9NTH0002"),
            _emt_row("C.1", "enumeration", "Offer to public"),
            _emt_row("C.2", "integer", "15000000"),
            _export_heading("Trading platforms characteristics"),
            _emt_row("C.3", "text", "Not applicable."),
            _emt_row("S.7", "date", "2026-12-31"),
            _export_heading("Mandatory key indicator"),
            _emt_row("S.8", "energy (kWh)", "0.05"),
            _export_heading("Sources and methodologies"),
            '<tr><td></td><td>S.18 Energy use reduction</td><td colspan="2"></td><td></td><td></td></tr>',
            _export_sub_row("Energy use reduction target (absolute value)", "energy (kWh)"),
            _export_sub_row("Energy use reduction target (percentage)", "percent"),
            _emt_row("S.20", "GHG emissions (tCO2e)", ""),
        ]
    )
)


def test_export_headings_units_and_empty_sub_rows_are_no_answer(tmp_path: Path):
    fields = {field.field_id: field.content for field in extract_numbered_fields(_write(tmp_path, EMT_SHOWCASE))}
    assert fields["A.18"] == "true"
    assert fields["C.2"] == "15000000"
    assert fields["S.7"] == "2026-12-31"
    assert fields["S.8"] == "0.05"
    for empty in ("A.27", "S.18", "S.20"):
        assert fields[empty] == "", (empty, fields[empty])
    assert fields["C.3"] == "Not applicable."


def test_export_answers_pass_the_format_and_code_checks(tmp_path: Path):
    whitepaper = load_whitepaper(_write(tmp_path, EMT_SHOWCASE), EMT)
    findings = {f.rule.rule_id: f for f in lint_whitepaper(whitepaper).findings}
    named = " ".join(findings["ITS.CODE_LISTS"].issues + findings["ITS.FIELD_FORMATS"].issues)
    for number in ("A.18", "A.27", "B.4", "B.5", "B.12", "C.1", "C.2"):
        assert f"Field {number} " not in named, (number, named)
    sustainability = " ".join(findings["RTS.SUSTAINABILITY_INDICATORS"].issues)
    for number in ("S.7", "S.8"):
        assert f"Field {number} " not in sustainability, (number, sustainability)


def test_a_heading_row_holding_a_tagged_fact_stays(tmp_path: Path):
    tagged = _export_heading('<ix:nonNumeric name="mica:Synthetic" contextRef="c">tagged words</ix:nonNumeric>')
    body = EMT_SHOWCASE.replace(_export_heading("Trading platforms characteristics"), tagged)
    fields = {field.field_id: field.content for field in extract_numbered_fields(_write(tmp_path, body))}
    assert fields["C.2"] == "15000000 tagged words"


def test_a_one_cell_row_stays_where_the_layout_prints_no_type_column(tmp_path: Path):
    # The same cells as the export, without its type column: a row of one cell continues the answer above.
    body = (
        f"<table><tr><td></td><td>A.1 {NAMES['A.1']}</td><td>Synthetic Offeror GmbH</td></tr>"
        "<tr><td></td><td>Second paragraph of the answer</td><td></td></tr>"
        f"<tr><td></td><td>A.2 {NAMES['A.2']}</td><td>GmbH</td></tr></table>"
    )
    fields = {field.field_id: field.content for field in extract_numbered_fields(_write(tmp_path, body))}
    assert fields["A.1"].endswith("Second paragraph of the answer")


def test_a_heading_after_a_field_does_not_join_its_answer(tmp_path: Path):
    body = (
        "<p>01 Date of notification</p><p>2026-03-02</p>"
        "<h2>Statement in accordance with Article 6(3)</h2>"
        "<p>02 Statement</p><p>This crypto-asset white paper has not been approved.</p>"
        "<p>A.1 Name</p><p>Meadow Labs</p><p>D.1 Project</p><p>Meadow</p><p>H.1 DLT</p><p>Ledger</p>"
    )
    fields = {field.field_id: field.content for field in extract_numbered_fields(_write(tmp_path, body))}
    assert fields["01"] == "2026-03-02"


def test_a_balance_sheet_row_is_not_read_as_a_template_field(tmp_path: Path):
    body = (
        "<table>"
        f"<tr><td>D.1</td><td>{NAMES['D.1']}</td><td>Meadow</td></tr>"
        f"<tr><td>A.1</td><td>{NAMES['A.1']}</td><td>Meadow Labs</td></tr>"
        f"<tr><td>H.1</td><td>{NAMES['H.1']}</td><td>Ledger</td></tr>"
        "<tr><td>C.1</td><td>Cash and cash equivalents</td><td>1000000</td></tr>"
        f"<tr><td>F.4</td><td>{NAMES['F.4']}</td><td>OTHR</td></tr>"
        "</table>"
    )
    fields = {field.field_id: field for field in extract_numbered_fields(_write(tmp_path, body))}
    assert "C.1" not in fields


def test_a_data_type_word_before_the_answer_is_not_the_answer(tmp_path: Path):
    rows = {
        "D.1": "Meadow",
        "D.2": "A synthetic project.",
        "H.1": "Ledger",
        "F.4": "OTHR",
        "01": "date 2026-03-02",
        "A.5": "date 2020-01-15",
        "B.1": "boolean true",
        "A.1": "Meadow Labs",
    }
    cells = "".join(
        f"<tr><td>{number}</td><td>{NAMES.get(number, '')}</td><td>{answer}</td></tr>"
        for number, answer in rows.items()
    )
    path = _write(tmp_path, f"<table>{cells}</table>")
    findings = {finding.rule.rule_id: finding for finding in lint_whitepaper(load_whitepaper(path, WhitepaperType.OTHER)).findings}
    assert findings["ITS.NOTIFICATION_DATE_FORMAT"].status == "pass"
    assert "A.5" not in " ".join(findings["ITS.FIELD_FORMATS"].issues)
    assert "B.1" not in " ".join(findings["ITS.FIELD_FORMATS"].issues)


def test_a_wrong_type_code_and_a_ticker_in_a_dti_field_still_fail(tmp_path: Path):
    rows = {
        "D.1": "Meadow",
        "D.2": "A synthetic project.",
        "H.1": "Ledger",
        "F.4": "ARTW",
        "F.13": "MDW",
        "A.1": "Meadow Labs",
    }
    cells = "".join(
        f"<tr><td>{number}</td><td>{NAMES.get(number, '')}</td><td>{answer}</td></tr>"
        for number, answer in rows.items()
    )
    path = _write(tmp_path, f"<table>{cells}</table>")
    findings = {finding.rule.rule_id: finding for finding in lint_whitepaper(load_whitepaper(path, WhitepaperType.OTHER)).findings}
    assert findings["ITS.CODE_LISTS"].status == "review"
    assert "F.4" in " ".join(findings["ITS.CODE_LISTS"].issues)
    assert findings["ITS.FIELD_FORMATS"].status == "review"
    assert "F.13" in " ".join(findings["ITS.FIELD_FORMATS"].issues)
