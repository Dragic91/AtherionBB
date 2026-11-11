// Account flows (§2.3.9, §5.3) against the API chosen by API_TARGET (helpers.ts): the real bb-api with disposable
// BBWTEST* accounts (tests/e2e/real/), or the mock. The mock never handles real passwords; its fake rule is
// "a password starting with 'wrong' fails" (see dev/mock-api/server.mjs) — the real API checks SRP6 like the core.
import { expect, test } from '@playwright/test';
import { API, FX, PUBLIC, DEFAULT, ensureLauncherDevice, login, outbox, resetMock, solveCaptcha } from './helpers.ts';

test.beforeEach(async ({ request }) => resetMock(request));

test('register → verify email → log in → overview → change password → logout → forgot → reset → log in', async ({ page, browser, request }) => {
  const email = FX.newEmail;
  await page.goto(PUBLIC + '/account/register/');
  await page.getByLabel('Account name').fill(FX.newAccount);
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password', { exact: true }).fill('Forge-Lit-42');
  await page.getByLabel('Confirm password').fill('FORGE-LIT-42'); // not case-sensitive
  await page.getByLabel(/I accept the realm rules/).check();
  await solveCaptcha(page);
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page.getByTestId('register-done')).toContainText('Check your email');

  const mails = await outbox(request, email);
  expect(mails).toHaveLength(1);
  await page.goto(PUBLIC + mails[0].link!);
  await expect(page.getByTestId('verify-done')).toContainText(`${FX.newAccount.toUpperCase()} is ready`);
  expect(page.url()).not.toContain('#t='); // token removed from the address bar

  // A second browser session for the same account, to prove "other sessions are revoked".
  const other = await browser.newContext();
  const otherPage = await other.newPage();
  await login(otherPage, PUBLIC, FX.newAccount.toUpperCase());
  await expect(otherPage.getByTestId('account-overview')).toBeVisible();

  await login(page, PUBLIC, FX.newAccount);
  await expect(page).toHaveURL(PUBLIC + '/account/');
  await expect(page.getByTestId('account-overview')).toContainText(FX.newAccount.toUpperCase());
  await expect(page.getByTestId('account-overview')).toContainText(FX.newMasked);
  await expect(page.locator('[data-auth="user"]')).toBeVisible();

  await page.goto(PUBLIC + '/account/sessions/');
  await expect(page.getByTestId('sessions-table').locator('tbody tr')).toHaveCount(2);

  await page.goto(PUBLIC + '/account/security/');
  await page.getByLabel('Current password').fill('Forge-Lit-42');
  await page.getByLabel('New password').fill('Anvil-Song-77');
  await page.getByLabel('Confirm password').fill('Anvil-Song-77');
  await page.getByRole('button', { name: 'Change password' }).click();
  await expect(page.getByTestId('password-changed')).toBeVisible();
  await page.goto(PUBLIC + '/account/sessions/');
  await expect(page.getByTestId('sessions-table').locator('tbody tr')).toHaveCount(1);
  await otherPage.goto(PUBLIC + '/account/');
  await expect(otherPage).toHaveURL(/\/account\/login\//); // the other session is gone
  await other.close();

  await page.locator('[data-auth="user"] summary').click();
  await page.getByRole('button', { name: 'Log out' }).click();
  await expect(page).toHaveURL(PUBLIC + '/');
  await expect(page.locator('[data-auth="anon"]')).toBeVisible();

  await page.goto(PUBLIC + '/account/forgot/');
  await page.getByLabel('Email address').fill(email);
  await solveCaptcha(page);
  await page.getByRole('button', { name: 'Send reset link' }).click();
  await expect(page.getByTestId('forgot-done')).toBeVisible();
  const reset = (await outbox(request, email)).find((m) => m.subject.startsWith('Reset'))!;
  await page.goto(PUBLIC + reset.link!);
  await page.getByLabel('New password').fill('Hearth-Glow-55');
  await page.getByLabel('Confirm password').fill('Hearth-Glow-55');
  await page.getByRole('button', { name: 'Set new password' }).click();
  await expect(page.getByTestId('reset-done')).toBeVisible();
  // a reset link is single-use
  await page.goto(PUBLIC + '/');
  await page.goto(PUBLIC + reset.link!);
  await page.getByLabel('New password').fill('Hearth-Glow-56');
  await page.getByLabel('Confirm password').fill('Hearth-Glow-56');
  await page.getByRole('button', { name: 'Set new password' }).click();
  await expect(page.locator('.error-summary')).toContainText('not valid or was already used');
  await login(page, PUBLIC, FX.newAccount.toUpperCase(), 'Hearth-Glow-55');
  await expect(page.getByTestId('account-overview')).toBeVisible();
});

