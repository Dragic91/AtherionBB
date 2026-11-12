// Step 2: convert + render every resolved offer into <out>/<sku>/ (model.glb, hero.webp, card.webp, cutout.webp, meta.json).
// Models: M2 -> GLB (lib/gltf.mjs), rendered headless (lib/renderer.mjs). Offers without a model, or whose model fails,
// get composite art (lib/composite.mjs). Incremental: an offer is redone only when its plan changed or --force.
//   node build.mjs [--only sku,sku] [--render mount,creature,...] [--limit N] [--force]
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { args, readJSON, writeJSON, mkdirp } from './lib/common.mjs';
import { creaturePart, gameObjectPart, itemPart, EXPORT_ANIMS } from './lib/model.mjs';
import { characterParts } from './lib/character.mjs';
import { buildGLB } from './lib/gltf.mjs';
import { Renderer, writeImages } from './lib/renderer.mjs';
import { writeComposite } from './lib/composite.mjs';

const o = args();
const R = readJSON(path.join(o.out, '_work', 'resolve.json'));
let offers = R.offers;
if (o.only) { const s = new Set(String(o.only).split(',')); offers = offers.filter((x) => s.has(x.sku)); }
if (o.render) { const s = new Set(String(o.render).split(',')); offers = offers.filter((x) => s.has(x.plan.render)); }
if (o.limit) offers = offers.slice(0, Number(o.limit));

const statusFile = path.join(o.out, '_work', 'build-status.json');
const status = fs.existsSync(statusFile) ? readJSON(statusFile) : {};
const planHash = (x) => crypto.createHash('sha1').update(JSON.stringify([x.plan, x.icon, x.lines || [], 4])).digest('hex').slice(0, 12);
const safe = (sku) => sku.replace(/[^a-z0-9._-]/gi, '_');

// per-render camera/pose choices
const VIEW = {
  mount: { azimuth: 38, elevation: 12 },
  creature: { azimuth: 38, elevation: 12 },
  gameobject: { azimuth: 35, elevation: 22 },
  'item-model': { azimuth: 35, elevation: 18 },
  weapon: { azimuth: 90, elevation: 0, ground: false, diagonal: true },
  armor: { azimuth: 30, elevation: 8 },
};

async function buildModel(x) {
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
    const sub = p.inv === 14 ? 'Shield' : null;
    const part = await itemPart(p.display, 0, sub);
    parts = [part];
    source = { itemDisplay: p.display, model: part.info.model, via: p.source || 'item' };
  } else if (p.render === 'armor') {
    const c = await characterParts(p.items.map((i) => ({ inv: i.inv, display: i.display })));
    parts = c.parts;
    source = { itemDisplays: p.items.map((i) => i.display), items: p.items.map((i) => i.item), mannequin: c.info.model, missing: c.info.missing, via: p.source || 'item' };
  } else throw new Error('no model plan');
  const { glb, stats } = buildGLB(parts, { animations: EXPORT_ANIMS });
  if (!stats.primitives) throw new Error('model has no textured geometry');
  return { glb, stats, source, particles: parts.reduce((a, q) => a + (q.m2.particleCount || 0), 0) };
}

const renderer = await new Renderer().start();
console.log('WebGL:', renderer.gl);
let done = 0, skipped = 0, failed = 0;
const t0 = Date.now();
const modelOffers = offers.filter((x) => x.plan.render !== 'composite');
const compositeOffers = offers.filter((x) => x.plan.render === 'composite');

for (const x of modelOffers) {
  const dir = mkdirp(path.join(o.out, safe(x.sku)));
  const h = planHash(x);
  if (!o.force && status[x.sku]?.hash === h && status[x.sku].ok && fs.existsSync(path.join(dir, 'hero.webp'))) { skipped++; continue; }
  const st = { hash: h, render: x.plan.render, at: new Date().toISOString() };
  try {
    const t = Date.now();
    const m = await buildModel(x);
    fs.writeFileSync(path.join(dir, 'model.glb'), m.glb);
    const single = x.plan.render === 'armor' && x.plan.items.length === 1 ? x.plan.items[0].inv : 0;
    const view = { ...VIEW[x.plan.render], ...(x.plan.render === 'weapon' && x.plan.inv === 14 ? { azimuth: -90 } : {}), ...(single === 1 ? { focusTop: 0.3, azimuth: 35, elevation: 6 } : single === 3 ? { focusTop: 0.4 } : single === 16 ? { azimuth: 215 } : {}) };
    const shots = await renderer.render(path.join(dir, 'model.glb'), view);
    const img = await writeImages(dir, shots);
    if (img.alphaMean < 1) throw new Error('render is empty');
    Object.assign(st, { ok: true, kind: 'model', source: m.source, stats: m.stats, particlesSkipped: m.particles, clip: shots.clip, ms: Date.now() - t });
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
await renderer.close();

// composites: icon-only offers, failed models (fallback), then bundles (from their lines' renders)
const failedModels = offers.filter((x) => x.plan.render !== 'composite' && status[x.sku] && !status[x.sku].ok);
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
