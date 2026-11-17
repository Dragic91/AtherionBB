# bb-api — Bronzebeard accounts / realm / armory / content API

One Rust service (axum 0.8 + sqlx 0.8, MySQL) shared by the **launcher** (bearer tokens, LAUNCHER.md §2.3.1 +
the two 2026-11-11 addenda) and the **website** (cookie session + CSRF, WEBSITE.md §5.3–§5.9). Plan steps P16.5 and
the API half of P18.5. It listens on **127.0.0.1:8095** only; Caddy terminates TLS in front of it.

```
server/api/
├── Cargo.toml, Cargo.lock      workspace; every dependency pinned exactly, all ≥ 2 weeks old on 2026-11-11
├── crates/bb-srp6/             AzerothCore SRP6 port (+ minimal 3.3.5a logon client for tests)
├── crates/bb-api/              the service (src/routes/*), integration tests (tests/)
├── migrations/                 bb_web schema (sqlx migrations, applied by `bb-api migrate` / on start)
├── sql/grants.sql.in           least-privilege MySQL user bb_api (column-level grants)
├── sql/test-db.sql.in, sql/test-core-schema.sql   disposable schema bb_api_test for tests
├── core-kat/srp6_kat.cpp       known-answer harness linked against the CORE's libcommon.a
├── data/breached-passwords.txt refused passwords
├── deploy/bb-api.service       systemd unit (P17)
└── api.env                     secrets (gitignored, mode 600, made by `85-api.sh init`)
```

## Run (WSL dev)

```bash
cd ~/bronzebeard/server            # or /mnt/e/Bronzebeard/repo/server
./scripts/85-api.sh init           # api.env: BB_API_DB_PASS, BB_API_MASTER_KEY, BB_API_TEST_DB_PASS (random)
./scripts/85-api.sh grant          # sudo mysql: schema bb_web + user bb_api (sql/grants.sql.in)
./scripts/85-api.sh build          # rustup if needed → cargo build --release → $INSTALL_DIR/bin/bb-api
./scripts/85-api.sh start          # tmux session "bb-api", log $RUN_DIR/logs/api.log, migrates bb_web
./scripts/85-api.sh status         # health + realm status
./scripts/85-api.sh stop           # SIGINT → graceful shutdown (in-flight requests drain)
./scripts/85-api.sh test-db && ./scripts/85-api.sh test --live --evidence ../docs/evidence/P16.5-api-tests.txt
```
Build output lives in `$HOME/bb-api-target` (ext4), not on the Windows drive. Config:
`server/conf/api.overrides.toml` (copy of `api.overrides.toml.example`; every key optional). DB host/port/schema names,
REALM_ID, AUTH_PORT and RUN_DIR come from `server/bronzebeard.env` — bb-api reads that file itself
(`BB_ENV_FILE`) and never logs secrets. Logs: plain text, or JSON lines with `BB_API_LOG_FORMAT=json`; access
lines carry method, path (no query string), status, latency.

## Endpoints

All JSON (`{error:{code,message,field?,fields?,retryAfter?}}` on errors with WEBSITE §5.3 codes), `Cache-Control:
no-store` unless noted, also reachable under an unstripped `/api` prefix. Auth: **B** = launcher bearer session,
**W** = web cookie (+ Origin + `X-CSRF-Token` + JSON body on non-GET), **–** = public. A bearer header always wins
over a cookie.

