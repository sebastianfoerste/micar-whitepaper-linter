import { json, refuseCrossSite } from "../../../lib/http.js";
import { listRuns } from "../../../lib/runs.js";
import { viewer } from "../../../lib/viewer.js";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request) {
  const blocked = refuseCrossSite(request);
  if (blocked) return blocked;
  const who = await viewer(request);
  if (!who.signedIn) return json({ error: "Sign in to see saved runs." }, 401);
  if (!who.store) return json({ runs: [], storage: "preview" });
  const runs = await listRuns(who.sub);
  return json({ runs, storage: "on" });
}
