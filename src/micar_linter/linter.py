"""Core lint engine."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import partial

from micar_linter import explanation_fields, marketing_checks
from micar_linter.anchors import SourceAnchor, build_source_anchors
from micar_linter.classification_data import classification_issues
from micar_linter.consistency import cross_field_issues
from micar_linter.contact import CONTACT_FIELDS, has_email_address, has_period_in_days, has_telephone_number
from micar_linter.lei import (
    PARTY_SECTIONS,
    codes_only_as_shown,
    codes_outside_sections,
    draft_reads_leis,
    find_leis,
    has_valid_check_digits,
    leis_by_section,
    malformed_leis,
    malformed_leis_by_section,
    other_person_leis,
    reads_leis,
)
from micar_linter.placeholders import (
    declined,
    gives_reason,
    is_not_applicable,
    is_placeholder,
    is_template_note,
    without_declined_lines,
)
from micar_linter.point_fields import ANNEX_REGIMES, POINTS_BY_RULE, REASON_NOTE, point_issues
from micar_linter.rules import EXPLANATION_RULESETS, MARKETING_RULESETS, RULESETS
from micar_linter.rules.absolute_claims import ABSOLUTE_CLAIMS_RULE_IDS, claim_names
from micar_linter.rules.base import Finding, Rule, Severity
from micar_linter.rules.future_value import FUTURE_VALUE_RULE_IDS
from micar_linter.rules.marketing import (
    NOT_REVIEWED_STATEMENT_DE,
    NOT_REVIEWED_STATEMENT_EN,
    RESPONSIBILITY_CLAUSE_DE,
    RESPONSIBILITY_CLAUSE_EN,
)
from micar_linter.rules.points import POINT_RULE_IDS
from micar_linter.signoff import Acknowledgement
from micar_linter.sub_headings import without_sub_headings
from micar_linter.tag_text import tag_text_issues, tagged_values
from micar_linter.template_checks import (
    TAGGED_VALUE_NOTE,
    calendar_dates_in,
    field_type_issues,
    has_calendar_date,
    is_iso_date,
    iso_dates_in,
    predefined_text_issues,
    strip_name,
    sustainability_issues,
    without_type_prefix,
)
from micar_linter.template_fields import FIELD_NAMES
from micar_linter.template_types import NOTIFICATION_DATE_FIELDS, NOTIFICATION_DATE_NAMES
from micar_linter.value_assertions import assertion_names
from micar_linter.whitepaper import RuleLanguage, Whitepaper, WhitepaperType


@dataclass(frozen=True)
class Report:
    """The result of linting a white paper."""

    title: str
    whitepaper_type: WhitepaperType
    findings: tuple[Finding, ...]
    warnings: tuple[str, ...] = field(default_factory=tuple)
    source_anchors: dict[str, SourceAnchor] = field(default_factory=dict)
    # The rules of the regime that did not run (field_rules_not_run): no finding, so never passed or open.
    not_run: tuple[Rule, ...] = field(default_factory=tuple)
    # "white_paper", "marketing_communication" for a report of lint_marketing (ADR 0009), or "explanation"
    # for a report of lint_explanation (ADR 0013).
    document_kind: str = "white_paper"
    # The never-pass gates that a sign-off file acknowledges for this file version (signoff.py, ADR 0010).
    # Their findings keep their status; open_at, which --strict and --fail-on read, leaves them out.
    acknowledged: tuple[Acknowledgement, ...] = field(default_factory=tuple)
    # Which language's terms and patterns the rules applied; set by lint_whitepaper only.
    rule_language: RuleLanguage | None = None

    @property
    def acknowledged_rule_ids(self) -> frozenset[str]:
        return frozenset(ack.rule_id for ack in self.acknowledged)

    @property
    def open_blockers(self) -> tuple[Finding, ...]:
        """The blockers that no sign-off acknowledges: what --strict fails on."""
        return self.open_at(Severity.BLOCKER)

    def open_at(self, level: Severity) -> tuple[Finding, ...]:
        """The findings of severity `level` or above that have not passed and that no sign-off acknowledges:
        what --fail-on fails on (ADR 0016)."""
        return tuple(
            f
            for f in self.findings
            if not f.passed
            and f.rule.severity >= level
            and f.rule.rule_id not in self.acknowledged_rule_ids
        )

    @property
    def passed(self) -> tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.status == "pass")

    @property
    def needs_review(self) -> tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.status == "review")

    @property
    def missing(self) -> tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.status == "missing")

    @property
    def blockers(self) -> tuple[Finding, ...]:
        return tuple(f for f in self.findings if not f.passed and f.rule.severity is Severity.BLOCKER)

    @property
    def is_clean(self) -> bool:
        return all(f.passed for f in self.findings)


class Linter:
    """Applies a MiCAR rule set to a parsed white paper."""

    def __init__(self, rules: tuple[Rule, ...]) -> None:
        self.rules = rules

    def lint(self, whitepaper: Whitepaper) -> tuple[Finding, ...]:
        """One finding per rule that runs on the draft; the field-level rules give none on any draft but
        numbered-field XHTML (field_rules_not_run). On a PDF that pypdf could not read in full, a rule whose
        Pass the text it could not read may overturn reports Review instead (unread_pages_finding)."""
        return tuple(
            unread_pages_finding(self._apply(rule, whitepaper), whitepaper)
            for rule in self.rules
            if runs_on(rule, whitepaper)
        )

    def not_run(self, whitepaper: Whitepaper) -> tuple[Rule, ...]:
        """The rules that give no finding on this draft (field_rules_not_run)."""
        return field_rules_not_run(self.rules, whitepaper)

    @staticmethod
    def _apply(rule: Rule, whitepaper: Whitepaper) -> Finding:
        if not runs_on(rule, whitepaper):
            raise ValueError(f"{rule.rule_id} does not run on this draft (runs_on)")

        if rule.rule_id in MARKETING_RULE_CHECKS:
            return MARKETING_RULE_CHECKS[rule.rule_id](rule, whitepaper)

        if rule.rule_id in EXPLANATION_RULE_CHECKS:
            return EXPLANATION_RULE_CHECKS[rule.rule_id](rule, whitepaper)

        if rule.rule_id == "COMMON.IXBRL_TAGGING":
            return _ixbrl_finding(rule, whitepaper)

        if rule.rule_id == "ANNEX_II.G.DEPOSIT_FLOOR_REVIEW":
            return _deposit_floor_finding(rule, whitepaper)

        if rule.rule_id in NOT_APPROVED_STATEMENT_RULE_IDS:
            statement = _not_approved_statement_finding(rule, whitepaper)
            if statement is not None:
                return statement

        if rule.rule_id == "COMMON.LEI_CHECK_DIGITS":
            return _lei_check_digits_finding(rule, whitepaper)

        if rule.rule_id == "COMMON.LEI_CONSISTENCY":
            return _lei_consistency_finding(rule, whitepaper)

        if rule.rule_id in FUTURE_VALUE_RULE_IDS:
            return _future_value_finding(rule, whitepaper)

        if rule.rule_id in ABSOLUTE_CLAIMS_RULE_IDS:
            return _absolute_claims_finding(rule, whitepaper)

        if rule.rule_id == "COMMON.NOTIFICATION_DATE":
            return _notification_date_finding(rule, whitepaper)

        if rule.rule_id == "COMMON.NOTIFICATION_LEAD_TIME":
            return _notification_lead_finding(rule, whitepaper)

        if rule.rule_id == "COMMON.LANGUAGE":
            return _language_finding(rule, whitepaper)

        if rule.rule_id in CONTACT_POINT_RULE_IDS:
            return _contact_point_finding(rule, whitepaper)

        if rule.rule_id in TEMPLATE_RULE_CHECKS:
            return TEMPLATE_RULE_CHECKS[rule.rule_id](rule, whitepaper)

        if rule.rule_id in POINT_RULE_IDS:
            return _point_finding(rule, whitepaper)

        is_de = whitepaper.language == "de"

        text = whitepaper.section(rule.section)
        word_count = _count_words(text)
        # The predefined warning of the summary does not count toward its minimum length (#70).
        counted = _summary_words(text, whitepaper) if rule.rule_id == "COMMON.SUMMARY" else word_count

        absent = _absent(text, is_de)
        if absent:
            return Finding(rule=rule, status="missing", word_count=0, issues=(absent,))

        issues: list[str] = []
        # PDF, Markdown and DOCX loaders keep line breaks, so a statutory sentence that wraps
        # across lines must still match a single-line term. A soft hyphen, a zero-width character, a Unicode
        # hyphen or a letter given as a base letter and a combining mark changes how the words are set, not
        # the words.
        text = _collapse_whitespace(
            _SOFT_BREAK.sub("", unicodedata.normalize("NFC", text)).translate(_UNICODE_HYPHENS)
        )
        normalized = text.lower()

        if counted < rule.min_words:
            if is_de:
                besides = " ohne den vorgegebenen Warnhinweis" if counted < word_count else ""
                issues.append(
                    f"Abschnitt ist zu kurz: {counted} Wörter{besides}, mindestens {rule.min_words} erwartet."
                )
            else:
                besides = " besides the predefined warning" if counted < word_count else ""
                issues.append(
                    f"Section is thin: {counted} words{besides}, expected at least {rule.min_words}."
                )

        # Bilingual required terms
        req_terms = rule.required_terms_de if (is_de and rule.required_terms_de) else rule.required_terms
        missing_terms = [term for term in req_terms if term.lower() not in normalized]
        if is_de and missing_terms and rule.rule_id not in NOT_APPROVED_STATEMENT_RULE_IDS:
            # A German draft may write ä, ö, ü and ß as ae, oe, ue and ss. The first-page statement is
            # prescribed word for word, so it is not folded.
            folded = fold_german(normalized)
            missing_terms = [term for term in missing_terms if fold_german(term.lower()) not in folded]

        # Bilingual required regex patterns. A pattern with a named group stands for a listed term
        # that a plain substring would find inside other words ("fee" in "feedback"): when it does not
        # match, the group's name, with underscores read as spaces, is reported with the missing terms.
        req_patterns = (
            rule.required_patterns_de if (is_de and rule.required_patterns_de) else rule.required_patterns
        )
        pattern_issues: list[str] = []
        for pattern in req_patterns:
            try:
                compiled = re.compile(pattern, re.IGNORECASE)
            except re.error as exc:
                msg = (
                    f"Ungültiges gefordertes Regex-Muster '{pattern}': {exc}"
                    if is_de
                    else f"Invalid required pattern regex '{pattern}': {exc}"
                )
                pattern_issues.append(msg)
                continue
            if not compiled.search(text):
                names = [name.replace("_", " ") for name in compiled.groupindex]
                if names:
                    missing_terms.extend(names)
                    continue
                msg = (
                    f"Fehlendes gefordertes Muster: '{pattern}'."
                    if is_de
                    else f"Missing required pattern: '{pattern}'."
                )
                pattern_issues.append(msg)

        if missing_terms:
            prefix = "Fehlende Begriffe: " if is_de else "Missing review terms: "
            issues.append(prefix + ", ".join(missing_terms) + ".")
        issues.extend(pattern_issues)

        # Bilingual prohibited regex patterns. A pattern with a named group stands for wording that turns a
        # required statement around; the finding reports the group's name, with underscores read as spaces,
        # and never the matched draft text.
        proh_patterns = (
            rule.prohibited_patterns_de
            if (is_de and rule.prohibited_patterns_de)
            else rule.prohibited_patterns
        )
        for pattern in proh_patterns:
            try:
                compiled = re.compile(pattern, re.IGNORECASE)
            except re.error as exc:
                msg = (
                    f"Ungültiges unzulässiges Regex-Muster '{pattern}': {exc}"
                    if is_de
                    else f"Invalid prohibited pattern regex '{pattern}': {exc}"
                )
                issues.append(msg)
                continue
            found = compiled.search(text)
            if found:
                names = [
                    name.replace("_", " ") for name, value in found.groupdict().items() if value is not None
                ]
                if names:
                    msg = (
                        f"Unzulässige Formulierung gefunden: {', '.join(names)}."
                        if is_de
                        else f"Prohibited wording found: {', '.join(names)}."
                    )
                else:
                    msg = (
                        f"Unzulässiger Inhalt gefunden: '{pattern}'."
                        if is_de
                        else f"Prohibited content matched: '{pattern}'."
                    )
                issues.append(msg)

        issues.extend(_rule_specific_issues(rule, whitepaper.section(rule.section), normalized, is_de))
        if rule.rule_id == "COMMON.SUMMARY":
            issues.extend(_summary_statement_issues(whitepaper, text, is_de))
        issues.extend(_placeholder_field_issues(rule, whitepaper, is_de))

        status = "review" if issues else "pass"
        return Finding(rule=rule, status=status, word_count=word_count, issues=tuple(issues))


# The rules whose Pass rests on finding nothing: no LEI that is malformed, fails its check digits or appears
# in no party section, no wording sent to review (every rule with prohibited patterns: COMMON.RISK_WARNING,
# ANNEX_I.FUTURE_VALUE, ANNEX_II.FUTURE_VALUE and MARKETING.MISLEADING_CLAIMS), no par value in an ART
# redemption section (ANNEX_II.I), no value of a marketing communication that its white paper lacks, no
# negation in the confirmation of an explanation, no malformed LEI of its persons and no LEI of them that its
# white paper lacks; and MARKETING.IDENTIFIABLE, whose Pass rests on the opening words. Every other check
# passes on what it finds, which text left unread cannot take away.
UNREAD_PAGES_RULE_IDS = frozenset(
    {
        "COMMON.LEI_CHECK_DIGITS",
        "COMMON.LEI_CONSISTENCY",
        "ANNEX_II.I",
        "MARKETING.CONSISTENCY",
        "MARKETING.PUBLICATION_TIMING",
        "MARKETING.IDENTIFIABLE",
        "EXPLANATION.CONFIRMATION",
        "EXPLANATION.PERSONS",
        "EXPLANATION.WHITE_PAPER_CONSISTENCY",
    }
    | {
        rule.rule_id
        for rules in (*RULESETS.values(), *MARKETING_RULESETS.values())
        for rule in rules
        if rule.prohibited_patterns or rule.prohibited_patterns_de
    }
)


def unread_pages_issue(pages: tuple[int, ...], is_de: bool) -> str:
    """The issue for a Pass that pages pypdf could not read in full may overturn, naming the pages by their
    numbers alone, so it quotes no text of the draft."""
    numbers = [str(number) for number in pages]
    one = len(numbers) == 1
    if is_de:
        listed = f"Seite {numbers[0]}" if one else f"den Seiten {_listed(numbers, 'und')}"
        those = "Diese Seite" if one else "Diese Seiten"
        return (
            f"pypdf konnte nicht den ganzen Text von {listed} dieser PDF-Datei lesen, wie ein Hinweis zur "
            "Extraktion angibt. Dieser Text kann enthalten, wonach diese Prüfung sucht; die Prüfung besteht "
            f"daher nicht auf dem gelesenen Text. {those} in der PDF-Datei selbst prüfen."
        )
    listed = f"page {numbers[0]}" if one else f"pages {_listed(numbers, 'and')}"
    those = "that page" if one else "those pages"
    return (
        f"pypdf could not read all the text of {listed} of this PDF, as an extraction note says. That text "
        "may hold what this check looks for, so the check does not pass on the text that was read. Check "
        f"{those} in the PDF itself."
    )


def unread_pages_finding(finding: Finding, whitepaper: Whitepaper) -> Finding:
    """Review in place of a Pass for a rule of UNREAD_PAGES_RULE_IDS on a PDF with pages that pypdf could not
    read in full: pages it read no text of and pages on which it left out a form XObject (the reserved
    metadata key unread_pdf_pages, set only by the PDF loaders). Every other finding is returned as it is."""
    pages = tuple(whitepaper.metadata.get("unread_pdf_pages", ()))
    if not pages or finding.status != "pass" or finding.rule.rule_id not in UNREAD_PAGES_RULE_IDS:
        return finding
    issue = unread_pages_issue(pages, whitepaper.language == "de")
    return replace(finding, status="review", issues=(*finding.issues, issue))


def other_language_note(language: RuleLanguage) -> str:
    """The note on a draft whose text reads as neither English nor German. It quotes nothing from the draft
    and changes no finding."""
    applied = "German" if language.applied == "de" else "English"
    return (
        "The draft's sections hold few of the common English and German words by which this linter tells a "
        "draft's language, so the text may be in another language. The rules have listed terms and patterns "
        f"in English and German only, and the {applied} ones were applied. If the text is in another "
        "language, a finding or a pass that rests on those terms does not show whether the disclosure is "
        "there: check it by hand, or run the linter on an English or German version."
    )


def lint_whitepaper(whitepaper: Whitepaper) -> Report:
    """Convenience entry point: pick the right ruleset and lint."""
    rules = RULESETS[whitepaper.type]
    linter = Linter(rules)
    findings = linter.lint(whitepaper)
    not_run = linter.not_run(whitepaper)

    # Check for unrecognized/misspelled sections. The LEI rules read every party section in every regime: an
    # ART white paper names the persons other than the issuer who offer the token in its offeror section.
    valid_sections = {rule.section for rule in rules} | set(PARTY_SECTIONS)
    warnings: list[str] = list(whitepaper.metadata.get("extraction_notes", ()))
    if not_run:
        printed = whitepaper.metadata.get("printed_field_numbers") is True
        warnings.append(not_run_note(not_run, whitepaper.language == "de", printed))
    rule_language = whitepaper.rule_language
    if rule_language.neither:
        warnings.append(other_language_note(rule_language))
    for section_name in whitepaper.sections:
        if section_name not in valid_sections:
            warnings.append(
                f"Unrecognized section key '{section_name}' in draft sections. "
                "Ensure it matches required section keys."
            )

    return Report(
        title=whitepaper.title,
        whitepaper_type=whitepaper.type,
        findings=findings,
        warnings=tuple(warnings),
        source_anchors=build_source_anchors(whitepaper, findings),
        not_run=not_run,
        rule_language=rule_language,
    )


def _count_words(text: str) -> int:
    return sum(1 for word in text.split() if word.strip())


_LINE_END_HYPHEN = re.compile(r"-[ \t]*(?:\r\n|\r|\n)\s*")
_WHITESPACE_RUN = re.compile(r"\s+")


_GERMAN_LETTERS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def fold_german(text: str) -> str:
    """Lower-case text with composed umlauts (NFC) and ä, ö, ü and ß written ae, oe, ue and ss, so that a
    German term matches either spelling."""
    return unicodedata.normalize("NFC", text).translate(_GERMAN_LETTERS)


def _collapse_whitespace(text: str) -> str:
    """Join a hyphenated compound broken at a line end, then collapse every whitespace run."""
    return _WHITESPACE_RUN.sub(" ", _LINE_END_HYPHEN.sub("-", text)).strip()


# Art. 6(3) and Art. 51(3) MiCAR prescribe the first-page statement word for word. Its English
# and German wording, and the sentence that Table 2 field 02 and Table 4 field I.02 of
# Implementing Regulation (EU) 2024/2984 print for each person, were read in the Official
# Journal texts on EUR-Lex on 2026-11-10 (CELEX 32023R1114 and 32024R2984). The generic checks
# take the draft's language: an English draft is checked for the English sentences, a German
# draft for the German ones.
NOT_APPROVED_STATEMENT_RULE_IDS = frozenset(
    {"ANNEX_I.NOT_APPROVED_STATEMENT", "ANNEX_III.NOT_APPROVED_STATEMENT"}
)
_BOOLEAN_FIELD_VALUES = frozenset({"true", "false", "yes", "no", "ja", "nein"})


def _not_approved_statement_finding(rule: Rule, whitepaper: Whitepaper) -> Finding | None:
    """Return the finding where the generic term check would mislead, otherwise None."""
    is_de = whitepaper.language == "de"
    text = whitepaper.section(rule.section)
    # Empty and placeholder-only text go to the shared checks, which report them missing.
    if not text.strip() or is_placeholder(text):
        return None
    words = _count_words(text)
    emt = rule.rule_id.startswith("ANNEX_III.")
    article_de = "Art. 51 Abs. 3" if emt else "Art. 6 Abs. 3"
    article_en = "Art. 51(3)" if emt else "Art. 6(3)"
    if _collapse_whitespace(text).lower().strip(" .'\"") in _BOOLEAN_FIELD_VALUES:
        msg = (
            f"Das Feld enthält nur einen Ja/Nein-Wert, nicht den Wortlaut nach {article_de} MiCAR. "
            "Wortlaut und Platzierung auf der ersten Seite manuell prüfen."
            if is_de
            else f"The field holds only a yes/no value, not the {article_en} MiCAR wording. "
            "Check the wording and its first-page placement manually."
        )
        return Finding(rule=rule, status="review", word_count=words, issues=(msg,))
    return None


# Art. 6(3), second subparagraph, MiCAR: the statement names the offeror, the person seeking
# admission to trading or the operator of the trading platform (Table 2 field 02 of
# Implementing Regulation (EU) 2024/2984 prints all three sentences).
_TITLE_II_RESPONSIBILITY_CLAUSE = "of the crypto-asset is solely responsible"
_TITLE_II_RESPONSIBLE_PERSON = re.compile(
    r"\b(?:offeror|person seeking admission to trading|operator of the trading platform) "
    + _TITLE_II_RESPONSIBILITY_CLAUSE
)
# The German sentences of Table 2 field 02. Art. 6 Abs. 3 UAbs. 2 MiCAR names the "Person, die die Zulassung
# zum Handel beantragt" but prints no German sentence for it; the template's sentence places "des Kryptowerts"
# inside the relative clause, so only the template's words pass and other words go to review.
_TITLE_II_RESPONSIBILITY_CLAUSE_DE = "trägt die alleinige verantwortung"
_TITLE_II_RESPONSIBLE_PERSON_DE = re.compile(
    r"\b(?:anbieter des kryptowerts|person, die die zulassung des kryptowerts zum handel beantragt,"
    r"|betreiber der handelsplattform des kryptowerts) " + _TITLE_II_RESPONSIBILITY_CLAUSE_DE
)

# Art. 49(4) MiCAR has an e-money token redeemed "at par value" ("zum Nennwert"); an ART issuer redeems
# by paying funds, other than electronic money, equivalent to the market value of the referenced assets,
# or by delivering those assets (Art. 39(2) MiCAR). Par value anywhere in an ART redemption section
# therefore goes to review, also where it describes the reserve of assets or issuance, or where the
# section denies it: what the words refer to is left to the reviewer. Only uses that never mean par
# value do not count: "par" for a paragraph next to an article number, "on (a) par", "par for the
# course", "par excellence", "sub-par", "pari passu", "rank at par", "at par with each other" or "with one
# another", and "at nominal" before "cost", "fee" or "charge".
_PAR_VALUE = re.compile(
    r"(?<!\bon )(?<!\bon a )(?<!\brank at )(?<!\branks at )(?<!\branked at )(?<!\branking at )(?<!\bsub-)"
    r"\bpar\b(?! (?:for the course|excellence|with each other|with one another)\b)"
    r"|\bpari(?:wert|kurs|rücktausch)?\b(?![ -]passu\b)"
    r"|\bface[ -]value|\bnominal[ -](?:value|amount|price)|\bat nominal\b(?![ -](?:costs?|fees?|charges?)\b)"
    r"|nenn-?(?:wert|betr[aä]g)|nominal-?(?:wert|betr[aä]g)|\bnomin(?:al|ell)e[mnrs]? wert|\bzum nominale\b"
)
# "Art. 39 par. 2", "Article 39, par 2", "par. 2 of Art. 39" and "the first par. of Art. 39(2)".
_PARAGRAPH_AFTER_ARTICLE = re.compile(r"(\b(?:art(?:icle)?s?\.?|§§?) ?\d+[a-z]?,? )par\b")
_PARAGRAPH_BEFORE_ARTICLE = re.compile(r"\bpar\b(?=\.? ?(?:\(?\d+\)?,? (?:of )?|of )(?:art(?:icle)?s?\b|§))")
# A soft hyphen marks where a word may break, and a converter can leave a line break after it;
# zero-width characters can sit inside a word too.
_SOFT_BREAK = re.compile(r"\u00ad\s*|[\u200b\u200c\u200d\u2060\ufeff]")
_UNICODE_HYPHENS = str.maketrans({"\u2010": "-", "\u2011": "-"})


def _mentions_par_value(text: str) -> bool:
    """Whether the section text names par value other than in the uses above."""
    text = _SOFT_BREAK.sub("", text).translate(_UNICODE_HYPHENS)
    # A hyphen at a line end joins a compound ("Nenn-" "wert") or breaks a word ("Nennbe-" "trag",
    # "nom-" "inal"), so the text is read with the hyphen kept and without it.
    for variant in (text, _LINE_END_HYPHEN.sub("", text)):
        # Markdown emphasis ("_par value_") would hide the word.
        lowered = _collapse_whitespace(variant).lower().replace("_", " ")
        lowered = _PARAGRAPH_AFTER_ARTICLE.sub(r"\1paragraph", lowered)
        if _PAR_VALUE.search(_PARAGRAPH_BEFORE_ARTICLE.sub("paragraph", lowered)):
            return True
    return False


def _rule_specific_issues(rule: Rule, text: str, normalized: str, is_de: bool) -> list[str]:
    """Issues a rule needs beyond its terms and patterns, from the section text as loaded and collapsed."""
    if rule.rule_id == "ANNEX_II.I" and _mentions_par_value(text):
        return [
            "Der Abschnitt erwähnt den Nennwert. Den Rücktausch zum Nennwert schreibt Art. 49 Abs. 4 MiCAR "
            "für E-Geld-Token vor; der Emittent eines vermögenswertereferenzierten Token nimmt den "
            "Rücktausch durch Zahlung eines dem Marktwert der Vermögenswerte, auf die der Token Bezug nimmt, "
            "entsprechenden Geldbetrags, wobei es sich nicht um elektronisches Geld handelt, oder durch "
            "Bereitstellung dieser Vermögenswerte vor (Art. 39 Abs. 2 MiCAR). Prüfen, ob der Abschnitt den "
            "Rücktausch des Token an den Nennwert knüpft; der Hinweis erscheint auch, wenn sich der "
            "Nennwert auf die Vermögenswertreserve oder die Ausgabe bezieht."
            if is_de
            else "The section mentions par value. Redemption at par value is the e-money token rule of "
            "Art. 49(4) MiCAR; an ART issuer redeems by paying funds, other than electronic money, "
            "equivalent to the market value of the referenced assets, or by delivering those assets "
            "(Art. 39(2) MiCAR). Check whether the section ties the token's redemption to par value; the "
            "note also appears where par value refers to the reserve of assets or to issuance."
        ]
    if rule.rule_id == "ANNEX_I.NOT_APPROVED_STATEMENT" and is_de:
        names_clause = _TITLE_II_RESPONSIBILITY_CLAUSE_DE in normalized
        if names_clause and not _TITLE_II_RESPONSIBLE_PERSON_DE.search(normalized):
            return [
                "Nach Art. 6 Abs. 3 MiCAR und Feld 02 der Tabelle 2 der Durchführungsverordnung (EU) "
                "2024/2984 steht unmittelbar vor „trägt die alleinige Verantwortung“ „Der Anbieter des "
                "Kryptowerts“, „Die Person, die die Zulassung des Kryptowerts zum Handel beantragt,“ oder "
                "„Der Betreiber der Handelsplattform des Kryptowerts“; in dieser Erklärung stehen dort "
                "andere Worte, etwa eine andere Person, ein Name oder „Die Person, die die Zulassung zum "
                "Handel beantragt,“ ohne „des Kryptowerts“."
            ]
    if rule.rule_id == "ANNEX_I.NOT_APPROVED_STATEMENT" and not is_de:
        names_clause = _TITLE_II_RESPONSIBILITY_CLAUSE in normalized
        if names_clause and not _TITLE_II_RESPONSIBLE_PERSON.search(normalized):
            return [
                "Art. 6(3) MiCAR puts the offeror, the person seeking admission to trading or the "
                "operator of the trading platform directly before \"of the crypto-asset is solely "
                "responsible\"; in this statement other words stand there, such as another person or a name."
            ]
    return []


def _placeholder_field_issues(rule: Rule, whitepaper: Whitepaper, is_de: bool) -> list[str]:
    """Name the numbered fields of the rule's section that hold only a placeholder, or have a row that does.

    The loader adds such a field's placeholder without its label, so the section's other fields
    could otherwise satisfy the rule on their own. The issue names each field by its number and,
    in English, the template's name for it, never by text from the draft.
    """
    marked = whitepaper.metadata.get("placeholder_fields", {}).get(rule.section, ())
    if not marked:
        return []
    answers = _answers(whitepaper) or {}
    # Beside an answer the field has a line for each row that holds only a placeholder. A PDF keeps no single
    # answers, and its loader marks only fields without an answer.
    open_rows = [n for n in marked if n in answers and not all(map(is_placeholder, answers[n].split("\n")))]
    numbers = [number for number in marked if number not in open_rows]
    issues = []
    if is_de:
        if len(numbers) == 1:
            issues.append(f"Feld {numbers[0]} enthält nur einen Platzhalter wie TBD.")
        elif numbers:
            issues.append(f"Felder {_listed(numbers, 'und')} enthalten nur Platzhalter wie TBD.")
        if open_rows:
            fields = f"{'Feld' if len(open_rows) == 1 else 'den Feldern'} {_listed(open_rows, 'und')}"
            issues.append(f"In {fields} enthält eine der Zeilen nur einen Platzhalter wie TBD.")
        return issues
    names = FIELD_NAMES[whitepaper.type]

    def named(marked: list[str]) -> str:
        return _listed([f"{n} ({names[n]})" if n in names else n for n in marked], "and")

    if len(numbers) == 1:
        issues.append(f"Field {named(numbers)} holds only a placeholder such as TBD.")
    elif numbers:
        issues.append(f"Fields {named(numbers)} hold only placeholders such as TBD.")
    if open_rows:
        fields = f"{'field' if len(open_rows) == 1 else 'fields'} {named(open_rows)}"
        issues.append(f"One of the rows of {fields} holds only a placeholder such as TBD.")
    return issues


def _listed(items: list[str] | tuple[str, ...], conjunction: str) -> str:
    """'A', 'A and B', 'A, B and C'."""
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} {conjunction} {items[-1]}"


def _absent(text: str, is_de: bool) -> str | None:
    """The issue that makes a section Missing (empty, or placeholders such as TBD only), else None."""
    if not text.strip():
        return "Abschnitt ist leer oder fehlt." if is_de else "Section is empty or absent."
    if is_template_note(text):
        return (
            "Abschnitt enthält noch den Hinweis REPLACE: der Vorlage."
            if is_de
            else "Section still holds the template's REPLACE: note."
        )
    if is_placeholder(text):
        return (
            "Abschnitt enthält nur Platzhalter wie TBD oder TBC."
            if is_de
            else "Section holds only placeholder text such as TBD or TBC."
        )
    return None


_PERCENTAGE_PATTERN = re.compile(r"(?<![\d.,])(\d{1,3}(?:[.,]\d+)?)\s*%(?!\d)")


def _percentage_candidates(text: str) -> tuple[str, ...]:
    """Return unique percentage strings without interpreting their meaning."""
    candidates: list[str] = []
    for match in _PERCENTAGE_PATTERN.finditer(text):
        candidate = f"{match.group(1)}%"
        if candidate not in candidates:
            candidates.append(candidate)
    return tuple(candidates)


def _ixbrl_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Format compliance fails closed.

    Only a source that actually went through iXBRL validation can pass. A draft
    format (JSON, DOCX, PDF, Markdown) cannot satisfy the notification format, so
    it leaves the blocker open instead of reporting a pass it has not evidenced.
    A saved iXBRL viewer page is not validated either: its text is a viewer's
    rendering of the document.
    """
    is_de = whitepaper.language == "de"
    metadata = whitepaper.metadata
    if not bool(metadata.get("ixbrl_validated", False)):
        source_file = str(metadata.get("source_file", ""))
        if metadata.get("script_packed_source"):
            msg = (
                "Gespeicherte iXBRL-Viewer-Seite: Die inhaltlichen Prüfungen beruhen auf dem Text, wie der "
                "Viewer ihn darstellt. Diese Darstellung ist nicht das XHTML-Dokument selbst. "
                "Die Inline-XBRL-Prüfung wurde daher nicht ausgeführt; "
                "die Formatkonformität ist nicht nachgewiesen."
                if is_de
                else "Saved iXBRL viewer page: the content checks read the text as the viewer renders it. "
                "That rendering is not the XHTML document itself, so Inline XBRL validation did not run; "
                "format compliance is unverified."
            )
        elif source_file.lower().endswith((".xhtml", ".html")):
            msg = (
                "Inline-XBRL-Prüfung wurde für diese XHTML-Quelle nicht ausgeführt; "
                "die Formatkonformität ist nicht nachgewiesen."
                if is_de
                else "Inline XBRL validation did not run for this XHTML source; "
                "format compliance is unverified."
            )
        else:
            msg = (
                "Entwurfsformat: Die Notifizierung verlangt XHTML mit Inline-XBRL-Tagging. "
                "Dieses Format kann die Anforderung nicht erfuellen; die inhaltlichen "
                "Pruefungen gelten weiterhin."
                if is_de
                else "Draft format: notification requires XHTML with Inline XBRL tagging. "
                "This format cannot satisfy that requirement; the content checks still apply."
            )
        return Finding(rule=rule, status="missing", word_count=0, issues=(msg,))

    issues = tuple(metadata.get("ixbrl_issues", ()))
    if issues:
        return Finding(rule=rule, status="review", word_count=0, issues=issues)
    return Finding(rule=rule, status="pass", word_count=0, issues=())


