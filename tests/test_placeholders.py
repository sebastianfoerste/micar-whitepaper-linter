"""A placeholder is not an answer. "TBD", "TBA", "[●]", "[...]", "[insert date]", "XX", "to be confirmed",
"noch offen" and the like as the whole content of a numbered field or a section read as missing, not as a
thin answer under review."""

from pathlib import Path

import pytest

from micar_linter.linter import lint_whitepaper
from micar_linter.numbered_fields import extract_numbered_fields
from micar_linter.placeholders import (
    declined,
    is_not_applicable,
    is_placeholder,
    not_known,
    opens_not_applicable,
)
from micar_linter.whitepaper import Whitepaper, WhitepaperType, load_whitepaper

PLACEHOLDERS = [
    "TBD",
    "TBC",
    "[●]",
    "[•]",
    "to be confirmed",
    "To be determined.",
    "tbd.",
    "TBA",
    "t.b.d.",
    "T.B.C.",
    "to be announced",
    "To be advised.",
    "to be provided",
    "[...]",
    "[…]",
    "[insert date]",
    "[Insert name of the issuer]",
    "[XX]",
    "XX",
    "noch offen",
    "Folgt.",
    "wird nachgereicht",
    "N.N.",
]


def _numbered_draft(
    tmp_path: Path, risk_answer: str, second_risk_answer: str | None = None, language: str = "English"
) -> Path:
    """A numbered-field draft for an invented issuer whose Part I risk fields hold the given answers."""
    rows = "".join(
        f"<tr><td>{number}</td><td>{label}</td><td>{content}</td></tr>"
        for number, label, content in [
            ("A.1", "Name", "Quillmoor Ledger S.A."),
            ("D.1", "Crypto-asset project name", "Quillmoor shared ledger"),
            ("F.12", "Language or languages of the crypto-asset white paper", language),
            ("H.1", "Distributed ledger technology", "A permissioned ledger run by five validating nodes."),
            ("I.1", "Offer-related risks", risk_answer),
            (
                "I.2",
                "Technology-related risks",
                risk_answer if second_risk_answer is None else second_risk_answer,
            ),
        ]
    )
    path = tmp_path / "quillmoor.xhtml"
    path.write_text(f"<html><body><table>{rows}</table></body></html>", encoding="utf-8")
    return path


@pytest.mark.parametrize("placeholder", PLACEHOLDERS)
def test_a_numbered_field_holding_a_placeholder_is_unanswered(tmp_path: Path, placeholder: str):
    path = _numbered_draft(tmp_path, placeholder)

    fields = {field.field_id: field for field in extract_numbered_fields(path)}
    assert fields["A.1"].answered
    assert not fields["I.1"].answered
    assert not fields["I.2"].answered

    report = lint_whitepaper(load_whitepaper(path, WhitepaperType.OTHER))
    risks = next(finding for finding in report.findings if finding.rule.rule_id == "ANNEX_I.I")
    assert risks.status == "missing"
    # A placeholder is not a statement that the part does not apply.
    assert not any(warning.startswith("Part I:") for warning in report.warnings)


@pytest.mark.parametrize("text", [*PLACEHOLDERS, "TBD\nTBC", "[TBD]"])
def test_a_section_of_placeholders_is_missing(text: str):
    whitepaper = Whitepaper(
        title="Quillmoor draft", type=WhitepaperType.OTHER, sections={"notification_date": text}, metadata={}
    )
    report = lint_whitepaper(whitepaper)
    finding = next(f for f in report.findings if f.rule.rule_id == "COMMON.NOTIFICATION_DATE")
    assert (finding.status, finding.word_count) == ("missing", 0)


