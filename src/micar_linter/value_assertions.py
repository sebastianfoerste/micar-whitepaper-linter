"""Text helper for the future-value rules of Art. 6 Abs. 4 and Art. 19 Abs. 3 MiCAR (rules/future_value.py).

linter.py turns the names found here into a finding. The helper reads text only, in English and German
whatever the draft's language, and needs nothing beyond the standard library (the playground reaches it on
the JSON path).
"""

from __future__ import annotations

import re

# A full stop, question mark, exclamation mark or semicolon before a space or the end, or a blank line, ends a
# sentence. "1.5" and "www.example.org" do not; an abbreviation such as "Art. 6" does, which only shortens the
# part of the sentence that is read for a negation.
_SENTENCE_END = re.compile(r"[.!?;](?=\s|$)|\n\s*\n")
_SOFT_BREAK = re.compile(r"\u00ad\s*|[\u200b\u200c\u200d\u2060\ufeff]")
_UNICODE_HYPHENS = str.maketrans({"\u2010": "-", "\u2011": "-"})
_WHITESPACE = re.compile(r"[ \t\r\f\v]+")

# A negation that governs the match: a negating word, at most four words before a word of guaranteeing,
# promising or predicting ("there is no guarantee that", "cannot be assured", "does not represent or warrant",
# "es kann nicht garantiert werden, dass", "keine Gewähr"), or a sentence that calls the matter uncertain.
_NEGATION = re.compile(
    r"\b(?:no|not|never|nor|cannot|can't|nobody|neither|without|kein\w*|nicht|nie|niemals|niemand)\b"
    r"(?:\s+\S+){0,4}?\s+"
    r"(?:guarante\w*|assur\w*|promis\w*|warrant\w*|ensur\w*|certain\w*|predict\w*|foresee\w*|forecast\w*"
    r"|represent\w*|assert\w*|garant\w*|gewähr\w*|zusicher\w*|zugesichert|versproch\w*|versprech\w*"
    r"|vorhersag\w*|vorhergesagt|voraussag\w*|vorausgesagt|prognostiz\w*|sicher\w*|behaupt\w*)\b"
    r"|\b(?:no\s+one|nobody|niemand)\s+(?:\S+\s+){0,2}?(?:can|could|kann|könnte)\b"
    r"|\b(?:uncertain|unpredictable|ungewiss|unvorhersehbar|nicht\s+vorhersehbar)\b",
    re.IGNORECASE,
)
# A match in a clause that "that", "whether", "dass" or "ob" opens may be governed by a negation after it
# ("Dass der Kurs steigen wird, ist nicht garantiert", "Whether the price will rise is uncertain").
_CLAUSE_OPENER = re.compile(r"\b(?:that|whether|dass|ob)\b", re.IGNORECASE)


def _normalised(text: str) -> str:
    """The text with soft hyphens and invisible characters removed, Unicode hyphens as "-" and runs of spaces
    and tabs as one space. Line breaks stay, so a blank line still ends a sentence; a single line break inside
    a sentence is read as a space by the patterns' \\s."""
    return _WHITESPACE.sub(" ", _SOFT_BREAK.sub("", text).translate(_UNICODE_HYPHENS))


def _sentence(text: str, start: int, end: int) -> tuple[str, str]:
    """The part of the sentence before the span and the part after it."""
    begin = 0
    for found in _SENTENCE_END.finditer(text, 0, start):
        begin = found.end()
    after = _SENTENCE_END.search(text, end)
    finish = after.start() if after else len(text)
    return text[begin:start], text[end:finish]


def _negated(text: str, start: int, end: int) -> bool:
    before, after = _sentence(text, start, end)
    if _NEGATION.search(before):
        return True
    return bool(_CLAUSE_OPENER.search(before) and _NEGATION.search(after))


def assertion_names(text: str, patterns: tuple[str, ...]) -> list[str]:
    """The names of the patterns that match the text outside a negation, each once, with underscores read as
    spaces, in the order of the patterns. Every pattern has one named group (tests/test_future_value.py)."""
    normalised = _normalised(text)
    names: list[str] = []
    for pattern in patterns:
        compiled = re.compile(pattern, re.IGNORECASE)
        for match in compiled.finditer(normalised):
            if _negated(normalised, match.start(), match.end()):
                continue
            for name, value in match.groupdict().items():
                label = name.replace("_", " ")
                if value is not None and label not in names:
                    names.append(label)
            break
    return names