def _deposit_floor_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """The substantive deposit floor is fact-dependent, so it never auto-passes.

    Art. 36(4)(d) MiCAR sets the 30 % candidate floor. Art. 45(7)(b) sets the
    60 % candidate floor for significant ARTs. Both figures bind EBA's
    regulatory technical standards, not the issuer directly. A non-significant
    ART reaches the 60 % figure only where the competent authority extends
    Art. 45(3) to it under Art. 35(4); Art. 45(7)(b) then specifies the content
    of that Art. 45(3) policy (EBA/RTS/2024/10, final report para. 23). Draft
    text and metadata cannot establish legal compliance, so any disclosed
    percentage remains subject to lawyer review.
    """
    is_de = whitepaper.language == "de"
    metadata = whitepaper.metadata
    significant = metadata.get("art_significant")
    references_currency = metadata.get("references_official_currency")
    authority_requires_45_7b = metadata.get("article_45_7b_required_by_authority")
    text = whitepaper.section(rule.section)
    words = _count_words(text)

    unknown: list[str] = []
    if not isinstance(references_currency, bool):
        unknown.append("references_official_currency")
    if not isinstance(significant, bool):
        unknown.append("art_significant")
    if unknown:
        msg = (
            "Entwurfsangabe zur rechtlichen Einordnung fehlt oder ist ungueltig ("
            + ", ".join(unknown)
            + "); die anwendbare Mindestquote kann nicht bestimmt werden. Die "
            "Angabe bleibt bis zur Bestaetigung durch einen Juristen offen."
            if is_de
            else "Draft characterisation assertion missing or invalid ("
            + ", ".join(unknown)
            + "); the applicable minimum share cannot be determined. The assertion "
            "remains pending lawyer confirmation."
        )
        return Finding(rule=rule, status="review", word_count=words, issues=(msg,))

    if not references_currency:
        msg = (
            "Die Entwurfsangabe lautet, dass der Token nicht auf eine amtliche "
            "Waehrung referenziert. Anwendbarkeit und rechtliche Einordnung muessen "
            "durch einen Juristen bestaetigt werden."
            if is_de
            else "The draft asserts that the token does not reference an official "
            "currency. Applicability and legal characterisation require lawyer "
            "confirmation."
        )
        return Finding(rule=rule, status="review", word_count=words, issues=(msg,))

    if significant:
        threshold = 60
        basis = "Art. 45 Abs. 7 Buchst. b MiCAR" if is_de else "Art. 45(7)(b) MiCAR"
    else:
        if not isinstance(authority_requires_45_7b, bool):
            msg = (
                "Die Entwurfsangabe article_45_7b_required_by_authority fehlt oder "
                "ist ungueltig. Bei einem nicht signifikanten ART ist durch einen "
                "Juristen zu pruefen, ob die zustaendige Behoerde nach Art. 35 Abs. 4 "
                "MiCAR die Einhaltung von Art. 45 Abs. 3 angeordnet hat; erst dann "
                "greift die Mindestquote nach Art. 45 Abs. 7 Buchst. b."
                if is_de
                else "Draft characterisation assertion "
                "article_45_7b_required_by_authority is missing or invalid. For a "
                "non-significant ART, a lawyer must confirm whether the competent "
                "authority has extended Art. 45(3) to the issuer under Art. 35(4) "
                "MiCAR; only then does the Art. 45(7)(b) floor apply."
            )
            return Finding(rule=rule, status="review", word_count=words, issues=(msg,))
        if authority_requires_45_7b:
            threshold = 60
            basis = (
                "Art. 35 Abs. 4 i.V.m. Art. 45 Abs. 3 und Abs. 7 Buchst. b MiCAR"
                if is_de
                else "Arts. 35(4), 45(3) and 45(7)(b) MiCAR"
            )
        else:
            threshold = 30
            basis = "Art. 36 Abs. 4 Buchst. d MiCAR" if is_de else "Art. 36(4)(d) MiCAR"

    candidates = _percentage_candidates(text)
    if candidates:
        listed = ", ".join(candidates)
        msg = (
            f"Prozentangabe(n) im Entwurf erkannt: {listed}. Die Entwurfsangaben "
            f"weisen auf eine Mindestquote von {threshold} % ({basis}) hin. Ein Jurist "
            "muss Anwendbarkeit, Aussagekontext und Erfuellung bestaetigen."
            if is_de
            else f"Draft percentage candidate(s) detected: {listed}. The draft "
            f"characterisation indicates a {threshold}% candidate floor ({basis}). "
            "A lawyer must confirm applicability, statement context, and compliance."
        )
        return Finding(rule=rule, status="review", word_count=words, issues=(msg,))

    msg = (
        f"Keine Prozentangabe zur Einlagenquote erkannt. Die Entwurfsangaben weisen "
        f"auf eine Mindestquote von {threshold} % ({basis}) hin. Juristische Pruefung "
        "der Anwendbarkeit bleibt erforderlich."
        if is_de
        else "No deposit-share percentage was detected. The draft characterisation "
        f"indicates a {threshold}% candidate floor ({basis}). Lawyer confirmation "
        "of applicability remains required."
    )
    return Finding(rule=rule, status="missing", word_count=words, issues=(msg,))


