// Step 1: resolve every shop offer to what to render (docs/systems/P20-shop-renders.md §2).
//   item -> learned/used spell (Spell.dbc chain) -> mount aura / summon / transform creature -> creature_template_model
//   -> CreatureDisplayInfo; the client's own vanity preview creature (VanityCollection col 16); summon-object ->
//   gameobject_template -> GameObjectDisplayInfo; weapons -> ItemDisplayInfo model; armor and appearance sets
//   (VanityCollection cols 18-26) -> worn by a neutral character; services / tokens / bundles / model-less items -> composite.
// Output: <out>/_work/resolve.json (private: ids + client paths only).
import path from 'node:path';
import { args, dbc, mysql, parseCatalog, writeJSON, CATEGORY, mdxToM2, clientFS } from './lib/common.mjs';
import { refCreature } from './lib/refdata.mjs';

const o = args();
const { offers, lines } = parseCatalog(o.catalog);
console.log('offers', offers.length, 'bundle lines', lines.length);

const Spell = dbc('Spell'), IDI = dbc('ItemDisplayInfo'), CDI = dbc('CreatureDisplayInfo'), GODI = dbc('GameObjectDisplayInfo');
const VC = dbc('VanityCollection'), SSF = dbc('SpellShapeshiftForm'), CMD = dbc('CreatureModelData');
const SV = dbc('SpellVisual'), SVK = dbc('SpellVisualKit'), SVKMA = dbc('SpellVisualKitModelAttach'), SVEN = dbc('SpellVisualEffectName');
const vcRow = new Map();
for (const r of VC.rows()) if (!vcRow.has(r.u(1))) vcRow.set(r.u(1), r);
const VC_PREVIEW = 16, VC_SET = [18, 19, 20, 21, 22, 23, 24, 25, 26];

const itemCols = `entry, name, class, subclass, displayid, InventoryType, Quality, spellid_1, spelltrigger_1, spellid_2, spelltrigger_2,
  spellid_3, spelltrigger_3, spellid_4, spelltrigger_4, spellid_5, spelltrigger_5`;
const items = new Map();
function loadItems(ids) {
  const want = [...new Set(ids)].filter((i) => i && !items.has(i));
  if (!want.length) return;
  for (const r of mysql(`SELECT ${itemCols} FROM item_template WHERE entry IN (${want.join(',')});`, o)) {
    const n = r.map((v, i) => (i === 1 ? v : Number(v)));
    items.set(n[0], { entry: n[0], name: n[1], class: n[2], subclass: n[3], displayid: n[4], inv: n[5], quality: n[6],
      spells: [[n[7], n[8]], [n[9], n[10]], [n[11], n[12]], [n[13], n[14]], [n[15], n[16]]].filter(([s]) => s > 0) });
  }
}
// services have no item: show the client icon of the matching service potion / scroll (spec 6.2 evidenced items)
const SERVICE_ICON_ITEM = { race: 200001, faction: 910200, customize: 910201, guild_rename: 98485, rename: 910201 };
loadItems([...offers.map((r) => Number(r.item_id)).filter(Boolean), ...Object.values(SERVICE_ICON_ITEM)]);

// Spell.dbc 3.3.5 columns
const EFFECT = 71, AURA = 95, MISC = 110, TRIGGER = 116, ITEMTYPE = 107, NAME = 136;
const SKIP_SPELLS = new Set([483, 55884, 55883, 68398]); // generic "learn" carriers

function spellTargets(id, depth = 0, seen = new Set()) {
  const out = [];
  if (!id || depth > 4 || seen.has(id)) return out;
  seen.add(id);
  const s = Spell.row(id);
  if (!s) return out;
  for (let e = 0; e < 3; e++) {
    const eff = s.u(EFFECT + e), aura = s.u(AURA + e), misc = s.i(MISC + e), trig = s.u(TRIGGER + e);
    const tag = { spell: id, spellName: s.s(NAME), effect: eff, aura };
    if (eff === 6 && aura === 78 && misc > 0) out.push({ ...tag, type: 'creature', role: 'mount', creature: misc });
    else if (eff === 6 && aura === 56 && misc > 0) out.push({ ...tag, type: 'creature', role: 'transform', creature: misc });
    else if ((eff === 28 || eff === 56) && misc > 0) out.push({ ...tag, type: 'creature', role: eff === 56 ? 'hunter-pet' : 'summon', creature: misc });
    else if ([50, 76, 104, 105, 106, 107, 86].includes(eff) && misc > 0) out.push({ ...tag, type: 'gameobject', role: 'object', gameobject: misc });
    else if (eff === 24 && s.u(ITEMTYPE + e)) out.push({ ...tag, type: 'item', role: 'create-item', item: s.u(ITEMTYPE + e) });
    else if (eff === 6 && aura === 36 && misc > 0) {
      // shapeshift: SpellShapeshiftForm.dbc creatureDisplayID[4] (3.3.5 columns 23-26)
      const f = SSF.row(misc);
      const d = f && [23, 24, 25, 26].map((i) => f.u(i)).find((x) => x && CDI.has(x));
      if (d) out.push({ ...tag, type: 'display', role: 'shapeshift', display: d, form: misc });
    }
    if (trig) out.push(...spellTargets(trig, depth + 1, seen));
  }
  return out;
}

