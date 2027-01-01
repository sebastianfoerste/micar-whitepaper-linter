"""A PDF page whose text pypdf cannot extract is left out and named in an extraction note, and so is a page on which
pypdf left out the text of a form XObject. On such a PDF, the rules whose Pass rests on finding nothing report Review
in place of a Pass."""

import json
import logging
import runpy
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from pypdf.errors import PdfStreamError
from test_heading_detection import _shown
from test_lei import _FONTS, _HELVETICA, ISSUER_TEXT, OFFEROR, OTHER_BROKEN, _pdf_file, _pdf_objects, _stream

from micar_linter.cli import main
from micar_linter.document import parse_pdf
from micar_linter.linter import (
    UNREAD_PAGES_RULE_IDS,
    Linter,
    lint_marketing,
    lint_whitepaper,
    unread_pages_issue,
)
from micar_linter.report import markdown_line, render_audit_log, render_json, render_text
from micar_linter.review_table import build_review_table, render_review_table_markdown
from micar_linter.whitepaper import (
    WhitepaperType,
    load_marketing_communication,
    load_whitepaper,
    partly_read_pages_note,
    unreadable_pages_note,
)

# An invented project. pypdf 6.21.4 caps a number token at 64 bytes and reads it in chunks of 16, 32 and then 64
# bytes, checking the cap after each chunk, so it cannot read a number token of 48 or more bytes, and a page whose
# content starts with this 400-digit number cannot be read (LimitReachedError).
HUGE = "9" * 400
UNREADABLE = HUGE + " g 0 g "
PROJECT = "Quillmoor Ledger S.A. runs the shared ledger service for logistics firms in three Member States."
RISKS = "Holders may lose the full amount, and prices can move sharply within a single day."
# The risk discussion runs on from the page before to the top of the next page.
CONTINUED = "Liquidity can disappear when few buyers are active, so holders may be unable to exit."
TECHNOLOGY = "Transfers settle on a permissioned ledger operated by five validating nodes."
PAGES = [
    [("large", "Information about the Project"), ("body", PROJECT)],
    [("large", "Risk Factors"), ("body", RISKS)],
    [("body", CONTINUED), ("large", "Underlying Technology"), ("body", TECHNOLOGY)],
]
NOTE = unreadable_pages_note(((2, "LimitReachedError"),))