def _other_identifier_note(is_de: bool) -> str:
    return (
        "Nr. 5 der Teile A bis C von Anhang I und von Teil A der Anhänge II und III lässt statt der LEI eine "
        "andere nach geltendem nationalem Recht erforderliche Kennung zu. Ob der Entwurf für jeden "
        "Beteiligten eine dieser Kennungen angibt, ist von Hand zu prüfen."
        if is_de
        else "Point 5 of Annex I Parts A to C and of Annex II and III Part A allows another identifier "
        "required pursuant to applicable national law in place of the LEI. Whether the draft gives one of "
        "them for each party needs checking by hand."
    )


def _no_lei_finding(rule: Rule, whitepaper: Whitepaper, msg: str) -> Finding:
    """Fails closed without an LEI: Missing when no party section has text other than placeholders, Review
    when one has.

    Point 5 of each party Part allows another identifier required pursuant to applicable national law
    in place of the LEI, and VO (EU) 2024/2984 asks for the LEI "where available", so a party section
    without one goes to a reviewer instead of counting as absent.
    """
    texts = ((whitepaper.sections.get(section) or "").strip() for section in PARTY_SECTIONS)
    if not any(text and not is_placeholder(text) for text in texts):
        return Finding(rule=rule, status="missing", word_count=0, issues=(msg,))
    note = _other_identifier_note(whitepaper.language == "de")
    return Finding(rule=rule, status="review", word_count=0, issues=(msg, note))


# Where a code of a document file sits that no section holds.
_OUTSIDE = (
    "outside the section text (in a heading, a table, a header or footer, or text in no section)",
    "außerhalb der Abschnittstexte (in einer Überschrift, einer Tabelle, einer Kopf- oder Fußzeile oder in "
    "keinem Abschnitt)",
)
# Where a code sits that only the text of a document file as a reader sees it holds (the reserved metadata key
# shown_text).
_SHOWN = (
    "in the text as a reader sees it (without hidden, deleted or moved-away text)",
    "im Text, wie ihn ein Leser sieht (ohne verborgenen, gelöschten oder verschobenen Text)",
)


def _place(section: str | tuple[str, str] | None, is_de: bool) -> str:
    """Where a code sits: a section key, None for _OUTSIDE, or _SHOWN."""
    if isinstance(section, str):
        return f"im Abschnitt '{section}'" if is_de else f"in section '{section}'"
    return (section or _OUTSIDE)[1 if is_de else 0]


def _malformed_lei_issue(code: str, section: str | tuple[str, str] | None, is_de: bool) -> str:
    place = _place(section, is_de)
    if is_de:
        return (
            f"Der Code '{code}' {place} ist keine korrekt gebildete LEI "
            "(20 Zeichen: 18 Großbuchstaben oder Ziffern, dann zwei Prüfziffern)."
        )
    return (
        f"The code '{code}' {place} is not a well-formed LEI "
        "(20 characters: 18 upper-case letters or digits, then two check digits)."
    )


def _invalid_lei_issue(code: str, section: str | tuple[str, str] | None, is_de: bool) -> str:
    place = _place(section, is_de)
    if is_de:
        return f"LEI '{code}' {place} hat ungültige Prüfziffern (ISO/IEC 7064 MOD 97-10)."
    return f"LEI '{code}' {place} fails the ISO/IEC 7064 MOD 97-10 check digits."


def _lei_check_digits_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Fails closed: a draft without any LEI cannot show valid check digits, and every LEI-like code in a
    draft that reads LEIs must be an LEI with valid check digits.

    A draft reads LEIs in all its text once it has a party section, or a section or its file text names an
    LEI label or holds an LEI-shaped code with a letter (lei.draft_reads_leis). Then every section is read,
    and so is the text of a document file outside its sections (the reserved metadata key document_text,
    set only by the document loaders: headings, tables, headers and footers, text in no section, and the text
    of each section that the regime drops, so no regime makes a code that a section shows malformed pass).
    Where a DOCX, PDF, XHTML or HTML file holds text a reader cannot see, the same text without it is read too
    (the reserved metadata key shown_text, see the loaders), so text that is not shown cannot complete, split
    or glue a code that is shown, in a section the regime drops too: reading it can only add issues. Each text
    is read as written and, where markup or a character reference changes it, as shown. An LEI-shaped code
    there with invalid check digits, and an LEI-like code that is not LEI-shaped (wrong length, lower case, a
    letter in a check-digit position, a character outside ASCII, glued to a word, split into groups), keeps
    the rule from passing. Only an LEI-shaped code that a section that reads LEIs on its own holds as written
    counts as found, so a draft whose only LEI sits outside such a section keeps the no-LEI status.
    """
    is_de = whitepaper.language == "de"
    sections = whitepaper.sections
    document_text = str(whitepaper.metadata.get("document_text", ""))
    shown_text = str(whitepaper.metadata.get("shown_text", ""))
    everywhere = draft_reads_leis(sections, document_text) or reads_leis(shown_text)
    outside_leis, outside_malformed = (
        codes_outside_sections(sections, document_text) if everywhere else ((), ())
    )
    shown_leis, shown_malformed = (
        codes_only_as_shown(sections, document_text, shown_text) if everywhere else ((), ())
    )
    issues = [
        _invalid_lei_issue(code, section, is_de)
        for section, codes in leis_by_section(sections, everywhere, shown=True).items()
        for code in codes
        if not has_valid_check_digits(code)
    ]
    issues.extend(
        _invalid_lei_issue(code, None, is_de) for code in outside_leis if not has_valid_check_digits(code)
    )
    issues.extend(
        _malformed_lei_issue(code, section, is_de)
        for section, codes in malformed_leis_by_section(sections, everywhere).items()
        for code in codes
    )
    issues.extend(_malformed_lei_issue(code, None, is_de) for code in outside_malformed)
    issues.extend(
        _invalid_lei_issue(code, _SHOWN, is_de) for code in shown_leis if not has_valid_check_digits(code)
    )
    issues.extend(_malformed_lei_issue(code, _SHOWN, is_de) for code in shown_malformed)
    if not leis_by_section(sections):
        msg = (
            "Im Entwurf wurde keine Rechtsträgerkennung (LEI, 20 Zeichen nach ISO 17442) gefunden; "
            "die Prüfziffern konnten nicht geprüft werden."
            if is_de
            else "No Legal Entity Identifier (20 characters, ISO 17442) was found in the draft, "
            "so its check digits could not be checked."
        )
        finding = _no_lei_finding(rule, whitepaper, msg)
        return Finding(rule=rule, status=finding.status, word_count=0, issues=(*finding.issues, *issues))
    return Finding(rule=rule, status="review" if issues else "pass", word_count=0, issues=tuple(issues))


def _lei_consistency_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Every valid LEI in the draft must belong to a party section; the issuer states one LEI.

    An LEI that the draft gives for a person other than the parties (other_person_leis: the provider in
    charge of the placing, a custodian, a person other than the issuer) is neither compared with the party
    sections nor counted as an issuer LEI. Fails closed when no party section carries a valid LEI (see
    _no_lei_finding). Invalid codes are left to COMMON.LEI_CHECK_DIGITS so that one typo is not reported
    twice.
    """
    is_de = whitepaper.language == "de"
    valid = {
        section: tuple(code for code in codes if has_valid_check_digits(code))
        for section, codes in leis_by_section(whitepaper.sections).items()
    }
    valid = {section: codes for section, codes in valid.items() if codes}
    party_codes = {code for section in PARTY_SECTIONS for code in valid.get(section, ())}
    if not party_codes:
        msg = (
            "Keine gültige LEI in den Abschnitten issuer, offeror oder trading_platform_operator; "
            "die Übereinstimmung kann nicht geprüft werden."
            if is_de
            else "No valid LEI was found in the issuer, offeror or trading_platform_operator sections, "
            "so consistency cannot be checked."
        )
        return _no_lei_finding(rule, whitepaper, msg)
    others = {
        code
        for section, text in whitepaper.sections.items()
        for code in other_person_leis(str(text), section in PARTY_SECTIONS)
    }
    issues = []
    issuer_codes = [code for code in valid.get("issuer", ()) if code not in others]
    if len(issuer_codes) > 1:
        issues.append(
            f"Der Abschnitt 'issuer' nennt {len(issuer_codes)} verschiedene LEIs; ein Emittent hat eine LEI."
            if is_de
            else f"Section 'issuer' names {len(issuer_codes)} different LEIs; an issuer has one LEI."
        )
    for section, codes in valid.items():
        if section in PARTY_SECTIONS:
            continue
        for code in codes:
            if code not in party_codes and code not in others:
                issues.append(
                    f"LEI '{code}' im Abschnitt '{section}' erscheint in keinem Abschnitt zu den Beteiligten."
                    if is_de
                    else f"LEI '{code}' in section '{section}' appears in no party section "
                    "(issuer, offeror, trading_platform_operator)."
                )
    return Finding(rule=rule, status="review" if issues else "pass", word_count=0, issues=tuple(issues))


