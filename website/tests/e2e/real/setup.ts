// Global setup for API_TARGET=real: disposable BBWTEST* accounts made through the REAL account flow
// (GET /v1/captcha/challenge → proof of work → POST /v1/account/register → dev outbox → POST /v1/account/verify-email),
// then fixtures.sh seed adds what the API cannot create (GM flag, ban, characters, guilds).
import { createHash } from 'node:crypto';
import { API, PASSWORD, PUBLIC } from '../helpers.ts';
import { fixtures } from './wsl.ts';

const ACCOUNTS: Array<[string, string]> = [
  ['BBWTESTPLAYER', 'bbwtest-player@example.test'],
  ['BBWTESTOLD', 'bbwtest-old@example.test'],
  ['BBWTESTSUSP', 'bbwtest-susp@example.test'],
  ['BBWTESTSHY', 'bbwtest-shy@example.test'],
  ['BBWTESTGM', 'bbwtest-gm@example.test'],
];

async function call(method: string, path: string, body?: unknown) {
  const r = await fetch(`${API}${path}`, {
    method,
    headers: { Accept: 'application/json', ...(body ? { 'Content-Type': 'application/json', Origin: PUBLIC } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await r.text();
  return { status: r.status, json: text ? JSON.parse(text) : null };
}

/** Same algorithm as src/islands/captcha.ts (ALTCHA SHA-256). */
async function captcha(): Promise<string> {
  const { json: c } = await call('GET', '/v1/captcha/challenge');
  for (let n = 0; n <= c.maxnumber; n++) {
    if (createHash('sha256').update(`${c.salt}${n}`).digest('hex') === c.challenge) {
      return Buffer.from(JSON.stringify({ algorithm: c.algorithm, challenge: c.challenge, number: n, salt: c.salt, signature: c.signature })).toString('base64');
    }
  }
  throw new Error('captcha not solvable');
}

export default async function setup() {
  const health = await call('GET', '/v1/health');
  if (health.status !== 200) throw new Error(`real API ${API} not healthy: ${health.status}`);
  fixtures('cleanup'); // leftovers of an aborted run
  for (const [name, email] of ACCOUNTS) {
    // clear the per-IP register limit (3/h) between fixture registrations — dev endpoint, limiter only
    if ((await call('POST', '/__mock/reset')).status !== 204) throw new Error('POST /__mock/reset failed: the API needs [dev] endpoints = true');
    const reg = await call('POST', '/v1/account/register', { account: name, email, password: PASSWORD, rulesVersion: '1', captcha: await captcha(), locale: 'en' });
    if (reg.status !== 202) throw new Error(`register ${name}: ${reg.status} ${JSON.stringify(reg.json)}`);
    const mails = (await call('GET', `/__dev/outbox?to=${encodeURIComponent(email)}`)).json as Array<{ subject: string; link: string | null }>;
    const token = /#t=([^&]+)/.exec(mails.find((m) => m.link?.includes('/account/verify/'))?.link ?? '')?.[1];
    if (!token) throw new Error(`no verification mail for ${email}: ${JSON.stringify(mails.map((m) => m.subject))}`);
    const ver = await call('POST', '/v1/account/verify-email', { token: decodeURIComponent(token) });
    if (ver.status !== 201 && ver.status !== 200) throw new Error(`verify ${name}: ${ver.status} ${JSON.stringify(ver.json)}`);
  }
  fixtures('seed');
  await call('POST', '/__mock/reset');
  console.log(`[real] ${ACCOUNTS.length} BBWTEST accounts registered + verified through ${API}; fixtures seeded`);
}
