"""Report rendering - plain text and JSON."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable

from micar_linter import citations, qa_references
from micar_linter.linter import Report
from micar_linter.rules.base import Severity

_STATUS_ICON = {"pass": "PASS  ", "review": "REVIEW", "missing": "MISS  "}
_TITLE_BAR = "=" * 78
# Notification and approval provisions named in the blocker footer, in canonical German form.
_FILING_CITATION = (
    "Art. 8 Abs. 1, Art. 16 Abs. 2 UAbs. 2, Art. 17 Abs. 1 Buchst. a, Art. 18 Abs. 2 Buchst. k, "
    "Art. 51 Abs. 11 MiCAR"
)
# The provision named in the header and footer of a marketing communication report (ADR 0009).
_MARKETING_CITATION = {
    "other": "Art. 7 MiCAR",
    "art": "Art. 29 MiCAR",
    "emt": "Art. 53 MiCAR",
}
# The provisions named in the header and footer of an explanation report (ADR 0013).
_EXPLANATION_CITATION = "Art. 8 Abs. 4 MiCAR"
_EXPLANATION_FILING_CITATION = "Art. 8 Abs. 1, Art. 8 Abs. 4 MiCAR"
# Characters that start inline Markdown or HTML. The loader's notes contain none, but the title and the
# source path come from the draft or its file name, and an unrecognised-section warning quotes a section key.
_MARKDOWN_MARKUP = re.compile(r"[\\`*_~\[\]<>&]")


def render_text(report: Report, citation_style: str = "en") -> str:
    marketing = report.document_kind == "marketing_communication"
    explanation = report.document_kind == "explanation"
    lines: list[str] = []
    lines.append(f"MiCAR Whitepaper Linter - {report.title}")
    if marketing:
        kind = {
            "other": "crypto-asset other than an ART or EMT",
            "art": "asset-referenced token",
            "emt": "e-money token",
        }[report.whitepaper_type.value]
        lines.append(
            f"Document: marketing communication, {kind} "
            f"({citations.render(_MARKETING_CITATION[report.whitepaper_type.value], citation_style)})"
        )
    elif explanation:
        lines.append(
            f"Document: explanation under {citations.render(_EXPLANATION_CITATION, citation_style)}, "
            "crypto-asset other than an ART or EMT"
        )
    else:
        lines.append(f"Whitepaper type: {report.whitepaper_type.value.upper()}")
    lines.append(_TITLE_BAR)
    acknowledged = {ack.rule_id: ack for ack in report.acknowledged}
    lines.append(
        "Pass: {p}  |  Review: {r}  |  Missing: {m}  |  Blockers: {b}{a}".format(
            p=len(report.passed),
            r=len(report.needs_review),
            m=len(report.missing),
            b=len(report.blockers),
            a=f" ({len(acknowledged)} acknowledged)" if acknowledged else "",
        )
    )
    lines.append("")

    for finding in report.findings:
        rule = finding.rule
        icon = _STATUS_ICON[finding.status]
        sev = rule.severity.label
        lines.append(f"[{icon}] [{sev:7}] {rule.rule_id}  {rule.label}")
        lines.append(f"           Cite:  {citations.render(rule.citation, citation_style)}")
        for url in citations.source_urls(rule.citation):
            lines.append(f"           Text:  {url}")
        for link in qa_references.qa_for_rule(rule.rule_id):
            lines.append(f"           Q&A:   {link.qa.label} ({link.qa.answered}): {link.qa.url}")
        lines.append(f"           Section: '{rule.section}'  ({finding.word_count} words)")
        for issue in finding.issues:
            lines.append(f"           -  {issue}")
        if rule.rule_id in acknowledged:
            ack = acknowledged[rule.rule_id]
            lines.append(
                f"           Acknowledged for this file version by {ack.reviewer} on {ack.date} "
                f"(sign-off file): {ack.note}"
            )
        lines.append("")

    document_qa = qa_references.qa_for_document(report.document_kind, report.whitepaper_type.value)
    if document_qa:
        # The Q&As on when the document is required and who is responsible for it, which no rule checks.
        lines.append(
            "Q&As on when this document is required and who is responsible for it (no rule checks this):"
        )
        for link in document_qa:
            lines.append(f"  -  {link.qa.label} ({link.qa.answered}): {link.qa.url}")
            lines.append(f"     {link.relevance}")
        lines.append("")

    if report.warnings:
        lines.append("Warnings:")
        for warning in report.warnings:
            lines.append(f"  -  {warning}")
        lines.append("")

    lines.append(_TITLE_BAR)
    if marketing:
        lines.append(
            "All checked items present. Lawyer review still required."
            if report.is_clean
            else "First-pass screening only. The marketing communication should not be disseminated "
            f"({citations.render(_MARKETING_CITATION[report.whitepaper_type.value], citation_style)}) until "
            "BLOCKER items are cured and a lawyer has signed off."
        )
    elif explanation:
        filing = citations.render(_EXPLANATION_FILING_CITATION, citation_style)
        if report.is_clean:
            lines.append("All checked items present. Lawyer review still required.")
        elif report.blockers:
            lines.append(
                "First-pass screening only. The explanation should not accompany the white paper "
                f"notification ({filing}) until BLOCKER items are cured and a lawyer has signed off."
            )
        else:
            lines.append(
                "First-pass screening only. No BLOCKER item is open; the open items need review before the "
                f"explanation accompanies the white paper notification ({filing}), and a lawyer's sign-off "
                "still applies."
            )
    elif report.is_clean:
        lines.append("All required disclosures present. Lawyer review still required.")
    elif acknowledged and not report.open_blockers:
        lines.append(
            "First-pass screening only. The open BLOCKER items are never-pass gates that the sign-off "
            "file acknowledges for this file version; they stay open here and do not count for --strict. "
            "The other open items and a lawyer's sign-off of the white paper still apply."
        )
    else:
        lines.append(
            "First-pass screening only. The draft is not package-ready. The white paper "
            f"notification or submission for approval ({citations.render(_FILING_CITATION, citation_style)}) "
            "should not enter an external review or filing workflow until BLOCKER items are cured and a "
            "lawyer has signed off."
        )
    lines.append("This tool is not legal advice.")
    return "\n".join(lines)


def render_json(report: Report) -> str:
    payload = {
        "title": report.title,
        # Only a marketing communication or explanation report names its kind, so a white paper report keeps
        # its keys.
        **({"document_kind": report.document_kind} if report.document_kind != "white_paper" else {}),
        "whitepaper_type": report.whitepaper_type.value,
        "summary": {
            "pass": len(report.passed),
            "review": len(report.needs_review),
            "missing": len(report.missing),
            "blockers": len(report.blockers),
            **({"open_blockers": len(report.open_blockers)} if report.acknowledged else {}),
            "total": len(report.findings),
        },
        **({"acknowledged": [ack.to_json() for ack in report.acknowledged]} if report.acknowledged else {}),
        "warnings": list(report.warnings),
        # The language of the terms and patterns the rules applied to a white paper: "en" or "de", and why.
        **(
            {"rule_language": {"applied": report.rule_language.applied, "basis": report.rule_language.basis}}
            if report.rule_language
            else {}
        ),
        # The ESMA and EBA Q&As on when this document is required and who is responsible for it (ADR 0014).
        "document_qa_references": [
            link.to_json()
            for link in qa_references.qa_for_document(report.document_kind, report.whitepaper_type.value)
        ],
        # The rules that did not run on this draft (field-level rules without field numbers): no finding.
        "not_run": [rule.rule_id for rule in report.not_run],
        "findings": [
            {
                "rule_id": f.rule.rule_id,
                "citation": f.rule.citation,
                "citation_en": citations.to_english(f.rule.citation),
                "sources": citations.source_urls(f.rule.citation),
                "qa_references": [link.to_json() for link in qa_references.qa_for_rule(f.rule.rule_id)],
                "section": f.rule.section,
                "label": f.rule.label,
                "severity": f.rule.severity.label,
                "status": f.status,
                "word_count": f.word_count,
                "issues": list(f.issues),
                "source_anchor": (
                    report.source_anchors[f.rule.rule_id].to_json()
                    if f.rule.rule_id in report.source_anchors
                    else None
                ),
            }
            for f in report.findings
        ],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def render_audit_log(report: Report, source_file: str, sha256: str) -> str:
    import datetime

    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = []
    lines.append("# MiCAR Whitepaper Compliance Review Log")
    lines.append("")
    lines.append(f"- **Document Title**: {markdown_line(report.title)}")
    lines.append(f"- **Regime/Type**: {report.whitepaper_type.value.upper()}")
    lines.append(f"- **Source File**: {markdown_line(source_file)}")
    lines.append(f"- **SHA-256 Checksum**: `{sha256}`")
    lines.append(f"- **Review Timestamp**: {now_str}")
    lines.append("")
    lines.extend(render_extraction_notes(report.warnings))
    lines.append("## Rule Compliance Checklist")
    lines.append("")
    lines.append("| Rule ID | Citation | Description | Severity | Status | Reviewer Checked |")
    lines.append("|---|---|---|---|---|---|")

    for f in report.findings:
        status_box = "[x]" if f.status == "pass" else "[ ]"
        lines.append(
            f"| `{f.rule.rule_id}` | {f.rule.citation} | {f.rule.label} | "
            f"{f.rule.severity.label} | **{f.status.upper()}** | {status_box} |"
        )
    lines.append("")
    lines.append("## Summary of Findings")
    lines.append("")
    lines.append(f"- **Passed Checks**: {len(report.passed)}")
    lines.append(f"- **Under Review**: {len(report.needs_review)}")
    lines.append(f"- **Missing Sections**: {len(report.missing)}")
    lines.append(f"- **BLOCKER Issues**: {len(report.blockers)}")
    lines.append("")

    if report.blockers:
        lines.append("> [!WARNING]")
        lines.append(
            "> **BLOCKER issues are currently open.** The draft is not package-ready "
            "for an external review or filing workflow until the gaps are cured "
            "and a lawyer has signed off."
        )
        lines.append("")
    elif not report.is_clean:
        lines.append("> [!WARNING]")
        lines.append(_open_findings_note(report))
        lines.append("")
    else:
        lines.append("> [!NOTE]")
        lines.append("> All automated checks passed. Substantive lawyer review is still required.")
        lines.append("")

    lines.append("## Lawyer Sign-off")
    lines.append("")
    lines.append(
        "This document is an automated disclosure checklist. "
        "The reviewing lawyer must sign below only after reviewing the automated findings, "
        "the source draft and any filing decision independently."
    )
    lines.append("")
    lines.append("```")
    lines.append("Reviewer Name:  __________________________________")
    lines.append("Date of Review: __________________________________")
    lines.append("Signature:      __________________________________")
    lines.append("```")

    return "\n".join(lines)


def _open_findings_note(report: Report) -> str:
    """The audit log note while findings are open but none is a BLOCKER: how many are open, by severity."""
    open_findings = [f for f in report.findings if not f.passed]
    by_severity = ", ".join(
        f"{count} {severity.label}"
        for severity in sorted(Severity, reverse=True)
        if (count := sum(f.rule.severity is severity for f in open_findings))
    )
    one = len(open_findings) == 1
    return (
        f"> **{len(open_findings)} {'finding is' if one else 'findings are'} still open ({by_severity}) "
        "and no BLOCKER finding is open.** The draft still needs the open "
        f"{'finding' if one else 'findings'} resolved or reviewed, and substantive lawyer review "
        "is still required."
    )


def markdown_line(text: str) -> str:
    """Text as one line of Markdown that renders as written: its line breaks become spaces and its markup
    characters are escaped, so text from the draft cannot add a heading, an alert, an image or HTML."""
    return _MARKDOWN_MARKUP.sub(r"\\\g<0>", " ".join(text.split()))


def render_extraction_notes(warnings: Iterable[str]) -> list[str]:
    """The Markdown section that lists the report warnings, for a review file to place before its results.

    No lines when there are no warnings. Each warning is one list item written with `markdown_line`,
    because an unrecognised-section warning quotes a section key from the draft.
    """
    notes = [markdown_line(warning) for warning in warnings]
    if not notes:
        return []
    return [
        "## Extraction Notes",
        "",
        "The linter recorded these notes while reading the draft. They can qualify any automated result, "
        "including a Pass, so read them before relying on the results.",
        "",
        *(f"- {note}" for note in notes),
        "",
    ]


def render_coverage_table(report: Report) -> str:
    lines = []
    lines.append(f"MiCAR Whitepaper Coverage Matrix - {report.title}")
    lines.append(f"Whitepaper type: {report.whitepaper_type.value.upper()}")
    lines.append("=" * 78)
    lines.append(f"| {'Rule ID':<20} | {'Citation':<15} | {'Severity':<8} | {'Status':<7} |")
    lines.append("|" + "-" * 22 + "|" + "-" * 17 + "|" + "-" * 10 + "|" + "-" * 9 + "|")
    for finding in report.findings:
        rule_id = finding.rule.rule_id
        citation = finding.rule.citation
        severity = finding.rule.severity.label
        status = finding.status.upper()
        lines.append(f"| {rule_id:<20} | {citation:<15} | {severity:<8} | {status:<7} |")
    lines.append("=" * 78)
    lines.append(
        "Pass: {p}  |  Review: {r}  |  Missing: {m}  |  Blockers: {b}".format(
            p=len(report.passed),
            r=len(report.needs_review),
            m=len(report.missing),
            b=len(report.blockers),
        )
    )
    return "\n".join(lines)