# The provision that bars assertions on the future value and the statement it exempts, in English and German
# (rules/future_value.py).
_FUTURE_VALUE_PROVISIONS = {
    "ANNEX_I.FUTURE_VALUE": (("Art. 6(4)", "Art. 6(5)"), ("Art. 6 Abs. 4", "Art. 6 Abs. 5")),
    "ANNEX_II.FUTURE_VALUE": (("Art. 19(3)", "Art. 19(4)"), ("Art. 19 Abs. 3", "Art. 19 Abs. 4")),
}
# Where wording sits in a section whose key no rule of the regime reads: the key itself is not quoted, since a
# JSON draft can give any key.
_OTHER_SECTION = ("in a section that no rule reads", "in einem Abschnitt, den keine Regel liest")


def _future_value_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Art. 6(4) and Art. 19(3) MiCAR: wording that may assert the future value of the crypto-asset, in every
    section and, for a document file, in the text outside the sections (the reserved metadata key
    document_text). English and German patterns run in a draft of either language; each is named by its group,
    with the places it was found, never by the matched text. Missing where no section holds text other than a
    placeholder, since then nothing was read; Pass where nothing was found."""
    is_de = whitepaper.language == "de"
    patterns = (*rule.prohibited_patterns, *rule.prohibited_patterns_de)
    known = {other.section for other in RULESETS[whitepaper.type]} | set(PARTY_SECTIONS)
    places: dict[str, list[str]] = {}
    read = False
    for key, text in whitepaper.sections.items():
        if _absent(text or "", is_de):
            continue
        read = True
        place = _place(key, is_de) if key in known else _OTHER_SECTION[1 if is_de else 0]
        for name in assertion_names(text, patterns):
            if place not in places.setdefault(name, []):
                places[name].append(place)
    if not read:
        msg = (
            "Kein Abschnitt des Entwurfs enthält Text außer Platzhaltern, daher konnte nicht nach Aussagen "
            "über den künftigen Wert gesucht werden."
            if is_de
            else "No section of the draft holds text other than a placeholder, so nothing could be searched "
            "for assertions on the future value."
        )
        return Finding(rule=rule, status="missing", word_count=0, issues=(msg,))
    # The text of a document file outside its sections adds what it holds but cannot make the draft read: a
    # file whose fields hold only their names has text there and nothing to search.
    document_text = str(whitepaper.metadata.get("document_text", ""))
    if not _absent(document_text, is_de):
        for name in assertion_names(document_text, patterns):
            if name not in places:
                places[name] = [_place(None, is_de)]
    if not places:
        return Finding(rule=rule, status="pass", word_count=0)
    (bar_en, statement_en), (bar_de, statement_de) = _FUTURE_VALUE_PROVISIONS[rule.rule_id]
    found = "; ".join(f"{name} {_listed(where, 'und' if is_de else 'and')}" for name, where in places.items())
    msg = (
        "Formulierungen, die eine Aussage über den künftigen Wert des Kryptowerts sein können; "
        f"{bar_de} MiCAR lässt außer der Erklärung nach {statement_de} keine zu: {found}. "
        "Jede im Zusammenhang prüfen."
        if is_de
        else f"Wording that may assert the future value of the crypto-asset, which {bar_en} MiCAR bars other "
        f"than the statement of {statement_en}: {found}. Check each in context."
    )
    return Finding(rule=rule, status="review", word_count=0, issues=(msg,))


def _absolute_claims_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Art. 6(2), Art. 19(2) and Art. 51(2): listed absolute claims, Review only."""
    is_de = whitepaper.language == "de"
    patterns = (*rule.prohibited_patterns, *rule.prohibited_patterns_de)
    known = {other.section for other in RULESETS[whitepaper.type]} | set(PARTY_SECTIONS)
    places: dict[str, list[str]] = {}
    read = False
    for key, text in whitepaper.sections.items():
        if _absent(text or "", is_de):
            continue
        read = True
        place = _place(key, is_de) if key in known else _OTHER_SECTION[1 if is_de else 0]
        for name in claim_names(text, patterns):
            if place not in places.setdefault(name, []):
                places[name].append(place)
    if not read:
        msg = (
            "Kein Abschnitt des Entwurfs enthält Text außer Platzhaltern, daher konnte nicht nach "
            "absoluten Behauptungen gesucht werden."
            if is_de
            else "No section of the draft holds text other than a placeholder, so nothing could be searched "
            "for absolute claims."
        )
        return Finding(rule=rule, status="missing", word_count=0, issues=(msg,))
    document_text = str(whitepaper.metadata.get("document_text", ""))
    if not _absent(document_text, is_de):
        for name in claim_names(document_text, patterns):
            if name not in places:
                places[name] = [_place(None, is_de)]
    if not places:
        return Finding(rule=rule, status="pass", word_count=0)
    found = "; ".join(f"{name} {_listed(where, 'und' if is_de else 'and')}" for name, where in places.items())
    article_en = {
        WhitepaperType.OTHER: "Art. 6(2)",
        WhitepaperType.ART: "Art. 19(2)",
        WhitepaperType.EMT: "Art. 51(2)",
    }[whitepaper.type]
    article_de = {
        WhitepaperType.OTHER: "Art. 6 Abs. 2",
        WhitepaperType.ART: "Art. 19 Abs. 2",
        WhitepaperType.EMT: "Art. 51 Abs. 2",
    }[whitepaper.type]
    msg = (
        f"Formulierungen, die die Informationen nach {article_de} MiCAR irreführend machen können: {found}. "
        "Jede im Zusammenhang prüfen."
        if is_de
        else f"Wording that can make the information misleading under {article_en} MiCAR: {found}. "
        "Check each in context."
    )
    return Finding(rule=rule, status="review", word_count=0, issues=(msg,))


# The official languages of the Union, by English and German name, as Art. 1 of Council Regulation No 1
# lists them. The template of Implementing Regulation (EU) 2024/2984 has each language of the white paper
# reported from a closed list of EU languages, which it does not spell out.
EU_LANGUAGES: tuple[tuple[str, str], ...] = (
    ("Bulgarian", "Bulgarisch"),
    ("Croatian", "Kroatisch"),
    ("Czech", "Tschechisch"),
    ("Danish", "Dänisch"),
    ("Dutch", "Niederländisch"),
    ("English", "Englisch"),
    ("Estonian", "Estnisch"),
    ("Finnish", "Finnisch"),
    ("French", "Französisch"),
    ("German", "Deutsch"),
    ("Greek", "Griechisch"),
    ("Hungarian", "Ungarisch"),
    ("Irish", "Irisch"),
    ("Italian", "Italienisch"),
    ("Latvian", "Lettisch"),
    ("Lithuanian", "Litauisch"),
    ("Maltese", "Maltesisch"),
    ("Polish", "Polnisch"),
    ("Portuguese", "Portugiesisch"),
    ("Romanian", "Rumänisch"),
    ("Slovak", "Slowakisch"),
    ("Slovenian", "Slowenisch"),
    ("Spanish", "Spanisch"),
    ("Swedish", "Schwedisch"),
)
# An English name counts as written or in capitals, so the verb "polish" is no language; "Slovene" is the
# other English name of Slovenian. A German name counts in any case, inflected or with "-sprachig"
# ("in deutscher Sprache", "englischsprachig") and with ae or oe for ä or ö ("Franzoesisch").
_ENGLISH_NAMES = [name for english, _ in EU_LANGUAGES for name in (english, english.upper())] + [
    "Slovene",
    "SLOVENE",
]
_GERMAN_NAMES = sorted(
    {
        spelling
        for _, german in EU_LANGUAGES
        for spelling in (german.lower(), german.lower().replace("ä", "ae").replace("ö", "oe"))
    }
)
_EU_LANGUAGE = re.compile(
    r"\b(?:" + "|".join(_ENGLISH_NAMES) + r")\b"
    r"|(?i:\b(?:" + "|".join(_GERMAN_NAMES) + r")(?:e|em|en|er|es|sprachig\w*)?\b)"
)


def names_eu_language(text: str) -> bool:
    """True if the text names an official language of the Union in English or German: "English", "Deutsch"."""
    return bool(_EU_LANGUAGE.search(text))


def _notification_lead_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Art. 8(5), Art. 12(2) and Art. 51(11): weekdays between notification and publication."""
    from micar_linter.notification_lead import lead_time_finding_data

    status, issues = lead_time_finding_data(whitepaper, whitepaper.language == "de")
    return Finding(rule=rule, status=status, word_count=0, issues=issues)


def _notification_date_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Passes on a calendar date, however short the section: "Date of notification: 2026-03-02"."""
    return _answer_finding(
        rule,
        whitepaper,
        has_calendar_date,
        english="No calendar date with day, month and year was found, "
        "for example 2026-03-02 or 2 March 2026.",
        german="Kein Kalenderdatum mit Tag, Monat und Jahr gefunden, etwa 2026-03-02 oder 2. März 2026.",
    )


def _language_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Passes when an official EU language is named: "Language or languages of the white paper: English"."""
    return _answer_finding(
        rule,
        whitepaper,
        names_eu_language,
        english="No official EU language was found, for example English or German.",
        german="Keine Amtssprache der EU gefunden, etwa Englisch oder Deutsch.",
    )


def _answer_finding(
    rule: Rule, whitepaper: Whitepaper, answers: Callable[[str], bool], *, english: str, german: str
) -> Finding:
    """A field answered by a value, such as a date or a language, passes on that value at any length.

    Empty and placeholder-only sections are Missing, as on the generic checks. A minimum length would hold
    a correct one-word answer at Review, and listed terms would match the template's own label.
    """
    is_de = whitepaper.language == "de"
    text = whitepaper.section(rule.section)
    absent = _absent(text, is_de)
    if absent:
        return Finding(rule=rule, status="missing", word_count=0, issues=(absent,))
    status = "pass" if answers(text) else "review"
    issues = () if status == "pass" else (german if is_de else english,)
    return Finding(rule=rule, status=status, word_count=_count_words(text), issues=issues)


CONTACT_POINT_RULE_IDS = frozenset({"ANNEX_I.A.P6", "ANNEX_III.A.P6"})

# The three items of point 6 in the order of their template fields: the English and German names in a
# finding, the search of a section and the check of the field that carries the item alone.
_CONTACT_ITEMS: tuple[tuple[str, str, Callable[[str], bool], Callable[[str], bool]], ...] = (
    ("telephone number", "Telefonnummer", has_telephone_number, partial(has_telephone_number, labelled=True)),
    ("e-mail address", "E-Mail-Adresse", has_email_address, has_email_address),
    ("number of days", "Anzahl der Tage", has_period_in_days, partial(has_period_in_days, labelled=True)),
)
_CONTACT_NOT_FOUND = (
    (
        "No telephone number was found. A number counts with its country code (+49 ...) or its area code "
        "(069 ...), or after a label such as Tel. or Phone.",
        "Keine Telefonnummer gefunden. Eine Nummer zählt mit Ländervorwahl (+49 ...) oder Ortsvorwahl "
        "(069 ...) oder nach einer Angabe wie Tel. oder Telefon.",
    ),
    ("No e-mail address was found.", "Keine E-Mail-Adresse gefunden."),
    (
        "No period in days was found, for example 5 business days.",
        "Keine Frist in Tagen gefunden, etwa 5 Werktage.",
    ),
)


def _contact_point_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Annex I and III Part A point 6: a telephone number, an e-mail address and a response time in days.

    A numbered-field draft is checked in the template fields that carry the point, each for its own item
    (contact.py). Any other draft keeps no single answers, so the rule's section is searched for all three.
    """
    is_de = whitepaper.language == "de"
    answers = _answers(whitepaper)
    numbers = CONTACT_FIELDS.get(whitepaper.type)
    if answers is not None and numbers is not None:
        return _contact_fields_finding(rule, whitepaper, answers, numbers, is_de)
    text = whitepaper.section(rule.section)
    absent = _absent(text, is_de)
    if absent:
        return Finding(rule=rule, status="missing", word_count=0, issues=(absent,))
    text = _collapse_whitespace(text)
    issues = tuple(
        german if is_de else english
        for (_, _, search, _), (english, german) in zip(_CONTACT_ITEMS, _CONTACT_NOT_FOUND, strict=True)
        if not search(text)
    )
    status = "review" if issues else "pass"
    return Finding(rule=rule, status=status, word_count=_count_words(text), issues=issues)


def _contact_fields_finding(
    rule: Rule, whitepaper: Whitepaper, answers: dict[str, str], numbers: tuple[str, ...], is_de: bool
) -> Finding:
    """Check each field for its item. Missing when no field holds an answer, counting "N/A" as one.

    The template sets no condition on these fields, so "N/A" answers none of them, with or without a reason
    after it; it goes to review rather than counting as absent, as on the other checks. English findings
    give the template's name of each field, German findings its number.
    """
    names = FIELD_NAMES[whitepaper.type]
    issues: list[str] = []
    empty = 0
    for number, (english, german, _, check) in zip(numbers, _CONTACT_ITEMS, strict=True):
        answer = str(answers.get(number, "")).strip()
        name = number if is_de else f"{number} ({names[number]})"
        if not answer or is_placeholder(answer):
            empty += 1
        if not answer:
            issue = (f"Feld {name} ist leer oder fehlt.", f"Field {name} is empty or not in the draft.")
        elif is_placeholder(answer):
            issue = (
                f"Feld {name} enthält nur einen Platzhalter wie TBD.",
                f"Field {name} holds only a placeholder such as TBD.",
            )
        elif declined(answer):
            reason_en, reason_de = REASON_NOTE if gives_reason(answer) else ("", "")
            issue = (
                f"Feld {name} ist als nicht anwendbar markiert; Nr. 6 verlangt die {german} ohne Bedingung."
                f"{reason_de}",
                f"Field {name} is marked not applicable; point 6 asks for the {english} without a condition."
                f"{reason_en}",
            )
        elif not check(answer):
            issue = (f"Feld {name} enthält keine {german}.", f"Field {name} gives no {english}.")
        else:
            continue
        issues.append(issue[0] if is_de else issue[1])
    status = "missing" if empty == len(numbers) else "review" if issues else "pass"
    words = sum(_count_words(str(answers.get(number, ""))) for number in numbers)
    return Finding(rule=rule, status=status, word_count=words, issues=tuple(issues))


