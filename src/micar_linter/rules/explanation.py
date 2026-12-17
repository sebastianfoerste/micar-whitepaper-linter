"""The explanation that accompanies the notification of a white paper under Art. 8(4) MiCAR.

The explanation is the third kind of document the linter reads (ADR 0013). Its loader splits it into the
fields of the template in Annex A to the Joint Guidelines JC/GL/2024/28 of the ESAs under Art. 97(1) MiCAR
(explanation_fields.py), and each rule below reads one field or a few; EXPLANATION.WHITE_PAPER_CONSISTENCY
also reads the white paper given with it and does not run without one.

Art. 8(4) and Art. 2(4) MiCAR were read in the Official Journal text in English and German (OJ L 150,
9.6.2023, CELEX 32023R1114) as the Publications Office Cellar served it on 2026-12-15. Annex A was read on
2026-12-15 in the ESAs' English final report of 10 December 2024 (EBA site) and in the German text of
JC 2024 28 (ESMA site), which applies from 12 May 2025. The rules for points (a) to (c) of Art. 8(4) are
BLOCKER; the rules for the other fields of the template are MAJOR (ADR 0013).
"""

from __future__ import annotations

from micar_linter.rules.base import Rule, Severity

# The guidelines, as rule citations name them; citations.py links and translates the name.
GUIDELINES = "Gemeinsame Leitlinien JC/GL/2024/28, Anhang A"
_TEMPLATE = f"Art. 8 Abs. 4 MiCAR; {GUIDELINES}"


def _rule(
    rule_id: str, citation: str, section: str, label: str, severity: Severity, min_words: int = 0
) -> Rule:
    return Rule(
        rule_id=rule_id,
        citation=citation,
        section=section,
        label=label,
        min_words=min_words,
        severity=severity,
    )


EXPLANATION_RULES: tuple[Rule, ...] = (
    _rule(
        "EXPLANATION.ISSUE_DATE",
        _TEMPLATE,
        "issue_date",
        "Date on which the explanation is issued",
        Severity.MAJOR,
    ),
    _rule(
        "EXPLANATION.ISSUER",
        _TEMPLATE,
        "issuer",
        "Person issuing the explanation, with e-mail address and telephone number",
        Severity.MAJOR,
    ),
    _rule(
        "EXPLANATION.CONFIRMATION",
        _TEMPLATE,
        "confirmation",
        "Confirmation that the explanation is issued for the purposes of Art. 8(4) MiCAR",
        Severity.MAJOR,
    ),
    _rule(
        "EXPLANATION.PERSONS",
        _TEMPLATE,
        "persons",
        (
            "Offerors, persons seeking admission to trading or operators on whose behalf the explanation is "
            "issued, with a point of contact and well-formed LEIs"
        ),
        Severity.MAJOR,
    ),
    _rule(
        "EXPLANATION.WHITE_PAPER_DATE",
        _TEMPLATE,
        "white_paper",
        "Date of the white paper notified under Art. 8(1) MiCAR to which the explanation refers",
        Severity.MAJOR,
    ),
    _rule(
        "EXPLANATION.MEMBER_STATES",
        _TEMPLATE,
        "member_states",
        "Member States of the offer to the public or the admission to trading",
        Severity.MAJOR,
    ),
    _rule(
        "EXPLANATION.APPLICABLE_LAW",
        _TEMPLATE,
        "applicable_law",
        "Law applicable to the crypto-asset, as referred to in the white paper",
        Severity.MAJOR,
    ),
    _rule(
        "EXPLANATION.EXECUTIVE_SUMMARY",
        _TEMPLATE,
        "executive_summary",
        "Executive summary stating the purported classification as a crypto-asset other than an ART or EMT",
        Severity.MAJOR,
    ),
    _rule(
        "EXPLANATION.CRYPTO_ASSET",
        f"Art. 3 Abs. 1 Nr. 5 MiCAR; {GUIDELINES}",
        "crypto_asset",
        "Explanation that the digital representation is a crypto-asset: value or right, DLT, transfer or "
        "storage",
        Severity.MAJOR,
        min_words=40,
    ),
    _rule(
        "EXPLANATION.NOT_EMT",
        f"Art. 8 Abs. 4 Buchst. b i.V.m. Art. 3 Abs. 1 Nr. 7 MiCAR; {GUIDELINES}",
        "not_emt",
        "Explanation that the crypto-asset is not an e-money token, with cross-references to the white paper",
        Severity.BLOCKER,
        min_words=40,
    ),
    _rule(
        "EXPLANATION.NOT_ART",
        f"Art. 8 Abs. 4 Buchst. c i.V.m. Art. 3 Abs. 1 Nr. 6 MiCAR; {GUIDELINES}",
        "not_art",
        (
            "Explanation that the crypto-asset is not an asset-referenced token, with cross-references to "
            "the "
            "white paper"
        ),
        Severity.BLOCKER,
        min_words=40,
    ),
    _rule(
        "EXPLANATION.NOT_FINANCIAL_INSTRUMENT",
        f"Art. 8 Abs. 4 Buchst. a i.V.m. Art. 2 Abs. 4 Buchst. a, Art. 2 Abs. 5 MiCAR; {GUIDELINES}",
        "financial_instrument",
        (
            "Explanation that the crypto-asset is not a financial instrument, with its legal sources and the "
            "ESMA Guidelines under Art. 2(5) MiCAR"
        ),
        Severity.BLOCKER,
        min_words=40,
    ),
    _rule(
        "EXPLANATION.NOT_DEPOSIT",
        f"Art. 8 Abs. 4 Buchst. a i.V.m. Art. 2 Abs. 4 Buchst. b MiCAR; {GUIDELINES}",
        "deposits",
        "Explanation that the crypto-asset is not a deposit, with its legal sources",
        Severity.BLOCKER,
        min_words=30,
    ),
    _rule(
        "EXPLANATION.NOT_FUNDS",
        f"Art. 8 Abs. 4 Buchst. a i.V.m. Art. 2 Abs. 4 Buchst. c MiCAR; {GUIDELINES}",
        "funds",
        "Explanation that the crypto-asset is not funds, with its legal sources",
        Severity.BLOCKER,
        min_words=30,
    ),
    _rule(
        "EXPLANATION.OTHER_EXCLUSIONS",
        f"Art. 8 Abs. 4 Buchst. a i.V.m. Art. 2 Abs. 4 Buchst. d bis j MiCAR; {GUIDELINES}",
        "other_exclusions",
        (
            "Brief explanation that the crypto-asset is none of the products of Art. 2(4), points (d) to "
            "(j), "
            "MiCAR, each addressed"
        ),
        Severity.BLOCKER,
    ),
    _rule(
        "EXPLANATION.WHITE_PAPER_CONSISTENCY",
        _TEMPLATE,
        "white_paper",
        (
            "Consistent with the white paper given: a Title II white paper, its notification date and the "
            "LEIs "
            "of the persons"
        ),
        Severity.MAJOR,
    ),
)

EXPLANATION_RULE_IDS = frozenset(rule.rule_id for rule in EXPLANATION_RULES)
