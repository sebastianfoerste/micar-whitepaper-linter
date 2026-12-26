"""The language whose terms the rules apply, as the report names it (Whitepaper.rule_language).

The rules have listed terms and patterns in English and German only. The report says which ones were applied and
why, and warns where a draft reads as a text in neither language. Neither changes a finding.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from micar_linter.cli import main
from micar_linter.linter import lint_explanation, lint_marketing, lint_whitepaper, other_language_note
from micar_linter.report import render_json, render_text
from micar_linter.whitepaper import (
    RuleLanguage,
    Whitepaper,
    WhitepaperType,
    load_explanation,
    load_marketing_communication,
    load_whitepaper,
)

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
NOTE_START = "The draft's sections hold few of the common English and German words"

# Synthetic texts about a fictional token. They hold no wording of a white paper and no term of a rule set.
ENGLISH = (
    "This document describes a fictional token and the rights attached to it. The offeror is a fictional company "
    "established in a Member State. Holders can transfer the token on the network, but they receive no share of "
    "the profits. "
)
GERMAN = (
    "Dieses Dokument beschreibt einen fiktiven Token und die damit verbundenen Rechte. Der Anbieter ist eine "
    "fiktive Gesellschaft mit Sitz in einem Mitgliedstaat. Die Inhaber können den Token im Netzwerk übertragen, "
    "erhalten aber keinen Anteil am Gewinn. "
)
OTHERS = {
    "french": (
        "Le présent document décrit un jeton fictif et les droits qui y sont attachés. Une société fictive établie "
        "dans un État membre propose le jeton. Les détenteurs peuvent transférer le jeton sur le réseau, mais ils "
        "ne reçoivent aucune part des bénéfices. "
    ),
    "spanish": (
        "El presente documento describe una ficha ficticia y los derechos que lleva aparejados. Una sociedad "
        "ficticia establecida en un Estado miembro ofrece la ficha. Los titulares pueden transferir la ficha en la "
        "red, pero no reciben ninguna parte de los beneficios. "
    ),
    "italian": (
        "Il presente documento descrive un gettone fittizio e i diritti che vi sono connessi. Una società fittizia "
        "stabilita in uno Stato membro offre il gettone. I possessori possono trasferire il gettone sulla rete, ma "
        "non ricevono alcuna parte degli utili. "
    ),
    "polish": (
        "Niniejszy dokument opisuje fikcyjny token i związane z nim prawa. Fikcyjna spółka z siedzibą w państwie "
        "członkowskim oferuje token. Posiadacze mogą przenosić token w sieci, ale nie otrzymują udziału w zyskach. "
    ),
    "greek": (
        "Έγγραφο που περιγράφει ένα φανταστικό διακριτικό και τα δικαιώματα που συνδέονται με αυτό. Κάποια "
        "φανταστική εταιρεία εγκατεστημένη σε κράτος μέλος προσφέρει το διακριτικό. "
    ),
}


def _draft(text: str, **metadata: object) -> Whitepaper:
    return Whitepaper("Synthetic draft", WhitepaperType.OTHER, {"summary": text}, dict(metadata))


def _notes(whitepaper: Whitepaper) -> list[str]:
    return [warning for warning in lint_whitepaper(whitepaper).warnings if warning.startswith(NOTE_START)]


@pytest.mark.parametrize(("text", "language"), [(ENGLISH, "en"), (GERMAN, "de")])
def test_a_text_in_english_or_german_is_detected_without_a_warning(text: str, language: str):
    draft = _draft(text * 5)
    assert draft.rule_language == RuleLanguage(applied=language, basis="detected", neither=False)
    assert _notes(draft) == []


@pytest.mark.parametrize("name", sorted(OTHERS))
def test_a_text_in_another_language_gives_one_warning_that_quotes_nothing(name: str):
    draft = _draft(OTHERS[name] * 5)
    assert draft.rule_language.neither is True
    assert draft.language == "en"
    notes = _notes(draft)
    assert notes == [other_language_note(draft.rule_language)]
    assert "the English ones were applied" in notes[0]
    # The note is a fixed sentence, the same for every draft.
    assert notes[0] == other_language_note(RuleLanguage("en", "default", True))


def test_the_warning_names_the_german_terms_where_they_are_applied():
    notes = _notes(_draft(OTHERS["french"] * 5, language="de"))
    assert len(notes) == 1
    assert "the German ones were applied" in notes[0]


def test_a_stated_language_is_reported_as_stated():
    assert _draft(GERMAN * 5, language="en").rule_language == RuleLanguage("en", "stated", False)
    # A language the rules have no terms for is no statement the linter reads: the wording decides, as before.
    assert _draft(GERMAN * 5, language="fr").rule_language == RuleLanguage("de", "detected", False)


@pytest.mark.parametrize("text", ["", "TBD", "4711 0815", "der the"])
def test_no_or_as_many_words_of_both_languages_give_the_default(text: str):
    assert _draft(text).rule_language == RuleLanguage("en", "default", False)


def test_a_short_text_gives_no_warning():
    # Below 100 words a list of names or a heading says nothing about the language. Numbers are no words.
    word = "exemple "
    assert _draft(word * 99).rule_language.neither is False
    assert _draft(word * 99 + "12 345 " * 50).rule_language.neither is False
    assert _draft(word * 100).rule_language.neither is True


def test_the_share_of_common_words_decides_at_five_percent():
    assert _draft("exemple " * 95 + "the " * 5).rule_language.neither is False
    assert _draft("exemple " * 96 + "the " * 4).rule_language.neither is True


def test_a_draft_in_two_languages_with_enough_english_gives_no_warning():
    assert _draft(ENGLISH * 5 + OTHERS["french"] * 5).rule_language.neither is False


def test_a_section_that_is_no_text_does_not_stop_the_report():
    draft = Whitepaper("Synthetic draft", WhitepaperType.OTHER, {"summary": 7, "language": None}, {"language": "de"})
    assert draft.rule_language == RuleLanguage("de", "stated", False)


@pytest.mark.parametrize("name", sorted(OTHERS))
@pytest.mark.parametrize("regime", list(WhitepaperType))
def test_the_report_of_the_language_changes_no_finding(name: str, regime: WhitepaperType):
    """The findings are those of the language the draft had before the report named it, stated or not."""
    draft = replace(_draft(OTHERS[name] * 5), type=regime)
    stated = replace(draft, metadata={"language": draft.language})
    assert lint_whitepaper(draft).findings == lint_whitepaper(stated).findings


@pytest.mark.parametrize(
    "name", ["art-stablecoin.json", "emt-token.json", "other-crypto-asset.json", "incomplete.json", "sample-draft.xhtml"]
)
def test_the_examples_are_read_as_english_without_a_warning(name: str):
    whitepaper = load_whitepaper(EXAMPLES / name, None if name.endswith(".json") else WhitepaperType.OTHER)
    assert whitepaper.rule_language == RuleLanguage("en", "detected", False)
    assert _notes(whitepaper) == []


def test_the_json_report_names_the_language_and_the_text_report_shows_the_warning(tmp_path: Path, capsys):
    path = tmp_path / "draft.json"
    path.write_text(
        json.dumps({"title": "Synthetic draft", "type": "other", "sections": {"summary": OTHERS["french"] * 5}}),
        encoding="utf-8",
    )
    assert main([str(path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["rule_language"] == {"applied": "en", "basis": "default"}
    assert any(warning.startswith(NOTE_START) for warning in payload["warnings"])

    assert main([str(path), "--json", "--lang", "de"]) == 0
    assert json.loads(capsys.readouterr().out)["rule_language"] == {"applied": "de", "basis": "stated"}

    assert NOTE_START in render_text(lint_whitepaper(load_whitepaper(path)))


def test_reports_of_other_documents_name_no_rule_language():
    """Marketing communications and explanations have rules of their own, some of which read both languages."""
    marketing = lint_marketing(load_marketing_communication(EXAMPLES / "marketing-other.md"))
    explanation = lint_explanation(load_explanation(EXAMPLES / "explanation-other.md"))
    for report in (marketing, explanation):
        assert report.rule_language is None
        assert "rule_language" not in json.loads(render_json(report))