# The predefined warning of the summary (Art. 6(7), 19(6) and 51(6) MiCAR, second subparagraph), as
# field 07 of Table 2, I.04 of Table 3 and I.05 of Table 4 of Implementing Regulation (EU) 2024/2984
# print it in English and German (OJ text read on 2026-10-30), one pattern per point (a) to (d) in each
# language. The summary must contain all four points; the warning does not count toward the summary's
# minimum length (#70). The patterns also take the Regulation's own openings ("the summary", "the
# crypto-asset white paper") where the template says "this".
_SUMMARY_WARNING_FIELDS = {WhitepaperType.OTHER: "07", WhitepaperType.ART: "I.04", WhitepaperType.EMT: "I.05"}
_WHITE_PAPER_EN = r"crypto[\s\u2013-]*asset white paper"
_TOKEN_EN = r"(?:crypto[\s\u2013-]*assets?|asset-referenced tokens?|e-money tokens?)"
# The German Official Journal prints "vermögenswertreferenzierten" in Art. 19(6), point (c).
_TOKEN_DE = r"(?:kryptowerts?|vermögenswerte?referenzierten token|e-geld-token)"
_SUMMARY_WARNING_EN = (
    r"(?:\bwarning\b[:.]?\s*)?\b(?:this|the) summary should be read as an introduction to the "
    rf"{_WHITE_PAPER_EN}\.?",
    rf"\b(?:the )?prospective holders? should base any decision to purchase (?:this|the|an?) {_TOKEN_EN} "
    rf"on the content of the {_WHITE_PAPER_EN} as a whole and not on the summary alone\.?",
    rf"\bthe offer to the public of (?:this|the) {_TOKEN_EN} does not constitute an offer or "
    r"solicitation to purchase financial instruments and (?:that )?any such offer or solicitation "
    r"can be made only by means of a prospectus or other offer documents pursuant to the applicable "
    r"national law\.?",
    rf"\b(?:this|the) {_WHITE_PAPER_EN} does not constitute a prospectus as referred to in regulation "
    r"\(eu\) 2017/1129(?: of the european parliament and of the council)? or any other offer "
    r"document pursuant to union or national law\.?",
)
_SUMMARY_WARNING_DE = (
    r"(?:\bwarnhinweis\b[:.]?\s*)?\b(?:diese|die) zusammenfassung ist als einführung in das "
    r"kryptowerte-whitepaper zu lesen\.?",
    r"(?:\bder potenzielle inhaber sollte jede entscheidung über den kauf|\bpotenzielle inhaber "
    rf"sollten ihre entscheidung zum kauf) (?:des|dieses) {_TOKEN_DE} auf der grundlage des inhalts "
    r"des gesamten kryptowerte-whitepapers und nicht allein auf der grundlage der zusammenfassung "
    r"treffen\.?",
    rf"\bdas öffentliche angebot (?:dieses|des) {_TOKEN_DE} stellt kein angebot und keine "
    r"aufforderung zum kauf von finanzinstrumenten dar und ein solches angebot oder eine solche "
    r"aufforderung kann nur mittels eines prospekts oder anderer (?:im geltenden nationalen recht "
    r"vorgesehener angebotsunterlagen|angebotsunterlagen gemäß den nationalen rechtsvorschriften) "
    r"erfolgen\.?",
    r"\b(?:dieses|das) kryptowerte-whitepaper stellt keinen prospekt im sinne der verordnung \(eu\) "
    r"2017/1129(?: des europäischen parlaments und des rates)? und kein anderes angebotsdokument im "
    r"sinne von unionsrecht oder nationalem recht dar\.?",
)
_SUMMARY_WARNING_POINTS = tuple(
    (re.compile(english, re.IGNORECASE), re.compile(german, re.IGNORECASE))
    for english, german in zip(_SUMMARY_WARNING_EN, _SUMMARY_WARNING_DE, strict=True)
)
# What each point says, for a finding that names the points not found.
_SUMMARY_WARNING_TAGS = (
    ("introduction", "Einführung"),
    ("decision on the whole white paper", "Entscheidung auf Grundlage des gesamten Whitepapers"),
    ("no offer of financial instruments", "kein Angebot von Finanzinstrumenten"),
    ("no prospectus", "kein Prospekt"),
)
_SUMMARY_WARNING = re.compile("|".join((*_SUMMARY_WARNING_EN, *_SUMMARY_WARNING_DE)), re.IGNORECASE)
_SUMMARY_ARTICLES = {
    WhitepaperType.OTHER: ("Art. 6(7)", "Art. 6 Abs. 7"),
    WhitepaperType.ART: ("Art. 19(6)", "Art. 19 Abs. 6"),
    WhitepaperType.EMT: ("Art. 51(6)", "Art. 51 Abs. 6"),
}
# Art. 19(6) and Art. 51(6) MiCAR, third subparagraph: the summary states that holders have a right of
# redemption at any time (e-money token: and at par value), and the conditions for redemption. Field
# I.06 of Table 3 and I.07 of Table 4 print the statement as predefined text ("The holders of
# asset-referenced tokens have a right of redemption at any time"; "The holders of this e-money token
# have a right of redemption at any time and at par value."; in German "haben jederzeit ein Recht auf
# Rücktausch" and "... zum Nennwert"). The check reads a sentence that names redemption together with
# "at any time" or "at all times" ("jederzeit"), and for an e-money token par value anywhere in the text
# read. The conditions for redemption are not checked.
_SUMMARY_REDEMPTION_FIELDS = {WhitepaperType.ART: "I.06", WhitepaperType.EMT: "I.07"}
_REDEEM = r"(?:\bredemption\w*|\bredeem\w*|rücktausch\w*)"
_ANY_TIME = r"(?:\bat (?:any|all) times?\b|\bjederzeit\b)"
_REDEMPTION_AT_ANY_TIME = re.compile(
    rf"{_REDEEM}[^.;!?]{{0,80}}?{_ANY_TIME}|{_ANY_TIME}[^.;!?]{{0,80}}?{_REDEEM}", re.IGNORECASE
)
_SUMMARY_PAR_VALUE = re.compile(r"\bpar[\s-]*value\b|\bat par\b|\bzum nennwert\b|\bnennwert\b", re.IGNORECASE)


def _summary_field(whitepaper: Whitepaper, number: str, text: str, is_de: bool) -> tuple[str, str | None]:
    """The text a summary statement is read from, and why it counts as absent when its field is empty.

    A draft that keeps no single answers is read as a whole: the section text and None. A numbered-field draft
    is read by the field that carries the statement: its answer and None, or an empty text and the reason
    (the field is empty or not in the draft, or holds only a placeholder such as TBD).
    """
    answers = _answers(whitepaper)
    if answers is None:
        return text, None
    answer = _collapse_whitespace(str(answers.get(number, "")))
    name = number if is_de else f"{number} ({FIELD_NAMES[whitepaper.type][number]})"
    if not answer:
        reason = f"Feld {name} ist leer oder fehlt" if is_de else f"field {name} is empty or not in the draft"
        return "", reason
    if is_placeholder(answer):
        reason = (
            f"Feld {name} enthält nur einen Platzhalter wie TBD"
            if is_de
            else f"field {name} holds only a placeholder such as TBD"
        )
        return "", reason
    return answer, None


def _summary_statement_issues(whitepaper: Whitepaper, text: str, is_de: bool) -> list[str]:
    """The warning of Art. 6(7), 19(6) and 51(6) MiCAR, second subparagraph, points (a) to (d), and for an
    asset-referenced or e-money token the redemption statement of the third subparagraph.

    Each point counts in the template's English or German wording, whatever the draft's language. A
    numbered-field draft is read by its fields (07, I.04 or I.05 for the warning; I.06 or I.07 for the
    redemption statement); any other draft by its section text. The issues send the finding to review,
    never to missing.
    """
    article_en, article_de = _SUMMARY_ARTICLES[whitepaper.type]
    issues: list[str] = []
    warning_text, absent = _summary_field(whitepaper, _SUMMARY_WARNING_FIELDS[whitepaper.type], text, is_de)
    if absent:
        issues.append(
            f"Warnhinweis nach {article_de} Unterabs. 2 MiCAR nicht gefunden: {absent}."
            if is_de
            else f"Warning of {article_en} MiCAR, second subparagraph, not found: {absent}."
        )
    else:
        points_found = zip("abcd", _SUMMARY_WARNING_POINTS, _SUMMARY_WARNING_TAGS, strict=True)
        missing = [
            (letter, tags)
            for letter, (english, german), tags in points_found
            if not english.search(warning_text) and not german.search(warning_text)
        ]
        if missing:
            if is_de:
                points = "; ".join(f"Buchst. {letter} {german}" for letter, (_, german) in missing)
                issues.append(
                    f"Warnhinweis nach {article_de} Unterabs. 2 MiCAR nicht im Wortlaut der Vorlage "
                    f"gefunden: {points}."
                )
            else:
                points = "; ".join(f"point ({letter}) {english}" for letter, (english, _) in missing)
                issues.append(
                    f"Warning of {article_en} MiCAR, second subparagraph, not found in the template's "
                    f"wording: {points}."
                )

    number = _SUMMARY_REDEMPTION_FIELDS.get(whitepaper.type)
    if number is None:
        return issues
    emt = whitepaper.type is WhitepaperType.EMT
    statement_en = "Right of redemption at any time" + (" and at par value" if emt else "")
    statement_de = "Jederzeitiges Recht auf Rücktausch" + (" zum Nennwert" if emt else "")
    heading = (
        f"{statement_de} ({article_de} Unterabs. 3 MiCAR) nicht gefunden"
        if is_de
        else f"{statement_en} ({article_en}, third subparagraph, MiCAR) not found"
    )
    redemption_text, absent = _summary_field(whitepaper, number, text, is_de)
    if absent:
        issues.append(f"{heading}: {absent}.")
    elif not _REDEMPTION_AT_ANY_TIME.search(redemption_text):
        issues.append(
            f"{heading}: kein Satz nennt den Rücktausch zusammen mit „jederzeit“."
            if is_de
            else f"{heading}: no sentence names redemption together with 'at any time'."
        )
    elif emt and not _SUMMARY_PAR_VALUE.search(redemption_text):
        issues.append(
            f"{heading}: der Nennwert wird nicht genannt." if is_de else f"{heading}: par value is not named."
        )
    return issues


def _summary_words(text: str, whitepaper: Whitepaper) -> int:
    """The words of the summary that count toward its minimum: all but the predefined warning.

    A numbered-field draft leaves out the line of the warning field, its label included. In any draft the
    warning's sentences are left out where they appear in the template's English or German wording; a warning
    worded otherwise still counts.
    """
    answers = _answers(whitepaper)
    number = _SUMMARY_WARNING_FIELDS.get(whitepaper.type)
    if answers is not None and number:
        answer = str(answers.get(number, "")).strip()
        # A field that occurs twice gives its answers one per line (numbered_fields.field_answers).
        for part in (answer,) if answer in text else answer.split("\n"):
            index = text.find(part) if part else -1
            if index >= 0:
                start = text.rfind("\n", 0, index) + 1
                text = text[:start] + text[index + len(part) :]
    return _count_words(_SUMMARY_WARNING.sub(" ", _collapse_whitespace(text)))


# The template rules (rules/templates.py). A numbered-field draft carries the answer and the label of every
# field (metadata keys numbered_fields and numbered_field_labels); any other draft keeps none.
#
# The rules that read nothing but template fields: the point rules built from POINTS (not the two contact
# rules, which search their section in any draft) and the template rules other than
# ITS.NOTIFICATION_DATE_FORMAT, which reads the notification_date section of any other draft.
# On such a draft they do not run and give no finding; the report carries one note instead (owner decision
# of 2026-11-10, ADR 0005).
FIELD_TEMPLATE_RULE_IDS = frozenset(
    {
        "ITS.PREDEFINED_TEXT",
        "ITS.FIELD_FORMATS",
        "ITS.CODE_LISTS",
        "RTS.SUSTAINABILITY_INDICATORS",
        "RTS.CLASSIFICATION_DATA",
        "ITS.CROSS_FIELD_CONSISTENCY",
        "ITS.TAG_TEXT_CONSISTENCY",
    }
)
FIELD_ONLY_RULE_IDS = POINT_RULE_IDS | FIELD_TEMPLATE_RULE_IDS
_NOT_RUN_NOTE = (
    "Field-level checks of the templates of Implementing Regulation (EU) 2024/2984 and Delegated "
    "Regulations (EU) 2025/421 and 2025/422 run only on drafts in the numbered-field layout (XHTML). "
    "{reason}, so {points} and {templates} did not run. They are left out of this report "
    "and count neither as passed nor as open; check the white paper in the numbered-field layout to run "
    "them.",
    "Die Prüfungen auf Feldebene nach den Vorlagen der Durchführungsverordnung (EU) 2024/2984 und der "
    "Delegierten Verordnungen (EU) 2025/421 und 2025/422 laufen nur bei Entwürfen im Layout mit nummerierten "
    "Feldern (XHTML). {reason}, daher liefen {points} und {templates} nicht. Sie "
    "fehlen in diesem Bericht und zählen weder als bestanden noch als offen; prüfen Sie das Whitepaper im "
    "Layout mit nummerierten Feldern, um sie auszuführen.",
)


# Why the field-level checks did not run: the draft has no field numbers, or it is a PDF that prints them
# and whose sections, but not its single answers, were read by them (pdf_fields.py).
_NO_FIELD_NUMBERS = ("This draft has no field numbers", "Dieser Entwurf hat keine Feldnummern")
_PRINTED_FIELD_NUMBERS = (
    "This draft prints field numbers, but no table cells that keep one field's answer apart from the next",
    "Dieser Entwurf druckt Feldnummern, aber keine Tabellenzellen, die die Antwort eines Feldes von der des "
    "nächsten trennen",
)


def has_field_numbers(whitepaper: Whitepaper) -> bool:
    """Whether the draft carries the numbered fields of the template (the XHTML loader sets them, and so
    does the DOCX loader where table cells keep each answer; a PDF, and a Word draft whose numbers are not
    in such cells, keep no single answers)."""
    return _numbered(whitepaper) is not None


def runs_on(rule: Rule, whitepaper: Whitepaper) -> bool:
    """Whether the rule runs on the draft: every rule but the field-only ones, and those on a numbered-field
    draft; MARKETING.CONSISTENCY only on a marketing communication given with its white paper, and
    EXPLANATION.WHITE_PAPER_CONSISTENCY only on an explanation given with its white paper."""
    if rule.rule_id in {"MARKETING.CONSISTENCY", "MARKETING.PUBLICATION_TIMING"}:
        return isinstance(whitepaper.metadata.get("reference_text"), str)
    if rule.rule_id == "EXPLANATION.WHITE_PAPER_CONSISTENCY":
        return isinstance(whitepaper.metadata.get("reference_whitepaper"), dict)
    return rule.rule_id not in FIELD_ONLY_RULE_IDS or has_field_numbers(whitepaper)


def field_rules_not_run(rules: tuple[Rule, ...], whitepaper: Whitepaper) -> tuple[Rule, ...]:
    """The field-only rules among ``rules`` that do not run on a draft without field numbers."""
    return tuple(rule for rule in rules if not runs_on(rule, whitepaper))


def not_run_note(not_run: tuple[Rule, ...], is_de: bool, printed: bool = False) -> str:
    """The one report note that names how many point and template checks did not run, and why: printed is
    whether the draft is a PDF or a Word file whose sections were read by the field numbers it prints."""
    reason = (_PRINTED_FIELD_NUMBERS if printed else _NO_FIELD_NUMBERS)[is_de]
    points = sum(rule.rule_id in POINT_RULE_IDS for rule in not_run)
    templates = len(not_run) - points
    if is_de:
        return _NOT_RUN_NOTE[1].format(
            reason=reason,
            points=f"{points} {'Prüfung' if points == 1 else 'Prüfungen'} von Anhangspunkten",
            templates=f"{templates} {'Vorlagenprüfung' if templates == 1 else 'Vorlagenprüfungen'}",
        )
    return _NOT_RUN_NOTE[0].format(
        reason=reason,
        points=f"{points} point {'check' if points == 1 else 'checks'}",
        templates=f"{templates} template {'check' if templates == 1 else 'checks'}",
    )


def _answers(whitepaper: Whitepaper) -> dict[str, str] | None:
    """The answers of a numbered-field draft, or None for a draft without field numbers. Of a field printed in
    several rows, the rows that say only "N/A" are left out where another answers (without_declined_lines),
    and a field that says only "N/A" or "Unknown" under its sub-headings reads as that mark
    (without_sub_headings); _tag_text_finding reads all text, as each row and cell can carry a tagged fact."""
    answers = whitepaper.metadata.get("numbered_fields")
    if not isinstance(answers, dict):
        return None
    marks = {number: without_sub_headings(str(text)) for number, text in answers.items()}
    return {
        number: without_declined_lines(answer) if "\n" in answer else answer
        for number, answer in marks.items()
    }


