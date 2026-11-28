# 0009. Native offline iXBRL / ESMA Reporting Manual checks, Table 4 sustainability indicators, and cross-field consistency

Status: Accepted (2026-11-27)

## Context

Prior to this record, `COMMON.IXBRL_TAGGING` (`src/micar_linter/ixbrl.py`) checked only XML well-formedness, the Inline XBRL 1.1 namespace, and whether at least one fact sat in ESMA's MiCA core namespace (`https://www.esma.europa.eu/taxonomy/2025-03-31/mica/`). It did not check whether tagged concepts belonged to ESMA's closed taxonomy or the selected regime's table, whether `link:schemaRef` targeted the matching entry point, or any of the technical filing rules in the ESMA MiCA White Paper Reporting Manual v1.0 (`ESMA65-55014868-14829`, July 2025). Meanwhile, `Arelle/Arelle#1898` remains open without a pull request as of 2026-11-25, leaving no open-source validator implementing the MiCA Reporting Manual rules, and `Arelle` remains incompatible with the browser playground's Pyodide `lxml==6.0.0` runtime (ADR 0004).

Separately, the field-level checks introduced in 1.3.0 (`template_checks.py`, `point_fields.py`, `classification_data.py`) verified single fields in isolation:

- `RTS.SUSTAINABILITY_INDICATORS` checked mandatory indicators S.1 to S.9 (Table 2 of Delegated Regulation (EU) 2025/422) and threshold-triggered indicators S.10 to S.16 above 500 000 kWh (Table 3), leaving out Table 4 optional indicators S.17 to S.36 (Art. 4(3)) and the sources-and-methodologies requirement when Table 3 indicators are disclosed voluntarily at or below 500 000 kWh (Art. 4(2), second subparagraph).
- No rule verified cross-field coherence or MiCAR statutory timelines across template fields (for example, the 20-working-day notification lead time under Art. 8(5) and Art. 51(11), the 7-working-day lead time for modified Title II white papers under Art. 12(2), publication before offer/admission start under Art. 9(1), Art. 28 and Art. 51(13), subscription window and goal ordering, utility-token or issuer-differs flags, home vs host Member State overlap, or S.2 LEI agreement with party LEIs).

## Options

1. **Require Arelle as the sole technical iXBRL validator (ADR 0004 only).** Keeps `ixbrl.py` minimal, adds a heavy CLI-only optional dependency, and leaves browser playground users without Reporting Manual or closed-taxonomy checks and still without a MiCA Reporting Manual plugin in Arelle.
2. **Implement native offline ESMA Taxonomy 2025 & Reporting Manual v1.0 checks inside `COMMON.IXBRL_TAGGING` plus a new stdlib-only template rule `ITS.CROSS_FIELD_CONSISTENCY` and Table 4 sustainability coverage in `RTS.SUSTAINABILITY_INDICATORS`.** Extracts ESMA's official `mica_taxonomy_2025.zip` concept vocabulary and table linkbases into a static stdlib-only module (`mica_taxonomy.py`), runs deterministic `lxml` Reporting Manual checks in `ixbrl.py` (working offline in both CLI and Pyodide), keeps `COMMON.IXBRL_TAGGING` never-pass (ADR 0004), and evaluates cross-field/timeline checks on numbered-field drafts under ADR 0005.

## Decision

Option 2, preserving all existing status, severity, fail-closed, and privacy invariants:

- **Native iXBRL & ESMA Reporting Manual v1.0 checks (`src/micar_linter/ixbrl.py` and `src/micar_linter/mica_taxonomy.py`):**
  - `validate_ixbrl(path, whitepaper_type=None)` uses `mica_taxonomy.py` (504 concrete `xbrli:item` concepts, 215 abstract concepts, and per-table membership of 226 concepts for Table 2, 204 for Table 3, and 136 for Table 4, extracted from ESMA `mica_taxonomy_2025.zip` v1.0.0 dated `2025-03-31`) to reject abstract concepts, unknown extension concepts, cross-table concepts, and `ix:nonNumeric`/`ix:nonFraction` datatype mismatches.
  - Validates `link:schemaRef` entry points (`mica_entry_table_2.xsd` / `_3` / `_4`, rejecting `mica_all.xsd`), `xbrli:context` integrity and ISO 17442 LEI schemes/check digits (Guidance 2.1.1), whole-day `YYYY-MM-DD` context periods without time or timezone (Guidance 2.1.2), no `xbrli:segment` and dimensional-only `xbrli:scenario` (Guidance 2.1.3), and single reporting entity identifiers (Guidance 2.1.4).
  - Validates `decimals` vs `precision` (Guidance 2.2.1), inconsistent duplicate numeric and non-numeric facts across `ix:continuation` chains (Guidance 2.2.4), `@escape` (`true` for `dtr-types:textBlockItemType`, `false` otherwise; Guidance 2.2.6), `ix:hidden` rules ignoring `xsi:nil="true"` facts while rejecting non-nil text blocks and unlinked hidden facts lacking `-ix-hidden` CSS links (Guidance 2.3.1), prohibited `<base>`/`xml:base` (Guidance 2.3.2), executable code constructs, inline `<svg>`, and `data:` image MIME/magic-byte consistency (Guidance 2.4.1), inherited or assigned `xml:lang` on text facts (Guidance 2.4.2), no `target` attribute (Guidance 2.4.3), and embedded CSS / no `display:none` on visible tagged facts (Guidance 2.4.4).
  - Because ESMA Formula 1.0 existence and value assertions are still not evaluated, `validate_ixbrl` always appends `COMPLETENESS_NOTE` and `COMMON.IXBRL_TAGGING` remains never-pass (`FORMAT_GATE_RULES`, `DRAFT_ECHO_RULES`). `whitepaper.py` resolves `wp_type` before calling `validate_ixbrl(path, whitepaper_type=wp_type)`. Saved iXBRL viewer pages remain `missing` and unvalidated for format.
