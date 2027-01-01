// Pure input and report helpers shared with the browser regression tests.
export const MAX_BYTES = 1024 * 1024;
export const REGIMES = {
  other: "Annex I · Other crypto-assets",
  art: "Annex II · Asset-referenced tokens",
  emt: "Annex III · E-money tokens",
};

// Notified XHTML white papers run to a few megabytes once fonts and images are inlined. The Python
// loader unpacks a saved iXBRL viewer page up to the same size (MAX_UNPACKED_BYTES in xhtml_parser.py).
export const MAX_XHTML_BYTES = 8 * 1024 * 1024;
export const MAX_DOCX_BYTES = 8 * 1024 * 1024;
export const FORMATS = { json: "JSON", xhtml: "XHTML", docx: "DOCX" };

// A draft that opens with markup is XHTML; anything else has to be JSON. A Word draft is not held as
// textarea text: the page keeps the bytes and shows a preview, and names the format itself.
export function draftFormat(text, named = "") {
  if (named === "docx") return "docx";
  return text.trimStart().startsWith("<") ? "xhtml" : "json";
}

// Returns the format and the regime the draft itself states. An XHTML draft states none:
// the user chooses it, because template wording names every regime.
export function validateDraft(text, named = "") {
  if (named === "docx") return { format: "docx", regime: null };
  if (draftFormat(text) === "json") return { format: "json", regime: parseDraft(text).type.toLowerCase() };
  if (new TextEncoder().encode(text).length > MAX_XHTML_BYTES) {
    throw new Error(`This playground accepts XHTML drafts up to ${MAX_XHTML_BYTES / 1024 / 1024} MB. Use the CLI for larger files.`);
  }
  return { format: "xhtml", regime: null };
}

export function parseDraft(text) {
  if (new TextEncoder().encode(text).length > MAX_BYTES) {
    throw new Error("This playground accepts JSON drafts up to 1 MB. Use the CLI for larger files.");
  }
  let draft;
  try { draft = JSON.parse(text); }
  catch { throw new Error("The draft is not valid JSON. Check quotation marks, commas and brackets."); }
  if (!draft || typeof draft !== "object" || Array.isArray(draft)) {
    throw new Error("The draft must be a JSON object. Load an example to see the structure.");
  }
  if (typeof draft.type !== "string" || !Object.hasOwn(REGIMES, draft.type.toLowerCase())) {
    throw new Error('Set "type" to "other", "art" or "emt" to select the checks explicitly.');
  }
  if (!draft.sections || typeof draft.sections !== "object" || Array.isArray(draft.sections)) {
    throw new Error('Add a "sections" object containing section names and their text.');
  }
  for (const [key, value] of Object.entries(draft.sections)) {
    if (typeof value !== "string") {
      throw new Error(`Section "${key}" must contain text. Use an empty string for a missing disclosure.`);
    }
  }
  return draft;
}

// Display only: exports keep the engine's citation strings unchanged. The JSON report carries the canonical
// citation and its English EU form (citation_en, from citations.to_english), which the CLI's text report prints.
export function displayCitation(finding) {
  return finding.citation_en ?? finding.citation;
}

// iXBRL is a file-format check; adding a JSON section cannot satisfy it.
export const FORMAT_GATE_RULES = new Set(["COMMON.IXBRL_TAGGING"]);
// The LEI rules and the future-value rules read every section. The report anchors them to "issuer" (ADR 0007)
// and "summary" (rules/future_value.py) for line mapping, which says nothing about where the LEI or the wording
// is, or whether the draft has that section at all. ALL_SECTION_RULES in ci_outputs.py keeps the same list.
export const ALL_SECTION_RULES = new Set([
  "COMMON.LEI_CHECK_DIGITS",
  "COMMON.LEI_CONSISTENCY",
  "COMMON.ABSOLUTE_CLAIMS",
  "ANNEX_I.FUTURE_VALUE",
  "ANNEX_II.FUTURE_VALUE",
]);

// The section key "Inspect section" selects, or null. Section navigation reads JSON keys, which an
// XHTML draft does not have, and a rule that reads no section or every section points to none.
export function inspectableSection(finding, format) {
  if (format !== "json" || FORMAT_GATE_RULES.has(finding.rule_id) || ALL_SECTION_RULES.has(finding.rule_id)) {
    return null;
  }
  return finding.section;
}

// Where a finding says the rule looked.
export function findingScope(finding) {
  return ALL_SECTION_RULES.has(finding.rule_id) ? "every section" : finding.section;
}