def _numbered(whitepaper: Whitepaper) -> tuple[dict[str, str], dict[str, str]] | None:
    """The answers (_answers) and labels of a numbered-field draft, or None for a draft without field
    numbers."""
    answers = _answers(whitepaper)
    if answers is None:
        return None
    labels = whitepaper.metadata.get("numbered_field_labels")
    return answers, labels if isinstance(labels, dict) else {}


def _fields(whitepaper: Whitepaper) -> tuple[dict[str, str], dict[str, str]]:
    """The answers and labels of the numbered-field draft a field-only rule runs on (Linter._apply refuses
    any other draft)."""
    numbered = _numbered(whitepaper)
    if numbered is None:
        raise ValueError("a field-only rule ran on a draft without field numbers")
    return numbered


def _tagged(whitepaper: Whitepaper, answers: dict[str, str]) -> dict[str, str]:
    """The values that the Inline XBRL facts of a numbered-field draft report for its typed fields, which the
    format checks read in place of the answers (tag_text.tagged_values, owner decision of 2026-12-16); none
    where the loader read no facts."""
    facts = whitepaper.metadata.get("tagged_facts")
    return tagged_values(facts, answers, whitepaper.type) if isinstance(facts, tuple) else {}


def _notification_date_format_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Field 01 of Table 2 (I.01 of Tables 3 and 4) holds exactly a date written YYYY-MM-DD, read from its
    Inline XBRL fact where one reports it. A draft without field numbers passes once its notification_date
    section holds a date in that form."""
    is_de = whitepaper.language == "de"
    numbered = _numbered(whitepaper)
    if numbered is None:
        text = whitepaper.section(rule.section)
        if absent := _absent(text, is_de):
            return Finding(rule=rule, status="missing", word_count=0, issues=(absent,))
        if iso_dates_in(text):
            return Finding(rule=rule, status="pass", word_count=_count_words(text))
        msg = (
            "Der Abschnitt enthält kein gültiges Datum in der Form JJJJ-MM-TT, die die Vorlage der "
            "Durchführungsverordnung (EU) 2024/2984 für das Datum der Mitteilung verlangt (etwa 2026-03-02)."
            if is_de
            else "The section holds no valid date written YYYY-MM-DD, the form the template of Implementing "
            "Regulation (EU) 2024/2984 requires for the date of notification (for example 2026-03-02)."
        )
        return Finding(rule=rule, status="review", word_count=_count_words(text), issues=(msg,))
    answers, _ = numbered
    number = NOTIFICATION_DATE_FIELDS[whitepaper.type]
    answer = without_type_prefix(strip_name(str(answers.get(number, "")), NOTIFICATION_DATE_NAMES))
    name = number if is_de else f"{number} (Date of notification)"
    tagged = _tagged(whitepaper, answers).get(number)
    if not answer.strip() or is_placeholder(answer):
        msg = (
            f"Feld {name} ist leer, fehlt oder enthält nur einen Platzhalter."
            if is_de
            else f"Field {name} is empty, not in the draft or holds only a placeholder."
        )
        return Finding(rule=rule, status="missing", word_count=0, issues=(msg,))
    if is_iso_date(answer if tagged is None else tagged):
        return Finding(rule=rule, status="pass", word_count=_count_words(answer))
    note = "" if tagged is None else TAGGED_VALUE_NOTE[1 if is_de else 0]
    msg = (
        f"Feld {name} enthält nicht genau ein gültiges Datum in der Form JJJJ-MM-TT (etwa 2026-03-02).{note}"
        if is_de
        else f"Field {name} does not hold exactly one valid date written YYYY-MM-DD (for example "
        f"2026-03-02).{note}"
    )
    return Finding(rule=rule, status="review", word_count=_count_words(answer), issues=(msg,))


def _predefined_text_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """The predefined texts of the regime's table in the template's English or German wording
    (template_checks.py). Missing when none of their fields holds an answer."""
    answers, labels = _fields(whitepaper)
    issues, answered = predefined_text_issues(answers, labels, whitepaper.type, whitepaper.language == "de")
    status = "missing" if not answered else "review" if issues else "pass"
    return Finding(rule=rule, status=status, word_count=0, issues=tuple(issues))


def _field_types_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """The typed fields of the regime's table: data formats (ITS.FIELD_FORMATS) or code lists
    (ITS.CODE_LISTS), each read from its Inline XBRL facts where they report it. Missing when the draft
    carries none of them under its number and template name."""
    answers, labels = _fields(whitepaper)
    is_de = whitepaper.language == "de"
    code_lists = rule.rule_id == "ITS.CODE_LISTS"
    issues, present = field_type_issues(
        answers, labels, whitepaper.type, is_de, code_lists=code_lists, tagged=_tagged(whitepaper, answers)
    )
    if not present:
        what = ("Codelisten", "code lists") if code_lists else ("Datentypen", "data types")
        msg = (
            f"Kein Feld mit einem der {what[0]} der Vorlage wurde unter seiner Nummer und seinem Namen in "
            "der Vorlage gefunden."
            if is_de
            else f"No field with one of the template's {what[1]} was found under its number and template "
            "name."
        )
        return Finding(rule=rule, status="missing", word_count=0, issues=(msg,))
    return Finding(rule=rule, status="review" if issues else "pass", word_count=0, issues=tuple(issues))


def _sustainability_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Fields S.1 to S.36 of Delegated Regulation (EU) 2025/422 (template_checks.py), each value read from its
    Inline XBRL facts where they report it. Missing when none of S.1 to S.9 holds an answer."""
    answers, _ = _fields(whitepaper)
    is_de = whitepaper.language == "de"
    issues, answered = sustainability_issues(answers, is_de, _tagged(whitepaper, answers))
    status = "missing" if not answered else "review" if issues else "pass"
    return Finding(rule=rule, status=status, word_count=0, issues=tuple(issues))


def _cross_field_consistency_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Cross-field and MiCAR statutory timeline checks across numbered fields (consistency.py)."""
    answers, _ = _fields(whitepaper)
    status, issues = cross_field_issues(
        answers, whitepaper.type, whitepaper.language == "de", check_lead=False
    )
    return Finding(rule=rule, status=status, word_count=0, issues=issues)


def _classification_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """The register data of Delegated Regulation (EU) 2025/421 in the fields of the regime's table
    (classification_data.py): presence and the conditions of Art. 2 and 3; formats and codes are left to
    ITS.FIELD_FORMATS and ITS.CODE_LISTS. Whether admission to trading is sought is read from the offer
    field's answer and its Inline XBRL fact."""
    answers, labels = _fields(whitepaper)
    status, issues = classification_issues(
        answers, labels, whitepaper.type, whitepaper.language == "de", _tagged(whitepaper, answers)
    )
    return Finding(rule=rule, status=status, word_count=0, issues=issues)


def _tag_text_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """The tagged facts of an Inline XBRL draft against the field answers a reader sees (tag_text.py,
    ADR 0015). Missing where the loader read no facts: a saved viewer page, a file that is no well-formed
    XML, or none of the regime's table."""
    _, labels = _fields(whitepaper)
    # Every row of a field, also those without an answer: a tagged "N/A" stands where the reader sees it.
    answers = whitepaper.metadata["numbered_fields"]
    is_de = whitepaper.language == "de"
    facts = whitepaper.metadata.get("tagged_facts")
    if not isinstance(facts, tuple):
        if whitepaper.metadata.get("script_packed_source"):
            msg = (
                "Der Entwurf ist eine gespeicherte Seite eines iXBRL-Viewers; ihre Darstellung ist nicht das "
                "XHTML-Dokument, daher wurden keine Tags gelesen. Prüfen Sie die XHTML-Datei selbst."
                if is_de
                else "The draft is a saved iXBRL viewer page; its rendering is not the XHTML document, so no "
                "tags were read. Check the XHTML file itself."
            )
        else:
            msg = (
                "Die Tags der Datei konnten nicht gelesen werden; COMMON.IXBRL_TAGGING nennt den Grund."
                if is_de
                else "The tags of the file could not be read; COMMON.IXBRL_TAGGING names the reason."
            )
        return Finding(rule=rule, status="missing", word_count=0, issues=(msg,))
    visible = str(whitepaper.metadata.get("shown_text") or whitepaper.metadata.get("document_text") or "")
    status, issues = tag_text_issues(facts, answers, labels, whitepaper.type, is_de, visible)
    return Finding(rule=rule, status=status, word_count=0, issues=issues)


TEMPLATE_RULE_CHECKS: dict[str, Callable[[Rule, Whitepaper], Finding]] = {
    "ITS.NOTIFICATION_DATE_FORMAT": _notification_date_format_finding,
    "ITS.PREDEFINED_TEXT": _predefined_text_finding,
    "ITS.FIELD_FORMATS": _field_types_finding,
    "ITS.CODE_LISTS": _field_types_finding,
    "RTS.SUSTAINABILITY_INDICATORS": _sustainability_finding,
    "RTS.CLASSIFICATION_DATA": _classification_finding,
    "ITS.CROSS_FIELD_CONSISTENCY": _cross_field_consistency_finding,
    "ITS.TAG_TEXT_CONSISTENCY": _tag_text_finding,
}


def _point_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """A point rule (rules/points.py): the template fields that carry the Annex point, under the template's
    conditions (point_fields.py). It runs only on a numbered-field draft (runs_on)."""
    point = POINTS_BY_RULE[rule.rule_id]
    answers, labels = _fields(whitepaper)
    regime = ANNEX_REGIMES[point.annex]
    status, issues, words = point_issues(point, answers, regime, whitepaper.language == "de", labels)
    return Finding(rule=rule, status=status, word_count=words, issues=issues)


# Marketing communications under Art. 7 MiCAR (rules/marketing.py, marketing_checks.py, ADR 0009). The loader
# puts the whole text a reader sees into the section marketing_communication; the title is the document's
# title.


def _marketing_text(rule: Rule, whitepaper: Whitepaper) -> tuple[str, int, str | None]:
    """The communication's text, its word count and the issue that makes the finding Missing, if any."""
    text = whitepaper.section(rule.section)
    return text, _count_words(text), _absent(text, whitepaper.language == "de")


def _marketing_point(whitepaper: Whitepaper, letter: str) -> tuple[str, str]:
    """English and German citation of Art. 7(1), Art. 29(1) or Art. 53(1), point ``letter``."""
    article = {
        WhitepaperType.OTHER: "7",
        WhitepaperType.ART: "29",
        WhitepaperType.EMT: "53",
    }[whitepaper.type]
    return f"Art. {article}(1)({letter})", f"Art. {article} Abs. 1 Buchst. {letter}"


def _marketing_identifiable_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    text, words, absent = _marketing_text(rule, whitepaper)
    if absent:
        return Finding(rule=rule, status="missing", word_count=0, issues=(absent,))
    if marketing_checks.has_marketing_label(whitepaper.title, text):
        return Finding(rule=rule, status="pass", word_count=words)
    opening = marketing_checks.OPENING_WORDS
    point_en, point_de = _marketing_point(whitepaper, "a")
    msg = (
        f"Weder der Titel noch die ersten {opening} Wörter bezeichnen die Mitteilung als Werbung, etwa als "
        f"„Marketingmitteilung“ oder „Werbung“. Nach {point_de} MiCAR muss sie eindeutig als "
        "solche "
        "erkennbar sein; die Aufmachung prüfen."
        if whitepaper.language == "de"
        else f"Neither the title nor the first {opening} words label the text as marketing, for example as a "
        f"\"marketing communication\" or an \"advertisement\". {point_en} MiCAR requires the communication "
        "to be "
        "clearly identifiable as such; check its presentation."
    )
    return Finding(rule=rule, status="review", word_count=words, issues=(msg,))


def _marketing_claims_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Art. 7(1)(b): the listed claims, English and German patterns in a draft of either language, each named
    by its group, never by the matched text."""
    text, words, absent = _marketing_text(rule, whitepaper)
    if absent:
        return Finding(rule=rule, status="missing", word_count=0, issues=(absent,))
    collapsed = _collapse_whitespace(_SOFT_BREAK.sub("", text).translate(_UNICODE_HYPHENS))
    names: list[str] = []
    for pattern in (*rule.prohibited_patterns, *rule.prohibited_patterns_de):
        found = re.search(pattern, collapsed, re.IGNORECASE)
        if found:
            for name, value in found.groupdict().items():
                label = name.replace("_", " ")
                if value is not None and label not in names:
                    names.append(label)
    if not names:
        return Finding(rule=rule, status="pass", word_count=words)
    is_de = whitepaper.language == "de"
    point_en, point_de = _marketing_point(whitepaper, "b")
    msg = (
        "Formulierungen, die die Informationen unredlich, uneindeutig oder irreführend machen können "
        f"({point_de} MiCAR): {_listed(names, 'und')}. Jede im Zusammenhang prüfen."
        if is_de
        else "Wording that can make the information unfair, unclear or misleading "
        f"({point_en} MiCAR): "
        f"{_listed(names, 'and')}. Check each in context."
    )
    return Finding(rule=rule, status="review", word_count=words, issues=(msg,))


_VALUE_KINDS = {
    "lei": ("LEI", "LEI"),
    "identifier": ("token identifier", "Token-Kennung"),
    "token_name": ("token name", "Token-Name"),
    "ticker": ("ticker", "Kürzel"),
    "party": ("party name", "Name der Partei"),
    "email": ("e-mail address", "E-Mail-Adresse"),
    "website": ("web address", "Webadresse"),
    "telephone": ("telephone number", "Telefonnummer"),
    "date": ("date", "Datum"),
    "percentage": ("percentage", "Prozentsatz"),
    "amount": ("amount", "Betrag"),
}
# The values a consistency finding names; the rest are counted.
_MAX_NAMED_VALUES = 10


def _values_missing_from_reference(text: str, reference: str) -> list[tuple[str, str]]:
    """The values of the communication that the white paper does not contain, as (kind, value as shown)."""
    upper, lower = reference.upper(), reference.lower()
    missing: list[tuple[str, str]] = []
    missing += [("lei", code) for code in marketing_checks.valid_leis(text) if code not in upper]
    missing += [
        ("identifier", code) for code in marketing_checks.token_identifiers(text) if code not in upper
    ]
    missing += [
        ("email", address) for address in marketing_checks.email_addresses(text) if address not in lower
    ]
    missing += [("website", host) for host in marketing_checks.web_hosts(text) if host not in lower]
    phones = set(marketing_checks.phone_numbers(reference))
    missing += [
        ("telephone", number) for number in marketing_checks.phone_numbers(text) if number not in phones
    ]
    dates = set(calendar_dates_in(reference))
    missing += [("date", day.isoformat()) for day in calendar_dates_in(text) if day not in dates]
    percentages = set(marketing_checks.percentages(reference))
    missing += [
        ("percentage", marketing_checks.format_percentage(value))
        for value in marketing_checks.percentages(text)
        if value not in percentages
    ]
    amounts = set(marketing_checks.amounts(reference))
    missing += [
        ("amount", marketing_checks.format_amount(currency, value))
        for currency, value in marketing_checks.amounts(text)
        if (currency, value) not in amounts
    ]
    missing += [
        ("token_name", name)
        for name in marketing_checks.labelled_token_names(text)
        if name.lower() not in lower
    ]
    missing += [
        ("ticker", ticker) for ticker in marketing_checks.labelled_tickers(text) if ticker not in upper
    ]
    missing += [
        ("party", name) for name in marketing_checks.labelled_party_names(text) if name.lower() not in lower
    ]
    return missing


def _marketing_consistency_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Art. 7(1)(c), Art. 29(1)(c) and Art. 53(1)(c): each identifier, labelled token name, ticker and party
    name, e-mail address, web host, international telephone number, date, percentage and amount of the
    communication must be found in the white paper given with it (runs_on)."""
    text, words, absent = _marketing_text(rule, whitepaper)
    if absent:
        return Finding(rule=rule, status="missing", word_count=0, issues=(absent,))
    missing = _values_missing_from_reference(text, whitepaper.metadata["reference_text"])
    if not missing:
        return Finding(rule=rule, status="pass", word_count=words)
    is_de = whitepaper.language == "de"
    shown = [
        f"{_VALUE_KINDS[kind][1 if is_de else 0]} {value}" for kind, value in missing[:_MAX_NAMED_VALUES]
    ]
    more = len(missing) - len(shown)
    if more:
        shown.append(f"{more} weitere" if is_de else f"{more} more")
    listed = "; ".join(shown)
    point_en = {
        WhitepaperType.OTHER: "Art. 7(1)(c)",
        WhitepaperType.ART: "Art. 29(1)(c)",
        WhitepaperType.EMT: "Art. 53(1)(c)",
    }[whitepaper.type]
    point_de = {
        WhitepaperType.OTHER: "Art. 7 Abs. 1 Buchst. c",
        WhitepaperType.ART: "Art. 29 Abs. 1 Buchst. c",
        WhitepaperType.EMT: "Art. 53 Abs. 1 Buchst. c",
    }[whitepaper.type]
    msg = (
        f"Das Kryptowerte-Whitepaper enthält diese Angaben der Marketingmitteilung nicht: {listed}. Nach "
        f"{point_de} MiCAR müssen die Informationen mit denen im Kryptowerte-Whitepaper übereinstimmen; "
        "jede Angabe prüfen."
        if is_de
        else f"The white paper does not contain these values of the marketing communication: {listed}. "
        f"{point_en} MiCAR requires the information to be consistent with the white paper; check each value."
    )
    return Finding(rule=rule, status="review", word_count=words, issues=(msg,))