- **Cross-field and statutory timeline consistency (`ITS.CROSS_FIELD_CONSISTENCY`, `src/micar_linter/consistency.py`):**
  - Added to `TEMPLATE_RULES` (`rules/templates.py`), `FIELD_TEMPLATE_RULE_IDS` (now 6 field-only template rules, 7 template rules in all with `ITS.NOTIFICATION_DATE_FORMAT`), and `TEMPLATE_RULE_CHECKS` (`linter.py`) with `Severity.MAJOR` anchored to `offer_or_admission`.
  - Runs only on numbered-field XHTML drafts (ADR 0005); drafts without field numbers list it under `not_run` with no finding. Uses the standard library only so the Pyodide JSON path never pulls in `lxml`.
  - Checks notification-to-publication weekday lead times (20 working days under Art. 8(5) and Art. 51(11), 7 working days for Title II `MODI` under Art. 12(2), skipping `CORR`/`EROR`), publication before/by offer or admission start (Art. 9(1), Art. 51(13), Art. 28, skipping `MODI`/`CORR`/`EROR`), registration date vs notification date, subscription window coherence (`E.21`/`E.22`, `C.16`/`C.17`, and time-limited flag), fundraising/subscription goal ordering when currencies do not conflict, utility-token flag agreement (`05`, `D.6`, `G.6`) without duplicating `ITS.PREDEFINED_TEXT`, `B.1=false` vs Part B fields, Home vs Host Member State overlap, and `S.2` LEI agreement with party LEIs (noting Art. 6(2) of Delegated Regulation (EU) 2025/422).
- **Table 4 optional sustainability indicators & voluntary Table 3 sources (`RTS.SUSTAINABILITY_INDICATORS`):**
  - Extends `template_types.py` and `template_checks.py` with S.17 to S.36 of Table 4 of Delegated Regulation (EU) 2025/422: checks formats whenever an optional indicator S.17 to S.32 is answered and checks corresponding sources and methodologies (`S.33` to `S.36`) under Art. 4(3), as well as `S.15`/`S.16` when Table 3 indicators are disclosed voluntarily at or below 500 000 kWh under Art. 4(2), second subparagraph.

## Consequences

- `RULESETS` totals stay at 99 (`other`), 91 (`art`), and 60 (`emt`) plus 1 new `TEMPLATE_RULES` entry each: **100** (`other`), **92** (`art`), and **61** (`emt`), with `not_run` counts on drafts without field numbers increasing by 1 (`6` template checks instead of `5`).
- Tagged XHTML files without Reporting Manual or taxonomy defects still report `COMMON.IXBRL_TAGGING` as `review` with `COMPLETENESS_NOTE`; defective iXBRL files surface explicit Reporting Manual diagnostics while never quoting raw draft text in CI outputs (`DRAFT_ECHO_RULES`).
- Optional CLI Formula 1.0 execution via Arelle ([ADR 0004](0004-arelle-optional-extra.md)) remains compatible and orthogonal for future work.

## Non-negotiables check

- No network calls at runtime; ESMA taxonomy concepts are static offline data verified against `mica_taxonomy_2025.zip`.
- No language model in the checking path; deterministic checks only.
- Fail closed preserved: `COMMON.IXBRL_TAGGING` never returns `pass`; `ITS.CROSS_FIELD_CONSISTENCY` reports `missing` when no comparable field pair is present and stays `not_run` on drafts without field numbers.
- Pyodide JSON path stays free of `lxml`: `mica_taxonomy.py` and `consistency.py` use the Python standard library only.
- Synthetic fixtures only in tests, examples, and rule docs; no real filing text committed.
