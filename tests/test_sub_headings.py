"""Sub-headings inside one field. A white paper prints "Identity", "Business address" and "Function" under field
A.12, B.10 or C.10 of Table 2, and an amount or address in parts too. Where every part says only "N/A", "Unknown"
or a placeholder, the field reads as that mark, and where one part answers, the field stays answered."""

import itertools
import time
from pathlib import Path

import pytest

from micar_linter.linter import lint_whitepaper
from micar_linter.placeholders import declined, is_placeholder, not_known
from micar_linter.sub_headings import without_sub_headings
from micar_linter.template_fields import FIELD_NAMES
from micar_linter.whitepaper import WhitepaperType, load_whitepaper

NOT_FOUND = "No information could be identified in regards to this field at the time of drafting this white paper."

DECLINED = [
    "Identity N/A Business address N/A Function N/A",
    "Member #1 N/A Identity N/A Business address N/A Function N/A",
    "Identity Function Business Address Not applicable Not applicable Not applicable",
    "Registered addess N/A Country N/A Sub-division N/A",
    "Fee expressed in currency N/A Fee expressed in units N/A Fee expressed in digital token identifier N/A",
    "Anschrift: entfällt Land: entfällt",
    "Identity - Function - Business address -",
    "Identity Function Business address - - -",
    "Identity\nFunction\nN/A\nN/A",
    "Identity: N/A \u2013 as the synthetic offeror has no board. Function: N/A, see A.6",
    "Identity: N/A, Business address: N/A, Function: N/A",
    "Identity: Not applicable (N/A) Function: Not applicable (N/A)",
    "Identity NA Business address n.a Function This field does not apply.",
    # "The position" in a reason is no sub-heading.
    "Identity: Not applicable, as the position is vacant. Function: Not applicable, as the position is vacant.",
    "Name: N/A, as none was appointed Address: N/A",
    "Not applicable. Not applicable. Not applicable.",
]
UNKNOWN = [
    f"Member #1 1 Identity {NOT_FOUND} Business address {NOT_FOUND} Function {NOT_FOUND}",
    f"Line ID: 1 Identity: {NOT_FOUND} Business Address: {NOT_FOUND} Function: {NOT_FOUND}",
    f"Line ID Identity Business Address Function 1 {NOT_FOUND} {NOT_FOUND} {NOT_FOUND}",
    f"Line ID | Identity | Business Address | Function 1 | {NOT_FOUND} | {NOT_FOUND} | {NOT_FOUND}",
    "Line ID 1: Identity - No information could be identified; Function - No information could be identified.",
    f"Line ID 1: {NOT_FOUND}",
    "Identity Function Business Address Could not be found Not applicable Not applicable",
    "Name Position Business address Could not be found while drafting this white paper (2030-01-01) Unknown Unknown",
    "Identität: Unbekannt Geschäftsanschrift: Unbekannt Funktion: Unbekannt",
    "Name: Unknown as of 2030-01-01 Function: Unknown (public sources)",
    "Line ID Identity Function 1 Unknown Unknown 2 Unknown Unknown 3 N/A N/A",
    "Anschrift: Unbekannt zum Zeitpunkt der Erstellung dieses White Papers; Land: Unbekannt",
    "Name: Unknown, as the name was not published. Address: Unknown",
    "Name Function Not known from public sources Not known from public sources",
    "Identity: Unknown (as of 2030-01-01) Function: Unknown (2030-01-01)",
    "Name: Cannot be determined as of 2030-01-01. Function: Cannot be determined at this time.",
]
OPEN = [
    "Identity: TBD Function: TBD",
    "Identity [●] Function [●]",
    "Identity: [insert name] Function: [insert function]",
    "Identity ... Function ...",
    "Name: N.N. Funktion: N.N.",
    # One open part leaves the field open, whatever the others say.
    "Target expressed in currency TBD Target expressed in units N/A",
    "Identity TBD Function Unknown",
]
ANSWERS = [
    # One part answers, so the field gives information.
    f"Registered address {NOT_FOUND} Country Malta Sub-division {NOT_FOUND}",
    "Registered address 1 Example Street Country Malta Sub-division N/A",
    f"Line ID 1: Alex Example, {NOT_FOUND} Director",
    "Identity Function Business Address Alex Example Director Unknown",
    "Identity Function Business Address Not applicable Alex Example Not applicable",
    "Identity Function Business Address N/A exampleuser N/A",
    "Identity N/A\nFunction Director",
    "Identity: Unknown Function: Development team",
    "Member #1 Alex Example N/A N/A",
    "Target expressed in currency 0 EUR Target expressed in units 0 Target expressed in digital token identifier N/A",
    "Identity Unknown Business address Unknown Function Member",
    "Identität: Unbekannt Geschäftsanschrift: Unbekannt Funktion: Mitglied",
    "Name of person Unknown Type of person Development team",
    "Member 1: N/A, Alex Example, Director",
    "Line ID 1: N/A \u2013 Director \u2013 Malta",
    "Business address: N/A, Valletta, Malta",
    "Identity Function Business address N/A in-house counsel N/A",
    "Identity Business address Function Unknown at present Unknown at present treasurer",
    "Identity: N/A, as the synthetic DAO has no board Function Director",
    # A number is a row count only where the next row starts.
    "Line ID 1 Goal expressed in currency 500 Goal expressed in units 100",
    "Line ID Goal expressed in currency Goal expressed in units 1 500 100",
    "Line ID 1 Fee expressed in currency 5 Fee expressed in units N/A",
    "Line ID Identity Function 1 N/A 500",
    "Line ID 1 Postal code 101 City Unknown",
    "Line ID 1 Fee expressed in currency - Fee expressed in units 2 Fee expressed in digital token identifier -",
    "Line ID Identity Business address Function 1 Unknown Unknown Member 2 Unknown Unknown Unknown",
    "Identity N/A Function Member 2 Identity N/A",
    # The cell before a mark is no part of it, and neither is the next cell.
    "Country Sub-division Could not be found IT Could not be found",
    "Identity Function No Information not available",
    "Country Sub-division Information not available from public sources Malta N/A",
    "Identity: Unknown (pseudonym exampleuser) Function: Unknown",
    "Target expressed in currency N/A, in units 5,000,000",
    # The words only open like a mark or a sub-heading, or are the answer.
    "Functions: identity, name, address",
    "Functions: Identity",
    "Address: N/A Country: NA",
    "Name: Unknown Domicile: NA Function: Unknown",
    "Cannot be determined because the price results from a synthetic auction.",
    "Name: Unknown Labs GmbH Country: N/A",
    "Address: Unknown Avenue 5 Country: Malta",
    "Name: N/A Alex Example",
    "Name: K.A. Example Country: N/A",
    "Role N/A Governance votes",
    "Example network: N/A Other network: N/A",
    "None. The token confers no rights.",
    # Without a sub-heading different marks stay as they are: a reason can hold the answer of another row.
    "Not applicable, as the synthetic token is new Meadow Labs Unknown",
    "K.A. Wird nachgereicht",
    "Position Exchange",
    "Function",
]