def _marketing_reference_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Art. 7(1)(d): the statement that a white paper has been published, a website, a telephone number and an
    e-mail address."""
    text, words, absent = _marketing_text(rule, whitepaper)
    if absent:
        return Finding(rule=rule, status="missing", word_count=0, issues=(absent,))
    is_de = whitepaper.language == "de"
    items = (
        (marketing_checks.states_white_paper_published(text), "ein Hinweis, dass ein Kryptowerte-Whitepaper "
         "veröffentlicht wurde", "a statement that a crypto-asset white paper has been published"),
        (bool(marketing_checks.web_hosts(text)), "eine Website-Adresse", "a website address"),
        (has_telephone_number(text), "eine Telefonnummer", "a telephone number"),
        (has_email_address(text), "eine E-Mail-Adresse", "an e-mail address"),
    )
    absent_items = [de if is_de else en for found, de, en in items if not found]
    if not absent_items:
        return Finding(rule=rule, status="pass", word_count=words)
    point_en, point_de = _marketing_point(whitepaper, "d")
    if whitepaper.type is WhitepaperType.OTHER:
        website_de = (
            "die Adresse der Website des Anbieters, der Person, die die Zulassung zum Handel beantragt, "
            "oder des Betreibers der Handelsplattform"
        )
        website_en = (
            "the address of the website of the offeror, the person seeking admission to trading or the "
            "operator of the trading platform"
        )
    else:
        website_de = "die Adresse der Website des Emittenten"
        website_en = "the address of the website of the issuer"
    msg = (
        f"Nicht gefunden: {_listed(absent_items, 'und')}. {point_de} MiCAR verlangt den Hinweis, "
        "dass ein Kryptowerte-Whitepaper veröffentlicht wurde, "
        f"{website_de} sowie eine Telefonnummer und eine E-Mail-Adresse."
        if is_de
        else f"Not found: {_listed(absent_items, 'and')}. {point_en} MiCAR asks for a statement that a "
        "crypto-asset white paper has been published, "
        f"{website_en}, and a telephone number and an e-mail address."
    )
    return Finding(rule=rule, status="review", word_count=words, issues=(msg,))


# Art. 7(1)(e), second subparagraph: the person before the responsibility clause.
_MARKETING_RESPONSIBLE_PERSON_EN = re.compile(
    r"\b(?:offeror|person seeking admission to trading|operator of the trading platform) "
    + re.escape(RESPONSIBILITY_CLAUSE_EN)
)
_MARKETING_RESPONSIBLE_PERSON_DE = re.compile(
    r"\b(?:anbieter des kryptowerts|person, die die zulassung (?:des kryptowerts )?zum handel beantragt,?"
    r"|betreiber der handelsplattform(?: des kryptowerts)?) " + re.escape(RESPONSIBILITY_CLAUSE_DE)
)


def _marketing_statement_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Art. 7(1)(e): the statement word for word, in English for an English draft and German for a German
    one, with the offeror, the person seeking admission to trading or the operator of the trading platform
    named."""
    text, words, absent = _marketing_text(rule, whitepaper)
    if absent:
        return Finding(rule=rule, status="missing", word_count=0, issues=(absent,))
    is_de = whitepaper.language == "de"
    # Same reading as ANNEX_I.NOT_APPROVED_STATEMENT: soft hyphens, Unicode hyphens, collapsed whitespace.
    normalized = marketing_checks.plain_statement_text(text)
    first, clause = (NOT_REVIEWED_STATEMENT_DE, RESPONSIBILITY_CLAUSE_DE) if is_de else (
        NOT_REVIEWED_STATEMENT_EN,
        RESPONSIBILITY_CLAUSE_EN,
    )
    person = _MARKETING_RESPONSIBLE_PERSON_DE if is_de else _MARKETING_RESPONSIBLE_PERSON_EN
    issues: list[str] = []
    if first not in normalized:
        issues.append(
            "Der erste Satz der Erklärung nach Art. 7 Abs. 1 Buchst. e MiCAR steht nicht im Wortlaut im Text."
            if is_de
            else "The first sentence of the Art. 7(1)(e) MiCAR statement is not in the text word for word."
        )
    if clause not in normalized:
        issues.append(
            "Der zweite Satz der Erklärung („… trägt die alleinige Verantwortung für den Inhalt dieser "
            "Kryptowert-Marketingmitteilung.“) steht nicht im Wortlaut im Text."
            if is_de
            else "The second sentence of the statement (\"... of the crypto-asset is solely responsible for "
            "the "
            "content of this crypto-asset marketing communication.\") is not in the text word for word."
        )
    elif not person.search(normalized):
        issues.append(
            "Nach Art. 7 Abs. 1 MiCAR steht vor „trägt die alleinige Verantwortung“ der Anbieter des "
            "Kryptowerts "
            "oder nach Unterabsatz 2 die Person, die die Zulassung zum Handel beantragt, oder der Betreiber "
            "der "
            "Handelsplattform; in dieser Erklärung stehen dort andere Worte."
            if is_de
            else "Art. 7(1) MiCAR puts the offeror, or under its second subparagraph the person seeking "
            "admission to "
            "trading or the operator of the trading platform, directly before \"of the crypto-asset is "
            "solely "
            "responsible\"; in this statement other words stand there."
        )
    return Finding(rule=rule, status="review" if issues else "pass", word_count=words, issues=tuple(issues))


def _marketing_redemption_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Art. 29(2) and Art. 53(2): a right of redemption at any time; for an EMT, also at par value."""
    text, words, absent = _marketing_text(rule, whitepaper)
    if absent:
        return Finding(rule=rule, status="missing", word_count=0, issues=(absent,))
    par = whitepaper.type is WhitepaperType.EMT
    if marketing_checks.states_redemption(text, par_value=par):
        return Finding(rule=rule, status="pass", word_count=words)
    is_de = whitepaper.language == "de"
    if par:
        msg = (
            "Kein Hinweis, dass Inhaber jederzeit ein Recht auf Rücktausch zum Nennwert haben. "
            "Art. 53 Abs. 2 MiCAR verlangt diese Angabe klar und eindeutig."
            if is_de
            else "No statement that holders have a right of redemption at any time and at par value. "
            "Art. 53(2) MiCAR asks for that statement clearly and unambiguously."
        )
    else:
        msg = (
            "Kein Hinweis, dass Inhaber jederzeit ein Recht auf Rücktausch beim Emittenten haben. Art. 29 "
            "Abs. 2 MiCAR verlangt diese Angabe klar und eindeutig."
            if is_de
            else "No statement that holders have a right of redemption against the issuer at any time. "
            "Art. 29(2) MiCAR asks for that statement clearly and unambiguously."
        )
    return Finding(rule=rule, status="review", word_count=words, issues=(msg,))


def _marketing_timing_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Art. 7(2), Art. 29(6) and Art. 53(6): no dissemination before the white paper is published."""
    from datetime import date

    from micar_linter.template_checks import calendar_dates_in

    text, words, absent = _marketing_text(rule, whitepaper)
    if absent:
        return Finding(rule=rule, status="missing", word_count=0, issues=(absent,))
    is_de = whitepaper.language == "de"
    published = [
        date.fromisoformat(value) for value in whitepaper.metadata.get("reference_publication_dates", ())
    ]
    stated = str(whitepaper.metadata.get("marketing_date", "")).strip()
    marketing_days = calendar_dates_in(stated) if stated else marketing_checks.marketing_dates_in(text)
    article_en = {
        WhitepaperType.OTHER: "Art. 7(2)",
        WhitepaperType.ART: "Art. 29(6)",
        WhitepaperType.EMT: "Art. 53(6)",
    }[whitepaper.type]
    article_de = {
        WhitepaperType.OTHER: "Art. 7 Abs. 2",
        WhitepaperType.ART: "Art. 29 Abs. 6",
        WhitepaperType.EMT: "Art. 53 Abs. 6",
    }[whitepaper.type]
    if not published:
        msg = (
            f"Das Kryptowerte-Whitepaper nennt kein Veröffentlichungsdatum, daher kann {article_de} MiCAR "
            "nicht geprüft werden."
            if is_de
            else f"The white paper names no publication date, so {article_en} MiCAR cannot be checked."
        )
        return Finding(rule=rule, status="review", word_count=words, issues=(msg,))
    if not marketing_days:
        msg = (
            f"Die Mitteilung nennt kein Datum der Verbreitung. {article_de} MiCAR verbietet die Verbreitung "
            "vor der Veröffentlichung des Kryptowerte-Whitepapers; das Datum prüfen."
            if is_de
            else f"The communication names no dissemination date. {article_en} MiCAR bars dissemination "
            "before the white paper is published; check the date."
        )
        return Finding(rule=rule, status="review", word_count=words, issues=(msg,))
    earliest_marketing = min(marketing_days)
    publication = min(published)
    if earliest_marketing < publication:
        msg = (
            f"Das Datum der Mitteilung liegt vor dem Veröffentlichungsdatum des Whitepapers. {article_de} "
            "MiCAR verbietet die Verbreitung vor dieser Veröffentlichung."
            if is_de
            else f"The communication's date is earlier than the white paper's publication date. {article_en} "
            "MiCAR bars dissemination before that publication."
        )
        return Finding(rule=rule, status="review", word_count=words, issues=(msg,))
    return Finding(rule=rule, status="pass", word_count=words)


MARKETING_RULE_CHECKS: dict[str, Callable[[Rule, Whitepaper], Finding]] = {
    "MARKETING.IDENTIFIABLE": _marketing_identifiable_finding,
    "MARKETING.MISLEADING_CLAIMS": _marketing_claims_finding,
    "MARKETING.CONSISTENCY": _marketing_consistency_finding,
    "MARKETING.WHITE_PAPER_AND_CONTACT": _marketing_reference_finding,
    "MARKETING.NOT_REVIEWED_STATEMENT": _marketing_statement_finding,
    "MARKETING.REDEMPTION": _marketing_redemption_finding,
    "MARKETING.PUBLICATION_TIMING": _marketing_timing_finding,
}
_MARKETING_NOT_RUN_NOTE = (
    "No white paper was given (--whitepaper), so MARKETING.CONSISTENCY and MARKETING.PUBLICATION_TIMING did "
    "not run. They are left out of this report and count neither as passed nor as open; give the white paper "
    "to compare the communication with it.",
    "Es wurde kein Kryptowerte-Whitepaper angegeben (--whitepaper), daher liefen MARKETING.CONSISTENCY und "
    "MARKETING.PUBLICATION_TIMING nicht. Die Prüfungen fehlen in diesem Bericht und zählen weder als "
    "bestanden noch als offen; geben Sie das Whitepaper an, um die Mitteilung damit abzugleichen.",
)


def lint_marketing(communication: Whitepaper) -> Report:
    """Lint a marketing communication (whitepaper.load_marketing_communication) under Art. 7 MiCAR."""
    rules = MARKETING_RULESETS[communication.type]
    linter = Linter(rules)
    findings = linter.lint(communication)
    not_run = linter.not_run(communication)
    warnings: list[str] = list(communication.metadata.get("extraction_notes", ()))
    if not_run:
        warnings.append(_MARKETING_NOT_RUN_NOTE[1 if communication.language == "de" else 0])
    return Report(
        title=communication.title,
        whitepaper_type=communication.type,
        findings=findings,
        warnings=tuple(warnings),
        not_run=not_run,
        document_kind="marketing_communication",
    )


# The explanation under Art. 8(4) MiCAR (rules/explanation.py, explanation_fields.py, ADR 0013). The loader
# splits it into the fields of Annex A to the Joint Guidelines JC/GL/2024/28, each a section, with the
# template's own text taken out. No issue below quotes the explanation or the white paper.


def _explanation_text(whitepaper: Whitepaper, *keys: str) -> str:
    return "\n".join(text for key in keys if (text := whitepaper.section(key).strip()))


def _not_applicable_issue(is_de: bool) -> str:
    return (
        "Die Antwort ist als nicht anwendbar markiert; das Muster verlangt in diesem Feld eine Antwort."
        if is_de
        else "The answer is marked not applicable; the template asks for an answer in this field."
    )


def _explanation_finding(
    rule: Rule,
    whitepaper: Whitepaper,
    keys: tuple[str, ...],
    checks: tuple[tuple[bool, str, str], ...] = (),
    elements: tuple[explanation_fields.Element, ...] = (),
) -> Finding:
    """Missing where the rule's first field is empty, a placeholder or not found; Review where the answer is
    N/A, is shorter than the rule's minimum, fails one of ``checks`` (passed, English, German) or lacks one of
    ``elements``; Pass otherwise."""
    is_de = whitepaper.language == "de"
    absent = _absent(whitepaper.section(keys[0]), is_de)
    if absent:
        return Finding(rule=rule, status="missing", word_count=0, issues=(absent,))
    text = _explanation_text(whitepaper, *keys)
    words = _count_words(text)
    if is_not_applicable(text):
        return Finding(rule=rule, status="review", word_count=words, issues=(_not_applicable_issue(is_de),))
    issues: list[str] = []
    if words < rule.min_words:
        issues.append(
            f"Abschnitt ist zu kurz: {words} Wörter, mindestens {rule.min_words} erwartet."
            if is_de
            else f"Section is thin: {words} words, expected at least {rule.min_words}."
        )
    issues += [german if is_de else english for passed, english, german in checks if not passed]
    lacking = [element for element in elements if not element.pattern.search(text)]
    if lacking:
        issues.append(
            "In der Antwort fehlt: " + "; ".join(element.de for element in lacking) + "."
            if is_de
            else "The answer does not address: " + "; ".join(element.en for element in lacking) + "."
        )
    return Finding(rule=rule, status="review" if issues else "pass", word_count=words, issues=tuple(issues))


