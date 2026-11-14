// v3 image QA over EVERY published offer image (hero, card, cutout; armor also the -female set). Must end with 0 FAIL.
//   node qa-v3.mjs [--json <file>] [--txt <file>] [--only sku,sku]
// Checks (per image; thresholds in T below):
//   files      hero 1200x900, card 600x600, cutout 1200x900 with alpha; byte sizes within the spec band
//   empty      luminance histogram: not black / flat (mean, spread, near-black share), subject present
//   coverage   subject bounding box (difference from the studio backdrop, > 40 on a channel; glows count, the soft
//              contact shadow does not) spans 35-85 % of the frame on its larger axis; 'band' framings (bust / knees-up
//              armor shots) cut the subject on purpose where the slot band ends: a bust only at the bottom
//              (35-95 %, top margin >= 2 %), a mid-body / leg / foot crop also at the top (width 20-92 %)
//   centre     bounding-box centre within 12 % (x) / 18 % (y) of the frame centre ('band' framings: x only)
//   clipping   the subject touches no frame edge (> 1.5 % of an edge), except the edges a 'band' framing cuts
//   holes      cutout: no see-through body (semi-transparent share <= 0.5, lib/qa.mjs ghostScore) and no alpha holes:
//              <= 45 % of the solid geometry (renderer QA mask: opaque / alpha-key batches drawn flat white) may be
//              transparent in the textured cutout (hair / leaf cards are alpha-keyed by design)
//   blowout    no flat clipped highlights (lib/qa.mjs blowoutScore: >= 2 fully clipped 48 px cells, hero and card)
//   duplicate  non-armor groups: no two different offers share a near-identical card (dHash distance <= 6 AND subject
//              colour distance < 12) unless they are the same product (same name; the same creature / item display,
//              e.g. a mount and the hunter-pet skin of that creature; one model in variants named alike, e.g. "... Crescent";
//              a service and its potion or the token packs of
//              one currency: same icon in the services group), and no non-armor card shows the bare base mannequin
//   holes / ghost apply to 3D renders only (a composite's cutout carries its soft glow on purpose)
//   item       single-slot armor ('item' framing, cropped on the offered item; item-only mask pass): the item's bounding
//              box covers >= 25 % of the card and >= 20 % of the hero, its own pixels >= 12 % of the card, it touches no
//              edge, sits near the centre, and differs from the base outfit around it by >= 30 in mean luminance (when
//              the outfit is in view; a helm bust or knee boots fill the picture alone)
//              (contrast-adaptive filler in build.mjs). Items that cannot reach this get icon art.
//   female     armor renders have the female variant (hero/card/cutout-female.webp, same sizes)
import fs from 'node:fs';
import path from 'node:path';
import sharp from 'sharp';
import { args, readJSON, writeJSON } from './lib/common.mjs';
import { applyCatalogFixes } from './lib/catalog-fixes.mjs';
import { groupOf, GROUP_ORDER } from './lib/groups.mjs';
import { backdrop, SIZES } from './lib/renderer.mjs';
import { ghostScore, GHOST_LIMIT, blowoutScore, blowoutFlag } from './lib/qa.mjs';

const T = {
  bytes: { hero: [8e3, 1.6e6], card: [5e3, 9e5], cutout: [500, 1.6e6] }, // a glow-only effect has a near-empty cutout (additive light writes no alpha)
  meanLum: 10, spread: 6, nearBlack: 0.75,
  cover: [0.35, 0.85], centreX: 0.12, centreY: 0.18, edge: 0.015, hole: 0.45, dhash: 6, colour: 12, bandCover: [0.35, 0.95], cropWidth: [0.2, 0.92], itemBox: 0.25, itemBoxHero: 0.2, itemPixels: 0.12, itemContrast: 30,
};
const o = args();
const R = readJSON(path.join(o.out, '_work', 'resolve.json'));
applyCatalogFixes(R.offers); // lib/catalog-fixes.mjs (core rev_20261125_01)
const status = readJSON(path.join(o.out, '_work', 'build-status.json'));
const safe = (sku) => sku.replace(/[^a-z0-9._-]/gi, '_');
const only = o.only ? new Set(String(o.only).split(',')) : null;

const lum = (r, g, b) => 0.2126 * r + 0.7152 * g + 0.0722 * b;
async function raw(file, alpha = false) {
  const img = sharp(file);
  return alpha ? img.ensureAlpha().raw().toBuffer({ resolveWithObject: true }) : img.removeAlpha().raw().toBuffer({ resolveWithObject: true });
}

