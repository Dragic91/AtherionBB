// Scan every <out>/<sku>/cutout*.webp with lib/qa.mjs and print the flagged offers (dark patches).
import fs from 'node:fs';
import path from 'node:path';
import { args } from './lib/common.mjs';
import { darkPatchScore, darkFlag } from './lib/qa.mjs';

const o = args();
const out = [];
for (const d of fs.readdirSync(o.out)) {
  for (const f of ['cutout.webp', 'cutout-female.webp']) {
    const p = path.join(o.out, d, f);
    if (!fs.existsSync(p) || !fs.existsSync(path.join(o.out, d, f.replace('cutout', 'model').replace('.webp', '.glb')))) continue;
    const s = await darkPatchScore(fs.readFileSync(p));
    if (o.all || darkFlag(s)) out.push([d + '/' + f, +s.darkRatio.toFixed(4), +s.darkBlock.toFixed(3)]);
  }
}
out.sort((a, b) => b[1] - a[1]);
console.log(out.map((r) => r.join('\t')).join('\n'));
console.log('flagged', out.length);
if (o.json) fs.writeFileSync(o.json, JSON.stringify(out));