// Rule pages sit beside the playground on the same site: <site>/rules/<RULE_ID>.html.
export function ruleDocHref(ruleId, pageUrl) {
  return new URL(`../rules/${encodeURIComponent(ruleId)}.html`, pageUrl).href;
}

export function selectFindings(findings, filter = "open", search = "") {
  const query = search.trim().toLowerCase();
  const statusOrder = { missing: 0, review: 1, pass: 2 };
  return findings.filter(f => {
    const matches = filter === "all" || (filter === "open" ? f.status !== "pass" : f.status === filter);
    return matches && [f.rule_id, f.label, f.citation, displayCitation(f), f.section, f.severity, ...f.issues]
      .join(" ").toLowerCase().includes(query);
  }).sort((a, b) => {
    const aBlocker = a.status !== "pass" && a.severity === "BLOCKER";
    const bBlocker = b.status !== "pass" && b.severity === "BLOCKER";
    return Number(bBlocker) - Number(aBlocker) || statusOrder[a.status] - statusOrder[b.status];
  });
}

// The count line of a report. A draft without field numbers runs no field-level check: the report
// lists those rules under not_run, with no finding, so they count neither as passed nor as open.
export function checksLabel(report) {
  const notRun = Array.isArray(report.not_run) ? report.not_run.length : 0;
  const checks = `${report.summary.total} ${report.summary.total === 1 ? "check" : "checks"}`;
  return notRun ? `${checks} · ${notRun} field-level ${notRun === 1 ? "check" : "checks"} not run` : checks;
}

export function reportIsCurrent(report, checkedText, currentText) {
  return Boolean(report) && checkedText === currentText;
}

// The scanners below walk the draft's own characters. Round-tripping through
// JSON.parse/JSON.stringify would round integers above 2^53, move integer-like
// keys to the front and drop duplicate keys, none of which Python's json does.
// Callers validate with parseDraft first, so the text is well-formed JSON.
const WHITESPACE = " \t\n\r";

function skipWhitespace(text, i) {
  while (i < text.length && WHITESPACE.includes(text[i])) i += 1;
  return i;
}

function stringEnd(text, i) {
  for (i += 1; text[i] !== '"'; i += 1) if (text[i] === "\\") i += 1;
  return i + 1;
}

function valueEnd(text, i) {
  if (text[i] === '"') return stringEnd(text, i);
  if (text[i] === "{" || text[i] === "[") {
    for (let depth = 0; ; i += 1) {
      if (text[i] === '"') i = stringEnd(text, i) - 1;
      else if (text[i] === "{" || text[i] === "[") depth += 1;
      else if ((text[i] === "}" || text[i] === "]") && --depth === 0) return i + 1;
    }
  }
  while (i < text.length && !(WHITESPACE + ",}]").includes(text[i])) i += 1;
  return i;
}

function objectMembers(text, i) {
  const members = [];
  for (i = skipWhitespace(text, i + 1); text[i] === '"';) {
    const keyEnd = stringEnd(text, i);
    const valueStart = skipWhitespace(text, skipWhitespace(text, keyEnd) + 1);
    const end = valueEnd(text, valueStart);
    members.push({ key: JSON.parse(text.slice(i, keyEnd)), start: i, valueStart, end });
    i = skipWhitespace(text, end);
    if (text[i] === ",") i = skipWhitespace(text, i + 1);
  }
  return members;
}

export function formatDraft(text) {
  parseDraft(text);
  let out = "", depth = 0;
  const newline = () => "\n" + "  ".repeat(depth);
  for (let i = 0; i < text.length; i += 1) {
    const char = text[i];
    if (char === '"') {
      const end = stringEnd(text, i);
      out += text.slice(i, end);
      i = end - 1;
    } else if (char === "{" || char === "[") {
      const next = skipWhitespace(text, i + 1);
      if (text[next] === (char === "{" ? "}" : "]")) { out += char + text[next]; i = next; }
      else { depth += 1; out += char + newline(); }
    } else if (char === "}" || char === "]") { depth -= 1; out += newline() + char; }
    else if (char === ",") out += "," + newline();
    else if (char === ":") out += ": ";
    else if (!WHITESPACE.includes(char)) out += char;
  }
  return out;
}

export function sectionSelection(text, section) {
  const draft = parseDraft(text);
  if (!Object.hasOwn(draft.sections, section)) return null;
  // JSON.parse and Python's json both keep the last duplicate key, so select the last match.
  const sections = objectMembers(text, skipWhitespace(text, 0)).findLast(member => member.key === "sections");
  const member = objectMembers(text, sections.valueStart).findLast(item => item.key === section);
  return { start: member.start, end: member.end };
}
