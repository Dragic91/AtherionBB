// design/tokens.json → src/styles/tokens.css, plus T-CONTRAST (fails the build when a listed pair drops below target
// or no longer matches the ratio printed in WEBSITE.md §3.2).
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { checkContrast, toCss, type TokenTree } from '../src/lib/tokens.ts';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const tokens = JSON.parse(readFileSync(join(root, 'design/tokens.json'), 'utf8')) as TokenTree;
const cfg = JSON.parse(readFileSync(join(root, 'design/contrast.json'), 'utf8'));

const results = checkContrast(tokens, cfg);
const bad = results.filter((r) => !r.ok || !r.specOk);
const report = results.map((r) => `${r.ok && r.specOk ? 'ok  ' : 'FAIL'} ${r.theme.padEnd(5)} ${r.fg} ${r.fgHex} on ${r.bg} ${r.bgHex}: ${r.ratio.toFixed(2)} (target ${r.target}${r.spec !== undefined ? `, spec ${r.spec}` : ''})`);
mkdirSync(join(root, 'src/generated'), { recursive: true });
writeFileSync(join(root, 'src/generated/contrast-report.txt'), report.join('\n') + '\n');
mkdirSync(join(root, 'src/styles'), { recursive: true });
writeFileSync(join(root, 'src/styles/tokens.css'), toCss(tokens));
console.log(`[tokens] ${results.length} contrast pairs checked, ${bad.length} failing; wrote src/styles/tokens.css`);
if (bad.length) {
  for (const b of bad) console.error('[tokens] FAIL', report[results.indexOf(b)]);
  process.exit(1);
}
