# 0016. A severity threshold for the exit code: `--fail-on`

Status: Accepted (2026-12-23). `--fail-on` is built as described here and listed under "Unreleased" in `CHANGELOG.md`. Any change to an exit code is an owner decision ([ADR 0008](0008-strict-exit-codes.md)).

## Context

`--strict` is the only gate of the CLI and the Action, and it reads BLOCKER findings only. Until [ADR 0010](0010-strict-signoff-file.md) that made little difference in practice, because the never-pass gates kept every strict run on a white paper red. With a sign-off file a strict run can now exit 0 while MAJOR findings are open. A team that wants to hold the build until those are cured has no flag for it and has to read the JSON report in a script of its own.

Severity is ranked BLOCKER, MAJOR, MINOR (`docs/rule-extension-guide.md`, "Severity Contract"). Only white papers for crypto-assets other than ARTs and EMTs run MINOR rules (Annex I Part C, `ANNEX_I.C` and its point rules).

## Options

1. **Keep `--strict` only.** A stricter gate stays a script outside the linter.
2. **`--fail-on blocker|major|minor`, with `--strict` as the level `blocker`.** The run exits 1 when a finding of that severity or above is open.
3. **A score with a minimum.** A number would weigh findings against each other and could be read as a grade of the white paper. The linter does not decide whether a white paper is compliant.

## Decision

Option 2.

- **Levels.** `blocker` counts BLOCKER findings, `major` BLOCKER and MAJOR findings, `minor` every finding. A finding counts when its status is review or missing. Another value exits 2.
- **`--strict`.** `--strict` equals `--fail-on blocker` and keeps its exit codes. Given together, the lower severity applies. Every level counts BLOCKER findings, so `--fail-on` can add findings that fail a strict run and cannot take one away.
- **Sign-off.** A never-pass gate that a sign-off file acknowledges for this file version is left out at every level, as ADR 0010 sets for `--strict`. Without a matching entry it fails every level. No other finding can be acknowledged.
- **Directories.** The conditions of ADR 0008 apply at every level: a file that could not be linted, and a run that linted no file, exit 1. `--coverage` changes only what is printed.
- **Modes.** The level applies to a single file, `--marketing`, `--explanation`, directories, `--compare-review-table-output` and the workspace, collaboration and workflow modes. `--parity-output` and `--modification-output` exit 2 with it: their differences and checks carry no severity, so a level would have no meaning there. `--strict` works in both as before.
- **Outputs.** No report, schema or CI output changes, and none names the level. The batch and portfolio reports keep their blocker counts; the exit code is taken from the reports they are built from.

## Consequences

- Without `--fail-on` no exit code changes, so `@v1` users of the Action see no difference. After a release that contains the flag they can pass it through `extra-args: --fail-on major`; the Action inputs stay as they are. With the default `strict: 'true'` the lower severity applies, and with `strict: 'false'` the level alone decides.
- A rule that did not run has no finding (ADR 0005), so it counts at no level, as under `--strict`. A draft without field numbers is therefore not failed for the point rules and field-only template rules it did not run.
- `--signoff` takes one white paper file. On a directory, in a comparison and in the workspace, collaboration and workflow modes the format gate therefore stays open in every white paper, and every level exits 1, as `--strict` does.
- For ART and EMT white papers, marketing communications and explanations, `minor` gives the same result as `major` as long as they run no MINOR rule.
- Some MAJOR and MINOR rules check content that a white paper needs only in some cases. `ANNEX_I.B` (MAJOR) stays open where the issuer is the offeror and Part B says so in a few words, `ANNEX_I.C` (MINOR) where no operator of a trading platform draws up the white paper and Part C says so in a few words, and `ANNEX_III.SAFEGUARDING` (MAJOR) where an e-money token white paper has no text on safeguarding, which no Annex III item asks for. A sign-off file cannot acknowledge these rules, so such a run exits 1 at `major`, or at `minor` for `ANNEX_I.C`, until the section holds the text the rule looks for.
- `tests/test_fail_on.py` pins the exit codes per level, with and without an acknowledged gate, and the conditions of ADR 0008 at each level.

## Non-negotiables check

- Exit codes: only a run that names the new flag can end with another code than before.
- Fail closed: no level lets a run pass that `--strict` fails, and the never-pass gates still never pass.
- No verdict: the flag sets an exit code and gives no score or grade.
- No model and no network call in the checking path.