/** Robust bounding box of a boolean mask (rows / columns holding >= minShare of the mask's pixels on that line ignored). */
function bbox(mask, w, h) {
  const rows = new Uint32Array(h), cols = new Uint32Array(w);
  let n = 0;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (mask[y * w + x]) { rows[y]++; cols[x]++; n++; }
  if (!n) return null;
  const minR = Math.max(1, w * 0.002), minC = Math.max(1, h * 0.002);
  let y0 = 0, y1 = h - 1, x0 = 0, x1 = w - 1;
  while (y0 < h && rows[y0] < minR) y0++;
  while (y1 > 0 && rows[y1] < minR) y1--;
  while (x0 < w && cols[x0] < minC) x0++;
  while (x1 > 0 && cols[x1] < minC) x1--;
  if (x1 < x0 || y1 < y0) return null;
  return { x0, y0, x1, y1, n, rows, cols };
}

function geometry(mask, w, h, band, cut = { top: false, bottom: true }) {
  const b = bbox(mask, w, h);
  if (!b) return { fail: ['empty-subject'] };
  const fail = [];
  const bw = (b.x1 - b.x0 + 1) / w, bh = (b.y1 - b.y0 + 1) / h;
  const cx = (b.x0 + b.x1 + 1) / 2 / w - 0.5, cy = (b.y0 + b.y1 + 1) / 2 / h - 0.5;
  // band framings (single armor pieces framed on their slot) cut the body on purpose where the slot band ends: a bust
  // only at the bottom (height up to T.bandCover[1]); a crop that cuts top and bottom is measured on its width
  // (T.cropWidth); everything else 35-85 % on the larger axis
  const both = band && cut.top && cut.bottom;
  const cover = both ? bw : Math.max(bw, bh);
  const lim = !band ? T.cover : both ? T.cropWidth : T.bandCover;
  if (cover < lim[0] || cover > lim[1]) fail.push('coverage');
  if (Math.abs(cx) > T.centreX || (!band && Math.abs(cy) > T.centreY)) fail.push('centre');
  // edge contact: subject pixels on the outermost 2 px lines
  const edge = (pred, len) => { let c = 0; for (let i = 0; i < len; i++) if (pred(i)) c++; return c / len; };
  const on = (x, y) => mask[y * w + x];
  const e = {
    top: edge((x) => on(x, 0) || on(x, 1), w), bottom: edge((x) => on(x, h - 1) || on(x, h - 2), w),
    left: edge((y) => on(0, y) || on(1, y), h), right: edge((y) => on(w - 1, y) || on(w - 2, y), h),
  };
  for (const [k, v] of Object.entries(e)) if (v > T.edge && !(band && cut[k])) fail.push('clip-' + k);
  if (band && !cut.top && b.y0 / h < 0.02) fail.push('clip-top');
  return { fail, cover: +cover.toFixed(3), bw: +bw.toFixed(3), bh: +bh.toFixed(3), cx: +cx.toFixed(3), cy: +cy.toFixed(3), edges: Object.fromEntries(Object.entries(e).map(([k, v]) => [k, +v.toFixed(3)])) };
}

/**
 * Single-slot armor item checks (v3.1, item-only mask pass written by build.mjs to _work/qa-masks/<sku>[-female]-item-
 * {hero,card}.png): the offered item covers >= T.itemCover of the frame (pixels), touches no frame edge, sits near the
 * centre, and contrasts with the filler / skin around it (mean luminance delta >= T.itemContrast on the hero).
 */
