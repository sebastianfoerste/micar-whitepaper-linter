import { validateDraft } from "../../../lib/draft.js";
import { clientKey, json, readJsonBody, refuseCrossSite, tooMany } from "../../../lib/http.js";
import { LintError, lintDraft } from "../../../lib/lint.js";
import { saveRun } from "../../../lib/runs.js";
import { viewer } from "../../../lib/viewer.js";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 60;

function storageOf(who, saved) {
  if (!who.signedIn) return "anonymous";
  if (!who.store) return "preview";
  return saved ? "saved" : "unsaved";
}

export async function POST(request) {
  const blocked = refuseCrossSite(request);
  if (blocked) return blocked;
  const who = await viewer(request);
  if (tooMany(clientKey(request, who.signedIn ? who.sub : ""))) {
    return json({ error: "Too many checks. Wait a minute and try again." }, 429);
  }
  const body = await readJsonBody(request);
  if (body.response) return body.response;
  const draft = validateDraft(body.value);
  if (draft.error) return json({ error: draft.error }, 400);
  let result;
  try {
    result = await lintDraft(draft);
  } catch (error) {
    const markup = error instanceof LintError && error.code === "markup";
    return json(
      {
        error: markup
          ? "The XHTML parser could not load. Try a JSON draft."
          : "The check could not finish. Check the draft structure and try again.",
      },
      500,
    );
  }
  if (result.error) return json({ error: result.error }, 422);
  let saved = null;
  if (who.signedIn && who.store) {
    try {
      saved = await saveRun(who.sub, {
        report: result.report,
        text: result.text,
        draftText: draft.text,
        format: draft.format,
        regime: draft.regime,
        name: draft.name,
      });
    } catch (error) {
      if (error?.code !== "REPORT_TOO_LARGE") console.error("lint run was not stored");
      saved = null;
    }
  }
  return json({
    report: result.report,
    text: result.text,
    saved: Boolean(saved),
    runId: saved?.id ?? null,
    storage: storageOf(who, Boolean(saved)),
  });
}
