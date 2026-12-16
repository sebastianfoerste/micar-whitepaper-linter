# Competitive update and feature candidates (November 2026)

> **Run.** Research ran on 2026-11-25 and updates the [October landscape](https://github.com/sebastianfoerste/micar-whitepaper-linter/blob/95c6d68610dad075e6c8377430f9d7cbddba8a07/docs/research/2026-10-competitive-landscape.md). Unlike the October run, this session reached ESMA, EBA, the FCA, the CSSF, the FMA, GitHub and most vendor sites, so most October facts tagged **Claimed** could be read at source. EUR-Lex itself answered HTTP 202 with an empty body; the MiCAR text was read in the Official Journal XHTML that the Publications Office Cellar serves for CELEX 32023R1114.
>
> **Upload log.** No file was uploaded to any checker. No sign-ups, trials, forms or vendor contact.
>
> **Scope note.** Statements about named products are limited to what the cited source shows on the access date. Solidcheck, Witness Compliance, easyMiCA, Workiva and Whitepaper Grey were not re-checked. This document is not a review of any vendor and not legal advice.

Evidence tags as in October: **Observed** (read at source in this run), **Claimed** (press or listing only), **Inferred** (own reasoning). Access date 2026-11-25 throughout.

## 1. Conclusion

The format and completeness layer of a white paper is converging on ESMA's own validation, which ESMA says already covers "a substantial part" of the completeness and format checks. The content layer has no reviewer at all: Title II white papers are not approved, and ESMA links the missing "duly notified" criteria to low-quality information. The two companion documents of every Title II notification, the marketing communications and the explanation under Art. 8(4) MiCAR, have no published checker either. The linter's next features should therefore extend its cited, deterministic content checks to those companion documents, and add ESMA's structural filing checks under the existing format gate.

## 2. What changed since October

| Product | October | November finding | Tag |
|---|---|---|---|
| PwC Legal and Auditchain, START on Pacioli.ai | Snippets only | June 2026 flyer read: template workflows for EMTs, ARTs and other crypto-assets; real-time validation against "the full MiCAR ITS rulebook"; "gaps, inconsistencies, and non-compliant language" flagged; external Pacioli.ai Validating Node with audit trail; export to iXBRL, .xls, .pdf and .html; role-based access and version control; one dedicated instance per client (12 May 2026 article). Rule logic still unpublished | Observed |
| Bluprynt MiCA Checker | Existence unknown | Free web tool: PDF or DOCX upload, red, yellow or green per field, scope MiCA Art. 4 and 5, docs say documents "are processed locally and are not stored on servers", API planned | Observed (GitBook docs) |
| MiCA Crypto Alliance | No white paper tracker found | A White Paper Tracker is now listed ("Track and compare MiCA white papers"), next to drafting, review and audit services with "XBRL-ready formatting" | Observed |
| Crypto Risk Metrics | Snippet only | Free checker against the "MiCA White Paper Taxonomy 2025", accepts .html, .xhtml or .xml, asks for name, e-mail and consent; XBRL transposition service for lawyers and CASPs. Check logic unpublished | Observed |
| DataTracks Rainbow | Snippet only | Cloud XHTML and iXBRL generation, states "more than 1,000+ validation checks" (tagging, taxonomy, structure, filing integrity), prompts for missing data points, collaborative review with track changes, PDFs in several languages | Observed (vendor page) |
| CoreFiling | Snippet only | Word, InDesign or PDF converted to iXBRL, then "validation against the MiCA filing rules"; no check count; quote or demo only | Observed |
| NorthPoint MiCA marketing check | Not found | New: free check of marketing copy (URL or pasted text) running 5 of 40 rules (risk warnings, guaranteed returns, superlatives, identifiability, past performance), citing MiCA Art. 7 and 66, pass or fail; calls itself a heuristic screen; sells a 40-rule skill pack for Claude, Cursor and other AI tools | Observed |
| Compliora AI | Not found | AI regulatory assessment with a PDF report "from €49"; MiCA iXBRL blog post of 20 May 2026 | Observed |
| MiCA Compliance Scanner | Not found | Listed in search results; the URL returns 404 | Observed |
| Eunice | Snippet only | AI library of 1,000+ pre-filled white papers "already 50% complete", multi-agent validation, optional CMS legal review (FF News, 6 March 2025) | Claimed |
| TokenEx.Legal | Snippet only | AI assistant for drafting MiCA white papers (Product Hunt, 12 May 2025) | Claimed |
| Arelle | No MiCA plugin, issue #1898 open | Unchanged: #1898 open with no pull request; `arelle/plugin/validate` still has no MiCA plugin | Observed |
| WhitePaperXBRL | 488 hand-coded checks | Unchanged: README states 257 existence and 224 value assertions, 6 LEI checks, 1 duplicate check; inputs PDF, DOCX, ODT, RTF; live demo on Vercel; 0 stars | Observed |
| ToolOracle MiCAOracle | 18 unpublished checks | Unchanged | Observed |

Of the products above, only WhitePaperXBRL documents its rules (October landscape, A.3), and none publishes executed examples per rule. None of the pages describes a check of marketing communications against the white paper (Art. 7(1)(c) MiCAR) or a check of the Art. 8(4) explanation (Inferred from the pages read).

## 3. Regulatory and supervisory signals

- **ESMA response to the MiCA review** (30 September 2026, ESMA75-113276571-1721). Section 4.1: the five-working-day deadline for the register makes a review of each white paper impractical, and missing criteria for "duly notified" may lead to low-quality information. ESMA recommends clarifying those criteria and centralising Title II notification at ESMA, building on the register's technical validation. Section 3.5: ESMA has observed "extensive and disputable marketing activities" and asks for bans of certain practices and obligations for influencers (Observed).
- **ESMA Q&A 2845** (12 May 2026): a modified white paper triggered by a significant new factor must be machine-readable even where the original predates 23 December 2025. The entry into application of Implementing Regulation (EU) 2024/2984 is not itself a significant new factor (Observed).
- **Legacy tokens.** Art. 143(2)(b) MiCAR: trading platform operators ensure by 31 December 2027 that a white paper is drawn up, notified and published under Art. 6, 8 and 9 and updated under Art. 12 for crypto-assets admitted to trading before 30 December 2024. Art. 143(2)(a) applies Art. 7 and 9 to their marketing communications published after 30 December 2024 (Observed, OJ).
- **Notification packages.** The FMA's guide (September 2025, version 1.0) lists the white paper, the marketing communications and the explanation under Art. 8(4) as uploads, and modified marketing communications for a modification. The CSSF (page updated 3 August 2026) takes Title II notifications through eDesk, the iXBRL file zipped and the Art. 8(4) explanation as a PDF annex (Observed).
- **ESAs' joint guidelines under Art. 97(1)** (final report of 10 December 2024). Annex A is a field-by-field template for the Art. 8(4) explanation: who issues it, the white paper by its notification date, the applicable law, the purported classification, why the asset is a crypto-asset, why it is no ART and no EMT, and why it falls under none of the exclusions of Art. 2(4) (financial instrument, deposit, funds, insurance and pension products and the others listed) (Observed).
- **ESMA MiCA White Paper Reporting Manual v1.0** (July 2025). It names 21 violation codes. 19 concern the markup: `periodWithTimeContent`, `periodWithTimeZone`, `segmentUsed`, `multipleIdentifiers`, two `inconsistentDuplicate…FactInInlineXbrlDocument` codes, `improperApplicationOfEscapeAttribute`, `transformableElementIncludedInHiddenSection`, `factInHiddenSectionNotInReport`, `htmlOrXmlBaseUsed`, `executableCodePresent`, four MIME type and image codes, `undefinedLanguageForTextFact`, `taggedTextFactOnlyInLanguagesOtherThanLanguageOfAReport`, `targetAttributeUsedForMiCAContents` and `externalCssFile`. Two concern the taxonomy's formula assertions, at ERROR and WARNING severity. Guidance 1.1.2 requires each language version to be a separate iXBRL file with consistent content, tagged with the same elements. ESMA's taxonomy page still lists only the 2025 taxonomy, the validation rules workbook `mica_taxonomy_formulas_202507.xlsx` and manual v1.0 (Observed).
- **Deadlines in MiCAR.** Art. 8(5) and Art. 51(11): notification at least 20 working days before publication (Title II and EMT white papers). Art. 12(2): a modified Title II white paper at least seven working days before publication, with the reasons (Observed, OJ).
- **United Kingdom.** The FCA's admissions and disclosures rules (PS26/9) require a qualifying cryptoasset disclosure document (QCDD) for admissions to UK platforms. The FCA's regime page gives 25 October 2027 for the full scope of regulated activities, after an application window from 30 September 2026 to 28 February 2027 (Observed, FCA page).

## 4. Feature candidates

Ranked by impact, evidence and effort as in the [adaptation plan](https://github.com/sebastianfoerste/micar-whitepaper-linter/blob/95c6d68610dad075e6c8377430f9d7cbddba8a07/docs/research/adaptation-plan.md), then adjusted where reuse of existing code changes the effort. Effort: S, M, L. Every candidate keeps the non-negotiables: no model and no network call in the checking path, outputs without draft text, fail closed, a pass never described as compliance.

| Rank | Candidate | Basis | Evidence | Effort | Notes |
|---|---|---|---|---|---|
| 1 | **Marketing communications checks** | Art. 7(1)(a) to (e), 7(2) MiCAR; Art. 29 and 53 later | Observed | M | Fixed statement of Art. 7(1)(e) in its three addressee forms, English and German (reuse the matcher of `ANNEX_I.NOT_APPROVED_STATEMENT`); website, telephone and e-mail of 7(1)(d) (reuse `contact.py`); labelled as marketing (a); consistency with a given white paper (c): token name and ticker, party names, LEI, DTI, dates, prices, amounts; a marketing date before the white paper's publication date (7(2)); a Review-only list of claims of guaranteed returns or of approval. Art. 143(2)(a) extends it to legacy tokens. The fixed statement exists only in Art. 7, so the ART and EMT variants need their own reading. Needs an ADR for a second document kind and a new rule namespace |
| 2 | **Art. 8(4) explanation checks** | Art. 8(4) MiCAR; ESAs guidelines, Annex A | Observed | M | Built on 2026-12-15 under [ADR 0013](../adr/0013-art-8-4-explanation.md) (`--explanation`, with `--whitepaper` for the consistency check): sixteen `EXPLANATION.*` rules read each Annex A field (placeholders and the template's own guidance count as missing), every Art. 2(4) exclusion, the elements of the definitions and the cross-references to the white paper; the white paper date in field 6 is compared with the notification date, the LEIs of the persons with the white paper's, and the white paper's regime with Title II. Names are not compared. The guidelines link through `GUIDELINE_URLS` in `citations.py`. Not yet run against a real explanation |
| 3 | **ESMA filing checks under the format gate** (built under [ADR 0012](../adr/0012-native-ixbrl-reporting-manual-and-consistency.md)) | Reporting Manual v1.0, section 2 | Observed | M | Built in sebastianfoerste/micar-whitepaper-linter#117 (merged, 17/19) and completed on 2026-12-13 (all 19 of the 19 markup violation codes plus all four message-only codes `invalidIdentifierFormat`, `invalidIdentifier`, `scenarioContainsNonDimensionalContent` and `precisionAttributeUsed`, adding `imageDoesNotMatchItsFileExtension` for relative local images under Guidance 2.4.1 and `taggedTextFactOnlyInLanguagesOtherThanLanguageOfAReport` under Guidance 2.4.2). The gate stays never-pass, as decided on 2026-11-10 for Arelle assertions. lxml only, so the checks also run in the playground; the hidden-section code needs the taxonomy's element types. Arelle (ADR 0004) stays the route for the two formula codes |
| 4 | **Modified white paper comparison** | Art. 12(2), (4), (6), (7) MiCAR; Q&A 2845 | Observed | M | Built on 2026-12-15 (`modification.py`, `--previous <path>` with `--modification-output <path>`): lists changed fields and sections, checks the submission type (F.5, B.8, B.5: MODI), later notification and publication dates (12(7)), the order of information (12(4); 25(2) for ARTs), unchanged predefined texts, listed wording on the reasons (12(2), (6)) and the machine-readable format after Q&A 2845. Whether a change is significant stays the lawyer's call |
| 5 | **Portfolio mode for trading platforms** | Art. 143(2)(b) MiCAR | Observed (law), Inferred (demand) | M | Built on 2026-12-13 (`portfolio.py`, `--portfolio-output <path>` on directory runs): compares operator LEI, normalized operator section/contact fingerprints, predefined texts across same-regime numbered-field drafts, flags duplicate DTIs across files and aggregates open blockers by rule without leaking draft prose |
| 6 | **Future value assertions and absolute claims** | Art. 6(2) and (4) MiCAR | Observed (law), Observed (START flags "non-compliant language") | S | Built on 2026-12-15 as `ANNEX_I.FUTURE_VALUE` (Art. 6(4)) and `ANNEX_II.FUTURE_VALUE` (Art. 19(3); Title IV has no such paragraph for EMTs): review only, MAJOR, all sections, named groups, negation handling in the sentence, exempting the loss-of-value statement of Art. 6(5) and 19(4). Absolute claims under Art. 6(2) beyond the future value are not covered |
| 7 | **Notification deadlines** | Art. 8(5), 51(11) MiCAR | Observed | S | At least 20 working days between notification date and publication date (Table 2 fields 01 and F.10, Table 4 I.01 and B.9). Counts weekdays; public holidays are not counted, so a short margin gives Review |
| 8 | **Language-version parity** | Reporting Manual, Guidance 1.1.2 | Observed | S | Built on 2026-12-15 (`language_parity.py`, `--parity-output <path>` with two or more input paths): compares the answer state of every field or section, the values of typed fields read independently of the language (codes, dates, amounts, LEIs, DTIs, flags, Member States, sustainability indicators) and, for iXBRL files, the tagged taxonomy elements, the values of facts that are no text and the contexts. Free text is compared by presence only |
| 9 | **Strict mode with acknowledged gates** | ADR 0008; Fail Closed | Inferred (code) | M | `COMMON.IXBRL_TAGGING` never passes, so `--strict` exits 1 for every draft and the starter workflow runs with `strict: 'false'`. Option: an opt-in ledger outside the draft, bound to the file's hash, records who checked the iXBRL file or the deposit floor; strict then passes when every open blocker is an acknowledged never-pass gate for that exact file; outputs show "acknowledged", never "pass". Changes a principle of the adaptation plan, so it needs an owner decision and an ADR |
| 10 | **Citation watch** | Maintenance | Inferred | S | Built on 2026-12-13 (`scripts/citation_watch.py`, `scripts/citation_watch_baseline.json`, `.github/workflows/citation-watch.yml`): weekly scheduled workflow polling Publications Office Cellar for every act in `ACT_URLS` and ESMA's MiCA taxonomy pages, opening or updating a `[citation-watch]` issue on drift; offline-tested and verified live |
| 11 | **Tag-versus-text consistency** | Art. 6(10) MiCAR; Reporting Manual | Inferred (no tool found), Observed (PwC client alert, May 2026: errors in machine-readable data may give rise to civil liability) | L | Built on 2026-12-15 as `ITS.TAG_TEXT_CONSISTENCY` under [ADR 0015](../adr/0015-tag-text-consistency.md): MAJOR, numbered-field XHTML only; a map of 492 taxonomy elements to field numbers read from the ESMA MiCA Taxonomy 2025 (`CONCEPT_FIELDS`, `ENUMERATION_CODES`); reports misplaced tags, hidden texts the page does not show, tagged values that differ from the answer (flags, dates, codes, hidden numbers), scale without a magnitude word, sign without a minus, nil facts on typed answers, untagged answers and partly tagged text blocks. Tried locally on three register white papers (two carried no Table 2 fact; the third gave four fields) |
| 12 | **Word drafts in the browser, then a Word add-in** | Workflow | Inferred; START and DataTracks sell collaborative drafting (Observed) | M, then L | Browser DOCX import is specified as H5 in the adaptation plan. A Word add-in would run the same Pyodide engine inside Word, without upload |
| 13 | **UK QCDD rule set** | FCA PS26/9 | Observed (FCA page) | L | A second jurisdiction before 25 October 2027. Needs a reading of the FCA rule text and its own namespace |

**Evidence before surface.** The template and point rules have not yet been run against a real notified white paper (`CHANGELOG.md`, 1.3.0). iXBRL white papers have been required since 23 December 2025, so ESMA's register now links real ones. A new study arm that runs the field-level rules on them, committing only hashes, metadata and aggregate counts as the Title II study does, would test the 179 field-only rules (`FIELD_ONLY_RULE_IDS` in `linter.py`) before more rules are added. It needs the owner's manifest decisions (AGENTS.md, section 6). Section 7 records the local run of 25 November 2026 and its re-run of 5 December, and section 8 the run on eleven EMT white papers of 16 December 2026, with nothing committed but counts.

## 5. Not recommended

- **An MCP server.** `eu-reg-mcp`, from the same suite, already offers a `lint_micar_whitepaper` tool (its glama.ai listing, seen in search results). Keeping it in step with the linter's releases is enough.
- **Readiness scores or colour flags without published checks.** MiCAOracle and Bluprynt work this way (Observed). It breaks cited, reviewable findings.
- **Drafting or pre-filling white papers.** Eunice, TokenEx.Legal and START occupy this segment, and generated disclosure text conflicts with the no-model checking path.
- **Register or GLEIF lookups in the checking path.** They break the offline promise (ADR 0007). Register work fits `micar-register-observatory` better.

## 6. Owner decisions

On 2026-11-25:

- **Validation first:** a local run of the field-only rules on about ten public iXBRL white papers from ESMA's register, with nothing committed and totals reported back.
- **First feature:** marketing communications checks (rank 1), with an ADR for the second document kind.
- **Strict mode:** an opt-in sign-off file outside the draft, bound to the file's hash, so `--strict` can pass on acknowledged never-pass gates (rank 9); outputs show "acknowledged", never "pass". It needs an ADR, because it revises the adaptation plan's rule that a waiver keeps the exit code.
- **This note:** committed with a draft pull request.

On 2026-11-28, after the validation run (section 7):

- **Rendering fixes:** split the data-type word off the answers, accept a code followed by its description and drop running page headers, with synthetic tests, leaving the rule logic as it is. Built on 2026-12-05 (section 7).
- **Part A and the offer-only fields of Part E in admission-only white papers drawn up by the operator of a trading platform:** "N/A" stays a review prompt until the owner has read the Annex points for this case. No rule changes.

## 7. Validation run on real iXBRL white papers (2026-11-25)

A local run, nothing committed: twelve Title II entries of ESMA's interim register (`OTHER.csv`, rows updated in 2026 whose link ends in .xhtml or .html, at most two per filer), linted with `micar-lint --type other --json` at d5489fe. In 2026, 171 register rows link straight to such a file; three filers account for 148 of them.

- **Coverage.** 10 of the 12 links were numbered-field iXBRL files, and all 79 field-level findings appeared for each (790 in all: 659 pass, 97 review, 34 missing). The other 2 were landing pages, where the field rules did not run, as designed.
- **Template rules flag most often:** `ITS.FIELD_FORMATS` on 9 of 10 files, `ITS.CODE_LISTS` and `RTS.SUSTAINABILITY_INDICATORS` on 7, `ITS.PREDEFINED_TEXT` on 6, `ITS.NOTIFICATION_DATE_FORMAT` and `RTS.CLASSIFICATION_DATA` on 5. Most of these flags are false positives with four causes: a rendering that prints each field's data type before the answer ("date", "text", "textBlock", "enumeration", "boolean"; 3 files); labels or "code (description)" text where the template has a code, and display text such as "Yes" for a boolean, while iXBRL keeps the code or the value in the tag, which the checks do not read; a display date written DD.MM.YYYY (1 file); and text merged into an answer (running page headers, the next heading, and in 1 file a balance-sheet row read as field C.1). A few flags look like real defects: a wrong type code, a ticker in a DTI field and a missing functionally fungible group DTI.
- **Point rules** give 0 or 1 prompts on four files and 10 to 19 on six. Most of those come from "N/A" answers in Part A of white papers drawn up by the operator of the trading platform, and in the offer-only fields of Part E (refunds, oversubscription, transfer schedule) of white papers that seek admission to trading only. Whether those points apply to such white papers is a legal reading to settle once and encode as a condition.
- **Language.** One file in Czech: the label-based language check found no language field.
- **Fix proposals:** split a leading data-type word off each answer where most fields carry one; accept a code followed by its description; drop running headers and footers repeated on many pages; read the Inline XBRL fact behind each field (its value, enumeration member or transformed date) for the format and code checks, falling back to the visible text (rank 11); settle the Part A and Part E reading for operator-drafted admission white papers. The first three were built on 2026-12-05 (below); the Part A and Part E prompts stay (section 6).

**Re-run after the fixes (2026-12-05).** The same ten files, linted in process with `--type other` at b20b366 (before) and with the fixes (after). Nothing was committed.

| Field-level result | Before | After |
|---|---|---|
| Findings pass / review / missing (800 in all) | 663 / 102 / 35 | 642 / 123 / 35 |
| `ITS.FIELD_FORMATS` issues (files) | 117 (9) | 29 (9) |
| `ITS.CODE_LISTS` issues (files) | 25 (7) | 17 (5) |
| `ITS.NOTIFICATION_DATE_FORMAT` issues (files) | 5 (5) | 2 (2) |
| `ITS.CROSS_FIELD_CONSISTENCY` issues (files) | 5 (4) | 8 (5) |
| `RTS.CLASSIFICATION_DATA` issues (files) | 10 (5) | 12 (6) |
| `RTS.SUSTAINABILITY_INDICATORS` issues (files) | 69 (9) | 78 (9) |
| Point-rule prompts on the three files in the show case layout | 0 | 24 |

**Re-run after merging main (2026-12-06).** sebastianfoerste/micar-whitepaper-linter#120 changed `ITS.CROSS_FIELD_CONSISTENCY`, so the same files were linted again at b4eca1e (before) and with the fixes merged onto it (after). Two rows change: `ITS.CROSS_FIELD_CONSISTENCY` gives 18 issues in 9 files before and 22 issues in 8 files after, and the findings are 658 / 105 / 37 before and 639 / 126 / 35 after. The other rows stay as above.

- **Why review findings rose.** In the three files in the layout of ESMA's Excel show case export, the type word had counted as the answer, so fields answered "N/A" or left empty passed. Each added issue was checked against the field's text: the field now reads as empty, "N/A" or a date that parses. Those files now show the Part A and Part E pattern of the other files.
- **Still flagged without a defect behind it:** labels where the template has a code (E.1, E.13, E.32, F.4, F.5 in the 3 show case files, whose hidden facts hold the taxonomy's enumeration member); amounts that the export sets out in rows for currency, units and DTI, read as one answer (E.3, E.4, E.5, E.10; the same 3 files); and in one file each, display dates written DD.MM.YYYY with "Yes" for a flag, a comma as decimal separator, the next heading joined to field 01, a balance-sheet row read as field C.1, and Czech labels that the code-list check does not recognise. Reading the tagged fact (rank 11) would remove most of them.
- **Candidate defects for a lawyer's reading:** a wrong type code, a ticker in the DTI field and a venue name before the MIC (one file each); no functionally fungible group DTI in F.14 where F.13 is filled (4 files); the home Member State among the host Member States (2 files, one of them found only after the fixes); 8 weekdays between notification and publication where Art. 8(5) MiCAR asks for at least 20 working days, and contradictory utility-token classifications in D.6 and G.6 (one file each, both found only after the fixes). A starting date of offer or admission before the publication date (4 files) needs a reading where the token was already admitted to trading. Answers with explanatory text where the template types a number or a date (E.10 or E.12 on 4 files, E.28 on 3) may be real deviations from the template's data type.

## 8. Validation run on real EMT white papers (2026-12-16)

A local run, nothing committed. ESMA's interim register held no ART white paper on 16 December 2026 (`ARTZZ.csv` has its header row only), so the Table 3 checks and the Annex II rules still have not run on a real file. `EMTWP.csv` held 51 rows for 26 issuers. From those rows, eleven white papers of eight issuers were found as iXBRL or HTML files, linked directly, in a ZIP archive on the register or on the issuer's page, and linted with `--type emt` in process at 4083536 (before) and with the fixes below (after). All eleven are in the numbered-field layout and run all 45 field-level findings (495 in all).

| Field-level result | Before | After |
|---|---|---|
| Findings pass / review / missing (495 in all) | 417 / 67 / 11 | 433 / 51 / 11 |
| `ITS.CODE_LISTS` issue lines (files) | 21 (9) | 3 (3) |
| `ITS.FIELD_FORMATS` issue lines (files) | 33 (11) | 7 (5) |
| `RTS.SUSTAINABILITY_INDICATORS` issue lines (files) | 166 (11) | 61 (10) |
| `ITS.TAG_TEXT_CONSISTENCY` issue lines (files) | 14 (11) | 9 (9) |
| `ITS.CROSS_FIELD_CONSISTENCY` issue lines (files) | 21 (9) | 16 (8) |
| `ITS.PREDEFINED_TEXT` issue lines (files) | 18 (11) | 18 (11) |
| `RTS.CLASSIFICATION_DATA` issue lines (files) | 11 (2) | 11 (2) |
| `ITS.NOTIFICATION_DATE_FORMAT` issue lines (files) | 2 (2) | 2 (2) |
| Point-rule findings other than pass (files) | 12 (6) | 12 (6) |

Issue lines count every line of a finding, the closing note that names the compared field groups included.

- **Five linter bugs, fixed with synthetic tests** (`CHANGELOG.md`, Unreleased):
  1. Answers that give the name of a code ("Admission to trading", "Modify", "E-money token white paper") in place of the code. The form column of the Implementing Regulation names each code, and the ESMA MiCA Taxonomy 2025 gives the same names as the members' standard labels. `CODE_NAMES` in `template_types.py` now maps them.
  2. In the show case export's layout, heading rows, empty sub-rows and the cells that print a unit or the data type "LEI" joined the answer before them: a flag read "true E-money token issuer and DLT business association", an amount carried the next part's heading, an indicator ended in "percent". `_export_structure_rows` in `numbered_fields.py` leaves them out, and the unit cells join `_DATA_TYPE_CELLS`.
  3. A DTI field that gives one DTI per network, each after the network's name, read as malformed.
  4. Answers such as "This field does not apply.", "N/A, no cap" and "Not available." failed the format and code checks and needed a fact under the tag check. `opens_not_applicable` in `placeholders.py` reads them as not applicable; presence stays with the point and template rules. On the Table 2 files of section 7 this removes 14 `ITS.FIELD_FORMATS` issues and one `ITS.CODE_LISTS` issue in one file, all on answers of this kind.
  5. Two EMT white papers published on the starting date of the offer and got Review under Art. 51(13) MiCAR, which asks for publication "before offering the e-money token to the public … or seeking an admission to trading". A publication on the same day can meet that, so only a later publication date gives Review now (ADR 0012, amended).
- **Tags.** Six files carry 115 to 141 facts of Table 4. Two pass the tag check; four give review because S.8, or S.8 and S.11, are tagged with `@scale` by a thousand or more while the answer gives no word for that magnitude. One file binds its facts to a namespace and entry point that are not the taxonomy's, one uses the draft taxonomy of 2023 and was notified before the Implementing Regulation applied, and three are HTML that is no well-formed XML: two saved from an interactive iXBRL viewer and one web page that embeds the table. Those five give Missing, as designed (ADR 0015).
- **Candidate defects for a lawyer's reading:** the predefined text of field I.07 reworded (9 files); the publication date B.9 earlier than the date of notification in two modified white papers, which give the original white paper's publication date where B.9 asks for that of the modified white paper; the home Member State among the host Member States (3 files); B.17 written as a sentence (3 files); a token standard in B.13 where the template asks for a DTI (2 files); dates and a MIC in prose and the summary texts of I.02, I.04 and I.05 reworded (2 files of one issuer); more decimals than the indicator's format allows (2 files); sustainability indicators given per network with a total (3 files) and the energy mix S.17 as a breakdown, while the taxonomy has one element for it (1 file); S.8 and S.11 tagged with a scale of a thousand that the answer does not state (4 files).
- **Within the review margin by design:** a lead time of 21 or 22 weekdays from notification to publication (3 files), inside the margin of 20 to 24 that ADR 0012 leaves to the reviewer.
- **Tagged values (owner decision of 2026-12-16):** three files write S.10 to S.14 with a comma as decimal separator, and two give dates in prose, while the tagged facts hold the values in the form the template asks for. The owner chose to have the format checks read the tagged value where a fact exists and the text a reader sees where none does (ADR 0015, "Tagged values"). `ITS.FIELD_FORMATS`, `ITS.CODE_LISTS`, `ITS.NOTIFICATION_DATE_FORMAT` and `RTS.SUSTAINABILITY_INDICATORS` now do so, and `ITS.TAG_TEXT_CONSISTENCY` reports a hidden flag, date or code that the answer does not show and a shown number whose text does not give its fact's value. Run again the same day:
  - EMT files: the comma-decimal issues of three files are gone; S.10 in those files now fails on the decimals of its tagged ratio (a percentage tagged with scale -2 reports a ratio with 12 decimals, where the format allows 10). The tag check adds S.8 in four files whose shown amount does not give the scaled fact. In three of them the tagged amount exceeds 500 000 kWh and the shown one does not; S.10 to S.16 then count as required, and one file that leaves them empty gets seven presence issues.
  - The Table 2 file of section 7 with 217 facts: `ITS.FIELD_FORMATS` falls from 19 issues to one (a MIC given in a sentence), `ITS.CODE_LISTS` and `ITS.NOTIFICATION_DATE_FORMAT` pass, and the tag check names eleven more fields, seven flags and four codes that the answers give only in prose.

## Sources

All accessed 2026-11-25.

- MiCAR, Official Journal XHTML via the Publications Office Cellar: http://publications.europa.eu/resource/celex/32023R1114 (Art. 6, 7, 8, 12, 29, 51, 53, 143)
- ESMA response to the EC consultation on the MiCA review, 30 September 2026: https://www.esma.europa.eu/sites/default/files/2026-09/ESMA75-113276571-1721_Response_to_the_EC_consultation_MiCA_regulation_review.pdf
- ESMA press release, 30 September 2026: https://esma.europa.eu/press-news/esma-news/esma-calls-changes-make-mica-clearer-safer-and-ready-emerging-services
- ESMA Q&A 2845: https://www.esma.europa.eu/publications-data/questions-answers/2845
- ESMA MiCA White Paper Reporting Manual v1.0: https://www.esma.europa.eu/sites/default/files/2025-08/mica_taxonomy_reporting_manual_v1.0.pdf
- ESMA MiCA White Paper Taxonomy 2025: https://www.esma.europa.eu/node/220930
- ESMA MiCA page: https://www.esma.europa.eu/esmas-activities/digital-finance-and-innovation/markets-crypto-assets-regulation-mica
- ESAs' final report on guidelines under Art. 97 MiCAR: https://eba.europa.eu/sites/default/files/2024-12/f4d876e5-5351-4314-b45f-ac3cd702f95b/Joint%20ESA%20Final%20Report%20on%20Art%2097%20Guidelines%20MiCAR.pdf
- FMA, Elektronische Übermittlung von Kryptowerte-Whitepaper iSd Titel II MiCAR, version 1.0: https://webhost.fma.gv.at/epass2/documents/Einreichung_Whitepaper_Titel%20II_MiCAR.pdf
- CSSF, white papers: https://www.cssf.lu/en/white-papers/
- ESMA interim MiCA register, EMT and ART white paper files (accessed 2026-12-16, section 8): https://www.esma.europa.eu/sites/default/files/2024-12/EMTWP.csv and https://www.esma.europa.eu/sites/default/files/2024-12/ARTZZ.csv
- MiCAR Art. 51(13), Official Journal text in English and German (read 2026-12-16, section 8): http://publications.europa.eu/resource/celex/32023R1114
- FCA, cryptoasset regime policy statements: https://www.fca.org.uk/publications/policy-statements/cryptoasset-regime
- PwC Legal, START flyer (June 2026): https://legal.pwc.de/content/services/pwc-legal-flyer-micar-start-platform-june-2026.pdf; article of 12 May 2026: https://legal.pwc.de/en/news/articles/a-recap-on-micar-white-paper-machine-readability-requirements; client alert (May 2026): https://legal.pwc.de/content/services/regcore-client-alert/micar-white-paper-machine-readability-requirements-may-2026.pdf
- Bluprynt MiCA Checker docs: https://bluprynt.gitbook.io/bluprynt-docs/mica-checker
- MiCA Crypto Alliance: https://www.micacryptoalliance.com/
- Crypto Risk Metrics: https://crypto-risk-metrics.com/products/ and https://crypto-risk-metrics.com/en/mica-xbrl-checker/
- DataTracks: https://datatracks.com/?p=72659
- CoreFiling: https://www.corefiling.com/mica/
- NorthPoint: https://northpoint.fi/check/mica
- Compliora AI blog post: https://regscope-frontend.pages.dev/blog/mica-whitepaper-ixbrl-requirements-2026
- Eunice (FF News): https://ffnews.com/newsarticle/cryptocurrency/eunice-launches-ai-driven-mica-whitepaper-library-for-scalable-crypto-compliance
- TokenEx.Legal (Product Hunt): https://www.producthunt.com/products/tokenex-legal/launches
- Arelle issue #1898 and validation plugins: https://github.com/Arelle/Arelle/issues/1898, https://github.com/Arelle/Arelle/tree/master/arelle/plugin/validate
- WhitePaperXBRL: https://github.com/Loideroi/WhitePaperXBRL
- ToolOracle MiCAOracle: https://github.com/ToolOracle/micaoracle
