"""ITS.TAG_TEXT_CONSISTENCY: tagged Inline XBRL facts against the answers a reader sees (ADR 0015)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from micar_linter.ixbrl import ESMA_MICA_NAMESPACE
from micar_linter.lei import check_digits_for
from micar_linter.linter import FIELD_TEMPLATE_RULE_IDS, lint_whitepaper
from micar_linter.mica_taxonomy import (
    CONCEPT_FIELDS,
    CONCEPT_TYPES,
    ENTRY_POINT_HREFS,
    ENUMERATION_CODES,
    TABLE_CONCEPTS,
)
from micar_linter.rules import RULESETS
from micar_linter.rules.base import Severity
from micar_linter.tag_text import BOOLEAN, NUMBER, TEXT, TaggedFact, table_elements, tag_text_issues
from micar_linter.tagged_facts import boolean_value, date_value, enumeration_value
from micar_linter.template_fields import FIELD_NAMES, field_order
from micar_linter.template_types import FIELD_TYPES, MEMBER_STATES_BY_CODE, SUSTAINABILITY_FIELDS
from micar_linter.whitepaper import WhitepaperType, load_whitepaper

OTHER = WhitepaperType.OTHER
RULE_ID = "ITS.TAG_TEXT_CONSISTENCY"
ROOT = Path(__file__).resolve().parents[1]
SYNTH_LEI = "9999SYNTH0000ZZQ01" + check_digits_for("9999SYNTH0000ZZQ01")
MICA = ESMA_MICA_NAMESPACE


def _nn(concept: str, text: str, attrs: str = "") -> str:
    return f'<ix:nonNumeric name="mica:{concept}" contextRef="c"{attrs}>{text}</ix:nonNumeric>'


def _member(name: str) -> str:
    return f"{MICA}#{name}"


# A synthetic draft whose tags agree with its answers. Fictional offeror and token.
AGREEING = {
    "01": _nn("DateOfNotificationForOtherTokenWhitePaper", "2026-03-02"),
    "A.1": _nn("NameOfOtherTokenOfferor", "Meadow Labs GmbH (fictional)", ' escape="false" xml:lang="en"'),
    "A.6": _nn("OfferorsLegalEntityIdentifier", SYNTH_LEI, ' escape="false"'),
    "A.15": _nn("NewlyEstablishedOfferorsIndicator", "false"),
    "D.1": _nn("NameOfOtherTokenProject", "Meadow", ' escape="false" xml:lang="en"'),
    "E.1": '<span style="-ix-hidden: h1">ATTR</span>',
    "E.3": (
        'EUR <ix:nonFraction name="mica:FundraisingTargetExpressedInCurrency" contextRef="c" unitRef="u_eur" '
        'decimals="-5" scale="6" format="ixt:num-dot-decimal">5</ix:nonFraction> million'
    ),
}
AGREEING_HIDDEN = _nn("PublicOfferingOrAdmissionToTrading", _member("AdmissionToTrading"), ' id="h1"')


def _document(rows: dict[str, str], hidden: str = "", regime: WhitepaperType = OTHER) -> str:
    cells = "".join(
        f"<tr><td>{number}</td><td>{FIELD_NAMES[regime].get(number, '')}</td><td>{answer}</td></tr>"
        for number, answer in rows.items()
    )
    hidden_block = f"<ix:hidden>{hidden}</ix:hidden>" if hidden else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:ix="http://www.xbrl.org/2013/inlineXBRL"
      xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:link="http://www.xbrl.org/2003/linkbase"
      xmlns:xlink="http://www.w3.org/1999/xlink" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
      xmlns:iso4217="http://www.xbrl.org/2003/iso4217"
      xmlns:ixt="http://www.xbrl.org/inlineXBRL/transformation/2022-02-16" xmlns:mica="{MICA}" xml:lang="en">
  <head><title>Synthetic white paper</title></head>
  <body>
    <div style="display:none"><ix:header>
      {hidden_block}
      <ix:references><link:schemaRef xlink:type="simple" xlink:href="{ENTRY_POINT_HREFS[regime]}"/></ix:references>
      <ix:resources>
        <xbrli:context id="c">
          <xbrli:entity><xbrli:identifier scheme="http://standards.iso.org/iso/17442">{SYNTH_LEI}</xbrli:identifier></xbrli:entity>
          <xbrli:period><xbrli:instant>2026-03-02</xbrli:instant></xbrli:period>
        </xbrli:context>
        <xbrli:unit id="u_eur"><xbrli:measure>iso4217:EUR</xbrli:measure></xbrli:unit>
      </ix:resources>
    </ix:header></div>
    <table>{cells}</table>
  </body>
</html>"""


