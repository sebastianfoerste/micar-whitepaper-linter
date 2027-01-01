# Hosted checker

A Next.js app that runs the packaged MiCAR white paper linter. Paste or upload a JSON or XHTML draft. A Word (`.docx`) draft is checked in the browser and is not uploaded. Anonymous checks are not stored. A signed-in viewer's JSON or XHTML runs are saved and can be reopened.

The GitHub Pages playground under `docs/playground/` is separate.

```bash
npm --prefix web ci
npm --prefix web test
npm --prefix web run dev
```

The dev server uses a local database in `web/.pglite/` and a simulated signed-in viewer. PDF stays on the command-line linter.
