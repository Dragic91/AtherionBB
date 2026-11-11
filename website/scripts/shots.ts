// Screenshots for design review (P18.2b): every key page at 1440x900 and 390x844 into screenshots/, plus side-by-side
// comparisons with the owner's reference shots. PNGs are gitignored (they show client art, D-032); SHOTS.txt is the index.
// Needs running servers: PRIVATE (a PRIVATE_ART staging build, default :4330), PUBLIC (dist-public, default :4322).
// Usage: node scripts/shots.ts [--ref <dir with the reference PNGs>] [--tag <suffix>]
import { chromium, type Page } from '@playwright/test';
import { existsSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const arg = (k: string) => { const i = process.argv.indexOf(`--${k}`); return i > 0 ? process.argv[i + 1] : undefined; };
const PRIVATE = process.env.SHOTS_PRIVATE ?? 'http://127.0.0.1:4330';
const PUBLIC = process.env.SHOTS_PUBLIC ?? 'http://127.0.0.1:4322';
const ref = arg('ref');
const tag = arg('tag') ? `-${arg('tag')}` : '';
const out = resolve('screenshots');
mkdirSync(out, { recursive: true });

const PAGES: Array<[string, string, string?]> = [
  ['home', PRIVATE + '/'],
  ['features', PRIVATE + '/features/'],
  ['feature-detail', PRIVATE + '/features/mystic-enchantments/'],
  ['news', PRIVATE + '/news/'],
  ['news-post', PRIVATE + '/news/2026/the-restoration-begins/'],
  ['timeline', PRIVATE + '/timeline/'],
  ['download', PUBLIC + '/download/'],
  ['armory', PRIVATE + '/armory/?q=thor', '[data-testid="armory-results"]'],
  ['login', PRIVATE + '/account/login/'],
  ['register', PUBLIC + '/account/register/'],
];
const SIZES = [{ name: '1440x900', width: 1440, height: 900, mobile: false }, { name: '390x844', width: 390, height: 844, mobile: true }];

async function settle(page: Page, ready?: string) {
  if (ready) await page.locator(ready).first().waitFor({ timeout: 10_000 }).catch(() => {});
  await page.evaluate(async () => { for (let y = 0; y < document.body.scrollHeight; y += 600) { window.scrollTo(0, y); await new Promise((r) => setTimeout(r, 40)); } window.scrollTo(0, 0); await document.fonts.ready; for (const img of [...document.images]) { img.loading = 'eager'; if (!img.complete) await new Promise((r) => { img.onload = img.onerror = r; }); } });
  await page.waitForTimeout(300);
}

const browser = await chromium.launch();
const index: string[] = [`# website screenshots (P18.2b), ${new Date().toISOString().slice(0, 10)}. PNGs are gitignored: they contain client-origin art (D-032).`,
  `# private pages: PRIVATE_ART staging build (${PRIVATE}); download/register: dist-public (${PUBLIC}, no client art -> neutral surfaces). Mock API.`];
for (const s of SIZES) {
  const ctx = await browser.newContext({ viewport: { width: s.width, height: s.height }, isMobile: s.mobile, hasTouch: s.mobile, deviceScaleFactor: 1, reducedMotion: 'reduce' });
  const page = await ctx.newPage();
  for (const [name, url, ready] of PAGES) {
    await page.goto(url, { waitUntil: 'networkidle' });
    await settle(page, ready);
    const file = `${name}-${s.name}${tag}.png`;
    await page.screenshot({ path: join(out, file) });
    await page.screenshot({ path: join(out, `${name}-${s.name}${tag}-full.png`), fullPage: true });
    index.push(`${file} (+ -full)  ${url}`);
  }
  await ctx.close();
}

// Side by side with the reference (left: reference, right: ours).
if (ref) {
  const pairs: Array<[string, string, string]> = [
    ['home', 'home-desktop.png', 'home-1440x900'], ['home-mobile', 'home-mobile.png', 'home-390x844'],
    ['features', 'features-desktop.png', 'features-1440x900'], ['features-mobile', 'features-mobile.png', 'features-390x844'],
    ['feature-detail', 'feature-detail-desktop-full.png', 'feature-detail-1440x900'],
    ['news', 'news-desktop.png', 'news-1440x900'], ['news-mobile', 'news-mobile.png', 'news-390x844'],
    ['timeline', 'timeline-desktop.png', 'timeline-1440x900'], ['timeline-mobile', 'timeline-mobile.png', 'timeline-390x844'],
  ];
  const page = await browser.newPage({ viewport: { width: 1600, height: 900 } });
  for (const [name, refFile, ours] of pairs) {
    const a = join(ref, refFile);
    const b = join(out, `${ours}${tag}.png`);
    if (!existsSync(a) || !existsSync(b)) continue;
    const mobile = name.endsWith('mobile');
    const html = `<!doctype html><html><body style="margin:0;background:#222;font:14px system-ui;color:#ddd;display:flex;gap:16px;padding:12px;align-items:flex-start">
      <figure style="margin:0"><figcaption>reference</figcaption><img src="${pathToFileURL(a).href}" style="display:block;${mobile ? 'width:390px' : 'width:1440px;max-height:900px;object-fit:cover;object-position:top'}"></figure>
      <figure style="margin:0"><figcaption>Bronzebeard${tag}</figcaption><img src="${pathToFileURL(b).href}" style="display:block;${mobile ? 'width:390px' : 'width:1440px'}"></figure></body></html>`;
    const tmp = join(out, `_compare.html`);
    writeFileSync(tmp, html);
    await page.setViewportSize(mobile ? { width: 830, height: 900 } : { width: 2930, height: 960 });
    await page.goto(pathToFileURL(tmp).href);
    await page.waitForFunction(() => [...document.images].every((i) => i.complete));
    const file = `compare-${name}${tag}.png`;
    await page.screenshot({ path: join(out, file), fullPage: true });
    index.push(`${file}  reference ${refFile} vs ${ours}${tag}.png`);
    rmSync(tmp);
  }
  await page.close();
}
await browser.close();
writeFileSync(join(out, `SHOTS${tag}.txt`), index.join('\n') + '\n');
console.log(`[shots] ${index.length - 2} entries -> screenshots/`);
