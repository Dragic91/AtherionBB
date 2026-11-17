// P20 shop flows on the website against the real bb-api (spec §13.3/§13.5): catalog, filters/sort/search with
// suggestions, compare, product page, wishlist + sale alert, cart with character picker, quick buy + Undo, gift with
// message, double submit, insufficient balance, CSRF, rate limit, refund request + re-send, orders/ledger, admin,
// mobile layout.
import { expect, test } from '@playwright/test';
import { api, balance, login, reset, sql, SITE, watchConsole } from './helpers.ts';

test.beforeEach(async ({ request }) => reset(request));

test('home: featured rotation, live sales with end times, categories; anonymous visitors are asked to log in', async ({ page }) => {
  const con = watchConsole(page);
  await page.goto(`${SITE}/shop/`);
  await expect(page.getByTestId('featured')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'On sale now' })).toBeVisible();
  await expect(page.getByTestId('product-card').filter({ hasText: 'Astral Authority' }).first()).toContainText(/Ends in \d+ d/);
  await expect(page.getByRole('link', { name: /Mounts\s*10 offers/ })).toBeVisible();
  await expect(page.getByTestId('shopbar').getByRole('link', { name: 'Log in to buy' })).toBeVisible();
  await expect(page.getByTestId('shopbar')).toContainText('Test mode');
  // no price is baked into the HTML: the static shell has no DP numbers
  const html = await (await page.request.get(`${SITE}/shop/`)).text();
  expect(html.slice(html.indexOf('<body'))).not.toMatch(/1,?200|Astral Authority/); // the head's og:image:width is 1200
  con.clean([/status of 401/]); // anonymous GET /auth/session answers 401 by design
});

test('browse: category, filters, sort, search suggestions and compare', async ({ page }) => {
  await login(page);
  await page.goto(`${SITE}/shop/browse/`);
  await expect(page.getByTestId('product-card')).toHaveCount(24);
  await page.locator('.catlist').getByRole('link', { name: /^Appearances/ }).click();
  await expect(page.locator('.results-meta')).toContainText('Appearances · 9 offers');
  await expect(page).toHaveURL(/cat=appearances/);
  await page.getByLabel('On sale').check();
  await expect(page.locator('.results-meta')).toContainText('9 offers');
  await page.getByLabel('Sort by').selectOption('price_asc');
  // the list re-renders after the sort change: poll until it is sorted (reading once raced the re-render)
  const prices = async () => (await page.locator('.pcard__price .coin:not(.coin--strike) .coin__n').allTextContents()).map((p) => Number(p.replace(/,/g, '')));
  await expect.poll(async () => { const n = await prices(); return n.length === 9 && n.every((v, i) => i === 0 || n[i - 1] <= v); }).toBe(true);
  await page.getByRole('button', { name: 'Clear filters' }).first().click();
  await page.getByLabel('Not owned yet').check();
  await expect(page.locator('.results-meta')).toContainText('40 offers');
  // search with suggestions (combobox, keyboard)
  const q = page.getByRole('combobox', { name: 'Search the shop' });
  await q.fill('bou');
  await expect(page.getByRole('option', { name: /Bound Blizzard/ })).toBeVisible();
  await q.press('ArrowDown');
  await q.press('Enter');
  await expect(page).toHaveURL(/\/shop\/item\/\?sku=v-199667/);
  await expect(page.getByTestId('offer-detail')).toContainText('Weekend deal ends in');
  // compare two offers
  await page.goto(`${SITE}/shop/browse/?cat=mounts`);
  await page.getByTestId('product-card').nth(0).getByLabel('Compare').check();
  await page.getByTestId('product-card').nth(1).getByLabel('Compare').check();
  await page.getByRole('button', { name: 'Compare', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'Compare' })).toContainText('Account-wide');
});

test('wishlist with sale alerts, owned flags and a bundle priced for what you own', async ({ page }) => {
  await login(page);
  await page.goto(`${SITE}/shop/browse/?cat=weapons`);
  const card = page.getByTestId('product-card').filter({ hasText: 'Astral Authority' });
  await card.getByRole('button', { name: /Add Astral Authority to your wishlist/ }).click();
  await expect(card.getByRole('button', { name: /Remove Astral Authority from your wishlist/ })).toHaveAttribute('aria-pressed', 'true');
  await page.goto(`${SITE}/shop/wishlist/`);
  await expect(page.getByTestId('wishlist')).toContainText('Astral Authority');
  await expect(page.locator('.results-meta')).toContainText('1 on sale now');
  await page.goto(`${SITE}/shop/orders/?tab=notices`);
  await expect(page.locator('#shop-tab')).toContainText('On sale: Astral Authority');
  await page.goto(`${SITE}/shop/item/?sku=b-original-9`);
  await expect(page.getByTestId('offer-detail')).toContainText('You already own 1 of 4 items');
  await expect(page.locator('.lines .owned')).toHaveText("Rikki's Pith Helmet");
  await page.goto(`${SITE}/shop/item/?sku=v-176142`);
  await expect(page.getByText('In your collection')).toBeVisible();
  // atherion:// deep link: the launcher opens the same offer
  await expect(page.getByTestId('shop-launcher')).toHaveAttribute('href', 'atherion://shop/v-176142');
});

