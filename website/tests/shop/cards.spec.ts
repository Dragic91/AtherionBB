// P20 renders v3 (docs/systems/P20-shop-renders.md §7): product card layout. In every grid row the cards have one
// height, the name is a clamped two-line block, the price / Add row and the Compare toggle sit at the same height, and
// no card shows a black or broken picture (skeleton while loading, designed fallback when a picture fails).
// Desktop 1440 and 1024, the private build (client art) and the default build (neutral surfaces); screenshots of the
// grids go to test-results/ for review.
import { expect, test, type Page } from '@playwright/test';
import { login, PRIVATE, reset, SITE } from './helpers.ts';

test.beforeEach(async ({ request }) => reset(request));

async function rows(page: Page) {
  return page.evaluate(() => {
    const cards = [...document.querySelectorAll<HTMLElement>('[data-testid=product-card]')];
    const out: Record<number, { h: number; foot: number; cmp: number; name: number }[]> = {};
    for (const c of cards) {
      const r = c.getBoundingClientRect();
      const rel = (sel: string) => { const e = c.querySelector(sel); return e ? Math.round(e.getBoundingClientRect().top - r.top) : -1; };
      (out[Math.round(r.top)] ||= []).push({ h: Math.round(r.height), foot: rel('.pcard__foot'), cmp: rel('.pcard__cmp'), name: Math.round(c.querySelector('.pcard__name')!.getBoundingClientRect().height) });
    }
    const pics = cards.map((c) => c.querySelector<HTMLImageElement>('.oart__img, .oart__cut, .pframe img'));
    return { rows: Object.values(out), cards: cards.length, broken: pics.filter((i) => i && i.complete && !i.naturalWidth).length, loading: document.querySelectorAll('.oart--loading').length };
  });
}

for (const [label, base] of [['private', PRIVATE], ['default', SITE]] as const) {
  for (const width of [1440, 1024]) {
    test(`cards (${label} build, ${width} px): equal heights, aligned price and Compare, no broken pictures`, async ({ page }) => {
      await page.setViewportSize({ width, height: 1000 });
      await login(page, 'BBPLAYER', base);
      await page.goto(`${base}/shop/browse/`);
      await expect(page.getByTestId('product-card')).toHaveCount(24);
      // load every picture (lazy): scroll the grid through
      for (let y = 0; y < 6000; y += 600) { await page.mouse.wheel(0, 600); await page.waitForTimeout(60); }
      await expect.poll(async () => (await rows(page)).loading, { timeout: 15_000 }).toBe(0);
      const r = await rows(page);
      expect(r.broken).toBe(0);
      expect(r.rows.length).toBeGreaterThan(1);
      for (const row of r.rows) {
        expect(new Set(row.map((c) => c.h)).size, 'card heights in one row').toBe(1);
        expect(new Set(row.map((c) => c.foot)).size, 'price row in one row').toBe(1);
        expect(new Set(row.map((c) => c.cmp)).size, 'Compare in one row').toBe(1);
        expect(new Set(row.map((c) => c.name)).size, 'name block height').toBe(1);
      }
      await page.screenshot({ path: test.info().outputPath(`cards-${label}-${width}.png`), fullPage: true });
    });
  }
}

test('a missing product picture falls back to the designed surface, never a black box', async ({ page }) => {
  await page.route('**/client-art/shop-render-*', (route) => route.fulfill({ status: 404, body: '' }));
  await login(page, 'BBPLAYER', PRIVATE);
  await page.goto(`${PRIVATE}/shop/browse/`);
  await expect(page.getByTestId('product-card')).toHaveCount(24);
  const first = page.getByTestId('product-card').filter({ hasText: 'Mounts' }).first(); // every per-offer render answers 404 here
  await expect(first.locator('.pframe')).toBeVisible();
  await expect(first.locator('.oart__img')).toHaveCount(0);
});
