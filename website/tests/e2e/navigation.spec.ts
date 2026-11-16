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

test('connect page: launcher getting-started steps, no bring-your-own-client wording', async ({ page }) => {
  await page.goto(DEFAULT + '/connect/');
  await expect(page.getByTestId('connect-steps').locator('li')).toHaveCount(4);
  await expect(page.locator('main')).toContainText('it installs and updates the game for you');
  await expect(page.locator('main')).not.toContainText(/torrent|mirror|realmlist|3\.3\.5|12340/i);
});

test('player-facing pages never ask for an own game client or name the old brand', async ({ page }) => {
  for (const r of ['/', '/connect/', '/faq/', '/status/', '/news/2026/how-to-connect/', '/classes/warrior/', '/support/', '/terms/', '/refunds/']) {
    await page.goto(DEFAULT + r);
    expect(await page.locator('body').innerText(), r).not.toMatch(/3\.3\.5|12340|already have|Bronzebeard|Ascension/i);
  }
});

test('legal row links terms, privacy and refund policy; support is in the footer', async ({ page }) => {
  await page.goto(DEFAULT + '/');
  const legal = page.getByRole('navigation', { name: 'Legal' });
  for (const [name, href] of [['Terms of service', '/terms/'], ['Privacy', '/privacy/'], ['Refund policy', '/refunds/']]) await expect(legal.getByRole('link', { name, exact: true })).toHaveAttribute('href', href);
  await expect(page.locator('footer a[href="/support/"]')).toHaveCount(1);
  await page.goto(DEFAULT + '/refunds/');
  await expect(page.locator('h1')).toHaveText('Refund policy');
  await expect(page.locator('main')).toContainText('test mode');
});
