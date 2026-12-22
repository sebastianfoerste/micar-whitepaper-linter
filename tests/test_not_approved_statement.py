"""The first-page statement that no competent authority has approved the white paper.

The fixture text is the statement as Art. 6(3) and Art. 51(3) MiCAR word it, and as Table 2
field 02 and Table 4 field I.02 of the Annex to Implementing Regulation (EU) 2024/2984 print it
("Predefined alphanumerical text", "Vorgegebener alphanumerischer Text"), in English and in
German. Source read: the Official Journal texts on EUR-Lex, CELEX 32023R1114 and 32024R2984,
in English and German, on 2026-11-10. Art. 19 MiCAR prescribes no such statement for an ART
white paper (Table 3 field I.02 of 2024/2984 holds the Art. 19(4) statement instead), so the
ART ruleset carries no such rule. That is not because every ART white paper is approved: that
of an authorised issuer is deemed approved (Art. 21(1)) and that of a credit institution is
approved (Art. 17(1)(a)), but an issuer exempt under Art. 16(2) only notifies it.

Art. 6 Abs. 3 UAbs. 2 MiCAR has the statement refer to the "Person, die die Zulassung zum
Handel beantragt" or the "Betreiber der Handelsplattform" instead of the "Anbieter", but prints
no German sentence for them. Table 2 field 02 of 2024/2984 prints one for each person, and only
those sentences pass in a German draft.
"""

import re
import textwrap
import unicodedata
from pathlib import Path
from unittest.mock import MagicMock, patch

import docx
import pytest
import test_heading_detection
from test_heading_detection import _write_docx, _write_pdf

from micar_linter.document import statement_extent
from micar_linter.lei import check_digits_for
from micar_linter.linter import Linter, lint_whitepaper
from micar_linter.rules import RULESETS
from micar_linter.rules.base import Severity
from micar_linter.whitepaper import Whitepaper, WhitepaperType, load_whitepaper

ROOT = Path(__file__).resolve().parents[1]
TITLE_II = "ANNEX_I.NOT_APPROVED_STATEMENT"
EMT = "ANNEX_III.NOT_APPROVED_STATEMENT"

APPROVAL = (
    "This crypto-asset white paper has not been approved by any competent authority "
    "in any Member State of the European Union."
)


def _statement(subject: str) -> str:
    return (
        f"{APPROVAL} {subject} of the crypto-asset is solely responsible for the content "
        "of this crypto-asset white paper."
    )


def _finding(wp_type: WhitepaperType, rule_id: str, sections: dict[str, str], **metadata):
    whitepaper = Whitepaper(title="Statement test", type=wp_type, sections=sections, metadata=metadata)
    for finding in Linter(RULESETS[wp_type]).lint(whitepaper):
        if finding.rule.rule_id == rule_id:
            return finding
    raise AssertionError(f"{rule_id} was not applied")


@pytest.mark.parametrize(
    "subject",
    ["The offeror", "The person seeking admission to trading", "The operator of the trading platform"],
)
def test_title_ii_statement_passes_for_each_person_art_6_3_names(subject: str):
    finding = _finding(WhitepaperType.OTHER, TITLE_II, {"not_approved_statement": _statement(subject)})
    assert finding.status == "pass", finding.issues
    assert finding.rule.citation == "Art. 6 Abs. 3 MiCAR"


def test_title_ii_statement_naming_another_person_is_referred_to_review():
    # Art. 6(3) MiCAR allows only the offeror, the person seeking admission to trading or
    # the operator of the trading platform; Table 2 field 02 of 2024/2984 prints all three.
    finding = _finding(WhitepaperType.OTHER, TITLE_II, {"not_approved_statement": _statement("The issuer")})
    assert finding.status == "review"
    assert any("operator of the trading platform" in issue for issue in finding.issues)


def test_emt_statement_passes_when_it_names_the_issuer():
    finding = _finding(WhitepaperType.EMT, EMT, {"not_approved_statement": _statement("The issuer")})
    assert finding.status == "pass", finding.issues
    assert finding.rule.citation == "Art. 51 Abs. 3 MiCAR"


def test_emt_statement_naming_the_offeror_is_referred_to_review():
    finding = _finding(WhitepaperType.EMT, EMT, {"not_approved_statement": _statement("The offeror")})
    assert finding.status == "review"
    assert any("the issuer of the crypto-asset is solely responsible" in issue for issue in finding.issues)


@pytest.mark.parametrize("wp_type, rule_id", [(WhitepaperType.OTHER, TITLE_II), (WhitepaperType.EMT, EMT)])
def test_absent_statement_fails_closed_as_a_blocker(wp_type: WhitepaperType, rule_id: str):
    finding = _finding(wp_type, rule_id, {"summary": "A summary without the statement."})
    assert finding.status == "missing"
    assert finding.rule.severity is Severity.BLOCKER


@pytest.mark.parametrize("wp_type, rule_id", [(WhitepaperType.OTHER, TITLE_II), (WhitepaperType.EMT, EMT)])
def test_paraphrased_statement_is_referred_to_review(wp_type: WhitepaperType, rule_id: str):
    paraphrase = (
        "No supervisor has reviewed this document. The issuer of the crypto-asset is solely "
        "responsible for the content of this crypto-asset white paper."
    )
    finding = _finding(wp_type, rule_id, {"not_approved_statement": paraphrase})
    assert finding.status == "review"
    assert any("has not been approved by any competent authority" in issue for issue in finding.issues)


def test_art_ruleset_has_no_not_approved_statement():
    art_rules = {rule.rule_id for rule in RULESETS[WhitepaperType.ART]}
    assert not {rule_id for rule_id in art_rules if rule_id.endswith("NOT_APPROVED_STATEMENT")}
    assert TITLE_II in {rule.rule_id for rule in RULESETS[WhitepaperType.OTHER]}
    assert EMT in {rule.rule_id for rule in RULESETS[WhitepaperType.EMT]}


# Regression: an ART document draft that carries the statement got a warning about a section key
# it never wrote, which the audit log and the review bundle also print among their notes.
@pytest.mark.parametrize(
    ("suffix", "markup"),
    [
        (".md", "{}\n\n# Summary\n\nKey information.\n"),
        (".xhtml", "<html><body><p>{}</p><h2>Summary</h2><p>Key information.</p></body></html>"),
    ],
)
def test_art_document_draft_with_the_statement_gets_no_section_key_warning(tmp_path: Path, suffix, markup):
    path = tmp_path / f"draft{suffix}"
    path.write_text(markup.format(_statement("The offeror")), encoding="utf-8")
    whitepaper = load_whitepaper(path, WhitepaperType.ART)
    assert "not_approved_statement" not in whitepaper.sections
    assert not [w for w in lint_whitepaper(whitepaper).warnings if "not_approved_statement" in w]


# The German statement: the opening sentence of Art. 6 Abs. 3 and Art. 51 Abs. 3 MiCAR, then the
# responsibility sentence that Table 2 field 02 of Implementing Regulation (EU) 2024/2984 prints for each
# person ("In Bezug auf die Anbieter", "... die Personen, die die Zulassung zum Handel beantragen", "... die
# Betreiber von Handelsplattformen") and Table 4 field I.02 for the issuer of an e-money token, as in the
# German Official Journal texts on EUR-Lex (CELEX 32023R1114 and 32024R2984, read on 2026-11-10).
GERMAN_OPENING = (
    "Dieses Kryptowerte-Whitepaper wurde von keiner zuständigen Behörde eines Mitgliedstaats der "
    "Europäischen Union genehmigt."
)
GERMAN_CLAUSE = "trägt die alleinige Verantwortung für den Inhalt dieses Kryptowerte-Whitepapers."
GERMAN_RESPONSIBILITY = {
    "anbieter": (WhitepaperType.OTHER, f"Der Anbieter des Kryptowerts {GERMAN_CLAUSE}"),
    "person": (
        WhitepaperType.OTHER,
        f"Die Person, die die Zulassung des Kryptowerts zum Handel beantragt, {GERMAN_CLAUSE}",
    ),
    "betreiber": (WhitepaperType.OTHER, f"Der Betreiber der Handelsplattform des Kryptowerts {GERMAN_CLAUSE}"),
    "emittent": (WhitepaperType.EMT, f"Der Emittent des Kryptowerts {GERMAN_CLAUSE}"),
}
# The statement as Art. 6 Abs. 3 UAbs. 1 MiCAR words it, naming the offeror.
GERMAN_STATEMENT = f"{GERMAN_OPENING} {GERMAN_RESPONSIBILITY['anbieter'][1]}"


@pytest.mark.parametrize("person", sorted(GERMAN_RESPONSIBILITY))
def test_german_statement_in_the_official_journal_wording_passes(person: str):
    wp_type, sentence = GERMAN_RESPONSIBILITY[person]
    rule_id = EMT if wp_type is WhitepaperType.EMT else TITLE_II
    finding = _finding(wp_type, rule_id, {"not_approved_statement": f"{GERMAN_OPENING} {sentence}"}, language="de")
    assert finding.status == "pass", finding.issues
    assert finding.rule.severity is Severity.BLOCKER


def test_german_statement_passes_where_the_draft_is_detected_as_german():
    # No language stated: the statement's own words make the draft German.
    finding = _finding(WhitepaperType.OTHER, TITLE_II, {"not_approved_statement": GERMAN_STATEMENT})
    assert finding.status == "pass", finding.issues


def test_german_title_ii_statement_naming_the_issuer_is_referred_to_review():
    # Art. 6 Abs. 3 MiCAR and Table 2 field 02 name the offeror, the person seeking admission to trading or
    # the operator of the trading platform, never the issuer.
    statement = f"{GERMAN_OPENING} {GERMAN_RESPONSIBILITY['emittent'][1]}"
    finding = _finding(WhitepaperType.OTHER, TITLE_II, {"not_approved_statement": statement}, language="de")
    assert finding.status == "review"
    assert any("Betreiber der Handelsplattform des Kryptowerts" in issue for issue in finding.issues)


@pytest.mark.parametrize(
    "subject",
    [
        # The words of Art. 6 Abs. 3 UAbs. 2 MiCAR, without "des Kryptowerts", which Table 2 field 02 adds.
        "Die Person, die die Zulassung zum Handel beantragt,",
        # A name between the person and the rest of the sentence.
        "Der Anbieter, Example AG, des Kryptowerts",
        "Die Example AG",
    ],
)
def test_german_title_ii_statement_in_other_words_is_referred_to_review(subject: str):
    statement = f"{GERMAN_OPENING} {subject} {GERMAN_CLAUSE}"
    finding = _finding(WhitepaperType.OTHER, TITLE_II, {"not_approved_statement": statement}, language="de")
    assert finding.status == "review"
    assert any("unmittelbar vor „trägt die alleinige Verantwortung“" in issue for issue in finding.issues)


def test_german_emt_statement_naming_the_offeror_is_referred_to_review():
    finding = _finding(WhitepaperType.EMT, EMT, {"not_approved_statement": GERMAN_STATEMENT}, language="de")
    assert finding.status == "review"
    assert any(
        "der emittent des kryptowerts trägt die alleinige verantwortung" in issue for issue in finding.issues
    )


@pytest.mark.parametrize("wp_type, rule_id", [(WhitepaperType.OTHER, TITLE_II), (WhitepaperType.EMT, EMT)])
def test_german_paraphrase_is_referred_to_review(wp_type: WhitepaperType, rule_id: str):
    paraphrase = (
        "Keine Aufsichtsbehörde hat dieses Dokument geprüft. Der Emittent des Kryptowerts trägt die alleinige "
        "Verantwortung für den Inhalt dieses Kryptowerte-Whitepapers."
    )
    finding = _finding(wp_type, rule_id, {"not_approved_statement": paraphrase}, language="de")
    assert finding.status == "review"
    assert any("von keiner zuständigen behörde eines mitgliedstaats" in issue for issue in finding.issues)


@pytest.mark.parametrize("wp_type, rule_id", [(WhitepaperType.OTHER, TITLE_II), (WhitepaperType.EMT, EMT)])
def test_german_opening_without_the_responsibility_sentence_is_referred_to_review(wp_type, rule_id):
    finding = _finding(wp_type, rule_id, {"not_approved_statement": GERMAN_OPENING}, language="de")
    assert finding.status == "review"
    assert any(issue.startswith("Fehlende Begriffe: ") for issue in finding.issues)


