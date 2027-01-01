#!/usr/bin/env python3
# ruff: noqa: E501  (HTML templates keep one element per line)
"""Generate one static page per rule in docs/rules/ from the Rule objects.

Every example on a page is a synthetic draft that is linted while the page is
built; the build stops if a result differs from the status the page states.
tests/test_rule_docs.py regenerates the pages and fails when the committed
copy is stale. Run: uv run python scripts/build_rule_docs.py
"""

from __future__ import annotations

import html
import json
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from micar_linter import __version__, citations, qa_references, tag_text
from micar_linter.classification_data import AUTHORITY_ITEMS, ITEMS, LAYOUTS, UNMAPPED_FIELDS
from micar_linter.contact import CONTACT_FIELDS
from micar_linter.explanation_fields import clean_answer
from micar_linter.lei import check_digits_for
from micar_linter.linter import (
    CONTACT_POINT_RULE_IDS,
    EU_LANGUAGES,
    NOT_APPROVED_STATEMENT_RULE_IDS,
    TEMPLATE_RULE_CHECKS,
    UNREAD_PAGES_RULE_IDS,
    Linter,
)
from micar_linter.mica_taxonomy import CONCEPT_FIELDS, TABLE_CONCEPTS
from micar_linter.point_fields import (
    ANNEX_REGIMES,
    CODE,
    FLAG,
    NO_DTI,
    NO_LEI,
    POINTS_BY_RULE,
    Alternative,
    Condition,
    Point,
    PointField,
    fields_text,
)
from micar_linter.rules import EXPLANATION_RULESETS, MARKETING_RULESETS, RULESETS
from micar_linter.rules.absolute_claims import ABSOLUTE_CLAIMS_RULE_IDS
from micar_linter.rules.base import Rule
from micar_linter.rules.explanation import EXPLANATION_RULE_IDS
from micar_linter.rules.future_value import FUTURE_VALUE_RULE_IDS
from micar_linter.rules.marketing import MARKETING_RULE_IDS, MARKETING_SECTION
from micar_linter.rules.points import POINT_RULE_IDS
from micar_linter.template_fields import FIELD_NAMES
from micar_linter.template_types import (
    AMOUNT,
    CODE_LIST_KINDS,
    CODES,
    CURRENCY,
    CURRENCY_OR_DTI,
    DATE,
    DECIMAL,
    DTI,
    DURATION,
    FIELD_TYPES,
    INTEGER,
    LEI,
    MEMBER_STATES,
    MIC,
    TABLE_NUMBERS,
)
from micar_linter.whitepaper import _RESERVED_METADATA_KEYS, Whitepaper, WhitepaperType

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "rules"
REPO = "https://github.com/sebastianfoerste/micar-whitepaper-linter"

REGIME_NAMES = {
    WhitepaperType.OTHER: "Annex I · other crypto-assets",
    WhitepaperType.ART: "Annex II · asset-referenced tokens",
    WhitepaperType.EMT: "Annex III · e-money tokens",
}
# The marketing communication rules (ADR 0009) run on a second kind of document, not on a white paper.
MARKETING_NAME = "Marketing communications · Art. 7, Art. 29 and Art. 53 MiCAR"
# The explanation rules (ADR 0013) run on a third kind of document.
EXPLANATION_NAME = "Explanations under Art. 8(4) MiCAR · crypto-assets other than ARTs and EMTs"
SOURCE_MODULES = {
    "COMMON": "common.py",
    "ANNEX_I": "annex_i.py",
    "ANNEX_II": "annex_ii.py",
    "ANNEX_III": "annex_iii.py",
    "ITS": "templates.py",
    "RTS": "templates.py",
    "MARKETING": "marketing.py",
    "EXPLANATION": "explanation.py",
}
# The stated status of an example on which the rule gives no finding: a field-level rule on a draft without
# field numbers (linter.runs_on).
NOT_RUN = "not run"
# Citations have not been re-read against the Official Journal since these pages were introduced,
# except those of the rules in OJ_CHECKED.
VERIFICATION_NOTE = (
    "Not re-verified since these pages were introduced (2026-10-20): EUR-Lex was unreachable from the "
    "build environment. The citation is the rule's own, unchanged."
)


def _oj_checked(provisions: str, also: str = "") -> str:
    return (
        "Checked on 2026-10-27 against the Official Journal text in English and German (OJ L 150, 9.6.2023) "
        f"and the consolidated version of 9 January 2024{also}. No amendment and no English or German "
        f"corrigendum changes {provisions}."
    )


def _oj_checked_2026_10_31(provisions: str) -> str:
    """The note of the rules read on 2026-10-31 (docs/research/2026-10-31-oj-verification.md)."""
    return (
        "Checked on 2026-10-31 against the Official Journal text in English and German (OJ L 150, 9.6.2023) and "
        "the consolidated version of 9 January 2024, as the Publications Office served them that day. No "
        f"amendment and no English or German corrigendum changes {provisions}. The reading is recorded in "
        "docs/research/2026-10-31-oj-verification.md."
    )


TEMPLATES = ", and against the templates of Implementing Regulation (EU) 2024/2984"
SUSTAINABILITY = (
    ", and against Delegated Regulation (EU) 2025/422 and the templates of Implementing Regulation (EU) 2024/2984"
)
OJ_CHECKED = {
    "COMMON.RISK_WARNING": _oj_checked("Art. 6(5), Art. 19(4) or Art. 51(4)"),
    "COMMON.MANAGEMENT_STATEMENT": _oj_checked("Art. 6(6), Art. 19(5), Art. 51(5) or the templates", TEMPLATES),
    "ANNEX_I.A": _oj_checked("Annex I Part A or the templates", TEMPLATES),
    "ANNEX_I.B": _oj_checked("Annex I Part B or the templates", TEMPLATES),
    "ANNEX_I.D": _oj_checked("Annex I Part D or the templates", TEMPLATES),
    "ANNEX_I.E": _oj_checked("Annex I Part E or the templates", TEMPLATES),
    "ANNEX_I.F": _oj_checked("Annex I Part F or the templates", TEMPLATES),
    "ANNEX_I.G": _oj_checked("Annex I Part G or the templates", TEMPLATES),
    "ANNEX_I.H": _oj_checked("Annex I Part H or the templates", TEMPLATES),
    "ANNEX_I.I": _oj_checked("Annex I Part I or the templates", TEMPLATES),
    "ANNEX_I.J": _oj_checked(
        "Art. 6(1), first subparagraph, point (j), Art. 4 of Delegated Regulation (EU) 2025/422 or the templates",
        SUSTAINABILITY,
    ),
    "ANNEX_II.A": _oj_checked("Annex II Part A or the templates", TEMPLATES),
    "ANNEX_II.B": _oj_checked("Annex II Part B or the templates", TEMPLATES),
    "ANNEX_II.C": _oj_checked("Annex II Part C or the templates", TEMPLATES),
    "ANNEX_II.E": _oj_checked("Annex II Part E or the templates", TEMPLATES),
    "ANNEX_II.F": _oj_checked("Annex II Part F or the templates", TEMPLATES),
    "ANNEX_II.G.COMPOSITION_DISCLOSURE": _oj_checked("Annex II Part G or the templates", TEMPLATES),
    "ANNEX_II.H": _oj_checked(
        "Art. 19(1), first subparagraph, point (h), Art. 4 of Delegated Regulation (EU) 2025/422 or the "
        "templates",
        SUSTAINABILITY,
    ),
    "ANNEX_III.A": _oj_checked("Art. 48, Annex III Part A or the templates", TEMPLATES),
    "ANNEX_III.B": _oj_checked("Annex III Part B or the templates", TEMPLATES),
    "ANNEX_III.C": _oj_checked("Annex III Part C"),
    "ANNEX_III.D": _oj_checked("Annex III Part D or Art. 49(4)"),
    "ANNEX_III.E": _oj_checked("Annex III Part E or the templates", TEMPLATES),
    "ANNEX_III.F": _oj_checked("Annex III Part F or the templates", TEMPLATES),
    "ANNEX_III.G": _oj_checked(
        "Art. 51(1), point (g), Art. 4 of Delegated Regulation (EU) 2025/422 or the templates", SUSTAINABILITY
    ),
    "COMMON.ABSOLUTE_CLAIMS": (
        "Checked on 2027-01-01 against the Official Journal text of Art. 6(2), Art. 19(2) and Art. 51(2) "
        "MiCAR in English and German (OJ L 150, 9.6.2023; CELEX 32023R1114). Those paragraphs require the "
        "information to be fair, clear and not misleading; they list no forbidden phrases. The listed "
        "wording is this repository's own reading of absolute claims beyond the future-value rules."
    ),
    "COMMON.NOTIFICATION_LEAD_TIME": (
        "Checked on 2027-01-01 against the Official Journal text of Art. 8(5), Art. 12(2) and Art. 51(11) "
        "MiCAR in English and German (OJ L 150, 9.6.2023; CELEX 32023R1114)."
    ),
    "COMMON.NOTIFICATION_DATE": (
        "Checked on 2026-10-27 against the Official Journal text in English and German (OJ L 150, 9.6.2023) "
        "and the consolidated version of 9 January 2024. No amendment and no English or German corrigendum "
        "changes Art. 6(8), Art. 19(7) or Art. 51(7). The date format was read in the English and German text "
        "of Implementing Regulation (EU) 2024/2984, which has no amendment or corrigendum."
    ),
    "COMMON.LANGUAGE": (
        "Checked on 2026-10-27 against the Official Journal text in English and German (OJ L 150, 9.6.2023) "
        "and the consolidated version of 9 January 2024. No amendment and no English or German corrigendum "
        "changes Art. 6(9), Art. 19(8) or Art. 51(8). The list of languages is Art. 1 of Council Regulation "
        "No 1 in its consolidated version of 1 July 2013."
    ),
    "ANNEX_II.D": (
        "Checked on 2026-10-27 against the Official Journal text in English and German (OJ L 150, 9.6.2023) "
        "and the consolidated version of 9 January 2024. No amendment and no English or German corrigendum "
        "changes Annex II Part D or Art. 39."
    ),
    "ANNEX_II.I": (
        "Checked on 2026-10-27 against the Official Journal text in English and German (OJ L 150, 9.6.2023) "
        "and the consolidated version of 9 January 2024. No amendment and no English or German corrigendum "
        "changes Annex II Parts D and G, Art. 39, Art. 46 or Art. 49(4), which the note on par value cites."
    ),
    "ANNEX_II.G.VALUATION_AUDIT": (
        "Checked on 2026-10-27 against the Official Journal text in English and German (OJ L 150, 9.6.2023) "
        "and the consolidated version of 9 January 2024, and against the templates of Implementing Regulation "
        "(EU) 2024/2984. No amendment and no English or German corrigendum changes Annex II Part D or the "
        "templates."
    ),
    "ANNEX_III.SAFEGUARDING": (
        "Checked on 2026-10-27 against the Official Journal text in English and German (OJ L 150, 9.6.2023) "
        "and the consolidated version of 9 January 2024, and against Article 7 of Directive 2009/110/EC in its "
        "consolidated version of 13 January 2018. No amendment and no English or German corrigendum changes "
        "Art. 54 or Annex III Part D."
    ),
    "ANNEX_I.NOT_APPROVED_STATEMENT": (
        "Checked on 2026-11-10 on EUR-Lex against the Official Journal text in English and German (OJ L 150, "
        "9.6.2023) and against field 02 of Table 2 of Implementing Regulation (EU) 2024/2984 in English and German, "
        "which prints the responsibility sentence for each person. The only amending act EUR-Lex lists, Regulation "
        "(EU) 2023/2869, adds Art. 110a; no English or German corrigendum changes Art. 6(3), and 2024/2984 has no "
        "amendment or corrigendum."
    ),
    "ANNEX_III.NOT_APPROVED_STATEMENT": (
        "Checked on 2026-11-10 on EUR-Lex against the Official Journal text in English and German (OJ L 150, "
        "9.6.2023) and against field I.02 of Table 4 of Implementing Regulation (EU) 2024/2984 in English and "
        "German. The only amending act EUR-Lex lists, Regulation (EU) 2023/2869, adds Art. 110a; no English or "
        "German corrigendum changes Art. 51(3), and 2024/2984 has no amendment or corrigendum."
    ),
    "COMMON.SUMMARY": (
        "Checked on 2026-10-30 against the Official Journal text in English and German (OJ L 150, 9.6.2023), the "
        "consolidated version of 9 January 2024, which differs there only in a footnote number, and the predefined "
        "warnings of field 07 of Table 2, I.04 of Table 3 and I.05 of Table 4 of Implementing Regulation (EU) "
        "2024/2984, as the Publications Office served them that day. No amendment and no English or German "
        "corrigendum changes Art. 6(7), Art. 19(6), Art. 51(6) or those fields."
    ),
    "ANNEX_I.A.P6": (
        "Checked on 2026-10-30 against the Official Journal text in English and German (OJ L 150, 9.6.2023), the "
        "consolidated version of 9 January 2024 and Table 2 of Implementing Regulation (EU) 2024/2984, whose "
        "fields A.8 to A.10 carry the point without a condition, as the Publications Office served them that day. "
        "No amendment and no English or German corrigendum changes Annex I Part A point 6 or the template."
    ),
    "ANNEX_III.A.P6": (
        "Checked on 2026-10-30 against the Official Journal text in English and German (OJ L 150, 9.6.2023), the "
        "consolidated version of 9 January 2024 and Table 4 of Implementing Regulation (EU) 2024/2984, whose "
        "fields A.9 to A.11 carry the point without a condition, as the Publications Office served them that day. "
        "No amendment and no English or German corrigendum changes Annex III Part A point 6 or the template."
    ),
    # Read on 2026-10-31 (docs/research/2026-10-31-oj-verification.md records the excerpts and addresses) and
    # again on 2026-12-03. The ESMA files the check reads are recorded in its status logic (_status_logic).
    "COMMON.IXBRL_TAGGING": (
        "Checked on 2026-10-31 against the Official Journal text of Implementing Regulation (EU) 2024/2984 in "
        "English and German, as the Publications Office served it that day. No amendment and no corrigendum is on "
        "record for it. Art. 2 has the wording the rule relies on (XHTML, Inline XBRL 1.1, the elements of the "
        "taxonomy). Art. 3 lets ESMA publish the taxonomy files, and those files give the taxonomy namespace, "
        "concepts and table entry points the check expects. The reading is recorded in "
        "docs/research/2026-10-31-oj-verification.md. Art. 2 and Art. 3 were read again on 2026-12-03 in English "
        "and German with the same result, and the Publications Office notice served that day lists no amendment "
        "and no corrigendum."
    ),
    "ANNEX_I.C": _oj_checked_2026_10_31("Annex I Part C"),
    "ANNEX_II.G.DEPOSIT_FLOOR_REVIEW": _oj_checked_2026_10_31(
        "Art. 35(4), Art. 36(4)(d), Art. 45(3) or Art. 45(7)(b); both percentages are floors for the regulatory "
        "technical standards that EBA drafts"
    ),
    "ANNEX_II.G.CUSTODY": _oj_checked_2026_10_31("Art. 36(2) or Art. 37"),
    **dict.fromkeys(
        FUTURE_VALUE_RULE_IDS,
        "Checked on 2026-12-15 against the Official Journal text in English and German (OJ L 150, 9.6.2023, "
        "CELEX 32023R1114) as the Publications Office Cellar served it that day: Art. 6(4) and Art. 19(3) MiCAR "
        "bar “any assertions as regards the future value of the crypto-asset(s)”, other than the statement of "
        "Art. 6(5) or Art. 19(4) (“keine Aussagen über den künftigen Wert”). Title IV has no such paragraph for "
        "e-money tokens. The patterns are this repository's own reading of what such an assertion looks like.",
    ),
}
# Rules that pass when the section holds a value of the right kind, a date, a language or contact details, at
# any length (linter.py).
ANSWER_CHECKS = {
    "COMMON.NOTIFICATION_LEAD_TIME": "the weekday count between notification and publication",
    "COMMON.NOTIFICATION_DATE": "a calendar date",
    "COMMON.LANGUAGE": "an official EU language",
    **dict.fromkeys(CONTACT_POINT_RULE_IDS, "a telephone number, an e-mail address and a period in days"),
}
# The template fields of each point rule, by the table its regime uses (contact.py).
POINT_TABLES = {WhitepaperType.OTHER: 2, WhitepaperType.EMT: 4}
# How the first-page statement rules read characters that do not change the words (Linter._apply).
CHARACTERS_READ = (
    "Characters that do not change the words do not stop a match: soft hyphens and zero-width characters are left "
    "out, the hyphens U+2010 and U+2011 read as “-”, and an umlaut given as a letter and a combining mark reads as "
    "one letter."
)
FILLER = "This synthetic sentence only adds length and states no fact about any issuer or token."
# A sentence that turns the scheme statement of the risk warning around, for the rule's examples.
TURNED_AROUND = "Investor compensation schemes and deposit guarantee schemes cover the crypto-asset."
# The predefined warning of field 07 of Table 2 of Implementing Regulation (EU) 2024/2984, which does not count
# toward the minimum of COMMON.SUMMARY (linter.py).
SUMMARY_WARNING = (
    "Warning This summary should be read as an introduction to the crypto-asset white paper. The prospective "
    "holder should base any decision to purchase this crypto-asset on the content of the crypto-asset white paper "
    "as a whole and not on the summary alone. The offer to the public of this crypto-asset does not constitute an "
    "offer or solicitation to purchase financial instruments and any such offer or solicitation can be made only "
    "by means of a prospectus or other offer documents pursuant to the applicable national law. This crypto-asset "
    "white paper does not constitute a prospectus as referred to in Regulation (EU) 2017/1129 of the European "
    "Parliament and of the Council or any other offer document pursuant to Union or national law."
)
# The warnings of field I.04 of Table 3 and I.05 of Table 4 differ from field 07 in the token named and, for an
# e-money token, in "and that any such offer".
SUMMARY_WARNING_ART = SUMMARY_WARNING.replace("purchase this crypto-asset on", "purchase this asset-referenced token on")
SUMMARY_WARNING_EMT = SUMMARY_WARNING.replace("purchase this crypto-asset on", "purchase this e-money token on").replace(
    "instruments and any such", "instruments and that any such"
)
# Field 07 of Table 2 in German.
SUMMARY_WARNING_DE = (
    "Warnhinweis: Diese Zusammenfassung ist als Einführung in das Kryptowerte-Whitepaper zu lesen. Der potenzielle "
    "Inhaber sollte jede Entscheidung über den Kauf des Kryptowerts auf der Grundlage des Inhalts des gesamten "
    "Kryptowerte-Whitepapers und nicht allein auf der Grundlage der Zusammenfassung treffen. Das öffentliche Angebot "
    "dieses Kryptowerts stellt kein Angebot und keine Aufforderung zum Kauf von Finanzinstrumenten dar und ein "
    "solches Angebot oder eine solche Aufforderung kann nur mittels eines Prospekts oder anderer im geltenden "
    "nationalen Recht vorgesehener Angebotsunterlagen erfolgen. Dieses Kryptowerte-Whitepaper stellt keinen Prospekt "
    "im Sinne der Verordnung (EU) 2017/1129 des Europäischen Parlaments und des Rates und kein anderes "
    "Angebotsdokument im Sinne von Unionsrecht oder nationalem Recht dar."
)
# The warning's four points in other words, which the check does not recognise.
SUMMARY_WARNING_PARAPHRASED = (
    "Read this summary only as an introduction to the white paper and base any purchase on the white paper as a "
    "whole. Nothing here offers financial instruments, and the white paper is no prospectus under Union or national "
    "law."
)
# The redemption statements of field I.06 of Table 3 and I.07 of Table 4 (Art. 19(6) and Art. 51(6), third
# subparagraph), each with a sentence on the conditions.
ART_REDEMPTION = (
    "The holders of asset-referenced tokens have a right of redemption at any time. The conditions for redemption "
    "are described in the redemption section of this white paper."
)
EMT_REDEMPTION = (
    "The holders of this e-money token have a right of redemption at any time and at par value. The conditions for "
    "redemption are described in the redemption section of this white paper."
)
FILLER_DE = "Dieser synthetische Satz dient nur der Länge und trifft keine Aussage über einen Emittenten oder Token."
FORMAT_GATE = {"COMMON.IXBRL_TAGGING"}
LEI_RULES = {"COMMON.LEI_CHECK_DIGITS", "COMMON.LEI_CONSISTENCY"}
# The rules that read every section, with the section their findings are anchored to (Rule.section).
ALL_SECTION_RULES = {
    **dict.fromkeys(LEI_RULES, "issuer"),
    **dict.fromkeys(FUTURE_VALUE_RULE_IDS, "summary"),
    "COMMON.ABSOLUTE_CLAIMS": "summary",
}
# Synthetic LEIs: an obviously fictitious 18-character base completed with computed check digits.
SYNTHETIC_LEI = "9999SYNTH0000ZZQ01" + check_digits_for("9999SYNTH0000ZZQ01")
OTHER_SYNTHETIC_LEI = "9999SYNTH0000ZZQ02" + check_digits_for("9999SYNTH0000ZZQ02")
BROKEN_LEI = SYNTHETIC_LEI[:-2] + f"{(int(SYNTHETIC_LEI[-2:]) + 1) % 100:02d}"
LEI_VERIFICATION_NOTE = (
    "Checked on 2026-10-27 against the Official Journal text in English and German: point 5 of Annex I "
    "Parts A, B and C and of Annex II and III Part A names the legal entity identifier or another identifier "
    "required pursuant to applicable national law, and Art. 2(1)(b) and (c) of Implementing Regulation (EU) "
    "2024/2984 ask for the LEI where available."
)


def verification_note(rule_id: str) -> str:
    """Which reading of the Regulation the rule's citation rests on."""
    if rule_id in OJ_CHECKED:
        return OJ_CHECKED[rule_id]
    if rule_id in POINT_RULE_IDS:
        return _point_verification(POINTS_BY_RULE[rule_id])
    if rule_id in TEMPLATE_VERIFICATION:
        return TEMPLATE_VERIFICATION[rule_id]
    return VERIFICATION_NOTE


STATEMENT_APPROVAL = (
    "This crypto-asset white paper has not been approved by any competent authority in any Member State of "
    "the European Union."
)
# The German statement as Art. 6 Abs. 3 and Art. 51 Abs. 3 MiCAR and the templates of Implementing Regulation (EU)
# 2024/2984 word it (Table 2 field 02, Table 4 field I.02).
STATEMENT_APPROVAL_DE = (
    "Dieses Kryptowerte-Whitepaper wurde von keiner zuständigen Behörde eines Mitgliedstaats der Europäischen "
    "Union genehmigt."
)
STATEMENT_CLAUSE_DE = "trägt die alleinige Verantwortung für den Inhalt dieses Kryptowerte-Whitepapers."
NEVER_PASS = {"COMMON.IXBRL_TAGGING", "ANNEX_II.G.DEPOSIT_FLOOR_REVIEW"}
UNTESTED_REGIMES = {
    "ANNEX_II": "The Annex II rules have not yet been run against a real ART white paper.",
    "ANNEX_III": (
        "The Annex III rules were run locally on eleven EMT white papers from ESMA's interim register on 16 "
        "December 2026; the files are not in this repository."
    ),
    "ITS": (
        "The template checks were run locally on ten notified white papers for crypto-assets other than ARTs and "
        "EMTs (Table 2) from ESMA's interim register, on 25 November and 5 December 2026, and on eleven EMT white "
        "papers (Table 4) from the same register on 16 December 2026; the files are not in this repository. They "
        "have not yet been run against a real ART white paper, as the register listed none that day; for Table 3 "
        "they follow the Official Journal text only."
    ),
    "RTS": (
        "The checks of the Delegated Regulations (sustainability indicators, register classification data) were run "
        "locally on ten notified white papers for crypto-assets other than ARTs and EMTs (Table 2) from ESMA's "
        "interim register, on 25 November and 5 December 2026, and on eleven EMT white papers (Table 4) from the "
        "same register on 16 December 2026; the files are not in this repository. They have not yet been run "
        "against a real ART white paper, as the register listed none that day."
    ),
    "MARKETING": "The marketing communication checks have not yet been run against a real marketing communication.",
    "EXPLANATION": (
        "The explanation checks have not yet been run against a real explanation under Art. 8(4) MiCAR. They were "
        "run on the blank template of Annex A in English and German, as PDF, which gives no pass."
    ),
}
# A rule whose real-file runs differ from its family's (UNTESTED_REGIMES): its own note replaces the family's.
UNTESTED_RULES = {
    "ITS.TAG_TEXT_CONSISTENCY": (
        "This check was run locally on three notified white papers for crypto-assets other than ARTs and EMTs "
        "(Table 2) from ESMA's interim register on 15 December 2026, and on eleven EMT white papers (Table 4) from "
        "the same register on 16 December 2026; the files are not in this repository. Of the Table 2 files, two "
        "carried no fact of Table 2, and the third, with 217 facts of the table, gave four fields for review. Six "
        "of the EMT files carried 115 to 141 facts of Table 4 each; of the other five, one tagged its facts in a "
        "namespace that is not the taxonomy's, one used a draft of the taxonomy from 2023 and three were HTML "
        "that is no well-formed XML. It has not yet been run against a real ART white paper, as the register "
        "listed none that day; for Table 3 it follows the taxonomy files only."
    ),
}
# Why a rule runs with other terms or another minimum for some regimes. The build stops when a rule
# ID has more than one Rule in RULESETS and no note here.
VARIANT_NOTES = {
    "MARKETING.IDENTIFIABLE": (
        "Art. 7(1)(a), Art. 29(1)(a) and Art. 53(1)(a) MiCAR each ask that the communication be clearly "
        "identifiable as such. The check is the same; the citation follows the regime."
    ),
    "MARKETING.MISLEADING_CLAIMS": (
        "Art. 7(1)(b), Art. 29(1)(b) and Art. 53(1)(b) MiCAR each ask that the information be fair, clear and "
        "not misleading. The listed claims are the same; the citation follows the regime."
    ),
    "MARKETING.CONSISTENCY": (
        "Art. 7(1)(c), Art. 29(1)(c) and Art. 53(1)(c) MiCAR each ask that the information be consistent with "
        "the white paper. The check is the same; the citation follows the regime."
    ),
    "MARKETING.WHITE_PAPER_AND_CONTACT": (
        "Art. 7(1)(d) names the website of the offeror, the person seeking admission to trading or the operator "
        "of the trading platform. Art. 29(1)(d) and Art. 53(1)(d) name the issuer's website. The check looks for "
        "a website, a telephone number and an e-mail address in every regime and cannot tell whose they are."
    ),
    "MARKETING.PUBLICATION_TIMING": (
        "Art. 7(2), Art. 29(6) and Art. 53(6) MiCAR each bar dissemination before the white paper is published. "
        "The check is the same; the citation follows the regime."
    ),
    "MARKETING.REDEMPTION": (
        "Art. 29(2) asks for a right of redemption at any time. Art. 53(2) asks for that right at any time and "
        "at par value. Title II has no such marketing statement."
    ),
    "COMMON.RISK_WARNING": (
        "Art. 6(5) and Art. 19(4) MiCAR require a statement that the crypto-asset may lose its value in part "
        "or in full, may not always be transferable and may not be liquid, and that investor compensation "
        "and deposit guarantee schemes do not cover it; the listed terms come from that wording. Art. 51(4) "
        "asks an e-money token white paper only for the two scheme warnings, so EMT drafts are checked for "
        "those, and only wording that turns them around sends an EMT warning to review. The utility-token "
        "statement of Art. 6(5)(d) applies to utility tokens only and is not checked here; in a numbered-field "
        "draft, ITS.PREDEFINED_TEXT checks it in field 05 of Table 2."
    ),
    "RTS.CLASSIFICATION_DATA": (
        "The register data sit in another Part of each template (Part F of Table 2, Part B of Tables 3 and 4), so "
        "the rule anchors its finding to the section of that Part: crypto_asset, art or emt. The check itself is the "
        "same; it reads the fields of the regime's table."
    ),
}


@dataclass(frozen=True)
class Example:
    title: str
    expected: str
    draft: dict
    note: str
    # A numbered-field draft as the XHTML loader reads it: (number, label, answer) per field.
    fields: tuple[tuple[str, str, str], ...] = ()
    # A marketing communication example: the text of the white paper given with --whitepaper, or None for none.
    reference: str | None = None
    # An explanation example (kind "explanation"): what the white paper given with --whitepaper offers the
    # consistency check (whitepaper.reference_whitepaper), or None for none, and whether the page shows it.
    reference_whitepaper: dict | None = None
    kind: str = "white_paper"
    shows_reference: bool = False
    # A numbered-field draft's tagged Inline XBRL facts as the loader reads them (tagged_facts.py), or None
    # where the example has none to give.
    facts: tuple[tag_text.TaggedFact, ...] | None = None


def _rule_sets() -> list[tuple[WhitepaperType, tuple[Rule, ...]]]:
    """The white paper rule sets, then the marketing communication (ADR 0009) and explanation (ADR 0013) rule
    sets."""
    return [*RULESETS.items(), *MARKETING_RULESETS.items(), *EXPLANATION_RULESETS.items()]


def regimes_by_rule() -> dict[str, list[WhitepaperType]]:
    found: dict[str, list[WhitepaperType]] = {}
    for regime, rules in _rule_sets():
        for rule in rules:
            found.setdefault(rule.rule_id, []).append(regime)
    return found


def all_rules() -> list[Rule]:
    seen: dict[str, Rule] = {}
    for _, rules in _rule_sets():
        for rule in rules:
            seen.setdefault(rule.rule_id, rule)
    return list(seen.values())


def variants(rule_id: str) -> list[tuple[Rule, list[WhitepaperType]]]:
    """The distinct Rule objects that carry one ID, each with the regimes that run it."""
    found: dict[Rule, list[WhitepaperType]] = {}
    for regime, rules in _rule_sets():
        for rule in rules:
            if rule.rule_id == rule_id:
                found.setdefault(rule, []).append(regime)
    return list(found.items())


def _annexes(regimes: list[WhitepaperType]) -> str:
    return ", ".join(REGIME_NAMES[regime].split(" · ")[0] for regime in regimes)


def _named(patterns: tuple[str, ...]) -> list[tuple[str, str]]:
    """The listed terms written as patterns (rules/terms.py): each named group's name and its pattern."""
    return [
        (name.replace("_", " "), pattern) for pattern in patterns for name in re.compile(pattern).groupindex
    ]


def _listed(rule: Rule) -> list[str]:
    """The English terms a passing example names; each pattern matches its own name (tests/test_rules.py)."""
    return [*rule.required_terms, *(name for name, _ in _named(rule.required_patterns))]


