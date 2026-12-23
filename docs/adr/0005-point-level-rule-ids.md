# 0005. Point-level rule IDs

Status: Proposed. The owner chose the option below on 2026-10-28. The first point rules, `ANNEX_I.A.P6` and `ANNEX_III.A.P6`, were built on 2026-10-30. On 2026-11-04 point rules were built for every other point of Annex I Parts A to I, Annex II Parts A to G and Annex III Parts A to F that a field of Table 2, 3 or 4 carries: 73 for Annex I, 65 for Annex II and 36 for Annex III, 174 in all.

## Context

Rules work at Annex Part level, with four `ANNEX_II.G.*` topic rules. In releases 1.2.0 and 1.2.1 only `ANNEX_II.I` cites Annex points. Since 2026-10-29, `main` also has `ANNEX_II.G.COMPOSITION_DISCLOSURE` (Annex II Part G points 1 and 2), `ANNEX_II.G.VALUATION_AUDIT` (Annex II Part D point 10), `ANNEX_III.SAFEGUARDING` (Annex III Part D point 3) and the two LEI rules (point 5 of each party Part) citing points. Each of these still checks whole sections, not numbered fields. The study uses separate IDs such as `ANNEX_I_PART_A_02_LEGAL_FORM` (`batch.py`). Filing tools check individual numbered fields of Implementing Regulation (EU) 2024/2984 (WhitePaperXBRL; Observed in `docs/agent_docs/validation-rules.md` of Loideroi/WhitePaperXBRL at commit `f0dc7028e8c13ed8ccd3e322221f03b225f73a10`, read on 2026-10-20). Rule IDs are stable and may only be added.

Since 23 December 2025 (Art. 4 of that Regulation) a white paper follows Table 2, 3 or 4 of its Annex. The tables carry the Annex points as numbered fields, and some fields apply only under a condition the Annex point does not state. In Table 2, legal form, registered address, head office and parent company (A.2 to A.4, A.11) are filled in only if field A.6 gives no LEI (recital 2), and the crypto-asset's name, abbreviation and DLT (D.2, D.3, H.1) only if field F.13 gives no DTI (recital 4). Tables 3 and 4 have conditions of the same kind. A Part-level rule cannot see them. In releases 1.2.0 and 1.2.1, on a Table 2 draft with an LEI in A.6 and A.2 to A.4 marked N/A, `ANNEX_I.A` reports a BLOCKER at Review ("Missing review terms: legal form, registered"). Since 2026-10-29 the party rules on `main` no longer ask for the legal form or the registered address. `ANNEX_I.A` therefore passes that draft once Part A names a postal address elsewhere, such as the business addresses of the management body in A.12. It passes the same way when A.6 gives no LEI and A.2 to A.4 are N/A, and only the LEI rules then show Review. In releases 1.2.0 and 1.2.1, a Part A whose response time (A.10) reads TBD passes it. Since 2026-10-30, `ANNEX_I.A` and `ANNEX_I.A.P6` on `main` report such a Part A at Review with "Field A.10 (Response time (Days)) holds only a placeholder such as TBD." Since 2026-11-04, `ANNEX_I.A.P2` and `ANNEX_I.A.P3` report the Table 2 draft above: with a valid LEI in A.6 they pass and name the condition ("Field A.2 (Legal form) is not required: field A.6 gives an LEI; the template asks for it only if field A.6 gives no valid LEI."), and without one an "N/A" in A.2 goes to Review.

## Options

1. Reuse the study IDs.
2. Dot-separated point IDs under each Part: `ANNEX_I.A.P2` for Annex I, Part A, point 2.
3. Field-number IDs from the template tables: `T2.A.2`.

## Decision

Option 2, checked against the template fields. The owner chose it on 2026-10-28.

- Each new rule is keyed to one Annex point (`ANNEX_I.A.P2`) and cites that point, so the legal benchmark stays Art. 6(1), 19(1) or 51(1) MiCAR with the Annex. The `P` prefix cannot collide with the `ANNEX_II.G.<TOPIC>` names (no topic starts with `P` followed by a digit) or with the underscore-separated study IDs.
- For each regime the rule names the field or fields of Table 2, 3 or 4 that carry the point and checks those fields in a numbered-field draft.
- The rule applies the template's own conditions. A field that applies only if no LEI or DTI is given, or only if a flag is true, is not reported missing when the draft gives the LEI or DTI or the flag is false, and the finding names the condition.
- Part-level rules stay as they are.
- Every point citation and field mapping is checked against the Official Journal text, with the retrieval date, before it is added. Where EUR-Lex refuses automated retrieval, the Publications Office Cellar serves the same text (`https://publications.europa.eu/resource/celex/32023R1114` and `.../32024R2984` with the header `Accept: application/xhtml+xml`).

