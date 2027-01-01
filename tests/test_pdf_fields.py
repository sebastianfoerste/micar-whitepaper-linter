"""PDF white papers that print the field numbers of Implementing Regulation (EU) 2024/2984 (pdf_fields.py).

Every paper here is made up from the template's own field names and fictional answers.
"""

from __future__ import annotations

import textwrap
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from test_declared_type import _pdf_with_hidden
from test_heading_detection import _write_pdf
from test_not_approved_statement import CHARACTER_CASES, CHARACTER_IDS, CHARACTERS
from test_statutory_terms import OMISSION_CLAUSES, STATEMENT_WITHOUT_OMISSION, TITLES

from micar_linter.document import TextLine, parse_pdf
from micar_linter.linter import lint_whitepaper
from micar_linter.numbered_fields import NumberedField
from micar_linter.pdf_fields import (
    _labelled,
    is_field_layout,
    read_pdf,
    read_pdf_fields,
    table_regime,
    text_outside_fields,
)
from micar_linter.portfolio import build_portfolio_report
from micar_linter.template_fields import FIELD_NAMES
from micar_linter.template_types import SUSTAINABILITY_FIELDS
from micar_linter.whitepaper import PDF_FIELDS_NOTE, WhitepaperType, _load_json, load_whitepaper

OTHER, ART, EMT = WhitepaperType.OTHER, WhitepaperType.ART, WhitepaperType.EMT
STATEMENT = (
    "This crypto-asset white paper has not been approved by any competent authority in any Member State of "
    "the European Union. The offeror of the crypto-asset is solely responsible for the content of this "
    "crypto-asset white paper."
)
LOSS = (
    "The crypto-asset referred to in this white paper may lose its value in part or in full, may not always be "
    "transferable and may not be liquid."
)
NOT_COVERED = (
    "The crypto-asset referred to in this white paper is not covered by the investor compensation schemes "
    "under Directive 97/9/EC of the European Parliament and of the Council. It is not covered by the deposit "
    "guarantee schemes under Directive 2014/49/EU of the European Parliament and of the Council."
)
ANSWERS = {
    "01": "2026-03-02",
    "02": STATEMENT,
    "04": LOSS,
    "05": "false",
    "06": NOT_COVERED,
    "A.1": "Quillmoor Demo Labs GmbH",
    "A.6": "Not applicable",
    "F.12": "English",
}
PART_TITLES = {
    "A": "Part A - Information about the offeror or the person seeking admission to trading",
    "B": "Part B - Information about the issuer, if different from the offeror",
    "C": "Part C - Information about the operator of the trading platform",
    "D": "Part D - Information about the crypto-asset project",
    "E": "Part E - Information about the offer to the public of crypto-assets",
    "F": "Part F - Information about the crypto-assets",
    "G": "Part G - Information on the rights and obligations attached to the crypto-assets",
    "H": "Part H - Information on the underlying technology",
    "I": "Part I - Information on risks",
    "J": "Part J - Information on the sustainability indicators",
}


def _filler(number: str) -> str:
    """An answer of its own for each field, without a digit."""
    code = "".join("bcdfghjklm"[int(letter)] if letter.isdigit() else letter for letter in number)
    return f"Quillmoor writes {code.replace('.', '')} for this test alone"


def _paper(regime: WhitepaperType = OTHER, **changes: str | None) -> list[tuple[str, str, str]]:
    """The fields of a table as (number, name, answer). changes gives other answers by number, with "_" for the
    full stop; None leaves the field out."""
    answers = {**ANSWERS, **{number.replace("_", ".").strip("n"): text for number, text in changes.items()}}
    fields = []
    for number, name in FIELD_NAMES[regime].items():
        if number in ("00", "I.00"):
            continue
        answer = answers.get(number, _filler(number))
        if answer is not None:
            fields.append((number, name, answer))
    return fields


def _lines(fields: list[tuple[str, str, str]], label_width: int = 200, own_line: bool = False) -> list[str]:
    """The text lines of a paper: each part under its title, each field name wrapped at label_width, its number
    on the line of the name or on a line of its own, and its answer below."""
    lines, part = [], None
    for number, name, answer in fields:
        letter = number.split(".")[0]
        if "." in number and not number.startswith("I.0") and letter != part:
            part = letter
            if letter in PART_TITLES:
                lines.append(PART_TITLES[letter])
        label = textwrap.wrap(name, label_width)
        lines += [number, *label] if own_line else [f"{number} {label[0]}", *label[1:]]
        lines += textwrap.wrap(answer, 90)
    return lines


