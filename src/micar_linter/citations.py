"""Readable English citations and EUR-Lex links for rule citations.

Rules keep their canonical German citation (``Rule.citation``). This module
renders the same reference in English EU drafting style, for example
``Art. 6 Abs. 7 MiCAR`` becomes ``Art. 6(7) MiCAR`` and ``Anhang I Teil A``
becomes ``Annex I, Part A``. The conversion is a fixed term mapping with no
legal interpretation; ``tests/test_citations.py`` pins it for every rule.

Links point to the cited act on EUR-Lex (act level, English), not to a
specific article: article anchors are only added once verified. Guidelines are
not on EUR-Lex; the Joint Guidelines JC/GL/2024/28 link to the ESAs' English
final report, which holds their text (GUIDELINE_URLS, ADR 0013).
"""

from __future__ import annotations

import re

# Act-level ELI links for every act the rules cite. scripts/citation_watch.py polls the Publications Office
# for amendments of each of them, so every entry needs its CELEX number in citation_watch_baseline.json.
ACT_URLS: dict[str, str] = {
    "MiCAR": "https://eur-lex.europa.eu/eli/reg/2023/1114/oj/eng",
    "VO (EU) 2024/2984": "https://eur-lex.europa.eu/eli/reg_impl/2024/2984/oj/eng",
    "VO (EU) 2025/421": "https://eur-lex.europa.eu/eli/reg_del/2025/421/oj/eng",
    "VO (EU) 2025/422": "https://eur-lex.europa.eu/eli/reg_del/2025/422/oj/eng",
    "Richtlinie 2009/110/EG": "https://eur-lex.europa.eu/eli/dir/2009/110/oj/eng",
}
# The text of the guidelines the rules cite. Guidelines have no CELEX number, so the citation watch does not
# cover them; a revision of the guidelines needs checking by hand.
GUIDELINE_URLS: dict[str, str] = {
    "JC/GL/2024/28": (
        "https://eba.europa.eu/sites/default/files/2024-12/f4d876e5-5351-4314-b45f-ac3cd702f95b/"
        "Joint%20ESA%20Final%20Report%20on%20Art%2097%20Guidelines%20MiCAR.pdf"
    ),
}

_ORDINALS = {"1": "first", "2": "second", "3": "third", "4": "fourth"}


def _points(match: re.Match[str]) -> str:
    numbers = match.group(1).replace(" und ", " and ")
    word = "points" if ("," in numbers or " and " in numbers) else "point"
    return f", {word} {numbers}"


def _paragraphs(match: re.Match[str]) -> str:
    numbers = re.sub(r"(\d+[a-z]?)", r"(\1)", match.group(2)).replace(" und ", " and ")
    return f"Art. {match.group(1)}{numbers}"


def to_english(citation: str) -> str:
    """Render a canonical German citation in English EU drafting style."""
    text = citation
    # Art. 6 Abs. 7 -> Art. 6(7); Art. 36 Abs. 7, 9 und 12 -> Art. 36(7), (9) and (12)
    text = re.sub(r"Art\. (\d+[a-z]?) Abs\. (\d+[a-z]?(?:(?:, | und )\d+[a-z]?)*)", _paragraphs, text)
    # UAbs. 1 -> , first subparagraph
    text = re.sub(
        r" UAbs\. (\d)",
        lambda m: f", {_ORDINALS.get(m.group(1), m.group(1) + 'th')} subparagraph",
        text,
    )
    # Buchst. d bis j -> , points (d) to (j); Buchst. d -> , point (d)
    text = re.sub(r" Buchst\. ([a-z]) bis ([a-z])\b", r", points (\1) to (\2)", text)
    text = re.sub(r" Buchst\. ([a-z])", r", point (\1)", text)
    # A single numbered point of an article paragraph keeps its brackets: Art. 3(1) Nr. 34 -> Art. 3(1), point
    # (34). A list of points ("Nr. 9, 15 und 16") or a point with a letter ("Nr. 10 Buchst. c", by now
    # "Nr. 10, point (c)") is left to the two rules below.
    text = re.sub(
        r"(Art\. \d+[a-z]?\(\d+[a-z]?\)) Nr\. (\d+)\b(?!(?:, | und )\d|, point \()", r"\1, point (\2)", text
    )
    # Nr. 9, 15 und 16 -> , points 9, 15 and 16
    text = re.sub(r" Nr\. (\d+(?:(?:, | und )\d+)*)", _points, text)
    # Nr. 10 Buchst. c -> point 10(c)
    text = re.sub(r"point (\d+), point \(([a-z])\)", r"point \1(\2)", text)
    # Anhang Tabellen 2 bis 4 -> Annex, Tables 2 to 4
    text = re.sub(
        r"Anhang Tabellen (\d+) (bis|und) (\d+)",
        lambda m: f"Annex, Tables {m.group(1)} {'to' if m.group(2) == 'bis' else 'and'} {m.group(3)}",
        text,
    )
    # Anhang Tabelle 3 Teil H -> Annex, Table 3, Part H; a later ", Tabelle 4" -> ", Table 4"
    text = re.sub(r"Anhang Tabelle (\d+)", r"Annex, Table \1", text)
    text = re.sub(r", Tabelle (\d+)", r", Table \1", text)
    # Felder 02 bis 07 -> , fields 02 to 07; Feld I.01 -> , field I.01
    text = re.sub(r" Felder ([\w.]+) bis ([\w.]+)", r", fields \1 to \2", text)
    text = re.sub(r" Feld ([\w.]+)", r", field \1", text)
    # Anhang VO (EU) 2025/421 -> Annex to Regulation (EU) 2025/421 (an act with one unnumbered Annex)
    text = re.sub(r"\bAnhang (?=VO \(EU\))", "Annex to ", text)
    text = re.sub(r"Anhang ([IVX]+)", r"Annex \1", text)
    # Anhang A of guidelines -> Annex A (after the Roman numerals, so Anhang I stays Annex I)
    text = re.sub(r"\bAnhang ([A-Z])\b", r"Annex \1", text)
    text = text.replace("Gemeinsame Leitlinien", "Joint Guidelines")
    text = re.sub(r",? Teil ([A-Z])", r", Part \1", text)
    text = text.replace(" i.V.m. ", " in conjunction with ")
    text = text.replace("VO (EU)", "Regulation (EU)")
    text = text.replace("Richtlinie 2009/110/EG", "Directive 2009/110/EC")
    text = text.replace(" und ", " and ")
    return text


def render(citation: str, style: str = "en") -> str:
    return citation if style == "de" else to_english(citation)


def source_urls(citation: str) -> list[str]:
    """Links for the acts and guidelines named in a citation, in order of appearance."""
    sources = {**ACT_URLS, **GUIDELINE_URLS}
    found = sorted((citation.find(name), url) for name, url in sources.items() if name in citation)
    return [url for _, url in found]
