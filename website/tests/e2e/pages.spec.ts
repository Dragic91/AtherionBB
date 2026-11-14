// Every route of WEBSITE §2.2 renders (default build, PUBLIC_MODE off), plus SEO/security files and error pages.
import { expect, test } from '@playwright/test';
import { DEFAULT, PUBLIC, expectedBeacon, resetMock, watchConsole } from './helpers.ts';

const DISCLAIMER = 'Bronzebeard is a non-commercial fan project. Not affiliated with or endorsed by Blizzard Entertainment or Project Ascension. All trademarks belong to their owners.';

export const HTML_ROUTES = [
  '/', '/features/', '/features/original-nine-classes/',
  '/features/talents-from-level-10/', '/features/leveling-unlocks/', '/features/experience-rates/', '/features/enchanting-altars/', '/features/heirlooms/', '/features/item-and-quest-scaling/', '/features/adjustable-difficulty/', '/features/hardcore-mode/', '/features/woodcutting-and-woodworking/',
  '/features/hide-custom-appearances/', '/features/no-solo-server-shortcuts/', '/features/eastern-kingdoms-and-kalimdor/', '/features/dungeons-and-raids/', '/features/battleground-maps/', '/features/outland-and-northrend/', '/features/pathing/',
  '/news/', '/news/2026/the-restoration-begins/', '/news/2026/how-to-connect/', '/news/2026/the-nine-classes-are-back/', '/news/2026/blood-bowl-and-raid-trials/', '/news/2026/warcraft-reborn-boots/', '/news/2026/shop-opens-in-test-mode/', '/news/2026/onyxia-attunement-returns/', '/news/2026/content-restoration-progress/', '/news/2026/pvp-additions-in-testing/', '/timeline/',
  '/classes/', '/classes/warrior/', '/classes/paladin/', '/classes/hunter/', '/classes/rogue/', '/classes/priest/', '/classes/shaman/', '/classes/mage/', '/classes/warlock/', '/classes/druid/', '/database/',
  '/connect/', '/status/', '/armory/', '/armory/character/Thorgrim/', '/armory/guild/Ironhold%20Vanguard/',
  '/account/verify/', '/account/login/', '/account/forgot/', '/account/reset/', '/rules/', '/faq/', '/discord/', '/bugs/', '/legal/', '/privacy/',
];
const SIGNED_IN_ROUTES = ['/account/', '/account/security/', '/account/sessions/', '/account/privacy/'];

test.beforeEach(async ({ request }) => resetMock(request));

for (const route of HTML_ROUTES) {
  test(`renders ${route} @mobile`, async ({ page }) => {
    const con = watchConsole(page);
    const res = await page.goto(DEFAULT + route);
    expect(res?.status()).toBe(200);
    await expect(page.locator('h1')).toHaveCount(1);
    await expect(page.locator('footer')).toContainText(DISCLAIMER);
    await expect(page).toHaveTitle(/Bronzebeard/);
    expect(await page.locator('html').getAttribute('lang')).toBe('en');
    await expect(page.locator('main#main')).toBeVisible();
    // no horizontal scroll (reflow, WCAG 1.4.10)
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
    con.expectClean();
  });
}

for (const route of SIGNED_IN_ROUTES) {
  test(`account shell ${route} sends anonymous visitors to log in`, async ({ page }) => {
    const res = await page.goto(DEFAULT + route);
    expect(res?.status()).toBe(200);
    await expect(page).toHaveURL(new RegExp(`/account/login/\\?next=${encodeURIComponent(route).replace(/%2F/g, '%2F')}`));
    await expect(page.locator('h1')).toHaveText('Log in');
  });
}

test('titles are unique across pages', async ({ page }) => {
  const titles = new Set<string>();
  for (const r of HTML_ROUTES.filter((r) => !r.startsWith('/armory/character') && !r.startsWith('/armory/guild'))) {
    await page.goto(DEFAULT + r);
    titles.add(await page.title());
  }
  expect(titles.size).toBe(HTML_ROUTES.length - 2);
});

test('404: unknown path → status 404 + sealed passage page with working search @mobile', async ({ page }) => {
  const res = await page.goto(`${DEFAULT}/no/such/passage/`);
  expect(res?.status()).toBe(404);
  await expect(page.locator('h1')).toHaveText('This passage is sealed');
  expect(await page.locator('meta[name="robots"]').getAttribute('content')).toContain('noindex');
  await page.getByLabel('Search features and news').fill('restoration');
  await page.getByRole('button', { name: 'Search' }).click();
  await expect(page.locator('[data-site-results] a').first()).toHaveText('The restoration begins');
});

test('500 and 503 pages exist for Caddy handle_errors', async ({ request }) => {
  expect(await (await request.get(`${DEFAULT}/500.html`)).text()).toContain('The forge went cold');
  expect(await (await request.get(`${DEFAULT}/503/`)).text()).toContain('closed for repairs');
});

