# 0019. A Word add-in that runs the same engine without upload

Status: Proposed. Design note only. No add-in code is in this repository.

## Context

Rank 12 of the November 2026 competitive update is "Word drafts in the browser, then a Word add-in". ADR 0018 builds the browser import: the same `load_whitepaper` path as the CLI, with the file kept in the tab. Authors who already have the draft open in Word should not have to export a file, open a browser and import it again. START and DataTracks sell collaborative drafting (competitive update, 2026-11-25); this project does not.

A Word add-in is a later surface. It must keep the non-negotiables: no network call with document content, no model in the checking path, outputs without draft text, fail closed, and a pass never described as compliance.

## Options

1. **Office.js task pane that uploads the document to a server.** Simple to host, and it breaks the no-upload rule.
2. **Office.js task pane that runs the Pyodide engine of ADR 0018 inside Word.** The add-in reads the open document through Office.js, writes a temporary `.docx` (or passes the OOXML package) into the same worker the playground uses, and shows the cited findings. Nothing leaves the machine except the static runtime files.
3. **A desktop COM or VSTO add-in that shells out to `micar-lint`.** Works offline with the installed CLI, but it is Windows-only and a second packaging path.

## Decision

Option 2, when the owner chooses to build it. Nothing is built now.

- **Engine.** Reuse the vendored wheel, `python-docx` wheel, `lint.py` bridge and `load_whitepaper` of ADR 0018. Do not fork the rules.
- **Input.** Read the open document with Office.js (`document.getFileAsync` of type compressed, or the OOXML body). Do not send that package to a server. If the host cannot give a `.docx` package, fail closed with a message that asks the author to save as `.docx`.
- **Output.** Show the same findings, citations and "not legal advice" notice as the playground. Do not write findings into the document unless the author asks, and then write rule IDs and citations, never a compliance verdict.
- **Privacy.** Fetch only the static runtime, the wheels and the add-in's own files. Keep no document text in roaming settings, a backend or telemetry.
- **Distribution.** Sideload for review first. A store listing is an owner decision.

## Consequences

- The add-in is a shell around the engine ADR 0018 already runs in the browser. A rule change lands in both surfaces when the wheel is rebuilt.
- Word on the web, Windows and Mac share Office.js; a COM add-in would not.
- Marketing communications and the Art. 8(4) explanation stay CLI modes until a later decision.

## Non-negotiables check

- Fail closed: if Office.js cannot read the document, the add-in reports that and runs no check.
- No model and no network call with document content.
- Outputs without draft text, as the playground report already is.
- A pass is not described as compliance.