def _passing_text(rule: Rule) -> str:
    listed = _listed(rule)
    sentence = "Synthetic example naming " + ", ".join(listed) + "." if listed else ""
    words = sentence.split()
    while len(words) < rule.min_words:
        words += FILLER.split()
    return " ".join(words)


def _draft(rule: Rule, regime: WhitepaperType, text: str, **metadata: object) -> dict:
    draft: dict = {"title": "Synthetic rule example", "type": regime.value}
    draft.update(metadata)
    draft["sections"] = {rule.section: text}
    return draft


def _responsibility(person: str) -> str:
    return f"The {person} of the crypto-asset is solely responsible for the content of this crypto-asset white paper."


def examples(rule: Rule, regime: WhitepaperType) -> list[Example]:
    if rule.rule_id in MARKETING_RULE_IDS:
        return _marketing_examples(rule)
    if rule.rule_id in EXPLANATION_RULE_IDS:
        return _explanation_examples(rule)
    if rule.rule_id in POINT_RULE_IDS:
        return _point_examples(rule, regime)
    if rule.rule_id in TEMPLATE_RULES:
        return _template_examples(rule, regime)
    if rule.rule_id == "COMMON.IXBRL_TAGGING":
        return [
            Example(
                "Any JSON draft",
                "missing",
                {"title": "Synthetic rule example", "type": regime.value, "sections": {}},
                "A JSON, DOCX, PDF or Markdown draft cannot carry Inline XBRL, so the blocker stays open. "
                "An XHTML file is checked for Inline XBRL 1.1, closed ESMA MiCA Taxonomy 2025 concepts and "
                "table entry points, and offline ESMA Reporting Manual v1.0 rules, and then shows Review "
                "because Formula 1.0 tag completeness needs a taxonomy validator. A saved iXBRL viewer "
                "page stays Missing: its text is unpacked for the content checks, and its format is not checked.",
            )
        ]
    if rule.rule_id in FUTURE_VALUE_RULE_IDS:
        return _future_value_examples(rule, regime)
    if rule.rule_id in ABSOLUTE_CLAIMS_RULE_IDS:
        return _absolute_claims_examples(rule, regime)
    if rule.rule_id in LEI_RULES:
        base = {"title": "Synthetic rule example", "type": regime.value}
        issuer = f"Synthetic Issuer AG, a fictional company. LEI: {SYNTHETIC_LEI}."
        if rule.rule_id == "COMMON.LEI_CHECK_DIGITS":
            return [
                Example(
                    "No LEI and no party section",
                    "missing",
                    {**base, "sections": {"summary": "Synthetic summary of a fictional token."}},
                    "Without an LEI there are no check digits to verify, and no party section says who the "
                    "parties are, so the rule fails closed.",
                ),
                Example(
                    "Party section without an LEI",
                    "review",
                    {**base, "sections": {"issuer": "Synthetic Issuer AG."}},
                    "Point 5 of each party Part allows another identifier required pursuant to applicable "
                    "national law in place of the LEI, so a reviewer checks which one the draft gives.",
                ),
                Example(
                    "Check digits do not match",
                    "review",
                    {**base, "sections": {"issuer": f"Synthetic Issuer AG. LEI: {BROKEN_LEI}."}},
                    "The last two digits do not satisfy ISO/IEC 7064 MOD 97-10, which usually means a typo.",
                ),
                Example(
                    "Malformed LEI next to a valid one",
                    "review",
                    {
                        **base,
                        "sections": {
                            "issuer": issuer,
                            "offeror": f"Synthetic Offeror GmbH. LEI: {OTHER_SYNTHETIC_LEI[:-1]}.",
                        },
                    },
                    "The offeror section names an LEI and gives a code of 19 characters, one short of an LEI, so "
                    "the code is malformed. The valid issuer LEI does not let the rule pass.",
                ),
                Example(
                    "Malformed LEI in a section that names no LEI",
                    "review",
                    {
                        **base,
                        "sections": {
                            "issuer": issuer,
                            "offer_or_admission": (
                                f"Synthetic Admission GmbH ({OTHER_SYNTHETIC_LEI[:-1]}) seeks admission to trading."
                            ),
                        },
                    },
                    "The draft names an LEI, so every section is read, this one too, though it is no party "
                    "section and names no LEI label. In a PDF, DOCX, Markdown, XHTML or HTML file the text "
                    "outside the sections is read as well: headings, tables and text in no section.",
                ),
                Example(
                    "Check digits match",
                    "pass",
                    {**base, "sections": {"issuer": issuer}},
                    "The code is well formed. The check does not ask a registry whether the LEI exists or "
                    "belongs to the named entity.",
                ),
            ]
        return [
            Example(
                "No party section",
                "missing",
                {**base, "sections": {"summary": f"LEI {SYNTHETIC_LEI}."}},
                "The draft has no issuer, offeror or trading platform operator section to compare the LEI with.",
            ),
            Example(
                "No LEI in a party section",
                "review",
                {**base, "sections": {"issuer": "Synthetic Issuer AG.", "summary": f"LEI {SYNTHETIC_LEI}."}},
                "The issuer section carries no valid LEI. It may give another identifier required pursuant to "
                "applicable national law, which a reviewer checks.",
            ),
            Example(
                "LEI outside the party sections",
                "review",
                {
                    **base,
                    "sections": {"issuer": issuer, "summary": f"The issuer's LEI is {OTHER_SYNTHETIC_LEI}."},
                },
                "The summary names a valid LEI that no party section states.",
            ),
            Example(
                "Same LEI throughout",
                "pass",
                {**base, "sections": {"issuer": issuer, "summary": f"The issuer's LEI is {SYNTHETIC_LEI}."}},
                "Every valid LEI in the draft matches a party section, and the issuer states one.",
            ),
            Example(
                "LEI of the provider in charge of the placing",
                "pass",
                {
                    **base,
                    "sections": {
                        "issuer": issuer,
                        "offer_or_admission": f"CASP identifier: {OTHER_SYNTHETIC_LEI}",
                    },
                },
                "Field E.31 of Table 2 asks for the LEI of the crypto-asset service provider in charge of the "
                "placing. Its label names the role, so the code is not compared with the party sections.",
            ),
        ]
    if rule.rule_id in NOT_APPROVED_STATEMENT_RULE_IDS:
        emt = regime is WhitepaperType.EMT
        named, other = ("issuer", "offeror") if emt else ("offeror", "issuer")
        return [
            Example(
                "Statement absent",
                "missing",
                {"title": "Synthetic rule example", "type": regime.value, "sections": {}},
                "The section key is missing or empty.",
            ),
            Example(
                "Statement names someone else",
                "review",
                _draft(rule, regime, f"{STATEMENT_APPROVAL} {_responsibility(other)}"),
                "Art. 51(3) MiCAR names the issuer, so the responsibility sentence is not found."
                if emt
                else "Art. 6(3) MiCAR names the offeror, the person seeking admission to trading or the operator "
                "of the trading platform; this statement names the issuer.",
            ),
            Example(
                "German statement in other words",
                "review",
                _draft(
                    rule,
                    regime,
                    f"{STATEMENT_APPROVAL_DE} Der Anbieter des Kryptowerts {STATEMENT_CLAUSE_DE}"
                    if emt
                    else f"{STATEMENT_APPROVAL_DE} Die Person, die die Zulassung zum Handel beantragt, "
                    f"{STATEMENT_CLAUSE_DE}",
                    language="de",
                ),
                "Art. 51 Abs. 3 MiCAR names the issuer (“Der Emittent des Kryptowerts”), so the responsibility "
                "sentence is not found."
                if emt
                else "Art. 6 Abs. 3 UAbs. 2 MiCAR names the person seeking admission to trading but prints no German "
                "sentence for it. Field 02 of Table 2 prints “Die Person, die die Zulassung des Kryptowerts zum "
                "Handel beantragt, trägt …”, and only that sentence passes for this person.",
            ),
            Example(
                "Statement in the checked wording",
                "pass",
                _draft(rule, regime, f"{STATEMENT_APPROVAL} {_responsibility(named)}"),
                "Both sentences in the English wording the rule checks. A pass says the words matched; the check "
                "cannot see whether the statement is on the first page.",
            ),
            Example(
                "German statement in the checked wording",
                "pass",
                _draft(
                    rule,
                    regime,
                    f"{STATEMENT_APPROVAL_DE} Der {'Emittent' if emt else 'Anbieter'} des Kryptowerts "
                    f"{STATEMENT_CLAUSE_DE}",
                    language="de",
                ),
                "Both sentences in the German wording of the Official Journal, which a German draft is checked for."
                + (
                    ""
                    if emt
                    else " The sentences for the person seeking admission to trading and the operator of the "
                    "trading platform, as field 02 of Table 2 prints them, pass too."
                ),
            ),
        ]
    if rule.rule_id == "COMMON.NOTIFICATION_LEAD_TIME":
        return [
            Example(
                "No notification date",
                "missing",
                _draft(rule, regime, "TBD"),
                "Without a notification date the period cannot be counted, so the rule fails closed.",
            ),
            Example(
                "Fewer than 20 weekdays",
                "review",
                {
                    "title": "Synthetic rule example",
                    "type": regime.value,
                    "sections": {
                        "notification_date": "Date of notification: 2026-03-02",
                        "offer_or_admission": "Publication date: 2026-03-27.",
                    },
                },
                "Nineteen weekdays lie between the dates. Public holidays are not deducted; a short "
                "count goes to review.",
            ),
            Example(
                "More than the review margin",
                "pass",
                {
                    "title": "Synthetic rule example",
                    "type": regime.value,
                    "sections": {
                        "notification_date": "Date of notification: 2026-03-02",
                        "offer_or_admission": "Publication date: 2026-04-06.",
                    },
                },
                "Twenty-five weekdays lie between the dates, above the review margin.",
            ),
        ]
    if rule.rule_id in ANSWER_CHECKS:
        absent = [
            Example(
                "Section absent",
                "missing",
                {"title": "Synthetic rule example", "type": regime.value, "sections": {}},
                "The section key is missing or empty.",
            ),
            Example(
                "Placeholder",
                "missing",
                _draft(rule, regime, "TBD"),
                "A placeholder alone is no answer, so the section counts as missing.",
            ),
        ]
        if rule.rule_id in CONTACT_POINT_RULE_IDS:
            return [*absent, *_contact_examples(rule, regime)]
        if rule.rule_id == "COMMON.NOTIFICATION_DATE":
            return [
                *absent,
                Example(
                    "Month without a day",
                    "review",
                    _draft(rule, regime, "Notified in March 2026."),
                    "A month and a year name no calendar date.",
                ),
                Example(
                    "Date in the template format",
                    "pass",
                    _draft(rule, regime, "Date of notification: 2026-03-02"),
                    "Since 23 December 2025 the template of Implementing Regulation (EU) 2024/2984 has the "
                    "date reported as YYYY-MM-DD (field 01 of Table 2, I.01 of Tables 3 and 4). Four words "
                    "suffice. The check does not confirm that the date is the date of notification.",
                ),
            ]
        return [
            *absent,
            Example(
                "No language named",
                "review",
                _draft(
                    rule,
                    regime,
                    "This white paper is drawn up in a language customary in the sphere of international finance.",
                ),
                "The sentence repeats the wording of the requirement and names no language.",
            ),
            Example(
                "Answer to the template field",
                "pass",
                _draft(rule, regime, "Language or languages of the crypto-asset white paper: English"),
                "Since 23 December 2025 the template of Implementing Regulation (EU) 2024/2984 asks for the "
                "language or languages of the white paper, from a closed list of EU languages. The check does "
                "not decide whether the language meets the home or host Member State requirement.",
            ),
        ]
    if rule.rule_id == "ANNEX_II.G.DEPOSIT_FLOOR_REVIEW":
        flags = {
            "references_official_currency": True,
            "art_significant": False,
            "article_45_7b_required_by_authority": False,
        }
        return [
            Example(
                "Characterisation not stated",
                "review",
                _draft(rule, regime, "The reserve is held in deposits."),
                "The draft does not state the three characterisation flags, so no candidate floor applies yet.",
            ),
            Example(
                "Flags stated, no percentage",
                "missing",
                _draft(rule, regime, "The reserve is held in deposits.", **flags),
                "The flags point to a candidate floor, but the section states no deposit share.",
            ),
            Example(
                "Flags stated, percentage present",
                "review",
                _draft(rule, regime, "The issuer keeps 40% of the reserve in deposits.", **flags),
                "A percentage is detected and listed for a lawyer. The check never decides whether it meets "
                "a floor.",
            ),
        ]
    if rule.rule_id == "COMMON.SUMMARY":
        return _summary_examples(rule)
    result = [
        Example(
            "Section absent",
            "missing",
            {"title": "Synthetic rule example", "type": regime.value, "sections": {}},
            "The section key is missing or empty.",
        ),
    ]
    thin = " ".join(_listed(rule)) or "Short."
    if len(thin.split()) < rule.min_words:
        result.append(
            Example(
                "Thin section",
                "review",
                _draft(rule, regime, thin),
                f"Every listed term appears, but the section is shorter than {rule.min_words} words.",
            )
        )
    if rule.rule_id == "ANNEX_II.I":
        result.append(
            Example(
                "Redemption at par",
                "review",
                _draft(rule, regime, _passing_text(rule) + " Holders redeem at par."),
                "Every listed term appears and the section is long enough. It mentions par value, and "
                "redemption at par value is the e-money token rule of Art. 49(4) MiCAR; an ART issuer redeems "
                "by paying funds, other than electronic money, equivalent to the market value of the "
                "referenced assets, or by delivering those assets (Art. 39(2) MiCAR).",
            )
        )
        reserve = " Reserve bills are bought at a discount and redeemed at par."
        result.append(
            Example(
                "Reserve asset at par",
                "review",
                _draft(rule, regime, _passing_text(rule) + reserve),
                "The note also follows where par value describes the reserve of assets. The check reads the "
                "words and leaves it to the reviewer whether the token's redemption depends on par value.",
            )
        )
    result.append(
        Example(
            "Section that matches",
            "pass",
            _draft(rule, regime, _passing_text(rule)),
            "This text passes and shows what the check measures: listed terms and length. It is not "
            "model disclosure wording and does not meet MiCAR.",
        )
    )
    if _named(rule.prohibited_patterns):
        result.append(
            Example(
                "Statement turned around",
                "review",
                _draft(rule, regime, f"{_passing_text(rule)} {TURNED_AROUND}"),
                "Every listed term appears, but the text says that the schemes cover the crypto-asset, the "
                "opposite of the required statement, so a reviewer checks it.",
            )
        )
    return result


def _absolute_claims_examples(rule: Rule, regime: WhitepaperType) -> list[Example]:
    base = {"title": "Synthetic rule example", "type": regime.value}
    return [
        Example(
            "No section with text",
            "missing",
            {**base, "sections": {"summary": "TBD"}},
            "Every section is empty or holds only a placeholder, so there is nothing to search.",
        ),
        Example(
            "Listed absolute claim",
            "review",
            {**base, "sections": {"summary": "This token is risk-free and fully insured."}},
            "The finding names the listed wording (no risk, fully insured), never the draft text.",
        ),
        Example(
            "Negated claim",
            "pass",
            {**base, "sections": {"summary": "The token is not risk-free. Read the risk warning."}},
            "A negation in the sentence stops the match. A pass means none of the listed wordings was found.",
        ),
        Example(
            "German claim",
            "review",
            {**base, "sections": {"summary": "Der Token ist risikofrei und staatlich garantiert."}},
            "English and German patterns run in a draft of either language.",
        ),
    ]


def _future_value_examples(rule: Rule, regime: WhitepaperType) -> list[Example]:
    base = {"title": "Synthetic rule example", "type": regime.value}
    paragraph, statement = ("6(4)", "6(5)") if rule.rule_id == "ANNEX_I.FUTURE_VALUE" else ("19(3)", "19(4)")
    loss = (
        "The crypto-asset may lose its value in part or in full, may not always be transferable and may not be "
        "liquid."
    )
    return [
        Example(
            "No section with text",
            "missing",
            {**base, "sections": {"summary": "TBD", "risk_warning": ""}},
            "Every section is empty or holds only a placeholder, so there is nothing to search and the rule fails "
            "closed.",
        ),
        Example(
            "Loss-of-value statement and hedged wording",
            "pass",
            {
                **base,
                "sections": {
                    "summary": "Synthetic summary of a fictional token. Its value may increase or decrease.",
                    "risk_warning": loss,
                },
            },
            f"The statement of Art. {statement} is the one statement on value that Art. {paragraph} allows, and "
            "wording that the value may rise or fall is not one of the listed wordings.",
        ),
        Example(
            "A negated forecast",
            "pass",
            {
                **base,
                "sections": {
                    "summary": "There is no guarantee that the price of the fictional token will rise.",
                    "risk_warning": loss,
                },
            },
            "A negation earlier in the sentence governs the wording, so it is not sent to review.",
        ),
        Example(
            "A rising price and a price target",
            "review",
            {
                **base,
                "sections": {
                    "summary": "The price of the fictional token will rise after listing.",
                    "risks": "Our price target for the fictional token is EUR 5.",
                    "risk_warning": loss,
                },
            },
            "The finding names the wordings found, rising value and price forecast, and the sections that hold "
            "them, never the draft text.",
        ),
        Example(
            "German wording in an English draft",
            "review",
            {
                **base,
                "sections": {
                    "summary": "Der Kurs des fiktiven Tokens wird voraussichtlich steigen.",
                    "risk_warning": loss,
                },
            },
            "The English and German wordings are read in a draft of either language.",
        ),
    ]


def _summary_examples(rule: Rule) -> list[Example]:
    """COMMON.SUMMARY: the listed terms and length, the warning's four points and the redemption statement."""
    other, art, emt = WhitepaperType.OTHER, WhitepaperType.ART, WhitepaperType.EMT
    thin = " ".join(_listed(rule))
    body = _passing_text(rule)
    german = "Diese Zusammenfassung nennt wesentliche Informationen zu dem Angebot. " + " ".join([FILLER_DE] * 5)
    return [
        Example(
            "Section absent",
            "missing",
            {"title": "Synthetic rule example", "type": other.value, "sections": {}},
            "The section key is missing or empty.",
        ),
        Example(
            "Thin section",
            "review",
            _draft(rule, other, thin),
            "Every listed term appears, but the section is shorter than 80 words and holds no warning.",
        ),
        Example(
            "Predefined warning and a short summary",
            "review",
            _draft(rule, other, f"{SUMMARY_WARNING} {thin}"),
            "The section has more than 80 words, but the predefined warning of the template does not count "
            "toward them, so the summary itself is thin.",
        ),
        Example(
            "Summary without the warning",
            "review",
            _draft(rule, other, body),
            "Every listed term appears and the section is long enough, but the warning of Art. 6(7), second "
            "subparagraph, is not found. The finding names the four points.",
        ),
        Example(
            "Warning in other words",
            "review",
            _draft(rule, other, f"{SUMMARY_WARNING_PARAPHRASED} {body}"),
            "The paraphrase states the four points in its own words. Only the template's wording is recognised, "
            "so the finding names all four points for the reviewer; the paraphrase counts toward the 80 words.",
        ),
        Example(
            "Warning and summary (other crypto-asset)",
            "pass",
            _draft(rule, other, f"{SUMMARY_WARNING} {body}"),
            "The template's warning (field 07 of Table 2) and 80 own words naming the listed terms. A pass means "
            "the check matched, nothing more; the text is not model disclosure wording.",
        ),
        Example(
            "ART summary without the redemption statement",
            "review",
            _draft(rule, art, f"{SUMMARY_WARNING_ART} {body}"),
            "Art. 19(6), third subparagraph, has the summary state that the holders have a right of redemption at "
            "any time, and the conditions for redemption. No sentence names redemption together with “at any "
            "time”.",
        ),
        Example(
            "ART summary with the redemption statement",
            "pass",
            _draft(rule, art, f"{SUMMARY_WARNING_ART} {body} {ART_REDEMPTION}"),
            "The warning of field I.04 of Table 3 and the redemption statement of field I.06. The conditions for "
            "redemption are not checked.",
        ),
        Example(
            "EMT summary without par value",
            "review",
            _draft(
                rule,
                emt,
                f"{SUMMARY_WARNING_EMT} {body} The holders of this e-money token have a right of redemption at any "
                "time.",
            ),
            "Art. 51(6), third subparagraph, has the summary state that the holders have a right of redemption at "
            "any time and at par value; par value is not named.",
        ),
        Example(
            "EMT summary with the redemption statement",
            "pass",
            _draft(rule, emt, f"{SUMMARY_WARNING_EMT} {body} {EMT_REDEMPTION}"),
            "The warning of field I.05 of Table 4 and the redemption statement of field I.07.",
        ),
        Example(
            "German draft with the template warning",
            "pass",
            _draft(rule, other, f"{SUMMARY_WARNING_DE} {german}", language="de"),
            "The German warning of field 07 of Table 2, the German listed terms and 80 own words. The warning is "
            "left out of the count in German too.",
        ),
    ]


def _contact_examples(rule: Rule, regime: WhitepaperType) -> list[Example]:
    """Point 6 in a draft without field numbers: the section is searched for the three items."""
    person = "issuer" if regime is WhitepaperType.EMT else "offeror"
    german = "emittent" if regime is WhitepaperType.EMT else "anbieter"
    phone, email = "+49 30 0000 0000", f"contact@{person}.example"
    names = FIELD_NAMES[regime]
    phone_field, email_field, days_field = (names[number] for number in CONTACT_FIELDS[regime])
    company = f"Synthetic {person.capitalize()} GmbH, a fictional company."
    return [
        Example(
            "No contact details",
            "review",
            _draft(rule, regime, f"{company} The members of its management body are two fictional managing directors."),
            f"The section names the {person} and its management body and gives no telephone number, e-mail address "
            "or response time.",
        ),
        Example(
            "No response time",
            "review",
            _draft(rule, regime, f"{company} Telephone: {phone}. E-mail: {email}."),
            "The period of days within which an investor will receive an answer is missing.",
        ),
        Example(
            "Answers under the template's field names",
            "pass",
            _draft(rule, regime, f"{phone_field}: {phone}. {email_field}: {email}. {days_field}: 5"),
            f"Each item has the shape the check looks for. A pass does not show that the number or the address works "
            f"or belongs to the {person}.",
        ),
        Example(
            "German draft",
            "pass",
            _draft(
                rule,
                regime,
                f"Telefonnummer zur Kontaktaufnahme: {phone}. E-Mail-Adresse: kontakt@{german}.example. Anleger "
                "erhalten innerhalb von fünf Werktagen eine Antwort.",
                language="de",
            ),
            "The period counts in German words too, here five working days written out.",
        ),
    ]

# --- The template rules (rules/templates.py) ------------------------------------------------------------------

TEMPLATE_RULES = set(TEMPLATE_RULE_CHECKS)
TABLE_FIELDS = (
    "fields 02 to 07 of Table 2, I.02 to I.04 and I.06 of Table 3 and I.02 to I.05 and I.07 of Table 4"
)
_TEMPLATE_OJ = (
    "Checked on 2026-11-04 against the English and German Official Journal text of Implementing Regulation (EU) "
    "2024/2984 (OJ L, 2024/2984, 3.12.2024) as the Publications Office Cellar served it{also}. No amendment or "
    "corrigendum was searched for."
)
TEMPLATE_VERIFICATION = {
    "ITS.NOTIFICATION_DATE_FORMAT": _TEMPLATE_OJ.format(also=": the form column of field 01 of Table 2 and I.01 of Tables 3 and 4"),
    "ITS.PREDEFINED_TEXT": _TEMPLATE_OJ.format(
        also=", and the management body's statement against Art. 6(6), Art. 19(5) and Art. 51(5) of the English and "
        "German Official Journal text of MiCAR (OJ L 150, 9.6.2023)"
    ),
    "ITS.FIELD_FORMATS": _TEMPLATE_OJ.format(also=": the legend of Table 1 and the form column of Tables 2 to 4"),
    "ITS.CODE_LISTS": _TEMPLATE_OJ.format(also=": the form column of Tables 2 to 4"),
    "RTS.SUSTAINABILITY_INDICATORS": (
        "Checked on 2026-11-27 against the English and German Official Journal text of Delegated Regulation (EU) "
        "2025/422 (OJ L, 2025/422, 31.3.2025) as the Publications Office Cellar served it: Art. 4(1), (2) and "
        "(3) and Tables 1 to 4 of its Annex. On 2026-12-03 Art. 4 was read again in English and German; the English "
        "and German names and the formats of S.1 to S.36, and the field on sources and methodologies that each "
        "indicator needs, were compared with the same text without a mismatch; and the Publications Office notice "
        "served that day lists no amendment and no corrigendum."
    ),
    "ITS.CROSS_FIELD_CONSISTENCY": (
        "Checked on 2026-11-27 against Art. 8(5), Art. 9(1), Art. 12(2), Art. 28 and Art. 51(11) and (13) MiCAR "
        "(OJ L 150, 9.6.2023) and Annex Tables 2 to 4 of Implementing Regulation (EU) 2024/2984 (OJ L, 2024/2984, "
        "3.12.2024); that check also read Art. 6(2) of Delegated Regulation (EU) 2025/422 (OJ L, 2025/422, "
        "31.3.2025) for a comparison of the LEI in S.2, which was removed on 2026-12-03. Read again on 2026-12-03 "
        "in the English and German Official Journal text as the Publications Office Cellar served it: Art. 3(1), "
        "point (34), Art. 8(5), Art. 9(1), Art. 12(2), Art. 28 and Art. 51(11) and (13) MiCAR, and the numbers "
        "and names of the fields this rule compares in Tables 2 to 4 of the Annex to Implementing Regulation (EU) "
        "2024/2984, with the description and format of the fundraising targets and subscription goals. A "
        "paragraph-level comparison of 2026-12-05 over the texts served on 2026-12-03 found that each of these "
        "MiCAR paragraphs reads the same, word for word, in the English consolidated text of 9 January 2024. The "
        "Publications Office notices served on 2026-12-03 list no amendment and no corrigendum for "
        "Implementing Regulation (EU) 2024/2984. For MiCAR they list one amending act, Regulation (EU) "
        "2023/2869, and six corrigenda; the record of 2026-10-31 (docs/research/2026-10-31-oj-verification.md) "
        "names the two that exist in English or German, R(03) (Art. 45(4), Art. 81(15), point (a), Art. 92(2) "
        "and Art. 111(1)) and the German R(04) (Art. 20(3) and the term \u201cKrypto-Dienstleistung\u201d), and "
        "neither names a provision this rule cites. The corrigenda were not reread on 2026-12-03."
    ),
    "ITS.TAG_TEXT_CONSISTENCY": (
        "Checked on 2026-12-15 against the English Official Journal text of Implementing Regulation (EU) "
        "2024/2984 (OJ L, 2024/2984, 3.12.2024) as the Publications Office served it: Art. 2(1) and (2) and "
        "recital 6. The German text was not read for this rule, and no amendment or corrigendum was searched for. "
        "The map from taxonomy elements to field numbers was read the same day from the ESMA MiCA Taxonomy 2025 "
        "files (mica_taxonomy.py names them)."
    ),
    "RTS.CLASSIFICATION_DATA": (
        "Checked against the OJ on 2026-11-04: Art. 1 to 4 and items 1 to 29 of the Annex against the English and "
        "German Official Journal text of Delegated Regulation (EU) 2025/421 (OJ L, 2025/421, 24.3.2025), and the "
        "fields that carry them against the English and German Official Journal text of Implementing Regulation (EU) "
        "2024/2984 (OJ L, 2024/2984, 3.12.2024), both as the Publications Office Cellar served them. No amendment or "
        "corrigendum was searched for."
    ),
}
TEMPLATE_ANSWERS = {
    "ITS.NOTIFICATION_DATE_FORMAT": "a date written YYYY-MM-DD",
    "ITS.PREDEFINED_TEXT": "the template's predefined wording",
    "ITS.FIELD_FORMATS": "the template's data types",
    "ITS.CODE_LISTS": "codes of the template's closed lists",
    "RTS.SUSTAINABILITY_INDICATORS": "the indicators and their formats",
    "RTS.CLASSIFICATION_DATA": "the register data and the identifier conditions",
    "ITS.CROSS_FIELD_CONSISTENCY": "coherent dates, goals, flags and Member States",
    "ITS.TAG_TEXT_CONSISTENCY": "tagged values that match the answers a reader sees",
}
_KIND_NAMES = {
    "date": "a date YYYY-MM-DD",
    "lei": "an LEI (ISO 17442, check digits checked)",
    "dti": "a DTI (ISO 24165, nine digits or consonants other than Y, not opening with 0)",
    "currency": "an ISO 4217 currency code",
    "currency_or_dti": "an ISO 4217 currency code or a DTI",
    "mic": "a MIC (ISO 10383, four capital letters or digits)",
    "duration": "a number of days of up to three digits",
    "amount": "an amount {DECIMAL-18/3} or a whole number",
    "integer": "a whole number {INTEGER-n}",
    "decimal": "a number {DECIMAL-18/3}",
    "flag": "true or false",
    "member_states": "EU Member States",
}
# The utility-token statement of field 05 of Table 2, for the examples.
UTILITY_STATEMENT_EN = (
    "The utility token referred to in this white paper may not be exchangeable against the good or service "
    "promised in this white paper, especially in the case of a failure or discontinuation of the crypto-asset "
    "project."
)
_SCHEMES = (
    "is not covered by the investor compensation schemes under Directive 97/9/EC of the European Parliament and of "
    "the Council or the deposit guarantee schemes under Directive 2014/49/EU of the European Parliament and of the "
    "Council."
)
TABLE_2_TEXTS = (
    ("01", "Date of notification", "2026-03-02"),
    ("02", "Statement in accordance with Article 6(3) of Regulation (EU) 2023/1114", f"{STATEMENT_APPROVAL} {_responsibility('offeror')}"),
    (
        "03",
        "Compliance statement in accordance with Article 6(6) of Regulation (EU) 2023/1114",
        "This crypto-asset white paper complies with Title II of Regulation (EU) 2023/1114 of the European Parliament "
        "and of the Council and, to the best of the knowledge of the management body, the information presented in "
        "the crypto-asset white paper is fair, clear and not misleading and the crypto-asset white paper makes no "
        "omission likely to affect its import.",
    ),
    (
        "04",
        "Statement in accordance with Article 6(5), points (a), (b), (c), of Regulation (EU) 2023/1114",
        "The crypto-asset referred to in this crypto-asset white paper may lose its value in part or in full, may not "
        "always be transferable and may not be liquid.",
    ),
    ("05", "Statement in accordance with Article 6(5), point (d), of Regulation (EU) 2023/1114", "false"),
    (
        "06",
        "Statement in accordance with Article 6(5), points (e) and (f), of Regulation (EU) 2023/1114",
        f"The crypto-asset referred to in this white paper {_SCHEMES}",
    ),
    ("07", "Warning in accordance with Article 6(7), second subparagraph, of Regulation (EU) 2023/1114", SUMMARY_WARNING),
)
TABLE_2_GERMAN = (
    ("01", "Datum der Mitteilung", "2026-03-02"),
    (
        "02",
        "Erklärung gemäß Artikel 6 Absatz 3 der Verordnung (EU) 2023/1114",
        "Dieses Kryptowerte-Whitepaper wurde von keiner zuständigen Behörde eines Mitgliedstaats der Europäischen "
        "Union genehmigt. Der Anbieter des Kryptowerts trägt die alleinige Verantwortung für den Inhalt dieses "
        "Kryptowerte-Whitepapers.",
    ),
    (
        "03",
        "Konformitätserklärung gemäß Artikel 6 Absatz 6 der Verordnung (EU) 2023/1114",
        "Dieses Kryptowerte-Whitepaper erfüllt Titel II der Verordnung (EU) 2023/1114 des Europäischen Parlaments und "
        "des Rates und es wird bestätigt, dass die in ihm enthaltenen Informationen nach bestem Wissen des "
        "Leitungsorgans redlich, eindeutig und nicht irreführend sind und dass das Kryptowerte-Whitepaper keine "
        "Auslassungen aufweist, die seine Aussagekraft beeinträchtigen könnten.",
    ),
    (
        "04",
        "Erklärung gemäß Artikel 6 Absatz 5 Buchstaben a, b und c der Verordnung (EU) 2023/1114",
        "Der in diesem Kryptowerte-Whitepaper genannte Kryptowert kann seinen Wert ganz oder teilweise verlieren, ist "
        "möglicherweise nicht immer übertragbar und ist möglicherweise nicht liquide.",
    ),
    ("05", "Erklärung gemäß Artikel 6 Absatz 5 Buchstabe d der Verordnung (EU) 2023/1114", "falsch"),
    (
        "06",
        "Erklärung gemäß Artikel 6 Absatz 5 Buchstaben e und f der Verordnung (EU) 2023/1114",
        "Der in diesem Whitepaper genannte Kryptowert fällt nicht unter die Systeme für die Entschädigung der Anleger "
        "gemäß der Richtlinie 97/9/EG des Europäischen Parlaments und des Rates oder die Einlagensicherungssysteme "
        "gemäß der Richtlinie 2014/49/EU des Europäischen Parlaments und des Rates.",
    ),
    (
        "07",
        "Warnhinweis gemäß Artikel 6 Absatz 7 Unterabsatz 2 der Verordnung (EU) 2023/1114",
        "Warnhinweis: Diese Zusammenfassung ist als Einführung in das Kryptowerte-Whitepaper zu lesen. Der potenzielle "
        "Inhaber sollte jede Entscheidung über den Kauf des Kryptowerts auf der Grundlage des Inhalts des gesamten "
        "Kryptowerte-Whitepapers und nicht allein auf der Grundlage der Zusammenfassung treffen. Das öffentliche "
        "Angebot dieses Kryptowerts stellt kein Angebot und keine Aufforderung zum Kauf von Finanzinstrumenten dar "
        "und ein solches Angebot oder eine solche Aufforderung kann nur mittels eines Prospekts oder anderer im "
        "geltenden nationalen Recht vorgesehener Angebotsunterlagen erfolgen. Dieses Kryptowerte-Whitepaper stellt "
        "keinen Prospekt im Sinne der Verordnung (EU) 2017/1129 des Europäischen Parlaments und des Rates und kein "
        "anderes Angebotsdokument im Sinne von Unionsrecht oder nationalem Recht dar.",
    ),
)
TABLE_2_TYPED = (
    ("A.1", "Name", "Synthetic Offeror GmbH, a fictional company"),
    ("A.5", "Registration date", "2021-04-01"),
    ("A.6", "Legal entity identifier", SYNTHETIC_LEI),
    ("E.1", "Public offering or admission to trading", "ATTR"),
    ("E.3", "Fundraising target", "5000000"),
    ("E.13", "Targeted holders", "RETL"),
    ("F.4", "Type of crypto-asset white paper", "OTHR"),
    ("F.18", "Home Member State", "DE"),
)
INDICATORS = (
    ("S.1", "Name", "Synthetic Offeror GmbH, a fictional company"),
    ("S.2", "Relevant legal entity identifier", SYNTHETIC_LEI),
    ("S.3", "Name of the crypto-asset", "Synthetic token"),
    ("S.4", "Consensus Mechanism", "Proof of stake, see field H.4."),
    ("S.5", "Incentive Mechanisms and Applicable Fees", "Staking rewards, see field H.5."),
    ("S.6", "Beginning of the period to which the disclosed information relates", "2025-01-01"),
    ("S.7", "End of the period to which the disclosed information relates", "2025-12-31"),
    ("S.8", "Energy consumption", "1234.5 kWh"),
    ("S.9", "Energy consumption sources and methodologies", "A synthetic estimate from the number of validator nodes."),
)


