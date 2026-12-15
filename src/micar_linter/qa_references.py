"""The ESMA and EBA Q&As a reviewer should read with a finding or a document (ADR 0014).

A hand-kept map, read on 2026-12-15 (`CHECKED_ON`) on the Q&A pages of ESMA
(https://www.esma.europa.eu/publications-data/questions-answers/<number>) and of the EBA
(https://www.eba.europa.eu/single-rule-book-qa/qna/view/publicId/<number>). On that date ESMA's Q&A tool held
52 Q&As under MiCA and the EBA's six final Q&As under MiCAR, and the Joint Committee of the ESAs had published
none on MiCA. This map holds those whose question concerns a crypto-asset white paper, a marketing
communication or the explanation under Art. 8(4) MiCAR. The others concern crypto-asset services and their
providers, the transitional regimes, DLT market infrastructures, the passporting of token issuers and
anti-money laundering. EBA Q&A 2024_7185 publishes the answer of ESMA Q&A 2404, which the map names.

`RULE_QA` links a Q&A to the rule whose check it concerns, and a point rule takes the Q&As of its Part rule
(`ANNEX_I.C.P3` those of `ANNEX_I.C`). `DOCUMENT_QA` links a Q&A to a kind of document where it concerns when
that document is required and who is responsible for it (who draws it up, offers the token or publishes the
document), which no rule checks. Each entry gives the Q&A's number, its subject matter as the authority's page
states it, the date of the answer or of its last update, and why it is linked, in this project's words. No
entry holds text of a question or an answer, and a link is a pointer for the reviewer: it does not change a
finding's status. This module is on the playground's JSON path, so it uses the standard library only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

CHECKED_ON = "2026-12-15"

_URLS = {
    "ESMA": "https://www.esma.europa.eu/publications-data/questions-answers/{number}",
    "EBA": "https://www.eba.europa.eu/single-rule-book-qa/qna/view/publicId/{number}",
}


@dataclass(frozen=True)
class QaReference:
    """One Q&A as its authority's page gives it."""

    authority: str
    number: str
    subject: str
    answered: str

    @property
    def label(self) -> str:
        return f"{self.authority} Q&A {self.number}"

    @property
    def url(self) -> str:
        return _URLS[self.authority].format(number=self.number)


@dataclass(frozen=True)
class QaLink:
    """A Q&A linked to a rule or a kind of document, with the reason for the link."""

    qa: QaReference
    relevance: str

    def to_json(self) -> dict[str, str]:
        return {
            "authority": self.qa.authority,
            "number": self.qa.number,
            "subject": self.qa.subject,
            "answered": self.qa.answered,
            "url": self.qa.url,
            "relevance": self.relevance,
        }


ESMA_2404 = QaReference("ESMA", "2404", "Scope of public offering", "2025-01-17")
ESMA_2552 = QaReference(
    "ESMA",
    "2552",
    "Application of Title II requirements to CASPs operating a trading platform for crypto-assets",
    "2026-02-18",
)
ESMA_2654 = QaReference(
    "ESMA",
    "2654",
    # The subject as ESMA's page gives it, with its right single quotation mark.
    "Offerors and CASPs\u2019 responsibilities with regards to white papers for Title II tokens admitted to "
    "trading prior to 30 December 2024",
    "2025-10-14",
)
ESMA_2671 = QaReference(
    "ESMA",
    "2671",
    "Exemption from white paper requirements when offering a crypto-asset other than an ART or EMT",
    "2026-05-21",
)
ESMA_2845 = QaReference(
    "ESMA", "2845", "Machine-readable (XBRL) format requirement for modified white papers", "2026-05-12"
)
EBA_2024_7166 = QaReference("EBA", "2024_7166", "Publication of white papers", "2026-05-08")

_LEGACY_OPERATOR = QaLink(
    ESMA_2654,
    "The duties of offerors and trading platform operators for the white paper of a crypto-asset admitted to "
    "trading before 30 December 2024 (Art. 143(2) MiCAR).",
)
_OWN_INITIATIVE = QaLink(
    ESMA_2552,
    "When Art. 5(2) MiCAR requires the operator of a trading platform that admits a crypto-asset on its own "
    "initiative to draw up the white paper.",
)
_EXEMPT_OFFER = QaLink(
    ESMA_2671,
    "Whether a white paper is required for an offer under the exemptions of Art. 4(2) or (3) MiCAR where the "
    "crypto-asset is admitted to trading only outside the Union.",
)
_NO_ISSUER = QaLink(
    ESMA_2552,
    "Whether a white paper is required for a crypto-asset without an identifiable issuer (recital 22, "
    "Art. 5(2) MiCAR).",
)
_LEGACY_WHITE_PAPER = QaLink(
    ESMA_2654,
    "Whether a white paper, and so its notification, is required for a crypto-asset admitted to trading "
    "before 30 December 2024, and who ensures it (Art. 143(2) MiCAR).",
)
_TOKEN_OFFER = QaLink(
    ESMA_2404,
    "Who may offer an ART or EMT to the public or seek its admission to trading, and which crypto-asset "
    "services amount to doing so.",
)

RULE_QA: dict[str, tuple[QaLink, ...]] = {
    "COMMON.IXBRL_TAGGING": (
        QaLink(
            ESMA_2845,
            "Whether a modified white paper must be in the machine-readable format where the version it "
            "modifies was notified before 23 December 2025.",
        ),
    ),
    "ANNEX_I.C": (_OWN_INITIATIVE, _LEGACY_OPERATOR),
}

# Keyed by the white paper's regime (`WhitepaperType.value`) or by the report's `document_kind` for a
# marketing communication or an explanation.
DOCUMENT_QA: dict[str, tuple[QaLink, ...]] = {
    "other": (_EXEMPT_OFFER,),
    "art": (
        _TOKEN_OFFER,
        QaLink(
            EBA_2024_7166,
            "Whether Art. 28 MiCAR on publishing the white paper applies to an issuer exempted from "
            "authorisation under Art. 16(2) MiCAR.",
        ),
    ),
    "emt": (_TOKEN_OFFER,),
    "marketing_communication": (
        QaLink(
            ESMA_2654,
            "Whether Art. 7 MiCAR applies to a marketing communication for a crypto-asset admitted to "
            "trading before 30 December 2024 (Art. 143(2)(a) MiCAR).",
        ),
    ),
    "explanation": (_EXEMPT_OFFER, _NO_ISSUER, _LEGACY_WHITE_PAPER),
}

_POINT_RULE = re.compile(r"\.P\d+$")


def qa_for_rule(rule_id: str) -> tuple[QaLink, ...]:
    """The Q&As linked to a rule; a point rule takes those of its Part rule."""
    return RULE_QA.get(rule_id) or RULE_QA.get(_POINT_RULE.sub("", rule_id), ())


def qa_for_document(document_kind: str, whitepaper_type: str) -> tuple[QaLink, ...]:
    """The Q&As on when a document of this kind is required and who is responsible for it."""
    return DOCUMENT_QA.get(whitepaper_type if document_kind == "white_paper" else document_kind, ())
