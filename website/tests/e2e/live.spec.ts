// Armory (§2.3.8) and realm status (§2.3.7) against the API chosen by API_TARGET (helpers.ts).
// Real: the armory reads the synthetic BBWTEST fixtures (tests/e2e/real/fixtures.sh) and the realm state comes from
// the real tables, so the forced-state tests (setRealm) run only against the mock.
import { expect, test } from '@playwright/test';
import { DEFAULT, FX, IS_REAL, PUBLIC, expectedBeacon, resetMock, setRealm } from './helpers.ts';

test.beforeEach(async ({ request }) => resetMock(request));

test('armory search → character → guild; hidden and GM characters never show @mobile', async ({ page }) => {
  await page.goto(DEFAULT + '/armory/');
  await page.getByLabel('Character or guild name').fill('th');
  await page.getByRole('button', { name: 'Search the Armory' }).click();
  await expect(page.locator('#armory-err')).toContainText('at least 3');
  await page.getByLabel('Character or guild name').fill('thor');
  await page.getByRole('button', { name: 'Search the Armory' }).click();
  await expect(page.getByTestId('armory-results').locator('tbody tr')).toHaveCount(1);
  await page.getByRole('link', { name: 'Thorgrim' }).click();
  await expect(page).toHaveURL(DEFAULT + '/armory/character/Thorgrim/');
  const ch = page.getByTestId('armory-character');
  await expect(ch).toContainText('Level 60 Dwarf Warrior');
  await expect(ch.locator('.q-5')).toHaveText(FX.legendary);
  await expect(ch).toContainText('Seen today');
  expect(await page.locator('meta[name="robots"]').getAttribute('content')).toContain('noindex');
  await ch.getByRole('link', { name: '<Ironhold Vanguard>' }).click();
  const roster = page.getByTestId('guild-roster');
  await expect(roster.locator('tbody tr')).toHaveCount(2);
  await expect(roster).not.toContainText('Secretalt'); // per-character hide
  await expect(roster).not.toContainText('Shadowmoss'); // account hidden
  await expect(roster).not.toContainText('Gamemaster'); // GM
});

test('character page opens the launcher (atherion:// deep link) with a get-the-launcher fallback @mobile', async ({ page }) => {
  for (const [base, fallback, label] of [[DEFAULT, '/connect/', 'How to connect'], [PUBLIC, '/download/', 'Download']] as const) {
    await page.goto(`${base}/armory/character/Thorgrim/`);
    const cta = page.getByTestId('armory-launcher');
    await expect(cta).toHaveText('View in 3D in the Atherion Launcher');
    await expect(cta).toHaveAttribute('href', 'atherion://armory/Thorgrim');
    await expect(cta).toHaveClass(/btn--primary/);
    const fb = page.getByTestId('armory-launcher-fallback');
    await expect(fb).toHaveAttribute('href', fallback);
    await expect(fb).toHaveText(label);
    expect((await page.request.get(base + fallback)).status()).toBe(200);
  }
});

test('hidden, GM and unknown characters all look the same: not found', async ({ page }) => {
  for (const name of ['Secretalt', 'Shadowmoss', 'Gamemaster', 'Nobodyhere']) {
    await page.goto(`${DEFAULT}/armory/character/${name}/`);
    await expect(page.getByTestId('armory-notfound')).toBeVisible();
  }
});

test('guild search', async ({ page }) => {
  await page.goto(DEFAULT + '/armory/?q=ember&type=guild');
  await expect(page.getByTestId('armory-results')).toContainText('Emberforge Tinkers');
});

if (IS_REAL) {
  test('status page shows the real realm state @mobile', async ({ page, request }) => {
    const want = await expectedBeacon(request);
    await page.goto(DEFAULT + '/status/');
    await expect(page.getByTestId('status-label')).toHaveText(want.label);
    await expect(page.getByTestId('status-hero')).toHaveAttribute('data-state', want.state);
    await expect(page.locator('nav [data-beacon]')).toHaveAttribute('data-state', want.state);
    if (want.players !== null) await expect(page.getByTestId('status-players')).toHaveText(String(want.players));
    await expect(page.locator('#hist-panel svg.strip rect')).toHaveCount(144);
  });
  test('Check now re-reads the real status', async ({ page, request }) => {
    await page.goto(DEFAULT + '/status/');
    await expect(page.getByTestId('status-label')).not.toHaveText(/Checking/);
    const [res] = await Promise.all([page.waitForResponse((r) => r.url().endsWith('/v1/realm/status')), page.getByRole('button', { name: 'Check now' }).click()]);
    expect(res.status()).toBe(200);
    await expect(page.getByTestId('status-label')).toHaveText((await expectedBeacon(request)).label);
  });
}

if (!IS_REAL) for (const [state, label] of [['online', 'Online'], ['login-only', 'Login server only'], ['offline', 'Offline'], ['down', 'Unknown']] as const) {
  test(`status page: ${state} → ${label} @mobile`, async ({ page, request }) => {
    await setRealm(request, state);
    await page.goto(DEFAULT + '/status/');
    await expect(page.getByTestId('status-label')).toHaveText(label);
    await expect(page.getByTestId('status-hero')).toHaveAttribute('data-state', state === 'down' ? 'unknown' : state);
    await expect(page.locator('nav [data-beacon]')).toHaveAttribute('data-state', state === 'down' ? 'unknown' : state);
    if (state === 'online') await expect(page.getByTestId('status-players')).toHaveText('2');
    if (state === 'down') await expect(page.locator('#hist-panel')).toContainText('unavailable');
    else await expect(page.locator('#hist-panel svg.strip rect')).toHaveCount(144);
  });
}

test('status history tabs switch with the keyboard', async ({ page }) => {
  await page.goto(DEFAULT + '/status/');
  await page.getByRole('tab', { name: 'Last 24 hours' }).focus();
  await page.keyboard.press('ArrowRight');
  await expect(page.getByRole('tab', { name: 'Last 7 days' })).toHaveAttribute('aria-selected', 'true');
  await expect(page.locator('#hist-panel svg.strip rect')).toHaveCount(168);
});

test('status recovers when the realm comes back', async ({ page, request }) => {
  test.skip(IS_REAL, 'mock-only: needs the /__mock/realm control');
  await setRealm(request, 'offline');
  await page.goto(DEFAULT + '/status/');
  await expect(page.getByTestId('status-label')).toHaveText('Offline');
  await setRealm(request, 'online');
  await page.getByRole('button', { name: 'Check now' }).click();
  await expect(page.getByTestId('status-label')).toHaveText('Online');
});
