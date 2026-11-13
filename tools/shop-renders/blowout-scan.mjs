// Scan every hero*.webp of a model offer for blown-out (near-white saturated) areas (lib/qa.mjs blowoutScore).
import fs from 'node:fs';
import path from 'node:path';
import { args } from './lib/common.mjs';
import { blowoutScore, blowoutFlag } from './lib/qa.mjs';

const o = args();
const rows = [];
let n = 0;
for (const d of fs.readdirSync(o.out)) {
  for (const [img, glb] of [['hero.webp', 'model.glb'], ['hero-female.webp', 'model-female.glb']]) {
    if (!fs.existsSync(path.join(o.out, d, glb))) continue;
    n++;
    const s = await blowoutScore(fs.readFileSync(path.join(o.out, d, img)));
    rows.push([d + '/' + img, +s.whiteRatio.toFixed(4), s.solidCells, blowoutFlag(s)]);
  }
}
rows.sort((a, b) => b[2] - a[2] || b[1] - a[1]);
console.log(rows.slice(0, Number(o.top || 25)).map((r) => r.join('\t')).join('\n'));
console.log('scanned', n, 'flagged', rows.filter((r) => r[3]).length);
if (o.json) fs.writeFileSync(o.json, JSON.stringify(rows));