def _replaced(rows: tuple[tuple[str, str, str], ...], number: str, answer: str) -> tuple[tuple[str, str, str], ...]:
    found = any(n == number for n, _, _ in rows)
    replaced = tuple((n, label, answer if n == number else text) for n, label, text in rows)
    return replaced if found else (*rows, (number, "", answer))


def _numbered_example(
    title: str, expected: str, regime: WhitepaperType, fields: tuple[tuple[str, str, str], ...], note: str, **metadata: object
) -> Example:
    draft = {"title": "Synthetic rule example", "type": regime.value, **metadata, "sections": {}}
    return Example(title, expected, draft, note, fields)


def _not_run_example(rule: Rule, regime: WhitepaperType) -> Example:
    """A field-level rule on a draft without field numbers: no finding (owner decision of 2026-11-10)."""
    return Example(
        "Draft without field numbers",
        NOT_RUN,
        _draft(rule, regime, "Synthetic section text of a draft without field numbers."),
        "A JSON, DOCX, Markdown or heading-based XHTML draft has no field numbers, and a PDF that prints them has no "
        "table cells that keep one answer apart from the next, so this check does not run on any of them. "
        "The report has no finding for it, neither open nor passed, and one note names how many field-level checks "
        "did not run.",
    )


# The fields of the tag examples by regime: the date of notification, the first party's name, a flag of
# Part A and a second name; and for Table 2 the fundraising target, a number.
_TAG_FIELDS = {
    WhitepaperType.OTHER: ("01", "A.1", "A.15", "D.1"),
    WhitepaperType.ART: ("I.01", "A.1", "A.13", "B.1"),
    WhitepaperType.EMT: ("I.01", "A.1", "A.17", "B.1"),
}


def _tag_concept(regime: WhitepaperType, number: str) -> str:
    """The first element of the regime's table, by name, that the taxonomy maps to the field."""
    return min(concept for concept in TABLE_CONCEPTS[regime] if CONCEPT_FIELDS[concept] == number)


def _tag_text_examples(regime: WhitepaperType, no_fields: Example) -> list[Example]:
    """ITS.TAG_TEXT_CONSISTENCY: a numbered-field draft with the facts its loader would read."""
    date, name, flag, second = _TAG_FIELDS[regime]
    names = FIELD_NAMES[regime]
    party = "Meadow Labs GmbH, a fictional company"
    token = "Meadow Ledger, a fictional crypto-asset"
    fields = (
        (date, names[date], "2026-03-02"),
        (name, names[name], party),
        (flag, names[flag], "false"),
        (second, names[second], token),
    )

    def fact(number: str, kind: str, value: str, shown: str = "", **extra: object) -> tag_text.TaggedFact:
        return tag_text.TaggedFact(_tag_concept(regime, number), number, kind, value, shown, not shown, **extra)

    agreeing = (
        fact(date, tag_text.DATE, "2026-03-02", "2026-03-02"),
        fact(name, tag_text.TEXT, party, party),
        fact(flag, tag_text.BOOLEAN, "false"),
        fact(second, tag_text.TEXT, token, token),
    )
    target = (("E.3", names["E.3"], "EUR 5 million"),) if regime is WhitepaperType.OTHER else ()
    target_fact = (
        (tag_text.TaggedFact("FundraisingTargetExpressedInCurrency", "E.3", tag_text.NUMBER, "5000000", "5", False, scale=6),)
        if target
        else ()
    )
    found = [
        no_fields,
        Example(
            "No fact of the table tagged",
            "missing",
            {"title": "Synthetic rule example", "type": regime.value, "sections": {}},
            "The file holds the answers but no fact tagged with an element of the regime's table, so nothing can "
            "be compared. A file that is no well-formed XML, whose tags cannot be read, and a saved iXBRL viewer "
            "page are missing too.",
            fields,
            facts=(),
        ),
        Example(
            "Hidden flag that the answer contradicts",
            "review",
            {"title": "Synthetic rule example", "type": regime.value, "sections": {}},
            f"A reader sees false in {flag}; the hidden fact reports true, so the machine-readable data say the "
            "opposite.",
            fields,
            facts=tuple(fact(flag, tag_text.BOOLEAN, "true") if f.field == flag else f for f in agreeing),
        ),
        Example(
            "Name tagged on the answer to another field",
            "review",
            {"title": "Synthetic rule example", "type": regime.value, "sections": {}},
            f"The fact of {name} tags the text of {second}'s answer, which is not in {name}'s answer.",
            fields,
            facts=tuple(fact(name, tag_text.TEXT, token, token) if f.field == name else f for f in agreeing),
        ),
    ]
    untagged = _tag_concept(regime, name)
    found.append(
        Example(
            "Answered field without a tag",
            "review",
            {"title": "Synthetic rule example", "type": regime.value, "sections": {}},
            f"A reader sees the answer to {name}, but no fact tags it. The finding names the element the regime's "
            f"table has for the field, {untagged}.",
            fields,
            facts=tuple(f for f in agreeing if f.field != name),
        )
    )
    if target:
        found.append(
            Example(
                "Number scaled by a million without the word",
                "review",
                {"title": "Synthetic rule example", "type": regime.value, "sections": {}},
                "The fact multiplies the 5 a reader sees by a million (@scale 6); the answer gives no word for that "
                "magnitude, so a reader sees EUR 5 where the data report EUR 5 000 000.",
                (*fields, ("E.3", names["E.3"], "EUR 5")),
                facts=(*agreeing, *target_fact),
            )
        )
    found.append(
        Example(
            "Tags that agree with the answers",
            "pass",
            {"title": "Synthetic rule example", "type": regime.value, "sections": {}},
            "Each fact shows its own field's text or holds the value its answer shows, every answered field has "
            "a fact, and a scaled number has its magnitude word.",
            (*fields, *target),
            facts=(*agreeing, *target_fact),
        )
    )
    return found


def _template_examples(rule: Rule, regime: WhitepaperType) -> list[Example]:
    """Examples of the template rules: numbered-field drafts, and a draft without field numbers, on which every
    template rule but ITS.NOTIFICATION_DATE_FORMAT does not run."""
    base = {"title": "Synthetic rule example", "type": regime.value}
    no_fields = _not_run_example(rule, regime)
    if rule.rule_id == "ITS.NOTIFICATION_DATE_FORMAT":
        return [
            Example(
                "Draft without field numbers, section absent",
                "missing",
                {**base, "sections": {}},
                f"A JSON, PDF, DOCX, Markdown or heading-based XHTML draft without section {rule.section} is "
                "missing, as on the other rules.",
            ),
            Example(
                "Date in another form",
                "review",
                _draft(rule, regime, "Date of notification: 2 March 2026"),
                "COMMON.NOTIFICATION_DATE passes this date; the template asks for YYYY-MM-DD.",
            ),
            Example(
                "Date in the template's form",
                "pass",
                _draft(rule, regime, "Date of notification: 2026-03-02"),
                "A draft without field numbers passes once its section holds a valid date written YYYY-MM-DD.",
            ),
            _numbered_example(
                "Field 01 in another form",
                "review",
                regime,
                (("01", "Date of notification", "02.03.2026"),),
                "In a numbered-field draft the field must hold the date and nothing else.",
            ),
            _numbered_example(
                "Field 01 empty",
                "missing",
                regime,
                (("01", "Date of notification", "TBD"),),
                "A placeholder is no answer.",
            ),
            _numbered_example(
                "Field 01 as YYYY-MM-DD",
                "pass",
                regime,
                (("01", "Date of notification", "2026-03-02"),),
                "The field holds one valid date in the template's form. The check does not confirm that it is the "
                "date of notification.",
            ),
        ]
    if rule.rule_id == "ITS.PREDEFINED_TEXT":
        drafted = (
            "This crypto-asset white paper complies with Title III of Regulation (EU) 2023/1114 and, to the best of "
            "the knowledge of the management body, the information presented in the crypto-asset white paper is "
            "fair, clear and not misleading and the crypto-asset white paper makes no omission likely to affect its "
            "import."
        )
        return [
            no_fields,
            _numbered_example(
                "No predefined field answered",
                "missing",
                regime,
                (("02", TABLE_2_TEXTS[1][1], "TBD"), ("A.1", "Name", "Synthetic Offeror GmbH, a fictional company")),
                "Fields 02 to 07 are empty, absent or hold only a placeholder.",
            ),
            _numbered_example(
                "Compliance statement of another Title",
                "review",
                regime,
                _replaced(TABLE_2_TEXTS, "03", drafted),
                "Field 03 names Title III, which governs asset-referenced tokens; the template's text names Title II. "
                "Leaving out the act's full title (“of the European Parliament and of the Council”) alone would pass.",
            ),
            _numbered_example(
                "Utility token without its statement",
                "review",
                regime,
                (*TABLE_2_TEXTS, ("D.6", "Utility Token Classification", "true")),
                "Field D.6 classifies the token as a utility token, so field 05 must be true with the statement of "
                "Art. 6(5), point (d), MiCAR.",
            ),
            _numbered_example(
                "Template wording in English",
                "pass",
                regime,
                _replaced(TABLE_2_TEXTS, "05", f"true {UTILITY_STATEMENT_EN}"),
                "Every field holds its predefined text; field 05 is true and holds the utility-token statement.",
            ),
            _numbered_example(
                "Template wording in German",
                "pass",
                regime,
                TABLE_2_GERMAN,
                "The German wording of the Official Journal counts as well; field 05 is false (falsch).",
                language="de",
            ),
        ]
    if rule.rule_id == "ITS.FIELD_FORMATS":
        return [
            no_fields,
            _numbered_example(
                "No typed field",
                "missing",
                regime,
                (("A.1", "Name", "Synthetic Offeror GmbH, a fictional company"),),
                "The draft carries none of the fields the template types under its number.",
            ),
            _numbered_example(
                "German number and a written-out date",
                "review",
                regime,
                _replaced(_replaced(TABLE_2_TYPED, "E.3", "5.000.000,00"), "A.5", "1 April 2021"),
                "Field E.3 uses a comma as decimal separator; the template's decimal has a full stop. Field A.5 is "
                "not written YYYY-MM-DD.",
            ),
            _numbered_example(
                "Typed fields in the template's formats",
                "pass",
                regime,
                TABLE_2_TYPED,
                "Each typed field holds its type. The LEI's check digits are checked offline; nothing is looked up "
                "in a registry.",
            ),
        ]
    if rule.rule_id == "ITS.CODE_LISTS":
        return [
            no_fields,
            _numbered_example(
                "No field with a closed list",
                "missing",
                regime,
                (("A.1", "Name", "Synthetic Offeror GmbH, a fictional company"),),
                "The draft carries none of the fields with a closed list under its number.",
            ),
            _numbered_example(
                "Words instead of codes",
                "review",
                regime,
                _replaced(_replaced(TABLE_2_TYPED, "E.1", "Admission to trading"), "F.4", "ARTW"),
                "Field E.1 describes the code instead of giving it, and ARTW is the code of an ART white paper, not "
                "the OTHR of Table 2.",
            ),
            _numbered_example(
                "Codes of the lists",
                "pass",
                regime,
                _replaced(TABLE_2_TYPED, "E.1", "ATTR - admission to trading"),
                "A code may be followed by its description. A Member State counts by name or two-letter code.",
            ),
        ]
    if rule.rule_id == "RTS.CLASSIFICATION_DATA":
        return _classification_examples(regime, no_fields)
    if rule.rule_id == "ITS.TAG_TEXT_CONSISTENCY":
        return _tag_text_examples(regime, no_fields)
    if rule.rule_id == "ITS.CROSS_FIELD_CONSISTENCY":
        return [
            no_fields,
            _numbered_example(
                "No comparable field pair",
                "missing",
                regime,
                (("A.1", "Name", "Synthetic Offeror GmbH, a fictional company"),),
                "The draft holds none of the date, goal, flag or Member State groups checked together.",
            ),
            _numbered_example(
                "Publication lead time below 20 working days and overlapping host state",
                "review",
                regime,
                (
                    ("01", "Date of notification", "2026-03-02"),
                    ("F.5", "The type of submission", "NEWT"),
                    ("F.10", "Publication date", "2026-03-16"),
                    ("F.9", "Starting date of offer to the public or admission to trading", "2026-03-20"),
                    ("F.18", "Home Member State", "DE"),
                    ("F.19", "Host Member States", "DE, FR"),
                ),
                "Only 10 weekdays lie between 2026-03-02 and 2026-03-16 (Art. 8(5) MiCAR asks for at least 20 "
                "working days), and Host Member States repeat Home Member State DE.",
            ),
            _numbered_example(
                "Lead time within the review margin",
                "pass",
                regime,
                (
                    ("01", "Date of notification", "2026-03-02"),
                    ("F.5", "The type of submission", "NEWT"),
                    ("F.10", "Publication date", "2026-03-30"),
                    ("F.9", "Starting date of offer to the public or admission to trading", "2026-04-01"),
                ),
                "The lead time of 20 weekdays is reported by COMMON.NOTIFICATION_LEAD_TIME, not here. Publication "
                "precedes the starting date, so this rule passes.",
            ),
            _numbered_example(
                "Goals in a crypto-asset and in euro",
                "missing",
                regime,
                (
                    ("E.4", "Minimum subscription goals", "1000 ETH"),
                    ("E.3", "Fundraising target", "500000 EUR"),
                ),
                "The template takes goals in an official currency or in another crypto-asset. Goals in different "
                "units are not compared, and the draft holds no other group to compare.",
            ),
            _numbered_example(
                "Qualified goals out of order",
                "review",
                regime,
                (
                    ("E.4", "Minimum subscription goals", "at least 1000000 EUR"),
                    ("E.5", "Maximum subscription goals", "up to 500000 EUR"),
                ),
                "The unit is read next to the number, so \u201cat least\u201d and \u201cup to\u201d leave both "
                "goals in EUR, and the minimum exceeds the maximum.",
            ),
            _numbered_example(
                "Consistent timelines and cross-field values",
                "pass",
                regime,
                (
                    ("01", "Date of notification", "2026-03-02"),
                    ("F.5", "The type of submission", "NEWT"),
                    ("F.10", "Publication date", "2026-04-15"),
                    ("F.9", "Starting date of offer to the public or admission to trading", "2026-04-20"),
                    ("F.18", "Home Member State", "DE"),
                    ("F.19", "Host Member States", "FR, AT"),
                    ("B.1", "Issuer different from offeror or person seeking admission to trading", "false"),
                    ("E.4", "Minimum subscription goals", "1000000 EUR"),
                    ("E.3", "Fundraising target", "2500000 EUR"),
                    ("E.5", "Maximum subscription goals", "5000000 EUR"),
                ),
                "32 weekdays lie between notification and publication, above the review margin, and publication "
                "precedes the starting date. The goals are in order, Part B is empty while B.1 is false, and Host "
                "Member States exclude DE. The finding names the five compared field groups.",
            ),
        ]
    return [
        no_fields,
        _numbered_example(
            "Indicators not answered",
            "missing",
            regime,
            tuple((number, label, "TBD") for number, label, _ in INDICATORS),
            "Fields S.1 to S.9 hold only placeholders.",
        ),
        _numbered_example(
            "Above 500 000 kWh without Table 3",
            "review",
            regime,
            _replaced(INDICATORS, "S.8", "750000 kWh"),
            "S.8 exceeds 500 000 kWh, so Art. 4(2) of Delegated Regulation (EU) 2025/422 asks for S.10 to S.16, "
            "which the draft does not give.",
        ),
        _numbered_example(
            "Energy in MWh",
            "review",
            regime,
            _replaced(INDICATORS, "S.8", "1.2 MWh"),
            "The template reports the energy consumption in kWh.",
        ),
        _numbered_example(
            "Optional Table 4 indicator without S.33",
            "review",
            regime,
            (*INDICATORS, ("S.17", "Energy mix", "45.5%")),
            "S.17 is optional (Art. 4(3)), so disclosing it requires source and methodology field S.33.",
        ),
        _numbered_example(
            "Mandatory indicators in the template's formats",
            "pass",
            regime,
            INDICATORS,
            "S.1 to S.9 are answered, the period is given as two dates YYYY-MM-DD and the energy consumption is a "
            "number in kWh below 500 000. The check does not test how the figure was calculated.",
        ),
    ]


SYNTHETIC_FFG = "S9NTH0FG2"
SYNTHETIC_WEBSITE = "https://synthetic-issuer.example"


def _classification_rows(regime: WhitepaperType) -> tuple[tuple[str, str, str], ...]:
    """A complete register block of the regime's table, with the issuer's LEI, for the examples."""
    layout = LAYOUTS[regime]
    names = FIELD_NAMES[regime]
    values = {
        1: {WhitepaperType.OTHER: "OTHR", WhitepaperType.ART: "ARTW", WhitepaperType.EMT: "EMTW"}[regime],
        25: "NEWT",
        13: SYNTHETIC_WEBSITE,
        16: "2026-04-01",
        20: "2026-03-20",
        22: "English",
        29: "false",
        14: "DE",
        15: "AT",
    }
    rows = [
        (layout.issuer.name, names[layout.issuer.name], "Synthetic Issuer GmbH, a fictional company"),
        (layout.issuer.lei, names[layout.issuer.lei], SYNTHETIC_LEI),
        (layout.offer_field, names[layout.offer_field], "OTPC"),
    ]
    if layout.other_issuer is not None:
        rows.append(("B.1", names["B.1"], "false"))
    rows += [(field, names[field], values[item]) for item, field in layout.fields]
    rows += [
        (layout.dti_field, names[layout.dti_field], SYNTHETIC_DTI),
        (layout.ffg_field, names[layout.ffg_field], SYNTHETIC_FFG),
    ]
    return tuple(rows)


def _classification_examples(regime: WhitepaperType, no_fields: Example) -> list[Example]:
    layout = LAYOUTS[regime]
    rows = _classification_rows(regime)
    first = layout.fields[0][1]
    return [
        no_fields,
        _numbered_example(
            "Register block not answered",
            "missing",
            regime,
            tuple((number, label, "TBD") for number, label, _ in rows),
            "Every field that carries an item of the Annex without “where available” holds only a placeholder.",
        ),
        _numbered_example(
            "DTI without the group identifier",
            "review",
            regime,
            _replaced(rows, layout.ffg_field, "N/A"),
            f"Field {layout.dti_field} gives a DTI, so Art. 3(1) asks for the identifier of type 3 of the group in "
            f"field {layout.ffg_field} as well.",
        ),
        _numbered_example(
            "Answer that is no DTI",
            "review",
            regime,
            _replaced(rows, layout.dti_field, "requested"),
            f"Field {layout.dti_field} is answered, but holds no code in the form of a DTI, so Art. 3(2) still asks "
            "for the identifier of the crypto-asset. ITS.FIELD_FORMATS reports the form of the answer.",
        ),
        _numbered_example(
            "No DTI at all",
            "review",
            regime,
            _replaced(_replaced(rows, layout.dti_field, "N/A"), layout.ffg_field, "N/A"),
            "Without an ISO 24165 DTI, Art. 3(3) asks for an identifier approved by ESMA at Union level; the template "
            "has no field for it, so a reviewer confirms how the white paper identifies the crypto-assets.",
        ),
        _numbered_example(
            "Admission to trading without a MIC",
            "review",
            regime,
            _replaced(rows, layout.offer_field, "ATTR"),
            f"Field {layout.offer_field} seeks admission to trading, so item 8 asks for the market identifier code "
            f"of the trading platform in field {layout.mic_field}.",
        ),
        _numbered_example(
            "Admission to trading in a sentence, without a MIC",
            "review",
            regime,
            _replaced(rows, layout.offer_field, "The issuer is seeking admission to trading."),
            f"Field {layout.offer_field} gives neither code of its closed list, so the check cannot tell whether "
            f"admission is sought. As field {layout.mic_field} gives no market identifier code either, a reviewer "
            "confirms it.",
        ),
        _numbered_example(
            "Mandatory field marked not applicable",
            "review",
            regime,
            _replaced(rows, first, "N/A"),
            f"Field {first} carries an item that the Annex lists without “where available”.",
        ),
        _numbered_example(
            "Register block answered",
            "pass",
            regime,
            rows,
            "Every item the Annex lists without “where available” is answered; the LEI carries the legal form and "
            "the address, and both identifiers are given. The finding notes that the LEI's inclusion in the GLEIF "
            "database (Art. 2(b)) is not checked.",
        ),
    ]


def _classification_table() -> str:
    """The items of the Annex to Delegated Regulation (EU) 2025/421 and the fields that carry them."""
    head = "".join(f"<th>Table {TABLE_NUMBERS[regime]}</th>" for regime in TABLE_NUMBERS)
    rows = []
    for item in ITEMS:
        if item.number in AUTHORITY_ITEMS:
            cells = '<td colspan="3">not carried: the sending competent authority assigns it</td>'
        else:
            cells = "".join(f"<td>{_e(item.carried[regime]) or 'no field'}</td>" for regime in TABLE_NUMBERS)
        rows.append(f"<tr><td>{item.number}</td><td>{_e(item.name)}</td>{cells}</tr>")
    unmapped = "; ".join(
        f"Table {TABLE_NUMBERS[regime]}: {', '.join(fields)}" for regime, fields in UNMAPPED_FIELDS.items()
    )
    return (
        f'<table><thead><tr><th>Item</th><th>Data of the Annex</th>{head}</tr></thead><tbody>{"".join(rows)}'
        f"</tbody></table><p>Fields of the register block without an item of the Annex: {_e(unmapped)} (the "
        "characteristics, the voluntary data flag of Table 2 and the LEI eligibility). Items given “where "
        "available” or “where applicable” (4 to 7, 9, 11, 12, 17 to 19, 27 and 28) are not required; item 15 and "
        "item 8 are.</p>"
    )


def _typed_fields_html(code_lists: bool) -> str:
    items = []
    for regime, table in TABLE_NUMBERS.items():
        by_kind: dict[str, list[str]] = {}
        for number, field in FIELD_TYPES[regime].items():
            if (field.kind in CODE_LIST_KINDS) is not code_lists:
                continue
            kind = (
                f"a code of {', '.join(code for code in field.codes if code != 'ERROR')}"
                if field.kind == "codes"
                else _KIND_NAMES[field.kind]
            )
            by_kind.setdefault(kind, []).append(number)
        listed = "; ".join(f"{_e(kind)}: {', '.join(numbers)}" for kind, numbers in by_kind.items())
        items.append(f"<li>Table {table} ({_e(REGIME_NAMES[regime].split(' · ')[1])}): {listed}.</li>")
    return '<ul class="plain">' + "".join(items) + "</ul>"


_NOT_RUN_ITEM = (
    "<li><strong>Not run</strong>: in any draft but numbered-field XHTML (JSON, PDF, DOCX, Markdown, heading-based "
    "XHTML; also a PDF that prints field numbers) the check does not run. The report has no finding for this rule, neither open nor passed; one note names how "
    "many field-level checks did not run.</li>"
)