def _load(tmp_path: Path, rows: dict[str, str], hidden: str = AGREEING_HIDDEN, regime: WhitepaperType = OTHER):
    path = tmp_path / "draft.xhtml"
    path.write_text(_document(rows, hidden, regime), encoding="utf-8")
    return load_whitepaper(path, regime)


def _finding(tmp_path: Path, rows: dict[str, str], hidden: str = AGREEING_HIDDEN):
    report = lint_whitepaper(_load(tmp_path, rows, hidden))
    return next(finding for finding in report.findings if finding.rule.rule_id == RULE_ID)


# --- The rule ------------------------------------------------------------------------------------------------


def test_every_regime_runs_the_rule_once_as_a_field_only_major_rule():
    for regime in WhitepaperType:
        rules = [rule for rule in RULESETS[regime] if rule.rule_id == RULE_ID]
        assert len(rules) == 1, regime
        assert rules[0].severity is Severity.MAJOR
    assert RULE_ID in FIELD_TEMPLATE_RULE_IDS


def test_a_draft_without_field_numbers_does_not_run_the_rule():
    report = lint_whitepaper(load_whitepaper(ROOT / "examples" / "other-crypto-asset.json"))
    assert RULE_ID in {rule.rule_id for rule in report.not_run}
    assert all(finding.rule.rule_id != RULE_ID for finding in report.findings)


def test_a_json_draft_cannot_supply_tagged_facts(tmp_path: Path):
    path = tmp_path / "draft.json"
    draft = {"title": "Synthetic", "type": "other", "sections": {}, "tagged_facts": [], "numbered_fields": {}}
    path.write_text(json.dumps(draft), encoding="utf-8")
    whitepaper = load_whitepaper(path)
    assert "tagged_facts" not in whitepaper.metadata
    assert "numbered_fields" not in whitepaper.metadata


def test_tags_that_agree_with_the_answers_pass(tmp_path: Path):
    whitepaper = _load(tmp_path, AGREEING)
    facts = whitepaper.metadata["tagged_facts"]
    assert {fact.field for fact in facts} == {"01", "A.1", "A.6", "A.15", "D.1", "E.1", "E.3"}
    finding = _finding(tmp_path, AGREEING)
    assert finding.status == "pass", finding.issues


def test_a_numbered_draft_without_tags_is_missing():
    whitepaper = load_whitepaper(ROOT / "examples" / "numbered-other-draft.xhtml", OTHER)
    assert whitepaper.metadata["tagged_facts"] == ()
    finding = next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == RULE_ID)
    assert finding.status == "missing"
    assert "No fact in the file is tagged with an element of Table 2" in finding.issues[0]


def test_a_file_that_is_no_well_formed_xml_leaves_the_tags_unread(tmp_path: Path):
    path = tmp_path / "draft.xhtml"
    path.write_text(_document(AGREEING, AGREEING_HIDDEN).replace("<table>", "<table><br>"), encoding="utf-8")
    whitepaper = load_whitepaper(path, OTHER)
    assert "tagged_facts" not in whitepaper.metadata
    finding = next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == RULE_ID)
    assert finding.status == "missing"
    assert "could not be read" in finding.issues[0]


