import { json } from "../../../lib/http.js";
import { publicViewer, viewer } from "../../../lib/viewer.js";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request) {
  const who = await viewer(request);
  return json(publicViewer(who));
}
