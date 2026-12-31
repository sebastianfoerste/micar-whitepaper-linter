"""RTS.CLASSIFICATION_DATA: the register data of Delegated Regulation (EU) 2025/421 (classification_data.py).

The rule reads the numbered fields of Tables 2, 3 and 4 of Implementing Regulation (EU) 2024/2984 that carry
the items of the Annex to the Delegated Regulation, and the conditions of its Art. 2 (LEI) and Art. 3 (DTI).
Every fixture is synthetic; the issuers do not exist.
"""

from __future__ import annotations

import json
import re
import socket
from pathlib import Path

import pytest
from test_tag_text import _load, _member, _nn

from micar_linter.classification_data import (
    AUTHORITY_ITEMS,
    ITEMS,
    ITEMS_BY_NUMBER,
    LAYOUTS,
    UNMAPPED_FIELDS,
    classification_issues,
)
from micar_linter.lei import check_digits_for
from micar_linter.linter import TEMPLATE_RULE_CHECKS, lint_whitepaper
from micar_linter.rules import RULESETS
from micar_linter.rules.base import Severity
from micar_linter.template_fields import FIELD_NAMES
from micar_linter.template_types import CODE_LIST_KINDS, FIELD_TYPES
from micar_linter.whitepaper import WhitepaperType, load_whitepaper

OTHER, ART, EMT = WhitepaperType.OTHER, WhitepaperType.ART, WhitepaperType.EMT
RULE_ID = "RTS.CLASSIFICATION_DATA"
LEI = "9999SYNTH0000ZZQ01" + check_digits_for("9999SYNTH0000ZZQ01")
BROKEN_LEI = LEI[:-2] + f"{(int(LEI[-2:]) + 1) % 100:02d}"
DTI, FFG = "S9NTH0DT1", "S9NTH0FG2"
TYPE_CODES = {OTHER: "OTHR", ART: "ARTW", EMT: "EMTW"}
# A marker that no finding may quote.
MARKER = "Zyxwvut"
GLEIF = "GLEIF database"


def _complete(regime: WhitepaperType) -> dict[str, str]:
    """A register block in which every item is answered, with the issuer's LEI and both identifiers."""
    layout = LAYOUTS[regime]
    values = {
        1: TYPE_CODES[regime],
        25: "NEWT",
        13: f"https://{MARKER.lower()}.example",
        16: "2026-04-01",
        20: "2026-03-20",
        22: "English",
        29: "false",
        14: "Germany",
        15: "Austria and France",
    }
    answers = {
        layout.issuer.name: f"{MARKER} Labs GmbH (fictional)",
        layout.issuer.lei: LEI,
        layout.offer_field: "OTPC",
        layout.dti_field: DTI,
        layout.ffg_field: FFG,
    }
    if layout.other_issuer is not None:
        answers["B.1"] = "false"
    answers.update({field: values[item] for item, field in layout.fields})
    return answers


def _check(answers: dict[str, str], regime: WhitepaperType, *, de: bool = False) -> tuple[str, tuple[str, ...]]:
    return classification_issues(answers, {}, regime, de)


def _with(answers: dict[str, str], **changes: str | None) -> dict[str, str]:
    """The answers with fields changed (F_4="N/A" sets F.4) or removed (None)."""
    result = dict(answers)
    for key, value in changes.items():
        field = key.replace("_", ".")
        if value is None:
            result.pop(field, None)
        else:
            result[field] = value
    return result


def _rule(regime: WhitepaperType):
    return next(rule for rule in RULESETS[regime] if rule.rule_id == RULE_ID)


# --- The rule set ----------------------------------------------------------------------------------------


def test_every_regime_runs_the_rule_once_as_a_blocker_on_its_own_section():
    sections = {OTHER: "crypto_asset", ART: "art", EMT: "emt"}
    for regime in WhitepaperType:
        ids = [rule.rule_id for rule in RULESETS[regime]]
        assert ids.count(RULE_ID) == 1
        rule = _rule(regime)
        assert rule.severity is Severity.BLOCKER
        assert rule.section == sections[regime]
        assert rule.citation == "Art. 2 und 3 i.V.m. Anhang VO (EU) 2025/421"
    assert RULE_ID in TEMPLATE_RULE_CHECKS


# --- The mapping -----------------------------------------------------------------------------------------


def test_the_annex_has_29_items_and_the_layouts_name_template_fields():
    assert [item.number for item in ITEMS] == list(range(1, 30))
    assert AUTHORITY_ITEMS == (23, 24, 26)
    for regime, layout in LAYOUTS.items():
        names = FIELD_NAMES[regime]
        fields = [field for _, field in layout.fields]
        fields += [layout.issuer.name, layout.issuer.legal_form, layout.issuer.address, layout.issuer.lei]
        fields += [layout.offer_field, layout.mic_field, layout.dti_field, layout.ffg_field]
        for field in fields:
            assert field in names, (regime, field)
        for item, field in layout.fields:
            # The table on the rule page names the same field the check reads.
            assert ITEMS_BY_NUMBER[item].carried[regime] == field, (regime, item)
            assert not ITEMS_BY_NUMBER[item].optional
        for field in UNMAPPED_FIELDS[regime]:
            assert field in names


@pytest.mark.parametrize(
    ("regime", "item", "name"),
    [
        (OTHER, 1, "Type of crypto-asset white paper"),
        (OTHER, 29, "Personal data flag"),
        (OTHER, 14, "Home Member State"),
        (ART, 29, "Personal data flag"),
        (ART, 22, "Language or languages of the crypto-asset white paper"),
        (ART, 13, "Website of the issuer"),
        (EMT, 1, "Type of white paper"),
        (EMT, 29, "Personal data flag"),
        (EMT, 15, "Host Member States"),
    ],
)
def test_each_item_sits_in_the_field_the_template_names_for_it(regime, item, name):
    field = dict((number, field) for number, field in LAYOUTS[regime].fields)[item]
    assert FIELD_NAMES[regime][field] == name


def test_the_where_available_items_are_optional_and_the_others_not():
    optional = {item.number for item in ITEMS if item.optional}
    assert optional == {4, 5, 6, 7, 9, 11, 12, 17, 18, 19, 27, 28}


def test_typed_register_fields_are_left_to_the_its_rules():
    # The forms and codes of the register block are ITS.FIELD_FORMATS' and ITS.CODE_LISTS'.
    for regime, layout in LAYOUTS.items():
        types = FIELD_TYPES[regime]
        for item, field in layout.fields:
            if item in (1, 25, 14, 15):
                assert types[field].kind in CODE_LIST_KINDS, (regime, field)
            elif item in (16, 20, 29):
                assert field in types and types[field].kind not in CODE_LIST_KINDS, (regime, field)
        assert layout.dti_field in types and layout.ffg_field in types


# --- Numbered-field drafts -------------------------------------------------------------------------------


