// Helpers of the P20 shop e2e suite (playwright.shop.config.ts).
import { expect, type APIRequestContext, type Page } from '@playwright/test';
import { spawnSync } from 'node:child_process';

export const API = process.env.SHOP_API ?? 'http://127.0.0.1:8797';
export const SITE = `http://127.0.0.1:${process.env.SHOP_PORT_DEFAULT ?? 4331}`;
export const PUBLIC = `http://127.0.0.1:${process.env.SHOP_PORT_PUBLIC ?? 4332}`;
export const PRIVATE = `http://127.0.0.1:${process.env.SHOP_PORT_PRIVATE ?? 4333}`;
export const PW = 'Forge-Lit-42';

/** Re-seed the *_test schema (accounts BBPLAYER/BBADMIN/OLDRULES…, shop catalog, BBPLAYER 5,000 DP / 200 VP) and clear limits. */
export async function reset(request: APIRequestContext) {
  expect((await request.post(`${API}/__mock/reset`)).status()).toBe(204);
}

export async function login(page: Page, account = 'BBPLAYER', base = SITE) {
  await page.goto(`${base}/account/login/`);
  await page.getByLabel('Account name').fill(account);
  await page.getByLabel('Password', { exact: true }).fill(PW);
  const [res] = await Promise.all([page.waitForResponse((r) => r.url().includes('/v1/auth/web/login') && r.request().method() === 'POST'), page.getByRole('button', { name: 'Log in' }).click()]);
  expect(res.status(), `login ${account}`).toBe(200);
  await page.waitForURL((u) => !u.pathname.startsWith('/account/login'));
  await page.waitForLoadState('load');
}

/** Same-origin API call from the page with the session's CSRF token (what the islands do). */
export async function api<T = unknown>(page: Page, method: string, path: string, body?: unknown): Promise<{ status: number; body: T }> {
  return page.evaluate(async ([m, p, b]) => {
    const s = await (await fetch('/api/v1/auth/session')).json();
    const r = await fetch(`/api/v1${p}`, { method: m, headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': s.csrfToken ?? '' }, body: m === 'GET' ? undefined : JSON.stringify(b ?? {}) });
    return { status: r.status, body: await r.json().catch(() => null) };
  }, [method, path, body] as const) as Promise<{ status: number; body: T }>;
}

/** DP balance via the page's cookies (works on any page, also the mock provider's TEST page whose CSP blocks fetch). */
export async function balance(page: Page): Promise<number> {
  const r = await page.request.get(`${SITE}/api/v1/shop/wallet`);
  expect(r.status()).toBe(200);
  return ((await r.json()) as { dp: number }).dp;
}

/** SQL on the test schema (simulates what the worldserver's delivery worker does). WSL mysql on Windows. */
export function sql(q: string) {
  const db = process.env.SHOP_TEST_DB ?? 'bb_shop_test';
  if (!/_test$/.test(db)) throw new Error('sql() only on *_test schemas');
  const cmd = `P=$(grep -E '^BB_API_TEST_DB_PASS=' /mnt/e/Bronzebeard/repo/server/api/api.env | cut -d= -f2- | tr -d '"'); MYSQL_PWD="$P" mysql -h127.0.0.1 -u${db} ${db}`;
  const r = spawnSync(process.platform === 'win32' ? 'wsl.exe' : 'bash', process.platform === 'win32' ? ['-e', 'bash', '-c', cmd] : ['-c', cmd], { input: q, encoding: 'utf8', timeout: 60_000 });
  if (r.status !== 0) throw new Error(`sql failed: ${r.stderr}`);
  return r.stdout;
}

export function watchConsole(page: Page) {
  const errors: string[] = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(e.message));
  return { errors, clean: (allow: RegExp[] = []) => expect(errors.filter((e) => !allow.some((a) => a.test(e)))).toEqual([]) };
}

/** Points page → buy a pack → the mock TEST page → press a button. Returns the payment id. */
export async function payWithMock(page: Page, packSku: string, action: 'Pay (success)' | 'Fail' | 'Cancel' | 'Leave pending') {
  await page.goto(`${SITE}/shop/points/`);
  await page.locator(`[data-sku="${packSku}"] button`).click();
  await page.waitForURL(/\/api\/v1\/shop\/mock\/checkout\/bbm_/);
  await expect(page.getByText('Test payment — no real money is charged')).toBeVisible();
  await page.getByRole('button', { name: action }).click();
  if (action === 'Leave pending') { await page.waitForURL(/mock\/checkout/); return ''; }
  await page.waitForURL(/\/shop\/checkout\/return\/\?payment=/);
  return new URL(page.url()).searchParams.get('payment') ?? '';
}