@pytest.mark.parametrize(
    "text",
    [
        "Date of notification: 2 March 2026.",
        "Date of notification: TBD",
        "N/A",
        "The launch date is to be confirmed by the board in 2026.",
        "2 March 2026",
        "English",
        "TBC Freight Lines",
        "XXL Logistics GmbH",
        "Folgt der Satzung der Quillmoor Ledger S.A.",
        "Wird nachgereicht bis 2 March 2026.",
        # The template's marker counts only where the section opens with it, as the template writes it.
        "Date of notification: 2 March 2026. REPLACE: confirm with counsel.",
        "Replace: 2 March 2026",
    ],
)
def test_text_around_a_placeholder_is_not_a_placeholder(text: str):
    whitepaper = Whitepaper(
        title="Quillmoor draft", type=WhitepaperType.OTHER, sections={"notification_date": text}, metadata={}
    )
    finding = next(
        f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == "COMMON.NOTIFICATION_DATE"
    )
    assert finding.status != "missing"


@pytest.mark.parametrize("answers", [("TBD", "N/A"), ("[●]", "-"), ("N/A", "to be confirmed")])
def test_a_part_of_placeholders_and_not_applicable_fields_is_missing(
    tmp_path: Path, answers: tuple[str, str]
):
    report = lint_whitepaper(load_whitepaper(_numbered_draft(tmp_path, *answers), WhitepaperType.OTHER))

    risks = next(finding for finding in report.findings if finding.rule.rule_id == "ANNEX_I.I")
    assert (risks.status, risks.word_count) == ("missing", 0)
    assert risks.issues == ("Section holds only placeholder text such as TBD or TBC.",)
    assert not any(warning.startswith("Part I:") for warning in report.warnings)


def test_a_placeholder_language_field_reports_the_placeholder(tmp_path: Path):
    path = _numbered_draft(tmp_path, "Holders may lose the full amount.", language="TBD")
    report = lint_whitepaper(load_whitepaper(path, WhitepaperType.OTHER))

    language = next(finding for finding in report.findings if finding.rule.rule_id == "COMMON.LANGUAGE")
    assert (language.status, language.issues) == (
        "missing",
        ("Section holds only placeholder text such as TBD or TBC.",),
    )
    # The field is there but unanswered, so the layout is not blamed.
    assert not any(
        "language check reports Missing because of the layout" in warning for warning in report.warnings
    )


# An answer that says the item does not apply, in English or German, as the whole content of a field.
NOT_APPLICABLE = [
    "N/A",
    "not applicable",
    "None.",
    "-",
    "n. a.",
    "n.a.",
    "entfällt",
    "Entfällt.",
    "entfaellt",
    "nicht anwendbar",
    "Nicht zutreffend.",
    "keine",
    "Keine Angabe",
    "k. A.",
    "k.A.",
]


@pytest.mark.parametrize("text", NOT_APPLICABLE)
def test_an_answer_that_the_item_does_not_apply_is_not_applicable(text: str):
    assert is_not_applicable(text)


@pytest.mark.parametrize(
    "text", ["Entfällt nicht", "keine Angabe zur Höhe der Gebühren", "Keine Muttergesellschaft", "Keiner"]
)
def test_an_answer_with_more_words_is_not_not_applicable(text: str):
    assert not is_not_applicable(text)


@pytest.mark.parametrize(
    "text",
    [
        "N/A",
        "N/A \u2013 no cap",
        "Not applicable as the supply of the synthetic token is not limited",
        "This field does not apply.",
        "Does not apply",
        "Not available.",
        "n.a. (no listing)",
        "Entfällt, da kein Angebot erfolgt",
        "Nicht verfügbar",
    ],
)
def test_an_answer_that_opens_by_saying_the_item_does_not_apply(text: str):
    assert opens_not_applicable(text)


@pytest.mark.parametrize(
    "text",
    ["Nash Equilibrium GmbH", "Notably, the token is not available in Synthetia", "nicht anwendbare Regeln"],
)
def test_an_answer_that_only_mentions_applicability_is_read_as_written(text: str):
    assert not opens_not_applicable(text)


