// Which API the dev proxy, dev/serve.mjs and the Playwright suite talk to.
//
//   API_TARGET=real   the real bb-api (server/api) — API_URL, default http://127.0.0.1:8095 (WSL, loopback)
//   API_TARGET=mock   the in-process mock (dev/mock-api, http://127.0.0.1:8787) — offline dev, fake data
//   unset / auto      real when it answers GET /v1/health (tests: and has its dev endpoints), else mock
//
// The resolved choice is written back to process.env (API_TARGET, API_URL) so child processes and Playwright
// workers inherit it instead of probing again.
export const MOCK_URL = 'http://127.0.0.1:8787';
export const REAL_URL_DEFAULT = 'http://127.0.0.1:8095';

async function answers(url, ms = 1500) {
  try {
    const r = await fetch(url, { signal: AbortSignal.timeout(ms) });
    return r.ok;
  } catch {
    return false;
  }
}

/**
 * @param {{ needDevEndpoints?: boolean, quiet?: boolean }} [opts]
 *   needDevEndpoints: the e2e suite needs /__dev/outbox + /__mock/reset (bb-api `[dev] endpoints = true`).
 * @returns {Promise<{ target: 'real' | 'mock', url: string, reason: string }>}
 */
export async function resolveApiTarget(opts = {}) {
  const realUrl = (process.env.API_URL ?? REAL_URL_DEFAULT).replace(/\/$/, '');
  const want = (process.env.API_TARGET ?? 'auto').toLowerCase();
  let res;
  if (want === 'mock') res = { target: 'mock', url: MOCK_URL, reason: 'API_TARGET=mock' };
  else if (want === 'real') res = { target: 'real', url: realUrl, reason: 'API_TARGET=real' };
  else if (want !== 'auto') throw new Error(`API_TARGET must be mock|real|auto, got "${process.env.API_TARGET}"`);
  else if (!(await answers(`${realUrl}/v1/health`))) res = { target: 'mock', url: MOCK_URL, reason: `real API ${realUrl} not reachable` };
  else if (opts.needDevEndpoints && !(await answers(`${realUrl}/__dev/outbox?to=probe@example.test`))) {
    res = { target: 'mock', url: MOCK_URL, reason: `real API ${realUrl} has no dev endpoints ([dev] endpoints = true)` };
  } else res = { target: 'real', url: realUrl, reason: `real API ${realUrl} answers` };
  process.env.API_TARGET = res.target;
  process.env.API_URL = res.url;
  if (!opts.quiet) console.log(`[api] target ${res.target} → ${res.url} (${res.reason})`);
  return res;
}