How a point rule reads a draft without the numbered-field layout (JSON, DOCX, PDF, Markdown, and XHTML or HTML in the heading layout), where no field numbers exist, was settled by the owner on 2026-10-29 for the first point rules, `ANNEX_I.A.P6` and `ANNEX_III.A.P6` (#68): in a numbered-field draft the rule checks fields A.8 to A.10 of Table 2 (A.9 to A.11 of Table 4); in a draft without field numbers it searches the offeror or issuer section for an e-mail address, a telephone number and a period in days. The loader keeps the answer of every numbered field under the reserved metadata key `numbered_fields`, so later point rules can read their fields the same way. The template sets no condition on these three fields, so an "N/A" answer goes to review.

The other point rules, built on 2026-11-04, follow one table, `POINTS` in `point_fields.py`, with each point's fields and their conditions, read in the English and German Official Journal text that day. In a draft without field numbers they first reported Review with a note that the point check needs the numbered-field layout, or Missing where the Part's section is absent, as the template rules of Implementing Regulation (EU) 2024/2984 did: a robust search of free text for each point's items is not built. Severity follows the Part rule (BLOCKER, except Annex I Part B, MAJOR, and Part C, MINOR). Some conditions are not stated by the field but by the Annex point (Annex I Part B and Part C, the utility-token items, the authorisation of an exempted issuer); the finding then names the Annex point as their source. Fields that carry no Annex point (the summary, Part AA of Table 3, A.27 to A.29 of Table 4, C.13 and C.14 of Table 2, the sustainability field) and the identifiers of a CASP, trading platform or custodian, which the points ask for by name only, are left out.

### Owner decision of 2026-11-10

1A. On a draft without field numbers the point rules built from `POINTS` and the field-only template rules (`ITS.PREDEFINED_TEXT`, `ITS.FIELD_FORMATS`, `ITS.CODE_LISTS`, `RTS.SUSTAINABILITY_INDICATORS`, `RTS.CLASSIFICATION_DATA`) give no individual finding. The report carries one note instead, in the draft's language, saying that field-level checking of the templates of Implementing Regulation (EU) 2024/2984 and Delegated Regulations (EU) 2025/421 and 2025/422 runs only on drafts in the numbered-field layout, and naming how many point and template checks did not run. The Review findings had added some 70 open blockers to every JSON draft (85 in all for `examples/incomplete.json`), which buried the findings a drafter can act on. `Linter.lint` skips these rules where the reserved metadata key `numbered_fields` is absent (`runs_on`, `FIELD_ONLY_RULE_IDS` in `linter.py`), and `Report.not_run` lists them. A rule that did not run never appears as passed: it has no finding in any output, the `--json` report, the coverage matrix that `--coverage-output` writes and the SARIF run properties name it under `not_run`, and SARIF does not list it among the rules that ran. The Part rules, the common rules, `ITS.NOTIFICATION_DATE_FORMAT` (which reads the `notification_date` section), the contact rules `ANNEX_I.A.P6` and `ANNEX_III.A.P6` and every rule on a numbered-field draft are unchanged.

Added 2026-12-22 ([ADR 0017](0017-pdf-sections-by-field-number.md)): the sections of a PDF that prints the template's field numbers are now read by them, but the loader keeps no answers of single fields for it, so `numbered_fields` stays absent and these rules do not run on a PDF. The note then says that the PDF prints field numbers but no table cells, in place of "This draft has no field numbers". Whether they should run there is a point ADR 0017 leaves to the owner.

2A. Conditions inferred from the Annex point and not stated in the template's field text stay. Each finding or note that rests on one says that the condition comes from the Annex point ("aus dem Anhangspunkt" in a German draft).

## Consequences

More findings per report. SARIF rules grow with the rule set without extra work. Rule pages are generated too, but a point rule that checks numbered fields and applies the template's conditions needs its own logic in `linter.py`. It therefore also needs its own examples (with a `missing` and a `pass` case), status logic and limitations in `scripts/build_rule_docs.py`. Each point rule needs a field mapping for every regime it applies to and fixtures for each template condition.

## Non-negotiables check

Existing IDs unchanged; citations verified before use; synthetic fixtures only.
