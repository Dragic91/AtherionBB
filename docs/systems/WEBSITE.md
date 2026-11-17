# WEBSITE — Bronzebeard public website specification (P18.1)

Status: **spec, nothing built.** Written 2026-11-11 for plan step P18.1. Every behaviour below is a requirement for
P18.2–P18.5; each milestone in §8 names the tests that prove it. Anything not yet proven is marked `UNVERIFIED:`.

Inputs: GOAL.md §6 (owner request), PLAN.md P17/P18, `docs/systems/LAUNCHER.md` (cited as "LAUNCHER §n"), DECISIONS.md
(D-009..D-022), `docs/feature-inventory.md`, `refs/bronzebeard-live/*.md`, CLAUDE.md.

Style reference: grimfallwow.com, observed 2026-11-11 (React/Vite SPA; dark base, gold accents, cream/parchment text,
green "online" states, clean sans-serif; Home, a 45-page features catalog, 20 news posts, a timeline, sitemap.xml). It is
a **mood reference only**. We copy no asset, text, layout file, class name, logo or image from it. Their stylesheet was
read once for spacing and breakpoint habits (breakpoints near 480/600/768/850/960 px, 4–6 px radii, a 1600 px wide cap);
our numbers in §3 are our own.

> **Gate before anything is public: P17.6.** The owner's decision about operating publicly is not recorded yet. Until it
> is, the website runs only on dev and on a private staging host (tailnet or basic auth). Nothing in this spec makes a
> public deployment happen by itself. Pages that only make sense in public (Register, Download) ship behind the
> `PUBLIC_MODE` build flag, which is off until P17.6 says otherwise.

---

## 1. Goals, audiences, non-goals, hard rules

### 1.1 Goals
| # | Goal | Proven in |
|---|---|---|
| W1 | A fast, original, branded site for Bronzebeard, recognisably the same family as our launcher. | P18.2 owner pick, P18.5 Lighthouse |
| W2 | Every feature page describes something **proven** on our server (inventory row `VERIFIED`/`AUTO-VERIFIED` with evidence). | P18.4 T-GATE |
| W3 | A player can go from "never heard of it" to "logged in on the realm" using only the site and our launcher. | P18.5 E2E-W1 |
| W4 | Account self-service (register, verify, login, reset, change password, sessions, launcher devices) on **one** API shared with the launcher. | P18.3 e2e |
| W5 | Honest live data: realm status, players online, uptime, armory. | P18.3 T-STATUS, T-ARMORY |
| W6 | Secure by default: TLS, CSP, rate limits, CSRF protection, captcha, no third-party trackers. | P18.5 scans |
| W7 | Content is files in git (Markdown/MDX). One `git push` + deploy ships news; the launcher's news feed is generated from the same files. | P18.4 T-NEWSFEED |

### 1.2 Audiences
| Audience | Needs | Main pages |
|---|---|---|
| Former live players (Bronzebeard closed 2026-09-04) | "Is it really Bronzebeard? What works?" | Home, Features, Timeline, Status |
| New players | what it is, how to start, rules | Home, Features, Download, How to connect, FAQ, Rules |
| Active players | news, status, armory, account | News, Status, Armory, Account |
| The owner / staff | publish news, see that content is in sync with proof | content files, build reports |

### 1.3 Non-goals (v1)
- ~~No store, donations, shop or vote rewards. No paid anything.~~ **Superseded by P20 (owner, 2026-11-12):** the shop at `/shop/*` (catalog, Donation Points, cart, gifts, orders) is specified in `docs/systems/P20-shop-spec.md` (§13.3 website). Payments run only against the MOCK provider (clearly labelled TEST, refused by bb-api in a production config, and a `PUBLIC_MODE` build never follows a mock checkout: OWNER-DECISIONS P20-O1/O3). Nothing here makes the shop or a payment page public (P17.6).
- No forum, no comments, no own bug tracker (Bug report links out, §2.3), no wiki/database (no item/spell DB browser).
- No talent calculator, no 3D model viewer, no item icons (icons are client art, see 1.4).
- No CMS or admin web UI: content is files in git. No server-side rendering runtime in production (static + one API).
- No client-side analytics, no ads, no social embeds (Discord/YouTube/X widgets), no Google Fonts CDN.
- No light theme in v1 (§3.9).

### 1.4 Hard rules
1. **Never serve client files publicly (D-010/D-011).** The website host serves only `website/dist` and proxies `/api/*`.
   It never serves, proxies or links to the update feed's `objects/`, `releases/` or any client file (MPQ, DBC, exe, DLL,
   maps). The feed stays on its own private host (LAUNCHER §5). A CI check fails the build if `dist/` contains a file
   with a client extension (`.mpq .dbc .exe .dll .m2 .blp .wmo .adt .wdt .map .vmtree .vmtile .mmap .mmtile`) other
   than our own signed launcher installer, which is fetched from the launcher release store, not from `dist/`.
2. **No third-party brand art.** No Blizzard, Warcraft, World of Warcraft, Project Ascension or Conquest of AzerothCore
   logos, icons, fonts, screenshots of their websites, textures, item/spell icons, class crests, faction crests, maps or
   login-screen art. Wordmark = "BRONZEBEARD" + "Warcraft Reborn" set in our own type (same rule as LAUNCHER §7).
   In-game screenshots are a separate owner decision (P17.6); until then feature pages use our original illustrations
   and the screenshot slot shows a placeholder.