| Area | Endpoints |
|---|---|
| meta | `GET /v1/health` · `GET /v1/captcha/challenge` (ALTCHA, 30/min/IP) |
| launcher auth | `POST /v1/auth/login` {account,password,deviceId,deviceName,otp?,recoveryCode?} → session + feedToken + account · `POST /v1/auth/logout` (B) · `POST /v1/auth/refresh` (B, session rotation) · `GET /v1/auth/session` (B or W; csrfToken for W) |
| feed | `POST /v1/feed/token` (B, rotate) · `GET|POST /v1/feed/authorize` (Caddy forward_auth: 204 / 401 / 403 for an ungranted `channels/<c>.json`) · `GET /v1/feed/channels` (Live=stable, PTR=test; staff get test) |
| launch (P21) | `POST /v1/launch/ticket` (B only) {realmId?} → {account, ticket, realmId, realmName, expiresAt, ttlSecs}: one-time game login ticket, see "Launch tickets" below |
| bug reports | `POST /v1/bugs` (B or W) {category: gameplay\|quest\|item\|npc\|launcher\|website\|other, title 5–120, body 10–8000, characterGuid?, zone?, clientVersion?, launcherVersion?, diagnostics? (JSON object ≤ 32 KiB)} → 201 {id, status, createdAt}; 96 KiB body limit; `[bugs]` 5/h + 20/day per account · `GET /v1/bugs/mine` → {reports:[{id, category, title, body, character, zone, clientVersion, launcherVersion, source, diagnosticsAttached, status: open\|confirmed\|fixed\|wontfix, staffNote, createdAt, updatedAt}]} (newest 50) · staff (gmlevel ≥ `bugs.staff_min_gmlevel`, default 2, or `bugs.staff_accounts`): `GET /v1/bugs/admin?status=&category=&account=&page=` → {page, pageSize, total, reports:[… + account, accountId, characterGuid, diagnostics]} · `PATCH /v1/bugs/admin/{id}` {status?, staffNote?} |
| web auth | `POST /v1/auth/web/login` (captcha from the 3rd failure; otp?/recoveryCode? like the launcher login) · `POST /v1/auth/web/logout` (W) |
| account | `POST /v1/account/register` · `/verify-email` · `/verify-email/resend` · `/password/forgot` · `/password/reset` · `/password/change` · `/email/change` · `/email/confirm` · `GET /v1/account` · `POST /v1/account/rules/accept` · `GET /v1/account/sessions` · `DELETE /v1/account/sessions/{id}` · `POST /v1/account/sessions/revoke-others` · `GET|PATCH /v1/account/privacy` · `GET /v1/account/export` · `POST /v1/account/delete` · `/delete/cancel` |
| two-factor | `GET /v1/account/2fa` → {enabled, enabledAt, pending, recoveryCodesLeft} · `POST /v1/account/2fa/setup` → {secret (base32), otpauthUri, issuer, account, digits, period, algorithm} (pending until confirmed; 409 `2fa_enabled`) · `POST /v1/account/2fa/confirm` {code} → {enabled, enabledAt, recoveryCodes[10]} (shown once) · `POST /v1/account/2fa/disable` {password, code \| recoveryCode} → 204. Logins of a 2FA account without a valid code: 401 `otp_required` (with `field` = `otp`/`recoveryCode` when the sent code was refused). See "Two-factor authentication" below |
| characters | `GET /v1/account/characters` (class/race/level/zone/guild/played/gold/pending services) · `GET /v1/account/characters/deleted` · `POST /v1/account/characters/{guid}/services` {rename\|customize\|faction\|race} · `POST …/{guid}/delete` {confirmName} · `POST …/{guid}/restore` · `POST …/{guid}/unstuck` (hearthstone bind point, 30 min cooldown) · `GET /v1/account/stats` · `GET /v1/account/friends` (friend lists + presence) |
| realm | `GET /v1/realm/status` (15 s cache, `public, max-age=15`) · `GET /v1/realm/status/history?range=24h\|7d` |
| armory | `GET /v1/armory/search?q=&type=character\|guild` · `GET /v1/armory/characters/{name}` · `GET /v1/armory/guilds/{name}` |
| world DB | `GET /v1/db/search?type=item\|quest\|npc\|spell\|zone&q=&page=` · `GET /v1/db/{items\|quests\|npcs\|spells\|zones}/{id}` (`public, max-age=300`) |
| content | `GET /v1/content/{news\|patch-notes\|timeline\|dev-feed}` from `website/dist-feed` (patch notes / dev feed fall back to news items by category) |
| dev only | `GET /__dev/outbox` (alias `/__mock/outbox`), `POST /__mock/reset`, `POST /__mock/launcher-device` — mounted only with `dev.endpoints = true` (loopback + outbox mail), fixture reset only on `*_test` schemas |

Realm status: `online` = realmlist row not flagged offline **and** the worldserver refreshed `uptime` within
3 × UpdateUptimeInterval; `authOnline` = TCP connect to the authserver; players = `characters.online` minus GM
accounts. The website's beacon maps these to Online / Login server only / Offline.

## Passwords: SRP6 exactly like the core

