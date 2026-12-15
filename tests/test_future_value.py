"""No assertions on the future value: Art. 6(4) and Art. 19(3) MiCAR (rules/future_value.py,
value_assertions.py)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from micar_linter import citations
from micar_linter.ci_outputs import ALL_SECTION_RULES, DRAFT_ECHO_RULES, render_sarif, rule_help
from micar_linter.linter import UNREAD_PAGES_RULE_IDS, lint_whitepaper
from micar_linter.rules import RULESETS
from micar_linter.rules.future_value import (
    ANNEX_I_FUTURE_VALUE,
    ANNEX_II_FUTURE_VALUE,
    FUTURE_VALUE_PATTERNS_DE,
    FUTURE_VALUE_PATTERNS_EN,
    FUTURE_VALUE_RULE_IDS,
)
from micar_linter.value_assertions import assertion_names
from micar_linter.whitepaper import Whitepaper, WhitepaperType

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = FUTURE_VALUE_PATTERNS_EN + FUTURE_VALUE_PATTERNS_DE
LOSS = "The crypto-asset may lose its value in part or in full, may not always be transferable and may not be liquid."


def draft(sections: dict[str, str], regime: WhitepaperType = WhitepaperType.OTHER, **metadata) -> Whitepaper:
    return Whitepaper(title="Synthetic draft", type=regime, sections=sections, metadata=metadata)


def finding(document: Whitepaper):
    report = lint_whitepaper(document)
    return next(f for f in report.findings if f.rule.rule_id in FUTURE_VALUE_RULE_IDS)


def test_the_rule_runs_for_other_and_art_and_not_for_emt():
    ids = {regime: {rule.rule_id for rule in rules} for regime, rules in RULESETS.items()}
    assert "ANNEX_I.FUTURE_VALUE" in ids[WhitepaperType.OTHER]
    assert "ANNEX_II.FUTURE_VALUE" in ids[WhitepaperType.ART]
    assert not FUTURE_VALUE_RULE_IDS & ids[WhitepaperType.EMT]
    assert ANNEX_I_FUTURE_VALUE.citation == "Art. 6 Abs. 4 MiCAR"
    assert ANNEX_II_FUTURE_VALUE.citation == "Art. 19 Abs. 3 MiCAR"
    assert citations.to_english(ANNEX_I_FUTURE_VALUE.citation) == "Art. 6(4) MiCAR"
    assert citations.to_english(ANNEX_II_FUTURE_VALUE.citation) == "Art. 19(3) MiCAR"


def test_every_pattern_has_one_named_group():
    for pattern in PATTERNS:
        assert len(re.compile(pattern).groupindex) == 1, pattern


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("The price of the token will rise after listing.", ["rising value"]),
        ("The value of SYNTH tokens is expected to double by 2027.", ["rising value"]),
        ("The tokens will appreciate as adoption grows.", ["rising value"]),
        ("The crypto-asset will soon increase in value.", ["rising value"]),
        ("Our price target is EUR 5 per token.", ["price forecast"]),
        ("The token will be worth EUR 10 next year.", ["price forecast"]),
        ("The crypto-asset cannot lose its value.", ["guaranteed value"]),
        ("A guaranteed minimum value of EUR 1 applies.", ["guaranteed value"]),
        ("Expect 10x returns.", ["multiple return"]),
        ("Der Kurs des Tokens wird voraussichtlich steigen.", ["steigender wert"]),
        ("Der Kryptowert wird im Wert steigen.", ["steigender wert"]),
        ("Unser Kursziel liegt bei 5 EUR.", ["kursprognose"]),
        ("Der Kryptowert kann seinen Wert nicht verlieren.", ["garantierter wert"]),
        ("Rechnen Sie mit der 10-fachen Rendite.", ["vielfache rendite"]),
        # A soft hyphen or a line break inside the wording does not hide it.
        ("The pri­ce will\nrise.", ["rising value"]),
    ],
)
def test_listed_wording_is_found(text: str, names: list[str]):
    assert assertion_names(text, PATTERNS) == names


@pytest.mark.parametrize(
    "text",
    [
        LOSS,
        "Der Kryptowert kann seinen Wert ganz oder teilweise verlieren.",
        "The value of the crypto-asset may increase or decrease.",
        "The price will not rise.",
        "Der Kurs wird nicht steigen.",
        "There is no guarantee that the price will rise.",
        "It cannot be guaranteed that the value will increase.",
        "The issuer does not represent or warrant that the value will increase.",
        "Nobody can predict whether the price will rise.",
        "Whether the price will rise is uncertain.",
        "Es kann nicht garantiert werden, dass der Kurs steigen wird.",
        "Dass der Kurs steigen wird, ist nicht garantiert.",
        "There is no guaranteed value.",
        "The value is not guaranteed.",
        "Es gibt keinen garantierten Wert.",
        "The offer price will increase by 5% after the first tranche.",
        "Energy prices will rise.",
        "Die Energiepreise werden steigen.",
        "The value of the reserve will increase as tokens are issued.",
        "This crypto-asset white paper has not been approved by any competent authority.",
    ],
)
def test_hedged_negated_and_other_wording_is_not_found(text: str):
    assert assertion_names(text, PATTERNS) == []


def test_a_negation_in_another_sentence_does_not_govern_the_match():
    text = "There is no guarantee of a listing. The price will rise after listing."
    assert assertion_names(text, PATTERNS) == ["rising value"]


def test_pass_missing_and_review():
    assert finding(draft({"summary": "Synthetic summary of a fictional token.", "risk_warning": LOSS})).status == (
        "pass"
    )
    missing = finding(draft({"summary": "TBD", "risk_warning": ""}))
    assert missing.status == "missing"
    assert missing.issues == (
        "No section of the draft holds text other than a placeholder, so nothing could be searched for "
        "assertions on the future value.",
    )
    review = finding(
        draft(
            {
                "summary": "The price of the fictional token will rise after listing.",
                "risks": "Our price target is EUR 5. The value of the fictional token will double.",
                "risk_warning": LOSS,
            }
        )
    )
    assert review.status == "review"
    assert review.issues == (
        "Wording that may assert the future value of the crypto-asset, which Art. 6(4) MiCAR bars other than the "
        "statement of Art. 6(5): rising value in section 'summary' and in section 'risks'; price forecast in "
        "section 'risks'. Check each in context.",
    )


def test_art_drafts_cite_article_19_and_german_drafts_get_german_messages():
    art = finding(draft({"summary": "The value of the token will rise."}, WhitepaperType.ART))
    assert art.rule.rule_id == "ANNEX_II.FUTURE_VALUE"
    assert "Art. 19(3) MiCAR bars other than the statement of Art. 19(4)" in art.issues[0]
    german = finding(draft({"summary": "Der Kurs wird steigen."}, language="de"))
    assert german.issues == (
        "Formulierungen, die eine Aussage über den künftigen Wert des Kryptowerts sein können; Art. 6 Abs. 4 "
        "MiCAR lässt außer der Erklärung nach Art. 6 Abs. 5 keine zu: steigender wert im Abschnitt 'summary'. "
        "Jede im Zusammenhang prüfen.",
    )


def test_the_finding_never_quotes_the_draft_or_an_unknown_section_key():
    secret = "Zyxwv"
    review = finding(draft({"summary": "Synthetic summary.", f"notes {secret}\n# x": f"{secret}'s price will rise."}))
    assert review.status == "review"
    assert secret not in review.issues[0]
    assert "in a section that no rule reads" in review.issues[0]
    assert not FUTURE_VALUE_RULE_IDS & DRAFT_ECHO_RULES


def test_text_outside_the_sections_adds_wording_but_cannot_make_the_draft_read():
    outside = finding(draft({"summary": "Synthetic summary."}, document_text="Price targets\nSynthetic summary."))
    assert outside.status == "review"
    assert "price forecast outside the section text" in outside.issues[0]
    # Fields that hold only their names leave every section empty: nothing was read.
    empty = finding(draft({}, document_text="Crypto-asset project description\nThe price will rise."))
    assert empty.status == "missing"


def test_a_pass_rests_on_finding_nothing():
    assert FUTURE_VALUE_RULE_IDS <= UNREAD_PAGES_RULE_IDS
    assert FUTURE_VALUE_RULE_IDS <= ALL_SECTION_RULES


def test_sarif_help_names_every_section():
    assert "First-pass check on every section, anchored to section 'summary'" in rule_help(ANNEX_I_FUTURE_VALUE)
    report = lint_whitepaper(draft({"summary": "The price will rise."}))
    sarif = json.loads(render_sarif(report, Path("draft.json")))
    text = json.dumps(sarif)
    assert "The price will rise" not in text


def test_the_playground_lists_the_same_every_section_rules():
    model = (ROOT / "docs" / "playground" / "model.mjs").read_text(encoding="utf-8")
    block = re.search(r"export const ALL_SECTION_RULES = new Set\(\[(.*?)\]\);", model, re.DOTALL)
    assert block is not None
    assert set(re.findall(r'"([^"]+)"', block.group(1))) == set(ALL_SECTION_RULES)
