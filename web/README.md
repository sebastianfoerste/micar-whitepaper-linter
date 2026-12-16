# Hosted checker

A Next.js app that runs the packaged MiCAR white paper linter. Paste or upload a JSON or XHTML draft. Anonymous checks are not stored. A signed-in viewer's runs are saved and can be reopened.

The GitHub Pages playground under `docs/playground/` is separate.

```bash
npm --prefix web ci
npm --prefix web test
npm --prefix web run dev
```

The dev server uses a local database in `web/.pglite/` and a simulated signed-in viewer. PDF and DOCX stay on the command-line linter.
