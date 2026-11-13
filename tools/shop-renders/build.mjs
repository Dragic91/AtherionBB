// Step 2: convert + render every resolved offer into <out>/<sku>/ (model.glb, hero.webp, card.webp, cutout.webp; armor also
// the -female variant). Models: M2 -> GLB (lib/gltf.mjs), rendered headless (lib/renderer.mjs), checked (lib/qa.mjs).
// Offers without a model, or whose model fails, get composite art (lib/composite.mjs).
// Incremental: an offer is redone only when its plan changed or --force.
//   node build.mjs [--only sku,sku] [--render mount,creature,...] [--limit N] [--force] [--composites-only]
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { args, readJSON, writeJSON, mkdirp } from './lib/common.mjs';
import { creaturePart, gameObjectPart, itemPart, loadModel, resolveTextures, EXPORT_ANIMS } from './lib/model.mjs';
import { characterParts } from './lib/character.mjs';
import { buildGLB } from './lib/gltf.mjs';
import { Renderer, writeImages, backdrop, SIZES } from './lib/renderer.mjs';
import { writeComposite } from './lib/composite.mjs';
import { darkPatchScore, backgroundMismatch, blowoutScore, blowoutFlag } from './lib/qa.mjs';

// Blown-out stills (additive particles / cards piling up at rest, e.g. missile models): retry with dimmer particles, then
// without particles, then with dimmer additive cards; the chosen hints are written into the GLB (asset.extras) so the
// interactive viewer shows the same thing (wow-model-core.js renderHints).
const BLOWOUT_LADDER = [{ particleIntensity: 0.35 }, { particleIntensity: 0 }, { particleIntensity: 0, additiveIntensity: 0.4 }];
function patchGlbHints(file, hints) {
  const b = fs.readFileSync(file);
  const jlen = b.readUInt32LE(12);
  const j = JSON.parse(b.toString('utf8', 20, 20 + jlen));
  j.asset.extras = { ...(j.asset.extras || {}), ...hints };
  let json = Buffer.from(JSON.stringify(j), 'utf8');
  json = Buffer.concat([json, Buffer.alloc((4 - (json.length % 4)) % 4, 0x20)]);
  const rest = b.subarray(20 + jlen);
  const head = Buffer.alloc(20);
  head.write('glTF', 0, 'latin1'); head.writeUInt32LE(2, 4); head.writeUInt32LE(20 + json.length + rest.length, 8);
  head.writeUInt32LE(json.length, 12); head.write('JSON', 16, 'latin1');
  fs.writeFileSync(file, Buffer.concat([head, json, rest]));
}
async function renderChecked(dir, glbName, view, suffix) {
  let shots = await renderer.render(path.join(dir, glbName), view);
  let img = await writeImages(dir, shots, suffix);
  let bo = await blowoutScore(fs.readFileSync(path.join(dir, `hero${suffix}.webp`)));
  let hints = null;
  const first = bo;
  for (const h of BLOWOUT_LADDER) {
    if (!blowoutFlag(bo)) break;
    hints = h;
    shots = await renderer.render(path.join(dir, glbName), { ...view, hints: h });
    img = await writeImages(dir, shots, suffix);
    bo = await blowoutScore(fs.readFileSync(path.join(dir, `hero${suffix}.webp`)));
  }
  if (hints) patchGlbHints(path.join(dir, glbName), hints);
  return { shots, img, blowout: { solidCells: bo.solidCells, whiteRatio: +bo.whiteRatio.toFixed(4), flag: blowoutFlag(bo) || undefined,
    fixedFrom: hints ? first.solidCells : undefined, hints: hints || undefined } };
}

const o = args();
const R = readJSON(path.join(o.out, '_work', 'resolve.json'));
let offers = R.offers;
if (o.only) { const s = new Set(String(o.only).split(',')); offers = offers.filter((x) => s.has(x.sku)); }
if (o.render) { const s = new Set(String(o.render).split(',')); offers = offers.filter((x) => s.has(x.plan.render)); }
if (o.limit) offers = offers.slice(0, Number(o.limit));