test('register: taken name is reported on the field; used email gets the same answer as a new one (no oracle)', async ({ page, request }) => {
  await page.goto(PUBLIC + '/account/register/');
  await page.getByLabel('Account name').fill(FX.player.toLowerCase());
  await page.getByLabel('Email address').fill(FX.freshEmail);
  await page.getByLabel('Password', { exact: true }).fill('Forge-Lit-42');
  await page.getByLabel('Confirm password').fill('Forge-Lit-42');
  await page.getByLabel(/I accept the realm rules/).check();
  await solveCaptcha(page);
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page.locator('#reg-account-error')).toContainText('already taken');

  await page.goto(PUBLIC + '/account/register/');
  await page.getByLabel('Account name').fill(FX.freshAccount);
  await page.getByLabel('Email address').fill(FX.playerEmail); // belongs to the player fixture
  await page.getByLabel('Password', { exact: true }).fill('Forge-Lit-42');
  await page.getByLabel('Confirm password').fill('Forge-Lit-42');
  await page.getByLabel(/I accept the realm rules/).check();
  await solveCaptcha(page);
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page.getByTestId('register-done')).toContainText('Check your email');
  expect((await outbox(request, FX.playerEmail))[0].subject).toBe('An account already exists');
});

test('forgot password: identical response for known and unknown addresses', async ({ request }) => {
  const a = await request.post(`${API}/v1/account/password/forgot`, { data: { email: FX.playerEmail, captcha: 'x' } });
  const b = await request.post(`${API}/v1/account/password/forgot`, { data: { email: 'nobody@example.test', captcha: 'x' } });
  expect(a.status()).toBe(202);
  expect(b.status()).toBe(202);
  expect(await a.text()).toBe(await b.text());
});

test('login: captcha required after 3 failures, 429 after 5 attempts a minute', async ({ page }) => {
  await page.goto(DEFAULT + '/account/login/');
  for (let i = 0; i < 3; i++) {
    await page.getByLabel('Account name').fill(FX.player);
    await page.getByLabel('Password', { exact: true }).fill('wrong-pass');
    await page.getByRole('button', { name: 'Log in' }).click();
    await expect(page.locator('.error-summary')).toContainText('Account name or password is wrong');
  }
  await page.getByLabel('Password', { exact: true }).fill('wrong-pass');
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page.locator('.notice--warn')).toContainText('Complete the spam check');
  await expect(page.getByRole('button', { name: /Verify I am human/ })).toBeVisible();
  await page.getByLabel('Password', { exact: true }).fill('wrong-pass');
  await page.getByRole('button', { name: 'Log in' }).click(); // 5th attempt in a minute, client-side captcha check stops it
  await expect(page.locator('.error-summary')).toContainText('spam check');
  await solveCaptcha(page);
  await page.getByLabel('Password', { exact: true }).fill('wrong-pass');
  await page.getByRole('button', { name: 'Log in' }).click(); // 5th server attempt
  await expect(page.locator('.error-summary')).toContainText('wrong');
  await solveCaptcha(page);
  await page.getByLabel('Password', { exact: true }).fill('Forge-Lit-42');
  await page.getByRole('button', { name: 'Log in' }).click(); // 6th → 429
  await expect(page.locator('.error-summary')).toContainText('Too many attempts. Try again in 60 seconds.');
});

test('T-RATE at the API: 6 fast logins → 429 with Retry-After', async ({ request }) => {
  let last;
  for (let i = 0; i < 6; i++) last = await request.post(`${API}/v1/auth/web/login`, { data: { account: FX.oldRules, password: 'wrong' } });
  expect(last!.status()).toBe(429);
  expect(last!.headers()['retry-after']).toBe('60');
});

test('T-CSRF: cookie POST without token, with a wrong token, or from a foreign Origin → 403', async ({ playwright }) => {
  const ctx = await playwright.request.newContext({ baseURL: API });
  const r = await ctx.post('/v1/auth/web/login', { data: { account: FX.player, password: 'Forge-Lit-42' }, headers: { Origin: 'http://127.0.0.1:4321' } });
  const { csrfToken } = await r.json();
  const call = (headers: Record<string, string>) => ctx.post('/v1/account/sessions/revoke-others', { data: {}, headers });
  expect((await call({ Origin: 'http://127.0.0.1:4321' })).status()).toBe(403);
  expect((await call({ Origin: 'http://127.0.0.1:4321', 'X-CSRF-Token': 'nope' })).status()).toBe(403);
  expect((await call({ Origin: 'https://evil.example', 'X-CSRF-Token': csrfToken })).status()).toBe(403);
  expect((await ctx.post('/v1/account/sessions/revoke-others', { form: { a: '1' }, headers: { Origin: 'http://127.0.0.1:4321', 'X-CSRF-Token': csrfToken } })).status()).toBe(403);
  expect((await call({ Origin: 'http://127.0.0.1:4321', 'X-CSRF-Token': csrfToken })).status()).toBe(204);
  await ctx.dispose();
});