NOT_KNOWN = [
    "Unknown",
    "unknown.",
    "\u201cUnknown\u201d",
    "Not known",
    "Not yet known",
    "Currently unknown",
    "Unknown at this time",
    "Unknown, as the synthetic issuer is a network",
    "Unknown as of now",
    "Unknown to the offeror",
    "Unknown (to be confirmed)",
    "Unknown \u2013 will follow",
    "Unknown. The offeror will add the name later.",
    "Unbekannt",
    "Noch nicht bekannt",
    "Derzeit nicht bekannt.",
    "Unbekannt, da das Netzwerk keinen Emittenten hat",
    "No information",
    "No information available",
    "No information is available on this point.",
    "No information about this field is available",
    "No information could be identified in regards to this field at the time of drafting this white paper.",
    "No information has been provided yet",
    "The information is not known",
    "Keine Informationen verfügbar",
    "Es liegen keine Informationen zu diesem Feld vor.",
    "Es konnten keine Informationen ermittelt werden",
    "Unknown / N/A",
    "Unknown\u2014will follow",
    "Unknown at the time that this synthetic paper was drafted",
    "There is no information available.",
    "No information was found.",
    "No information is available to the offeror.",
    "No information is available as of 1 March 2027",
    "No information could be identified in regards to this field from public sources.",
    "No information (the network has no issuer)",
    "It is not known.",
    "The information is unknown.",
    "Es sind keine Informationen verf\u00fcgbar",
    "Hierzu liegen uns keine Informationen vor.",
    "Keine Informationen zum jetzigen Zeitpunkt",
    "Die Information ist nicht bekannt.",
    "N/A\nUnknown",
    "Unknown\nTBD",
]


@pytest.mark.parametrize("text", NOT_KNOWN)
def test_an_answer_that_says_that_the_information_is_not_known(text: str):
    assert not_known(text)
    # It is no mark that the item does not apply, and no placeholder.
    assert not declined(text) and not is_placeholder(text) and not is_not_applicable(text)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "N/A",
        "TBD",
        "Not available",
        "Known",
        "Unknown Labs GmbH",
        "Unknown-Protocol DAO",
        "Unknown vulnerabilities may remain in the synthetic contract",
        "Unknown, unforeseen risks may arise",
        "Not known to be exploitable",
        "Unbekannte Risiken können auftreten",
        "Unknown for its speed, the synthetic network settles in a second",
        "No information asymmetry exists between the holders",
        "No information on holders is stored on the ledger",
        "No information about users can be obtained by third parties",
        "No information is available that would point to a dispute",
        "No information available to the offeror was left out",
        "Keine Informationen werden an Dritte weitergegeben",
        "The issuer was founded in 2020; its number is unknown.",
        "No information about the token is stored off-chain, so a lost key cannot be recovered.",
        "No information regarding this crypto-asset has been withheld by the offeror.",
        "No information on this point has been withheld",
        "No information is available at the date of this white paper that would point to a dispute",
        "No information is available on this point that would suggest a dispute",
        "No information is known at present which might point to a dispute",
        "No information at any time leaves the wallet of the holder",
        "No information \u2013 neither names nor addresses \u2013 is stored on the ledger",
        "No information was provided to third parties",
        "Unknown - and unforeseen - defects can lead to a loss",
        "Unknown to the holder, the operator can pause the contract",
        "Unknown.io GmbH",
        "It is unknown at present whether synthetic computers will break the signature scheme. Tokens can be lost.",
        "It is not known when the synthetic network will launch. A delay can reduce the value to zero.",
        "It is not known at this stage how the tax authorities will treat the token.",
        "No information is available at this time to suggest that the network has adverse impacts on the climate.",
        "No information is available as of the date of this white paper indicating a conflict of interest",
        "No information so far suggests a vulnerability in the contracts",
        "No information was found in public sources that points to a defect",
        "No information from third-party sources was used; the figure rests on the number of nodes.",
        "No information is available from public sources on the energy use, so the offeror measured its nodes.",
        "No information is available, therefore the offeror used the average of comparable networks.",
        "Not yet known, but it will be set in a Dutch auction",
        "Keine Informationen aus externen Quellen; der Wert beruht auf eigenen Messungen",
        "Keine Informationen zum jetzigen Zeitpunkt, die auf Interessenkonflikte hinweisen",
        "It is unknown whether the synthetic network will reach its target",
        "Keine Informationen zu diesem Token werden au\u00dferhalb der Blockchain gespeichert",
        "Keine Informationen zur Identit\u00e4t der Inhaber werden gespeichert",
        "Keine Informationen \u2013 weder Namen noch Adressen \u2013 werden gespeichert",
        "Unknown\nSynthetic GmbH",
    ],
)
def test_an_answer_that_only_opens_like_not_known_stays_an_answer(text: str):
    assert not not_known(text)


