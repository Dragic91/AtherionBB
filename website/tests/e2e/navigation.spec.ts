import { expect, test } from '@playwright/test';
import { DEFAULT, resetMock } from './helpers.ts';

test.beforeEach(async ({ request }) => resetMock(request));

test('primary navigation reaches every section (desktop)', async ({ page, isMobile }) => {
  test.skip(isMobile, 'desktop nav');
  await page.goto(DEFAULT + '/');
  for (const [name, url, h1] of [['Features', '/features/', 'Discover Atherion'], ['News', '/news/', 'News & Updates'], ['Armory', '/armory/', 'Armory']] as const) {
    await page.getByRole('navigation', { name: 'Primary' }).getByRole('link', { name, exact: true }).click();
    await expect(page).toHaveURL(DEFAULT + url);
    await expect(page.locator('h1')).toHaveText(h1);
    await expect(page.getByRole('navigation', { name: 'Primary' }).getByRole('link', { name, exact: true })).toHaveAttribute('aria-current', 'page');
  }
  await page.getByRole('navigation', { name: 'Primary' }).locator('a[href="/status/"]').click();
  await expect(page.locator('h1')).toHaveText('Realm status');
  await page.getByText('How to play').click();
  await page.getByRole('link', { name: 'FAQ' }).first().click();
  await expect(page.locator('h1')).toHaveText('Frequently asked questions');
  await page.getByRole('link', { name: /Atherion Warcraft Reborn/ }).click();
  await expect(page).toHaveURL(DEFAULT + '/');
});

test('mobile drawer opens, traps focus, closes on Escape @mobile', async ({ page, isMobile }) => {
  test.skip(!isMobile, 'mobile only');
  await page.goto(DEFAULT + '/');
  const toggle = page.getByRole('button', { name: 'Menu' });
  await expect(page.locator('#nav-drawer')).toBeHidden();
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
  await expect(page.locator('#nav-drawer')).toBeVisible();
  for (let i = 0; i < 25; i++) await page.keyboard.press('Tab');
  const inside = await page.evaluate(() => document.getElementById('nav-drawer')!.contains(document.activeElement) || document.activeElement?.hasAttribute('data-nav-toggle'));
  expect(inside).toBe(true);
  await page.keyboard.press('Escape');
  await expect(page.locator('#nav-drawer')).toBeHidden();
  await toggle.click();
  await page.locator('#nav-drawer').getByRole('link', { name: 'News', exact: true }).click();
  await expect(page.locator('h1')).toHaveText('News & Updates');
});

test('skip link moves focus to main content @mobile', async ({ page }) => {
  await page.goto(DEFAULT + '/classes/');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Skip to content' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page).toHaveURL(/#main$/);
});

test('footer links resolve', async ({ page, request }) => {
  await page.goto(DEFAULT + '/');
  const hrefs = await page.locator('footer a').evaluateAll((as) => as.map((a) => (a as HTMLAnchorElement).getAttribute('href')!));
  expect(hrefs.length).toBeGreaterThan(15);
  // external links (licence attribution) are not ours to probe; every internal link must answer 200
  for (const h of hrefs.filter((x) => x.startsWith('/'))) expect((await request.get(DEFAULT + h)).status(), h).toBe(200);
});

test('news list filter, post prev/next and breadcrumb', async ({ page }) => {
  await page.goto(DEFAULT + '/news/');
  await expect(page.locator('[data-news-grid] > div:visible')).toHaveCount(6);
  await page.getByRole('button', { name: 'release' }).click();
  await expect(page.locator('[data-news-grid] > div:visible')).toHaveCount(4);
  await page.locator('[data-news-grid]').getByRole('link', { name: 'The nine original classes', exact: true }).click();
  await expect(page.locator('h1')).toHaveText('The nine original classes');
  await page.getByRole('link', { name: /How to connect to Atherion/ }).click();
  await expect(page.locator('h1')).toHaveText('How to connect to Atherion');
  await page.getByRole('navigation', { name: 'Breadcrumb' }).getByRole('link', { name: 'News' }).click();
  await expect(page).toHaveURL(DEFAULT + '/news/');
});

test('connect page: tabs with arrow keys, realmlist from config', async ({ page }) => {
  await page.goto(DEFAULT + '/connect/');
  await expect(page.locator('#panel-manual')).toBeHidden();
  await page.getByRole('tab', { name: 'With our launcher' }).focus();
  await page.keyboard.press('ArrowRight');
  await expect(page.getByRole('tab', { name: 'Manual' })).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByTestId('realmlist')).toHaveText('set realmlist atherion.example');
  await expect(page.locator('main')).not.toContainText(/torrent|mirror/i);
});