const itemSpells = (it) => [...it.spells].sort((a, b) => (b[1] === 6) - (a[1] === 6)).map(([s]) => s).filter((s) => !SKIP_SPELLS.has(s));

const rows = [];
const needCreatures = new Set(), needGOs = new Set(), needItems = new Set();
for (const off of offers) {
  const r = { sku: off.sku, kind: off.kind, category: CATEGORY[off.category_id] || String(off.category_id), name: off.name,
    itemId: off.item_id ? Number(off.item_id) : null, service: off.service, origin: off.origin, targets: [] };
  const it = r.itemId ? items.get(r.itemId) : null;
  if (it) {
    r.item = { class: it.class, subclass: it.subclass, displayid: it.displayid, inv: it.inv, quality: it.quality, spells: it.spells };
    for (const s of itemSpells(it)) r.targets.push(...spellTargets(s));
    const v = vcRow.get(r.itemId);
    if (v) {
      r.vanity = { preview: v.u(VC_PREVIEW), set: VC_SET.map((i) => v.u(i)).filter(Boolean) };
      if (r.vanity.preview) needCreatures.add(r.vanity.preview);
      r.vanity.set.forEach((i) => needItems.add(i));
    }
  }
  for (const t of r.targets) {
    if (t.creature) needCreatures.add(t.creature);
    if (t.gameobject) needGOs.add(t.gameobject);
    if (t.item) needItems.add(t.item);
  }
  rows.push(r);
}
loadItems([...needItems]);

const creatureDisplays = new Map(), creatureNames = new Map();
if (needCreatures.size) {
  for (const [cid, disp, scale, name] of mysql(`SELECT m.CreatureID, m.CreatureDisplayID, m.DisplayScale, t.name FROM creature_template_model m
     JOIN creature_template t ON t.entry = m.CreatureID WHERE m.CreatureID IN (${[...needCreatures].join(',')}) ORDER BY m.CreatureID, m.Idx;`, o)) {
    if (!creatureDisplays.has(+cid)) creatureDisplays.set(+cid, []);
    creatureDisplays.get(+cid).push({ display: +disp, scale: +scale });
    creatureNames.set(+cid, name);
  }
}
// Ascension-custom creatures missing from bb_world: display ids from the client WDB cache dump / exiles DB export
const creatureSource = new Map();
for (const cid of creatureDisplays.keys()) creatureSource.set(cid, 'bb_world');
function refFill(cid) {
  if (creatureDisplays.has(cid) || creatureSource.has(cid)) return;
  creatureSource.set(cid, null);
  for (const r of refCreature(o.refs, cid)) {
    const ds = r.displays.filter((d) => CDI.has(d) && visibleDisplay(d));
    // exiles names some model-only creatures by their model path (e.g. Item\ObjectComponents\Ammo\ArrowIceFlight_01.mdx)
    const pathName = /\.(mdx|m2)$/i.test(r.name) && clientFS().exists(mdxToM2(r.name)) ? mdxToM2(r.name) : null;
    if (ds.length || pathName) {
      creatureDisplays.set(cid, ds.map((d) => ({ display: d, scale: 1 })));
      creatureNames.set(cid, r.name);
      creatureSource.set(cid, r.source);
      if (pathName) modelOnly.set(cid, pathName);
      return;
    }
  }
}
const modelOnly = new Map();
function modelPathOf(display) {
  const r = CDI.row(display);
  const m = r && CMD.row(r.u(1));
  return m ? m.s(2) : '';
}
function visibleDisplay(display) {
  return !/invisible|trigger|_camera|(^|\\)stalker|\\dummy/i.test(modelPathOf(display));
}
const goDisplays = new Map();
if (needGOs.size) {
  for (const [e, d, name] of mysql(`SELECT entry, displayId, name FROM gameobject_template WHERE entry IN (${[...needGOs].join(',')});`, o)) goDisplays.set(+e, { display: +d, name });
}

