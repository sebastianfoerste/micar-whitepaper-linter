"""Placeholder text that a draft leaves where an answer is still to come."""

from __future__ import annotations

import re

# Draft markers in any case. Brackets and dots are punctuation, so "[TBD]" and "t.b.d." reduce to the token.
_PLACEHOLDER = re.compile(
    # "TBA", "TBC", "TBD", "t.b.d.", "T. B. C."
    r"\bt\.?\s?b\.?\s?[acd]\b"
    r"|\bto\s+be\s+(?:announced|advised|confirmed|determined|provided)\b"
    # The "[●]" or "[•]" blank of legal drafts, an ellipsis ("[...]", "[…]") and "XX", "XXXX".
    r"|[●•…]|\.{3}|\bx{2,}\b"
    # "[insert date]", "[Insert name of the issuer]".
    r"|\[\s*insert\b[^\]]*\]"
    # German drafts: "noch offen", "folgt", "wird nachgereicht", "N.N.".
    r"|\bnoch\s+offen\b|\bfolgt\b|\bwird\s+nachgereicht\b|\bn\.\s?n\.",
    re.I,
)
# "N/A", "n. a.", "not applicable", "none", "nil" or a dash: the field is marked as not applying. German
# drafts write "entfällt", "nicht anwendbar", "nicht zutreffend", "keine" or "keine Angabe" ("k. A.").
_NOT_APPLICABLE = re.compile(
    r"^(?:n\s*/?\s*a|n\.\s?a|not\s+applicable|none|nil|[-\u2013\u2014]+"
    r"|entf(?:ä|ae)llt|nicht\s+(?:anwendbar|zutreffend)|keine(?:\s+angaben?)?|k\.\s?a)?\.?$",
    re.I,
)


# The starter template's note to the drafter ("REPLACE: Plain-language summary with ..."): the section is
# still to be written, however many words the note has.
_TEMPLATE_NOTE = re.compile(r"\s*REPLACE:")


def is_template_note(text: str) -> bool:
    """True if the text opens with the starter template's "REPLACE:" marker (in capitals, as the template
    writes it)."""
    return bool(_TEMPLATE_NOTE.match(text))


def is_placeholder(text: str) -> bool:
    """True if the text holds a placeholder and nothing else but punctuation: "TBD.", "[●]", "TBC / TBA",
    or is still the starter template's note to the drafter ("REPLACE: ...", is_template_note).

    A short real answer is not one: "TBC Bank", "XXL Logistics", "Date of notification: TBD" keep words.
    """
    if is_template_note(text):
        return True
    return bool(_PLACEHOLDER.search(text)) and not re.search(r"\w", _PLACEHOLDER.sub("", text))


def is_not_applicable(text: str) -> bool:
    """True if the text is empty or says only that the item does not apply: "N/A", "none", "-", "entfällt"."""
    return bool(_NOT_APPLICABLE.match(text.strip()))