@pytest.mark.parametrize(
    ("wp_type", "rule_id", "subject"),
    [(WhitepaperType.OTHER, TITLE_II, "The offeror"), (WhitepaperType.EMT, EMT, "The issuer")],
)
def test_statement_in_the_other_language_than_the_draft_is_referred_to_review(wp_type, rule_id, subject):
    # The draft's language decides which wording the rule checks.
    english = _finding(wp_type, rule_id, {"not_approved_statement": _statement(subject)}, language="de")
    assert english.status == "review"
    assert any(issue.startswith("Fehlende Begriffe: ") for issue in english.issues)
    german = _finding(wp_type, rule_id, {"not_approved_statement": GERMAN_STATEMENT}, language="en")
    assert german.status == "review"


@pytest.mark.parametrize("value", ["ja", "Nein"])
def test_a_german_yes_no_field_value_is_not_read_as_the_statement(value: str):
    finding = _finding(WhitepaperType.OTHER, TITLE_II, {"not_approved_statement": value}, language="de")
    assert finding.status == "review"
    assert any("nur einen Ja/Nein-Wert" in issue for issue in finding.issues)


def test_absent_german_statement_still_fails_closed():
    finding = _finding(WhitepaperType.OTHER, TITLE_II, {"summary": "Zusammenfassung."}, language="de")
    assert finding.status == "missing"


@pytest.mark.parametrize("value", ["true", "TRUE", "false", "Yes"])
def test_a_yes_no_field_value_is_not_read_as_the_statement(value: str):
    finding = _finding(WhitepaperType.EMT, EMT, {"not_approved_statement": value})
    assert finding.status == "review"
    assert any("yes/no value" in issue for issue in finding.issues)


def test_rule_labels_say_that_page_placement_is_not_checked():
    for wp_type, rule_id in [(WhitepaperType.OTHER, TITLE_II), (WhitepaperType.EMT, EMT)]:
        rule = next(r for r in RULESETS[wp_type] if r.rule_id == rule_id)
        assert "first-page placement not checked" in rule.label


@pytest.mark.parametrize("filename", ["other-crypto-asset.json", "emt-token.json"])
def test_canonical_examples_carry_the_statement(filename: str):
    report = lint_whitepaper(load_whitepaper(ROOT / "examples" / filename))
    statement = next(f for f in report.findings if f.rule.rule_id.endswith("NOT_APPROVED_STATEMENT"))
    assert statement.status == "pass", statement.issues


def test_numbered_field_02_feeds_the_title_ii_check():
    whitepaper = load_whitepaper(ROOT / "examples" / "numbered-other-draft.xhtml", WhitepaperType.OTHER)
    assert whitepaper.section("not_approved_statement").startswith(
        "Statement in accordance with Article 6(3) of Regulation (EU) 2023/1114:"
    )
    report = lint_whitepaper(whitepaper)
    statement = next(f for f in report.findings if f.rule.rule_id == TITLE_II)
    assert statement.status == "pass", statement.issues


def test_numbered_field_i_02_feeds_the_emt_check(tmp_path: Path):
    rows = "".join(
        f"<tr><td>{number}</td><td>{label}</td><td>{content}</td></tr>"
        for number, label, content in [
            ("I.01", "Date of notification", "2026-03-02"),
            (
                "I.02",
                "Statement in accordance with Article 51(3) of Regulation (EU) 2023/1114",
                _statement("The issuer"),
            ),
            ("A.1", "Statutory name", "Example EMI GmbH"),
            ("B.1", "Name of the e-money token", "Example EUR"),
            ("D.1", "Holder's rights and obligations", "Redemption at any time and at par value."),
        ]
    )
    path = tmp_path / "emt.xhtml"
    path.write_text(f"<html><body><table>{rows}</table></body></html>", encoding="utf-8")
    whitepaper = load_whitepaper(path, WhitepaperType.EMT)
    assert APPROVAL in whitepaper.section("not_approved_statement")
    statement = next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == EMT)
    assert statement.status == "pass", statement.issues


def test_numbered_art_field_i_02_stays_the_risk_warning(tmp_path: Path):
    rows = "".join(
        f"<tr><td>{number}</td><td>{label}</td><td>{content}</td></tr>"
        for number, label, content in [
            ("I.02", "Statement in accordance with Article 19(4)", "The token may lose its value."),
            ("A.1", "Statutory name", "Example Issuer AG"),
            ("B.1", "Name", "Example ART"),
            ("G.1", "Description of the reserve of assets", "Bank deposits."),
        ]
    )
    path = tmp_path / "art.xhtml"
    path.write_text(f"<html><body><table>{rows}</table></body></html>", encoding="utf-8")
    whitepaper = load_whitepaper(path, WhitepaperType.ART)
    assert "not_approved_statement" not in whitepaper.sections
    assert "may lose its value" in whitepaper.section("risk_warning")


def test_statement_heading_routes_prose_drafts(tmp_path: Path):
    path = tmp_path / "draft.md"
    path.write_text(
        "# Statement in accordance with Article 6(3) of Regulation (EU) 2023/1114\n"
        f"{_statement('The offeror')}\n\n# Summary\nKey information.\n",
        encoding="utf-8",
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert APPROVAL in whitepaper.section("not_approved_statement")
    assert "not been approved" not in whitepaper.section("summary")


# Regression: the loaders keep line breaks, and Art. 6(3) gives the statement no heading.
WRAPPED_STATEMENT = """This crypto-asset white paper has not been approved by any competent
authority in any Member State of the European Union. The offeror of the crypto-asset
is solely responsible for the content of this crypto-asset white paper."""


def _statement_from_markdown(tmp_path: Path, content: str) -> str:
    path = tmp_path / "draft.md"
    path.write_text(content, encoding="utf-8")
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    statement = next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == TITLE_II)
    return statement


def test_hard_wrapped_markdown_statement_passes(tmp_path: Path):
    content = (
        "# Statement in accordance with Article 6(3) of Regulation (EU) 2023/1114\n"
        f"{WRAPPED_STATEMENT}\n\n# Summary\nKey information.\n"
    )
    statement = _statement_from_markdown(tmp_path, content)
    assert statement.status == "pass", statement.issues


def test_heading_less_first_paragraph_is_routed_to_the_statement(tmp_path: Path):
    content = f"{WRAPPED_STATEMENT}\n\n# Summary\nKey information about the offer.\n"
    statement = _statement_from_markdown(tmp_path, content)
    assert statement.status == "pass", statement.issues


def test_statement_under_an_unrelated_heading_is_routed_by_content(tmp_path: Path):
    content = f"# Important notice\n{WRAPPED_STATEMENT}\n\n# Summary\nKey information.\n"
    statement = _statement_from_markdown(tmp_path, content)
    assert statement.status == "pass", statement.issues


@pytest.mark.parametrize(
    "heading",
    [
        "Statement in accordance with Art. 6(3) of Regulation (EU) 2023/1114",
        "Erklärung gemäß Artikel 6 Absatz 3 der Verordnung (EU) 2023/1114",
    ],
)
def test_abbreviated_and_german_headings_route_to_the_statement(tmp_path: Path, heading: str):
    path = tmp_path / "draft.md"
    path.write_text(f"# {heading}\nStatement text.\n", encoding="utf-8")
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert whitepaper.section("not_approved_statement") == "Statement text."


def test_german_first_paragraph_is_routed_and_passes(tmp_path: Path):
    path = tmp_path / "entwurf.md"
    path.write_text(
        f"{GERMAN_STATEMENT}\n\n# Zusammenfassung\nDie wesentlichen Informationen.\n", encoding="utf-8"
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert whitepaper.language == "de"
    statement = next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == TITLE_II)
    assert statement.status == "pass", statement.issues
    assert whitepaper.section("not_approved_statement") == GERMAN_STATEMENT


@patch("pypdf.PdfReader")
def test_wrapped_pdf_statement_passes(mock_reader_cls, tmp_path: Path):
    # The continuation lines contain "crypto-asset" and "offeror", which the PDF heading
    # heuristic would otherwise read as new section headings.
    page = MagicMock()
    page.extract_text.return_value = (
        "Example Token White Paper\n"
        "This crypto-asset white paper has not been approved by any competent authority in any\n"
        "Member State of the European Union. The offeror of the crypto-asset is solely\n"
        "responsible for the content of this crypto-\n"
        "asset white paper.\n"
        "Summary\n"
        "Key information about the offer.\n"
    )
    mock_reader_cls.return_value = MagicMock(pages=[page])
    path = tmp_path / "draft.pdf"
    path.write_bytes(b"%PDF-1.4")
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    statement = next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == TITLE_II)
    assert statement.status == "pass", statement.issues
    assert "not been approved" not in whitepaper.section("summary")


def test_docx_statement_paragraph_without_heading_passes(tmp_path: Path):
    path = tmp_path / "draft.docx"
    document = docx.Document()
    document.add_paragraph(_statement("The offeror"))
    document.add_heading("Summary", level=1)
    document.add_paragraph("Key information about the offer.")
    document.save(path)
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    statement = next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == TITLE_II)
    assert statement.status == "pass", statement.issues


def test_xhtml_statement_paragraph_without_heading_is_routed(tmp_path: Path):
    path = tmp_path / "draft.xhtml"
    path.write_text(
        "<html><body><p>"
        + _statement("The offeror")
        + "</p><h1>Summary</h1><p>Key information.</p></body></html>",
        encoding="utf-8",
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert APPROVAL in whitepaper.section("not_approved_statement")
    assert "not been approved" not in whitepaper.section("summary")


# Regression: the XHTML loader routed only the paragraph that opens the statement, so a
# statement with its responsibility sentence in a paragraph of its own stayed under review,
# and a bold responsibility sentence was read as an "offeror" heading.
@pytest.mark.parametrize(
    ("wp_type", "rule_id", "subject"),
    [(WhitepaperType.OTHER, TITLE_II, "The offeror"), (WhitepaperType.EMT, EMT, "The issuer")],
)
@pytest.mark.parametrize(
    ("block", "heading"),
    [
        ("<p>{}</p>", "<h2>Summary</h2>"),
        ("<p><b>{}</b></p>", "<p><b>Summary</b></p>"),
        ("<div>{}</div>", "<h2>Summary</h2>"),
    ],
)
def test_xhtml_statement_split_over_two_paragraphs_is_read_whole(
    tmp_path: Path, wp_type, rule_id, subject, block, heading
):
    responsibility = _statement(subject)[len(APPROVAL) + 1 :]
    path = tmp_path / "draft.xhtml"
    path.write_text(
        "<html><body><h1>Example Token White Paper</h1>"
        + block.format(APPROVAL)
        + block.format(responsibility)
        + f"{heading}<p>Key information.</p></body></html>",
        encoding="utf-8",
    )
    whitepaper = load_whitepaper(path, wp_type)
    assert whitepaper.section("not_approved_statement") == f"{APPROVAL}\n{responsibility}"
    assert whitepaper.section("summary") == "Key information."
    assert "offeror" not in whitepaper.sections
    statement = next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == rule_id)
    assert statement.status == "pass", statement.issues


# Statement routing runs on the blocks the XHTML loader reads once each: paragraphs nested in
# a list item, and a word split by a pdf2htmlEX spacer span, still give the whole statement.
def test_xhtml_statement_in_nested_blocks_is_read_once_and_whole(tmp_path: Path):
    responsibility = _statement("The offeror")[len(APPROVAL) + 1 :]
    spaced = APPROVAL.replace("approved", 'appr<span class="_ _0"></span>oved')
    path = tmp_path / "draft.xhtml"
    path.write_text(
        "<html><head><style>._0{width:0.5px;}</style></head><body><ul><li>"
        f"<p>{spaced}</p><p>{responsibility}</p></li></ul>"
        "<h2>Summary</h2><p>Key information.</p></body></html>",
        encoding="utf-8",
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert whitepaper.section("not_approved_statement") == f"{APPROVAL}\n{responsibility}"
    assert whitepaper.section("summary") == "Key information."
    statement = next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == TITLE_II)
    assert statement.status == "pass", statement.issues


