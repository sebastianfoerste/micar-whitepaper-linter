# 0004. Arelle as an optional CLI extra for taxonomy assertions

Status: Proposed. The never-pass rule for the format gate was decided on 2026-11-10 under the owner's delegation (see Decision); the extra itself is not decided.

## Context

Tag completeness is defined by the existence and value assertions of the ESMA MiCA taxonomy's formula linkbase, which this repo does not evaluate. Arelle (Apache-2.0) supports offline runs (`--internetConnectivity offline`, `--packages`, `--formula run`) (Observed in source). It has no MiCA plugin and issue #1898 for the MiCA reporting-manual rules is open (Observed). `arelle-release` 2.46.1 is a 6.1 MB pure-Python wheel but requires `lxml!=6.0.0`; Pyodide 0.28.2 ships only lxml 6.0.0 (Observed), so it cannot run in the playground as pinned. Sources, all read on 2026-10-20: Arelle/Arelle at commit `2ba2e9d96554554a79c2545219f6e5b941bb4d59` and its issue #1898, the PyPI metadata of `arelle-release` 2.46.1, and `Makefile.envs` of pyodide/pyodide at tag 0.28.2 with the `pyodide-lock.json` of the pyodide/pyodide-recipes release `0.28-20250801` that it names.

## Options

1. Do nothing; keep pointing users to a taxonomy validator.
2. An optional `arelle` extra, CLI-only: `micar-lint draft.xhtml --taxonomy-package PATH` runs the assertions offline against a package the user downloads. The repo never commits a taxonomy.
3. Re-implement assertions in Python (as WhitePaperXBRL does in TypeScript; Observed in Loideroi/WhitePaperXBRL at commit `f0dc7028e8c13ed8ccd3e322221f03b225f73a10`, read on 2026-10-20).

## Decision (proposed)

Option 2, subject to the owner's decisions:
- Decided on 2026-11-10 under the owner's delegation: `COMMON.IXBRL_TAGGING` stays never-pass, and assertion failures add issues to it, not new statuses. The status set stays `missing`, `review` and `pass`, and a clean assertion run is still not a pass of the format gate. Reasons: the formula assertions test tag existence and values only, and Arelle had no MiCA reporting-manual rules when this record was written (Context), so a clean run does not show on its own that a white paper meets the format of Art. 2 of Implementing Regulation (EU) 2024/2984; and every output reads the three statuses (`Finding.status` in `rules/base.py`, the SARIF mapping of ADR 0001 in `ci_outputs.py`, the playground and the review bundle), so a new status would change them all for what is extra detail on an open gate.
- A new extra changes `pyproject.toml` and `uv.lock` and needs this ADR accepted first.

## Consequences

Heavier install for users who opt in; filing-rule (reporting manual) checks are still absent because Arelle has none for MiCA.
Since [ADR 0012](0012-native-ixbrl-reporting-manual-and-consistency.md), the linter runs offline Reporting Manual checks of its own inside `COMMON.IXBRL_TAGGING`; the absence named here concerns Arelle only.

## Non-negotiables check

No network at run time (offline flag). No change to the never-pass rule. Locked dependencies changed only after acceptance.
