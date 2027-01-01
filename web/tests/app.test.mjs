import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdtempSync, readFileSync } from "node:fs";
import { readFile, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { describe, test } from "node:test";
import { promisify } from "node:util";
import { pathToFileURL } from "node:url";

const execFileAsync = promisify(execFile);
const toolEnv = {
  ...process.env,
  PATH: `${process.env.HOME}/.local/bin:${process.env.PATH}`,
};
const webRoot = path.resolve(import.meta.dirname, "..");
const repoRoot = path.resolve(webRoot, "..");
const runsDir = mkdtempSync(path.join(tmpdir(), "micar-runs-"));
const httpDir = mkdtempSync(path.join(tmpdir(), "micar-http-"));

process.env.PGLITE_DIR = runsDir;
delete process.env.DATABASE_URL;
delete process.env.CURSOR_APP_ID;
delete process.env.VERCEL;

const { validateDraft } = await import("../src/lib/draft.js");
const { tooMany } = await import("../src/lib/http.js");
const { closeDb } = await import("../src/lib/db.js");
const { getRun, listRuns, saveRun } = await import("../src/lib/runs.js");
const { lintDraft } = await import("../src/lib/lint.js");
const { POST: lintPost } = await import("../src/app/api/lint/route.js");
const { GET: listGet } = await import("../src/app/api/runs/route.js");
const { GET: readGet } = await import("../src/app/api/runs/[id]/route.js");
const { GET: sessionGet } = await import("../src/app/api/session/route.js");

function sha256(file) {
  return createHash("sha256").update(readFileSync(file)).digest("hex");
}

function reportFixture(title) {
  return {
    report: {
      title,
      whitepaper_type: "art",
      summary: { pass: 1, review: 0, missing: 2, blockers: 2, total: 3 },
      warnings: [],
      findings: [],
    },
    text: "This tool is not legal advice.",
    draftText: `{"title": ${JSON.stringify(title)}}`,
    format: "json",
    regime: "",
  };
}

describe("hosted checker", { concurrency: 1 }, () => {
  test("vendored engine matches the playground bridge and the published wheel", () => {
    const bridge = sha256(path.join(webRoot, "vendor/lint_bridge.py"));
    const playground = sha256(path.join(repoRoot, "docs/playground/lint.py"));
    assert.equal(bridge, playground);
    const wheel = sha256(path.join(webRoot, "vendor/micar_whitepaper_linter-1.6.0-py3-none-any.whl"));
    const published = sha256(path.join(repoRoot, "docs/playground/micar_whitepaper_linter-1.6.0-py3-none-any.whl"));
    assert.equal(wheel, published);
    assert.equal(
      sha256(path.join(webRoot, "vendor/lxml-6.0.0-cp313-cp313-pyodide_2025_0_wasm32.whl")),
      "800ea9c7b35a3bb4c027bd74f16bc878aa946825a3f9627c1906f4c0c1c001dd",
    );
    assert.equal(
      readFileSync(path.join(webRoot, "public/sample-incomplete.json"), "utf8"),
      readFileSync(path.join(repoRoot, "examples/incomplete.json"), "utf8"),
    );
  });

  test("draft checks reject empty, oversized, and non-JSON input before the engine runs", () => {
    assert.equal(validateDraft({ text: "  ", format: "json" }).error, "The draft is empty.");
    assert.match(validateDraft({ text: "x", format: "pdf" }).error, /PDF stays/);
    assert.match(validateDraft({ text: "x", format: "docx" }).error, /not sent to the server/);
    assert.match(validateDraft({ text: "<p>x</p>", format: "xhtml" }).error, /regime/);
    const draft = validateDraft({ text: '{"title":"x"}', format: "json", name: "../../draft.json" });
    assert.equal(draft.name, "draft.json");
    assert.equal(draft.format, "json");
    assert.equal(tooMany("limit-check"), false);
    for (let i = 0; i < 29; i += 1) assert.equal(tooMany("limit-check"), false);
    assert.equal(tooMany("limit-check"), true);
  });

  test("saved runs stay with their owner and survive a new process", async () => {
    const title = `Synthetic run <script>alert(1)</script> ${Date.now()}`;
    const saved = await saveRun("owner-a", reportFixture(title));
    await saveRun("owner-b", reportFixture("Other synthetic run"));
    const own = await listRuns("owner-a");
    assert.equal(own.length, 1);
    assert.equal(own[0].id, saved.id);
    assert.equal(own[0].title, title);
    const opened = await getRun("owner-a", saved.id);
    assert.equal(opened.title, title);
    assert.equal(opened.draftText.includes("Synthetic run"), true);
    assert.equal(await getRun("owner-b", saved.id), null);
    await closeDb();

    const script = `
      process.env.PGLITE_DIR = ${JSON.stringify(runsDir)};
      delete process.env.DATABASE_URL;
      delete process.env.CURSOR_APP_ID;
      const { listRuns } = await import(${JSON.stringify(pathToFileURL(path.join(webRoot, "src/lib/runs.js")).href)});
      const rows = await listRuns("owner-a");
      console.log(JSON.stringify(rows.map((row) => row.title)));
    `;
    const { stdout } = await execFileAsync("node", ["--input-type=module", "-e", script], { cwd: webRoot });
    assert.deepEqual(JSON.parse(stdout), [title]);
    process.env.PGLITE_DIR = httpDir;
  });

  test("a sample white paper matches the command-line linter and is saved only for a signed-in viewer", async () => {
    const samplePath = path.join(repoRoot, "examples/incomplete.json");
    const sample = await readFile(samplePath, "utf8");
    const { stdout } = await execFileAsync(
      "uv",
      ["run", "--extra", "dev", "python", "-m", "micar_linter", "examples/incomplete.json", "--json"],
      { cwd: repoRoot, env: toolEnv },
    );
    const cli = JSON.parse(stdout);
    const direct = await lintDraft({ text: sample, format: "json", regime: "", name: "incomplete.json" });
    assert.deepEqual(direct.report.summary, cli.summary);
    assert.deepEqual(
      direct.report.findings.map((finding) => `${finding.rule_id}:${finding.status}`),
      cli.findings.map((finding) => `${finding.rule_id}:${finding.status}`),
    );
    assert.match(direct.text, /not legal advice/i);
    const risk = direct.report.findings.find((finding) => finding.rule_id === "COMMON.RISK_WARNING");
    assert.equal(risk.status, "missing");

    const xhtml = "<!DOCTYPE html><html><body><h1>Summary</h1><p>Synthetic checker draft.</p></body></html>";
    const xhtmlPath = path.join(tmpdir(), `micar-xhtml-${process.pid}.html`);
    await writeFile(xhtmlPath, xhtml);
    const xhtmlCli = JSON.parse(
      (await execFileAsync(
        "uv",
        ["run", "--extra", "dev", "python", "-m", "micar_linter", xhtmlPath, "--type", "other", "--json"],
        { cwd: repoRoot, env: toolEnv },
      )).stdout,
    );
    const xhtmlApp = await lintDraft({ text: xhtml, format: "xhtml", regime: "other", name: "synthetic.html" });
    assert.equal(xhtmlApp.error, undefined);
    assert.deepEqual(
      xhtmlApp.report.findings.map((finding) => `${finding.rule_id}:${finding.status}`),
      xhtmlCli.findings.map((finding) => `${finding.rule_id}:${finding.status}`),
    );

    const session = await sessionGet(new Request("http://127.0.0.1/api/session"));
    assert.equal((await session.json()).signedIn, true);

    const savedResponse = await lintPost(new Request("http://127.0.0.1/api/lint", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ text: sample, format: "json", name: "incomplete.json" }),
    }));
    const saved = await savedResponse.json();
    assert.equal(savedResponse.status, 200);
    assert.equal(saved.saved, true);
    assert.equal(saved.storage, "saved");
    assert.deepEqual(saved.report.summary, cli.summary);
    assert.match(saved.text, /not legal advice/i);

    const listed = await (await listGet(new Request("http://127.0.0.1/api/runs"))).json();
    assert.equal(listed.runs.some((run) => run.id === saved.runId), true);
    const openedResponse = await readGet(
      new Request(`http://127.0.0.1/api/runs/${saved.runId}`),
      { params: Promise.resolve({ id: saved.runId }) },
    );
    const opened = await openedResponse.json();
    assert.equal(openedResponse.status, 200);
    assert.equal(opened.draftText, sample);
    assert.equal(opened.sourceName, "incomplete.json");
    assert.equal(opened.report.title, cli.title);

    const anonymous = await lintPost(new Request("http://127.0.0.1/api/lint", {
      method: "POST",
      headers: { "content-type": "application/json", "x-cursor-identity": "not-a-token" },
      body: JSON.stringify({ text: sample, format: "json", name: "incomplete.json" }),
    }));
    const anonymousBody = await anonymous.json();
    assert.equal(anonymous.status, 200);
    assert.equal(anonymousBody.saved, false);
    assert.equal(anonymousBody.storage, "anonymous");
    assert.deepEqual(anonymousBody.report.summary, cli.summary);
    const after = await (await listGet(new Request("http://127.0.0.1/api/runs"))).json();
    assert.equal(after.runs.length, listed.runs.length);

    const denied = await listGet(new Request("http://127.0.0.1/api/runs", {
      headers: { "x-cursor-identity": "not-a-token" },
    }));
    assert.equal(denied.status, 401);
    const missing = await readGet(
      new Request("http://127.0.0.1/api/runs/00000000-0000-4000-8000-000000000000"),
      { params: Promise.resolve({ id: "00000000-0000-4000-8000-000000000000" }) },
    );
    assert.equal(missing.status, 404);
  });

  test("cross-site, empty, and oversized checks are refused before a result is stored", async () => {
    const before = await (await listGet(new Request("http://127.0.0.1/api/runs"))).json();
    const cross = await lintPost(new Request("http://127.0.0.1/api/lint", {
      method: "POST",
      headers: { "content-type": "application/json", "sec-fetch-site": "cross-site" },
      body: JSON.stringify({ text: "{}", format: "json" }),
    }));
    assert.equal(cross.status, 403);
    const empty = await lintPost(new Request("http://127.0.0.1/api/lint", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ text: " ", format: "json" }),
    }));
    assert.equal(empty.status, 400);
    const oversized = await lintPost(new Request("http://127.0.0.1/api/lint", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ text: "x".repeat(1_000_001), format: "json" }),
    }));
    assert.equal(oversized.status, 400);
    const after = await (await listGet(new Request("http://127.0.0.1/api/runs"))).json();
    assert.equal(after.runs.length, before.runs.length);
  });
});
