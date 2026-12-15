"""The fields of the explanation under Art. 8(4) MiCAR, and the text checks of its rules (ADR 0013).

The template is Annex A to the Joint Guidelines JC/GL/2024/28 of the ESAs under Art. 97(1) MiCAR. Its field
labels, guidance, notes and column headings below were read on 2026-12-15 in the ESAs' English final report
of 10 December 2024 (EBA site) and in the German text of JC 2024 28 (ESMA site), and are copied with their
wording.

`split_fields` finds each field by its label at the start of a line and takes the text up to the next label
as its answer; `clean_answer` takes the template's own text out of an answer, so a copied template with no
answers stays empty. Both compare letters and digits only, case and accents folded (`_Letters`), so a label
or guidance sentence still matches when a PDF breaks a word at a line end ("classifica-" / "tion"), wraps it
in a table cell or sets other punctuation. The checks read an answer in English and German at once, because
an explanation in one language often quotes terms of the other. This module imports nothing from linter.py,
which imports it.
"""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left
from dataclasses import dataclass
from functools import cache

from micar_linter.template_types import MEMBER_STATES_BY_CODE

_WORD = re.compile(r"[^\W_]+")


def _fold(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _tokens(text: str) -> tuple[str, ...]:
    return tuple(_fold(match.group()) for match in _WORD.finditer(text))


@dataclass(frozen=True)
class Field:
    """A field of the template: its key (a section of the loaded explanation), its full labels in English
    and German, and the other forms a label line may take: the label's distinctive opening words, which the
    full label then extends, and short headings of the drafter's own."""

    key: str
    labels: tuple[str, ...]
    forms: tuple[str, ...] = ()


FIELDS: tuple[Field, ...] = (
    Field(
        "issue_date",
        (
            "Date on which this explanation is issued",
            "Datum der Erstellung dieser Erklärung",
        ),
        (
            "Date on which this explanation",
            "Date of this explanation",
            "Date of the explanation",
            "Date of issue",
            "Datum der Erstellung",
            "Datum der Erklärung",
            "Datum dieser Erklärung",
        ),
    ),
    Field(
        "issuer",
        (
            "Name of the person(s) (legal or natural) issuing this explanation",
            "Name der (juristischen oder natürlichen) Person(en), die diese Erklärung abgibt (abgeben)",
        ),
        (
            "Name of the person(s) (legal or natural) issuing",
            "Name of the person(s) issuing",
            "Name of the person issuing",
            "Person(s) issuing this explanation",
            "Person issuing this explanation",
            "Issuer of this explanation",
            "Issuer of the explanation",
            "Name der (juristischen oder natürlichen) Person(en), die diese Erklärung",
            "Name der Person(en), die diese Erklärung",
            "Name der Person, die diese Erklärung",
            "Ersteller der Erklärung",
            "Verfasser der Erklärung",
        ),
    ),
    Field(
        "contact",
        (
            "Point of contact of the person(s) (legal or natural) issuing this explanation (if different to "
            "above)",
            "Kontaktangaben der (juristischen oder natürlichen) Person(en), die diese Erklärung abgibt "
            "(abgeben) "
            "(falls von den vorstehenden Angaben abweichend)",
        ),
        ("Point of contact of the person", "Kontaktangaben der"),
    ),
    Field(
        "confirmation",
        (
            "Confirmation that this explanation is issued for the purposes of Article 8(4) of MiCAR",
            "Bestätigung, dass diese Erklärung für die Zwecke von Artikel 8 Absatz 4 der MiCA-Verordnung "
            "abgegeben wird",
        ),
        ("Confirmation that this explanation", "Bestätigung, dass diese Erklärung"),
    ),
    Field(
        "persons",
        (
            "Name of the offeror(s), person(s) seeking admission to trading, or operator(s) of trading "
            "platforms, on whose behalf this explanation is issued",
            "Name des Anbieters (der Anbieter), der Person (der Personen), die die Zulassung zum Handel "
            "beantragt (beantragen), oder des Betreibers (der Betreiber) von Handelsplattformen, in dessen "
            "Auftrag diese Erklärung ausgestellt wird",
        ),
        (
            "Name of the offeror",
            "Persons on whose behalf this explanation",
            "Offerors on whose behalf this explanation",
            "Name des Anbieters",
        ),
    ),
    Field(
        "white_paper",
        (
            "White paper to which this explanation refers (this should be the 'final version' of the white "
            "paper submitted for the purpose of Article 8(1) of MiCAR)",
            "Whitepaper, auf das sich diese Erklärung bezieht (dies sollte die „endgültige Fassung“ des für "
            "die "
            "Zwecke von Artikel 8 Absatz 1 der MiCA-Verordnung übermittelten Whitepapers sein)",
        ),
        (
            "White paper to which this explanation",
            "Whitepaper to which this explanation",
            "Whitepaper, auf das sich diese Erklärung",
            "White paper",
            "Whitepaper",
        ),
    ),
    Field(
        "member_states",
        (
            "Member State(s) in which the offer to the public or admission to trading will take place",
            "Mitgliedstaat(en), in dem (denen) das öffentliche Angebot oder die Zulassung zum Handel erfolgt",
        ),
        (
            "Member State(s) in which",
            "Member States in which",
            "Member State in which",
            "Member States",
            "Member State(s)",
            "Mitgliedstaat(en), in dem",
            "Mitgliedstaaten, in denen",
            "Mitgliedstaat, in dem",
            "Mitgliedstaaten",
            "Mitgliedstaat(en)",
        ),
    ),
    Field(
        "applicable_law",
        ("Applicable law", "Anwendbares Recht"),
        ("Governing law",),
    ),
    Field(
        "executive_summary",
        (
            "Executive summary of the regulatory classification of the crypto-asset",
            "Zusammenfassung der aufsichtsrechtlichen Einstufung des Kryptowerts",
        ),
        ("Executive summary", "Zusammenfassung der aufsichtsrechtlichen Einstufung", "Zusammenfassung"),
    ),
    Field(
        "crypto_asset",
        (
            "Detailed explanation that the digital representation to which the white paper relates is a "
            "crypto-asset within the meaning of Article 3(1), point (5), of MiCAR",
            "Ausführliche Erklärung, dass es sich bei der digitalen Darstellung, auf die sich das Whitepaper "
            "bezieht, um einen Kryptowert im Sinne von Artikel 3 Absatz 1 Nummer 5 der MiCA-Verordnung "
            "handelt",
        ),
        (
            "Detailed explanation that the digital representation",
            "Ausführliche Erklärung, dass es sich bei der digitalen Darstellung",
            "Qualification as a crypto-asset",
            "Classification as a crypto-asset",
            "Einstufung als Kryptowert",
        ),
    ),
    Field(
        "not_emt",
        (
            "Detailed explanation that the crypto-asset to which the white paper relates is not an "
            "electronic "
            "money token within the meaning of Article 3(1), point (7), of MiCAR",
            "Ausführliche Erklärung, dass es sich bei dem Kryptowert, auf den sich das Whitepaper bezieht, "
            "nicht "
            "um einen E-Geld-Token im Sinne von Artikel 3 Absatz 1 Nummer 7 der MiCA-Verordnung handelt",
        ),
        (
            "Detailed explanation that the crypto-asset to which the white paper relates is not an "
            "electronic "
            "money token",
            "Detailed explanation that the crypto-asset to which the white paper relates is not an e-money "
            "token",
            "Ausführliche Erklärung, dass es sich bei dem Kryptowert, auf den sich das Whitepaper bezieht, "
            "nicht "
            "um einen E-Geld-Token",
            "Not an e-money token",
            "Not an electronic money token",
            "No e-money token",
            "Kein E-Geld-Token",
        ),
    ),
    Field(
        "not_art",
        (
            "Detailed explanation that the crypto-asset to which the white paper relates is not an "
            "asset-referenced token within the meaning of Article 3(1), point (6), of MiCAR",
            "Ausführliche Erklärung, dass es sich bei dem Kryptowert, auf den sich das Whitepaper bezieht, "
            "nicht "
            "um einen vermögenswertereferenzierten Token im Sinne von Artikel 3 Absatz 1 Nummer 6 der "
            "MiCA-Verordnung handelt",
        ),
        (
            "Detailed explanation that the crypto-asset to which the white paper relates is not an "
            "asset-referenced token",
            "Ausführliche Erklärung, dass es sich bei dem Kryptowert, auf den sich das Whitepaper bezieht, "
            "nicht "
            "um einen vermögenswertereferenzierten Token",
            "Not an asset-referenced token",
            "No asset-referenced token",
            "Kein vermögenswertereferenzierter Token",
        ),
    ),
    Field(
        "financial_instrument",
        (
            "Financial instrument, as referred to in Article 2(4), point (a), of MiCAR",
            "Finanzinstrument im Sinne von Artikel 2 Absatz 4 Buchstabe a der MiCA-Verordnung",
        ),
        (
            "Financial instrument as referred to in Article 2(4)",
            "Financial instruments",
            "Financial instrument",
            "Not a financial instrument",
            "Finanzinstrument im Sinne von Artikel 2",
            "Finanzinstrumente",
            "Finanzinstrument",
            "Kein Finanzinstrument",
        ),
    ),
    Field(
        "deposits",
        (
            "Deposits, including structured deposits, as referred to in Article 2(4), point (b), of MiCAR",
            "Einlagen, einschließlich strukturierter Einlagen im Sinne von Artikel 2 Absatz 4 Buchstabe b "
            "der "
            "MiCA-Verordnung",
        ),
        ("Deposits", "Deposit", "Not a deposit", "Einlagen", "Einlage", "Keine Einlage"),
    ),
    Field(
        "funds",
        (
            "Funds as referred to in Article 2(4), point (c), of MiCAR",
            "Geldbeträge im Sinne von Artikel 2 Absatz 4 Buchstabe c der MiCA-Verordnung",
        ),
        ("Funds", "Not funds", "Geldbeträge", "Keine Geldbeträge"),
    ),
    Field(
        "other_exclusions",
        (
            "Brief explanation, unless more detailed assessment is relevant, that the crypto-asset is not "
            "any of "
            "the following",
            "Kurze Erklärung, sofern keine detailliertere Bewertung erforderlich ist, dass es sich bei dem "
            "Kryptowert nicht um einen der folgenden Tatbestände handelt",
        ),
        ("Brief explanation", "Kurze Erklärung", "Other exclusions under Article 2(4)", "Other exclusions"),
    ),
    Field(
        "securitisation",
        (
            "Securitisation positions as referred to in Article 2(4), point (d), of MiCAR",
            "Verbriefungspositionen im Sinne von Artikel 2 Absatz 4 Buchstabe d der MiCA-Verordnung",
        ),
        (
            "Securitisation positions",
            "Securitisation position",
            "Verbriefungspositionen",
            "Verbriefungsposition",
        ),
    ),
    Field(
        "insurance",
        (
            "Non-life or life insurance products or reinsurance or retrocession contracts as referred to in "
            "Article 2(4), point (e), of MiCAR",
            "Nichtlebens- oder Lebensversicherungsprodukte oder Rückversicherungs- oder "
            "Retrozessionsverträge im "
            "Sinne von Artikel 2 Absatz 4 Buchstabe e der MiCA-Verordnung",
        ),
        (
            "Non-life or life insurance products",
            "Insurance products",
            "Nichtlebens- oder Lebensversicherungsprodukte",
            "Versicherungsprodukte",
        ),
    ),
    Field(
        "pension_product",
        (
            "Pension product as referred to in Article 2(4), point (f), of MiCAR",
            "Altersvorsorgeprodukt im Sinne von Artikel 2 Absatz 4 Buchstabe f der MiCA-Verordnung",
        ),
        ("Pension products", "Pension product", "Altersvorsorgeprodukte", "Altersvorsorgeprodukt"),
    ),
    Field(
        "occupational_pension",
        (
            "Officially recognised occupational pension schemes as referred to in Article 2(4), point (g), "
            "of "
            "MiCAR",
            "Amtlich anerkannte betriebliche Altersversorgungssysteme im Sinne von Artikel 2 Absatz 4 "
            "Buchstabe g der MiCA-Verordnung",
        ),
        (
            "Officially recognised occupational pension schemes",
            "Occupational pension schemes",
            "Amtlich anerkannte betriebliche Altersversorgungssysteme",
            "Betriebliche Altersversorgungssysteme",
        ),
    ),
    Field(
        "individual_pension",
        (
            "Individual pension products as referred to in Article 2(4), point (h), of MiCAR",
            "Individuelles Altersvorsorgeprodukt im Sinne von Artikel 2 Absatz 4 Buchstabe h der "
            "MiCA-Verordnung",
        ),
        (
            "Individual pension products",
            "Individual pension product",
            "Individuelles Altersvorsorgeprodukt",
            "Individuelle Altersvorsorgeprodukte",
        ),
    ),
    Field(
        "pepp",
        (
            "Pan-European Pension Products as referred to in Article 2(4), point (i), of MiCAR",
            "Paneuropäische Pensionsprodukte im Sinne von Artikel 2 Absatz 4 Buchstabe i der MiCA-Verordnung",
        ),
        (
            "Pan-European Pension Products",
            "Pan-European Personal Pension Product",
            "Pan-European Personal Pension Products",
            "PEPP",
            "Paneuropäische Pensionsprodukte",
            "Paneuropäisches Privates Pensionsprodukt",
        ),
    ),
    Field(
        "social_security",
        (
            "Social security schemes as referred to in Article 2(4), point (j), of MiCAR",
            "Systeme der sozialen Sicherheit im Sinne von Artikel 2 Absatz 4 Buchstabe j der MiCA-Verordnung",
        ),
        ("Social security schemes", "Systeme der sozialen Sicherheit"),
    ),
    Field(
        "additional_information",
        ("Additional relevant information", "Zusätzliche zweckdienliche Angaben"),
        ("Additional information", "Zusätzliche Angaben"),
    ),
    Field(
        "persons_annex",
        (
            "Annex to template: information about offerors, persons seeking admission to trading, operators "
            "of "
            "trading platforms",
            "Anhang zum Muster: Angaben zum Anbieter, zu den Personen, die eine Zulassung zum Handel "
            "beantragen, "
            "Betreiber von Handelsplattformen",
        ),
        ("Annex to template", "Annex to the template", "Annex to this template", "Anhang zum Muster"),
    ),
)

FIELD_KEYS: tuple[str, ...] = tuple(field.key for field in FIELDS)
# The items of Art. 2(4), points (d) to (j), MiCAR in their order, which EXPLANATION.OTHER_EXCLUSIONS reads.
OTHER_EXCLUSION_KEYS = (
    "securitisation",
    "insurance",
    "pension_product",
    "occupational_pension",
    "individual_pension",
    "pepp",
    "social_security",
)

# Headings of the template's groups of fields. They end the answer before them and start none.
_GROUP_HEADINGS: tuple[str, ...] = (
    "Information about the explanation",
    "Information about offeror(s), person(s) seeking admission to trading, and/or operators of trading "
    "platforms",
    "Detailed explanation that the crypto-asset is not any of the following",
    "Informationen zur Erklärung",
    "Angaben zum Anbieter (zu den Anbietern), zu der Person (zu den Personen), die die Zulassung zum Handel "
    "beantragt (beantragen), und/oder den Betreibern von Handelsplattformen",
    "Ausführliche Erklärung, dass es sich bei dem Kryptowert nicht um einen der folgenden Tatbestände "
    "handelt",
)
# Group headings that count only as a whole line: one word of an answer could be the same.
_GROUP_LINES: tuple[str, ...] = ("Crypto-asset", "Kryptowert")
# The opening words of a long group heading, which the full heading then extends: a table cell may cut the
# heading's last words off onto a line of their own.
_GROUP_FORMS: tuple[tuple[str, str], ...] = (
    ("Information about offeror(s)", _GROUP_HEADINGS[1]),
    ("Angaben zum Anbieter", _GROUP_HEADINGS[4]),
)

# The template's own text in its guidance column, its notes, its sub-labels, its title and the column
# headings of the table annexed to it. clean_answer takes every sentence of it out of an answer.
_TEMPLATE_TEXT: tuple[str, ...] = (
    "TEMPLATE: EXPLANATION FOR THE PURPOSES OF ARTICLE 8(4) REGULATION (EU) 2023/1114",
    "This template is provided for the purposes of the explanation referred to in Article 8(4) of Regulation "
    "(EU) 2023/1114.",
    "An explanation prepared for the purposes of Article 8(4) Regulation (EU) 2023/1114 (MiCAR) should "
    "contain "
    "information for each of the below fields.",
    "Please include: name, address, email address, and telephone number.",
    "Please confirm.",
    "Please use the Annex to this template for the provision of this information.",
    "Please indicate the date of the white paper notified for the purposes of Article 8(1) of MiCAR, and "
    "assessed for the purposes of this explanation and to which this explanation refers. Please also attach "
    "a "
    "copy of the white paper to this explanation.",
    "Please indicate the law applicable to the crypto-asset as referred to in the white paper.",
    "Please indicate the purported regulatory classification and any key points you wish to highlight in the "
    "executive summary.",
    "Explanation may be provided in an Annex and should cover all aspects of the definition of "
    "'crypto-asset', "
    "including the value or right that it represents, and the distributed ledger technology or similar "
    "technology on which the crypto-asset may be transferred or stored.",
    "Explanation may be provided in an Annex and should include all aspects that demonstrate that the "
    "crypto-asset is not intended to purport to maintain a stable value by reference to an official "
    "currency, "
    "with full cross-references to the relevant provisions of the white paper.",
    "Explanation may be provided in an Annex and should include all aspects that demonstrate that the "
    "crypto-asset is not intended to purport to maintain a stable value by reference to another value or "
    "right "
    "or a combination thereof, with full cross-references to the relevant provisions of the white paper.",
    "Source of definition(s) (EU and/or national law as applicable):",
    "Case law (including paragraph references, as appropriate) to which reference is made in the "
    "explanation:",
    "Regulatory measures or guidance to which reference is made in the explanation (including the Guidelines "
    "adopted pursuant to Article 2(5) of MiCAR):",
    "Regulatory measures or guidance to which reference is made in the explanation:",
    "Explanation may be supplemented in an Annex and should include all aspects that demonstrate that the "
    "crypto-asset is not a financial instrument. The explanation should indicate why the crypto-asset does "
    "not "
    "correspond to any of the financial instrument types (transferable security, money market instrument "
    "etc), "
    "make full reference to the ESMA Guidelines under Article 2(5) of MiCAR, and any applicable case law, or "
    "relevant regulatory or supervisory materials issued by the competent authority for the purposes of "
    "[MiFID2] in the home Member State within the meaning of Article 3(1), point (33), of MiCAR.",
    "Explanation should include all aspects that demonstrate that the crypto-asset is not a deposit. The "
    "explanation should make full reference to any applicable case law, or relevant regulatory or "
    "supervisory "
    "materials issued by the competent authority for the purposes of [CRD/CRR] in the home Member State "
    "within "
    "the meaning of Article 3(1), point (33), of MiCAR.",
    "Explanation should include all aspects that demonstrate that the crypto-asset is not funds. The "
    "explanation should make full reference to any applicable case law, or relevant regulatory or "
    "supervisory "
    "materials issued by the competent authority for the purposes of Directive (EU) 2015/2366 of the "
    "European "
    "Parliament and of the Council in the home Member State within the meaning of Article 3(1), point (33), "
    "of "
    "MiCAR.",
    "Explanation should confirm that the crypto-asset is not a securitisation position.",
    "Explanation should confirm that the crypto-asset is not a non-life or life insurance product.",
    "Explanation should confirm that the crypto-asset is not a pension product.",
    "Explanation should confirm that the crypto-asset is not an occupational pension scheme.",
    "Explanation should confirm that the crypto-asset is not an individual pension product.",
    "Explanation should confirm that the crypto-asset is not a Pan-European Pension Product.",
    "Explanation should confirm that the crypto-asset is not a social security scheme.",
    "Please set out such other information as you consider appropriate to explain the regulatory "
    "classification of the crypto-asset.",
    "Regulated status (if any) of the offeror(s), person(s) seeking admission to trading, or operator(s) "
    "(authorisation or registration to carry out financial services activity/ies)",
    "EEA/Member State of establishment, branch or registered office (as applicable)",
    "Please indicate jurisdiction and status (establishment, branch, registered office).",
    "MUSTER: ERKLÄRUNG FÜR DIE ZWECKE VON ARTIKEL 8 ABSATZ 4 DER VERORDNUNG (EU) 2023/1114",
    "Dieses Muster wird für die Zwecke der Erklärung gemäß Artikel 8 Absatz 4 der Verordnung (EU) 2023/1114 "
    "zur Verfügung gestellt.",
    "Eine für die Zwecke von Artikel 8 Absatz 4 der Verordnung (EU) 2023/1114 (MiCA-Verordnung) erstellte "
    "Erklärung sollte Informationen zu jedem der folgenden Felder enthalten.",
    "Bitte Name, Anschrift, E-Mail-Adresse und Telefonnummer angeben.",
    "Bitte bestätigen.",
    "Für diese Angaben ist der Anhang zu diesem Muster zu verwenden.",
    "Bitte geben Sie das Datum des gemäß Artikel 8 Absatz 1 der MiCA-Verordnung gemeldeten und für die "
    "Zwecke "
    "dieser Erklärung bewerteten Whitepapers an, auf das sich diese Erklärung bezieht. Bitte fügen Sie "
    "dieser "
    "Erklärung auch eine Kopie des Whitepapers bei.",
    "Bitte geben Sie das für den Kryptowert anwendbare Recht an, auf das im Whitepaper Bezug genommen wird.",
    "Bitte geben Sie die beabsichtigte aufsichtsrechtliche Einstufung und alle wichtigen Punkte an, die Sie "
    "in "
    "der Zusammenfassung hervorheben möchten.",
    "Die Erklärung kann in einem Anhang vorgelegt werden und sollte alle Aspekte der Definition des Begriffs "
    "„Kryptowert“ abdecken, einschließlich des Werts oder Rechts, den/das er darstellt, und der "
    "Distributed-Ledger-Technologie oder einer ähnlichen Technologie, auf der der Kryptowert übertragen "
    "oder in "
    "der er gespeichert werden kann.",
    "Die Erklärung kann in einem Anhang vorgelegt werden und sollte alle Aspekte umfassen, die belegen, dass "
    "nicht beabsichtigt wird, die Wertstabilität des Kryptowerts unter Bezugnahme auf den Wert einer "
    "einzigen "
    "amtlichen Währung zu wahren, wobei vollständige Querverweise auf die einschlägigen Bestimmungen des "
    "Whitepapers anzugeben sind.",
    "Die Erklärung kann in einem Anhang vorgelegt werden und sollte alle Aspekte umfassen, die belegen, dass "
    "nicht beabsichtigt wird, die Wertstabilität des Kryptowerts durch Bezugnahme auf einen anderen Wert, "
    "ein "
    "anderes Recht oder eine Kombination daraus zu wahren, wobei vollständige Querverweise auf die "
    "einschlägigen Bestimmungen des Whitepapers einzufügen sind.",
    "Quelle der Definition(en) (gegebenenfalls EU- und/oder einzelstaatliches Recht):",
    "Rechtsprechung (gegebenenfalls einschließlich Verweise auf Absätze), auf die in der Erklärung Bezug "
    "genommen wird:",
    "Regulierungsmaßnahmen oder Leitlinien, auf die in der Erklärung verwiesen wird (einschließlich der "
    "gemäß "
    "Artikel 2 Absatz 5 der MiCA-Verordnung angenommenen Leitlinien):",
    "Regulierungsmaßnahmen oder Leitlinien, auf die in der Erklärung verwiesen wird:",
    "Die Erklärung kann in einem Anhang ergänzt werden und sollte alle Aspekte enthalten, die belegen, dass "
    "es "
    "sich bei dem Kryptowert nicht um ein Finanzinstrument handelt. In der Erklärung sollte dargelegt "
    "werden, "
    "warum der Kryptowert keiner Art von Finanzinstrument (übertragbares Wertpapier, Geldmarktinstrument "
    "usw.) "
    "entspricht, und es sollte vollständig auf die ESMA-Leitlinien gemäß Artikel 2 Absatz 5 der "
    "MiCA-Verordnung sowie auf die geltende Rechtsprechung oder die einschlägigen regulatorischen oder "
    "aufsichtlichen Dokumente verwiesen werden, die von der zuständigen Behörde für die Zwecke der [MiFID2] "
    "im "
    "Herkunftsmitgliedstaat im Sinne von Artikel 3 Absatz 1 Nummer 33 der MiCA-Verordnung herausgegeben "
    "wurden.",
    "Die Erklärung sollte alle Aspekte umfassen, die belegen, dass es sich bei dem Kryptowert nicht um eine "
    "Einlage handelt. Die Erklärung sollte einen vollständigen Verweis auf die geltende Rechtsprechung oder "
    "die "
    "einschlägigen regulatorischen oder aufsichtlichen Dokumente enthalten, die von der zuständigen Behörde "
    "für "
    "die Zwecke der [CRD/CRR] im Herkunftsmitgliedstaat im Sinne von Artikel 3 Absatz 1 Nummer 33 der "
    "MiCA-Verordnung herausgegeben wurden.",
    "Die Erklärung sollte alle Aspekte umfassen, die belegen, dass es sich bei dem Kryptowert nicht um "
    "Geldbeträge handelt. Die Erklärung sollte einen vollständigen Verweis auf die geltende Rechtsprechung "
    "oder "
    "einschlägige regulatorischen oder aufsichtlichen Dokumente enthalten, die von der für die Zwecke der "
    "Richtlinie (EU) 2015/2366 des Europäischen Parlaments und des Rates zuständigen Behörde des "
    "Herkunftsmitgliedstaats im Sinne von Artikel 3 Absatz 1 Nummer 33 der MiCA-Verordnung herausgeben "
    "wurden.",
    "In der Erklärung sollte bestätigt werden, dass es sich bei dem Kryptowert nicht um eine "
    "Verbriefungsposition handelt.",
    "In der Erklärung sollte bestätigt werden, dass es sich bei dem Kryptowert nicht um ein Nichtlebens- "
    "oder "
    "Lebensversicherungsprodukt handelt.",
    "In der Erklärung sollte bestätigt werden, dass es sich bei dem Kryptowert nicht um ein "
    "Altersvorsorgeprodukt handelt.",
    "In der Erklärung sollte bestätigt werden, dass es sich bei dem Kryptowert nicht um ein betriebliches "
    "Altersversorgungssystem handelt.",
    "In der Erklärung sollte bestätigt werden, dass es sich bei dem Kryptowert nicht um ein individuelles "
    "Altersvorsorgeprodukt handelt.",
    "In der Erklärung sollte bestätigt werden, dass es sich bei dem Kryptowert nicht um ein Paneuropäisches "
    "Pensionsprodukt handelt.",
    "In der Erklärung sollte bestätigt werden, dass es sich bei dem Kryptowert nicht um ein System der "
    "sozialen "
    "Sicherheit handelt.",
    "Bitte geben Sie alle weiteren Informationen an, die Sie zur Erklärung der aufsichtsrechtlichen "
    "Einstufung "
    "des Kryptowerts für angemessen halten.",
    "Aufsichtsrechtlicher Status (falls zutreffend) des Anbieters (der Anbieter), der Person(en), die die "
    "Zulassung zum Handel beantragt (beantragen), oder des Betreibers (der Betreiber) (Zulassung oder "
    "Registrierung zur Ausübung von Finanzdienstleistungen)",
    "EWR/Mitgliedstaat der Niederlassung, der Zweigniederlassung oder des Sitzes (falls zutreffend)",
    "Bitte geben Sie den Gerichtsstand und den Status (Niederlassung, Zweigniederlassung, Sitz) an.",
)
# Template text that counts only as a whole line, because its words also occur in answers.
_TEMPLATE_LINES: tuple[str, ...] = (
    *_GROUP_LINES,
    "LEI (if applicable)",
    "LEI (falls zutreffend)",
    "Point of contact",
    "Kontaktstelle",
    "TEMPLATE",
    "MUSTER",
)
# Sub-labels and the note marker at the start of a line: "Explanation:", "Note:", "Erläuterung:" and
# "Anmerkung:".
_SUB_LABEL = re.compile(r"(?im)^[ \t]*(?:explanation|note|erläuterung|anmerkung)[ \t]*:")
# A line's leading markup and numbering: Markdown headings, quotes, emphasis, bullets, table pipes, and
# numbers such as "4.", "3.2", "(a)" or "b)".
_LINE_PREFIX = re.compile(
    r"[ \t]*(?:(?:[#>|*_\-\u2022\u00b7\u2013\u2014]+"
    r"|\(?(?:\d{1,2}(?:\.\d{1,2})*|[a-z]|[ivx]{1,4})[.)])[ \t]*)*",
    re.I,
)
_TABLE_RULE = re.compile(r"(?m)^[ \t]*\|?(?:[ \t]*:?-{3,}:?[ \t]*\|)+[ \t]*:?-*:?[ \t]*$")
# The answer starts after a colon, a table cell boundary or a dash with spaces, on the label's line.
_ANSWER_START = re.compile(r"[ \t*_)\]]*(?::|\||\s[-\u2013\u2014]\s)")


def _sentences(text: str) -> list[str]:
    return [part for part in re.split(r"(?<=[.:])\s+(?=[A-ZÄÖÜ„'\"\[])", text) if part]


def _letter_chars(char: str) -> str:
    """A character's letters and digits, case folded and without accents: "Ä" gives "a", "ß" gives "ss",
    a hyphen or a space gives nothing."""
    if char.isascii():
        return char.lower() if char.isalnum() else ""
    return "".join(part for part in unicodedata.normalize("NFKD", char.casefold()) if part.isalnum())


def _in_word(char: str) -> bool:
    return bool(_letter_chars(char)) or bool(unicodedata.combining(char))


def _letters(text: str) -> str:
    return "".join(_letter_chars(char) for char in text)


class _Letters:
    """A text's letters and digits (_letter_chars) with the position of each in the text, and the letter
    offsets at which a word starts and ends. A hyphen ends a word, so "crypto-asset" is two words in the
    template and in a draft alike."""

    def __init__(self, text: str) -> None:
        letters: list[str] = []
        index: list[int] = []
        line_first: set[int] = set()
        new_line = True
        for position, char in enumerate(text):
            if char == "\n":
                new_line = True
                continue
            for letter in _letter_chars(char):
                if new_line:
                    line_first.add(len(letters))
                    new_line = False
                letters.append(letter)
                index.append(position)
        self.text = text
        self.letters = "".join(letters)
        self.index = index
        self.line_first = frozenset(line_first)
        size = len(text)
        starts: set[int] = set()
        ends: set[int] = set()
        for offset, position in enumerate(index):
            if (offset == 0 or index[offset - 1] != position) and (
                position == 0 or not _in_word(text[position - 1])
            ):
                starts.add(offset)
            if (offset + 1 == len(index) or index[offset + 1] != position) and (
                position + 1 >= size or not _in_word(text[position + 1])
            ):
                ends.add(offset + 1)
        self.starts = frozenset(starts)
        self.ends = frozenset(ends)

    def next_line(self, offset: int) -> int:
        """The offset of the first letter after the line of the letter at offset."""
        line_end = self.text.find("\n", self.index[offset])
        return len(self.index) if line_end < 0 else bisect_left(self.index, line_end)

    def span(self, start: int, end: int) -> tuple[int, int]:
        """The text positions of the letters from offset start up to offset end."""
        return self.index[start], self.index[end - 1] + 1


@dataclass(frozen=True)
class _Form:
    key: str | None  # None for a group heading
    letters: str
    extension: str  # the letters of the full label this form opens, or of the form itself
    stops: frozenset[int]  # the word ends of the extension at or after the form's own end
    vocabulary: frozenset[str]  # the words of the field's labels and of this form, as letters
    whole_line: bool


def _vocabulary(*texts: str) -> frozenset[str]:
    return frozenset(_letters(match.group()) for text in texts for match in _WORD.finditer(text))


def _form(key: str | None, text: str, labels: tuple[str, ...], whole_line: bool = False) -> _Form:
    own = _Letters(text)
    extension = own
    for label in labels:
        full = _Letters(label)
        if full.letters.startswith(own.letters) and len(own.letters) in full.ends:
            extension = full
            break
    size = len(own.letters)
    stops = frozenset(stop for stop in extension.ends if stop >= size) | {size}
    return _Form(key, own.letters, extension.letters, stops, _vocabulary(*labels, text), whole_line)


@cache
def _forms() -> tuple[_Form, ...]:
    forms: list[_Form] = []
    for field in FIELDS:
        forms.extend(_form(field.key, text, field.labels) for text in (*field.labels, *field.forms))
    forms.extend(_form(None, text, (text,)) for text in _GROUP_HEADINGS)
    forms.extend(_form(None, text, (heading,)) for text, heading in _GROUP_FORMS)
    forms.extend(_form(None, text, (text,), whole_line=True) for text in _GROUP_LINES)
    # The longest form first, so "Detailed explanation that the crypto-asset ... not an e-money token" wins
    # over a shorter form it opens with.
    return tuple(sorted(forms, key=lambda form: -len(form.letters)))


_KEY = 4  # letters by which the template passages are looked up
# A passage may run on past this many lines of other text, such as a page's running header and footer in
# a PDF or the lines of a label in the column beside it, each of them interrupting it at a line start.
_SKIPPED_LINES = 3
_BEFORE_SKIP = 12  # letters of the passage, at least, before a skipped line


def _match_run(document: _Letters, offset: int, run: str) -> list[tuple[int, int]] | None:
    """The letter spans the passage ``run`` takes in the text from ``offset`` on, ending at a word end, or
    None if it is not there. The passage may run on past lines of other text that interrupt it at a line
    start (_SKIPPED_LINES), which stay out of the spans."""
    letters = document.letters
    if letters.startswith(run, offset):
        return [(offset, offset + len(run))] if offset + len(run) in document.ends else None
    spans: list[tuple[int, int]] = []
    start = current = offset
    done = 0  # letters of the run matched so far
    for _ in range(_SKIPPED_LINES + 1):
        remaining = run[done:]
        same = 0
        limit = min(len(remaining), len(letters) - current)
        while same < limit and letters[current + same] == remaining[same]:
            same += 1
        if same == len(remaining):
            end = current + same
            if end not in document.ends:
                return None
            spans.append((start, end))
            return spans
        mismatch = current + same
        if (
            same == 0
            or done + same < _BEFORE_SKIP
            or mismatch >= len(letters)
            or mismatch not in document.line_first
        ):
            return None
        spans.append((start, mismatch))
        done += same
        start = current = document.next_line(mismatch)
        if current >= len(letters):
            return None
    return None


@cache
def _template_passages() -> tuple[dict[str, tuple[str, ...]], frozenset[str]]:
    """The template's sentences of two words or more, its labels and its group headings as letters, by their
    first letters (longest first), and the template lines that count only as a whole line."""
    runs: set[str] = set()
    for text in _TEMPLATE_TEXT:
        for sentence in _sentences(text):
            if len(_tokens(sentence)) >= 2:
                runs.add(_letters(sentence))
    for field in FIELDS:
        runs.update(_letters(label) for label in field.labels)
    runs.update(_letters(text) for text in _GROUP_HEADINGS)
    by_key: dict[str, list[str]] = {}
    for run in runs:
        if len(run) >= _KEY:
            by_key.setdefault(run[:_KEY], []).append(run)
    passages = {key: tuple(sorted(found, key=len, reverse=True)) for key, found in by_key.items()}
    return passages, frozenset(_letters(text) for text in _TEMPLATE_LINES)


def _label_at(document: _Letters, start: int, found: set[str]) -> tuple[str | None, int] | None:
    """The field (None for a group heading) whose label opens the line at ``start``, and where its answer
    starts; None if the line opens with no label."""
    text = document.text
    prefix = _LINE_PREFIX.match(text, start)
    position = prefix.end() if prefix else start
    offset = bisect_left(document.index, position)
    if offset >= len(document.index) or document.index[offset] != position:
        return None
    letters = document.letters
    for form in _forms():
        if form.key is not None and form.key in found:
            continue
        size = len(form.letters)
        if not letters.startswith(form.letters, offset) or offset + size not in document.ends:
            continue
        # The full label as far as the text follows it, up to a word end in both: a label may wrap, and a
        # PDF may break one of its words at a line end.
        common = size
        limit = min(len(form.extension), len(letters) - offset)
        while common < limit and letters[offset + common] == form.extension[common]:
            common += 1
        matched = max(stop for stop in form.stops if stop <= common and offset + stop in document.ends)
        end = document.span(offset, offset + matched)[1]
        # The rest of the label's last line: empty, or an answer after a colon, cell boundary or dash, and
        # before it only words of the label itself (a label copied with a word changed or reordered).
        last_line_end = text.find("\n", end)
        last_line_end = len(text) if last_line_end < 0 else last_line_end
        rest = text[end:last_line_end]
        opener = _ANSWER_START.match(rest)
        if opener:
            return form.key, end + opener.end()
        if form.whole_line:
            if not rest.strip(" \t*_:.)]"):
                return form.key, last_line_end
            continue
        if all(_letters(word.group()) in form.vocabulary for word in _WORD.finditer(rest)):
            tail = _ANSWER_START.search(rest)
            return form.key, (end + tail.end()) if tail else last_line_end
    return None


def split_fields(text: str) -> tuple[dict[str, str], tuple[str, ...]]:
    """The answer of each field found in the text, cleaned (clean_answer), and the keys found in the order
    they appear. A label counts once, at its first line; a later line with the same label belongs to an
    answer. A field not found has no entry."""
    document = _Letters(text)
    found: set[str] = set()
    order: list[str] = []
    marks: list[tuple[int, int, str | None]] = []  # line start, answer start, key
    line_start = 0
    while line_start <= len(text):
        label = _label_at(document, line_start, found)
        if label is not None:
            key, answer_start = label
            marks.append((line_start, answer_start, key))
            if key is not None:
                found.add(key)
                order.append(key)
        next_line = text.find("\n", line_start)
        if next_line < 0:
            break
        line_start = next_line + 1
    answers: dict[str, str] = {}
    for index, (_, answer_start, key) in enumerate(marks):
        if key is None:
            continue
        end = marks[index + 1][0] if index + 1 < len(marks) else len(text)
        answers[key] = clean_answer(text[answer_start:end])
    return answers, tuple(order)


def clean_answer(text: str) -> str:
    """An answer without the template's own text (its guidance, notes, sub-labels, labels and column
    headings), Markdown table rules and cell boundaries, and blank lines."""
    text = _TABLE_RULE.sub("", text).replace("|", " ")
    text = _SUB_LABEL.sub("", text)
    passages, lines = _template_passages()
    document = _Letters(text)
    letters = document.letters
    cuts: list[tuple[int, int]] = []
    offset = 0
    while offset < len(letters):
        if offset in document.starts:
            for run in passages.get(letters[offset : offset + _KEY], ()):
                spans = _match_run(document, offset, run)
                if spans:
                    cuts.extend(document.span(start, end) for start, end in spans)
                    offset = spans[-1][1]
                    break
            else:
                offset += 1
        else:
            offset += 1
    if cuts:
        kept, last = [], 0
        for start, end in cuts:
            kept.append(text[last:start])
            last = end
        kept.append(text[last:])
        text = " ".join(kept)
    cleaned = []
    for line in text.splitlines():
        stripped = line.strip(" \t*_#>:.;,()[]•·-")
        if not stripped or _letters(stripped) in lines:
            continue
        cleaned.append(line.strip())
    return "\n".join(cleaned)


# The checks of the rules. Each named group is found in English or German; its name is what an issue says
# is missing, in the draft's language.
@dataclass(frozen=True)
class Element:
    pattern: re.Pattern[str]
    en: str
    de: str


def _element(pattern: str, en: str, de: str) -> Element:
    return Element(re.compile(pattern, re.I), en, de)


VALUE_OR_RIGHT = _element(
    r"\b(?:values?|rights?|wert(?:e|es|s)?|rechte?s?)\b",
    "the value or right it represents",
    "der Wert oder das Recht",
)
LEDGER = _element(
    r"distributed[\s-]+ledger|\bdlt\b|blockchain|similar\s+technolog|ähnlich\w*\s+technologie",
    "the distributed ledger or similar technology",
    "die Distributed-Ledger- oder eine ähnliche Technologie",
)
TRANSFER_OR_STORAGE = _element(
    r"\btransfer\w*|\bstor(?:e|ed|es|ing|age)\b|übertr[aä]g\w*|übertragen|speicher\w*|gespeichert",
    "how it is transferred or stored",
    "die Übertragung oder Speicherung",
)
OFFICIAL_CURRENCY = _element(
    r"official\s+currenc\w*|\bfiat\b|amtlich\w*\s+währung\w*",
    "the official currency",
    "die amtliche Währung",
)
STABLE_VALUE = _element(
    r"stable\s+value|stabili[sz]\w*|\bpegg?(?:ed|s)?\b|wertstabil\w*|stabil\w*\s+wert\w*|gekoppelt|kopplung",
    "the stable value",
    "die Wertstabilität",
)
REFERENCE_VALUE = _element(
    r"another\s+value|other\s+values?|values?\s+or\s+rights?|combination|basket|commodit\w*|reference\s+assets?|"
    r"referenced\s+assets?|anderen?\s+wert\w*|anderes?\s+recht\w*|kombination\w*|\bkorb\b|rohstoff\w*|"
    r"referenzwert\w*|bezugswert\w*",
    "another value or right, or a combination of them",
    "ein anderer Wert, ein anderes Recht oder eine Kombination davon",
)
LEGAL_SOURCE = _element(
    r"\bart(?:icle|ikel)?\.?\s*\d+|§\s*\d+|\b(?:directive|richtlinie|regulation|verordnung)\s+"
    r"(?:\((?:eu|eg|ec|ewg|eec)\)\s+)?(?:no\.?\s+|nr\.?\s+)?\d{2,4}/\d+|\bmifid\b|\bcrr\b|\bcrd\b|\bpsd\s*2\b|"
    r"\bemd\s*2?\b|\bkwg\b|\bwphg\b|\bwpig\b|\bzag\b|\bkagb\b|\bvag\b",
    "the source of the definition (EU or national law)",
    "die Quelle der Begriffsbestimmung (EU- oder nationales Recht)",
)
ESMA_GUIDELINES = _element(
    r"art(?:icle|\.)?\s*2\s*\(5\)|artikel\s+2\s+absatz\s+5|art\.?\s*2\s+abs\.?\s*5|esma[\s-]*(?:guidelines|leitlinien)|"
    r"guidelines\s+(?:of|by)\s+esma|leitlinien\s+der\s+esma|"
    r"guidelines\s+on\s+(?:the\s+)?conditions\s+and\s+criteria|leitlinien\s+zu\s+den\s+bedingungen\s+und\s+kriterien",
    "the ESMA Guidelines under Art. 2(5) MiCAR",
    "die ESMA-Leitlinien nach Art. 2 Abs. 5 MiCAR",
)
TRANSFERABLE_SECURITIES = _element(
    r"transferable\s+securit\w*|übertragbar\w*\s+wertpapier\w*",
    "transferable securities",
    "übertragbare Wertpapiere",
)
MONEY_MARKET_INSTRUMENTS = _element(
    r"money[\s-]*market\s+instruments?|geldmarktinstrument\w*",
    "money-market instruments",
    "Geldmarktinstrumente",
)
DEPOSIT = _element(r"\bdeposits?\b|\beinlage\w*", "the deposit", "die Einlage")
FUNDS = _element(
    r"\bfunds\b|banknotes?|scriptural\s+money|electronic\s+money|e-money|geldbetr\w*|banknoten|buchgeld|e-geld",
    "funds (banknotes, coins, scriptural money or electronic money)",
    "Geldbeträge (Banknoten, Münzen, Buchgeld oder E-Geld)",
)
_WHITE_PAPER = re.compile(r"white\s*-?\s*papers?|whitepapers?", re.I)
_LOCATOR = re.compile(
    # The keyword in any case ("Part", "Teil"), the part letter in capitals: "part a" in prose is no locator.
    r"\b(?i:parts?|sections?|fields?|points?|chapters?|paragraphs?|teil|abschnitt\w*|feld\w*|ziffer\w*|kapitel|"
    r"nummer\w*|nr\.)\s+(?:[A-J](?:\.\d{1,2})?|\d+(?:\.\d+)*)\b|\b[A-J]\.\d{1,2}\b"
)
CROSS_REFERENCE_EN = "a cross-reference to a part, section or field of the white paper"
CROSS_REFERENCE_DE = "ein Querverweis auf einen Teil, Abschnitt oder ein Feld des Whitepapers"


def has_cross_reference(text: str) -> bool:
    """The text names the white paper and a part, section, field or point of it ("Part D", "field D.6")."""
    return bool(_WHITE_PAPER.search(text)) and bool(_LOCATOR.search(text))


# Art. 2(4), points (d) to (j): the terms that name each item in a brief explanation without its own labels.
EXCLUSION_TERMS: dict[str, Element] = {
    "securitisation": _element(
        r"securiti[sz]ation|verbriefung\w*",
        "securitisation positions (point (d))",
        "Verbriefungspositionen (Buchst. d)",
    ),
    "insurance": _element(
        r"insurance|versicherung\w*|retrocession|retrozession\w*",
        "insurance products and reinsurance or retrocession contracts (point (e))",
        "Versicherungsprodukte, Rückversicherungs- und Retrozessionsverträge (Buchst. e)",
    ),
    "pension_product": _element(
        r"\bpension\s+products?\b|altersvorsorgeprodukt\w*",
        "pension products (point (f))",
        "Altersvorsorgeprodukte (Buchst. f)",
    ),
    "occupational_pension": _element(
        r"occupational\s+pension\w*|betriebliche\w*\s+altersversorgung\w*",
        "occupational pension schemes (point (g))",
        "betriebliche Altersversorgungssysteme (Buchst. g)",
    ),
    "individual_pension": _element(
        r"individual\s+pension\w*|individuell\w*\s+altersvorsorge\w*",
        "individual pension products (point (h))",
        "individuelle Altersvorsorgeprodukte (Buchst. h)",
    ),
    "pepp": _element(
        r"pan-?\s*european\s+(?:personal\s+)?pension\w*|\bpepp\b|paneuropäisch\w*\s+(?:privat\w*\s+)?pensionsprodukt\w*",
        "pan-European personal pension products (point (i))",
        "Paneuropäische Private Pensionsprodukte (Buchst. i)",
    ),
    "social_security": _element(
        r"social\s+security|sozialen\s+sicherheit|sozialversicherung\w*",
        "social security schemes (point (j))",
        "Systeme der sozialen Sicherheit (Buchst. j)",
    ),
}

_AFFIRMATION = re.compile(r"\b(?:yes|confirm(?:ed|s)?|confirmation|we\s+confirm|ja|bestätig\w*)\b", re.I)
_NEGATION = re.compile(r"\b(?:no|not|nein|nicht|kein\w*)\b", re.I)


def affirms(text: str) -> bool:
    """An affirmative answer ("Yes", "Confirmed", "Bestätigt") with no negation in it."""
    return bool(_AFFIRMATION.search(text)) and not _NEGATION.search(text)


_CLASSIFICATION = re.compile(
    r"other\s+than\s+(?:an?\s+)?(?:asset-referenced|e-money|electronic\s+money|art\b|emt\b)|\butility\s+tokens?\b|"
    r"\btitle\s+ii\b|\b(?:neither|nor|not)\b[^.\n]{0,80}?\b(?:asset-referenced|e-money|electronic\s+money|arts?|emts?)\b|"
    r"\banderer?\s+kryptowert\w*\s+als\b|\butility-?\s*token\w*|\btitel\s+ii\b|"
    r"\b(?:weder|noch|kein\w*|nicht)\b[^.\n]{0,80}?(?:vermögenswertereferenziert\w*|e-geld-token\w*|\barts?\b|\bemts?\b)",
    re.I,
)


def states_classification(text: str) -> bool:
    """The text classifies the crypto-asset as one other than an ART or EMT: "other than an asset-referenced
    token", "neither an ART nor an EMT", "utility token", "Title II", "anderer Kryptowert als", "kein
    E-Geld-Token"."""
    return bool(_CLASSIFICATION.search(text))


@cache
def _member_state_patterns() -> tuple[re.Pattern[str], re.Pattern[str]]:
    names = sorted(
        {name for names in MEMBER_STATES_BY_CODE.values() for name in names}, key=len, reverse=True
    )
    by_name = re.compile(
        r"\b(?:" + "|".join(re.escape(name) for name in names) + r")\b"
        r"|\ball\s+(?:\w+\s+){0,2}member\s+states\b|\balle\w*\s+(?:\w+\s+){0,2}mitgliedstaaten\b",
        re.I,
    )
    by_code = re.compile(r"\b(?:" + "|".join(sorted(MEMBER_STATES_BY_CODE)) + r")\b")
    return by_name, by_code


def names_member_state(text: str) -> bool:
    """The text names a Member State (or an EEA state) by its English or German name or by its code in
    capitals, or all Member States."""
    by_name, by_code = _member_state_patterns()
    return bool(by_name.search(text) or by_code.search(text))


_LAW = re.compile(
    r"\blaws?\b|\blegislation\b|\bgoverned\s+by\b|\b\w*rechts?\b|\brechtsordnung\w*|\bunterlieg\w*", re.I
)


def names_law(text: str) -> bool:
    """The text names a law ("German law", "deutsches Recht", "governed by") or a Member State."""
    return bool(_LAW.search(text)) or names_member_state(text)
