// The player's own add-ons: pure logic shared by the real facade and the ui-v3 mock (no Tauri imports, so it runs
// under plain Node: `npm test` in engine-ts). Families + search, effective enable state per character / all
// characters (AddOns.txt semantics), dependency pull-in, and the add-on profile share code.
import type { AddonCatalog, AddonCharacter, AddonEntry } from "./types";

const lc = (s: string) => s.toLowerCase();

// ------------------------------------------------------------------ families + search

/** Family key of a folder: the part before the first "-" or "_" (DBM-Core → DBM, Bagnon_Config → Bagnon). */
export function addonFamily(folder: string): string {
  const i = folder.search(/[-_]/);
  return i > 0 ? folder.slice(0, i) : folder;
}

export interface AddonGroup {
  /** family name (or the folder for a single add-on) */
  key: string;
  /** true when 2+ add-ons share the prefix */
  family: boolean;
  addons: AddonEntry[];
}

/** Matches folder, title, notes and author, without case; every word of the query must match. */
export function addonMatches(a: AddonEntry, query: string): boolean {
  const words = lc(query).split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const hay = lc(`${a.folder} ${a.title} ${a.notes} ${a.author}`);
  return words.every((w) => hay.includes(w));
}

/** Group by family (families are formed over the whole list, so a search keeps DBM-* together), sorted by name. */
export function groupAddons(list: AddonEntry[], query = ""): AddonGroup[] {
  const count = new Map<string, number>();
  for (const a of list) count.set(lc(addonFamily(a.folder)), (count.get(lc(addonFamily(a.folder))) ?? 0) + 1);
  const groups = new Map<string, AddonGroup>();
  for (const a of list) {
    if (!addonMatches(a, query)) continue;
    const fam = addonFamily(a.folder);
    const family = (count.get(lc(fam)) ?? 0) > 1;
    const key = family ? fam : a.folder;
    const g = groups.get(lc(key)) ?? { key, family, addons: [] };
    // the family's own add-on (Bagnon in Bagnon/Bagnon_Config) names the group with its spelling
    if (family && lc(a.folder) === lc(fam)) g.key = a.folder;
    g.addons.push(a);
    groups.set(lc(key), g);
  }
  const out = [...groups.values()];
  for (const g of out) g.addons.sort((x, y) => (lc(x.folder) === lc(g.key) ? -1 : lc(y.folder) === lc(g.key) ? 1 : lc(x.folder).localeCompare(lc(y.folder))));
  return out.sort((a, b) => lc(a.key).localeCompare(lc(b.key)));
}

// ------------------------------------------------------------------ enable state (AddOns.txt)

export type AddonOn = boolean | "mixed";

function entryOf(c: AddonCharacter, folder: string): boolean | undefined {
  const k = Object.keys(c.entries).find((x) => lc(x) === lc(folder));
  return k === undefined ? undefined : c.entries[k];
}

/** One character: its AddOns.txt line, else the add-on's default (enabled unless DefaultState: disabled). */
export function enabledFor(a: AddonEntry, c: AddonCharacter): boolean {
  return entryOf(c, a.folder) ?? a.defaultEnabled;
}

/** Target = a character key, or null = all characters ("mixed" when they differ; the default when there are none). */
export function addonState(a: AddonEntry, characters: AddonCharacter[], target: string | null): AddonOn {
  const cs = target === null ? characters : characters.filter((c) => c.key === target);
  if (!cs.length) return a.defaultEnabled;
  const v = cs.map((c) => enabledFor(a, c));
  return v.every((x) => x) ? true : v.every((x) => !x) ? false : "mixed";
}

/** Folders to switch on together with `folder`: its installed required dependencies, recursively. */
export function withDeps(folder: string, addons: AddonEntry[]): string[] {
  const by = new Map(addons.map((a) => [lc(a.folder), a]));
  const out: string[] = [];
  const walk = (f: string) => {
    const a = by.get(lc(f));
    if (!a || out.some((x) => lc(x) === lc(a.folder))) return;
    out.push(a.folder);
    a.deps.forEach(walk);
  };
  walk(folder);
  return out;
}

