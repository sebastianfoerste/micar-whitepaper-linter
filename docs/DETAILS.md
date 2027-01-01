# Detailed usage and reference

Long-form detail moved out of the README.

## Browser workbench

The linter's rules run client-side via Pyodide. Nothing you paste leaves the page.

The browser workbench accepts JSON drafts up to 1 MB, XHTML white papers up to 8 MB and Word (`.docx`) drafts up to 8 MB, includes synthetic examples for all three regimes, and presents searchable findings with citations, in the English EU style the CLI prints, and section navigation. A Word draft is parsed in the tab; the file is not uploaded. Download the current report as JSON or text, or save a copy of the draft. Editing a checked draft marks the previous results as stale and disables report export until the checks run again. Python runs in a web worker so the editor stays responsive.

For local preview, run `python3 -m http.server 8765 --bind 127.0.0.1 --directory docs` and open `http://127.0.0.1:8765/playground/`. The first runtime load needs an internet connection. The app does not persist drafts in browser storage.

## Real-world study: MiCAR Title II white papers

This repository includes a reproducible pilot study over publicly available Title II crypto-asset white papers listed in ESMA's MiCA register.

The study runs deterministic Annex I checks over a reproducible convenience sample and publishes machine-flagged candidate gaps, exact document hashes, extraction metadata and limitations. It also contains a human-review matrix of 150 document-rule cells, but no cell has been reviewed yet (0 of 150). The study therefore reports no precision, recall or prevalence figures, and the candidate flags are not reviewed legal findings.

- [`findings-summary.md`](../studies/2026-07-title-ii-annex-i-whitepaper-study/findings-summary.md)
- [`review-protocol.md`](../studies/2026-07-title-ii-annex-i-whitepaper-study/review-protocol.md)
- [`human-review-matrix.csv`](../studies/2026-07-title-ii-annex-i-whitepaper-study/human-review-matrix.csv) (review template; 0 of 150 cells completed)
- [`REVIEWING.md`](../studies/2026-07-title-ii-annex-i-whitepaper-study/REVIEWING.md) (how to fill in the matrix)

Raw white papers are not committed. Study outputs are deterministic first-pass research artifacts and are not legal advice.

## Commands

```bash
make install
make test
make demo
make check      # ruff, pytest, CLI smoke, review bundle, playground and template checks
```

Generate a review bundle from synthetic data:

```bash
uv run --extra dev python -m micar_linter examples/incomplete.json --review-bundle-dir /tmp/micar-incomplete-review-bundle
```

Check an XHTML white paper in the numbered-field layout of Implementing Regulation (EU) 2024/2984 ("A.1 Name", "A.2 Legal form"). State the regime, because it is not inferred from the wording of such a file; a draft that declares its type in its type field (F.4 OTHR, B.7 ARTW or B.4 EMTW, or the name of that type, ADR 0011), or whose Inline XBRL type fact or table entry point names one regime, is linted under that type without `--type`, and the sample has no such field:

```bash
uv run micar-lint examples/numbered-other-draft.xhtml --type other
```

A saved iXBRL viewer page packs the white paper into a script and shows it only when a browser runs that script. The linter unpacks it in memory (gzip, zlib, raw deflate or uncompressed, up to 8 MB) and checks the white paper it carries; a page in the numbered-field layout still needs `--type`. Its `COMMON.IXBRL_TAGGING` result stays Missing, because the viewer's rendering is not the XHTML document itself, and its findings point at line 1. A page that cannot be unpacked, unpacks to more than 8 MB, or packs more than one document stops with exit 1 and a message.

## Marketing communications

`--marketing` checks a marketing communication against Art. 7, Art. 29 or Art. 53 MiCAR instead of a white paper ([ADR 0009](adr/0009-marketing-communications.md)). The rules cover a marketing label in the title or the opening words, listed misleading claims, consistency with the white paper given with `--whitepaper`, the statement that a white paper has been published with a website, a telephone number and an e-mail address, a dissemination date on or after the white paper's publication date, the statement of Art. 7(1)(e) for Title II, and the redemption statement of Art. 29(2) or Art. 53(2). Without `--whitepaper` the consistency and timing checks do not run. The checks have not yet been run against a real marketing communication.