def _template_status_logic(rule: Rule) -> str:
    section = f"<code>{_e(rule.section)}</code>"
    no_fields = _NOT_RUN_ITEM
    if rule.rule_id == "ITS.NOTIFICATION_DATE_FORMAT":
        return (
            '<ul class="plain"><li><strong>Missing</strong>: in a numbered-field XHTML draft, field 01 of Table 2 (I.01 '
            "of Tables 3 and 4) is empty, absent or holds only a placeholder; in any other draft, section "
            f"{section} is absent or empty or holds only a placeholder.</li>"
            "<li><strong>Review</strong>: the field holds anything but one valid calendar date written YYYY-MM-DD, "
            "such as <code>02.03.2026</code>, <code>2 March 2026</code>, <code>2026-02-30</code>, N/A or a date with "
            "words around it, unless its Inline XBRL fact reports a valid date, which is then read in place of the "
            "answer; in any other draft, the section holds no valid date written YYYY-MM-DD.</li>"
            "<li><strong>Pass</strong>: the field holds exactly such a date (quotation marks and a final full stop "
            "aside, and the template's field name where it runs into the answer), or the section of a draft without "
            "field numbers holds one anywhere. <code>COMMON.NOTIFICATION_DATE</code> checks that a date is given at "
            "all; this rule checks its form.</li></ul>"
        )
    if rule.rule_id == "ITS.PREDEFINED_TEXT":
        return (
            f'<ul class="plain"><li><strong>Missing</strong>: in a numbered-field XHTML draft, none of {TABLE_FIELDS} '
            "(and field 05 of Table 2) holds an answer other than a placeholder.</li>"
            "<li><strong>Review</strong>: in a numbered-field draft, one of those fields is empty, absent, holds only a "
            "placeholder or is marked not applicable; a sentence of its predefined text is found neither in the "
            "template's English nor in its German wording; or a field whose form column has no free text holds more "
            "than 20 letters and digits besides the text and a heading such as “Warning” or “Regarding offerors”. "
            "Field 05 of Table 2 must be <code>false</code> (<code>falsch</code>) or hold the utility-token "
            "statement of Art. 6(5), point (d), MiCAR, with or without <code>true</code>; true alone, N/A or other "
            "text goes to review, and so does false where field D.6 or G.6 is true (utility token classification). "
            "The finding names each field and quotes the start of the template sentence it misses, never the "
            "draft.</li>"
            f"{no_fields}<li><strong>Pass</strong>: every field holds its text. Words are compared without case, punctuation, "
            "quotation marks, hyphens and spacing, with ä, ö, ü and ß read as ae, oe, ue and ss. A draft may leave out "
            "the full title of a cited act (“of the European Parliament and of the Council”), write “this” or "
            "“the” before “crypto-asset white paper”, add or leave out “that” before “any such offer”, name the "
            "token as crypto-asset, asset-referenced token or e-money token in the summary warning, and use either "
            "German wording of the summary warning. Field 02 of Table 2 counts in each of its three wordings (offeror, "
            "person seeking admission to trading, operator of the trading platform). Fields I.06 of Table 3 and I.07 "
            "of Table 4 may go on in free text after the predefined sentence.</li></ul>"
        )
    if rule.rule_id in ("ITS.FIELD_FORMATS", "ITS.CODE_LISTS"):
        code_lists = rule.rule_id == "ITS.CODE_LISTS"
        what = "with a closed list" if code_lists else "with a data type"
        return (
            f'<ul class="plain"><li><strong>Missing</strong>: in a numbered-field XHTML draft, no field {what} is '
            "present under its number with the template's English or German name as its label, or with no label.</li>"
            "<li><strong>Review</strong>: such a field holds an answer that is not of its type (below), read from "
            "the value its Inline XBRL facts report where they report one of a date, flag, code or number. An "
            "empty field, "
            "a placeholder and an answer marked not applicable, also with a reason after the mark (\u201cN/A \u2013 "
            "no cap\u201d, \u201cThis field does not apply.\u201d, \u201cNot available.\u201d), are not checked here; "
            "the other rules report missing answers. \u201cUnknown\u201d is checked, and no field takes it as a value. The finding names the field and the expected type, never the "
            "answer; where one row of the field says \u201cUnknown\u201d beside a row that holds the type, or a code "
            "follows such words (\u201cUnknown; the parent\u2019s LEI is \u2026\u201d), it names the field only.</li>"
            f"{no_fields}<li><strong>Pass</strong>: every such field the draft carries holds its type.</li></ul>"
            f"<p>The fields {what}, from the form column of each table:</p>{_typed_fields_html(code_lists)}"
        )
    if rule.rule_id == "RTS.CLASSIFICATION_DATA":
        return (
            '<ul class="plain"><li><strong>Missing</strong>: in a numbered-field XHTML draft, every field that carries '
            "an item the Annex lists without “where available” is empty, absent or holds only a placeholder.</li>"
            "<li><strong>Review</strong>: one of those fields is empty, absent, holds only a placeholder, is marked "
            "not applicable or says that the information is not known (“Unknown”; in a field with a data type or "
            "closed list that bears the template's name or no label, the rules named below report that): the type of white paper, the type of submission, the website, the starting date, the "
            "publication date, the languages, the personal data flag and the home and host Member States, the "
            "issuer's name, and its legal form and registered address unless its LEI field gives an LEI with valid "
            "check digits. In Table 2 the issuer is read from Part B where field B.1 is true (or, where B.1 says "
            "neither, where B.2 names one), otherwise from Part A. Also: the market identifier code field is not "
            "answered (item 8) and the offer field gives ATTR, in its answer or in its Inline XBRL fact, or leaves "
            "open whether admission to trading is sought: neither its answer, such as a sentence, nor a fact gives "
            "OTPC or ATTR in a form the check reads, or the field gives OTPC and its answer also holds ATTR or a "
            "listed word for admission, trading or a listing; the DTI field holds a code in the form of a DTI and the "
            "group DTI field does not (Art. 3(1)), or the other way round (Art. 3(2)); both hold the same code; or "
            "neither holds one, where Art. 3(3) asks for an identifier approved by ESMA, which the template has no "
            "field for. A DTI counts wherever it stands in the answer; a note such as “requested” or a ticker "
            "is none. Where a DTI field bears the template's name of another field and the two DTIs are not "
            "found, the finding says that the draft may number its fields otherwise. The finding names the field and the item, never the answer.</li>"
            f"{no_fields}"
            "<li><strong>Pass</strong>: none of the above. Where a field gives an LEI, the finding "
            "notes that Art. 2 also asks for its inclusion in the GLEIF database, which the linter does not check.</li>"
            "</ul><p>The forms of these fields (dates, LEI, DTI, MIC, true or false) are checked by "
            '<a href="ITS.FIELD_FORMATS.html">ITS.FIELD_FORMATS</a> and their codes (white paper type, submission '
            'type, Member States) by <a href="ITS.CODE_LISTS.html">ITS.CODE_LISTS</a>; '
            '<a href="COMMON.LANGUAGE.html">COMMON.LANGUAGE</a> looks for an official EU language. This rule does not '
            "report those defects again, except that an answer without a code in the form of a DTI leaves an "
            "identifier of Art. 3 missing. The items of the Annex and the fields that carry them:</p>"
            f"{_classification_table()}"
        )
    if rule.rule_id in FUTURE_VALUE_RULE_IDS:
        return (
            f'<a href="{REPO}/blob/main/src/micar_linter/rules/future_value.py">rules/future_value.py</a> and '
            f'<a href="{REPO}/blob/main/src/micar_linter/value_assertions.py">value_assertions.py</a>'
        )
    if rule.rule_id == "ITS.CROSS_FIELD_CONSISTENCY":
        return (
            '<ul class="plain"><li><strong>Missing</strong>: in a numbered-field XHTML draft, none of the field '
            "groups below can be compared: a date group needs both dates written YYYY-MM-DD, the goals need two "
            "goals in the same unit, the time-limited offer flag needs a subscription date that holds a date or "
            "is written as not applicable, and the other flag groups need the flags and the fields named.</li>"
            "<li><strong>Review</strong>: the finding names each check that fails. (1) The notification lead "
            "time of Art. 8(5), Art. 12(2) and Art. 51(11) is reported by "
            "<code>COMMON.NOTIFICATION_LEAD_TIME</code>, not here. A publication date "
            "earlier than the date of notification goes to review in every regime, found by comparing the two "
            "dates, and no weekdays are counted for it. This order check is skipped only where "
            "the submission type gives <code>CORR</code>, <code>EROR</code> or both and no other code; they run "
            "where the draft gives no submission type, where the linter cannot read it (two codes without a "
            "comma, for example) and where <code>CORR</code> or <code>EROR</code> comes with <code>NEWT</code> or "
            "<code>MODI</code>. (2) Publication on or after the starting date of the "
            "offer to the public or admission to trading for Title II (Art. 9(1)), or after it for ARTs (Art. 28) "
            "and e-money tokens (Art. 51(13)), skipped for <code>MODI</code>, <code>CORR</code> and "
            "<code>EROR</code>, also where the draft writes the template's name of the code (\u201cModify\u201d). "
            "(3) A registration date after the date of notification. (4) A subscription period "
            "that starts after it ends, or a time-limited offer flag that is false while a subscription date is "
            "given. (5) Subscription goals out of order (minimum &lt;= target &lt;= maximum), compared only in "
            "the same unit. (6) Utility-token flags <code>D.6</code> and <code>G.6</code> that disagree, or field "
            "<code>05</code> true while <code>D.6</code> or <code>G.6</code> is false; <code>05</code> false with "
            "a true flag stays in <code>ITS.PREDEFINED_TEXT</code>. (7) <code>B.1</code> false while Part B holds "
            "entries in <code>B.2</code> or <code>B.7</code>, which the finding names as an incoherence for the "
            "reviewer to judge. (8) Host Member States that repeat the home Member State: Art. 3(1), point (34), "
            "MiCAR defines the host Member State as one \u201cwhere different from the home Member State\u201d; "
            "wording for all EU or EEA Member States is skipped.</li>"
            f"{no_fields}<li><strong>Pass</strong>: at least one group was compared and every check holds.</li>"
            "</ul><p>Every finding that compared a group ends with a note naming the compared field groups and "
            "their fields, so a pass shows what it rests on. The group of the issuer flag and Part B always "
            "names <code>B.1</code>, <code>B.2</code> and <code>B.7</code>, the fields it reads, also where "
            "<code>B.2</code> or <code>B.7</code> is empty, because with <code>B.1</code> false the check looks "
            "for an empty Part B. For Art. 9(1) the English text asks for publication "
            "\u201cin any event before the starting date of, the offer to the public of those crypto-assets or the "
            "admission to trading of those crypto-assets\u201d. The German text reads "
            '<span lang="de">\u201ein jedem Fall vor dem Startdatum des öffentlichen Angebots dieser Kryptowerte '
            "bzw. zum Startdatum der Zulassung\u201c</span>, with a different wording for admission to trading. "
            "The check follows the English text in both languages, so a publication on the starting date of "
            "admission to trading goes to review; the German message quotes the German wording, and the English "
            "message says that the German text reads differently. Following the English text where the two "
            "language versions diverge is the linter's own reading, made without reading any interpretive "
            "source. The German quote is the Official Journal text "
            "of 9 June 2023. The German corrigendum R(04) of 30 October 2024, which the record of 2026-10-31 lists "
            'for Art. 20(3) and the term <span lang="de">\u201eKrypto-Dienstleistung\u201c</span>, was not reread '
            "on 2026-12-03; the "
            "quoted German wording holds no form of that term.</p>"
        )
    if rule.rule_id == "ITS.TAG_TEXT_CONSISTENCY":
        return (
            '<ul class="plain"><li><strong>Missing</strong>: in a numbered-field XHTML draft, no fact in the file is '
            "tagged with an element of the regime's table (Table 2, 3 or 4) of the ESMA MiCA Taxonomy 2025; the "
            "file is no well-formed XML, so its tags cannot be read; or the draft is a saved iXBRL viewer page, "
            "whose tags are not read.</li>"
            "<li><strong>Review</strong>: the finding names the fields of each case. (1) A fact a reader sees "
            "shows text whose start (its first 60 letters and digits) is missing from the answer to its own field "
            "and appears in the answer to another field. (2) A hidden fact (inside <code>ix:hidden</code> or an "
            "element styled <code>display:none</code>) holds a text or LEI that neither its field nor the visible "
            "text of the file shows; an ISO 3166-2 subdivision code is exempt, as the answer can name the region. "
            "(3) The tagged value differs from the value the answer shows: true or false in a field of the template "
            "that takes a flag, a date that is not among the dates written YYYY-MM-DD in the answer, the codes of a "
            "closed list or of the Member States (for a currency field, a code the answer does not give), the "
            "significant digits of a hidden number, or the value of a number a reader sees, its text read as the "
            "draft writes it and multiplied by ten to its <code>@scale</code> (a transformation format that takes "
            "the full stop of <code>0.05</code> for a thousands separator reports another value). A hidden true or "
            "false value, date or code also differs where the answer shows none in a form the linter reads (a "
            "hidden date counts as shown in any written form, such as <code>02.03.2026</code> or "
            "<code>2 March 2026</code>), since the format checks read its value; a hidden value for a field the "
            "draft does not show counts too. (4) A number multiplied by <code>@scale</code> 3, 6, 9 or 12 whose answer has no word for that "
            "magnitude (thousand, million, billion, trillion in English or German, or a unit prefix such as MWh). "
            "(5) A number with <code>@sign=\"-\"</code> whose text has no minus sign or opening bracket right "
            "before it. (6) A nil fact on a field whose answer gives a value of the field's data type, closed list "
            "or indicator type. (7) An answered field of the table without a fact; the finding names the elements "
            "that the regime's table of the ESMA MiCA Taxonomy 2025 has for the field. (8) A field tagged with text "
            "facts alone whose answer holds at least 80 letters and digits, of which the facts a reader sees "
            "cover less than half.</li>"
            f"{no_fields}<li><strong>Pass</strong>: at least one fact of the table was read and none of the above "
            "holds.</li></ul><p>An answer counts as given unless it is empty, a placeholder, marked not applicable "
            "or opens by declining the field (\u201cNot applicable, as \u2026\u201d, "
            '<span lang="de">\u201eEntf\u00e4llt, da \u2026\u201c</span>). Each fact belongs to the field that '
            "the taxonomy gives its element: the English terse label of an element of the ESMA MiCA Taxonomy 2025 "
            "starts with the field number, and an element without one takes the field of the nearest element "
            "above it in the table's presentation. The finding names field numbers, the kind of value and, for a "
            "field without a fact, taxonomy elements, never the draft's text.</p>"
        )
    return (
        '<ul class="plain"><li><strong>Missing</strong>: in a numbered-field XHTML draft, none of fields S.1 to S.9 '
        "holds an answer other than a placeholder.</li>"
        "<li><strong>Review</strong>: one of S.1 to S.9 is empty, absent, holds only a placeholder or is marked not "
        "applicable, also where a reason follows “N/A”, “not applicable” or “not available”, or says that the "
        "information is not known (“Unknown”) (Art. 4(1)); S.6 or S.7 is not one date written YYYY-MM-DD, or S.6 is later than S.7; S.8 is not "
        "one number in kWh of up to 18 digits with up to 5 decimals and a full stop as decimal separator "
        "({DECIMAL-18/5}; “per year” may follow); S.8 exceeds 500 000 kWh and one of S.10 to S.16 is empty, absent, "
        "a placeholder, marked not applicable or says that the information is not known (Art. 4(2)), where the "
        "tagged value of S.8 and the amount its "
        "answer shows lie on different sides of 500 000 kWh, either counts, and the finding says which; S.8 "
        "cannot be read and one of S.10 to S.16 is not "
        "answered; at or below 500 000 kWh a voluntarily disclosed indicator of S.10 to S.11 or S.12 to S.14 lacks "
        "S.15 or S.16 (Art. 4(2), second subparagraph); an answered S.10 or Table 4 S.17/S.23/S.26/S.32 is not a "
        "percentage {DECIMAL-11/10}, an answered S.18 is neither kWh {DECIMAL-18/5} nor a percentage "
        "{DECIMAL-11/10}, or an answered S.11 to S.14 or S.19/S.20/S.22/S.24/S.25/S.27/S.31 is not an amount "
        "{DECIMAL-18/5}; or a disclosed optional Table 4 indicator group lacks its source field S.33 to S.36 "
        "(Art. 4(3)). An amount in MWh, GWh or TWh is converted for the threshold and still goes to review.</li>"
        f"{no_fields}<li><strong>Pass</strong>: none of the above.</li></ul>"
    )


# The template rules whose forms are read from a field's Inline XBRL facts where they report a value
# (tag_text.tagged_values).
TAGGED_VALUE_RULES = frozenset(
    {"ITS.FIELD_FORMATS", "ITS.CODE_LISTS", "ITS.NOTIFICATION_DATE_FORMAT", "RTS.SUSTAINABILITY_INDICATORS"}
)


def _template_limitations(rule: Rule) -> list[str]:
    if rule.rule_id == "ITS.TAG_TEXT_CONSISTENCY":
        return [
            "Runs only on a numbered-field XHTML draft and reads the facts of that file with the field answers its "
            "layout gives. It runs on no other draft, and a saved iXBRL viewer page stays "
            "missing because its tags are not read.",
            "Placement is tested by the start of the tagged text. A fact counts as misplaced only where its first 60 "
            "letters and digits appear in the answer to another field and not in its own; a layout that moves text "
            "out of its field can hide a misplaced tag, and a fact whose text appears in no answer is not reported.",
            "Values are compared in the forms the linter reads: dates written YYYY-MM-DD (any written date for a "
            "hidden fact), true or false, the codes of the template's closed lists, Member States and currencies, "
            "the significant digits of a hidden number and the value of a shown number. A hidden true or false "
            "value, date or code whose answer gives that value in another form (a flag in a sentence, a code "
            "described in words) is reported, since the format checks pass its value; the reviewer confirms that "
            "the page shows it. A hidden number is compared by its digits alone, so a unit conversion or rounding that changes "
            "the digits gives an issue, and a scale that keeps them (5 against 5 million) gives none. A date or a "
            "true or false value in a transformation format the reader does not know is left unread without an "
            "issue.",
            "Enumeration facts outside the template's closed lists, the Member State fields and the currency fields, "
            "such as an authority or a country of an address, are not compared. A hidden text counts as shown where "
            "it appears anywhere in the visible text of the file.",
            "A nil fact is reported only on a field with a data type, a closed list or an indicator type whose "
            "answer gives a value of that type; a nil fact on a free-text field is not reported.",
            "For an answered field without a fact, the finding names every element the table has for the field, one to "
            "four. It does not say which of several the answer needs (a target in a currency or in units, an address "
            "with its country and subdivision), and it reports no field that carries a fact for one of its elements "
            "only: that is for the taxonomy's existence assertions, which are not evaluated here. An element outside "
            "the taxonomy or the regime's table is named by "
            '<a href="COMMON.IXBRL_TAGGING.html">COMMON.IXBRL_TAGGING</a>.',
            "The share of an answer that text facts cover is measured only for fields tagged with text facts alone "
            "and answers of at least 80 letters and digits. The threshold of one half is the linter's own, and no "
            "provision sets it.",
            "Does not check the facts against the taxonomy's data types, the Formula 1.0 assertions or the contexts "
            'and units; <a href="COMMON.IXBRL_TAGGING.html">COMMON.IXBRL_TAGGING</a> checks the format and '
            "names what a taxonomy validator still has to check.",
        ]
    if rule.rule_id == "RTS.CLASSIFICATION_DATA":
        return [
            "Reads the fields of a numbered-field XHTML draft by their numbers; text elsewhere is not considered. It "
            "runs on no other draft; finding the items in free text is not built. Its "
            "finding is anchored to the section of the Part that carries the register data "
            "(<code>crypto_asset</code>, <code>art</code> or <code>emt</code>).",
            "Whether admission to trading is sought (item 8) is read from the offer field alone, not from the name of "
            "the trading platform or any other field. Its answer gives OTPC by the code, wherever it stands, or by the "
            "template's English or German name at its start. It gives ATTR by the code or that name, alone, in a list "
            "of codes or before a description set off by a bracket, colon, comma or dash; ATTR in other text can also "
            "be a denial, so it goes to a reviewer. The code in the field's Inline XBRL fact counts as well where "
            "the loader read the file's tags (not in a saved viewer page or a file that is no well-formed XML) and "
            "every fact on the field; "
            '<a href="ITS.TAG_TEXT_CONSISTENCY.html">ITS.TAG_TEXT_CONSISTENCY</a> then reports a tagged code that the '
            "answer does not show. The check does not interpret a sentence. Beside OTPC it looks for ATTR and for "
            "English and German words such as admission, trading, listing, Handel, Börse and Notierung: an answer that "
            "announces a listing in other words or in another language passes, and one that says that no admission is "
            "sought goes to a reviewer. “Zulassung”, “zugelassen” and “admitted” alone do not count, as they also "
            "stand for an authorisation, nor do phrases such as “trading days”, “trading as Example” or “listed in "
            "the summary”. An offer field that is empty, a placeholder or marked not applicable is left to the "
            'point rule of its Part (<a href="ANNEX_I.E.P1.html">ANNEX_I.E.P1</a>, '
            '<a href="ANNEX_II.C.P1.html">ANNEX_II.C.P1</a>, <a href="ANNEX_III.C.P1.html">ANNEX_III.C.P1</a>). Of '
            "every other field it reads the text a reader sees, not the tag.",
            "Checks whether each other field holds an answer, not what it says or whether it is correct; only the two "
            "DTI fields need a code in the form of a DTI. In the market identifier code field any answer counts; "
            '<a href="ITS.FIELD_FORMATS.html">ITS.FIELD_FORMATS</a> reports one that is no code where the field bears '
            "the template's name or none. The check reads the labels of the two DTI fields only, in English and German, and "
            "only where it does not find both codes, so a draft that numbers its fields otherwise is read in the wrong "
            "fields.",
            "Art. 2 asks for each LEI to be valid and included in the GLEIF database. The check works offline and "
            "queries no registry: <code>ITS.FIELD_FORMATS</code> checks the LEI's form and ISO 17442 check digits, and "
            "the finding asks a reviewer to confirm that the LEI is listed and current.",
            "Does not check a DTI's check character, its type (an identifier of type 3 for the group) or the DTI "
            "registry, and cannot tell whether an identifier given in free text is one ESMA approved under Art. 3(3).",
            "Items 23, 24 and 26 are assigned by the competent authority and items 18 and 19 have no field, so they "
            "are not checked. Item 21 asks for the date and time of the latest notification in UTC; the template "
            "carries a date in field 01 (I.01), which <code>ITS.NOTIFICATION_DATE_FORMAT</code> checks, and Art. 1(3) "
            "lets the data be given in the white paper's own format. The legal form is not checked against the ISO "
            "20275 list of entity legal forms.",
            "The optional items (4 to 7, 9, 11, 12, 17, 27 and 28) are not required; the template's own conditions on "
            "fields such as F.7 (commercial name where no DTI is given) are checked by the point rules "
            '(<a href="ANNEX_I.F.P2.html">ANNEX_I.F.P2</a>, <a href="ANNEX_II.B.P2.html">ANNEX_II.B.P2</a>, '
            '<a href="ANNEX_III.B.P2.html">ANNEX_III.B.P2</a>), which also report a blank field of the register '
            "block under the Annex point.",
            "A host Member State field marked not applicable goes to review, as the Annex lists item 15 without "
            "“where available”; where the crypto-asset is offered in no host Member State, a reviewer confirms that.",
            "The English text gives item 20 (publication date) without a condition and item 17 “where applicable”; "
            "the German text reads “gegebenenfalls” and “sofern verfügbar”. The check follows the English text and "
            "the template.",
        ]
    reads = "Reads the fields of a numbered-field XHTML draft by their numbers; text elsewhere is not considered. " + (
        f"In a draft without field numbers it reads section <code>{_e(rule.section)}</code> for a date."
        if rule.rule_id == "ITS.NOTIFICATION_DATE_FORMAT"
        else "It does not run on any other draft."
    )
    shown = (
        "Reads the text a reader sees. An Inline XBRL document can show a tagged value in another form than the value "
        "it reports, through a transformation; this check does not read the tags, and "
        '<a href="ITS.TAG_TEXT_CONSISTENCY.html">ITS.TAG_TEXT_CONSISTENCY</a> compares them with the answers.'
    )
    tagged = (
        "Reads the value that a field's Inline XBRL facts report, where the loader read them (owner decision of "
        "16 December 2026): a date, true or false, the codes of a closed list or the Member States, or a number "
        "with its <code>@scale</code> and <code>@sign</code> applied, so a date written out, a flag shown as Yes, "
        "a code shown by its label or a number with a comma as decimal separator passes when its fact reports "
        "the template's form. The text a reader sees is read where no fact fits the field's type, a fact is "
        "unread or nil, the facts report different values, or the field is a text field (a DTI, a MIC, an LEI); "
        "an answer that is empty, a placeholder or marked not applicable is never replaced by its facts. An "
        "issue on a value read from the facts says so. "
        '<a href="ITS.TAG_TEXT_CONSISTENCY.html">ITS.TAG_TEXT_CONSISTENCY</a> reports a hidden value the answer '
        "does not show and a shown number whose fact reports another value, so a tagged value that passes here "
        "but differs from the page is reported there, as a MAJOR finding."
    )
    items = [reads]
    if rule.rule_id in TAGGED_VALUE_RULES:
        items.append(tagged)
    elif rule.rule_id != "ITS.PREDEFINED_TEXT":
        items.append(shown)
    if rule.rule_id == "ITS.NOTIFICATION_DATE_FORMAT":
        items.append("Checks the form only. It does not confirm that the date is the date of notification.")
    if rule.rule_id == "ITS.PREDEFINED_TEXT":
        items += [
            "Compares the English and the German wording only; a white paper in another official language goes to "
            "review.",
            "Table 4 field I.03 leaves out “complete” (“vollständig”), which Art. 51(5) MiCAR has the management "
            "body confirm; the check accepts the statement with or without the word. Table 3 field I.02 misspells "
            "“asset-refenced token” in its second sentence; both spellings pass.",
            "Up to 20 letters and digits besides the text pass, to allow a label that the loader could not split "
            "off; a short addition may therefore go unnoticed. It cannot see whether the statements stand on the "
            "first page, and it cannot tell which wording of field 02 fits the person who drew up the white paper.",
            "Does not check the wording of the reimbursement notice (field E.15 of Table 2, C.10 of Table 3), which the "
            "template also predefines, nor field 09 of Table 2, which applies only where field 05 is true; "
            '<a href="ANNEX_I.E.P7.html">ANNEX_I.E.P7</a>, <a href="ANNEX_II.C.P5.html">ANNEX_II.C.P5</a> and '
            '<a href="ANNEX_I.G.P4.html">ANNEX_I.G.P4</a> check that these fields are filled.',
        ]
    if rule.rule_id in ("ITS.FIELD_FORMATS", "ITS.CODE_LISTS"):
        items.append(
            "Skips a field whose label is not the template's English or German name for its number: the draft numbers "
            "its fields otherwise. A field without a label is checked by its number alone, so a draft that renumbers "
            "and leaves out labels can be checked against the wrong type."
        )
    if rule.rule_id == "ITS.FIELD_FORMATS":
        items += [
            "Not checked: the legal form (ISO 20275), the registered address and head office (ISO 3166-1 codes with "
            "free text), the offer expenses, the referenced assets and the closed lists of languages, competent "
            "authorities and applicable laws, which the Official Journal does not print. The Official Journal "
            "types field D.2 of Table 3 (“Planned functionalities use”) as a date; the check follows it.",
            "A number may set commas, spaces or apostrophes between groups of three digits, up to two words such as "
            "a unit and, for an amount, a currency code or sign; a comma as decimal separator goes to review. A "
            "duration counts as up to three digits, optionally with “days” or “Tage”; “5 business days” goes to "
            "review. True or false counts also as richtig or falsch, and with the template's gloss or a reason after "
            "a dash, colon, bracket, full stop, comma or semicolon (“true \u2013 Yes”, “False. The ledger is not "
            "operated by the issuer”); yes or no, or a second flag in place of the reason (“true, false”), goes "
            "to review.",
            "A DTI counts as nine digits or consonants other than Y, not opening with 0, in capitals or small letters, "
            "so a word such as \u201crequested\u201d goes to review; its check character and the DTI registry are not "
            "checked, and the form was read from summaries of ISO 24165-1 and compared with the codes in ESMA's "
            "interim register, not from the standard itself. A DTI, "
            "MIC or currency code may be followed by a description in brackets or after a spaced dash (“EUR (Euro)”); "
            "each code of a list is read. Several DTIs may also stand with the names of their networks before or "
            "after them (“Examplechain: S9NTH0001 Second Net: S9NTH0002”), as white papers in ESMA's register list "
            "them for a token on several networks, where each code has this form in capitals and the text "
            "between the codes holds no more than five words or a list of names set apart by commas. Nine capitals and "
            "digits that are no DTI go to review there too; a word beside a DTI is read as a network's name, also "
            "where it says that another code is still to come. LEI check "
            "digits are verified offline. The ISO 4217 list was compiled offline and may miss a recent change.",
        ]
    if rule.rule_id == "ITS.CODE_LISTS":
        items += [
            "A code counts in any case at the start of the field, before a description after a dash, colon or "
            "bracket; several codes joined by commas or “and” pass. The German Official Journal writes the "
            "submission code EROR as ERROR; both pass.",
            "A code also counts when written as the description that the form column prints beside it in the "
            "English or German Official Journal text (“New”, “Modify”, “offer to the public”, “Kleinanleger”), or as "
            "the English label that the ESMA MiCA taxonomy gives its member (“Offer to public”, “E-money token white "
            "paper”), which ESMA's Excel show case export prints in place of the code. Other wordings go to review.",
            "A Member State counts by its English or German name, its ISO 3166-1 alpha-2 code or EL, also with a "
            "description in brackets or after a spaced dash (“FI (Finland)”); Iceland, Liechtenstein and Norway "
            "count too, and so do phrases such as “all EU Member States”. The taxonomy's closed list itself is "
            "not printed in the Official Journal.",
        ]
    if rule.rule_id == "RTS.SUSTAINABILITY_INDICATORS":
        items += [
            "Checks mandatory Table 2 (S.1 to S.9), supplementary Table 3 (S.10 to S.16 above 500 000 kWh, and "
            "S.15/S.16 when Table 3 indicators are disclosed voluntarily) and optional Table 4 (S.17 to S.36 "
            "formats and S.33 to S.36 sources when disclosed). Does not check the substantive content of an "
            "indicator or the calculation guidance of Art. 6 of Delegated Regulation (EU) 2025/422. An LEI in S.2 "
            'that no party section gives is reported by <a href="COMMON.LEI_CONSISTENCY.html">'
            "COMMON.LEI_CONSISTENCY</a>, which reads every section of the draft.",
            "S.8 of exactly 500 000 kWh does not exceed the threshold of Art. 4(2).",
            "S.17 (Energy mix) is checked as one percentage: Table 4 gives it the format Percentage "
            "{DECIMAL-11/10}, and the ESMA taxonomy has one percentage concept for it "
            "(<code>EnergyMixPercentage</code>). Its description asks for the relative contributions of each "
            "primary energy source, \u201cexpressed as percentages\u201d, so a draft that lists the share of each "
            "source gets an issue under this rule, and a reviewer decides whether the listed mix answers the field.",
        ]
    if rule.rule_id == "ITS.CROSS_FIELD_CONSISTENCY":
        items += [
            "Lead times count weekdays (Monday to Friday) from the day after notification up to and including the "
            "publication day, and deduct no public holiday of a Member State. Whether the publication day counts "
            "toward the working days is left open. The review margin of 20 to 24 weekdays (7 to 9 for "
            "<code>MODI</code>) is the linter's own allowance for both, and no provision sets it.",
            "The time checks read only dates written YYYY-MM-DD, the form the template asks for. A date in another "
            "form, such as 2 March 2026, is skipped here without an issue; "
            '<a href="ITS.NOTIFICATION_DATE_FORMAT.html">ITS.NOTIFICATION_DATE_FORMAT</a> and '
            '<a href="ITS.FIELD_FORMATS.html">ITS.FIELD_FORMATS</a> report its form.',
            "Subscription goals are compared only when both carry the same unit or both carry none. The unit is "
            "read only from the token directly before or after the number: a currency sign is that currency; "
            "after the number an ISO 4217 code in capitals is a currency and any other word, such as a "
            "crypto-asset's ticker or \u201ctokens\u201d, is a unit of its own; before the number only a code "
            "in capitals counts, so \u201cEuro 500.000\u201d carries no unit. Qualifiers next to the number "
            "(\u201cup to\u201d, \u201cat least\u201d, \u201capproximately\u201d, \u201cminimum\u201d, "
            '<span lang="de">\u201ebis zu\u201c, \u201emindestens\u201c, \u201eca.\u201c</span> and a few '
            "more) and words further away, such as a parenthetical, are not read. A goal with two different units "
            "next to its number, a scaling word such as \u201cmillion\u201d, or more than one number is not "
            "compared. Goals in different units are not compared, and no exchange rate is assumed.",
            "A time-limited offer flag that is true while a subscription date is empty or marked not applicable "
            'is left to the point rules <a href="ANNEX_I.E.P9.html">ANNEX_I.E.P9</a> and '
            '<a href="ANNEX_II.C.P7.html">ANNEX_II.C.P7</a>, which report the field. The flag counts as a '
            "compared group only with a subscription date that holds a date or is written as not applicable, and "
            "the note names only those date fields; a flag whose dates are absent, empty or placeholders compares "
            'nothing. An LEI in S.2 is left to <a href="COMMON.LEI_CONSISTENCY.html">COMMON.LEI_CONSISTENCY</a>.',
            "For e-money tokens, Art. 51(13) MiCAR reads: \u201cBefore offering the e-money token to the public in "
            "the Union or seeking an admission to trading of the e-money token, the issuer of such e-money token "
            "shall publish a crypto-asset white paper on its website.\u201d The template "
            "has no field for the date on which admission to trading is sought, so the check compares the "
            "publication date with the starting date only, and a pass does not show publication before the "
            "application. A publication on the starting date passes: the paragraph orders the publication before "
            "the act of offering, which one day can hold, and the template gives dates without a time.",
            "The checks of registration dates, utility-token flags and B.1 against Part B compare answers for "
            "coherence and cite no provision.",
        ]
    return items