@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_a_complete_register_block_passes_with_the_gleif_note(regime):
    status, issues = _check(_complete(regime), regime)
    assert status == "pass", issues
    assert len(issues) == 1 and GLEIF in issues[0]
    assert all(MARKER not in issue for issue in issues)


@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_a_blank_register_block_is_missing(regime):
    answers = {field: "TBD" for field in _complete(regime)}
    status, issues = _check(answers, regime)
    assert status == "missing"
    assert issues


@pytest.mark.parametrize("regime", list(WhitepaperType))
@pytest.mark.parametrize("item", [1, 13, 14, 15, 16, 20, 22, 25, 29])
@pytest.mark.parametrize("answer", ["", "TBD", "N/A", "Not applicable, as synthetic", None])
def test_each_mandatory_field_is_required(regime, item, answer):
    field = dict((number, field) for number, field in LAYOUTS[regime].fields)[item]
    answers = _with(_complete(regime), **{field.replace(".", "_"): answer})
    status, issues = _check(answers, regime)
    assert status == "review"
    assert any(issue.startswith(f"Field {field} (") and f"item {item} of the Annex" in issue for issue in issues)


@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_an_identifier_declined_with_a_reason_is_not_given(regime):
    layout = LAYOUTS[regime]
    fields = {field.replace(".", "_"): "Not available, applied for" for field in (layout.dti_field, layout.ffg_field)}
    status, issues = _check(_with(_complete(regime), **fields), regime)
    assert status == "review"
    assert any(issue.startswith("Neither field") and "ESMA at Union level" in issue for issue in issues)


def test_the_host_member_state_marked_not_applicable_asks_a_reviewer():
    status, issues = _check(_with(_complete(OTHER), F_19="N/A"), OTHER)
    assert status == "review"
    assert "offered in no host Member State, a reviewer confirms that" in issues[0]


@pytest.mark.parametrize(("regime", "field"), [(OTHER, "F.11"), (ART, "B.13"), (EMT, "B.10")])
def test_other_services_given_where_applicable_may_be_not_applicable(regime, field):
    status, _ = _check(_with(_complete(regime), **{field.replace(".", "_"): "N/A"}), regime)
    assert status == "pass"


@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_without_an_lei_the_legal_form_and_address_are_required(regime):
    issuer = LAYOUTS[regime].issuer
    answers = _with(_complete(regime), **{issuer.lei.replace(".", "_"): None})
    status, issues = _check(answers, regime)
    assert status == "review"
    assert any(f"Field {issuer.legal_form} " in issue and "item 3 " in issue for issue in issues)
    assert any(f"Field {issuer.address} " in issue and "item 10 " in issue for issue in issues)
    assert not any(GLEIF in issue for issue in issues)
    answers = _with(answers, **{issuer.legal_form.replace(".", "_"): "GmbH", issuer.address.replace(".", "_"): "DE"})
    assert _check(answers, regime)[0] == "pass"


def test_an_lei_with_wrong_check_digits_does_not_stand_for_the_legal_form():
    # ITS.FIELD_FORMATS reports the check digits; this rule asks for the fields the LEI would have carried.
    status, issues = _check(_with(_complete(OTHER), A_6=BROKEN_LEI), OTHER)
    assert status == "review"
    assert any(issue.startswith("Field A.2 ") for issue in issues)
    assert not any("check digit" in issue for issue in issues)


def test_table_2_reads_the_issuer_from_part_b_where_it_is_not_the_offeror():
    answers = _with(_complete(OTHER), B_1="true")
    status, issues = _check(answers, OTHER)
    assert status == "review"
    assert any(issue.startswith("Field B.2 (Name)") for issue in issues)
    assert any(issue.startswith("Field B.3 ") for issue in issues)
    answers = _with(answers, B_2="Fictional Issuer AG", B_7=LEI)
    assert _check(answers, OTHER)[0] == "pass"
    # Where B.1 says neither, a name in B.2 makes Part B the issuer's.
    answers = _with(_complete(OTHER), B_1=None, B_2="Fictional Issuer AG")
    status, issues = _check(answers, OTHER)
    assert any(issue.startswith("Field B.3 ") for issue in issues)


@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_admission_to_trading_needs_a_market_identifier_code(regime):
    layout = LAYOUTS[regime]
    answers = _with(_complete(regime), **{layout.offer_field.replace(".", "_"): "ATTR"})
    status, issues = _check(answers, regime)
    assert status == "review"
    assert any(f"field {layout.mic_field} (" in issue and "item 8 " in issue for issue in issues)
    answers = _with(answers, **{layout.mic_field.replace(".", "_"): "XSYN"})
    assert _check(answers, regime)[0] == "pass"
    # An offer to the public alone needs no MIC.
    assert _check(_with(_complete(regime), **{layout.mic_field.replace(".", "_"): "N/A"}), regime)[0] == "pass"