```bash
uv run micar-lint examples/marketing-other.md --marketing --whitepaper examples/other-crypto-asset.json --strict
```

```bash
uv run micar-lint examples/marketing-incomplete.md --marketing --whitepaper examples/other-crypto-asset.json
```

## Explanations under Art. 8(4) MiCAR

`--explanation` checks the explanation that accompanies the notification of a white paper for a crypto-asset other than an ART or EMT, against the template in Annex A to the Joint Guidelines JC/GL/2024/28 ([ADR 0013](adr/0013-art-8-4-explanation.md)). The file is split into the fields of Annex A by their labels in English or German, and the template's own guidance is taken out of every answer, so a copied template with no answers gives no pass. Fifteen rules always run: the date, the issuer with contact details, the confirmation, the persons on whose behalf it is issued with contact details and LEIs, the date of the white paper, the Member States, the applicable law, the executive summary, and the detailed explanations that the token is a crypto-asset, is no e-money token and no asset-referenced token (with cross-references to the white paper), and is no financial instrument, deposit or funds (with legal sources and the ESMA Guidelines under Art. 2(5)), plus the brief explanation of Art. 2(4), points (d) to (j). With `--whitepaper` a sixteenth check compares the white paper's regime, notification date and LEIs with the explanation. The checks read wording, not the legal analysis, and have not yet been run against a real explanation.

```bash
uv run micar-lint examples/explanation-other.md --explanation --whitepaper examples/other-crypto-asset.json --strict
```

```bash
uv run micar-lint examples/explanation-incomplete.md --explanation --whitepaper examples/other-crypto-asset.json
```

## ESMA and EBA Q&As

Where an ESMA or EBA Q&A concerns what a rule checks, the text report names it under the finding, with its date and link, and the rule page lists it. Q&As on when a document is required and who is responsible for it, which no rule checks, appear once per report, before the warnings. The `--json` report carries both lists. The map is kept by hand and was read on 2026-12-15 ([ADR 0014](adr/0014-esma-eba-qa-references.md)); a link points the reviewer to the Q&A and changes no status.

## Tagged facts against the answers

In an Inline XBRL white paper the same answer exists twice: as the text a reader sees and as the tagged fact a machine reads. `ITS.TAG_TEXT_CONSISTENCY` compares them in a numbered-field XHTML draft ([ADR 0015](adr/0015-tag-text-consistency.md)). It names the fields where a tag sits on another field's answer, a hidden fact holds a text or value the page does not show, a tagged true or false value, date, code or hidden number differs from the answer, a scaled number lacks its magnitude word or a negative one its minus sign, a nil fact marks a typed answer, an answered field has no fact, or text facts cover less than half of a long answer. Its messages name field numbers and, for an answered field without a fact, the elements that the regime's table of the ESMA MiCA Taxonomy 2025 has for that field; where a field has several, which of them the answer needs is not decided. `COMMON.IXBRL_TAGGING` names the elements a file uses that are outside the taxonomy, abstract or outside the regime's table. The comparison does not replace a taxonomy validator: `COMMON.IXBRL_TAGGING` stays at review.

Where a field carries facts of a kind that fits its data type, and they agree, `ITS.FIELD_FORMATS`, `ITS.CODE_LISTS`, `ITS.NOTIFICATION_DATE_FORMAT` and `RTS.SUSTAINABILITY_INDICATORS` judge the tagged value in place of the text, and an issue resting on it says so. `RTS.CLASSIFICATION_DATA` reads the tagged code of the offer field (E.1, C.1) beside the answer: ATTR in either makes it ask for a market identifier code. Text and LEI facts are not read. So that an answer written in another form than the template asks does not pass both checks, `ITS.TAG_TEXT_CONSISTENCY` reports a hidden flag, date or code whose answer shows no readable value of that kind, and a shown number whose text, scaled, does not give the fact's value. Where S.8 carries a tagged value, either reading above 500 000 kWh makes S.10 to S.16 required.

## Strict mode with a sign-off file

