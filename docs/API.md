# API & CLI Reference

The package exposes a Python CLI, `micar-lint`, and a small programmatic API around `load_whitepaper`, `lint_whitepaper`, and report renderers.

Install it from PyPI with `pip install micar-whitepaper-linter`. The import package is `micar_linter`; the CLI is also available as `micar-whitepaper-linter`.

## CLI

```bash
micar-lint <file_path> [options]
```

Supported options:

- `--json`: print the validation report as JSON. Its `not_run` list names the rules that did not run: on a draft without field numbers, the point rules and the field-only template rules, which run only on drafts in the numbered-field layout. They have no entry in `findings` and count in no summary figure; one entry in `warnings` says how many point and template checks did not run. Where a draft declares its type in the type field of the template, an entry in `warnings` says so and that the checks ran under it, and where the wording reads as another regime or `--type` states another one, it says that too; where a type field declares no type, an entry says why (ADR 0011). No other key shows where the regime came from. The coverage matrix that `--coverage-output` writes carries the same `not_run` list; the `--coverage` console table does not list these rules. Each finding's `qa_references` lists the ESMA and EBA Q&As linked to its rule, and the top-level `document_qa_references` those on when the document is required and who is responsible for it; each entry gives `authority`, `number`, `subject`, `answered`, `url` and `relevance`, the lists can be empty, and they change no status ([ADR 0014](adr/0014-esma-eba-qa-references.md)).
- `--citation-style en|de`: citation style in the text report, English EU style (`Art. 6(7) MiCAR`, default) or the canonical German form (`Art. 6 Abs. 7 MiCAR`). JSON output always carries both.
- `--type other|art|emt`: regime of a single PDF, DOCX, Markdown or XHTML draft. It overrides the type the draft declares in the type field of the template (F.4 OTHR, B.7 ARTW, B.4 EMTW; ADR 0011), with a note in `warnings` where the two differ. Required for XHTML in the numbered-field layout, whose regime is never inferred from its wording, unless the draft declares its type. A JSON draft states its own `type`.
- `--strict`: exit with status `1` when blocker findings are open. For a directory, also when a file could not be linted or no file was linted ([ADR 0008](adr/0008-strict-exit-codes.md)).
- `--fail-on blocker|major|minor`: exit with status `1` when a finding of that severity or above is open, that is, its status is review or missing ([ADR 0016](adr/0016-fail-on-severity.md)). `major` counts BLOCKER and MAJOR findings, `minor` every finding; only white papers for crypto-assets other than ARTs and EMTs run MINOR rules (`ANNEX_I.C` and its point rules). `--strict` is the same as `--fail-on blocker`, and given together the lower severity applies. A gate that `--signoff` acknowledges is left out at every level, a rule listed under `not_run` counts at none, and on a directory every level keeps the conditions of `--strict`. The modes for several white papers take no `--signoff`, so the format gate makes every level exit 1 there, as it does with `--strict`. It changes no output. It applies wherever `--strict` does, except with `--parity-output` and `--modification-output`, whose differences and checks have no severity: there it exits 2, as any other value does everywhere. Not in 1.4.0, the release `@v1` points to.
- `--marketing`: check the file as a marketing communication under Art. 7 MiCAR (crypto-assets other than ARTs and EMTs) instead of a white paper ([ADR 0009](adr/0009-marketing-communications.md)): JSON with a `text` value (and optional `title`; `type` must be `other`), Markdown, text, HTML, XHTML, DOCX or PDF. It runs the five `MARKETING.*` rules and works with `--json`, `--strict`, `--fail-on`, `--lang`, `--citation-style` and the CI outputs; the other output modes, directories and several paths exit 2, and so does `--type art` or `emt` (Art. 29 and 53 MiCAR are not covered). The JSON report and the SARIF run properties add `"document_kind": "marketing_communication"`.
- `--explanation`: check the file as the explanation under Art. 8(4) MiCAR that accompanies the notification of a white paper for a crypto-asset other than an ART or EMT, against the template in Annex A to the Joint Guidelines JC/GL/2024/28 ([ADR 0013](adr/0013-art-8-4-explanation.md)): JSON with a `sections` object keyed by the field keys of ADR 0013 (and optional `title`, `language`; `type` must be `other`), or Markdown, text, HTML, XHTML, DOCX or PDF, which is split into the fields of Annex A by their English or German labels. It runs the sixteen `EXPLANATION.*` rules and works with `--json`, `--strict`, `--fail-on`, `--lang`, `--citation-style` and the CI outputs; the other output modes, directories and several paths exit 2, and so do `--marketing` and `--type art` or `emt`. The JSON report and the SARIF run properties add `"document_kind": "explanation"`.
- `--whitepaper <path>`: with `--marketing`, the white paper the communication must be consistent with (Art. 7(1)(c) MiCAR), loaded as a Title II draft; a JSON white paper of another type exits 2. Without it, `MARKETING.CONSISTENCY` does not run and is listed under `not_run`. With `--explanation`, the white paper the explanation refers to, loaded with the regime it states or declares (ADR 0011; a numbered-field draft that declares none is read as other); `EXPLANATION.WHITE_PAPER_CONSISTENCY` compares its regime, notification date and LEIs with the explanation, and without it does not run and is listed under `not_run`. Without `--marketing` or `--explanation` it exits 2.
- `--signoff <path>`: a sign-off file ([ADR 0010](adr/0010-strict-signoff-file.md)) that acknowledges the never-pass gates `COMMON.IXBRL_TAGGING` and `ANNEX_II.G.DEPOSIT_FLOOR_REVIEW` for one version of a single white paper file. JSON: `{"schema": "micar-whitepaper-linter.signoff.v1", "acknowledgements": [{"rule_id": ..., "sha256": ..., "reviewer": ..., "date": "YYYY-MM-DD", "note": ...}]}`, where `sha256` is the SHA-256 of the linted file in lower-case hex. An entry for another rule, or a file that breaks the schema, exits 2; an entry for another file version, or for a gate without an open finding, adds a warning and does nothing. An acknowledged finding keeps its status, and neither `--strict` nor `--fail-on` counts it. The JSON report adds `acknowledged` and `summary.open_blockers`; SARIF marks acknowledged results (`properties.acknowledged`) and lists their rule IDs in the run properties. Directories, several paths, the comparison, workspace, collaboration and workflow modes, `--marketing` and `--explanation` exit 2 with it.
- `--lang en|de|auto`: force rule matching language in a single-file run; a directory run, `--compare-review-table-output` and the workspace, collaboration and workflow modes (`--workspace-output`, `--collaboration-bundle-dir`, `--workflow-action`) detect each file's language. Defaults to `auto`.
- `--audit-log <path>`: write a markdown compliance review log.
- `--remediation-output <path>`: write `micar-whitepaper-linter.remediation-report.v1`.
- `--coverage-output <path>`: write a JSON disclosure coverage matrix.
- `--coverage`: print a coverage table to stdout instead of the report in a single-file run; with `--review-bundle-dir` it is ignored and the report prints. Output files, `--strict` and `--fail-on` still apply.
- `--review-table-output <path>`: write the review table, including playbook review data.
- `--compare-review-table-output <path>`: compare multiple local draft review tables by rule id and source hash.
- `--review-bundle-dir <path>`: write checklist, remediation, coverage, review table, sign-off and manifest files.
- `--manifest-output <path>`: write `micar-whitepaper-linter.artifact-manifest.v1`.
- `--sarif-output <path>`: write a SARIF 2.1.0 log of open findings for code scanning (see below).
- `--summary-output <path>`: write a Markdown table of open findings, e.g. for `$GITHUB_STEP_SUMMARY`.
- `--annotations-output <path>`: write GitHub workflow annotation commands for up to 10 open findings.
- `--batch-output <path>`: required on a directory run unless `--portfolio-output` is given; writes a JSON batch review pack. Its summary counts `supported_files` and `blocked_files`, and in `failed_files` the files that could not be linted, such as numbered-field XHTML that declares no type in its type field, whose regime a directory run cannot take from `--type`.
- `--portfolio-output <path>`: on a directory run, writes `micar-whitepaper-linter.portfolio-report.v1` for trading-platform portfolios (Art. 143(2)(b) MiCAR), checking operator LEI/section/contact consistency, predefined-text consistency across same-regime numbered-field files, duplicate primary DTIs across files and open blockers aggregated by rule (`blockers_by_rule`). Contains hashes and fingerprints only, no raw draft prose; can be combined with `--batch-output`, `--strict` and `--fail-on`.
- `--parity-output <path>`: compare two or more language versions of one white paper, given as the input paths, and write `micar-whitepaper-linter.language-parity.v1` (Art. 6(9), 19(8) and 51(8) MiCAR; Guidance 1.1.2 of ESMA's MiCA Reporting Manual v1.0, under which each language version is a separate iXBRL file, consistent in content and tagged with the same taxonomy elements). It reports, as `differences`, a regime that differs between the files; a template field (numbered-field layout) or section (any other layout) that one version answers and another leaves empty, marks not applicable or lacks (`answer_state`); a field with a data type or closed list whose value differs once read in a form that does not depend on the language, so that `1.000.000 EUR` matches `EUR 1,000,000` and `falsch` matches `false` (`field_value`); and, for Inline XBRL files, an element of the ESMA MiCA taxonomy tagged a different number of times (`tagged_element_count`), a fact that is no text with a different value (`tagged_value`), a different number of facts outside the known taxonomy, and different entity identifiers or periods in the contexts. Values that cannot be read, such as a date in another form than YYYY-MM-DD or a fact with a transformation other than the fixed values, are listed under `values_not_compared`. Free text is compared by presence only. The report holds paths, hashes, regimes, languages, field numbers, section keys, taxonomy element names, data types and counts, never draft text or a value from the draft. `--type` applies to every file and `--json` prints the report; with `--strict` the run exits 1 on a difference, on a file that could not be loaded or when fewer than two loaded. One path, a directory, `--lang`, `--fail-on` and the other output modes exit 2.
- `--previous <path>` and `--modification-output <path>` (together): compare a modified white paper, the input path, with the version it modifies and write `micar-whitepaper-linter.modification-report.v1`. `changes` lists by field number (numbered-field layout) or section key (other layouts; only keys a rule reads or a loader fills, others counted under `unrecognised_sections`) what `changed`, what is `answered_now`, what is `no_longer_answered` and other changes between empty, not applicable and absent. `checks` gives each check with the status `pass`, `review` or `not_checked`, its basis and a message: the regime; the type of submission (F.5, B.8 or B.5 of Implementing Regulation (EU) 2024/2984 gives MODI); a later date of notification and publication date (Art. 12(7) MiCAR for Title II; fields 01 or I.01 and F.10, B.12 or B.9); the order of the information of the fields or sections both versions hold (Art. 12(4) MiCAR; Art. 25(2) for ARTs; not checked for EMTs, Art. 51(12)); unchanged predefined texts; listed English or German wording on the reasons for the modification or the significant new factor, material mistake or material inaccuracy (Art. 12(2), (3) and (6), Art. 25 or Art. 51(12) MiCAR; the reasons may stand outside the white paper, so their absence goes to review); and an XHTML file for a modification notified since 23 December 2025 (ESMA Q&A 2845). Whether a change is significant stays the reviewer's call. The report holds paths, hashes, regimes, field numbers, section keys, submission codes and statuses, never draft text. `--type` applies to both files and `--json` prints the report; a file that cannot be loaded exits 1; with `--strict` a check for review exits 1. One flag without the other, several paths, a directory, `--lang`, `--fail-on` and the other output modes exit 2.
- `--workspace-output <path>`: write a local white paper vault, interactive review table and reusable playbook.
- `--collaboration-bundle-dir <path>`: write the collaboration sidecar, document change set and supervised workflow pack.
- `--workflow-action validate|inspect|run`: `validate` checks the workflow pack built from the drafts (schema ids `workflow.definition.v1` and `workflow.run.v1`, required keys, `external_action_allowed` false throughout, the run's definition snapshot among the definitions, a run status that follows from the lint blockers, pending review cells and sidecar staleness, a pending count that matches the decisions, and an export gate closed while blockers or pending cells remain) and prints a one-line summary, or lists the problems on stderr and exits 2; `inspect` prints the pack as JSON; `run` reports the run status (`run` needs `--collaboration-bundle-dir`).
- `--version`: print the package version.

### CI outputs

`--sarif-output`, `--summary-output` and `--annotations-output` render the same report for CI. They contain rule IDs, statuses, severities, English citations, line numbers and links to the [rule pages](https://sebastianfoerste.github.io/micar-whitepaper-linter/rules/), never draft text: the issue messages of `COMMON.IXBRL_TAGGING`, `ANNEX_II.G.DEPOSIT_FLOOR_REVIEW`, `COMMON.LEI_CHECK_DIGITS`, `COMMON.LEI_CONSISTENCY` and `MARKETING.CONSISTENCY`, which can quote the draft, are replaced by a fixed sentence, and the summary names the file path instead of the draft title. Each output is byte-reproducible (no timestamps). SARIF lists every rule run and one result per open finding; a rule that did not run (a field-level rule on a draft without field numbers) is not listed, and the run's `properties.not_run` names it, while the job summary counts such rules in one fixed sentence; levels follow severity (BLOCKER `error`, MAJOR `warning`, MINOR `note`). They change no status, severity or exit code. The text and JSON reports on stdout are unchanged and still include draft content such as the title. Design notes: [ADR 0001](adr/0001-ci-outputs-sarif-mapping.md).

Input format is detected from the file extension by `load_whitepaper`: `.json`, `.xhtml`, `.html`, `.pdf` and `.md` work with the base install; `.docx` needs the optional `docx` extra. An `.xhtml` or `.html` file that is a saved iXBRL viewer page is unpacked in memory before the checks, up to 8 MB.

### Reserve-floor characterisation

For ART JSON drafts, the reserve-floor check reads three nullable, draft-supplied assertions:

- `references_official_currency`
- `art_significant`
- `article_45_7b_required_by_authority`

Each value must be a JSON boolean. Missing, null or malformed values produce `REVIEW`. The third assertion is used only for a non-significant ART that references an official currency. A determined candidate threshold with no percentage evidence produces `MISSING`; any extracted percentage produces `REVIEW`. The check never returns `PASS` and never decides whether the draft meets a threshold.

The reserved fields `reserve_characterisation_reviewed_by` and `reserve_characterisation_reviewed_on` are ignored. Draft input cannot supply trusted reviewer identity or approval. Generated reports label all characterisation fields as draft assertions pending lawyer confirmation.

## Reviewer Artifacts

```bash
uv run micar-lint examples/incomplete.json \
  --audit-log /tmp/micar-incomplete-audit.md \
  --remediation-output /tmp/micar-incomplete-remediation.json \
  --review-table-output /tmp/micar-incomplete-review-table.json \
  --manifest-output /tmp/micar-incomplete-manifest.json
```

The review table projects rule findings into rows with blocker status, remediation, citation, source anchor, reviewer decision state, export gate, review cells, playbook metadata and Word-style suggested-edit metadata. Review bundles include `review-table.md` alongside JSON outputs, and artifact manifests record each output role. When the report has warnings, such as the loader's extraction notes, unrecognised section keys or the note that the field-level checks did not run on a draft without field numbers, the audit log, `review-table.md` and `reviewer-signoff.md` list them under "Extraction Notes" before their results. The manifest records source and output SHA-256 digests, missing output warnings, blocker rule IDs and export eligibility metadata. It is an integrity aid for local review. It is not a filing approval, legal opinion, or external publication authority.

## Python API

```python
from pathlib import Path

from micar_linter.linter import lint_whitepaper
from micar_linter.report import render_json, render_text
from micar_linter.whitepaper import load_whitepaper

whitepaper = load_whitepaper(Path("examples/art-stablecoin.json"))
report = lint_whitepaper(whitepaper)

print(render_text(report))
print(render_json(report))
```

Use `micar_linter.artifact_manifest.build_artifact_manifest`, `micar_linter.remediation.build_remediation_report` and `micar_linter.review_table.build_review_table` when a workflow needs machine-checkable provenance, remediation metadata or rule-by-rule review rows.