3. **No copied text.** Feature, timeline and news text is written by us from `refs/bronzebeard-live/` research
   (paraphrased, sources cited in the content file's front-matter, not on the page unless useful).
4. **Never suggest a client source.** Download/Connect pages say the launcher adopts a compatible 3.3.5a client (build
   12340) the player already has. They never link to, name or describe a client download, mirror or torrent
   (CLAUDE.md §1). Final wording is the owner's (P17.6).
5. **Disclaimer on every page footer:** "Bronzebeard is a non-commercial fan project. Not affiliated with or endorsed by
   Blizzard Entertainment or Project Ascension. All trademarks belong to their owners." The use of "Warcraft" in the realm
   name is a trademark question for P17.6 (UNVERIFIED: whether it may be used publicly).
6. **Passwords never leave the API in any form.** The website never hashes, stores or logs a password; SRP6 salt +
   verifier are computed server-side only (§5.4).

---

## 2. Information architecture

### 2.1 Primary navigation
`[wordmark]  Features · News · Timeline · Armory · Status ●  ·····  [How to play ▾]  [Account ▾ | Log in]  [Download]`
- "How to play ▾" = Download, How to connect, Rules, FAQ, Discord, Bug report.
- The status beacon (● green/amber/grey + players online) sits in the nav on desktop; a full-width strip on mobile.
- Footer: all pages grouped (Game · Community · Account · Legal), disclaimer, build version + date, RSS link.

### 2.2 Sitemap
Render modes: **S** = static HTML at build; **S+i** = static shell + Svelte island fetching the API; **C** = static
shell, content only after the API answers (auth or live data). Indexable = in `sitemap.xml` and no `noindex`.

| Route | Page | Mode | Auth | Indexable | Notes |
|---|---|---|---|---|---|
| `/` | Home | S+i | – | yes | §2.3.1 |
| `/features/` | Features catalog index | S | – | yes | filter by category, search (client-side, static index) |
| `/features/<slug>/` | One page per published feature | S | – | yes | template §2.3.2, gate §4.3 |
| `/news/`, `/news/page/<n>/` | News list | S | – | yes | 12 per page, category filter |
| `/news/<yyyy>/<slug>/` | News post | S | – | yes | |
| `/news/rss.xml`, `/news/feed.json` | RSS 2.0 + JSON Feed 1.1 | S | – | – | last 20 posts, full text |
| `/timeline/` | Timeline | S | – | yes | live history + restoration (§2.3.4) |
| `/download/` | Download the launcher | S | – | yes | `PUBLIC_MODE` only (§2.3.5) |
| `/connect/` | How to connect | S | – | yes | §2.3.6 |
| `/status/` | Realm status | S+i | – | yes | §2.3.7 |
| `/armory/` | Armory search | C | – | yes (shell) | §2.3.8 |
| `/armory/character/<name>/` | Character | C | – | **no** (`noindex`) | Caddy rewrite → one shell |
| `/armory/guild/<name>/` | Guild + roster | C | – | **no** | |
| `/account/register/` | Register | S+i | anon | yes | `PUBLIC_MODE`; captcha |
| `/account/verify/` | Email verification landing | C | anon | no | token in URL fragment `#t=` (not sent to logs) |
| `/account/login/` | Log in | S+i | anon | yes | captcha after 3 failures |
| `/account/forgot/` | Request password reset | S+i | anon | no | captcha |
| `/account/reset/` | Set new password | C | anon | no | token in fragment |
| `/account/` | Account overview | C | user | no | tabs below |
| `/account/security/` | Change password, change email | C | user | no | re-auth with current password |
| `/account/sessions/` | Web sessions + launcher devices (feed tokens) | C | user | no | revoke one / all others |
| `/account/privacy/` | Armory visibility, data export, delete account | C | user | no | |
| `/rules/` | Realm rules | S | – | yes | versioned; register requires accepting the current version |
| `/faq/` | FAQ | S | – | yes | `FAQPage` structured data |
| `/discord/` | Discord | S | – | yes | invite link from config, rules summary; no widget |
| `/bugs/` | Bug report | S | – | yes | how to report + template; link to tracker (config) |
| `/legal/` | Legal notice / imprint, disclaimer | S | – | yes | content from owner (P17.6) |
| `/privacy/` | Privacy policy | S | – | yes | lists exactly what §6.3 collects |
| `/404` | Not found | S | – | no | served by Caddy for unknown paths, status 404 |
| `/sitemap-index.xml`, `/robots.txt` | SEO | S | – | – | §6.1 |
| `/.well-known/security.txt` | Security contact | S | – | – | RFC 9116 |

Account and Armory routes use a single shell per route family; Caddy rewrites `/armory/character/*` →
`/armory/character/index.html` etc. No Node server runs in production.

### 2.3 Page specs

#### 2.3.1 Home
1. **Hero:** original illustration (dwarven forge-hall, §3.10), wordmark, one-line pitch ("Classic+ for the original nine
   classes — restored."), CTAs: primary **Play now** → `/connect/` (or `/download/` in `PUBLIC_MODE`), secondary
   **Explore features** → `/features/`. Live status beacon under the CTAs.
2. **Three pillars** (cards): Warcraft Reborn classes · Expanded Azeroth · Challenge modes — each links to a published
   feature page; a pillar whose features are all unpublished is hidden (no promises without proof).
3. **Latest news:** 3 news cards.
4. **"Proven, not promised":** count of published features / total inventory rows with a progress bar
   (from the build's inventory snapshot, §4.3) and a link to the catalog. Honest by design: it shows e.g. "12 of 43".
5. **Timeline teaser:** last 4 timeline items.
6. **Join:** Discord + Register/Download CTAs.

#### 2.3.2 Feature page template (`/features/<slug>/`)
| Block | Content | Source |
|---|---|---|
| Hero | title, category chip, one-sentence summary, original illustration or category art | front-matter |
| What it is | 1–3 paragraphs, player language | MDX body `## What it is` |
| How it works on Bronzebeard | concrete rules as experienced on our realm (NPCs, levels, toggles, commands) | MDX body `## How it works` |
| Numbers | fact table (e.g. "Trials: 50+", "Raid difficulties: 4", "Unlock level: 20") — each value must appear in the evidence or the live research | front-matter `numbers[]` |
| Screenshots | gallery, shown only when `screenshots[]` has entries (2026-11-14: no placeholder card; in-game shots wait for the owner, P17.6) | front-matter `screenshots[]` |
| Differences from live | what we fixed or changed vs live (GOAL §1 "better than Ascension"), optional | MDX `## Changes from live` |
| Proven by | inventory IDs, status chip (`VERIFIED`/`AUTO-VERIFIED`), date, test name, short evidence summary; link to the evidence file if the repo is public, else the evidence ID only | generated from the inventory snapshot (§4.3) |
| Related | 3 related features (same category or `related[]`) | front-matter |

#### 2.3.3 News
- List: cards (date, category chip `release | maintenance | event | dev-diary | news`, title, excerpt, optional cover).
- Post: title, date, author handle, reading time, body (MDX, limited components §4.1), "Related features", prev/next.
- RSS 2.0 + JSON Feed; `<link rel="alternate">` in `<head>`.
- The same posts (with `launcher: true`) are exported to the launcher's `news/news.json` (LAUNCHER §2.5) by a build
  step; `bb-publish` signs it. One source, two outputs (T-NEWSFEED).

#### 2.3.4 Timeline
Vertical timeline with two eras, filter chips (Live history · Restoration · Content · Systems), each item = date
(precision `day | month | approx`), title, 1–2 sentences, optional links to features/news, source note.

Seed content for the live era (from `refs/bronzebeard-live/`; every item keeps its precision and confidence — `approx`
or "UNVERIFIED" items are drawn with a dashed marker and an "approximate" label):

| Date | Item | Source file |
|---|---|---|
| 2024-12 | Alpha announced: the original-nine-classes realm (news 480), x1.5 XP | A09, A10 |
| 2024-12-21 | Alpha phase 1 begins | A10 |
| 2025-early (approx) | Level 45 cap: Dustwallow, Feralas, Badlands, Swamp of Sorrows, Hinterlands, Tanaris open | A10 |
| 2025-03-21 | Alpha phase 2, fresh start | A10 |
| 2025-05-02 | Phase 3: level cap 60; ZG, MC, Onyxia, heroic/mythic dungeons, Mythic+ in a fast release schedule | A10 |
| 2025 (approx, mid-year) | XP lowered to "x1" (WotLK-like curve); dungeon XP moved onto bosses (news 504) | A09 |
| 2025-10-03 | **Live launch**, cap 60 | A10, Z01 |
| 2025-10-22 | Enhanced world boss Setis (news 505) | C05 |
| 2025-11-01 | Zul'Gurub, first raid with 4 difficulties (news 514) | E02 |
| 2025-11-16 | New dungeons: Vault of the Inquisition, Road to De' Other Side | A10 |
| 2025-11 | Potion of Experience for players with a level 60 (news 517) | A09 |
| 2025-11-22 | Mythic 0 | A10, E01 |
| 2025-12-13 | Molten Core | E02 |
| 2025-12-27 | Mythic+ 1–10 | E01 |
| 2026-01 | Snowgrave, "First of the Frost Giants" (news 523) | C05 |
| 2026-01-31 | Atal'Zul, the Soulreaver (40-man world boss); Onyxia's Lair expanded (news 524) | C05 |
| 2026-02-19/21 | Aura of Experience; first Heroic world boss (Setis) (news 525) | A09, C05 |
| 2026-03 | March update: Mythic+ 11–15 (03-22), Raid Trials, Blood Bowl, new world boss (news 526) | E01, D05, E07 |
| 2026-04-03 | Alterac Valley remastered for cross-faction play | E06 |
| 2026-04 (approx, UNVERIFIED) | Blackwing Lair ("Shadows over Blackrock") | E02, M02 |
| 2026-04-24 | Hardcore Community Challenge (news 527) | A09 |
| 2026-09-04 | Bronzebeard and all Ascension realms shut down | CLAUDE.md §1 |

Restoration era: 2026-11-11 project start, then one item per completed milestone (P7 first boot, P8 first login, P10
systems by category, P11 maps, P15 final acceptance, P16 launcher, v1.0.0 release). Each restoration item is added
**only when its plan box is ticked** and links to the PROGRESS.md date; planned items appear under "Next" with no dates.

#### 2.3.5 Download (`PUBLIC_MODE` only)
- Our launcher only: version, release date, size, SHA-256, Authenticode signer, release notes link, system requirements
  (Windows 10/11 x64, WebView2).
- "How the launcher works" in 4 steps: install → sign in → **adopt your existing client** (the launcher copies or
  hard-links matching files into its own profile folder and never writes to your folder; LAUNCHER §2.2 "Adopt") →
  Play (writes our realmlist, keeps your settings and addons).
- "You need a compatible 3.3.5a client (build 12340) you already have. We do not provide one." No further guidance
  (rule 1.4.4).
- The installer is served from `/downloads/launcher/<version>/` on the website host from the launcher release store
  (own files only, `--public` publisher mode, LAUNCHER §1.3.3). Checksum shown on the page = checksum in the signed
  `update.json`.

#### 2.3.6 How to connect
Two paths, tabbed: **With our launcher** (recommended; steps + screenshots placeholders) and **Manual** (edit
`Data\enUS\realmlist.wtf` to `set realmlist <our host>`; build 12340; use `Ascension.exe`; common errors table drawn from
CLAUDE.md §7: black screen at realm select = wrong build, "realm offline", etc.). The realm host is a build-time config
value, never hard-coded in content.

#### 2.3.7 Realm status
- Big beacon: **Online** (green, rune-glow) / **Login server only** (amber) / **Offline** (grey) / **Unknown** (API down;
  dashed outline).
- Players online, uptime (h/m), realm build `12340`, last checked time; refreshed every 60 s while the tab is visible.
- 24 h / 7 d uptime strip (bars per 10 min / per hour) from `GET /v1/realm/status/history`.
- Planned maintenance banner from news posts with category `maintenance` and `window: {start, end}`.

#### 2.3.8 Armory
- Search by character name (≥ 3 chars) or guild name; results show name, level, race, class, guild.
- Character page: name, level, race, class, gender, guild, last-seen bucket ("today / this week / earlier"; never exact
  times), equipped items as **text** (name in quality colour, item level, slot; no icons — 1.4.2), professions with
  skill, achievement points, Hardcore/Prestige/High-Risk badges where those systems are verified, PvP totals (honor
  kills). Talents: out of scope for v1 (Reborn talent data lives in client DBCs; revisit in Stage 2).
- Guild page: name, created date, member count, roster of **visible** characters only (name, level, class, rank name).
- **Privacy:** account-level setting `armoryVisibility`: `public` (default) | `hidden`; plus per-character hide. Hidden
  characters return 404 from the API exactly like non-existent ones (no existence oracle) and are left out of guild
  rosters and search. Pages carry `noindex`; `robots.txt` disallows `/armory/character/` and `/armory/guild/`.
  The default (`public`) and the opt-out are stated on the register page and in the privacy policy. UNVERIFIED: whether
  the owner prefers opt-in; decide in P18.2 (D-entry).
- GM/staff accounts (`account_access` gmlevel > 0) are never listed.

#### 2.3.9 Account
- **Register** (`PUBLIC_MODE`): account name (A–Z, 0–9, 3–17 chars; shown upper-case as the game does), email,
  password + confirm, "I accept the rules vX" checkbox, ALTCHA widget. Password rules shown up front, honestly: 8–16
  characters, **not case-sensitive** (the 3.3.5a login protocol upper-cases passwords — AzerothCore `MAX_PASS_STR 16`,
  `Utf8ToUpperOnlyLatin(password)` in `AccountMgr::CreateAccount`), not in the bundled breached-password list, not equal
  to the account name. Submit → "Check your email" (same message whether or not the email is already used).
- **Verify:** link opens `/account/verify/#t=<token>`; the page POSTs the token; success → account created → "You can
  log in now" + links to Connect/Download. Tokens are single-use, valid 24 h.
- **Log in / Log out**, **Forgot / Reset** (single-use token, 1 h, same "check your email" answer for unknown emails),
  **Change password** (current password required; all other sessions and all launcher feed tokens revoked; email
  notice sent), **Change email** (password required; confirm link to the new address; notice to the old one).
- **Sessions & devices:** list of web sessions and launcher devices (device name, created, last seen, IP truncated to /24
  or /48, "this session"), revoke one, "sign out everywhere else".
- **Privacy:** armory visibility, per-character hide, data export (JSON of what §6.3 lists), delete account (password +
  typed account name; 14-day grace, then the auth account and its characters are deleted by an ops job; logged).
- Locked accounts (`bb_auth.account.locked` or an active `account_banned` row) can log in to the website to see the
  status ("Your account is suspended until …") but cannot change email or create launcher devices.

#### 2.3.10 Rules, FAQ, Discord, Bug report, Legal/privacy, 404
- **Rules:** numbered sections with anchors, a version + effective date in front-matter; changing them bumps the version
  and the next login asks to accept (API stores `rulesAcceptedVersion`).
- **FAQ:** Q/A in Markdown, grouped (Getting started, Account, Gameplay, Technical); first answers include case-insensitive
  passwords, "is my live character back?" (no — live data never existed for us), supported client build.
- **Discord:** what the server is for, invite button (config `DISCORD_INVITE_URL`, `rel="noopener"`), no widget/iframe.
- **Bug report:** what makes a good report (steps, character name, time, launcher diagnostics export — LAUNCHER §2.12),
  template to copy, link to the tracker (config `BUG_TRACKER_URL`; Discord forum channel or a Git issue tracker — owner
  decision P18.2), security issues → `security.txt` contact, never in public.
  CHANGED 2026-11-17: logged-in players also get a form on `/bugs` (island `BugReport.svelte`: category, title, description,
  optional character + zone) that posts to bb-api `POST /v1/bugs`, plus "My reports" with status (`GET /v1/bugs/mine`); the
  launcher has the same flow ("Report a bug", with an optional redacted diagnostics summary). Contract: `server/api/README.md`.
- **Legal / Privacy:** owner-supplied text (P17.6); the privacy page is generated in part from §6.3's data table so it can
  not drift.
- **404:** carved-stone "This passage is sealed" illustration, search box (features + news static index), links home.
  Also a styled 500/503 page for the API-down case, served by Caddy `handle_errors`.

---

## 3. Design system

Working name: **"Forge-lit Hall"** — the same dwarven-hall world as the launcher's recommended direction B "Runeforged
Stone" (LAUNCHER §7), seen by firelight: warm charcoal stone, forge gold for action, parchment for reading, the
launcher's teal rune light as the secondary "magic/live" accent. Shared with the launcher: bronze trim, rune teal,
Cinzel/Inter/JetBrains Mono, motion curve, focus ring, status-beacon metaphor. If the owner picks another launcher
direction (P16.2), the shared `brand` token set (§3.1) follows that choice and only the website `surface` set stays.

P18.2 still delivers **three mocks** (same pages, three themes): **W1 Forge-lit Hall** (this section, recommended),
**W2 Granite Archive** (the launcher B palette 1:1, cool granite + bronze, gold only for CTAs — maximum family
resemblance, least like the reference's warm mood), **W3 Expedition Parchment** (parchment-dominant pages with ink text,
dark only in nav/hero — closest to "parchment", weakest for long dark-mode sessions).

### 3.1 Tokens
Tokens live in one source file (proposed `design/tokens.json`, W3C Design Tokens format) built into CSS custom properties
for both `website/` and `launcher/ui/` (P18.2 adds the build step; this spec does not create files). Groups:
`brand.*` (shared with the launcher) and `surface.*` (website-specific). CSS names: `--bb-<group>-<name>`.

**Colour palette (original; hex):**
| Token | Hex | Use |
|---|---|---|
| `surface.bg` | `#121315` | page background (warm charcoal, not the reference's `#181818`) |
| `surface.section` | `#1A1C1F` | alternating section band, footer |
| `surface.card` | `#23262A` | cards, nav dropdowns, inputs |
| `surface.border` | `#3A3F45` | decorative hairlines, dividers (not for meaning) |
| `surface.border-strong` | `#767D86` | input borders, focusable outlines at rest |
| `surface.text` | `#F6F0E4` | body text (parchment-white) |
| `surface.text-2` | `#E6D9BC` | headings on dark, secondary text (aged parchment) |
| `surface.muted` | `#A39E94` | meta text, captions, timestamps |
| `brand.gold-400` | `#E9B949` | primary action fill, active nav, key numbers (forge gold) |
| `brand.gold-300` | `#F5D27A` | hover of gold, highlight text |
| `brand.bronze-400` | `#C08A4E` | trim lines, ornament, category chips (= launcher bronze-400) |
| `brand.rune-400` | `#4FD1C5` | secondary accent: links in UI chrome, focus ring, live/online glow, progress (= launcher) |
| `brand.rune-200` | `#A7F0E8` | glow halo only (= launcher) |
| `state.ok` | `#4CC26A` | online, success |
| `state.warn` | `#E8B44C` | login-only, warnings, approximate dates |
| `state.err` | `#E8695F` | errors, offline-after-error, destructive |
| `parchment.100` | `#EFE5CF` | reading surface (news post body, rules, feature "How it works" panel) |
| `parchment.ink-900` | `#2A2118` | text on parchment |
| `parchment.ink-600` | `#5B4A38` | muted text on parchment |
| `parchment.seal-600` | `#8E2F25` | links/emphasis on parchment, destructive on parchment |
| `parchment.bronze-700` | `#7A5426` | trim/headings on parchment |
| `parchment.rune-700` | `#1F6F68` | rune accent on parchment (links in reading view) |
| `parchment.ok-700` | `#1E6B34` | success on parchment |

Quality colours for armory item names are a functional convention, defined as tokens with contrast-checked values on
`surface.card` in P18.3 (UNVERIFIED until computed; poor/grey must still reach 4.5:1).

### 3.2 Contrast (WCAG 2.2, relative-luminance formula; P18.2c premium palette, recomputed 2026-11-12)
Generated from `website/design/contrast.json` (every pair is checked by the token build, T-CONTRAST; the `spec` values there
equal the ratios below).

| Foreground on background | Ratio | AA normal (4.5) | AA large/UI (3.0) |
|---|---|---|---|
| text `#D2D2D8` on bg `#0C0C0F` | 12.98 | pass | pass |
| text `#D2D2D8` on card `#18181E` | 11.74 | pass | pass |
| text `#D2D2D8` on section `#131318` | 12.30 | pass | pass |
| text-2 `#FFFFFF` on bg `#0C0C0F` | 19.53 | pass | pass |
| text-2 `#FFFFFF` on card `#18181E` | 17.67 | pass | pass |
| muted `#9E9EA8` on bg `#0C0C0F` | 7.36 | pass | pass |
| muted `#9E9EA8` on section `#131318` | 6.98 | pass | pass |
| muted `#9E9EA8` on card `#18181E` | 6.66 | pass | pass |
| accent `#F8B700` on bg `#0C0C0F` | 10.94 | pass | pass |
| link `#F8C23A` on bg `#0C0C0F` | 11.88 | pass | pass |
| link `#F8C23A` on card `#18181E` | 10.75 | pass | pass |
| chip `#C9A55A` on bg `#0C0C0F` | 8.38 | pass | pass |
| action-fg `#1A1204` on action-bg `#F8B700` | 10.39 | pass | pass |
| action-fg `#1A1204` on action-hover `#FFD043` | 12.68 | pass | pass |
| nav-text `#F2F2F4` on nav-bg `#141418` | 16.43 | pass | pass |
| nav-accent `#F8B700` on nav-bg `#141418` | 10.29 | pass | pass |
| ok `#4CC26A` on bg `#0C0C0F` | 8.59 | pass | pass |
| warn `#E8B44C` on bg `#0C0C0F` | 10.29 | pass | pass |
| err `#EF6B60` on bg `#0C0C0F` | 6.46 | pass | pass |
| err `#EF6B60` on card `#18181E` | 5.84 | pass | pass |
| focus `#FFD043` on bg `#0C0C0F` | 13.35 | pass | pass |
| border-strong `#5E4D24` on bg `#0C0C0F` | 2.38 | – | decorative only |
| hero-text `#FFFFFF` on hero-bg `#08090C` | 19.91 | pass | pass |
| button-fg `#1A1204` on button-gold-1 `#FFCC1A` | 12.28 | pass | pass |
| button-fg `#1A1204` on button-gold-2 `#F2A900` | 9.23 | pass | pass |
| parchment-text `#2B2112` on parchment-1 `#F1E6CB` | 12.73 | pass | pass |
| parchment-text `#2B2112` on parchment-2 `#E3D3AE` | 10.68 | pass | pass |
| parchment-head `#13284A` on parchment-2 `#E3D3AE` | 9.93 | pass | pass |
| gold-400 `#F8B700` on footer-1 `#0B0B0E` | 11.01 | pass | pass |
| text `#D2D2D8` on footer-1 `#0B0B0E` | 13.06 | pass | pass |
| muted `#9E9EA8` on footer-2 `#060608` | 7.63 | pass | pass |
| hero-text `#FFFFFF` on discord `#4752C4` | 6.42 | pass | pass |
| hero-text `#FFFFFF` on rss `#B24A00` | 5.42 | pass | pass |
| text-2 `#FFFFFF` on navy `#070D18` | 19.45 | pass | pass |

Rule: every new colour pair gets a row here before use; the token build fails if a pair listed in `design/contrast.json`
drops below its target or no longer matches its recorded ratio (P18.2 test T-CONTRAST). Class colours (the client's
RAID_CLASS_COLORS) are used only as accents and borders; the two that are too dark as text on near-black (shaman
`#0070DE`, warlock `#9482C9`) use lifted text variants `#4DA3FF` / `#A898DA`.

### 3.3 Typography (D-034: the official World of Warcraft website's families; SIL OFL 1.1, self-hosted WOFF2, Latin + Latin-Ext, `font-display: swap`)
| Role | Family | Weights | Notes |
|---|---|---|---|
| Headings h1–h6, eyebrows, wordmark (public builds) | Montserrat | 500, 600, 700 | 600 for headings (official site); hero 52 px, page titles up to 56 px, H3 20 px |
| Body text | Roboto | 400, 500, 700 | 16 px body, 20 px hero/lead text |
| UI: nav, buttons, labels, tabs | Open Sans | 400, 600, 700 | buttons 600 caps, +0.04em |
| Code, realmlist line | system monospace | – | no font shipped |

Retired (D-034): Marcellus, Gelasio, Cinzel / Cinzel Decorative, Plus Jakarta Sans, Inter, JetBrains Mono. Preloaded:
Montserrat 600 + Roboto 400 (Latin). Private builds show the real Bronzebeard realm-title lettering as the logo.

### 3.4 Spacing, radius, elevation, layout
- Spacing (4 px base): `0.5=2 · 1=4 · 2=8 · 3=12 · 4=16 · 6=24 · 8=32 · 12=48 · 16=64 · 24=96 · 32=128`.
- Radius: `sm 4` (chips, inputs), `md 6` (cards, buttons), `lg 10` (hero panels), `full` (beacon, avatars).
- Elevation: `e1 0 1px 2px rgb(0 0 0/.4)`, `e2 0 6px 18px rgb(0 0 0/.45)`, `glow-rune 0 0 0 1px #4FD1C5, 0 0 18px
  rgb(79 209 197/.35)`, `glow-gold 0 0 24px rgb(233 185 73/.25)`.
- Containers: content 1200 px, reading 720 px, wide 1440 px; gutters 16 (mobile) / 24 / 32 px.
- Ornament: a 1 px bronze trim line with a small rune knot at section heads (SVG, original).

### 3.5 Breakpoints (mobile-first, `min-width`)
`sm 480` · `md 768` · `lg 1024` · `xl 1280` · `2xl 1600`. Nav collapses to a drawer below `lg`; feature grid 1/2/3/4
columns at base/md/lg/xl; timeline single-column below `md`, alternating sides from `lg`.

### 3.6 Components
| Component | Spec | States |
|---|---|---|
| **Nav bar** | 64 px, `surface.bg` at 92 % with backdrop blur after 8 px scroll; wordmark left; links Cinzel 15 px; active = gold underline 2 px; drawer on mobile (focus-trapped, Esc closes) | hover, active, focus, open |
| **Hero** | full-bleed art (AVIF/WebP, `<picture>`, LCP preloaded), bottom-to-top `#121315` gradient for text contrast ≥ 4.5 on the darkest overlay, wordmark/H1, pitch, CTA pair, beacon | reduced-motion still |
| **Button** | primary: gold fill, ink label, Cinzel 600; secondary: 1 px `border-strong` outline, parchment label; tertiary: text + rune underline on hover; destructive: `err` outline; min 44×44 px | hover, active (1 px press), focus ring, disabled, loading (spinner + `aria-busy`) |
| **Feature card** | card bg, 16:9 art or category emblem, category chip (bronze), title (Cinzel 20), 2-line summary, "Proven" chip with rune dot; whole card is one link | hover: lift 2 px + gold trim, focus ring |
| **News card** | date + category chip, title, 3-line excerpt, optional cover; list variant (no image) for dense lists | hover, focus |
| **Status beacon** | 12 px dot (nav) / 96 px carved-stone disc (status page); online = `state.ok` core + rune-200 halo pulse; login-only = warn; offline = muted, no glow; unknown = dashed; always paired with a text label and `role="status"` `aria-live="polite"` | 4 states |
| **Timeline item** | date column (Cinzel, gold for day precision, warn-dashed for approx), connector line in bronze, node = rune knot; card with title/body/links; era headers | approx, unverified, planned |
| **Proof block** | parchment panel listing inventory IDs, status chip, date, test name, evidence link | VERIFIED vs AUTO-VERIFIED wording |
| **Forms** | label above field (always visible, no placeholder-as-label), 44 px inputs, `border-strong` border, focus = rune ring 2 px + 2 px offset; inline error under the field in `state.err` with icon + text, `aria-describedby`, `aria-invalid`; form-level error summary at top focused on submit failure; password reveal toggle; caps-lock hint not needed (case-insensitive) — instead show the "not case-sensitive" note | default, focus, error, success, disabled |
| **Captcha** | ALTCHA web component styled with our tokens; states "verifying…", "verified"; works with keyboard; fallback text if JS is off | |
| **Toasts** | bottom-right (bottom on mobile), max 3, auto-dismiss 6 s (errors stay until closed), `role="status"` / `role="alert"` for errors, close button, pause on hover/focus | info, success, warn, error |
| **Tabs** (account, connect) | WAI-ARIA tabs pattern, arrow-key navigation | |
| **Data table** (armory, status history) | sticky header, zebra with `surface.section`, numbers tabular, responsive → stacked cards below `md` | |
| **Footer** | 4 link groups, disclaimer (1.4.5), version, RSS | |

### 3.7 Motion
- Durations: `fast 120 ms`, `base 200 ms`, `slow 320 ms`, `signature 500 ms`; easing `cubic-bezier(.2,.8,.2,1)`
  (= launcher signature curve), exits `cubic-bezier(.4,0,1,1)`.
- Signatures: hero — a slow 8 s light sweep across the bronze trim of the wordmark (CSS gradient, one pass on load, then
  every 20 s); beacon — 2.4 s soft rune pulse when online; feature cards — 2 px lift + trim glow on hover; timeline nodes
  ignite (220 ms glow) as they scroll into view (IntersectionObserver, once).
- `prefers-reduced-motion: reduce` → no sweep, no pulse, no lift; only ≤ 150 ms opacity fades (same rule as LAUNCHER §7).
- No scroll-jacking, no parallax on text, no autoplay video.

### 3.8 Accessibility (target WCAG 2.2 AA)
- Contrast per §3.2; focus ring always visible (`:focus-visible`, rune-400 2 px + 2 px offset, ≥ 3:1 against both
  neighbours); skip link "Skip to content"; landmarks (`header/nav/main/footer`); one `h1` per page; headings in order.
- Every interactive target ≥ 24×24 px (2.5.8), primary ≥ 44×44 px; no hover-only content; drawer and dialogs trap focus.
- Forms: programmatic labels, error identification and suggestion, no time limits except token expiry (explained),
  captcha has a non-visual path (ALTCHA is proof-of-work, no puzzle — 3.3.8 "accessible authentication" satisfied;
  paste allowed in password fields).
- Images: decorative art `alt=""`; meaningful art described; status never colour-only.
- Language attribute per page; `lang` on quoted foreign text. Zoom to 400 % without horizontal scroll (1.4.10).
- Tested with axe-core (0 serious/critical), keyboard-only walkthrough, NVDA + Firefox spot check (P18.3).

### 3.9 Dark-only vs light
**Dark-only in v1**, `color-scheme: dark` declared. Reasons: it is the brand mood (and the reference's), one theme halves
visual QA, the game itself is played in dark UI. Long-form reading gets **parchment panels** (dark text on `#EFE5CF`)
inside the dark page instead of a light theme. Tokens are named by role, not colour, so a light theme can be added later
by swapping the `surface.*` set (Stage 2, if asked).

### 3.10 Art direction and provenance
- Original art only: hero (forge-hall interior, no recognisable Ironforge architecture), 8 category emblems (classes,
  power, world, challenge, dungeons/PvP, professions, cosmetics, world map), rune knots, carved-stone 404, OG card
  template. Made for this project (vector SVG where possible), sources in `website/assets-src/` with a `PROVENANCE.md`
  list (author, date, tool, licence; AI-generated art flagged as such and reviewed for look-alikes).
- Icons: an OFL/MIT icon set (e.g. Lucide, ISC) for UI glyphs only; never game icons.
- Image pipeline: Astro `<Image>`/`<Picture>` → AVIF + WebP, responsive `srcset`, explicit width/height (CLS 0).

---

## 4. Content model

### 4.1 Files
```
website/content/
├── features/<slug>.mdx        one per feature page (§4.3)
├── news/<yyyy>/<yyyy-mm-dd>-<slug>.mdx
├── timeline/<yyyy-mm-dd>-<slug>.md   (or <yyyy-mm>- for month precision)
├── pages/{rules,faq,discord,bugs,legal,privacy}.md
└── data/site.yaml             realm host, Discord URL, bug tracker URL, social links (no secrets)
```
Validated by Astro content collections with Zod schemas; the build fails on any schema error, unknown key, missing
image or broken internal link. Allowed MDX components: `<Callout>`, `<Figure>`, `<FeatureLink id>`, `<NewsLink>`,
`<Stat>`, `<Spoiler>`; no raw HTML (`<script>`, `<iframe>`, `on*=` are rejected by a remark/rehype lint).

### 4.2 Front-matter schemas
**Feature** (`features/<slug>.mdx`):
```yaml
title: Mystic Enchantments            # required, ≤ 60 chars
slug: mystic-enchantments            # = filename
category: power                      # classes|power|world|challenge|dungeons-pvp|professions|cosmetics|world-map
summary: One active Legendary, Epics, Bronzebeard-only gold Artifacts and utility enchants.   # ≤ 160 chars (also meta description)
inventory: [B01]                     # required; every ID must exist in docs/feature-inventory.md
numbers:                             # optional fact table
  - { label: "Active Legendary enchants", value: "1", source: "refs/bronzebeard-live/B01.md" }
screenshots: []                      # [{src, alt, caption}] — empty until P17.6 allows in-game shots
art: ./art/mystic-enchantments.svg   # original illustration, optional (falls back to category emblem)
related: [mystic-scrolls-reforging, enchanting-altars]
sources: ["refs/bronzebeard-live/B01.md"]   # research files the text is based on (not rendered)
order: 10                            # sort inside category
draft: false
updated: 2026-11-11
```
**News**: `title, slug, date (ISO with TZ), author, category (release|maintenance|event|dev-diary|news), summary (≤ 200),
cover?, tags[], features[] (feature slugs), launcher (bool, default true → exported to news.json), window? {start,end}
(maintenance), draft`.

**Timeline**: `title, date, precision (day|month|approx), era (live|restoration|next), kind (content|systems|community|
milestone), body (≤ 280 chars, Markdown inline), confidence (high|med|low), sources[] (refs file or URL), links[]
(feature slugs / news slugs), plan? (e.g. "P7.4" for restoration items; must be ticked in PLAN.md), draft`.

**Static pages**: `title, description, version?, effective? (rules/privacy), updated`.

### 4.3 Feature pages generated from the inventory — the proof gate
1. A build-time loader (`website/scripts/inventory.ts`, P18.2) parses `docs/feature-inventory.md` (the tables of
   sections A–G and M) into `{id, feature, status, evidence}` and writes `src/generated/inventory.json` (snapshot hash
   + date shown in the footer of feature pages).
2. **Gate:** a feature page is built only if **every** ID in its `inventory[]` has status `VERIFIED` or `AUTO-VERIFIED`
   **and** a non-empty evidence cell whose referenced file exists under `docs/evidence/` (or is a decision ID like
   `D-020`). Otherwise:
   - production build: the page is **omitted** (not in catalog, sitemap, search, related lists); a build report lists
     it as "blocked: B01 status UNTESTED";
   - staging/dev build: the page is built with a full-width "Not yet proven — not public" banner and `noindex`.
   - `N/A-BB` and `MISSING` rows never get a page; a feature file referencing them fails the build.
3. Evidence on the page: the "Proven by" block (§2.3.2) renders ID, status, the evidence cell text and the date from
   PROGRESS.md where available. Evidence files may contain IPs/hostnames, so the link to the file is rendered only when
   `site.yaml: evidenceBaseUrl` is set (public repo); otherwise the evidence path is shown as text.
4. Text review: P18.4 checks each published page against its evidence (each `numbers[].value` string must appear in the
   referenced research or evidence file — automated grep, T-NUMBERS: `website/tests/unit/content.test.ts`).
5. Status regression: if a row drops from VERIFIED back (re-test failed after a pin bump), the next production build
   drops the page automatically. The deploy job posts the build report.

**Planned page ↔ inventory mapping** (49 candidate pages since 2026-11-14 — `the-world` split into one page per map row so the proven M rows publish without M05, and G02/G07 got their own pages; G06 is `N/A-BB` (D-020), Z rows are client tooling):
| Category | Slug → inventory IDs |
|---|---|
| classes | `original-nine-classes` → A01, A02, A08 · `warcraft-reborn-spells` → A03 · `new-race-class-combos` → A04 · `talents-from-level-10` → A05 · `class-trainers-and-quests` → A06 · `leveling-unlocks` → A07 · `experience-rates` → A09 · `progression` → A10 · `prestige-mode` → A11 |
| power | `mystic-enchantments` → B01 · `mystic-scrolls-and-reforging` → B02 · `enchanting-altars` → B03 · `heirlooms` → B04 · `item-and-quest-scaling` → B05 · `adjustable-difficulty` → B06 |
| world | `expanded-azeroth` → C01 · `worldforged-items` → C02 · `creature-rpg-overhaul` → C03 · `creatures-drop-their-gear` → C04 · `world-bosses` → C05 |
| challenge | `hardcore-trials` → D01 · `hardcore-mode` → D02 · `adventure-mode` → D03 · `trial-architect` → D04 · `raid-trials` → D05 |
| dungeons-pvp | `mythic-plus` → E01 · `ascended-raids` → E02 · `dungeon-difficulties` → E03 · `hybrid-risk` → E04 · `cross-faction-play` → E05 · `battlegrounds-arenas-war-games` → E06 · `blood-bowl` → E07 (currently MISSING → no page until restored) |
| professions | `crafting-overhaul` → F01 · `woodcutting-and-woodworking` → F02 · `book-of-artisans` → F03 · `item-recovery` → F04 · `realm-wide-bank` → F05 |
| cosmetics | `transmog-and-vanity` → G01 · `hide-custom-appearances` → G02 · `tutorial-book` → G03 · `travel-and-convenience` → G04 · `rotation-assist` → G05 · `no-solo-server-shortcuts` → G07 |
| world-map | `eastern-kingdoms-and-kalimdor` → M01 · `dungeons-and-raids` → M02 · `battleground-maps` → M03 · `outland-and-northrend` → M04 · `ascension-maps` → M05 · `pathing` → M06 |

Today (2026-11-11) every row is `UNTESTED`/`MISSING`/`N/A-BB`, so a production build would publish **zero** feature pages.
That is intended: the catalog fills as P10/P11 prove rows. The Home "Proven, not promised" counter shows the real number.

### 4.4 Launcher news export
`website/scripts/export-news.ts` writes `dist-feed/news.json` (LAUNCHER §2.5 schema: `{schema:1, items:[{id, date,
category, title, body, url}]}`) from posts with `launcher: true`, mapping `event|dev-diary → news`, body converted to the
launcher's CommonMark subset (MDX components flattened to text/links), `url` = canonical post URL. `bb-publish` signs and
publishes it to the feed's public `news/` path. The website never writes to the feed itself.

---

## 5. Tech stack and API

### 5.1 Decision (to be recorded as a D-entry in P18.2): **Astro 5 static-first + Svelte 5 islands**
| Option | For | Against | Verdict |
|---|---|---|---|
| **Astro 5** (SSG, content collections, islands) + **Svelte 5** islands + TypeScript | zero JS by default → Lighthouse ≥ 90 is easy; Markdown/MDX + Zod content collections fit §4 exactly; Svelte islands reuse the launcher's Svelte 5 components (status beacon, forms, toasts) and the shared token build; RSS/sitemap/i18n integrations; output is plain files → Caddy only, no Node in prod | two mental models (Astro pages + Svelte components); Astro inline hydration scripts need CSP hashes (§5.7) | **chosen** |
| SvelteKit (`adapter-static`, prerender) | one framework with the launcher UI; good forms | content collections/MDX less turnkey; easier to drift into SSR needing a Node server; per-page JS by default | runner-up |
| React + Vite SPA (the reference's stack) | familiar | content invisible without JS → weak SEO, slower LCP; no component reuse with the Svelte launcher | rejected |
| Next.js | large ecosystem | wants a Node server for its best features; React; heavier | rejected |
| Zola/Hugo (pure SSG) | single binary (Zola is Rust), very fast | islands for account/armory/status become hand-written JS; no component sharing with the launcher | rejected |

Node toolchain only at build time (Node 22 LTS, `npm ci` with lockfile). Dependencies pinned; `npm audit` + licence check
in CI. Folder layout (created in P18.2):
```
website/
├── package.json, astro.config.mjs, tsconfig.json
├── content/                 §4.1
├── src/{pages,layouts,components,islands,styles,i18n,generated}/
├── public/                  robots.txt, security.txt, fonts/, favicons (own)
├── assets-src/              original art sources + PROVENANCE.md
├── scripts/                 inventory.ts, export-news.ts, check-dist.ts (rule 1.4.1)
└── tests/{unit,e2e,a11y}/
```

### 5.2 Backend: the same `server/api` service (`bb-api`, Rust/axum) as the launcher
One service, one database user set, one contract. Caddy serves the site and reverse-proxies `https://<site>/api/*` →
`bb-api` on `127.0.0.1:8787` (path prefix stripped), so the website calls `/api/v1/...` **same-origin** (no CORS). The
launcher keeps calling its configured API base. `bb-api` reads `bb_auth` (accounts), `bb_characters` (armory, online
count, read-only user) and owns a new schema **`bb_web`** (pending registrations, tokens, web sessions, privacy, audit;
migrations in `server/api/migrations/`, applied by `bb-api migrate`, never by hand — GOAL "built to be extended").
DB users: `bb_api_auth` (SELECT/INSERT/UPDATE on `bb_auth.account`, `account_banned` read, `realmcharacters` insert,
`realmlist`/`uptime` read), `bb_api_chars` (SELECT only on the armory columns), `bb_api_web` (full on `bb_web`).

### 5.3 API contract extension (consistent with LAUNCHER §2.3.1)
LAUNCHER §2.3.1 endpoints are unchanged and remain bearer-only (`/v1/auth/login`, `/v1/auth/session`, `/v1/auth/logout`,
`/v1/feed/token`, `/v1/realm/status`, `/v1/account/characters`, `/v1/health`, plus `/v1/feed/authorize` from LAUNCHER §5).
**Extension:** a second authentication mode, the **web session cookie**, accepted by the endpoints marked "web" below.
Rules: a request with `Authorization: Bearer` ignores cookies; a request authenticated by cookie must pass CSRF (§5.6).
All responses JSON (`application/json; charset=utf-8`), `Cache-Control: no-store` unless stated, errors as
`{error:{code, message, field?, retryAfter?}}` with stable `code` strings (`invalid_input`, `name_taken`,
`captcha_failed`, `invalid_credentials`, `locked`, `rate_limited`, `token_invalid`, `token_expired`, `unauthorized`,
`forbidden`, `not_found`, `unavailable`).

| Method | Path | Auth | Body → response | Notes |
|---|---|---|---|---|
| GET | `/v1/captcha/challenge` | – | → ALTCHA challenge `{algorithm, challenge, salt, signature, maxnumber}` | HMAC key in env; challenge expires 10 min; one-time (replay store) |
| POST | `/v1/account/register` | – | `{account, email, password, rulesVersion, captcha, locale}` → 202 `{status:"pending"}` | validation §2.3.9; `409 name_taken` for the account name (unavoidable, captcha + rate limit mitigate); email already used → still 202, and the mail sent says "an account already exists, reset your password?"; nothing written to `bb_auth` yet; pending row in `bb_web.registration` stores salt+verifier (computed here), never the password |
| POST | `/v1/account/verify-email` | – | `{token}` → 201 `{account:{id,name}}` | creates the `bb_auth.account` row from the pending salt+verifier (§5.4), re-checks name uniqueness in a transaction; token single-use, 24 h |
| POST | `/v1/account/verify-email/resend` | – | `{email, captcha}` → 202 | always 202 |
| POST | `/v1/auth/web/login` | – | `{account, password, captcha?}` → 200 `{account:{id,name}, csrfToken, rulesAccepted}` + `Set-Cookie` | captcha required after 3 failures per IP or account (response `401 {code:"captcha_required"}`); same SRP6 check + lockout as `/v1/auth/login`; no feed token issued |
| POST | `/v1/auth/web/logout` | web | → 204, cookie cleared | |
| GET | `/v1/auth/session` | bearer or web | → `{account, expiresAt, csrfToken?}` | csrfToken only for cookie auth |
| POST | `/v1/account/password/forgot` | – | `{email, captcha}` → 202 | always 202; mail only if a verified account has that email |
| POST | `/v1/account/password/reset` | – | `{token, newPassword}` → 204 | new salt+verifier; revokes **all** web sessions + launcher sessions/feed tokens; notice mail; token 1 h single-use |
| POST | `/v1/account/password/change` | web | `{currentPassword, newPassword}` → 204 | revokes all other sessions + all feed tokens |
| POST | `/v1/account/email/change` | web | `{password, newEmail}` → 202 | confirm link to new address (`/v1/account/email/confirm {token}` → 204); notice to old |
| GET | `/v1/account` | bearer or web | → `{id, name, email (masked a***@d***.tld), emailVerified, createdAt, lastLogin, locked, banUntil?, rulesAcceptedVersion, armoryVisibility}` | |
| POST | `/v1/account/rules/accept` | web | `{version}` → 204 | |
| GET | `/v1/account/sessions` | web | → `[{id, kind:"web"|"launcher", deviceName, createdAt, lastSeenAt, ipPrefix, current}]` | launcher entries = login sessions + their feed tokens (LAUNCHER §2.3) |
| DELETE | `/v1/account/sessions/{id}` | web | → 204 | revoking a launcher entry revokes its feed token too |
| POST | `/v1/account/sessions/revoke-others` | web | → 204 | |
| GET/PATCH | `/v1/account/privacy` | web | `{armoryVisibility:"public"|"hidden", hiddenCharacters:[guid]}` | |
| GET | `/v1/account/export` | web | → JSON download of §6.3 data | `Content-Disposition: attachment` |
| POST | `/v1/account/delete` | web | `{password, confirmName}` → 202 `{deleteAfter}` | 14-day grace; `POST /v1/account/delete/cancel` → 204 |
| GET | `/v1/realm/status` | – | unchanged (LAUNCHER §2.3.1) | website caches nothing; API caches 15 s; `Cache-Control: public, max-age=15` allowed here |
| GET | `/v1/realm/status/history?range=24h|7d` | – | → `{range, step, points:[{t, online, playersOnline}]}` | sampled every 60 s by `bb-api` into `bb_web.status_sample` (kept 30 d) |
| GET | `/v1/armory/search?q=&type=character|guild` | – | → `[{name, level, race, class, guild?}]` (max 25) | q ≥ 3 chars; visible characters only |
| GET | `/v1/armory/characters/{name}` | – | → `{name, level, race, class, gender, guild?, lastSeen:"today"|"week"|"earlier", equipment:[{slot, itemId, name, quality, itemLevel, displayId, enchantId}], appearance:{skin, face, hairStyle, hairColor, facialStyle}, professions:[{name, skill, max}], achievementPoints, honorKills, badges[]}` | 404 for hidden/unknown/GM; item names from `bb_world.item_template`; 3D-viewer data (2026-11-17): `displayId` = `item_template.displayid`, or the active CoA transmog's (`character_appearance` → `account_appearance_collection.source_item`), `enchantId` = first `item_instance.enchantments` field (0 = none), `appearance` from `characters` (UNVERIFIED: whether Ascension custom items all have rows there or need DBC `Item`/`ItemSparse` data) |
| GET | `/v1/armory/guilds/{name}` | – | → `{name, createdAt, memberCount, roster:[{name, level, class, rank}]}` | roster = visible members only |

Name handling: account names upper-cased like the authserver (`Utf8ToUpperOnlyLatin`), max 17 (`MAX_ACCOUNT_STR`);
character/guild names case-insensitive lookup, URL-encoded UTF-8 (client allows Latin-Ext).

### 5.4 SRP6 and account creation (server-side only)
- `bb-api` implements AzerothCore's `SRP6::MakeRegistrationData` / `CalculateVerifier`
  (`src/common/Cryptography/Authentication/SRP6.h`): 32-byte random salt; verifier = g^x mod N with
  x = SHA1(salt ‖ SHA1(UPPER(account) ":" UPPER(password))), g = 7, N = the core's 32-byte prime, little-endian
  `binary(32)` columns `salt`, `verifier`. UPPER = `Utf8ToUpperOnlyLatin` semantics.
- Account insert mirrors `AccountMgr::CreateAccount` (`src/server/game/Accounts/AccountMgr.cpp:43-77`): length checks
  (17/16/255), upper-cased username/password/email, `expansion` from the same config value as the worldserver's
  `Expansion` (env `BB_API_ACCOUNT_EXPANSION`, checked against worldserver.conf by `70-verify.sh` in P18.3), `email` and
  `reg_mail` set (upper-cased, as the core does; the original-case address is kept in `bb_web` for sending), then the
  `realmcharacters` init row (`LOGIN_INS_REALM_CHARACTERS_INIT`).
- Proof (P18.3 T-SRP): (1) known-answer test vectors generated by the core for fixed salts; (2) an account created by the
  API logs in with the real client/authserver; (3) an account created by `server/scripts/65-account.sh` logs in through
  `/v1/auth/web/login`. Constant-time verifier compare. Passwords are held in `zeroize` buffers and never logged
  (log redaction test greps for the test password).
- UNVERIFIED: whether the CoA fork added columns to `account` that must be set on insert (check the schema at the pin in
  P18.3 before writing the insert).

### 5.5 Rate limits and abuse controls
Token-bucket in `bb-api` (in-memory, keyed by IP /24 or /48 and by account/email hash), plus Caddy `rate_limit` as an
outer guard and fail2ban on repeated 401/429 (P17.3).
| Action | Limit | On exceed |
|---|---|---|
| login (web + launcher) | 5/min per IP and per account; exponential lockout per account after 10 failures (1, 5, 15, 60 min); respects `account.locked` (LAUNCHER §2.3.1) | 429 + `Retry-After`; captcha required from failure 3 |
| register | 3/hour per IP, 20/day per IP | 429 |
| verify resend, forgot password | 3/hour per email hash, 10/hour per IP | 202 anyway (no oracle), mail suppressed |
| password reset/change, email change | 5/hour per account | 429 |
| captcha challenge | 30/min per IP | 429 |
| armory search | 30/min per IP | 429 |
| armory/status reads | 120/min per IP | 429 |
| global | 600/min per IP at Caddy | 429 |
Email domain checks: syntax + MX lookup; a disposable-domain list is optional (owner choice).

### 5.6 Cookies and CSRF
- Cookie `__Host-bb_session` = opaque 256-bit token (server stores SHA-256 only, like launcher sessions), `HttpOnly;
  Secure; SameSite=Lax; Path=/`, idle timeout 7 days, absolute 30 days, rotated on login and privilege change.
- CSRF for every cookie-authenticated non-GET: (1) `Origin` (or `Referer`) must equal the site origin, else 403;
  (2) header `X-CSRF-Token` must equal HMAC(session, server key) returned by login/session; (3) JSON-only bodies
  (`Content-Type: application/json` required, so HTML forms cannot post cross-site). Pre-session endpoints (register,
  login, forgot) rely on Origin check + captcha.
- No tokens in `localStorage`; the CSRF token lives in memory of the island and is re-fetched from `/v1/auth/session`.

### 5.7 Security headers (Caddy, site-wide) and CSP
```
Strict-Transport-Security: max-age=63072000; includeSubDomains; preload
Content-Security-Policy: default-src 'self'; script-src 'self' 'sha256-<build hashes>'; style-src 'self';
  img-src 'self' data:; font-src 'self'; connect-src 'self'; worker-src 'self' blob:; frame-src 'none';
  frame-ancestors 'none'; form-action 'self'; base-uri 'none'; object-src 'none'; upgrade-insecure-requests
X-Content-Type-Options: nosniff
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()
Cross-Origin-Opener-Policy: same-origin
Cross-Origin-Resource-Policy: same-origin
```
- The build emits the SHA-256 of every inline script Astro generates into a Caddy snippet (`dist/csp.caddy`); no
  `'unsafe-inline'`. UNVERIFIED: whether the ALTCHA widget needs `worker-src blob:` (kept above until tested, removed if
  not) and whether Astro 5's own CSP support can replace the custom hash step (P18.2 spike).
- API responses add `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`.
- Static assets: hashed filenames, `Cache-Control: public, max-age=31536000, immutable`; HTML `max-age=0, must-revalidate`.
- `/downloads/launcher/*` (PUBLIC_MODE): `Content-Disposition: attachment`, checksum on the page.

### 5.8 Captcha: **ALTCHA** (self-hosted proof-of-work), chosen
| Option | For | Against |
|---|---|---|
| **ALTCHA** (MIT widget; server verification = HMAC + SHA-256, ~40 lines of Rust, or the published Rust crate after review) | fully self-hosted: no third-party request, no cookies, no tracking → strict CSP and no consent banner; no image puzzles (accessible, WCAG 3.3.8); free | proof-of-work slows bots but does not stop a determined, well-resourced one |
| Cloudflare Turnstile | strong bot signal, free | third-party script + request on every form, data to Cloudflare, CSP must allow `challenges.cloudflare.com`, needs a privacy-policy entry |
| hCaptcha | strong, privacy-leaning | third-party, image puzzles for some users (accessibility), free tier limits |
| Self-built puzzle | none | reinventing; weak |
Justification: the site's risk is low-value spam registrations; ALTCHA plus email verification plus §5.5 rate limits
covers it without sending player data anywhere. Difficulty (`maxnumber`) is a config value; if abuse appears, raise it
or switch the verifier to Turnstile behind the same `/v1/captcha/*` interface (a config switch, no page changes).

### 5.9 Email
`bb-api` sends via SMTP (`lettre`, STARTTLS/TLS required) through a configurable relay (owner gate in P18.5: provider
choice, SPF/DKIM/DMARC records for the domain). Plain-text + simple HTML templates (our wordmark as text, no remote
images), `List-Unsubscribe` not needed (transactional only). Local dev/tests use **Mailpit** as the SMTP catcher.
Templates: verify, already-registered, reset, password-changed, email-change-confirm, email-changed-notice,
delete-scheduled.

---

## 6. SEO, performance, analytics, i18n

### 6.1 SEO
- Unique `<title>` ("Mystic Enchantments · Bronzebeard") and meta description (= front-matter summary) per page;
  canonical URL; `sitemap-index.xml` via `@astrojs/sitemap` (only indexable routes of §2.2, published features only);
  `robots.txt` with sitemap line and disallows for `/account/`, `/armory/character/`, `/armory/guild/`, `/api/`.
- OpenGraph + Twitter card tags; OG images generated at build (1200×630, our template: dark stone, title in Cinzel,
  category emblem) — no game screenshots.
- Structured data (JSON-LD): `WebSite` (+ `SearchAction` not used), `Organization` (name only, no logo of others),
  `NewsArticle` on posts, `FAQPage` on FAQ, `BreadcrumbList` on feature/news pages.
- Clean URLs with trailing slash, 301 from non-slash; `hreflang` once a second locale exists.

### 6.2 Performance budget (mobile, Lighthouse "Slow 4G", per page type)
| Metric | Budget |
|---|---|
| Lighthouse Performance / Accessibility / Best Practices / SEO | **≥ 90 each** (target 95+); Accessibility 100 on templates |
| LCP | ≤ 2.0 s (hero image ≤ 120 KB AVIF at 1280 w, preloaded) |
| CLS | ≤ 0.05 |
| INP | ≤ 200 ms |
| JS shipped | 0 KB on static pages; ≤ 40 KB gz per island page (status/armory/account) |
| CSS | ≤ 30 KB gz total |
| Fonts | ≤ 160 KB first view (Inter variable subset + Cinzel 600) |
| Total first-view weight | ≤ 500 KB Home, ≤ 300 KB other pages |
Enforced by Lighthouse CI assertions and a bundle-size check in CI (P18.3); Caddy serves zstd/gzip for text.
**CHANGED (P20 redesign, 2026-11-13):** CSS ≤ 38 KB gz total **and ≤ 18 KB gz per page** (the shop and account redesign
CSS is route-split: only `/shop/*` and the auth/account pages load it); JS ≤ 45 KB gz on the `/shop/*` commerce pages
(product pictures, hero carousel, cart drawer; the 3D viewer and the cart drawer load on demand and are not counted),
40 KB elsewhere. Reason and numbers: `docs/evidence/P20-redesign-report.txt`.

### 6.3 Analytics and privacy
- **No client-side analytics** in v1: no scripts, no cookies besides `__Host-bb_session` (strictly necessary → no
  consent banner).
- Traffic numbers come from Caddy access logs (IPs truncated to /24 and /48 at write time, query strings dropped, 14-day
  retention), summarised by GoAccess on the server for the owner. If more is wanted later: self-hosted, cookieless
  GoatCounter or Plausible CE (D-entry first).
- Data the site/API keeps (rendered into `/privacy/`): account name, email, salt+verifier (no password), created/last
  login, web/launcher sessions (hash, device name, truncated IP, timestamps), rules acceptance, privacy settings,
  pending tokens (hashed), audit events (login success/failure, password/email changes) for 90 days, status samples
  (no personal data).

### 6.4 i18n readiness
- English only at launch; Astro i18n routing configured with `defaultLocale: "en"`, `prefixDefaultLocale: false`, so
  `/de/...` etc. can be added without changing English URLs.
- All UI strings in `src/i18n/<locale>.json` (ICU message format), no strings in components; content collections allow
  `content/<collection>/<locale>/...` with fallback to English and a "not translated yet" note.
- Dates/numbers via `Intl` with the page locale; server times shown in realm time **and** the visitor's local time
  (realm time zone = config). API error `code`s are translated client-side; API `message` is English fallback only.
- Launcher strings and website strings share keys for common terms (status, account) through the token/i18n package
  proposed in §3.1.

---

## 7. Testing and deployment

### 7.1 Tests
| Level | What | Tool |
|---|---|---|
| Unit — content | Zod schemas; inventory parser on the real `docs/feature-inventory.md` and on fixtures (each status value, malformed rows, merged IDs); proof gate (VERIFIED/AUTO-VERIFIED pass; UNTESTED/LOADS/PARTIAL/NEEDS-HUMAN/MISSING/N/A-BB blocked; missing evidence file blocked); news.json export matches LAUNCHER §2.5 schema | `vitest` |
| Unit — components | Svelte islands (beacon states, forms validation/errors, toasts, tabs keyboard) | `vitest` + `@testing-library/svelte` |
| Unit — API | SRP6 known-answer vectors; register/verify/login/reset/change flows; rate limiter; CSRF (missing/wrong token, wrong Origin, form content type); cookie flags; enumeration (forgot/resend/register-email identical responses + similar timing); armory privacy (hidden = 404, roster filtering, GM excluded); log redaction | `cargo test` in `server/api`, test MySQL schema |
| E2E | Playwright against `astro preview` + a local `bb-api` + a seeded test DB (`bb_auth_test`, `bb_characters_test`, `bb_web_test` in WSL MySQL; fixture characters/guilds) + Mailpit: register → read mail → verify → login → change password → old sessions gone → forgot → reset → logout; captcha required after 3 bad logins; 6 fast bad logins → 429 shown; armory search/character/guild + hidden character 404; status page with API up/down (beacon "Unknown"); feature catalog contains only gated pages | `@playwright/test` (Chromium, Firefox, WebKit; mobile viewport 390×844) |
| Accessibility | axe on every route template (0 serious/critical); keyboard-only script per form; reduced-motion snapshot; contrast table check (T-CONTRAST) | `@axe-core/playwright`, token build |
| Visual | screenshot diffs of templates at 390/768/1280 px | Playwright snapshots |
| Links / HTML | internal + external link check, HTML validity, no `dist/` client files (rule 1.4.1, `check-dist.ts`) | `lychee`, `html-validate` |
| Performance/SEO | Lighthouse CI on Home, Features index, a feature page, News post, Status, Register with §6.2 assertions | `@lhci/cli` |
| Security (staging) | OWASP ZAP baseline scan (0 high/medium), header check (Mozilla Observatory A+ equivalent rules, run locally), `testssl.sh` (no weak protocols/ciphers), `npm audit`/`cargo deny` | ZAP, testssl.sh |

Tests never use client files or real player data; fixtures are synthetic.

### 7.2 Deployment with P17
- Hosts (P17.1): the same Linux server runs Caddy, `bb-api`, authserver, worldserver, MySQL (localhost only, P17.3).
  Website vhost `<domain>` (and `staging.<domain>`); the update feed is **not** on these vhosts (tailnet-only while it
  holds client files, LAUNCHER §5).
- Caddy (systemd): automatic TLS (Let's Encrypt; HTTP-01 or TLS-ALPN), HSTS, headers §5.7, `file_server` from
  `/srv/bronzebeard/website/current`, `handle /api/*` → `reverse_proxy 127.0.0.1:8787`, rewrites for armory/account
  shells, `handle_errors` → our 404/5xx pages, `rate_limit` (Caddy plugin; UNVERIFIED: build Caddy with the
  `caddy-ratelimit` module via xcaddy, recorded in P17.2), access log format §6.3.
- `bb-api` (systemd, `DynamicUser`/dedicated user, `ProtectSystem=strict`, env file outside git per `BB_ENV_FILE`),
  listening on 127.0.0.1 only; secrets (DB passwords, HMAC keys, SMTP) in `/etc/bronzebeard/api.env` mode 600.
- Environments: **dev** (WSL, `astro dev` + local API + Mailpit), **staging** (`staging.<domain>`, behind tailnet or
  Caddy basic auth, `noindex` header, test realm DB, staging build shows unproven feature pages with banners),
  **prod** (`PUBLIC_MODE` only after P17.6).
- Release flow (same shape as P17.5): tag `website-vX.Y.Z` → CI builds `dist/` (+ `csp.caddy`, `news.json`) → all tests
  §7.1 → artefact uploaded to `/srv/bronzebeard/website/releases/<version>/` → staging switch → smoke (Playwright
  `@smoke` subset against staging) → prod switch = atomic symlink `current → releases/<version>` + `caddy reload`.
  Keep the last 5 releases; **rollback = point `current` back + reload** (< 1 min). `bb-api` releases follow the server
  release pipeline (DB migration backup first, `80-backup.sh`).
- Content-only changes (news) use the same pipeline; a news post with `launcher: true` also triggers the feed news
  publish via `bb-publish` (separate, signed).
- Monitoring (P17.4): uptime check on `/` and `/api/v1/health`, certificate expiry alert, 5xx rate, registration and
  login-failure rates (abuse alert), status sampler heartbeat.

---

## 8. Milestones and acceptance tests

Evidence for each goes to `docs/evidence/P18.x-*`.

| Step | Deliverable | Acceptance (all must pass) |
|---|---|---|
| **P18.2** Stack + skeleton + mocks | D-entry "Astro 5 + Svelte 5 islands, `bb-api` backend, ALTCHA, dark-only, armory default visibility"; `website/` per §5.1 builds; shared token build (`design/tokens.json` → CSS for website + launcher UI); inventory loader + proof gate; base layout (nav, footer, 404); three static mocks W1/W2/W3 of Home, a feature page, News post, Status, Register; owner picks (D-entry) | T-BUILD: `npm ci && npm run build` clean on Windows and Linux. T-GATE-UNIT: gate unit tests green; a production build of today's inventory publishes 0 feature pages and the build report lists 42 blocked pages. T-CONTRAST: every pair in §3.2 recomputed by the token build, all ≥ target. T-DIST: `check-dist.ts` fails on a planted `.mpq`. CSP spike result recorded (hash step or Astro native). Owner decision recorded. |
| **P18.3** Pages + API | All routes of §2.2 in the chosen design; `bb-api` web extension §5.3–§5.6 (cookie sessions, CSRF, register/verify/reset/change, sessions/devices, privacy, export, delete, status history, armory); `bb_web` migrations; Mailpit dev setup | E2E suite §7.1 green in 3 browsers + mobile viewport against a local API. T-SRP: KAT vectors pass; API-created account logs in via the real client (screenshot of realm select) and a `65-account.sh` account logs in on the website. T-ENUM: register-with-used-email, forgot and resend give byte-identical responses for known vs unknown addresses. T-CSRF: cookie POST without/with wrong token or foreign Origin → 403. T-RATE: 6 fast wrong logins → 429 with `Retry-After`. T-STATUS: `61-stop.sh` → status page shows "Login server only"/"Offline" within 60 s; `60-start.sh` → "Online". T-ARMORY: hidden character → 404 and absent from guild roster/search. axe: 0 serious/critical on all templates. Lighthouse CI ≥ 90 (all four) on the local build. |
| **P18.4** Content | Feature MDX for every row that is VERIFIED/AUTO-VERIFIED at that time (the rest stay as drafts, blocked); timeline with all live-era items of §2.3.4 and ticked restoration milestones; ≥ 3 news posts (launch of the site, restoration status, how to connect); Rules, FAQ, Discord, Bug report, Legal/Privacy texts (owner-supplied legal text); original art set + `PROVENANCE.md`; launcher news export | T-GATE: production build contains no feature page whose rows are not VERIFIED/AUTO-VERIFIED with an existing evidence file (automated, plus manual review list). T-NUMBERS: every `numbers[].value` found in its cited source. T-TIMELINE: every live-era item has a `sources[]` entry pointing at an existing `refs/bronzebeard-live/` file; approx/unverified items render with the approximate style. T-NEWSFEED: exported `news.json` validates against LAUNCHER §2.5 and is accepted by the launcher's news parser test. T-ART: no file in `dist/` without a PROVENANCE entry; reverse-image spot check of hero/emblems recorded. Link check clean. |
| **P18.5** Deploy with P17 | Caddy vhosts staging + prod config in repo (no secrets), `bb-api` systemd unit, TLS, headers, rate limits, captcha live, SMTP relay + SPF/DKIM/DMARC (owner gate), monitoring hooks, rollback procedure in RUNBOOK | Staging URL: ZAP baseline 0 high/medium; header check passes all §5.7 headers (HSTS, CSP without `unsafe-inline`, COOP, etc.); `testssl.sh` no findings above "low"; Lighthouse ≥ 90 on the 6 pages of §6.2 against staging; real email verification and reset delivered to an external mailbox (headers show SPF/DKIM pass); rate limits observed through Caddy. Rollback drill: deploy vN+1, roll back to vN in < 1 min, recorded. E2E-W1 (on staging): fresh browser → register → verify → login → download page (if `PUBLIC_MODE`) or connect page → launcher login with the same account (LAUNCHER P16.5) → in game; recorded. Public prod switch only after P17.6 is recorded. |

Open items (each `UNVERIFIED:` until settled): P17.6 public-operation decision and "Warcraft" trademark wording; armory
default visibility (opt-out vs opt-in); in-game screenshot use; bug tracker location; SMTP provider; Caddy rate-limit
module build; ALTCHA `worker-src` need; CoA-added `account` columns; custom item names source for the armory; whether
the repo (and thus evidence links) becomes public.
