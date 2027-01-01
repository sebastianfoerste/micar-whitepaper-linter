"""Absolute claims under Art. 6(2), Art. 19(2) and Art. 51(2) MiCAR.

Each of those paragraphs requires the information in the white paper to be fair, clear and not misleading.
They do not list forbidden phrases. The future-value rules already cover assertions on the future value
(Art. 6(4) and Art. 19(3)). This rule looks only for listed English and German wording that states an
absolute quality a white paper cannot establish from its own text: no risk, complete safety, a guaranteed
return, approval by an authority, a state guarantee, or full insurance. Matches go to Review. Whether a
sentence is misleading stays the practising lawyer's call.

The paragraphs were read in the Official Journal text in English and German (OJ L 150, 9.6.2023, CELEX
32023R1114) as the Publications Office Cellar served it on 2027-01-01:
"All of the information listed in paragraph 1 shall be fair, clear and not misleading."
"Alle in Absatz 1 aufgeführten Informationen müssen redlich und eindeutig und dürfen nicht irreführend sein."
Art. 19(2) and Art. 51(2) use the same requirement.
"""

from __future__ import annotations

import re

from micar_linter.rules.base import Rule, Severity

NO_RISK_EN = (
    r"(?P<no_risk>(?<!\bnot )(?<!\bnever )\b(?:risk[- ]free|riskless|zero[- ]risk|no[- ]risk)\b"
    r"(?![- ](?:warnings?|disclosures?|statements?)\b)"
    r"|(?<!\bnot )\bwithout\s+(?:any\s+)?risks?\b)"
)
COMPLETELY_SAFE_EN = (
    r"(?P<completely_safe>(?<!\bnot )(?<!\bnever )\b(?:completely|totally|absolutely|entirely|100\s*%|fully)"
    r"\s+safe\b"
    r"|\b(?:the\s+)?safest\s+(?:investment|crypto-asset|token|option)\b)"
)
GUARANTEED_RETURN_EN = (
    r"(?P<guaranteed_return>(?<!\bno )(?<!\bnot )(?<!\bwithout )"
    r"\bguarantee(?:d|s)?\s+(?:(?:a|an|the)\s+)?(?:\w+\s+){0,2}?"
    r"(?:returns?|profits?|yields?|income|gains?)\b"
    r"|\b(?:returns?|profits?|yields?|income|gains?)\s+(?:is|are|will\s+be)\s+guaranteed\b)"
)
APPROVAL_CLAIM_EN = (
    r"(?P<approval_claim>(?<!\bnot )(?<!\bnot been )(?<!\bnever been )"
    r"\b(?:approved|endorsed|certified)\s+by\s+(?:(?:the|a|an|any)\s+)?"
    r"(?:bafin|esma|eba|ecb|competent\s+authorit(?:y|ies)|financial\s+(?:regulator|supervisor))\b"
    r"|\bmicar?[- ]approved\b)"
)
STATE_GUARANTEE_EN = (
    r"(?P<state_guarantee>(?<!\bnot )(?<!\bno )"
    r"\b(?:government|state|sovereign)[- ]guaranteed\b"
    r"|\bguaranteed\s+by\s+(?:the\s+)?(?:government|state)\b)"
)
FULLY_INSURED_EN = (
    r"(?P<fully_insured>(?<!\bnot )\b(?:fully|completely)\s+insured\b|\b100\s*%\s+insured\b)"
)

