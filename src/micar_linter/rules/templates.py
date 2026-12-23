"""Field-level checks against the templates of Implementing Regulation (EU) 2024/2984 (ITS) and the
sustainability indicators of Delegated Regulation (EU) 2025/422 (RTS).

These rules check the numbered fields of a white paper drawn up in the template of Table 2, 3 or 4 of the
ITS Annex, not an Annex point of MiCAR, so their IDs name the act instead of an Annex Part: the ITS.* and
RTS.* namespaces sit beside the COMMON.* and ANNEX_*.* rules and cannot collide with them, with the point
rules of ADR 0005 (ANNEX_I.A.P6) or with the study's IDs (batch.py). Every regime runs them; the table
follows from the regime.

Any draft but numbered-field XHTML (JSON, PDF, DOCX, Markdown and heading-based XHTML) cannot show the single
fields, a PDF that prints their numbers included (ADR 0017), so
these rules do not run on it (linter.runs_on): no finding, and one note in the report says how many did not
run (owner decision of 2026-11-10, ADR 0005); ITS.NOTIFICATION_DATE_FORMAT instead reads the
notification_date section for a date written YYYY-MM-DD. linter.py dispatches all of them by rule ID; the
field data sit in template_types.py and predefined_texts.py, the checks in template_checks.py.

RTS.CLASSIFICATION_DATA checks the register data of Delegated Regulation (EU) 2025/421
(classification_data.py). Its section differs by regime (the Part that carries the data), so it is one Rule
per regime with the same ID (CLASSIFICATION_RULES), placed after TEMPLATE_RULES.
"""

from __future__ import annotations

from micar_linter.rules.base import Rule, Severity
from micar_linter.whitepaper import WhitepaperType

TEMPLATE_RULES: tuple[Rule, ...] = (
    # Since 23 December 2025 the date of notification is reported as YYYY-MM-DD (form column of field 01 of
    # Table 2 and I.01 of Tables 3 and 4). COMMON.NOTIFICATION_DATE accepts any calendar date; this rule asks
    # for the template's form.
    Rule(
        rule_id="ITS.NOTIFICATION_DATE_FORMAT",
        citation="Anhang Tabelle 2 Feld 01, Tabelle 3 Feld I.01, Tabelle 4 Feld I.01 VO (EU) 2024/2984",
        section="notification_date",
        label="Date of notification written as YYYY-MM-DD, the template's format",
        min_words=0,
        severity=Severity.BLOCKER,
    ),
    # The fields whose form column reads "Predefined alphanumerical text" (predefined_texts.py).
    Rule(
        rule_id="ITS.PREDEFINED_TEXT",
        citation=(
            "Anhang Tabelle 2 Felder 02 bis 07, Tabelle 3 Felder I.02 bis I.04 und I.06, "
            "Tabelle 4 Felder I.02 bis I.05 und I.07 VO (EU) 2024/2984"
        ),
        section="management_statement",
        label=(
            "Predefined texts of the template (statements, warnings, right of redemption) in the template's "
            "English or German wording"
        ),
        min_words=0,
        severity=Severity.BLOCKER,
    ),
    # Table 1 of the ITS Annex defines the data types; the form column of Tables 2 to 4 assigns them.
    Rule(
        rule_id="ITS.FIELD_FORMATS",
        citation="Anhang Tabellen 1 bis 4 VO (EU) 2024/2984",
        section="offer_or_admission",
        label=(
            "Data formats of the template's typed fields (dates, LEI, DTI, currency and market codes, "
            "numbers, days, true or false)"
        ),
        min_words=0,
        severity=Severity.BLOCKER,
    ),
    Rule(
        rule_id="ITS.CODE_LISTS",
        citation="Anhang Tabellen 2 bis 4 VO (EU) 2024/2984",
        section="offer_or_admission",
        label=(
            "Codes of the template's closed lists (offer or admission, holders, placement, white paper and "
            "submission type, exemption, Member States)"
        ),
        min_words=0,
        severity=Severity.MAJOR,
    ),
    # Art. 4(1): the indicators of Table 2 (S.1 to S.9) in every white paper; Art. 4(2): those of Table 3
    # (S.10 to S.16) where S.8 exceeds 500 000 kWh, and below it, for a voluntarily disclosed indicator of
    # S.10 to S.14, its source field S.15 or S.16 (second subparagraph); Art. 4(3): optional indicators of
    # Table 4 (S.17 to S.32) and their source fields S.33 to S.36.
    Rule(
        rule_id="RTS.SUSTAINABILITY_INDICATORS",
        citation="Art. 4 Abs. 1, 2 und 3 i.V.m. Anhang Tabellen 2 bis 4 VO (EU) 2025/422",
        section="environmental_impact",
        label=(
            "Sustainability indicators S.1 to S.9, S.10 to S.16 above 500 000 kWh, S.15 or S.16 for a "
            "voluntarily disclosed S.10 to S.14, and optional S.17 to S.36 in the format of Delegated "
            "Regulation (EU) 2025/422"
        ),
        min_words=0,
        severity=Severity.BLOCKER,
    ),
    Rule(
        rule_id="ITS.CROSS_FIELD_CONSISTENCY",
        citation=(
            "Art. 3 Abs. 1 Nr. 34, Art. 8 Abs. 5, Art. 9 Abs. 1, Art. 12 Abs. 2, Art. 28, Art. 51 Abs. 11 "
            "und 13 MiCAR i.V.m. Anhang Tabellen 2 bis 4 VO (EU) 2024/2984"
        ),
        section="offer_or_admission",
        label=(
            "Cross-field coherence and MiCAR statutory timelines across dates, goals, flags and Member "
            "States"
        ),
        min_words=0,
        severity=Severity.MAJOR,
    ),
    # Art. 2(1): the fields of the Annex marked with Inline XBRL in one XHTML document, which recital 6 makes
    # machine-readable and human-readable at once; Art. 2(2): the elements of Table 2, 3 or 4. The tagged
    # facts against the answers a reader sees (tag_text.py, ADR 0015).
    Rule(
        rule_id="ITS.TAG_TEXT_CONSISTENCY",
        citation="Art. 2 Abs. 1 und 2 i.V.m. Anhang Tabellen 2 bis 4 VO (EU) 2024/2984",
        section="offer_or_admission",
        label=(
            "Tagged Inline XBRL facts agree with the answers a reader sees (values, place, scale and sign, "
            "untagged answers)"
        ),
        min_words=0,
        severity=Severity.MAJOR,
    ),
)


# Delegated Regulation (EU) 2025/421: the items of its Annex that the template carries, with the conditions of
# Art. 2 (LEI) and Art. 3 (DTI). Presence and those conditions only: the forms are ITS.FIELD_FORMATS', the
# codes ITS.CODE_LISTS'. The data sit in Part F of Table 2 and Part B of Tables 3 and 4, the sections below.
_CLASSIFICATION_SECTIONS = {
    WhitepaperType.OTHER: "crypto_asset",
    WhitepaperType.ART: "art",
    WhitepaperType.EMT: "emt",
}
CLASSIFICATION_RULES: dict[WhitepaperType, Rule] = {
    regime: Rule(
        rule_id="RTS.CLASSIFICATION_DATA",
        citation="Art. 2 und 3 i.V.m. Anhang VO (EU) 2025/421",
        section=section,
        label=(
            "Data for classifying the white paper in the ESMA register, with the LEI and DTI conditions of "
            "Delegated Regulation (EU) 2025/421"
        ),
        min_words=0,
        severity=Severity.BLOCKER,
    )
    for regime, section in _CLASSIFICATION_SECTIONS.items()
}
