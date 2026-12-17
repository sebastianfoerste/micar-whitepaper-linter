import { sql } from "./db.js";

const MAX_STORED_REPORT = 1_500_000;
const MAX_STORED_DRAFT = 2_000_000;
const KEPT_RUNS = 40;

function count(value) {
  const number = Number(value);
  if (!Number.isInteger(number) || number < 0 || number > 100_000) return 0;
  return number;
}

function clean(value, max) {
  return String(value ?? "").replaceAll("\u0000", "").slice(0, max);
}

function stamp(value) {
  if (value instanceof Date) return value.toISOString();
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? new Date(0).toISOString() : date.toISOString();
}

function summaryOf(row) {
  return {
    pass: row.summary_pass,
    review: row.summary_review,
    missing: row.summary_missing,
    blockers: row.summary_blockers,
  };
}

export async function saveRun(ownerSub, input) {
  if (typeof ownerSub !== "string" || ownerSub === "") {
    throw new Error("owner required");
  }
  const report = input?.report;
  if (!report || typeof report !== "object") {
    throw new Error("report required");
  }
  const reportJson = JSON.stringify(report);
  if (reportJson.length > MAX_STORED_REPORT) {
    const error = new Error("report-too-large");
    error.code = "REPORT_TOO_LARGE";
    throw error;
  }
  const draft = typeof input.draftText === "string" ? input.draftText.replaceAll("\u0000", "") : "";
  const id = crypto.randomUUID();
  const summary = report.summary ?? {};
  const rows = await sql(
    `insert into lint_runs (
       id, owner_sub, title, whitepaper_type, draft_format, regime,
       summary_pass, summary_review, summary_missing, summary_blockers,
       report_json, report_text, draft_text, source_name
     ) values (
       $1, $2, $3, $4, $5, $6,
       $7, $8, $9, $10,
       $11, $12, $13, $14
     ) returning created_at`,
    [
      id,
      ownerSub,
      clean(report.title || "Untitled draft", 300) || "Untitled draft",
      clean(report.whitepaper_type || "unknown", 40),
      clean(input.format || "json", 20),
      clean(input.regime || "", 20),
      count(summary.pass),
      count(summary.review),
      count(summary.missing),
      count(summary.blockers),
      reportJson,
      clean(input.text || "", MAX_STORED_REPORT),
      draft && draft.length <= MAX_STORED_DRAFT ? draft : null,
      clean(input.name || "", 180),
    ],
  );
  await sql(
    `delete from lint_runs
     where owner_sub = $1
       and id not in (
         select id from lint_runs
         where owner_sub = $1
         order by created_at desc
         limit $2
       )`,
    [ownerSub, KEPT_RUNS],
  );
  return { id, createdAt: stamp(rows[0]?.created_at) };
}

export async function listRuns(ownerSub) {
  const rows = await sql(
    `select id, title, whitepaper_type, draft_format, regime,
            summary_pass, summary_review, summary_missing, summary_blockers, created_at
     from lint_runs
     where owner_sub = $1
     order by created_at desc
     limit $2`,
    [ownerSub, KEPT_RUNS],
  );
  return rows.map((row) => ({
    id: row.id,
    title: row.title,
    whitepaperType: row.whitepaper_type,
    format: row.draft_format,
    regime: row.regime,
    summary: summaryOf(row),
    createdAt: stamp(row.created_at),
  }));
}

export async function getRun(ownerSub, id) {
  const rows = await sql(
    `select id, title, whitepaper_type, draft_format, regime,
            summary_pass, summary_review, summary_missing, summary_blockers,
            report_json, report_text, draft_text, source_name, created_at
     from lint_runs
     where id = $1 and owner_sub = $2`,
    [id, ownerSub],
  );
  const row = rows[0];
  if (!row) return null;
  return {
    id: row.id,
    title: row.title,
    whitepaperType: row.whitepaper_type,
    format: row.draft_format,
    regime: row.regime,
    summary: summaryOf(row),
    report: JSON.parse(row.report_json),
    text: row.report_text,
    draftText: row.draft_text,
    sourceName: row.source_name,
    createdAt: stamp(row.created_at),
  };
}