test('quick buy with one confirmation, then Undo returns the points', async ({ page }) => {
  await login(page);
  await page.goto(`${SITE}/shop/item/?sku=v-99484`);
  await page.getByRole('button', { name: 'Buy now' }).click();
  const dlg = page.getByRole('dialog');
  await expect(dlg).toContainText('Balance after');
  await dlg.getByRole('button', { name: 'Confirm purchase' }).click();
  await expect(dlg).toContainText('Thank you!');
  expect(await balance(page)).toBe(3800);
  await dlg.getByRole('button', { name: 'Undo' }).click();
  await expect(dlg).toContainText('Order cancelled');
  expect(await balance(page)).toBe(5000);
});

test('cart: character picker for a service, gift rules, total and order', async ({ page }) => {
  await login(page);
  for (const sku of ['svc-rename', 'bt-25']) {
    await page.goto(`${SITE}/shop/item/?sku=${sku}`);
    await page.getByTestId('offer-detail').getByRole('button', { name: 'Add to cart' }).click();
  }
  await page.goto(`${SITE}/shop/cart/`);
  await expect(page.getByTestId('cart-lines').locator('li')).toHaveCount(2);
  await expect(page.getByTestId('cart-total')).toContainText('1,250');
  await expect(page.getByLabel(/Send this order as a gift/)).toBeDisabled();
  await page.getByRole('button', { name: 'Complete order' }).click();
  await expect(page.getByRole('alert')).toContainText('Pick the character');
  await page.getByLabel('Character for the service').selectOption('102') // Elyndra;
  await page.getByRole('button', { name: 'Complete order' }).click();
  await expect(page.getByTestId('order-done')).toContainText('Thank you');
  expect(await balance(page)).toBe(3750);
  await expect(page.getByTestId('cart-link')).toHaveAccessibleName('Cart, 0 items');
});

test('gift with a message by character name; own characters are refused', async ({ page }) => {
  await login(page);
  await page.goto(`${SITE}/shop/item/?sku=v-23713`);
  await page.getByRole('button', { name: 'Send as a gift' }).click();
  const dlg = page.getByRole('dialog');
  await dlg.getByLabel(/Recipient/).fill('Elyndra');
  await dlg.getByRole('button', { name: 'Send gift' }).click();
  await expect(dlg.getByRole('alert')).toContainText('own account');
  await dlg.getByLabel(/Recipient/).fill('Kaltrok');
  await dlg.getByLabel(/Message/).fill('For the road, friend');
  await dlg.getByRole('button', { name: 'Send gift' }).click();
  await expect(dlg).toContainText('Kaltrok receives it in game with your message');
  await page.context().clearCookies();
  await login(page, 'OLDRULES');
  await page.goto(`${SITE}/shop/orders/?tab=gifts`);
  await expect(page.locator('#shop-tab')).toContainText('Hippogryph Hatchling');
  await expect(page.locator('#shop-tab')).toContainText('For the road, friend');
});

test('double submit makes one order; insufficient balance is explained; CSRF and rate limits hold', async ({ page }) => {
  await login(page);
  await page.goto(`${SITE}/shop/item/?sku=bt-321`);
  await page.getByTestId('offer-detail').getByRole('button', { name: 'Add to cart' }).click();
  await page.goto(`${SITE}/shop/cart/`);
  const btn = page.getByRole('button', { name: 'Complete order' });
  await expect(btn).toBeEnabled(); // the cart is priced
  // two clicks at once; whichever lands first places the order and the other must not make a second one (the button
  // is then busy / gone, so neither click may wait for it: the assertions below decide)
  await Promise.all([btn.click({ timeout: 5_000 }).catch(() => {}), btn.click({ force: true, timeout: 5_000 }).catch(() => {})]);
  await expect(page.getByTestId('order-done')).toBeVisible();
  const orders = await api<{ items: unknown[] }>(page, 'GET', '/shop/orders');
  expect(orders.body.items).toHaveLength(1);
  // 2,000 DP left: a 2,500 DP offer cannot be completed
  await page.goto(`${SITE}/shop/item/?sku=v-499391`);
  await expect(page.getByText(/not enough Donation Points/)).toBeVisible();
  await page.getByTestId('offer-detail').getByRole('button', { name: 'Add to cart' }).click();
  await page.goto(`${SITE}/shop/cart/`);
  await expect(page.getByRole('button', { name: 'Complete order' })).toBeDisabled();
  await expect(page.getByRole('link', { name: 'Get 500 more DP' })).toBeVisible();
  // CSRF: a cookie session without the token is refused
  const forged = await page.evaluate(async () => (await fetch('/api/v1/shop/orders', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ lines: [{ sku: 'bt-25' }], idemKey: crypto.randomUUID() }) })).status);
  expect(forged).toBe(403);
  // rate limit: 30 suggestions per minute per IP
  const codes: number[] = [];
  for (let i = 0; i < 31; i++) codes.push((await page.request.get(`${SITE}/api/v1/shop/search/suggest?q=mo`)).status());
  expect(codes.slice(0, 30).every((c) => c === 200)).toBe(true);
  expect(codes[30]).toBe(429);
});