@pytest.mark.parametrize("text", DECLINED)
def test_not_applicable_under_every_sub_heading_reads_as_not_applicable(text: str):
    assert declined(without_sub_headings(text))


@pytest.mark.parametrize("text", UNKNOWN)
def test_unknown_under_every_sub_heading_reads_as_unknown(text: str):
    assert not_known(without_sub_headings(text))


@pytest.mark.parametrize("text", OPEN)
def test_a_placeholder_under_every_sub_heading_reads_as_a_placeholder(text: str):
    assert is_placeholder(without_sub_headings(text))


@pytest.mark.parametrize("text", ANSWERS)
def test_a_field_with_an_answer_under_one_sub_heading_stays_as_it_is(text: str):
    assert without_sub_headings(text) == text


@pytest.mark.parametrize(
    "text",
    ["Identity Function Business address", "Country Sub-division", "Identity\nFunction", "Name: Address:", "Member #1 1"],
)
def test_sub_headings_with_nothing_under_them_are_no_answer(text: str):
    assert without_sub_headings(text) == ""


REASON = "the price results from a synthetic auction"


@pytest.mark.parametrize(
    "text",
    [
        f"Cannot be determined because {REASON}.",
        f"Cannot be determined at this stage, as {REASON}.",
        f"Cannot be determined yet, since {REASON}.",
        f"Cannot be determined - because {REASON}.",
        f"Cannot be determined at this stage; {REASON}.",
        f"Cannot be determined. {REASON.capitalize()}.",
        "Cannot be determined until the synthetic auction closes",
    ],
)
def test_cannot_be_determined_with_a_reason_is_an_answer(text: str):
    assert not not_known(text)


