"use client";

import { useEffect, useRef, useState } from "react";
import { bytesToBase64, docxLimit, lintDocx, previewDocx } from "../lib/docx-browser.js";

const FILTERS = [
  ["open", "Open items"],
  ["missing", "Missing"],
  ["review", "Review"],
  ["pass", "Pass"],
  ["all", "All"],
];

function regimeLabel(type) {
  if (type === "art") return "Annex II · Asset-referenced token";
  if (type === "emt") return "Annex III · E-money token";
  if (type === "other") return "Annex I · Other crypto-asset";
  return type || "White paper";
}

function httpsHref(sources) {
  if (!Array.isArray(sources)) return null;
  for (const source of sources) {
    if (typeof source !== "string") continue;
    try {
      const url = new URL(source);
      if (url.protocol === "https:") return url.href;
    } catch {
      // Leave a non-URL citation as text.
    }
  }
  return null;
}

function formatWhen(iso) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return `${new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" }).format(date)} UTC`;
}

function fileSlug(title) {
  const slug = String(title || "whitepaper")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
  return (slug || "whitepaper").slice(0, 60);
}

function download(filename, content, type) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

function sniffFormat(name, text) {
  const lower = name.toLowerCase();
  if (lower.endsWith(".json")) return "json";
  if (lower.endsWith(".xhtml") || lower.endsWith(".html") || lower.endsWith(".htm")) return "xhtml";
  if (lower.endsWith(".pdf")) return "pdf";
  if (lower.endsWith(".docx")) return "docx";
  const start = text.trimStart().slice(0, 1);
  if (start === "{") return "json";
  if (start === "<") return "xhtml";
  return "";
}

function visibleFindings(findings, filter, query) {
  const needle = query.trim().toLowerCase();
  return findings.filter((finding) => {
    if (filter === "open" && finding.status === "pass") return false;
    if (filter !== "open" && filter !== "all" && finding.status !== filter) return false;
    if (!needle) return true;
    const haystack = [finding.rule_id, finding.label, finding.citation, finding.section, ...(finding.issues || [])]
      .join(" ")
      .toLowerCase();
    return haystack.includes(needle);
  });
}

