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
# before punctuation ("NA, as above", not "NA Holding"), and "N.A." or "K.A." in capitals does not count
# before a capitalised word that opens no reason, where the letters are a person's or a firm's initials ("N.A.
# Example"). "None", "nil", "keine" and a dash count alone only: with a text after them they are often the
# answer itself ("None. The token confers no rights.") or a list ("- first risk").
_OPENS_NOT_APPLICABLE = re.compile(
    r"^(?:(?:this\s+(?:field|item)\s+)?does\s+not\s+apply"
    r"|n\s*/\s*a|na(?=\s*[,;:.(\u2013\u2014]|\s+-\s)"
    r"|(?!(?-i:[NK]\.\s?A\.\s+(?!(?:As|Because|Da|Folgt|Not|Nicht|Noch|See|Siehe|Since|The|There|This|Weil|Wird)\b)"
    r"[A-ZÄÖÜ]))[nk]\.\s?a\."
    r"|not\s+(?:applicable|available)"
    r"|entf(?:ä|ae)llt|nicht\s+(?:anwendbar|zutreffend|verf(?:ü|ue)gbar)|keine\s+angaben?)(?![\w/])",
    re.I,
)
# An answer that says only that the information is not there: it leaves open whether the item applies.
_NOT_STATED = re.compile(
    r"^(?:not\s+available|nicht\s+verf(?:ü|ue)gbar|keine\s+angaben?|k\.\s?a\.?)(?!\w)", re.I
)


def opens_not_applicable(text: str) -> bool:
    """True if the text is not applicable (is_not_applicable) or opens by saying so before a reason: "N/A -
    no cap", "This field does not apply.", "Not available.". The checks that ask whether a template field is
    answered (declined) read such an answer as they read "N/A", and the type checks skip it; the section
    checks and the comparison of language versions (language_parity.py) read it as written."""
    return is_not_applicable(text) or bool(_OPENS_NOT_APPLICABLE.match(text.strip()))


def _answer_lines(text: str) -> list[str]:
    """The lines of a field's answer that hold more than a placeholder."""
    return [line.strip() for line in text.split("\n") if line.strip() and not is_placeholder(line.strip())]


def declined(text: str) -> bool:
    """True if a template field is marked not applicable, with or without a reason after the mark: every line
    that holds more than a placeholder opens with the mark (opens_not_applicable). The reason is for a
    reviewer to judge. The point rules, the contact rules, RTS.CLASSIFICATION_DATA,
    RTS.SUSTAINABILITY_INDICATORS and ITS.CROSS_FIELD_CONSISTENCY ask this one question here."""
    lines = _answer_lines(text)
    return bool(lines) and all(opens_not_applicable(line) for line in lines)


def gives_reason(text: str) -> bool:
    """True if a declined answer holds more than the bare mark: a reason may follow it."""
    return declined(text) and not all(is_not_applicable(line) for line in _answer_lines(text))


def not_stated(text: str) -> bool:
    """True if a declined answer says only that the information is missing ("Not available", "keine Angabe"),
    so it does not say that the item does not apply."""
    return declined(text) and any(_NOT_STATED.match(line) for line in _answer_lines(text))
