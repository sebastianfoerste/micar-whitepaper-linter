import { json, refuseCrossSite } from "../../../../lib/http.js";
import { getRun } from "../../../../lib/runs.js";
import { viewer } from "../../../../lib/viewer.js";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function GET(request, context) {
  const blocked = refuseCrossSite(request);
  if (blocked) return blocked;
  const who = await viewer(request);
  if (!who.signedIn) return json({ error: "Sign in to see saved runs." }, 401);
  if (!who.store) return json({ error: "Preview checks are not stored." }, 404);
  const { id } = await context.params;
  if (typeof id !== "string" || !UUID.test(id)) return json({ error: "Run not found." }, 404);
  const run = await getRun(who.sub, id);
  if (!run) return json({ error: "Run not found." }, 404);
  return json(run);
}