async function itemChecks(dir, sfx) {
  const fail = [];
  const res = {};
  for (const k of ['hero', 'card']) {
    const f = path.join(o.out, '_work', 'qa-masks', `${path.basename(dir)}${sfx}-item-${k}.png`);
    if (!fs.existsSync(f)) { fail.push('item-mask-missing'); return { fail }; }
    const [w, h] = k === 'card' ? SIZES.card : SIZES.hero;
    const { data } = await sharp(f).resize(w, h).greyscale().raw().toBuffer({ resolveWithObject: true });
    const m = new Uint8Array(w * h);
    let n = 0;
    for (let i = 0; i < w * h; i++) if (data[i] > 192) { m[i] = 1; n++; } else if (data[i] > 64) m[i] = 2;
    const g = geometry(m.map((v) => (v === 1 ? 1 : 0)), w, h, false);
    const cover = n / (w * h), box = (g.bw ?? 0) * (g.bh ?? 0);
    res[k] = { cover: +cover.toFixed(3), box: +box.toFixed(3), cx: g.cx, cy: g.cy, edges: g.edges };
    if (box < (k === 'card' ? T.itemBox : T.itemBoxHero) || (k === 'card' && cover < T.itemPixels)) fail.push(`item-coverage-${k}`);
    if (g.edges && Object.values(g.edges).some((v) => v > T.edge)) fail.push(`item-clip-${k}`);
    if (Math.abs(g.cx) > 0.15 || Math.abs(g.cy) > 0.2) fail.push(`item-centre-${k}`);
    if (k === 'hero') res.mask = m;
  }
  const [W, H] = SIZES.hero;
  const img = await sharp(path.join(dir, `hero${sfx}.webp`)).removeAlpha().raw().toBuffer();
  const cut = await sharp(path.join(dir, `cutout${sfx}.webp`)).ensureAlpha().extractChannel(3).raw().toBuffer();
  const bg = await bgRaw(W, H);
  let si = 0, ni = 0, sf = 0, nf = 0, sb = 0;
  for (let p = 0; p < W * H; p++) {
    const L = 0.2126 * img[p * 3] + 0.7152 * img[p * 3 + 1] + 0.0722 * img[p * 3 + 2];
    if (res.mask[p] === 1) { si += L; ni++; sb += 0.2126 * bg[p * 3] + 0.7152 * bg[p * 3 + 1] + 0.0722 * bg[p * 3 + 2]; } else if (res.mask[p] === 2) { sf += L; nf++; }
  }
  // against the base outfit around it; with (almost) no outfit in view the item is the picture: recorded, not judged
  res.contrastRef = nf > ni * 0.25 ? 'filler' : 'none';
  res.contrast = +Math.abs((ni ? si / ni : 0) - (nf > ni * 0.25 ? sf / nf : ni ? sb / ni : 0)).toFixed(1);
  if (res.contrastRef === 'filler' && res.contrast < T.itemContrast) fail.push('item-contrast');
  delete res.mask;
  return { fail, ...res };
}

/** Largest enclosed transparent region inside the silhouette (alpha < 16, not reachable from the frame border). */
function holes(alpha, w, h, rgba) {
  const solid = new Uint8Array(w * h);
  let area = 0;
  // the contact shadow (black, alpha ~97) is not part of the subject: with it, the gap between a model and its own
  // shadow on the floor would count as an enclosed hole
  for (let i = 0; i < w * h; i++) {
    const shadow = alpha[i] <= 110 && Math.max(rgba[i * 4], rgba[i * 4 + 1], rgba[i * 4 + 2]) < 10;
    if (alpha[i] >= 16 && !shadow) { solid[i] = 1; area++; }
  }
  const seen = new Uint8Array(w * h);
  const stack = [];
  const flood = (s) => { let c = 0; stack.push(s); seen[s] = 1; while (stack.length) { const p = stack.pop(); c++; const x = p % w, y = (p - x) / w;
    for (const q of [x > 0 ? p - 1 : -1, x < w - 1 ? p + 1 : -1, y > 0 ? p - w : -1, y < h - 1 ? p + w : -1]) if (q >= 0 && !seen[q] && !solid[q]) { seen[q] = 1; stack.push(q); } } return c; };
  for (let x = 0; x < w; x++) { if (!solid[x] && !seen[x]) flood(x); const b = (h - 1) * w + x; if (!solid[b] && !seen[b]) flood(b); }
  for (let y = 0; y < h; y++) { const l = y * w, r = y * w + w - 1; if (!solid[l] && !seen[l]) flood(l); if (!solid[r] && !seen[r]) flood(r); }
  let maxHole = 0;
  for (let i = 0; i < w * h; i++) if (!solid[i] && !seen[i]) maxHole = Math.max(maxHole, flood(i));
  return area ? maxHole / area : 0;
}