def _read(lines: list[str], per_page: int | None = None) -> dict[str, tuple[str, str]]:
    text = [TextLine(line, index // per_page if per_page else 0) for index, line in enumerate(lines)]
    return _by_number(read_pdf_fields(text))


def _by_number(fields: list[NumberedField]) -> dict[str, tuple[str, str]]:
    """The label, without the case and the apostrophe in which the three tables differ, and the answer."""
    return {field.field_id: (_level(field.label), field.content) for field in fields}


def _level(name: str) -> str:
    return name.casefold().replace("\u2019", "").replace("'", "")


def _expected(fields: list[tuple[str, str, str]]) -> dict[str, tuple[str, str]]:
    return {
        number.removeprefix("I.") if number.startswith("I.0") else number: (_level(name), answer)
        for number, name, answer in fields
    }


def _pdf(path: Path, lines: list[str], per_page: int = 50) -> Path:
    blocks: list[tuple[str, str]] = []
    for index, line in enumerate(lines):
        if index and index % per_page == 0:
            blocks.append(("page", ""))
        blocks.append(("line", line))
    return _write_pdf(path, blocks)


def _statuses(path: Path, regime: WhitepaperType | None = OTHER) -> dict[str, str]:
    report = lint_whitepaper(load_whitepaper(path, regime))
    return {finding.rule.rule_id: finding.status for finding in report.findings}


@pytest.mark.parametrize("regime", list(WhitepaperType))
@pytest.mark.parametrize("own_line", [False, True])
@pytest.mark.parametrize("label_width", [18, 30, 200])
def test_every_field_is_read_with_its_name_and_answer(regime, own_line: bool, label_width: int):
    fields = _paper(regime)
    read = _read(_lines(fields, label_width, own_line))
    assert read == _expected(fields)


def test_the_table_and_the_layout_are_recognised():
    for regime in WhitepaperType:
        fields = read_pdf_fields([TextLine(line, 0) for line in _lines(_paper(regime))])
        assert is_field_layout(fields, regime)
        assert table_regime(fields) is regime
    few = read_pdf_fields([TextLine(line, 0) for line in _lines(_paper()[:20])])
    assert not is_field_layout(few, OTHER)
    # Three statements that cite the Article of their regime show the table too.
    assert table_regime(few) is OTHER
    assert table_regime([field for field in few if field.field_id not in ("02", "03", "04", "05")]) is None  # two


def _numbered_as(style: str) -> list[str]:
    lines = []
    for number, name, answer in _paper():
        part, _, digits = number.rpartition(".")
        printed = {
            "no zero": number.lstrip("0"),
            "zero": f"{part}.{int(digits):02d}" if part else number,
            "no full stop": f"{part}{digits}." if part else number,
            "space": f"{part}. {digits}" if part else number,
            "full stop after": f"{number}.",
            "dash": f"{number} -",
        }[style]
        lines += [f"{printed} {name}", answer]
    return lines


@pytest.mark.parametrize("style", ["no zero", "zero", "no full stop", "space", "full stop after", "dash"])
def test_the_ways_authors_print_a_field_number(style: str):
    assert _read(_numbered_as(style)) == _expected(_paper())


def test_joined_and_damaged_letters_of_a_font():
    lines = [
        line.replace("fi", "\ufb01").replace("offer", "o\ue0f0er").replace("Offer", "O\ue0f0er")
        for line in _lines(_paper())
    ]
    read = _read(lines)
    assert read["01"] == ("date of notification", "2026-03-02")
    assert read["B.2"][1] == _filler("B.2")
    assert all(label for label, _ in read.values())


def test_a_table_of_contents_adds_no_answer():
    fields = _paper()
    leaders = [f"{number} {name} ........................ {7 + i // 9}" for i, (number, name, _) in enumerate(fields)]
    bare = [f"{number} {name} {7 + i // 9}" for i, (number, name, _) in enumerate(fields)]
    for contents in (leaders, bare):
        assert _read([*contents, *_lines(fields)]) == _expected(fields)


def test_page_headers_and_footers_are_left_out_and_answers_at_the_edge_of_a_page_stay():
    fields = [(number, name, "N/A" if number[0] in "BC" else answer) for number, name, answer in _paper()]
    body = _lines(fields)
    lines: list[TextLine] = []
    pages = [body[start : start + 12] for start in range(0, len(body), 12)]
    for page, texts in enumerate(pages):
        framed = ["Quillmoor Demo Token - white paper", *texts, f"Page {page + 1} of {len(pages)}", str(page + 1)]
        lines += [TextLine(text, page) for text in framed]
    assert _by_number(read_pdf_fields(lines)) == _expected(fields)


def test_a_field_number_in_the_text_opens_no_field():
    answer = "See the rights in\nF.4 and\nB.2 above, and\nA.12 of the annex"
    lines = _lines(_paper())
    at = lines.index(_filler("H.3"))
    read = _read([*lines[: at + 1], *answer.split("\n"), *lines[at + 1 :]])
    assert read["H.3"][1] == f"{_filler('H.3')} See the rights in F.4 and B.2 above, and A.12 of the annex"
    assert {key: value for key, value in read.items() if key != "H.3"} == {
        key: value for key, value in _expected(_paper()).items() if key != "H.3"
    }


def test_answers_that_are_numbers_or_start_with_one():
    fields = _paper(A_10="10", E_8="10 EUR", F_4="OTHR", E_12="100000000")
    read = _read(_lines(fields))
    assert read == _expected(fields)


def test_a_number_broken_after_its_first_digit_is_read_with_the_next_line():
    lines = []
    for number, name, answer in _paper():
        digits = number.rpartition(".")[2]
        broken = (len(digits) == 2 and digits != "10") or number == "10"
        lines += [number[:-1], f"{number[-1]} {name}", answer] if broken else [f"{number} {name}", answer]
    assert _read(lines) == _expected(_paper())


def test_an_extra_row_shifts_the_numbers_after_it():
    fields = _paper()
    at = next(i for i, (number, _, _) in enumerate(fields) if number == "F.12")
    shifted = [*fields[:at], ("F.12", "Identifier of operator of the trading platform", "Not applicable")]
    for number, name, answer in fields[at:]:
        part, digits = number.split(".")
        shifted.append((f"F.{int(digits) + 1}" if part == "F" else number, name, answer))
    read = _read(_lines(shifted))
    assert read["F.12"] == ("identifier of operator of the trading platform", "Not applicable")
    assert read["F.13"] == (FIELD_NAMES[OTHER]["F.12"].casefold(), "English")


def test_an_unanswered_field_that_the_columns_run_through_counts_as_unanswered():
    lines = _lines(_paper())
    at = lines.index(f"B.8 {FIELD_NAMES[OTHER]['B.8']}")
    lines[at : at + 2] = ["B.8 Another identifier", "Not applicable.", "required pursuant to applicable national law"]
    label, answer = _read(lines)["B.8"]
    assert answer == "Not applicable."
    assert label == "another identifier required pursuant to applicable national law"


def test_a_field_ends_at_a_page_that_could_not_be_read():
    lines = [TextLine(text, index // 20) for index, text in enumerate(_lines(_paper()))]
    kept = [line for line in lines if line.page != 5]
    last = next(field for field in read_pdf_fields(kept, [5]) if _last_before(lines, 5) == field.field_id)
    joined = next(field for field in read_pdf_fields(kept) if field.field_id == last.field_id)
    assert joined.content.startswith(last.content)


def _last_before(lines: list[TextLine], page: int) -> str:
    fields = read_pdf_fields([line for line in lines if (line.page or 0) < page])
    return fields[-1].field_id


def test_a_pdf_takes_its_sections_from_the_fields(tmp_path: Path):
    path = _pdf(tmp_path / "quillmoor.pdf", _lines(_paper(), label_width=24, own_line=True))
    whitepaper = load_whitepaper(path, OTHER)
    assert PDF_FIELDS_NOTE in whitepaper.metadata["extraction_notes"]
    assert whitepaper.sections["notification_date"] == "Date of notification: 2026-03-02"
    assert whitepaper.sections["not_approved_statement"].endswith(STATEMENT)
    for text in (LOSS, NOT_COVERED):
        assert text in whitepaper.sections["risk_warning"]
    assert FIELD_NAMES[OTHER]["A.12"] not in whitepaper.sections["management_statement"]
    statuses = _statuses(path)
    for rule_id in (
        "COMMON.RISK_WARNING",
        "COMMON.NOTIFICATION_DATE",
        "ITS.NOTIFICATION_DATE_FORMAT",
        "COMMON.LANGUAGE",
        "ANNEX_I.NOT_APPROVED_STATEMENT",
    ):
        assert statuses[rule_id] == "pass", rule_id


@pytest.mark.parametrize(
    ("number", "answer", "rule_id", "status"),
    [
        ("n04", "The token is a good investment.", "COMMON.RISK_WARNING", "review"),
        ("n06", None, "COMMON.RISK_WARNING", "review"),
        ("n01", "TBD", "COMMON.NOTIFICATION_DATE", "missing"),
        ("n01", None, "COMMON.NOTIFICATION_DATE", "missing"),
        ("F_12", "TBD", "COMMON.LANGUAGE", "missing"),
        ("n02", "The authority approved this white paper.", "ANNEX_I.NOT_APPROVED_STATEMENT", "review"),
    ],
)
def test_a_gap_in_a_numbered_pdf_stays_open(tmp_path: Path, number, answer, rule_id: str, status: str):
    path = _pdf(tmp_path / "quillmoor.pdf", _lines(_paper(**{number: answer})))
    assert _statuses(path)[rule_id] == status


@pytest.mark.parametrize("marker", ["N/A", "Not applicable.", "n.a."])
def test_a_part_answered_not_applicable_does_not_pass(tmp_path: Path, marker: str):
    fields = [(number, name, marker if number.startswith("A.") else answer) for number, name, answer in _paper()]
    path = _pdf(tmp_path / "quillmoor.pdf", _lines(fields))
    whitepaper = load_whitepaper(path, OTHER)
    assert set(whitepaper.sections["offeror"].split()) == {"N/A"}
    assert _statuses(path)["ANNEX_I.A"] == "review"


def test_a_part_printed_without_numbers_keeps_the_text_under_its_title(tmp_path: Path):
    fields = [field for field in _paper() if not field[0].startswith("B.")]
    lines = _lines(fields)
    at = lines.index(PART_TITLES["C"])
    lines[at:at] = [PART_TITLES["B"], "This part does not apply: the issuer is the offeror of the token."]
    whitepaper = load_whitepaper(_pdf(tmp_path / "quillmoor.pdf", lines), OTHER)
    assert "the issuer is the offeror of the token" in whitepaper.sections["issuer"]
    note = next(note for note in whitepaper.metadata["extraction_notes"] if "No numbered field was read" in note)
    assert "issuer" in note


def test_a_pdf_without_a_stated_type_takes_that_of_the_table_it_prints(tmp_path: Path):
    wording = "Quillmoor also describes its reserve of assets and an asset-referenced token of another issuer."
    for regime in WhitepaperType:
        fields = _paper(regime, D_1=wording, F_4="Not stated", B_7="Not stated", B_4="Not stated")
        whitepaper = load_whitepaper(_pdf(tmp_path / f"{regime.value}.pdf", _lines(fields)))
        assert whitepaper.type is regime
        notes = [note for note in whitepaper.metadata["extraction_notes"] if note.startswith("No regime was stated")]
        assert len(notes) == 1 and f"({regime.value})" in notes[0]
    stated = load_whitepaper(tmp_path / "other.pdf", ART)
    assert stated.type is ART


def test_a_declared_type_comes_before_the_table(tmp_path: Path):
    path = _pdf(tmp_path / "quillmoor.pdf", _lines(_paper(F_4="OTHR")))
    whitepaper = load_whitepaper(path)
    assert whitepaper.type is OTHER
    assert not any(note.startswith("No regime was stated") for note in whitepaper.metadata["extraction_notes"])


def test_field_level_checks_do_not_run_on_a_pdf_and_the_note_says_why(tmp_path: Path):
    report = lint_whitepaper(load_whitepaper(_pdf(tmp_path / "quillmoor.pdf", _lines(_paper())), OTHER))
    assert report.not_run
    assert not {rule.rule_id for rule in report.not_run} & {finding.rule.rule_id for finding in report.findings}
    note = next(warning for warning in report.warnings if "did not run" in warning)
    assert "This draft prints field numbers" in note
    assert "has no field numbers" not in note


def test_a_pdf_without_field_numbers_is_read_by_its_headings(tmp_path: Path):
    lines = ["Summary", "Quillmoor is a fictional token.", "Risks", "The token can lose its value. See A.1 and B.2."]
    whitepaper = load_whitepaper(_pdf(tmp_path / "quillmoor.pdf", lines), OTHER)
    assert "printed_field_numbers" not in whitepaper.metadata
    assert PDF_FIELDS_NOTE not in whitepaper.metadata["extraction_notes"]
    assert "lose its value" in whitepaper.sections["risks"]


def test_a_json_draft_cannot_claim_the_layout(tmp_path: Path):
    path = tmp_path / "draft.json"
    path.write_text('{"title": "T", "type": "other", "sections": {}, "printed_field_numbers": true}', "utf-8")
    assert "printed_field_numbers" not in _load_json(path).metadata


def test_crafted_lines_are_read_in_bounded_time():
    lines = _lines(_paper())
    crafted = {
        "a long paper": lines * 20,
        "numbers": ["A.1"] * 20_000,
        "names": ["A.1 Name"] * 20_000,
        "damaged names": ["A.12 Members of the managemxnt bodx"] * 5_000,
        "long line": ["A.1 " + "Name " * 60_000],
        "part titles": [PART_TITLES["A"]] * 20_000,
        "leaders": ["A.1 Name " + "." * 200_000] * 3,
        "dots before text": ["A.1 Name " + "." * 200_000 + " x"] * 3,
        "copies of a name": ["A.1 " + "Name " * 100_000],
        "statements": ["02"] * 20_000,
        "numbers pulled apart": ["F. 1 2"] * 10_000,
        "numbers broken": ["E.2", "0"] * 10_000,
        "damaged statements": ["04 " + FIELD_NAMES[OTHER]["04"].replace("a", "x")] * 1_000,
        "other names": ["C.3 lorem ipsum dolor sit amet"] * 5_000,
    }
    for name, texts in crafted.items():
        start = time.process_time()
        read_pdf_fields([TextLine(text, index // 50) for index, text in enumerate(texts)])
        assert time.process_time() - start < 5, name
    under_a_heading = {
        "names": ["Name"] * 20_000,
        "prose": [f"Quillmoor writes line {index} of a long text for this test." for index in range(3_000)],
        "titles": [PART_TITLES["C"]] * 20_000,
    }
    for name, texts in under_a_heading.items():
        start = time.process_time()
        text_outside_fields("\n".join(texts), texts)
        assert time.process_time() - start < 5, name


# A pass must rest on an answer, never on the names of fields: a table of contents, a second copy of the
# template, an answer that only declines, a blank field.


@pytest.mark.parametrize("entry", ["{} ........ {}", "{} {}", "{} p. {}", "{} ...... Page {}"])
def test_a_part_named_only_in_the_table_of_contents_does_not_pass(tmp_path: Path, entry: str):
    paper = _paper()
    contents = [entry.format(f"{number} {name}", 3 + index // 9) for index, (number, name, _) in enumerate(paper)]
    body = [field for field in paper if field[0][0] not in "ABEGH"]
    path = _pdf(tmp_path / "quillmoor.pdf", contents + _lines(body))
    statuses = _statuses(path)
    assert not {f"ANNEX_I.{part}" for part in "ABEGH" if statuses[f"ANNEX_I.{part}"] == "pass"}
    # The parts that the body holds are read as without the list.
    whole = _statuses(_pdf(tmp_path / "body.pdf", _lines(body)))
    assert {k: v for k, v in statuses.items() if k[-1] in "CDF"} == {
        k: v for k, v in whole.items() if k[-1] in "CDF"
    }


def test_a_run_of_zeros_is_no_table_of_contents():
    fields = [
        (number, name, "0" if number in ("S.10", "S.11", "S.12", "S.13", "S.14", "S.15") else f"{_filler(number)}")
        for number, name in (("A.1", "Name"), *((f"S.{n}", SUSTAINABILITY_FIELDS[f"S.{n}"][0]) for n in range(8, 17)))
    ]
    read = _read(_lines(fields))
    assert [read[f"S.{n}"][1] for n in range(10, 16)] == ["0"] * 6


@pytest.mark.parametrize(
    ("first", "second", "answer"),
    [
        ("N/A", "N/A", "N/A"),
        ("TBD", "N/A", "TBD"),
        ("TBD", "Not available", "TBD"),
        ("Unknown", "N/A", "Unknown"),
        ("N/A", "Not applicable, as the token is only admitted to trading", "N/A"),
    ],
)
def test_a_template_printed_twice_without_answers_does_not_pass(tmp_path: Path, first, second, answer):
    def copy(marker: str) -> list[str]:
        return _lines([(n, name, marker if "." in n else text) for n, name, text in _paper()])

    path = _pdf(tmp_path / "quillmoor.pdf", copy(first) + copy(second))
    assert _by_number(read_pdf_fields(parse_pdf(path).lines))["A.2"][1] == answer
    statuses = _statuses(path)
    assert not [f"ANNEX_I.{part}" for part in "ABCDEFGHIJ" if statuses[f"ANNEX_I.{part}"] == "pass"]


def test_two_answers_of_one_number_stay_apart():
    read = _read(["A.1 Name", "Quillmoor", "A.2 Legal form", "GmbH", "A.2 Legal form", "Company", "A.3 Registered address"])
    assert read["A.1"][1] == "Quillmoor"
    assert read["A.2"][1] == "GmbH; Company"
    # "Unknown" in front would make the whole read as not known.
    read = _read(["A.1 Name", "Quillmoor", "A.2 Legal form", "Unknown", "A.2 Legal form", "GmbH", "A.3 Registered address"])
    assert read["A.2"][1] == "GmbH; Unknown"


@pytest.mark.parametrize(
    "answer",
    [
        "Not applicable, as the token is only admitted to trading",
        "Not available",
        "Unknown",
        "Not available.",
        "No information could be identified in regards to this field",
    ],
)
def test_answers_that_only_decline_do_not_pass_on_the_field_names(tmp_path: Path, answer: str):
    declined = [(n, name, answer if n[0] in "ABCEG" else text) for n, name, text in _paper()]
    path = _pdf(tmp_path / "quillmoor.pdf", _lines(declined))
    statuses = _statuses(path)
    assert not [part for part in "ABCEG" if statuses[f"ANNEX_I.{part}"] == "pass"]
    whitepaper = load_whitepaper(path, OTHER)
    assert FIELD_NAMES[OTHER]["B.3"] not in whitepaper.sections["issuer"]
    assert answer in whitepaper.sections["issuer"]
    assert any(note.startswith("Part B: all") for note in whitepaper.metadata["extraction_notes"])


def test_a_longer_field_name_before_a_marker_is_no_answer():
    text = "Legal entity identifier of the operator of the trading platform Not applicable"
    assert _labelled("C.6", text)[1] == "Not applicable"


def test_columns_that_all_decline_are_no_answer(tmp_path: Path):
    address = "Registered addess N/A Country N/A Sub-division N/A"
    member = "Member #1 Not applicable. Identity Not applicable. Business address Not applicable. Function N/A"
    paper = [(n, name, "N/A" if n.startswith("B.") else text) for n, name, text in _paper()]
    given = {"B.1": "false", "B.4": address, "B.5": address, "B.10": f"{member} {member}"}
    path = _pdf(tmp_path / "quillmoor.pdf", _lines([(n, name, given.get(n, text)) for n, name, text in paper]))
    assert _statuses(path)["ANNEX_I.B"] == "review"
    answers = load_whitepaper(path, OTHER).sections["issuer"].split("\n")[1:]
    assert len(answers) == 11 and set(answers) == {"N/A"}
    # A column with a value answers the field.
    assert "Vera Quill" in _labelled("B.10", f"{FIELD_NAMES[OTHER]['B.10']} Identity Vera Quill Function N/A")[1]


@pytest.mark.parametrize("answer", ["", "N/A", None])
@pytest.mark.parametrize("contents", ["none", "names", "names and pages"])
def test_the_rest_of_a_longer_field_name_is_no_answer(tmp_path: Path, answer: str | None, contents: str):
    longer = {
        "B.2": "Name of the issuer",
        "B.3": "Legal form of the issuer",
        "B.4": "Registered address of the issuer",
        "B.5": "Head office of the issuer",
        "B.6": "Registration date of the issuer",
        "B.7": "Legal entity identifier of the issuer",
        "B.8": "Another identifier required pursuant to applicable national law of the issuer",
        "B.9": "Parent company of the issuer",
        "B.10": "Members of the management body of the issuer",
        "B.11": "Business activity of the issuer",
        "B.12": "Parent company business activity of the issuer",
    }
    paper = [(n, longer.get(n, name), text) for n, name, text in _paper()]
    listed = [f"{n} {name}" for n, name, _ in paper if "." in n]
    if contents == "names and pages":
        listed = [f"{entry} {3 + index // 9}" for index, entry in enumerate(listed)]
    front = [] if contents == "none" else listed

    def status(name: str, value: str | None) -> str:
        body = [(n, x, value if n.startswith("B.") and value != "own" else text) for n, x, text in paper]
        lines = front + _lines([field for field in body if field[2] is not None])
        return _statuses(_pdf(tmp_path / name, lines))["ANNEX_I.B"]

    assert status("open.pdf", answer) != "pass"
    assert status("own.pdf", "own") == "pass"
    assert _labelled("B.2", "Name of the issuer Quillmoor AG")[1].endswith("Quillmoor AG")


def test_blank_fields_do_not_take_the_text_of_their_neighbours(tmp_path: Path):
    paper = _paper(F_12="", F_17="Czech Republic, Austria", F_18="Poland")
    paper = [(n, name, "" if n.startswith("A.") else text) for n, name, text in paper]
    path = _pdf(tmp_path / "quillmoor.pdf", _lines(paper))
    statuses = _statuses(path)
    assert statuses["COMMON.LANGUAGE"] == statuses["ANNEX_I.A"] == "missing"
    notes = load_whitepaper(path, OTHER).metadata["extraction_notes"]
    note = next(note for note in notes if "no answer was read" in note)
    assert "language, offeror" in note
    assert not any(note.startswith("No numbered field was read") for note in notes)


@pytest.mark.parametrize("contents", ["none", "names", "names and pages"])
def test_a_part_that_the_paper_leaves_out_does_not_pass_on_other_text(tmp_path: Path, contents: str):
    # B.1 breaks after "... from offeror", so a line of its name reads as a heading of Part A.
    body = [field for field in _paper(B_4="Quill Street, Ferndale") if field[0].split(".")[0] != "A"]
    names = [name for number, name, _ in _paper() if "." in number]
    listed = {
        "none": [],
        "names": ["Information about the offeror", *names],
        "names and pages": ["Information about the offeror"]
        + [f"{name} {3 + index // 9}" for index, name in enumerate(names)],
    }
    lines = listed[contents] + _lines(body, label_width=33)
    whitepaper = load_whitepaper(_pdf(tmp_path / "quillmoor.pdf", lines), OTHER)
    assert _statuses(tmp_path / "quillmoor.pdf")["ANNEX_I.A"] != "pass"
    assert "Quill Street" not in whitepaper.sections.get("offeror", "")
    assert not {"Name", "Legal form", "Name 3"} & set(whitepaper.sections.get("offeror", "").splitlines())


def test_a_part_that_does_not_apply_is_read_under_its_title(tmp_path: Path):
    lines = _lines([field for field in _paper() if not field[0].startswith("C.")])
    at = lines.index(PART_TITLES["D"])
    title = ["Part C - Information about the operator of the trading platform in cases where it", "draws up the paper"]
    lines[at:at] = [*title, "Not applicable."]
    path = _pdf(tmp_path / "quillmoor.pdf", lines)
    assert load_whitepaper(path, OTHER).sections["trading_platform_operator"] == "Not applicable."
    assert _statuses(path)["ANNEX_I.C"] == "review"


ISSUER_ITEMS = [
    "The issuer is Quillmoor Issuance AG, a stock corporation that is not the offeror of the token",
    "Legal form: Aktiengesellschaft under the law of the fictional country of Ferndale",
    "Registered address of the issuer: Quill Street 1, Ferndale, with its head office there",
    "Legal entity identifier:",
    "Not applicable",
    "Parent company of the issuer: Quillmoor Holding AG, which holds all of its shares since 2020",
]


@pytest.mark.parametrize("again", [False, True])
def test_an_item_that_does_not_apply_leaves_the_rest_of_an_unnumbered_part(tmp_path: Path, again: bool):
    lines = _lines([field for field in _paper() if not field[0].startswith("B.")])
    at = lines.index(PART_TITLES["C"])
    # The title may stand again above the item, as in a page header.
    header = [PART_TITLES["B"]] if again else []
    lines[at:at] = [PART_TITLES["B"], *ISSUER_ITEMS[:4], *header, *ISSUER_ITEMS[4:]]
    path = _pdf(tmp_path / "quillmoor.pdf", lines)
    section = load_whitepaper(path, OTHER).sections["issuer"].splitlines()
    assert [line for line in ISSUER_ITEMS if line != "Not applicable"] == [
        line for line in section if line != "Not applicable"
    ]
    assert _statuses(path)["ANNEX_I.B"] == "pass"


def test_what_counts_as_a_part_that_does_not_apply():
    def declined(*under: str) -> dict[str, str]:
        texts = ["A.1 Name", "Quillmoor", PART_TITLES["B"], *under, PART_TITLES["C"], "Not applicable."]
        return read_pdf([TextLine(text, 0) for text in texts]).declined

    assert declined("Not applicable.") == {"B": "Not applicable.", "C": "Not applicable."}
    assert declined("or person seeking admission to trading", "-") == {"B": "-", "C": "Not applicable."}
    # The entry of a table of contents comes first, with its page number.
    assert declined("to trading 7", PART_TITLES["B"], "N/A")["B"] == "N/A"
    assert set(declined("Its address is Quill Street.", "Not applicable.")) == {"C"}
    assert set(declined("", "Its address is Quill Street.")) == {"C"}
    # A longer text is read under its heading, where nothing cuts it.
    assert set(declined("Not applicable to all.", *["Quillmoor writes more."] * 12)) == {"C"}


@pytest.mark.parametrize("title", ["Part H: Underlying technology", "INFORMATION ON THE UNDERLYING TECHNOLOGY"])
def test_a_part_in_own_words_does_not_run_into_the_part_before_it(tmp_path: Path, title: str):
    text = (
        "The distributed ledger of Quillmoor runs a protocol whose consensus mechanism is proof of stake. "
        "The holder keeps the rights that the law gives and may turn to the court that is competent. "
        "An audit of the technology was made by a fictional auditor, and the smart contract is public. "
        "The token follows a technical standard for transfer, and incentive mechanisms and fees apply."
    )
    fields = [(n, name, "" if n.startswith("G.") else x) for n, name, x in _paper() if not n.startswith("H.")]
    lines = _lines(fields)
    at = lines.index(PART_TITLES["I"])
    lines[at:at] = [title, *textwrap.wrap(text, 90)]
    path = _pdf(tmp_path / "quillmoor.pdf", lines)
    statuses = _statuses(path)
    assert (statuses["ANNEX_I.G"], statuses["ANNEX_I.H"]) == ("missing", "pass")
    # A sentence that cites a part, and a title of a part that the paper numbers, end no field.
    cited = ["Part H of this paper describes the ledger.", "Part H: see below"]
    paper = _lines(_paper())
    paper[paper.index(PART_TITLES["H"]) : paper.index(PART_TITLES["H"])] = cited
    answer = _read(paper)["G.19"][1]
    assert all(line in answer for line in cited)


def test_the_title_of_part_c_alone_does_not_pass(tmp_path: Path):
    title = (
        "Part C - Information about the operator of the trading platform in cases where it draws up the "
        "crypto-asset white paper and information about other persons drawing the crypto-asset white paper "
        "pursuant to Article 6(1), second subparagraph, of Regulation (EU) 2023/1114"
    )
    lines = _lines([field for field in _paper() if not field[0].startswith("C.")])
    at = lines.index(PART_TITLES["D"])
    lines[at:at] = textwrap.wrap(title, 50)
    assert _statuses(_pdf(tmp_path / "quillmoor.pdf", lines))["ANNEX_I.C"] == "missing"


def test_the_text_under_a_heading_leaves_out_what_fields_of_other_parts_hold(tmp_path: Path):
    fields = [field for field in _paper() if not field[0].startswith("B.")]
    lines = _lines(fields)
    at = lines.index("D.3 " + FIELD_NAMES[OTHER]["D.3"]) + 1
    long = "The registered address and the legal form of the issuer are those of the offeror."
    lines[at:at] = ["Information about the issuer", long, "Not applicable"]
    whitepaper = load_whitepaper(_pdf(tmp_path / "quillmoor.pdf", lines), OTHER)
    assert long not in whitepaper.sections.get("issuer", "")
    assert long in whitepaper.sections["project"]


def test_the_text_outside_the_fields_leaves_out_titles_and_lists_of_names():
    names = ["Name", "Legal form", "Registered address", "Head office", "Registration date"]
    kept = "The issuer is Quillmoor AG."
    pages = [f"{name} {4 + index}" for index, name in enumerate(names)]
    for left_out in (names, pages, [PART_TITLES["H"]], ["The issuer ........ 7"], ["A.1 Name", *names[1:]]):
        lines = [*left_out, kept]
        assert text_outside_fields("\n".join(lines), lines) == kept
    # Four names beside other text are no list of contents. Alone they are no answer either, and the names
    # above "N/A" stay a list.
    assert text_outside_fields("\n".join([*names[:4], kept]), [*names, kept]) == "\n".join([*names[:4], kept])
    assert text_outside_fields("\n".join(names[:4]), names) == ""
    broken = ["Legal", "form of the issuer 7 Registered address Head", "office 8"]
    assert text_outside_fields("\n".join(broken), broken) == ""
    unanswered = [line for name in names for line in (name, "N/A")]
    assert text_outside_fields("\n".join(unanswered), unanswered) == ""
    # A line that a field holds is left out, however its letters are joined.
    assert text_outside_fields("The \ufb01rst\nThe second", ["The first"]) == "The first"


def test_scraps_give_no_section_for_an_operator_that_the_table_does_not_have(tmp_path: Path):
    lines = _lines(_paper(EMT))
    at = lines.index("C.1 " + FIELD_NAMES[EMT]["C.1"]) + 1
    lines[at:at] = ["Operator of the trading platform", "program"]
    whitepaper = load_whitepaper(_pdf(tmp_path / "quillmoor.pdf", lines), EMT)
    assert "trading_platform_operator" not in whitepaper.sections


def test_a_heading_does_not_replace_the_safeguarding_text_of_the_fields(tmp_path: Path):
    text = (
        "The funds received are safeguarded in separate accounts at a credit institution and are insulated "
        "from the claims of other creditors in an insolvency of Quillmoor. " * 3
    )
    lines = _lines(_paper(EMT, D_1=text))
    at = next(index for index, line in enumerate(lines) if line.startswith("E.1 "))
    path = _pdf(tmp_path / "quillmoor.pdf", [*lines[:at], "Quillmoor ends here.", "Safeguarding", "See field D.1.", *lines[at:]])
    whitepaper = load_whitepaper(path, EMT)
    assert "separate accounts" in whitepaper.sections["safeguarding"]
    assert not any("No numbered field was read" in note for note in whitepaper.metadata["extraction_notes"])


def test_the_note_on_headings_names_only_sections_that_a_check_reads(tmp_path: Path):
    lines = [*_lines(_paper()), "Marketing of the token", "Reserve of assets", "Quillmoor holds none."]
    notes = load_whitepaper(_pdf(tmp_path / "quillmoor.pdf", lines), OTHER).metadata["extraction_notes"]
    assert not any("No numbered field was read" in note for note in notes)


# Leading statements printed with their number alone.


def _statement_lines(date: str) -> list[str]:
    management = (
        "This crypto-asset white paper complies with Title II of Regulation (EU) 2023/1114 and, to the best of "
        "the knowledge of the management body, the information presented is fair, clear and not misleading."
    )
    texts = {"02": STATEMENT, "03": management, "04": LOSS, "05": "false", "06": NOT_COVERED, "07": "Warning"}
    lines = ["01 Date of notification", date]
    for number, text in texts.items():
        lines += textwrap.wrap(f"{number} {text}", 90)
    return [*lines, "08 Quillmoor was first described on 2026-04-01."]


def test_statements_printed_with_their_number_alone_are_read(tmp_path: Path):
    body = _lines([field for field in _paper() if "." in field[0]])
    path = _pdf(tmp_path / "quillmoor.pdf", _statement_lines("Not applicable") + body)
    statuses = _statuses(path)
    assert statuses["COMMON.RISK_WARNING"] == statuses["ANNEX_I.NOT_APPROVED_STATEMENT"] == "pass"
    # The date in field 08 is not the date of notification.
    assert statuses["COMMON.NOTIFICATION_DATE"] != "pass"
    assert statuses["ITS.NOTIFICATION_DATE_FORMAT"] != "pass"


@pytest.mark.parametrize("regime", [ART, EMT])
@pytest.mark.parametrize("style", ["I.0{}", "I.{}", "0{}"])
def test_statements_of_tables_3_and_4_printed_with_their_number_alone_are_read(tmp_path: Path, regime, style: str):
    # The warnings stand in field I.02 of Table 3 and in field I.04 of Table 4.
    warnings = {"I_02" if regime is ART else "I_04": f"{LOSS} {NOT_COVERED}"}
    paper = _paper(regime, I_01="Not applicable", **warnings)
    after = "The token was first described on 2026-04-01."
    lines = [f"I.01 {FIELD_NAMES[regime]['I.01']}", "Not applicable"]
    for number, _, answer in paper:
        if number.startswith("I.0") and number != "I.01":
            lines += textwrap.wrap(f"{style.format(number[-1])} {answer}", 90)
    lines += _lines([field for field in paper if not field[0].startswith("I.0")])
    alone = _statuses(_pdf(tmp_path / "alone.pdf", [*lines, after]), regime)
    named = _statuses(_pdf(tmp_path / "named.pdf", [*_lines(paper), after]), regime)
    assert alone == named
    assert alone["COMMON.RISK_WARNING"] == "pass"
    assert alone["COMMON.NOTIFICATION_DATE"] == alone["COMMON.MANAGEMENT_STATEMENT"] == "review"


@pytest.mark.parametrize("style", ["I.0{}", "I.{}", "0{}"])
def test_every_leading_field_with_its_number_alone_opens(style: str):
    words = {"02": "two", "03": "three", "04": "four", "05": "five", "06": "six", "07": "seven", "08": "eight"}
    alone = [line for number, word in words.items() for line in (style.format(number[-1]), word)]
    read = _read(["I.01 Date of notification", "2026-03-02", *alone, "A.1 Name", "Quillmoor"])
    assert {number: answer for number, (_, answer) in read.items() if number in words} == words
    # Without field 07 before it, "I.8" is a number of the author's own.
    assert "08" not in _read(["I.1 Quillmoor", "I.8 text", "A.1 Name", "Quillmoor"])


@pytest.mark.parametrize("number", ["01.", "1."])
def test_a_date_in_the_papers_own_list_of_statements_is_no_date_of_notification(tmp_path: Path, number: str):
    own = [
        *(f"{number} Statement on the authority", *textwrap.wrap(STATEMENT, 90)),
        *("2. Statement on the losses", *textwrap.wrap(LOSS, 90)),
        "3. Quillmoor was first described on 2026-04-01.",
    ]
    body = _lines([field for field in _paper() if "." in field[0]])
    path = _pdf(tmp_path / "quillmoor.pdf", ["01 Date of notification", *own, *body])
    assert _statuses(path)["COMMON.NOTIFICATION_DATE"] != "pass"
    assert _statuses(path)["ITS.NOTIFICATION_DATE_FORMAT"] != "pass"


def test_the_statement_on_the_first_page_counts_beside_field_02(tmp_path: Path):
    own_words = "No authority of a Member State has approved this paper, for which Quillmoor alone answers."
    fields = _lines(_paper(n02=own_words))
    alone = _pdf(tmp_path / "alone.pdf", fields)
    both = _pdf(tmp_path / "both.pdf", ["Quillmoor white paper", *textwrap.wrap(STATEMENT, 90), *fields])
    assert _statuses(alone)["ANNEX_I.NOT_APPROVED_STATEMENT"] == "review"
    assert _statuses(both)["ANNEX_I.NOT_APPROVED_STATEMENT"] == "pass"
    section = load_whitepaper(both, OTHER).sections["not_approved_statement"]
    assert own_words in " ".join(section.split())


@pytest.mark.parametrize(("answer", "status"), [("", "pass"), ("N/A", "pass"), ("TBD", "review")])
def test_the_statement_on_the_first_page_counts_where_field_02_gives_none(tmp_path: Path, answer: str, status: str):
    fields = _lines(_paper(n02=answer))
    path = _pdf(tmp_path / "quillmoor.pdf", ["Quillmoor white paper", *textwrap.wrap(STATEMENT, 90), *fields])
    assert _statuses(path)["ANNEX_I.NOT_APPROVED_STATEMENT"] == status
    without = _pdf(tmp_path / "without.pdf", ["Quillmoor white paper", *fields])
    assert _statuses(without)["ANNEX_I.NOT_APPROVED_STATEMENT"] != "pass"


def test_the_statement_below_the_date_on_the_cover_counts(tmp_path: Path):
    own_words = "No authority of a Member State has approved this paper, for which Quillmoor alone answers."
    cover = ["Quillmoor white paper", "Date of notification: 2026-03-02", "Purpose: Seeking admission to trading."]
    lines = [*cover, *textwrap.wrap(STATEMENT, 90), *_lines(_paper(n01=None, n02=own_words))]
    path = _pdf(tmp_path / "quillmoor.pdf", lines)
    statuses = _statuses(path)
    assert statuses["ANNEX_I.NOT_APPROVED_STATEMENT"] == statuses["COMMON.NOTIFICATION_DATE"] == "pass"


@pytest.mark.parametrize("date", ["02 March 2026", "02. M\u00e4rz 2026", "02.03.2026", "02/03/2026"])
def test_a_date_is_no_field_number(date: str):
    read = _read(["01 Date of notification", date, "02 " + FIELD_NAMES[OTHER]["02"], STATEMENT, "A.1 Name", "Quillmoor"])
    assert read["01"][1] == date
    assert read["02"][1] == STATEMENT


def test_a_list_of_the_papers_own_opens_no_statement():
    own = ["01. Statement on the authority", "The authority approved nothing.", "02. Statement on the summary", "Read it."]
    read = _read(["01 Date of notification", "2026-03-02", *own, "A.1 Name", "Quillmoor"])
    assert list(read) == ["01", "A.1"]


def test_a_part_out_of_its_place_opens_after_its_title():
    # The text of a PDF may hold a part after a later one: its title shows that D.1 is no citation.
    lines = ["A.1 Name", "Quillmoor", PART_TITLES["D"], "D.1 " + FIELD_NAMES[OTHER]["D.1"], "Ferndale"]
    read = _read([*lines, PART_TITLES["B"], "B.2 Name", "Quillmoor AG", "B.3 Legal form", "AG"])
    assert read["A.1"][1] == "Quillmoor"
    assert read["D.1"][1] == "Ferndale"
    assert read["B.2"][1] == "Quillmoor AG"


def test_the_first_field_of_a_part_opens_after_its_title():
    lines = ["A.1 Name", "Quillmoor", "Part H: Underlying technology", "H.1 The ledger", "Proof of stake", "H.2 The rules"]
    assert _read(lines)["H.1"][1] == "The ledger Proof of stake"
    without = [line for line in lines if not line.startswith("Part H")]
    assert "H.1" not in _read(without)


# Answers that the name of the field, the edge of a page or the title of a part would take.


@pytest.mark.parametrize(
    ("number", "text", "answer"),
    [
        ("F.12", "Language or languages of the English. crypto-asset white paper", "English."),
        ("S.6", "Beginning of the period to which the disclosure relates 2024-05-28", "2024-05-28"),
        ("B.8", "Starting date of offer to the 2024-07-01 public or admission to trading", "2024-07-01"),
        ("F.5", "Type of submission New", "New"),
        ("C.3", "Trading Platforms Not applicable", "Not applicable"),
        ("B.10", "Any other services No provided by the issuer", "No"),
        ("G.14", "Token value protection False schemes", "False"),
        ("A.10", "Response time (Days) Response time: 7 days.", "Response time: 7 days."),
        ("A.16", "Conflicts of Interest Disclosure No conflict of interest detected.", "No conflict of interest"),
    ],
)
def test_the_name_of_a_field_takes_no_word_of_its_answer(number: str, text: str, answer: str):
    label, read = _labelled(number, text)
    assert label
    assert read.startswith(answer)


def test_an_answer_that_repeats_at_the_edge_of_pages_stays():
    reason = "Not applicable, as this paper supports the admission to trading and not"
    lines = []
    for index, number in enumerate(["E.8", "E.9", "E.10", "E.12", "E.13", "E.14"]):
        lines += [TextLine(f"{number} {FIELD_NAMES[OTHER][number]}", index), TextLine(reason, index)]
        lines += [TextLine("an offer to the public.", index), TextLine("Quillmoor white paper", index)]
    read = _by_number(read_pdf_fields(lines))
    assert {answer for _, answer in read.values()} == {f"{reason} an offer to the public."}


def test_a_date_that_repeats_on_one_page_is_no_page_number():
    pages = [TextLine(text, 2026) for text in ("D.1 " + FIELD_NAMES[OTHER]["D.1"], "2026", "2026", "2026")]
    assert _by_number(read_pdf_fields(pages))["D.1"][1] == "2026 2026 2026"


def test_a_field_name_that_wraps_at_the_edge_of_pages_stays():
    lines = []
    for index, number in enumerate(["01", "02", "03", "04", "05", "06"]):
        name = FIELD_NAMES[OTHER][number]
        head, _, tail = name.partition(" of Regulation")
        lines += [TextLine(f"{number} {head}", index)] + ([TextLine("of Regulation" + tail, index)] if tail else [])
        lines += [TextLine(_filler(number), index)]
    assert list(_by_number(read_pdf_fields(lines))) == ["01", "02", "03", "04", "05", "06"]


@pytest.mark.parametrize(
    "title",
    [
        "Part J - Information on the sustainability indicators in relation to adverse impact on the",
        "J. INFORMATION ON THE SUSTAINABILITY INDICATORS IN RELATION TO ADVERSE IMPACT ON THE",
        "J - Information on the sustainability indicators in relation to adverse impact on the",
        "J. Part J - Information on the sustainability indicators in relation to adverse impact on the",
    ],
)
def test_the_title_of_the_last_part_stays_out_of_the_answer_before_it(title: str):
    name = FIELD_NAMES[OTHER]["I.6"]
    read = _read(["I.5 " + FIELD_NAMES[OTHER]["I.5"], "Audits", f"I.6 {name}", "None", title, "climate and environment"])
    assert read["I.6"][1] == "None"


@pytest.mark.parametrize(
    ("lines", "number"),
    [
        (["A.", "1 Name", "Quillmoor"], "A.1"),
        (["A.", "1", "Name", "Quillmoor"], "A.1"),
        (["A", ".1", "Name", "Quillmoor"], "A.1"),
        (["F. 1 2 Language or languages of the crypto-asset white paper", "Quillmoor"], "F.12"),
        (["D-2 Crypto-assets name", "Quillmoor"], "D.2"),
    ],
)
def test_a_field_number_pulled_apart_or_with_a_dash_is_read(lines: list[str], number: str):
    assert _read(lines)[number][1] == "Quillmoor"


@pytest.mark.parametrize("line", ["A-1 paper is a grade", "D-2 of the plan", "F. 1 2 tokens"])
def test_a_dash_or_a_gap_without_the_name_opens_no_field(line: str):
    assert set(_read(["A.1 Name", "Quillmoor", line])) == {"A.1"}
    assert set(_read(["A.1 Name", "Quillmoor", "B", "2 Name", "text"])) == {"A.1"}


# The regime.


def test_the_table_decides_where_the_layout_is_not_the_templates(tmp_path: Path):
    leading = [field for field in _paper() if "." not in field[0]]
    lines = [*_lines(leading), "Risks", "The reserve of assets of an asset-referenced token is no topic here."]
    whitepaper = load_whitepaper(_pdf(tmp_path / "quillmoor.pdf", lines))
    assert whitepaper.type is OTHER
    assert "printed_field_numbers" not in whitepaper.metadata
    assert any(note.startswith("No regime was stated") for note in whitepaper.metadata["extraction_notes"])


def test_a_pdf_is_read_the_same_with_and_without_its_regime(tmp_path: Path):
    # So few of the names are the template's that no table can be told from them, and enough for the layout.
    paper = [field for field in _paper() if field[0][0] in "ABCD" or field[0] == "01"]
    own = {number: "Words of the author" for number in ("D.5", "D.6", "D.7", "D.8", "D.9", "D.10")}
    art = {number: name for number, name in FIELD_NAMES[ART].items() if number[0] == "A"}
    paper = [(number, own.get(number, art.get(number, name)), answer) for number, name, answer in paper]
    path = _pdf(tmp_path / "quillmoor.pdf", _lines(paper))
    assert table_regime(read_pdf_fields(parse_pdf(path).lines)) is None
    assert load_whitepaper(path).metadata["printed_field_numbers"] is True
    assert _statuses(path, None) == _statuses(path, OTHER)


def test_hidden_text_does_not_decide_the_regime(tmp_path: Path):
    path = _pdf_with_hidden(tmp_path / "quillmoor.pdf", ["Quillmoor"], _lines(_paper()))
    assert table_regime(read_pdf_fields(parse_pdf(path).lines)) is OTHER
    whitepaper = load_whitepaper(path)
    assert whitepaper.type is EMT
    assert not any(note.startswith("No regime was stated") for note in whitepaper.metadata["extraction_notes"])


def test_the_notes_name_one_source_of_the_regime(tmp_path: Path):
    path = _pdf(tmp_path / "quillmoor.pdf", _lines(_paper(F_4="A crypto-asset (OTHR)")))
    notes = load_whitepaper(path).metadata["extraction_notes"]
    assert any("it declares no type" in note for note in notes)
    assert any(note.startswith("No regime was stated") for note in notes)
    assert not any("inferred from the wording" in note for note in notes)


def test_a_portfolio_compares_the_operator_and_not_the_reason_for_each_paper(tmp_path: Path):
    for token, form in (("Aldermere", "GmbH"), ("Brackwater", "GmbH")):
        paper = _paper(C_2=form, C_9=f"The paper is drawn up for the admission of {token}.")
        _pdf(tmp_path / f"{token}.pdf", _lines(paper))
    kinds = {finding["check_id"] for finding in build_portfolio_report(tmp_path)["cross_file_findings"]}
    assert "OPERATOR_SECTION_DIVERGENCE" not in kinds
    _pdf(tmp_path / "Corvane.pdf", _lines(_paper(C_2="AG of another operator")))
    kinds = {finding["check_id"] for finding in build_portfolio_report(tmp_path)["cross_file_findings"]}
    assert "OPERATOR_SECTION_DIVERGENCE" in kinds


@pytest.mark.parametrize("answer", ["N/A", "Unknown", "No information could be identified in regards to this field"])
def test_a_portfolio_leaves_out_a_token_field_without_an_answer(tmp_path: Path, answer: str):
    # Such a line bears no field name, by which the fields of the single token are left out.
    _pdf(tmp_path / "a.pdf", _lines(_paper()))
    _pdf(tmp_path / "b.pdf", _lines(_paper(C_13=answer)))
    kinds = {finding["check_id"] for finding in build_portfolio_report(tmp_path)["cross_file_findings"]}
    assert "OPERATOR_SECTION_DIVERGENCE" not in kinds


# The first-page statement in the characters a publisher may set it in, and the omission confirmation of the
# management statement, read from the numbered fields of a PDF.


def _finding_in_field(tmp_path: Path, regime: WhitepaperType, number: str, answer: str, rule_id: str, lang: str):
    """The finding of a rule on a PDF that gives the answer in the field. The text comes from a stand-in for
    pypdf, since the fonts of _write_pdf hold neither the hyphens U+2010 and U+2011 nor combining marks."""
    lines = _lines([(n, name, answer if n == number else text) for n, name, text in _paper(regime)])
    pages = [MagicMock(**{"extract_text.return_value": "\n".join(lines[i : i + 50])}) for i in range(0, len(lines), 50)]
    path = tmp_path / "quillmoor.pdf"
    path.write_bytes(b"%PDF-1.4")
    with patch("pypdf.PdfReader", return_value=MagicMock(pages=pages)):
        whitepaper = load_whitepaper(path, regime)
    assert whitepaper.metadata["printed_field_numbers"] is True
    # The names of the template are English in every paper here, so the language is stated, as with --lang.
    whitepaper.metadata["language"] = lang
    return next(finding for finding in lint_whitepaper(whitepaper).findings if finding.rule.rule_id == rule_id)


@pytest.mark.parametrize("characters", sorted(CHARACTERS))
@pytest.mark.parametrize(("regime", "rule_id", "lang", "statement"), CHARACTER_CASES, ids=CHARACTER_IDS)
def test_the_statement_of_a_field_passes_in_other_characters_and_not_in_other_words(
    tmp_path: Path, regime, rule_id: str, lang: str, statement: str, characters: str
):
    number = "02" if regime is OTHER else "I.02"
    finding = _finding_in_field(tmp_path, regime, number, CHARACTERS[characters](statement), rule_id, lang)
    assert finding.status == "pass", finding.issues
    changed = statement.replace("has not been approved", "was not approved").replace("genehmigt", "geprüft")
    assert changed != statement
    finding = _finding_in_field(tmp_path, regime, number, CHARACTERS[characters](changed), rule_id, lang)
    assert finding.status == "review"


@pytest.mark.parametrize(("regime", "title"), TITLES)
@pytest.mark.parametrize(("lang", "term"), [("en", "omission"), ("de", "auslassung")])
def test_the_management_statement_of_a_field_needs_the_omission_confirmation(
    tmp_path: Path, regime, title: str, lang: str, term: str
):
    number, rule_id = "03" if regime is OTHER else "I.03", "COMMON.MANAGEMENT_STATEMENT"
    statement = STATEMENT_WITHOUT_OMISSION[lang].format(title)
    clause = next(clause for language, clause in OMISSION_CLAUSES if language == lang)
    finding = _finding_in_field(tmp_path, regime, number, statement + clause, rule_id, lang)
    assert finding.status == "pass", finding.issues
    finding = _finding_in_field(tmp_path, regime, number, f"{statement}.", rule_id, lang)
    assert finding.status == "review"
    assert any(issue.endswith(f": {term}.") for issue in finding.issues), finding.issues