test('orders: live delivery state, refund request and re-send of failed items; ledger', async ({ page }) => {
  await login(page);
  const o = await api<{ id: string }>(page, 'POST', '/shop/orders', { lines: [{ sku: 'v-99484' }, { sku: 'bt-25' }], idemKey: crypto.randomUUID() });
  expect(o.status).toBe(201);
  await page.goto(`${SITE}/shop/orders/`);
  await expect(page.getByTestId('orders')).toContainText('Paid, waiting for delivery');
  // the worldserver delivers line 1 and fails line 2
  sql(`UPDATE shop_order SET state='partially_delivered', delivered_at=UTC_TIMESTAMP() WHERE id='${o.body.id}';
       UPDATE shop_order_line SET state='delivered', delivered_at=UTC_TIMESTAMP() WHERE order_id='${o.body.id}' AND line_no=1;
       UPDATE shop_order_line SET state='failed' WHERE order_id='${o.body.id}' AND line_no=2;`);
  await expect(page.getByTestId('orders')).toContainText('Partly delivered', { timeout: 15_000 });
  await page.getByRole('button', { name: 'Re-send failed items' }).click();
  await expect(page.getByTestId('orders')).toContainText('Paid, waiting for delivery');
  sql(`UPDATE shop_order SET state='delivered' WHERE id='${o.body.id}'; UPDATE shop_order_line SET state='delivered' WHERE order_id='${o.body.id}';`);
  await page.reload();
  await page.getByRole('button', { name: 'Request a refund' }).click();
  const dlg = page.getByRole('dialog', { name: 'Request a refund' });
  await dlg.getByLabel('Why?').fill('Bought the wrong mount');
  await dlg.getByRole('button', { name: 'Send request' }).click();
  await expect(page.getByTestId('orders')).toContainText('Refund requested');
  await page.getByRole('tab', { name: 'Points history' }).click();
  await expect(page.getByTestId('ledger')).toContainText('Purchase');
  await expect(page.getByTestId('ledger')).toContainText('-1450 DP');
});

test('admin: staff see integrity and decide refunds; players are refused', async ({ page }) => {
  await login(page);
  await page.goto(`${SITE}/shop/admin/`);
  await expect(page.getByText('This page is for Game Masters only.')).toBeVisible();
  await page.context().clearCookies();
  await login(page, 'BBADMIN');
  await page.goto(`${SITE}/shop/admin/`);
  await expect(page.getByTestId('integrity')).toContainText('Ledger and wallets agree');
  await page.getByRole('tab', { name: 'Wallets' }).click();
  await page.getByLabel('Account name, id or character').fill('BBPLAYER');
  await page.getByRole('button', { name: 'Look up' }).click();
  await expect(page.locator('.pbuy')).toContainText('5000 DP');
  await page.getByLabel(/Reason for the audit log/).fill('event winner');
  await page.getByLabel(/Grant DP/).fill('100');
  await page.getByRole('button', { name: 'Apply' }).click();
  await expect(page.locator('.pbuy')).toContainText('5100 DP');
});

test('mobile: bottom balance bar, filter drawer, cards in one column @mobile @mobile-only', async ({ page }) => {
  await login(page);
  await page.goto(`${SITE}/shop/browse/`);
  await expect(page.locator('.mbar')).toBeVisible();
  await expect(page.locator('.mbar')).toContainText('5,000');
  await expect(page.locator('#shop-filters')).toBeHidden();
  await page.getByRole('button', { name: 'Filters' }).click();
  await expect(page.locator('#shop-filters')).toBeVisible();
  await page.getByRole('button', { name: 'Close filters' }).click();
  const box = await page.getByTestId('product-card').first().boundingBox();
  expect(box!.width).toBeGreaterThan(300);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
  expect(overflow).toBe(false);
});