ITEM_8 = (
    ", so the check cannot tell whether admission to trading is sought, and field {mic} gives no market identifier "
    "code. A reviewer confirms whether it is sought: if so, item 8 of the Annex to Delegated Regulation (EU) 2025/421 "
    "asks for the segment MIC of the trading platform where available, otherwise its operating MIC; if not, field "
    "{offer} takes the code OTPC alone."
)
ITEM_8_DE = (
    "; daher bleibt offen, ob die Zulassung zum Handel beantragt wird, und Feld {mic} gibt keinen "
    "Marktidentifikationscode an. Ob sie beantragt wird, ist von Hand zu prüfen: Wenn ja, verlangt Nr. 8 des Anhangs "
    "der VO (EU) 2025/421 (Kennung des Betreibers der Handelsplattform) den Segment-MIC der Handelsplattform, sofern "
    "verfügbar, ansonsten den Operating MIC; wenn nein, gehört in Feld {offer} nur der Code OTPC."
)
ATTR_8 = (
    "Field {offer} seeks admission to trading (ATTR), but field {mic} gives no market identifier code; item 8 of the "
    "Annex to Delegated Regulation (EU) 2025/421 asks for the segment MIC of the trading platform where available, "
    "otherwise its operating MIC."
)
ATTR_8_DE = (
    "Feld {offer} nennt die Zulassung zum Handel (ATTR), Feld {mic} gibt aber keinen Marktidentifikationscode an; "
    "Nr. 8 des Anhangs der VO (EU) 2025/421 (Kennung des Betreibers der Handelsplattform) verlangt den Segment-MIC "
    "der Handelsplattform, sofern verfügbar, ansonsten den Operating MIC."
)
FROM_FACT = " The value was read from the field's Inline XBRL fact."
FROM_FACT_DE = " Der Wert wurde aus dem Inline-XBRL-Fakt des Felds gelesen."
# Answers that give ATTR, or the template's name for it, and nothing that could deny it.
ADMISSION = [
    "ATTR",
    "attr",
    "Admission to trading",
    "Zulassung zum Handel (geplant)",
    "ATTR Admission to trading",
    "attr Zulassung zum Handel",
    "ATTR (on Example Venue)",
    "ATTR\u00b9",
    "[ATTR]",
    "\u2612 ATTR",
    "OTPC, ATTR",
    "OTPC/ATTR",
    "OTPC\nATTR",
]
# Answers that give neither code in a form the check reads.
NO_OFFER_CODE = [
    "The issuer is seeking admission to trading.",
    f"{MARKER} Labs GmbH is the person seeking admission to trading.",
    "The white paper concerns the admission to trading (i. e. ATTR).",
    "ATTR on Example Venue",
    "ATTR is not sought.",
    "\u2610 ATTR",
    "[ ] ATTR",
    "Admission to trading on Example Venue",
    "Admission to trading is not sought.",
    "Die Emittentin beantragt die Zulassung zum Handel.",
    "The token is offered to the public.",
    "There is no offer to the public.",
    "Admission \u00e0 la n\u00e9gociation",
    "Public offering",
    "OTPCs",
    "true",
]
# Answers that give OTPC and hold ATTR or a word for admission, trading or a listing.
OFFER_AND_TRADING = [
    "OTPC (offer to the public), ATTR (admission to trading)",
    "OTPC - offer to the public; ATTR - admission to trading",
    "Offer to public (OTPC) and admission to trading (ATTR)",
    "OTPC + ATTR",
    "OTPC, later ATTR",
    "OTPC (public offer), ATTR\u00b9",
    "ATTR no, OTPC yes",
    "ATTR is not sought; OTPC only",
    "\u2610 ATTR \u2612 OTPC",
    "\u2610 OTPC \u2612 ATTR",
    "OTPC\nATTR for the listing",
    "OTPC\nLater admission to trading is planned.",
    "OTPC (admission to trading follows)\nOffer in Germany",
    "OTPC, admission is sought later",
    "OTPC, admissions on two venues follow",
    "OTPC The issuer is also seeking admission to trading.",
    "OTPC (no admission to trading is sought)",
    "OTPC (offer to the public; admis\u00adsion follows)",
    "OTPC, already traded assets",
    "OTPC, traded as SYN on Example Venue",
    "OTPC; the token will be tradable as of June",
    "OTPC, tradeable later",
    "OTPC, trading as of 1 June",
    "OTPC, trading as soon as the offer closes",
    "Offer to the public in Germany, then trading",
    "OTPC (a listing on a platform is planned)",
    "OTPC, listings on two platforms are planned",
    "OTPC, the token will also be listed on a venue",
    "OTPC (the token will be listed in Q3)",
    "OTPC, listed under the symbol SYN",
    "OTPC, exchange-listed later",
    "OTPC, later available on an exchange",
    "OTPC, later available on the Example Exchange",
    "OTPC, later available on crypto exchanges",
    "OTPC \u2013 die Token sollen später zum Handel zugelassen werden",
    "OTPC (Zu\u00adlassung zum Han\u00addel folgt)",
    "OTPC, Beginn des Handels im Juni",
    "OTPC (Handelsaufnahme im Juni)",
    "OTPC (Handelsbeginn im Juni)",
    "OTPC (Handelsstart im Juni)",
    "OTPC (Handelszulassung geplant)",
    "OTPC, danach auf einer Handelsplattform",
    "OTPC, später an Handelsplätzen",
    "OTPC, der Token ist frei handelbar",
    "OTPC, der Token wird bereits gehandelt",
    "OTPC, eine Börsenzulassung folgt",
    "OTPC, spaeter an einer Boerse",
    "OTPC (Notierung geplant)",
    "OTPC (Erstnotierung im Juni)",
    "OTPC, Sekundärhandel ab Juni",
    "OTPC, Handelseröffnung am 1. Juni",
    "OTPC, der Token wird dort notiert",
]
# Answers that give OTPC and nothing of the kind, though some hold a word that looks like it.
OFFER_ALONE = [
    "OTPC",
    "otpc only",
    "OTPC\u00b9",
    "OTPC. The offer runs for two weeks.",
    "OTPC Offer to the public",
    "OTPC = Offer to the public",
    "OTPC - offer to the public",
    "Public offering (OTPC)",
    "The code is OTPC.",
    "Angebot an die Öffentlichkeit (OTPC)",
    "Offer to the public",
    "Offer to public in Germany",
    "Offer to the public of 1000 tokens",
    "Öffentliches Angebot in Deutschland",
    "OTPC, in Germany and Austria",
    "OTPC\nN/A",
    "OTPC (attractive terms)",
    "OTPC by Exattr GmbH",
    "OTPC, administered by the issuer",
    "OTPC, open to admitted investors in the Member States listed in the summary",
    "OTPC, open to white-listed wallets",
    "OTPC by the offeror listed above",
    "OTPC in the Member States listed below",
    "OTPC in the Member States listed under A.4",
    "OTPC in the countries listed on page 4",
    "OTPC in the listed Member States",
    "OTPC, in all listed EU Member States",
    "OTPC in the Member States listed in this white paper",
    "OTPC in the Member States listed herein",
    "OTPC, price based on the exchange rate on the day of subscription",
    "OTPC by Example Ltd (trading as Example, trading name Example)",
    "OTPC by Example Trading Ltd",
    "OTPC for 10 trading days",
    "OTPC, in exchange for euro on the issuer's online platform",
    "OTPC, on request in exchange for euro",
    "OTPC (öffentliches Angebot durch die zugelassene Emittentin)",
    "OTPC - öffentliches Angebot nach Zulassung gemäß Art. 21 MiCAR",
    "OTPC, soweit gesetzlich zulässig",
    "OTPC, es handelt sich um ein Angebot der Emittentin (Handelsregister Musterstadt)",
    "OTPC der Muster Handels GmbH für den Einzelhandel",
    "OTPC, Preis nicht verhandelbar",
    "OTPC zu ausgehandelten Bedingungen",
    "OTPC, Lieferung an die Geldbörse des Erwerbers",
    "OTPC, denotiert in Euro",
]
# Market identifier code fields that hold no answer.
NO_MIC = ["", "TBD", "N/A", "N/A, the platform has no code yet", "N.A. Segment MIC not assigned", "TBD\nN/A"]


def _item_8(
    regime: WhitepaperType, offer: str, *, mic: str = "N/A", tag: str | None = None, de: bool = False
) -> list[str]:
    """The issues that name the market identifier code field, for an offer field and its tagged code."""
    layout = LAYOUTS[regime]
    answers = {**_complete(regime), layout.offer_field: offer, layout.mic_field: mic}
    status, issues = classification_issues(answers, {}, regime, de, {layout.offer_field: tag} if tag else None)
    found = [issue for issue in issues if re.search(rf"\b{re.escape(layout.mic_field)}\b", issue)]
    assert status == ("review" if found else "pass"), issues
    assert not any(MARKER in issue for issue in issues)
    return found


def _names(regime: WhitepaperType) -> dict[str, str]:
    layout = LAYOUTS[regime]
    return {field: f"{field} ({FIELD_NAMES[regime][field]})" for field in (layout.offer_field, layout.mic_field)}