const idiHas = (id) => { const r = IDI.row(id); return r ? { model: !!(r.s(1) || r.s(2)), tex: [15, 16, 17, 18, 19, 20, 21, 22].some((i) => r.s(i)), cape: !!r.s(3), icon: r.s(5) } : null; };
const ARMOR_INV = new Set([1, 3, 4, 5, 6, 7, 8, 9, 10, 16, 19, 20]);
const WEAPON_INV = new Set([13, 14, 15, 17, 21, 22, 23, 25, 26, 28]);
const wearable = (it) => {
  const h = it && idiHas(it.displayid);
  if (!h) return null;
  if ((it.class === 2 || WEAPON_INV.has(it.inv)) && h.model) return 'weapon';
  if (ARMOR_INV.has(it.inv) && (h.model || h.tex || (it.inv === 16 && h.cape))) return 'armor';
  return null;
};
const creaturePlan = (cid, role, extra = {}) => {
  refFill(cid);
  const src = creatureSource.get(cid) || 'bb_world';
  if (modelOnly.has(cid)) return { render: 'model', role, creature: cid, creatureName: creatureNames.get(cid), model: modelOnly.get(cid), creatureSource: src, ...extra };
  const ds = (creatureDisplays.get(cid) || []).filter((d) => CDI.has(d.display) && visibleDisplay(d.display));
  return ds.length ? { render: role === 'mount' ? 'mount' : 'creature', role, creature: cid, creatureName: creatureNames.get(cid), display: ds[0].display,
    alt: ds.slice(1).map((d) => d.display), creatureSource: src, ...extra } : null;
};

// Spells named exactly like the offer (the vanity items carry generic dummy spells; the real effect spell has the same
// name, e.g. item "Demon Horns - Beast 1" -> spell 498541 "Demon Horns - Beast 1" -> SpellVisual -> kit -> model attach)
const NAME_PREFIX = /^(Incarnation|Metamorphosis Incarnation|Illusion|Demon Scroll|Blood Soaked Vellum|Summoner's Stone|Grimoire|Tome|Beastmaster's Whistle):\s*/i;
const wantNames = new Set();
for (const r of rows) if (r.name) { wantNames.add(r.name.toLowerCase()); wantNames.add(r.name.replace(NAME_PREFIX, '').toLowerCase()); }
const spellsByName = new Map();
for (const s of Spell.rows()) {
  const n = s.s(NAME).toLowerCase();
  if (wantNames.has(n)) { if (!spellsByName.has(n)) spellsByName.set(n, []); spellsByName.get(n).push(s.u(0)); }
}
const namedSpells = (r) => [...new Set([...(spellsByName.get(r.name.toLowerCase()) || []), ...(spellsByName.get(r.name.replace(NAME_PREFIX, '').toLowerCase()) || [])])];