def _explanation_date_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    text = whitepaper.section(rule.section)
    what = (
        ("the date on which the explanation is issued", "das Datum, an dem die Erklärung erstellt wird")
        if rule.section == "issue_date"
        else (
            "the date of the white paper notified under Art. 8(1) MiCAR",
            "das Datum des nach Art. 8 Abs. 1 MiCAR übermittelten Whitepapers",
        )
    )
    return _explanation_finding(
        rule,
        whitepaper,
        (rule.section,),
        checks=(
            (
                bool(calendar_dates_in(text)),
                f"No calendar date is given for {what[0]}.",
                f"Für {what[1]} ist kein Kalenderdatum angegeben.",
            ),
        ),
    )


def _explanation_contact_checks(text: str, whom: tuple[str, str]) -> tuple[tuple[bool, str, str], ...]:
    return (
        (
            has_email_address(text),
            f"No e-mail address is given for {whom[0]}.",
            f"Für {whom[1]} ist keine E-Mail-Adresse angegeben.",
        ),
        (
            has_telephone_number(text),
            f"No telephone number is given for {whom[0]}.",
            f"Für {whom[1]} ist keine Telefonnummer angegeben.",
        ),
    )


def _explanation_issuer_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    text = _explanation_text(whitepaper, "issuer", "contact")
    whom = ("the person issuing the explanation", "die Person, die die Erklärung abgibt")
    return _explanation_finding(
        rule, whitepaper, ("issuer", "contact"), checks=_explanation_contact_checks(text, whom)
    )


def _explanation_confirmation_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    text = whitepaper.section(rule.section)
    return _explanation_finding(
        rule,
        whitepaper,
        (rule.section,),
        checks=(
            (
                explanation_fields.affirms(text),
                "The answer does not confirm, without a negation, that the explanation is issued for the "
                "purposes of Art. 8(4) MiCAR.",
                "Die Antwort bestätigt nicht ohne Verneinung, dass die Erklärung für die Zwecke von Art. 8 "
                "Abs. 4 MiCAR abgegeben wird.",
            ),
        ),
    )


def _lei_issues(text: str, is_de: bool) -> list[str]:
    """Counts of the malformed LEI-like codes and of the LEIs that fail their check digits, never the
    codes."""
    issues = []
    malformed = len(malformed_leis(text, party=True))
    failing = sum(1 for code in find_leis(text, party=True) if not has_valid_check_digits(code))
    if malformed:
        issues.append(
            f"{malformed} LEI-ähnliche Kennung(en) ist (sind) nicht wie ein LEI aufgebaut (ISO 17442)."
            if is_de
            else f"{malformed} LEI-like code(s) are not formed as an LEI (ISO 17442)."
        )
    if failing:
        issues.append(
            f"{failing} LEI(s) besteht (bestehen) die Prüfziffernprüfung nicht (ISO 17442, MOD 97-10)."
            if is_de
            else f"{failing} LEI(s) fail the check digit test (ISO 17442, MOD 97-10)."
        )
    return issues


def _explanation_persons_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    is_de = whitepaper.language == "de"
    keys = ("persons", "persons_annex")
    text = _explanation_text(whitepaper, *keys)
    if _absent(whitepaper.section("persons"), is_de) and whitepaper.section("persons_annex").strip():
        # The template's persons field points to the annexed table; an answer in the table alone counts.
        keys = ("persons_annex", "persons")
    whom = (
        "the point of contact of the persons on whose behalf the explanation is issued",
        "die Kontaktstelle der Personen, in deren Auftrag die Erklärung ausgestellt wird",
    )
    finding = _explanation_finding(rule, whitepaper, keys, checks=_explanation_contact_checks(text, whom))
    if finding.status == "missing":
        return finding
    issues = (*finding.issues, *_lei_issues(text, is_de))
    return replace(finding, status="review" if issues else finding.status, issues=issues)


def _explanation_member_states_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    text = whitepaper.section(rule.section)
    return _explanation_finding(
        rule,
        whitepaper,
        (rule.section,),
        checks=(
            (
                explanation_fields.names_member_state(text),
                "The answer names no Member State by its name or code.",
                "Die Antwort nennt keinen Mitgliedstaat mit Namen oder Kürzel.",
            ),
        ),
    )


def _explanation_answer_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    return _explanation_finding(rule, whitepaper, (rule.section,))


def _explanation_law_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    text = whitepaper.section(rule.section)
    return _explanation_finding(
        rule,
        whitepaper,
        (rule.section,),
        checks=(
            (
                explanation_fields.names_law(text),
                "The answer names no law (such as \"German law\") and no Member State.",
                "Die Antwort nennt kein Recht (etwa \"deutsches Recht\") und keinen Mitgliedstaat.",
            ),
        ),
    )


def _explanation_summary_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    text = whitepaper.section(rule.section)
    return _explanation_finding(
        rule,
        whitepaper,
        (rule.section,),
        checks=(
            (
                explanation_fields.states_classification(text),
                "The summary does not state the purported classification as a crypto-asset other than an "
                "asset-referenced token or e-money token.",
                "Die Zusammenfassung nennt nicht die beabsichtigte Einstufung als anderer Kryptowert als ein "
                "vermögenswertereferenzierter Token oder E-Geld-Token.",
            ),
        ),
    )


_EXPLANATION_ELEMENTS: dict[str, tuple[explanation_fields.Element, ...]] = {
    "EXPLANATION.CRYPTO_ASSET": (
        explanation_fields.VALUE_OR_RIGHT,
        explanation_fields.LEDGER,
        explanation_fields.TRANSFER_OR_STORAGE,
    ),
    "EXPLANATION.NOT_EMT": (explanation_fields.OFFICIAL_CURRENCY, explanation_fields.STABLE_VALUE),
    "EXPLANATION.NOT_ART": (explanation_fields.STABLE_VALUE, explanation_fields.REFERENCE_VALUE),
    "EXPLANATION.NOT_FINANCIAL_INSTRUMENT": (
        explanation_fields.LEGAL_SOURCE,
        explanation_fields.ESMA_GUIDELINES,
        explanation_fields.TRANSFERABLE_SECURITIES,
        explanation_fields.MONEY_MARKET_INSTRUMENTS,
    ),
    "EXPLANATION.NOT_DEPOSIT": (explanation_fields.LEGAL_SOURCE, explanation_fields.DEPOSIT),
    "EXPLANATION.NOT_FUNDS": (explanation_fields.LEGAL_SOURCE, explanation_fields.FUNDS),
}


def _explanation_detail_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    text = whitepaper.section(rule.section)
    checks: tuple[tuple[bool, str, str], ...] = ()
    if rule.rule_id in ("EXPLANATION.NOT_EMT", "EXPLANATION.NOT_ART"):
        checks = (
            (
                explanation_fields.has_cross_reference(text),
                f"The answer lacks {explanation_fields.CROSS_REFERENCE_EN}.",
                f"In der Antwort fehlt {explanation_fields.CROSS_REFERENCE_DE}.",
            ),
        )
    return _explanation_finding(
        rule, whitepaper, (rule.section,), checks=checks, elements=_EXPLANATION_ELEMENTS[rule.rule_id]
    )


def _explanation_exclusions_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """Each item of Art. 2(4), points (d) to (j): answered under its own label where the explanation has one,
    else named in the brief explanation."""
    is_de = whitepaper.language == "de"
    keys = explanation_fields.OTHER_EXCLUSION_KEYS
    intro = whitepaper.section("other_exclusions")
    text = _explanation_text(whitepaper, "other_exclusions", *keys)
    words = _count_words(text)
    labelled = [key for key in keys if key in whitepaper.sections]
    if _absent(intro, is_de) and all(_absent(whitepaper.section(key), is_de) for key in keys):
        absent = _absent(text, is_de) or _absent(intro, is_de)
        return Finding(rule=rule, status="missing", word_count=0, issues=(absent,) if absent else ())
    unanswered: list[str] = []
    not_applicable: list[str] = []
    unnamed: list[str] = []
    for key in keys:
        element = explanation_fields.EXCLUSION_TERMS[key]
        name = element.de if is_de else element.en
        if key in labelled:
            answer = whitepaper.section(key)
            if _absent(answer, is_de):
                unanswered.append(name)
            elif is_not_applicable(answer):
                not_applicable.append(name)
        elif not element.pattern.search(intro):
            unnamed.append(name)
    issues: list[str] = []
    if unanswered:
        issues.append(
            "Ohne Antwort unter ihrer Bezeichnung: " + "; ".join(unanswered) + "."
            if is_de
            else "No answer under its label: " + "; ".join(unanswered) + "."
        )
    if not_applicable:
        issues.append(
            "Als nicht anwendbar markiert, obwohl das Muster eine Bestätigung verlangt: "
            + "; ".join(not_applicable) + "."
            if is_de
            else "Marked not applicable where the template asks for a confirmation: "
            + "; ".join(not_applicable) + "."
        )
    if unnamed:
        issues.append(
            "Die kurze Erklärung geht nicht ein auf: " + "; ".join(unnamed) + "."
            if is_de
            else "The brief explanation does not address: " + "; ".join(unnamed) + "."
        )
    return Finding(rule=rule, status="review" if issues else "pass", word_count=words, issues=tuple(issues))


def _explanation_consistency_finding(rule: Rule, whitepaper: Whitepaper) -> Finding:
    """The white paper given is a Title II white paper, field 6 of the explanation gives its notification
    date, and every valid LEI of the persons appears in it. Counts and field names only, never values."""
    is_de = whitepaper.language == "de"
    reference = whitepaper.metadata["reference_whitepaper"]
    compared = ("white_paper", "persons", "persons_annex")
    if all(_absent(whitepaper.section(key), is_de) for key in compared):
        # Neither field 6 nor the persons give anything to compare with the white paper.
        absent = _absent(whitepaper.section("white_paper"), is_de)
        return Finding(rule=rule, status="missing", word_count=0, issues=(absent,))
    issues: list[str] = []
    if reference.get("type") != WhitepaperType.OTHER.value:
        issues.append(
            f"Das angegebene Whitepaper ist für einen {str(reference.get('type', '')).upper()} erstellt; "
            f"Art. 8 "
            "Abs. 4 MiCAR betrifft andere Kryptowerte als vermögenswertereferenzierte Token und E-Geld-Token."
            if is_de
            else f"The white paper given is drawn up for an {str(reference.get('type', '')).upper()}; "
            "Art. 8(4) MiCAR concerns crypto-assets other than asset-referenced tokens and e-money tokens."
        )
    stated = set(calendar_dates_in(whitepaper.section("white_paper")))
    notified = set(calendar_dates_in(str(reference.get("notification_date", ""))))
    if not stated:
        issues.append(
            "Feld 6 der Erklärung nennt kein Datum, das mit dem Übermittlungsdatum des Whitepapers "
            "verglichen "
            "werden kann."
            if is_de
            else "Field 6 of the explanation gives no date to compare with the white paper's notification "
            "date."
        )
    elif not notified:
        issues.append(
            "Das Whitepaper nennt kein Übermittlungsdatum, mit dem Feld 6 der Erklärung verglichen werden "
            "kann."
            if is_de
            else "The white paper gives no notification date to compare with field 6 of the explanation."
        )
    elif not stated & notified:
        issues.append(
            "Das Datum in Feld 6 der Erklärung ist nicht das Übermittlungsdatum des Whitepapers."
            if is_de
            else "The date in field 6 of the explanation is not the white paper's notification date."
        )
    persons = _explanation_text(whitepaper, "persons", "persons_annex")
    leis = [code for code in find_leis(persons, party=True) if has_valid_check_digits(code)]
    known = {
        code
        for code in find_leis(str(reference.get("text", "")), party=True)
        if has_valid_check_digits(code)
    }
    unknown = sum(1 for code in dict.fromkeys(leis) if code not in known)
    if unknown:
        issues.append(
            f"{unknown} LEI(s) der Personen, in deren Auftrag die Erklärung ausgestellt wird, steht (stehen) "
            "nicht im Whitepaper."
            if is_de
            else f"{unknown} LEI(s) of the persons on whose behalf the explanation is issued do not appear "
            "in the white paper."
        )
    party_leis = [
        code
        for code in find_leis(str(reference.get("party_text", "")), party=True)
        if has_valid_check_digits(code)
    ]
    if not leis and party_leis:
        issues.append(
            "Das Whitepaper nennt für den Anbieter oder den Betreiber einen LEI, die Erklärung für die "
            "Personen, "
            "in deren Auftrag sie ausgestellt wird, keinen."
            if is_de
            else "The white paper gives an LEI for the offeror or the operator; the explanation gives none "
            "for the persons on whose behalf it is issued."
        )
    words = _count_words(_explanation_text(whitepaper, "white_paper", "persons", "persons_annex"))
    return Finding(rule=rule, status="review" if issues else "pass", word_count=words, issues=tuple(issues))


EXPLANATION_RULE_CHECKS: dict[str, Callable[[Rule, Whitepaper], Finding]] = {
    "EXPLANATION.ISSUE_DATE": _explanation_date_finding,
    "EXPLANATION.ISSUER": _explanation_issuer_finding,
    "EXPLANATION.CONFIRMATION": _explanation_confirmation_finding,
    "EXPLANATION.PERSONS": _explanation_persons_finding,
    "EXPLANATION.WHITE_PAPER_DATE": _explanation_date_finding,
    "EXPLANATION.MEMBER_STATES": _explanation_member_states_finding,
    "EXPLANATION.APPLICABLE_LAW": _explanation_law_finding,
    "EXPLANATION.EXECUTIVE_SUMMARY": _explanation_summary_finding,
    "EXPLANATION.CRYPTO_ASSET": _explanation_detail_finding,
    "EXPLANATION.NOT_EMT": _explanation_detail_finding,
    "EXPLANATION.NOT_ART": _explanation_detail_finding,
    "EXPLANATION.NOT_FINANCIAL_INSTRUMENT": _explanation_detail_finding,
    "EXPLANATION.NOT_DEPOSIT": _explanation_detail_finding,
    "EXPLANATION.NOT_FUNDS": _explanation_detail_finding,
    "EXPLANATION.OTHER_EXCLUSIONS": _explanation_exclusions_finding,
    "EXPLANATION.WHITE_PAPER_CONSISTENCY": _explanation_consistency_finding,
}
_EXPLANATION_NOT_RUN_NOTE = (
    "No white paper was given (--whitepaper), so EXPLANATION.WHITE_PAPER_CONSISTENCY did not run. It is left "
    "out of this report and counts neither as passed nor as open; give the white paper to compare its type, "
    "its notification date and the LEIs of its parties with the explanation.",
    "Es wurde kein Kryptowerte-Whitepaper angegeben (--whitepaper), daher lief "
    "EXPLANATION.WHITE_PAPER_CONSISTENCY nicht. Die Prüfung fehlt in diesem Bericht und zählt weder als "
    "bestanden noch als offen; geben Sie das Whitepaper an, um seine Art, sein Übermittlungsdatum und die "
    "LEIs "
    "seiner Beteiligten mit der Erklärung abzugleichen.",
)


def lint_explanation(explanation: Whitepaper) -> Report:
    """Lint an explanation under Art. 8(4) MiCAR (whitepaper.load_explanation)."""
    rules = EXPLANATION_RULESETS[explanation.type]
    linter = Linter(rules)
    findings = linter.lint(explanation)
    not_run = linter.not_run(explanation)
    warnings: list[str] = list(explanation.metadata.get("extraction_notes", ()))
    if not_run:
        warnings.append(_EXPLANATION_NOT_RUN_NOTE[1 if explanation.language == "de" else 0])
    return Report(
        title=explanation.title,
        whitepaper_type=explanation.type,
        findings=findings,
        warnings=tuple(warnings),
        not_run=not_run,
        document_kind="explanation",
    )