test('non-slash URLs redirect to the trailing-slash URL', async ({ request }) => {
  const r = await request.get(`${DEFAULT}/news`, { maxRedirects: 0 });
  expect(r.status()).toBe(301);
  expect(r.headers().location).toBe('/news/');
});

test('sitemap.xml + sitemap-index.xml list only indexable routes', async ({ request }) => {
  const xml = await (await request.get(`${DEFAULT}/sitemap.xml`)).text();
  expect(xml).toContain('<loc>https://bronzebeard.example/</loc>');
  expect(xml).toContain('/news/2026/the-restoration-begins/');
  expect(xml).toContain('/account/login/');
  for (const bad of ['/account/register/', '/download/', '/account/security/', '/armory/character/', '/features/mystic-enchantments/']) expect(xml).not.toContain(bad);
  expect(xml).toContain('/features/original-nine-classes/');
  expect(xml).toContain('/classes/paladin/');
  expect(await (await request.get(`${DEFAULT}/sitemap-index.xml`)).text()).toContain('/sitemap.xml</loc>');
  const pub = await (await request.get(`${PUBLIC}/sitemap.xml`)).text();
  expect(pub).toContain('/download/');
  expect(pub).toContain('/account/register/');
});

test('robots.txt and security.txt', async ({ request }) => {
  const robots = await (await request.get(`${DEFAULT}/robots.txt`)).text();
  for (const d of ['/account/', '/armory/character/', '/armory/guild/', '/api/']) expect(robots).toContain(`Disallow: ${d}`);
  expect(robots).toContain('Sitemap: https://bronzebeard.example/sitemap-index.xml');
  const sec = await (await request.get(`${DEFAULT}/.well-known/security.txt`)).text();
  expect(sec).toMatch(/^Contact: mailto:/m);
  const exp = /^Expires: (.+)$/m.exec(sec)![1];
  expect(Date.parse(exp)).toBeGreaterThan(Date.now());
  expect(Date.parse(exp) - Date.now()).toBeLessThan(366 * 864e5);
});

test('RSS 2.0 and JSON Feed 1.1 carry the posts with full text', async ({ request }) => {
  const rss = await (await request.get(`${DEFAULT}/news/rss.xml`)).text();
  expect(rss).toContain('<rss version="2.0"');
  expect(rss).toContain('The restoration begins');
  expect(rss).toContain('content:encoded');
  const feed = await (await request.get(`${DEFAULT}/news/feed.json`)).json();
  expect(feed.version).toBe('https://jsonfeed.org/version/1.1');
  expect(feed.items.length).toBe(9);
  expect(feed.items[0].content_html).toContain('<p>');
  expect(feed.items.every((i: { content_html: string }) => !/<(Callout|Stat)/.test(i.content_html))).toBe(true);
});

test('security headers and a hash-only CSP are served; pages run without CSP violations', async ({ page, request }) => {
  const h = (await request.get(`${DEFAULT}/`)).headers();
  expect(h['content-security-policy']).toContain("script-src 'self' 'sha256-");
  expect(h['content-security-policy']).not.toContain('unsafe-inline');
  expect(h['x-content-type-options']).toBe('nosniff');
  const con = watchConsole(page);
  for (const r of ['/', '/status/', '/armory/character/Thorgrim/', '/account/login/', '/connect/', '/timeline/']) await page.goto(DEFAULT + r);
  expect(con.errors.filter((e) => /Content Security Policy/i.test(e))).toEqual([]);
});

test('home shows the honest proof counter and the live beacon', async ({ page, request }) => {
  const want = await expectedBeacon(request); // mock: online, 2 players; real: whatever the realm says
  await page.goto(DEFAULT + '/');
  await expect(page.getByTestId('proven-count')).toHaveText('17');
  await expect(page.locator('.proof-count')).toContainText('17 of 49 feature pages proven');
  await expect(page.locator('.hero [data-beacon]')).toHaveAttribute('data-state', want.state);
  await expect(page.locator('.hero [data-beacon-label]')).toHaveText(want.players === null ? want.label : `${want.label} · ${want.players} players`);
});

test('timeline shows all 22 live-era items, approximate ones marked, and filters work', async ({ page }) => {
  await page.goto(DEFAULT + '/timeline/');
  await expect(page.locator('[data-tl-era="live"] [data-tl-item]')).toHaveCount(22);
  await expect(page.locator('[data-tl-era="live"] .tl-item--approx')).toHaveCount(3);
  await expect(page.locator('[data-tl-era="restoration"] [data-tl-item]')).toHaveCount(3);
  await page.getByRole('button', { name: 'Restoration' }).click();
  await expect(page.locator('[data-tl-era="live"]')).toBeHidden();
  await expect(page.locator('[data-tl-era="restoration"]')).toBeVisible();
});
