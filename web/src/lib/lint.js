import { existsSync } from "node:fs";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const vendorDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../vendor");
const wheelPath = path.join(vendorDir, "micar_whitepaper_linter-1.4.0-py3-none-any.whl");
const bridgePath = path.join(vendorDir, "lint_bridge.py");
const lxmlPath = path.join(vendorDir, "lxml-6.0.0-cp313-cp313-pyodide_2025_0_wasm32.whl");

export class LintError extends Error {
  constructor(code) {
    super(code);
    this.code = code;
  }
}

let queue = Promise.resolve();

function exclusive(task) {
  const run = queue.then(task, task);
  queue = run.then(
    () => undefined,
    () => undefined,
  );
  return run;
}

async function engine() {
  const cache = globalThis;
  if (!cache.micarEngine) {
    cache.micarEngine = boot().catch((error) => {
      cache.micarEngine = undefined;
      throw error;
    });
  }
  return cache.micarEngine;
}

async function boot() {
  const { loadPyodide } = await import("pyodide");
  const bundled = path.resolve(vendorDir, "../node_modules/pyodide");
  const indexURL = existsSync(path.join(bundled, "pyodide.asm.wasm"))
    ? bundled
    : path.dirname(require.resolve("pyodide/package.json"));
  const pyodide = await loadPyodide({ indexURL });
  const wheelBytes = await readFile(wheelPath);
  const bridge = await readFile(bridgePath, "utf8");
  pyodide.FS.writeFile("/tmp/micar-linter.whl", wheelBytes);
  await pyodide.runPythonAsync(`
import sys
sys.path.append("/tmp/micar-linter.whl")
import micar_linter
`);
  await pyodide.runPythonAsync(bridge);
  return { pyodide, markup: false };
}

async function ensureMarkup(state) {
  if (state.markup) return;
  await state.pyodide.loadPackage(lxmlPath);
  if (!state.pyodide.loadedPackages || !("lxml" in state.pyodide.loadedPackages)) {
    throw new LintError("markup");
  }
  state.markup = true;
}

export async function lintDraft({ text, format, regime, name }) {
  return exclusive(() => lintNow({ text, format, regime, name }));
}

async function lintNow({ text, format, regime, name }) {
  const state = await engine();
  if (format === "xhtml") await ensureMarkup(state);
  const { pyodide } = state;
  const fields = {
    draft_text: text,
    draft_format: format,
    draft_regime: regime ?? "",
    draft_name: name ?? "",
  };
  try {
    for (const [key, value] of Object.entries(fields)) pyodide.globals.set(key, value);
    let raw;
    try {
      raw = await pyodide.runPythonAsync(
        "lint_draft(draft_text, draft_format, draft_regime, draft_name)",
      );
    } catch {
      throw new LintError("engine");
    }
    let parsed;
    try {
      parsed = JSON.parse(raw);
    } catch {
      throw new LintError("engine");
    }
    if (parsed && typeof parsed.error === "string") {
      return { error: parsed.error.slice(0, 2000) };
    }
    if (!parsed?.report || typeof parsed.text !== "string") {
      throw new LintError("engine");
    }
    return { report: parsed.report, text: parsed.text };
  } finally {
    for (const key of Object.keys(fields)) {
      try {
        pyodide.globals.delete(key);
      } catch {
        // The draft must not remain on the interpreter if a later check fails.
      }
    }
  }
}