test('sessions & devices: revoke a launcher device', async ({ page, request }) => {
  await ensureLauncherDevice(request, FX.player); // real: a launcher login (POST /v1/auth/login); mock: seeded
  await login(page, DEFAULT, FX.player);
  await page.goto(DEFAULT + '/account/sessions/');
  const table = page.getByTestId('sessions-table');
  await expect(table.locator('tr[data-kind="launcher"]')).toContainText('Gaming PC');
  await expect(table.locator('tr[data-kind="web"]', { hasText: 'This session' })).toHaveCount(1); // real API: older web sessions of this account may be listed too
  await table.getByRole('button', { name: 'Revoke Gaming PC' }).click();
  await expect(table.locator('tr[data-kind="launcher"]')).toHaveCount(0);
  await expect(page.locator('#toasts')).toContainText('Session revoked.');
});

test('privacy: hide a character → it disappears from the Armory (404) and the roster', async ({ page, request }) => {
  await login(page, DEFAULT, FX.player);
  await page.goto(DEFAULT + '/account/privacy/');
  await page.getByLabel('Hide Elyndra').check();
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.locator('#toasts')).toContainText('Privacy settings saved.');
  expect((await request.get(`${API}/v1/armory/characters/Elyndra`)).status()).toBe(404);
  const g = await (await request.get(`${API}/v1/armory/guilds/Ironhold%20Vanguard`)).json();
  expect(g.roster.map((m: { name: string }) => m.name)).toEqual(['Thorgrim']);
  // export downloads JSON without any password material
  const [dl] = await Promise.all([page.waitForEvent('download'), page.getByRole('link', { name: 'Download my data' }).click()]);
  expect(dl.suggestedFilename()).toBe(`bronzebeard-${FX.player.toLowerCase()}-export.json`);
  // put Elyndra back (the real API keeps state between tests; the mock is re-seeded anyway)
  await page.getByLabel('Hide Elyndra').uncheck();
  const [saved] = await Promise.all([page.waitForResponse((r) => r.url().includes('/v1/account/privacy') && r.request().method() === 'PATCH'), page.getByRole('button', { name: 'Save' }).click()]);
  expect(saved.status()).toBe(200);
  expect((await request.get(`${API}/v1/armory/characters/Elyndra`)).status()).toBe(200);
});

test('delete account: needs password + typed name, 14-day grace, can be cancelled', async ({ page }) => {
  await login(page, DEFAULT, FX.player);
  await page.goto(DEFAULT + '/account/privacy/');
  await page.locator('#del-password').fill('Forge-Lit-42');
  await page.getByLabel('Type your account name to confirm').fill('someone');
  await page.getByRole('button', { name: 'Delete account' }).click();
  await expect(page.locator('.error-summary')).toContainText('does not match');
  await page.getByLabel('Type your account name to confirm').fill(FX.player.toLowerCase());
  await page.getByRole('button', { name: 'Delete account' }).click();
  await expect(page.getByTestId('delete-scheduled')).toContainText('Deletion scheduled');
  await page.getByRole('button', { name: 'Cancel deletion' }).click();
  await expect(page.locator('#toasts')).toContainText('Deletion cancelled.');
});

test('suspended account can log in and sees its status', async ({ page }) => {
  await login(page, DEFAULT, FX.suspended);
  await expect(page.getByTestId('suspended')).toContainText('suspended until December 31, 2026');
});

test('outdated rules are accepted at the next login', async ({ page }) => {
  await login(page, DEFAULT, FX.oldRules);
  await expect(page.getByTestId('rules-outdated')).toBeVisible();
  await page.getByRole('button', { name: 'Accept rules version 1' }).click();
  await expect(page.getByTestId('rules-outdated')).toHaveCount(0);
});

test('wrong current password is reported on the field', async ({ page }) => {
  await login(page, DEFAULT, FX.player);
  await page.goto(DEFAULT + '/account/security/');
  await page.getByLabel('Current password').fill('wrong-one');
  await page.getByLabel('New password').fill('Anvil-Song-77');
  await page.getByLabel('Confirm password').fill('Anvil-Song-77');
  await page.getByRole('button', { name: 'Change password' }).click();
  await expect(page.locator('#sec-current-error')).toBeVisible();
});
