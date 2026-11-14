// P20.17 vote points on the points page (spec §5.3): "No vote sites yet" while every site is disabled (the default),
// nothing for visitors; with a site enabled by staff: Vote opens the site with a signed token, VP arrive only after the
// fake site's HMAC postback, then the cooldown timer shows and the button is disabled. axe 0 violations in both states.
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { createHmac } from 'node:crypto';
import { API, api, login, reset, SITE } from './helpers.ts';

test.beforeEach(async ({ request }) => reset(request));

const SECRET = 'fake-site-shared-secret-0123456789';

async function axe(page: Page) {
  // page.reload() restores the scroll position (near the Vote section), which leaves the point-pack buttons under the sticky
  // site header, and axe's target-size counts covered targets. Check the page from the top, like the a11y suite.
  await page.evaluate(() => window.scrollTo(0, 0));
  const r = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']).analyze();
  expect(r.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([]);
}

test('vote section: no sites yet while all are disabled; hidden for visitors @mobile', async ({ page }) => {
  await page.goto(`${SITE}/shop/points/`);
  await expect(page.getByTestId('packs')).toBeVisible();
  await expect(page.getByTestId('vote')).toHaveCount(0);
  await login(page);
  await page.goto(`${SITE}/shop/points/`);
  await expect(page.getByTestId('vote-none')).toHaveText('No vote sites yet.');
  await expect(page.getByTestId('vote-vp')).toContainText('VP');
  await axe(page);
});

test('vote: start opens the site, VP only after the verified postback, then the cooldown timer', async ({ page, request }) => {
  await login(page, 'BBADMIN');
  const c = await api(page, 'POST', '/shop/admin/vote/sites', { id: 'fake', name: 'Fake Top List', urlTemplate: 'https://vote.example/bb?u={token}', vpReward: 5, cooldownHours: 12, secret: SECRET });
  expect(c.status).toBe(201);
  expect((await api(page, 'PATCH', '/shop/admin/vote/sites/fake', { enabled: true })).status).toBe(200);
  await page.context().clearCookies();

  await login(page);
  await page.goto(`${SITE}/shop/points/`);
  const vp0 = Number((await page.getByTestId('vote-vp').innerText()).replace(/\D/g, ''));
  await page.context().route('https://vote.example/**', (r) => r.fulfill({ status: 200, contentType: 'text/html', body: '<title>Fake vote</title><p>Thanks</p>' }));
  const [popup] = await Promise.all([page.waitForEvent('popup'), page.getByRole('button', { name: 'Vote on Fake Top List' }).click()]);
  const token = new URL(popup.url()).searchParams.get('u') ?? '';
  expect(token).toMatch(/^v1\./);
  await popup.close();
  await expect(page.getByTestId('vote').getByRole('status')).toContainText('Points arrive when the site confirms your vote');

  // forged postback: nothing
  const ts = Math.floor(Date.now() / 1000);
  const bad = await request.get(`${API}/v1/shop/vote/callback/fake?token=${token}&ts=${ts}&sig=${'0'.repeat(64)}`);
  expect(bad.status()).toBe(400);
  await page.getByRole('button', { name: 'Refresh' }).click();
  await expect(page.getByTestId('vote-vp')).toHaveText(`${vp0} VP`);

  // the fake site's signed postback
  const sig = createHmac('sha256', SECRET).update(`fake\n${token}\n${ts}`).digest('hex');
  const ok = await request.get(`${API}/v1/shop/vote/callback/fake?token=${token}&ts=${ts}&sig=${sig}`);
  expect(ok.status()).toBe(200);
  expect((await ok.json()).credited).toBe(true);
  expect((await (await request.get(`${API}/v1/shop/vote/callback/fake?token=${token}&ts=${ts}&sig=${sig}`)).json()).credited).toBe(false);

  await page.reload();
  await expect(page.getByTestId('vote-vp')).toHaveText(`${vp0 + 5} VP`);
  await expect(page.getByTestId('vote-cooldown')).toContainText(/Vote again in 1[01] h/);
  await expect(page.getByRole('button', { name: 'Vote on Fake Top List' })).toBeDisabled();
  await axe(page);
});
