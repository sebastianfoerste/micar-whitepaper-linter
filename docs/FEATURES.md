# Features Guide: MiCAR Whitepaper Linter

This document details the functional features implemented in the MiCAR Whitepaper Linter.

---

## 1. Multiple Document Input Formats
- **Description**: Reads white papers saved as JSON, XHTML or HTML (including Inline XBRL and the numbered-field layout of Implementing Regulation (EU) 2024/2984), DOCX, PDF or Markdown. The sections of a PDF that prints the template's field numbers are read by those numbers, of any other PDF by its headings (ADR 0017). A DOCX places table text in the section then open; numbered fields in table cells run the field-level checks, and numbers printed outside cells fill the sections as a PDF does. The playground and the hosted checker import a `.docx` in the browser (ADR 0018).
- **Related Files**:
  - [src/micar_linter/whitepaper.py](../src/micar_linter/whitepaper.py)
  - [src/micar_linter/document.py](../src/micar_linter/document.py)
  - [src/micar_linter/xhtml_parser.py](../src/micar_linter/xhtml_parser.py)
  - [src/micar_linter/numbered_fields.py](../src/micar_linter/numbered_fields.py)
- **Status**: Fully Implemented.

## 2. Regime-Specific Annex Checks
- **Description**: Applies the rules for the regime of the crypto-asset: other crypto-assets (Annex I), asset-referenced tokens (Annex II) or e-money tokens (Annex III), each with the common rules of `common.py`. E-money tokens run `EMT_COMMON_RULES`, whose `COMMON.RISK_WARNING` checks the two warnings of Art. 51(4) MiCAR under the same rule ID.
- **Related Files**:
  - [src/micar_linter/rules/common.py](../src/micar_linter/rules/common.py)
  - [src/micar_linter/rules/annex_i.py](../src/micar_linter/rules/annex_i.py)
  - [src/micar_linter/rules/annex_ii.py](../src/micar_linter/rules/annex_ii.py)
  - [src/micar_linter/rules/annex_iii.py](../src/micar_linter/rules/annex_iii.py)
- **Status**: Fully Implemented.