# --- Values ----------------------------------------------------------------------------------------------------


def test_a_hidden_flag_that_contradicts_the_answer_is_reported(tmp_path: Path):
    rows = {**AGREEING, "A.15": '<span style="-ix-hidden: h2">false</span>'}
    hidden = AGREEING_HIDDEN + _nn("NewlyEstablishedOfferorsIndicator", "true", ' id="h2"')
    finding = _finding(tmp_path, rows, hidden)
    assert finding.status == "review"
    assert any("A.15 (true or false)" in issue for issue in finding.issues)


def test_a_fixed_true_format_on_a_false_answer_is_reported(tmp_path: Path):
    rows = {**AGREEING, "A.15": _nn("NewlyEstablishedOfferorsIndicator", "false", ' format="ixt:fixed-true"')}
    finding = _finding(tmp_path, rows)
    assert finding.status == "review"
    assert any("A.15 (true or false)" in issue for issue in finding.issues)


def test_a_date_format_that_swaps_day_and_month_is_reported(tmp_path: Path):
    rows = {**AGREEING, "01": _nn("DateOfNotificationForOtherTokenWhitePaper", "2026-03-02", ' format="ixt:date-year-day-month"')}
    finding = _finding(tmp_path, rows)
    assert finding.status == "review"
    assert any("01 (date)" in issue for issue in finding.issues)


def test_an_enumeration_member_that_differs_from_the_answer_code_is_reported(tmp_path: Path):
    rows = {**AGREEING, "E.1": '<span style="-ix-hidden: h1">OTPC</span>'}
    assert _finding(tmp_path, rows).status == "review"
    # The taxonomy labels OfferToPublic "OTCP"; the template's code is OTPC, which the member carries here.
    hidden = _nn("PublicOfferingOrAdmissionToTrading", _member("OfferToPublic"), ' id="h1"')
    assert _finding(tmp_path, rows, hidden).status == "pass"


def test_host_member_states_compare_as_a_set(tmp_path: Path):
    states = " ".join(_member(name) for name in ("GermanyMemberState", "AustriaMemberState"))
    hidden = AGREEING_HIDDEN + _nn("OtherTokenHostMemberStates", states, ' id="h3"')
    rows = {**AGREEING, "F.19": '<span style="-ix-hidden: h3">AT, DE</span>'}
    assert _finding(tmp_path, rows, hidden).status == "pass"
    rows["F.19"] = '<span style="-ix-hidden: h3">DE</span>'
    finding = _finding(tmp_path, rows, hidden)
    assert any("F.19 (code)" in issue for issue in finding.issues)


@pytest.mark.parametrize(
    ("answer", "status"),
    [
        ("EUR {} million", "pass"),
        ("{} Mio. EUR", "pass"),
        ("EUR {}", "review"),
    ],
)
def test_a_scaled_number_needs_a_word_for_its_magnitude(tmp_path: Path, answer: str, status: str):
    fact = (
        '<ix:nonFraction name="mica:FundraisingTargetExpressedInCurrency" contextRef="c" unitRef="u_eur" '
        'decimals="-5" scale="6">5</ix:nonFraction>'
    )
    finding = _finding(tmp_path, {**AGREEING, "E.3": answer.format(fact)})
    assert finding.status == status
    if status == "review":
        assert any("E.3" in issue and "@scale" in issue for issue in finding.issues)


def test_a_negative_number_needs_a_minus_sign(tmp_path: Path):
    fact = (
        '<ix:nonFraction name="mica:FundraisingTargetExpressedInCurrency" contextRef="c" unitRef="u_eur" '
        'decimals="0" sign="-">500</ix:nonFraction>'
    )
    finding = _finding(tmp_path, {**AGREEING, "E.3": f"EUR {fact}"})
    assert any("@sign" in issue for issue in finding.issues)
    assert _finding(tmp_path, {**AGREEING, "E.3": f"EUR -{fact}"}).status == "pass"


