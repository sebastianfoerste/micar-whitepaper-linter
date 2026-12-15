# 0013. The explanation under Art. 8(4) MiCAR

Status: Accepted (2026-12-15). The owner chose the feature on 2026-12-15 (rank 2 of the [competitive update](../research/2026-11-competitive-update.md)). The rule IDs, the severities, the field keys and the CLI shape below are the build's choices; until the owner releases them, they can still change, and after a release the IDs are stable.

## Context

Art. 8(4) MiCAR requires the notification of a white paper for a crypto-asset other than an ART or EMT to be accompanied by an explanation of why the crypto-asset should not be considered (a) a crypto-asset excluded from MiCAR under Art. 2(4), (b) an e-money token or (c) an asset-referenced token. Art. 8(5) sets the same 20 working days for the explanation as for the white paper. The FMA and the CSSF list the explanation as an upload of every Title II notification (competitive update, section 3).

Art. 97(1) MiCAR had the ESAs set a template for it. The Joint Guidelines JC/GL/2024/28 ("Joint Guidelines on templates for explanations and opinions, and the standardised test for the classification of crypto-assets, under Article 97(1) of Regulation (EU) 2023/1114", 10 December 2024) apply from 12 May 2025 (paragraph 11 of the German text). Paragraph 12 has the offerors, persons seeking admission to trading and operators of trading platforms use the template of Annex A; paragraph 13 asks that every field be completed with all information needed for a clear, fair, not misleading and complete explanation, with the sources of the definitions and the case law and guidance relied on. ESMA's compliance table of 11 August 2026 (ESMA75-113276571-1527) lists BaFin as complying.

Annex A has these fields, read on 2026-12-15 in the English final report (EBA site, SHA-256 `edc4fd2b…`) and the German text of JC 2024 28 (ESMA site, SHA-256 `953c6e74…`):

1. the date on which the explanation is issued;
2. the name of the person or persons issuing it, with name, address, e-mail address and telephone number;
3. a point of contact, if different;
4. a confirmation that the explanation is issued for the purposes of Art. 8(4) MiCAR;
5. the offerors, persons seeking admission to trading or operators on whose behalf it is issued, in a table annexed to the template (name, regulated status, LEI if applicable, Member State of establishment, point of contact);
6. the white paper it refers to, by the date of the white paper notified under Art. 8(1);
7. the Member States of the offer or admission to trading;
8. the applicable law, as referred to in the white paper;
9. an executive summary with the purported regulatory classification;
10. a detailed explanation that the digital representation is a crypto-asset under Art. 3(1), point (5), covering the value or right it represents and the DLT or similar technology;
11. a detailed explanation that it is no e-money token under Art. 3(1), point (7), with full cross-references to the white paper;
12. a detailed explanation that it is no asset-referenced token under Art. 3(1), point (6), with full cross-references to the white paper;
13. a detailed explanation that it is no financial instrument, no deposit and no funds (Art. 2(4), points (a) to (c)), each with the source of the definitions, the case law and the guidance relied on; for financial instruments, why it matches none of the types and with full reference to the ESMA Guidelines under Art. 2(5) MiCAR;
14. a brief explanation that it is none of the products of Art. 2(4), points (d) to (j);
15. additional relevant information.

No published checker covers the explanation (competitive update, section 2).

## Options

1. **A third kind of document in the same engine**, as ADR 0009 did for marketing communications. The explanation is split into its Annex A fields, each a section of the `Whitepaper` model, and the rules run through `Linter`, so the text and JSON reports, the CI outputs, `--strict` and the rule pages work unchanged.
2. **One section with the whole text**, as for a marketing communication. Simpler, but a check could not tell which field holds an answer, so the guidance of one field could answer another.
3. **Checks inside the white paper rule set.** The explanation is a separate document, so this does not fit.

## Decision

Option 1.