# --- The point rules (rules/points.py, point_fields.py) ---------------------------------------------------------

_POINT_OJ = (
    "Checked against the OJ on 2026-11-04: the point against the English and German Official Journal text of "
    "Regulation (EU) 2023/1114 (OJ L 150, 9.6.2023), and {fields}, {their} names and conditions against the English "
    "and German Official Journal text of Implementing Regulation (EU) 2024/2984 (OJ L, 2024/2984, 3.12.2024), both as "
    "the Publications Office Cellar served them. No amendment or corrigendum was searched for."
)
# Synthetic values for typed fields: a DTI has no vowel and no Y, so S9NTH, not SYNTH, marks it as fictitious.
# Its check character does not fit the scheme of ISO 24165 and ESMA's interim register does not list it.
SYNTHETIC_DTI = "S9NTH0001"


def _point(rule: Rule) -> tuple[Point, WhitepaperType]:
    point = POINTS_BY_RULE[rule.rule_id]
    return point, ANNEX_REGIMES[point.annex]


def _point_verification(point: Point) -> str:
    regime = ANNEX_REGIMES[point.annex]
    return _POINT_OJ.format(fields=fields_text(point, regime), their="its" if len(point.fields) == 1 else "their")


def _typed_value(number: str, regime: WhitepaperType) -> str:
    """A synthetic answer of the field's type, or a sentence for a free-text field."""
    field = FIELD_TYPES[regime].get(number)
    kind = field.kind if field else ""
    values = {
        LEI: SYNTHETIC_LEI,
        DTI: SYNTHETIC_DTI,
        DATE: "2026-03-02",
        FLAG: "true",
        MEMBER_STATES: "DE",
        CURRENCY: "EUR",
        CURRENCY_OR_DTI: "EUR",
        MIC: "XSYN",
        DURATION: "5",
        AMOUNT: "1000000",
        INTEGER: "1000000",
        DECIMAL: "1000000",
    }
    if kind == CODES and field is not None:
        return field.codes[0]
    return values.get(kind, f"Synthetic answer for field {number}.")


def _holding_value(condition: Condition) -> str | None:
    """A value of the controlling field under which the condition holds; None leaves the field out."""
    if condition.kind in (NO_LEI, NO_DTI):
        return None
    if condition.kind in (FLAG, CODE):
        return condition.value
    return f"Synthetic answer for field {condition.field}."


def _relieving_value(condition: Condition, regime: WhitepaperType) -> str:
    """A value of the controlling field under which the condition relieves its fields."""
    if condition.kind == NO_LEI:
        return SYNTHETIC_LEI
    if condition.kind == NO_DTI:
        return SYNTHETIC_DTI
    if condition.kind == FLAG:
        return "false" if condition.value == "true" else "true"
    if condition.kind == CODE:
        return next(code for code in FIELD_TYPES[regime][condition.field].codes if code != condition.value)
    return "N/A"


def _point_rows(point: Point, regime: WhitepaperType, answers: dict[str, str | None]) -> tuple[tuple[str, str, str], ...]:
    """The fields of an example, controlling fields outside the point first; None leaves a field out."""
    names = FIELD_NAMES[regime]
    return tuple((number, names.get(number, ""), answer) for number, answer in answers.items() if answer is not None)


def _point_answers(point: Point, regime: WhitepaperType) -> dict[str, str | None]:
    """Every field of the point answered, and the conditions on them holding."""
    own = {field.number for field in point.fields}
    answers: dict[str, str | None] = {}
    for field in point.fields:
        for condition in field.conditions:
            if condition.field not in own and condition.field not in answers:
                answers[condition.field] = _holding_value(condition)
    for field in point.fields:
        answers[field.number] = _typed_value(field.number, regime)
    return answers


def _point_examples(rule: Rule, regime: WhitepaperType) -> list[Example]:
    point, regime = _point(rule)
    name = f"Annex {point.annex} Part {point.part} point {point.number}"
    answers = _point_answers(point, regime)
    blank = {**answers, **{field.number: "TBD" for field in point.fields}}
    result = [
        _not_run_example(rule, regime),
        _numbered_example(
            "Fields hold only placeholders",
            "missing",
            regime,
            _point_rows(point, regime, blank),
            f"Every field that carries {name} holds only a placeholder, so the point counts as missing.",
        ),
        _numbered_example(
            "Every field answered",
            "pass",
            regime,
            _point_rows(point, regime, answers),
            "Each field that applies holds an answer. A pass shows only that the fields are filled, not that the "
            "answers are correct or complete.",
        ),
    ]
    conditional = next((field for field in point.fields if field.conditions), None)
    if conditional is not None:
        condition = conditional.conditions[0]
        relieved = {**answers, condition.field: _relieving_value(condition, regime)}
        for field in point.fields:
            if condition in field.conditions:
                relieved[field.number] = None
        source = "the Annex point" if condition.annex else "the template"
        result.append(
            _numbered_example(
                "Field not required under its condition",
                "pass",
                regime,
                _point_rows(point, regime, relieved),
                f"Field {conditional.number} applies only if {_condition_words(condition)} ({source}). Here it does "
                "not apply, so the field is not reported although the draft leaves it out; the finding names the "
                "condition.",
            )
        )
    standalone = next(
        (item for item in point.items if isinstance(item, PointField) and not item.optional), None
    )
    alternative = next((item for item in point.items if isinstance(item, Alternative)), None)
    if standalone is not None:
        marked = {**answers, standalone.number: "N/A"}
        why = (
            "the template sets no condition on it"
            if not standalone.conditions
            else "its condition holds, so it applies"
        )
        result.append(
            _numbered_example(
                "Field marked not applicable",
                "review",
                regime,
                _point_rows(point, regime, marked),
                f"Field {standalone.number} reads N/A, but {why}; a reviewer checks it.",
            )
        )
        reasoned = {**answers, standalone.number: "N/A, as the synthetic project has none."}
        result.append(
            _numbered_example(
                "Field marked not applicable with a reason",
                "review",
                regime,
                _point_rows(point, regime, reasoned),
                f"Field {standalone.number} gives a reason after the mark. The check does not judge it, so the field "
                "goes to review as a bare N/A does.",
            )
        )
    elif alternative is not None:
        marked = {**answers, **{field.number: "N/A" for field in alternative.fields}}
        numbers = " and ".join(field.number for field in alternative.fields)
        result.append(
            _numbered_example(
                "No field of the alternative answered",
                "review",
                regime,
                _point_rows(point, regime, marked),
                f"The point is answered by one of fields {numbers}; both read N/A.",
            )
        )
    else:
        marked = {**answers, **{field.number: "N/A" for field in point.fields}}
        result.append(
            _numbered_example(
                "Fields marked not applicable",
                "pass",
                regime,
                _point_rows(point, regime, marked),
                "The template asks for these fields where applicable, so N/A is an answer.",
            )
        )
    return result


def _condition_words(condition: Condition) -> str:
    field, value = condition.field, condition.value
    if condition.kind == NO_LEI:
        return f"field {field} gives no LEI"
    if condition.kind == NO_DTI:
        return f"field {field} gives no DTI"
    if condition.kind == FLAG:
        return f"field {field} is {value}"
    if condition.kind == CODE:
        return f"field {field} gives {value}"
    return f"field {field} holds an answer other than “not applicable”"


def _field_line(field: PointField, regime: WhitepaperType) -> str:
    name = FIELD_NAMES[regime].get(field.number)
    parts = [f"<code>{_e(field.number)}</code>" + (f" ({_e(name)})" if name else "")]
    if field.conditions:
        parts.append(
            ": only if "
            + " and ".join(
                _e(_condition_words(c)) + (" (from the Annex point)" if c.annex else "") for c in field.conditions
            )
        )
    if field.optional:
        parts.append("; “not applicable” is an answer")
    return "".join(parts)


def _point_status_logic(rule: Rule) -> str:
    point, regime = _point(rule)
    items = []
    for item in point.items:
        if isinstance(item, Alternative):
            members = " or ".join(_field_line(field, regime) for field in item.fields)
            items.append(f"<li>One of {members}</li>")
        else:
            items.append(f"<li>{_field_line(item, regime)}</li>")
    return (
        '<ul class="plain"><li><strong>Missing</strong>: in a numbered-field XHTML draft, every field below that '
        "applies is empty, absent or holds only a placeholder such as TBD.</li>"
        "<li><strong>Review</strong>: in a numbered-field draft, a field that applies is empty, absent or holds only a "
        "placeholder; a field that applies is marked not applicable (N/A, none, a dash), or opens with N/A, “NA,”, "
        "“not applicable”, “does not apply”, “not available”, “entfällt”, “nicht anwendbar”, “nicht zutreffend”, "
        "“nicht verfügbar”, “keine Angabe” or “k. A.”, with or without a reason after it (“Not applicable, as …”), "
        "where the template does not ask for it “where applicable” or “if any”; the finding leaves the reason to the reviewer. “None” or a dash "
        "with a text after it counts as an answer, as it can be one (“None. The token confers no rights.”), and so "
        "does “not applicable” where it is a code of the field's closed list (NTAV). An answer that says only that the "
        "information is not known, in one of the common wordings the check lists (“Unknown”, “Unbekannt”, “No "
        "information could be identified …”), goes to Review in the same fields; in a field with a data type or "
        "closed list that bears the template's name or no label, "
        '<a href="ITS.FIELD_FORMATS.html">ITS.FIELD_FORMATS</a> or <a href="ITS.CODE_LISTS.html">ITS.CODE_LISTS</a> '
        "reports it instead. A field that prints sub-headings (“Identity”, “Business address”, “Function”) and says "
        "under none of them more than “not applicable”, that the information is not known, or a placeholder is read as "
        "that mark alone, and one with nothing under its sub-headings as empty; with an answer under one of them the "
        "whole field counts as answered unless its text opens with such words. Where required sub-headings of the "
        "table of persons or of an address are printed and only some of them hold an answer, the finding goes to "
        "Review and names the open heading; amount parts stay alternatives, and a table whose headings stand "
        "together as a head is not split. Also under Review: no field of an alternative holds an answer. A field that "
        "applies only under a condition is checked as applying when the draft does not show the condition (a flag "
        "that is neither true nor false, a code field without a template code). The finding names each field by its "
        "number and, in English, the template's name.</li>"
        f"{_NOT_RUN_ITEM}"
        "<li><strong>Pass</strong>: every field that applies holds an answer. A field that does not apply under its "
        "condition is not reported; the finding names the condition. An LEI counts as given only with valid check "
        "digits, a DTI as nine digits or consonants other than Y that do not open with 0; true and false count also as richtig and falsch, yes and no, ja "
        "and nein.</li></ul>"
        f"<p>The fields of Table {TABLE_NUMBERS[regime]} of Implementing Regulation (EU) 2024/2984 that carry the "
        f'point:</p><ul class="plain">{"".join(items)}</ul>'
    )


# Notes on single fields, read in the Official Journal text.
_POINT_FIELD_NOTES = {
    (WhitepaperType.EMT, "E.1"): (
        "Field E.1 of Table 4 applies “only if a DTI is not provided in field B.13” in the English and the German "
        "text, although B.13 holds the functionally fungible group DTI and B.1 and B.2 refer to B.12, the DTI. The "
        "check follows the Official Journal and reads B.13."
    ),
}
_ALTERNATIVE_NOTE = (
    "The financial condition is checked as an alternative of two fields. The template's flag between them is "
    "named “Newly established” but asks “whether [the person] has been established for the past three years”, "
    "so true reads both ways; the check does not choose a field by it."
)


def _point_limitations(rule: Rule) -> list[str]:
    point, regime = _point(rule)
    numbers = {field.number for field in point.fields}
    items = [
        f"Reads the fields of a numbered-field XHTML draft by their numbers, {fields_text(point, regime)} and the "
        "fields their conditions name; text elsewhere is not considered. It does not run on a draft without field "
        "numbers; finding the point's items in free text is not built.",
        "Checks whether each field holds an answer, not what it says: an answer to another question passes. "
        "<code>ITS.FIELD_FORMATS</code> and <code>ITS.CODE_LISTS</code> check the formats and codes of the typed "
        "fields.",
        "Does not check a field's label, so a draft that numbers its fields otherwise is read in the wrong fields.",
    ]
    annex = [field.number for field in point.fields if any(c.annex for c in field.conditions)]
    if annex:
        items.append(
            (f"The conditions on fields {', '.join(annex[:-1])} and {annex[-1]} come" if len(annex) > 1 else
             f"The condition on field {annex[0]} comes")
            + " from the wording of the Annex point, not from the template, which sets none there."
        )
    for (note_regime, number), note in _POINT_FIELD_NOTES.items():
        if note_regime is regime and number in numbers:
            items.append(note)
    if any(isinstance(item, Alternative) for item in point.items) and point.number != 5:
        items.append(_ALTERNATIVE_NOTE if point.part == "A" else (
            "Fields E.8 (issue price) and E.11 (offer price determination method) are checked as alternatives, "
            "as the point asks for the price “or” the method."
        ))
    if rule.rule_id.split(".")[0] not in UNTESTED_REGIMES:
        items.append(
            "The point rules were run locally on ten notified white papers from ESMA's interim register, on 25 "
            "November and 5 December 2026; the files are not in this repository."
        )
    return items


# Marketing communications under Art. 7 MiCAR (rules/marketing.py, ADR 0009). Every value below is synthetic.
MARKETING_VERIFICATION = (
    "Checked on 2027-01-01 against the Official Journal text of Art. 7, Art. 29, Art. 53 and Art. 143(2)(a) "
    "MiCAR in English and German (OJ L 150, 9.6.2023; CELEX 32023R1114), as the Publications Office Cellar "
    "served it that day. Amendments and corrigenda of those articles were not checked separately."
)
OJ_CHECKED.update(dict.fromkeys(sorted(MARKETING_RULE_IDS), MARKETING_VERIFICATION))
MARKETING_ANSWERS = {
    "MARKETING.IDENTIFIABLE": "a marketing label in the title or the first 40 words",
    "MARKETING.MISLEADING_CLAIMS": "the listed claims",
    "MARKETING.CONSISTENCY": "values that the white paper contains",
    "MARKETING.WHITE_PAPER_AND_CONTACT": "a white paper statement, a website, a telephone number and an e-mail address",
    "MARKETING.NOT_REVIEWED_STATEMENT": "the statement's wording",
    "MARKETING.PUBLICATION_TIMING": "a dissemination date on or after the white paper's publication date",
    "MARKETING.REDEMPTION": "a right of redemption at any time (and, for an EMT, at par value)",
}
MARKETING_STATEMENT_EN = (
    "This crypto-asset marketing communication has not been reviewed or approved by any competent authority in any "
    "Member State of the European Union. The offeror of the crypto-asset is solely responsible for the content of "
    "this crypto-asset marketing communication."
)
MARKETING_STATEMENT_DE = (
    "Diese Kryptowert-Marketingmitteilung wurde von keiner zuständigen Behörde eines Mitgliedstaats der Europäischen "
    "Union geprüft oder genehmigt. Der Anbieter des Kryptowerts trägt die alleinige Verantwortung für den Inhalt "
    "dieser Kryptowert-Marketingmitteilung."
)
MARKETING_CONTACT = (
    "A crypto-asset white paper has been published at https://synthetic-offeror.example/white-paper. "
    "Telephone +49 30 0000 0000, e-mail contact@synthetic-offeror.example."
)
MARKETING_REFERENCE = (
    f"Synthetic white paper. Offeror LEI {SYNTHETIC_LEI}. Contact: telephone +49 30 0000 0000, e-mail "
    "contact@synthetic-offeror.example. Date of notification: 2026-03-02. Fixed price EUR 0.10 per token."
)
WHITE_PAPER_STATEMENT = (
    "This crypto-asset white paper has not been approved by any competent authority in any Member State of the "
    "European Union. The offeror of the crypto-asset is solely responsible for the content of this crypto-asset "
    "white paper."
)


def _marketing(text: str, title: str = "Synthetic token offer", regime: str = "other") -> dict:
    return {"title": title, "type": regime, "text": text}


def _marketing_examples(rule: Rule) -> list[Example]:
    empty = Example("Empty communication", "missing", _marketing(""), "An empty text is missing for every marketing rule.")
    if rule.rule_id == "MARKETING.IDENTIFIABLE":
        late = " ".join([FILLER] * 3) + " " + MARKETING_STATEMENT_EN
        return [
            empty,
            Example(
                "Label only after the opening",
                "review",
                _marketing(late),
                "The statement names a marketing communication, but only after the first 40 words, and the title "
                "names none.",
            ),
            Example("Label in the opening words", "pass", _marketing("Advertisement. " + FILLER), "A label opens the text."),
        ]
    if rule.rule_id == "MARKETING.MISLEADING_CLAIMS":
        return [
            empty,
            Example(
                "Listed claims",
                "review",
                _marketing("Holders earn guaranteed returns, and the price will rise after the listing."),
                "The finding names the claims (guaranteed return, rising price), never the text.",
            ),
            Example(
                "Negated claims",
                "pass",
                _marketing("There are no guaranteed returns, and the price may rise or fall."),
                "A negation right before a claim does not count, and \"may rise or fall\" is no listed claim.",
            ),
        ]
    if rule.rule_id == "MARKETING.CONSISTENCY":
        values = f"Advertisement. Offeror LEI {SYNTHETIC_LEI}. Price EUR 0.10 per token, notified on 2 March 2026. "
        return [
            Example(
                "No white paper given",
                NOT_RUN,
                _marketing(values + MARKETING_CONTACT),
                "Without --whitepaper the rule gives no finding, and the report says so.",
            ),
            Example("Empty communication", "missing", _marketing(""), "An empty text is missing.", reference=MARKETING_REFERENCE),
            Example(
                "A value the white paper lacks",
                "review",
                _marketing("Advertisement. Early buyers receive a 20 % bonus. " + MARKETING_CONTACT),
                "The white paper gives no percentage of 20, so the finding names it.",
                reference=MARKETING_REFERENCE,
            ),
            Example(
                "Every value found",
                "pass",
                _marketing(values + MARKETING_CONTACT),
                "The LEI, the amount, the date (written another way), the web host (inside the white paper's e-mail "
                "address), the telephone number and the e-mail address are all in the white paper.",
                reference=MARKETING_REFERENCE,
            ),
        ]
    if rule.rule_id == "MARKETING.WHITE_PAPER_AND_CONTACT":
        return [
            empty,
            Example(
                "Statement only",
                "review",
                _marketing("Advertisement. " + MARKETING_STATEMENT_EN),
                "No white paper statement, website, telephone number or e-mail address.",
            ),
            Example("All four items", "pass", _marketing("Advertisement. " + MARKETING_CONTACT), "Each item is there."),
        ]
    if rule.rule_id == "MARKETING.PUBLICATION_TIMING":
        published = MARKETING_REFERENCE + " Publication date: 2026-04-06."
        return [
            Example(
                "Empty communication",
                "missing",
                _marketing(""),
                "An empty text is missing for every marketing rule.",
                reference=published,
            ),
            Example(
                "No white paper given",
                NOT_RUN,
                _marketing("Advertisement. Dissemination date: 2026-04-06."),
                "Without --whitepaper the rule gives no finding, and the report says so.",
            ),
            Example(
                "Disseminated before publication",
                "review",
                _marketing("Advertisement. Dissemination date: 2026-04-01."),
                "The communication's date is earlier than the white paper's publication date.",
                reference=published,
            ),
            Example(
                "Disseminated on the publication day",
                "pass",
                _marketing("Advertisement. Dissemination date: 2026-04-06."),
                "A date on the publication day meets the bar on dissemination before publication.",
                reference=published,
            ),
        ]
    if rule.rule_id == "MARKETING.REDEMPTION":
        art = "art" if "29" in rule.citation else "emt"
        statement = (
            "Holders have a right of redemption against the issuer at any time."
            if art == "art"
            else "Holders have a right of redemption against the issuer at any time and at par value."
        )
        return [
            Example("Empty communication", "missing", _marketing("", regime=art), "An empty text is missing."),
            Example(
                "No redemption statement",
                "review",
                _marketing("Advertisement. Read the white paper.", regime=art),
                "The communication does not state the right of redemption.",
            ),
            Example("Redemption stated", "pass", _marketing("Advertisement. " + statement, regime=art), statement),
        ]
    return [
        empty,
        Example(
            "White paper wording",
            "review",
            _marketing(WHITE_PAPER_STATEMENT),
            "The Art. 6(3) statement of a white paper is not the Art. 7(1)(e) statement.",
        ),
        Example("English statement", "pass", _marketing(MARKETING_STATEMENT_EN), "The wording of Art. 7(1)(e)."),
        Example(
            "Operator of the trading platform",
            "pass",
            _marketing(MARKETING_STATEMENT_EN.replace("offeror", "operator of the trading platform")),
            "The second subparagraph puts this person in place of the offeror.",
        ),
        Example(
            "German statement",
            "pass",
            _marketing("Werbung für einen synthetischen Token. " + MARKETING_STATEMENT_DE),
            "A German draft is checked for the German wording.",
        ),
    ]


def _marketing_status_logic(rule: Rule) -> str:
    missing = "<li><strong>Missing</strong>: the text is empty or holds only placeholders such as TBD.</li>"
    logic = {
        "MARKETING.IDENTIFIABLE": (
            "<li><strong>Review</strong>: neither the title nor the first 40 words hold a label that marks the text "
            "as marketing.</li><li><strong>Pass</strong>: the title or the opening holds such a label.</li>"
        ),
        "MARKETING.MISLEADING_CLAIMS": (
            "<li><strong>Review</strong>: the text holds one of the listed claims: a guaranteed return, no risk, a "
            "rising price or an approval by an authority. The finding names each claim, never the text.</li>"
            "<li><strong>Pass</strong>: none of the listed claims was found.</li>"
        ),
        "MARKETING.CONSISTENCY": (
            "<li><strong>Review</strong>: the white paper given with the communication does not contain an "
            "identifier, e-mail address, web host, telephone number, date, percentage or amount of the "
            "communication; the finding names up to ten of them and counts the rest.</li><li><strong>Pass</strong>: "
            "the white paper contains every such value, or the communication holds none.</li>"
            "<li><strong>Not run</strong>: no white paper was given (<code>--whitepaper</code>). The report says so "
            "and lists the rule under <code>not_run</code>.</li>"
        ),
        "MARKETING.WHITE_PAPER_AND_CONTACT": (
            "<li><strong>Review</strong>: one or more of these is not found: a statement that a crypto-asset white "
            "paper has been published, a website address, a telephone number, an e-mail address.</li>"
            "<li><strong>Pass</strong>: all four are found.</li>"
        ),
        "MARKETING.NOT_REVIEWED_STATEMENT": (
            "<li><strong>Review</strong>: either sentence of the statement is not in the text word for word, in "
            "English for an English draft and in German for a German one, or the words before \"of the crypto-asset "
            "is solely responsible\" name neither the offeror nor, under the second subparagraph, the person seeking "
            "admission to trading or the operator of the trading platform.</li><li><strong>Pass</strong>: the "
            "statement is there in that wording.</li>"
        ),
        "MARKETING.PUBLICATION_TIMING": (
            "<li><strong>Review</strong>: the white paper names no publication date, the communication names no "
            "dissemination date, or the communication's date is earlier than the publication date.</li>"
            "<li><strong>Pass</strong>: both dates are read and the communication's date is on or after the "
            "publication date.</li><li><strong>Not run</strong>: no white paper was given.</li>"
        ),
        "MARKETING.REDEMPTION": (
            "<li><strong>Review</strong>: the text does not state a right of redemption at any time (and, for an "
            "e-money token, at par value).</li><li><strong>Pass</strong>: that statement is found in English or "
            "German.</li>"
        ),
    }
    return f'<ul class="plain">{missing}{logic[rule.rule_id]}</ul>'


def _marketing_limitations(rule: Rule) -> list[str]:
    reads = (
        "Reads the whole text of the marketing communication as a reader sees it: the <code>text</code> value of a "
        "JSON file, or the text of a Markdown, text, HTML, XHTML, DOCX or PDF file without what the loader finds a "
        "reader cannot see. It cannot see layout, placement, prominence, images, audio or video, so wording shown "
        "only in an image, a banner or a voice-over is not read."
    )
    specific = {
        "MARKETING.IDENTIFIABLE": (
            "Looks for a label in English or German in the title or the first 40 words: crypto-asset marketing "
            "communication, marketing communication, advertisement, advertising, sponsored, sponsored content, paid "
            "promotion, paid partnership, promotional material, content or communication, Kryptowert-"
            "Marketingmitteilung, Marketingmitteilung, Werbemitteilung, Werbeanzeige, Werbung, Anzeige, gesponsert, "
            "bezahlte Partnerschaft. Whether the communication is clearly identifiable as such depends on its "
            "presentation, which the check cannot see. The title of a file other than JSON is its file name."
        ),
        "MARKETING.MISLEADING_CLAIMS": (
            "Finds the listed claims only, in the English and German wordings shown above, in a draft of either "
            "language. Whether the information is fair, clear and not misleading depends on all of it and on the "
            "white paper, so a pass means only that none of the listed claims was found. A negation right before a "
            "claim, such as \"no guaranteed returns\" or \"not risk-free\", does not count; one further back in the "
            "sentence is not recognised, so \"No investment is risk-free\" goes to review."
        ),
        "MARKETING.CONSISTENCY": (
            "Compares only values it can read: LEIs with valid check digits, nine-character codes of capital "
            "letters and digits such as a DTI, labelled token names, tickers and party names, e-mail addresses, "
            "web hosts, international telephone numbers (+ or 00), calendar dates, percentages and amounts with a "
            "currency code or symbol (EUR, USD, GBP, CHF, USDC, USDT, €, $, £, with million and similar words). A "
            "value counts as found where the white paper contains it anywhere: a web host also inside an e-mail "
            "address, a date in any form the check reads, an amount or a percentage of the same value. An "
            "unlabelled name is not compared. It does not run without a white paper (<code>--whitepaper</code>)."
        ),
        "MARKETING.WHITE_PAPER_AND_CONTACT": (
            "Recognises a sentence that says a white paper has been published, in English or German, a web address "
            "(with a scheme, starting with www. or a host with a path), a telephone number and an e-mail address, "
            "as the contact checks of Annex I Part A point 6 recognise them. It cannot tell whose website, number "
            "or address they are, or whether they work."
        ),
        "MARKETING.NOT_REVIEWED_STATEMENT": (
            "Matches the English and German wording of Art. 7(1)(e) MiCAR only. The draft's language decides "
            "which, so a statement in the other language or in a third one goes to review. Case, line ends and soft "
            "hyphens are ignored. It cannot see whether the statement is clear and prominent. The German second "
            "subparagraph names the “Person, die die Zulassung zum Handel beantragt” and the "
            "“Betreiber der Handelsplattform” without printing a sentence for them; the check accepts "
            "both with or without “des Kryptowerts”. The matcher uses the same reading as "
            "ANNEX_I.NOT_APPROVED_STATEMENT."
        ),
        "MARKETING.PUBLICATION_TIMING": (
            "Reads a labelled publication date of the white paper (Publication date, date of publication, Datum "
            "der Veröffentlichung) or, in a numbered-field draft, field F.10, B.12 or B.9, and a labelled "
            "dissemination date of the communication or a JSON <code>date</code> value. An unlabelled date is "
            "not read as either. Market soundings are not distinguished. It does not run without a white paper."
        ),
        "MARKETING.REDEMPTION": (
            "Looks for listed English and German wording of a right of redemption at any time, and for an "
            "e-money token also \"par value\" or \"Nennwert\". Whether the statement is clear and unambiguous "
            "depends on the whole communication."
        ),
    }
    # rule_page adds UNTESTED_REGIMES["MARKETING"] for the family.
    return [reads, specific[rule.rule_id]]


