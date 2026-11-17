// The player's own add-ons: families, AddOns.txt state semantics, dependencies and the share code.
// Runs under plain Node (type stripping): `npm test` in engine-ts. Synthetic data only.
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  ADDON_CODE_PREFIX,
  addonFamily,
  addonImportPlan,
  addonState,
  decodeAddonCode,
  dependentsOn,
  encodeAddonCode,
  exportAddonCode,
  groupAddons,
  planChanges,
  withDeps,
} from "../src/facade/addon-logic.ts";
import type { AddonCatalog, AddonCharacter, AddonEntry } from "../src/facade/types.ts";

const A = (folder: string, o: Partial<AddonEntry> = {}): AddonEntry => ({
  folder,
  hasToc: true,
  title: folder,
  notes: "",
  version: "1",
  author: "",
  interface: 30300,
  deps: [],
  optionalDeps: [],
  savedVariables: [],
  savedVariablesPerCharacter: [],
  loadOnDemand: false,
  defaultEnabled: true,
  managed: false,
  component: null,
  outdated: false,
  tooNew: false,
  missingDeps: [],
  dependents: [],
  ...o,
});
const C = (key: string, entries: Record<string, boolean> = {}): AddonCharacter => {
  const [account, realm, name] = key.split("/");
  return { account, realm, name, key, hasFile: Object.keys(entries).length > 0, entries };
};

const addons = [
  A("DBM-Core", { notes: "Boss warnings", author: "Tandanu" }),
  A("DBM-GUI", { deps: ["DBM-Core"], loadOnDemand: true }),
  A("DBM-Party-WotLK", { deps: ["DBM-Core"] }),
  A("Bagnon_Config", { deps: ["Bagnon"], defaultEnabled: false }),
  A("Bagnon"),
  A("OmniCC"),
  A("Questie", { managed: true, component: "addon.questie" }),
  A("AtherionUI", { managed: true }),
];
const chars = [C("BOB/Realm/Thorgrim", { "dbm-core": false, Bagnon: true }), C("BOB/Realm/Hildra", { OmniCC: false })];
const cat: AddonCatalog = { interface: 30300, gameRunning: false, addons, characters: chars };

test("families by prefix, singles stay single, search keeps families", () => {
  assert.equal(addonFamily("DBM-Party-WotLK"), "DBM");
  assert.equal(addonFamily("Bagnon_Config"), "Bagnon");
  assert.equal(addonFamily("OmniCC"), "OmniCC");
  assert.equal(addonFamily("-odd"), "-odd");
  const g = groupAddons(addons);
  assert.deepEqual(g.map((x) => [x.key, x.family, x.addons.map((a) => a.folder)]), [
    ["AtherionUI", false, ["AtherionUI"]],
    ["Bagnon", true, ["Bagnon", "Bagnon_Config"]],
    ["DBM", true, ["DBM-Core", "DBM-GUI", "DBM-Party-WotLK"]],
    ["OmniCC", false, ["OmniCC"]],
    ["Questie", false, ["Questie"]],
  ]);
  const s = groupAddons(addons, "party");
  assert.deepEqual(s.map((x) => [x.key, x.family, x.addons.length]), [["DBM", true, 1]]);
  assert.equal(groupAddons(addons, "tandanu boss").length, 1, "all words, author + notes");
  assert.equal(groupAddons(addons, "nothing-like-this").length, 0);
});

test("enable state: AddOns.txt line, else the .toc default; all characters can be mixed", () => {
  const by = (f: string) => addons.find((a) => a.folder === f)!;
  assert.equal(addonState(by("DBM-Core"), chars, "BOB/Realm/Thorgrim"), false, "case-insensitive line");
  assert.equal(addonState(by("DBM-Core"), chars, "BOB/Realm/Hildra"), true, "no line = enabled");
  assert.equal(addonState(by("DBM-Core"), chars, null), "mixed");
  assert.equal(addonState(by("Bagnon_Config"), chars, null), false, "DefaultState: disabled");
  assert.equal(addonState(by("Bagnon"), chars, null), true);
  assert.equal(addonState(by("OmniCC"), [], null), true, "no characters yet: the default");
});

test("dependencies pulled in when enabling, dependents found when disabling", () => {
  assert.deepEqual(withDeps("DBM-GUI", addons), ["DBM-GUI", "DBM-Core"]);
  assert.deepEqual(withDeps("Bagnon_Config", addons), ["Bagnon_Config", "Bagnon"]);
  assert.deepEqual(withDeps("Missing", addons), []);
  const cyc = [A("X", { deps: ["Y"] }), A("Y", { deps: ["X"] })];
  assert.deepEqual(withDeps("X", cyc), ["X", "Y"], "cycles end");
  const on = (a: AddonEntry) => addonState(a, chars, "BOB/Realm/Hildra");
  assert.deepEqual(dependentsOn("DBM-Core", addons, on).map((a) => a.folder), ["DBM-GUI", "DBM-Party-WotLK"]);
  assert.deepEqual(dependentsOn("Bagnon", addons, on).map((a) => a.folder), [], "Bagnon_Config is off by default");
});

