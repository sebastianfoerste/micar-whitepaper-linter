"""German listed terms match ä, ö, ü and ß written ae, oe, ue and ss, and umlauts given as combining marks."""

from __future__ import annotations

import unicodedata

import pytest

from micar_linter.linter import fold_german, lint_whitepaper
from micar_linter.whitepaper import Whitepaper, WhitepaperType

RIGHTS = (
    "Die Inhaber haben folgende Rechte: Sie können den Token jederzeit zum Nennwert zum {word} einreichen. "
    "Beschwerden richten Inhaber an die Beschwerdestelle des Emittenten, die jede Beschwerde innerhalb von "
    "zehn Arbeitstagen beantwortet. " + "Weitere Angaben zu den Rechten folgen im Abschnitt über das Verfahren. " * 8
)


def _finding(rights: str, language: str = "de", rule_id: str = "ANNEX_III.D"):
    whitepaper = Whitepaper(
        title="Synthetic",
        type=WhitepaperType.EMT,
        sections={"rights_and_obligations": rights},
        metadata={"language": language},
    )
    return next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == rule_id)


@pytest.mark.parametrize("word", ["Rücktausch", "Ruecktausch", "RUECKTAUSCH", "Rücktausch"])
def test_a_german_term_matches_either_spelling(word):
    finding = _finding(RIGHTS.format(word=word))
    assert finding.status == "pass", finding.issues


@pytest.mark.parametrize("form", ["NFC", "NFD"])
def test_a_german_pattern_matches_an_umlaut_given_as_a_combining_mark(form):
    # "Gebühr" (ANNEX_II.I) and the wording that turns the scheme statement around (COMMON.RISK_WARNING) are
    # patterns, which are not folded, so the text itself is read with composed umlauts.
    sections = {
        "redemption": "Für den Rücktausch fällt keine Gebühr an.",
        "risk_warning": "Ein Einlagensicherungssystem und ein Anlegerentschädigungssystem: Der Token fällt "
        "unter die Einlagensicherungssysteme.",
    }
    whitepaper = Whitepaper(
        title="Synthetic",
        type=WhitepaperType.ART,
        sections={key: unicodedata.normalize(form, text) for key, text in sections.items()},
        metadata={"language": "de"},
    )
    findings = {f.rule.rule_id: " ".join(f.issues) for f in lint_whitepaper(whitepaper).findings}
    assert "gebühr" not in findings["ANNEX_II.I"]
    assert "Unzulässige Formulierung gefunden" in findings["COMMON.RISK_WARNING"]


def test_a_missing_term_is_still_reported():
    finding = _finding(RIGHTS.format(word="Umtausch"))
    assert finding.status == "review"
    assert "rücktausch" in " ".join(finding.issues)


def test_an_english_draft_is_unchanged():
    finding = _finding(RIGHTS.format(word="Ruecktausch"), language="en")
    assert finding.status == "review"


@pytest.mark.parametrize(
    ("text", "folded"),
    [("rücktausch", "ruecktausch"), ("übertragbar", "uebertragbar"), ("maßnahme", "massnahme"), ("ü", "ue")],
)
def test_fold_german(text, folded):
    assert fold_german(text) == folded


def test_the_first_page_statement_is_not_folded():
    from micar_linter.linter import NOT_APPROVED_STATEMENT_RULE_IDS
    from micar_linter.rules import RULESETS

    rule = next(r for r in RULESETS[WhitepaperType.EMT] if r.rule_id in NOT_APPROVED_STATEMENT_RULE_IDS)
    folded = " ".join(fold_german(term) for term in rule.required_terms_de)
    whitepaper = Whitepaper(
        title="Synthetic",
        type=WhitepaperType.EMT,
        sections={rule.section: folded},
        metadata={"language": "de"},
    )
    finding = next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == rule.rule_id)
    assert finding.status != "pass"