def _texts(regime: WhitepaperType, english: str, german: str) -> tuple[list[str], list[str]]:
    """An expected issue in English, with the template's names of the two fields, and in German."""
    layout, names = LAYOUTS[regime], _names(regime)
    offer, mic = names[layout.offer_field], names[layout.mic_field]
    if english.endswith(ITEM_8):
        english = english.removesuffix(ITEM_8).format(offer=offer) + ITEM_8.format(offer=layout.offer_field, mic=mic)
    else:
        english = english.format(offer=offer, mic=mic)
    return [english], [german.format(offer=layout.offer_field, mic=layout.mic_field)]


def _open(regime: WhitepaperType) -> tuple[list[str], list[str]]:
    return _texts(
        regime,
        "Field {offer} gives neither OTPC nor ATTR in a form the check reads" + ITEM_8,
        "Feld {offer} gibt weder OTPC noch ATTR in einer Form an, die der Linter liest" + ITEM_8_DE,
    )


def _offer_and_trading(regime: WhitepaperType) -> tuple[list[str], list[str]]:
    return _texts(
        regime,
        "Field {offer} gives OTPC, but its answer also holds ATTR or a word for admission, trading or a listing"
        + ITEM_8,
        "Feld {offer} gibt OTPC an, enthält aber auch ATTR oder ein Wort für die Zulassung, den Handel oder eine "
        "Börsennotierung" + ITEM_8_DE,
    )


def _both(regime: WhitepaperType, offer: str, **options) -> tuple[list[str], list[str]]:
    return _item_8(regime, offer, **options), _item_8(regime, offer, de=True, **options)


@pytest.mark.parametrize("regime", list(WhitepaperType))
@pytest.mark.parametrize("mic", NO_MIC)
def test_every_case_of_item_8_reads_the_same_unanswered_mic_fields(regime, mic):
    assert _both(regime, "ATTR", mic=mic) == _texts(regime, ATTR_8, ATTR_8_DE)
    assert _both(regime, NO_OFFER_CODE[0], mic=mic) == _open(regime)
    assert _both(regime, OFFER_AND_TRADING[0], mic=mic) == _offer_and_trading(regime)


@pytest.mark.parametrize("regime", list(WhitepaperType))
@pytest.mark.parametrize("offer", ADMISSION)
def test_attr_that_nothing_denies_seeks_admission(regime, offer):
    expected = _texts(regime, ATTR_8, ATTR_8_DE)
    assert _both(regime, offer) == _both(regime, offer, tag="ATTR") == _both(regime, offer, tag="OTPC") == expected


@pytest.mark.parametrize("regime", list(WhitepaperType))
@pytest.mark.parametrize("offer", NO_OFFER_CODE)
def test_an_offer_field_without_a_code_leaves_admission_open(regime, offer):
    assert _both(regime, offer) == _open(regime)


@pytest.mark.parametrize("regime", list(WhitepaperType))
@pytest.mark.parametrize("offer", OFFER_AND_TRADING)
def test_an_offer_that_speaks_of_trading_leaves_admission_open(regime, offer):
    # The code is in the answer, so a fact with the same code adds no note.
    assert _both(regime, offer) == _both(regime, offer, tag="OTPC") == _offer_and_trading(regime)


@pytest.mark.parametrize("regime", list(WhitepaperType))
@pytest.mark.parametrize("offer", OFFER_ALONE)
def test_an_offer_to_the_public_alone_needs_no_mic(regime, offer):
    assert _item_8(regime, offer) == _item_8(regime, offer, tag="OTPC") == []
    # The field's own name, which speaks of trading in every table, is no part of the answer.
    field = LAYOUTS[regime].offer_field
    for name in (FIELD_NAMES[regime][field], FIELD_TYPES[regime][field].name_de):
        assert _item_8(regime, f"{name}: {offer}") == []


@pytest.mark.parametrize("regime", list(WhitepaperType))
@pytest.mark.parametrize("mic", ["XSYN", "xsyn", "Example Exchange: XSYN", "Fictional Exchange", "requested", "N/A yet\nXSYN"])
@pytest.mark.parametrize("offer", [NO_OFFER_CODE[0], OFFER_AND_TRADING[0], "OTPC", "ATTR"])
def test_any_answer_in_the_mic_field_settles_item_8(regime, mic, offer):
    """ITS.FIELD_FORMATS reports an answer that is no code."""
    assert _item_8(regime, offer, mic=mic) == _item_8(regime, offer, mic=mic, tag="ATTR") == []


@pytest.mark.parametrize("regime", list(WhitepaperType))
@pytest.mark.parametrize("offer", [*NO_OFFER_CODE, *OFFER_AND_TRADING, *OFFER_ALONE])
def test_a_fact_that_reports_attr_seeks_admission_whatever_the_answer_says(regime, offer):
    expected = _texts(regime, ATTR_8 + FROM_FACT, ATTR_8_DE + FROM_FACT_DE)
    assert _both(regime, offer, tag="ATTR") == _both(regime, offer, tag="ATTR, OTPC") == expected


@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_a_fact_that_reports_otpc_settles_a_sentence_without_a_word_for_trading(regime):
    assert _item_8(regime, "The token is offered to the public.", tag="OTPC") == []
    english, german = _offer_and_trading(regime)
    sentence = "The issuer is seeking admission to trading."
    assert _both(regime, sentence, tag="OTPC") == ([english[0] + FROM_FACT], [german[0] + FROM_FACT_DE])


@pytest.mark.parametrize("regime", list(WhitepaperType))
@pytest.mark.parametrize("offer", ["", "TBD", "N/A", "Not applicable, as synthetic"])
def test_an_unanswered_offer_field_is_left_to_the_point_rule(tmp_path, regime, offer):
    assert _item_8(regime, offer) == []
    layout = LAYOUTS[regime]
    point = {OTHER: "ANNEX_I.E.P1", ART: "ANNEX_II.C.P1", EMT: "ANNEX_III.C.P1"}[regime]
    answers = {**_complete(regime), layout.offer_field: offer, layout.mic_field: "N/A"}
    finding = next(f for f in _report(tmp_path, answers, regime).findings if f.rule.rule_id == point)
    assert finding.status != "pass" and finding.rule.severity is Severity.BLOCKER
    assert any(re.search(rf"\b{re.escape(layout.offer_field)}\b", issue) for issue in finding.issues)


@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_a_dti_needs_the_group_identifier_art_3_1(regime):
    layout = LAYOUTS[regime]
    status, issues = _check(_with(_complete(regime), **{layout.ffg_field.replace(".", "_"): "N/A"}), regime)
    assert status == "review"
    assert any("Art. 3(1)" in issue for issue in issues)


@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_a_group_identifier_needs_the_dti_of_each_crypto_asset_art_3_2(regime):
    layout = LAYOUTS[regime]
    status, issues = _check(_with(_complete(regime), **{layout.dti_field.replace(".", "_"): None}), regime)
    assert status == "review"
    assert any("Art. 3(2)" in issue for issue in issues)