def _pdf_pages(path: Path, pages: list[list[tuple[str, str]]], unreadable: tuple[int, ...] = ()) -> Path:
    """A PDF with one page for each list of (kind, text) blocks, each line as _write_pdf writes it, where the content
    of each page numbered (from 1) in unreadable starts with the number token pypdf cannot read."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [%s] /Count %d >>"
        % (b" ".join(b"%d 0 R" % (5 + 2 * number) for number in range(len(pages))), len(pages)),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    ]
    for number, blocks in enumerate(pages):
        shown = " ".join(_shown(kind, text, "0 -13 Td") for kind, text in blocks)
        start = UNREADABLE if number + 1 in unreadable else ""
        content = f"{start}BT 13 TL 50 770 Td {shown} ET".encode("cp1252")
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 1000 792] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            b"/Contents %d 0 R >>" % (6 + 2 * number)
        )
        objects.append(b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream")
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(pdf)
    pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    pdf += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    pdf += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    path.write_bytes(bytes(pdf))
    return path


def _words(text: str) -> str:
    return " ".join(text.split())


def test_every_page_is_read_when_pypdf_can_read_them(tmp_path: Path):
    # The control: the risk section opens on page 2 and runs on to the top of page 3.
    parsed = parse_pdf(_pdf_pages(tmp_path / "readable.pdf", PAGES))
    assert parsed.unreadable_pages == ()
    assert _words(RISKS) in _words(parsed.sections["risks"])
    assert _words(CONTINUED) in _words(parsed.sections["risks"])
    report = lint_whitepaper(load_whitepaper(_pdf_pages(tmp_path / "readable.pdf", PAGES), WhitepaperType.OTHER))
    assert not any("pypdf could not extract" in warning for warning in report.warnings)


def test_a_page_pypdf_cannot_read_is_left_out_and_the_pages_around_it_are_read(tmp_path: Path):
    parsed = parse_pdf(_pdf_pages(tmp_path / "draft.pdf", PAGES, unreadable=(2,)))
    assert parsed.unreadable_pages == ((2, "LimitReachedError"),)
    # Nothing of page 2 is read: its heading opens no section, and its text is in no text of the file.
    assert "risks" not in parsed.sections
    assert "Risk Factors" not in parsed.headings
    assert _words(RISKS) not in _words(parsed.document_text)
    # Pages 1 and 3 are read.
    assert _words(PROJECT) in _words(parsed.sections["project"])
    assert _words(TECHNOLOGY) in _words(parsed.sections["technology"])
    assert _words(CONTINUED) in _words(parsed.document_text)
    # The section open before the page ends there: the text after it counts toward no section until the next
    # heading, so the risk text at the top of page 3 is not credited to the project.
    assert _words(CONTINUED) not in _words(parsed.sections["project"])
    assert all(_words(CONTINUED) not in _words(text) for text in parsed.sections.values())


def test_a_section_only_on_an_unreadable_page_is_missing_and_the_note_names_the_page(tmp_path: Path):
    path = _pdf_pages(tmp_path / "draft.pdf", PAGES, unreadable=(2,))
    report = lint_whitepaper(load_whitepaper(path, WhitepaperType.OTHER))
    findings = {finding.rule.rule_id: finding for finding in report.findings}
    assert findings["ANNEX_I.I"].status == "missing"
    assert report.warnings[0] == NOTE
    assert NOTE.startswith("pypdf could not extract the text of page 2 (LimitReachedError), so the checks read no text")
    assert "A section printed only there is reported missing" in NOTE
    assert "a Pass included" in NOTE
    # The text report, the JSON report, the audit log and the review table show the note.
    assert f"  -  {NOTE}" in render_text(report)
    assert json.loads(render_json(report))["warnings"][0] == NOTE
    audit_log = render_audit_log(report, str(path), "0" * 64)
    assert "## Extraction Notes" in audit_log
    assert f"- {markdown_line(NOTE)}" in audit_log
    table = render_review_table_markdown(build_review_table(report, source_path=path))
    assert f"- {markdown_line(NOTE)}" in table


def test_a_single_file_run_goes_on_past_an_unreadable_page(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    # Before, pypdf's error stopped the load of the whole file, and the run exited 1 without a report.
    path = _pdf_pages(tmp_path / "draft.pdf", PAGES, unreadable=(2,))
    assert main([str(path), "--type", "other"]) == 0
    output = capsys.readouterr().out
    assert "pypdf could not extract the text of page 2 (LimitReachedError)" in _words(output)
    assert main([str(path), "--type", "other", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["warnings"][0] == NOTE
    # --strict still exits 1, as for every PDF: the BLOCKER COMMON.IXBRL_TAGGING never passes for a PDF.
    assert main([str(path), "--type", "other", "--strict"]) == 1


def test_a_marketing_communication_notes_an_unreadable_page(tmp_path: Path):
    pages = [[("body", PROJECT)], [("body", RISKS)], [("body", TECHNOLOGY)]]
    communication = load_marketing_communication(_pdf_pages(tmp_path / "communication.pdf", pages, unreadable=(2,)))
    assert _words(RISKS) not in _words(communication.sections["marketing_communication"])
    assert _words(TECHNOLOGY) in _words(communication.sections["marketing_communication"])
    note = unreadable_pages_note(((2, "LimitReachedError"),), sections=False)
    assert lint_marketing(communication).warnings[0] == note
    assert "section" not in note


def test_the_note_names_each_unreadable_page_with_its_error():
    assert unreadable_pages_note(((2, "LimitReachedError"), (5, "PdfStreamError"))).startswith(
        "pypdf could not extract the text of pages 2 (LimitReachedError) and 5 (PdfStreamError), so the checks read no "
        "text on those pages."
    )
    three = unreadable_pages_note(((1, "PdfReadError"), (3, "PdfReadError"), (4, "LimitReachedError")))
    assert "pages 1 (PdfReadError), 3 (PdfReadError) and 4 (LimitReachedError)" in three
    assert three.endswith("Check those pages in the PDF itself.")


def _mock_reader(*pages: MagicMock) -> MagicMock:
    reader = MagicMock()
    reader.pages = list(pages)
    return reader


def _page(text: str | None = None, error: Exception | None = None) -> MagicMock:
    page = MagicMock()
    if error is not None:
        page.extract_text.side_effect = error
    else:
        page.extract_text.return_value = text
    return page


@patch("pypdf.PdfReader")
def test_any_pypdf_error_leaves_its_page_out(mock_reader_cls: MagicMock):
    mock_reader_cls.return_value = _mock_reader(
        _page("Zusammenfassung\nThis is a summary of the token."),
        _page(error=PdfStreamError("synthetic")),
        _page("Risikofaktoren\nThere are risk factors associated with this asset."),
    )
    parsed = parse_pdf(Path("dummy.pdf"))
    assert parsed.unreadable_pages == ((2, "PdfStreamError"),)
    assert "This is a summary" in parsed.sections["summary"]
    assert "There are risk factors" in parsed.sections["risks"]


@patch("pypdf.PdfReader")
def test_an_error_that_is_not_pypdfs_still_stops_the_reading(mock_reader_cls: MagicMock, tmp_path: Path):
    # Only pypdf's own errors (PyPdfError) mark a page that cannot be read. Any other exception stops the reading of
    # the file, and the single-file run with it, as before: pypdf documents that a broken file can raise other
    # exceptions (NotImplementedError for an unsupported filter, ValueError for bad ASCII85 data), and a fault in pypdf
    # or in the text visitor stops it the same way.
    mock_reader_cls.return_value = _mock_reader(
        _page("Zusammenfassung\nThis is a summary of the token."), _page(error=KeyError("synthetic"))
    )
    with pytest.raises(KeyError):
        parse_pdf(Path("dummy.pdf"))
    path = tmp_path / "draft.pdf"
    path.write_bytes(b"%PDF-1.4\n")
    with pytest.raises(SystemExit, match="Error reading document"):
        load_whitepaper(path, WhitepaperType.OTHER)


# A page that draws the form XObject /Fm1, which holds the only copy of the offeror's code, with wrong check digits.
FORM_CODE = f"BT /F1 10 Tf 1 0 0 1 50 700 Tm (The LEI of the offeror is {OTHER_BROKEN}) Tj ET"
FORM_PAGE = (
    f"BT 13 TL 50 770 Td /F2 14 Tf (Information about the Issuer) Tj 0 -13 Td /F1 10 Tf ({ISSUER_TEXT}) Tj "
    f"0 -13 Td /F2 14 Tf ({OFFEROR}) Tj ET /Fm1 Do"
)
# Where a number pypdf 6.21.4 cannot read stands in the form: (its /Matrix, its content, other entries of its
# dictionary). pypdf catches the error inside the form, logs it and returns the page without the form's text.
FORM_NUMBERS = {
    "content": ("1 0 0 1 0 0", f"{UNREADABLE}{FORM_CODE}", ""),
    "matrix": (f"{HUGE} 0 0 1 0 0", FORM_CODE, ""),
    "other entry": ("1 0 0 1 0 0", FORM_CODE, f"/Synthetic {HUGE} "),
}
FORM_NOTE = partly_read_pages_note((1,))


def _form_pdf(path: Path, where: str | None = None, content: str = FORM_PAGE) -> Path:
    matrix, form, entries = FORM_NUMBERS[where] if where else ("1 0 0 1 0 0", FORM_CODE, "")
    return _pdf_file(path, content, (matrix, form), form_entries=entries)


def _check_digits(report):
    return next(finding for finding in report.findings if finding.rule.rule_id == "COMMON.LEI_CHECK_DIGITS")


def test_a_form_pypdf_can_read_is_read(tmp_path: Path):
    # The control: the form's code is read, and its wrong check digits keep the rule from passing.
    path = _form_pdf(tmp_path / "form.pdf")
    parsed = parse_pdf(path)
    assert parsed.partly_read_pages == ()
    assert OTHER_BROKEN in parsed.document_text
    report = lint_whitepaper(load_whitepaper(path, WhitepaperType.OTHER))
    assert _check_digits(report).status == "review"
    assert not any("form XObject" in warning for warning in report.warnings)


@pytest.mark.parametrize("where", FORM_NUMBERS)
def test_a_form_pypdf_cannot_read_names_its_page_as_partly_read(tmp_path: Path, where: str):
    path = _form_pdf(tmp_path / "form.pdf", where)
    parsed = parse_pdf(path)
    assert parsed.unreadable_pages == ()
    assert parsed.partly_read_pages == (1,)
    # pypdf left out the form's text and read the rest of the page.
    assert OTHER_BROKEN not in parsed.document_text
    assert _words(ISSUER_TEXT) in _words(parsed.document_text)
    report = lint_whitepaper(load_whitepaper(path, WhitepaperType.OTHER))
    assert report.warnings[0] == FORM_NOTE
    # The code with wrong check digits was only in the form, so the rule does not pass on the rest of the page.
    check_digits = _check_digits(report)
    assert check_digits.status == "review"
    assert check_digits.issues == (unread_pages_issue((1,), False),)
    assert f"  -  {FORM_NOTE}" in render_text(report)
    assert json.loads(render_json(report))["warnings"][0] == FORM_NOTE
    assert f"- {markdown_line(FORM_NOTE)}" in render_audit_log(report, str(path), "0" * 64)


def test_the_partly_read_note_names_the_pages_and_no_text_of_the_draft():
    assert FORM_NOTE == (
        "pypdf left out the text of at least one form XObject on page 1 (a form it could not read, or forms past "
        "the number it draws on one page), so the checks read only part of that page. A section printed only in "
        "such a form is reported missing, and every other result, a Pass included, rests on the text that was "
        "read. Check that page in the PDF itself."
    )
    assert partly_read_pages_note((2, 4, 7)).startswith(
        "pypdf left out the text of at least one form XObject on pages 2, 4 and 7 (a form it could not read, or "
    )
    assert partly_read_pages_note((2, 4)).endswith("Check those pages in the PDF itself.")
    assert "section" not in partly_read_pages_note((1,), sections=False)


def test_a_single_file_run_notes_a_form_pypdf_cannot_read(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    path = _form_pdf(tmp_path / "form.pdf", "content")
    assert main([str(path), "--type", "other", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["warnings"][0] == FORM_NOTE


def test_a_marketing_communication_notes_a_form_pypdf_cannot_read(tmp_path: Path):
    communication = load_marketing_communication(_form_pdf(tmp_path / "communication.pdf", "matrix"))
    assert OTHER_BROKEN not in communication.sections["marketing_communication"]
    assert lint_marketing(communication).warnings[0] == partly_read_pages_note((1,), sections=False)


def test_an_unread_page_and_a_partly_read_page_each_get_their_note():
    from micar_linter.whitepaper import pdf_page_notes

    both = MagicMock(unreadable_pages=((2, "LimitReachedError"),), partly_read_pages=(3,))
    assert pdf_page_notes(both) == (NOTE, partly_read_pages_note((3,)))
    assert pdf_page_notes(both, sections=False) == (
        unreadable_pages_note(((2, "LimitReachedError"),), sections=False),
        partly_read_pages_note((3,), sections=False),
    )


def test_forms_past_the_number_pypdf_draws_on_one_page_name_the_page(tmp_path: Path):
    import pypdf

    path = _form_pdf(tmp_path / "forms.pdf", content=f"{FORM_PAGE} /Fm1 Do")
    parsed = parse_pdf(path)
    assert parsed.partly_read_pages == ()
    assert parsed.document_text.count(OTHER_BROKEN) == 2
    with pypdf.apply_configuration(xform_maximum_invocations_per_extraction=1):
        parsed = parse_pdf(path)
    # pypdf draws the first form and leaves out the second.
    assert parsed.partly_read_pages == (1,)
    assert parsed.document_text.count(OTHER_BROKEN) == 1


def test_a_form_drawn_inside_itself_is_read_once_and_not_named(tmp_path: Path):
    # pypdf skips a form that the form itself draws, with a warning. Its text is read where the form is drawn first,
    # so the page is read in full.
    form = (
        "/Type /XObject /Subtype /Form /BBox [0 0 1000 792] "
        "/Resources << /Font << /F1 3 0 R >> /XObject << /Fm1 7 0 R >> >>"
    )
    path = _pdf_objects(
        tmp_path / "cycle.pdf",
        [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [5 0 R] /Count 1 >>",
            *_HELVETICA,
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 1000 792] /Resources << "
            + _FONTS
            + b" /XObject << /Fm1 7 0 R >> >> /Contents 6 0 R >>",
            _stream(FORM_PAGE),
            _stream(f"{FORM_CODE} /Fm1 Do", form),
        ],
    )
    parsed = parse_pdf(path)
    assert parsed.partly_read_pages == ()
    assert parsed.document_text.count(OTHER_BROKEN) == 1


@pytest.mark.parametrize("silenced", ["level", "disabled"])
def test_a_form_left_out_is_named_whatever_the_logging_configuration(tmp_path: Path, silenced: str):
    # A pypdf logger set above WARNING, or switched off, stops pypdf's warning before any handler sees it; the page
    # is still named as partly read.
    logger = logging.getLogger("pypdf" if silenced == "level" else "pypdf._page")
    level, disabled = logger.level, logger.disabled
    try:
        if silenced == "level":
            logger.setLevel(logging.ERROR)
        else:
            logger.disabled = True
        assert parse_pdf(_form_pdf(tmp_path / "form.pdf", "content")).partly_read_pages == (1,)
    finally:
        logger.setLevel(level)
        logger.disabled = disabled


def test_pypdfs_warning_still_reaches_its_logger(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    from pypdf import _page, _utils

    with caplog.at_level(logging.WARNING, logger="pypdf"):
        parse_pdf(_form_pdf(tmp_path / "form.pdf", "content"))
    assert [record.name for record in caplog.records if "Impossible to decode XFormObject" in record.getMessage()] == [
        "pypdf._page"
    ]
    # The wrapper is gone once the page is read.
    assert _page.logger_warning is _utils.logger_warning


DECODE = "Impossible to decode XFormObject"
LIMIT = "Exceeded %(limit)d form XObject invocations"


@pytest.mark.parametrize(
    ("args", "values", "template"),
    [
        # pypdf 6.12 and later pass the template, and the source and the values as keywords.
        (
            ("Impossible to decode XFormObject %(operand)s: %(exception)s",),
            {"source": "pypdf._page", "operand": "/Fm1", "exception": "Synthetic error"},
            DECODE,
        ),
        (
            ("Exceeded %(limit)d form XObject invocations while extracting text; further form content is skipped.",),
            {"source": "pypdf._page", "limit": 5000},
            LIMIT,
        ),
        # Before 6.12, pypdf passes the formatted warning and the source as positional arguments (5.9 to 6.11 write
        # the first one so), and pypdf 4.0 writes it in lower case after a space.
        (("Impossible to decode XFormObject /Fm1: Synthetic error", "pypdf._page"), {}, DECODE),
        ((" impossible to decode XFormObject /Fm1", "pypdf._page"), {}, DECODE),
        (("Exceeded 5000 form XObject invocations while extracting text", "pypdf._page"), {}, LIMIT),
        # Other warnings are passed on and not counted, the one for a form drawn inside itself among them.
        (
            ("Detected cyclic form XObject reference, skipping %(operand)s.",),
            {"source": "pypdf._page", "operand": "/Fm1"},
            None,
        ),
        (("Detected cyclic form XObject reference, skipping /Fm1.", "pypdf._page"), {}, None),
        (("Exceeded the synthetic limit of 5000 names", "pypdf._page"), {}, None),
    ],
)
def test_the_wrapper_takes_both_ways_pypdf_calls_its_warning(
    args: tuple[object, ...], values: dict[str, object], template: str | None
):
    from pypdf import _page

    from micar_linter.document import _pypdf_forms_left_out

    received: list[tuple[tuple[object, ...], dict[str, object]]] = []
    with (
        patch.object(_page, "logger_warning", lambda *args, **values: received.append((args, values))),
        _pypdf_forms_left_out() as left_out,
    ):
        _page.logger_warning(*args, **values)
    # pypdf's own function gets the same arguments, and only the template is kept, never the operand or the error.
    assert received == [(args, values)]
    assert left_out == ([template] if template else [])


ROOT = Path(__file__).resolve().parents[1]
BUILD = runpy.run_path(str(ROOT / "scripts" / "build_rule_docs.py"))
# The offeror's code with wrong check digits, on page 2 only.
LEI_PAGES = [
    [("large", "Information about the Issuer"), ("body", ISSUER_TEXT)],
    [("large", "Information about the Offeror"), ("body", f"The LEI of the offeror is {OTHER_BROKEN}.")],
]


def test_the_rules_whose_pass_rests_on_finding_nothing():
    expected = {
        "COMMON.LEI_CHECK_DIGITS",
        "COMMON.LEI_CONSISTENCY",
        "COMMON.RISK_WARNING",
        "COMMON.ABSOLUTE_CLAIMS",
        "ANNEX_I.FUTURE_VALUE",
        "ANNEX_II.FUTURE_VALUE",
        "ANNEX_II.I",
        "MARKETING.MISLEADING_CLAIMS",
        "MARKETING.CONSISTENCY",
        "MARKETING.PUBLICATION_TIMING",
        "MARKETING.IDENTIFIABLE",
        "EXPLANATION.CONFIRMATION",
        "EXPLANATION.PERSONS",
        "EXPLANATION.WHITE_PAPER_CONSISTENCY",
    }
    assert expected == UNREAD_PAGES_RULE_IDS


def test_an_unread_page_sends_the_lei_rules_to_review(tmp_path: Path):
    readable = lint_whitepaper(load_whitepaper(_pdf_pages(tmp_path / "readable.pdf", LEI_PAGES), WhitepaperType.OTHER))
    assert _check_digits(readable).status == "review"
    assert any(OTHER_BROKEN in issue for issue in _check_digits(readable).issues)
    path = _pdf_pages(tmp_path / "draft.pdf", LEI_PAGES, unreadable=(2,))
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert whitepaper.metadata["unread_pdf_pages"] == (2,)
    report = lint_whitepaper(whitepaper)
    findings = {finding.rule.rule_id: finding for finding in report.findings}
    # Page 1 alone gives a valid issuer LEI, so both rules would pass on the text that was read.
    for rule_id in ("COMMON.LEI_CHECK_DIGITS", "COMMON.LEI_CONSISTENCY"):
        assert findings[rule_id].status == "review"
        assert findings[rule_id].issues == (unread_pages_issue((2,), False),)
    assert f"           -  {unread_pages_issue((2,), False)}" in render_text(report)


def test_a_pdf_read_in_full_carries_no_unread_pages(tmp_path: Path):
    whitepaper = load_whitepaper(_pdf_pages(tmp_path / "readable.pdf", PAGES), WhitepaperType.OTHER)
    assert "unread_pdf_pages" not in whitepaper.metadata


def test_the_unread_pages_list_both_kinds_of_page_in_order():
    from micar_linter.whitepaper import unread_pdf_pages

    parsed = MagicMock(unreadable_pages=((4, "LimitReachedError"), (1, "PdfStreamError")), partly_read_pages=(3, 4))
    assert unread_pdf_pages(parsed) == (1, 3, 4)


def test_a_marketing_communication_with_an_unread_page_does_not_pass_on_finding_nothing(tmp_path: Path):
    pages = [
        [("body", "Marketing communication. The Quillmoor token gives access to the shared ledger service.")],
        [("body", "The token guarantees high returns.")],
    ]
    readable = lint_marketing(load_marketing_communication(_pdf_pages(tmp_path / "readable.pdf", pages)))
    claims = next(f for f in readable.findings if f.rule.rule_id == "MARKETING.MISLEADING_CLAIMS")
    assert claims.status == "review"
    communication = load_marketing_communication(_pdf_pages(tmp_path / "communication.pdf", pages, unreadable=(2,)))
    assert communication.metadata["unread_pdf_pages"] == (2,)
    findings = {finding.rule.rule_id: finding for finding in lint_marketing(communication).findings}
    for rule_id in ("MARKETING.MISLEADING_CLAIMS", "MARKETING.IDENTIFIABLE"):
        assert findings[rule_id].status == "review"
        assert findings[rule_id].issues == (unread_pages_issue((2,), False),)


def _example_findings(unread: tuple[int, ...]):
    """Each rule's finding on each example of its rule page, with the unread pages given (none for ())."""
    for rule in BUILD["all_rules"]():
        for variant, regimes in BUILD["variants"](rule.rule_id):
            for example in BUILD["examples"](variant, regimes[0]):
                whitepaper = BUILD["example_whitepaper"](variant, example)
                if unread:
                    whitepaper = replace(whitepaper, metadata={**whitepaper.metadata, "unread_pdf_pages": unread})
                found = Linter((variant,)).lint(whitepaper)
                yield rule.rule_id, example.title, whitepaper.language == "de", found[0] if found else None