const statusFile = path.join(o.out, '_work', 'build-status.json');
const status = fs.existsSync(statusFile) ? readJSON(statusFile) : {};
const PIPELINE = 6; // bump when the renderer/converter output changes for every offer
const planHash = (x) => crypto.createHash('sha1').update(JSON.stringify([x.plan, x.icon, x.lines || [], PIPELINE])).digest('hex').slice(0, 12);
const safe = (sku) => sku.replace(/[^a-z0-9._-]/gi, '_');

// per-render camera/pose choices
const VIEW = {
  mount: { azimuth: 38, elevation: 12 },
  creature: { azimuth: 38, elevation: 12 },
  gameobject: { azimuth: 35, elevation: 22 },
  'item-model': { azimuth: 35, elevation: 18 },
  weapon: { azimuth: 90, elevation: 0, ground: false, diagonal: true },
  armor: { azimuth: 30, elevation: 8 },
  model: { azimuth: 70, elevation: 10, ground: false, diagonal: true },
  'spell-visual': { azimuth: 30, elevation: 8 },
  illusion: { azimuth: 90, elevation: 0, ground: false, diagonal: true },
};
// single armor pieces: frame the body band the piece covers (fractions of the character's height, bottom = 0)
const BAND = { 1: [0.72, 1], 3: [0.62, 1], 10: [0.3, 0.64], 9: [0.38, 0.68], 6: [0.44, 0.68], 8: [0, 0.3], 7: [0, 0.62], 4: [0.45, 0.9], 5: [0.45, 0.9], 19: [0.4, 0.9] };
const HEAD_ATTACH = new Set([11, 20, 66, 67]);
const HAND_ATTACH = new Set([1, 2, 21, 22]);
// looks that read well worn by the mannequin (head, back, chest); anything else (shoulder pets, base auras, hand props)
// sits at odd offsets on our mannequin and is shown on its own
const WORN_ATTACH = new Set([11, 12, 15, 20, 34, 66, 67]);
const worn = (m) => m.attach !== null && WORN_ATTACH.has(m.attach);

function viewFor(x) {
  const p = x.plan;
  const v = { ...VIEW[p.render] };
  if (p.render === 'weapon' && p.inv === 14) v.azimuth = -90;
  if (p.render === 'armor' && p.items.length === 1) {
    const inv = p.items[0].inv;
    if (inv === 16) v.azimuth = 215;
    else if (BAND[inv]) Object.assign(v, { focusBand: BAND[inv] }, inv === 1 ? { azimuth: 35, elevation: 6 } : {});
  }
  if (p.render === 'spell-visual') {
    if (!p.models.some(worn)) Object.assign(v, { azimuth: 38, elevation: 14 });
    else if (p.models.some((m) => HEAD_ATTACH.has(m.attach))) Object.assign(v, { focusBand: [0.62, 1], azimuth: 35, elevation: 6 });
    else if (p.models.some((m) => m.attach === 12)) v.azimuth = 205;
  }
  return v;
}

async function standalone(file, name) {
  const m = loadModel(file);
  const tx = await resolveTextures(m, {});
  return { name, ...m, texture: (i) => tx[i] || null, visible: null };
}