# An answer that opens by saying the item does not apply and may give the reason after it: "N/A - no cap",
# "Not applicable as the supply is not limited", "This field does not apply.", "Not available." (for a field
# the template asks for "where available"), "Entfällt, da ...", "Nicht verfügbar", "Keine Angabe, da ...",
# "k. A. (folgt)". A word that runs on ("Nash", "nicht anwendbare Regeln") does not count, "NA" counts only
# before punctuation ("NA, as above", not "NA Holding"). For initials see _INITIALS. "None", "nil", "keine"
# and a dash count alone only: with a text after them they are often the answer itself ("None. The token
# confers no rights.") or a list ("- first risk").
_OPENS_NOT_APPLICABLE = re.compile(
    r"^(?:(?:this\s+(?:field|item)\s+)?does\s+not\s+apply"
    r"|n\s*/\s*a|na(?=\s*[,;:.(\u2013\u2014]|\s+-\s)"
    r"|[nk]\.\s?a\."
    r"|not\s+(?:applicable|available)"
    r"|entf(?:ä|ae)llt|nicht\s+(?:anwendbar|zutreffend|verf(?:ü|ue)gbar)|keine\s+angaben?)(?![\w/])",
    re.I,
)
# "N.A." or "K.A." in capitals before a capitalised word that opens no reason: the letters are a person's or a
# firm's initials ("N.A. Example").
_INITIALS = re.compile(
    r"^[NK]\.\s?A\.\s+(?!(?:[NK]\.\s?A|N/A|TB[ACD]|An?|As|Because|Due|For|If|In|It|No|None|Not|Only|See|Since|The"
    r"|There|This|Das|Da|Der|Die|Ein|Eine|Es|Folgt|Kein|Keine|Nicht|Noch|Nur|Siehe|Weil|Wird)\b)[A-ZÄÖÜ]"
)
# An answer that says only that the information is not there: it leaves open whether the item applies.
_NOT_STATED = re.compile(
    r"^(?:not\s+available|nicht\s+verf(?:ü|ue)gbar|keine\s+angaben?|k\.\s?a\.?)(?!\w)", re.I
)