// SpellVisual (3.3.5: 1-6 precast/cast/impact/state/statedone/channel kits, 8 missile model) -> SpellVisualKit
// (3-14 head/chest/base/lhand/rhand/breath/lweapon/rweapon/special1-3/world effect) + SpellVisualKitModelAttach
// (kit, effect, attachment id). Kit slot -> M2 attachment id on the character.
const KIT_SLOT_ATTACH = { 3: 11, 4: 34, 5: 19, 6: 21, 7: 22, 8: 17, 9: 2, 10: 1, 11: 23, 12: 24, 13: 25, 14: null };
const attachByKit = new Map();
for (const a of SVKMA.rows()) { const k = a.u(1); if (!attachByKit.has(k)) attachByKit.set(k, []); attachByKit.get(k).push({ effect: a.u(2), attach: a.u(3) }); }
function visualModels(spellIds) {
  const out = [];
  const seen = new Set();
  for (const sid of spellIds) {
    const s = Spell.row(sid);
    if (!s) continue;
    for (const vi of [s.u(131), s.u(132)]) {
      const v = vi && SV.row(vi);
      if (!v) continue;
      const kits = [4, 6, 2, 3, 1, 5].map((i) => v.u(i)).filter(Boolean); // state / channel kits first (persistent looks)
      for (const k of kits) {
        for (const a of attachByKit.get(k) || []) {
          const e = SVEN.row(a.effect);
          if (e && e.s(2) && !seen.has(e.s(2).toLowerCase())) { seen.add(e.s(2).toLowerCase()); out.push({ spell: sid, kit: k, path: mdxToM2(e.s(2)), attach: a.attach, via: 'kit-model-attach' }); }
        }
        const kit = SVK.row(k);
        if (!kit) continue;
        for (const [slot, att] of Object.entries(KIT_SLOT_ATTACH)) {
          const e = SVEN.row(kit.u(+slot));
          if (e && e.s(2) && !seen.has(e.s(2).toLowerCase())) { seen.add(e.s(2).toLowerCase()); out.push({ spell: sid, kit: k, path: mdxToM2(e.s(2)), attach: att, via: 'kit-slot-' + slot }); }
        }
      }
      const missile = SVEN.row(v.u(8));
      if (missile && missile.s(2) && !seen.has(missile.s(2).toLowerCase())) { seen.add(missile.s(2).toLowerCase()); out.push({ spell: sid, path: mdxToM2(missile.s(2)), attach: null, via: 'missile' }); }
    }
  }
  return out.filter((m) => clientFS().exists(m.path));
}
// weapon enchant illusions
const SHOWCASE_SWORD = 65383; // ItemDisplayInfo 65383 = sword_1h_artifactnorgannon_d_01 (client HD sword, no own particles, visual attachments 0-4)
const SIE = dbc('SpellItemEnchantment'), IV = dbc('ItemVisuals'), IVE = dbc('ItemVisualEffects');
const enchantByName = new Map();
for (const e of SIE.rows()) {
  const n = e.s(14).replace(/\|c[0-9a-f]{8}/gi, '').replace(/\|r/gi, '').trim().toLowerCase();
  if (n && e.u(31) && !enchantByName.has(n)) enchantByName.set(n, e);
}
function illusionVisual(name) {
  const e = enchantByName.get(name.toLowerCase());
  const v = e && IV.row(e.u(31));
  if (!v) return null;
  const effects = [1, 2, 3, 4, 5].map((i, slot) => ({ slot, path: IVE.row(v.u(i))?.s(1) })).filter((x) => x.path).map((x) => ({ ...x, path: mdxToM2(x.path) }))
    .filter((x) => clientFS().exists(x.path));
  return effects.length ? { enchant: e.u(0), visual: e.u(31), effects } : null;
}
// generic hand/cast flourishes say nothing about the product: skip them
const GENERIC_FX = /(cast_hand|precast|_hand\.m2$|impact|_base\.m2$|spell_?cast|missile_(?!.*arrow)|nova|ground|_area|levelup|holy_precast|_cast_|_cast.m2$|ghost_state)/i;

