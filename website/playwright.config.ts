// E2E against the built site served like production (dev/serve.mjs ≈ Caddy) and an API:
//   API_TARGET=real  the real bb-api (API_URL, default http://127.0.0.1:8095). Needs its dev endpoints
//                    ([dev] endpoints = true: /__dev/outbox, /__mock/reset) and WSL access to MySQL for the
//                    disposable BBWTEST* fixtures (tests/e2e/real/: global setup registers them through the API,
//                    global teardown deletes them).
//   API_TARGET=mock  the in-process mock (dev/mock-api, 127.0.0.1:8787), started here.
//   unset            real when it answers with dev endpoints, else mock (dev/api-target.mjs).
// Three builds: dist (default, PUBLIC_MODE off, production gate), dist-public (PUBLIC_MODE=1), dist-staging (staging gate).
// Build them first: npm run build && npm run build:public && npm run build:staging (npm run test:e2e does this).
import { defineConfig, devices } from '@playwright/test';
import { MOCK_URL, resolveApiTarget } from './dev/api-target.mjs';

// Resolved once in the runner; the result goes to process.env, so workers re-read it without probing.
const api = await resolveApiTarget({ needDevEndpoints: true, quiet: !!process.env.TEST_WORKER_INDEX });
const real = api.target === 'real';

// E2E_PORT_DEFAULT / _PUBLIC / _STAGING move the three site servers, e.g. when an astro dev server already holds :4321.
const port = (name: string, fallback: number) => Number(process.env[`E2E_PORT_${name}`] ?? fallback);
export const PORTS = { mock: 8787, default: port('DEFAULT', 4321), public: port('PUBLIC', 4322), staging: port('STAGING', 4323) } as const;
// Never reuse a site server: an old one may proxy to the other API target.
const serve = (dir: string, port: number) => ({ command: `node dev/serve.mjs --dir ${dir} --port ${port} --api ${api.url}`, url: `http://127.0.0.1:${port}/`, reuseExistingServer: false, timeout: 30_000 });

export default defineConfig({
  testDir: 'tests',
  testMatch: ['e2e/**/*.spec.ts', 'a11y/**/*.spec.ts'],
  fullyParallel: false,
  workers: 1, // one shared API with mutable state
  retries: 0,
  reporter: [['list'], ['json', { outputFile: `test-results/e2e-${api.target}.json` }]],
  use: { baseURL: `http://127.0.0.1:${PORTS.default}`, trace: 'off', screenshot: 'only-on-failure' },
  ...(real ? { globalSetup: './tests/e2e/real/setup.ts', globalTeardown: './tests/e2e/real/teardown.ts' } : {}),
  webServer: [
    ...(real ? [] : [{ command: 'node dev/mock-api/server.mjs', url: `${MOCK_URL}/v1/health`, reuseExistingServer: !process.env.CI, timeout: 30_000 }]),
    serve('dist', PORTS.default),
    serve('dist-public', PORTS.public),
    serve('dist-staging', PORTS.staging),
  ],
  projects: [
    { name: 'desktop-chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1280, height: 800 } } },
    { name: 'mobile-chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }, grep: /@mobile/ },
  ],
});
