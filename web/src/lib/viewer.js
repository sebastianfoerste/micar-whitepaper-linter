import { getIdentity } from "../../cursor/identity.js";

export async function viewer(request) {
  const identity = await getIdentity(request);
  if (!identity.verified || (identity.kind !== "person" && identity.kind !== "key")) {
    return { signedIn: false, store: false, sub: "", label: "", kind: "" };
  }
  const rawLabel = typeof identity.name === "string" ? identity.name.slice(0, 120) : "";
  const label = identity.kind === "key" ? (rawLabel ? `Key ${rawLabel}` : "API key") : rawLabel || "Signed in";
  return {
    signedIn: true,
    store: identity.stage !== "preview",
    sub: identity.sub,
    label,
    kind: identity.kind,
  };
}

export function publicViewer(who) {
  if (!who.signedIn) return { signedIn: false };
  return { signedIn: true, label: who.label, kind: who.kind, storage: who.store ? "on" : "preview" };
}
