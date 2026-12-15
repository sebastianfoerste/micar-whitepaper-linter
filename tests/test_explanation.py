"""The explanation under Art. 8(4) MiCAR (ADR 0013): field splitting, template removal, the checks, the
consistency with the white paper, the CLI and the outputs. Every fixture is synthetic."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from micar_linter import citations
from micar_linter.ci_outputs import render_annotations, render_sarif, render_summary
from micar_linter.cli import main
from micar_linter.explanation_fields import (
    _TEMPLATE_TEXT,
    FIELD_KEYS,
    FIELDS,
    clean_answer,
    split_fields,
)
from micar_linter.linter import lint_explanation
from micar_linter.report import render_json, render_text
from micar_linter.rules import EXPLANATION_RULESETS, RULESETS
from micar_linter.rules.explanation import EXPLANATION_RULE_IDS, EXPLANATION_RULES
from micar_linter.whitepaper import Whitepaper, WhitepaperType, load_explanation, load_whitepaper

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "explanation-other.md"
INCOMPLETE = ROOT / "examples" / "explanation-incomplete.md"
WHITE_PAPER = ROOT / "examples" / "other-crypto-asset.json"
ART_WHITE_PAPER = ROOT / "examples" / "art-stablecoin.json"
LEI = "9999SYNTHMESHCMP0151"


def _statuses(explanation: Whitepaper) -> dict[str, str]:
    return {finding.rule.rule_id: finding.status for finding in lint_explanation(explanation).findings}


def _label(key: str, german: bool = False) -> str:
    """The field's full label in English (the first) or German (the last)."""
    field = next(field for field in FIELDS if field.key == key)
    return field.labels[-1] if german else field.labels[0]


# The example explanation


def test_example_passes_every_check_with_its_white_paper() -> None:
    explanation = load_explanation(EXAMPLE, load_whitepaper(WHITE_PAPER))
    report = lint_explanation(explanation)
    assert report.document_kind == "explanation"
    assert {finding.status for finding in report.findings} == {"pass"}
    assert {finding.rule.rule_id for finding in report.findings} == EXPLANATION_RULE_IDS
    assert report.is_clean and not report.not_run and not report.warnings


def test_example_without_a_white_paper_leaves_the_consistency_check_unrun() -> None:
    report = lint_explanation(load_explanation(EXAMPLE))
    assert [rule.rule_id for rule in report.not_run] == ["EXPLANATION.WHITE_PAPER_CONSISTENCY"]
    assert "EXPLANATION.WHITE_PAPER_CONSISTENCY" not in {finding.rule.rule_id for finding in report.findings}
    assert any("--whitepaper" in warning for warning in report.warnings)


def test_incomplete_example_keeps_blockers_open() -> None:
    report = lint_explanation(load_explanation(INCOMPLETE, load_whitepaper(WHITE_PAPER)))
    statuses = {finding.rule.rule_id: finding.status for finding in report.findings}
    assert statuses["EXPLANATION.ISSUE_DATE"] == "missing"
    assert statuses["EXPLANATION.CONFIRMATION"] == "missing"  # "Please confirm." is the template's text
    assert statuses["EXPLANATION.NOT_ART"] == "missing"
    assert statuses["EXPLANATION.NOT_DEPOSIT"] == "review"  # N/A
    assert statuses["EXPLANATION.NOT_EMT"] == "review"  # no cross-reference
    assert statuses["EXPLANATION.WHITE_PAPER_CONSISTENCY"] == "review"
    assert len(report.blockers) == 5
    assert report.warnings == ("These fields of the template were not recognised and count as missing: not_art.",)


# Splitting a document into the fields of Annex A


def test_markdown_headings_find_every_field_of_the_example() -> None:
    answers, order = split_fields(EXAMPLE.read_text(encoding="utf-8"))
    expected = [key for key in FIELD_KEYS if key not in ("contact", "persons_annex", "other_exclusions")]
    assert [key for key in order if key != "other_exclusions"] == expected
    assert answers["issue_date"] == "2026-02-27"
    assert answers["confirmation"] == "Confirmed."
    # The heading of the brief explanation has no answer of its own; its items have.
    assert answers["other_exclusions"] == ""
    assert answers["social_security"] == "the token is no social security scheme."