/** Installed add-ons that require `folder` and are on (true or mixed) under `want` (folder → on). */
export function dependentsOn(folder: string, addons: AddonEntry[], want: (a: AddonEntry) => AddonOn): AddonEntry[] {
  return addons.filter((a) => a.deps.some((d) => lc(d) === lc(folder)) && want(a) !== false);
}

// ------------------------------------------------------------------ share code

/** Version 1 code: "ATHA1." + base64url(JSON {v:1, n?:name, a:[enabled folders], c:{componentId:[its folders]}}). */
export const ADDON_CODE_PREFIX = "ATHA1.";
export const ADDON_CODE_MAX = 16_000;
const MAX_ITEMS = 1000;
const FOLDER_RE = /^(?![\s.])(?!.*\s$)[^\\/:*?"<>|\x00-\x1f]{1,128}$/;
const COMPONENT_RE = /^[a-z0-9][a-z0-9.-]{0,63}$/;

export interface AddonCode {
  name?: string;
  /** enabled add-on folders (user add-ons and folders of feed components) */
  addons: string[];
  /** feed components that were on, with the folders they install */
  components: Record<string, string[]>;
}

export type AddonCodeError = "empty" | "format" | "version" | "corrupt" | "tooLarge";

function b64urlEncode(s: string): string {
  const bytes = new TextEncoder().encode(s);
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
function b64urlDecode(s: string): string {
  if (!/^[A-Za-z0-9_-]*$/.test(s)) throw new Error("alphabet");
  const pad = s.length % 4 === 2 ? "==" : s.length % 4 === 3 ? "=" : s.length % 4 === 1 ? "!" : "";
  const bin = atob(s.replace(/-/g, "+").replace(/_/g, "/") + pad);
  return new TextDecoder("utf-8", { fatal: true }).decode(Uint8Array.from(bin, (c) => c.charCodeAt(0)));
}

const uniq = (xs: string[]) => xs.filter((x, i) => xs.findIndex((y) => lc(y) === lc(x)) === i);

export function encodeAddonCode(c: AddonCode): string {
  const a = uniq(c.addons.filter((f) => FOLDER_RE.test(f))).sort((x, y) => lc(x).localeCompare(lc(y)));
  const comps: Record<string, string[]> = {};
  for (const id of Object.keys(c.components).sort()) if (COMPONENT_RE.test(id)) comps[id] = uniq(c.components[id].filter((f) => FOLDER_RE.test(f)));
  const body: Record<string, unknown> = { v: 1 };
  const name = c.name?.trim().slice(0, 40);
  if (name) body.n = name;
  body.a = a;
  if (Object.keys(comps).length) body.c = comps;
  return ADDON_CODE_PREFIX + b64urlEncode(JSON.stringify(body));
}

export function decodeAddonCode(code: string): { ok: true; value: AddonCode } | { ok: false; error: AddonCodeError } {
  const s = code.replace(/\s+/g, "");
  if (!s) return { ok: false, error: "empty" };
  if (s.length > ADDON_CODE_MAX) return { ok: false, error: "tooLarge" };
  const m = /^ATHA(\d+)\.(.*)$/.exec(s);
  if (!m) return { ok: false, error: "format" };
  if (m[1] !== "1") return { ok: false, error: "version" };
  let j: unknown;
  try {
    j = JSON.parse(b64urlDecode(m[2]));
  } catch {
    return { ok: false, error: "corrupt" };
  }
  const o = j as { v?: unknown; n?: unknown; a?: unknown; c?: unknown };
  if (!o || typeof o !== "object" || o.v !== 1) return { ok: false, error: o && typeof o === "object" && typeof o.v === "number" ? "version" : "corrupt" };
  const strs = (x: unknown, re: RegExp) => Array.isArray(x) && x.length <= MAX_ITEMS && x.every((f) => typeof f === "string" && re.test(f));
  if (!strs(o.a, FOLDER_RE)) return { ok: false, error: "corrupt" };
  const comps: Record<string, string[]> = {};
  if (o.c !== undefined) {
    if (!o.c || typeof o.c !== "object" || Array.isArray(o.c)) return { ok: false, error: "corrupt" };
    const ents = Object.entries(o.c as Record<string, unknown>);
    if (ents.length > MAX_ITEMS) return { ok: false, error: "corrupt" };
    for (const [id, fs] of ents) {
      if (!COMPONENT_RE.test(id) || !strs(fs, FOLDER_RE)) return { ok: false, error: "corrupt" };
      comps[id] = fs as string[];
    }
  }
  const name = typeof o.n === "string" ? o.n.slice(0, 40) : undefined;
  return { ok: true, value: { ...(name ? { name } : {}), addons: uniq(o.a as string[]), components: comps } };
}

/** The enabled set of `target` as a code: add-ons that are on (mixed counts as off) + the profile's enabled components. */
export function exportAddonCode(cat: AddonCatalog, target: string | null, enabledComponents: Iterable<string>, name?: string): string {
  const on = cat.addons.filter((a) => a.hasToc && addonState(a, cat.characters, target) === true).map((a) => a.folder);
  const components: Record<string, string[]> = {};
  for (const id of enabledComponents) components[id] = cat.addons.filter((a) => a.component === id).map((a) => a.folder);
  return encodeAddonCode({ name, addons: on, components });
}

export interface AddonImportPlan {
  /** installed add-ons switched on */
  enable: string[];
  /** installed add-ons switched off (not in the code; release core folders stay as they are) */
  disable: string[];
  /** add-ons in the code that are not installed and no listed feed component brings */
  missing: string[];
  /** feed components to turn on (installed by the next update) */
  componentsOn: string[];
  /** feed components in the code this release does not offer */
  componentsMissing: string[];
  /** add-ons already in the wanted state */
  unchanged: number;
}

/** What importing `code` changes for `target`. `available` = component ids the release offers, `enabled` = on now. */
export function addonImportPlan(code: AddonCode, cat: AddonCatalog, target: string | null, available: Iterable<string>, enabled: Iterable<string>): AddonImportPlan {
  const avail = new Set(available);
  const on = new Set(enabled);
  const want = new Set(code.addons.map(lc));
  const installed = new Map(cat.addons.filter((a) => a.hasToc).map((a) => [lc(a.folder), a]));
  const comps = Object.keys(code.components);
  const brought = new Set(comps.filter((c) => avail.has(c)).flatMap((c) => code.components[c].map(lc)));
  const plan: AddonImportPlan = { enable: [], disable: [], missing: [], componentsOn: [], componentsMissing: [], unchanged: 0 };
  for (const a of installed.values()) {
    const st = addonState(a, cat.characters, target);
    if (want.has(lc(a.folder))) {
      if (st === true) plan.unchanged++;
      else plan.enable.push(a.folder);
    } else if (a.managed && !a.component) {
      // core folders of the release: never switched off by a code
    } else if (st === false) plan.unchanged++;
    else plan.disable.push(a.folder);
  }
  plan.missing = code.addons.filter((f) => !installed.has(lc(f)) && !brought.has(lc(f)));
  plan.componentsOn = comps.filter((c) => avail.has(c) && !on.has(c));
  plan.componentsMissing = comps.filter((c) => !avail.has(c));
  return plan;
}

/** AddOns.txt changes of a plan (folders of components that arrive with the update are written too). */
export function planChanges(plan: AddonImportPlan, code: AddonCode): { folder: string; enabled: boolean }[] {
  const arriving = plan.componentsOn.flatMap((c) => code.components[c] ?? []);
  const on = uniq([...plan.enable, ...arriving]);
  return [...on.map((folder) => ({ folder, enabled: true })), ...plan.disable.map((folder) => ({ folder, enabled: false }))];
}
