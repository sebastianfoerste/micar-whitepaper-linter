# 0019. Absolute claims under Art. 6(2), Art. 19(2) and Art. 51(2) MiCAR

Status: Accepted (2027-01-01). Rank 6 of the [competitive update](../research/2026-11-competitive-update.md): the future-value rules were built on 2026-12-15; absolute claims beyond the future value were left open.

## Context

Art. 6(2), Art. 19(2) and Art. 51(2) MiCAR require the information in the white paper to be fair, clear and not misleading. They list no forbidden phrases. `ANNEX_I.FUTURE_VALUE` and `ANNEX_II.FUTURE_VALUE` already cover assertions on the future value (Art. 6(4) and Art. 19(3)). Title IV has no such paragraph for EMTs.

The paragraphs were read on 2027-01-01 in the Official Journal text in English and German (OJ L 150, 9.6.2023, CELEX 32023R1114).

## Decision

Add `COMMON.ABSOLUTE_CLAIMS` (MAJOR) for every regime. It looks only for listed English and German wording that states an absolute quality a white paper cannot establish from its own text: no risk, complete safety, a guaranteed return, approval by an authority, a state guarantee, or full insurance. Matches go to Review. A negation in the six words before the match, in the same sentence, stops it. The rule reads every section and, for a document file, the text outside the sections. The finding names the wording and the sections, never the draft text.

Whether a sentence is misleading stays the practising lawyer's call. A pass is not a finding that the white paper is fair, clear and not misleading.

## Consequences

- One new rule ID. Rule pages are regenerated.
- The playground lists the rule among those that read every section.

## Non-negotiables check

- No model and no network call.
- Fail closed: no section with text other than a placeholder is Missing.
- Outputs name the listed wording, never draft text.
- A pass is never described as compliance.
