// Lighthouse budget check (WEBSITE §6.2 / P18.3): mobile preset (Lighthouse default: Moto G Power, slow 4G throttling),
// against the local production build served like Caddy, with the mock API. Asserts ≥ 90 for Performance,
// Accessibility, Best Practices and SEO on the §6.2 page types. Uses Playwright's Chromium (no system Chrome needed).
// SEO note: robots meta is "index" in production builds; the local http origin costs nothing in the SEO category.
import { spawn, type ChildProcess } from 'node:child_process';
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from '@playwright/test';
import * as chromeLauncher from 'chrome-launcher';
import lighthouse from 'lighthouse';

const site = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const out = join(site, 'tests/lighthouse/out');
mkdirSync(out, { recursive: true });
const procs: ChildProcess[] = [];
const start = (args: string[]) => { const p = spawn(process.execPath, args, { cwd: site, stdio: 'ignore' }); procs.push(p); };
// LH_PORT_BASE moves the three site servers (default 4331-4333); LH_SHOP_API=<bb-api with the P20 shop on> adds the shop
// pages, served from dist on LH_PORT_BASE+3 against that API (the website mock has no shop). Shop pages are noindex until
// the owner opens the shop, so SEO is not asserted for them (like the private pages).
const B = Number(process.env.LH_PORT_BASE ?? 4331);
const SHOP_API = process.env.LH_SHOP_API;
start(['dev/mock-api/server.mjs']);
start(['dev/serve.mjs', '--dir', 'dist', '--port', String(B)]);
start(['dev/serve.mjs', '--dir', 'dist-public', '--port', String(B + 1)]);
if (SHOP_API) start(['dev/serve.mjs', '--dir', 'dist', '--port', String(B + 3), '--api', SHOP_API]);
// dist-private (PRIVATE_ART, cinematic video hero): poster image must be the LCP. noindex by design → SEO not asserted.
const withPrivate = existsSync(join(site, 'dist-private', 'index.html'));
if (withPrivate) start(['dev/serve.mjs', '--dir', 'dist-private', '--port', String(B + 2)]);
await new Promise((r) => setTimeout(r, 1500));

const PAGES = [
  ['home', `http://127.0.0.1:${B}/`],
  ['features', `http://127.0.0.1:${B}/features/`],
  ['news-post', `http://127.0.0.1:${B}/news/2026/the-restoration-begins/`],
  ['status', `http://127.0.0.1:${B}/status/`],
  ['timeline', `http://127.0.0.1:${B}/timeline/`],
  ['register', `http://127.0.0.1:${B + 1}/account/register/`],
  ['classes', `http://127.0.0.1:${B}/classes/`],
  ['class', `http://127.0.0.1:${B}/classes/paladin/`],
  ['database', `http://127.0.0.1:${B}/database/`],
  ...(SHOP_API ? [['shop-home', `http://127.0.0.1:${B + 3}/shop/`], ['shop-browse', `http://127.0.0.1:${B + 3}/shop/browse/`], ['shop-item', `http://127.0.0.1:${B + 3}/shop/item/?sku=v-99484`], ['shop-points', `http://127.0.0.1:${B + 3}/shop/points/`]] : []),
  ...(withPrivate ? [['private-home', `http://127.0.0.1:${B + 2}/`], ['private-class', `http://127.0.0.1:${B + 2}/classes/paladin/`]] : []),
];
// LH_ONLY=<regex> runs only the matching pages (quick re-checks while iterating)
if (process.env.LH_ONLY) { const re = new RegExp(process.env.LH_ONLY); PAGES.splice(0, PAGES.length, ...PAGES.filter(([n]) => re.test(n))); }
const CATS = ['performance', 'accessibility', 'best-practices', 'seo'] as const;
const lines: string[] = [];
const PRIVATE_NOTE = 'private-* pages: dist-private (client art, video hero); SEO is not asserted there (noindex by design).';
let failed = 0;
let chrome: chromeLauncher.LaunchedChrome | undefined;
try {
  // fixed port: Chrome for Testing does not always report a dynamic DevTools port to chrome-launcher on Windows
  chrome = await chromeLauncher.launch({ chromePath: chromium.executablePath(), port: 9333, chromeFlags: ['--headless=new', '--no-sandbox', '--disable-gpu'] });
  for (const [name, url] of PAGES) {
    // one retry when Lighthouse reports a trace-recording runtime error (e.g. NO_NAVSTART on a cold browser)
    let r = await lighthouse(url, { port: chrome.port, output: 'json', logLevel: 'error', onlyCategories: [...CATS] });
    if (r?.lhr.runtimeError) { console.log(`   retry ${name}: ${r.lhr.runtimeError.code}`); r = await lighthouse(url, { port: chrome.port, output: 'json', logLevel: 'error', onlyCategories: [...CATS] }); }
    if (!r) throw new Error(`no result for ${url}`);
    writeFileSync(join(out, `${name}.json`), r.report as string);
    const scores = CATS.map((c) => Math.round((r.lhr.categories[c]?.score ?? 0) * 100));
    const a = r.lhr.audits;
    const lcpEl = (a['largest-contentful-paint-element']?.details as { items?: Array<{ items?: Array<{ node?: { nodeLabel?: string } }> }> } | undefined)?.items?.[0]?.items?.[0]?.node?.nodeLabel ?? '';
    const metrics = `LCP ${(Number(a['largest-contentful-paint']?.numericValue ?? 0) / 1000).toFixed(2)} s, CLS ${Number(a['cumulative-layout-shift']?.numericValue ?? 0).toFixed(3)}, TBT ${Math.round(Number(a['total-blocking-time']?.numericValue ?? 0))} ms, weight ${Math.round(Number(a['total-byte-weight']?.numericValue ?? 0) / 1024)} KB${lcpEl ? `, LCP element: ${lcpEl.slice(0, 40)}` : ''}`;
    const ok = scores.every((s, i) => s >= 90 || ((name.startsWith('private-') || name.startsWith('shop-')) && CATS[i] === 'seo'));
    if (!ok) failed++;
    const line = `${ok ? 'PASS' : 'FAIL'} ${name.padEnd(13)} perf ${scores[0]} · a11y ${scores[1]} · best ${scores[2]} · seo ${scores[3]} · ${metrics}`;
    lines.push(line);
    console.log(line);
    if (!ok) for (const c of CATS) for (const ref of r.lhr.categories[c].auditRefs) { const au = a[ref.id]; if (ref.weight > 0 && au && au.score !== null && au.score < 0.9) console.log(`   ${c}: ${ref.id} ${au.score} ${au.displayValue ?? ''}`); }
  }
} finally {
  chrome?.kill();
  procs.forEach((p) => p.kill());
}
writeFileSync(join(out, 'summary.txt'), lines.join('\n') + '\n');
console.log(failed ? `LIGHTHOUSE: ${failed} page(s) below 90` : 'LIGHTHOUSE: all pages ≥ 90 in all four categories');
process.exit(failed ? 1 : 0);
