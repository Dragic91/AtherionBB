// axe-core on every route template (§3.8 / §7.1): 0 serious or critical violations (WCAG 2.0/2.1/2.2 A + AA rules).
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { DEFAULT, FX, IS_REAL, PASSWORD, PUBLIC, STAGING, expectedBeacon, login, resetMock } from '../e2e/helpers.ts';

test.beforeEach(async ({ request }) => resetMock(request));

async function audit(page: Page, url: string, ready?: string) {
  // reduced motion: below-the-fold blocks render in their final state (no scroll-reveal fade), so contrast is measured on it
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto(url);
  if (ready) await page.locator(ready).first().waitFor();
  await scan(page, url);
}

async function scan(page: Page, label: string) {
  await page.waitForTimeout(150);
  const r = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  const bad = r.violations.filter((v) => v.impact === 'serious' || v.impact === 'critical');
  expect(bad.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).slice(0, 3).join(' | ')}`), label).toEqual([]);
}

const PAGES: Array<[string, string?]> = [
  [DEFAULT + '/'], [DEFAULT + '/features/'], [DEFAULT + '/news/'], [DEFAULT + '/news/2026/how-to-connect/'], [DEFAULT + '/news/2026/onyxia-attunement-returns/'],
  [DEFAULT + '/connect/'], [DEFAULT + '/status/', '[data-testid="status-label"]'], [DEFAULT + '/armory/?q=thor', '[data-testid="armory-results"]'],
  [DEFAULT + '/armory/character/Thorgrim/', '[data-testid="armory-character"]'], [DEFAULT + '/armory/guild/Ironhold%20Vanguard/', '[data-testid="guild-roster"]'],
  [DEFAULT + '/account/login/'], [DEFAULT + '/account/forgot/'], [DEFAULT + '/account/reset/'], [DEFAULT + '/account/verify/'],
  [DEFAULT + '/rules/'], [DEFAULT + '/faq/'], [DEFAULT + '/discord/'], [DEFAULT + '/bugs/'], [DEFAULT + '/legal/'], [DEFAULT + '/privacy/'],
  [DEFAULT + '/classes/'], [DEFAULT + '/classes/paladin/'], [DEFAULT + '/classes/shaman/'], [DEFAULT + '/database/'], [DEFAULT + '/news/2026/blood-bowl-and-raid-trials/'],
  [DEFAULT + '/does-not-exist/'], [PUBLIC + '/account/register/'], [PUBLIC + '/download/'], [STAGING + '/features/mystic-enchantments/'],
];

for (const [url, ready] of PAGES) {
  test(`axe ${url.replace(/^http:\/\/127\.0\.0\.1:/, ':')} @mobile`, async ({ page }) => audit(page, url, ready));
}

test('axe on the signed-in account pages', async ({ page }) => {
  await login(page, DEFAULT, FX.player);
  await page.getByTestId('account-overview').waitFor();
  for (const [p, ready] of [['/account/', '[data-testid="account-overview"]'], ['/account/security/', '#sec-current'], ['/account/sessions/', '[data-testid="sessions-table"]'], ['/account/privacy/', '#vis-public']]) {
    await audit(page, DEFAULT + p, ready);
  }
});

test('axe on the two-factor setup and the login code step', async ({ page }) => {
  test.skip(IS_REAL, 'BBTOTP is a mock fixture');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await login(page, DEFAULT, FX.player);
  await page.goto(DEFAULT + '/account/security/');
  await page.getByRole('button', { name: 'Set up two-factor authentication' }).click();
  await page.getByTestId('tfa-qr').waitFor();
  await scan(page, 'two-factor setup');
  await page.context().clearCookies();
  await page.goto(DEFAULT + '/account/login/');
  await page.getByLabel('Account name').fill('BBTOTP');
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD);
  await page.getByRole('button', { name: 'Log in' }).click();
  await page.getByLabel('Authentication code').waitFor();
  await scan(page, 'login code step');
});

test('form errors are announced and linked (register)', async ({ page }) => {
  await page.goto(PUBLIC + '/account/register/');
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page.locator('.error-summary')).toBeFocused();
  await expect(page.locator('#reg-email')).toHaveAttribute('aria-describedby', /reg-email-error/);
  await audit(page, page.url());
});

test('reduced motion: no pulse or sweep animations run', async ({ browser, request }) => {
  const want = await expectedBeacon(request);
  const ctx = await browser.newContext({ reducedMotion: 'reduce' });
  const page = await ctx.newPage();
  await page.goto(DEFAULT + '/');
  await expect(page.locator('.hero [data-beacon]')).toHaveAttribute('data-state', want.state);
  const anim = await page.evaluate(() => [...document.querySelectorAll('*')].map((e) => getComputedStyle(e)).filter((s) => s.animationName !== 'none' && parseFloat(s.animationDuration) > 0.01).length);
  expect(anim).toBe(0);
  await ctx.close();
});
