// Screenshots for design review (P18.2c): every page at 1440x900 and 390x844 into screenshots/, plus side-by-sides with
// BOTH owner references: the layout reference grimfallwow.com (D-033c) and the quality bar, the official World of
// Warcraft website (D-034). PNGs are gitignored (they show client art, D-032); SHOTS<tag>.txt is the index.
// Needs running servers: PRIVATE (dist-private, PRIVATE_ART build, default :4330), PUBLIC (dist-public, default :4322).
// Usage: node scripts/shots.ts [--grimfall <dir>] [--wow <dir>] [--tag <suffix>] [--only <name,name>]
import { chromium, type Page } from '@playwright/test';
import { existsSync, mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const arg = (k: string) => { const i = process.argv.indexOf(`--${k}`); return i > 0 ? process.argv[i + 1] : undefined; };
const PRIVATE = process.env.SHOTS_PRIVATE ?? 'http://127.0.0.1:4330';
const PUBLIC = process.env.SHOTS_PUBLIC ?? 'http://127.0.0.1:4322';
const grimfall = arg('grimfall') ?? arg('ref');
const wow = arg('wow');
const tag = arg('tag') ? `-${arg('tag')}` : '';
const only = arg('only')?.split(',');
const out = resolve('screenshots');
mkdirSync(out, { recursive: true });

const PAGES: Array<[string, string, string?]> = [
  ['home', PRIVATE + '/'],
  ['features', PRIVATE + '/features/'],
  ['feature-detail', PRIVATE + '/features/original-nine-classes/'],
  ['classes', PRIVATE + '/classes/'],
  ['class-paladin', PRIVATE + '/classes/paladin/'],
  ['class-mage', PRIVATE + '/classes/mage/'],
  ['news', PRIVATE + '/news/'],
  ['news-post', PRIVATE + '/news/2026/blood-bowl-and-raid-trials/'],
  ['timeline', PRIVATE + '/timeline/'],
  ['connect', PRIVATE + '/connect/'],
  ['status', PRIVATE + '/status/', '[data-testid="status-label"]'],
  ['armory', PRIVATE + '/armory/?q=thor', '[data-testid="armory-results"]'],
  ['database', PRIVATE + '/database/?q=anvil&type=item', '[data-testid="db-results"]'],
  ['login', PRIVATE + '/account/login/'],
  ['rules', PRIVATE + '/rules/'],
  ['faq', PRIVATE + '/faq/'],
  ['legal', PRIVATE + '/legal/'],
  ['404', PRIVATE + '/no/such/page/'],
  ['download', PUBLIC + '/download/'],
  ['register', PUBLIC + '/account/register/'],
  ['home-public', PUBLIC + '/'],
  ['class-public', PUBLIC + '/classes/paladin/'],
].filter(([n]) => !only || only.includes(n)) as Array<[string, string, string?]>;
const SIZES = [{ name: '1440x900', width: 1440, height: 900, mobile: false }, { name: '390x844', width: 390, height: 844, mobile: true }];

async function settle(page: Page, ready?: string) {
  if (ready) await page.locator(ready).first().waitFor({ timeout: 10_000 }).catch(() => {});
  await page.evaluate(async () => { for (let y = 0; y < document.body.scrollHeight; y += 500) { window.scrollTo(0, y); await new Promise((r) => setTimeout(r, 50)); } window.scrollTo(0, 0); await document.fonts.ready; for (const img of [...document.images]) { img.loading = 'eager'; if (!img.complete) await new Promise((r) => { img.onload = img.onerror = r; }); } });
  await page.waitForTimeout(400);
}

const browser = await chromium.launch();
const index: string[] = [`# website screenshots (P18.2c premium pass), ${new Date().toISOString().slice(0, 10)}. PNGs are gitignored: they contain client-origin art (D-032).`,
  `# private pages: dist-private (PRIVATE_ART, ${PRIVATE}); download/register/*-public: dist-public (${PUBLIC}, no client art -> neutral surfaces). Reduced motion: hero posters, no video.`];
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

// Side by side (left: reference, right: ours).
const pairs: Array<[string, string | undefined, string, string]> = [
  ['home-grimfall', grimfall, 'home-desktop.png', 'home-1440x900'], ['home-mobile-grimfall', grimfall, 'home-mobile.png', 'home-390x844'],
  ['features-grimfall', grimfall, 'features-desktop.png', 'features-1440x900'], ['features-mobile-grimfall', grimfall, 'features-mobile.png', 'features-390x844'],
  ['feature-detail-grimfall', grimfall, 'feature-detail-desktop-full.png', 'feature-detail-1440x900'],
  ['news-grimfall', grimfall, 'news-desktop.png', 'news-1440x900'], ['news-mobile-grimfall', grimfall, 'news-mobile.png', 'news-390x844'],
  ['timeline-grimfall', grimfall, 'timeline-desktop.png', 'timeline-1440x900'], ['timeline-mobile-grimfall', grimfall, 'timeline-mobile.png', 'timeline-390x844'],
  ['home-wow', wow, 'home-desktop.png', 'home-1440x900'], ['home-mobile-wow', wow, 'home-mobile.png', 'home-390x844'],
  ['news-wow', wow, 'news-desktop.png', 'news-1440x900'], ['news-mobile-wow', wow, 'news-mobile.png', 'news-390x844'],
  ['class-wow', wow, 'class-desktop.png', 'class-paladin-1440x900'], ['class-mobile-wow', wow, 'class-mobile.png', 'class-paladin-390x844'],
  ['class-full-wow', wow, 'class-desktop-full.png', 'class-paladin-1440x900-full'], ['home-full-wow', wow, 'home-desktop-full.png', 'home-1440x900-full'],
  ['classic-wow', wow, 'classic-desktop.png', 'classes-1440x900'],
];
const page = await browser.newPage({ viewport: { width: 1600, height: 900 } });
for (const [name, dir, refFile, ours] of pairs) {
  if (!dir) continue;
  const a = join(dir, refFile);
  const b = join(out, `${ours}${tag}.png`);
  if (!existsSync(a) || !existsSync(b)) continue;
  const mobile = name.includes('mobile');
  const full = name.includes('full');
  const style = mobile ? 'width:390px' : full ? 'width:1440px' : 'width:1440px;max-height:900px;object-fit:cover;object-position:top';
  const html = `<!doctype html><html><body style="margin:0;background:#222;font:14px system-ui;color:#ddd;display:flex;gap:16px;padding:12px;align-items:flex-start">
    <figure style="margin:0"><figcaption>reference (${name.endsWith('-wow') ? 'worldofwarcraft.blizzard.com' : 'grimfallwow.com'})</figcaption><img src="${pathToFileURL(a).href}" style="display:block;${style}"></figure>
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
await browser.close();
writeFileSync(join(out, `SHOTS${tag}.txt`), index.join('\n') + '\n');
console.log(`[shots] ${index.length - 2} entries -> screenshots/`);