- **Input.** `micar-lint FILE --explanation [--whitepaper WP]`. `load_explanation` (`whitepaper.py`) reads JSON (`title`, optional `type`, which must be `other`, optional `language`, and `sections` keyed by the field keys below), Markdown, text, HTML, XHTML, DOCX or PDF, and keeps the text a reader sees. `explanation_fields.split_fields` finds each field by its label at the start of a line: the label of Annex A in English or German, in full or by its distinctive opening words, or one of a few listed short headings, followed by the line end, a colon or a table cell boundary, so a sentence that opens with the same words is no label. A field's answer runs to the next label. The template's own guidance, notes, sub-labels and column headings are taken out of every answer before a check reads it, so a copied template with no answers stays empty. The reserved metadata keys `document_kind` (`explanation`) and `reference_whitepaper` are set only by that loader.
- **Field keys.** `issue_date`, `issuer`, `contact`, `confirmation`, `persons`, `persons_annex`, `white_paper`, `member_states`, `applicable_law`, `executive_summary`, `crypto_asset`, `not_emt`, `not_art`, `financial_instrument`, `deposits`, `funds`, `other_exclusions`, the seven items of Art. 2(4), points (d) to (j) (`securitisation`, `insurance`, `pension_product`, `occupational_pension`, `individual_pension`, `pepp`, `social_security`), and `additional_information`.
- **Rules** (`rules/explanation.py`, logic in `linter.py`, text helpers in `explanation_fields.py`), in the order of Annex A:

  | Rule | Field | Severity | Checks |
  |---|---|---|---|
  | `EXPLANATION.ISSUE_DATE` | 1 | MAJOR | a calendar date |
  | `EXPLANATION.ISSUER` | 2, 3 | MAJOR | a name, an e-mail address and a telephone number |
  | `EXPLANATION.CONFIRMATION` | 4 | MAJOR | an affirmative answer without a negation |
  | `EXPLANATION.PERSONS` | 5 and the annexed table | MAJOR | an answer, an e-mail address and a telephone number for the point of contact, and every LEI-like code well formed with valid check digits |
  | `EXPLANATION.WHITE_PAPER_DATE` | 6 | MAJOR | a calendar date |
  | `EXPLANATION.MEMBER_STATES` | 7 | MAJOR | a Member State by name or code, or all of them |
  | `EXPLANATION.APPLICABLE_LAW` | 8 | MAJOR | an answer that names a law or a Member State |
  | `EXPLANATION.EXECUTIVE_SUMMARY` | 9 | MAJOR | a classification as a crypto-asset other than an ART or EMT |
  | `EXPLANATION.CRYPTO_ASSET` | 10 | MAJOR | 40 words, the value or right, the DLT, its transfer or storage |
  | `EXPLANATION.NOT_EMT` | 11 | BLOCKER | 40 words, the official currency, the stable value, a cross-reference to the white paper |
  | `EXPLANATION.NOT_ART` | 12 | BLOCKER | 40 words, the stable value, another value or right, a cross-reference to the white paper |
  | `EXPLANATION.NOT_FINANCIAL_INSTRUMENT` | 13 (a) | BLOCKER | 40 words, a legal source, the ESMA Guidelines under Art. 2(5), transferable securities and money-market instruments |
  | `EXPLANATION.NOT_DEPOSIT` | 13 (b) | BLOCKER | 30 words, a legal source, the deposit |
  | `EXPLANATION.NOT_FUNDS` | 13 (c) | BLOCKER | 30 words, a legal source, funds |
  | `EXPLANATION.OTHER_EXCLUSIONS` | 14 | BLOCKER | each of points (d) to (j) answered under its own label, or named in the brief explanation |
  | `EXPLANATION.WHITE_PAPER_CONSISTENCY` | 5, 6 with the white paper | MAJOR | the white paper is a Title II white paper, field 6 gives its notification date, and each LEI of the persons appears in it |

  BLOCKER here means that an open finding should keep the white paper from being notified until it is cured: Art. 8(4) itself requires the explanation of points (a) to (c), which the BLOCKER rules read. The other fields come from the template of the guidelines, which apply on a comply-or-explain basis (Art. 16(3) of the ESA Regulations), so their rules are MAJOR.