`crates/bb-srp6` ports `Acore::Crypto::SRP6` (`src/common/Cryptography/Authentication/SRP6.{h,cpp}`) and the rules of
`AccountMgr::CreateAccount` / `ChangePassword`: `v = g^H(s‖H(UPPER(user)":"UPPER(pass))) mod N`, g = 7, the core's N,
little-endian 32-byte salt/verifier, `Utf8ToUpperOnlyLatin` (only a–z change), caps counted in code points
(account 17, password 16, email 255). New accounts are inserted with the core's `LOGIN_INS_ACCOUNT` columns
(username, salt, verifier, expansion, reg_mail, email upper-cased, joindate NOW()) plus the realmcharacters init row.
The password exists only in request memory (`zeroize`d); pending registrations store salt + verifier, never the
password. Proof (docs/evidence/P16.5-api-tests.txt):
1. `bb-srp6/tests/core_vectors.rs`: 6 verifiers made by the core's own `MakeRegistrationData` (harness
   `core-kat/srp6_kat`, linked against the pinned build's `libcommon.a`) reproduced byte-for-byte.
2. `tests/api.rs`: an account registered through the API is accepted by the core's `SRP6::CheckLogin`, and the
   core's `VerifyChallengeResponse` accepts the Rust client's proof (K and M2 identical).
3. `tests/live.rs` (`--live`): API-made BBTEST account logs in to the **running authserver 127.0.0.1:3724**, wrong
   password refused, password changed through the API works there; an account made by the core
   (`65-account.sh` → worldserver console) logs in through `/v1/auth/web/login` and `/v1/auth/login`. All BBTEST
   accounts and their rows are deleted afterwards.

Website note: passwords for new accounts must be printable ASCII (the client can type and upper-case those
identically); login accepts anything ≤ 16 code points, like the authserver.

## Data and least privilege

* MySQL user **bb_api** (`sql/grants.sql.in`): column-level SELECT on the auth/character columns it reads; INSERT on
  `account` (the CreateAccount columns) and `realmcharacters`; UPDATE only `account.salt/verifier/email`,
  `realmcharacters.numchars`, `characters.at_login` and the CharDelete columns; SELECT on `item_template`,
  `quest_template`, `creature_template`; full rights on its own schema **bb_web**. No DELETE anywhere in the core DBs.
* **bb_web** (`migrations/0001_bb_web.sql`): registration, account_profile, hidden_character, session, feed_token,
  email_token, captcha_used, status_sample, audit_log. Tokens stored as SHA-256 only; IPs only as /24 or /48.
* Every statement is prepared with bound parameters. Schema names come from validated config
  (`[A-Za-z0-9_]{1,64}`, back-quoted); LIKE input is escaped; result sets are capped (armory 25, world DB 25/page,
  20 pages).
* DBC names (zones, races, classes, skills, achievement points, spells) come from the server's own DataDir/dbc,
  checked against the 3.3.5a field counts (a foreign layout disables that table instead of showing wrong names).

## Security summary

Rate limits (in-memory sliding windows, WEBSITE §5.5): login 5/min per IP /24 and per account, exponential lockout
after 10 failures (1/5/15/60 min), captcha from failure 3 (web); register 3/h + 20/day per IP; mail-triggering
calls 3/h per address + 10/h per IP (still 202); password/email/delete 5/h per account; captcha 30/min; armory/DB
search 30/min; reads 120/min; character services 10/h. 429 carries `Retry-After` (the full window). Enumeration:
register-with-used-email, forgot and resend answer byte-identically. Cookies `__Host-bb_session; HttpOnly; Secure;
SameSite=Lax; Path=/` (7 d idle / 30 d absolute, rotated on password change); CSRF = Origin/Referer allow-list +
`X-CSRF-Token` = HMAC(key, session id) + JSON-only bodies. CORS only for `cors.origins`. Headers on every response:
CSP `default-src 'none'; frame-ancestors 'none'`, nosniff, DENY, no-referrer, CORP same-origin, Permissions-Policy.
Body limit 16 KiB, 15 s request timeout, X-Forwarded-For honoured only from `trusted_proxies`, graceful shutdown on
SIGINT/SIGTERM. Banned accounts can use the website (status page) but get `403 locked` for launcher logins, feed
tokens and email change; `account.locked` (the core's IP lock) is enforced for launcher logins.

## Two-factor authentication

Contract and scope: `docs/systems/TWO-FACTOR.md`. Optional TOTP (RFC 6238: HMAC-SHA-1, 6 digits, 30 s, ±1 step) for the
**website and launcher sign-in only**; the game login and the core's `account.totp_secret` are untouched (the 3.3.5a client
cannot send a token). `src/totp.rs` (hmac + sha1, no auth framework; RFC 6238/4226 vectors in its unit tests),
`src/routes/two_factor.rs`, migration 0007 (`account_totp`: secret sealed with ChaCha20-Poly1305 under `Keys::totp`, a key
derived from `BB_API_MASTER_KEY`, AAD = account id; `enabled_at`; `last_step`, so a code never works twice;
`account_recovery_code`: 10 one-time codes as HMAC-SHA-256 under `Keys::recovery`). A wrong code counts as a failed login
(lockout, web captcha); audit events `2fa_enabled`, `2fa_disabled`, `2fa_disable_failed`, `login_otp_failed`,
`recovery_code_used`. Changing `BB_API_MASTER_KEY` makes the sealed secrets unreadable: logins of 2FA accounts then fail
closed (503) until the key is restored. Tests: `tests/two_factor.rs`.

