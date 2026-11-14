// Direct tests of /shop/checkout/return/ (audit W7): the page opened straight by URL, not only as the end of a mock
// checkout. It only READS the payment (GET /shop/payments/{id}): never credits, never writes, shows nothing for a
// payment that is not the viewer's, and shows a clear error without a session or a payment id.
import { expect, test, type Page } from '@playwright/test';
import { api, balance, login, payWithMock, reset, SITE } from './helpers.ts';

test.beforeEach(async ({ request }) => reset(request));

const RETURN = `${SITE}/shop/checkout/return/`;

/** Record every request the page sends to the API while it runs. */
function watchApi(page: Page) {
  const calls: string[] = [];
  page.on('request', (r) => { if (r.url().includes('/api/v1/')) calls.push(`${r.method()} ${new URL(r.url()).pathname}`); });
  return calls;
}

test('opened directly with a paid payment id: receipt, state and new balance; only GET requests', async ({ page }) => {
  await login(page);
  const pid = await payWithMock(page, 'pack-25', 'Pay (success)');
  expect(pid).toMatch(/\S/);
  const before = await balance(page);
  await page.goto(SITE + '/shop/');                       // leave, then come back by URL alone
  const calls = watchApi(page);
  await page.goto(`${RETURN}?payment=${encodeURIComponent(pid)}`);
  await expect(page.getByTestId('payment-status')).toHaveAttribute('data-state', 'succeeded');
  await expect(page.getByTestId('payment-status')).toContainText('Payment received');
  await expect(page.getByRole('note')).toContainText('No real money was charged');
  await expect(page.getByTestId('receipt')).toContainText(pid);
  await expect(page.getByTestId('receipt')).toContainText('(test)');
  await expect(page.getByTestId('receipt')).toContainText(`${before} DP`); // "New balance"
  expect(calls.filter((c) => !c.startsWith('GET '))).toEqual([]);
  expect(calls).toContain(`GET /api/v1/shop/payments/${pid}`);
  for (let i = 0; i < 3; i++) await page.reload();          // reloading credits nothing
  await expect(page.getByTestId('payment-status')).toHaveAttribute('data-state', 'succeeded');
  expect(await balance(page)).toBe(before);
});

test('opened directly with a failed payment id: failure text, no new balance line', async ({ page }) => {
  await login(page);
  const pid = await payWithMock(page, 'pack-15', 'Fail');
  await page.goto(`${RETURN}?payment=${encodeURIComponent(pid)}`);
  await expect(page.getByTestId('payment-status')).toHaveAttribute('data-state', 'failed');
  await expect(page.getByTestId('payment-status')).toContainText('Nothing was charged');
  await expect(page.getByTestId('receipt')).not.toContainText('New balance');
  expect(await balance(page)).toBe(5000);
});

test('without a payment id, or with an unknown one: an error, no receipt', async ({ page }) => {
  await login(page);
  for (const q of ['', '?payment=', '?payment=bbp_does-not-exist', `?payment=${encodeURIComponent('../wallet')}`]) {
    await page.goto(RETURN + q);
    await expect(page.getByRole('alert'), q || '(no query)').toBeVisible();
    await expect(page.getByTestId('receipt')).toHaveCount(0);
  }
});

test('signed out: an error, no receipt, no payment data in the page', async ({ page, browser }) => {
  await login(page);
  const pid = await payWithMock(page, 'pack-15', 'Pay (success)');
  const anon = await browser.newPage();
  await anon.goto(`${RETURN}?payment=${encodeURIComponent(pid)}`);
  await expect(anon.getByRole('alert')).toBeVisible();
  await expect(anon.getByRole('alert')).toContainText('log in');
  await expect(anon.getByTestId('receipt')).toHaveCount(0);
  await expect(anon.getByTestId('payment-status')).toHaveCount(0);
  // the id is only in the page's own URL (the "Log in to buy" next= link), never in payment data
  expect(await anon.locator('.shop__main').innerText()).not.toContain(pid);
  await anon.close();
});

test("another account cannot read someone else's receipt", async ({ page }) => {
  await login(page);
  const pid = await payWithMock(page, 'pack-15', 'Pay (success)');
  await page.context().clearCookies();
  await login(page, 'BBADMIN');
  expect((await api(page, 'GET', `/shop/payments/${pid}`)).status).toBe(404);
  await page.goto(`${RETURN}?payment=${encodeURIComponent(pid)}`);
  await expect(page.getByRole('alert')).toBeVisible();
  await expect(page.getByTestId('receipt')).toHaveCount(0);
});

test('the return page is noindex and keeps the shop layout', async ({ page }) => {
  await login(page);
  await page.goto(RETURN);
  await expect(page.locator('h1')).toHaveText('Payment status');
  expect(await page.locator('meta[name="robots"]').getAttribute('content')).toContain('noindex');
});

test('launcher-style purchase: the receipt link opens in a browser with another login or none (signed r token), no wallet', async ({ page, browser }) => {
  // the launcher pays as one account while the browser that opens the return link may be signed in as another (owner
  // report 2026-11-14: "payment not found" after buying from the launcher)
  await login(page);
  const pid = await payWithMock(page, 'pack-25', 'Pay (success)');
  const link = page.url();
  expect(new URL(link).searchParams.get('r')).toMatch(/^[A-Za-z0-9_-]{22}$/);
  for (const who of ['BBADMIN', null] as const) {
    const ctx = await browser.newContext();
    const other = await ctx.newPage();
    if (who) await login(other, who);
    await other.goto(link);
    await expect(other.getByTestId('payment-status')).toHaveAttribute('data-state', 'succeeded');
    await expect(other.getByTestId('other-account')).toContainText(who ? 'another account' : 'not signed in here');
    await expect(other.getByTestId('receipt')).toContainText(pid);
    await expect(other.getByTestId('receipt')).not.toContainText('New balance');
    // without the token the payment stays invisible to the other login
    await other.goto(`${RETURN}?payment=${encodeURIComponent(pid)}`);
    await expect(other.getByRole('alert')).toBeVisible();
    await ctx.close();
  }
});