- **Fail closed.** A field that is empty, holds only placeholders or the template's guidance, or is not found is Missing; "N/A" is a short answer under review. A file in which no label is recognised gets an extraction note, and every rule is Missing.
- **Not run.** Without `--whitepaper`, `EXPLANATION.WHITE_PAPER_CONSISTENCY` gives no finding (`runs_on`), the report adds one note and the `--json`, SARIF and summary outputs name it under `not_run`, as for `MARKETING.CONSISTENCY`.
- **Outputs.** The text report names the document and Art. 8(4) MiCAR in its header and footer; the JSON report and the SARIF run properties add `document_kind: "explanation"`. No issue message quotes draft text, so no rule joins `DRAFT_ECHO_RULES`. The review table, bundle, coverage, audit log, manifest, remediation, workspace, collaboration, batch, parity and modification modes refuse `--explanation` with exit 2. `--marketing` and `--explanation` exclude each other.
- **Citations.** `citations.py` gains `GUIDELINE_URLS` beside `ACT_URLS`, with one entry, `JC/GL/2024/28`, linked to the ESAs' English final report, and renders "Gemeinsame Leitlinien … Anhang A" as "Joint Guidelines … Annex A". Guidelines have no CELEX number, so the citation watch, which polls the Publications Office for each act of `ACT_URLS`, does not cover them; a revision of the guidelines needs checking by hand.
- **No never-pass gate.** An explanation that meets every check passes, and `--strict` exits 0 on it.

## Consequences

- Sixteen new rule IDs under `EXPLANATION.*`, which collides with no other namespace, with generated rule pages (`SOURCE_MODULES["EXPLANATION"]`) and a "not yet run against a real explanation" note (`UNTESTED_REGIMES`).
- The checks read wording, never the legal analysis: a pass means that the field answers with the listed elements, not that the classification is right. The ESMA Guidelines under Art. 2(5) and the standardised test of the Joint Guidelines are not applied.
- The field splitter reads labels at the start of a line, and labels and guidance are compared on their letters and digits alone, so a word a PDF breaks at a line end, a wrapped table cell, other punctuation and up to three lines of other text inside a guidance sentence (a page's running header, a label in the column beside it) do not stop the template's text from being taken out. On 2026-12-15 the blank template of Annex A, read as PDF in English (the ESAs' final report) and in German (JC 2024 28), gave no pass: in English 14 checks were Missing and 1 at Review, in German 12 Missing and 3 at Review, the Reviews coming from the document's running page header and from item labels of Art. 2(4), points (d) to (j), without an answer. Text converted with its columns side by side (`pdftotext -layout`) interleaves labels and guidance; the fragments it leaves send fields to Review, never to a pass. DOCX, Markdown, HTML and JSON keep their order. Fields under headings of the drafter's own wording are not found and report Missing, with an extraction note naming them.
- The address the template asks for in fields 2, 3 and 5, the regulated status and the Member State of establishment in the annexed table, and the attached copy of the white paper are not checked. Names of persons are not compared with the white paper; LEIs are.
- The playground does not offer the checks. The GitHub Action runs them with `extra-args: --explanation --whitepaper <path>`.

## Non-negotiables check

- No model and no network call: the checks are regular expressions and comparisons on local text.
- Fail closed: a field that is not found, empty, a placeholder or template guidance only is Missing; the consistency check does not pass without a white paper, it does not run, and with one it is Missing when neither field 6 nor the persons hold an answer.
- Outputs without draft text: no issue message quotes the explanation or the white paper.
- A pass is never described as compliance: the report says "All checked items present. Lawyer review still required."
