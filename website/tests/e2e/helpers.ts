import { createHmac } from 'node:crypto';
import { expect, type Page, type APIRequestContext } from '@playwright/test';

// Which API this run talks to (resolved in playwright.config.ts → process.env; see dev/api-target.mjs).
export const TARGET: 'real' | 'mock' = process.env.API_TARGET === 'real' ? 'real' : 'mock';
export const IS_REAL = TARGET === 'real';
/** Base URL of the API itself (direct calls, dev endpoints). */
export const API = process.env.API_URL ?? 'http://127.0.0.1:8787';
// Same overrides as playwright.config.ts PORTS (E2E_PORT_*).
export const DEFAULT = `http://127.0.0.1:${process.env.E2E_PORT_DEFAULT ?? 4321}`;
export const PUBLIC = `http://127.0.0.1:${process.env.E2E_PORT_PUBLIC ?? 4322}`;
export const STAGING = `http://127.0.0.1:${process.env.E2E_PORT_STAGING ?? 4323}`;

/**
 * Account fixtures per target. Mock: dev/mock-api/fixtures.mjs. Real: disposable BBWTEST* accounts that
 * tests/e2e/real/setup.ts registers through the real API (captcha + dev outbox) and teardown.ts deletes.
 * Characters/guilds have the same names on both targets (real: seeded by tests/e2e/real/fixtures.sh).
 */
export const FX = IS_REAL
  ? {
      player: 'BBWTESTPLAYER', playerEmail: 'bbwtest-player@example.test', oldRules: 'BBWTESTOLD', suspended: 'BBWTESTSUSP',
      shy: 'BBWTESTSHY', gm: 'BBWTESTGM', newAccount: 'bbwtestnew', newEmail: 'bbwtest-new@example.test', newMasked: 'b***@e***.test',
      freshAccount: 'bbwtestfresh', freshEmail: 'bbwtest-fresh@example.test', legendary: 'Thunderfury, Blessed Blade of the Windseeker',
    }
  : {
      player: 'BBPLAYER', playerEmail: 'player@example.test', oldRules: 'OLDRULES', suspended: 'SUSPENDED',
      shy: 'SHYPLAYER', gm: 'BBADMIN', newAccount: 'newbie', newEmail: 'newbie@example.test', newMasked: 'n***@e***.test',
      freshAccount: 'freshname', freshEmail: 'x@example.test', legendary: 'Anvilbreaker',
    };
export const PASSWORD = 'Forge-Lit-42';

/** Mock: re-seed fixtures. Real (dev endpoints): clear rate limiters, lockouts, outbox and the status cache. */
export async function resetMock(request: APIRequestContext) {
  expect((await request.post(`${API}/__mock/reset`)).status()).toBe(204);
}
/** Mock only: the real API reads the realm state from the real tables (its /__mock/realm answers 501). */
export async function setRealm(request: APIRequestContext, state: 'online' | 'login-only' | 'offline' | 'down') {
  if (IS_REAL) throw new Error('setRealm is a mock-only control');
  expect((await request.post(`${API}/__mock/realm`, { data: { state } })).status()).toBe(204);
}
export async function outbox(request: APIRequestContext, to: string): Promise<Array<{ subject: string; link: string | null }>> {
  return (await request.get(`${API}/${IS_REAL ? '__dev' : '__mock'}/outbox?to=${encodeURIComponent(to)}`)).json();
}

/** What the beacon must show for the API's current realm status (same rules as src/lib/status.ts). */
export async function expectedBeacon(request: APIRequestContext) {
  const r = await request.get(`${API}/v1/realm/status`);
  if (!r.ok()) return { state: 'unknown', label: 'Unknown', players: null as number | null };
  const s = await r.json();
  const state = s.online ? 'online' : s.authOnline ? 'login-only' : 'offline';
  const label = s.online ? 'Online' : s.authOnline ? 'Login server only' : 'Offline';
  return { state, label, players: s.online ? (s.playersOnline as number) : null };
}

/** Real target: a launcher session "Gaming PC" for the account, made by a real launcher login. Mock: seeded. */
export async function ensureLauncherDevice(request: APIRequestContext, account: string, deviceName = 'Gaming PC') {
  if (!IS_REAL) return;
  const r = await request.post(`${API}/v1/auth/login`, { data: { account, password: PASSWORD, deviceId: `bbwtest-${Date.now()}`, deviceName } });
  expect(r.status(), await r.text()).toBe(200);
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

/**
 * Logs in through the form and waits for the login response, so a following page.goto() cannot abort the
 * in-flight request (the real API answers in ~15–20 ms, the in-process mock in ~1 ms).
 */
export async function login(page: Page, base: string, account: string, password = PASSWORD) {
  await page.goto(`${base}/account/login/`);
  await page.getByLabel('Account name').fill(account);
  await page.getByLabel('Password', { exact: true }).fill(password);
  const [res] = await Promise.all([
    page.waitForResponse((r) => r.url().includes('/v1/auth/web/login') && r.request().method() === 'POST'),
    page.getByRole('button', { name: 'Log in' }).click(),
  ]);
  expect(res.status(), `login ${account}`).toBe(200);
  // the form navigates on success: wait for it, so the test's next page.goto does not race location.assign
  await page.waitForURL((u) => !u.pathname.startsWith('/account/login'));
}

/** RFC 6238 TOTP (HMAC-SHA1, 6 digits, 30 s) for a base32 secret at a time step. */
export function totp(secret: string, step: number, key?: Buffer): string {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  const bits = [...secret.replace(/[\s=]/g, '').toUpperCase()].map((c) => alphabet.indexOf(c).toString(2).padStart(5, '0')).join('');
  const k = key ?? Buffer.from(bits.match(/.{8}/g)!.map((b) => parseInt(b, 2)));
  const msg = Buffer.alloc(8);
  msg.writeBigUInt64BE(BigInt(step));
  const h = createHmac('sha1', k).update(msg).digest();
  return String((h.readUInt32BE(h[19] & 15) & 0x7fffffff) % 1_000_000).padStart(6, '0');
}
/** A code the API accepts now (current or next step) that this test has not used yet; the API rejects a reused step. */
export function freshCode(secret: string, used: Set<number>): string {
  const cur = Math.floor(Date.now() / 30_000);
  const step = [cur, cur + 1, cur - 1].find((s) => !used.has(s));
  if (step === undefined) throw new Error('no unused TOTP step left');
  used.add(step);
  return totp(secret, step);
}

export async function solveCaptcha(page: Page) {
  await page.getByRole('button', { name: /Verify I am human/ }).click();
  await expect(page.locator('.captcha[data-state="verified"]')).toBeVisible({ timeout: 20_000 });
}
