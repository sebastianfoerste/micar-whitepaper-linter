# 0018. Browser import of a Word white paper draft

Status: Proposed (built on 2027-01-01 on the instruction to implement H5 of the October 2026 adaptation plan and rank 12 of the November 2026 competitive update). The owner has not reviewed the points under "For the owner".

## Context

The GitHub Pages playground and, until this record, the hosted checker in `web/` accepted JSON and XHTML only. Authors draft in Word. H5 of the adaptation plan specified a vendored `python-docx` wheel, because Pyodide 0.28.2 does not ship that package, and a kill test: `examples/sample-draft.docx` must not cost more than 1.5 MB gzip or 5 s extra. The competitive update ranked browser DOCX import as the first half of "Word drafts in the browser, then a Word add-in".

The CLI already reads `.docx` through the optional `docx` extra. Until this change `parse_docx` grouped only the paragraphs directly in the body, so text that sat in a table never entered a section. Numbered-field Word drafts drawn up on Tables 2 to 4 of Implementing Regulation (EU) 2024/2984 therefore looked empty.

## Options

1. Convert the Word file to text in JavaScript and lint that text as Markdown. Tables, heading styles and field numbers would be guessed twice.
2. Vendor `python-docx` 1.2.0, load `lxml` and `typing-extensions` from Pyodide on the first Word import, and run the same `load_whitepaper` path as the CLI. The file stays in the tab.
3. Upload the Word file to a server that runs the CLI. That breaks the playground's promise that nothing pasted or imported leaves the page.

## Decision

Option 2.

- **Vendored parser.** `docs/playground/vendor/python_docx-1.2.0-py3-none-any.whl` is the PyPI wheel whose SHA-256 `uv.lock` already records (`3fd478f3250fbbbfd3b94fe1e985955737c145627498896a8a6bf81f4baf66c7`). The playground worker loads it from the same origin with `micropip.install(..., deps=False)` after `lxml` and `typing-extensions`. No document bytes go to a CDN. The gzip size of the wheel is about 236 KB, under the 1.5 MB kill line.
- **Same loader as the CLI.** The bridge writes the bytes to a `.docx` path in the worker and calls `load_whitepaper`. Headings, German headings, tables, sub-headings and numbered fields therefore match a CLI run on the same file.
- **Tables.** A paragraph in a table cell joins the section then open. It is not a heading, so `heading_positions` stays aligned with the paragraphs directly in the body for the tracked-change export. Regime inference still reads the body paragraphs only, as in 1.2.1.
- **Numbered fields.** Table cells that hold the template's field numbers set `numbered_fields`, so the point rules and the field-only template rules run as on numbered-field XHTML. A Word draft that prints the numbers in paragraphs, not in cells, fills sections as a PDF does and leaves those checks off.
- **Unsupported content.** Older `.doc` files, a file that is not a ZIP package, a password-protected file, an empty draft, a drawing, a text box, comments and an embedded object each get a message that names the kind of content and never the draft's words.
- **Hosted checker.** JSON and XHTML still go to `/api/lint`. A Word draft is opened and checked in the browser; `/api/lint` refuses `format: "docx"` so the file cannot be posted by mistake. A Word check is not stored.

## Consequences

- The playground and the hosted checker accept `.docx` up to 8 MB. The first Word import downloads `lxml` (already used for XHTML), `typing-extensions` and the vendored wheel.
- `micar-lint draft.docx` still needs the `docx` extra. Table text now enters the sections, so a CLI run on a Word draft whose disclosures sit in tables can change. A tracked insertion in a table cell is no longer section text of a kind the LEI rule ignored: the check digits go to Review, as they do for a body paragraph.
- Field-level checks run on a Word draft whose numbered fields sit in table cells. They do not run on a Word draft read only by headings or by printed numbers without cells.
- Synthetic fixtures only (`tests/test_docx_browser.py`).

## For the owner

1. Whether a Word draft whose numbered fields sit in table cells should require a stated or declared regime, as numbered-field XHTML does. This build still infers the regime when neither is given, as earlier DOCX runs did.
2. Whether the hosted checker should also keep JSON and XHTML in the browser. This record changes only Word drafts.

## Non-negotiables check

- Fail closed: an unreadable file, an empty draft and a refused format produce a message and no pass. Field-level checks run only where table cells keep one answer apart from the next.
- No model and no network call with document content. The playground fetches the runtime, `lxml`, `typing-extensions` and the same-origin wheels. The Word bytes stay in the worker.
- Outputs without draft text: unsupported-content notes name the kind of content only.
- Stable rule IDs; a pass is not described as compliance.
