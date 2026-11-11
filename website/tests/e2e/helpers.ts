import { expect, type Page, type APIRequestContext } from '@playwright/test';

export const MOCK = 'http://127.0.0.1:8787';
export const DEFAULT = 'http://127.0.0.1:4321';
export const PUBLIC = 'http://127.0.0.1:4322';
export const STAGING = 'http://127.0.0.1:4323';

export async function resetMock(request: APIRequestContext) {
  expect((await request.post(`${MOCK}/__mock/reset`)).status()).toBe(204);
}
export async function setRealm(request: APIRequestContext, state: 'online' | 'login-only' | 'offline' | 'down') {
  expect((await request.post(`${MOCK}/__mock/realm`, { data: { state } })).status()).toBe(204);
}
export async function outbox(request: APIRequestContext, to: string): Promise<Array<{ subject: string; link: string | null }>> {
  return (await request.get(`${MOCK}/__mock/outbox?to=${encodeURIComponent(to)}`)).json();
}

/** Collects console errors and CSP violations; assert with expectClean(). */
export function watchConsole(page: Page) {
  const errors: string[] = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(e.message));
  return {
    errors,
    expectClean(allow: RegExp[] = []) {
      expect(errors.filter((e) => !allow.some((a) => a.test(e)))).toEqual([]);
    },
  };
}

export async function login(page: Page, base: string, account: string, password = 'Forge-Lit-42') {
  await page.goto(`${base}/account/login/`);
  await page.getByLabel('Account name').fill(account);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Log in' }).click();
}

export async function solveCaptcha(page: Page) {
  await page.getByRole('button', { name: /Verify I am human/ }).click();
  await expect(page.locator('.captcha[data-state="verified"]')).toBeVisible({ timeout: 20_000 });
}