# Regression: the XHTML text extraction puts a space at every <br>, so a statement wrapped after
# the hyphen of "crypto-asset" read "crypto- asset" and was neither found nor matched.
@pytest.mark.parametrize("heading", ["", "<h2>Statement in accordance with Article 6(3)</h2>"])
@pytest.mark.parametrize("wrapped", ["This crypto-", "of this crypto-"])
def test_xhtml_statement_wrapped_after_a_hyphen_at_a_line_break_passes(tmp_path: Path, heading, wrapped):
    text = _statement("The offeror").replace(f"{wrapped}asset", f"{wrapped}<br/>\n  asset", 1)
    path = tmp_path / "draft.xhtml"
    path.write_text(
        f"<html><body>{heading}<p>{text}</p><h2>Summary</h2><p>Key information.</p></body></html>",
        encoding="utf-8",
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert whitepaper.section("not_approved_statement") == _statement("The offeror")
    statement = next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == TITLE_II)
    assert statement.status == "pass", statement.issues


def test_numbered_field_statement_wrapped_after_a_hyphen_at_a_line_break_passes(tmp_path: Path):
    wrapped = _statement("The issuer").replace("crypto-asset", "crypto-<br/>asset")
    rows = "".join(
        f"<tr><td>{number}</td><td>{label}</td><td>{content}</td></tr>"
        for number, label, content in [
            ("I.01", "Date of notification", "2026-03-02"),
            ("I.02", "Statement in accordance with Article 51(3) of Regulation (EU) 2023/1114", wrapped),
            ("A.1", "Statutory name", "Example EMI GmbH"),
            ("B.1", "Name of the e-money token", "Example EUR"),
            ("D.1", "Holder's rights and obligations", "Redemption at any time and at par value."),
        ]
    )
    path = tmp_path / "emt.xhtml"
    path.write_text(f"<html><body><table>{rows}</table></body></html>", encoding="utf-8")
    whitepaper = load_whitepaper(path, WhitepaperType.EMT)
    statement = next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == EMT)
    assert statement.status == "pass", statement.issues


# Regression: an incomplete statement swallowed the sections that followed it, so a draft
# that has a summary and a risk warning got MISSING blockers for both.
# The summary needs the warning of Art. 6(7) MiCAR, second subparagraph, to pass (COMMON.SUMMARY); the
# fixture carries it without its "Warning" label, which a loader could take for a heading.
SUMMARY_WARNING = (
    "This summary should be read as an introduction to the crypto-asset white paper. The prospective holder should "
    "base any decision to purchase this crypto-asset on the content of the crypto-asset white paper as a whole and "
    "not on the summary alone. The offer to the public of this crypto-asset does not constitute an offer or "
    "solicitation to purchase financial instruments and any such offer or solicitation can be made only by means of "
    "a prospectus or other offer documents pursuant to the applicable national law. This crypto-asset white paper "
    "does not constitute a prospectus as referred to in Regulation (EU) 2017/1129 of the European Parliament and of "
    "the Council or any other offer document pursuant to Union or national law."
)
SUMMARY_BODY = " ".join(["The summary gives key information about the offer and the token."] * 15 + [SUMMARY_WARNING])
RISK_BODY = "The crypto-asset may lose its value in part or in full."


def _sections_after_incomplete_statement(whitepaper):
    findings = {f.rule.rule_id: f for f in lint_whitepaper(whitepaper).findings}
    assert findings["COMMON.SUMMARY"].status == "pass", findings["COMMON.SUMMARY"].issues
    assert findings["COMMON.RISK_WARNING"].status != "missing"
    assert findings[TITLE_II].status == "review"
    assert "key information" not in whitepaper.section("not_approved_statement")


def test_incomplete_docx_statement_does_not_swallow_the_next_sections(tmp_path: Path):
    path = tmp_path / "draft.docx"
    document = docx.Document()
    document.add_paragraph(APPROVAL)
    document.add_heading("Summary", level=1)
    document.add_paragraph(SUMMARY_BODY)
    document.add_heading("Risk warning", level=1)
    document.add_paragraph(RISK_BODY)
    document.save(path)
    _sections_after_incomplete_statement(load_whitepaper(path, WhitepaperType.OTHER))


def test_docx_heading_ends_the_statement_even_before_a_responsibility_sentence(tmp_path: Path):
    path = tmp_path / "draft.docx"
    document = docx.Document()
    document.add_paragraph(APPROVAL)
    document.add_heading("Summary", level=1)
    document.add_paragraph("The issuer is responsible for the token. " + SUMMARY_BODY)
    document.save(path)
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert whitepaper.section("not_approved_statement") == APPROVAL
    assert whitepaper.section("summary").startswith("The issuer is responsible for the token.")


