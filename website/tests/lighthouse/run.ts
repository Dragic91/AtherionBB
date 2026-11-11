// Lighthouse budget check (WEBSITE §6.2 / P18.3): mobile preset (Lighthouse default: Moto G Power, slow 4G throttling),
// against the local production build served like Caddy, with the mock API. Asserts ≥ 90 for Performance,
// Accessibility, Best Practices and SEO on the §6.2 page types. Uses Playwright's Chromium (no system Chrome needed).
// SEO note: robots meta is "index" in production builds; the local http origin costs nothing in the SEO category.
import { spawn, type ChildProcess } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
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
start(['dev/mock-api/server.mjs']);
start(['dev/serve.mjs', '--dir', 'dist', '--port', '4331']);
start(['dev/serve.mjs', '--dir', 'dist-public', '--port', '4332']);
await new Promise((r) => setTimeout(r, 1500));

const PAGES = [
  ['home', 'http://127.0.0.1:4331/'],
  ['features', 'http://127.0.0.1:4331/features/'],
  ['news-post', 'http://127.0.0.1:4331/news/2026/the-restoration-begins/'],
  ['status', 'http://127.0.0.1:4331/status/'],
  ['timeline', 'http://127.0.0.1:4331/timeline/'],
  ['register', 'http://127.0.0.1:4332/account/register/'],
];
const CATS = ['performance', 'accessibility', 'best-practices', 'seo'] as const;
const lines: string[] = [];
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
    const metrics = `LCP ${(Number(a['largest-contentful-paint']?.numericValue ?? 0) / 1000).toFixed(2)} s, CLS ${Number(a['cumulative-layout-shift']?.numericValue ?? 0).toFixed(3)}, TBT ${Math.round(Number(a['total-blocking-time']?.numericValue ?? 0))} ms, weight ${Math.round(Number(a['total-byte-weight']?.numericValue ?? 0) / 1024)} KB`;
    const ok = scores.every((s) => s >= 90);
    if (!ok) failed++;
    const line = `${ok ? 'PASS' : 'FAIL'} ${name.padEnd(10)} perf ${scores[0]} · a11y ${scores[1]} · best ${scores[2]} · seo ${scores[3]} · ${metrics}`;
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