const counts = {};
for (const r of rows) {
  let plan = null;
  const why = [];
  const tg = r.targets;
  const first = (pred) => tg.find(pred);
  // a) mount aura, b) summoned / transformed creature
  for (const t of [first((t) => t.role === 'mount'), ...tg.filter((t) => t.type === 'creature' && t.role !== 'mount')].filter(Boolean)) {
    plan = creaturePlan(t.creature, t.role, { spell: t.spell });
    if (plan) break;
    why.push(`creature ${t.creature} (spell ${t.spell}) has no display (bb_world / WDB cache / exiles)`);
  }
  // c) the client's vanity preview creature
  if (!plan && r.vanity?.preview) {
    plan = creaturePlan(r.vanity.preview, r.category === 'Mounts' ? 'mount' : 'preview', { source: 'VanityCollection.preview' });
    if (!plan) why.push(`vanity preview creature ${r.vanity.preview} not in bb_world, the WDB cache dump or the exiles DB export`);
  }
  // d) summoned object
  if (!plan) for (const t of tg.filter((t) => t.type === 'gameobject')) {
    const g = goDisplays.get(t.gameobject);
    if (g && GODI.has(g.display)) { plan = { render: 'gameobject', role: t.role, spell: t.spell, gameobject: t.gameobject, display: g.display }; break; }
    why.push(`gameobject ${t.gameobject} has no display`);
  }
  // e/f) the item itself is a weapon / armor piece
  const self = r.itemId && items.get(r.itemId);
  if (!plan && self) {
    const w = wearable(self);
    if (w === 'weapon') plan = { render: 'weapon', display: self.displayid, inv: self.inv };
    else if (w === 'armor') plan = { render: 'armor', items: [{ item: self.entry, inv: self.inv, display: self.displayid }] };
  }
  // g) appearance set (VanityCollection set columns)
  if (!plan && r.vanity?.set.length) {
    const set = r.vanity.set.map((i) => items.get(i)).filter(Boolean);
    const wear = set.filter((it) => wearable(it) === 'armor');
    const weap = set.filter((it) => wearable(it) === 'weapon');
    if (wear.length) plan = { render: 'armor', items: [...wear, ...weap].map((it) => ({ item: it.entry, inv: it.inv, display: it.displayid })), source: 'VanityCollection.set' };
    else if (weap.length) plan = { render: 'weapon', display: weap[0].displayid, inv: weap[0].inv, source: 'VanityCollection.set' };
    else why.push('set items have no wearable display');
  }
  // h) spell creates a wearable item
  if (!plan) for (const t of tg.filter((t) => t.type === 'item')) {
    const ci = items.get(t.item);
    const w = wearable(ci);
    if (w === 'weapon') { plan = { render: 'weapon', display: ci.displayid, inv: ci.inv, source: 'spell create-item' }; break; }
    if (w === 'armor') { plan = { render: 'armor', items: [{ item: ci.entry, inv: ci.inv, display: ci.displayid }], source: 'spell create-item' }; break; }
  }
  // i) the item display carries a model of its own
  if (!plan && self && idiHas(self.displayid)?.model) plan = { render: 'item-model', display: self.displayid, inv: self.inv };
  // j) shapeshift form of the item's own spells (SpellShapeshiftForm display)
  if (!plan) { const t = tg.find((t) => t.type === 'display'); if (t) plan = { render: 'creature', role: 'shapeshift', display: t.display, form: t.form, spell: t.spell }; }
  // j2) weapon illusions: "Illusion: <enchant>" -> SpellItemEnchantment (name col 14, colour codes stripped) -> ItemVisual
  //     (col 31) -> ItemVisuals slots 1-5 -> ItemVisualEffects models, shown on a stock showcase sword
  if (!plan && /^Illusion:\s*/i.test(r.name)) {
    const iv = illusionVisual(r.name.replace(/^Illusion:\s*/i, ''));
    if (iv) plan = { render: 'illusion', enchant: iv.enchant, itemVisual: iv.visual, effects: iv.effects, weaponDisplay: SHOWCASE_SWORD };
  }
  // k) the same-named effect spell: transform / summon / shapeshift creature, else its spell-visual models
  if (!plan && r.itemId) {
    const named = namedSpells(r);
    const ntg = named.flatMap((s) => spellTargets(s));
    for (const t of ntg) {
      if (t.type === 'creature') plan = creaturePlan(t.creature, t.role === 'mount' ? 'mount' : t.role, { spell: t.spell, source: 'same-name spell' });
      else if (t.type === 'display') plan = { render: 'creature', role: 'shapeshift', display: t.display, form: t.form, spell: t.spell, source: 'same-name spell' };
      if (plan) break;
    }
    if (!plan) {
      // world doodads only make sense as back-pack props (Traveler's Backpack crates), not as spell looks
      const models = visualModels([...named, ...(self ? itemSpells(self) : [])])
        .filter((m) => !GENERIC_FX.test(m.path) && (!/^world\\/i.test(m.path) || (m.attach === 12 && r.category !== 'Spells')));
      if (models.length) plan = { render: 'spell-visual', models: models.slice(0, 3), spells: named, source: named.length ? 'same-name spell visual' : 'item spell visual' };
    }
  }
  if (!plan) {
    const reason = r.kind === 'service' ? 'service (no model by nature)' : r.kind === 'bundle' ? 'bundle (composite of its lines)'
      : !r.itemId ? 'no item' : !self ? 'no item_template row'
      : why.length ? why.join('; ')
      : r.category === 'Spells' ? 'spell visual (particle effect / server aura, no mesh to render)'
      : 'item has no model (icon only) and no model-bearing spell or preview';
    plan = { render: 'composite', reason };
  }
  if (self) r.icon = idiHas(self.displayid)?.icon || null;
  else if (r.service && items.get(SERVICE_ICON_ITEM[r.service])) r.icon = idiHas(items.get(SERVICE_ICON_ITEM[r.service]).displayid)?.icon || null;
  r.plan = plan;
  counts[plan.render] = (counts[plan.render] || 0) + 1;
}

const bundleLines = {};
for (const l of lines) (bundleLines[l.bundle_sku] ||= []).push(l.line_sku);
for (const r of rows) if (r.kind === 'bundle') r.lines = bundleLines[r.sku] || [];

writeJSON(path.join(o.out, '_work', 'resolve.json'), { generated: new Date().toISOString(), catalog: path.basename(o.catalog), counts, offers: rows });
console.log(counts);
const byCat = {};
for (const r of rows) { const k = r.category + ' ' + r.plan.render; byCat[k] = (byCat[k] || 0) + 1; }
console.log(byCat);