NO_RISK_DE = (
    r"(?P<kein_risiko>(?<!\bnicht )\b(?:risikofrei\w*|risikolos\w*|null\s+risiko)\b"
    r"|(?<!\bnicht )\bohne\s+(?:jedes\s+|jegliches\s+)?risiko\b|\bkein(?:erlei)?\s+risiko\b)"
)
COMPLETELY_SAFE_DE = (
    r"(?P<voellig_sicher>(?<!\bnicht )\b(?:völlig|voellig|absolut|hundertprozentig)\s+sicher\w*\b"
    r"|\bsicherste[nrs]?\s+(?:anlage|kryptowert|token)\b)"
)
GUARANTEED_RETURN_DE = (
    r"(?P<garantierte_rendite>(?<!\bkeine )(?<!\bnicht )(?<!\bohne )"
    r"\bgarantiert(?:e|en|er|es)?\s+(?:\w+\s+){0,2}?"
    r"(?:renditen?|gewinnen?|gewinne?|erträgen?|ertrag)\b"
    r"|\b(?:renditen?|gewinne?|erträge|ertrag)\s+(?:ist|sind|wird|werden)\s+garantiert\b)"
)
APPROVAL_CLAIM_DE = (
    r"(?P<behauptete_genehmigung>\b(?:von|durch)\s+(?:(?:der|die|einer)\s+)?"
    r"(?:bafin|esma|eba|ezb|zuständigen\s+behörde|finanzaufsicht)\s+(?:\w+\s+){0,2}?"
    r"(?:genehmigt|gebilligt|zertifiziert)\b)"
)
STATE_GUARANTEE_DE = (
    r"(?P<staatlich_garantiert>(?<!\bnicht )\b(?:staatlich|öffentlich)\s+garantiert\w*\b"
    r"|\bvom\s+staat\s+garantiert\w*\b)"
)
FULLY_INSURED_DE = r"(?P<voll_versichert>(?<!\bnicht )\b(?:voll|vollständig)\s+versichert\w*\b)"

ABSOLUTE_CLAIM_PATTERNS_EN = (
    NO_RISK_EN,
    COMPLETELY_SAFE_EN,
    GUARANTEED_RETURN_EN,
    APPROVAL_CLAIM_EN,
    STATE_GUARANTEE_EN,
    FULLY_INSURED_EN,
)
ABSOLUTE_CLAIM_PATTERNS_DE = (
    NO_RISK_DE,
    COMPLETELY_SAFE_DE,
    GUARANTEED_RETURN_DE,
    APPROVAL_CLAIM_DE,
    STATE_GUARANTEE_DE,
    FULLY_INSURED_DE,
)

ABSOLUTE_CLAIMS_SECTION = "summary"

ABSOLUTE_CLAIMS_RULE = Rule(
    rule_id="COMMON.ABSOLUTE_CLAIMS",
    citation="Art. 6 Abs. 2, Art. 19 Abs. 2, Art. 51 Abs. 2 MiCAR",
    section=ABSOLUTE_CLAIMS_SECTION,
    label=(
        "No listed absolute claims that can make the information misleading "
        "(wording only; every section; Review only)"
    ),
    prohibited_patterns=ABSOLUTE_CLAIM_PATTERNS_EN,
    prohibited_patterns_de=ABSOLUTE_CLAIM_PATTERNS_DE,
    min_words=0,
    severity=Severity.MAJOR,
)
ABSOLUTE_CLAIMS_RULE_IDS = frozenset({ABSOLUTE_CLAIMS_RULE.rule_id})

# Same sentence split as the future-value helper. A negation within six words before the match stops it,
# so "not completely safe" and "does not claim that the token is risk-free" do not count. "without" is not
# a negation here: "without any risk" is itself a listed claim.
_SENTENCE_END = re.compile(r"[.!?;](?=\s|$)|\n\s*\n")
_SOFT_BREAK = re.compile(r"\u00ad\s*|[\u200b\u200c\u200d\u2060\ufeff]")
_UNICODE_HYPHENS = str.maketrans({"\u2010": "-", "\u2011": "-"})
_WHITESPACE = re.compile(r"[ \t\r\f\v]+")
_NEAR_NEGATION = re.compile(
    r"\b(?:no|not|never|nor|cannot|can't|neither|kein\w*|nicht|nie|niemals)\b(?:\s+\S+){0,6}\s*$",
    re.IGNORECASE,
)


def _normalised(text: str) -> str:
    return _WHITESPACE.sub(" ", _SOFT_BREAK.sub("", text).translate(_UNICODE_HYPHENS))


def _negated_before(text: str, start: int) -> bool:
    begin = 0
    for found in _SENTENCE_END.finditer(text, 0, start):
        begin = found.end()
    return bool(_NEAR_NEGATION.search(text[begin:start]))


def claim_names(text: str, patterns: tuple[str, ...]) -> list[str]:
    """The names of listed absolute claims outside a nearby negation, each once, underscores as spaces."""
    normalised = _normalised(text)
    names: list[str] = []
    for pattern in patterns:
        compiled = re.compile(pattern, re.IGNORECASE)
        for match in compiled.finditer(normalised):
            if _negated_before(normalised, match.start()):
                continue
            for name, value in match.groupdict().items():
                label = name.replace("_", " ")
                if value is not None and label not in names:
                    names.append(label)
            break
    return names