# Explanations under Art. 8(4) MiCAR (rules/explanation.py, ADR 0013). Every value below is synthetic.
EXPLANATION_VERIFICATION = (
    "Checked on 2026-12-15 against the Official Journal text of Art. 2(4), Art. 3(1), points (5) to (7), and "
    "Art. 8(4) and (5) MiCAR in English and German (OJ L 150, 9.6.2023; CELEX 32023R1114), and against Annex A "
    "to the Joint Guidelines JC/GL/2024/28 in the ESAs' English final report of 10 December 2024 and the German "
    "text JC 2024 28, which apply from 12 May 2025. Amendments and corrigenda were not checked separately."
)
OJ_CHECKED.update(dict.fromkeys(sorted(EXPLANATION_RULE_IDS), EXPLANATION_VERIFICATION))
# What a rule without a minimum length checks for, on its page.
EXPLANATION_ANSWERS = {
    "EXPLANATION.ISSUE_DATE": "a calendar date",
    "EXPLANATION.ISSUER": "an e-mail address and a telephone number",
    "EXPLANATION.CONFIRMATION": "an affirmative answer without a negation",
    "EXPLANATION.PERSONS": "an e-mail address, a telephone number and well-formed LEIs",
    "EXPLANATION.WHITE_PAPER_DATE": "a calendar date",
    "EXPLANATION.MEMBER_STATES": "a Member State",
    "EXPLANATION.APPLICABLE_LAW": "a law or a Member State",
    "EXPLANATION.EXECUTIVE_SUMMARY": "the purported classification",
    "EXPLANATION.OTHER_EXCLUSIONS": "each of points (d) to (j) of Art. 2(4) MiCAR",
    "EXPLANATION.WHITE_PAPER_CONSISTENCY": "the type, the notification date and the LEIs of the white paper",
}
EXPLANATION_CONTACT = "E-mail legal@synthetic-offeror.example, telephone +49 30 0000 0000."
EXPLANATION_ISSUER = f"Synthetic Labs GmbH, Example Street 1, 10115 Berlin, Germany. {EXPLANATION_CONTACT}"
EXPLANATION_PERSONS = (
    f"Synthetic Labs GmbH, offeror, LEI {SYNTHETIC_LEI}, established in Germany, no regulated status. Point of "
    f"contact: legal team. {EXPLANATION_CONTACT}"
)
EXPLANATION_REFERENCE = {
    "type": "other",
    "notification_date": "2026-03-02",
    "text": f"Synthetic white paper. Offeror Synthetic Labs GmbH, LEI {SYNTHETIC_LEI}. Date of notification: "
    "2026-03-02.",
    "party_text": f"Synthetic Labs GmbH, LEI {SYNTHETIC_LEI}",
}
EXPLANATION_ANSWERS_TEXT = {
    "EXPLANATION.CRYPTO_ASSET": (
        "The token is a digital representation of a right: it gives its holder access to compute services that "
        "the offeror provides. It is issued on the Ethereum network, a distributed ledger, on which holders "
        "transfer it between addresses and store it in wallets they control. Part D of the white paper describes "
        "the right and Part H the technology."
    ),
    "EXPLANATION.NOT_EMT": (
        "The token does not purport to maintain a stable value by reference to an official currency. Its price "
        "follows supply and demand, the offeror holds no reserve of funds for it and holders have no claim to "
        "redeem it at par value in euro or any other currency. Part D of the white paper sets out the rights of "
        "holders and states that no redemption right exists."
    ),
    "EXPLANATION.NOT_ART": (
        "The token does not purport to maintain a stable value by reference to another value or right or a "
        "combination of them. No basket of assets, commodity or other crypto-asset backs it, no stabilisation "
        "mechanism exists and the offeror does not manage its supply to hold its price. Part D of the white paper "
        "describes the fixed supply and Part F names the price volatility as a risk."
    ),
    "EXPLANATION.NOT_FINANCIAL_INSTRUMENT": (
        "Sources: Article 4(1), point (15), of Directive 2014/65/EU and Section C of its Annex I. Guidance relied "
        "on: the ESMA Guidelines under Article 2(5) MiCAR. The token is not a transferable security: it carries no "
        "right to profits, no voting right and no claim against the offeror's assets. It is no money-market "
        "instrument, no unit in a collective investment undertaking and no derivative, because its value depends "
        "on no underlying."
    ),
    "EXPLANATION.NOT_DEPOSIT": (
        "Source: Article 2(1), point (3), of Directive 2014/49/EU. The token is not a deposit: the offeror receives "
        "no funds that it must repay, holds no credit balance for holders and is not a credit institution, and the "
        "token carries no claim to repayment at par."
    ),
    "EXPLANATION.NOT_FUNDS": (
        "Source: Article 4, point (25), of Directive (EU) 2015/2366. The token is not funds: it is no banknote or "
        "coin, no scriptural money and no electronic money, because it gives no claim on the offeror for a "
        "monetary amount and is not issued on receipt of funds."
    ),
}
EXPLANATION_EXCLUSIONS_TEXT = (
    "The token is no securitisation position, no insurance product, reinsurance or retrocession contract, no "
    "pension product, no occupational pension scheme, no individual pension product, no pan-European personal "
    "pension product and no social security scheme. It covers no risk and provides no income in retirement."
)


def _explanation(sections: dict[str, str], language: str | None = None) -> dict:
    draft: dict = {"title": "Synthetic explanation", "type": "other"}
    if language:
        draft["language"] = language
    draft["sections"] = sections
    return draft


def _explanation_examples(rule: Rule) -> list[Example]:
    rid = rule.rule_id
    empty = Example(
        "Field absent",
        "missing",
        _explanation({}),
        "The field's label is not found, or the field is empty; the template's own guidance alone counts as empty.",
        kind="explanation",
    )
    placeholder = Example(
        "Placeholder",
        "missing",
        _explanation({rule.section: "TBD"}),
        "A placeholder alone is no answer.",
        kind="explanation",
    )

    def ex(title: str, expected: str, sections: dict[str, str], note: str, language: str | None = None) -> Example:
        return Example(title, expected, _explanation(sections, language), note, kind="explanation")

    if rid in ("EXPLANATION.ISSUE_DATE", "EXPLANATION.WHITE_PAPER_DATE"):
        key = rule.section
        undated = "Shortly before the notification." if key == "issue_date" else "The final version, as notified."
        dated = "2026-02-27" if key == "issue_date" else "The final version, notified on 2 March 2026."
        return [
            empty,
            placeholder,
            ex("No date", "review", {key: undated}, "The answer gives no calendar date."),
            ex("A date", "pass", {key: dated}, "A calendar date in any form the check reads."),
        ]
    if rid == "EXPLANATION.ISSUER":
        return [
            empty,
            ex("Name only", "review", {"issuer": "Synthetic Labs GmbH, Berlin."}, "No e-mail address and no telephone "
               "number."),
            ex("Name and contact details", "pass", {"issuer": EXPLANATION_ISSUER}, "Both contact details are there."),
            ex(
                "Contact details in the point of contact",
                "pass",
                {"issuer": "Synthetic Labs GmbH, Berlin.", "contact": EXPLANATION_CONTACT},
                "Field 3, the point of contact if different, counts with field 2.",
            ),
        ]
    if rid == "EXPLANATION.CONFIRMATION":
        return [
            empty,
            ex("Negated", "review", {"confirmation": "Not confirmed."}, "A negation sends the answer to review."),
            ex("Confirmed", "pass", {"confirmation": "Confirmed."}, "An affirmative answer."),
            ex("German", "pass", {"confirmation": "Bestätigt."}, "The German wording counts too.", language="de"),
        ]
    if rid == "EXPLANATION.PERSONS":
        broken = EXPLANATION_PERSONS.replace(SYNTHETIC_LEI, BROKEN_LEI)
        return [
            empty,
            ex(
                "LEI with wrong check digits",
                "review",
                {"persons": broken},
                "The finding counts the codes that fail ISO 17442 and never quotes them.",
            ),
            ex("Persons and point of contact", "pass", {"persons": EXPLANATION_PERSONS}, "An answer with contact "
               "details and a valid LEI."),
            ex(
                "Answer in the annexed table only",
                "pass",
                {"persons": "Please use the Annex to this template for the provision of this information.",
                 "persons_annex": EXPLANATION_PERSONS},
                "Field 5 keeps the template's pointer to the annexed table, which clean_answer takes out; the table "
                "holds the answer.",
            ),
        ]
    if rid == "EXPLANATION.MEMBER_STATES":
        return [
            empty,
            placeholder,
            ex("No Member State", "review", {"member_states": "Throughout the Union, as the white paper states."},
               "No Member State is named."),
            ex("Named Member States", "pass", {"member_states": "Germany and Austria."}, "Names or codes such as DE."),
        ]
    if rid == "EXPLANATION.APPLICABLE_LAW":
        return [
            empty,
            placeholder,
            ex("No law named", "review", {"applicable_law": "As stated in the white paper."}, "Neither a law nor a "
               "Member State."),
            ex("A law named", "pass", {"applicable_law": "German law."}, "The answer names the law."),
        ]
    if rid == "EXPLANATION.EXECUTIVE_SUMMARY":
        return [
            empty,
            ex(
                "No classification",
                "review",
                {"executive_summary": "The token gives access to compute services."},
                "The summary does not say how the crypto-asset is classified.",
            ),
            ex(
                "Classification stated",
                "pass",
                {"executive_summary": "The token is a crypto-asset other than an asset-referenced token or an e-money "
                 "token, to which Title II of MiCAR applies."},
                "The purported classification is there.",
            ),
        ]
    if rid in EXPLANATION_ANSWERS_TEXT:
        answer = EXPLANATION_ANSWERS_TEXT[rid]
        examples = [
            empty,
            ex("Thin answer", "review", {rule.section: "The token is out of scope."}, "Below the minimum length, and "
               "without the elements the template asks for."),
        ]
        if rid in ("EXPLANATION.NOT_EMT", "EXPLANATION.NOT_ART"):
            examples.append(
                ex(
                    "No cross-reference",
                    "review",
                    {rule.section: re.sub(r" Part D of the white paper.*", "", answer) + " " + FILLER + " " + FILLER},
                    "Long enough and with the elements, but no part, section or field of the white paper is named.",
                )
            )
        examples.append(ex("Full answer", "pass", {rule.section: answer}, "The minimum length and every element."))
        return examples
    if rid == "EXPLANATION.OTHER_EXCLUSIONS":
        return [
            empty,
            ex(
                "Items left out",
                "review",
                {"other_exclusions": "The token is no securitisation position and no insurance product."},
                "The finding names the items of points (f) to (j) that the brief explanation does not address.",
            ),
            ex("Brief explanation", "pass", {"other_exclusions": EXPLANATION_EXCLUSIONS_TEXT}, "Each item is named."),
            ex(
                "Answers under the item labels",
                "pass",
                {
                    "securitisation": "No securitisation position.",
                    "insurance": "No insurance product.",
                    "pension_product": "No pension product.",
                    "occupational_pension": "No occupational pension scheme.",
                    "individual_pension": "No individual pension product.",
                    "pepp": "No pan-European personal pension product.",
                    "social_security": "No social security scheme.",
                },
                "Each item answered under its own label, as the template sets them out.",
            ),
        ]
    # EXPLANATION.WHITE_PAPER_CONSISTENCY
    fields = {"white_paper": "The final version, notified on 2026-03-02.", "persons": EXPLANATION_PERSONS}
    return [
        Example(
            "No white paper given",
            NOT_RUN,
            _explanation(fields),
            "Without --whitepaper the rule gives no finding, and the report says so.",
            kind="explanation",
            shows_reference=True,
        ),
        Example(
            "Nothing to compare",
            "missing",
            _explanation({}),
            "Neither field 6 nor the persons hold an answer.",
            reference_whitepaper=EXPLANATION_REFERENCE,
            kind="explanation",
            shows_reference=True,
        ),
        Example(
            "Another date",
            "review",
            _explanation({**fields, "white_paper": "The final version, notified on 2026-03-09."}),
            "Field 6 gives a date that is not the white paper's notification date.",
            reference_whitepaper=EXPLANATION_REFERENCE,
            kind="explanation",
            shows_reference=True,
        ),
        Example(
            "An ART white paper",
            "review",
            _explanation(fields),
            "The white paper given is drawn up for an asset-referenced token.",
            reference_whitepaper={**EXPLANATION_REFERENCE, "type": "art"},
            kind="explanation",
            shows_reference=True,
        ),
        Example(
            "Consistent",
            "pass",
            _explanation(fields),
            "A Title II white paper, the same notification date and the same LEI.",
            reference_whitepaper=EXPLANATION_REFERENCE,
            kind="explanation",
            shows_reference=True,
        ),
    ]


def _explanation_status_logic(rule: Rule) -> str:
    missing = (
        "<li><strong>Missing</strong>: the field's label is not found, or the field is empty, holds only "
        "placeholder text such as TBD, or holds only the template's own guidance.</li>"
    )
    not_applicable = "<li><strong>Review</strong>: the answer is marked N/A; the template asks for an answer.</li>"
    thin = (
        f"<li><strong>Review</strong>: the answer has fewer than {rule.min_words} words, or it does not address "
        "every element listed below; the finding names the elements it misses.</li>"
        if rule.min_words
        else ""
    )
    logic = {
        "EXPLANATION.ISSUE_DATE": "<li><strong>Review</strong>: the answer gives no calendar date.</li>",
        "EXPLANATION.WHITE_PAPER_DATE": "<li><strong>Review</strong>: the answer gives no calendar date.</li>",
        "EXPLANATION.ISSUER": (
            "<li><strong>Review</strong>: fields 2 and 3 together give no e-mail address or no telephone "
            "number.</li>"
        ),
        "EXPLANATION.CONFIRMATION": (
            "<li><strong>Review</strong>: the answer holds no affirmative word (yes, confirm, confirmed, ja, "
            "bestätigt), or it holds a negation (no, not, nein, nicht, kein).</li>"
        ),
        "EXPLANATION.PERSONS": (
            "<li><strong>Review</strong>: field 5 and the annexed table together give no e-mail address or no "
            "telephone number, or an LEI-like code there is malformed or fails its check digits (ISO 17442). The "
            "finding counts the codes and never quotes them.</li>"
        ),
        "EXPLANATION.MEMBER_STATES": (
            "<li><strong>Review</strong>: the answer names no Member State or EEA state by its English or German "
            "name or its code in capitals, and does not say all Member States.</li>"
        ),
        "EXPLANATION.APPLICABLE_LAW": (
            "<li><strong>Review</strong>: the answer names no law (law, legislation, governed by, Recht, "
            "Rechtsordnung, unterliegt) and no Member State.</li>"
        ),
        "EXPLANATION.EXECUTIVE_SUMMARY": (
            "<li><strong>Review</strong>: the summary does not classify the crypto-asset as one other than an ART "
            "or EMT: \"other than an asset-referenced token\", \"neither an ART nor an EMT\", \"utility token\", "
            "\"Title II\", or the German counterparts.</li>"
        ),
        "EXPLANATION.CRYPTO_ASSET": (
            "<li>Elements: the value or right it represents; the distributed ledger or similar technology; how it "
            "is transferred or stored.</li>"
        ),
        "EXPLANATION.NOT_EMT": (
            "<li>Elements: the official currency; the stable value. The answer must also name a part, section or "
            "field of the white paper, as the template's \"full cross-references\" ask.</li>"
        ),
        "EXPLANATION.NOT_ART": (
            "<li>Elements: the stable value; another value or right, or a combination of them. The answer must also "
            "name a part, section or field of the white paper.</li>"
        ),
        "EXPLANATION.NOT_FINANCIAL_INSTRUMENT": (
            "<li>Elements: the source of the definition (an article, a section of national law or a directive or "
            "regulation by number); the ESMA Guidelines under Art. 2(5) MiCAR; transferable securities; "
            "money-market instruments.</li>"
        ),
        "EXPLANATION.NOT_DEPOSIT": "<li>Elements: the source of the definition; the deposit.</li>",
        "EXPLANATION.NOT_FUNDS": (
            "<li>Elements: the source of the definition; funds (banknotes, coins, scriptural money or electronic "
            "money).</li>"
        ),
        "EXPLANATION.OTHER_EXCLUSIONS": (
            "<li><strong>Review</strong>: an item of Art. 2(4), points (d) to (j), is answered neither under its own "
            "label nor named in the brief explanation, or its own label holds no answer or N/A. The finding names "
            "the items.</li>"
        ),
        "EXPLANATION.WHITE_PAPER_CONSISTENCY": (
            "<li><strong>Review</strong>: the white paper given with <code>--whitepaper</code> is drawn up for an "
            "ART or EMT; field 6 gives no date, the white paper gives no notification date, or the two dates differ; "
            "an LEI of the persons in field 5 or the annexed table does not appear in the white paper; or the white "
            "paper gives an LEI for the offeror or the operator and the explanation gives none. The finding counts "
            "and never quotes.</li><li><strong>Not run</strong>: no white paper was given. The report says so and "
            "lists the rule under <code>not_run</code>.</li>"
        ),
    }
    if rule.rule_id == "EXPLANATION.WHITE_PAPER_CONSISTENCY":
        missing = "<li><strong>Missing</strong>: neither field 6 nor field 5 or the annexed table holds an answer.</li>"
        not_applicable = ""
    if rule.rule_id == "EXPLANATION.OTHER_EXCLUSIONS":
        missing = (
            "<li><strong>Missing</strong>: neither the brief explanation nor any item label holds an answer.</li>"
        )
        not_applicable = ""
    passed = "<li><strong>Pass</strong>: none of the above.</li>"
    if rule.rule_id == "EXPLANATION.WHITE_PAPER_CONSISTENCY":
        passed = (
            "<li><strong>Pass</strong>: a white paper for a crypto-asset other than an ART or EMT, the same "
            "notification date, and every LEI of the persons in it.</li>"
        )
    return f'<ul class="plain">{missing}{not_applicable}{thin}{logic[rule.rule_id]}{passed}</ul>'


def _explanation_limitations(rule: Rule) -> list[str]:
    reads = (
        "Reads the explanation as its loader gives it: the <code>sections</code> of a JSON file, or the text of a "
        "Markdown, text, HTML, XHTML, DOCX or PDF file split into the fields of Annex A to the Joint Guidelines "
        "JC/GL/2024/28 by their labels at the start of a line, in English or German. The template's own guidance, "
        "notes and column headings are taken out of every answer first, also where a PDF breaks a word at a line "
        "end or a page header interrupts a sentence. A field under a heading of the drafter's own wording is not "
        "found and counts as missing, and an extraction note names it. Text converted with its table columns side "
        "by side can leave fragments of the template in an answer; they send a field to review, never to a pass."
    )
    specific = {
        "EXPLANATION.ISSUE_DATE": "Looks for a calendar date. It does not test whether the date is plausible.",
        "EXPLANATION.WHITE_PAPER_DATE": (
            "Looks for a calendar date. EXPLANATION.WHITE_PAPER_CONSISTENCY compares it with the white paper given."
        ),
        "EXPLANATION.ISSUER": (
            "Recognises the shape of an e-mail address and of a telephone number, as the contact checks of Annex I "
            "Part A point 6 do. It does not check the name or the address the template also asks for."
        ),
        "EXPLANATION.CONFIRMATION": (
            "Reads words, not meaning: a negation anywhere in the answer sends it to review, so \"Yes, and not for "
            "any other purpose\" goes to review."
        ),
        "EXPLANATION.PERSONS": (
            "Does not check the name, the regulated status or the Member State of establishment that the annexed "
            "table asks for, and does not compare names with the white paper. LEIs are checked offline on their "
            "characters; no registry is queried."
        ),
        "EXPLANATION.MEMBER_STATES": "Does not compare the Member States with those the white paper names.",
        "EXPLANATION.APPLICABLE_LAW": "Does not compare the law with the one the white paper names.",
        "EXPLANATION.EXECUTIVE_SUMMARY": (
            "Finds the listed wordings of the classification only. It does not test the key points the summary "
            "highlights."
        ),
        "EXPLANATION.OTHER_EXCLUSIONS": (
            "Finds the name of each product type. A sentence that names a type without denying it still counts, "
            "so whether the brief explanation confirms each point stays the reviewer's call."
        ),
        "EXPLANATION.WHITE_PAPER_CONSISTENCY": (
            "Compares the regime, the notification date and LEIs with valid check digits only. It does not compare "
            "names, Member States, the applicable law or the description of the crypto-asset, and it does not check "
            "that a copy of the white paper is attached. It does not run without a white paper "
            "(<code>--whitepaper</code>)."
        ),
    }
    detail = (
        "Looks for the words of each element and counts length; it reads wording, never the legal analysis. A pass "
        "means the answer names the elements, not that the classification is right. The ESMA Guidelines under "
        "Art. 2(5) MiCAR and the standardised test of the Joint Guidelines are not applied."
    )
    # rule_page adds UNTESTED_REGIMES["EXPLANATION"] for the family.
    return [reads, specific.get(rule.rule_id, detail)]


def _shown_draft(example: Example) -> str:
    """The draft as an example shows it: JSON, or the numbered fields of an XHTML draft, one per line; for a
    marketing communication also the text of the white paper given with it, and for an explanation what the
    consistency check reads of it."""
    if example.kind == "explanation":
        shown = json.dumps(example.draft, indent=2, ensure_ascii=False)
        if not example.shows_reference:
            return shown
        if example.reference_whitepaper is None:
            return shown + "\n\nNo white paper given (no --whitepaper)."
        given = example.reference_whitepaper
        return (
            shown + "\n\nWhite paper given with --whitepaper: type " + given["type"] + ", notification date "
            + given["notification_date"] + ", text: " + given["text"]
        )
    if "text" in example.draft:
        shown = json.dumps(example.draft, indent=2, ensure_ascii=False)
        if example.reference is None:
            return shown + "\n\nNo white paper given (no --whitepaper)."
        return shown + "\n\nWhite paper given with --whitepaper, as its text reads:\n" + example.reference
    if not example.fields:
        return json.dumps(example.draft, indent=2, ensure_ascii=False)
    table = TABLE_NUMBERS[WhitepaperType(example.draft["type"])]
    lines = [f"Numbered-field XHTML draft (Table {table}), as the loader reads its fields:"]
    lines += [f"{number} | {label} | {answer}" for number, label, answer in example.fields]
    if example.facts is not None:
        lines += ["", "Tagged facts of the table, as the loader reads them:"] if example.facts else ["", "No tagged fact."]
        lines += [_fact_line(fact) for fact in example.facts]
    return "\n".join(lines)


def _fact_line(fact: tag_text.TaggedFact) -> str:
    scale = f", @scale {fact.scale}" if fact.scale else ""
    where = "hidden" if fact.hidden else f"shows: {fact.shown}"
    return f"mica:{fact.concept} | field {fact.field} | {fact.kind}{scale} | value {fact.value} | {where}"


def lint_example(rule: Rule, example: Example) -> str:
    findings = Linter((rule,)).lint(example_whitepaper(rule, example))
    # A field-level rule gives no finding on a draft without field numbers (linter.runs_on), and
    # MARKETING.CONSISTENCY, MARKETING.PUBLICATION_TIMING and EXPLANATION.WHITE_PAPER_CONSISTENCY none
    # without a white paper.
    return findings[0].status if findings else NOT_RUN


def example_whitepaper(rule: Rule, example: Example) -> Whitepaper:
    """The draft or marketing communication of an example, as its loader would give it."""
    draft = example.draft
    if rule.rule_id in EXPLANATION_RULE_IDS:
        # The keys load_explanation sets (whitepaper.py); a JSON explanation cannot set them. Its sections pass
        # through clean_answer, as the JSON loader passes them.
        metadata = {"document_kind": "explanation"}
        if "language" in draft:
            metadata["language"] = draft["language"]
        if example.reference_whitepaper is not None:
            metadata["reference_whitepaper"] = example.reference_whitepaper
        return Whitepaper(
            title=draft["title"],
            type=WhitepaperType.OTHER,
            sections={key: clean_answer(text) for key, text in draft["sections"].items()},
            metadata=metadata,
        )
    if rule.rule_id in MARKETING_RULE_IDS:
        # The keys load_marketing_communication sets (whitepaper.py); a JSON communication cannot set them.
        from micar_linter.marketing_checks import publication_dates_in

        metadata: dict = {"document_kind": "marketing_communication"}
        if example.reference is not None:
            metadata["reference_text"] = example.reference
            metadata["reference_publication_dates"] = tuple(
                day.isoformat() for day in publication_dates_in(example.reference)
            )
        if "language" in draft:
            metadata["language"] = draft["language"]
        return Whitepaper(
            title=draft["title"],
            type=WhitepaperType(draft.get("type", "other")),
            sections={MARKETING_SECTION: draft["text"]},
            metadata=metadata,
        )
    # The same filter as the JSON loader: a draft cannot set the reserved keys.
    metadata = {
        k: v
        for k, v in draft.items()
        if k not in ("title", "type", "sections") and k not in _RESERVED_METADATA_KEYS
    }
    metadata["ixbrl_validated"] = False
    if example.fields:
        # The keys the XHTML loader sets for a numbered-field draft (whitepaper.py).
        metadata["numbered_fields"] = {number: answer for number, _, answer in example.fields}
        metadata["numbered_field_labels"] = {number: label for number, label, _ in example.fields}
    if example.facts is not None:
        # The key the XHTML loader sets with the facts of a numbered-field draft (whitepaper.py).
        metadata["tagged_facts"] = example.facts
    return Whitepaper(
        title=draft["title"],
        type=WhitepaperType(draft["type"]),
        sections=dict(draft["sections"]),
        metadata=metadata,
    )


def _e(text: object) -> str:
    return html.escape(str(text), quote=True)


def _page(title: str, description: str, body: str, *, root: str = "../") -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{_e(description)}">
<title>{_e(title)}</title>
<link rel="stylesheet" href="{root}assets/site.css">
</head>
<body>
<a class="skip-link" href="#main">Skip to content</a>
<header class="site-header">
  <a class="brand" href="{root}"><span class="brand-mark" aria-hidden="true">M</span><span>MiCAR <strong>Whitepaper Linter</strong></span></a>
  <nav aria-label="Site"><a href="{root}">Overview</a><a href="{root}rules/">Rules</a><a href="{root}playground/">Playground</a><a href="{REPO}">Source</a></nav>