def test_label_and_answer_on_one_line() -> None:
    text = (
        f"{_label('issue_date')}: 2026-02-27\n"
        f"**{_label('confirmation')}** - Yes\n"
        "Member State(s) in which the offer to the public or admission to trading will take place | DE |\n"
        "Applicable law: German law\n"
    )
    answers, _ = split_fields(text)
    assert answers == {
        "issue_date": "2026-02-27",
        "confirmation": "Yes",
        "member_states": "DE",
        "applicable_law": "German law",
    }


def test_markdown_table_rows() -> None:
    text = (
        "| Field | Explanation |\n|---|---|\n"
        f"| {_label('issue_date')} | 2026-02-27 |\n"
        f"| {_label('white_paper')} | Notified on 2026-03-02. |\n"
    )
    answers, _ = split_fields(text)
    assert answers["issue_date"] == "2026-02-27"
    assert answers["white_paper"] == "Notified on 2026-03-02."


def test_sentence_that_opens_with_label_words_is_no_label() -> None:
    answers, order = split_fields(
        "Applicable law\nGerman law. Applicable law is also named in Part I.\n"
        "Applicable law under the white paper differs from the template, which this sentence discusses.\n"
    )
    assert order == ("applicable_law",)
    assert "differs from the template" in answers["applicable_law"]


def test_german_labels_and_messages() -> None:
    text = (
        f"## {_label('issue_date', german=True)}\n\n27.02.2026\n\n"
        f"## {_label('confirmation', german=True)}\n\nBestätigt.\n\n"
        f"## {_label('member_states', german=True)}\n\nDeutschland und Österreich.\n\n"
        "## Anwendbares Recht\n\nDeutsches Recht.\n"
    )
    answers, order = split_fields(text)
    assert order == ("issue_date", "confirmation", "member_states", "applicable_law")
    explanation = Whitepaper(
        title="Synthetische Erklärung",
        type=WhitepaperType.OTHER,
        sections=answers,
        metadata={"document_kind": "explanation", "language": "de"},
    )
    statuses = _statuses(explanation)
    for rule_id in ("ISSUE_DATE", "CONFIRMATION", "MEMBER_STATES", "APPLICABLE_LAW"):
        assert statuses[f"EXPLANATION.{rule_id}"] == "pass"
    issues = {f.rule.rule_id: f.issues for f in lint_explanation(explanation).findings}
    assert issues["EXPLANATION.NOT_EMT"] == ("Abschnitt ist leer oder fehlt.",)


def test_docx_table_of_the_template(tmp_path: Path) -> None:
    docx = pytest.importorskip("docx")
    document = docx.Document()
    document.add_paragraph("Synthetic explanation")
    _, order = split_fields(EXAMPLE.read_text(encoding="utf-8"))
    answers, _ = split_fields(EXAMPLE.read_text(encoding="utf-8"))
    table = document.add_table(rows=0, cols=2)
    for key in order:
        if key == "other_exclusions":
            continue
        cells = table.add_row().cells
        cells[0].text = _label(key)
        # The guidance stays in the answer cell above the answer, as a drafter often leaves it.
        cells[1].text = "Please include: name, address, email address, and telephone number.\n" + answers[key]
    path = tmp_path / "explanation.docx"
    document.save(path)
    report = lint_explanation(load_explanation(path, load_whitepaper(WHITE_PAPER)))
    assert {finding.rule.rule_id: finding.status for finding in report.findings if not finding.passed} == {}


# Template text stays out of every answer


def test_copied_template_guidance_counts_as_missing() -> None:
    blocks = []
    for index, field in enumerate(FIELDS):
        guidance = _TEMPLATE_TEXT[index % len(_TEMPLATE_TEXT)]
        blocks.append(f"## {field.labels[0]}\n\n{guidance}\n")
    answers, _ = split_fields("\n".join(blocks))
    assert all(not answer for answer in answers.values()), answers
    explanation = Whitepaper(
        title="Blank", type=WhitepaperType.OTHER, sections=answers, metadata={"document_kind": "explanation"}
    )
    assert set(_statuses(explanation).values()) == {"missing"}


def test_guidance_broken_by_hyphens_and_a_page_header_is_removed() -> None:
    guidance = (
        "Please indicate the purported regulatory classifica-\n"
        "tion and any key points you wish to highlight in the\n"
        "SYNTHETIC RUNNING HEADER 2026\n"
        "executive summary.\n"
        "The token is a utility token."
    )
    assert clean_answer(guidance) == "SYNTHETIC RUNNING HEADER 2026\nThe token is a utility token."