async function dhash(file) {
  const { data } = await sharp(file).greyscale().resize(17, 16, { fit: 'fill' }).raw().toBuffer({ resolveWithObject: true });
  const bits = [];
  for (let y = 0; y < 16; y++) for (let x = 0; x < 16; x++) bits.push(data[y * 17 + x] > data[y * 17 + x + 1] ? 1 : 0);
  // mean colour of the subject (pixels that differ from the studio backdrop): one model in two colours = two products
  const im = await raw(file);
  const bg = await bgRaw(im.info.width, im.info.height);
  const sum = [0, 0, 0];
  let n = 0;
  for (let i = 0; i < im.data.length; i += 3) {
    if (Math.max(Math.abs(im.data[i] - bg[i]), Math.abs(im.data[i + 1] - bg[i + 1]), Math.abs(im.data[i + 2] - bg[i + 2])) <= 40) continue;
    sum[0] += im.data[i]; sum[1] += im.data[i + 1]; sum[2] += im.data[i + 2]; n++;
  }
  bits.rgb = sum.map((v) => (n ? v / n : 0));
  return bits;
}
const cdist = (a, b) => Math.hypot(a.rgb[0] - b.rgb[0], a.rgb[1] - b.rgb[1], a.rgb[2] - b.rgb[2]);
const ham = (a, b) => a.reduce((s, v, i) => s + (v !== b[i]), 0);

const bgCache = {};
async function bgRaw(w, h) { const k = w + 'x' + h; if (!bgCache[k]) bgCache[k] = (await sharp(await backdrop(w, h)).removeAlpha().raw().toBuffer()); return bgCache[k]; }

async function checkSet(dir, sfx, band, model, bodyKind = false, cuts = undefined, itemFraming = false) {
  const out = { fail: [] };
  const f = (n) => path.join(dir, `${n}${sfx}.webp`);
  for (const n of ['hero', 'card', 'cutout']) {
    if (!fs.existsSync(f(n))) { out.fail.push(`missing-${n}`); continue; }
    const m = await sharp(f(n)).metadata();
    const want = n === 'card' ? SIZES.card : SIZES.hero;
    if (m.width !== want[0] || m.height !== want[1]) out.fail.push(`size-${n}`);
    if (n === 'cutout' && !m.hasAlpha) out.fail.push('cutout-alpha');
    const bytes = fs.statSync(f(n)).size;
    if (bytes < T.bytes[n][0] || bytes > T.bytes[n][1]) out.fail.push(`bytes-${n}`);
    out[n + 'Bytes'] = bytes;
  }
  if (out.fail.some((x) => x.startsWith('missing') || x.startsWith('size'))) return out;
  // luminance histogram (hero + card)
  for (const n of ['hero', 'card']) {
    const { data, info } = await raw(f(n));
    let s = 0, s2 = 0, black = 0;
    const px = info.width * info.height;
    for (let i = 0; i < data.length; i += 3) { const L = lum(data[i], data[i + 1], data[i + 2]); s += L; s2 += L * L; if (L < 6) black++; }
    const mean = s / px, sd = Math.sqrt(Math.max(0, s2 / px - mean * mean));
    out[n + 'Lum'] = { mean: +mean.toFixed(1), sd: +sd.toFixed(1), black: +(black / px).toFixed(3) };
    if (mean < T.meanLum || sd < T.spread || black / px > T.nearBlack) out.fail.push(`dark-${n}`);
    const bo = await blowoutScore(fs.readFileSync(f(n)));
    if (blowoutFlag(bo)) out.fail.push(`blowout-${n}`);
    out[n + 'Blowout'] = bo.solidCells;
  }
  // hero framing from the cutout alpha; card framing from the difference to the studio backdrop
  const cut = await raw(f('cutout'), true);
  const { width: w, height: h } = cut.info;
  const alpha = new Uint8Array(w * h);
  for (let i = 0; i < w * h; i++) alpha[i] = cut.data[i * 4 + 3];
  // framing of hero and card from the difference to the studio backdrop (glow-only subjects leave no alpha in the cutout)
  const diffMask = async (n) => {
    const im = await raw(f(n));
    const bg = await bgRaw(im.info.width, im.info.height);
    const m = new Uint8Array(im.info.width * im.info.height);
    for (let i = 0, p = 0; p < m.length; p++, i += 3) m[p] = Math.max(Math.abs(im.data[i] - bg[i]), Math.abs(im.data[i + 1] - bg[i + 1]), Math.abs(im.data[i + 2] - bg[i + 2])) > 40 ? 1 : 0;
    return { m, w: im.info.width, h: im.info.height };
  };
  const hm = await diffMask('hero');
  const cmk = await diffMask('card');
  let gh = {}, gc = {};
  if (itemFraming) {
    // single-slot armor (v3.1): the shot is cropped on the item, the body may leave every edge; the item is measured
    out.item = await itemChecks(dir, sfx);
    out.fail.push(...out.item.fail);
  } else {
    gh = geometry(hm.m, hm.w, hm.h, band, cuts);
    out.hero = gh;
    out.fail.push(...(gh.fail || []).map((x) => 'hero-' + x));
    gc = geometry(cmk.m, cmk.w, cmk.h, band, cuts);
    out.card = gc;
    out.fail.push(...(gc.fail || []).map((x) => 'card-' + x));
  }
  // see-through bodies and alpha holes (3D renders; a composite's cutout carries its soft glow on purpose)
  if (model) {
  // alpha holes: solid geometry (QA mask from the renderer: opaque / alpha-key batches drawn flat) that is transparent in
  // the textured cutout. Real gaps between parts are not in the mask, so only texture / alpha faults count.
  const mf = path.join(o.out, '_work', 'qa-masks', `${path.basename(dir)}${sfx}.png`);
  let body = bodyKind;
  if (fs.existsSync(mf)) {
    const { data: mk } = await sharp(mf).resize(w, h).greyscale().raw().toBuffer({ resolveWithObject: true });
    let geo = 0, miss = 0;
    for (let i = 0; i < w * h; i++) if (mk[i] >= 128) { geo++; if (alpha[i] < 16) miss++; }
    out.hole = geo ? +(miss / geo).toFixed(3) : 0;
    if (geo < w * h * 0.002) body = false; // a model of light only (wisp, glow orb): no solid body that could be see-through
    out.holeSource = 'geometry-mask';
  } else { out.hole = +holes(alpha, w, h, cut.data).toFixed(3); out.holeSource = 'enclosed'; }
  if (out.hole > T.hole) out.fail.push('hole');
  // see-through body: only for models with a body (creatures, mounts, characters); worn effects, weapon glows and
  // light-only models are effects by nature
  out.ghost = +(await ghostScore(fs.readFileSync(f('cutout')))).toFixed(3);
  if (out.ghost > GHOST_LIMIT && body) out.fail.push('ghost');
  }
  delete gh.fail; delete gc.fail;
  return out;
}