## Launch tickets (P21 automatic game login)

Contract: `docs/systems/LAUNCHER.md` §2.3.2. `POST /v1/launch/ticket` takes the launcher's bearer session (a cookie session
gets 401) and returns a ticket of 128 random bits as 26 upper-case base32 characters, valid `launch.ticket_ttl_secs`
(default 60, DB clock). Nothing stores the ticket: bb-api INSERTs a fresh salt + the SRP6 verifier of (ACCOUNT, TICKET)
into the core's `account_launch_ticket` (INSERT-only grant, `sql/grants.sql.in`) and the ticket's SHA-256 into
`bb_web.launch_ticket` (migration 0004, audit). The authserver (core branch `bb/autologin`) claims the newest valid row on
the next logon challenge, uses it instead of the password verifier and deletes every ticket of the account, so a ticket
works exactly once. Bound to the realm this API serves (`realm.id`; any other `realmId` → 400 `invalid_realm`) and the
account of the session; banned → 403 `locked`. Rate limits: 6/min and 60/h per account, 20/min per IP (`[launch]`
`per_account_per_min`, `per_account_per_hour`, `per_ip_per_min`). Audit events `launch_ticket` / `launch_ticket_refused`.
`[launch] tickets_enabled = false`, or a core without the table, answers 503 `unavailable` and the launcher falls back to
the client's login screen. Tests: `tests/launch.rs` (issue, use once with a full SRP6 logon through the core's statements,
replay refused, newest wins, expiry, wrong realm, rate limit, auth required, disabled, never logged).

## Character services

Rename / customize / faction / race set the core's `at_login` flags (`CHAR_UPD_ADD_AT_LOGIN_FLAG`) only while the
character is offline; the client offers the change at character select. Soft delete mirrors `CharDelete.Method = 1`
(`CHAR_UPD_DELETE_INFO`) and restore mirrors `HandleCharacterDeletedRestoreHelper` (< 10 characters, name free,
within `CharDelete.KeepDays`). Because the worldserver keeps guilds, groups and its character-name cache in memory,
delete/restore require the account to be out of the world and the character to have no guild, group or arena team.

**Unstuck** (`POST /v1/account/characters/{guid}/unstuck`, `accounts.unstuck_enabled`, `unstuck_cooldown_secs` = 1800) does
what the core's `.unstuck` does for an offline player (cs_misc `HandleUnstuckCommand`): reads `character_homebind`
(CHAR_SEL_CHARACTER_HOMEBIND) and writes it with CHAR_UPD_CHARACTER_POSITION (orientation 0, transport and taxi path
cleared). Only while the character is offline and the account is out of the world; `409 character_online`,
`409 no_homebind`, `429 cooldown` + `Retry-After` (last use per character in `bb_web.character_unstuck`, migration 0005),
404 for another account's character. Needs the grants in `sql/grants.sql.in` (re-run `85-api.sh grant`).

## Switching the launcher and website from mocks

