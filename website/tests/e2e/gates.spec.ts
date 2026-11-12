// Proof gate (§4.3) and PUBLIC_MODE gate (§0) as seen in the built sites.
import { expect, test } from '@playwright/test';
import { DEFAULT, PUBLIC, STAGING, resetMock, solveCaptcha } from './helpers.ts';

test.beforeEach(async ({ request }) => resetMock(request));

test.describe('proof gate', () => {
  test('production: only the proven page (original nine classes: A01/A02/A08 verified) is built; unproven pages do not exist', async ({ page, request }) => {
    await page.goto(DEFAULT + '/features/');
    await expect(page.getByTestId('features-empty')).toHaveCount(0);
    await expect(page.locator('.feature-card')).toHaveCount(1);
    await expect(page.locator('.feature-card')).toContainText('Proven');
    expect((await request.get(`${DEFAULT}/features/original-nine-classes/`)).status()).toBe(200);
    for (const slug of ['mystic-enchantments', 'hardcore-trials', 'mythic-plus']) {
      expect((await request.get(`${DEFAULT}/features/${slug}/`)).status()).toBe(404);
    }
    const index = await (await request.get(`${DEFAULT}/search-index.json`)).json();
    expect(index.filter((i: { url: string }) => i.url.startsWith('/features/')).map((i: { url: string }) => i.url)).toEqual(['/features/original-nine-classes/']);
  });

  test('staging: unproven pages render with the banner and noindex', async ({ page }) => {
    await page.goto(STAGING + '/features/');
    await expect(page.locator('.feature-card')).toHaveCount(4);
    await expect(page.locator('.feature-card').filter({ hasText: 'Mystic Enchantments' })).toContainText('Not yet proven');
    await page.goto(STAGING + '/features/mystic-enchantments/');
    await expect(page.locator('.unproven-banner')).toContainText('Not yet proven — not public');
    expect(await page.locator('meta[name="robots"]').getAttribute('content')).toContain('noindex');
    await expect(page.locator('.proof')).toContainText('B01');
    await expect(page.locator('.proof')).toContainText('PARTIAL');
    await expect(page.locator('.mode-banner')).toContainText('staging build');
  });

  test('staging robots.txt blocks everything', async ({ request }) => {
    expect(await (await request.get(`${STAGING}/robots.txt`)).text()).toContain('Disallow: /\n');
  });
});

test.describe('PUBLIC_MODE gate', () => {
  test('off (default): no Register, no Download, Play → Connect @mobile', async ({ page, request }) => {
    expect((await request.get(`${DEFAULT}/download/`)).status()).toBe(404);
    expect((await request.get(`${DEFAULT}/account/register/`)).status()).toBe(404);
    await page.goto(DEFAULT + '/');
    await expect(page.locator('a[href="/download/"]')).toHaveCount(0);
    await expect(page.locator('a[href="/account/register/"]')).toHaveCount(0);
    await expect(page.locator('.nav__cta-item a')).toHaveAttribute('href', '/connect/');
    await page.goto(DEFAULT + '/account/login/');
    await expect(page.locator('main')).not.toContainText('Create one');
  });

  test('on: Register + Download exist and are linked', async ({ page, request }) => {
    expect((await request.get(`${PUBLIC}/download/`)).status()).toBe(200);
    expect((await request.get(`${PUBLIC}/account/register/`)).status()).toBe(200);
    await page.goto(PUBLIC + '/');
    await expect(page.locator('.nav__cta-item a')).toHaveAttribute('href', '/download/');
    await expect(page.locator('footer a[href="/account/register/"]')).toHaveCount(1);
    await page.goto(PUBLIC + '/download/');
    await expect(page.getByTestId('no-release')).toBeVisible();
    await expect(page.locator('main')).toContainText('We do not provide one.');
  });

  test('register validates on the client before calling the API', async ({ page }) => {
    await page.goto(PUBLIC + '/account/register/');
    await page.getByLabel('Account name').fill('ab');
    await page.getByLabel('Email address').fill('nope');
    await page.getByLabel('Password', { exact: true }).fill('password1');
    await page.getByLabel('Confirm password').fill('different1');
    await page.getByRole('button', { name: 'Create account' }).click();
    const summary = page.locator('.error-summary');
    await expect(summary).toBeFocused();
    await expect(summary).toContainText('Use 3–17 letters');
    await expect(summary).toContainText('valid email');
    await expect(summary).toContainText('breached');
    await expect(summary).toContainText('do not match');
    await expect(summary).toContainText('accept the rules');
    await expect(page.locator('#reg-account')).toHaveAttribute('aria-invalid', 'true');
    void solveCaptcha;
  });
});

test("D-028a: Discord page = config invite link, no widget or iframe; linked from nav and footer", async ({ page }) => {
  await page.goto(`${DEFAULT}/discord/`);
  const invite = page.getByTestId("discord-invite");
  await expect(invite).toHaveAttribute("href", "https://discord.example/invite/bronzebeard");
  await expect(invite).toHaveAttribute("rel", /noopener/);
  await expect(page.locator("iframe")).toHaveCount(0);
  await expect(page.locator("footer a[href=\"/discord/\"]")).toHaveCount(1);
  await expect(page.locator("header a[href=\"/discord/\"]")).toHaveCount(1);
});