`COMMON.IXBRL_TAGGING` and, for ARTs, `ANNEX_II.G.DEPOSIT_FLOOR_REVIEW` never pass, so `--strict` alone fails every white paper. A reviewer who has checked them outside the linter can acknowledge them for the exact file version in a sign-off file kept outside the draft ([ADR 0010](adr/0010-strict-signoff-file.md)); `--strict` then fails only on the other open blockers. The finding stays open in every report, and any change to the draft voids the entry.

```json
{
  "schema": "micar-whitepaper-linter.signoff.v1",
  "acknowledgements": [
    {
      "rule_id": "COMMON.IXBRL_TAGGING",
      "sha256": "<SHA-256 of the white paper file, lower-case hex>",
      "reviewer": "Reviewing lawyer",
      "date": "2026-11-25",
      "note": "iXBRL file validated against the ESMA MiCA taxonomy outside the linter."
    }
  ]
}
```

```bash
uv run micar-lint whitepaper.xhtml --type other --strict --signoff signoff.json
```

In the GitHub Action, pass it with `extra-args: --signoff signoff.json`.

`--strict` reads BLOCKER findings only. `--fail-on major` also fails the run on open MAJOR findings, and `--fail-on minor` on every open finding ([ADR 0016](adr/0016-fail-on-severity.md)). A gate the sign-off file acknowledges is left out at each level, and without a matching entry it fails each level. No level lets a run pass that `--strict` fails.

```bash
uv run micar-lint whitepaper.xhtml --type other --fail-on major --signoff signoff.json
```

`--fail-on` is not in 1.4.0, the release `@v1` points to. Once `@v1` points to a release that has it, pass it in the Action with `extra-args: --fail-on major`; it applies with `strict: 'false'` too.

## Coverage caveats

The Table 2 mapping (crypto-assets other than ARTs and EMTs) has been run against public register documents. The Table 3 and Table 4 mappings follow the Official Journal text. The Table 4 mapping was run locally on eleven EMT white papers from the register in December 2026; the Table 3 mapping has not yet been run against a real ART white paper, as the register listed none. A PDF that prints the template's field numbers is read by the same mappings: its sections are filled from its numbered fields, found by number and field name, and a report note says so; its single answers are not checked, because a PDF has no table cells ([ADR 0017](adr/0017-pdf-sections-by-field-number.md)). Compare such a finding with the PDF: words of one table cell can stand in the next field. Where a white paper runs its field labels into the answers, as a conversion from PDF can, the loader recognises the English field names of the template's three tables, also in slightly other words, and splits them off; a label in another language, or worded further from the template, stays in the answer, and the report warns about those fields. The iXBRL check tests well-formedness, the Inline XBRL 1.1 namespace, the ESMA MiCA taxonomy concepts and table entry points, and the offline rules of ESMA's Reporting Manual. It does not evaluate the taxonomy's existence and value assertions, so it never reports Pass. For a saved iXBRL viewer page it does not run at all and reports Missing.

## GitHub Action

```yaml
jobs:
  micar-lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: sebastianfoerste/micar-whitepaper-linter@v1
        with:
          whitepaper: drafts/whitepaper.json
          strict: 'true'
```

Inputs:

| Input | Default | Effect |
|---|---|---|
| `whitepaper` | required | Path to a JSON, XHTML or HTML, DOCX, PDF or Markdown draft (DOCX from v1.2.0) |
| `strict` | `true` | Fail the job while BLOCKER findings are open |
| `extra-args` | `''` | More CLI arguments, e.g. `--json`, `--lang de`, or `--type art` for a draft that is not JSON |
| `summary` | `true` | Append a table of open findings to the job summary: rule, status, severity, citation, `file:line`, rule page |
| `annotations` | `true` | Annotate up to 10 open findings on the draft file (open blockers first) |
| `upload-sarif` | `false` | Upload a SARIF log to GitHub code scanning |

Output: `sarif-file`, the path of the SARIF log, for other uploaders such as reviewdog.

Versions: `@v1` follows the latest 1.x release. From v1.2.0, one tag such as `v1.2.0` marks both the Action and the PyPI package of the same version. The tags `v0.1.0` to `v0.2.1` mark package releases from before that; they are not Action versions, so do not use them in a workflow.