def test_a_hidden_number_with_other_digits_is_reported(tmp_path: Path):
    fact = (
        '<ix:nonFraction id="h4" name="mica:FundraisingTargetExpressedInCurrency" contextRef="c" '
        'unitRef="u_eur" decimals="0">4500000</ix:nonFraction>'
    )
    rows = {**AGREEING, "E.3": '<span style="-ix-hidden: h4">EUR 5 million</span>'}
    finding = _finding(tmp_path, rows, AGREEING_HIDDEN + fact)
    assert any("E.3 (number)" in issue for issue in finding.issues)
    assert _finding(tmp_path, rows, AGREEING_HIDDEN + fact.replace("4500000", "5000000")).status == "pass"


# --- Place, hidden text, nil, untagged and partly tagged answers ------------------------------------------------


def test_a_tag_on_another_fields_answer_is_reported(tmp_path: Path):
    rows = {
        **AGREEING,
        "A.1": "Meadow Labs GmbH (fictional)",
        "A.2": _nn("NameOfOtherTokenOfferor", "Limited liability company", ' escape="false" xml:lang="en"'),
    }
    finding = _finding(tmp_path, rows)
    assert finding.status == "review"
    text = " ".join(finding.issues)
    assert "Field A.1: The tagged text of a fact does not appear in the answer" in text
    assert "Field A.2: The field is answered, but no fact tags the answer." in text


def test_a_hidden_text_the_answer_does_not_show_is_reported(tmp_path: Path):
    rows = {**AGREEING, "A.1": '<span style="-ix-hidden: h5">Meadow Labs GmbH (fictional)</span>'}
    hidden = AGREEING_HIDDEN + _nn("NameOfOtherTokenOfferor", "Field Labs AG", ' id="h5" escape="false" xml:lang="en"')
    finding = _finding(tmp_path, rows, hidden)
    assert any("Field A.1: A hidden fact holds a text or LEI" in issue for issue in finding.issues)


def test_a_nil_fact_on_a_typed_answer_is_reported(tmp_path: Path):
    nil = '<ix:nonNumeric name="mica:OfferorsRegistrationDate" contextRef="c" xsi:nil="true"/>'
    finding = _finding(tmp_path, {**AGREEING, "A.5": f"2020-01-15{nil}"})
    assert any("Field A.5: The field is answered, but its fact is nil" in issue for issue in finding.issues)
    # A free-text answer that explains why there is no value, and "N/A", go with a nil fact.
    legal_form = '<ix:nonNumeric name="mica:OfferorsLegalForm" contextRef="c" xsi:nil="true"/>'
    rows = {**AGREEING, "A.2": f"The offeror has no legal form of its own.{legal_form}", "A.5": f"N/A{nil}"}
    assert _finding(tmp_path, rows).status == "pass"


def test_a_field_declined_in_prose_needs_no_fact(tmp_path: Path):
    rows = {**AGREEING, "C.1": "Not applicable, as the offeror operates no trading platform."}
    assert _finding(tmp_path, rows).status == "pass"
    for declined in ("This field does not apply.", "Not available."):
        assert _finding(tmp_path, {**AGREEING, "C.1": declined}).status == "pass", declined
    rows["C.1"] = "Synthetic Exchange Europe S.A. (fictional)"
    finding = _finding(tmp_path, rows)
    assert any("Field C.1: The field is answered, but no fact tags the answer." in issue for issue in finding.issues)


def test_hidden_text_shown_elsewhere_and_subdivision_codes_are_not_reported(tmp_path: Path):
    rows = {**AGREEING, "A.3": '<span style="-ix-hidden: h6">Wiesenweg 1, 60311 Frankfurt am Main, Hesse</span>'}
    hidden = (
        AGREEING_HIDDEN
        + _nn("OfferorsRegisteredAddress", "Wiesenweg 1, 60311 Frankfurt am Main", ' id="h6" escape="false" xml:lang="en"')
        + _nn("OfferorsRegisteredCountrySubdivision", "DE-HE", ' escape="false" xml:lang="en"')
    )
    assert _finding(tmp_path, rows, hidden).status == "pass"