async function buildModel(x, variant = null) {
  const p = x.plan;
  let parts, source = {};
  if (p.render === 'mount' || p.render === 'creature') {
    const part = await creaturePart(p.display);
    parts = [part];
    source = { creature: p.creature ?? null, creatureDisplay: p.display, model: part.info.model, spell: p.spell ?? null, via: p.source || p.role };
  } else if (p.render === 'gameobject') {
    const part = await gameObjectPart(p.display);
    parts = [part];
    source = { gameobject: p.gameobject, gameobjectDisplay: p.display, model: part.info.model, spell: p.spell };
  } else if (p.render === 'weapon' || p.render === 'item-model') {
    const part = await itemPart(p.display, 0, p.inv === 14 ? 'Shield' : null);
    parts = [part];
    source = { itemDisplay: p.display, model: part.info.model, via: p.source || 'item' };
  } else if (p.render === 'armor') {
    const c = await characterParts(p.items.map((i) => ({ inv: i.inv, display: i.display })), { sex: variant === 'female' ? 1 : 0 });
    parts = c.parts;
    source = { itemDisplays: p.items.map((i) => i.display), items: p.items.map((i) => i.item), mannequin: c.info.model, missing: c.info.missing, via: p.source || 'item' };
  } else if (p.render === 'illusion') {
    // stock showcase sword + the enchant's ItemVisualEffects models on the weapon's visual attachments (slot i -> id i)
    const sword = await itemPart(p.weaponDisplay, 0);
    parts = [sword];
    for (const fx of p.effects) {
      const m = await standalone(fx.path, 'fx' + fx.slot);
      parts.push({ ...m, attach: { part: 0, id: fx.slot } });
    }
    source = { enchant: p.enchant, itemVisual: p.itemVisual, effects: [...new Set(p.effects.map((f) => f.path))], weapon: sword.info.model, via: 'SpellItemEnchantment' };
  } else if (p.render === 'model') {
    parts = [await standalone(p.model, 'model')];
    source = { creature: p.creature, model: parts[0].path, via: 'reference creature model path' };
  } else if (p.render === 'spell-visual') {
    // body looks (horns, wings, back-packs, auras) are shown worn; hand-held props (potions, orbs) on their own
    const attached = p.models.filter(worn);
    if (attached.length) {
      const c = await characterParts([], { extra: attached.map((m) => ({ path: m.path, attach: m.attach })) });
      parts = c.parts;
      source = { spells: p.spells, models: attached.map((m) => m.path), attach: attached.map((m) => m.attach), mannequin: c.info.model, missing: c.info.missing, via: p.source };
    } else {
      parts = [await standalone(p.models[0].path, 'effect')];
      source = { spells: p.spells, models: [parts[0].path], via: p.source };
    }
  } else throw new Error('no model plan');
  if (p.creatureSource) source.creatureSource = p.creatureSource;
  const { glb, stats } = buildGLB(parts, { animations: EXPORT_ANIMS });
  if (!stats.primitives && !stats.emitters) throw new Error('model has no textured geometry and no particle emitter');
  return { glb, stats, source, particles: parts.reduce((a, q) => a + (q.m2.particleCount || 0), 0) };
}

async function qa(dir, suffix = '') {
  const cut = fs.readFileSync(path.join(dir, `cutout${suffix}.webp`));
  const dark = await darkPatchScore(cut);
  const mismatch = await backgroundMismatch(cut, fs.readFileSync(path.join(dir, `hero${suffix}.webp`)), await backdrop(...SIZES.hero));
  return { darkRatio: +dark.darkRatio.toFixed(4), darkBlock: +dark.darkBlock.toFixed(3), mismatch: +mismatch.toFixed(4), flag: mismatch > 0.01 || undefined };
}

let done = 0, skipped = 0, failed = 0;
const t0 = Date.now();
const modelOffers = o['composites-only'] ? [] : offers.filter((x) => x.plan.render !== 'composite');
const compositeOffers = offers.filter((x) => x.plan.render === 'composite');

