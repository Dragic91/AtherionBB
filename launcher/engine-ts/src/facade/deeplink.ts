// `atherion://` deep links (pure). The shell validates every link in Rust (src-tauri/src/deeplink.rs) and emits
// only valid ones; this mirror of the same rules is used by the in-browser mock (`?deeplink=atherion://…`) and keeps
// the UI's view of the payload typed. Keep both in step (the tests in engine-ts/test and src-tauri use the same cases).

export type DeepLink =
  | { kind: "armory"; name: string }
  | { kind: "shop"; sku: string }
  | { kind: "news"; id: string }
  | { kind: "play" }
  | { kind: "talents"; code: string };

export const DEEP_LINK_SCHEME = "atherion";
const MAX_LEN = 128;
const SLUG = /^[a-z0-9-]{1,64}$/;
const NAME = /^[A-Za-z]{2,12}$/;
/** A Talent Builder code (talents.ts `decodeTalents` syntax: class, up to 3 trees, level 10-60). */
const TALENT_CODE = /^(1|2|3|4|5|7|8|9|11)(-[0-9]*){0,3}(\.([1-5][0-9]|60))?$/;

/** Strict parser (same rules as the shell): null = ignored. */
export function parseDeepLink(raw: string): DeepLink | null {
  if (typeof raw !== "string" || raw.length > MAX_LEN) return null;
  const m = /^([A-Za-z][A-Za-z0-9+.-]*):\/\/([^/?#]*)(\/[^?#]*)?$/.exec(raw);
  if (!m || m[1].toLowerCase() !== DEEP_LINK_SCHEME) return null;
  const target = m[2];
  let path = m[3] ?? "";
  if (path.endsWith("/")) path = path.slice(0, -1);
  const arg = path.startsWith("/") ? path.slice(1) : null;
  if (target === "play") return arg === null ? { kind: "play" } : null;
  if (arg === null) return null;
  if (target === "armory" && NAME.test(arg)) return { kind: "armory", name: arg[0].toUpperCase() + arg.slice(1).toLowerCase() };
  if (target === "shop" && SLUG.test(arg)) return { kind: "shop", sku: arg };
  if (target === "news" && SLUG.test(arg)) return { kind: "news", id: arg };
  if (target === "talents" && arg.length <= 120 && TALENT_CODE.test(arg)) return { kind: "talents", code: arg };
  return null;
}
