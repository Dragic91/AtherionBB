// Contact sheets for visual review: every offer's card.webp (armor: male + female side by side), grouped by shop group
// (lib/groups.mjs), 48 tiles per sheet (8 x 6), labelled with name, sku, group and the QA verdict when a QA JSON exists.
//   node sheets.mjs --sheets <dir> [--qa <qa.json>] [--groups armor,weapon] [--file card|hero]
import fs from 'node:fs';
import path from 'node:path';
import sharp from 'sharp';
import { args, readJSON, mkdirp } from './lib/common.mjs';
import { applyCatalogFixes } from './lib/catalog-fixes.mjs';
import { groupOf, GROUP_ORDER } from './lib/groups.mjs';

const o = args();
const R = readJSON(path.join(o.out, '_work', 'resolve.json'));
applyCatalogFixes(R.offers); // lib/catalog-fixes.mjs (core rev_20261125_01)
const status = readJSON(path.join(o.out, '_work', 'build-status.json'));
const qa = o.qa && fs.existsSync(o.qa) ? readJSON(o.qa) : null;
const dir = mkdirp(o.sheets);
const file = o.file || 'card';
const only = o.groups ? new Set(String(o.groups).split(',')) : null;
const safe = (sku) => sku.replace(/[^a-z0-9._-]/gi, '_');
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const T = 240, LBL = 36, COLS = 8, ROWS = 6, PER = COLS * ROWS;

const groups = new Map();
for (const x of R.offers) {
  const g = groupOf(x, status[x.sku]);
  if (only && !only.has(g)) continue;
  if (!groups.has(g)) groups.set(g, []);
  groups.get(g).push(x);
}
const written = [];
for (const g of GROUP_ORDER.filter((k) => groups.has(k))) {
  const list = groups.get(g).sort((a, b) => a.name.localeCompare(b.name));
  for (let s = 0; s * PER < list.length; s++) {
    const chunk = list.slice(s * PER, (s + 1) * PER);
    const comps = [];
    for (let i = 0; i < chunk.length; i++) {
      const x = chunk[i], d = path.join(o.out, safe(x.sku));
      const left = (i % COLS) * T, top = Math.floor(i / COLS) * (T + LBL);
      const main = path.join(d, `${file}.webp`), fem = path.join(d, `${file}-female.webp`);
      if (fs.existsSync(main) && fs.existsSync(fem)) {
        comps.push({ input: await sharp(main).resize(T / 2, T, { fit: 'cover' }).png().toBuffer(), left, top });
        comps.push({ input: await sharp(fem).resize(T / 2, T, { fit: 'cover' }).png().toBuffer(), left: left + T / 2, top });
      } else if (fs.existsSync(main)) comps.push({ input: await sharp(main).resize(T, T, { fit: 'contain', background: '#ff00ff' }).png().toBuffer(), left, top });
      const q = qa?.offers?.[x.sku];
      const verdict = !fs.existsSync(main) ? 'MISSING' : q ? (q.pass ? 'PASS' : 'FAIL ' + q.fail.join(',')) : '';
      const col = !fs.existsSync(main) || (q && !q.pass) ? '#ff6b6b' : '#9fe3a1';
      comps.push({ input: Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${T}" height="${LBL}"><rect width="100%" height="100%" fill="#111"/>
        <text x="4" y="14" font-family="Arial" font-size="12" fill="#eee">${esc(x.name.slice(0, 36))}</text>
        <text x="4" y="30" font-family="Arial" font-size="10" fill="${col}">${esc(x.sku)} · ${esc(status[x.sku]?.style || status[x.sku]?.render || '')} · ${esc(verdict.slice(0, 40))}</text></svg>`), left, top: top + T });
    }
    const H = Math.ceil(chunk.length / COLS) * (T + LBL);
    const name = `v3-${g}-${String(s + 1).padStart(2, '0')}.jpg`;
    await sharp({ create: { width: COLS * T, height: H, channels: 3, background: '#000' } }).composite(comps).jpeg({ quality: 84 }).toFile(path.join(dir, name));
    written.push([name, chunk.length]);
  }
}
for (const [n, c] of written) console.log(path.join(dir, n), c);
