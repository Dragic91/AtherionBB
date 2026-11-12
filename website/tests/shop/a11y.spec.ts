// axe-core on every shop page (spec §13.5 #17): 0 violations at any impact (WCAG 2.0/2.1/2.2 A + AA), desktop and
// 390 px; plus review screenshots of the private build (client art) into website/screenshots/ (gitignored PNGs).
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { api, login, payWithMock, PRIVATE, reset, SITE } from './helpers.ts';

test.beforeEach(async ({ request }) => reset(request));

const PAGES: Array<[string, string, string]> = [
  ['home', '/shop/', '[data-testid="featured"]'],
  ['browse', '/shop/browse/', '[data-testid="product-card"]'],
  ['item', '/shop/item/?sku=b-original-9', '[data-testid="offer-detail"]'],
  ['item-mount', '/shop/item/?sku=v-99484', '[data-testid="offer-detail"]'],
  ['cart', '/shop/cart/', '[data-testid="cart-lines"]'],
  ['points', '/shop/points/', '[data-testid="packs"]'],
  ['orders', '/shop/orders/', '[data-testid="orders"]'],
  ['ledger', '/shop/orders/?tab=ledger', '[data-testid="ledger"]'],
  ['wishlist', '/shop/wishlist/', '[data-testid="wishlist"]'],
];

async function prepare(page: Page) {
  await api(page, 'PUT', '/shop/wishlist/v-106562', { notifySale: true });
  await api(page, 'PUT', '/shop/wishlist/v-499391', { notifySale: true });
  await api(page, 'POST', '/shop/orders', { lines: [{ sku: 'v-8200044' }, { sku: 'bt-100' }], target: { guid: 101 }, idemKey: crypto.randomUUID() });
  await page.evaluate(() => localStorage.setItem('bb:shop:cart', JSON.stringify(['v-499391', 'svc-race', 'bt-50'])));
}

async function axe(page: Page, label: string) {
  const r = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  expect(r.violations.map((v) => `${v.id} (${v.impact}): ${v.nodes.map((n) => n.target.join(' ')).slice(0, 3).join(' | ')}`), label).toEqual([]);
}

test('axe: every shop page, signed in, 0 violations @mobile', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await login(page);
  await prepare(page);
  for (const [name, path, ready] of PAGES) {
    await page.goto(`${SITE}${path}`);
    await page.locator(ready).first().waitFor();
    await page.waitForTimeout(200);
    await axe(page, name);
  }
  await page.goto(`${SITE}/shop/item/?sku=v-99484`);
  await page.getByRole('button', { name: 'Buy now' }).click();
  await axe(page, 'buy dialog');
  await page.keyboard.press('Escape');
  const pid = await payWithMock(page, 'pack-25', 'Pay (success)');
  expect(pid).not.toBe('');
  await page.getByTestId('receipt').waitFor();
  await axe(page, 'checkout return');
});

test('axe: anonymous shop pages and the staff page', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  for (const [name, path, ready] of PAGES.slice(0, 4)) {
    await page.goto(`${SITE}${path}`);
    await page.locator(ready).first().waitFor();
    await axe(page, `anon ${name}`);
  }
  await login(page, 'BBADMIN');
  await page.goto(`${SITE}/shop/admin/`);
  await page.getByTestId('integrity').waitFor();
  await axe(page, 'admin');
});

test('review screenshots (private build with client art) @mobile', async ({ page }, info) => {
  const mobile = info.project.name.startsWith('mobile');
  const size = mobile ? '390x844' : '1440x900';
  if (!mobile) await page.setViewportSize({ width: 1440, height: 900 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  mkdirSync('screenshots', { recursive: true });
  await login(page, 'BBPLAYER', PRIVATE);
  await prepare(page);
  for (const [name, path, ready] of [...PAGES, ['admin', '/shop/admin/', '.tabs__list'] as [string, string, string]]) {
    if (name === 'admin') { await page.context().clearCookies(); await login(page, 'BBADMIN', PRIVATE); }
    await page.goto(`${PRIVATE}${path}`);
    await page.locator(ready).first().waitFor();
    await page.waitForTimeout(600);
    await page.screenshot({ path: `screenshots/shop-${name}-${size}.png` });
    if (!mobile) await page.screenshot({ path: `screenshots/shop-${name}-${size}-full.png`, fullPage: true });
  }
});
