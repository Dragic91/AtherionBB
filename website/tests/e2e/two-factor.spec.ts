// Two-factor authentication (TOTP, RFC 6238): setup on the security page, recovery codes, the login code step, turning it
// off. Mock only: BBTOTP (2FA on, fixed secret, known recovery codes) is a mock fixture; the real target has no such account.
import { expect, test, type Page } from '@playwright/test';
import { API, DEFAULT, FX, IS_REAL, PASSWORD, freshCode, login, resetMock, totp } from './helpers.ts';

const TOTP_ACCOUNT = 'BBTOTP';
const TOTP_SECRET = 'JBSWY3DPEHPK3PXP';

test.skip(IS_REAL, 'two-factor fixtures exist in the mock only');
test.beforeEach(async ({ request }) => resetMock(request));
test.use({ permissions: ['clipboard-read', 'clipboard-write'] });

async function startLogin(page: Page, account: string) {
  await page.goto(DEFAULT + '/account/login/');
  await page.getByLabel('Account name').fill(account);
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD);
  const [res] = await Promise.all([
    page.waitForResponse((r) => r.url().includes('/v1/auth/web/login') && r.request().method() === 'POST'),
    page.getByRole('button', { name: 'Log in' }).click(),
  ]);
  expect(res.status()).toBe(401);
  await expect(page.getByTestId('login-otp-step')).toContainText(`Logging in as ${account}`);
  await expect(page.getByLabel('Authentication code')).toBeFocused();
}

async function submitCode(page: Page, status: number) {
  const [res] = await Promise.all([
    page.waitForResponse((r) => r.url().includes('/v1/auth/web/login') && r.request().method() === 'POST'),
    page.getByRole('button', { name: 'Log in' }).click(),
  ]);
  expect(res.status()).toBe(status);
  if (status === 200) await page.waitForURL((u) => !u.pathname.startsWith('/account/login'));
}

test('TOTP helper matches the RFC 6238 SHA-1 test vector', () => {
  expect(totp('', 1, Buffer.from('12345678901234567890'))).toBe('287082'); // T = 59 s → 94287082
  expect(totp('', 37037036, Buffer.from('12345678901234567890'))).toBe('081804'); // T = 1111111109 s → 07081804
});

test('two-factor: set up with a code → recovery codes once → login needs a code → turn off', async ({ page }) => {
  const used = new Set<number>();
  await login(page, DEFAULT, FX.player);
  await page.goto(DEFAULT + '/account/security/');
  const box = page.getByTestId('two-factor');
  await expect(box.getByTestId('tfa-status')).toContainText('Not set up');
  await box.getByRole('button', { name: 'Set up two-factor authentication' }).click();
  await expect(box.getByRole('heading', { name: /Add Atherion/ })).toBeFocused();
  await expect(box.getByRole('img', { name: 'QR code for the authenticator app' })).toBeVisible();
  const secret = (await box.getByTestId('tfa-secret').innerText()).replace(/\s/g, '');
  expect(secret).toMatch(/^[A-Z2-7]{16,}$/);
  await expect(box.getByTestId('tfa-uri')).toContainText(`otpauth://totp/Atherion:${FX.player}?secret=${secret}&issuer=Atherion`);

  await box.getByRole('button', { name: 'Copy' }).first().click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(secret);

  const code = box.getByLabel('Authentication code');
  await expect(code).toHaveAttribute('inputmode', 'numeric');
  await expect(code).toHaveAttribute('autocomplete', 'one-time-code');
  await code.fill('12345');
  await box.getByRole('button', { name: 'Turn on two-factor authentication' }).click();
  await expect(box.locator('#tfa-code-error')).toContainText('6-digit code');
  const wrong = String((Number(totp(secret, Math.floor(Date.now() / 30_000))) + 1) % 1_000_000).padStart(6, '0');
  await code.fill(wrong);
  await box.getByRole('button', { name: 'Turn on two-factor authentication' }).click();
  await expect(box.locator('#tfa-code-error')).toContainText('wrong or was already used');

  await code.fill(freshCode(secret, used));
  await box.getByRole('button', { name: 'Turn on two-factor authentication' }).click();
  const codes = box.getByTestId('recovery-codes');
  await expect(codes).toContainText('shown only this time');
  await expect(codes.locator('li')).toHaveCount(10);
  const list = await codes.locator('li').allInnerTexts();
  for (const c of list) expect(c).toMatch(/^[A-Z0-9]{5}-[A-Z0-9]{5}$/);
  await codes.getByRole('button', { name: 'Copy codes' }).click();
  expect((await page.evaluate(() => navigator.clipboard.readText())).replace(/\r\n/g, '\n')).toBe(list.join('\n')); // Windows clipboard: CRLF
  await codes.getByRole('button', { name: 'I have saved my codes' }).click();
  await expect(codes).toHaveCount(0);
  await expect(box.getByTestId('tfa-status')).toHaveAttribute('data-enabled', 'true');
  await expect(box.getByTestId('tfa-codes-left')).toContainText('10 of 10');

  await page.reload(); // shown once: gone after a reload
  await expect(page.getByTestId('tfa-status')).toContainText('On since');
  await expect(page.getByTestId('recovery-codes')).toHaveCount(0);

  await page.context().clearCookies();
  await startLogin(page, FX.player);
  await page.getByLabel('Authentication code').fill(freshCode(secret, used));
  await submitCode(page, 200);
  await expect(page.getByTestId('account-overview')).toBeVisible();

  await page.goto(DEFAULT + '/account/security/');
  await page.locator('#tfa-off-password').fill('wrong-pass');
  await page.locator('#tfa-off-code').fill(freshCode(secret, used));
  await page.getByRole('button', { name: 'Turn off two-factor authentication' }).click();
  await expect(page.locator('#tfa-off-password-error')).toBeVisible();
  await page.locator('#tfa-off-password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Use a recovery code instead' }).click();
  await expect(page.getByLabel('Recovery code')).toBeFocused();
  await page.getByLabel('Recovery code').fill(list[0].toLowerCase().replace('-', ''));
  await page.getByRole('button', { name: 'Turn off two-factor authentication' }).click();
  await expect(page.getByTestId('tfa-status')).toContainText('Not set up');

  await page.context().clearCookies();
  await login(page, DEFAULT, FX.player); // no code step any more
});