def _identifiers(regime: WhitepaperType, dti: str | None, ffg: str | None) -> dict[str, str]:
    """The complete register block with these answers in the two DTI fields."""
    layout = LAYOUTS[regime]
    fields = (field.replace(".", "_") for field in (layout.dti_field, layout.ffg_field))
    return _with(_complete(regime), **dict(zip(fields, (dti, ffg), strict=True)))


def _art_3(answers: dict[str, str], regime: WhitepaperType, labels: dict[str, str] | None = None) -> list[str]:
    """The one Art. 3 issue in English and in German."""
    found = []
    for de in (False, True):
        status, issues = classification_issues(answers, labels or {}, regime, de)
        assert status == "review"
        (issue,) = [issue for issue in issues if "Art. 3" in issue]
        found.append(issue)
    return found


# Answers that hold no code in the form of a DTI: a ticker, a word of nine letters, a note, a longer code whose
# last (then first) nine characters have that form, a code with the letter O for a zero, eight characters and a
# code that opens with 0.
NO_DTI = [
    "SYNT",
    "requested",
    "DTI pending registration",
    "XS1234567893",
    "123456789XS1",
    "S9NTH0OT1",
    "S9NTH001",
    "0S9NTH001",
]

# The Art. 3 issues on Table 2 word for word, so that none names the wrong field or turns a statement around.
_FORM = (
    " The answer in field {} holds no code in the form of a digital token identifier (nine digits or consonants "
    "other than Y, not opening with 0)."
)
_FORM_DE = (
    " Die Angabe in Feld {} enthält keinen Code in der Form eines Digital Token Identifier (neun Ziffern oder "
    "Konsonanten außer Y, nicht mit 0 beginnend)."
)
_ART_3_1 = (
    "Field F.13 (digital token identifier) holds a code in the form of a digital token identifier, but field F.14 "
    "(functionally fungible group DTI) holds none; Art. 3(1) of Delegated Regulation (EU) 2025/421 asks for the "
    "white paper to be identified with a valid identifier of type 3 for its group of crypto-assets.",
    "Feld F.13 enthält einen Code in der Form eines Digital Token Identifier, Feld F.14 aber keinen für die "
    "funktional fungible Gruppe; Art. 3 Abs. 1 VO (EU) 2025/421 verlangt eine gültige Kennung des Typs 3 für die "
    "Gruppe von Kryptowerten, auf die sich das Whitepaper bezieht.",
)
_ART_3_2 = (
    "Field F.14 (functionally fungible group DTI) holds a code in the form of a digital token identifier, but "
    "field F.13 (digital token identifier) holds none for the crypto-asset itself; Art. 3(2) of Delegated "
    "Regulation (EU) 2025/421 asks for each crypto-asset to be identified individually with a valid identifier.",
    "Feld F.14 enthält einen Code in der Form eines Digital Token Identifier, Feld F.13 aber keinen für den "
    "Kryptowert selbst; Art. 3 Abs. 2 VO (EU) 2025/421 verlangt für jeden Kryptowert eine eigene gültige Kennung.",
)
_ART_3_3 = (
    "Neither field F.13 (digital token identifier) nor field F.14 (functionally fungible group DTI) gives an ISO "
    "24165 digital token identifier. Where it is not available, Art. 3(3) of Delegated Regulation (EU) 2025/421 "
    "asks for the crypto-assets to be identified by a digital token identifier approved by ESMA at Union level; "
    "the template has no field for it, so a reviewer confirms how the white paper meets this.",
    "Weder Feld F.13 noch Feld F.14 gibt einen Digital Token Identifier nach ISO 24165 an. Ist er nicht verfügbar, "
    "verlangt Art. 3 Abs. 3 VO (EU) 2025/421, die Kryptowerte anhand eines von der ESMA auf Unionsebene "
    "genehmigten Digital Token Identifier auszuweisen; die Vorlage hat dafür kein Feld, daher bestätigt die "
    "Prüfung, wie das Whitepaper dem nachkommt.",
)


@pytest.mark.parametrize(
    ("dti", "ffg", "expected", "expected_de"),
    [
        (DTI, "N/A", _ART_3_1[0], _ART_3_1[1]),
        (DTI, "requested", _ART_3_1[0] + _FORM.format("F.14"), _ART_3_1[1] + _FORM_DE.format("F.14")),
        ("N/A", FFG, _ART_3_2[0], _ART_3_2[1]),
        ("requested", FFG, _ART_3_2[0] + _FORM.format("F.13"), _ART_3_2[1] + _FORM_DE.format("F.13")),
        ("N/A", None, _ART_3_3[0], _ART_3_3[1]),
        (
            "requested",
            "SYNT",
            _ART_3_3[0] + _FORM.format("F.13") + _FORM.format("F.14"),
            _ART_3_3[1] + _FORM_DE.format("F.13") + _FORM_DE.format("F.14"),
        ),
    ],
)
def test_the_art_3_issues_word_for_word(dti, ffg, expected, expected_de):
    assert _art_3(_identifiers(OTHER, dti, ffg), OTHER) == [expected, expected_de]


@pytest.mark.parametrize("answer", NO_DTI)
@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_an_answer_that_is_no_dti_does_not_count_as_given(regime, answer):
    layout = LAYOUTS[regime]
    dti, ffg = layout.dti_field, layout.ffg_field
    for answers, article, article_de, named in (
        (_identifiers(regime, answer, FFG), "Art. 3(2)", "Art. 3 Abs. 2", [dti]),
        (_identifiers(regime, DTI, answer), "Art. 3(1)", "Art. 3 Abs. 1", [ffg]),
        (_identifiers(regime, answer, answer), "Art. 3(3)", "Art. 3 Abs. 3", [dti, ffg]),
        (_identifiers(regime, answer, None), "Art. 3(3)", "Art. 3 Abs. 3", [dti]),
        (_identifiers(regime, "N/A", answer), "Art. 3(3)", "Art. 3 Abs. 3", [ffg]),
    ):
        english, german = _art_3(answers, regime)
        assert article in english and article_de in german
        # The issue names the answered fields without a code, and no others, and quotes no answer.
        for field in (dti, ffg):
            assert (f"The answer in field {field} holds no code in the form" in english) is (field in named)
            assert (f"Die Angabe in Feld {field} enthält keinen Code in der Form" in german) is (field in named)
        assert answer not in english and answer not in german


@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_an_absent_identifier_is_not_said_to_be_an_answer_without_a_code(regime):
    for absent in (None, "", "TBD", "N/A", "N/A, not yet assigned"):
        for answers in (_identifiers(regime, DTI, absent), _identifiers(regime, absent, FFG)):
            english, german = _art_3(answers, regime)
            assert "The answer in field" not in english and "Die Angabe in Feld" not in german


