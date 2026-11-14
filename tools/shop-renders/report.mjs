// Step 3: index.json (sku -> files, kind, source ids) + manifest.tsv (sha256) in <out>, contact sheets + coverage TSV in
// --sheets <dir> (review only). The index is what the website private build / launcher art feed consume.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import sharp from 'sharp';
import { args, readJSON, writeJSON, mkdirp } from './lib/common.mjs';
import { applyCatalogFixes } from './lib/catalog-fixes.mjs';
import { SIZES } from './lib/renderer.mjs';

const o = args();
const R = readJSON(path.join(o.out, '_work', 'resolve.json'));
applyCatalogFixes(R.offers); // lib/catalog-fixes.mjs (core rev_20261125_01)
const status = readJSON(path.join(o.out, '_work', 'build-status.json'));
const safe = (sku) => sku.replace(/[^a-z0-9._-]/gi, '_');
const glbAnims = (file) => {
  const b = fs.readFileSync(file);
  const len = b.readUInt32LE(12);
  const j = JSON.parse(b.toString('utf8', 20, 20 + len));
  return (j.animations || []).map((a) => a.name);
};

const index = { schema: 1, generated: new Date().toISOString(), origin: 'client', note: 'Client-origin renders (D-032): private builds/feeds only.',
  sizes: { hero: SIZES.hero, card: SIZES.card, cutout: SIZES.hero }, offers: {} };
const cover = [];
const counts = { model: 0, composite: 0, failed: 0 };
const byRender = {};
for (const x of R.offers) {
  const st = status[x.sku];
  const d = safe(x.sku);
  const has = (f) => fs.existsSync(path.join(o.out, d, f));
  let kind = 'failed';
  if (st?.ok && has('hero.webp')) kind = st.kind;
  counts[kind]++;
  const rk = `${x.category}\t${kind === 'model' ? x.plan.render : kind === 'composite' ? 'composite:' + (st.style || '') : 'failed'}`;
  byRender[rk] = (byRender[rk] || 0) + 1;
  cover.push([x.sku, x.category, x.kind, kind, kind === 'model' ? x.plan.render : st?.style || '', (kind === 'model' ? '' : (st?.reason || st?.error || x.plan.reason || '')).replace(/\s+/g, ' '), x.name]);
  if (kind === 'failed') continue;
  const e = { name: x.name, category: x.category, offerKind: x.kind, kind, render: kind === 'model' ? x.plan.render : 'composite',
    files: { hero: `${d}/hero.webp`, card: `${d}/card.webp`, cutout: `${d}/cutout.webp` } };
  if (kind === 'model' && has('model.glb')) {
    e.files.model = `${d}/model.glb`; e.animations = glbAnims(path.join(o.out, d, 'model.glb')); e.source = st.source;
    if (st.emitters) e.particles = st.emitters;
    if (has('hero-female.webp')) e.variants = { female: { hero: `${d}/hero-female.webp`, card: `${d}/card-female.webp`, cutout: `${d}/cutout-female.webp`, model: `${d}/model-female.glb` } };
  }
  else { e.style = st.style; e.reason = st.reason; if (st.modelError) e.modelError = st.modelError; }
  index.offers[x.sku] = e;
}
writeJSON(path.join(o.out, 'index.json'), index);

// manifest: every published file (not _work)
const rows = [];
for (const sku of Object.keys(index.offers)) for (const rel of [...Object.values(index.offers[sku].files), ...Object.values(index.offers[sku].variants?.female || {})]) {
  const buf = fs.readFileSync(path.join(o.out, rel));
  rows.push([rel, buf.length, crypto.createHash('sha256').update(buf).digest('hex')]);
}
const ib = fs.readFileSync(path.join(o.out, 'index.json'));
rows.push(['index.json', ib.length, crypto.createHash('sha256').update(ib).digest('hex')]);
rows.sort((a, b) => a[0].localeCompare(b[0]));
fs.writeFileSync(path.join(o.out, 'manifest.tsv'), '# path\tbytes\tsha256 (P20 shop renders, client-origin: private only)\n' + rows.map((r) => r.join('\t')).join('\n') + '\n');
const totalBytes = rows.reduce((a, r) => a + r[1], 0);

// review output
const sheets = o.sheets ? mkdirp(o.sheets) : null;
if (sheets) {
  fs.writeFileSync(path.join(sheets, 'coverage.tsv'), 'sku\tcategory\toffer_kind\tresult\trender_or_style\treason\tname\n' + cover.map((r) => r.join('\t')).join('\n') + '\n');
  const T = 220, LBL = 34, COLS = 8, ROWS = 6, per = COLS * ROWS;
  const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
  const order = ['Mounts', 'Pets', 'TamedPets', 'Toys', 'Convenience', 'Misc', 'Spells', 'Armor', 'Weapons', 'services', 'guild', 'tomes', 'tokens', 'bundles'];
  const list = [...R.offers].sort((a, b) => (order.indexOf(a.category) - order.indexOf(b.category)) || a.name.localeCompare(b.name));
  let n = 0;
  for (let s = 0; s * per < list.length; s++) {
    const chunk = list.slice(s * per, (s + 1) * per);
    const comps = [];
    for (let i = 0; i < chunk.length; i++) {
      const x = chunk[i], e = index.offers[x.sku];
      const left = (i % COLS) * T, top = Math.floor(i / COLS) * (T + LBL);
      if (e) comps.push({ input: await sharp(path.join(o.out, e.files.card)).resize(T, T).png().toBuffer(), left, top });
      const tag = !e ? 'FAILED' : e.kind === 'model' ? e.render : 'composite';
      const col = !e ? '#ff6b6b' : e.kind === 'model' ? '#9fe3a1' : '#f2c46d';
      comps.push({ input: Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${T}" height="${LBL}"><rect width="100%" height="100%" fill="#111"/>
        <text x="4" y="13" font-family="Arial" font-size="11" fill="#eee">${esc(x.name.slice(0, 34))}</text>
        <text x="4" y="28" font-family="Arial" font-size="10" fill="${col}">${esc(x.sku)} · ${esc(x.category)} · ${tag}</text></svg>`), left, top: top + T });
    }
    const H = Math.ceil(chunk.length / COLS) * (T + LBL);
    await sharp({ create: { width: COLS * T, height: H, channels: 3, background: '#000' } }).composite(comps).jpeg({ quality: 82 })
      .toFile(path.join(sheets, `contact-${String(s + 1).padStart(2, '0')}.jpg`));
    n++;
  }
  console.log('contact sheets:', n, 'in', sheets);
}
const summary = { offers: R.offers.length, ...counts, bytes: totalBytes, files: rows.length };
console.log(summary);
console.log(Object.entries(byRender).sort().map(([k, v]) => `${k}\t${v}`).join('\n'));
writeJSON(path.join(o.out, '_work', 'summary.json'), { summary, byRender });