# An answer that says only that the information is not known. A sentence that goes on is one that answers
# the field: "Unknown vulnerabilities may remain", "Not known to be exploitable", "No information about the
# token is stored off-chain", "No information is available, so the offeror measured its own nodes". So the
# words must be followed by nothing, a new sentence, a last remark in brackets or after a dash, a reason, a
# time or the sources searched, and after a time by no clause that says what is open or what nothing points to
# (_GOES_ON): "It is unknown at present whether ...", "No information is available to date that suggests ...".
_DASH = r"(?:\s+[-\u2013]\s|\s*\u2014)"
_GOES_ON = (
    r"(?![^.;]*(?:(?<!time )(?<!date on )\b(?:that|which)\b(?!\s+time\b)"
    r"|\b(?:how|if|what|when|where|whether|who|whose|why|ob|dass|wann|welche\w*|wie)\b"
    r"|\bto\s+(?:believe|expect|indicate|show|suggest|support)\b"
    r"|\b(?:contradict|indicat|point|show|suggest|hindeut|hinweis)(?:s|e[ns]?|ed|ing|end)?\b"
    r"|,\s+(?:das|der|die)\b))"
)
_TIME = (
    r"(?:at\s+(?:present|(?:the|this)\s+(?:(?:current|present)\s+)?(?:date|moment|point|stage|time))"
    r"|as\s+(?:of|yet)|for\s+(?:now|the\s+(?:moment|present|time\s+being))|so\s+far|until|yet"
    r"|(?:during(?:\s+the)?|when|while)\s+(?:drafting|drawing\s+up|preparation|preparing|writing)"
    rf"|bislang|bisher|derzeit|zurzeit|zur\s+zeit|zum\s+(?:\w+\s+)?(?:stichtag|zeitpunkt))\b{_GOES_ON}"
)
_ENDS = rf"\W*$|\s*[.;](?!\w)|{_DASH}(?!.*{_DASH})|\s*\([^)]*\)\W*$|\s*/\s*n/?a\b"
_REASON = r",\s+(?:as|da)\b|,?\s+(?:as\s+(?:it|no|the|there|this)|because|due|since|weil)\b"
_WHEN = (
    rf",?\s+{_TIME}"
    rf"|(?<!information)(?<!informationen)\s+(?:aus|based\s+on|from|in)\s+(?:[\w-]+\s+){{0,3}}"
    r"(?:information|quellen|sources)"
    rf"(?:\W*$|\s*[.;](?!\w)|,?\s+{_TIME})"
)
_FIELD = (
    r"(?:\s+(?:(?:about|concerning|for|on|regarding|(?:in|with)\s+(?:regards?|relation|respect)\s+to"
    r"|(?:ü|ue)ber|zu)\s+)(?:the|this|that|these|dies\w*)\s+(?:crypto-?\s?asset|field|item|matter|point|question"
    r"|section|subject|topic|token|feld|frage|kryptowert|punkt|thema)\b)?"
)
_TO_WHOM = r"(?:\s+to\s+(?:us|the\s+(?:applicant|drafters?|issuer|offeror|operator)))?"
_KEINE = r"keine\s+informationen"
_SAYS_UNKNOWN = (
    r"(?:"
    # "Unknown", "Not yet known", "Unknown to the issuer", "Noch nicht bekannt"
    r"(?:(?:currently|presently|derzeit|bislang|bisher)\s+)?"
    r"(?:unknown|not\s+(?:(?:currently|yet)\s+)?known|unbekannt|(?:(?:derzeit|noch)\s+){0,2}nicht\s+bekannt)"
    # "No information available", "There is no information on this field", "No information could be identified
    # in regards to this field at the time of drafting"
    rf"|(?:there\s+(?:is|was)\s+(?:currently\s+)?)?no\s+information{_FIELD}"
    r"(?:\s+(?:(?:is|was)\s+)?(?:(?:currently|yet)\s+)?(?:available|found|identified|known|obtained|provided)"
    r"|\s+(?:(?:can|could)\s+be|has\s+been)\s+(?:determined|found|identified|obtained|provided))?"
    # "The information is not known", "It is unknown"
    r"|(?:(?:the|this)\s+)?information\s+(?:(?:is|was)\s+)?(?:(?:currently\s+)?unknown"
    r"|not\s+(?:(?:currently|yet)\s+)?(?:available|known))"
    r"|(?:it|this)\s+is\s+(?:(?:currently\s+)?unknown|not\s+(?:(?:currently|yet)\s+)?known)"
    # "Could not be found while drafting this white paper"
    r"|(?:(?:it|this|(?:the|this)\s+information)\s+)?could\s+not\s+be"
    r"\s+(?:ascertained|determined|found|identified|obtained)"
    r"|(?:(?:dies|es)\s+)?konnten?\s+(?:(?:bislang|bisher|derzeit)\s+)?nicht"
    r"\s+(?:ermittelt|festgestellt|gefunden|identifiziert)\s+werden"
    # "Keine Informationen verfügbar", "Es sind keine Informationen vorhanden", "Hierzu liegen keine
    # Informationen vor", "Die Information ist nicht bekannt"
    rf"|(?:keine\s+information|(?:(?:es|hierzu|dazu)\s+(?:sind|waren)\s+(?:derzeit\s+)?)?{_KEINE}){_FIELD}"
    r"(?:\s+(?:bekannt|ermittelt|gefunden|verf(?:ü|ue)gbar|vorhanden))?"
    rf"|(?:(?:es|hierzu|dazu)\s+)?(?:liegen|lagen)\s+(?:(?:uns|hierzu|dazu|derzeit|noch)\s+){{0,3}}{_KEINE}{_FIELD}\s+vor"
    rf"|(?:(?:es|hierzu|dazu)\s+)?konnten\s+{_KEINE}{_FIELD}\s+(?:ermittelt|gefunden)(?:\s+werden)?"
    r"|(?:(?:die|diese)\s+)?information(?:en)?\s+(?:ist|sind)\s+(?:unbekannt"
    r"|(?:(?:derzeit|noch)\s+){0,2}nicht\s+(?:bekannt|verf(?:ü|ue)gbar))"
    rf"){_FIELD}{_TO_WHOM}"
)
# "Cannot be determined" says so too, but only alone or with a time: with a reason, an "until" or a sentence
# after it, it can be the answer ("Cannot be determined yet, as the price results from an auction").
_CANNOT_BE = (
    r"(?:(?:it|this|(?:the|this)\s+information)\s+)?can\s?not\s+be"
    rf"\s+(?:ascertained|determined|found|identified){_FIELD}"
)
_NOT_KNOWN = re.compile(
    rf"^\W*(?:{_SAYS_UNKNOWN}(?={_ENDS}|{_REASON}|{_WHEN})"
    rf"|{_CANNOT_BE}(?!.*\b(?:as(?!\s+(?:at|of|yet)\b)|because|da|due|given|since|until|weil)\b)"
    rf"(?=\W*$|,?\s+{_TIME}[^.;]*\W*$))",
    re.I,
)