const renderer = modelOffers.length ? await new Renderer().start() : null;
if (renderer) console.log('WebGL:', renderer.gl);
for (const x of modelOffers) {
  const dir = mkdirp(path.join(o.out, safe(x.sku)));
  const h = planHash(x);
  if (!o.force && status[x.sku]?.hash === h && status[x.sku].ok && fs.existsSync(path.join(dir, 'hero.webp'))) { skipped++; continue; }
  const st = { hash: h, render: x.plan.render, at: new Date().toISOString() };
  for (const f of ['model-female.glb', 'hero-female.webp', 'card-female.webp', 'cutout-female.webp']) fs.rmSync(path.join(dir, f), { force: true });
  try {
    const t = Date.now();
    const m = await buildModel(x);
    fs.writeFileSync(path.join(dir, 'model.glb'), m.glb);
    const view = viewFor(x);
    const { shots, img, blowout } = await renderChecked(dir, 'model.glb', view, '');
    if (img.alphaMean < 1) throw new Error('render is empty');
    Object.assign(st, { ok: true, kind: 'model', source: m.source, stats: m.stats, particles: m.particles, emitters: m.stats.emitters, clip: shots.clip, qa: { ...(await qa(dir)), blowout } });
    // armor: a female mannequin variant too (model-female.glb + hero/card/cutout-female.webp)
    if (x.plan.render === 'armor') {
      const f = await buildModel(x, 'female');
      fs.writeFileSync(path.join(dir, 'model-female.glb'), f.glb);
      const fr = await renderChecked(dir, 'model-female.glb', view, '-female');
      st.variants = { female: { missing: f.source.missing, qa: { ...(await qa(dir, '-female')), blowout: fr.blowout } } };
    }
    st.ms = Date.now() - t;
    if (st.qa.flag || st.qa.blowout.flag || st.qa.blowout.hints) console.log('QA', x.sku, x.name, JSON.stringify(st.qa));
    done++;
  } catch (e) {
    st.ok = false; st.error = String(e.message || e);
    for (const f of ['model.glb', 'hero.webp', 'card.webp', 'cutout.webp']) fs.rmSync(path.join(dir, f), { force: true });
    failed++;
    console.log('FAIL', x.sku, x.name, '-', st.error);
  }
  status[x.sku] = st;
  if ((done + failed) % 25 === 0) { writeJSON(statusFile, status); console.log(`${done + failed}/${modelOffers.length} ok=${done} fail=${failed} skip=${skipped} ${Math.round((Date.now() - t0) / 1000)}s`); }
}
await renderer?.close();

// composites: icon-only offers, failed models (fallback), then bundles (from their lines' renders)
const failedModels = offers.filter((x) => x.plan.render !== 'composite' && status[x.sku] && !status[x.sku].ok && status[x.sku].kind !== 'composite');
const comp = [...compositeOffers.filter((x) => x.kind !== 'bundle'), ...failedModels, ...compositeOffers.filter((x) => x.kind === 'bundle')];
for (const x of comp) {
  const dir = mkdirp(path.join(o.out, safe(x.sku)));
  const prev = status[x.sku];
  const fallback = x.plan.render !== 'composite';
  // bundle group shot: whole-model lines first (mounts, full sets, creatures, weapons); close-up helm/shoulder lines last
  const rank = (l) => {
    const s = status[l];
    const items = s?.source?.items?.length || 0;
    return { mount: 0, armor: items > 1 ? 1 : 5, creature: 2, weapon: 3, gameobject: 4, 'item-model': 4 }[s?.render] ?? 6;
  };
  const lineCutouts = [...(x.lines || [])].sort((a, b) => rank(a) - rank(b))
    .map((l) => path.join(o.out, safe(l), 'cutout.webp')).filter((f) => fs.existsSync(f) && status[path.basename(path.dirname(f))]?.kind === 'model');
  const h = planHash(x) + (fallback ? '-fb' : '') + lineCutouts.length;
  if (!o.force && prev?.hash === h && prev.ok && fs.existsSync(path.join(dir, 'hero.webp'))) { skipped++; continue; }
  for (const f of ['model.glb', 'model-female.glb', 'hero-female.webp', 'card-female.webp', 'cutout-female.webp']) fs.rmSync(path.join(dir, f), { force: true });
  try {
    const r = await writeComposite(dir, x, { assets: o.assets, lineCutouts });
    if (!r) throw new Error('no icon and no store art for a composite');
    status[x.sku] = { hash: h, ok: true, kind: 'composite', render: 'composite', style: r.style, used: r.used,
      reason: fallback ? `model failed: ${prev?.error}` : x.plan.reason, modelError: fallback ? prev?.error : undefined, lines: lineCutouts.length || undefined, at: new Date().toISOString() };
    if (fallback) status[x.sku].modelPlan = x.plan.render;
    done++;
  } catch (e) {
    status[x.sku] = { hash: h, ok: false, kind: 'failed', render: x.plan.render, error: String(e.message || e), reason: x.plan.reason || prev?.error, at: new Date().toISOString() };
    failed++;
    console.log('FAIL composite', x.sku, x.name, '-', e.message);
  }
}
writeJSON(statusFile, status);
console.log(`done=${done} failed=${failed} skipped=${skipped} in ${Math.round((Date.now() - t0) / 1000)}s`);
