// Copies the OFL fonts we self-host from the pinned @fontsource packages into public/fonts/ (WEBSITE §3.3).
// Only Latin + Latin-Ext subsets, only the weights the design uses. Licences are copied next to the files.
import { copyFileSync, existsSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const site = join(dirname(fileURLToPath(import.meta.url)), '..');
const nm = join(site, 'node_modules');
const out = join(site, 'public/fonts');
mkdirSync(out, { recursive: true });

const files: Array<[string, string]> = [
  ['@fontsource/cinzel-decorative', 'cinzel-decorative-latin-700-normal.woff2'],
  ['@fontsource/cinzel-decorative', 'cinzel-decorative-latin-ext-700-normal.woff2'],
  ['@fontsource/cinzel', 'cinzel-latin-600-normal.woff2'],
  ['@fontsource/cinzel', 'cinzel-latin-700-normal.woff2'],
  ['@fontsource/cinzel', 'cinzel-latin-ext-600-normal.woff2'],
  ['@fontsource/cinzel', 'cinzel-latin-ext-700-normal.woff2'],
  ['@fontsource-variable/inter', 'inter-latin-wght-normal.woff2'],
  ['@fontsource-variable/inter', 'inter-latin-ext-wght-normal.woff2'],
  ['@fontsource/jetbrains-mono', 'jetbrains-mono-latin-400-normal.woff2'],
  ['@fontsource/jetbrains-mono', 'jetbrains-mono-latin-ext-400-normal.woff2'],
];
const licences: Array<[string, string]> = [
  ['@fontsource/cinzel-decorative', 'OFL-cinzel-decorative.txt'],
  ['@fontsource/cinzel', 'OFL-cinzel.txt'],
  ['@fontsource-variable/inter', 'OFL-inter.txt'],
  ['@fontsource/jetbrains-mono', 'OFL-jetbrains-mono.txt'],
];
for (const [pkg, f] of files) {
  const src = join(nm, pkg, 'files', f);
  if (!existsSync(src)) throw new Error(`font missing: ${src} (run npm ci)`);
  copyFileSync(src, join(out, f));
}
for (const [pkg, f] of licences) copyFileSync(join(nm, pkg, 'LICENSE'), join(out, f));
console.log(`[fonts] copied ${files.length} WOFF2 files + ${licences.length} licences to public/fonts/`);