def test_on_a_pdf_read_in_part_only_a_pass_that_rests_on_finding_nothing_changes():
    # Every example of every rule page: a rule of UNREAD_PAGES_RULE_IDS that passes reports Review with one more
    # issue naming the pages; every other finding stays as it is.
    changed = set()
    for (rule_id, title, is_de, before), (_, _, _, after) in zip(
        _example_findings(()), _example_findings((2, 4)), strict=True
    ):
        if before is not None and before.status == "pass" and rule_id in UNREAD_PAGES_RULE_IDS:
            assert after.status == "review", (rule_id, title)
            assert after.issues == (*before.issues, unread_pages_issue((2, 4), is_de)), (rule_id, title)
            changed.add(rule_id)
        else:
            assert after == before, (rule_id, title)
    assert changed == UNREAD_PAGES_RULE_IDS


def test_the_unread_pages_issue_names_the_pages_and_no_text_of_the_draft():
    assert unread_pages_issue((2, 4, 7), False).startswith(
        "pypdf could not read all the text of pages 2, 4 and 7 of this PDF, as an extraction note says."
    )
    assert unread_pages_issue((2, 4), False).endswith("Check those pages in the PDF itself.")
    assert unread_pages_issue((2, 4), True).startswith(
        "pypdf konnte nicht den ganzen Text von den Seiten 2 und 4 dieser PDF-Datei lesen"
    )
    assert unread_pages_issue((2, 4), True).endswith("Diese Seiten in der PDF-Datei selbst prüfen.")


def test_a_json_draft_cannot_mark_pages_as_unread(tmp_path: Path):
    # The key is reserved: only the PDF loaders set it.
    draft = json.loads((ROOT / "examples" / "art-stablecoin.json").read_text(encoding="utf-8"))
    path = tmp_path / "draft.json"
    path.write_text(json.dumps({**draft, "unread_pdf_pages": [2]}), encoding="utf-8")
    whitepaper = load_whitepaper(path)
    assert "unread_pdf_pages" not in whitepaper.metadata
    expected = lint_whitepaper(load_whitepaper(ROOT / "examples" / "art-stablecoin.json"))
    assert lint_whitepaper(whitepaper).findings == expected.findings