def test_no_answer_under_any_sub_heading_is_lost():
    # Every answer under every sub-heading, beside every mark, in the layouts white papers use.
    marks = ("N/A", "Unknown", NOT_FOUND, "Not applicable, as the DAO has none", "Unknown at present", "TBD", "-")
    answers = ("Alex Example", "Director", "Member", "exampleuser", "0xabc", "500", "2", "0 EUR", "MT", "IT", "No", "true")
    heads = ("Identity", "Business address", "Function")
    for mark, answer, place in itertools.product(marks, answers, range(3)):
        cells = [mark] * 3
        cells[place] = answer
        pairs = list(zip(heads, cells, strict=True))
        row = " ".join(cells)
        for text in (
            " ".join(f"{head} {cell}" for head, cell in pairs),
            "; ".join(f"{head}: {cell}" for head, cell in pairs),
            "\n".join(f"{head}\n{cell}" for head, cell in pairs),
            f"{' '.join(heads)} {row}",
            f"Line ID {' '.join(heads)} 1 {row} 2 N/A N/A N/A",
            "Member #1 1 " + " ".join(f"{head} {cell}" for head, cell in pairs),
        ):
            assert without_sub_headings(text) == text


def test_each_mark_is_kept_once():
    text = "Identity Could not be found Function N/A Business address N/A"
    assert without_sub_headings(text) == "Could not be found\nN/A"


def test_long_text_is_read_in_bounded_time():
    units = ("Identity N/A ", "Member #1 ", f"{NOT_FOUND} ", "Identity ", "N/A, as ", "Unknown at present ", "[")
    for unit in (*units, "TBD, Member #1 ", "[\u25cf] (person) ", "TBD, ", "N/A (White paper ", "N/A as noch "):
        started = time.process_time()
        without_sub_headings(f"Identity {unit * (60_000 // len(unit))} x")
        assert time.process_time() - started < 5, unit
    started = time.process_time()
    without_sub_headings(f"Line ID{' ' * 60_000}x")
    assert time.process_time() - started < 5


def _report(tmp_path: Path, rows: dict[str, str]):
    regime = WhitepaperType.OTHER
    # The loader takes a file for the numbered-field layout from five fields on.
    rows = {"D.1": "Meadow (fictional)", "D.2": "Meadow Token", "D.4": "A synthetic project.", "H.1": "Example"} | rows
    names = FIELD_NAMES[regime]
    cells = "".join(
        f"<tr><td>{number}</td><td>{names[number]}</td><td>{text}</td></tr>" for number, text in sorted(rows.items())
    )
    path = tmp_path / "draft.xhtml"
    path.write_text(f"<html><body><table>{cells}</table></body></html>", encoding="utf-8")
    whitepaper = load_whitepaper(path, regime)
    return whitepaper, {finding.rule.rule_id: finding for finding in lint_whitepaper(whitepaper).findings}


def _persons(answer: str) -> str:
    return "".join(f"<p>{heading}</p><p>{answer}</p>" for heading in ("Identity", "Business address", "Function"))


@pytest.mark.parametrize(
    ("answer", "says"),
    [
        (NOT_FOUND, "says that the information is not known"),
        ("Could not be found.", "says that the information is not known"),
        ("N/A", "is marked not applicable"),
        ("TBD", "holds only a placeholder"),
        ("", "is empty"),
    ],
)
def test_the_point_rule_reads_the_marks_under_the_sub_headings(tmp_path: Path, answer: str, says: str):
    _, findings = _report(tmp_path, {"A.1": "Meadow Labs GmbH (fictional)", "A.12": _persons(answer)})
    finding = findings["ANNEX_I.A.P8"]
    assert finding.status != "pass"
    assert any(issue.startswith("Field A.12 ") and says in issue for issue in finding.issues), finding.issues