def opens_not_applicable(text: str) -> bool:
    """True if the text is not applicable (is_not_applicable) or opens by saying so before a reason: "N/A -
    no cap", "This field does not apply.", "Not available.". The checks that ask whether a template field is
    answered (declined) read such an answer as they read "N/A", and the type checks skip it; the section
    checks and the comparison of language versions (language_parity.py) read it as written. "N.A." counts
    before any word here, also where declined reads initials: a date, code or amount holds no name."""
    text = text.strip()
    if is_not_applicable(text):
        return True
    return bool(_OPENS_NOT_APPLICABLE.match(text)) and not (text.startswith("K") and _INITIALS.match(text))


def _answer_lines(text: str) -> list[str]:
    """The lines of a field's answer that hold more than a placeholder."""
    return [line.strip() for line in text.split("\n") if line.strip() and not is_placeholder(line.strip())]


def declined(text: str) -> bool:
    """True if a template field is marked not applicable, with or without a reason after the mark: every line
    that holds more than a placeholder opens with the mark (opens_not_applicable) and not with the initials
    of a name ("N.A. Example"). The reason is for a reviewer to judge. The point rules, the contact rules,
    RTS.CLASSIFICATION_DATA, RTS.SUSTAINABILITY_INDICATORS and ITS.CROSS_FIELD_CONSISTENCY ask this one
    question here."""
    lines = _answer_lines(text)
    return bool(lines) and all(opens_not_applicable(line) and not _INITIALS.match(line) for line in lines)


def not_known(text: str) -> bool:
    """True if a template field says that the information is not known: "Unknown", "Not known at this time",
    "Unbekannt", "No information could be identified in regards to this field ...", "Es liegen keine
    Informationen vor" (_NOT_KNOWN). Every line that holds more than a placeholder must say so or be marked
    not applicable, and one must say so.

    Such an answer gives no information, but unlike "N/A" it does not say that the item does not apply, so it
    is no declined answer and relieves no other field. The type checks report it in a field with a data type
    or closed list; the point rules, RTS.CLASSIFICATION_DATA and RTS.SUSTAINABILITY_INDICATORS in the others.
    Only common wordings are recognised, and none that stands in the middle of an answer. A new sentence after
    the words is read as a remark, as it is after "N/A", also where it holds the answer.
    """
    lines = _answer_lines(text)
    unknown = [bool(_NOT_KNOWN.match(line)) for line in lines]
    return any(unknown) and all(is_so or declined(line) for is_so, line in zip(unknown, lines, strict=True))


def without_declined_lines(text: str) -> str:
    """A field's text without the lines that hold only "N/A", with or without a reason, where another line
    gives an answer; any other text as it is. A field printed in several rows has a line for each row without
    an answer (numbered_fields.py), and "N/A" there is no part of the answer the other rows give. A
    placeholder line stays, as that row is still open, and so does one that says that the information is not
    known (not_known), which gives no answer either."""
    lines = [line for line in text.split("\n") if line.strip()]
    kept = [line for line in lines if not declined(line)]
    answered = any(not is_placeholder(line) and not not_known(line) for line in kept)
    return "\n".join(kept) if answered and len(kept) < len(lines) else text


def gives_reason(text: str) -> bool:
    """True if a declined answer holds more than the bare mark: a reason may follow it."""
    return declined(text) and not all(is_not_applicable(line) for line in _answer_lines(text))


def not_stated(text: str) -> bool:
    """True if a declined answer says only that the information is missing ("Not available", "keine Angabe"),
    so it does not say that the item does not apply."""
    return declined(text) and any(_NOT_STATED.match(line) for line in _answer_lines(text))
