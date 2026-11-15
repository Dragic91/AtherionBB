// Home hero + realm band at 1920, 1440, 1024 and 390 px (reduced motion = poster frame). node scripts/hero-shots.mjs <base> <outDir> [tag]
import { chromium } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';
const [base = 'http://127.0.0.1:4321', out = 'screenshots', tag = 'private'] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const browser = await chromium.launch();
for (const [w, h, mobile] of [[1920, 1080, false], [1440, 900, false], [1024, 768, false], [390, 844, true]]) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, isMobile: mobile, hasTouch: mobile, reducedMotion: 'reduce' });
  const page = await ctx.newPage();
  await page.goto(base + '/', { waitUntil: 'networkidle' });
  await page.waitForTimeout(500);
  await page.screenshot({ path: join(out, `${tag}-hero-${w}.png`) });
  await page.locator('.realm').scrollIntoViewIfNeeded();
  await page.waitForTimeout(700);
  await page.locator('.realm').screenshot({ path: join(out, `${tag}-realm-${w}.png`) });
  console.log(w);
  await ctx.close();
}
await browser.close();
