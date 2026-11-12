// P20 payments on the website with the MOCK provider (spec §9): every outcome of the TEST checkout page (success, fail,
// cancel, pending → success, refund, chargeback), TEST labels, the return page that only shows status, idempotent
// credit, and the PUBLIC_MODE build that never offers mock payments.
import { expect, test } from '@playwright/test';
import { api, balance, login, payWithMock, PUBLIC, reset, SITE } from './helpers.ts';

test.beforeEach(async ({ request }) => reset(request));

test('points page: TEST banner, packs with the live bonus tiers, free amount', async ({ page }) => {
  await login(page);
  await page.goto(`${SITE}/shop/points/`);
  await expect(page.getByTestId('test-banner')).toContainText('No real money is charged');
  await expect(page.getByTestId('packs').locator('[data-sku]')).toHaveCount(7);
  await expect(page.locator('[data-sku="pack-50"]')).toContainText('50 DP + 10 bonus');
  await expect(page.locator('[data-sku="pack-50"]')).toContainText('$50.00');
  await page.getByLabel('Your amount (USD)').fill('30');
  await expect(page.getByRole('button', { name: 'Buy 35 DP' })).toBeVisible();
});

test('mock success credits once; the receipt shows it; reloading the return page changes nothing', async ({ page }) => {
  await login(page);
  const pid = await payWithMock(page, 'pack-50', 'Pay (success)');
  await expect(page.getByTestId('payment-status')).toHaveAttribute('data-state', 'succeeded');
  await expect(page.getByTestId('payment-status')).toContainText('60 Donation Points were added');
  await expect(page.getByTestId('receipt')).toContainText('$50.00 (test)');
  await page.reload();
  await expect(page.getByTestId('payment-status')).toHaveAttribute('data-state', 'succeeded');
  expect(await balance(page)).toBe(5060);
  await page.goto(`${SITE}/shop/orders/?tab=payments`);
  await expect(page.getByTestId('payments')).toContainText('Test');
  await page.getByRole('tab', { name: 'Points history' }).click();
  await expect(page.getByTestId('ledger')).toContainText('Pack bonus');
  expect((await api(page, 'GET', `/shop/payments/${pid}`)).status).toBe(200);
});

for (const [action, state, text] of [['Fail', 'failed', 'The payment failed'], ['Cancel', 'cancelled', 'The payment was cancelled']] as const) {
  test(`mock ${action.toLowerCase()} credits nothing`, async ({ page }) => {
    await login(page);
    await payWithMock(page, 'pack-15', action);
    await expect(page.getByTestId('payment-status')).toHaveAttribute('data-state', state);
    await expect(page.getByTestId('payment-status')).toContainText(text);
    expect(await balance(page)).toBe(5000);
  });
}

test('mock pending, then success; refund and chargeback from the test receipt reverse the credit', async ({ page }) => {
  await login(page);
  await payWithMock(page, 'pack-100', 'Leave pending');
  await expect(page.locator('[data-state="pending"]')).toBeVisible();
  const mockUrl = page.url();
  expect(await balance(page)).toBe(5000);
  await page.getByRole('button', { name: 'Pay (success)' }).click();
  await page.waitForURL(/checkout\/return/);
  await expect(page.getByTestId('payment-status')).toHaveAttribute('data-state', 'succeeded');
  expect(await balance(page)).toBe(5125);
  // refund (admin/dev receipt action) → refunded webhook → −125 DP
  await page.goto(mockUrl);
  await page.getByRole('button', { name: 'Refund' }).click();
  await expect(page.locator('[data-state="refunded"]')).toBeVisible();
  expect(await balance(page)).toBe(5000);
  // a second payment, spent, then charged back: negative balance and a locked wallet
  await payWithMock(page, 'pack-15', 'Pay (success)');
  const pay2 = page.url();
  await api(page, 'POST', '/shop/orders', { lines: [{ sku: 'bt-321' }, { sku: 'v-400047' }], idemKey: crypto.randomUUID() });
  expect(await balance(page)).toBe(18);
  const pid = new URL(pay2).searchParams.get('payment');
  await page.goto(pay2);
  const link = page.getByRole('link', { name: 'All payments' });
  await expect(link).toBeVisible();
  // the chargeback button lives on the provider's (mock) page of that payment
  const sessions = await api<{ items: Array<{ id: string }> }>(page, 'GET', '/shop/payments');
  expect(sessions.body.items[0].id).toBe(pid);
  await page.goto(`${SITE}/shop/points/`);
  await page.context().clearCookies();
  await login(page, 'BBADMIN');
  const cb = await api<{ to: string }>(page, 'POST', `/shop/admin/payments/${pid}/chargeback`, { reason: 'bank dispute (test)' });
  expect(cb.body.to).toBe('charged_back');
  await page.context().clearCookies();
  await login(page);
  await page.goto(`${SITE}/shop/`);
  await expect(page.getByTestId('balance')).toContainText('Locked');
  const refused = await api<{ error: { code: string } }>(page, 'POST', '/shop/orders', { lines: [{ sku: 'bt-25' }], idemKey: crypto.randomUUID() });
  expect(refused.body.error.code).toBe('wallet_locked');
});

test('a PUBLIC_MODE build never offers mock payments', async ({ page }) => {
  await login(page, 'BBPLAYER', PUBLIC);
  await page.goto(`${PUBLIC}/shop/points/`);
  await expect(page.getByTestId('payments-unavailable')).toHaveText('Payments are not available.');
  await expect(page.locator('[data-sku="pack-15"] button')).toBeDisabled();
});