@pytest.mark.parametrize(
    "answer", ["Unknown", "Unbekannt", "No information could be identified in regards to this field at this time."]
)
def test_a_part_answered_unknown_does_not_pass_on_its_labels(tmp_path: Path, answer: str):
    path = _numbered_draft(tmp_path, answer)
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert whitepaper.section("risks") == f"{answer}\n{answer}"
    note = (
        "Part I: all 2 numbered fields are marked not applicable or say that the information is not known. "
        "Confirm that the part does not apply."
    )
    assert note in lint_whitepaper(whitepaper).warnings
    # One field with an answer keeps its label, and the part is not noted.
    whitepaper = load_whitepaper(_numbered_draft(tmp_path, answer, "Nodes can fail."), WhitepaperType.OTHER)
    assert whitepaper.section("risks") == f"{answer}\nTechnology-related risks: Nodes can fail."
    assert not any(warning.startswith("Part I:") for warning in lint_whitepaper(whitepaper).warnings)


@pytest.mark.parametrize("answer", ["N/A", "entfällt", "nicht anwendbar", "k. A."])
def test_a_part_answered_not_applicable_in_german_reads_as_not_applicable(tmp_path: Path, answer: str):
    # The German answers count as "N/A" does: the labels stay out of the section, and the report notes
    # that the whole part is marked not applicable.
    path = _numbered_draft(tmp_path, answer)

    fields = {field.field_id: field for field in extract_numbered_fields(path)}
    assert not fields["I.1"].answered
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert whitepaper.section("risks") == "N/A\nN/A"
    report = lint_whitepaper(whitepaper)
    assert any(
        warning.startswith("Part I: all 2 numbered fields are marked not applicable")
        for warning in report.warnings
    )


@pytest.mark.parametrize(
    "text",
    [
        "REPLACE: Date of notification of the white paper to the competent authority, e.g. 2 March 2026.",
        "  REPLACE: State the language of the white paper, e.g. English.",
        "REPLACE:",
    ],
)
def test_a_section_still_holding_the_template_note_is_missing(text: str):
    # The starter template's note to the drafter is no answer, however long it is or whatever it names:
    # before, it read as written text, and a note naming a date or a language could even pass.
    for rule_id, section in (("COMMON.NOTIFICATION_DATE", "notification_date"), ("COMMON.LANGUAGE", "language")):
        whitepaper = Whitepaper(
            title="Quillmoor draft", type=WhitepaperType.OTHER, sections={section: text}, metadata={}
        )
        finding = next(f for f in lint_whitepaper(whitepaper).findings if f.rule.rule_id == rule_id)
        assert (finding.status, finding.issues) == ("missing", ("Section still holds the template's REPLACE: note.",))


def test_a_party_section_still_holding_the_template_note_gives_the_lei_rules_missing():
    whitepaper = Whitepaper(
        title="Quillmoor draft",
        type=WhitepaperType.ART,
        sections={"issuer": "REPLACE: Name, registration date, LEI or other identifier of the issuer."},
        metadata={},
    )
    statuses = {
        f.rule.rule_id: f.status
        for f in lint_whitepaper(whitepaper).findings
        if f.rule.rule_id in {"COMMON.LEI_CHECK_DIGITS", "COMMON.LEI_CONSISTENCY"}
    }
    assert statuses == {"COMMON.LEI_CHECK_DIGITS": "missing", "COMMON.LEI_CONSISTENCY": "missing"}
