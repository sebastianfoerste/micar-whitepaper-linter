"""The hand-kept map from rules and kinds of document to ESMA and EBA Q&As (ADR 0014)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from micar_linter import qa_references
from micar_linter.linter import lint_explanation, lint_marketing, lint_whitepaper
from micar_linter.qa_references import DOCUMENT_QA, RULE_QA, QaLink, qa_for_document, qa_for_rule
from micar_linter.report import render_json, render_text
from micar_linter.rules import EXPLANATION_RULESETS, MARKETING_RULESETS, RULESETS
from micar_linter.rules.points import POINT_RULE_IDS
from micar_linter.whitepaper import (
    WhitepaperType,
    load_explanation,
    load_marketing_communication,
    load_whitepaper,
)

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
ALL_RULE_IDS = {
    rule.rule_id
    for rulesets in (RULESETS, MARKETING_RULESETS, EXPLANATION_RULESETS)
    for rules in rulesets.values()
    for rule in rules
}
ALL_LINKS = [link for links in (*RULE_QA.values(), *DOCUMENT_QA.values()) for link in links]


def test_rule_keys_name_existing_rules_and_no_point_rule() -> None:
    assert set(RULE_QA) <= ALL_RULE_IDS
    # A point rule takes the Q&As of its Part rule, so the map names Part rules only.
    assert not set(RULE_QA) & POINT_RULE_IDS


def test_document_keys_name_a_regime_or_a_document_kind() -> None:
    assert set(DOCUMENT_QA) <= {regime.value for regime in WhitepaperType} | {
        "marketing_communication",
        "explanation",
    }


def test_point_rules_take_the_links_of_their_part_rule() -> None:
    assert qa_for_rule("ANNEX_I.C.P3") == RULE_QA["ANNEX_I.C"]
    assert qa_for_rule("ANNEX_I.D.P1") == ()
    assert qa_for_rule("COMMON.SUMMARY") == ()


@pytest.mark.parametrize("link", ALL_LINKS, ids=lambda link: link.qa.label)
def test_each_link_is_well_formed(link: QaLink) -> None:
    qa = link.qa
    assert qa.authority in {"ESMA", "EBA"}
    assert re.fullmatch(r"\d{3,5}" if qa.authority == "ESMA" else r"20\d\d_\d{4}", qa.number)
    assert re.fullmatch(r"20\d\d-\d\d-\d\d", qa.answered) and qa.answered <= qa_references.CHECKED_ON
    assert qa.url.startswith("https://") and qa.url.endswith(qa.number)
    assert qa.subject == qa.subject.strip() and qa.subject
    # The reason for a link is one sentence in the project's words: no excerpt of the answer.
    assert link.relevance.endswith(".") and len(link.relevance) < 200
    for text in (qa.subject, link.relevance):
        assert not re.search(r"[\u2013\u2014]", text)


def test_one_number_has_one_subject_and_date() -> None:
    seen: dict[tuple[str, str], tuple[str, str]] = {}
    for link in ALL_LINKS:
        key = (link.qa.authority, link.qa.number)
        assert seen.setdefault(key, (link.qa.subject, link.qa.answered)) == (
            link.qa.subject,
            link.qa.answered,
        )


def test_no_list_names_a_qa_twice() -> None:
    for links in (*RULE_QA.values(), *DOCUMENT_QA.values()):
        assert len({link.qa for link in links}) == len(links)


def test_json_report_lists_rule_and_document_links() -> None:
    report = lint_whitepaper(load_whitepaper(EXAMPLES / "other-crypto-asset.json"))
    payload = json.loads(render_json(report))
    assert all("qa_references" in finding for finding in payload["findings"])
    by_rule = {finding["rule_id"]: finding["qa_references"] for finding in payload["findings"]}
    assert [entry["number"] for entry in by_rule["COMMON.IXBRL_TAGGING"]] == ["2845"]
    assert [entry["number"] for entry in by_rule["ANNEX_I.C"]] == ["2552", "2654"]
    assert by_rule["COMMON.SUMMARY"] == []
    assert payload["document_qa_references"] == [link.to_json() for link in DOCUMENT_QA["other"]]
    assert set(payload["document_qa_references"][0]) == {
        "authority",
        "number",
        "subject",
        "answered",
        "url",
        "relevance",
    }


@pytest.mark.parametrize(
    ("example", "numbers"),
    [("art-stablecoin.json", ["2404", "2024_7166"]), ("emt-token.json", ["2404"])],
)
def test_token_reports_list_their_document_links(example: str, numbers: list[str]) -> None:
    payload = json.loads(render_json(lint_whitepaper(load_whitepaper(EXAMPLES / example))))
    assert [entry["number"] for entry in payload["document_qa_references"]] == numbers


def test_marketing_and_explanation_reports_list_their_document_links() -> None:
    reference = load_whitepaper(EXAMPLES / "other-crypto-asset.json")
    marketing = lint_marketing(load_marketing_communication(EXAMPLES / "marketing-other.md", reference))
    explanation = lint_explanation(load_explanation(EXAMPLES / "explanation-other.md", reference))
    assert [entry["number"] for entry in json.loads(render_json(marketing))["document_qa_references"]] == [
        "2654"
    ]
    assert [entry["number"] for entry in json.loads(render_json(explanation))["document_qa_references"]] == [
        "2671",
        "2552",
        "2654",
    ]
    assert qa_for_document("explanation", "other") == DOCUMENT_QA["explanation"]


def test_text_report_names_the_links() -> None:
    text = render_text(lint_whitepaper(load_whitepaper(EXAMPLES / "other-crypto-asset.json")))
    assert (
        "           Q&A:   ESMA Q&A 2845 (2026-05-12): "
        "https://www.esma.europa.eu/publications-data/questions-answers/2845"
    ) in text
    block = text.index("Q&As on when this document is required and who is responsible for it")
    assert text.index("ESMA Q&A 2671", block) < text.index("This tool is not legal advice.")