def test_a_label_broken_by_a_hyphen_at_a_line_end_is_found() -> None:
    answers, order = split_fields("Date on which this explanation is is-\nsued\n2026-02-27\n")
    assert order == ("issue_date",)
    assert answers["issue_date"] == "2026-02-27"


def test_no_label_recognised_gives_a_note_and_every_check_missing(tmp_path: Path) -> None:
    path = tmp_path / "notes.md"
    path.write_text("# Our analysis\n\nThe token is a utility token.\n", encoding="utf-8")
    explanation = load_explanation(path)
    assert explanation.metadata["extraction_notes"][0].startswith("No field label of the template")
    assert set(_statuses(explanation).values()) == {"missing"}


# The checks


def _json_explanation(tmp_path: Path, sections: dict[str, str], **extra: object) -> Path:
    path = tmp_path / "explanation.json"
    path.write_text(
        json.dumps({"title": "Synthetic explanation", "type": "other", "sections": sections, **extra}),
        encoding="utf-8",
    )
    return path


def test_persons_in_the_annexed_table_alone(tmp_path: Path) -> None:
    sections = {
        "persons": "Please use the Annex to this template for the provision of this information.",
        "persons_annex": f"Synthetic Labs GmbH, LEI {LEI}, legal@synthetic.example, +49 30 0000 0000",
    }
    statuses = _statuses(load_explanation(_json_explanation(tmp_path, sections)))
    assert statuses["EXPLANATION.PERSONS"] == "pass"


def test_persons_count_malformed_and_failing_leis_without_quoting_them(tmp_path: Path) -> None:
    broken = LEI[:-2] + ("00" if LEI[-2:] != "00" else "01")
    sections = {"persons": f"Synthetic Labs GmbH, LEI {broken}, legal@synthetic.example, +49 30 0000 0000"}
    finding = next(
        f
        for f in lint_explanation(load_explanation(_json_explanation(tmp_path, sections))).findings
        if f.rule.rule_id == "EXPLANATION.PERSONS"
    )
    assert finding.status == "review"
    assert finding.issues == ("1 LEI(s) fail the check digit test (ISO 17442, MOD 97-10).",)
    assert broken not in " ".join(finding.issues)


def test_other_exclusions_under_labels_report_unanswered_items(tmp_path: Path) -> None:
    sections = {
        "securitisation": "No securitisation position.",
        "insurance": "No insurance product.",
        "pension_product": "N/A",
        "occupational_pension": "",
    }
    finding = next(
        f
        for f in lint_explanation(load_explanation(_json_explanation(tmp_path, sections))).findings
        if f.rule.rule_id == "EXPLANATION.OTHER_EXCLUSIONS"
    )
    assert finding.status == "review"
    assert finding.issues == (
        "No answer under its label: occupational pension schemes (point (g)).",
        "Marked not applicable where the template asks for a confirmation: pension products (point (f)).",
        "The brief explanation does not address: individual pension products (point (h)); pan-European "
        "personal pension products (point (i)); social security schemes (point (j)).",
    )


@pytest.mark.parametrize(
    ("answer", "status"),
    [("Confirmed.", "pass"), ("Yes", "pass"), ("Not confirmed.", "review"), ("We will see.", "review")],
)
def test_confirmation(tmp_path: Path, answer: str, status: str) -> None:
    statuses = _statuses(load_explanation(_json_explanation(tmp_path, {"confirmation": answer})))
    assert statuses["EXPLANATION.CONFIRMATION"] == status


def test_cross_reference_needs_a_capital_part_letter(tmp_path: Path) -> None:
    base = (
        "The token does not purport to maintain a stable value by reference to an official currency, and "
        "its price follows supply and demand with no reserve and no redemption at par for any holder. "
    )
    for tail, status in (("See Part D of the white paper.", "pass"), ("It is no part a of the white paper.", "review")):
        statuses = _statuses(load_explanation(_json_explanation(tmp_path, {"not_emt": base + tail})))
        assert statuses["EXPLANATION.NOT_EMT"] == status, tail


# Consistency with the white paper


