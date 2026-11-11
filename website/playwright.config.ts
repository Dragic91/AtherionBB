// E2E against the built site served like production (dev/serve.mjs ≈ Caddy) and the mock API.
// Three builds: dist (default, PUBLIC_MODE off, production gate), dist-public (PUBLIC_MODE=1), dist-staging (staging gate).
// Build them first: npm run build && npm run build:public && npm run build:staging (npm run test:e2e does this).
import { defineConfig, devices } from '@playwright/test';

export const PORTS = { api: 8787, default: 4321, public: 4322, staging: 4323 } as const;
const serve = (dir: string, port: number) => ({ command: `node dev/serve.mjs --dir ${dir} --port ${port} --api http://127.0.0.1:${PORTS.api}`, url: `http://127.0.0.1:${port}/`, reuseExistingServer: !process.env.CI, timeout: 30_000 });

export default defineConfig({
  testDir: 'tests',
  testMatch: ['e2e/**/*.spec.ts', 'a11y/**/*.spec.ts'],
  fullyParallel: false,
  workers: 1, // one shared mock API with mutable state
  retries: 0,
  reporter: [['list'], ['json', { outputFile: 'test-results/e2e.json' }]],
  use: { baseURL: `http://127.0.0.1:${PORTS.default}`, trace: 'off', screenshot: 'only-on-failure' },
  webServer: [
    { command: 'node dev/mock-api/server.mjs', url: `http://127.0.0.1:${PORTS.api}/v1/health`, reuseExistingServer: !process.env.CI, timeout: 30_000 },
    serve('dist', PORTS.default),
    serve('dist-public', PORTS.public),
    serve('dist-staging', PORTS.staging),
  ],
  projects: [
    { name: 'desktop-chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1280, height: 800 } } },
    { name: 'mobile-chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }, grep: /@mobile/ },
  ],
});
