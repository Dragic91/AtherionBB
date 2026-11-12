// P20 shop e2e (docs/systems/P20-shop-spec.md §15): the built site served like production against a REAL bb-api with
// the shop on and the MOCK payment provider (no real money), running on a disposable *_test schema with dev endpoints
// (/__mock/reset re-seeds the shop fixtures before every test). The shop is bb-api-only (payments, webhooks, ledger),
// so this suite has no website-mock variant. Start the API first, e.g. (WSL):
//   BB_API_CONFIG=<toml with [shop] enabled, [shop.payments] provider="mock", mock_ack="NO-REAL-MONEY",
//   [server] environment="dev", web_url/public_base_url = http://127.0.0.1:4331, db = bb_shop_test> bb-api seed-test && bb-api serve
// then: npx playwright test -c playwright.shop.config.ts   (builds: npm run build && npm run build:public && npm run build:private)
// Env: SHOP_API (default http://127.0.0.1:8797), SHOP_PORT_DEFAULT/PUBLIC/PRIVATE (4331/4332/4333), SHOP_TEST_DB.
import { defineConfig, devices } from '@playwright/test';

const api = process.env.SHOP_API ?? 'http://127.0.0.1:8797';
const port = (n: string, d: number) => Number(process.env[`SHOP_PORT_${n}`] ?? d);
const serve = (dir: string, p: number) => ({ command: `node dev/serve.mjs --dir ${dir} --port ${p} --api ${api}`, url: `http://127.0.0.1:${p}/`, reuseExistingServer: true, timeout: 30_000 });

export default defineConfig({
  testDir: 'tests/shop',
  testMatch: ['**/*.spec.ts'],
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 60_000,
  reporter: [['list'], ['json', { outputFile: 'test-results/e2e-shop.json' }]],
  use: { baseURL: `http://127.0.0.1:${port('DEFAULT', 4331)}`, trace: 'off', screenshot: 'only-on-failure' },
  webServer: [serve('dist', port('DEFAULT', 4331)), serve('dist-public', port('PUBLIC', 4332)), serve('dist-private', port('PRIVATE', 4333))],
  projects: [
    { name: 'desktop-chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1280, height: 800 } }, grepInvert: /@mobile-only/ },
    { name: 'mobile-chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }, grep: /@mobile/ },
  ],
});
