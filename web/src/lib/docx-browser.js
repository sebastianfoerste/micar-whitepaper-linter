"use client";

// Word drafts stay in this tab. Pyodide, the wheel and python-docx load from this origin
// or from the pinned Pyodide runtime; the file bytes are never posted.

const MAX_DOCX_BYTES = 8 * 1024 * 1024;

let engine;

function bytesToBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  }
  return btoa(binary);
}

async function boot() {
  const { loadPyodide } = await import("pyodide");
  const pyodide = await loadPyodide({ indexURL: "https://cdn.jsdelivr.net/pyodide/v0.28.2/full/" });
  await pyodide.loadPackage(["micropip", "lxml", "typing-extensions"]);
  const wheel = await fetch("/engine/micar_whitepaper_linter-1.6.0-py3-none-any.whl");
  const docxWheel = await fetch("/engine/python_docx-1.2.0-py3-none-any.whl");
  if (!wheel.ok || !docxWheel.ok) throw new Error("engine");
  pyodide.FS.writeFile("/tmp/micar-linter.whl", new Uint8Array(await wheel.arrayBuffer()));
  pyodide.FS.writeFile("/tmp/python_docx.whl", new Uint8Array(await docxWheel.arrayBuffer()));
  await pyodide.runPythonAsync(`
import sys, micropip
await micropip.install("emfs:/tmp/micar-linter.whl", deps=False)
await micropip.install("emfs:/tmp/python_docx.whl", deps=False)
`);
  const bridge = await fetch("/engine/lint.py");
  if (!bridge.ok) throw new Error("engine");
  await pyodide.runPythonAsync(await bridge.text());
  return pyodide;
}

async function ready() {
  if (!engine) {
    engine = boot().catch((error) => {
      engine = undefined;
      throw error;
    });
  }
  return engine;
}

export function docxLimit() {
  return MAX_DOCX_BYTES;
}

export async function previewDocx(file) {
  if (file.size > MAX_DOCX_BYTES) {
    return { error: "Word drafts are limited to 8 MB." };
  }
  const pyodide = await ready();
  const payload = bytesToBase64(await file.arrayBuffer());
  pyodide.globals.set("draft_b64", payload);
  pyodide.globals.set("draft_name", file.name);
  try {
    return JSON.parse(await pyodide.runPythonAsync("preview_docx(draft_b64, draft_name)"));
  } finally {
    pyodide.globals.delete("draft_b64");
    pyodide.globals.delete("draft_name");
  }
}

export async function lintDocx(bytes, { regime, name }) {
  const pyodide = await ready();
  pyodide.globals.set("draft_text", bytes);
  pyodide.globals.set("draft_format", "docx");
  pyodide.globals.set("draft_regime", regime ?? "");
  pyodide.globals.set("draft_name", name ?? "");
  try {
    return JSON.parse(
      await pyodide.runPythonAsync("lint_draft(draft_text, draft_format, draft_regime, draft_name)"),
    );
  } finally {
    for (const key of ["draft_text", "draft_format", "draft_regime", "draft_name"]) {
      pyodide.globals.delete(key);
    }
  }
}

export { bytesToBase64 };
