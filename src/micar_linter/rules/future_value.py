"""No assertions on the future value of the crypto-asset (Art. 6 Abs. 4 and Art. 19 Abs. 3 MiCAR).

Art. 6(4) MiCAR bars a white paper for a crypto-asset other than an ART or EMT, and Art. 19(3) a white paper
for an ART, from containing "any assertions as regards the future value of the crypto-asset", other than the
statement of Art. 6(5) or Art. 19(4) (the crypto-asset may lose its value in part or in full, may not always
be transferable, may not be liquid). Title IV has no such paragraph for e-money tokens, so EMT white papers do
not run the rule. The wording of both paragraphs was read in the Official Journal text in English and German
(OJ L 150, 9.6.2023, CELEX 32023R1114) as the Publications Office Cellar served it on 2026-12-15:
"shall not contain any assertions as regards the future value of the crypto-asset(s), other than the
statement referred to in paragraph 5 (4)" and "darf außer der in Absatz 5 (4) genannten Erklärung keine
Aussagen über den künftigen Wert des Kryptowerts (der Kryptowerte) enthalten".

The rule reads every section and, for a document file, the text outside the sections, and looks for the
wording below in English and German, in a draft of either language. Each pattern has one named group, which
the finding reports with underscores read as spaces, never the matched text. The patterns look for firm
statements and forecasts of a rising, guaranteed or targeted value; hedged risk wording ("may increase or
decrease") and the loss-of-value statement of paragraph 5 or 4 are not matched. future_value.py drops a match
that a negation earlier in its sentence governs ("there is no guarantee that the price will rise"), and for a
match after "that" or "dass", also one that a negation later in the sentence governs ("dass der Kurs steigen
wird, ist nicht garantiert"). The rule sends what it finds to review and never decides whether a sentence is
an assertion on the future value: that is the practising lawyer's call.
"""

from __future__ import annotations

from micar_linter.rules.base import Rule, Severity

# A word between the subject and the verb that does not negate it ("will soon rise", not "will not rise").
_ONE_WORD = r"(?:(?!not\b|never\b|no\b|hardly\b)\w+\s+)?"
_RISE_EN = r"(?:rise|increase|grow|climb|double|triple|multiply|skyrocket|soar|go\s+up|appreciate)"

# Prices that the offer or the market for something else sets ("the offer price will increase after the first
# tranche", "energy prices will rise") and the value of the reserve of assets are no assertion on the value of
# the crypto-asset.
_OTHER_PRICE_EN = (
    r"(?<!\boffer )(?<!\bissue )(?<!\bissuance )(?<!\bsubscription )(?<!\bsale )(?<!\bsales )"
    r"(?<!\bpurchase )(?<!\bredemption )(?<!\bticket )(?<!\bunit )(?<!\bnominal )(?<!\benergy )"
    r"(?<!\belectricity )(?<!\bpower )(?<!\bgas )(?<!\bfuel )(?<!\bservice )"
)
_NOT_RESERVE_EN = r"(?!(?:the\s+)?reserves?\b)"

RISING_VALUE_EN = (
    rf"(?P<rising_value>{_OTHER_PRICE_EN}\b(?:price|value|worth|valuation)s?\s+"
    rf"(?:of\s+{_NOT_RESERVE_EN}(?:[\w$-]+\s+){{1,3}})?"
    r"(?:will|shall|is\s+(?:going|set|expected|projected|anticipated|forecast|predicted|likely|bound)\s+to"
    r"|are\s+(?:going|set|expected|projected|anticipated|forecast|predicted|likely|bound)\s+to)\s+"
    rf"{_ONE_WORD}{_RISE_EN}\b"
    rf"|\bwill\s+{_ONE_WORD}(?:rise|increase|grow|climb|soar|skyrocket|gain)\s+in\s+(?:value|price)\b"
    r"|\b(?:tokens?|crypto-assets?|coins?|units?)\s+(?:will|are\s+expected\s+to|is\s+expected\s+to)\s+"
    rf"{_ONE_WORD}(?:appreciate|gain\s+value|increase\s+in\s+value|rise\s+in\s+value)\b)"
)
PRICE_FORECAST_EN = (
    r"(?P<price_forecast>\b(?:price|value|valuation)\s+(?:targets?|forecasts?|projections?|predictions?)\b"
    r"|\b(?:target|projected|forecast|predicted|anticipated)\s+(?:token\s+|market\s+)?(?:prices?|values?"
    r"|valuations?)\b"
    rf"|{_OTHER_PRICE_EN}\b(?:price|value|tokens?|crypto-assets?|coins?)\s+"
    r"(?:will|is\s+expected\s+to|are\s+expected\s+to)\s+(?:be\s+worth|trade\s+at|reach)\b)"
)
GUARANTEED_VALUE_EN = (
    r"(?P<guaranteed_value>(?<!\bno )(?<!\bnot )(?<!\bwithout )"
    r"\b(?:guaranteed|assured|secured)\s+(?:minimum\s+|future\s+)?(?:value|price|appreciation|value\s+increase)\b"
    r"|\b(?:value|price)\s+(?:is|are|will\s+be)\s+(?:guaranteed|assured)\b"
    r"|\bcannot\s+lose\s+(?:its\s+|their\s+)?value\b"
    r"|\bwill\s+(?:never|not)\s+lose\s+(?:its\s+|their\s+|any\s+)?value\b)"
)
MULTIPLE_RETURN_EN = (
    r"(?P<multiple_return>\b\d+\s*x\s+(?:returns?|gains?|profits?|increase|growth)\b"
    r"|\b\d+-fold\s+(?:returns?|gains?|increase|growth)\b|\bto\s+the\s+moon\b)"
)

