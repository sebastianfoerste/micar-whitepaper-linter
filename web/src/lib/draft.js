const JSON_LIMIT = 1_000_000;
const MARKUP_LIMIT = 2_000_000;
const REGIMES = new Set(["other", "art", "emt"]);

export function validateDraft(body) {
  if (!body || typeof body !== "object" || Array.isArray(body)) {
    return { error: "Send a JSON object with the draft text." };
  }
  const format = typeof body.format === "string" ? body.format.trim().toLowerCase() : "";
  if (format === "pdf") {
    return { error: "PDF stays on the command-line linter. This checker accepts JSON, XHTML and Word (.docx)." };
  }
  if (format === "docx") {
    return { error: "A Word draft is checked in this browser and is not sent to the server." };
  }
  if (format !== "json" && format !== "xhtml") {
    return { error: "Use a JSON or XHTML draft." };
  }
  if (typeof body.text !== "string" || body.text.trim() === "") {
    return { error: "The draft is empty." };
  }
  const limit = format === "json" ? JSON_LIMIT : MARKUP_LIMIT;
  if (body.text.length > limit) {
    return { error: format === "json" ? "JSON drafts are limited to 1 MB." : "XHTML drafts are limited to 2 MB." };
  }
  const regime = typeof body.regime === "string" ? body.regime.trim().toLowerCase() : "";
  if (format === "xhtml" && !REGIMES.has(regime)) {
    return { error: "Choose the regime for an XHTML draft: other, art, or emt. It is not inferred from the file name." };
  }
  const rawName = typeof body.name === "string" ? body.name : "";
  const name = rawName.split(/[/\\]/).pop().replaceAll("\u0000", "").slice(0, 180);
  return { text: body.text, format, regime: format === "xhtml" ? regime : "", name };
}
