"""Absolute claims under Art. 6(2), Art. 19(2) and Art. 51(2) MiCAR (rules/absolute_claims.py)."""

from __future__ import annotations

import re

from micar_linter.linter import lint_whitepaper
from micar_linter.rules.absolute_claims import (
    ABSOLUTE_CLAIM_PATTERNS_DE,
    ABSOLUTE_CLAIM_PATTERNS_EN,
    ABSOLUTE_CLAIMS_RULE,
    claim_names,
)
from micar_linter.whitepaper import Whitepaper, WhitepaperType

PATTERNS = ABSOLUTE_CLAIM_PATTERNS_EN + ABSOLUTE_CLAIM_PATTERNS_DE


def draft(sections: dict[str, str], regime: WhitepaperType = WhitepaperType.OTHER, **metadata) -> Whitepaper:
    return Whitepaper(title="Synthetic draft", type=regime, sections=sections, metadata=metadata)


def finding(document: Whitepaper):
    return next(f for f in lint_whitepaper(document).findings if f.rule.rule_id == "COMMON.ABSOLUTE_CLAIMS")


def test_every_pattern_has_one_named_group():
    for pattern in PATTERNS:
        assert len(re.compile(pattern).groupindex) == 1, pattern
    assert ABSOLUTE_CLAIMS_RULE.citation == "Art. 6 Abs. 2, Art. 19 Abs. 2, Art. 51 Abs. 2 MiCAR"


def test_listed_wording_is_found_and_negation_stops_a_match():
    assert claim_names("This token is risk-free.", PATTERNS) == ["no risk"]
    assert claim_names("Guaranteed returns for early holders.", PATTERNS) == ["guaranteed return"]
    assert claim_names("Approved by BaFin.", PATTERNS) == ["approval claim"]
    assert claim_names("The token is completely safe.", PATTERNS) == ["completely safe"]
    assert claim_names("A government-guaranteed token.", PATTERNS) == ["state guarantee"]
    assert claim_names("Holdings are fully insured.", PATTERNS) == ["fully insured"]
    assert claim_names("Without any risk.", PATTERNS) == ["no risk"]
    assert claim_names("Der Token ist risikofrei.", PATTERNS) == ["kein risiko"]
    assert claim_names("Staatlich garantiert.", PATTERNS) == ["staatlich garantiert"]
    assert claim_names("Vollständig versichert.", PATTERNS) == ["voll versichert"]
    assert claim_names("The token is not risk-free.", PATTERNS) == []
    assert claim_names("The token is not completely safe.", PATTERNS) == []
    assert claim_names("No holder should assume the token is completely safe.", PATTERNS) == []
    assert claim_names("This white paper does not claim that the token is risk-free.", PATTERNS) == []
    assert claim_names("There are no guaranteed returns.", PATTERNS) == []
    assert claim_names("Nicht risikofrei.", PATTERNS) == []
    assert claim_names("Der Token ist nicht völlig sicher.", PATTERNS) == []


def test_review_only_and_cites_the_regime_paragraph():
    review = finding(draft({"summary": "This fictional token is risk-free."}))
    assert review.status == "review"
    assert "Art. 6(2)" in review.issues[0]
    assert "risk-free" not in review.issues[0]
    art = finding(draft({"summary": "Approved by ESMA."}, WhitepaperType.ART))
    assert "Art. 19(2)" in art.issues[0]
    emt = finding(draft({"summary": "Vollständig versichert."}, WhitepaperType.EMT, language="de"))
    assert emt.status == "review"
    assert "Art. 51 Abs. 2" in emt.issues[0]
    assert finding(draft({"summary": "TBD"})).status == "missing"
    assert finding(draft({"summary": "A synthetic summary of a fictional token."})).status == "pass"