def test_a_text_block_that_tags_part_of_a_long_answer_is_reported(tmp_path: Path):
    tagged = "The project builds a fictional marketplace for garden supplies."
    untagged = (
        " Its purpose is to reward repeat buyers, and the business model rests on marketplace commissions "
        "paid by sellers, collected monthly by the fictional operator."
    )
    concept = "DescriptionOfOtherTokenProjectExplanatory"
    rows = {**AGREEING, "D.4": f"<p>{_nn(concept, tagged, ' escape=\"true\" xml:lang=\"en\"')}{untagged}</p>"}
    finding = _finding(tmp_path, rows)
    assert any("Field D.4: The text facts cover less than half" in issue for issue in finding.issues)
    rows["D.4"] = f"<p>{_nn(concept, tagged + untagged, ' escape=\"true\" xml:lang=\"en\"')}</p>"
    assert _finding(tmp_path, rows).status == "pass"


def test_a_continuation_counts_toward_the_tagged_text(tmp_path: Path):
    concept = "DescriptionOfOtherTokenProjectExplanatory"
    first = "The project builds a fictional marketplace for garden supplies and rewards repeat buyers."
    second = "The business model rests on marketplace commissions paid by sellers every month."
    attrs = ' escape="true" xml:lang="en" continuedAt="k1"'
    rows = {
        **AGREEING,
        "D.4": f'<p>{_nn(concept, first, attrs)}</p><p><ix:continuation id="k1">{second}</ix:continuation></p>',
    }
    assert _finding(tmp_path, rows).status == "pass"


def test_no_issue_quotes_the_draft(tmp_path: Path):
    rows = {**AGREEING, "A.1": '<span style="-ix-hidden: h5">Meadow Labs GmbH (fictional)</span>', "A.2": "Unique Legal Form"}
    hidden = AGREEING_HIDDEN + _nn("NameOfOtherTokenOfferor", "Field Labs AG", ' id="h5" escape="false" xml:lang="en"')
    finding = _finding(tmp_path, rows, hidden)
    text = " ".join(finding.issues)
    for draft_text in ("Meadow", "Field Labs", "Unique Legal Form", SYNTH_LEI):
        assert draft_text not in text


# --- The comparison on its own -----------------------------------------------------------------------------------


def test_lists_name_ten_fields_and_count_the_rest_in_german():
    answers = {f"G.{number}": "Ein Text" for number in range(1, 13)}
    status, issues = tag_text_issues(
        (TaggedFact("NameOfOtherTokenOfferor", "A.1", TEXT, "x", "x", False),), answers, {}, OTHER, True
    )
    assert status == "review"
    untagged = next(issue for issue in issues if "kein Fakt zeichnet" in issue)
    assert untagged.startswith("Felder G.1, G.2, G.3, G.4, G.5, G.6, G.7, G.8, G.9, G.10 und 2 weitere: Das Feld")


def test_a_hidden_value_for_a_field_the_draft_does_not_show_is_reported():
    facts = (
        TaggedFact("NewlyEstablishedOfferorsIndicator", "A.15", BOOLEAN, "true", "", True),
        TaggedFact("FundraisingTargetExpressedInCurrency", "E.3", NUMBER, "5000000", "", True),
    )
    # A.15 answers "N/A": nothing to compare. E.3 is not in the draft at all.
    status, issues = tag_text_issues(facts, {"A.15": "N/A"}, {}, OTHER, False)
    assert status == "review"
    assert issues == ("Field E.3 (number): The tagged value differs from the value the answer shows, or the answer shows none.",)


