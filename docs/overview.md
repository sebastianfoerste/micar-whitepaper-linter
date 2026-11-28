# Overview

Audience, status and limits, the pilot study and related tools, moved out of the [README](../README.md). Setup and the GitHub Action are in [SETUP.md](SETUP.md); long-form usage and the full example output are in [DETAILS.md](DETAILS.md).

## Who it's for

- **Lawyers and compliance teams** reviewing a MiCAR white paper draft who want a cited first-pass list of candidate disclosure gaps before the substantive legal review.
- **Teams drafting a white paper in a Git repository** who want every push checked in CI.

Rule sets cover all three white paper regimes under MiCAR (Regulation (EU) 2023/1114): crypto-assets other than ARTs and EMTs (Annex I), asset-referenced tokens (Annex II) and e-money tokens (Annex III). It is a screening tool, not a sign-off: whether a white paper is lawful or complete remains a lawyer's judgment. Not legal advice.

## Status and limits

For each Part of Annex I, II or III and for the common requirements, the linter checks that the section exists, meets a minimum length and contains the expected keywords, and it cites the provision. A pass means the section is there, long enough and uses the expected terms; the LEI checks instead pass on LEIs with valid check digits that the party sections carry, the notification-date and language checks pass on a calendar date and an official EU language, and the contact checks of Annex I and III Part A point 6 pass on a telephone number, an e-mail address and a period in days. It does not mean the disclosure is accurate, complete or compliant. For the first-page statement required by Art. 6(3) and Art. 51(3), both English sentences must appear word for word, ignoring case and line breaks. In a Title II white paper, "offeror", "person seeking admission to trading" or "operator of the trading platform" must stand directly before "of the crypto-asset is solely responsible"; in an e-money token white paper the sentence must name the issuer. Words added before the role word or around the two sentences, such as a second person ("The issuer and the offeror of the crypto-asset ...") or a qualifier, are not detected. Whether that statement sits on the first page is not checked. Seven rules check a white paper in the numbered-field layout field by field against the templates: the predefined texts in the template's English or German wording, the date of notification as YYYY-MM-DD, the data formats and code lists of the typed fields, the sustainability indicators of Delegated Regulation (EU) 2025/422 (Tables 2 to 4), cross-field consistency and MiCAR statutory timelines (`ITS.CROSS_FIELD_CONSISTENCY`), and the data for classifying the white paper in the ESMA register under Delegated Regulation (EU) 2025/421, with its conditions on the LEI and the DTI (not whether an LEI is listed in the GLEIF database). On a draft without field numbers all but the date check do not run: they give no finding, never a pass, and one note in the report names how many point and template checks did not run. Point rules (`ANNEX_I.A.P1` and so on, ADR 0005) check for each Annex point that a template field carries whether its fields are filled, applying the template's conditions; on a draft without field numbers they do not run either and are counted in the same note, except the contact details of Part A point 6, which are searched for in the section.

| Area | State |
| --- | --- |
| Table 2 (crypto-assets other than ART/EMT) | Run against public ESMA-register documents |
| Table 3 / Table 4 (ART / EMT) | Follows the Official Journal text; **not yet run against a real ART or EMT white paper** |
| Template field checks (`ITS.*`, `RTS.*`) | Follow the Official Journal text; **not yet run against a real notified white paper**; numbered-field drafts only, apart from the date of notification |
| iXBRL check | Well-formedness, Inline XBRL 1.1, closed ESMA MiCA Taxonomy 2025 vocabulary/entry points and offline Reporting Manual v1.0 checks; Formula 1.0 assertions not evaluated, so never reports Pass; not run for a saved iXBRL viewer page (Missing) |
| Reserve-floor check | Extracts candidates; never returns `PASS` |
| Pilot study | 10 documents, 15 rules each, 21 machine-flagged candidate gaps, **pending human review**; convenience sample, no precision/recall claim |

## Pilot study

A reproducible study over Title II white papers in ESMA's MiCA register publishes document hashes, extraction metadata, limitations and a 150-cell human-review matrix. No cell has been reviewed yet (0 of 150), so the study reports no precision, recall or prevalence figures. Flags are unreviewed machine output, not legal findings. Raw white papers are not committed. Start at [findings-summary.md](../studies/2026-07-title-ii-annex-i-whitepaper-study/findings-summary.md). Reviewers start at [REVIEWING.md](../studies/2026-07-title-ii-annex-i-whitepaper-study/REVIEWING.md).

## Part of the EU regulation as code suite

Deterministic, review-gated tools by [sebastianfoerste](https://github.com/sebastianfoerste):

- [awesome-eu-fintech-regulation](https://github.com/sebastianfoerste/awesome-eu-fintech-regulation): curated EU fintech primary sources and tools
- [contract-review-eval-harness](https://github.com/sebastianfoerste/contract-review-eval-harness)
- [legal-function-operating-system](https://github.com/sebastianfoerste/legal-function-operating-system)
- [eu-ai-act-classifier](https://github.com/sebastianfoerste/eu-ai-act-classifier): AI Act risk tiers with cited obligations
- **micar-whitepaper-linter** (this repo)
- [eu-reg-mcp](https://github.com/sebastianfoerste/eu-reg-mcp): MCP server; exposes a `lint_micar_whitepaper` tool
- [micar-register-observatory](https://github.com/sebastianfoerste/micar-register-observatory)

Also: [micar-whitepaper-template](https://github.com/sebastianfoerste/micar-whitepaper-template), [dpa-and-data-transfer-review](https://github.com/sebastianfoerste/dpa-and-data-transfer-review).