def test_the_point_rule_reviews_an_open_sub_heading_beside_an_answer(tmp_path: Path):
    row = f"<p>Identity</p><p>Alex Example</p><p>Business address</p><p>{NOT_FOUND}</p><p>Function</p><p>Director</p>"
    _, findings = _report(tmp_path, {"A.12": row})
    finding = findings["ANNEX_I.A.P8"]
    assert finding.status == "review"
    assert any("Business address" in issue and "without an answer" in issue for issue in finding.issues)


def test_the_point_rule_passes_when_every_required_sub_heading_answers(tmp_path: Path):
    row = "<p>Identity</p><p>Alex Example</p><p>Business address</p><p>1 Example Street</p><p>Function</p><p>Director</p>"
    _, findings = _report(tmp_path, {"A.12": row})
    assert findings["ANNEX_I.A.P8"].status == "pass"


@pytest.mark.parametrize("cell", ["", "N/A", NOT_FOUND])
def test_an_address_without_an_answer_is_reported(tmp_path: Path, cell: str):
    # The loader takes "Registered address", the first sub-heading, as the label of the field.
    row = "".join(f"<p>{heading}</p><p>{cell}</p>" for heading in ("Registered address", "Country", "Sub-division"))
    _, findings = _report(tmp_path, {"A.3": row, "A.4": "1 Example Street, Valletta", "A.6": "N/A"})
    issues = findings["ANNEX_I.A.P3"].issues
    assert findings["ANNEX_I.A.P3"].status == "review"
    assert any(issue.startswith("Field A.3 ") for issue in issues), issues


@pytest.mark.parametrize("answer", [NOT_FOUND, "N/A"])
def test_a_part_does_not_pass_on_its_sub_headings(tmp_path: Path, answer: str):
    # "address" is a review term of the Part rule: the sub-heading "Business address" gave it.
    rows = {number: answer for number in ("B.2", "B.3", "B.4")} | {"B.1": "true", "B.10": _persons(answer)}
    whitepaper, findings = _report(tmp_path, rows)
    assert "address" not in whitepaper.section("issuer").casefold()
    assert findings["ANNEX_I.B"].status != "pass"


def test_a_typed_field_is_reported_once(tmp_path: Path):
    # E.3 has a data type, so ITS.FIELD_FORMATS reports it and its point rule does not repeat it.
    parts = "".join(f"<p>Target expressed in {unit}</p><p>Unknown</p>" for unit in ("currency", "units"))
    _, findings = _report(tmp_path, {"E.1": "OTPC", "E.3": parts})
    named = [
        issue for finding in findings.values() for issue in finding.issues if issue.startswith("Field E.3 (")
    ]
    assert len(named) == 1, named


def test_a_placeholder_beside_not_applicable_leaves_the_field_open(tmp_path: Path):
    # Read as "N/A", field C.1 would relieve the other fields of Part C.
    rows = {number: "N/A" for number in FIELD_NAMES[WhitepaperType.OTHER] if number.startswith("C.")}
    parts = "<p>Name</p><p>TBD</p><p>Registered address</p><p>N/A</p><p>Country</p><p>N/A</p>"
    _, findings = _report(tmp_path, rows | {"C.1": parts})
    _, bare = _report(tmp_path, rows | {"C.1": "TBD"})
    for rule_id in ("ANNEX_I.C.P1", "ANNEX_I.C.P2", "ANNEX_I.C.P3"):
        assert (findings[rule_id].status, findings[rule_id].issues) == (bare[rule_id].status, bare[rule_id].issues)
    assert findings["ANNEX_I.C.P2"].status != "pass"


def test_a_german_open_sub_heading_goes_to_review(tmp_path: Path):
    row = "<p>Identität</p><p>Alex Example</p><p>Geschäftsanschrift</p><p>Unbekannt</p><p>Funktion</p><p>Mitglied</p>"
    path_rows = {"A.1": "Meadow Labs GmbH (fiktiv)", "A.12": row}
    _, findings = _report(tmp_path, path_rows)
    finding = findings["ANNEX_I.A.P8"]
    assert finding.status == "review"
    assert any("Geschäftsanschrift" in issue or "Business address" in issue for issue in finding.issues)