test("share code round trip, compact, versioned, base64url", () => {
  const code = encodeAddonCode({ name: " Raid night ", addons: ["Bagnon", "DBM-Core", "bagnon", "../evil"], components: { "addon.questie": ["Questie"], "BAD ID": ["x"] } });
  assert.ok(code.startsWith(ADDON_CODE_PREFIX));
  assert.match(code.slice(ADDON_CODE_PREFIX.length), /^[A-Za-z0-9_-]+$/, "base64url without padding");
  const d = decodeAddonCode(`  ${code.slice(0, 20)}\n${code.slice(20)}  `);
  assert.ok(d.ok);
  if (d.ok) assert.deepEqual(d.value, { name: "Raid night", addons: ["Bagnon", "DBM-Core"], components: { "addon.questie": ["Questie"] } });
  assert.ok(code.length < 120, `compact: ${code.length}`);
  // non-ASCII names survive
  const u = decodeAddonCode(encodeAddonCode({ name: "Рейд", addons: ["Ñandú"], components: {} }));
  assert.ok(u.ok && u.value.name === "Рейд" && u.value.addons[0] === "Ñandú");
});

test("share code errors", () => {
  const b64 = (o: unknown) => Buffer.from(JSON.stringify(o)).toString("base64url");
  assert.deepEqual(decodeAddonCode(""), { ok: false, error: "empty" });
  assert.deepEqual(decodeAddonCode("hello"), { ok: false, error: "format" });
  assert.deepEqual(decodeAddonCode("ATHA2.abc"), { ok: false, error: "version" });
  assert.deepEqual(decodeAddonCode(`ATHA1.${b64({ v: 2, a: [] })}`), { ok: false, error: "version" });
  assert.deepEqual(decodeAddonCode("ATHA1.!!!"), { ok: false, error: "corrupt" });
  assert.deepEqual(decodeAddonCode("ATHA1.e30"), { ok: false, error: "corrupt" }, "{} has no v");
  assert.deepEqual(decodeAddonCode(`ATHA1.${b64({ v: 1, a: ["../x"] })}`), { ok: false, error: "corrupt" });
  assert.deepEqual(decodeAddonCode(`ATHA1.${b64({ v: 1, a: [1] })}`), { ok: false, error: "corrupt" });
  assert.deepEqual(decodeAddonCode(`ATHA1.${b64({ v: 1, a: [], c: { "addon.x": "Questie" } })}`), { ok: false, error: "corrupt" });
  assert.deepEqual(decodeAddonCode(`ATHA1.${"A".repeat(20_000)}`), { ok: false, error: "tooLarge" });
  assert.ok(decodeAddonCode(`ATHA1.${b64({ v: 1, a: ["X"] })}`).ok, "c is optional");
});

test("export = what is on for the target + enabled components with their folders", () => {
  const code = exportAddonCode(cat, "BOB/Realm/Thorgrim", ["addon.questie"]);
  const d = decodeAddonCode(code);
  assert.ok(d.ok);
  if (!d.ok) return;
  assert.deepEqual(d.value.addons, ["AtherionUI", "Bagnon", "DBM-GUI", "DBM-Party-WotLK", "OmniCC", "Questie"]);
  assert.deepEqual(d.value.components, { "addon.questie": ["Questie"] });
  const all = decodeAddonCode(exportAddonCode(cat, null, []));
  assert.ok(all.ok && !all.value.addons.includes("DBM-Core") && !all.value.addons.includes("OmniCC"), "mixed counts as off");
});

test("import plan: enable, disable, missing, components; core folders kept", () => {
  const code = { addons: ["DBM-Core", "OmniCC", "Details", "AtlasLoot"], components: { "addon.atlasloot": ["AtlasLoot"], "addon.gone": ["Gone"] } };
  const p = addonImportPlan(code, cat, "BOB/Realm/Hildra", ["addon.questie", "addon.atlasloot"], ["addon.questie"]);
  assert.deepEqual(p.enable, ["OmniCC"]);
  assert.deepEqual(p.disable, ["DBM-GUI", "DBM-Party-WotLK", "Bagnon", "Questie"], "AtherionUI (core) is never disabled; Bagnon_Config already off");
  assert.deepEqual(p.missing, ["Details"], "AtlasLoot arrives with its component");
  assert.deepEqual(p.componentsOn, ["addon.atlasloot"]);
  assert.deepEqual(p.componentsMissing, ["addon.gone"]);
  assert.equal(p.unchanged, 2, "DBM-Core on, Bagnon_Config off");
  const ch = planChanges(p, code);
  assert.deepEqual(ch.filter((c) => c.enabled).map((c) => c.folder), ["OmniCC", "AtlasLoot"]);
  assert.equal(ch.filter((c) => !c.enabled).length, 4);
  // importing your own export changes nothing
  const own = decodeAddonCode(exportAddonCode(cat, "BOB/Realm/Thorgrim", ["addon.questie"]));
  assert.ok(own.ok);
  if (own.ok) {
    const q = addonImportPlan(own.value, cat, "BOB/Realm/Thorgrim", ["addon.questie"], ["addon.questie"]);
    assert.deepEqual([q.enable, q.disable, q.missing, q.componentsOn], [[], [], [], []]);
  }
});