The job fails while BLOCKER-severity findings are open. The iXBRL format check (`COMMON.IXBRL_TAGGING`) is a BLOCKER that never passes for a loaded draft: a JSON, DOCX, PDF or Markdown draft cannot meet it, and an XHTML or HTML draft gets Review at best because tag completeness is not checked. A strict job without a [sign-off file](#strict-mode-with-a-sign-off-file) therefore fails on every draft; `strict: 'false'` (report mode) lists the findings without failing. A failing job means open blockers to review, or a draft that could not be loaded, not a legal conclusion. The summary, annotations and SARIF log carry rule IDs, statuses, citations and line numbers, never draft text or the draft title, and they change no status or exit code. The job log still prints the full text report, which includes the draft title and quoted figures such as reserve percentages; treat the log as being as sensitive as the draft. The `summary`, `annotations` and `upload-sarif` inputs and the `sarif-file` output need v1.2.0 or later. The iXBRL format check never passes, so it is listed in its own summary section and not annotated.

Line numbers point at the section key in a JSON draft or the first `h1` to `h6` heading that maps to the section in an XHTML or HTML draft, other than a heading the loader reads as part of the first-page statement; numbered-field XHTML, saved iXBRL viewer pages, DOCX, PDF, Markdown, sections absent from a JSON draft and sections with no matching `h1` to `h6` heading (one opened by a bold label, or the first-page statement found by its wording) point at line 1.

Code scanning needs extra permissions and works on public repositories, or private ones with GitHub Code Security. Uploads from fork pull requests fail with the default read-only token:

```yaml
permissions:
  contents: read
  security-events: write
steps:
  - uses: actions/checkout@v4
  - uses: sebastianfoerste/micar-whitepaper-linter@v1
    with:
      whitepaper: drafts/whitepaper.json
      upload-sarif: 'true'
```

Fastest start: the [micar-whitepaper-template](https://github.com/sebastianfoerste/micar-whitepaper-template) repo ships a preconfigured workflow in report mode (`strict: 'false'`). Click **Use this template**.

The canonical template source lives at `templates/whitepaper-starter` in this repository. The public template repository remains the release surface. The source folder holds one starter per token type in `starters/`; its `whitepaper.json` is the starter for asset-referenced tokens. Run `make template-check` to validate the starters and the workflow contract, then `make template-export` to prepare a local path-export branch for human review. The export command never pushes. The release steps are in [WHITEPAPER_STARTER_RELEASE.md](WHITEPAPER_STARTER_RELEASE.md).

## Reviewer route

For a short proof review:

1. Read `docs/launch-readiness.md`.
2. Read `docs/sample-review-bundle.md`.
3. Read `studies/2026-07-title-ii-annex-i-whitepaper-study/findings-summary.md`.
4. Inspect `src/micar_linter/rules/`.
5. Run `make check`.

This route keeps the human-review boundary visible while showing the deterministic rules, synthetic examples, and 2026 study methodology.

## Features

- Deterministic first-pass checks of MiCAR Annex I, II and III, one or more for each Part (keywords, minimum length and structure, not legal review).
- JSON, XHTML or HTML, DOCX, PDF and Markdown parsing.
- Rules-as-code severity engine.
- JSON reports for automated checks.
- Local artifact manifests and remediation reports.
- Coverage matrices, review tables, batch packs and trading-platform portfolio reports (`--portfolio-output`, Art. 143(2)(b) MiCAR).
- Comparisons without draft text: the language versions of one white paper (`--parity-output`, Guidance 1.1.2 of ESMA's MiCA Reporting Manual) and a modified white paper against the version it modifies (`--previous` with `--modification-output`, Art. 12 MiCAR).
- Review table export: rule-by-rule rows with blocker status, citations, remediation, reviewer decision state and bundle export eligibility.
- Workspace export: `--workspace-output <path>` writes a local batch vault, conditional review table and reusable review playbook. Open blockers keep filing and external-review readiness disabled.

See also [FEATURES.md](FEATURES.md), [SETUP.md](SETUP.md), [ARCHITECTURE.md](ARCHITECTURE.md).

## What the checks establish

A pass means that the section exists, meets the minimum length and contains the rule's keywords; for the LEI checks, that the LEIs found have valid check digits and the parties' LEIs agree across sections; for the notification date and the language, that the section names a calendar date or an official EU language in a form the rule page lists; for the future-value rules (`ANNEX_I.FUTURE_VALUE`, `ANNEX_II.FUTURE_VALUE`), that no listed wording that may assert the future value of the crypto-asset was found outside a negation in its sentence; for the contact details of Annex I and III Part A point 6 (`ANNEX_I.A.P6`, `ANNEX_III.A.P6`), that a telephone number, an e-mail address and a period in days are found, each in the template field that carries it in a numbered-field draft and otherwise in the `offeror` section (Annex I) or the `issuer` section (Annex III); and for the template rules, that in a numbered-field draft the predefined texts match the template's English or German wording (`ITS.PREDEFINED_TEXT`), the date of notification is written YYYY-MM-DD (`ITS.NOTIFICATION_DATE_FORMAT`, which in any other draft reads the `notification_date` section), the typed fields hold their data type (`ITS.FIELD_FORMATS`) and the fields with a closed list a code of it (`ITS.CODE_LISTS`), the sustainability indicators S.1 to S.9, S.10 to S.16 above 500 000 kWh, S.15 or S.16 for a voluntarily disclosed S.10 to S.14, and optional S.17 to S.36 with sources S.33 to S.36 are answered in their format (`RTS.SUSTAINABILITY_INDICATORS`), the field groups compared across the template agree and each MiCAR lead time from notification to publication exceeds the review margin of 20 to 24 weekdays (7 to 9 for a modified white paper), with the compared groups named in the finding (`ITS.CROSS_FIELD_CONSISTENCY`), and the register data that the Annex to Delegated Regulation (EU) 2025/421 lists without "where available" are answered in their template fields, a MIC is given where admission to trading is sought, and the DTI and the group DTI meet its Art. 3 (`RTS.CLASSIFICATION_DATA`; whether an LEI is listed in the GLEIF database, which its Art. 2 also asks, is not checked), and the Inline XBRL facts of the file agree with the answers a reader sees in the cases its rule page lists (`ITS.TAG_TEXT_CONSISTENCY`). On any draft but numbered-field XHTML, a PDF that prints field numbers included, every template rule but `ITS.NOTIFICATION_DATE_FORMAT` does not run: they give no finding, so they are neither open nor passed, and the report carries one note that names how many point and template checks did not run. For the other point rules (`ANNEX_I.A.P1` to `ANNEX_I.I.P5`, `ANNEX_II.A.P1` to `ANNEX_II.G.P5`, `ANNEX_III.A.P1` to `ANNEX_III.F.P3`), a pass means that in a numbered-field draft every template field that carries the Annex point and applies under the template's conditions holds an answer, with "not applicable" accepted only where the template asks "where applicable" or "if any"; they do not run on any other draft and are counted in the same note, never passed. It does not mean that the disclosure is correct, complete or compliant. Annex selection follows the `type` field of a JSON draft (a CLI run lints a draft without one as other, with no warning) and the regime stated for numbered-field XHTML; for other formats it is set by `--type` (in the playground, by the regime chosen for an XHTML file), or else by the type the draft declares, for a PDF by the template table it prints, or else inferred from English phrases in the text (in Markdown and heading-layout XHTML or HTML, from the section text only, not the headings); rule IDs are stable, unmatched keywords produce cited candidate flags, severity is tested, and JSON outputs can be used by review workflows without hiding the legal basis.

The tool preserves legal judgment. It flags candidate disclosure gaps and produces draft review artifacts. It does not decide whether a white paper is lawful or complete.

The reserve-floor check extracts percentage candidates and identifies the potentially applicable threshold under Articles 35(4), 36(4)(d), 45(3) and 45(7)(b) MiCAR from draft characterisation fields. It never returns `PASS`: applicability and any legal conclusion remain subject to lawyer confirmation.

## Tech stack

Python, Hatchling, uv and pytest.

## Verification checklist

- Run `make check`.
- Run `uv run micar-lint examples/art-stablecoin.json`.
- Run `uv run micar-lint examples/incomplete.json`.
- Generate a review bundle from a synthetic example.
- Confirm fixture labels are synthetic.
- Confirm report output states that the tool is not legal advice.

## Collaborative redline bundle

Run `micar-lint <draft> --workspace-output workspace.json --collaboration-bundle-dir review/` to generate a digest-bound collaboration sidecar, MiCAR playbook change set and supervised workflow pack. `--workflow-action validate` checks the pack's structure (schema ids, required keys, no external action, a run status that follows from the lint blockers and pending review cells, a closed export gate while they remain) and exits 2 listing any problem; `inspect` prints the pack; `run` reports its status and needs `--collaboration-bundle-dir`.

The tracked DOCX export is a Python API only, with no CLI flag: `export_tracked_docx(source, output, change_set)` in `micar_linter.collaboration_workspace` (`render_tracked_docx` returns the output path alone). It writes a copy of the DOCX in which each accepted change whose original text it finds where it can redline it (not, for example, across the edge of a content control or over part of a link to an external address) becomes an OOXML tracked deletion and insertion in place, and each accepted change that replaces nothing (an empty `original_text`) becomes a tracked insertion in a new paragraph after the heading that its `anchor_text` and `anchor_paragraph` name; it applies only the changes recorded for that document (`document_id` mapped through `source_digests`) and changes without a `document_id`; and it appends a change it cannot place at the end of the document as a tracked insertion alone, without a deletion, reporting the ids of the placed, unplaced and skipped changes. A change set built from a draft replaces no draft text: it records an empty `original_text` and, for a DOCX draft, the first heading that names the rule's section as `anchor_text`, with its place among the paragraphs directly in the body as `anchor_paragraph`, so its changes go under their headings, while a change for a section the draft lacks has no heading and is appended ([#59](https://github.com/sebastianfoerste/micar-whitepaper-linter/issues/59)). The source draft is never overwritten.

## Example output

Real output of `uv run micar-lint examples/incomplete.json` (a synthetic, deliberately incomplete ART draft), first three findings only:

```text
MiCAR Whitepaper Linter - Incomplete Synthetic EuroStable ART Draft
Whitepaper type: ART
==============================================================================
Pass: 3  |  Review: 13  |  Missing: 7  |  Blockers: 16

[REVIEW] [BLOCKER] COMMON.SUMMARY  Plain-language summary
           Cite:  Art. 6(7), Art. 19(6), Art. 51(6) MiCAR
           Text:  https://eur-lex.europa.eu/eli/reg/2023/1114/oj/eng
           Section: 'summary'  (4 words)
           -  Section is thin: 4 words, expected at least 80.
           -  Missing review terms: summary, key information.
           -  Warning of Art. 19(6) MiCAR, second subparagraph, not found in the template's wording: point (a) introduction; point (b) decision on the whole white paper; point (c) no offer of financial instruments; point (d) no prospectus.
           -  Right of redemption at any time (Art. 19(6), third subparagraph, MiCAR) not found: no sentence names redemption together with 'at any time'.

[MISS  ] [BLOCKER] COMMON.RISK_WARNING  Mandatory risk warning statement
           Cite:  Art. 6(5), Art. 19(4), Art. 51(4) MiCAR
           Text:  https://eur-lex.europa.eu/eli/reg/2023/1114/oj/eng
           Section: 'risk_warning'  (0 words)
           -  Section is empty or absent.

[REVIEW] [BLOCKER] COMMON.MANAGEMENT_STATEMENT  Statement by the management body on completeness, fairness, and clarity
           Cite:  Art. 6(6), Art. 19(5), Art. 51(5) MiCAR
           Text:  https://eur-lex.europa.eu/eli/reg/2023/1114/oj/eng
           Section: 'management_statement'  (1 words)
           -  Section is thin: 1 words, expected at least 40.
           -  Missing review terms: management body, complies, fair, clear, not misleading, omission.
...
```

(The `...` marks where the remaining findings and the footer were cut. Citations print in English EU style with a link to the act on EUR-Lex; `--citation-style de` prints the German form, e.g. "Art. 6 Abs. 7 MiCAR". `--json` carries both, plus the links.) XHTML in the numbered-field layout of Implementing Regulation (EU) 2024/2984 works too; state the regime, since it is not inferred:

```bash
uv run micar-lint examples/numbered-other-draft.xhtml --type other
```