* **Website**: nothing in the API contract changes. Point the dev proxy / `dev/serve.mjs --api` / Caddy
  `reverse_proxy` at `127.0.0.1:8095` (the WEBSITE spec says 8787 — that is the mock's port; production Caddy should
  use 8095: `handle_path /api/* { reverse_proxy 127.0.0.1:8095 }`). Set `web.origins` to the site origins and
  `email.mode = "smtp"` with the relay. Its Playwright account suite passes against the real API
  (`85-api.sh contract`, see evidence) once `tests/e2e/helpers.ts::login` waits for the login response before the
  test navigates (3 tests race the ~15 ms real login; the in-process mock answers in ~1 ms). Mock-only controls
  (`/__mock/realm`) are not available; realm states come from the real tables.
* **Launcher**: implement the client for `/v1/auth/login|session|logout|refresh`, `/v1/feed/token`, and use the
  returned feed token for the feed; API base `https://<host>/api` (or `http://127.0.0.1:8095` on the main PC).
  New in the addenda: `/v1/account/characters` (+ `/deleted`, `/{guid}/services|delete|restore`),
  `/v1/account/stats`, `/v1/account/friends`, `/v1/feed/channels`, `/v1/armory/*`, `/v1/db/*`,
  `/v1/content/*`. Caddy feed: `forward_auth 127.0.0.1:8095 { uri /v1/feed/authorize; copy_headers X-Bb-Account }`.

## Shop (P20)

Contract: `docs/systems/P20-shop-spec.md` (§8 purchase transaction, §9 payments, §11 endpoints; bb-api deviations are its
"CHANGED (api)" notes). Code: `crates/bb-api/src/shop/` (catalog, orders, wallet, payments, provider, mock, admin, integrity,
pricing, fixtures). **Off by default** (`[shop] enabled = false`): the live realm keeps today's behaviour until the owner turns it
on after the core's P20 migrations (P20.3) and deploy (P20.18).

* Endpoints `/v1/shop/*`: `config`, `catalog`, `offers/{sku}` (+`/preview`), `search/suggest`, `packs`, `wallet` (GET/PATCH),
  `ledger`, `orders` (GET/POST), `orders/{id}` (+`/cancel`, `/refund-request`, `/resend`), `gifts`, `wishlist[/{sku}]`
  (GET/PUT/DELETE), `notices` (+`/seen`), `checkout`, `payments[/{id}]`, `payments/webhook/{provider}` (64 KiB, signature only),
  `mock/checkout/{session}[/{action}]`, `admin/*` (orders, payments, wallets, audit, integrity, grant, give, refunds, redeliver,
  offers, rules, promos, lock/unlock, wipe-test).
* Money is append-only: every balance change is a `shop_ledger` row in the same transaction as the `shop_wallet` update; the
  hourly integrity job (and `GET /v1/shop/admin/integrity`) re-derives every wallet and reports, never fixes.
* Payments: provider adapter (`shop/provider.rs`), only the **mock** exists. It is refused at start unless `[server]
  environment` is not `production`, `[shop.payments] mock_ack = "NO-REAL-MONEY"` and every configured origin is loopback/LAN.
* Grants: `sql/grants-shop.sql.in`, applied by `85-api.sh grant` once the shop tables exist.
* Tests: `tests/shop.rs` (19 integration tests) + `src/shop/pricing.rs` against the shared vectors `tests/shop/vectors.json`
  (repo root). Isolated test schema: `BB_API_TEST_DB=bb_shop_test BB_API_TEST_USER=bb_shop_test ./85-api.sh test-db` (loads
  `sql/test-shop-schema.sql`), then `./85-api.sh test` with the same variables. Website e2e: `website/playwright.shop.config.ts`.

```toml
# dev / private test install only — a production config refuses the mock
[server]
environment = "dev"
[shop]
enabled = true
web_url = "http://127.0.0.1:4321"     # checkout return + mock TEST page base (through the site's /api proxy)
[shop.payments]
provider = "mock"
mock_ack = "NO-REAL-MONEY"
```

## Open items

* `UNVERIFIED:` at_login faction/race change with Warcraft Reborn classes, and the worldserver character cache
  after an API restore (name lookups may lag until restart) — in-game test needed; a console/SOAP bridge or an
  AzerothCore module ("server-side companion") would remove the cache caveat.
* Account deletion after the 14-day grace needs the ops job (P17); email via a real SMTP relay (owner gate P18.5).
* Screenshots gallery and chat bridge are launcher-local / Stage 2; presence = in-game friend lists only.
* Hardcore/Prestige/High-Risk armory badges stay empty until those systems are VERIFIED.
* Status history fills only while bb-api runs (gaps show as `samples: 0`).
