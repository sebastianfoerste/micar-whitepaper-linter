const WINDOW_MS = 60_000;
const MAX_HITS = 30;
const hits = new Map();

export function json(body, status = 200) {
  return Response.json(body, {
    status,
    headers: { "cache-control": "private, no-store" },
  });
}

export function refuseCrossSite(request) {
  const site = request.headers.get("sec-fetch-site");
  if (site && site !== "same-origin" && site !== "none") {
    return json({ error: "Cross-site request refused." }, 403);
  }
  return null;
}

const MAX_BODY = 2_200_000;

export async function readJsonBody(request) {
  const declared = Number(request.headers.get("content-length") || 0);
  if (Number.isFinite(declared) && declared > MAX_BODY) {
    return { response: json({ error: "The draft is too large." }, 413) };
  }
  let raw = "";
  try {
    raw = await request.text();
  } catch {
    return { response: json({ error: "The request could not be read." }, 400) };
  }
  if (raw.length > MAX_BODY) {
    return { response: json({ error: "The draft is too large." }, 413) };
  }
  try {
    return { value: JSON.parse(raw) };
  } catch {
    return { response: json({ error: "Send the draft as JSON." }, 400) };
  }
}

export function tooMany(key) {
  const now = Date.now();
  const recent = (hits.get(key) || []).filter((stamp) => now - stamp < WINDOW_MS);
  if (recent.length >= MAX_HITS) {
    hits.set(key, recent);
    return true;
  }
  recent.push(now);
  hits.set(key, recent);
  return false;
}

export function clientKey(request, sub) {
  if (sub) return `user:${sub}`;
  const forwarded = request.headers.get("x-forwarded-for")?.split(",")[0]?.trim() || "local";
  return `ip:${forwarded}`;
}