def test_a_fact_placed_only_where_the_layout_lost_its_text_is_not_reported():
    fact = TaggedFact("DescriptionOfOtherTokenProjectExplanatory", "D.4", TEXT, "x", "Text the field reader lost.", False)
    answers = {"D.4": "The first part of the answer.", "D.5": "Another answer."}
    assert tag_text_issues((fact,), answers, {}, OTHER, False, "") == (
        "review",
        (
            "Field D.5: The field is answered, but no fact tags the answer. Elements of Table 2 of the ESMA MiCA "
            "taxonomy for the field: D.5 (BusinessAddressOfPersonInvolvedInImplementationOfOtherToken, "
            "DomicileOfCompanyOfPersonInvolvedInImplementationOfOtherToken, "
            "NameOfPersonInvolvedInImplementationOfOtherToken, TypeOfPersonInvolvedInImplementationOfOtherToken). "
            "Where more than one element is named, which of them the answer needs is not checked here.",
        ),
    )


# --- The elements named for an untagged field --------------------------------------------------------------------

# A fact of Table 2 on another field, so the comparison runs and the fields under test stay untagged.
_OFFEROR_NAME = TaggedFact("NameOfOtherTokenOfferor", "A.1", TEXT, "x", "x", False)
_SEVERAL = " Where more than one element is named, which of them the answer needs is not checked here."


def test_an_untagged_field_names_the_element_of_its_table(tmp_path: Path):
    """Through the loader: the issue names the one element Table 2 has for field A.2, and nothing else."""
    finding = _finding(tmp_path, {**AGREEING, "A.2": "Limited liability company"})
    assert finding.status == "review"
    assert finding.issues == (
        "Field A.2: The field is answered, but no fact tags the answer. Elements of Table 2 of the ESMA MiCA "
        "taxonomy for the field: A.2 (OfferorsLegalForm).",
    )


def test_a_field_with_several_elements_names_them_all_and_says_what_is_not_checked():
    status, issues = tag_text_issues((_OFFEROR_NAME,), {"A.1": "x", "E.3": "EUR 5 million"}, {}, OTHER, False)
    assert status == "review"
    assert issues == (
        "Field E.3: The field is answered, but no fact tags the answer. Elements of Table 2 of the ESMA MiCA "
        "taxonomy for the field: E.3 (FundraisingTargetExpressedInCurrency, FundraisingTargetExpressedInUnits, "
        "FundraisingTargetExpressedInUnitsDigitalTokenIdentifier)." + _SEVERAL,
    )
    # Fields with one element each carry no such sentence.
    _status, single = tag_text_issues((_OFFEROR_NAME,), {"A.1": "x", "A.2": "y", "C.1": "z"}, {}, OTHER, False)
    assert single == (
        "Fields A.2, C.1: The field is answered, but no fact tags the answer. Elements of Table 2 of the ESMA "
        "MiCA taxonomy for the field: A.2 (OfferorsLegalForm), C.1 (NameOfOtherTokenOperator).",
    )


def test_the_elements_of_untagged_fields_are_listed_in_german_up_to_ten_fields():
    answers = {f"G.{number}": "Ein Text" for number in range(1, 13)}
    _status, issues = tag_text_issues((_OFFEROR_NAME,), answers, {}, OTHER, True)
    assert len(issues) == 1
    assert issues[0].startswith(
        "Felder G.1, G.2, G.3, G.4, G.5, G.6, G.7, G.8, G.9, G.10 und 2 weitere: Das Feld ist beantwortet, aber "
        "kein Fakt zeichnet die Antwort aus. Elemente der Tabelle 2 der ESMA-Taxonomie für MiCA zu dem Feld: "
        "G.1 (InformationAboutPurchaserRightsAndObligationsExplanatory), G.2 ("
    )
    assert issues[0].endswith("G.10 (OtherTokensPurchaseOrSaleModalitiesExplanatory) und 2 weitere.")
    # G.11 and G.12 are counted, not named: their elements stay out of the issue.
    assert "OtherTokensTransferRestrictionsExplanatory" not in issues[0]
    assert "SupplyAdjustmentProtocolsIndicator" not in issues[0]
    # D.5 has four elements, so with it among the listed fields the German sentence on several elements follows.
    _status, several = tag_text_issues((_OFFEROR_NAME,), {"D.5": "Ein Text"}, {}, OTHER, True)
    assert several[0].endswith(
        "TypeOfPersonInvolvedInImplementationOfOtherToken). Wo mehrere Elemente genannt sind, wird hier nicht "
        "geprüft, welche davon die Antwort braucht."
    )


