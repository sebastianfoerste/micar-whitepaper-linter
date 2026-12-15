# 0014. ESMA and EBA Q&As linked to rules and documents

Status: Accepted (2026-12-15). On 2026-12-15 the owner chose option 2 below for [issue #4](https://github.com/sebastianfoerste/micar-whitepaper-linter/issues/4): a hand-kept map from each rule to its Q&A numbers and links, without excerpts. The build made three choices of its own: the second map by kind of document, the inclusion of the one EBA Q&A on white papers, and the output keys.

## Context

Issue #4 asked for a retrieval layer. It proposed a BM25 index, with optional dense retrieval, over ESMA's MiCA Q&As, BaFin's Merkblätter on the MiCAR perimeter and the EBA's technical standards. Each finding's JSON would then carry a `citations[]` array with title, URL and a short excerpt, so that a reviewer could go from a finding to the controlling guidance.

The following was read on 2026-12-15:

- **ESMA.** ESMA's Q&A tool holds 52 Q&As under MiCA; the count is the one its own MiCA filter shows. The list was read through a third-party mirror, and every Q&A this record names was read on ESMA's own page. Six concern a white paper, a marketing communication or the explanation under Art. 8(4) MiCAR:
  - 2404 (scope of public offering of ARTs and EMTs);
  - 2551 (offers on behalf of an issuer and the placing service);
  - 2552 (Art. 5(2) and crypto-assets without an identifiable issuer);
  - 2654 (white papers for crypto-assets admitted to trading before 30 December 2024);
  - 2671 (the exemptions of Art. 4(2) and (3));
  - 2845 (the machine-readable format of a modified white paper).

  The others concern crypto-asset services and their providers, the transitional regimes and DLT market infrastructures.
- **EBA.** The EBA's Q&A tool holds six final Q&As under MiCAR: 2024_7078, 2024_7084, 2024_7166, 2024_7167, 2024_7168 and 2024_7185. Only 2024_7166, on publishing the white paper of an ART issuer exempted under Art. 16(2), concerns a white paper. 2024_7185 publishes the answer of ESMA Q&A 2404.
- **Joint Committee.** The Joint Committee's Q&A page lists no joint Q&A on MiCA.
- **ESMA's Interactive Single Rulebook.** It links Q&As to Art. 2, 3, 4, 5, 18, 25, 48, 109 and 143 MiCAR, and to none of Art. 6 to 9, 12, 19 and 51. It files Q&A 2845, on modified white papers, under Art. 109.
- **Access to ESMA's site.** After a few requests in a row ESMA's site answers with HTTP 429, and its search pages ignore every query parameter, filters and paging included.

The Q&As that bear on the documents this tool checks are therefore few, and most concern whether a document is required at all or who is responsible for it, which no rule checks.

## Options

1. **A retrieval index, as issue #4 proposed.** It needs a corpus fetched over the network, which keeps it outside the checking path, and an index to keep up to date. Its excerpts would quote third-party text into reports. For seven relevant entries, ranked retrieval adds cost without a better answer than a list.
2. **A hand-kept map.** Each link is chosen and its reason stated, and the data is a small module on the standard library.
3. **Close the issue as out of scope.**

## Decision

Option 2.

- **Data.** `qa_references.py` holds `RULE_QA` (rule ID to links) and `DOCUMENT_QA` (regime, or `document_kind` for a marketing communication or an explanation, to links). A link names:
  - the authority and the Q&A number;
  - the subject matter as the authority's page states it;
  - the date of the answer or of its last update;
  - the URL, built from the number;
  - the reason for the link, in the project's words.

  It holds no text of a question or an answer. `CHECKED_ON` records when the pages were read. A point rule takes the links of its Part rule (`qa_for_rule`).
- **Rule links.**
  - `COMMON.IXBRL_TAGGING`: ESMA 2845.
  - `ANNEX_I.C` and its point rules: ESMA 2552 and 2654. Both concern when the operator of a trading platform draws up or ensures the white paper, which is when Annex I Part C applies.
- **Document links.**
  - White papers for crypto-assets other than ARTs and EMTs: ESMA 2671.
  - ART white papers: ESMA 2404 and EBA 2024_7166.
  - EMT white papers: ESMA 2404.
  - Marketing communications: ESMA 2654, on Art. 143(2)(a).
  - Explanations: ESMA 2671, 2552 and 2654, which decide whether a white paper, and so its notification with the explanation, is required.

  ESMA 2551 is not linked: it concerns the licence for placing, not a document.
- **Outputs.**
  - The text report adds a `Q&A:` line under a finding with a link, and before the warnings a block "Q&As on when this document is required and who is responsible for it (no rule checks this)".
  - The `--json` report adds `qa_references` to every finding (empty where none is linked) and `document_qa_references` at the top level.
  - A rule page lists the rule's links under "ESMA and EBA Q&As", and the rule index lists the links by kind of document.
  - SARIF, the job summary, the annotations, the review table and bundle, the coverage matrix and the remediation checklist are unchanged.
- **No effect on results.** A link changes no status, severity, count or exit code.

## Consequences

- The map is kept by hand. A new Q&A, or a new answer to an existing one, needs adding by hand: the citation watch polls the Publications Office for acts and does not read either Q&A tool. `CHECKED_ON` and each link's date show how current the map is.
- BaFin's Merkblätter are not linked. They are no Q&As, and option 2 covers Q&As only.
- The sample reports, the demo capture and the CLI block of `docs/sample-review-bundle.md` gain the new lines. Every JSON finding gains a key; the change is additive.
- The playground's JSON path imports `qa_references.py`, which uses the standard library only. The playground shows no links; its bridge passes the JSON report through.

## Non-negotiables check

- No model and no network call: the links are static data in the package.
- Fail closed: no status depends on a link.
- Outputs without draft text: a link holds only the authority's subject matter, a date, a URL and the project's own sentence.
- A pass is never described as compliance: a link is a pointer for the reviewer, and the rule pages say that it does not change the status.
