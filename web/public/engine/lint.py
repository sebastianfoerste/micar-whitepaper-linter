"""Browser bridge. Use the CLI's loader so untrusted metadata stays untrusted."""

import base64
import json
import re
from pathlib import Path

from micar_linter.linter import lint_whitepaper
from micar_linter.report import render_json, render_text
from micar_linter.whitepaper import WhitepaperType, load_whitepaper

WORKDIR = Path("/tmp/micar-playground")
SUFFIXES = {"json": ".json", "xhtml": ".xhtml", "docx": ".docx"}
MAX_DOCX_BYTES = 8 * 1024 * 1024


def _stem(name: str) -> str:
    return re.sub(r"[^\w .-]", "_", Path(name).stem).strip(" .") or "whitepaper-draft"


def _regime(regime: str):
    return WhitepaperType(regime) if regime in {"other", "art", "emt"} else None


def preview_docx(draft_b64: str, name: str = "") -> str:
    """The text a reader sees in a DOCX, for the playground editor. The bytes stay in this worker."""
    from micar_linter.document import parse_docx

    stem = _stem(name)
    path = WORKDIR / f"{stem}.docx"
    try:
        WORKDIR.mkdir(parents=True, exist_ok=True)
        raw = base64.b64decode(draft_b64, validate=True)
        if len(raw) > MAX_DOCX_BYTES:
            return json.dumps({"error": "This playground accepts Word drafts up to 8 MB. Use the CLI for larger files."})
        if raw[:2] != b"PK":
            return json.dumps({
                "error": "This file is not a Word document (.docx). Older .doc files and password-protected files "
                "are not supported. Save the draft as .docx and import it again."
            })
        path.write_bytes(raw)
        parsed = parse_docx(path)
        preview = "\n".join(line.text for line in parsed.lines) or parsed.text
        if not preview.strip():
            return json.dumps({
                "error": "No readable text was found in this Word draft. The checks need headings or numbered "
                "fields with text. Images, empty files and unsupported objects are not enough."
            })
        return json.dumps({"preview": preview})
    except SystemExit as exc:
        return json.dumps({"error": str(exc).replace(f"{WORKDIR}/", "")})
    except Exception:
        return json.dumps({
            "error": "This Word draft could not be read. Save it as .docx without a password and import it again."
        })
    finally:
        path.unlink(missing_ok=True)


def lint_draft(draft_text: str, draft_format: str = "json", regime: str = "", name: str = "") -> str:
    # The loader titles a document after its file name, so keep the imported name without its path.
    stem = _stem(name)
    # An imported .html page keeps its suffix, so messages and source anchors match a CLI run on the
    # same file. The loader does not read .htm, so such a page is read as .html.
    suffix = Path(name).suffix
    if draft_format == "xhtml" and suffix.lower() in (".html", ".htm"):
        suffix = suffix if suffix.lower() == ".html" else ".html"
    elif draft_format == "docx":
        suffix = ".docx"
    else:
        suffix = SUFFIXES[draft_format]
    path = WORKDIR / f"{stem}{suffix}"
    try:
        WORKDIR.mkdir(parents=True, exist_ok=True)
        if draft_format == "docx":
            raw = base64.b64decode(draft_text, validate=True)
            if len(raw) > MAX_DOCX_BYTES:
                return json.dumps({
                    "error": "This playground accepts Word drafts up to 8 MB. Use the CLI for larger files."
                })
            path.write_bytes(raw)
            whitepaper = load_whitepaper(path, _regime(regime))
        else:
            path.write_text(draft_text, encoding="utf-8")
            whitepaper = load_whitepaper(path, WhitepaperType(regime) if draft_format == "xhtml" else None)
        report = lint_whitepaper(whitepaper)
        return json.dumps({"report": json.loads(render_json(report)), "text": render_text(report)})
    except SystemExit as exc:
        # Loader refusals are written for the user ("State the regime explicitly");
        # tracebacks never leave the worker.
        return json.dumps({"error": str(exc).replace(f"{WORKDIR}/", "")})
    finally:
        path.unlink(missing_ok=True)