def test_a_field_with_several_elements_beyond_the_ten_listed_adds_no_sentence():
    # A.2, A.4, A.5, A.6, A.7 ... in table order: ten fields with one element each, then E.3 with three.
    single = [number for number in sorted(table_elements(OTHER), key=field_order) if len(table_elements(OTHER)[number]) == 1]
    first_ten = [number for number in single if field_order(number) < field_order("E.3")][:10]
    assert len(first_ten) == 10
    answers = {number: "An answer" for number in (*first_ten, "E.3")}
    fact = TaggedFact("OfferorsWebsite", "zz", TEXT, "x", "x", False)
    _status, issues = tag_text_issues((fact,), answers, {}, OTHER, False)
    untagged = next(issue for issue in issues if "no fact tags the answer" in issue)
    assert untagged.endswith(" and 1 more.")
    assert "FundraisingTargetExpressedInCurrency" not in untagged


@pytest.mark.parametrize(("regime", "table"), [(OTHER, 2), (WhitepaperType.ART, 3), (WhitepaperType.EMT, 4)])
def test_the_elements_named_are_the_elements_the_taxonomy_data_gives_the_field(regime: WhitepaperType, table: int):
    """No element is invented: for every field of every table the issue names exactly the elements of
    TABLE_CONCEPTS whose field CONCEPT_FIELDS gives as that field, each a concrete concept of the taxonomy."""
    elements = table_elements(regime)
    assert set(elements) == {CONCEPT_FIELDS[concept] for concept in TABLE_CONCEPTS[regime]}
    assert sorted(name for names in elements.values() for name in names) == sorted(TABLE_CONCEPTS[regime])
    # A fact on a field number no table has, so every field of the table can be the untagged one.
    fact = TaggedFact("NameOfOtherTokenOfferor", "zz", TEXT, "x", "x", False)
    for number, names in elements.items():
        expected = {concept for concept in TABLE_CONCEPTS[regime] if CONCEPT_FIELDS[concept] == number}
        assert names == expected and expected, number
        assert expected <= set(CONCEPT_TYPES), number
        status, issues = tag_text_issues((fact,), {number: "An answer"}, {}, regime, False)
        assert status == "review", number
        assert issues == (
            f"Field {number}: The field is answered, but no fact tags the answer. Elements of Table {table} of "
            f"the ESMA MiCA taxonomy for the field: {number} ({', '.join(sorted(expected))})."
            + (_SEVERAL if len(expected) > 1 else ""),
        ), number


def test_a_field_no_table_has_is_not_reported_as_untagged():
    # Field 09 is in Table 2 alone, and "X.1" in none: an answer under a number outside the table names nothing.
    assert "09" in table_elements(OTHER) and "09" not in table_elements(WhitepaperType.EMT)
    for regime, number in ((WhitepaperType.EMT, "09"), (OTHER, "X.1")):
        fact = TaggedFact("NameOfOtherTokenOfferor", "zz", TEXT, "x", "x", False)
        assert tag_text_issues((fact,), {number: "An answer"}, {}, regime, False) == ("pass", ())