</header>
<main id="main">
{body}
</main>
<footer><span>MiCAR Whitepaper Linter {_e(__version__)} · MIT licence · First-pass screening, not legal advice.</span><span>Generated from the rule set by <code>scripts/build_rule_docs.py</code>.</span></footer>
</body>
</html>
"""


def _status_badge(status: str) -> str:
    if status == NOT_RUN:
        return '<span class="badge neutral">Not run</span>'
    return f'<span class="badge {status}">{_e(status.capitalize())}</span>'


def _terms(terms: tuple[str, ...], patterns: tuple[str, ...] = ()) -> str:
    shown = [f"<code>{_e(t)}</code>" for t in terms]
    shown += [f"<code>{_e(name)}</code> (pattern <code>{_e(pattern)}</code>)" for name, pattern in _named(patterns)]
    return ", ".join(shown) if shown else "none"


# The status logic that the rules whose Pass the text pypdf could not read may overturn add
# (linter.unread_pages_finding).
UNREAD_PAGES_STATUS = (
    "<li><strong>Review in place of a Pass</strong>: the draft is a PDF of which pypdf could not read all the "
    "text, because it read no text of a page or left out a form XObject on one. An extraction note names those "
    "pages, and so does the finding, which quotes no text of the draft. That text may hold what this check looks "
    "for, so the check does not pass on the text that was read.</li>"
)
UNREAD_PAGES_LIMITATION = (
    "On a PDF, the check reads only the text pypdf can read. Where pypdf reads no text of a page or leaves out a "
    "form XObject, the check reports Review in place of a Pass and cannot tell what that text holds, so those "
    "pages need checking in the PDF itself."
)

# The rules that read a section which the numbered fields of a PDF fill (pdf_fields.py, ADR 0017).
PDF_FIELDS_LIMITATION = (
    "The sections of a PDF that prints the template's field numbers are read by them, of any other PDF by its "
    "headings. A PDF has no table cells, so words of one cell can stand in the next field, and an answer whose "
    "number and field name the reader does not find can be missing from its section. Compare a finding, and a Pass, "
    "with the PDF itself."
)


def _reads_pdf_fields(rule: Rule) -> bool:
    if rule.rule_id in CONTACT_POINT_RULE_IDS or rule.rule_id == "ITS.NOTIFICATION_DATE_FORMAT":
        return True
    own_reading = {
        *LEI_RULES,
        *FUTURE_VALUE_RULE_IDS,
        *ABSOLUTE_CLAIMS_RULE_IDS,
        *TEMPLATE_RULES,
        *POINT_RULE_IDS,
        "COMMON.IXBRL_TAGGING",
    }
    return rule.rule_id not in own_reading | {*MARKETING_RULE_IDS, *EXPLANATION_RULE_IDS}


def status_logic(rule: Rule) -> str:
    logic = _status_logic(rule)
    if rule.rule_id in UNREAD_PAGES_RULE_IDS:
        if not logic.endswith("</ul>"):
            raise SystemExit(f"{rule.rule_id}: its status logic does not end with a list")
        logic = logic[: -len("</ul>")] + UNREAD_PAGES_STATUS + "</ul>"
    return logic


def _status_logic(rule: Rule) -> str:
    if rule.rule_id in MARKETING_RULE_IDS:
        return _marketing_status_logic(rule)
    if rule.rule_id in EXPLANATION_RULE_IDS:
        return _explanation_status_logic(rule)
    if rule.rule_id in POINT_RULE_IDS:
        return _point_status_logic(rule)
    if rule.rule_id in TEMPLATE_RULES:
        return _template_status_logic(rule)
    if rule.rule_id == "COMMON.IXBRL_TAGGING":
        return (
            '<ul class="plain"><li><strong>Missing</strong>: the draft is JSON, DOCX, PDF or Markdown, or a saved '
            "iXBRL viewer page. A viewer page packs the white paper into a script; the content checks read the "
            "unpacked text, and the viewer's rendering is not the XHTML document itself.</li>"
            "<li><strong>Review</strong>: the draft is any other XHTML file. The check validates XML well-formedness, "
            "the Inline XBRL 1.1 namespace, closed ESMA MiCA Taxonomy 2025 concept membership and table entry points "
            "(226 Table 2, 204 Table 3, 136 Table 4 concepts; rejects <code>mica_all.xsd</code> and abstract "
            "concepts), and offline ESMA Reporting Manual v1.0 rules (entity identifiers and schemes, ISO 17442 LEI "
            "check digits, whole-day periods, no <code>xbrli:segment</code>, typed-only <code>xbrli:scenario</code> "
            "and no explicit dimensions, <code>decimals</code> without <code>precision</code>, inconsistent numeric "
            "and non-numeric duplicates across <code>ix:continuation</code>, <code>@escape</code> matching "
            "<code>textBlockItemType</code>, assigned or inherited <code>xml:lang</code> on text facts and that every tagged text fact is given in the report's language, "
            "<code>ix:hidden</code> non-nil rules and <code>-ix-hidden</code> links, no <code>&lt;base&gt;</code> "
            "or <code>xml:base</code>, no scripts or executable handlers, inline <code>&lt;svg&gt;</code>, embedded "
            "<code>data:</code> image MIME types and magic bytes plus local referenced image file extensions and SVG content, no <code>@target</code>, no external CSS, and no "
            "inline <code>display:none</code> on visible facts). It always appends that Formula 1.0 tag completeness "
            "was not checked. Facts in an ESMA MiCA namespace with another release date are named as an unknown "
            "version. A numeric fact whose <code>@scale</code> or <code>@decimals</code> is beyond 1000 in absolute "
            "value, or whose value is too large to compute, is named and left out of the duplicate comparison, and "
            "so is a non-numeric fact whose <code>continuedAt</code> chain reaches an <code>ix:continuation</code> "
            "that an earlier fact's chain already continues. The "
            "table checks run under a regime that was stated or that the draft declares in its type field. Where "
            "the regime was read from the wording alone, they run under the table whose entry point the "
            "<code>link:schemaRef</code> names, and an issue names a disagreement between the two.</li>"
            "<li><strong>Pass</strong>: never. This is a fail-closed format gate.</li></ul>"
            "<p>Sources of the ESMA checks, read on 2026-12-03 in English: the MiCA Taxonomy 2025 package "
            "(<code>mica_taxonomy_2025.zip</code>, v1.0.0, publicationDate 2025-03-31) at "
            '<a href="https://www.esma.europa.eu/sites/default/files/2025-08/mica_taxonomy_2025.zip">'
            "https://www.esma.europa.eu/sites/default/files/2025-08/mica_taxonomy_2025.zip</a>, SHA-256 "
            "<code>19921398b16cb2521f808965e5d058be8f68591c8f9d77d24eb9df2c14aae033</code>, whose concepts, types "
            "and table membership the check's vocabulary equals; the MiCA White Paper Reporting Manual v1.0 "
            "(ESMA65-55014868-14829, July 2025) at "
            '<a href="https://www.esma.europa.eu/sites/default/files/2025-08/mica_taxonomy_reporting_manual_v1.0.pdf">'
            "https://www.esma.europa.eu/sites/default/files/2025-08/mica_taxonomy_reporting_manual_v1.0.pdf</a>, "
            "whose Guidance numbers and violation codes the issues cite; and the MiCA XBRL Taxonomy documentation "
            "v1.0 (ESMA65-955014868-14829, July 2025) at "
            '<a href="https://www.esma.europa.eu/sites/default/files/2025-08/mica_taxonomy_2025_documentation_v1.0.pdf">'
            "https://www.esma.europa.eu/sites/default/files/2025-08/mica_taxonomy_2025_documentation_v1.0.pdf</a>, "
            "whose section 3.5.1 dates each taxonomy release in its namespace. ESMA's document page "
            '<a href="https://www.esma.europa.eu/document/mica-taxonomy-2025">'
            "https://www.esma.europa.eu/document/mica-taxonomy-2025</a> linked the three files that day. The check "
            "was first built on 2026-11-27 against the package and the manual of these names and versions.</p>"
        )
    if rule.rule_id in ABSOLUTE_CLAIMS_RULE_IDS:
        return (
            '<ul class="plain"><li><strong>Missing</strong>: no section of the draft holds text other than a '
            "placeholder such as TBD, so there is nothing to search.</li>"
            "<li><strong>Review</strong>: a section, or for a document file the text outside the sections, uses "
            "one of the listed wordings: no risk, complete safety, a guaranteed return, approval by an authority, "
            "a state guarantee, or full insurance, in English or German. A negation in the same sentence stops "
            "the match. The finding names each wording and where it was found, never the draft text.</li>"
            "<li><strong>Pass</strong>: none of the listed wordings was found outside a negation. A pass is not "
            "a finding that the white paper is fair, clear and not misleading.</li></ul>"
        )
    if rule.rule_id in FUTURE_VALUE_RULE_IDS:
        statement = "Art. 6(5)" if rule.rule_id == "ANNEX_I.FUTURE_VALUE" else "Art. 19(4)"
        return (
            '<ul class="plain"><li><strong>Missing</strong>: no section of the draft holds text other than a '
            "placeholder such as TBD, so there is nothing to search.</li>"
            "<li><strong>Review</strong>: a section, or for a PDF, DOCX, Markdown, XHTML or HTML file the text "
            "outside the sections (headings, tables, headers and footers, text in no section), uses one of the "
            "wordings shown above as sent to review, in English or German, whichever language the draft is in: a "
            "firm statement that the price or value will rise, a price target, forecast or projection, a value "
            "that is guaranteed or cannot be lost, or a multiple return. Prices that the offer or another market "
            "sets (offer, issue, subscription, energy prices) and the value of the reserve are not read as the "
            "value of the crypto-asset. A match does not count where a negation earlier in its sentence governs "
            "it (“there is no guarantee that”, “it cannot be assured that”, “es kann nicht garantiert werden, "
            "dass”, a sentence that calls the matter uncertain), nor, where “that”, “whether”, “dass” or “ob” "
            "opens its clause, where such a negation follows in the sentence. The finding names each wording and "
            "where it was found: a section by its key where a rule of the regime reads that key, “a section that "
            "no rule reads” otherwise, or the text outside the sections. It never quotes the draft text.</li>"
            "<li><strong>Pass</strong>: none of the above. A pass means that none of the listed wordings was found "
            f"outside a negation, nothing more. Hedged wording (“may increase”) and the statement of {statement} "
            "are not matched.</li></ul>"
        )
    if rule.rule_id == "COMMON.LEI_CHECK_DIGITS":
        return (
            '<ul class="plain"><li><strong>Missing</strong>: no section that reads LEIs on its own (below) holds an '
            "LEI-shaped code (18 upper-case letters or digits and two check digits) as written, and no section "
            "<code>issuer</code>, <code>offeror</code> or <code>trading_platform_operator</code> has text other than "
            "a placeholder. A malformed code, or an LEI-shaped code elsewhere that fails its check digits (below), "
            "is named in the finding but does not change this status.</li>"
            "<li><strong>Review</strong>: an LEI-shaped code that is read fails the ISO/IEC 7064 MOD 97-10 check "
            "digits; an LEI-like code that is read is malformed; or no section that reads LEIs on its own holds an "
            "LEI-shaped code as written while a party section has text, since point 5 allows another identifier required "
            "pursuant to applicable national law in place of the LEI. A section reads LEIs on its own if it is "
            "<code>issuer</code>, <code>offeror</code> or <code>trading_platform_operator</code>, names an LEI label "
            "(LEI or LEIs, legal entity identifier or ID, Rechtsträgerkennung, in any case, also split by hyphens, "
            "dashes or line ends) or holds an LEI-shaped code with a letter. A draft with such a section, or whose "
            "file text names a label or holds such a code, is read in all its text: every section and, for a PDF, "
            "DOCX, Markdown, XHTML or HTML file, the text outside the sections (headings, tables, text boxes, "
            "headers and footers, text in no section). A DOCX, PDF, XHTML or HTML file that holds text a reader "
            "cannot see is also read as a reader sees it, without that text (see the limitations), and a code "
            "that this reading alone finds malformed or with failing check digits is named as standing in the text "
            "as a reader sees it. Each text is read as written and, where markup or a "
            "character reference changes it, as a Markdown or HTML renderer shows it (comments, tags, emphasis, "
            "code and link markup removed, <code>&amp;nbsp;</code> and other references replaced by their "
            "characters). There every LEI-shaped code, a 20-digit number included, has its check digits checked, "
            "and every LEI-like code counts, wherever it stands: one run of 16 to 24 letters and digits of any "
            "script that holds a digit or is in ASCII capitals, or a longer run with a digit that a glued LEI (up to "
            "28 characters) or a glued word explains; groups joined by one to three spaces, hyphens, dashes or line "
            "ends, with at most one hyphen or dash and one line end between two groups, and by any number of "
            "invisible characters (zero-width spaces, bidirectional marks and other format characters), that "
            "together hold at least 16 and hold a digit or all have one length; or two pieces with letters and "
            "digits of a code that a table cell wraps from a line that names an LEI label, or the line before one, "
            "onto the next line. A word of letters only with a lower-case letter or a letter outside ASCII joins "
            "only beside a group of its length with a digit. An LEI-like code is malformed unless it is one run "
            "that is LEI-shaped as written. So a code is malformed if it has 16 to 19 or 21 to 24 characters, is in "
            "lower case, has a letter where a check digit belongs or a character outside ASCII, is glued to LEI or "
            "to a word, is split into groups, or is wrapped in a table cell.</li>"
            "<li><strong>Pass</strong>: a section that reads LEIs on its own holds an LEI-shaped code as written, "
            "every LEI-shaped code that is read, as written or as shown, has valid check digits and no LEI-like code "
            "is malformed. No registry is asked.</li></ul>"
        )
    if rule.rule_id == "COMMON.LEI_CONSISTENCY":
        return (
            '<ul class="plain"><li><strong>Missing</strong>: no section <code>issuer</code>, <code>offeror</code> or '
            "<code>trading_platform_operator</code> has text other than a placeholder.</li>"
            "<li><strong>Review</strong>: a party section has text but no party section carries an LEI with valid "
            "check digits, since point 5 allows another identifier required pursuant to applicable national law "
            "in place of the LEI; a valid LEI in another "
            "section appears in no party section; or the <code>issuer</code> section names more than one valid "
            "LEI. An LEI that the draft gives for a person other than the parties counts for neither: the "
            "crypto-asset service provider in charge of the placing (field E.31 of Table 2, C.22 of Table 3), a "
            "custodian of the reserve assets (G.8 of Table 3), or a person other than the issuer who offers the "
            "token, seeks its admission to trading or draws up the white paper (AA.1 and AA.3 of Table 3, A.27 of "
            "Table 4). The field label, or the sentence that holds the code, names that role before it.</li>"
            "<li><strong>Pass</strong>: none of the above. Codes with invalid check digits are reported by "
            '<a href="COMMON.LEI_CHECK_DIGITS.html">COMMON.LEI_CHECK_DIGITS</a>, not here.</li></ul>'
        )
    if rule.rule_id in CONTACT_POINT_RULE_IDS:
        return _contact_status_logic(rule)
    if rule.rule_id in ANSWER_CHECKS:
        missing = (
            f'<ul class="plain"><li><strong>Missing</strong>: section <code>{_e(rule.section)}</code> is absent '
            "or empty, holds only placeholder text such as TBD or TBC, or opens with the starter template's "
            "<code>REPLACE:</code> note.</li>"
        )
        if rule.rule_id == "COMMON.NOTIFICATION_LEAD_TIME":
            return (
                missing + "<li><strong>Review</strong>: no publication date was found, the publication date is "
                "earlier than the notification date, or the weekday count is below the minimum or inside the "
                "review margin (20 to 24 weekdays, or 7 to 9 for a Title II modification).</li>"
                "<li><strong>Pass</strong>: the weekday count is above that margin. Public holidays are not "
                "deducted. A pass is not a finding that the statutory period was kept.</li></ul>"
            )
        if rule.rule_id == "COMMON.NOTIFICATION_DATE":
            return (
                missing + "<li><strong>Review</strong>: the section names no calendar date, that is no day, month "
                "and four-digit year that exist together. A month with its year, a two-digit year and an "
                "impossible date such as 31.02.2026 count as no date.</li>"
                "<li><strong>Pass</strong>: the section names such a date, however short the section. It may read "
                "<code>2026-03-02</code>, <code>02.03.2026</code> or <code>2/3/2026</code>, or write the month in "
                "English or German, as in <code>2 March 2026</code>, <code>March 2, 2026</code> or "
                "<code>2. März 2026</code>. A pass means a date was found, nothing more.</li></ul>"
            )
        names = ", ".join(f"{english} ({german})" for english, german in EU_LANGUAGES)
        return (
            missing + "<li><strong>Review</strong>: the section names none of the 24 official languages of the "
            "EU.</li><li><strong>Pass</strong>: the section names at least one of them by its English or German "
            f"name, however short the section: {_e(names)}. Slovene counts as well. English names count as "
            "written or in capitals. German names count in any case, also inflected or with "
            "<code>-sprachig</code>: <code>in deutscher Sprache</code>, <code>englischsprachig</code>. A pass "
            "means a language name was found, nothing more.</li></ul>"
        )
    if rule.rule_id == "ANNEX_II.G.DEPOSIT_FLOOR_REVIEW":
        return (
            '<ul class="plain"><li><strong>Review</strong>: a characterisation flag '
            "(<code>references_official_currency</code>, <code>art_significant</code>, "
            "<code>article_45_7b_required_by_authority</code>) is missing or not a boolean; the draft states the "
            "token references no official currency; or a percentage is found in the section.</li>"
            "<li><strong>Missing</strong>: the flags determine a candidate floor and the section states no "
            "percentage.</li><li><strong>Pass</strong>: never. Draft flags are assertions pending lawyer "
            "confirmation, not trusted facts.</li></ul>"
        )
    missing = (
        f"<li><strong>Missing</strong>: section <code>{_e(rule.section)}</code> is absent or empty, holds only "
        "placeholder text such as TBD or TBC, or opens with the starter template's <code>REPLACE:</code> "
        "note.</li>"
    )
    if rule.rule_id in NOT_APPROVED_STATEMENT_RULE_IDS:
        emt = rule.rule_id.startswith("ANNEX_III.")
        roles = "“offeror”, “person seeking admission to trading” or “operator of the trading platform”"
        clause = "“of the crypto-asset is solely responsible”"
        roles_de = (
            "“Anbieter des Kryptowerts”, “Person, die die Zulassung des Kryptowerts zum Handel beantragt,” or "
            "“Betreiber der Handelsplattform des Kryptowerts”"
        )
        clause_de = "“trägt die alleinige Verantwortung”"
        return (
            f'<ul class="plain">{missing}'
            "<li><strong>Review</strong>: the section holds only a yes or no value; a listed term of the draft's "
            "language does not appear (the English terms for an English draft, the German terms for a German one)"
            + (
                ""
                if emt
                else f"; or the person is not the one the statement names: in an English draft, {clause} appears "
                f"without {roles} directly before it, as where the statement names the issuer or puts the offeror's "
                "name in between (“The offeror, Example AG, of the crypto-asset”); in a German draft, "
                f"{clause_de} appears without {roles_de} directly before it"
            )
            + ".</li><li><strong>Pass</strong>: the draft holds both listed terms of its language"
            + (
                ""
                if emt
                else f", and somewhere in the section {roles} comes directly before {clause} (in German, {roles_de} "
                f"before {clause_de}). Another person named elsewhere in the section is not checked"
            )
            + ". Matching ignores case and reads any run of spaces and line breaks as one space. A compound broken "
            "after its hyphen at a line end keeps the hyphen, so “crypto-” and “asset” on two lines match "
            "“crypto-asset”; a word split only for the line break (“Mem-”, “ber”) does not match and goes to "
            "review. "
            + CHARACTERS_READ
            + " Placement on the first page is not checked.</li></ul>"
        )
    groups = [variant for variant, _ in variants(rule.rule_id)]
    minimum = (
        f"{rule.min_words} words"
        if len({variant.min_words for variant in groups}) == 1
        else "the minimum number of words listed above for the draft's regime"
    )
    terms = (
        "a listed term"
        if len(
            {
                (v.required_terms, v.required_terms_de, v.required_patterns, v.required_patterns_de)
                for v in groups
            }
        )
        == 1
        else "a term listed for the draft's regime"
    )
    review = f"the section has fewer than {minimum}, or {terms} does not appear"
    match = (
        "case-insensitive substring match, with any run of spaces and line breaks read as one space, a "
        "word broken after its hyphen at a line end joined, soft hyphens and zero-width characters left out, "
        "the hyphens U+2010 and U+2011 read as “-” and a letter with a combining mark read as one letter"
    )
    if any(re.search("[äöüß]", term) for v in groups for term in v.required_terms_de):
        match += "; in a German draft, ä, ö, ü and ß in a listed German term also match ae, oe, ue and ss"
    if any(_named(v.required_patterns) or _named(v.required_patterns_de) for v in groups):
        match += "; a term shown with a pattern counts only where the pattern matches, so that a look-alike word does not stand in for it"
    parts = [
        missing,
        f"<li><strong>Review</strong>: {review} ({match}).</li>",
    ]
    unnamed = [pattern for pattern in rule.required_patterns if not re.compile(pattern).groupindex]
    unnamed += [pattern for pattern in rule.prohibited_patterns if not re.compile(pattern).groupindex]
    if unnamed:
        parts.append(
            "<li>Review also follows when a required pattern is absent or a prohibited pattern matches.</li>"
        )
    if any(_named(v.prohibited_patterns) or _named(v.prohibited_patterns_de) for v in groups):
        parts.append(
            "<li>Review also follows when the section uses one of the wordings shown above as sent to review, "
            "each of which turns a required statement around, such as a text saying that the crypto-asset "
            "cannot lose its value. The finding names the wording, not the draft text.</li>"
        )
    parts.append(
        (
            "<li>The predefined warning of Art. 6(7), Art. 19(6) and Art. 51(6), second subparagraph, does not "
            "count toward the minimum. A numbered-field XHTML draft leaves out field 07 of Table 2 (I.04 of Table 3, "
            "I.05 of Table 4) with its label, and any draft leaves out the warning's sentences where they appear in "
            "the template's English or German wording. The finding then gives the words besides the warning.</li>"
            "<li>Review also follows when a point of that warning, (a) to (d), is not found in the template's "
            "English or German wording, whichever language the draft is in; the finding names the points not found. "
            "The patterns also take the Regulation's own openings (“the summary should be read”, “the crypto-asset "
            "white paper does not constitute”) where the template says “this”. A numbered-field XHTML draft is read "
            "by field 07 of Table 2 (I.04 of Table 3, I.05 of Table 4) alone: a field that is empty, absent or holds "
            "only a placeholder such as TBD counts as absent, and the finding names it.</li>"
            "<li>For an asset-referenced or e-money token, Review also follows when no sentence names redemption "
            "(“redemption”, “redeem”, “Rücktausch”) together with “at any time” or “at all times” (“jederzeit”), the "
            "statement of Art. 19(6) and Art. 51(6), third subparagraph, and for an e-money token when par value "
            "(“par value”, “at par”, “Nennwert”) is not named in the text read. A numbered-field XHTML draft is read "
            "by field I.06 of Table 3 or I.07 of Table 4 alone, with the same rule for an empty or placeholder "
            "field. Other crypto-assets are not asked for a redemption statement.</li>"
            if rule.rule_id == "COMMON.SUMMARY"
            else ""
        )
        + "<li>In a numbered-field XHTML draft, Review also follows when a field of the section holds only a "
        "placeholder such as TBD; the finding names the field by its number and, in English, by the template's "
        "name where the linter has one for that field.</li>"
    )
    if rule.rule_id == "ANNEX_II.I":
        parts.append(
            "<li>Review also follows when the section mentions par value anywhere: the word “par” (as in “at "
            "par”, “par value” or “at-par”), “face value”, “nominal value”, “nominal amount”, “nominal price” or "
            "“at nominal”, or a form of “Nennwert”, “Nennbetrag”, “Nominalwert”, “Nominalbetrag”, “nominaler "
            "Wert”, “nomineller Wert”, “zum Nominale”, “pari”, “Pariwert”, “Parikurs” or “Parirücktausch”, in "
            "drafts of either language and ignoring case. A soft hyphen, a zero-width character or a hyphen at a "
            "line end inside the word does not hide it. Only uses that never mean par value do not count: “par” "
            "for a paragraph next to an article number (“Art. 39 par. 2”, “par. 2 of Art. 39”), “on par” or “on a "
            "par”, “par for the course”, “par excellence”, “sub-par”, “pari passu”, “rank at par”, “at par "
            "with each other” or “with one another”, and “at nominal” before “cost”, “fee” or “charge”. The "
            "issue says that redemption at par value is the e-money "
            "token rule of Art. 49(4) MiCAR and that an ART issuer redeems by paying funds, other than electronic "
            "money, equivalent to the market value of the referenced assets, or by delivering those assets "
            "(Art. 39(2) MiCAR), and asks the reviewer to check whether the section ties the token's redemption "
            "to par value.</li>"
        )
    parts.append(
        "<li><strong>Pass</strong>: none of the above. A pass means the check matched, nothing more.</li>"
    )
    return '<ul class="plain">' + "".join(parts) + "</ul>"


def _contact_fields(rule: Rule) -> tuple[str, str, str, str]:
    """The three template fields of a point rule and the words that name them with their table."""
    regime = regimes_by_rule()[rule.rule_id][0]
    phone, email, days = CONTACT_FIELDS[regime]
    return phone, email, days, f"fields {phone}, {email} and {days} of Table {POINT_TABLES[regime]}"


def _contact_status_logic(rule: Rule) -> str:
    phone, email, days, fields = _contact_fields(rule)
    section = f"<code>{_e(rule.section)}</code>"
    return (
        f'<ul class="plain"><li><strong>Missing</strong>: in a numbered-field XHTML draft, {fields} are each '
        f"empty, absent or hold only placeholder text such as TBD; in any other draft, section {section} is absent "
        "or empty, holds only placeholder text, or opens with the starter template's <code>REPLACE:</code> "
        "note.</li>"
        "<li><strong>Review</strong>: in a numbered-field XHTML draft, one of those fields is empty or absent, holds "
        "only a placeholder, is marked not applicable, with or without a reason after the mark, which the template "
        "does not provide for, or gives no "
        f"telephone number ({phone}), no e-mail address ({email}) or no number of days ({days}). In any other "
        f"draft, section {section} gives no telephone number, no e-mail address or no period in days. The finding "
        "names each missing item, and in a numbered-field draft each field by its number and, in English, the "
        "template's name.</li>"
        "<li>A telephone number counts with its country code (<code>+49 ...</code>, <code>0049 ...</code>), with "
        "its area code and its digits in groups (<code>069 1234 5678</code>, <code>(069) 1234-5678</code>), or "
        f"with at least six digits after a label such as Tel., Phone or Telefon; field {phone} is such a label. A "
        "fax number and a date do not count. An e-mail address counts as name, @ and domain. A period counts as a "
        "number of days, in digits or as an English or German word up to thirty (<code>5 business days</code>, "
        "<code>fünf Werktage</code>), or as a number after the template's label (<code>Response time (Days): "
        f"5</code>, <code>Reaktionszeit (Tage): 5</code>). In field {days} a number counts alone, in digits or as "
        "an English word from two to thirty or a German word from zwei to zwanzig or dreißig, unless the field "
        "names hours, weeks, months or years.</li>"
        "<li><strong>Pass</strong>: all three items are found. A pass means the three shapes were found, nothing "
        "more.</li></ul>"
    )


def rule_page(rule: Rule, regimes: list[WhitepaperType]) -> str:
    family = rule.rule_id.split(".")[0]
    groups = variants(rule.rule_id)
    if len(groups) > 1 and rule.rule_id not in VARIANT_NOTES:
        raise SystemExit(f"{rule.rule_id}: its settings differ by regime; add an entry to VARIANT_NOTES")

    def by_regime(render: Callable[[Rule], str]) -> str:
        rendered = [(render(variant), found) for variant, found in groups]
        if len({text for text, _ in rendered}) == 1:
            return rendered[0][0]
        return "; ".join(f"{text} ({_annexes(found)})" for text, found in rendered)

    variant_note = f"<p>{_e(VARIANT_NOTES[rule.rule_id])}</p>" if len(groups) > 1 else ""
    prohibited = ""
    if any(variant.prohibited_patterns or variant.prohibited_patterns_de for variant, _ in groups):
        prohibited = (
            "<dt>Wording sent to review (English)</dt>"
            f"<dd>{by_regime(lambda r: _terms((), r.prohibited_patterns))}</dd>\n"
            '<dt>Wording sent to review (German)</dt><dd lang="de">'
            f"{by_regime(lambda r: _terms((), r.prohibited_patterns_de))}</dd>\n"
        )
    citation_en = citations.to_english(rule.citation)
    sources = "".join(
        f'<li><a href="{_e(url)}">{_e(url)}</a></li>' for url in citations.source_urls(rule.citation)
    )
    limitations = [
        (
            "Reads no section. It checks the file format, so adding a section to a draft cannot change its status."
            if rule.rule_id in FORMAT_GATE
            else "Reads every section of the draft; findings are anchored to the "
            f"<code>{ALL_SECTION_RULES[rule.rule_id]}</code> section."
            if rule.rule_id in ALL_SECTION_RULES
            else f"Reads one section key, <code>{_e(rule.section)}</code>, and in a numbered-field XHTML draft only "
            f"{_contact_fields(rule)[3]}. Text elsewhere in the draft is not considered."
            if rule.rule_id in CONTACT_POINT_RULE_IDS
            else f"Reads one section key, <code>{_e(rule.section)}</code>. Text elsewhere in the draft is not considered."
        ),
        (
            "Reads draft metadata and percentages only. It does not test accuracy or decide whether a floor is met."
            if rule.rule_id == "ANNEX_II.G.DEPOSIT_FLOOR_REVIEW"
            else "Checks file format, ESMA MiCA Taxonomy 2025 vocabulary and table entry points and offline ESMA "
            "Reporting Manual v1.0 rules, not Formula 1.0 tag completeness. Of the facts inside "
            "<code>ix:hidden</code>, only text blocks (<code>textBlockItemType</code>) are reported as eligible for "
            "transformation. Guidance 2.3.1 of the Reporting Manual admits a fact to <code>ix:hidden</code> only "
            "where the Transformation Rules Registry has no rule for it, and the registry has not been read for "
            "this check, so a hidden date, boolean or other fact that a transformation rule covers is not "
            "reported. Referenced image extensions are checked only for relative local files inside the draft's "
            "directory; remote URLs are never fetched and missing image files are ignored."
            if rule.rule_id == "COMMON.IXBRL_TAGGING"
            else "Works offline on the characters of each code. It does not confirm that an LEI is registered, "
            "current or held by the entity the draft names."
            if rule.rule_id in LEI_RULES
            else "Matches the listed English and German wordings only. An assertion on the future value worded "
            "otherwise, in a third language, or spread over two sentences passes; whether a sentence that is "
            "found asserts the future value of the crypto-asset, and not, for example, of another asset, stays "
            "the reviewer's call. A negation is recognised only by its words before the match in the same "
            "sentence, or after it where “that”, “whether”, “dass” or “ob” opens the clause, so “the price will "
            "rise, but this is not guaranteed” passes, and a negation that governs another part of the sentence "
            "also stops a match. An abbreviation with a full stop, such as “Art. 6”, ends the sentence for this "
            "reading. The rule has not yet been run against a real white paper."
            if rule.rule_id in FUTURE_VALUE_RULE_IDS
            else "Finds the listed absolute claims only. Art. 6(2), Art. 19(2) and Art. 51(2) MiCAR require the "
            "information to be fair, clear and not misleading and list no forbidden phrases. Future-value "
            "wording is left to ANNEX_I.FUTURE_VALUE and ANNEX_II.FUTURE_VALUE. A pass means only that none of "
            "the listed wordings was found."
            if rule.rule_id in ABSOLUTE_CLAIMS_RULE_IDS
            else "Matches the English and German wording only. The draft's language decides which, so a statement "
            "in the other of the two, or in a third language, goes to review. It cannot see whether the statement is on the "
            "first page, and it does not check that the person it names is the one responsible for the white paper."
            if rule.rule_id in NOT_APPROVED_STATEMENT_RULE_IDS
            else "Looks for a calendar date only. It does not confirm that the date is the date of notification "
            "or that it is plausible, and it does not check the table of contents that the same provisions "
            "require. Since 23 December 2025 the template of Implementing Regulation (EU) 2024/2984 has the "
            "date reported as YYYY-MM-DD; the check accepts the other formats above as well and does not test that "
            "form. <code>ITS.NOTIFICATION_DATE_FORMAT</code> does."
            if rule.rule_id == "COMMON.NOTIFICATION_DATE"
            else "Looks for a language name only. The cited paragraphs require the white paper to be drawn up in "
            "an official language of the home Member State or in a language customary in the sphere of "
            "international finance, and likewise for a host Member State where the crypto-asset is also "
            "offered. They do not require the white paper to name its language; since 23 December 2025 the "
            "template of Implementing Regulation (EU) 2024/2984 asks for it (field F.12 of Table 2, B.14 of "
            "Table 3, B.11 of Table 4). The check cannot tell which language the white paper is drawn up in, "
            "or whether that language meets the requirement. Language codes such as EN and names in other "
            "languages, such as français, do not count."
            if rule.rule_id == "COMMON.LANGUAGE"
            else "Recognises the shape of each item. It cannot tell whose number or address it is or whether it "
            "works, so in any draft but numbered-field XHTML every telephone number, e-mail address and period in days in "
            "the section counts, a management body member's too, and the period need not be the response time. A "
            "number without its country code, a grouped area code or a label, an e-mail address written with (at) "
            "and a period in hours or weeks do not count."
            if rule.rule_id in CONTACT_POINT_RULE_IDS
            else "Matches words and counts length. It does not test accuracy, consistency with other sections or "
            "the point-level items of the cited Part."
        ),
        "Status and severity are fixed by the rule. A draft cannot waive or downgrade them.",
    ]
    if rule.rule_id in TEMPLATE_RULES:
        limitations = [*_template_limitations(rule), limitations[-1]]
    if rule.rule_id in POINT_RULE_IDS:
        limitations = [*_point_limitations(rule), limitations[-1]]
    if rule.rule_id in MARKETING_RULE_IDS:
        limitations = [*_marketing_limitations(rule), limitations[-1]]
    if rule.rule_id in EXPLANATION_RULE_IDS:
        limitations = [*_explanation_limitations(rule), limitations[-1]]
    if _reads_pdf_fields(rule):
        limitations.append(PDF_FIELDS_LIMITATION)
    if rule.rule_id in UNTESTED_RULES:
        limitations.append(UNTESTED_RULES[rule.rule_id])
    elif family in UNTESTED_REGIMES:
        limitations.append(UNTESTED_REGIMES[family])
    if rule.rule_id == "COMMON.LEI_CHECK_DIGITS":
        limitations.append(
            "Does not recognise the other identifiers that point 5 allows in place of the LEI, so a draft "
            "without any LEI goes to review once a party section has text. Once the draft gives one LEI, a "
            "party section without an LEI of its own does not change the result."
        )
        limitations.append(
            "Reads the sections and, for a document file, the text its loader extracts. Text the loaders do not "
            "extract is not seen: in a DOCX, footnotes, endnotes, comments, deleted text as Word writes it "
            "(<code>w:delText</code>), field codes and text in "
            "charts, SmartArt or images; in a PDF, text that is not extracted (images, scans, annotations, form "
            "fields); in XHTML or HTML, the head, scripts, styles and attribute values, and CDATA sections, which "
            "the HTML parser drops (a code inside <code>&lt;![CDATA[…]]&gt;</code>, or the part of a code inside one, "
            "is not read); in a JSON draft, anything outside its sections, such as the title. An entity that an XHTML "
            "or HTML document declares in its own DTD is not expanded, so a code given through one is not read. "
            "In an XHTML or HTML file the contexts and units of Inline XBRL 1.1 (the <code>ix:resources</code> "
            "element, under any prefix bound to that namespace) are left out of both readings, and a line break "
            "stands in their place: read as text, their period dates and unit codes ran together into codes that "
            "were named as malformed LEIs. <a href=\"COMMON.IXBRL_TAGGING.html\">COMMON.IXBRL_TAGGING</a> checks "
            "the LEI of each context's entity identifier under Reporting Manual Guidance 2.1.1. Where that rule "
            "does not check the identifier (in a saved iXBRL viewer page or a file that is not well-formed XML, "
            "where it reads no context, and for an identifier with a scheme other than ISO 17442), no rule "
            "checks it. "
            "A DOCX, PDF, XHTML or HTML file is read twice: with all its text, hidden text included, and as a reader "
            "sees it, without the text that the loader finds a reader cannot see. A code that is malformed or fails "
            "its check digits in either reading keeps the rule from passing, so hidden text that the second reading "
            "leaves out cannot complete a code the document shows malformed, split it into groups that are no "
            "LEI-like code (but see below for a separator under 1 pt), or glue it to other text. Hidden text that "
            "still takes up its room on the page (a DOCX "
            "run laid out white or under 1 pt, all hidden PDF text, XHTML or HTML text that "
            "<code>visibility</code> hides) leaves a gap where it stands, so it cannot join two groups the page "
            "shows apart into one code either; text left out of the page (<code>w:vanish</code>, deleted or "
            "moved-away text, the other XHTML and HTML hiding) leaves none. Where the second reading fails for "
            "any reason, it is dropped and the file is read as without it. The second reading leaves out exactly "
            "this: in a DOCX, "
            "text "
            "inside a tracked deletion (<code>w:del</code>) or moved away under tracked changes "
            "(<code>w:moveFrom</code>), and a run, with everything in it such as a text box, that is hidden "
            "(<code>w:vanish</code>), set in a font under 1 pt (<code>w:sz</code>) or with its characters "
            "scaled to under 1 pt wide (<code>w:sz</code> times the character scale <code>w:w</code>; 10 pt "
            "where no size is set), or white or nearly white (<code>w:color</code>, each colour channel at "
            "least 95 %) with no background behind it. A background is a highlight other than none and white "
            "(<code>w:highlight</code>), run shading, or the shading of the table cell the run stands in (the "
            "cell's own <code>w:shd</code>, else its table style's; only where neither sets one, that of the cell "
            "around a nested table, so a nested cell's own shading counts even where it is white or has no fill): "
            "the fill of clear or patterned shading (<code>w:shd</code>) or the colour of solid "
            "shading, in which automatic stands for black; nil, no fill and white or nearly white are none. A "
            "theme colour (<code>w:themeColor</code>, <code>w:themeFill</code>) is taken from the document's "
            "theme with its tint or shade (without a theme, light 1 is white and dark 1 black). Each property "
            "counts as set on the run, else in its character style, else in its paragraph's style, else in "
            "the run properties of its table's style, else in the document defaults (with the default "
            "paragraph and table styles, and the styles each is based on); the table style counts after the "
            "paragraph style as well, and the run is hidden if either order hides it. <code>w:vanish</code> "
            "set in any of these styles hides the run unless the run sets it off itself. A paragraph whose "
            "mark is deleted, moved away or set to <code>w:vanish</code> runs on into the next one. What "
            "stays joins as Word shows it with every tracked change accepted, so a code split between a run "
            "and a content control, a tracked insertion, a field result or a smart tag reads as one, in every "
            "paragraph, table, header, footer and section. In a PDF, text drawn in text render mode 3 or 7; "
            "text whose render mode paints only in white or nearly white (a colour set with <code>g</code>, "
            "<code>rg</code> or <code>k</code>, their stroke forms, or <code>sc</code> and <code>scn</code> "
            "in a device colour space, or in a space that the <code>/ColorSpace</code> resources name for "
            "one, an ICC-based space by its number of components or a calibrated grey or RGB space; each grey "
            "or RGB component at least 0.95, each CMYK one at most 0.05); text whose glyphs are under 1 pt "
            "high or wide on the page (its size, for the width times the horizontal scaling <code>Tz</code>, "
            "scaled by the text matrix, the current transformation matrix and any form XObject's matrix, the "
            "height measured across the baseline); and text in marked content tagged <code>/OC</code> or in a "
            "form XObject with an <code>/OC</code> entry whose optional content (layer) the document's "
            "default configuration turns off (by its <code>/OFF</code> array, or its <code>/BaseState "
            "/OFF</code> without its <code>/ON</code> array, and for a membership dictionary by its "
            "visibility expression or its policy). The state is saved before every form XObject and restored after "
            "it, so nothing the form's content sets outlasts the form, also where its matrix does not hold six "
            "numbers (which leaves the matrix as it was). An operator whose operands this reading cannot read "
            "leaves the reading as it was. Where pypdf cannot read an operand itself, it reads no text of the page, "
            "or, where the operand is in a form XObject (its content or its dictionary), no text of that form; "
            "pypdf 6.21.4 caps a number token at 64 bytes and reads it in chunks of 16, 32 and then 64 bytes, so "
            "this holds for every number token of 48 or more bytes (digits, sign and decimal point), every number "
            "too large for a float among them, whatever the operator, unless the stream ends soon after it. A page "
            "pypdf reads no text of is left out of every reading, the section open before it ends there, and an "
            "extraction note names the page; a page on which pypdf leaves out a form is named in an extraction note "
            "as partly read. A number pypdf cannot read in the structure of the document (the catalog, the page "
            "tree, or the dictionary of a page with the resources written into it) still stops the reading of the "
            "file. "
            "In XHTML or HTML, <code>&lt;noscript&gt;</code> and the content of "
            "<code>&lt;iframe&gt;</code>, <code>&lt;canvas&gt;</code>, <code>&lt;object&gt;</code>, "
            "<code>&lt;video&gt;</code>, <code>&lt;audio&gt;</code> and <code>&lt;embed&gt;</code>; inside an "
            "<code>&lt;svg&gt;</code>, the elements a drawing does not render where they stand "
            "(<code>&lt;desc&gt;</code>, <code>&lt;title&gt;</code>, <code>&lt;metadata&gt;</code>, "
            "<code>&lt;defs&gt;</code>, <code>&lt;symbol&gt;</code>, <code>&lt;clipPath&gt;</code>, "
            "<code>&lt;mask&gt;</code>, <code>&lt;pattern&gt;</code>, <code>&lt;marker&gt;</code>, the "
            "gradients, <code>&lt;filter&gt;</code>, <code>&lt;style&gt;</code>, "
            "<code>&lt;script&gt;</code>); an element that its <code>style</code> attribute sets to "
            "<code>display:none</code>, or, inside an <code>&lt;svg&gt;</code>, whose <code>display</code> "
            "attribute is none where that <code>style</code> attribute sets no display; where neither sets a "
            "display, an element with the <code>hidden</code> attribute (other than "
            "<code>until-found</code>), one that the browser's own style sheet hides (<code>&lt;area&gt;</code>, <code>&lt;base&gt;</code>, "
            "<code>&lt;basefont&gt;</code>, <code>&lt;datalist&gt;</code>, <code>&lt;link&gt;</code>, "
            "<code>&lt;meta&gt;</code>, <code>&lt;noembed&gt;</code>, <code>&lt;noframes&gt;</code>, "
            "<code>&lt;param&gt;</code>, <code>&lt;rp&gt;</code>, <code>&lt;title&gt;</code>) and a "
            "<code>&lt;dialog&gt;</code> without the <code>open</code> attribute, each with all its content; "
            "all but the first <code>&lt;summary&gt;</code> of a <code>&lt;details&gt;</code> without the "
            "<code>open</code> attribute; the content of an element set to "
            "<code>content-visibility:hidden</code>, or with <code>hidden=\"until-found\"</code> where its "
            "<code>style</code> attribute sets no <code>content-visibility</code>; and the text of an "
            "element set to <code>visibility:hidden</code> or <code>collapse</code> (inside an "
            "<code>&lt;svg&gt;</code> also by its <code>visibility</code> attribute, where the <code>style</code> "
            "attribute sets none), or inside one without "
            "<code>visibility:visible</code> of its own, which counts as a space because it keeps its place. "
            "The <code>style</code> attribute is read as CSS reads it, comments, strings and escapes "
            "included: a declaration with an invalid value is dropped, and so is one whose value uses a function "
            "such as <code>var()</code>, which CSS applies; the last valid one counts and one "
            "marked <code>!important</code> wins over those without the mark. Hidden text that is not told "
            "apart is still read as if shown, so a fragment there can complete a code the document shows "
            "malformed, or split it into groups that are no LEI-like code, and the rule passes unless "
            "something else keeps it from passing. Among it: in a DOCX, text in a font of 1 pt or more whose "
            "characters are 1 pt wide or more, in the colour of a coloured background (such as black on black "
            "shading), hidden by conditional table formatting (<code>w:tblStylePr</code>), condensed by its "
            "character spacing, raised or lowered out of view, in a complex-script run whose size "
            "(<code>w:szCs</code>) is tiny, a run with <code>w:specVanish</code>, a <code>w:t</code> in the code "
            "of a complex field, behind an image or a shape or off the page; in a PDF, text in a "
            "font of 1 pt or more (also where an <code>ExtGState</code> sets it under 1 pt), under other content (such as a white filled rectangle), outside the "
            "clipping path or off the page, transparent text, text in a pattern, white text in another colour "
            "space (Lab, separation, DeviceN, indexed), and optional content that only another configuration "
            "or the usage settings turn off; in XHTML or HTML, text that a style sheet hides (a "
            "<code>&lt;style&gt;</code> element or linked CSS, through a class or any other selector), text "
            "that other properties hide (opacity, colour, font size, position, clipping, transforms), a "
            "<code>display</code> or <code>visibility</code> given through <code>var()</code>, SVG "
            "text without fill or with a zero opacity, the options of a <code>&lt;select&gt;</code> other "
            "than the one it shows, MathML annotations and text that scripts hide. A group shown with fewer "
            "than 16 characters is no LEI-like code (below), so hidden text that completes such a group, or "
            "that hides every other character of a valid code, leaves the second reading no code to name. "
            "Text the second reading leaves out that a reader does see, and a gap that hidden text taking next "
            "to no room leaves inside a valid code, can only add a review, which fails safe. Among them: in a "
            "DOCX, white text on paragraph or table shading, on shading that conditional table formatting "
            "sets, or on a coloured page, image or shape, white text on patterned run shading whose fill is "
            "white or automatic but whose pattern colour darkens it, white text in a nested table cell whose "
            "own shading sets no fill inside a shaded cell, a run whose paragraph style and character style "
            "both set <code>w:vanish</code>, which Word shows, a run that its table style hides in only one of "
            "the two orders tried, where Word uses the other, a complex-script run under 1 pt by "
            "<code>w:sz</code> but not by <code>w:szCs</code>, by which Word sizes it, and a run under 1 pt "
            "inside a valid code; in a PDF, white text on a coloured background and glyphs under 1 pt wide inside "
            "a valid code; in XHTML or HTML, an element that a style sheet shows although the "
            "<code>hidden</code> attribute, the browser's own style sheet or a closed "
            "<code>&lt;dialog&gt;</code> hides it, fallback content that a browser shows (an "
            "<code>&lt;object&gt;</code> whose resource cannot be shown, a <code>&lt;noscript&gt;</code> or "
            "<code>&lt;canvas&gt;</code> where scripts are off), and SVG text in <code>&lt;defs&gt;</code> that "
            "a <code>&lt;use&gt;</code> element draws. Inside a malformed code, such a gap can instead hide the "
            "code: a separator under 1 pt (a DOCX run in a font under 1 pt, PDF glyphs under 1 pt), which the page "
            "shows no gap for, can split it into groups that are no LEI-like code, such as a word of letters only "
            "beside a group of another length (a <code>/</code> in a half-point font after <code>hwupkr</code> in "
            "<code>hwupkr0mpou8fgxbt394</code>), so no reading names the code and the rule passes, as in 1.2.1. The "
            "section "
            "text of a DOCX holds only the runs and hyperlinks that stand directly in a paragraph of the body, so "
            "it leaves out text in a tracked insertion or at a move's new place (<code>w:moveTo</code>), a content "
            "control, a field result (<code>w:fldSimple</code>), a smart tag, custom XML or a text box. A valid code "
            "that such text completes with four "
            "characters or fewer reads as malformed in the section text, and the rule goes to review, which fails "
            "safe; with five or more, what stays in the section text is no LEI-like code and the rule passes. That "
            "holds in a section the draft's regime drops too: the loader drops the sections of the other regimes (an ART "
            "draft its EMT, crypto-asset and first-page statement sections, an EMT draft its ART and crypto-asset sections, "
            "any other draft its ART and EMT sections, whether the regime is inferred or given with <code>--type</code>) but "
            "keeps the text of each for the rule, as the section text reads it, so a code that a dropped section shows "
            "malformed goes to review whatever the regime (a code there never counts as found), and the second reading "
            "covers a dropped section as it covers the rest of the file. A "
            "malformed code that is no LEI-like code in the text as written or as shown is not seen either: one run of fewer than 16 letters and digits, or of more than 24 (28 for one "
            "with a digit after a glued LEI) that no glued word explains, as when a code has lost or gained five or "
            "more characters or has digits glued to it; groups that together hold fewer than 16; a run of letters "
            "only with a lower-case letter or a letter outside ASCII, which reads as a word; groups split by any "
            "other character, such as a full stop, a slash, a comma, a bullet or an underscore that a renderer "
            "shows, by more than three characters other than invisible ones, or by two hyphens or dashes or two "
            "line ends (a blank line); a code split into groups where such a word stands beside no group of its "
            "length with a digit; groups in ASCII capitals without a digit and of different lengths; or a code that "
            "a table cell wraps where a piece holds no letter or no digit or is split into groups, where neither "
            "line names an LEI label (as in a PDF party table whose LEI label stands only in its header row, above the "
            "row in which the code wraps), where other lines stand between its pieces, or where the code wraps over "
            "more than two lines. Markup inside text that a "
            "renderer does not show, such as an HTML comment or a link target, is read as written only. Every "
            "LEI-like code in a draft that reads LEIs counts, wherever it stands, so an IBAN, a long number in "
            "groups, a placeholder such as XXXXXXXXXXXXXXXXXXXX, a reference number of 16 to 24 letters and "
            "digits, an address or a heading in capitals with a digit in it, a word of 16 to 24 ASCII capitals in "
            "a heading or in text, numbers in neighbouring table cells that join, two codes with letters and "
            "digits on a line that names an LEI label and the next line, or a valid LEI glued to LEI or to a word "
            "or split into groups (also by markup, as written) gives Review too, which fails safe. A code that the "
            "file text and a section quote with different neighbours is named twice, and once more where the file's text "
            "as a reader sees it quotes it with other neighbours."
        )
    if rule.rule_id == "COMMON.LEI_CONSISTENCY":
        limitations.append(
            "Does not recognise the other identifiers that point 5 allows in place of the LEI, so a draft "
            "whose party sections carry no valid LEI goes to review. Once one party section carries a valid "
            "LEI, another party section without an LEI does not change the result."
        )
        limitations.append(
            "Knows a person other than the parties only from the words before the code in its sentence or "
            "field label (CASP, crypto-asset service provider, custodian, other than the issuer, other persons "
            "drawing up, and the German Kryptowerte-Dienstleistungen, Verwahrer, nicht mit dem Emittenten "
            "identisch). A role named in an earlier sentence does not carry over: in \"The custodian is Example "
            "Bank AG. Its LEI is ...\" the code is still compared with the party sections."
        )
    if rule.rule_id in CONTACT_POINT_RULE_IDS:
        limitations.append(
            "A numbered-field XHTML draft is read by the template's field numbers. Contact details in another field "
            "do not count, so a draft that numbers these fields otherwise goes to review, or is reported missing "
            "where the fields with the template's numbers are each absent, empty or hold only a placeholder."
        )
    if rule.rule_id == "COMMON.SUMMARY":
        limitations.append(
            "Recognises the warning only in the template's English or German wording, with the Regulation's own "
            "openings. A warning in other words counts toward the 80 words and goes to review, as does a point "
            "split across sentences. The check cannot see whether the summary follows the statement of the "
            "management body, as the cited paragraphs require."
        )
        limitations.append(
            "Reads the redemption statement from one sentence that names redemption and “at any time” (for an "
            "e-money token, par value anywhere in the text read). The conditions for redemption, which the same "
            "sentence of the Regulation requires the summary to state, are not checked, and nor is whether the "
            "statement is true. In a numbered-field XHTML draft a warning or redemption statement outside its "
            "template field is not seen."
        )
    if rule.rule_id == "COMMON.MANAGEMENT_STATEMENT":
        limitations.append(
            "Looks for the listed words. It does not check that the statement denies an omission, that the "
            "management body confirms to the best of its knowledge, or that the Title of MiCAR named is the one for "
            "the token. In a numbered-field draft, <code>ITS.PREDEFINED_TEXT</code> compares field 03 of Table 2, or "
            "field I.03 of Tables 3 and 4, with the template's English and German wording."
        )
        limitations.append(
            "For e-money tokens Art. 51(5) MiCAR also has the management body confirm that the information is "
            "complete (“vollständig”). The template of Implementing Regulation (EU) 2024/2984 leaves that word out, "
            "so the check does not ask for it."
        )
    if rule.rule_id == "COMMON.RISK_WARNING":
        limitations.append(
            "Recognises a statement turned around only in the wordings shown above, in English and German. A "
            "contradiction worded otherwise still passes, and so does one in another section."
        )
    if rule.rule_id in NOT_APPROVED_STATEMENT_RULE_IDS:
        emt = rule.rule_id.startswith("ANNEX_III.")
        field = "I.02" if emt else "02"
        limitations.append(
            "PDF, DOCX, Markdown and heading-based XHTML drafts fill the section from a heading such as “Statement "
            f"in accordance with Article {'51' if emt else '6'}(3)” or “Erklärung gemäß Artikel {'51' if emt else '6'} "
            f"Absatz 3”, the English and German labels of field {field} of Table {'4' if emt else '2'} of "
            "Implementing Regulation (EU) 2024/2984, where the label is set as one (a Markdown “#” heading, an XHTML "
            "h1 to h6 or bold label, a DOCX heading or bold or capitals label, a PDF heading or field line), or, "
            "without one, from a line or paragraph that opens with the statement's first words in English or "
            "German, also where they wrap onto the next lines. Text after the statement in its last line "
            "or paragraph, such as the management body's statement written in the same paragraph, stays in this "
            f"section and is missing from its own. Numbered-field XHTML, and a PDF that prints the template's field "
            f"numbers, fill it from field {field}. Table cells are not read in DOCX, nor "
            "in heading-based XHTML where the text sits directly in a td or th element rather than in a p, div, li "
            "or bold element inside it, so a statement kept only there is reported missing."
        )
        limitations.append(
            (
                "A German statement passes only in the words of Art. 51 Abs. 3 MiCAR, which field I.02 of Table 4 "
                "prints unchanged."
                if emt
                else "A German statement passes only with a responsibility sentence that field 02 of Table 2 prints. "
                "Art. 6 Abs. 3 UAbs. 2 MiCAR names the “Person, die die Zulassung zum Handel beantragt” but prints no "
                "German sentence for it, so a sentence in those words, without “des Kryptowerts”, goes to review, as "
                "does any other German wording."
            )
            + f" In a numbered-field draft, <code>ITS.PREDEFINED_TEXT</code> compares field {field} with the "
            "template's English and German wording."
        )
    if rule.rule_id == "ANNEX_II.I":
        limitations.append(
            "The note on par value reads the words alone. It also follows where par value "
            "describes the reserve of assets, issuance or the cover of the reserve, where the section says that "
            "the token is not redeemed at par, and in idioms such as “take at face value”; the reviewer decides "
            "whether the token's redemption depends on par value. Other words for the same basis, such as "
            "“1:1”, “dollar for dollar” or “at parity”, are not found. Text that the loader does not put into "
            "the redemption section is not read: a heading, a table in a DOCX draft, and text in a table cell "
            "of a heading-based XHTML draft unless a p, li or bold element, or a div with no div or p child, "
            "holds it, in the cell or around the table."
        )
    if rule.rule_id in UNREAD_PAGES_RULE_IDS:
        limitations.append(UNREAD_PAGES_LIMITATION)
    if rule.rule_id in NEVER_PASS:
        limitations.append(
            "This rule never reports Pass. A sign-off file (<code>--signoff</code>, ADR 0010) can acknowledge its "
            "open finding for one version of the file, so that neither <code>--strict</code> nor "
            "<code>--fail-on</code> (ADR 0016) counts it; the finding stays open."
        )
    example_html = []
    for variant, found in groups:
        suffix = f" ({_annexes(found)})" if len(groups) > 1 else ""
        for example in examples(variant, found[0]):
            title = example.title + suffix
            actual = lint_example(variant, example)
            if actual != example.expected:
                raise SystemExit(
                    f"{rule.rule_id}: example '{title}' gives {actual}, page states {example.expected}"
                )
            example_html.append(
                f'<div class="example"><div class="example-head">{_status_badge(example.expected)}'
                f'<strong>{_e(title)}</strong></div><p class="small muted">{_e(example.note)}</p>'
                f"<pre><code>{_e(_shown_draft(example))}</code></pre></div>"
            )
    body = f"""<p class="eyebrow">Rule · {_e(rule.severity.label)}</p>
