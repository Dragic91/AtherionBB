// P18.2c premium pass: home hero tabs, class pages, world database search, fonts and the no-client-art default build.
import { expect, test } from '@playwright/test';
import { DEFAULT, IS_REAL, resetMock } from './helpers.ts';

const CLASSES = ['Warrior', 'Paladin', 'Hunter', 'Rogue', 'Priest', 'Shaman', 'Mage', 'Warlock', 'Druid'];

test.beforeEach(async ({ request }) => resetMock(request));

test('home hero: three tabs (realm, world, play) switch panels with the keyboard @mobile', async ({ page }) => {
  await page.goto(DEFAULT + '/');
  const tabs = page.getByRole('tablist', { name: /Atherion/ }).getByRole('tab');
  await expect(tabs).toHaveCount(3);
  await expect(page.locator('#hh-panel-reborn')).toBeVisible();
  await expect(page.locator('#hh-panel-world')).toBeHidden();
  await tabs.first().focus();
  await page.keyboard.press('ArrowRight');
  await expect(tabs.nth(1)).toHaveAttribute('aria-selected', 'true');
  await expect(page.locator('#hh-panel-world')).toBeVisible();
  await expect(page.locator('#hh-panel-reborn')).toBeHidden();
  await page.keyboard.press('End');
  await expect(page.locator('#hh-panel-play')).toBeVisible();
});

test('home links all nine class pages from the class strip', async ({ page }) => {
  await page.goto(DEFAULT + '/');
  const strip = page.locator('.cstrip a');
  await expect(strip).toHaveCount(9);
  for (const [i, name] of CLASSES.entries()) await expect(strip.nth(i)).toHaveAttribute('href', `/classes/${name.toLowerCase()}/`);
});

test('class pages: name, roles, three specialisations, races, prev/next @mobile', async ({ page }) => {
  await page.goto(DEFAULT + '/classes/');
  await expect(page.locator('h1')).toHaveText('Classes');
  await expect(page.locator('.cgrid a')).toHaveCount(9);
  await page.goto(DEFAULT + '/classes/paladin/');
  await expect(page.locator('h1')).toHaveText('Paladin');
  await expect(page.locator('.chero__roles')).toHaveText('Tank, Healer, Damage');
  await expect(page.locator('.parch__list > li')).toHaveCount(3);
  await expect(page.locator('.parch__list')).toContainText('Retribution');
  await expect(page.locator('.diamonds')).toContainText('Plate, shields');
  await expect(page.locator('.diamonds')).toContainText('Undead');
  await page.getByRole('link', { name: /Next\s*Hunter/ }).click();
  await expect(page.locator('h1')).toHaveText('Hunter');
});

test('database: searches the world data through the API @mobile', async ({ page }) => {
  await page.goto(DEFAULT + '/database/');
  await expect(page.locator('h1')).toHaveText('Database');
  await page.getByLabel('Name or ID').fill(IS_REAL ? 'bronzebeard' : 'anvil');
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  await expect(page.getByTestId('db-results')).toBeVisible();
  await expect(page.getByTestId('db-results').locator('tbody tr').first()).toBeVisible();
  await expect(page).toHaveURL(/\?q=.+&type=item/);
});

test('typography: Montserrat headings, Roboto body, Open Sans buttons (D-034); no retired fonts', async ({ page, request }) => {
  await page.goto(DEFAULT + '/');
  const fam = (sel: string) => page.locator(sel).first().evaluate((el) => getComputedStyle(el).fontFamily);
  expect(await fam('h2')).toMatch(/^Montserrat/);
  expect(await fam('body')).toMatch(/^Roboto/);
  expect(await fam('.btn--primary')).toMatch(/^"?Open Sans/);
  const css = await page.evaluate(() => [...document.styleSheets].map((s) => { try { return [...s.cssRules].map((r) => r.cssText).join('\n'); } catch { return ''; } }).join('\n'));
  expect(css).not.toMatch(/Marcellus|Gelasio|Cinzel|Jakarta/);
  for (const f of ['montserrat-latin-600-normal.woff2', 'roboto-latin-400-normal.woff2', 'open-sans-latin-600-normal.woff2']) expect((await request.get(`${DEFAULT}/fonts/${f}`)).status()).toBe(200);
});

test('default build shows neutral surfaces: no client art, no video, generated wordmark', async ({ page }) => {
  await page.goto(DEFAULT + '/');
  expect(await page.locator('[src*="client-art"], [data-webm*="client-art"]').count()).toBe(0);
  await expect(page.locator('video')).toHaveCount(0);
  await expect(page.locator('.nav .wordmark__name')).toHaveText('Atherion');
});

test('Atherion brand: crest in the nav, emblem in the hero and footer, favicon, manifest and social image served', async ({ page, request }) => {
  await page.goto(DEFAULT + '/');
  const loaded = (sel: string) => page.locator(sel).first().evaluate((img: HTMLImageElement) => img.complete && img.naturalWidth > 0);
  await expect.poll(() => loaded('.nav .wordmark__mark')).toBe(true);
  await page.locator('.footer .wordmark__emblem').scrollIntoViewIfNeeded();
  await expect.poll(() => loaded('.footer .wordmark__emblem')).toBe(true);
  await expect(page.locator('.hh__emblem')).toHaveAttribute('alt', 'Atherion WoW');
  await expect(page.locator('meta[property="og:image"]')).toHaveAttribute('content', /\/brand\/og-image\.jpg$/);
  for (const p of ['/favicon.ico', '/favicon-32.png', '/apple-touch-icon.png', '/site.webmanifest', '/icon-192.png', '/icon-512.png', '/brand/og-image.jpg', '/brand/atherion-crest-512.webp']) {
    expect((await request.get(DEFAULT + p)).status(), p).toBe(200);
  }
  const manifest = await (await request.get(DEFAULT + '/site.webmanifest')).json();
  expect(manifest.name).toBe('Atherion WoW');
  expect(await page.content()).not.toMatch(/Bronzebeard Warcraft Reborn|favicon\.svg/);
});