const results = {};
const hashes = [];
let baseHash = null;
const baseRef = path.join(o.out, '_work', 'qa-reference', 'base-mannequin-card.webp');
if (fs.existsSync(baseRef)) baseHash = await dhash(baseRef);
const t0 = Date.now();
let k = 0;
for (const x of R.offers) {
  if (only && !only.has(x.sku)) continue;
  const st = status[x.sku] || {};
  const g = groupOf(x);
  const dir = path.join(o.out, safe(x.sku));
  const band = st.framing === 'band';
  const r = { group: g, name: x.name, kind: st.kind, render: st.kind === 'composite' ? 'composite:' + st.style : st.render, framing: st.framing || 'full', fail: [] };
  if (!st.ok) r.fail.push('build-failed');
  const main = await checkSet(dir, '', band, st.kind === 'model', ['creature', 'mount', 'model', 'gameobject', 'item-model', 'armor'].includes(st.render), st.cut, st.framing === 'item');
  r.main = main; r.fail.push(...main.fail);
  if (st.kind === 'model' && x.plan.render === 'armor') {
    const fem = await checkSet(dir, '-female', band, true, true, st.cut, st.framing === 'item');
    r.female = fem; r.fail.push(...fem.fail.map((y) => 'female-' + y));
  }
  if (fs.existsSync(path.join(dir, 'card.webp'))) {
    const hsh = await dhash(path.join(dir, 'card.webp'));
    if (g !== 'armor') hashes.push({ sku: x.sku, g, hsh, name: x.name, cat: x.category, icon: x.icon, model: st.source?.model || st.source?.models?.join('+') || null, display: st.source?.creatureDisplay ?? st.source?.itemDisplay ?? null });
    if (g !== 'armor' && baseHash && ham(hsh, baseHash) <= T.dhash) r.fail.push('bare-mannequin');
  }
  results[x.sku] = r;
  if (++k % 100 === 0) console.log(`${k} checked, ${Math.round((Date.now() - t0) / 1000)}s`);
}
// duplicates among non-armor offers: same picture for different products
const stem = (n) => n.toLowerCase().replace(/\s*\([^)]*\)\s*$/, '').replace(/\b(reins|whistle|of the|book of)\b/g, '').trim();
for (let i = 0; i < hashes.length; i++) for (let j = i + 1; j < hashes.length; j++) {
  const a = hashes[i], b = hashes[j];
  if (ham(a.hsh, b.hsh) > T.dhash || cdist(a.hsh, b.hsh) >= T.colour) continue;
  // the same product sold twice / in another form: same name; the same creature or item display (a mount and the hunter
  // pet skin of that creature); a service and its potion item, or currency packs of one token (same icon, services group)
  const last = (n) => n.toLowerCase().replace(/\s*\([^)]*\)\s*$/, '').split(/\s+/).pop();
  // variants of one model: same model file, or model files that differ only in a variant suffix (alysrazor_wings_01 /
  // _01_fire, cape_special_domination_d_01 / _d_02), and names ending in the same word (... Feathers, ... Crescent)
  const base = (m) => (m || '').toLowerCase().split(/[\\/]/).pop().replace(/\.m2$/, '');
  const [ba, bb] = [base(a.model), base(b.model)];
  const sameFamily = a.model && b.model && (a.model === b.model || (Math.min(ba.length, bb.length) >= 12 && (ba.startsWith(bb) || bb.startsWith(ba))) || (ba.length >= 20 && ba.slice(0, 20) === bb.slice(0, 20)));
  if (a.name === b.name || (a.display && a.display === b.display) || (sameFamily && (stem(a.name) === stem(b.name) || last(a.name) === last(b.name)))) continue;
  if (a.g === 'services' && b.g === 'services' && a.icon && a.icon.toLowerCase() === (b.icon || '').toLowerCase()) continue;
  for (const [p, q] of [[a, b], [b, a]]) { results[p.sku].fail.push('duplicate'); (results[p.sku].dupOf ||= []).push(q.sku); }
}
for (const r of Object.values(results)) { r.fail = [...new Set(r.fail)]; r.pass = r.fail.length === 0; }