# Answers that hold a DTI, in the layouts white papers print and in others.
HOLDS_DTI = [
    DTI,
    DTI.lower(),
    f"DTI: {DTI}",
    f"DTI \u2013 {DTI}",
    f"DTI-Code: {DTI.lower()}",
    f"{DTI} (ISO 24165 DTI)",
    f"{DTI}\u00b9",
    f"{DTI}, S9NTH0DT2",
    f"{DTI}\nS9NTH0DT2",
    f"Examplechain: {DTI} Second Net: S9NTH0DT2",
    f"Examplechain \u2013 {DTI}",
    f"Examplechain - {DTI}, Second Net - S9NTH0DT2",
    f"The digital token identifier of the crypto-asset is {DTI}.",
    f"Der Digital Token Identifier des Kryptowerts lautet {DTI}.",
    # Beside a mistyped code or a note the other code is held all the same; ITS.FIELD_FORMATS reports the form.
    f"{DTI}, S9NTH0OT1",
    f"Examplechain: {DTI}, Second Net - S9NTH0OT1",
    f"{DTI}\nrequested",
    f"N/A\n{DTI}",
]


@pytest.mark.parametrize("answer", HOLDS_DTI)
@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_a_field_that_holds_a_dti_counts_as_given(regime, answer):
    for answers in (_identifiers(regime, answer, FFG), _identifiers(regime, FFG, answer)):
        status, issues = _check(answers, regime)
        assert status == "pass", issues


def test_a_code_in_the_reason_of_a_field_marked_not_applicable_is_not_given():
    # Alone, or in one row of a field printed in several.
    for answer in (f"N/A, {DTI}", f"requested\nN/A, {DTI}"):
        english, _ = _art_3(_identifiers(OTHER, answer, FFG), OTHER)
        assert "Art. 3(2)" in english
    status, issues = _check(_identifiers(OTHER, f"{DTI}\nN/A, the group has {FFG}", FFG), OTHER)
    assert status == "pass", issues


@pytest.mark.parametrize(
    "answer",
    [
        f"{DTI}, {FFG}",
        f"{DTI}\n{FFG.lower()}",
        f"{DTI} \u2013 Examplechain {FFG} \u2013 Second Net",
        f"{DTI} - Examplechain {FFG} - Second Net",
        f"{DTI}, Second Net: {FFG}",
        f"{DTI}; {FFG} on Second Net",
        f"{DTI} and Second Net: {FFG}",
        f"{DTI} {FFG.lower()}",
        # A raised footnote figure after the code.
        f"{DTI}, {FFG}\u00b9",
    ],
)
@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_the_group_identifier_is_found_among_several_codes(regime, answer):
    # A list that names the group's code among those of the crypto-assets, however it is laid out.
    english, german = _art_3(_identifiers(regime, answer, FFG), regime)
    assert "give the same code" in english and "geben denselben Code an" in german


# The language field as Tables 2 and 3 name it, and in short, which only the name in Table 4 fits.
LANGUAGE_LABELS = ("Language or languages of the crypto-asset white paper", "Language/s of the White Paper")


@pytest.mark.parametrize("language", LANGUAGE_LABELS)
@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_a_draft_that_numbers_its_identifiers_otherwise_is_not_said_to_lack_one(regime, language):
    layout = LAYOUTS[regime]
    dti, ffg = layout.dti_field, layout.ffg_field
    dti_name, ffg_name = FIELD_NAMES[regime][dti], FIELD_NAMES[regime][ffg]
    both = (
        f"Fields {dti} and {ffg} bear the template's name of another field in the draft, which may number its fields "
        "otherwise. The linter reads the identifiers by field number and did not find both in fields "
        f"{dti} and {ffg}, so a reviewer checks whether the white paper gives the identifiers that Art. 3 of "
        f"Delegated Regulation (EU) 2025/421 asks for.",
        f"Die Felder {dti} und {ffg} tragen im Entwurf den Namen eines anderen Feldes der Vorlage; der Entwurf "
        "nummeriert seine Felder womöglich anders. Der Linter liest die Kennungen nach der Feldnummer und hat in den "
        f"Feldern {dti} und {ffg} nicht beide gefunden. Ob das Whitepaper die Kennungen angibt, die Art. 3 "
        f"VO (EU) 2025/421 verlangt, ist von Hand zu prüfen.",
    )
    # A draft that adds a field: the DTI field holds the language and the group's field the DTI.
    added = {dti: language, ffg: dti_name}
    assert tuple(_art_3(_identifiers(regime, "English", DTI), regime, added)) == both
    # A draft that leaves one out: the DTI field holds the group's identifier and the next one a flag.
    left_out = {dti: ffg_name, ffg: "Personal data flag"}
    assert tuple(_art_3(_identifiers(regime, FFG, "false"), regime, left_out)) == both

    # One field under another name, the other without a label, as where a label runs into the answer.
    for labels, field in (({dti: language}, dti), ({ffg: dti_name}, ffg)):
        for answers in (_identifiers(regime, "English", None), _identifiers(regime, None, None)):
            english, german = _art_3(answers, regime, labels)
            assert english.startswith(f"Field {field} bears the template's name of another field in the draft, ")
            assert german.startswith(f"Feld {field} trägt im Entwurf den Namen eines anderen Feldes der Vorlage; ")

    # Codes in both fields count whatever the fields are called.
    assert classification_issues(_complete(regime), added, regime, False)[0] == "pass"


@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_only_the_name_of_another_field_is_a_sign_of_another_numbering(regime):
    layout = LAYOUTS[regime]
    dti, ffg = layout.dti_field, layout.ffg_field
    (dti_en, ffg_en), (dti_de, ffg_de) = (
        (FIELD_NAMES[regime][dti], FIELD_NAMES[regime][ffg]),
        (FIELD_TYPES[regime][dti].name_de, FIELD_TYPES[regime][ffg].name_de),
    )
    for names in (
        (dti_en, ffg_en),
        (dti_de, ffg_de),
        (f"{dti_en} / {dti_de}", f"{ffg_en} / {ffg_de}"),
        ("DTI", "FFG DTI"),
        ("Digital token identifier, where available", "Digital token identifier of type 3"),
        ("DTIs of the crypto-assets", "Functionally fungible group"),
        ("Digitaler Token-Identifikator des Kryptowerts", "Kennung der funktional fungiblen Gruppe"),
        # Cut off at a line end, an answer in place of a label, another language, and no label.
        ("Code für den Digital", "Digital Token-Identifikator für die"),
        ("N/A", "N/A"),
        ("Identifiant de jeton numérique", "Identifiant du groupe fongible"),
        ("", ""),
        # Text that the draft sets beside the number.
        ("Language or languages of the white paper " * 30, ""),
    ):
        labels = dict(zip((dti, ffg), names, strict=True))
        english, _ = _art_3(_identifiers(regime, "requested", FFG), regime, labels)
        assert "Art. 3(2)" in english and f"The answer in field {dti} holds no code" in english, names
        english, _ = _art_3(_identifiers(regime, DTI, "N/A"), regime, labels)
        assert "Art. 3(1)" in english, names