_RISE_DE = r"(?:steigen|zulegen|wachsen|anziehen|sich\s+verdoppeln|sich\s+vervielfachen|explodieren)"
RISING_VALUE_DE = (
    r"(?P<steigender_wert>\b(?:preis|kurs|wert)\w*\s+(?:\w+\s+){0,3}?(?:wird|werden|soll|sollen)\s+"
    rf"(?:(?!nicht\b|nie\b|niemals\b|kaum\b)\w+\s+){{0,2}}?{_RISE_DE}\b"
    rf"|\b(?:preis|kurs|wert)\w*\s+(?:\w+\s+){{0,2}}?{_RISE_DE}\s+(?:wird|werden)\b"
    r"|\bwird\s+(?:(?!nicht\b|nie\b)\w+\s+){0,2}?(?:im\s+(?:wert|preis|kurs)\s+steigen|an\s+wert\s+gewinnen)\b"
    r"|\bwertsteigerung\s+(?:ist|wird)\s+(?:\w+\s+)?(?:erwartet|sicher|gewiss|garantiert)\b)"
)
PRICE_FORECAST_DE = (
    r"(?P<kursprognose>\b(?:kurs|preis|wert)(?:ziel|prognose|erwartung|vorhersage)\w*"
    r"|\b(?:erwartete|prognostizierte|angestrebte)[nrs]?\s+(?:kurs|preis|wert|marktwert|wertentwicklung)\w*\b)"
)
GUARANTEED_VALUE_DE = (
    r"(?P<garantierter_wert>(?<!\bkeine )(?<!\bkeinen )(?<!\bnicht )(?<!\bohne )"
    r"\bgarantierte[nrs]?\s+(?:mindest)?(?:wert|preis|kurs|wertsteigerung|wertzuwachs)\w*\b"
    r"|\b(?:wert|preis|kurs)\s+(?:ist|wird)\s+garantiert\b"
    r"|\bkann\s+(?:seinen\s+|ihren\s+)?wert\s+nicht\s+verlieren\b"
    r"|\bwird\s+(?:seinen\s+|ihren\s+)?wert\s+(?:nie|niemals|nicht)\s+verlieren\b)"
)
MULTIPLE_RETURN_DE = (
    r"(?P<vielfache_rendite>\b\d+\s*x\s+(?:rendite|gewinn|wertsteigerung)\w*"
    r"|\b\d+-fache[nrs]?\s+(?:rendite|gewinn|wertsteigerung|wertzuwachs)\w*)"
)

FUTURE_VALUE_PATTERNS_EN = (RISING_VALUE_EN, PRICE_FORECAST_EN, GUARANTEED_VALUE_EN, MULTIPLE_RETURN_EN)
FUTURE_VALUE_PATTERNS_DE = (RISING_VALUE_DE, PRICE_FORECAST_DE, GUARANTEED_VALUE_DE, MULTIPLE_RETURN_DE)

# The finding anchors to the summary (Rule.section); the rule reads every section.
FUTURE_VALUE_SECTION = "summary"


def _future_value_rule(rule_id: str, citation: str, statement: str) -> Rule:
    return Rule(
        rule_id=rule_id,
        citation=citation,
        section=FUTURE_VALUE_SECTION,
        label=(
            "No assertions on the future value of the crypto-asset other than the loss-of-value statement of "
            f"{statement} (listed wording only; every section)"
        ),
        prohibited_patterns=FUTURE_VALUE_PATTERNS_EN,
        prohibited_patterns_de=FUTURE_VALUE_PATTERNS_DE,
        min_words=0,
        severity=Severity.MAJOR,
    )


ANNEX_I_FUTURE_VALUE = _future_value_rule("ANNEX_I.FUTURE_VALUE", "Art. 6 Abs. 4 MiCAR", "Art. 6(5)")
ANNEX_II_FUTURE_VALUE = _future_value_rule("ANNEX_II.FUTURE_VALUE", "Art. 19 Abs. 3 MiCAR", "Art. 19(4)")
FUTURE_VALUE_RULE_IDS = frozenset({ANNEX_I_FUTURE_VALUE.rule_id, ANNEX_II_FUTURE_VALUE.rule_id})