def test_the_untagged_issue_does_not_depend_on_the_order_of_the_answers():
    numbers = ["G.3", "A.2", "E.3", "D.5", "C.1"]
    forward = tag_text_issues((_OFFEROR_NAME,), {number: "An answer" for number in numbers}, {}, OTHER, False)
    backward = tag_text_issues((_OFFEROR_NAME,), {number: "An answer" for number in reversed(numbers)}, {}, OTHER, False)
    assert forward == backward
    assert forward[1][0].startswith("Fields A.2, C.1, D.5, E.3, G.3: ")


def test_the_untagged_issue_names_no_text_of_the_answer():
    answers = {"A.1": "x", "A.2": "Unique Legal Form 4711", "E.3": "Singular amount 987654"}
    _status, issues = tag_text_issues((_OFFEROR_NAME,), answers, {}, OTHER, False)
    text = " ".join(issues)
    assert "Unique" not in text and "4711" not in text and "Singular" not in text and "987654" not in text


def test_no_fact_gives_missing_in_both_languages():
    assert tag_text_issues((), {}, {}, OTHER, False)[0] == "missing"
    status, issues = tag_text_issues((), {}, {}, WhitepaperType.EMT, True)
    assert status == "missing" and "Tabelle 4" in issues[0]


@pytest.mark.parametrize(
    ("fmt", "text", "value"),
    [
        ("", "2026-03-02", "2026-03-02"),
        ("", "2 March 2026", None),
        ("date-day-month-year", "02/03/2026", "2026-03-02"),
        ("date-month-day-year", "03/02/2026", "2026-03-02"),
        ("date-year-day-month", "2026-03-02", "2026-02-03"),
        ("date-day-monthname-year-en", "2 March 2026", "2026-03-02"),
        ("date-day-monthname-year-de", "2. März 2026", "2026-03-02"),
        ("date-monthname-day-year-en", "March 2, 2026", "2026-03-02"),
        ("date-year-monthname-day", "2026 Mar 2", "2026-03-02"),
        ("date-day-month-year", "31/02/2026", None),
        ("date-day-month-year", "02/03/26", None),
        ("date-ymd-other", "2026-03-02", None),
    ],
)
def test_date_values(fmt: str, text: str, value: str | None):
    assert date_value(fmt, text) == value


def test_boolean_and_enumeration_values():
    assert boolean_value("fixed-true", "false") == "true"
    assert boolean_value("fixed-false", "anything") == "false"
    assert boolean_value("", " TRUE ") == "true"
    assert boolean_value("", "0") == "false"
    assert boolean_value("boolballotbox", "x") is None
    members = f"{_member('GermanyMemberState')} {_member('GreeceMemberState')}"
    assert enumeration_value(members) == "DE GR"
    assert enumeration_value("https://xbrl.org/2024/iso3166#EL http://www.xbrl.org/2003/iso4217#EUR") == "EUR GR"
    assert enumeration_value(_member("FederalFinancialSupervisoryAuthorityBaFin")) is None
    assert enumeration_value("") is None


# --- The taxonomy maps -------------------------------------------------------------------------------------------


def test_every_concept_of_each_table_has_a_field_of_that_table():
    for regime, concepts in TABLE_CONCEPTS.items():
        fields = {CONCEPT_FIELDS[concept] for concept in concepts}
        named = set(FIELD_NAMES[regime])
        # Field 09 of Table 2 has no name in the Official Journal (template_fields.py); S.* are the indicators.
        extra = fields - named - set(SUSTAINABILITY_FIELDS)
        assert extra == ({"09"} if regime is OTHER else set()), regime
        assert named <= fields, regime


def test_enumeration_codes_are_codes_of_the_template():
    allowed = {code for regime in WhitepaperType for field in FIELD_TYPES[regime].values() for code in field.codes}
    states = {"GR" if code == "EL" else code for code in MEMBER_STATES_BY_CODE}
    for member, code in ENUMERATION_CODES.items():
        assert code in allowed | states, member
    assert ENUMERATION_CODES["OfferToPublic"] == "OTPC"
    assert ENUMERATION_CODES["AllTypesOfInvestors"] == "ALL"