def test_the_same_code_as_dti_and_group_identifier_goes_to_review():
    status, issues = _check(_with(_complete(OTHER), F_14=f"FFG DTI: {DTI.lower()}"), OTHER)
    assert status == "review"
    assert any("give the same code" in issue for issue in issues)


@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_without_any_dti_art_3_3_asks_for_an_esma_approved_identifier(regime):
    layout = LAYOUTS[regime]
    answers = _with(
        _complete(regime), **{layout.dti_field.replace(".", "_"): "N/A", layout.ffg_field.replace(".", "_"): ""}
    )
    status, issues = _check(answers, regime)
    assert status == "review"
    assert any("Art. 3(3)" in issue and "approved by ESMA at Union level" in issue for issue in issues)


def test_a_malformed_date_or_code_is_not_reported_twice():
    answers = _with(_complete(OTHER), F_9="1 April 2026", F_5="new")
    status, issues = _check(answers, OTHER)
    assert status == "pass", issues


# --- German findings -------------------------------------------------------------------------------------


def test_german_findings_name_the_field_by_number_and_the_item_by_name():
    answers = _with(_complete(OTHER), F_16="", A_6=None, F_14=None)
    status, issues = _check(answers, OTHER, de=True)
    assert status == "review"
    assert (
        "Feld F.16 ist leer oder fehlt; es trägt Nr. 29 des Anhangs der VO (EU) 2025/421 (Kennzeichnung "
        "personenbezogener Daten)." in issues
    )
    assert any(issue.startswith("Feld A.2 ist leer") and "(Rechtsform des Emittenten)" in issue for issue in issues)
    assert any("Art. 3 Abs. 1 VO (EU) 2025/421" in issue for issue in issues)


def test_german_findings_cover_every_condition():
    answers = _with(_complete(ART), C_1="ATTR", B_15="N/A", B_16="N/A", B_20="nicht anwendbar")
    status, issues = _check(answers, ART, de=True)
    assert status == "review"
    text = " ".join(issues)
    assert "Feld C.1 nennt die Zulassung zum Handel (ATTR), Feld C.25 gibt aber keinen" in text
    assert "Art. 3 Abs. 3 VO (EU) 2025/421" in text
    assert "Aufnahmemitgliedstaat angeboten, bestätigt das die Prüfung" in text
    assert "GLEIF-Datenbank" in text
    assert not any(issue.startswith(("Field", "Neither", "Art. 2 of")) for issue in issues)


# --- Through the loaders ---------------------------------------------------------------------------------


OFFER_CONCEPTS = {
    OTHER: "PublicOfferingOrAdmissionToTrading",
    ART: "PublicOfferingOrAdmissionToTradingForAssetreferencedToken",
    EMT: "PublicOfferingOrAdmissionToTradingForEmoneyToken",
}


def _tagged_draft(tmp_path: Path, offer: str, member: str | None, regime: WhitepaperType = OTHER, *, de: bool = False):
    """The findings by rule for a draft without a MIC, whose offer field shows a text and is tagged with a
    member of the taxonomy."""
    layout = LAYOUTS[regime]
    hidden = _nn(OFFER_CONCEPTS[regime], _member(member), ' id="offer"') if member else ""
    shown = f'<span style="-ix-hidden: offer">{offer}</span>' if member else offer
    rows = {**_complete(regime), layout.offer_field: shown, layout.mic_field: "N/A"}
    whitepaper = _load(tmp_path, rows, hidden, regime)
    if de:
        whitepaper.metadata["language"] = "de"
        assert whitepaper.language == "de"
    return {finding.rule.rule_id: finding for finding in lint_whitepaper(whitepaper).findings}


@pytest.mark.parametrize("regime", list(WhitepaperType))
@pytest.mark.parametrize(
    "mic",
    [
        # The loader joins two lines of a cell, so the case of two lines is left to the test above.
        *(mic for mic in NO_MIC if "\n" not in mic),
        "{name}: N/A",
        "{german}: N/A",
        "{german} N/A",
        "XSYN",
        "{german}: XSYN",
        "requested",
        "{german} requested",
    ],
)
def test_a_draft_that_seeks_admission_without_a_code_passes_no_blocker_unseen(tmp_path, regime, mic):
    """This rule reports a market identifier code field without an answer, ITS.FIELD_FORMATS an answer that is
    no code, and neither a code, also where the field's German name runs into the answer."""
    layout = LAYOUTS[regime]
    unanswered = mic in NO_MIC or mic.endswith("N/A")
    names = {"name": FIELD_NAMES[regime][layout.mic_field], "german": FIELD_TYPES[regime][layout.mic_field].name_de}
    mic = mic.format(**names)
    answers = {**_complete(regime), layout.offer_field: "ATTR", layout.mic_field: mic}
    findings = {finding.rule.rule_id: finding for finding in _report(tmp_path, answers, regime).findings}
    reported = [bool(_on_mic(findings[rule_id], regime)) for rule_id in (RULE_ID, "ITS.FIELD_FORMATS")]
    assert reported == [unanswered, not unanswered and "XSYN" not in mic], mic


def _on_mic(finding, regime: WhitepaperType) -> list[str]:
    return [issue for issue in finding.issues if re.search(rf"\b{re.escape(LAYOUTS[regime].mic_field)}\b", issue)]


@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_the_tag_of_the_offer_field_counts_in_a_document(tmp_path, regime):
    """Without the tag, an answer that shows OTPC and is tagged ATTR would pass this rule."""
    expected = _texts(regime, ATTR_8 + FROM_FACT, ATTR_8_DE + FROM_FACT_DE)
    for offer in ("OTPC", "The issuer is seeking admission to trading."):
        assert _on_mic(_tagged_draft(tmp_path, offer, "AdmissionToTrading", regime)[RULE_ID], regime) == expected[0]
    german = _tagged_draft(tmp_path, "OTPC", "AdmissionToTrading", regime, de=True)[RULE_ID]
    assert _on_mic(german, regime) == expected[1]
    offer = _tagged_draft(tmp_path, "The token is offered to the public.", "OfferToPublic", regime)[RULE_ID]
    assert offer.status == "pass", offer.issues
    # The fact of a field that shows "N/A" does not count; the point rule of the Part reports the field.
    assert _on_mic(_tagged_draft(tmp_path, "N/A", "AdmissionToTrading", regime)[RULE_ID], regime) == []


def test_a_sentence_in_the_offer_field_is_asked_about_with_its_right_tag_or_without_one(tmp_path):
    """ITS.CODE_LISTS reads the tag, so with the right one it has nothing to say about the sentence."""
    sentence = "The issuer is seeking admission to trading."
    tagged = _tagged_draft(tmp_path, sentence, "AdmissionToTrading")
    assert not any("E.1" in issue for issue in tagged["ITS.CODE_LISTS"].issues)
    assert tagged[RULE_ID].status == "review"
    untagged = _tagged_draft(tmp_path, sentence, None)
    assert any("E.1" in issue for issue in untagged["ITS.CODE_LISTS"].issues)
    assert _on_mic(untagged[RULE_ID], OTHER) == _open(OTHER)[0]