def test_consistency_compares_date_regime_and_leis(tmp_path: Path) -> None:
    sections = {"white_paper": "Notified on 2026-03-02.", "persons": f"MeshCompute Labs UG, LEI {LEI}."}
    path = _json_explanation(tmp_path, sections)

    def consistency(white_paper: Path, changes: dict[str, str] | None = None) -> tuple[str, tuple[str, ...]]:
        if changes:
            path.write_text(
                json.dumps({"type": "other", "sections": {**sections, **changes}}), encoding="utf-8"
            )
        report = lint_explanation(load_explanation(path, load_whitepaper(white_paper)))
        finding = next(f for f in report.findings if f.rule.rule_id == "EXPLANATION.WHITE_PAPER_CONSISTENCY")
        return finding.status, finding.issues

    assert consistency(WHITE_PAPER) == ("pass", ())
    status, issues = consistency(WHITE_PAPER, {"white_paper": "Notified on 2026-03-09."})
    assert status == "review"
    assert issues == ("The date in field 6 of the explanation is not the white paper's notification date.",)
    status, issues = consistency(WHITE_PAPER, {"persons": "MeshCompute Labs UG, no LEI given."})
    assert issues == (
        "The white paper gives an LEI for the offeror or the operator; the explanation gives none for the "
        "persons on whose behalf it is issued.",
    )
    status, issues = consistency(ART_WHITE_PAPER, {"persons": f"MeshCompute Labs UG, LEI {LEI}."})
    assert status == "review"
    assert issues[0].startswith("The white paper given is drawn up for an ART;")
    assert any("do not appear in the white paper" in issue for issue in issues)
    # Nothing to compare: neither field 6 nor the persons hold an answer.
    status, _ = consistency(WHITE_PAPER, {"white_paper": "", "persons": ""})
    assert status == "missing"


def test_json_cannot_supply_the_white_paper_or_the_document_kind(tmp_path: Path) -> None:
    path = _json_explanation(
        tmp_path,
        {"white_paper": "Notified on 2026-03-02."},
        reference_whitepaper={"type": "other", "notification_date": "2026-03-02", "text": "", "party_text": ""},
        document_kind="white_paper",
    )
    explanation = load_explanation(path)
    assert "reference_whitepaper" not in explanation.metadata
    assert explanation.metadata["document_kind"] == "explanation"
    assert [rule.rule_id for rule in lint_explanation(explanation).not_run] == [
        "EXPLANATION.WHITE_PAPER_CONSISTENCY"
    ]


def test_json_type_must_be_other(tmp_path: Path) -> None:
    path = _json_explanation(tmp_path, {}, type="art")
    with pytest.raises(SystemExit, match="'type' must be 'other'"):
        load_explanation(path)


def test_json_unknown_section_keys_are_counted_not_echoed(tmp_path: Path) -> None:
    explanation = load_explanation(_json_explanation(tmp_path, {"secret_key_name": "x"}))
    assert explanation.metadata["extraction_notes"] == (
        "1 section key(s) of the JSON file are no field of the template and are not read.",
    )


# Rules and citations


def test_rules_are_kept_apart_from_the_white_paper_rule_sets() -> None:
    assert EXPLANATION_RULESETS == {WhitepaperType.OTHER: EXPLANATION_RULES}
    white_paper_ids = {rule.rule_id for rules in RULESETS.values() for rule in rules}
    assert not white_paper_ids & EXPLANATION_RULE_IDS
    assert len(EXPLANATION_RULE_IDS) == len(EXPLANATION_RULES) == 16


def test_citations_render_in_english_with_the_guidelines_link() -> None:
    for rule in EXPLANATION_RULES:
        english = citations.to_english(rule.citation)
        assert "Joint Guidelines JC/GL/2024/28, Annex A" in english
        assert "Abs." not in english and "Buchst." not in english and "i.V.m." not in english
        urls = citations.source_urls(rule.citation)
        assert any("eur-lex.europa.eu" in url for url in urls)
        assert any("Art%2097%20Guidelines" in url for url in urls)
    other = next(rule for rule in EXPLANATION_RULES if rule.rule_id == "EXPLANATION.OTHER_EXCLUSIONS")
    assert citations.to_english(other.citation) == (
        "Art. 8(4), point (a) in conjunction with Art. 2(4), points (d) to (j) MiCAR; Joint Guidelines "
        "JC/GL/2024/28, Annex A"
    )


# Reports and CLI


