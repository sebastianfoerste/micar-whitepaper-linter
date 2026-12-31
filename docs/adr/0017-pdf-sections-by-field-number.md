# 0017. Read the sections of a PDF by the field numbers it prints

Status: Proposed. Built on 2026-12-22 (`src/micar_linter/pdf_fields.py`) on the user's instruction to fix the reading of PDFs; the owner has not reviewed the points under "For the owner".

## Context

Until this record the loader cut a PDF into sections by its headings alone. White papers drawn up on Tables 2, 3 or 4 of the Annex to Implementing Regulation (EU) 2024/2984 and printed to PDF carry the template's field numbers, but few of their field names are headings the loader knows: "04 Statement in accordance with Article 6(5), points (a), (b), (c), of Regulation (EU) 2023/1114" names no section, and a narrow label column breaks it over five lines. The text was there and the checks called it missing.

245 published white papers in PDF, read locally in December 2026 and not part of this repository, show the size of it. With the regime stated, `COMMON.RISK_WARNING` was missing for all 245 although nearly all print the warning, `COMMON.NOTIFICATION_DATE` was open for 185, and the papers had 3,497 open findings together. Three publishers account for 198 of the 245 papers, so the figures say more about their layouts than about PDFs in general. 223 of the papers use Table 2 and 22 Table 4; the register listed no white paper on Table 3.

The regime had a second problem. Without `--type` and without a declared type (ADR 0011), it comes from the wording, and 69 of the 223 papers for other crypto-assets and 2 of the 22 for e-money tokens mention another kind of token in a way the phrase reading takes for the regime.

## Options

1. Add heading patterns for the field names. Tried on the same papers: a pattern for the Article 6(5) statement alone repaired about a fifth of them, since the names wrap and the numbers stand on lines of their own.
2. Read the fields by number and name, use them for the sections only, and leave the field-level checks off.
3. Option 2, and also run the point rules and the field-only template rules (ADR 0005) on the answers read this way.

## Decision

Option 2.

- **What opens a field.** A line that starts with a field number and is followed by the template's name for a field, in English or German, in any case and spacing, over up to twelve further lines, with the joined letters of a font ("ﬁ") read as letters and up to a fifth of the letters damaged. A number whose parts the PDF sets apart ("A." over "1", "I" over ".1", "F. 1 2", "D-2") counts only where the name follows. A number without a name opens a field only where it is the next one of its part; the first field of a part then needs the title of the part before it, and the statements 02 to 08 (in Tables 3 and 4 I.02 to I.08, also printed "I.2" or "02") the number before them. A number that opens a written date ("02 March 2026") is none. A named number out of order between two in order is a citation, unless it stands directly after the title of its part.
- **What is no answer.** Entries of a table of contents, running page headers and footers, the repeated column heads of the table and the titles of parts. A line at the edge of a page counts as a header or footer only where it recurs on at least three pages and on enough of the pages between, or counts the pages; an answer such as "N/A" or a line that continues a field name never does. Where a damaged field name runs into its answer, words that can only answer (a date, a code, "No", "Not applicable") stay with the answer. Field 01 ends before the line that takes it beyond 40 words, so that a date further down, in text that belongs to no field, does not count as the date of notification. The rest of a name longer than the template's ("Name of the issuer"), and columns that all hold "N/A" (country, sub-division, the members of the management body), are no answer. Since 2026-12-31 the same holds for sub-headings with only "N/A", "Unknown" or a placeholder under them (`sub_headings.py`, ADR 0005). The title of a part in the author's own words ends a field where the paper numbers no field of that part.
- **When a PDF is read this way.** At least 25 lettered fields in at least four parts carry a template name, and these are at least half of the lettered fields read. Any other PDF is read by its headings, as before.
- **The sections.** The fields fill them through the same mapping as a numbered-field XHTML draft (`sections_from_numbered_fields`), with its safeguards: "N/A" counts without the field name, so a part that is only "N/A" does not pass, and a placeholder is named by its field number. For a PDF an answer that opens with "Not applicable" and gives a reason, or is only "Not available" or "Unknown", counts without the field name too, so no check passes on the words of the template.
- **Sections without a field.** A section none of whose fields was read keeps the text under its heading, as before, without the entries of a table of contents; a note names these sections. For a part, every line that belongs to a field is left out too, with part titles, runs of bare field names and the lines of the long title of Part C of Table 2, so a part that the paper leaves out does not pass on the fields of the next one. A part whose title stands directly above "Not applicable" and no field takes those words. A section whose fields were read and are blank stays empty, so its checks report Missing, and a note names it. The statement that no authority approved the paper belongs on its first page (Art. 6(3), 19(4) and 51(3) MiCAR), where it carries no number, so the statement printed outside the fields counts beside field 02, also where field 02 is blank. The page is not checked, as before.
- **The field-level checks stay off for a PDF**, as the owner decided on 2026-11-10 (ADR 0005). A PDF has no table cells: where the two columns of the table run into each other, a word of one can stand in the other. That does no harm to a check of a whole section and can break a check of a single date or code. The note on the checks that did not run says so in place of "This draft has no field numbers".
- **The regime.** Without `--type` and without a declared type, a PDF takes the regime of the table whose names it prints under their numbers, where one table gives at least 25 of them, or at least three of the leading fields that cite its Article (6, 19 or 51), and at least twice as many as any other. Text a reader cannot see does not decide it. A note says so. The wording decides only for the other PDFs.