## 3. Finding Severity Mapping
- **Description**: Each rule has one of three severities, and each finding one of three statuses. Severity belongs to the rule, not to the finding: a BLOCKER finding can be `review` and a MAJOR finding `missing`.
  - **Blocker**: an open finding should keep the white paper from notification or submission for approval until it is cured. Every BLOCKER finding that has not passed counts as a blocker and makes `--strict` exit 1; `--fail-on major` or `minor` lowers that threshold to the other severities (section 16). The draft should not enter an external review or filing workflow until the blockers are cured and a lawyer has signed off. Two BLOCKER rules never pass for a loaded draft and stay open in every CLI, Action and playground report that runs them: `COMMON.IXBRL_TAGGING` in every regime and `ANNEX_II.G.DEPOSIT_FLOOR_REVIEW` in ART reports.
  - **Major**: the rule covers a disclosure that, if incomplete, is likely to mislead or need substantive review.
  - **Minor**: a drafting gap to cure before publication; it does not gate notification.
  - **Statuses**: `missing`, `review` (present but thin, without a listed term, or otherwise flagged) or `pass`. On the generic checks, `missing` means the section is empty, absent or holds only placeholders. The rules with their own logic can also return `missing` when the section has text: `COMMON.IXBRL_TAGGING` for every draft that is not XHTML or HTML, and for a saved iXBRL viewer page; `ANNEX_II.G.DEPOSIT_FLOOR_REVIEW` when the draft's reserve characterisation determines a candidate floor and the section states no percentage; and the point rules `ANNEX_I.A.P6` and `ANNEX_III.A.P6` in a numbered-field draft when none of their three template fields holds an answer. They return `review` while one of those fields is empty, holds a placeholder or "N/A", or gives no telephone number, e-mail address or number of days, and in any other draft while the section lacks one of the three. The other point rules (`rules/points.py`, one per Annex point that a template field carries) return `missing` in a numbered-field draft when every field of the point that applies is empty or holds only placeholders, `review` when one of them is, when one is marked not applicable, or says only that the information is not known ("Unknown"; in a field with a data type or closed list the type rules report that), where the template does not ask for it "where applicable" or "if any", or when no field of an alternative holds an answer, and `pass` otherwise; a field that does not apply under the template's condition (an LEI or DTI given, a flag true or false) is not reported, and the finding names the condition. In any other draft they do not run. The template rules (`ITS.NOTIFICATION_DATE_FORMAT`, `ITS.PREDEFINED_TEXT`, `ITS.FIELD_FORMATS`, `ITS.CODE_LISTS`, `ITS.CROSS_FIELD_CONSISTENCY`, `RTS.SUSTAINABILITY_INDICATORS`, `RTS.CLASSIFICATION_DATA`) return `missing` in a numbered-field draft when none of their fields holds an answer, `review` when a field departs from the template or a cross-field/timeline invariant fails, and `pass` otherwise; on any other draft, a PDF that prints field numbers included, all but the date rule do not run: they give no finding, never a pass, and the report carries one note that names how many point and template checks did not run (as for the point rules other than `ANNEX_I.A.P6` and `ANNEX_III.A.P6`). With that characterisation missing or invalid, or with the token stated not to reference an official currency, the deposit-floor rule returns `review`, even for an empty section. The two LEI rules return `missing` only when no issuer, offeror or trading platform operator section has text other than a placeholder. When a party section has text other than a placeholder but the draft gives no LEI (for `COMMON.LEI_CONSISTENCY`, no valid LEI in a party section), they return `review`, because point 5 of each party Part allows another identifier required pursuant to applicable national law in place of the LEI; once the draft gives an LEI, a party section without one does not change the result. On the generic checks a pass means the listed terms appear, any required patterns match and no prohibited pattern does, the section is long enough (for `COMMON.SUMMARY`, without the predefined warning of the template, whose four points the summary must also contain in the template's wording, with the redemption statement of an ART or EMT summary) and, in a numbered-field draft or a PDF read by its field numbers, no field of the section holds only a placeholder; `ANNEX_II.I` also needs a redemption section that mentions no par value, apart from uses that never mean par value such as "pari passu", and `ANNEX_I.NOT_APPROVED_STATEMENT` a statement that, where it says who is solely responsible, names the offeror, the person seeking admission to trading or the operator of the trading platform (Art. 6(3) MiCAR), in a German draft in the words that field 02 of Table 2 of Implementing Regulation (EU) 2024/2984 prints. The two statement rules check an English draft for the English wording and a German draft for the German wording. The notification-date and language checks pass, however short the section is, when it names an existing date with day, month and a year from 1900 to 2099, written as in 2026-03-02, 02.03.2026 or 2/3/2026 or with the month in English or German (2 March 2026, 2. März 2026), or names an official EU language by its German name or by its English name as written or in capitals ("English", "ENGLISH", not "english"); any other text that is not only placeholders is `review`. The point rules pass when they find all three contact details. The future-value rules `ANNEX_I.FUTURE_VALUE` and `ANNEX_II.FUTURE_VALUE` read every section and return `missing` only when no section holds text other than a placeholder, `review` when they find listed wording that may assert the future value of the crypto-asset, and `pass` otherwise. `ANNEX_II.G.DEPOSIT_FLOOR_REVIEW` never passes, and `COMMON.IXBRL_TAGGING` never passes for a loaded draft. A pass is not a compliance opinion.
- **Related Files**:
  - [src/micar_linter/rules/base.py](../src/micar_linter/rules/base.py)
  - [src/micar_linter/linter.py](../src/micar_linter/linter.py)
- **Status**: Fully Implemented.

## 4. Multi-Format Report Exporter
- **Description**: Renders the report as text, JSON, a Markdown audit log or a coverage table, and writes SARIF, a job summary and workflow annotations for CI (`ci_outputs.py`).
- **Related Files**:
  - [src/micar_linter/report.py](../src/micar_linter/report.py)
  - [src/micar_linter/ci_outputs.py](../src/micar_linter/ci_outputs.py)
- **Status**: Fully Implemented.

## 5. Review Table Export
- **Description**: Adds rule-by-rule review rows with citations, blocker status, remediation, reviewer decisions and export eligibility.
- **Related Files**:
  - `src/micar_linter/review_table.py`
  - `src/micar_linter/cli.py`
  - `tests/test_review_table.py`
- **Status**: Fully Implemented. The output includes review economics, local source coverage, review cells, suggested-edit metadata, review bundle exports, `review-table.md` and blocked filing gates.

## 6. Fail-closed ART reserve-floor review

- **Description**: Extracts bounded percentage candidates from the reserve disclosure and identifies a candidate threshold under Articles 35(4), 36(4)(d), 45(3) and 45(7)(b) MiCAR. The rule always retains lawyer review and has no automatic `PASS` path.
- **Related Files**:
  - `src/micar_linter/linter.py`
  - `src/micar_linter/rules/annex_ii.py`
  - `tests/test_reserve_rules.py`
- **Status**: Fully implemented as a fail-closed review gate. Draft reviewer-name and reviewer-date fields are ignored.

## 7. Marketing communication checks

- **Description**: Checks a marketing communication against Art. 7, Art. 29 or Art. 53 MiCAR with the `MARKETING.*` rules: a marketing label, listed misleading claims, consistency of labelled names, identifiers, dates, amounts and contact details with the white paper given with `--whitepaper`, the statement that a white paper has been published with website, telephone number and e-mail address, a dissemination date on or after the white paper's publication date, the Art. 7(1)(e) statement for Title II, and the redemption statement of Art. 29(2) or Art. 53(2) for ARTs and EMTs ([ADR 0009](adr/0009-marketing-communications.md)).
- **Related Files**:
  - [src/micar_linter/rules/marketing.py](../src/micar_linter/rules/marketing.py)
  - [src/micar_linter/marketing_checks.py](../src/micar_linter/marketing_checks.py)
  - [src/micar_linter/linter.py](../src/micar_linter/linter.py) (`lint_marketing`)
  - [src/micar_linter/whitepaper.py](../src/micar_linter/whitepaper.py) (`load_marketing_communication`)
  - `tests/test_marketing.py`
- **Status**: Implemented, not yet run against a real marketing communication. The playground and the review table, bundle and other output modes do not offer it yet.


## 8. Sign-off file for the never-pass gates

- **Description**: `--signoff` reads a JSON file kept outside the draft in which a reviewer acknowledges `COMMON.IXBRL_TAGGING` or `ANNEX_II.G.DEPOSIT_FLOOR_REVIEW` for the exact file version (by SHA-256). The finding keeps its status, the outputs mark it as acknowledged, and `--strict` stops counting it, so a strict CI gate can pass once only acknowledged gates remain open. Any change to the file voids the acknowledgement ([ADR 0010](adr/0010-strict-signoff-file.md)).
- **Related Files**:
  - [src/micar_linter/signoff.py](../src/micar_linter/signoff.py)
  - [src/micar_linter/cli.py](../src/micar_linter/cli.py)
  - `tests/test_signoff.py`
- **Status**: Implemented for single white paper files; the review table, bundle and other output modes still list the gate as open.

## 9. Trading-platform portfolio mode

- **Description**: `--portfolio-output <path>` screens a directory of white papers across filings under Art. 143(2)(b) MiCAR (31 December 2027 legacy-token deadline): checks trading-platform operator LEI, operator section fingerprints and contact consistency, predefined-text consistency across same-regime numbered-field files, duplicate primary DTIs across files and open blockers grouped by rule (`portfolio.py`).
- **Related Files**:
  - [src/micar_linter/portfolio.py](../src/micar_linter/portfolio.py)
  - [src/micar_linter/cli.py](../src/micar_linter/cli.py)
  - `tests/test_portfolio.py`
- **Status**: Implemented. Emits metadata, hashes and fingerprints only without raw draft prose.

## 10. Future-value assertions

- **Description**: Art. 6(4) and Art. 19(3) MiCAR bar a white paper for a crypto-asset other than an ART or EMT, and one for an ART, from asserting the future value of the crypto-asset, other than the loss-of-value statement of Art. 6(5) or 19(4). `ANNEX_I.FUTURE_VALUE` and `ANNEX_II.FUTURE_VALUE` read every section and the text outside the sections and send listed English and German wording to review (a rising price or value, a price target or forecast, a guaranteed value, a multiple return), skipping wording that a negation in the same sentence governs. The finding names the wording and where it stands, never the draft text.
- **Related Files**:
  - [src/micar_linter/rules/future_value.py](../src/micar_linter/rules/future_value.py)
  - [src/micar_linter/value_assertions.py](../src/micar_linter/value_assertions.py)
  - [src/micar_linter/linter.py](../src/micar_linter/linter.py) (`_future_value_finding`)
  - `tests/test_future_value.py`
- **Status**: Implemented, not yet run against a real white paper. Listed wording only: a pass means none of it was found.

## 11. Language-version parity

- **Description**: Where a crypto-asset is also offered in a host Member State, the white paper is drawn up in another language too (Art. 6(9), 19(8) and 51(8) MiCAR), and Guidance 1.1.2 of ESMA's MiCA Reporting Manual v1.0 requires each language version to be a separate iXBRL file, consistent in content and tagged with the same taxonomy elements. `--parity-output <path>` with two or more input paths compares the versions: which fields or sections each answers, the values of fields with a data type or closed list read in a form that does not depend on the language, and, for Inline XBRL files, the tagged elements, the values of facts that are no text and the contexts. The report names field numbers, section keys and taxonomy elements, never draft text or values.
- **Related Files**:
  - [src/micar_linter/language_parity.py](../src/micar_linter/language_parity.py)
  - [src/micar_linter/template_checks.py](../src/micar_linter/template_checks.py) (`comparable_value`, `same_value`)
  - [src/micar_linter/cli.py](../src/micar_linter/cli.py)
  - `tests/test_language_parity.py`
- **Status**: Implemented, not yet run against real language versions. Free text is compared by presence only; a translation is not checked for meaning, and a figure in free text is not compared.

## 12. Modified white paper comparison

- **Description**: A modified white paper keeps the order of the information of the version it modifies (Art. 12(4) MiCAR; Art. 25(2) for ARTs), is notified and published with the reasons for the modification (Art. 12(2) and (6)) and is time-stamped (Art. 12(7)). `--previous <path>` with `--modification-output <path>` compares the modified white paper with the earlier version: it lists the fields or sections that changed, are answered now or are no longer answered, and checks the regime, the type of submission (MODI), later dates of notification and publication, the order of information, unchanged predefined texts, wording on the reasons and, after ESMA Q&A 2845, the machine-readable format. The report names field numbers, section keys and submission codes, never draft text.
- **Related Files**:
  - [src/micar_linter/modification.py](../src/micar_linter/modification.py)
  - [src/micar_linter/cli.py](../src/micar_linter/cli.py)
  - `tests/test_modification.py`
- **Status**: Implemented, not yet run against a real modified white paper. Whether a change is significant, and whether a modification is required, stays the reviewer's call.

## 13. Explanation checks under Art. 8(4) MiCAR

- **Description**: Checks the explanation that accompanies the notification of a white paper for a crypto-asset other than an ART or EMT against the template in Annex A to the Joint Guidelines JC/GL/2024/28 with sixteen `EXPLANATION.*` rules: the template fields, the content Art. 8(4), points (a) to (c), requires (BLOCKER), and, with `--whitepaper`, consistency with the white paper's regime, notification date and LEIs ([ADR 0013](adr/0013-art-8-4-explanation.md)). It reads wording, not the legal analysis, and does not cover the legal opinions on ARTs of Art. 17(1)(b)(ii) and Art. 18(2)(e) MiCAR (Annex B).
- **Files**:
  - [src/micar_linter/rules/explanation.py](../src/micar_linter/rules/explanation.py)
  - [src/micar_linter/explanation_fields.py](../src/micar_linter/explanation_fields.py)
  - [src/micar_linter/linter.py](../src/micar_linter/linter.py) (`lint_explanation`)
  - [src/micar_linter/whitepaper.py](../src/micar_linter/whitepaper.py) (`load_explanation`)
  - `tests/test_explanation.py`
- **Status**: Implemented, run on the blank template of Annex A in English and German, not yet run against a real explanation. The playground and the review table, bundle and other output modes do not offer it.

## 14. ESMA and EBA Q&As linked to rules and documents

- **Description**: A hand-kept map from rules and kinds of document to the ESMA and EBA Q&As whose question concerns them, read on 2026-12-15 ([ADR 0014](adr/0014-esma-eba-qa-references.md)). The text report names a linked Q&A under its finding and lists, before the warnings, the Q&As on when the document is required and who is responsible for it; the `--json` report adds `qa_references` and `document_qa_references`; the rule pages and the rule index list the links. A link gives the Q&A's number, subject, date, URL and the reason for the link, never text of the answer, and changes no status.
- **Files**:
  - [src/micar_linter/qa_references.py](../src/micar_linter/qa_references.py)
  - [src/micar_linter/report.py](../src/micar_linter/report.py)
  - `tests/test_qa_references.py`
- **Status**: Implemented. The map is kept by hand, and no watch reads the Q&A tools for new entries.

## 15. Tagged facts compared with the answers

- **Description**: `ITS.TAG_TEXT_CONSISTENCY` (MAJOR) compares the Inline XBRL facts of a numbered-field XHTML white paper with the field answers a reader sees, under Art. 2(1) and (2) of Implementing Regulation (EU) 2024/2984 ([ADR 0015](adr/0015-tag-text-consistency.md)). Each fact belongs to the field the ESMA MiCA Taxonomy 2025 gives its element. The finding names fields with a misplaced tag, a hidden text the page does not show, a value that differs from the answer, a scale or sign the answer does not show, a nil fact on a typed answer, no fact (with the names of the elements the table has for the field), or text facts covering less than half of a long answer. Since 2026-12-16 `ITS.FIELD_FORMATS`, `ITS.CODE_LISTS`, `ITS.NOTIFICATION_DATE_FORMAT` and `RTS.SUSTAINABILITY_INDICATORS` read a field's tagged date, true or false value, code or number where its facts agree, and the visible text where the field has none; this rule then reports a hidden value the answer does not show and a shown number whose text does not give its fact's value. `RTS.CLASSIFICATION_DATA` also reads the tagged code of the offer field, beside its answer.
- **Files**:
  - [src/micar_linter/tagged_facts.py](../src/micar_linter/tagged_facts.py)
  - [src/micar_linter/tag_text.py](../src/micar_linter/tag_text.py)
  - [src/micar_linter/mica_taxonomy.py](../src/micar_linter/mica_taxonomy.py) (`CONCEPT_FIELDS`, `ENUMERATION_CODES`)
  - `tests/test_tag_text.py`
  - `tests/test_tagged_values.py`
- **Status**: Implemented. Run locally on three white papers from ESMA's interim register (not committed): two carried no fact of Table 2, and the third gave four fields for review. Run locally on eleven EMT white papers from the register on 2026-12-16: six carry 115 to 141 facts of Table 4 and are read; the other five use a namespace that is not the taxonomy's, the draft taxonomy of 2023, or HTML that is no well-formed XML, and give Missing. Not yet run on an ART white paper, as the register listed none.

## 16. Severity threshold for the exit code

- **Description**: `--fail-on blocker|major|minor` sets the lowest severity whose open findings make the run exit 1 ([ADR 0016](adr/0016-fail-on-severity.md)). `--strict` is the level `blocker`; given together, the lower severity applies. A never-pass gate that a sign-off file acknowledges is left out at every level, a rule that did not run counts at none, and on a directory a file that could not be linted, or a run that linted no file, exits 1 at every level. No output names the level.
- **Files**:
  - [src/micar_linter/cli.py](../src/micar_linter/cli.py) (`fail_level`)
  - [src/micar_linter/linter.py](../src/micar_linter/linter.py) (`Report.open_at`)
  - [src/micar_linter/review_table.py](../src/micar_linter/review_table.py) (`open_rows`)
  - `tests/test_fail_on.py`
- **Status**: Implemented. The language-version and modification comparisons refuse the flag, because their results have no severity.

## 17. Verification of a review bundle

- **Description**: `micar-lint <bundle> --verify-bundle` compares the files of a review bundle with its `manifest.json`: the SHA-256 of every listed file, the manifest's overall digest and, with `--whitepaper`, the SHA-256 of the white paper the bundle was written for. Files are looked up by name beside the manifest, whatever path it records. Exit 0 only when everything matches; files the manifest does not list are named, and fail the run only with `--strict`. The manifest is not signed, so a match shows that the files are the ones it lists, not who wrote them.
- **Files**:
  - [src/micar_linter/bundle_verification.py](../src/micar_linter/bundle_verification.py)
  - [src/micar_linter/review_bundle.py](../src/micar_linter/review_bundle.py)
  - [src/micar_linter/artifact_manifest.py](../src/micar_linter/artifact_manifest.py)
  - `tests/test_bundle_verification.py`
- **Status**: Implemented. The command signs nothing and writes no file.

## 18. Language of the applied terms

- **Description**: The rules have listed terms and patterns in English and German only. The `--json` report of a white paper names the language applied and why (`rule_language`), and a warning says so where a draft of at least 100 words holds few of the common words of either language. No finding, status or exit code depends on it.
- **Files**:
  - [src/micar_linter/whitepaper.py](../src/micar_linter/whitepaper.py) (`Whitepaper.rule_language`)
  - [src/micar_linter/linter.py](../src/micar_linter/linter.py) (`other_language_note`)
  - `tests/test_rule_language.py`
- **Status**: Implemented. Terms for a further language need wording that a lawyer has reviewed, and none are included.
