"""A field printed in several rows (numbered_fields._answers_first): rows that say only "N/A" change no finding,
and a row that holds only a placeholder sends the section to Review.

The oracle is the same draft without those rows, so a mark that joins an answer, hides it, breaks its format or
counts as one shows as a difference. Every field of Tables 2 to 4 is printed twice. All data are synthetic.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from micar_linter.lei import check_digits_for
from micar_linter.linter import lint_whitepaper
from micar_linter.placeholders import declined, opens_not_applicable, without_declined_lines
from micar_linter.template_fields import FIELD_NAMES
from micar_linter.template_types import (
    AMOUNT,
    CURRENCY,
    CURRENCY_OR_DTI,
    DATE,
    DECIMAL,
    DTI,
    DURATION,
    FIELD_TYPES,
    FLAG,
    INTEGER,
    LEI,
    MEMBER_STATES,
    MIC,
    NOTIFICATION_DATE_FIELDS,
)
from micar_linter.whitepaper import WhitepaperType, load_whitepaper

_LEI_BASE = "5299SYNTHETIC00001"
VALUES = {
    LEI: _LEI_BASE + check_digits_for(_LEI_BASE),
    DTI: "S9NTH0001",
    FLAG: "true",
    DATE: "2026-03-02",
    INTEGER: "12",
    DECIMAL: "12.5",
    AMOUNT: "1200",
    CURRENCY: "EUR",
    MIC: "XSYN",
    DURATION: "2",
    CURRENCY_OR_DTI: "EUR",
    MEMBER_STATES: "AT",
}
ENGLISH = "The synthetic company runs a marketplace for garden tools, and it has no other business."
GERMAN = (
    "Die fiktive Gesellschaft entwickelt und betreibt einen Marktplatz für Gartenbedarf und zahlt Treueprämien an "
    "wiederkehrende Käufer; sie hat keine andere Geschäftstätigkeit und keine Muttergesellschaft, und sie ist mit "
    "keinem anderen Unternehmen verbunden."
)
# The first never passes; the second reads only fields that mention safeguarding, and the sample has none.
NO_PART_RULE = {"ANNEX_II.G.DEPOSIT_FLOOR_REVIEW", "ANNEX_III.SAFEGUARDING"}
ORDER = {"missing": 0, "review": 1, "pass": 2}


def _value(number: str, regime: WhitepaperType) -> str:
    if number == NOTIFICATION_DATE_FIELDS[regime]:
        return VALUES[DATE]
    field = FIELD_TYPES[regime].get(number)
    if field is None:
        return "Synthetic answer of the draft"
    return VALUES.get(field.kind) or field.codes[0]


def _three_cells(number: str, name: str, text: str) -> str:
    return f"<tr><td>{number}</td><td>{name}</td><td>{text}</td></tr>"


def _name_in_the_answer_cell(number: str, name: str, text: str) -> str:
    return f"<tr><td>{number}</td><td>{name} {text}</td></tr>"


def _show_case(number: str, name: str, text: str) -> str:
    # ESMA's Excel show case export: a data type cell, and a full stop after "N/A".
    cells = '<td colspan="2">N/A</td><td>.</td>' if text == "N/A" else f"<td>text</td><td>{text}</td><td></td>"
    return f"<tr><td></td><td>{number} {name}</td><td></td>{cells}</tr>"


def _paragraphs(number: str, name: str, text: str) -> str:
    return f"</table><p>{number} {name}</p><p>{text}</p><table>"


def _lint(tmp_path: Path, layout, regime: WhitepaperType, rows) -> dict[str, tuple[str, tuple[str, ...]]]:
    body = "".join(layout(number, FIELD_NAMES[regime][number], text) for number, texts in rows for text in texts)
    path = tmp_path / "draft.xhtml"
    path.write_text(f"<html><body><table>{body}</table></body></html>", encoding="utf-8")
    report = lint_whitepaper(load_whitepaper(path, regime))
    return {finding.rule.rule_id: (finding.status, finding.issues) for finding in report.findings}


@pytest.mark.parametrize("regime", list(WhitepaperType))
@pytest.mark.parametrize("layout", [_three_cells, _name_in_the_answer_cell, _show_case, _paragraphs])
def test_rows_that_say_not_applicable_change_no_finding(tmp_path, layout, regime):
    fields = {number: _value(number, regime) for number in FIELD_NAMES[regime]}
    single = _lint(tmp_path, layout, regime, [(number, [value]) for number, value in fields.items()])
    assert single["ITS.FIELD_FORMATS"][0] == single["ITS.NOTIFICATION_DATE_FORMAT"][0] == "pass"
    for before, after in ((["N/A"], []), (["N/A", "None"], ["-"]), ([], ["N/A", "Not applicable, as synthetic"])):
        rows = [(number, [*before, value, *after]) for number, value in fields.items()]
        assert _lint(tmp_path, layout, regime, rows) == single, (before, after)


@pytest.mark.parametrize("regime", list(WhitepaperType))
@pytest.mark.parametrize("layout", [_three_cells, _name_in_the_answer_cell, _paragraphs])
def test_rows_without_an_answer_count_as_none_together(tmp_path, layout, regime):
    numbers = list(FIELD_NAMES[regime])
    single = _lint(tmp_path, layout, regime, [(number, ["N/A"]) for number in numbers])
    for marks in (["N/A", "N/A"], ["TBD", "N/A"], ["None", "None"]):
        double = _lint(tmp_path, layout, regime, [(number, marks) for number in numbers])
        better = [rule for rule, (status, _) in double.items() if ORDER[status] > ORDER[single[rule][0]]]
        assert not better, (marks, better)


@pytest.mark.parametrize("regime", list(WhitepaperType))
@pytest.mark.parametrize("layout", [_three_cells, _name_in_the_answer_cell, _paragraphs])
def test_a_row_with_only_a_placeholder_beside_an_answer_is_reported(tmp_path, layout, regime):
    fields = {number: _value(number, regime) for number in FIELD_NAMES[regime]}
    single = _lint(tmp_path, layout, regime, [(number, [value]) for number, value in fields.items()])
    for order in (["TBD", "{}"], ["{}", "TBD"], ["N/A", "TBD", "{}"]):
        rows = [(number, [text.format(value) for text in order]) for number, value in fields.items()]
        double = _lint(tmp_path, layout, regime, rows)
        assert not [rule for rule, (status, _) in double.items() if ORDER[status] > ORDER[single[rule][0]]]
        for rule, (status, issues) in double.items():
            other = rule in NO_PART_RULE or ".P" in rule or "FUTURE_VALUE" in rule
            if rule.startswith("ANNEX_") and not other:
                assert status != "pass" and any(issue.startswith("One of the rows of") for issue in issues), rule
        # The answer itself is still read, also in a typed field.
        assert double["ITS.CODE_LISTS"] == single["ITS.CODE_LISTS"]
        assert double["ITS.NOTIFICATION_DATE_FORMAT"][0] == "review"


@pytest.mark.parametrize(
    ("text", "rows", "issue"),
    [
        (ENGLISH, ["H.1"], "One of the rows of field H.1 (Distributed ledger technology (DTL)) holds only"),
        (ENGLISH, ["H.1", "H.4"], "One of the rows of fields H.1 (Distributed ledger technology (DTL)) and H.4"),
        (GERMAN, ["H.1"], "In Feld H.1 enthält eine der Zeilen nur einen Platzhalter wie TBD."),
        (GERMAN, ["H.1", "H.4"], "In den Feldern H.1 und H.4 enthält eine der Zeilen nur einen Platzhalter"),
    ],
)
def test_the_issue_names_the_fields_with_an_open_row(tmp_path, text, rows, issue):
    regime = WhitepaperType.OTHER
    fields = {n: [_value(n, regime) if n in FIELD_TYPES[regime] else text] for n in FIELD_NAMES[regime]}
    for number in rows:
        fields[number] = ["TBD", *fields[number]]
    status, issues = _lint(tmp_path, _three_cells, regime, fields.items())["ANNEX_I.H"]
    assert status == "review" and any(found.startswith(issue) for found in issues), issues


def test_lines_that_say_not_applicable_leave_the_text_where_another_line_answers():
    assert without_declined_lines("OTPC\nN/A\nNone") == "OTPC"
    assert without_declined_lines("OTPC\nN/A\nTBD") == "OTPC\nTBD"
    assert without_declined_lines("12500 USD\nNot applicable, as synthetic") == "12500 USD"
    for text in ("N/A\nTBD", "TBD", "", "N/A", "Synthetic\nanswer", "Not applicable, as\nTBD"):
        assert without_declined_lines(text) == text


@pytest.mark.parametrize("text", ["N.A. No minimum goal is set.", "N.A. Synthetic supply", "N. A. Keine Obergrenze"])
def test_a_typed_field_reads_na_in_capitals_before_any_word(text):
    # A date, code or amount holds no name, so the letters are no initials there.
    assert opens_not_applicable(text)


def test_initials_are_no_mark_where_a_field_can_hold_a_name():
    for name in ("N.A. Example", "N. A. Example", "K.A. Example GmbH", "K. A. Example"):
        assert not declined(name), name
    assert not opens_not_applicable("K.A. Example GmbH")
    for mark in ("N.A. No name is chosen", "K.A. Wird nachgereicht", "N.A. TBD", "n.a. Example"):
        assert declined(mark), mark