test('login with an authenticator code; a wrong or reused code is rejected and kept on the code step', async ({ page, browser }) => {
  const used = new Set<number>();
  await startLogin(page, TOTP_ACCOUNT);
  await expect(page.getByLabel('Account name')).toHaveCount(0);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page.locator('#login-otp-error')).toContainText('6-digit code');
  await page.getByLabel('Authentication code').fill('000000' === totp(TOTP_SECRET, Math.floor(Date.now() / 30_000)) ? '111111' : '000000');
  await submitCode(page, 401);
  await expect(page.locator('#login-otp-error')).toContainText('wrong or was already used');
  await expect(page.getByTestId('login-otp-step')).toBeVisible();
  const good = freshCode(TOTP_SECRET, used);
  await page.getByLabel('Authentication code').fill(good.replace(/^(\d{3})/, '$1 ')); // spaces as the app shows them
  await submitCode(page, 200);
  await expect(page.getByTestId('account-overview')).toContainText(TOTP_ACCOUNT);

  const other = await browser.newContext();
  const p2 = await other.newPage();
  await startLogin(p2, TOTP_ACCOUNT);
  await p2.getByLabel('Authentication code').fill(good); // same time step again
  await submitCode(p2, 401);
  await expect(p2.locator('#login-otp-error')).toContainText('already used');
  await p2.getByRole('button', { name: 'Use another account' }).click();
  await expect(p2.getByLabel('Account name')).toHaveValue(TOTP_ACCOUNT);
  await expect(p2.getByLabel('Password', { exact: true })).toBeFocused();
  await other.close();
});

test('login with a recovery code; each recovery code works once', async ({ page, browser }) => {
  await startLogin(page, TOTP_ACCOUNT);
  await page.getByRole('button', { name: 'Use a recovery code instead' }).click();
  await expect(page.getByLabel('Recovery code')).toBeFocused();
  await expect(page.getByTestId('login-otp-step')).toContainText('Each code works once');
  await page.getByLabel('Recovery code').fill('totpa-aaaa2');
  const req = page.waitForRequest((r) => r.url().includes('/v1/auth/web/login'));
  await submitCode(page, 200);
  expect((await req).postDataJSON()).toMatchObject({ account: TOTP_ACCOUNT, recoveryCode: 'TOTPA-AAAA2' });
  await page.goto(DEFAULT + '/account/security/');
  await expect(page.getByTestId('tfa-codes-left')).toContainText('9 of 10');

  const other = await browser.newContext();
  const p2 = await other.newPage();
  await startLogin(p2, TOTP_ACCOUNT);
  await p2.getByRole('button', { name: 'Use a recovery code instead' }).click();
  await p2.getByLabel('Recovery code').fill('TOTPA-AAAA2');
  await submitCode(p2, 401);
  await expect(p2.locator('#login-recovery-error')).toContainText('wrong or was already used');
  await other.close();
});

test('API: otp_required without a session, field only for a wrong code; setup refused while on', async ({ request }) => {
  const origin = { Origin: DEFAULT };
  let r = await request.post(`${API}/v1/auth/web/login`, { headers: origin, data: { account: TOTP_ACCOUNT, password: PASSWORD } });
  expect(r.status()).toBe(401);
  expect(r.headers()['set-cookie']).toBeUndefined();
  expect((await r.json()).error).toEqual({ code: 'otp_required', message: 'Two-factor code required' });
  r = await request.post(`${API}/v1/auth/web/login`, { headers: origin, data: { account: TOTP_ACCOUNT, password: PASSWORD, recoveryCode: 'NOPE0-NOPE0' } });
  expect((await r.json()).error).toMatchObject({ code: 'otp_required', field: 'recoveryCode', message: 'Invalid two-factor code' });
  r = await request.post(`${API}/v1/auth/web/login`, { headers: origin, data: { account: TOTP_ACCOUNT, password: PASSWORD, otp: freshCode(TOTP_SECRET, new Set()) } });
  expect(r.status()).toBe(200);
  const { csrfToken } = await r.json();
  const h = { ...origin, 'X-CSRF-Token': csrfToken };
  expect(await (await request.get(`${API}/v1/account/2fa`)).json()).toMatchObject({ enabled: true, pending: false, recoveryCodesLeft: 10 });
  r = await request.post(`${API}/v1/account/2fa/setup`, { headers: h, data: {} });
  expect(r.status()).toBe(409);
  expect((await r.json()).error.code).toBe('2fa_enabled');
  r = await request.post(`${API}/v1/account/2fa/confirm`, { headers: h, data: { code: '123456' } });
  expect((await r.json()).error.code).toBe('2fa_enabled');
});