export function Workbench() {
  const fileRef = useRef(null);
  const [text, setText] = useState("");
  const [format, setFormat] = useState("json");
  const [regime, setRegime] = useState("");
  const [name, setName] = useState("");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [ranText, setRanText] = useState(null);
  const [session, setSession] = useState({ state: "loading" });
  const [runs, setRuns] = useState([]);
  const [filter, setFilter] = useState("open");
  const [query, setQuery] = useState("");
  const [activeId, setActiveId] = useState(null);
  const [docxBytes, setDocxBytes] = useState("");

  async function refreshRuns() {
    const response = await fetch("/api/runs");
    if (!response.ok) {
      setRuns([]);
      return;
    }
    const payload = await response.json();
    setRuns(payload.runs || []);
  }

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const response = await fetch("/api/session");
        const payload = await response.json();
        if (cancelled) return;
        if (!payload.signedIn) {
          setSession({ state: "out" });
          return;
        }
        setSession({ state: "in", label: payload.label, kind: payload.kind, storage: payload.storage });
        if (payload.storage === "on") {
          const runsResponse = await fetch("/api/runs");
          const runsPayload = await runsResponse.json();
          if (!cancelled) setRuns(runsPayload.runs || []);
        }
      } catch {
        if (!cancelled) setSession({ state: "out" });
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  async function loadSample() {
    setError("");
    const response = await fetch("/sample-incomplete.json");
    if (!response.ok) {
      setError("The synthetic example could not be loaded.");
      return;
    }
    setText(await response.text());
    setFormat("json");
    setRegime("");
    setName("incomplete.json");
    setDocxBytes("");
  }

  async function onFile(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    const nextFormat = sniffFormat(file.name, "");
    if (nextFormat === "pdf") {
      setError("PDF stays on the command-line linter. Use JSON, XHTML or Word (.docx).");
      return;
    }
    if (/\.docx?$/i.test(file.name) && nextFormat !== "docx") {
      setError("This checker reads Word drafts saved as .docx. Older .doc files are not supported.");
      return;
    }
    if (nextFormat === "docx") {
      if (file.size > docxLimit()) {
        setError("Word drafts are limited to 8 MB.");
        return;
      }
      setError("");
      try {
        const preview = await previewDocx(file);
        if (preview.error) {
          setError(preview.error);
          return;
        }
        setDocxBytes(bytesToBase64(await file.arrayBuffer()));
        setText(preview.preview);
        setFormat("docx");
        setName(file.name);
      } catch {
        setError("The Word draft could not be opened in this browser. The file was not uploaded.");
      }
      return;
    }
    if (file.size > (nextFormat === "xhtml" ? 2_000_000 : 1_000_000)) {
      setError(nextFormat === "xhtml" ? "XHTML drafts are limited to 2 MB." : "JSON drafts are limited to 1 MB.");
      return;
    }
    const body = await file.text();
    const detected = sniffFormat(file.name, body);
    if (detected !== "json" && detected !== "xhtml") {
      setError("Use a JSON or XHTML draft.");
      return;
    }
    setError("");
    setText(body);
    setFormat(detected);
    setName(file.name);
    setDocxBytes("");
    if (detected === "json") setRegime("");
  }

  async function run() {
    if (running || text.trim() === "") return;
    if (format === "xhtml" && !regime) {
      setError("Choose the regime for this XHTML draft.");
      return;
    }
    setRunning(true);
    setError("");
    try {
      if (format === "docx") {
        const payload = await lintDocx(docxBytes, { regime, name });
        if (payload.error) {
          setError(payload.error);
          return;
        }
        setResult({ report: payload.report, text: payload.text, saved: false, runId: null, storage: "local" });
        setRanText(text);
        setActiveId(null);
        setFilter("open");
        return;
      }
      const response = await fetch("/api/lint", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ text, format, regime, name }),
      });
      const payload = await response.json().catch(() => null);
      if (!response.ok) {
        setError(payload?.error || "The check could not finish.");
        return;
      }
      setResult(payload);
      setRanText(text);
      setActiveId(payload.runId);
      setFilter("open");
      if (payload.saved) await refreshRuns();
    } catch {
      setError("The check could not finish. Your draft is still in the editor.");
    } finally {
      setRunning(false);
    }
  }

  async function openRun(id) {
    setError("");
    const response = await fetch(`/api/runs/${id}`);
    const payload = await response.json().catch(() => null);
    if (!response.ok) {
      setError(payload?.error || "That run could not be opened.");
      return;
    }
    const draft = payload.draftText || "";
    if (draft) setText(draft);
    setFormat(payload.format === "xhtml" ? "xhtml" : "json");
    setRegime(payload.regime || "");
    setName(payload.sourceName || "");
    setResult({ report: payload.report, text: payload.text, saved: true, runId: payload.id, storage: "saved" });
    setRanText(draft || null);
    setActiveId(payload.id);
    setFilter("open");
  }

  const report = result?.report;
  const findings = Array.isArray(report?.findings) ? report.findings : [];
  const shown = report ? visibleFindings(findings, filter, query) : [];
  const stale = result && ranText !== null && text !== ranText;
  const sessionNote =
    session.state === "loading"
      ? "Checking whether this visit is signed in…"
      : session.state === "out"
        ? "This visit is anonymous, so the check is not saved."
        : session.storage === "preview"
          ? "This preview does not store checks."
          : session.kind === "key"
            ? `Calling as ${session.label}. Checks are saved for this key.`
            : `Signed in as ${session.label}. Checks are saved for you.`;

  return (
    <>
      <a className="skip" href="#draft-input">Skip to draft</a>
      <header className="site-header">
        <a className="brand" href="/">
          <span className="mark" aria-hidden="true">M</span>
          <span>
            <strong>MiCAR white paper checker</strong>
            <span>Annex I, II and III</span>
          </span>
        </a>
        <p className="session" role="status">{sessionNote}</p>
      </header>
      <main>
        <section className="intro">
          <div>
            <p className="eyebrow">FIRST-PASS SCREENING</p>
            <h1>Check a draft before legal review.</h1>
            <p className="lede">
              Paste or upload a JSON or XHTML white paper, or import a Word (.docx) draft. A Word file stays in this
              browser and is not uploaded. The checker runs the same deterministic Annex rules as the
              command-line linter and cites each finding. A pass means the check matched. It is not a decision that the
              white paper is lawful or complete.
            </p>
          </div>
          <p className="scope">Not legal advice. Substantive review stays with a lawyer.</p>
        </section>
        <div className="workspace">
          <section className="panel" aria-labelledby="draft-heading">
            <div className="panel-head">
              <h2 id="draft-heading">Draft</h2>
              <span className="badge">{format === "xhtml" ? "XHTML" : format === "docx" ? "DOCX" : "JSON"}</span>
            </div>
            <div className="draft-tools">
              <button type="button" id="load-sample" onClick={loadSample}>Load synthetic example</button>
              <button type="button" onClick={() => fileRef.current?.click()}>Upload JSON, XHTML or Word</button>
              <input
                ref={fileRef}
                type="file"
                accept=".json,.xhtml,.html,.htm,.docx,application/json,application/xhtml+xml,text/html,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                hidden
                onChange={onFile}
              />
            </div>
            {format === "xhtml" || format === "docx" ? (
              <label className="regime">
                Regime of this {format === "docx" ? "Word" : "XHTML"} file
                <select id="regime" value={regime} onChange={(event) => setRegime(event.target.value)}>
                  <option value="">{format === "docx" ? "Decide from the draft…" : "Choose the regime…"}</option>
                  <option value="other">Annex I · Other crypto-assets</option>
                  <option value="art">Annex II · Asset-referenced tokens</option>
                  <option value="emt">Annex III · E-money tokens</option>
                </select>
                <span className="hint">You choose the regime. It is not inferred from the file name.</span>
              </label>
            ) : null}
            <div className="editor-head">
              <label htmlFor="draft-input">Draft source</label>
              <span>{name || "Unnamed draft"}</span>
            </div>
            <textarea
              id="draft-input"
              value={text}
              spellCheck={false}
              readOnly={format === "docx"}
              onChange={(event) => setText(event.target.value)}
              onKeyDown={(event) => {
                if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
                  event.preventDefault();
                  run();
                }
              }}
              placeholder='{"title": "Synthetic draft", "type": "art", "sections": {}}'
              aria-describedby="draft-note"
            />
            <div className="run-row">
              <button type="button" className="primary" id="run-checks" onClick={run} disabled={running || text.trim() === ""}>
                {running ? "Running checks…" : "Run checks"}
              </button>
              <span className="shortcut">Ctrl or Cmd + Enter</span>
            </div>
            <p className="note" id="draft-note">
              JSON up to 1 MB, XHTML up to 2 MB, Word (.docx) up to 8 MB. A Word file stays in this browser. Use a synthetic or public draft.
            </p>
            {error ? <p className="error" role="alert">{error}</p> : null}
            {session.state === "in" && session.storage === "on" ? (
              <div className="history">
                <h3 id="past-runs-heading">Past runs</h3>
                {runs.length === 0 ? <p className="hint">No saved runs yet.</p> : (
                  <ul aria-labelledby="past-runs-heading">
                    {runs.map((runItem) => (
                      <li key={runItem.id}>
                        <button type="button" aria-current={activeId === runItem.id ? "true" : undefined} onClick={() => openRun(runItem.id)}>
                          {runItem.title}
                          <small>
                            {regimeLabel(runItem.whitepaperType)} · {runItem.summary.blockers} open blockers · {formatWhen(runItem.createdAt)}
                          </small>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ) : null}
          </section>
          <section className="panel" aria-labelledby="results-heading" aria-busy={running}>
            <div className="panel-head">
              <h2 id="results-heading">Findings</h2>
              <span className="badge">{report ? "Checked" : "Waiting"}</span>
            </div>
            {!report ? (
              <div className="empty">
                <h3>Nothing checked yet</h3>
                <p>Load the synthetic example or paste a draft, then run the checks.</p>
                <div className="legend">
                  <span className="status missing">Missing</span>
                  <span className="status review">Review</span>
                  <span className="status pass">Pass</span>
                </div>
              </div>
            ) : (
              <div className="report-block">
                <h3 id="report-title">{report.title}</h3>
                <p className="meta">{regimeLabel(report.whitepaper_type)}</p>
                {stale ? <p className="note" role="status">The draft changed. Run the checks again to refresh these findings.</p> : null}
                <div className="metrics" aria-label="Report summary">
                  <div><strong id="count-blockers">{report.summary?.blockers ?? 0}</strong><span>Open blockers</span></div>
                  <div><strong id="count-missing">{report.summary?.missing ?? 0}</strong><span>Missing</span></div>
                  <div><strong id="count-review">{report.summary?.review ?? 0}</strong><span>Review</span></div>
                  <div><strong id="count-pass">{report.summary?.pass ?? 0}</strong><span>Pass</span></div>
                </div>
                <p className="boundary">A pass means the check matched. This tool is not legal advice.</p>
                {Array.isArray(report.warnings) && report.warnings.length > 0 ? (
                  <ul className="warnings">
                    {report.warnings.map((warning, index) => <li key={`${index}-${warning.slice(0, 40)}`}>{warning}</li>)}
                  </ul>
                ) : null}
                <div className="toolbar">
                  <div role="group" aria-label="Filter findings">
                    {FILTERS.map(([value, label]) => (
                      <button key={value} type="button" aria-pressed={filter === value} onClick={() => setFilter(value)}>{label}</button>
                    ))}
                  </div>
                  <input className="search" type="search" value={query} onChange={(event) => setQuery(event.target.value)} aria-label="Search findings" placeholder="Search findings" />
                </div>
                <p className="meta" role="status">{shown.length} shown</p>
                <div className="findings" id="findings">
                  {shown.map((finding) => {
                    const href = httpsHref(finding.sources);
                    const status = finding.status === "pass" || finding.status === "review" || finding.status === "missing" ? finding.status : "neutral";
                    return (
                      <article className="finding" key={finding.rule_id}>
                        <header>
                          <span className={`status ${status}`}>{finding.status}</span>
                          <span className="badge">{finding.severity}</span>
                          <span className="rule">{finding.rule_id}</span>
                        </header>
                        <h4>{finding.label}</h4>
                        <p className="meta">
                          {href ? <a href={href}>{finding.citation_en || finding.citation}</a> : finding.citation_en || finding.citation}
                          {finding.section ? ` · Section ${finding.section}` : ""}
                          {Number.isInteger(finding.word_count) ? ` · ${finding.word_count} words` : ""}
                        </p>
                        {Array.isArray(finding.issues) && finding.issues.length > 0 ? (
                          <ul>
                            {finding.issues.map((issue, index) => <li key={`${finding.rule_id}-${index}`}>{issue}</li>)}
                          </ul>
                        ) : null}
                      </article>
                    );
                  })}
                </div>
                <div className="export-row">
                  <button type="button" onClick={() => download(`${fileSlug(report.title)}.json`, JSON.stringify(report, null, 2), "application/json")}>Download JSON</button>
                  <button type="button" onClick={() => download(`${fileSlug(report.title)}.txt`, result.text || "", "text/plain")}>Download text</button>
                </div>
                {result.text ? (
                  <details className="text-report">
                    <summary>Text report</summary>
                    <pre>{result.text}</pre>
                  </details>
                ) : null}
              </div>
            )}
          </section>
        </div>
      </main>
      <footer className="site-footer">
        <span>First-pass screening · Not legal advice</span>
        <span>
          <a href="https://eur-lex.europa.eu/eli/reg/2023/1114/oj/eng">Read MiCAR</a>
          {" · "}
          <a href="https://sebastianfoerste.github.io/micar-whitepaper-linter/playground/">Browser playground</a>
          {" · "}
          <a href="https://github.com/sebastianfoerste/micar-whitepaper-linter">Source</a>
        </span>
      </footer>
    </>
  );
}