<h1>{_e(rule.rule_id)}</h1>
<p class="lede">{_e(rule.label)}</p>
<div class="panel"><dl class="facts">
<dt>Citation</dt><dd>{_e(citation_en)}</dd>
<dt>Canonical form</dt><dd lang="de">{_e(rule.citation)}</dd>
<dt>Runs for</dt><dd>{_e(MARKETING_NAME if rule.rule_id in MARKETING_RULE_IDS else EXPLANATION_NAME if rule.rule_id in EXPLANATION_RULE_IDS else "; ".join(REGIME_NAMES[r] for r in regimes))}</dd>
<dt>Severity if open</dt><dd>{_e(rule.severity.label)}</dd>
<dt>Section key</dt><dd>{"none: checks the file format" if rule.rule_id in FORMAT_GATE else f"all sections; anchored to <code>{ALL_SECTION_RULES[rule.rule_id]}</code>" if rule.rule_id in ALL_SECTION_RULES else by_regime(lambda r: f"<code>{_e(r.section)}</code>")}</dd>
<dt>Minimum words</dt><dd>{f"none: checks for {MARKETING_ANSWERS[rule.rule_id]}" if rule.rule_id in MARKETING_ANSWERS else f"none: checks for {EXPLANATION_ANSWERS[rule.rule_id]}" if rule.rule_id in EXPLANATION_ANSWERS else f"none: checks for {ANSWER_CHECKS[rule.rule_id]}" if rule.rule_id in ANSWER_CHECKS else f"none: checks for {TEMPLATE_ANSWERS[rule.rule_id]}" if rule.rule_id in TEMPLATE_RULES else "none: checks whether the template fields that carry the point hold an answer" if rule.rule_id in POINT_RULE_IDS else by_regime(lambda r: str(r.min_words))}</dd>
<dt>Listed terms (English)</dt><dd>{by_regime(lambda r: _terms(r.required_terms, r.required_patterns))}</dd>
<dt>Listed terms (German)</dt><dd lang="de">{by_regime(lambda r: _terms(r.required_terms_de, r.required_patterns_de))}</dd>
{prohibited}<dt>Package version</dt><dd>{_e(__version__)}, built from source that may include unreleased changes</dd>
<dt>Source</dt><dd>{source_links(rule)}</dd>
</dl></div>
<h2>How the status is set</h2>
{status_logic(rule)}{variant_note}
<h2>Legal basis</h2>
<p>{_e(citation_en)}</p>
<ul class="plain">{sources}</ul>
<p class="callout">{_e(LEI_VERIFICATION_NOTE if rule.rule_id in LEI_RULES else verification_note(rule.rule_id))}</p>
{_qa_section(qa_references.qa_for_rule(rule.rule_id))}<h2>Synthetic examples</h2>
<p class="small muted">Each example is linted when this page is generated. The build fails if a result differs.</p>
{"".join(example_html)}
<h2>Limitations</h2>
<ul class="plain">{"".join(f"<li>{item}</li>" for item in limitations)}</ul>
<p class="small muted">Disagree with this rule, or missing one? <a href="{REPO}/issues/new?template=rule-proposal.yml">Propose a rule change</a>.</p>
"""
    return _page(f"{rule.rule_id}: MiCAR Whitepaper Linter rule", f"{rule.label}. {citation_en}.", body)


def source_links(rule: Rule) -> str:
    """The module that defines the rule; for a point rule also the module that maps its fields."""
    if rule.rule_id in POINT_RULE_IDS:
        return (
            f'<a href="{REPO}/blob/main/src/micar_linter/rules/points.py">rules/points.py</a> and '
            f'<a href="{REPO}/blob/main/src/micar_linter/point_fields.py">point_fields.py</a>'
        )
    if rule.rule_id == "COMMON.IXBRL_TAGGING":
        return (
            f'<a href="{REPO}/blob/main/src/micar_linter/rules/common.py">rules/common.py</a>, '
            f'<a href="{REPO}/blob/main/src/micar_linter/ixbrl.py">ixbrl.py</a> and '
            f'<a href="{REPO}/blob/main/src/micar_linter/mica_taxonomy.py">mica_taxonomy.py</a>'
        )
    if rule.rule_id == "ITS.CROSS_FIELD_CONSISTENCY":
        return (
            f'<a href="{REPO}/blob/main/src/micar_linter/rules/templates.py">rules/templates.py</a> and '
            f'<a href="{REPO}/blob/main/src/micar_linter/consistency.py">consistency.py</a>'
        )
    if rule.rule_id == "RTS.CLASSIFICATION_DATA":
        return (
            f'<a href="{REPO}/blob/main/src/micar_linter/rules/templates.py">rules/templates.py</a> and '
            f'<a href="{REPO}/blob/main/src/micar_linter/classification_data.py">classification_data.py</a>'
        )
    if rule.rule_id == "ITS.TAG_TEXT_CONSISTENCY":
        return (
            f'<a href="{REPO}/blob/main/src/micar_linter/rules/templates.py">rules/templates.py</a>, '
            f'<a href="{REPO}/blob/main/src/micar_linter/tag_text.py">tag_text.py</a>, '
            f'<a href="{REPO}/blob/main/src/micar_linter/tagged_facts.py">tagged_facts.py</a> and '
            f'<a href="{REPO}/blob/main/src/micar_linter/mica_taxonomy.py">mica_taxonomy.py</a>'
        )
    module = SOURCE_MODULES[rule.rule_id.split(".")[0]]
    return f'<a href="{REPO}/blob/main/src/micar_linter/rules/{module}">rules/{module}</a>'


QA_NOTE = (
    f"Read on {qa_references.CHECKED_ON} on the Q&A pages of ESMA and the EBA. The link points the reviewer to "
    "the Q&A; it does not change the status, and this page quotes no question or answer."
)


def _qa_item(link: qa_references.QaLink) -> str:
    return (
        f'<li><a href="{_e(link.qa.url)}">{_e(link.qa.label)}</a> (answered {_e(link.qa.answered)}): '
        f"{_e(link.qa.subject)}. {_e(link.relevance)}</li>"
    )


def _qa_section(links: tuple[qa_references.QaLink, ...]) -> str:
    """The ESMA and EBA Q&As linked to a rule (ADR 0014), or nothing."""
    if not links:
        return ""
    return (
        "<h2>ESMA and EBA Q&amp;As</h2>\n"
        f'<ul class="plain">{"".join(_qa_item(link) for link in links)}</ul>\n'
        f'<p class="small muted">{_e(QA_NOTE)}</p>\n'
    )


def _document_qa_section() -> str:
    """The Q&As on when a kind of document is required and who is responsible for it (ADR 0014)."""
    names = {
        **{regime.value: name for regime, name in REGIME_NAMES.items()},
        "marketing_communication": MARKETING_NAME,
        "explanation": EXPLANATION_NAME,
    }
    groups = "".join(
        f"<h3>{_e(names[kind])}</h3>\n"
        f'<ul class="plain">{"".join(_qa_item(link) for link in links)}</ul>\n'
        for kind, links in qa_references.DOCUMENT_QA.items()
    )
    return (
        "<h2>ESMA and EBA Q&amp;As on when a document is required</h2>\n"
        "<p>These Q&amp;As concern when a document is required and who is responsible for it. No rule checks "
        "that, so every report for that kind of document lists them once. The Q&amp;As that concern a rule's "
        "check are on that rule's page.</p>\n"
        f"{groups}"
        f'<p class="small muted">{_e(QA_NOTE)}</p>\n'
    )


def index_page(rules: list[Rule], regimes: dict[str, list[WhitepaperType]]) -> str:
    sections = []
    for regime, name in REGIME_NAMES.items():
        rows = "".join(
            f'<tr><td><a href="{_e(rule.rule_id)}.html"><code>{_e(rule.rule_id)}</code></a></td>'
            f"<td>{_e(rule.label)}</td><td>{_e(rule.severity.label)}</td>"
            f"<td>{_e(citations.to_english(rule.citation))}</td></tr>"
            for rule in RULESETS[regime]
        )
        sections.append(
            f'<h2>{_e(name)} <span class="muted small">({len(RULESETS[regime])} rules)</span></h2>'
            '<div class="table-wrap"><table><thead><tr><th scope="col">Rule</th><th scope="col">Checks for</th>'
            f'<th scope="col">Severity</th><th scope="col">Citation</th></tr></thead><tbody>{rows}</tbody></table></div>'
        )
    marketing_names = {
        WhitepaperType.OTHER: "Marketing communications · other crypto-assets (Art. 7 MiCAR)",
        WhitepaperType.ART: "Marketing communications · asset-referenced tokens (Art. 29 MiCAR)",
        WhitepaperType.EMT: "Marketing communications · e-money tokens (Art. 53 MiCAR)",
    }
    for name, kind_rules in (
        *((marketing_names[regime], found) for regime, found in MARKETING_RULESETS.items()),
        *((EXPLANATION_NAME, found) for found in EXPLANATION_RULESETS.values()),
    ):
        rows = "".join(
            f'<tr><td><a href="{_e(rule.rule_id)}.html"><code>{_e(rule.rule_id)}</code></a></td>'
            f"<td>{_e(rule.label)}</td><td>{_e(rule.severity.label)}</td>"
            f"<td>{_e(citations.to_english(rule.citation))}</td></tr>"
            for rule in kind_rules
        )
        sections.append(
            f'<h2>{_e(name)} <span class="muted small">({len(kind_rules)} rules)</span></h2>'
            '<div class="table-wrap"><table><thead><tr><th scope="col">Rule</th><th scope="col">Checks for</th>'
            f'<th scope="col">Severity</th><th scope="col">Citation</th></tr></thead><tbody>{rows}</tbody></table></div>'
        )
    body = f"""<p class="eyebrow">Rule reference</p>
<h1>Rules</h1>
<p class="lede">{len(rules)} deterministic checks, generated from the rule set of package version {_e(__version__)}, built from source that may include unreleased changes. Each page
states the citation, how the status is set, synthetic examples that are tested on every build, and the limits of the
check.</p>
<p class="callout">A pass means a check matched. It is not a compliance opinion. Not legal advice.</p>
{"".join(sections)}
{_document_qa_section()}"""
    return _page(
        "Rules: MiCAR Whitepaper Linter", "Reference pages for every MiCAR Whitepaper Linter rule.", body
    )


def build_pages() -> dict[str, str]:
    regimes = regimes_by_rule()
    rules = all_rules()
    pages = {f"{rule.rule_id}.html": rule_page(rule, regimes[rule.rule_id]) for rule in rules}
    pages["index.html"] = index_page(rules, regimes)
    return dict(sorted(pages.items()))


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    pages = build_pages()
    for stale in OUT.glob("*.html"):
        if stale.name not in pages:
            stale.unlink()
    for name, text in pages.items():
        (OUT / name).write_text(text, encoding="utf-8")
    print(f"wrote {len(pages)} pages to {OUT.relative_to(ROOT)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
