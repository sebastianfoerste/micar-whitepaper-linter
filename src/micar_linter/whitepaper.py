"""Input model for crypto-asset white papers."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple


class WhitepaperType(StrEnum):
    """The three MiCAR white paper regimes.

    OTHER:  Art. 6 i.V.m. Anhang I MiCAR (crypto-assets other than ARTs and EMTs).
    ART:    Art. 19 i.V.m. Anhang II MiCAR (asset-referenced tokens).
    EMT:    Art. 51 i.V.m. Anhang III MiCAR (e-money tokens).
    """

    OTHER = "other"
    ART = "art"
    EMT = "emt"


@dataclass(frozen=True)
class Whitepaper:
    """A parsed white paper draft."""

    title: str
    type: WhitepaperType
    sections: dict[str, str]
    metadata: dict[str, Any]

    def section(self, key: str) -> str:
        value = self.sections.get(key, "")
        return value if isinstance(value, str) else str(value)

    @property
    def language(self) -> str:
        """Detect draft language (en or de).

        Checks metadata first (allows CLI/config override), then falls back to heuristics.
        """
        meta_lang = self.metadata.get("language")
        if meta_lang in ("en", "de"):
            return meta_lang
        return _detected_language(self._section_texts())

    @property
    def rule_language(self) -> RuleLanguage:
        """Which language's terms and patterns the rules apply, why, and whether the text reads as neither.

        ``language`` decides alone which ones apply; this only reports it."""
        texts = self._section_texts()
        german, english, words = _common_words(texts)
        if self.metadata.get("language") in ("en", "de"):
            basis = "stated"
        else:
            basis = "default" if german == english else "detected"
        neither = words >= _LANGUAGE_MIN_WORDS and max(german, english) < _LANGUAGE_MIN_SHARE * words
        return RuleLanguage(self.language, basis, neither)

    def _section_texts(self) -> tuple[str, ...]:
        return tuple(str(value) for value in self.sections.values())


class RuleLanguage(NamedTuple):
    """The language whose terms and patterns the rules apply to a draft.

    applied: "en" or "de"; the rules have terms in no other language.
    basis:   "stated" (--lang, or "language" in a JSON draft), "detected" (more common words of that
             language) or "default" (as many of one as of the other, none among them, which gives "en").
    neither: the sections hold too few common words of either language for a text in one of them.
    """

    applied: str
    basis: str
    neither: bool


_GERMAN_WORDS = frozenset({"der", "die", "das", "und", "ist", "mit", "von", "eine", "oder"})
_ENGLISH_WORDS = frozenset({"the", "and", "is", "of", "with", "for", "that", "this", "or"})
# A text of at least this many words, of which less than this share are the common words of English or of
# German, reads as a text in another language. Both values are the project's own: the example drafts hold 10%
# to 28% of them, and short synthetic texts in French, Spanish, Italian, Polish, Swedish and Danish 0% to 4%.
# Dutch shares "is", "of" and "die" with the two lists and can lie above the threshold.
_LANGUAGE_MIN_WORDS = 100
_LANGUAGE_MIN_SHARE = 0.05


# Every rule asks for the language, so the count is kept per section text.
@lru_cache(maxsize=8)
def _common_words(texts: tuple[str, ...]) -> tuple[int, int, int]:
    """The common German words, the common English words and all words with a letter in the texts."""
    words = [w.strip(".,;:?!()[]{}") for w in " ".join(texts).lower().split()]
    german = sum(1 for w in words if w in _GERMAN_WORDS)
    english = sum(1 for w in words if w in _ENGLISH_WORDS)
    return german, english, sum(1 for w in words if any(char.isalpha() for char in w))


def _detected_language(texts: tuple[str, ...]) -> str:
    """de where the section texts hold more common German words than common English ones, en otherwise."""
    german, english, _words = _common_words(texts)
    return "de" if german > english else "en"


def load_whitepaper(path: Path, whitepaper_type: WhitepaperType | None = None) -> Whitepaper:
    """Load and validate a white paper JSON, PDF, DOCX, Markdown, or XHTML file.

    whitepaper_type states the regime for document formats. A JSON draft carries its own "type".
    """
    suffix = path.suffix.lower()

    if suffix == ".json":
        return _load_json(path)
    if suffix in (".pdf", ".docx", ".xhtml", ".html", ".md"):
        return _load_document(path, suffix, whitepaper_type)
    raise SystemExit(f"Unsupported file format '{suffix}'. Expected: .json, .pdf, .docx, .xhtml, .html, .md")


_RESERVED_METADATA_KEYS = (
    # Set only by the document loaders: anchors and the iXBRL message read it, and anchors parse the file.
    "source_file",
    "ixbrl_validated",
    "ixbrl_issues",
    "extraction_notes",
    # Set by the XHTML loader for a saved iXBRL viewer page; the iXBRL message reads it.
    "script_packed_source",
    # Set by the XHTML loader for a numbered-field draft: the fields of each section that hold only a
    # placeholder, which the shared checks name (the PDF loader sets these too, see printed_field_numbers),
    # the answer of every field, which the point rules read, and each field's label, which the checks of the
    # template's data types compare with the template's names.
    "placeholder_fields",
    "numbered_fields",
    "numbered_field_labels",
    # Set by the XHTML loader for a numbered-field draft that is no saved viewer page: its tagged facts of the
    # regime's table (tagged_facts.py), which ITS.TAG_TEXT_CONSISTENCY compares with the field answers.
    "tagged_facts",
    # Set by the PDF loader, and by the DOCX loader, where it read the sections by the field numbers the
    # file prints (pdf_fields.py, docx_fields.py). The note on the checks that did not run reads it, and
    # the operator fingerprint of portfolio.py.
    "printed_field_numbers",
    # Set by the document loaders: the whole text of the file, headings, tables and text in no section
    # included, and the text of each section the regime drops, which COMMON.LEI_CHECK_DIGITS reads besides the
    # sections, and the whole text of the file without what a reader cannot see (DOCX, PDF, XHTML and HTML;
    # absent where it is the same), which that rule reads too.
    "document_text",
    "shown_text",
    # Set only by the PDF loaders: the pages pypdf could not read in full, which send the rules whose Pass
    # rests on finding nothing to Review (linter.unread_pages_finding).
    "unread_pdf_pages",
    # Set only by load_marketing_communication (ADR 0009): the kind of document, and the text of the white
    # paper given with a marketing communication, which MARKETING.CONSISTENCY compares the communication with.
    "document_kind",
    "reference_text",
    # Set only by load_marketing_communication: a JSON communication's own date, and the publication dates
    # read from the white paper given with it (MARKETING.PUBLICATION_TIMING).
    "marketing_date",
    "reference_publication_dates",
    # Set only by load_explanation (ADR 0013): the type, notification date, text and party sections of the
    # white paper given with an explanation, which EXPLANATION.WHITE_PAPER_CONSISTENCY compares it with.
    "reference_whitepaper",
    "reserve_characterisation_reviewed_by",
    "reserve_characterisation_reviewed_on",
)


def _section_text(value: Any) -> str:
    """The text of a JSON section value: a string as it is; a list as its items and an object as its entries
    ("key: value"), one per line, nested ones too; any other value as Python writes it ("123", "True").

    Python's representation of a list or an object ("['...', '...']") quoted each string with escapes, so a
    zero-width space or a line end inside it became the letters "\\u200b" or "\\n" next to the text around it.
    """
    if isinstance(value, str):
        return value
    if not isinstance(value, list | dict):
        return str(value)
    lines: list[str] = []
    # The values still to write, last first, each with the key it stands under (or "").
    pending: list[tuple[str, Any]] = [("", value)]
    while pending:
        key, item = pending.pop()
        if isinstance(item, list | dict):
            if key:
                lines.append(f"{key}:")
            children = item.items() if isinstance(item, dict) else (("", child) for child in item)
            pending.extend(reversed([(str(name), child) for name, child in children]))
        else:
            text = item if isinstance(item, str) else str(item)
            lines.append(f"{key}: {text}" if key else text)
    return "\n".join(lines)


def _load_json(path: Path) -> Whitepaper:
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except FileNotFoundError as exc:
        raise SystemExit(f"File not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise SystemExit("Whitepaper JSON must be an object.")
    if not isinstance(data.get("sections"), dict):
        raise SystemExit("Whitepaper JSON must contain a 'sections' object.")

    type_str = str(data.get("type", "other")).lower()
    try:
        wp_type = WhitepaperType(type_str)
    except ValueError as exc:
        raise SystemExit(
            f"Unknown whitepaper type '{type_str}'. Expected one of: "
            + ", ".join(t.value for t in WhitepaperType)
        ) from exc

    sections = {str(k): _section_text(v) for k, v in data["sections"].items()}
    metadata = {
        k: v
        for k, v in data.items()
        if k not in ("title", "type", "sections") and k not in _RESERVED_METADATA_KEYS
    }
    # A JSON draft is never the notification format, so iXBRL cannot have been validated.
    metadata["ixbrl_validated"] = False

    return Whitepaper(
        title=str(data.get("title", "Untitled white paper")),
        type=wp_type,
        sections=sections,
        metadata=metadata,
    )


VIEWER_PAGE_NOTE = (
    "This file is a saved iXBRL viewer page. The checks read the white paper text packed inside it, "
    "as the viewer renders it, and that rendering can differ from the XHTML document itself. "
    "Its iXBRL format was not checked."
)
VIEWER_EMPTY_NOTE = (
    "No section heading or numbered field was found in the white paper this page carries, "
    "so the content checks find no section text to read."
)


def unreadable_pages_note(pages: tuple[tuple[int, str], ...], sections: bool = True) -> str:
    """The extraction note for the pages of a PDF whose text pypdf could not extract (DocumentSections.
    unreadable_pages), each named by its number and pypdf's error, which carry no text of the draft.

    With sections (a white paper), it says that a section printed only on those pages is missing and that
    text after them counts toward no section until the next heading (document._line_sections) or numbered
    field (pdf_fields.py); a marketing
    communication is one text, so its note leaves that out."""
    named = [f"{number} ({error})" for number, error in pages]
    one = len(named) == 1
    listed = named[0] if one else f"{', '.join(named[:-1])} and {named[-1]}"
    those = "that page" if one else "those pages"
    kind = "page" if one else "pages"
    parts = [f"pypdf could not extract the text of {kind} {listed}, so the checks read no text on {those}."]
    if sections:
        after = "the page" if one else "each of them"
        parts.append(
            f"A section printed only there is reported missing, text after {after} counts toward no section "
            "until the next heading or numbered field, and every other result, a Pass included, rests on the "
            "other pages alone."
        )
    else:
        parts.append("Every result, a Pass included, rests on the other pages alone.")
    parts.append(f"Check {those} in the PDF itself.")
    return " ".join(parts)


def partly_read_pages_note(pages: tuple[int, ...], sections: bool = True) -> str:
    """The extraction note for the pages of a PDF on which pypdf left out the text of a form XObject
    (DocumentSections.partly_read_pages), named by their numbers alone, which carry no text of the draft.

    With sections (a white paper), it says that a section printed only in such a form is missing; a marketing
    communication is one text, so its note leaves that out."""
    named = [str(number) for number in pages]
    one = len(named) == 1
    listed = named[0] if one else f"{', '.join(named[:-1])} and {named[-1]}"
    those = "that page" if one else "those pages"
    kind = "page" if one else "pages"
    parts = [
        f"pypdf left out the text of at least one form XObject on {kind} {listed} (a form it could not read, "
        f"or forms past the number it draws on one page), so the checks read only part of {those}."
    ]
    if sections:
        parts.append(
            "A section printed only in such a form is reported missing, and every other result, a Pass "
            "included, rests on the text that was read."
        )
    else:
        parts.append("Every result, a Pass included, rests on the text that was read.")
    parts.append(f"Check {those} in the PDF itself.")
    return " ".join(parts)


def unread_pdf_pages(parsed: Any) -> tuple[int, ...]:
    """The pages of a parsed PDF (document.DocumentSections) that pypdf could not read in full, in order:
    those it read no text of and those on which it left out a form XObject."""
    return tuple(sorted({number for number, _ in parsed.unreadable_pages} | set(parsed.partly_read_pages)))


def pdf_page_notes(parsed: Any, sections: bool = True) -> tuple[str, ...]:
    """The extraction notes for the pages of a parsed PDF (document.DocumentSections) that pypdf could not
    read in full: those it read no text of, then those on which it left out a form XObject."""
    notes = []
    if parsed.unreadable_pages:
        notes.append(unreadable_pages_note(parsed.unreadable_pages, sections))
    if parsed.partly_read_pages:
        notes.append(partly_read_pages_note(parsed.partly_read_pages, sections))
    return tuple(notes)


PDF_FIELDS_NOTE = (
    "This PDF prints the field numbers of Implementing Regulation (EU) 2024/2984, so its sections were read "
    "from its numbered fields."
)


# The sections that the leading fields of the template fill (numbered_fields._SUMMARY_SECTIONS).
_LEADING_FIELD_SECTIONS = {
    "notification_date",
    "not_approved_statement",
    "management_statement",
    "risk_warning",
    "summary",
}


def _table_type_note(regime: WhitepaperType) -> str:
    table = {WhitepaperType.OTHER: 2, WhitepaperType.ART: 3, WhitepaperType.EMT: 4}[regime]
    return (
        f"No regime was stated. The PDF prints the fields of Table {table} of Implementing Regulation (EU) "
        f"2024/2984, so the checks ran under the regime of that table ({regime.value}). Check which regime "
        "applies."
    )


def _by_heading_note(keys: list[str]) -> str:
    return (
        f"No numbered field was read for: {', '.join(keys)}. The text under the heading that names each was "
        "read instead."
    )


def _blank_fields_note(keys: list[str]) -> str:
    return (
        f"The PDF prints numbered fields for: {', '.join(keys)}, but no answer was read in them, so the "
        "checks that read them report Missing."
    )


def _pdf_table_type(parsed: Any, fields: list[Any]) -> WhitepaperType | None:
    """The regime whose table a parsed PDF prints, given its fields, or None. Text that a reader cannot see
    does not decide it (as in ADR 0011): the text as a reader sees it must give the same table."""
    from micar_linter.document import TextLine
    from micar_linter.pdf_fields import read_pdf_fields, table_regime

    regime = table_regime(fields)
    if regime and parsed.shown_text:
        shown = read_pdf_fields([TextLine(line, None) for line in parsed.shown_text.splitlines()])
        return regime if table_regime(shown) is regime else None
    return regime


class _FieldSections(NamedTuple):
    """The sections, notes and placeholder fields read from the field numbers a PDF prints."""

    sections: dict[str, str]
    notes: tuple[str, ...]
    placeholder_fields: dict[str, tuple[str, ...]]


def _pdf_field_sections(parsed: Any, read_pdf: Any, regime: WhitepaperType) -> _FieldSections | None:
    """What the fields read from a parsed PDF (document.DocumentSections, pdf_fields.PdfFields) give under the
    regime, or None where it does not print enough of the template's fields (pdf_fields.is_field_layout).

    A section none of whose fields was read keeps the text under the heading that names it, as in a PDF
    without field numbers: an author may print the summary or a part that does not apply without the numbers.
    The entries of a table of contents are left out of that text, and for a part every line that belongs to a
    field, so that no part passes on the fields of the next one. A section whose fields were read and hold no
    answer stays empty, so its checks report Missing and never read the names of the fields as text. Notes
    name both, in place of the notes that call the checks missing because of the layout.

    The statement that no authority approved the paper belongs on its first page (Art. 6(3), 19(4) and 51(3)
    MiCAR), where it carries no field number, so the text that a heading or its wording marks as that
    statement outside the fields is kept beside field 02. The page is not checked."""
    from micar_linter.lei import PARTY_SECTIONS
    from micar_linter.numbered_fields import (
        _PART_SECTIONS,
        NO_LANGUAGE_FIELD_NOTE,
        NO_LEADING_FIELDS_NOTE,
        NO_SAFEGUARDING_FIELD_NOTE,
        section_keys,
        sections_from_numbered_fields,
    )
    from micar_linter.pdf_fields import is_contents_line, is_field_layout, text_outside_fields
    from micar_linter.rules import RULESETS

    fields, outside, declined = read_pdf
    if not is_field_layout(fields, regime):
        return None
    sections, notes, placeholder_fields = sections_from_numbered_fields(
        fields, regime, reasons_unanswered=True
    )
    read = {rule.section for rule in RULESETS[regime]} | set(PARTY_SECTIONS)
    printed = {key for field in fields for key in section_keys(field, regime)}
    part_keys = {key for keys in _PART_SECTIONS[regime].values() for key in keys}
    by_heading = {
        key: text
        for part, text in declined.items()
        for key in _PART_SECTIONS[regime].get(part, ())
        if key in read and key not in printed
    }
    for key, text in parsed.sections.items():
        if key not in read or key in printed or key in sections or key in by_heading:
            continue
        if key in part_keys or key in PARTY_SECTIONS:
            text = text_outside_fields(text, outside)
        else:
            text = "\n".join(line for line in text.splitlines() if not is_contents_line(line))
        if text.strip():
            by_heading[key] = text
    stated = "not_approved_statement"
    if stated in printed and stated in read and stated in parsed.sections:
        first_page = text_outside_fields(parsed.sections[stated], outside)
        if both := "\n".join(filter(None, (sections.get(stated), first_page))):
            sections = {**sections, stated: both}
    # The notes on the layout say that a check reports Missing, which text under a heading makes untrue.
    leading = {
        key for key in _LEADING_FIELD_SECTIONS & read if key not in sections and key not in by_heading
    }
    untrue = {
        NO_LEADING_FIELDS_NOTE: not leading,
        NO_LANGUAGE_FIELD_NOTE: "language" in by_heading,
        NO_SAFEGUARDING_FIELD_NOTE: "safeguarding" in by_heading,
    }
    notes = (PDF_FIELDS_NOTE, *(note for note in notes if not untrue.get(note)))
    if by_heading:
        notes = (*notes, _by_heading_note(sorted(by_heading)))
    if blank := sorted((printed & read) - sections.keys()):
        notes = (*notes, _blank_fields_note(blank))
    return _FieldSections({**sections, **by_heading}, notes, placeholder_fields)


def _unpack_viewer_page(path: Path) -> bytes:
    """Return the markup a saved iXBRL viewer page writes into itself, or stop with the reason."""
    from micar_linter.xhtml_parser import (
        MAX_UNPACKED_BYTES,
        PackedPageTooLarge,
        SeveralPackedDocuments,
        is_script_packed,
        unpack_script_payload,
    )

    try:
        document = unpack_script_payload(path)
    except PackedPageTooLarge:
        raise SystemExit(
            f"{path.name} is a saved iXBRL viewer page whose packed white paper unpacks to more than "
            f"{MAX_UNPACKED_BYTES // (1024 * 1024)} MB, the limit for unpacking. Check the white paper's own "
            "XHTML file instead; for a published white paper, that is the file in the ESMA register."
        ) from None
    except SeveralPackedDocuments:
        raise SystemExit(
            f"{path.name} is a saved iXBRL viewer page that packs more than one document, so which one is "
            "the white paper is unclear. Check the white paper's own XHTML file instead; for a published "
            "white paper, that is the file in the ESMA register."
        ) from None
    if document is None or is_script_packed(document):
        raise SystemExit(
            f"{path.name} holds no white paper text that can be read: its content is packed inside a script, "
            "as in a saved iXBRL viewer page, in a form that cannot be unpacked. Check the white paper's own "
            "XHTML file instead; for a published white paper, that is the file in the ESMA register."
        )
    return document


# English phrases that name the regime of a draft that states none.
_ART_MARKERS = ("asset-referenced", "stabilisation mechanism", "reserve of assets")
_EMT_MARKERS = ("e-money token", "referenced currency", "safeguarding of funds")
# A white paper for another crypto-asset often says what its token is not: "not an asset-referenced token",
# "neither an asset-referenced token nor an e-money token", "crypto-assets other than asset-referenced tokens
# or e-money tokens" (the title of Title II MiCAR), "has no reserve of assets". A marker counts only where no
# negation stands before it in its clause, at most _NEGATION_REACH words away. A clause ends at a sentence
# mark, a colon inside a line or a word that turns the sentence ("but", "however"), and at the edge of a
# heading or a section. In a DOCX or PDF it also ends at a paragraph or line end before a line that starts a
# new sentence (with a capital letter or a digit, or with a name such as "xStable"), and after a line shaped
# like a title ("No Investor Compensation"); it runs on into a line that starts otherwise, since a DOCX may
# split a sentence over paragraphs and a PDF wraps its lines inside a sentence, and into each item of a list
# after a lead-in, other than a line after a closed list that reads as a heading (_regime_pieces).
_NEGATION = re.compile(r"\b(?:not|no|neither|nor|never|without|other than|except|excluding|unlike)\b|n't\b")
_CLAUSE_END = re.compile(r"[.!?;:](?=\s|$)|\b(?:but|however|whereas|although|though|while)\b")
_NEGATION_REACH = 8
_NEGATION_LOOKBACK = 200
# A phrase that holds a negation word but does not negate what follows it (a pseudo-negation, as NegEx and
# pyConTextNLP list "not only" and "not necessarily"): "not limited to", "not be limited to", "not restricted
# to", "not be restricted to", "not exhaustive", "not exclusively", "not only", "not necessarily" (each also
# with "n't") and "without limitation". Matched where a negation word starts. It governs no item of a list
# after it ("The risks include, but are not limited to:"), where every negation word of its lead-in stands in
# one (_negated, _continued, _lead_in); elsewhere its negation word negates as any other does.
_PSEUDO_NEGATION = re.compile(
    r"(?:not|n't)\s+(?:(?:be\s+)?(?:limited|restricted)\s+to|exhaustive|exclusively|only|necessarily)\b"
    r"|without\s+limitation\b"
)
# The end of a line or paragraph that ends in a sentence mark, where a lead-in starts (_lead_in). Neither
# "but", which ends the clause of "including but not limited to", nor a sentence mark inside a line ends a
# lead-in, so a negation before them ("The token is not any of the following, including but not limited
# to:") stands in the lead-in of the pseudo-negation.
_LEAD_IN_START = re.compile(r"[.!?;:][ \t]*\n")
# A list item: a bullet or dash, or a list number of one or two digits or a lower-case list letter or roman
# numeral with a full stop or a bracket, before its text.
_LIST_ITEM = re.compile(
    r"(?:[-*\u2013\u2014\u2022\u2023\u2043\u00b7\u25aa\u25cf]|\(?(?:[a-z]|[ivx]{1,4}|\d{1,2})[.)])\s"
)
# The start of a line that is a list item.
_ITEM_LINE = re.compile(rf"\n[ \t]*(?:{_LIST_ITEM.pattern})")
_FIRST_WORD = re.compile(r"[^\W_]+")
# A heading that ends in a negation leads into the line after it; a colon after the negation ends the clause
# there (_CLAUSE_END), so such a heading governs nothing.
_ENDS_IN_NEGATION = re.compile(rf"(?:{_NEGATION.pattern})\W*$")


def _negated(text: str, start: int) -> bool:
    """Whether a negation governs the marker at start of the lower-case text.

    A pseudo-negation ("not limited to") governs no list item after it: where the marker stands in or after a
    line that starts with a list marker (_LIST_ITEM) after the end of the pseudo-negation, its negation word
    is none. That holds only where every negation word of its lead-in (_lead_in) stands in a pseudo-negation
    that ends before such a line. Otherwise each negation word counts, as before #96: beside another one in
    the lead-in ("The token is not any of the following, including but not limited to", "The token is not,
    among other things and not limited to these,") and in the marker's own sentence ("including but not
    limited to e-money tokens"), also where a line end splits that sentence."""
    before = text[max(0, start - _NEGATION_LOOKBACK) : start]
    ends = list(_CLAUSE_END.finditer(before))
    clause = before[ends[-1].end() :] if ends else before
    negations = list(_NEGATION.finditer(clause))
    if not negations:
        return False
    if (
        _PSEUDO_NEGATION.match(clause, negations[-1].start())
        and (lead_in := _lead_in(before, start <= _NEGATION_LOOKBACK)) is not None
    ):
        # The start of the last list item line; a pseudo-negation that ends before it governs nothing, where
        # the lead-in holds no other negation word.
        item = max((match.start() for match in _ITEM_LINE.finditer(lead_in)), default=-1)
        if all(
            (pseudo := _PSEUDO_NEGATION.match(lead_in, match.start())) and pseudo.end() <= item
            for match in _NEGATION.finditer(lead_in)
        ):
            return False
    return len(clause[negations[-1].end() :].split()) <= _NEGATION_REACH


def _lead_in(text: str, whole: bool) -> str | None:
    """The lead-in at the end of the lower-case text, with the list after it: the text after the last line or
    paragraph that ends in a full stop, question or exclamation mark, semicolon or colon (_LEAD_IN_START), or
    all of it where no line does and the text is whole. None where the lookback cut the text and no line in it
    ends so: the lead-in may then start before the text and hold a negation there."""
    starts = list(_LEAD_IN_START.finditer(text))
    if starts:
        return text[starts[-1].end() :]
    return text if whole else None


def _names_regime(pieces: list[tuple[str, int]], markers: tuple[str, ...]) -> bool:
    """Whether one of the lower-case pieces holds, from its offset on, one of the markers with no negation
    before it. The text before the offset is the clause a piece continues."""
    for text, offset in pieces:
        for marker in markers:
            start = text.find(marker, offset)
            while start != -1:
                if not _negated(text, start):
                    return True
                start = text.find(marker, start + 1)
    return False


def _joined(lines: list[str]) -> str:
    """Lines as one lower-case text with each run of whitespace as one space."""
    return " ".join(" ".join(lines).lower().split())


def _line_units(suffix: str, extracted: str, headings: tuple[str, ...]) -> list[tuple[str, bool]]:
    """The lines of a DOCX's or PDF's extracted text, each with whether it is read as a heading: a DOCX
    heading paragraph, a PDF heading line or the two or three lines of a wrapped heading, as one unit, and a
    line that the loader did not take for a heading but is shaped like a title (_titled)."""
    lines = extracted.split("\n")
    # A DOCX heading is one paragraph, one line of the extracted text.
    sizes = (1,) if suffix == ".docx" else (1, 2, 3)
    heading_texts = {" ".join(heading.lower().split()) for heading in headings}
    units: list[tuple[str, bool]] = []
    index = 0
    while index < len(lines):
        size = next((k for k in sizes if _joined(lines[index : index + k]) in heading_texts), 0)
        if size:
            units.append(("\n".join(lines[index : index + size]), True))
            index += size
        else:
            units.append((lines[index], _titled(lines[index])))
            index += 1
    return units


def _titled(text: str) -> bool:
    """Whether a line is shaped like a title: a short label without sentence punctuation (at most twelve
    words) in which every word other than a short connective starts with a capital letter, such as a
    heading set in the body font of a PDF ("No Investor Compensation")."""
    from micar_linter.document import _is_label, _is_title_like

    return _is_label(text.strip()) and _is_title_like(text.strip())


def _starts_sentence(text: str) -> bool:
    """Whether a line starts a new sentence: its first word starts with a capital letter or a digit
    ("100% of the reserve ...", "1 e-money token ..."), or holds a capital letter, as a name such as
    "xStable" does. A line that starts with a word in lower case ("an e-money token") continues the line
    before it."""
    first = _FIRST_WORD.search(text)
    if first is None:
        return False
    word = first.group()
    return not word[0].islower() or any(char.isupper() for char in word)


def _continued(previous: tuple[str, str, bool] | None) -> str:
    """The clause that a line continues after the previous line (its own clause, text and whether it is a
    heading), in lower case and at most _NEGATION_LOOKBACK characters.

    A heading is judged on its own words, so nothing continues it unless it ends in a negation ("For the
    purposes of MiCAR the token is not", which a PDF may read as a heading). A line that ends in a
    semicolon is an item of a list, and the next line continues the clause that it continued. A colon at
    the end of a line introduces the line after it, so it ends no clause there, unless each negation word of
    the lead-in that the colon ends (_lead_in) stands in a pseudo-negation: such a lead-in governs no line of
    its list, whether or not the line has a list marker (a Word list style shows one that the text does not
    hold).
    """
    if previous is None:
        return ""
    clause, text, heading = previous
    if heading:
        return text[-_NEGATION_LOOKBACK:] if _ENDS_IN_NEGATION.search(text) else ""
    text = text.rstrip()
    if text.endswith(";"):
        return clause
    continued = f"{clause}\n{text.removesuffix(':')}"
    # The clause that the line continues is whole where the lookback did not cut it.
    if text.endswith(":") and _only_pseudo_negations(_lead_in(continued, len(clause) < _NEGATION_LOOKBACK)):
        return ""
    return continued[-_NEGATION_LOOKBACK:]


def _only_pseudo_negations(lead_in: str | None) -> bool:
    """Whether the lower-case lead-in (None: not known) holds a negation word and each stands in a
    pseudo-negation."""
    if lead_in is None:
        return False
    negations = list(_NEGATION.finditer(lead_in))
    return bool(negations) and all(_PSEUDO_NEGATION.match(lead_in, match.start()) for match in negations)


def _regime_pieces(
    suffix: str, sections: dict[str, str], extracted: str, headings: tuple[str, ...]
) -> list[tuple[str, int]]:
    """The pieces of a draft's text, in lower case, each with the offset where its own text starts after the
    clause it continues.

    In a DOCX or PDF each line is a piece (a heading of two or three PDF lines is one). A heading, and a line
    shaped like a title, is judged on its own words: no clause runs into it, and none runs on from it unless
    it ends in a negation with no colon after it. A line that starts with a capital letter or a digit, or with
    a word that holds a capital letter, starts a new sentence (_starts_sentence). A list item continues the
    lead-in before its list, so a negated lead-in governs each item marked with a bullet or dash of
    _LIST_ITEM, or with a list number of one or two digits or a lower-case list letter or roman numeral and a
    bracket ("1)", "(a)", "(iv)"), also where the items end in a semicolon; an item that starts a new sentence
    does so only after a lead-in that ends in a colon or a negation. The full stop after a list number or
    letter ("1.", "a.") ends the clause as any full stop does, so a lead-in governs no item marked so. An item
    continues the lead-in of its list, not the item before it, so the items of a list inside an item continue
    the outer lead-in. A list is closed by an item that ends in a full stop after one or more items that each
    end in a semicolon ("; and" and "; or" included). After a closed list, a line with a list marker whose
    text reads as a heading (_heading_item, such as "(c) Reserve of assets") is judged on its own words, as a
    heading is; the list does not end there, so the lead-in still governs the items after it. Any other line
    continues the line before it, as a DOCX may split a sentence over paragraphs ("... is neither" / "an
    asset-referenced token nor" / ...) and a PDF wraps its lines. In the other formats each section is a
    piece.
    """
    if not extracted:
        return [(text.lower(), 0) for text in sections.values()]
    pieces: list[tuple[str, int]] = []
    previous: tuple[str, str, bool] | None = None
    # The clause the items of the current list continue, that of their lead-in, and whether the lead-in
    # ends in a colon or a negation, so that it governs an item that starts with a capital letter too.
    lead: str | None = None
    lead_opens = False
    # How the last item of the current list ends so far ("semicolon", "full stop" or ""), how many items the
    # list has, and whether each item before the last ends in a semicolon.
    ending, items, semicolons = "", 0, True
    for text, heading in _line_units(suffix, extracted, headings):
        item = _LIST_ITEM.match(text.lstrip())
        closed = items >= 2 and semicolons and ending == "full stop"
        as_heading = bool(item) and lead is not None and closed and _heading_item(text.lstrip()[item.end() :])
        if heading:
            clause, lead = "", None
        elif as_heading:
            # Judged on its own words, as a heading is; the items after it still continue the lead-in.
            clause = ""
        elif item:
            if lead is None:
                lead = _continued(previous)
                lead_opens = previous is not None and bool(
                    previous[1].rstrip().endswith(":") or _ENDS_IN_NEGATION.search(previous[1])
                )
            clause = lead if lead_opens or not _starts_sentence(text.lstrip()[item.end() :]) else ""
        elif _starts_sentence(text):
            clause, lead = "", None
        else:
            clause = _continued(previous)
        low = text.lower()
        pieces.append((f"{clause}\n{low}", len(clause) + 1) if clause else (low, 0))
        previous = (clause, low, heading or as_heading)
        if lead is None:
            ending, items, semicolons = "", 0, True
        elif item:
            semicolons = semicolons and (items == 0 or ending == "semicolon")
            ending, items = _ending(low), items + 1
        elif items:
            # A line that continues the item, as a PDF wraps it.
            ending = _ending(low)
    return pieces


# The end of a list item that another item follows: a semicolon, also before "and" or "or".
_SEMICOLON_END = re.compile(r";(?:\s+(?:and|or))?$")


def _ending(text: str) -> str:
    """How a line of a list item ends: "semicolon" (also "; and", "; or"), "full stop" or ""."""
    text = text.rstrip()
    if _SEMICOLON_END.search(text):
        return "semicolon"
    return "full stop" if text.endswith(".") else ""


def _heading_item(text: str) -> bool:
    """Whether the text of a list item after its marker reads as a heading ("Reserve of assets"): its first
    character is a capital letter, its first word is not "A" or "An" ("An e-money token" reads as an item), it
    does not end in a colon, and it is a short label (document._is_label: at most twelve words, with no full
    stop, exclamation mark, semicolon or comma at its end and no sentence break inside)."""
    from micar_linter.document import _is_label

    text = text.strip()
    return (
        text[:1].isupper()
        and text.split(maxsplit=1)[0] not in ("A", "An")
        and not text.endswith(":")
        and _is_label(text)
    )


# The sections of the other regimes, which the document loader drops once the regime is known.
_DROPPED_SECTIONS = {
    WhitepaperType.ART: ("emt", "crypto_asset", "not_approved_statement"),
    WhitepaperType.EMT: ("art", "crypto_asset"),
    WhitepaperType.OTHER: ("art", "emt"),
}


def _inferred_type(
    suffix: str, sections: dict[str, str], extracted: str, headings: tuple[str, ...]
) -> WhitepaperType:
    """The regime the wording of a draft names: ART, then EMT, otherwise other (_ART_MARKERS,
    _EMT_MARKERS)."""
    pieces = _regime_pieces(suffix, sections, extracted, headings)
    if _names_regime(pieces, _ART_MARKERS):
        return WhitepaperType.ART
    if _names_regime(pieces, _EMT_MARKERS):
        return WhitepaperType.EMT
    return WhitepaperType.OTHER


def _load_document(path: Path, suffix: str, whitepaper_type: WhitepaperType | None) -> Whitepaper:
    if not path.exists():
        raise SystemExit(f"File not found: {path}")
    from micar_linter.declared_type import (
        NUMBER_OF_CODE,
        confirm_numbered,
        declared_type_notes,
        problem_sentence,
        read_declared_type,
    )

    ixbrl_issues = []
    ixbrl_validated = False
    script_packed = False
    is_xhtml = False
    extraction_notes: tuple[str, ...] = ()
    unread_pages: tuple[int, ...] = ()
    placeholder_fields: dict[str, tuple[str, ...]] = {}
    numbered_fields: dict[str, str] | None = None
    numbered_field_labels: dict[str, str] = {}
    extracted = ""
    headings: tuple[str, ...] = ()
    # The whole text of the file (and below, the text of the sections the regime drops), which
    # COMMON.LEI_CHECK_DIGITS reads besides the sections, and the whole text of the file without what a reader
    # cannot see, "" where the two are the same.
    document_text = shown_text = ""
    # Whether the draft is in the numbered-field layout, and the type it declares in its type field (ADR
    # 0011): the XHTML loader reads it itself, before it reads the fields under the regime.
    numbered = False
    declared = None
    ixbrl_regime = None
    # For a PDF without a stated or declared regime, the regime whose table it prints (pdf_fields.py), and
    # whether the sections of a PDF were read by the field numbers it prints.
    table_type: WhitepaperType | None = None
    printed_field_numbers = False
    docx_table_fields = None
    docx_printed_fields = None
    try:
        if suffix == ".pdf":
            from micar_linter.document import parse_pdf
            from micar_linter.pdf_fields import read_pdf

            parsed = parse_pdf(path)
            sections, extracted, headings = parsed.sections, parsed.text, parsed.headings
            document_text, shown_text = parsed.document_text, parsed.shown_text
            extraction_notes = pdf_page_notes(parsed)
            unread_pages = unread_pdf_pages(parsed)
            declared = read_declared_type(document_text, shown_text)
            by_number = read_pdf(parsed.lines, [number - 1 for number, _ in parsed.unreadable_pages])
            regime = whitepaper_type or declared.type
            if regime is None and (table_type := _pdf_table_type(parsed, by_number.fields)):
                extraction_notes = (*extraction_notes, _table_type_note(table_type))
            regime = regime or table_type or _inferred_type(suffix, sections, extracted, headings)
            by_field = _pdf_field_sections(parsed, by_number, regime)
            if by_field is not None:
                printed_field_numbers, sections = True, by_field.sections
                placeholder_fields = by_field.placeholder_fields
                extraction_notes = (*extraction_notes, *by_field.notes)
        elif suffix == ".docx":
            from micar_linter.document import docx_unsupported_notes, parse_docx
            from micar_linter.docx_fields import read_docx_fields

            parsed = parse_docx(path)
            sections, extracted, headings = parsed.sections, parsed.text, parsed.headings
            document_text, shown_text = parsed.document_text, parsed.shown_text
            try:
                import docx

                extraction_notes = (*extraction_notes, *docx_unsupported_notes(docx.Document(path)))
            except Exception:
                pass
            declared = read_declared_type(document_text, shown_text)
            fields, from_tables, found_table = read_docx_fields(path)
            if from_tables:
                docx_table_fields = fields
                numbered = True
            else:
                docx_printed_fields = fields
            if found_table is not None and whitepaper_type is None and declared.type is None:
                table_type = found_table
        elif suffix == ".md":
            from micar_linter.document import load_from_markdown

            sections = load_from_markdown(path)
            document_text = path.read_text(encoding="utf-8")
        else:
            from micar_linter.numbered_fields import (
                extract_numbered_fields,
                field_answers,
                field_labels,
                is_numbered_layout,
                sections_from_numbered_fields,
            )
            from micar_linter.xhtml_parser import document_texts, is_script_packed, load_from_xhtml

            is_xhtml = True
            script_packed = is_script_packed(path)
            source = _unpack_viewer_page(path) if script_packed else path
            document_text, shown_text = document_texts(source)
            declared = read_declared_type(document_text, shown_text)
            fields = extract_numbered_fields(source)
            if is_numbered_layout(fields):
                numbered = True
                if declared.type is not None:
                    answer = field_answers(fields, declared.type).get(NUMBER_OF_CODE[declared.code], "")
                    declared = confirm_numbered(declared, answer)
                # The template wording names every regime ("not an asset-referenced token"), so the regime of
                # a numbered white paper is never inferred from its text: it is stated, the draft declares
                # it in its type field (the code or the template's name of the type), or the Inline XBRL
                # tags or the table entry point name it.
                if declared.type is None:
                    from micar_linter.tagged_facts import read_ixbrl_regime

                    try:
                        ixbrl_regime = read_ixbrl_regime(source)
                    except Exception:
                        ixbrl_regime = None
                regime = whitepaper_type or declared.type or ixbrl_regime
                if regime is None:
                    subject = f"The white paper packed in {path.name}" if script_packed else path.name
                    reason = f" {problem_sentence(declared)}" if declared.problems else ""
                    raise SystemExit(
                        f"{subject} uses the numbered fields of Implementing Regulation (EU) 2024/2984. "
                        f"State the regime explicitly: other, art or emt.{reason}"
                    )
                sections, extraction_notes, placeholder_fields = sections_from_numbered_fields(fields, regime)
                numbered_fields = field_answers(fields, regime)
                numbered_field_labels = field_labels(fields, regime)
                if ixbrl_regime is not None and whitepaper_type is None and declared.type is None:
                    extraction_notes = (
                        *extraction_notes,
                        "No regime was stated and the type field declares none, so the checks ran under "
                        "the regime the Inline XBRL tags or the table entry point name "
                        f"({ixbrl_regime.value}).",
                    )
            else:
                sections = load_from_xhtml(source)
            if script_packed:
                # A viewer's rendering is not the XHTML document itself, so validate_ixbrl does not run.
                # The first-page statement is found by its wording, not by a heading or field.
                found = sections.keys() - {"not_approved_statement"}
                viewer_notes = (VIEWER_PAGE_NOTE, VIEWER_EMPTY_NOTE) if not found else (VIEWER_PAGE_NOTE,)
                extraction_notes = (*viewer_notes, *extraction_notes)
    except SystemExit:
        raise
    except Exception as exc:
        raise SystemExit(f"Error reading document {path}: {exc}") from exc

    # The regime of a PDF or DOCX is inferred from its extracted text (for a DOCX the runs and hyperlinks
    # directly in the paragraphs of its body): a heading ("Reserve of Assets"), which is not section body, or
    # text in no section may be all that names it. A negated marker does not count.
    # The order (ADR 0011): a stated regime (--type), then the type the draft declares in the type field of
    # the template, then the wording. A stated regime is not inferred, so the wording is not read for it.
    # Where the draft declares its type, the wording of a draft that is not in the numbered-field layout is
    # read too, and the note on the declared type says where the two differ; the checks run under the
    # declared type, exactly as with --type stated as it.
    if declared is None:
        declared = read_declared_type(document_text, shown_text, markdown=suffix == ".md")
    inferred = None
    if whitepaper_type is not None:
        wp_type = whitepaper_type
    elif declared.type is not None:
        wp_type = declared.type
        if not numbered:
            inferred = _inferred_type(suffix, sections, extracted, headings)
    elif numbered and ixbrl_regime is not None:
        wp_type = ixbrl_regime
    else:
        # A PDF or DOCX that prints the names and numbers of one of the template's tables is of that
        # table's regime, whatever its wording mentions: the template's own wording names every regime.
        wp_type = table_type or _inferred_type(suffix, sections, extracted, headings)
    if suffix == ".docx" and docx_table_fields is not None:
        from micar_linter.docx_fields import DOCX_TABLE_FIELDS_NOTE
        from micar_linter.numbered_fields import field_answers, field_labels, sections_from_numbered_fields

        sections, field_notes, placeholder_fields = sections_from_numbered_fields(docx_table_fields, wp_type)
        numbered_fields = field_answers(docx_table_fields, wp_type)
        numbered_field_labels = field_labels(docx_table_fields, wp_type)
        extraction_notes = (*extraction_notes, DOCX_TABLE_FIELDS_NOTE, *field_notes)
    elif suffix == ".docx" and docx_printed_fields is not None:
        from micar_linter.docx_fields import DOCX_PRINTED_FIELDS_NOTE, printed_field_layout
        from micar_linter.pdf_fields import read_pdf

        if printed_field_layout(docx_printed_fields, wp_type):
            parsed_docx = parsed
            by_number = read_pdf(parsed_docx.lines)
            by_field = _pdf_field_sections(parsed_docx, by_number, wp_type)
            if by_field is not None:
                printed_field_numbers, sections = True, by_field.sections
                placeholder_fields = by_field.placeholder_fields
                extraction_notes = (*extraction_notes, DOCX_PRINTED_FIELDS_NOTE, *by_field.notes[1:])
    extraction_notes = (
        *extraction_notes,
        *declared_type_notes(declared, whitepaper_type, inferred, by_table=table_type is not None),
    )

    if is_xhtml and not script_packed:
        try:
            from micar_linter.ixbrl import validate_ixbrl

            # A stated or declared regime drives the taxonomy table checks. A regime read from the wording
            # alone yields to the entry point the file's schemaRef names, and the gate names a disagreement.
            if whitepaper_type is None and declared.type is None and ixbrl_regime is None:
                ixbrl_issues = validate_ixbrl(path, None, worded_type=wp_type)
            else:
                ixbrl_issues = validate_ixbrl(path, whitepaper_type=wp_type)
            ixbrl_validated = True
        except Exception as exc:
            raise SystemExit(f"Error reading document {path}: {exc}") from exc
    # The facts of a numbered-field draft, for ITS.TAG_TEXT_CONSISTENCY; None where the file cannot be read
    # as XML, which validate_ixbrl reports, and for a saved viewer page, whose rendering is not the document.
    tagged_facts = None
    if is_xhtml and not script_packed and numbered_fields is not None:
        from micar_linter.tagged_facts import read_tagged_facts

        try:
            tagged_facts = read_tagged_facts(path, wp_type)
        except ValueError:
            tagged_facts = None
        except Exception as exc:
            raise SystemExit(f"Error reading document {path}: {exc}") from exc

    # The sections of the other regimes are dropped. Art. 19 MiCAR prescribes no first-page statement, so
    # no ART rule reads one. COMMON.LEI_CHECK_DIGITS still reads the text of each dropped section, after
    # the text of the file and a blank line apart from it, so it checks a code there as in a section the
    # regime keeps (a valid code there never counts as found) and a change of the regime cannot make a draft
    # pass: the text of the file holds text moved away or
    # deleted that can complete a code the section shows malformed, which the text as a reader sees it
    # (shown_text) leaves out only where that reading does not fail, and it joins to the code a tracked
    # insertion, a content control, a field result or a smart tag that the section text leaves out.
    dropped = [str(sections.pop(key)) for key in _DROPPED_SECTIONS[wp_type] if key in sections]
    if dropped:
        document_text = "\n\n".join((document_text, *dropped))

    title = path.stem.replace("-", " ").replace("_", " ").title()
    metadata = {
        "source_file": str(path),
        "ixbrl_validated": ixbrl_validated,
        "ixbrl_issues": tuple(ixbrl_issues),
        "extraction_notes": extraction_notes,
        "script_packed_source": script_packed,
        "placeholder_fields": placeholder_fields,
        "document_text": document_text,
    }
    # Only a file with text a reader cannot see carries the key.
    if shown_text:
        metadata["shown_text"] = shown_text
    # Only a PDF with pages that pypdf could not read in full carries the key.
    if unread_pages:
        metadata["unread_pdf_pages"] = unread_pages
    # Only a numbered-field draft carries the key, so a point rule can tell which layout it reads.
    if numbered_fields is not None:
        metadata["numbered_fields"] = numbered_fields
        metadata["numbered_field_labels"] = numbered_field_labels
    if tagged_facts is not None:
        metadata["tagged_facts"] = tagged_facts
    if printed_field_numbers:
        metadata["printed_field_numbers"] = True

    return Whitepaper(
        title=title,
        type=wp_type,
        sections=sections,
        metadata=metadata,
    )


MARKETING_SUFFIXES = (".json", ".md", ".txt", ".html", ".htm", ".xhtml", ".docx", ".pdf")


def reference_text(whitepaper: Whitepaper) -> str:
    """The text of a white paper that a marketing communication is compared with: its title, every section
    and, for a document file, the whole text of the file."""
    parts = [
        whitepaper.title,
        *whitepaper.sections.values(),
        str(whitepaper.metadata.get("document_text", "")),
    ]
    return "\n\n".join(part for part in parts if part)


def load_marketing_communication(
    path: Path,
    reference: Whitepaper | None = None,
    whitepaper_type: WhitepaperType | None = None,
) -> Whitepaper:
    """Load a marketing communication for the rules of Art. 7, 29 and 53 MiCAR (rules/marketing.py, ADR 0009).

    The whole text a reader sees goes into one section, `marketing_communication`; a JSON file gives it under
    "text", with an optional "title", "type" (`other`, `art` or `emt`) and "date" (YYYY-MM-DD). The text of
    ``reference``, the white paper given with the communication, is kept under the reserved key
    "reference_text"; without it, MARKETING.CONSISTENCY and MARKETING.PUBLICATION_TIMING do not run.
    """
    from micar_linter.marketing_checks import publication_dates_in
    from micar_linter.rules.marketing import MARKETING_SECTION

    suffix = path.suffix.lower()
    if suffix not in MARKETING_SUFFIXES:
        raise SystemExit(
            f"Unsupported file format '{suffix}' for a marketing communication. Expected: "
            + ", ".join(MARKETING_SUFFIXES)
        )
    if not path.exists():
        raise SystemExit(f"File not found: {path}")
    title = path.stem.replace("-", " ").replace("_", " ").title()
    extraction_notes: tuple[str, ...] = ()
    unread_pages: tuple[int, ...] = ()
    stated_type = whitepaper_type
    marketing_date = ""
    try:
        if suffix == ".json":
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise SystemExit(f"Invalid JSON in {path}: {exc}") from exc
            if not isinstance(data, dict) or "text" not in data:
                raise SystemExit("Marketing communication JSON must be an object with a 'text' value.")
            raw_type = str(data.get("type", stated_type.value if stated_type else "other")).lower()
            try:
                stated_type = WhitepaperType(raw_type)
            except ValueError:
                raise SystemExit(
                    "Marketing communication JSON 'type' must be 'other', 'art' or 'emt'."
                ) from None
            title = str(data.get("title", "Untitled marketing communication"))
            text = _section_text(data["text"])
            if data.get("date"):
                marketing_date = str(data["date"]).strip()
        elif suffix in (".md", ".txt"):
            text = path.read_text(encoding="utf-8")
        elif suffix == ".pdf":
            from micar_linter.document import parse_pdf

            parsed = parse_pdf(path)
            text = parsed.shown_text or parsed.document_text
            extraction_notes = pdf_page_notes(parsed, sections=False)
            unread_pages = unread_pdf_pages(parsed)
        elif suffix == ".docx":
            from micar_linter.document import parse_docx

            parsed = parse_docx(path)
            text = parsed.shown_text or parsed.document_text
        else:
            from micar_linter.xhtml_parser import document_texts

            document_text, shown_text = document_texts(path)
            text = shown_text or document_text
    except SystemExit:
        raise
    except Exception as exc:
        raise SystemExit(f"Error reading document {path}: {exc}") from exc

    if stated_type is None:
        stated_type = WhitepaperType.OTHER
    if reference is not None and reference.type is not stated_type:
        raise SystemExit(
            f"The marketing communication is checked as {stated_type.value}, but {reference.title!r} is a "
            f"white paper for {reference.type.value}."
        )

    metadata: dict[str, Any] = {
        "source_file": str(path),
        "document_kind": "marketing_communication",
        "extraction_notes": extraction_notes,
    }
    if unread_pages:
        metadata["unread_pdf_pages"] = unread_pages
    if marketing_date:
        metadata["marketing_date"] = marketing_date
    if reference is not None:
        compared = reference_text(reference)
        metadata["reference_text"] = compared
        dates = publication_dates_in(compared)
        numbered = reference.metadata.get("numbered_fields")
        if isinstance(numbered, dict):
            from micar_linter.template_checks import calendar_dates_in

            field = {"other": "F.10", "art": "B.12", "emt": "B.9"}[reference.type.value]
            field_dates = calendar_dates_in(str(numbered.get(field, "")))
            dates = field_dates or dates
        metadata["reference_publication_dates"] = tuple(day.isoformat() for day in dates)
    return Whitepaper(
        title=title,
        type=stated_type,
        sections={MARKETING_SECTION: text},
        metadata=metadata,
    )


EXPLANATION_SUFFIXES = MARKETING_SUFFIXES


def _document_text(path: Path, suffix: str) -> tuple[str, tuple[str, ...], tuple[int, ...]]:
    """The whole text a reader sees in a Markdown, text, HTML, XHTML, DOCX or PDF file, with the PDF loader's
    page notes and unread pages."""
    if suffix in (".md", ".txt"):
        return path.read_text(encoding="utf-8"), (), ()
    if suffix == ".pdf":
        from micar_linter.document import parse_pdf

        parsed = parse_pdf(path)
        return (
            parsed.shown_text or parsed.document_text,
            pdf_page_notes(parsed, sections=False),
            unread_pdf_pages(parsed),
        )
    if suffix == ".docx":
        from micar_linter.document import parse_docx

        parsed = parse_docx(path)
        return parsed.shown_text or parsed.document_text, (), ()
    from micar_linter.xhtml_parser import document_texts

    document_text, shown_text = document_texts(path)
    return shown_text or document_text, (), ()


def reference_whitepaper(whitepaper: Whitepaper) -> dict[str, str]:
    """What an explanation is compared with in its white paper: the regime, the notification date section,
    the whole text and the sections of the offeror and the operator of the trading platform."""
    return {
        "type": whitepaper.type.value,
        "notification_date": whitepaper.section("notification_date"),
        "text": reference_text(whitepaper),
        "party_text": "\n".join(whitepaper.section(key) for key in ("offeror", "trading_platform_operator")),
    }


def _explanation_notes(found: tuple[str, ...], is_de: bool) -> tuple[str, ...]:
    """The extraction note on the fields of the template that split_fields did not find, by section key."""
    from micar_linter.explanation_fields import FIELD_KEYS, OTHER_EXCLUSION_KEYS

    if not found:
        return (
            (
                "Keine Feldbezeichnung des Musters in Anhang A der Leitlinien JC/GL/2024/28 wurde "
                "erkannt; jede Prüfung meldet ihr Feld als fehlend. Verwenden Sie die Bezeichnungen des "
                "Musters als Überschriften oder Tabellenzellen oder eine JSON-Datei mit sections.",
            )
            if is_de
            else (
                "No field label of the template in Annex A to the Joint Guidelines JC/GL/2024/28 was "
                "recognised; every check reports its field missing. Use the template's labels as headings "
                "or table cells, or a JSON file with sections.",
            )
        )
    # The point of contact and the annexed table are optional, and so are the labels of points (d) to (j) of
    # Art. 2(4) MiCAR where the brief explanation answers them together, and the brief explanation where each
    # of them has its own label.
    optional = {"contact", "persons_annex"}
    if "other_exclusions" in found:
        optional.update(OTHER_EXCLUSION_KEYS)
    elif all(key in found for key in OTHER_EXCLUSION_KEYS):
        optional.add("other_exclusions")
    absent = [key for key in FIELD_KEYS if key not in found and key not in optional]
    if not absent:
        return ()
    listed = ", ".join(absent)
    return (
        (f"Diese Felder des Musters wurden nicht erkannt und gelten als fehlend: {listed}.",)
        if is_de
        else (f"These fields of the template were not recognised and count as missing: {listed}.",)
    )


def load_explanation(path: Path, reference: Whitepaper | None = None) -> Whitepaper:
    """Load an explanation under Art. 8(4) MiCAR for the rules of rules/explanation.py (ADR 0013).

    A JSON file gives the answers under "sections", keyed by the fields of explanation_fields.FIELDS, with an
    optional "title", "language" and "type" (only "other": Art. 8(4) concerns crypto-assets other than ARTs
    and EMTs). Any other file is read as a reader sees it and split into those fields by their labels
    (explanation_fields.split_fields). Every answer loses the template's own text. The white paper given
    with the explanation is kept under the reserved key "reference_whitepaper"; without it,
    EXPLANATION.WHITE_PAPER_CONSISTENCY does not run.
    """
    from micar_linter.explanation_fields import FIELD_KEYS, clean_answer, split_fields

    suffix = path.suffix.lower()
    if suffix not in EXPLANATION_SUFFIXES:
        raise SystemExit(
            f"Unsupported file format '{suffix}' for an explanation. Expected: "
            + ", ".join(EXPLANATION_SUFFIXES)
        )
    if not path.exists():
        raise SystemExit(f"File not found: {path}")
    title = path.stem.replace("-", " ").replace("_", " ").title()
    metadata: dict[str, Any] = {"source_file": str(path), "document_kind": "explanation"}
    extraction_notes: tuple[str, ...] = ()
    try:
        if suffix == ".json":
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise SystemExit(f"Invalid JSON in {path}: {exc}") from exc
            if not isinstance(data, dict) or not isinstance(data.get("sections"), dict):
                raise SystemExit("Explanation JSON must be an object with a 'sections' object.")
            if str(data.get("type", "other")).lower() != WhitepaperType.OTHER.value:
                raise SystemExit(
                    "The explanation checks cover crypto-assets other than ARTs and EMTs (Art. 8(4) MiCAR); "
                    "'type' must be 'other'."
                )
            title = str(data.get("title", "Untitled explanation"))
            if data.get("language") in ("en", "de"):
                metadata["language"] = data["language"]
            sections = {
                str(key): clean_answer(_section_text(value)) for key, value in data["sections"].items()
            }
            unknown = sorted(key for key in sections if key not in FIELD_KEYS)
            if unknown:
                extraction_notes = (
                    f"{len(unknown)} section key(s) of the JSON file are no field of the template and are "
                    f"not "
                    "read.",
                )
        else:
            text, extraction_notes, unread_pages = _document_text(path, suffix)
            if unread_pages:
                metadata["unread_pdf_pages"] = unread_pages
            sections, found = split_fields(text)
            language = metadata.get("language") or _detected_language((text,))
            extraction_notes = (*extraction_notes, *_explanation_notes(found, language == "de"))
    except SystemExit:
        raise
    except Exception as exc:
        raise SystemExit(f"Error reading document {path}: {exc}") from exc

    metadata["extraction_notes"] = extraction_notes
    if reference is not None:
        metadata["reference_whitepaper"] = reference_whitepaper(reference)
    return Whitepaper(title=title, type=WhitepaperType.OTHER, sections=sections, metadata=metadata)