@pytest.mark.parametrize("cell", ["<p>{0}</p><p>{1}</p>", "{0}<br/>{1}", "<ul><li>{0}</li><li>{1}</li></ul>"])
def test_a_code_and_its_name_in_two_paragraphs_are_read_as_the_code(tmp_path, cell):
    offer = _tagged_draft(tmp_path, cell.format("OTPC", "Offer to the public"), None)
    assert offer[RULE_ID].status == "pass", offer[RULE_ID].issues
    admission = _tagged_draft(tmp_path, cell.format("ATTR", "Admission to trading"), None)
    assert _on_mic(admission[RULE_ID], OTHER) == _texts(OTHER, ATTR_8, ATTR_8_DE)[0]


def _report(tmp_path: Path, answers: dict[str, str], regime: WhitepaperType, labels: dict[str, str] | None = None):
    names = {**FIELD_NAMES[regime], **(labels or {})}
    cells = "".join(
        f"<tr><td>{number}</td><td>{names.get(number, '')}</td><td>{text}</td></tr>" for number, text in answers.items()
    )
    path = tmp_path / "draft.xhtml"
    path.write_text(f"<html><body><table>{cells}</table></body></html>", encoding="utf-8")
    return lint_whitepaper(load_whitepaper(path, regime))


def _xhtml(tmp_path: Path, answers: dict[str, str], regime: WhitepaperType, labels: dict[str, str] | None = None):
    report = _report(tmp_path, answers, regime, labels)
    return next(finding for finding in report.findings if finding.rule.rule_id == RULE_ID)


@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_a_numbered_xhtml_draft_is_checked_field_by_field(tmp_path, regime):
    finding = _xhtml(tmp_path, _complete(regime), regime)
    assert finding.status == "pass", finding.issues
    layout = LAYOUTS[regime]
    finding = _xhtml(tmp_path, _with(_complete(regime), **{layout.fields[-1][1].replace(".", "_"): "TBD"}), regime)
    assert finding.status == "review"


@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_a_word_in_the_dti_field_keeps_two_blockers_open(tmp_path, regime):
    # "requested" has nine letters. The form check names the answer, this check what Art. 3(2) still asks for.
    layout = LAYOUTS[regime]
    report = _report(tmp_path, _identifiers(regime, "requested", FFG), regime)
    found = {finding.rule.rule_id: finding for finding in report.findings}
    assert found[RULE_ID].status == found["ITS.FIELD_FORMATS"].status == "review"
    assert any("Art. 3(2)" in issue for issue in found[RULE_ID].issues)
    assert any(layout.dti_field in issue for issue in found["ITS.FIELD_FORMATS"].issues)
    assert {RULE_ID, "ITS.FIELD_FORMATS"} <= {finding.rule.rule_id for finding in report.blockers}


@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_the_labels_of_a_loaded_draft_reach_the_check(tmp_path, regime):
    layout = LAYOUTS[regime]
    labels = {layout.dti_field: LANGUAGE_LABELS[0], layout.ffg_field: FIELD_NAMES[regime][layout.dti_field]}
    finding = _xhtml(tmp_path, _identifiers(regime, "English", DTI), regime, labels)
    assert finding.status == "review"
    assert any("may number its fields otherwise" in issue for issue in finding.issues)
    assert not any("holds none" in issue for issue in finding.issues)


def test_the_check_queries_no_network(tmp_path, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("network access")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    assert _xhtml(tmp_path, _complete(OTHER), OTHER).status == "pass"


def _json(tmp_path: Path, regime: WhitepaperType, sections: dict[str, str], **metadata: object):
    path = tmp_path / "draft.json"
    draft = {"title": "Synthetic draft", "type": regime.value, "sections": sections, **metadata}
    path.write_text(json.dumps(draft), encoding="utf-8")
    return lint_whitepaper(load_whitepaper(path))


@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_a_draft_without_field_numbers_does_not_run_the_check(tmp_path, regime):
    # Owner decision of 2026-11-10 (ADR 0005): no finding, so the rule is neither open nor passed.
    for sections in ({_rule(regime).section: "Synthetic characteristics and register data."}, {"risks": "Text."}):
        report = _json(tmp_path, regime, sections)
        assert RULE_ID not in {finding.rule.rule_id for finding in report.findings}
        assert RULE_ID in {rule.rule_id for rule in report.not_run}
        assert any("Delegated Regulations (EU) 2025/421 and 2025/422" in warning for warning in report.warnings)


def test_a_german_draft_without_field_numbers_gets_the_german_note(tmp_path):
    report = _json(tmp_path, OTHER, {"crypto_asset": "Text."}, language="de")
    assert RULE_ID not in {finding.rule.rule_id for finding in report.findings}
    assert any("Delegierten Verordnungen (EU) 2025/421 und 2025/422" in warning for warning in report.warnings)


def test_a_json_draft_cannot_supply_numbered_fields(tmp_path):
    # numbered_fields is reserved for the XHTML loader, so a JSON draft cannot pass the field check by itself.
    report = _json(tmp_path, OTHER, {"crypto_asset": "Synthetic text."}, numbered_fields=_complete(OTHER))
    assert RULE_ID in {rule.rule_id for rule in report.not_run}
    assert not any(f.rule.rule_id == RULE_ID for f in report.findings)


# --- Fields that say that the information is not known ----------------------------------------------------


@pytest.mark.parametrize("answer", ["Unknown", "Unknown at this time", "No information available"])
def test_unknown_gives_no_register_data(answer):
    status, issues = _check(_with(_complete(OTHER), A_1=answer), OTHER)
    assert status == "review"
    assert issues[0] == (
        "Field A.1 (Name) says that the information is not known; item 2 of the Annex to Delegated Regulation "
        "(EU) 2025/421 is listed without \u201cwhere available\u201d."
    )
    german = _check(_with(_complete(OTHER), A_1=answer), OTHER, de=True)[1][0]
    assert german.startswith("Feld A.1 gibt an, dass die Angabe nicht bekannt ist; Nr. 2 des Anhangs")
    # In a field with a data type or closed list ITS.FIELD_FORMATS or ITS.CODE_LISTS reports the answer.
    before = _check(_complete(OTHER), OTHER)
    for field in ("F_4", "F_9", "F_10", "F_18"):
        assert _check(_with(_complete(OTHER), **{field: answer}), OTHER) == before, field


def test_an_unknown_issuer_other_than_the_offeror_is_still_the_one_checked():
    # B.1 gives neither value; "Unknown" in B.2 still says that there is another issuer.
    answers = _with(_complete(OTHER), B_1="Synthetic", B_2="Unknown")
    issues = _check(answers, OTHER)[1]
    assert any(issue.startswith("Field B.2 (Name) says that the information is not known") for issue in issues)
