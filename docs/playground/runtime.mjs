// Python runs off the UI thread. Only static code/packages are fetched.
let pyodide, markupReady = false, docxReady = false, docxWheelUrl = "";
const progress = text => self.postMessage({ type: "progress", text });

async function ensureMarkup() {
  if (markupReady) return true;
  progress("Loading the XHTML parser…");
  await pyodide.loadPackage("lxml");
  if (!("lxml" in pyodide.loadedPackages)) {
    progress("Ready. Checks run locally in your browser.");
    return false;
  }
  markupReady = true;
  progress("Ready. Checks run locally in your browser.");
  return true;
}

async function ensureDocx(wheelUrl) {
  if (docxReady) return true;
  if (!(await ensureMarkup())) return false;
  progress("Loading the Word parser…");
  await pyodide.loadPackage("typing-extensions");
  pyodide.globals.set("docx_wheel_url", wheelUrl);
  try {
    await pyodide.runPythonAsync("import micropip\nawait micropip.install(docx_wheel_url, deps=False)");
  } finally {
    pyodide.globals.delete("docx_wheel_url");
  }
  try {
    await pyodide.runPythonAsync("import docx");
  } catch {
    progress("Ready. Checks run locally in your browser.");
    return false;
  }
  docxReady = true;
  progress("Ready. Checks run locally in your browser.");
  return true;
}

self.onmessage = async ({ data }) => {
  try {
    if (data.type === "init") {
      progress("Loading Python runtime…");
      const { loadPyodide } = await import("https://cdn.jsdelivr.net/pyodide/v0.28.2/full/pyodide.mjs");
      pyodide = await loadPyodide();
      progress("Loading the rule engine…");
      await pyodide.loadPackage("micropip");
      pyodide.globals.set("wheel_url", data.wheelUrl);
      docxWheelUrl = data.docxWheelUrl ?? "";
      // pypdf serves the PDF loader only. lxml is loaded on the first XHTML check.
      await pyodide.runPythonAsync("import micropip\nawait micropip.install(wheel_url, deps=False)");
      const response = await fetch(new URL("lint.py", import.meta.url));
      if (!response.ok) throw new Error("The browser bridge could not be loaded.");
      await pyodide.runPythonAsync(await response.text());
      self.postMessage({ type: "ready" });
    } else if (data.type === "preview-docx" || data.type === "lint") {
      if (data.format === "xhtml" && !(await ensureMarkup())) {
        self.postMessage({ type: "error", id: data.id, text: "The XHTML parser could not load. Check your connection and run the checks again. Your draft is still here." });
        return;
      }
      if ((data.format === "docx" || data.type === "preview-docx") && !(await ensureDocx(docxWheelUrl))) {
        self.postMessage({ type: "error", id: data.id, text: "The Word parser could not load. Check your connection and try again. Your draft is still here." });
        return;
      }
      if (data.type === "preview-docx") {
        pyodide.globals.set("draft_b64", data.bytes);
        pyodide.globals.set("draft_name", data.name ?? "");
        try {
          const result = JSON.parse(await pyodide.runPythonAsync("preview_docx(draft_b64, draft_name)"));
          if (result.error) self.postMessage({ type: "error", id: data.id, text: result.error });
          else self.postMessage({ type: "preview", id: data.id, preview: result.preview });
        } finally {
          pyodide.globals.delete("draft_b64");
          pyodide.globals.delete("draft_name");
        }
        return;
      }
      const draft = { draft_text: data.text, draft_format: data.format ?? "json", draft_regime: data.regime ?? "", draft_name: data.name ?? "" };
      for (const [key, value] of Object.entries(draft)) pyodide.globals.set(key, value);
      try {
        const result = JSON.parse(await pyodide.runPythonAsync("lint_draft(draft_text, draft_format, draft_regime, draft_name)"));
        // A loader refusal is a message for the user, e.g. an XHTML draft without a stated regime.
        if (result.error) self.postMessage({ type: "error", id: data.id, text: result.error });
        else self.postMessage({ type: "result", id: data.id, ...result });
      } finally {
        for (const key of Object.keys(draft)) pyodide.globals.delete(key);
      }
    }
  } catch {
    // Avoid exposing Python tracebacks containing draft text.
    self.postMessage({
      type: "error", id: data.id,
      text: data.type === "init"
        ? "The rule engine could not load. Check your connection and retry. Your draft is still here."
        : "The check could not finish. Check the draft structure and try again. Your draft is still here.",
    });
  }
};
