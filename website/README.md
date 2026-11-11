# Bronzebeard website

Static-first site for Bronzebeard (spec: `docs/systems/WEBSITE.md`). Astro (static output) + Svelte 5 islands,
TypeScript, no Node server in production. Content is files in `content/`; feature pages come only from proven
inventory rows (`../docs/feature-inventory.md`, proof gate §4.3).

> **Not public.** Until plan step P17.6 records the owner's decision, the site runs only on dev / private staging.
> `PUBLIC_MODE` is off by default, which removes Register and Download from the build.

## Requirements

Node ≥ 22.19 (tested on Node 26.13 / npm 11.20, Windows 11). Dependencies are pinned exactly (`.npmrc`: `save-exact`,
and `before=2026-10-28` so only versions at least two weeks old resolve).

## Commands

| Command | What it does |
|---|---|
| `npm ci` | install exactly what `package-lock.json` says |
| `npm run build` | tokens + contrast check (T-CONTRAST) → inventory loader + proof gate → content lint → `astro build` → `dist/` → postbuild (T-DIST client-file check, CSP hashes `dist/csp.caddy`, internal link check, size budgets, launcher news export `dist-feed/news.json`) |
| `npm run build:public` | same with `PUBLIC_MODE=1` → `dist-public/` |
| `npm run build:staging` | same with `BB_BUILD=staging` (unproven feature pages shown with a banner + noindex) → `dist-staging/` |
| `npm run build:all` | all three |
| `npm run mock-api` | mock API on `http://127.0.0.1:8787` (fake data, **no real password handling**) |
| `npm run serve -- --dir dist --port 4321` | serve a build like Caddy does: clean URLs, armory shell rewrites, `/api/*` → the API (`--api <url>|real|mock`, default `API_TARGET`), 404 status, CSP + security headers |
| `npm run dev` | `astro dev` (staging gate) with `/api` proxied to the API of `API_TARGET` (real bb-api when it answers; for the mock start `npm run mock-api` first) |
| `npm run mocks` | regenerate the three design mocks in `mocks/` |
| `npm run test:unit` | vitest: parser, proof gate, tokens/contrast, T-DIST, CSP/link helpers, content lint, news export, validation |
| `npm run test:e2e` | builds all three variants, then Playwright (Chromium; desktop + 390 px mobile) incl. axe-core checks, against `API_TARGET` (see below) |
| `npm run test:lighthouse` | Lighthouse (mobile) on 6 pages against `dist/` (+ `dist-public/` for Register), asserts ≥ 90 in all 4 categories |
| `npm test` | unit + e2e |

First run of the browser tests: `npx playwright install chromium`.

Build flags (environment): `PUBLIC_MODE=1`, `BB_BUILD=production|staging|dev` (default production), `BB_THEME=w1|w2|w3`
(default `w1` Forge-lit Hall), `BB_OUT_DIR`, `BB_SITE_URL`, `BB_REPO_ROOT` (where `docs/` lives, default `..`).

## Layout

```
design/            tokens.json (W3C tokens, 3 themes) + contrast.json (pairs + targets)
content/           features/ news/<yyyy>/ timeline/ pages/ data/site.yaml   (schemas: src/content.config.ts)
src/pages          every route of WEBSITE §2.2
src/components     Astro components (nav, footer, cards, beacon, proof block, MDX components, original SVG art)
src/islands        Svelte 5 islands (account flows, armory, status) + API client, captcha, validation
src/lib            pure logic: inventory parser, proof gate, feature map, tokens, news export, build checks
src/generated      build outputs (gitignored): inventory.json, gate.json, build-report.txt, contrast/budget reports
scripts/           build-tokens, copy-fonts, inventory, lint-content, postbuild, check-dist, build-mocks, run-env
dev/               mock-api/ (fake bb-api), serve.mjs (Caddy stand-in)
mocks/             W1/W2/W3 design mocks (open mocks/index.html)
tests/             unit/ e2e/ a11y/ lighthouse/
```

## Adding content

- **News:** `content/news/<yyyy>/<yyyy-mm-dd>-<slug>.mdx`. `launcher: true` (default) also exports it to the launcher feed.
- **Timeline:** `content/timeline/<yyyy-mm-dd>-<slug>.md`, text in front-matter `body`. Restoration items need a ticked
  `plan:` box in `docs/PLAN.md`; live items need `sources`.
- **Features:** `content/features/<slug>.mdx`, slug from the planned mapping (`src/lib/feature-map.ts`). The page appears
  in production only when every `inventory` ID is VERIFIED/AUTO-VERIFIED with an existing `docs/evidence/` file.
- Only `<Callout>`, `<Figure>`, `<FeatureLink>`, `<NewsLink>`, `<Stat>`, `<Spoiler>` are allowed in MDX; raw HTML fails the build.

## API target: real bb-api or mock

`dev/api-target.mjs` decides where `/api/*` goes for `astro dev`, `dev/serve.mjs` and Playwright:

| `API_TARGET` | API |
|---|---|
| `real` | the real bb-api (`server/api`) at `API_URL`, default `http://127.0.0.1:8095` (WSL, loopback) |
| `mock` | `dev/mock-api` on `http://127.0.0.1:8787` — offline dev, fake data |
| unset / `auto` | real when `GET /v1/health` answers (Playwright: and its dev endpoints answer), else mock |

E2E against the real API needs a bb-api with `[dev] endpoints = true` (`/__dev/outbox`, `/__mock/reset` = clear limiters)
and `web.origins` = `http://127.0.0.1:4321`, `:4322`, `:4323`. The global setup (`tests/e2e/real/setup.ts`) registers
disposable accounts `BBWTESTPLAYER`, `BBWTESTOLD`, `BBWTESTSUSP`, `BBWTESTSHY`, `BBWTESTGM` through the real flow (captcha
proof of work → register → dev outbox → verify-email); `tests/e2e/real/fixtures.sh` (run in WSL through `wsl.exe`) adds what
the API cannot make (GM flag, ban, rules version 0, hidden profile, synthetic characters/guilds in guid range 990000–990999,
guild ids 99000–99099, items 99000000+). The global teardown deletes every `BBWTEST*` account and those rows
(`KEEP_FIXTURES=1` keeps them; `fixtures.sh check` lists leftovers). Mock-only controls (`/__mock/realm`) are not used
against the real API: the status tests compare the page with `GET /v1/realm/status` instead.

```bash
API_TARGET=real API_URL=http://127.0.0.1:8095 npx playwright test   # real (dev-config bb-api)
API_TARGET=mock npx playwright test                                 # mock
```

## Mock API

`dev/mock-api/server.mjs` implements the website endpoints of WEBSITE §5.3 with fixtures from
`dev/mock-api/fixtures.mjs`. It never hashes, stores or logs a password: any password logs in to an existing account
unless it starts with `wrong`. Dev-only controls: `POST /__mock/reset`, `POST /__mock/realm {"state":"online|login-only|offline|down"}`,
`GET /__mock/outbox?to=<email>` (stands in for Mailpit). Fixture accounts: `BBPLAYER`, `OLDRULES` (outdated rules),
`SUSPENDED`, `SHYPLAYER` (armory hidden), `BBADMIN` (GM, never listed).
