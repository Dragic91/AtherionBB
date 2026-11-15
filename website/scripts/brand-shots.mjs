// Atherion brand evidence (D-039): home, shop, account (login + overview) at desktop 1440x900 and mobile 390x844.
// Usage: node scripts/brand-shots.mjs <baseUrl> <outDir> [tag]   (shoot a build WITHOUT client art if the PNGs are committed)
import { chromium } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';

const [base = 'http://127.0.0.1:4340', out = '../docs/evidence/brand-atherion', tag = 'public'] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const pages = [['home', '/'], ['shop', '/shop/'], ['account-login', '/account/login/'], ['account', '/account/'], ['features', '/features/'], ['404', '/no/such/page/']];
const views = [['desktop', { width: 1440, height: 900 }, false], ['mobile', { width: 390, height: 844 }, true]];
const browser = await chromium.launch();
for (const [vname, viewport, isMobile] of views) {
  const ctx = await browser.newContext({ viewport, isMobile, hasTouch: isMobile, deviceScaleFactor: 1, reducedMotion: 'reduce' });
  const page = await ctx.newPage();
  for (const [name, path] of pages) {
    await page.goto(base + path, { waitUntil: 'networkidle' }).catch(() => {});
    await page.waitForTimeout(600);
    const file = join(out, `${tag}-${name}-${vname}.png`);
    await page.screenshot({ path: file, fullPage: name === 'home' });
    console.log(file);
  }
  await ctx.close();
}
await browser.close();