def test_text_report_names_the_document_and_never_says_compliant() -> None:
    clean = render_text(lint_explanation(load_explanation(EXAMPLE, load_whitepaper(WHITE_PAPER))))
    assert "Document: explanation under Art. 8(4) MiCAR, crypto-asset other than an ART or EMT" in clean
    assert "All checked items present. Lawyer review still required." in clean
    assert "This tool is not legal advice." in clean
    assert "complian" not in clean.lower()
    blocked = render_text(lint_explanation(load_explanation(INCOMPLETE)))
    assert (
        "The explanation should not accompany the white paper notification (Art. 8(1), Art. 8(4) MiCAR) until "
        "BLOCKER items are cured and a lawyer has signed off." in blocked
    )


def test_text_report_without_blockers_but_open_items(tmp_path: Path) -> None:
    sections = split_fields(EXAMPLE.read_text(encoding="utf-8"))[0]
    sections["member_states"] = "Throughout the Union."
    report = lint_explanation(load_explanation(_json_explanation(tmp_path, sections)))
    assert not report.blockers and not report.is_clean
    assert "No BLOCKER item is open; the open items need review" in render_text(report)


def test_json_report_and_ci_outputs_carry_no_draft_text(tmp_path: Path) -> None:
    report = lint_explanation(load_explanation(INCOMPLETE, load_whitepaper(WHITE_PAPER)))
    payload = json.loads(render_json(report))
    assert payload["document_kind"] == "explanation"
    sarif = render_sarif(report, INCOMPLETE)
    assert json.loads(sarif)["runs"][0]["properties"]["document_kind"] == "explanation"
    summary = render_summary(report, INCOMPLETE)
    assert summary.startswith("## MiCAR explanation lint: ")
    assert "**explanation** (Art. 8(4) MiCAR)" in summary
    annotations = render_annotations(report, INCOMPLETE)
    for output in (sarif, summary, annotations):
        for text in ("MeshCompute", "legal@meshcompute.example", "2026-03-09"):
            assert text not in output


def test_summary_names_the_unrun_consistency_check() -> None:
    summary = render_summary(lint_explanation(load_explanation(EXAMPLE)), EXAMPLE)
    assert "EXPLANATION.WHITE_PAPER_CONSISTENCY did not run" in summary
    assert "No open findings. Lawyer review still applies." in summary


@pytest.mark.parametrize(
    ("args", "code", "message"),
    [
        ([str(EXAMPLE), "--explanation", "--whitepaper", str(WHITE_PAPER), "--strict"], 0, ""),
        ([str(INCOMPLETE), "--explanation", "--strict"], 1, ""),
        ([str(INCOMPLETE), "--explanation"], 0, ""),
        ([str(EXAMPLE), "--explanation", "--type", "art"], 2, "not covered"),
        ([str(EXAMPLE), "--explanation", "--marketing"], 2, "exclude each other"),
        ([str(EXAMPLE), "--whitepaper", str(WHITE_PAPER)], 2, "needs --marketing or --explanation"),
        ([str(EXAMPLE), "--explanation", "--coverage"], 2, "does not support --coverage"),
        ([str(EXAMPLE), "--explanation", "--signoff", "x.json"], 2, "single white paper file"),
        ([str(EXAMPLE), str(INCOMPLETE), "--explanation"], 2, "one explanation file"),
    ],
)
def test_cli_exit_codes(args: list[str], code: int, message: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(args) == code
    assert message in capsys.readouterr().err


def test_cli_writes_the_ci_outputs(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sarif = tmp_path / "out.sarif"
    assert main([str(EXAMPLE), "--explanation", "--json", "--sarif-output", str(sarif)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["document_kind"] == "explanation"
    assert payload["not_run"] == ["EXPLANATION.WHITE_PAPER_CONSISTENCY"]
    assert json.loads(sarif.read_text(encoding="utf-8"))["runs"][0]["properties"]["document_kind"] == "explanation"


def test_an_unread_pdf_page_keeps_the_pass_of_a_rule_that_finds_nothing_from_passing() -> None:
    explanation = load_explanation(EXAMPLE, load_whitepaper(WHITE_PAPER))
    explanation.metadata["unread_pdf_pages"] = (3,)
    statuses = _statuses(explanation)
    for rule_id in ("CONFIRMATION", "PERSONS", "WHITE_PAPER_CONSISTENCY"):
        assert statuses[f"EXPLANATION.{rule_id}"] == "review"
    assert statuses["EXPLANATION.ISSUE_DATE"] == "pass"