def test_incomplete_markdown_statement_does_not_swallow_the_next_sections(tmp_path: Path):
    path = tmp_path / "draft.md"
    path.write_text(
        f"{APPROVAL}\n\nSummary\n{SUMMARY_BODY}\n\n# Summary\n{SUMMARY_BODY}\n\n# Risk warning\n{RISK_BODY}\n",
        encoding="utf-8",
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert whitepaper.section("not_approved_statement") == APPROVAL
    _sections_after_incomplete_statement(whitepaper)


# Regression: an opening cut off before its full stop took in the paragraph after it, here the first
# paragraph of the summary, until a full stop, so the summary was reported missing.
CUT_OPENING = "This crypto-asset white paper has not been approved by any competent"


def test_cut_off_xhtml_opening_leaves_the_next_paragraph(tmp_path: Path):
    path = tmp_path / "draft.xhtml"
    path.write_text(
        f"<html><body><h2>Summary</h2><p>{CUT_OPENING}</p><p>Key information about the token.</p></body></html>",
        encoding="utf-8",
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert whitepaper.section("not_approved_statement") == CUT_OPENING
    assert whitepaper.section("summary") == "Key information about the token."


def test_cut_off_docx_opening_leaves_the_next_paragraph(tmp_path: Path):
    path = tmp_path / "draft.docx"
    document = docx.Document()
    document.add_heading("Summary", level=1)
    document.add_paragraph(CUT_OPENING)
    document.add_paragraph("Key information about the token.")
    document.save(path)
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert whitepaper.section("not_approved_statement") == CUT_OPENING
    assert whitepaper.section("summary") == "Key information about the token."


def test_xhtml_statement_set_a_line_per_paragraph_is_read_whole(tmp_path: Path):
    lines = [
        "This crypto-asset white paper has not been approved by any competent authority in any",
        "Member State of the European Union.",
        "The offeror of the crypto-asset is solely responsible for the content of this crypto-asset white paper.",
    ]
    path = tmp_path / "draft.xhtml"
    path.write_text(
        "<html><body>"
        + "".join(f"<div>{line}</div>" for line in lines)
        + "<h2>Summary</h2><p>Key information.</p></body></html>",
        encoding="utf-8",
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert whitepaper.section("not_approved_statement") == "\n".join(lines)
    assert whitepaper.section("summary") == "Key information."


# Regression: after a bold opening, a bold label was never a heading, so a label that names a section
# and a short sentence on responsibility after it were taken into an incomplete statement.
def test_bold_xhtml_label_after_a_bold_opening_opens_its_section(tmp_path: Path):
    body = "The management body of Example AG is responsible for this white paper."
    path = tmp_path / "draft.xhtml"
    path.write_text(
        f"<html><body><p><b>{APPROVAL}</b></p><p><b>Statement of the management body</b></p>"
        f"<p>{body}</p></body></html>",
        encoding="utf-8",
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert whitepaper.section("not_approved_statement") == APPROVAL
    assert whitepaper.section("management_statement") == body


def test_incomplete_xhtml_statement_does_not_swallow_the_next_sections(tmp_path: Path):
    path = tmp_path / "draft.xhtml"
    path.write_text(
        f"<html><body><p>{APPROVAL}</p><p>Example AG, a fictional company, prepared this draft.</p>"
        f"<h2>Summary</h2><p>{SUMMARY_BODY}</p><h2>Risk warning</h2><p>{RISK_BODY}</p></body></html>",
        encoding="utf-8",
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert whitepaper.section("not_approved_statement") == APPROVAL
    _sections_after_incomplete_statement(whitepaper)


def _pdf_whitepaper(mock_reader_cls, tmp_path: Path, text: str):
    # The mocked reader reports no fonts, so a PDF heading must be in title case or capitals
    # ("Risk Warning"), as for any PDF without font information.
    page = MagicMock()
    page.extract_text.return_value = text
    mock_reader_cls.return_value = MagicMock(pages=[page])
    path = tmp_path / "draft.pdf"
    path.write_bytes(b"%PDF-1.4")
    return load_whitepaper(path, WhitepaperType.OTHER)


@patch("pypdf.PdfReader")
def test_incomplete_pdf_statement_does_not_swallow_the_next_sections(mock_reader_cls, tmp_path: Path):
    whitepaper = _pdf_whitepaper(
        mock_reader_cls,
        tmp_path,
        "This crypto-asset white paper has not been approved by any competent authority in any\n"
        "Member State of the European Union.\n"
        f"Summary\n{SUMMARY_BODY}\nRisk Warning\n{RISK_BODY}\n",
    )
    _sections_after_incomplete_statement(whitepaper)


@patch("pypdf.PdfReader")
def test_pdf_statement_cut_off_mid_sentence_ends_at_the_heading(mock_reader_cls, tmp_path: Path):
    whitepaper = _pdf_whitepaper(
        mock_reader_cls,
        tmp_path,
        "This crypto-asset white paper has not been approved\n"
        f"Summary\n{SUMMARY_BODY}\nRisk Warning\n{RISK_BODY}\n",
    )
    assert (
        whitepaper.section("not_approved_statement") == "This crypto-asset white paper has not been approved"
    )
    _sections_after_incomplete_statement(whitepaper)


@patch("pypdf.PdfReader")
def test_statement_wrapped_in_a_narrow_pdf_column_passes(mock_reader_cls, tmp_path: Path):
    # "State of the European Union. The offeror" and "of the crypto-asset is solely
    # responsible" are short and name sections, so a heading check alone would cut the
    # statement off.
    whitepaper = _pdf_whitepaper(
        mock_reader_cls,
        tmp_path,
        "This crypto-asset white paper has not been approved\n"
        "by any competent authority in any Member\n"
        "State of the European Union. The offeror\n"
        "of the crypto-asset is solely responsible\n"
        "for the content of this crypto-asset\n"
        "white paper.\n"
        f"Summary\n{SUMMARY_BODY}\n",
    )
    statement = next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == TITLE_II)
    assert statement.status == "pass", statement.issues
    assert whitepaper.section("summary").startswith("The summary gives key information")


# The statement next to the headings that the DOCX and PDF loaders read from Heading styles, bold or
# capitals labels, heading fonts and template numbering: an incomplete statement stops at such a heading
# even where the next sentence names who is responsible.
@pytest.mark.parametrize("label", [("bold", "Summary"), ("plain", "SUMMARY")])
def test_docx_label_ends_the_statement_even_before_a_responsibility_sentence(tmp_path: Path, label):
    path = _write_docx(
        tmp_path / "draft.docx",
        [
            ("plain", APPROVAL),
            label,
            ("plain", "The issuer is responsible for the token. " + SUMMARY_BODY),
            ("bold", "Risk Warning"),
            ("plain", RISK_BODY),
        ],
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert whitepaper.section("not_approved_statement") == APPROVAL
    assert whitepaper.section("summary").startswith("The issuer is responsible for the token.")
    assert whitepaper.section("risk_warning") == RISK_BODY


def test_docx_statement_set_in_bold_passes(tmp_path: Path):
    path = _write_docx(
        tmp_path / "draft.docx",
        [
            ("bold", APPROVAL),
            (
                "bold",
                "The offeror of the crypto-asset is solely responsible for the content of this crypto-asset white paper.",
            ),
            ("large", "Summary"),
            ("plain", SUMMARY_BODY),
        ],
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    statement = next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == TITLE_II)
    assert statement.status == "pass", statement.issues


def test_pdf_heading_font_ends_the_statement_even_before_a_responsibility_sentence(tmp_path: Path):
    path = _write_pdf(
        tmp_path / "draft.pdf",
        [
            ("body", APPROVAL),
            ("large", "Summary"),
            ("body", "The issuer is responsible for the token. " + SUMMARY_BODY),
            ("large", "Risk Warning"),
            ("body", RISK_BODY),
        ],
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert " ".join(whitepaper.section("not_approved_statement").split()) == APPROVAL
    assert whitepaper.section("summary").startswith("The issuer is responsible for the token.")
    _sections_after_incomplete_statement(whitepaper)


# Regression: where pypdf read field 02's number, label and the start of its answer as one line of the
# summary table, "crypto-asset" in the answer also opened the crypto-asset section, and the answer was cut
# after that word ("white paper has not been"), so a complete statement stayed under review.
@pytest.mark.parametrize(
    ("wp_type", "rule_id", "field", "article", "subject"),
    [
        (WhitepaperType.OTHER, TITLE_II, "02", "6(3)", "The offeror"),
        (WhitepaperType.EMT, EMT, "I.02", "51(3)", "The issuer"),
    ],
)
def test_pdf_statement_on_the_line_of_its_summary_field_passes(
    tmp_path: Path, wp_type, rule_id, field, article, subject
):
    statement = _statement(subject)
    opening = "This crypto-asset white paper has not been"
    path = _write_pdf(
        tmp_path / "draft.pdf",
        [
            ("large", "Summary"),
            ("line", "01 Date of notification 2 February 2026"),
            (
                "line",
                f"{field} Statement in accordance with Article {article} of Regulation (EU) 2023/1114 {opening}",
            ),
            ("line", f"{APPROVAL[len(opening) + 1 :]} {subject}"),
            ("line", statement[len(APPROVAL) + len(subject) + 2 :]),
        ],
    )
    whitepaper = load_whitepaper(path, wp_type)
    assert statement in " ".join(whitepaper.section("not_approved_statement").split())
    assert "crypto_asset" not in whitepaper.sections
    finding = next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == rule_id)
    assert finding.status == "pass", finding.issues


# Regression: splitting a bold field 02 row added a second section-naming line in the bold font, so the
# draft was read as one that sets its headings in a heading font and lost its body-font headings.
@pytest.mark.parametrize("one_row", [False, True])
def test_pdf_bold_summary_row_keeps_the_body_font_headings(tmp_path: Path, one_row: bool):
    label = "02 Statement in accordance with Article 6(3) of Regulation (EU) 2023/1114"
    opening = "This crypto-asset white paper has not been"
    statement = _statement("The offeror")
    rows = (
        [
            ("large", "Example Token Crypto-Asset White Paper"),
            ("line", "Summary"),
            ("bold", f"{label} {statement}"),
        ]
        if one_row
        else [
            ("line", "Summary"),
            ("bold", f"{label} {opening}"),
            ("bold", f"{APPROVAL[len(opening) + 1 :]} The offeror"),
            ("bold", statement[len(APPROVAL) + len("The offeror") + 2 :]),
        ]
    )
    path = _write_pdf(
        tmp_path / "draft.pdf",
        [
            *rows,
            ("line", "Information about the Offeror"),
            (
                "body",
                "Example AG is a fictional public limited company with its registered address in Berlin.",
            ),
            ("line", "Risk Factors"),
            ("body", test_heading_detection.RISK_DETAIL),
        ],
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert "risks" in whitepaper.sections
    assert "Example AG" in whitepaper.section("offeror")
    finding = next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == TITLE_II)
    assert finding.status == "pass", finding.issues


def test_pdf_statement_set_in_bold_passes(tmp_path: Path):
    # Each line of the statement is in the bold font, so a short one ("The offeror of the crypto-asset
    # is solely") must not be read as a heading that ends it.
    path = _write_pdf(
        tmp_path / "draft.pdf",
        [
            ("bold", APPROVAL),
            ("bold", "The offeror of the crypto-asset is solely"),
            ("bold", "responsible for the content of this crypto-asset white paper."),
            ("large", "Summary"),
            ("body", SUMMARY_BODY),
        ],
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    statement = next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == TITLE_II)
    assert statement.status == "pass", statement.issues
    assert whitepaper.section("summary").startswith("The summary gives key information")


@pytest.mark.parametrize(
    "cut",
    [
        "This crypto-asset white paper has not been approved by the",
        "This crypto-asset white paper has not been approved by any compe-",
        "This crypto-asset white paper has not been approved by any competent authority in",
        "This crypto-asset white paper has not been approved by any competent authority,",
    ],
)
@patch("pypdf.PdfReader")
def test_pdf_statement_cut_off_after_a_connective_ends_at_the_heading(mock_reader_cls, tmp_path: Path, cut):
    # The heading the statement stops at is read as a heading, not as the rest of the cut sentence.
    whitepaper = _pdf_whitepaper(
        mock_reader_cls, tmp_path, f"{cut}\nSummary\n{SUMMARY_BODY}\nRisk Warning\n{RISK_BODY}\n"
    )
    assert whitepaper.section("not_approved_statement") == cut
    assert whitepaper.section("summary").startswith("The summary gives key information")
    _sections_after_incomplete_statement(whitepaper)


# A statement field left as a placeholder is reported missing, as any placeholder-only section is,
# also in a German draft.
@pytest.mark.parametrize("text", ["TBD", "[\u25cf]", "noch offen"])
@pytest.mark.parametrize(
    ("wp_type", "rule_id"), [(WhitepaperType.OTHER, TITLE_II), (WhitepaperType.EMT, EMT)]
)
def test_placeholder_statement_in_a_german_draft_is_missing(wp_type, rule_id, text):
    finding = _finding(wp_type, rule_id, {"not_approved_statement": text}, language="de")
    assert (finding.status, finding.word_count) == ("missing", 0)
    assert finding.issues == ("Abschnitt enthält nur Platzhalter wie TBD oder TBC.",)


# A statement set apart from the text around it, in bold, capitals or a larger font, carries the
# marks of a heading. Its own lines must not end it, and the sentence after it stays body text.
def _section_findings(whitepaper):
    return {f.rule.rule_id: f for f in lint_whitepaper(whitepaper).findings}


RUN_ON = [
    "This crypto-asset white paper has not been approved by any competent authority in any Member",
    "State of the European Union. The offeror of the crypto-asset is solely responsible for the",
    "content of this crypto-asset white paper. This summary should be read as an introduction to the",
    "Crypto-Asset White Paper and any decision to purchase",
    "Quillmoor Utility Tokens should be based on a consideration of the Crypto-Asset White Paper as a",
    "whole.",
]
GERMAN_RUN_ON = (
    "Dieses Kryptowerte-Whitepaper wurde von keiner zuständigen Behörde eines Mitgliedstaats der "
    "Europäischen Union genehmigt. Der Anbieter des Kryptowerts trägt die alleinige Verantwortung für "
    "den Inhalt dieses Kryptowerte-Whitepapers. Anleger sollten vor dem Kauf die Angaben zum Anbieter "
    "und zu den Risiken lesen, die in diesem Kryptowerte-Whitepaper beschrieben sind."
)


@patch("pypdf.PdfReader")
def test_pdf_sentence_after_a_complete_statement_runs_on_as_body_text(mock_reader_cls, tmp_path: Path):
    text = "\n".join(["Summary", *RUN_ON, *textwrap.wrap(SUMMARY_BODY, 90), "Risk Warning", RISK_BODY])
    whitepaper = _pdf_whitepaper(mock_reader_cls, tmp_path, text + "\n")
    findings = _section_findings(whitepaper)
    assert findings[TITLE_II].status == "pass", findings[TITLE_II].issues
    assert findings["COMMON.SUMMARY"].status == "pass", findings["COMMON.SUMMARY"].issues
    assert whitepaper.section("summary").startswith("Crypto-Asset White Paper and any decision")


def test_pdf_with_fonts_sentence_after_a_complete_statement_runs_on_as_body_text(tmp_path: Path):
    blocks = [("large", "Summary"), *[("plain", line) for line in RUN_ON], ("body", SUMMARY_BODY)]
    path = _write_pdf(tmp_path / "draft.pdf", [*blocks, ("large", "Risk Warning"), ("body", RISK_BODY)])
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert _section_findings(whitepaper)["COMMON.SUMMARY"].status == "pass"
    assert whitepaper.section("summary").startswith("Crypto-Asset White Paper and any decision")


@pytest.mark.parametrize("width", [68, 70])
@patch("pypdf.PdfReader")
def test_pdf_german_sentence_after_a_complete_statement_runs_on_as_body_text(
    mock_reader_cls, tmp_path: Path, width
):
    lines = ["Zusammenfassung", *textwrap.wrap(GERMAN_RUN_ON, width), *textwrap.wrap(SUMMARY_BODY, 90)]
    whitepaper = _pdf_whitepaper(
        mock_reader_cls, tmp_path, "\n".join([*lines, "Warnhinweis", RISK_BODY]) + "\n"
    )
    assert _section_findings(whitepaper)["COMMON.SUMMARY"].status != "missing"
    assert "Anleger sollten" in whitepaper.section("not_approved_statement") + whitepaper.section("summary")


FULL_WIDTH = [
    "The offeror of the crypto-asset is solely responsible for the content of this Crypto-Asset",
    "White Paper.",
]
NARROW = [
    "The offeror of the crypto-asset is solely",
    "responsible for the content of this crypto-asset",
    "white paper.",
]


@pytest.mark.parametrize("kind", ["bold", "large"])
@pytest.mark.parametrize(
    ("approval", "responsibility"),
    [
        (
            [
                "This crypto-asset white paper has not been approved by any competent authority in any Member",
                "State of the European Union.",
            ],
            FULL_WIDTH,
        ),
        (
            [
                "This crypto-asset white paper has not been approved",
                "by any competent authority in any Member State of",
                "the European Union.",
            ],
            NARROW,
        ),
    ],
    ids=["full-width", "narrow"],
)
def test_pdf_responsibility_sentence_set_apart_stays_in_the_statement(
    tmp_path: Path, kind, approval, responsibility
):
    blocks = [("plain", line) for line in approval] + [(kind, line) for line in responsibility]
    path = _write_pdf(
        tmp_path / "draft.pdf",
        [
            *blocks,
            ("large", "Summary"),
            ("body", SUMMARY_BODY),
            ("large", "Risk Warning"),
            ("body", RISK_BODY),
        ],
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    statement = _section_findings(whitepaper)[TITLE_II]
    assert statement.status == "pass", statement.issues
    assert whitepaper.section("offeror") == whitepaper.section("crypto_asset") == ""


@pytest.mark.parametrize("header", ["small", "plain"])
def test_pdf_part_header_on_the_next_page_does_not_end_the_statement(tmp_path: Path, monkeypatch, header):
    # A page header that names the current part ("Part A ...") changes from page to page, so it is not
    # a running header; between the statement's two sentences it is no heading.
    monkeypatch.setitem(test_heading_detection.PDF_FONTS, "small", "/F1 8 Tf")
    project = "The ledger service runs for logistics firms in three Member States. " * 12
    path = _write_pdf(
        tmp_path / "draft.pdf",
        [
            ("large", "Information about the Project"),
            ("body", project),
            (
                "plain",
                "This crypto-asset white paper has not been approved by any competent authority in any Member",
            ),
            ("plain", "State of the European Union."),
            ("plain", "Page 1"),
            ("page", ""),
            (header, "Part A Information about the Offeror"),
            (
                "plain",
                "The offeror of the crypto-asset is solely responsible for the content of this crypto-asset",
            ),
            ("plain", "white paper."),
            ("large", "Summary"),
            ("body", SUMMARY_BODY),
            ("plain", "Page 2"),
        ],
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    statement = _section_findings(whitepaper)[TITLE_II]
    assert statement.status == "pass", statement.issues
    assert not whitepaper.section("offeror").startswith("The offeror of the crypto-asset is solely")


STATEMENT_LINES = [
    "This crypto-asset white paper has not been approved by any competent",
    "authority in any Member State of the European Union. The offeror of the",
    "crypto-asset is solely responsible for the content of this crypto-asset",
    "white paper.",
]


@pytest.mark.parametrize(
    ("kind", "lines", "wp_type", "rule_id"),
    [
        ("plain", [line.upper() for line in STATEMENT_LINES], WhitepaperType.OTHER, TITLE_II),
        ("bold", STATEMENT_LINES, WhitepaperType.OTHER, TITLE_II),
        (
            "plain",
            [line.upper().replace("OFFEROR", "ISSUER") for line in STATEMENT_LINES],
            WhitepaperType.EMT,
            EMT,
        ),
    ],
    ids=["capitals", "bold", "capitals-emt"],
)
def test_docx_statement_set_a_paragraph_per_line_passes(tmp_path: Path, kind, lines, wp_type, rule_id):
    blocks = [(kind, line) for line in lines] + [("large", "Summary"), ("plain", SUMMARY_BODY)]
    whitepaper = load_whitepaper(_write_docx(tmp_path / "draft.docx", blocks), wp_type)
    statement = _section_findings(whitepaper)[rule_id]
    assert statement.status == "pass", statement.issues
    assert whitepaper.section("not_approved_statement").splitlines() == lines


RESPONSIBILITY_WITHOUT_STOP = (
    "The offeror of the crypto-asset is solely responsible for the content of this crypto-asset white paper"
)


@pytest.mark.parametrize(
    "blocks",
    [
        [("bold", APPROVAL[:-1]), ("bold", RESPONSIBILITY_WITHOUT_STOP)],
        [("plain", APPROVAL[:-1].upper()), ("plain", RESPONSIBILITY_WITHOUT_STOP.upper())],
    ],
    ids=["bold", "capitals"],
)
def test_docx_responsibility_sentence_without_full_stop_stays_in_the_statement(tmp_path: Path, blocks):
    path = _write_docx(tmp_path / "draft.docx", [*blocks, ("large", "Summary"), ("plain", SUMMARY_BODY)])
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    statement = _section_findings(whitepaper)[TITLE_II]
    assert statement.status == "pass", statement.issues
    assert "solely responsible" in whitepaper.section("not_approved_statement").lower()


def test_pdf_responsibility_sentence_without_full_stop_stays_in_the_statement(tmp_path: Path):
    blocks = [
        ("body", APPROVAL[:-1]),
        ("bold", RESPONSIBILITY_WITHOUT_STOP),
        ("large", "Summary"),
        ("body", SUMMARY_BODY),
    ]
    whitepaper = load_whitepaper(_write_pdf(tmp_path / "draft.pdf", blocks), WhitepaperType.OTHER)
    statement = _section_findings(whitepaper)[TITLE_II]
    assert statement.status == "pass", statement.issues


# The statutory responsibility sentence is recognised by its words, so its lines stay in the statement
# whatever their layout; every other line the loaders mark as a heading still ends the statement.
APPROVAL_LINES = [
    "This crypto-asset white paper has not been approved by any competent authority in any Member",
    "State of the European Union.",
]
OFFEROR_BODY = "Example Ledger S.A. is a public limited company registered in Luxembourg. " * 4


@pytest.mark.parametrize("kind", ["bold", "large"])
@pytest.mark.parametrize("responsibility", [FULL_WIDTH, NARROW], ids=["full-width", "narrow"])
def test_pdf_responsibility_sentence_set_apart_with_wide_line_spacing_stays_in_the_statement(
    tmp_path: Path, kind, responsibility
):
    # A "space" block between the lines puts them about two and a half lines apart, as double spacing does.
    spaced = [block for line in responsibility for block in ((kind, line), ("space", ""))]
    path = _write_pdf(
        tmp_path / "draft.pdf",
        [
            *[("plain", line) for line in APPROVAL_LINES],
            *spaced,
            ("large", "Summary"),
            ("body", SUMMARY_BODY),
        ],
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    statement = _section_findings(whitepaper)[TITLE_II]
    assert statement.status == "pass", statement.issues
    assert whitepaper.section("offeror") == whitepaper.section("crypto_asset") == ""


def test_pdf_heading_between_the_two_sentences_ends_the_statement(tmp_path: Path):
    path = _write_pdf(
        tmp_path / "draft.pdf",
        [
            ("body", APPROVAL),
            ("large", "Summary"),
            ("body", _statement("The offeror").removeprefix(APPROVAL + " ") + " " + SUMMARY_BODY),
        ],
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert " ".join(whitepaper.section("not_approved_statement").split()) == APPROVAL
    assert _section_findings(whitepaper)["COMMON.SUMMARY"].status == "pass"


def test_pdf_wrapped_heading_ends_an_incomplete_statement(tmp_path: Path):
    path = _write_pdf(
        tmp_path / "draft.pdf",
        [
            ("body", APPROVAL),
            ("large", "Summary"),
            ("large", "and Key Information"),
            ("body", "The issuer is responsible for the token. " + SUMMARY_BODY),
        ],
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert " ".join(whitepaper.section("not_approved_statement").split()) == APPROVAL
    # main reads the lower-case second line of the heading as summary text, so only its place is checked.
    assert "The issuer is responsible for the token." in whitepaper.section("summary")


def test_pdf_part_title_smaller_than_the_statement_ends_it_on_the_same_page(tmp_path: Path, monkeypatch):
    monkeypatch.setitem(test_heading_detection.PDF_FONTS, "plain11", "/F1 11 Tf")
    path = _write_pdf(
        tmp_path / "draft.pdf",
        [
            *[("plain11", line) for line in APPROVAL_LINES],
            ("bold", "Part A Information about the Offeror"),
            ("body", "The offeror is responsible for the offer. " + OFFEROR_BODY),
            ("large", "Summary"),
            ("body", SUMMARY_BODY),
        ],
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert " ".join(whitepaper.section("not_approved_statement").split()) == APPROVAL
    assert _section_findings(whitepaper)["ANNEX_I.A"].status != "missing"


@pytest.mark.parametrize("repeated", [True, False], ids=["page-header", "heading"])
def test_pdf_bold_line_at_the_top_of_the_next_page(tmp_path: Path, repeated):
    # A bold page header that repeats the heading its page opens does not end the statement; a bold
    # heading that opens the page does.
    page_two = [("bold", "Part A Information about the Offeror")]
    if repeated:
        page_two += [
            (
                "plain",
                "The offeror of the crypto-asset is solely responsible for the content of this crypto-asset",
            ),
            ("plain", "white paper."),
            ("large", "Part A Information about the Offeror"),
        ]
    else:
        page_two += [("plain", "The offeror is responsible for the offer.")]
    blocks = [
        ("large", "Summary"),
        ("body", SUMMARY_BODY),
        *[("plain", line) for line in APPROVAL_LINES],
        ("plain", "Page 1"),
        ("page", ""),
        *page_two,
        ("body", OFFEROR_BODY),
        ("plain", "Page 2"),
    ]
    whitepaper = load_whitepaper(_write_pdf(tmp_path / "draft.pdf", blocks), WhitepaperType.OTHER)
    findings = _section_findings(whitepaper)
    assert findings[TITLE_II].status == ("pass" if repeated else "review"), findings[TITLE_II].issues
    assert findings["ANNEX_I.A"].status != "missing"


@pytest.mark.parametrize("kind", ["subheading", "outline"])
def test_docx_heading_in_lower_case_ends_an_incomplete_statement(tmp_path: Path, kind):
    path = _write_docx(
        tmp_path / "draft.docx",
        [
            ("plain", APPROVAL),
            (kind, "a) Summary"),
            ("plain", "The issuer is responsible for the token. " + SUMMARY_BODY),
        ],
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert whitepaper.section("not_approved_statement") == APPROVAL
    assert whitepaper.section("summary").startswith("The issuer is responsible for the token.")


def test_docx_long_heading_naming_the_persons_responsible_ends_an_incomplete_statement(tmp_path: Path):
    heading = "Information about the offeror and the persons responsible for drawing up this white paper"
    path = _write_docx(
        tmp_path / "draft.docx",
        [("plain", APPROVAL), ("heading", heading), ("plain", "The offeror is responsible. " + OFFEROR_BODY)],
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert whitepaper.section("not_approved_statement") == APPROVAL
    assert _section_findings(whitepaper)["ANNEX_I.A"].status != "missing"


@pytest.mark.parametrize(
    ("kind", "responsibility"),
    [
        (
            "bold",
            [
                "The offeror of the crypto-asset is solely responsible for",
                "the content of this crypto-asset",
                "white paper.",
            ],
        ),
        (
            "plain",
            [
                "THE OFFEROR OF THE CRYPTO-ASSET IS SOLELY",
                "RESPONSIBLE FOR THE CONTENT OF THIS CRYPTO-ASSET",
                "WHITE PAPER.",
            ],
        ),
    ],
    ids=["bold", "capitals"],
)
def test_docx_responsibility_sentence_set_apart_a_paragraph_per_line_passes(
    tmp_path: Path, kind, responsibility
):
    blocks = [("plain", line) for line in APPROVAL_LINES] + [(kind, line) for line in responsibility]
    path = _write_docx(tmp_path / "draft.docx", [*blocks, ("large", "Summary"), ("plain", SUMMARY_BODY)])
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    statement = _section_findings(whitepaper)[TITLE_II]
    assert statement.status == "pass", statement.issues


# The end of the statement: a full stop inside closing quotes, emphasis or before a note mark ends the
# sentence, a numbered heading after the statement stays a heading, and a part title that names the
# offeror is not the person the responsibility sentence names.
STATUTORY = _statement("The offeror")
SUMMARY_TEXT = "This summary should be read as an introduction to the crypto-asset white paper. " * 3
RISK_TEXT = "The crypto-asset may lose its value in part or in full and may not be transferable."


def _markdown(tmp_path: Path, statement: str, heading: str = "## 1. Summary") -> Whitepaper:
    path = tmp_path / "draft.md"
    path.write_text(
        f"# Example Token White Paper\n\n{statement}\n\n{heading}\n\n{SUMMARY_TEXT}\n\n## 2. Risk Warning\n\n{RISK_TEXT}\n",
        encoding="utf-8",
    )
    return load_whitepaper(path, WhitepaperType.OTHER)


@pytest.mark.parametrize(
    "statement",
    [f"**{STATUTORY}**", f"*{STATUTORY}*", f"\u201c{STATUTORY}\u201d", f"{STATUTORY}[^1]", STATUTORY[:-1]],
    ids=["bold", "italic", "quoted", "footnote", "no-final-stop"],
)
@pytest.mark.parametrize("heading", ["## 1. Summary", "## A. Summary", "## I. Summary"])
def test_markdown_numbered_heading_after_the_statement_stays_a_heading(tmp_path: Path, statement, heading):
    whitepaper = _markdown(tmp_path, statement, heading)
    findings = _section_findings(whitepaper)
    assert findings[TITLE_II].status == "pass", findings[TITLE_II].issues
    assert "Summary" not in whitepaper.section("not_approved_statement")
    assert whitepaper.section("summary").startswith("This summary should be read")


def test_markdown_hard_wrapped_bold_statement_before_a_numbered_heading(tmp_path: Path):
    whitepaper = _markdown(tmp_path, "\n".join(textwrap.wrap(f"**{STATUTORY}**", 90)))
    assert _section_findings(whitepaper)[TITLE_II].status == "pass"
    assert whitepaper.section("summary").startswith("This summary should be read")


@pytest.mark.parametrize(
    "statement", [f"\u201c{STATUTORY}\u201d", STATUTORY[:-1]], ids=["quoted", "no-final-stop"]
)
def test_docx_numbered_heading_after_the_statement_stays_a_heading(tmp_path: Path, statement):
    path = _write_docx(
        tmp_path / "draft.docx", [("plain", statement), ("heading", "1. Summary"), ("plain", SUMMARY_TEXT)]
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert _section_findings(whitepaper)[TITLE_II].status == "pass"
    assert whitepaper.section("summary").startswith("This summary should be read")


def test_pdf_quoted_statement_before_a_heading_passes_whole(tmp_path: Path):
    path = _write_pdf(
        tmp_path / "draft.pdf",
        [
            ("body", f"\u201c{STATUTORY}\u201d"),
            ("large", "Summary"),
            ("body", SUMMARY_BODY),
            ("large", "Risk Warning"),
            ("body", RISK_BODY),
        ],
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    findings = _section_findings(whitepaper)
    assert findings[TITLE_II].status == "pass", findings[TITLE_II].issues
    assert whitepaper.section("not_approved_statement").endswith("white paper.\u201d")
    assert findings["COMMON.SUMMARY"].status == "pass"


@patch("pypdf.PdfReader")
def test_pdf_statement_with_note_marks_before_a_numbered_heading(mock_reader_cls, tmp_path: Path):
    marked_statement = STATUTORY.replace("European Union.", "European Union.1") + "2"
    lines = [*textwrap.wrap(marked_statement, 90), "1. Summary", *textwrap.wrap(SUMMARY_BODY, 90)]
    whitepaper = _pdf_whitepaper(mock_reader_cls, tmp_path, "\n".join(lines) + "\n")
    assert _section_findings(whitepaper)[TITLE_II].status == "pass"
    assert "1. Summary" not in whitepaper.section("not_approved_statement")


PART_A = "Part A \u2013 Information about the offeror or the person seeking admission to trading"
PART_A_FIELDS = "A.1 Name: Example Ledger AG. A.2 Legal form: public limited company. " * 4


@pytest.mark.parametrize(
    "sentence",
    [
        "Example Ledger AG is solely responsible for the content of this crypto-asset white paper.",
        "We are solely responsible for the content of this crypto-asset white paper.",
    ],
    ids=["company", "we"],
)
def test_part_title_naming_the_offeror_ends_an_incomplete_statement(tmp_path: Path, sentence):
    path = tmp_path / "draft.md"
    path.write_text(f"{APPROVAL}\n\n## {PART_A}\n\n{sentence} {PART_A_FIELDS}\n", encoding="utf-8")
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert whitepaper.section("not_approved_statement") == APPROVAL
    assert _section_findings(whitepaper)["ANNEX_I.A"].status != "missing"

    docx_path = _write_docx(
        tmp_path / "draft.docx",
        [("plain", APPROVAL), ("heading", PART_A), ("plain", f"{sentence} {PART_A_FIELDS}")],
    )
    whitepaper = load_whitepaper(docx_path, WhitepaperType.OTHER)
    assert whitepaper.section("not_approved_statement") == APPROVAL
    assert _section_findings(whitepaper)["ANNEX_I.A"].status != "missing"


def test_docx_capitals_responsibility_sentence_split_before_solely_passes(tmp_path: Path):
    lines = [
        "THE OFFEROR OF THE CRYPTO-ASSET IS",
        "SOLELY RESPONSIBLE FOR THE CONTENT OF THIS",
        "CRYPTO-ASSET WHITE PAPER.",
    ]
    blocks = [("plain", line) for line in APPROVAL_LINES] + [("plain", line) for line in lines]
    path = _write_docx(tmp_path / "draft.docx", [*blocks, ("large", "Summary"), ("plain", SUMMARY_BODY)])
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert _section_findings(whitepaper)[TITLE_II].status == "pass"


# A responsibility sentence with every statutory word ends the statement with its last word, whatever
# follows: no stop, a note mark, a heading in any form, body text or a run-on.
RESPONSIBILITY = (
    "The offeror of the crypto-asset is solely responsible for the content of this crypto-asset white paper."
)


@pytest.mark.parametrize(
    "tail", ["", ".\u2020", ".[1]", ".(1)"], ids=["no-stop", "dagger", "bracket", "paren"]
)
@pytest.mark.parametrize(
    ("wp_type", "rule_id", "subject"),
    [(WhitepaperType.OTHER, TITLE_II, "offeror"), (WhitepaperType.EMT, EMT, "issuer")],
)
def test_pdf_tail_on_its_own_line_before_a_heading_stays_in_the_statement(
    tmp_path: Path, tail, wp_type, rule_id, subject
):
    path = _write_pdf(
        tmp_path / "draft.pdf",
        [
            (
                "plain",
                "This crypto-asset white paper has not been approved by any competent authority in any Member State",
            ),
            (
                "plain",
                f"of the European Union. The {subject} of the crypto-asset is solely responsible for the content of this",
            ),
            ("plain", f"crypto-asset white paper{tail}"),
            ("large", "Summary"),
            ("body", SUMMARY_BODY),
        ],
    )
    whitepaper = load_whitepaper(path, wp_type)
    findings = _section_findings(whitepaper)
    assert findings[rule_id].status == "pass", findings[rule_id].issues
    assert whitepaper.section("not_approved_statement").endswith(f"crypto-asset white paper{tail}")
    assert findings["COMMON.SUMMARY"].status != "missing"


@pytest.mark.parametrize("mark", ["", "2", "\u00b2"], ids=["none", "digit", "superscript"])
@patch("pypdf.PdfReader")
def test_pdf_note_marked_statement_without_final_stop_before_a_heading(mock_reader_cls, tmp_path: Path, mark):
    # pypdf reads a superscript note mark as a digit stuck to the word ("Union.1", "white paper2").
    statement = APPROVAL.replace("Union.", "Union.1") + " " + RESPONSIBILITY[:-1] + mark
    lines = [*textwrap.wrap(statement, 90), "Summary", *textwrap.wrap(SUMMARY_BODY, 90)]
    whitepaper = _pdf_whitepaper(mock_reader_cls, tmp_path, "\n".join(lines) + "\n")
    findings = _section_findings(whitepaper)
    assert findings[TITLE_II].status == "pass", findings[TITLE_II].issues
    assert findings["COMMON.SUMMARY"].status == "pass"


@pytest.mark.parametrize("heading", ["## A.1 Name of the offeror", "## II.3 Summary"])
def test_markdown_field_number_after_a_statement_without_stop_stays_a_heading(tmp_path: Path, heading):
    path = tmp_path / "draft.md"
    body = "Example Ledger AG is a public limited company registered in Luxembourg. " * 3
    path.write_text(f"{APPROVAL[:-1]}\n\n{heading}\n\n{body}\n", encoding="utf-8")
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert heading.removeprefix("## ").split()[0] not in whitepaper.section("not_approved_statement")
    assert whitepaper.section("offeror" if "A.1" in heading else "summary").startswith("Example Ledger AG")


@pytest.mark.parametrize("mark", ["**", "*", "\u201c"], ids=["bold", "italic", "quoted"])
@pytest.mark.parametrize(
    "after",
    [
        "## Summary\n\n" + SUMMARY_TEXT,
        "**Part A \u2013 Information about the offeror**\n\n" + OFFEROR_BODY,
        SUMMARY_TEXT,
    ],
    ids=["heading", "label", "body"],
)
def test_markdown_two_paragraph_statement_without_final_stop(tmp_path: Path, mark, after):
    close = "\u201d" if mark == "\u201c" else mark
    path = tmp_path / "draft.md"
    path.write_text(
        f"{mark}{APPROVAL}{close}\n\n{mark}{RESPONSIBILITY[:-1]}{close}\n\n{after}\n", encoding="utf-8"
    )
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    statement = _section_findings(whitepaper)[TITLE_II]
    assert statement.status == "pass", statement.issues
    assert "Summary" not in whitepaper.section("not_approved_statement")
    if after.startswith("## Summary"):
        assert whitepaper.section("summary").startswith("This summary should be read")


def test_markdown_responsibility_sentence_running_on_past_the_statutory_words(tmp_path: Path):
    run_on = (
        RESPONSIBILITY[:-1]
        + " and any supplements thereto, as notified to the competent authority of the home Member State."
    )
    path = tmp_path / "draft.md"
    path.write_text(f"**{APPROVAL} {run_on}**\n\n## Summary\n\n{SUMMARY_TEXT}\n", encoding="utf-8")
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert _section_findings(whitepaper)[TITLE_II].status == "pass"
    assert whitepaper.section("summary").startswith("This summary should be read")


@pytest.mark.parametrize(
    ("kind", "lines", "wp_type", "rule_id"),
    [
        (
            "bold",
            [
                "The person seeking admission to trading of the crypto-",
                "asset is solely responsible for the content of this",
                "crypto-asset white paper.",
            ],
            WhitepaperType.OTHER,
            TITLE_II,
        ),
        (
            "plain",
            [
                "THE OFFEROR OF THE CRYPTO-",
                "ASSET IS SOLELY RESPONSIBLE",
                "FOR THE CONTENT OF THIS",
                "CRYPTO-ASSET WHITE PAPER.",
            ],
            WhitepaperType.OTHER,
            TITLE_II,
        ),
        (
            "bold",
            [
                "The issuer of the crypto-",
                "asset is solely responsible for the",
                "content of this crypto-asset white paper.",
            ],
            WhitepaperType.EMT,
            EMT,
        ),
        (
            "plain",
            [
                "The offeror of the crypto-asset is solely",
                "responsible for the content of this",
                "crypto-asset white paper",
            ],
            WhitepaperType.OTHER,
            TITLE_II,
        ),
        (
            "bold",
            [
                "The offeror of the crypto-asset is solely",
                "responsible for the content of this",
                "crypto-asset white paper",
            ],
            WhitepaperType.OTHER,
            TITLE_II,
        ),
    ],
    ids=["hyphen-bold", "hyphen-capitals", "hyphen-emt", "no-stop-plain", "no-stop-bold"],
)
def test_docx_responsibility_sentence_a_paragraph_per_line_ends_with_its_last_line(
    tmp_path: Path, kind, lines, wp_type, rule_id
):
    blocks = [("plain", line) for line in APPROVAL_LINES] + [(kind, line) for line in lines]
    path = _write_docx(tmp_path / "draft.docx", [*blocks, ("bold", "Summary"), ("plain", SUMMARY_BODY)])
    whitepaper = load_whitepaper(path, wp_type)
    statement = _section_findings(whitepaper)[rule_id]
    assert statement.status == "pass", statement.issues
    assert whitepaper.section("not_approved_statement").splitlines()[-1] == lines[-1]
    assert whitepaper.section("summary").startswith("The summary gives key information")


# The statement takes whole lines or paragraphs. Text after it in its last line or paragraph, such as the
# management body's statement that Art. 6(6) and Art. 51(5) MiCAR have inserted after it, stays with it,
# so the check on that text fails closed (rule pages, Limitations).
MANAGEMENT_BODY_STATEMENT = (
    "The management body of Example Ledger AG confirms that this crypto-asset white paper complies with "
    "Title II of Regulation (EU) 2023/1114 and that, to the best of its knowledge, the information presented "
    "in it is fair, clear and not misleading and the white paper makes no omission likely to affect its import."
)
RISK_WARNING_STATEMENTS = (
    "The crypto-asset may lose its value in part or in full, may not always be transferable and may not be "
    "liquid. It is not covered by the investor compensation schemes under Directive 97/9/EC or the deposit "
    "guarantee schemes under Directive 2014/49/EU."
)
RUN_ON_CASES = [
    ("Statement of the management body", MANAGEMENT_BODY_STATEMENT, "COMMON.MANAGEMENT_STATEMENT"),
    ("Risk warning", RISK_WARNING_STATEMENTS, "COMMON.RISK_WARNING"),
    ("Summary", SUMMARY_BODY, "COMMON.SUMMARY"),
]
FORMATS = ["md", "docx", "xhtml", "pdf"]


def _draft(tmp_path: Path, fmt: str, blocks: list[tuple[str, str]]) -> Path:
    """A draft in the given format from ("heading", "bold" or "plain", text) blocks, a paragraph or line each."""
    if fmt == "md":
        markup = {"heading": "## {}", "bold": "**{}**", "plain": "{}"}
        path = tmp_path / "draft.md"
        path.write_text("\n\n".join(markup[kind].format(text) for kind, text in blocks) + "\n", encoding="utf-8")
        return path
    if fmt == "docx":
        return _write_docx(tmp_path / "draft.docx", blocks)
    if fmt == "xhtml":
        markup = {"heading": "<h2>{}</h2>", "bold": "<p><b>{}</b></p>", "plain": "<p>{}</p>"}
        body = "".join(markup[kind].format(text) for kind, text in blocks)
        path = tmp_path / "draft.xhtml"
        path.write_text(f'<html xmlns="http://www.w3.org/1999/xhtml"><body>{body}</body></html>', encoding="utf-8")
        return path
    # A PDF sets its headings in a larger font, and a draft has at least two of them.
    pdf_blocks = [("large", text.title()) if kind == "heading" else ("body", text) for kind, text in blocks]
    return _write_pdf(tmp_path / "draft.pdf", [*pdf_blocks, ("large", "Language"), ("body", "English.")])


@pytest.mark.parametrize("fmt", ["md", "docx", "xhtml"])
@pytest.mark.parametrize(("heading", "text", "rule_id"), RUN_ON_CASES, ids=["management", "risk", "summary"])
def test_text_after_the_statement_in_its_paragraph_stays_with_it_and_fails_closed(
    tmp_path: Path, fmt, heading, text, rule_id
):
    path = _draft(tmp_path, fmt, [("heading", heading), ("plain", f"{STATUTORY} {text}")])
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    findings = _section_findings(whitepaper)
    assert findings[TITLE_II].status == "pass", findings[TITLE_II].issues
    assert text in whitepaper.section("not_approved_statement")
    assert findings[rule_id].status == "missing"


@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize("width", [40, 45, 50])
@pytest.mark.parametrize(
    ("wp_type", "rule_id", "subject"),
    [(WhitepaperType.OTHER, TITLE_II, "The offeror"), (WhitepaperType.EMT, EMT, "The issuer")],
    ids=["title-ii", "emt"],
)
def test_statement_whose_opening_wraps_before_approved_is_found(tmp_path: Path, fmt, width, wp_type, rule_id, subject):
    # A narrow column, a box or a statement set a line per paragraph breaks "This crypto-asset white paper
    # has not been approved" before its last word.
    statement = _statement(subject)
    lines = textwrap.wrap(statement, width)
    assert "approved" not in lines[0]
    summary = SUMMARY_BODY + (
        " The holders of this e-money token have a right of redemption at any time and at par value."
        if wp_type is WhitepaperType.EMT
        else ""
    )
    blocks = [("plain", line) for line in lines] + [("heading", "Summary"), ("plain", summary)]
    whitepaper = load_whitepaper(_draft(tmp_path, fmt, blocks), wp_type)
    findings = _section_findings(whitepaper)
    assert findings[rule_id].status == "pass", findings[rule_id].issues
    # Read as the checks read it: a word broken after its hyphen at a line end is joined.
    joined = re.sub(r"-[ \t]*\n\s*", "-", whitepaper.section("not_approved_statement"))
    assert " ".join(joined.split()) == statement
    assert findings["COMMON.SUMMARY"].status == "pass", findings["COMMON.SUMMARY"].issues


# Table 2 field 02 and Table 4 field I.02 of Implementing Regulation (EU) 2024/2984 word the German
# responsibility sentence for each person (GERMAN_RESPONSIBILITY above). Set apart in bold a line per
# paragraph, every line stays in the statement.
@pytest.mark.parametrize("fmt", ["docx", "xhtml"])
@pytest.mark.parametrize("person", sorted(GERMAN_RESPONSIBILITY))
def test_german_responsibility_sentence_set_in_bold_a_line_per_paragraph_stays_in_the_statement(
    tmp_path: Path, fmt, person
):
    wp_type, sentence = GERMAN_RESPONSIBILITY[person]
    blocks = [
        ("plain", GERMAN_OPENING),
        *[("bold", line) for line in textwrap.wrap(sentence, 40)],
        ("heading", "Zusammenfassung"),
        ("plain", SUMMARY_BODY),
    ]
    whitepaper = load_whitepaper(_draft(tmp_path, fmt, blocks), wp_type)
    joined = re.sub(r"-[ \t]*\n\s*", "-", whitepaper.section("not_approved_statement"))
    assert " ".join(joined.split()) == f"{GERMAN_OPENING} {sentence}"
    assert set(whitepaper.sections) == {"not_approved_statement", "summary"}
    assert whitepaper.section("summary") == SUMMARY_BODY


# Under the statement's own label (Table 2 field 02, Table 4 field I.02) the text after the statement stays
# with it, in order, so a statement wrapped over several lines keeps its statutory wording.
LABELS = {
    WhitepaperType.OTHER: (TITLE_II, "The offeror", "Statement in accordance with Article 6(3) of Regulation (EU) 2023/1114"),
    WhitepaperType.EMT: (EMT, "The issuer", "Statement in accordance with Article 51(3) of Regulation (EU) 2023/1114"),
}


@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize("wp_type", [WhitepaperType.OTHER, WhitepaperType.EMT], ids=["title-ii", "emt"])
def test_text_after_a_labelled_statement_stays_after_it(tmp_path: Path, fmt, wp_type):
    rule_id, subject, label = LABELS[wp_type]
    statement = _statement(subject)
    lines = textwrap.wrap(statement, 60)
    lines[-1] += " See also Part I."
    blocks = [("heading", label), *[("plain", line) for line in lines], ("heading", "Summary"), ("plain", SUMMARY_BODY)]
    whitepaper = load_whitepaper(_draft(tmp_path, fmt, blocks), wp_type)
    finding = _section_findings(whitepaper)[rule_id]
    assert finding.status == "pass", finding.issues
    assert " ".join(whitepaper.section("not_approved_statement").split()) == f"{statement} See also Part I."


@pytest.mark.parametrize("fmt", FORMATS)
def test_text_after_a_statement_above_the_first_heading_stays_with_it(tmp_path: Path, fmt):
    # Before the first section heading no section is open, so the text after the statement in its last line
    # stays with it, where the LEI checks still read it.
    base = "9999SYNTH0000ZZQ01"
    valid = base + check_digits_for(base)
    broken = base + f"{(int(valid[-2:]) + 1) % 100:02d}"
    blocks = [
        ("plain", f"{STATUTORY} LEI {broken}."),
        ("heading", "Information about the offeror"),
        ("plain", f"Example Ledger AG, LEI {valid}, is the offeror of the crypto-asset."),
    ]
    whitepaper = load_whitepaper(_draft(tmp_path, fmt, blocks), WhitepaperType.OTHER)
    assert broken in whitepaper.section("not_approved_statement")
    assert _section_findings(whitepaper)["COMMON.LEI_CHECK_DIGITS"].status == "review"


@pytest.mark.parametrize("fmt", ["md", "docx", "xhtml"])
@pytest.mark.parametrize("heading", [[], [("heading", "Summary")]], ids=["no-heading", "summary"])
@pytest.mark.parametrize(
    ("wp_type", "rule_id", "subject", "person"),
    [(WhitepaperType.OTHER, TITLE_II, "The offeror", "Anbieter"), (WhitepaperType.EMT, EMT, "The issuer", "Emittent")],
    ids=["title-ii", "emt"],
)
def test_bilingual_statement_in_one_paragraph_stays_whole(tmp_path: Path, fmt, heading, wp_type, rule_id, subject, person):
    # A bilingual first page may give the statement in German and then in English in one paragraph.
    german = f"{GERMAN_OPENING} Der {person} des Kryptowerts {GERMAN_CLAUSE}"
    english = _statement(subject)
    blocks = [*heading, ("plain", f"{german} {english} {SUMMARY_BODY}"), ("heading", "Language"), ("plain", "English.")]
    whitepaper = load_whitepaper(_draft(tmp_path, fmt, blocks), wp_type)
    finding = _section_findings(whitepaper)[rule_id]
    assert finding.status == "pass", finding.issues
    statement = " ".join(whitepaper.section("not_approved_statement").split())
    assert statement.startswith(f"{german} {english}")
    assert english not in whitepaper.section("summary")


@pytest.mark.parametrize("fmt", FORMATS)
def test_reworded_responsibility_sentence_with_an_abbreviation_stays_with_the_statement(tmp_path: Path, fmt):
    # "Inc." reads as a stop, so where the clause words are missing the statement's end is uncertain and its
    # line stays with it; its words must not lift the risk warning over its minimum length.
    paragraph = (
        f"{APPROVAL} Example Bank Inc. bears sole responsibility for its content. The token is not covered "
        "by investor compensation or deposit guarantee schemes."
    )
    blocks = [("heading", "Risk warning"), ("plain", paragraph), ("heading", "Language"), ("plain", "English.")]
    whitepaper = load_whitepaper(_draft(tmp_path, fmt, blocks), WhitepaperType.EMT)
    assert _section_findings(whitepaper)["COMMON.RISK_WARNING"].status != "pass"
    assert "Example Bank Inc." in whitepaper.section("not_approved_statement")


@pytest.mark.parametrize("fmt", FORMATS)
def test_opening_broken_after_its_hyphen_is_read_whole(tmp_path: Path, fmt):
    lines = ["This crypto-", *textwrap.wrap(STATUTORY.removeprefix("This crypto-"), 60)]
    blocks = [*[("plain", line) for line in lines], ("heading", "Summary"), ("plain", SUMMARY_BODY)]
    whitepaper = load_whitepaper(_draft(tmp_path, fmt, blocks), WhitepaperType.OTHER)
    finding = _section_findings(whitepaper)[TITLE_II]
    assert finding.status == "pass", finding.issues


@pytest.mark.parametrize("fmt", ["md", "docx", "xhtml"])
def test_separator_line_above_the_statement_is_not_part_of_it(tmp_path: Path, fmt):
    blocks = [("plain", "* * *"), ("plain", STATUTORY), ("heading", "Summary"), ("plain", SUMMARY_BODY)]
    whitepaper = load_whitepaper(_draft(tmp_path, fmt, blocks), WhitepaperType.OTHER)
    assert " ".join(whitepaper.section("not_approved_statement").split()) == STATUTORY


# A German draft carries the German statement (GERMAN_RESPONSIBILITY above), and its loaders find it as they find
# the English one. The German body text is synthetic; it makes the draft read as German.
GERMAN_SUMMARY_BODY = " ".join(
    ["Die Zusammenfassung gibt wesentliche Informationen über das Angebot und den Kryptowert."] * 12
)


@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize("width", [40, 50])
@pytest.mark.parametrize("person", sorted(GERMAN_RESPONSIBILITY))
def test_german_statement_whose_opening_wraps_before_genehmigt_is_found(tmp_path: Path, fmt, width, person):
    # A narrow column, a box or a statement set a line per paragraph breaks the opening sentence before
    # "genehmigt", and "Kryptowerte-" / "Whitepaper" after its hyphen.
    wp_type, sentence = GERMAN_RESPONSIBILITY[person]
    rule_id = EMT if wp_type is WhitepaperType.EMT else TITLE_II
    statement = f"{GERMAN_OPENING} {sentence}"
    lines = textwrap.wrap(statement, width)
    assert "genehmigt" not in lines[0]
    blocks = [("plain", line) for line in lines] + [("heading", "Zusammenfassung"), ("plain", GERMAN_SUMMARY_BODY)]
    whitepaper = load_whitepaper(_draft(tmp_path, fmt, blocks), wp_type)
    assert whitepaper.language == "de"
    finding = _section_findings(whitepaper)[rule_id]
    assert finding.status == "pass", finding.issues
    # Read as the checks read it: a word broken after its hyphen at a line end is joined.
    joined = re.sub(r"-[ \t]*\n\s*", "-", whitepaper.section("not_approved_statement"))
    assert " ".join(joined.split()) == statement
    # A PDF wraps the body over lines.
    assert " ".join(whitepaper.section("summary").split()) == GERMAN_SUMMARY_BODY


@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize(
    ("wp_type", "rule_id", "label"),
    [
        (WhitepaperType.OTHER, TITLE_II, "Erklärung gemäß Artikel 6 Absatz 3 der Verordnung (EU) 2023/1114"),
        (WhitepaperType.EMT, EMT, "Erklärung gemäß Artikel 51 Absatz 3 der Verordnung (EU) 2023/1114"),
    ],
    ids=["title-ii", "emt"],
)
def test_german_statement_under_its_german_label_passes(tmp_path: Path, fmt, wp_type, rule_id, label):
    # The German labels of Table 2 field 02 and Table 4 field I.02.
    person = "emittent" if wp_type is WhitepaperType.EMT else "betreiber"
    statement = f"{GERMAN_OPENING} {GERMAN_RESPONSIBILITY[person][1]}"
    blocks = [
        ("heading", label),
        *[("plain", line) for line in textwrap.wrap(statement, 60)],
        ("heading", "Zusammenfassung"),
        ("plain", GERMAN_SUMMARY_BODY),
    ]
    whitepaper = load_whitepaper(_draft(tmp_path, fmt, blocks), wp_type)
    finding = _section_findings(whitepaper)[rule_id]
    assert finding.status == "pass", finding.issues
    # A PDF wraps the body over lines.
    assert " ".join(whitepaper.section("summary").split()) == GERMAN_SUMMARY_BODY


# Regression guard for the German opening: a paragraph cut off before its full stop takes in the paragraph after it
# only while that one carries on the opening sentence word for word.
GERMAN_CUT_OPENING = "Dieses Kryptowerte-Whitepaper wurde von keiner zuständigen Behörde eines"


@pytest.mark.parametrize("fmt", ["docx", "xhtml"])
def test_cut_off_german_opening_leaves_the_next_paragraph(tmp_path: Path, fmt):
    body = "Wesentliche Informationen über das Angebot und den Kryptowert."
    blocks = [("heading", "Zusammenfassung"), ("plain", GERMAN_CUT_OPENING), ("plain", body)]
    whitepaper = load_whitepaper(_draft(tmp_path, fmt, blocks), WhitepaperType.OTHER)
    assert whitepaper.section("not_approved_statement") == GERMAN_CUT_OPENING
    assert whitepaper.section("summary") == body
    assert _section_findings(whitepaper)[TITLE_II].status == "review"


@pytest.mark.parametrize(
    ("wp_type", "rule_id", "number", "label", "person"),
    [
        (
            WhitepaperType.OTHER,
            TITLE_II,
            "02",
            "Erklärung gemäß Artikel 6 Absatz 3 der Verordnung (EU) 2023/1114",
            "person",
        ),
        (
            WhitepaperType.EMT,
            EMT,
            "I.02",
            "Erklärung gemäß Artikel 51 Absatz 3 der Verordnung (EU) 2023/1114",
            "emittent",
        ),
    ],
    ids=["title-ii", "emt"],
)
def test_german_statement_in_a_numbered_field_draft_passes(tmp_path: Path, wp_type, rule_id, number, label, person):
    statement = f"{GERMAN_OPENING} {GERMAN_RESPONSIBILITY[person][1]}"
    rows = [
        (number, label, statement),
        ("A.1", "Name", "Beispiel Kryptowerte GmbH, eine erfundene Gesellschaft."),
        ("E.1", "Öffentliches Angebot oder Zulassung zum Handel", "Öffentliches Angebot der Token."),
        ("F.1", "Art des Kryptowerts", "Ein Utility-Token, der nur in diesem Beispiel vorkommt."),
    ]
    cells = "".join(f"<tr><td>{n}</td><td>{field}</td><td>{answer}</td></tr>" for n, field, answer in rows)
    path = tmp_path / "entwurf.xhtml"
    path.write_text(f"<html><body><table>{cells}</table></body></html>", encoding="utf-8")
    whitepaper = load_whitepaper(path, wp_type)
    assert statement in whitepaper.section("not_approved_statement")
    finding = _section_findings(whitepaper)[rule_id]
    assert finding.status == "pass", finding.issues


@pytest.mark.parametrize("fmt", FORMATS)
def test_german_opening_broken_after_its_hyphen_is_read_whole(tmp_path: Path, fmt):
    lines = ["Dieses Kryptowerte-", *textwrap.wrap(GERMAN_STATEMENT.removeprefix("Dieses Kryptowerte-"), 60)]
    blocks = [*[("plain", line) for line in lines], ("heading", "Zusammenfassung"), ("plain", GERMAN_SUMMARY_BODY)]
    whitepaper = load_whitepaper(_draft(tmp_path, fmt, blocks), WhitepaperType.OTHER)
    finding = _section_findings(whitepaper)[TITLE_II]
    assert finding.status == "pass", finding.issues


# Regression: the statement word for word went to review or was reported missing where the draft sets its
# hyphens as U+2010 or U+2011, carries soft hyphens or zero-width characters, or gives an umlaut as a letter
# and a combining mark. None of them changes the statutory words.
CHARACTERS = {
    "hyphen U+2010": lambda text: text.replace("-", "\u2010"),
    "non-breaking hyphen U+2011": lambda text: text.replace("-", "\u2011"),
    "soft hyphens": lambda text: re.sub(r"(?<=[^\W\d_]{4})(?=[^\W\d_]{4})", "\u00ad", text),
    "zero-width space": lambda text: text.replace("-", "-\u200b"),
    "combining marks": lambda text: unicodedata.normalize("NFD", text),
}
CHARACTER_CASES = [
    (WhitepaperType.OTHER, TITLE_II, "en", STATUTORY),
    (WhitepaperType.EMT, EMT, "en", _statement("The issuer")),
    (WhitepaperType.OTHER, TITLE_II, "de", GERMAN_STATEMENT),
    (WhitepaperType.EMT, EMT, "de", f"{GERMAN_OPENING} {GERMAN_RESPONSIBILITY['emittent'][1]}"),
]
CHARACTER_IDS = ["title-ii", "emt", "title-ii-de", "emt-de"]


@pytest.mark.parametrize("characters", sorted(CHARACTERS))
@pytest.mark.parametrize(("wp_type", "rule_id", "language", "statement"), CHARACTER_CASES, ids=CHARACTER_IDS)
def test_statement_set_in_other_characters_passes(wp_type, rule_id, language, statement, characters):
    text = CHARACTERS[characters](statement)
    finding = _finding(wp_type, rule_id, {"not_approved_statement": text}, language=language)
    assert finding.status == "pass", finding.issues


@pytest.mark.parametrize("characters", sorted(CHARACTERS))
@pytest.mark.parametrize("fmt", ["md", "docx", "xhtml"])
@pytest.mark.parametrize("width", [None, 45], ids=["paragraph", "a line per paragraph"])
@pytest.mark.parametrize(("wp_type", "rule_id", "language", "statement"), CHARACTER_CASES, ids=CHARACTER_IDS)
def test_statement_set_in_other_characters_is_found_whole(
    tmp_path: Path, fmt, width, wp_type, rule_id, language, statement, characters
):
    # Without a heading of its own, and with the next section left as it is.
    heading, body = ("Zusammenfassung", GERMAN_SUMMARY_BODY) if language == "de" else ("Summary", SUMMARY_BODY)
    lines = [CHARACTERS[characters](line) for line in (textwrap.wrap(statement, width) if width else [statement])]
    blocks = [*[("plain", line) for line in lines], ("heading", heading), ("plain", body)]
    whitepaper = load_whitepaper(_draft(tmp_path, fmt, blocks), wp_type)
    finding = _section_findings(whitepaper)[rule_id]
    assert finding.status == "pass", finding.issues
    assert whitepaper.section("not_approved_statement").splitlines() == lines
    assert whitepaper.section("summary") == body


@pytest.mark.parametrize("characters", sorted(CHARACTERS))
@pytest.mark.parametrize("statement", [STATUTORY, GERMAN_STATEMENT], ids=["en", "de"])
def test_responsibility_lines_set_as_headings_in_other_characters_stay_in_the_statement(statement, characters):
    # The lines of the responsibility sentence are recognised by their words, so a heading font does not end
    # the statement there, whichever hyphen or umlaut they are set in.
    opening, _, responsibility = statement.partition(". ")
    lines = [f"{opening}.", *textwrap.wrap(responsibility, 40)]
    draft = [*[CHARACTERS[characters](line) for line in lines], "Summary", "Text."]
    assert statement_extent(draft, 0, lambda index: index > 0) == len(lines)


@pytest.mark.parametrize("fmt", ["md", "docx", "xhtml"])
@pytest.mark.parametrize("hyphen", ["\u2010", "\u2011"])
@pytest.mark.parametrize(
    ("first", "statement", "heading", "body"),
    [
        ("This crypto-", STATUTORY, "Summary", SUMMARY_BODY),
        ("Dieses Kryptowerte-", GERMAN_STATEMENT, "Zusammenfassung", GERMAN_SUMMARY_BODY),
    ],
    ids=["en", "de"],
)
def test_opening_broken_after_a_unicode_hyphen_is_read_whole(
    tmp_path: Path, fmt, hyphen, first, statement, heading, body
):
    lines = [first, *textwrap.wrap(statement.removeprefix(first), 60, break_on_hyphens=False)]
    blocks = [*[("plain", line.replace("-", hyphen)) for line in lines], ("heading", heading), ("plain", body)]
    whitepaper = load_whitepaper(_draft(tmp_path, fmt, blocks), WhitepaperType.OTHER)
    finding = _section_findings(whitepaper)[TITLE_II]
    assert finding.status == "pass", finding.issues


@pytest.mark.parametrize(
    "lines",
    [
        [
            "This crypto\u2011asset white paper has not been ap\u00ad",
            "proved by any competent authority in any Member State of the European Union.",
            "The offeror of the crypto\u2011asset is solely respon\u00ad",
            "sible for the content of this crypto\u2011asset white paper.",
            "Summary",
            SUMMARY_BODY,
        ],
        [
            "Dieses Kryptowerte\u2011Whitepaper wurde von keiner zustän\u00ad",
            "digen Behörde eines Mitgliedstaats der Europäischen Union genehmigt.",
            "Der Anbieter des Kryptowerts trägt die alleinige Verant\u00ad",
            "wortung für den Inhalt dieses Kryptowerte\u2011Whitepapers.",
            "Zusammenfassung",
            GERMAN_SUMMARY_BODY,
        ],
        [
            # Field 02 of the summary table, with its label and the start of the answer on one line.
            "02 Erklärung gemäß Artikel 6 Absatz 3 der Verordnung (EU) 2023/1114 Dieses Kryptowerte\u2011Whitepaper",
            "wurde von keiner zuständigen Behörde eines Mitgliedstaats der Europäischen Union genehmigt. Der",
            "Anbieter des Kryptowerts trägt die alleinige Verantwortung für den Inhalt dieses",
            "Kryptowerte\u2011Whitepapers.",
            "Zusammenfassung",
            GERMAN_SUMMARY_BODY,
        ],
        # The same field, with invisible characters inside the opening words themselves.
        [
            "02 Erklärung gemäß Artikel 6 Absatz 3 der Verordnung (EU) 2023/1114 Dieses Krypto\u00adwerte-White\u00adpaper",
            "wurde von keiner zuständigen Behörde eines Mitgliedstaats der Europäischen Union genehmigt. Der",
            "Anbieter des Kryptowerts trägt die alleinige Verantwortung für den Inhalt dieses",
            "Kryptowerte-Whitepapers.",
            "Zusammenfassung",
            GERMAN_SUMMARY_BODY,
        ],
        [
            "02 Erklärung gemäß Artikel 6 Absatz 3 der Verordnung (EU) 2023/1114 Dieses Kryptowerte-\u200bWhitepaper",
            "wurde von keiner zuständigen Behörde eines Mitgliedstaats der Europäischen Union genehmigt. Der",
            "Anbieter des Kryptowerts trägt die alleinige Verantwortung für den Inhalt dieses",
            "Kryptowerte-Whitepapers.",
            "Zusammenfassung",
            GERMAN_SUMMARY_BODY,
        ],
        [
            "02 Statement in accordance with Article 6(3) of Regulation (EU) 2023/1114 This crypto-asset white pa\u00adper",
            "has not been approved by any competent authority in any Member State of the European Union.",
            "The offeror of the crypto-asset is solely responsible for the content of this crypto-asset white paper.",
            "Summary",
            SUMMARY_BODY,
        ],
    ],
    ids=[
        "en",
        "de",
        "de-field-02",
        "de-field-02-soft-hyphens",
        "de-field-02-zero-width-space",
        "en-field-02-soft-hyphen",
    ],
)
@pytest.mark.parametrize("form", ["NFC", "NFD"])
@patch("pypdf.PdfReader")
def test_pdf_statement_broken_at_soft_hyphens_is_read_whole(mock_reader_cls, tmp_path: Path, form, lines):
    page = MagicMock()
    page.extract_text.return_value = unicodedata.normalize(form, "\n".join(lines) + "\n")
    mock_reader_cls.return_value = MagicMock(pages=[page])
    path = tmp_path / "draft.pdf"
    path.write_bytes(b"%PDF-1.4")
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    finding = _section_findings(whitepaper)[TITLE_II]
    assert finding.status == "pass", finding.issues
    assert whitepaper.section("summary") == unicodedata.normalize(form, lines[-1])


@pytest.mark.parametrize("characters", sorted(CHARACTERS))
@pytest.mark.parametrize(
    ("language", "text"),
    [
        ("en", STATUTORY.replace("has not been approved", "was not approved")),
        ("en", _statement("The issuer")),
        ("de", GERMAN_STATEMENT.replace("genehmigt", "geprüft")),
        ("de", GERMAN_STATEMENT.replace("Anbieter", "Emittent")),
    ],
)
def test_other_words_in_other_characters_still_go_to_review(language, text, characters):
    finding = _finding(
        WhitepaperType.OTHER, TITLE_II, {"not_approved_statement": CHARACTERS[characters](text)}, language=language
    )
    assert finding.status == "review"