// report
const groups = {};
for (const [sku, r] of Object.entries(results)) {
  const g = (groups[r.group] ||= { count: 0, pass: 0, fail: 0, female: 0, failed: [] });
  g.count++;
  if (r.pass) g.pass++; else { g.fail++; g.failed.push(sku); }
  if (r.female && !r.female.fail.length) g.female++;
}
const summary = { offers: Object.keys(results).length, pass: Object.values(results).filter((r) => r.pass).length, fail: Object.values(results).filter((r) => !r.pass).length };
const out = { schema: 1, generated: new Date().toISOString(), thresholds: T, summary, groups, offers: results };
if (o.json) writeJSON(o.json, out);
const lines = [];
lines.push(`P20 shop renders v3 - automated image QA (tools/shop-renders/qa-v3.mjs), ${out.generated}`);
lines.push(`Output: ${o.out}  (client-origin, private: D-010/D-011/D-032)`);
lines.push(`Thresholds: ${JSON.stringify(T)}`);
lines.push('');
lines.push(`TOTAL offers ${summary.offers}  PASS ${summary.pass}  FAIL ${summary.fail}`);
lines.push('');
lines.push('group      count  pass  fail  female-variant-ok');
for (const g of GROUP_ORDER.filter((q) => groups[q])) lines.push(`${g.padEnd(10)} ${String(groups[g].count).padStart(5)} ${String(groups[g].pass).padStart(5)} ${String(groups[g].fail).padStart(5)}  ${g === 'armor' ? groups[g].female : '-'}`);
const fails = Object.entries(results).filter(([, r]) => !r.pass);
if (fails.length) {
  lines.push('', 'FAILURES');
  for (const [sku, r] of fails) lines.push(`${sku}\t${r.group}\t${r.render}\t${r.fail.join(',')}\t${r.name}${r.dupOf ? '\tdup of ' + r.dupOf.join(',') : ''}`);
}
const txt = lines.join('\n') + '\n';
if (o.txt) fs.writeFileSync(o.txt, txt);
console.log(txt.split('\n').slice(0, 16 + Math.min(fails.length, 80)).join('\n'));
console.log(`QA ${summary.fail ? 'FAILED' : 'PASSED'} in ${Math.round((Date.now() - t0) / 1000)}s`);
process.exitCode = summary.fail ? 1 : 0;
