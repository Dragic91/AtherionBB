// Copies the fonts we self-host from pinned @fontsource packages into public/fonts/ (WEBSITE §3.3, D-034): exactly the
// families the official World of Warcraft website uses — Montserrat (headings), Roboto (body), Open Sans (UI/buttons).
// All SIL OFL 1.1. Only Latin + Latin-Ext WOFF2 subsets and only the weights the design uses. Licences are copied next to them.
import { copyFileSync, existsSync, mkdirSync, readdirSync, rmSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const site = join(dirname(fileURLToPath(import.meta.url)), '..');
const nm = join(site, 'node_modules');
const out = join(site, 'public/fonts');
mkdirSync(out, { recursive: true });
// drop retired families (D-034: Marcellus, Gelasio, Cinzel, Plus Jakarta Sans, JetBrains Mono)
for (const f of readdirSync(out)) if (/\.(woff2|txt)$/.test(f)) rmSync(join(out, f));

export const FONTS: Array<[pkg: string, family: string, weights: number[]]> = [
  ['@fontsource/montserrat', 'montserrat', [500, 600, 700]],
  ['@fontsource/roboto', 'roboto', [400, 500, 700]],
  ['@fontsource/open-sans', 'open-sans', [400, 600, 700]],
];
let n = 0;
for (const [pkg, fam, weights] of FONTS) {
  for (const w of weights) for (const sub of ['latin', 'latin-ext']) {
    const f = `${fam}-${sub}-${w}-normal.woff2`;
    const src = join(nm, pkg, 'files', f);
    if (!existsSync(src)) throw new Error(`font missing: ${src} (run npm ci)`);
    copyFileSync(src, join(out, f));
    n++;
  }
  copyFileSync(join(nm, pkg, 'LICENSE'), join(out, `OFL-${fam}.txt`));
}
console.log(`[fonts] copied ${n} WOFF2 files + ${FONTS.length} licences to public/fonts/`);