## Consequences

On the 245 papers, with the regime of the register entry stated and compared with the code before this record:

| | Before | After |
|---|---|---|
| Open findings (Review or Missing) | 3,497 | 1,632 |
| of these Missing | 1,404 | 295 |
| Open blockers | 2,420 | 928 |
| Open findings of the median paper | 15 | 7 |
| Papers checked under another regime than their register entry, without `--type` | 71 | 1 |

- 239 of the papers are read by their field numbers. The other six do not print enough of the template and are read as before. 245 of the 295 findings still Missing are `COMMON.IXBRL_TAGGING`, which no PDF can meet.
- `COMMON.RISK_WARNING` passes for 235 papers (before: none), `COMMON.NOTIFICATION_DATE` for 238 (60), `COMMON.MANAGEMENT_STATEMENT` for 237 (64).
- 186 findings turned from Pass to Review, nearly all in Parts A and B: papers that answer all or nearly all of the part "N/A" or "Not available", which passed before on the names of the fields. Two turned from Review to Missing: a paper without Parts B and C, where a heading had caught the text of another part.
- The figures count what the checks report. They do not say that a paper is complete or complies, and the readings were compared with the papers by sample only.
- No new rule, rule ID, severity, status or exit code. A PDF that a user has checked before can give other findings; with `strict`, a single rule can turn from failing to passing where it was a false alarm, or the other way for a part answered "N/A" throughout, while `COMMON.IXBRL_TAGGING` stays an open blocker for every PDF.
- The portfolio report (`--portfolio-output`) compares the operator section of PDFs read this way without fields C.9, C.13 and C.14 of Table 2, which differ from token to token.
- A PDF given with `--whitepaper` to `--marketing` or `--explanation` takes its regime and its party sections the same way.
- JSON, DOCX, Markdown, XHTML and HTML drafts, marketing communications, explanations and the study batch do not use the reader. `numbered_fields.py`, which XHTML drafts share, changes in two points: a field name in other words no longer takes a number, "No", "Not" or "None" from the answer after it, and an unlabelled field that starts with the template's name for the language field counts as that field.
- Limits. Text of one table cell can still stand in the next field where the PDF writes the columns in turns. An author's own numbering that puts other names on the numbers is read by the names, and a field with an unknown name goes by its number. The German names are those of `template_types.py`, which gives them for the typed fields and the sustainability indicators alone, so a German PDF can fall back to its headings. Text drawn invisibly is read as before, as part of the sections. No white paper on Table 3 was available to run it on. A reason why a part does not apply counts as text, so a reason that names what the rule looks for ("not drawn up by the operator of a trading platform") can pass that rule, as before; a note still says that all fields of the part are marked not applicable. A part printed without numbers under a heading of one word, or whose labels stand in a block of their own, can be reported Review or Missing although its text is there.

## For the owner

1. Whether the field-level checks should run on a PDF too, perhaps as Review only. That would change the decision of 2026-11-10 in ADR 0005. In a trial on the same papers the median paper had about 27 open findings with them, against 7 without.
2. Whether the regime of the printed table should come before the wording for PDFs. ADR 0011 names the wording as the last source; this record puts the table between the declared type and the wording.
3. Whether a numbered-field XHTML draft should also count "Not applicable, as ..." and "Not available" without the field name. It keeps the name today, so a part answered only in this way can pass there on the words of the template. "Unknown" and its like count without the name there too since 2026-12-31, on the user's instruction (`not_known` in `placeholders.py`; see ADR 0005); the owner has not reviewed it.

## Non-negotiables check

- Fail closed: a section is read from the fields only where the template is recognised; what no field fills is read as before; an unanswered part does not pass.
- No model and no network in the checking path. The reader uses the standard library, `numbered_fields.py` and the template tables of this package.
- Synthetic fixtures only (`tests/test_pdf_fields.py`); no published paper, issuer or token is named here or in the tests.
- Stable rule IDs; no pass is described as compliance.
