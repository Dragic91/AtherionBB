# server/feed — the private update feed host (LAUNCHER.md §3.2, §5)

The feed is a static folder (`E:\Bronzebeard\feed\`, outside git) written by `bb-publish` and served by
Caddy on the owner's main PC. It holds client files (`origin: client`), so it is **private** (D-011):
loopback + the LAN address only, and every path except `/launcher/*`, `/news/*`, `/keys/*` needs a
token. Never expose it to the internet, never forward a router port to it.

## Tokens (P16.5)
| Token | Where it comes from | How Caddy checks it |
|---|---|---|
| **Feed token** (`bbf_…`, per device, 30 days, scoped to channels) | issued by bb-api at launcher login (`POST /v1/auth/login`), rotated with `POST /v1/feed/token`, revoked by logout | `forward_auth 127.0.0.1:8095 { uri /v1/feed/authorize; copy_headers X-Bb-Account }`: 204 → served, 401 = missing / invalid / expired / revoked, 403 = `channels/<c>.json` of a channel the account may not read (Live = `stable` for everyone, PTR = `test` for staff, `feed.test_accounts`) |
| **Static device token** (owner bootstrap, fallback) | `secrets\feed-tokens.env` (`-NewToken`) | generated `@needs_token` matcher: a request with one of these tokens skips the API, so the owner's PCs keep updating while bb-api is down (session feed tokens then fail; UNVERIFIED: Caddy answers 502, not tested with bb-api stopped) |

Request flow: public prefix → served; static device token → served; anything else → bb-api decides. Proof (no token
401, bogus 401, session feed token 200 on `channels/test.json`, old token after rotation 401, after logout 401):
`docs/evidence/P16.5-launcher-api-tests.txt` (`launcher/tests/p165-live.ps1 -Feed http://127.0.0.1:8380/`).

| File | What |
|---|---|
| `Caddyfile` | GET/HEAD only, no dot-files (`.publish-cache.json` holds local paths), static-token matcher + `forward_auth` to bb-api, `no-store` for channels/realm/news/keys, `immutable` for releases/objects/history, Range supported, no compression, access log without query strings and without the `Authorization` header |
| `start-feed.ps1` | checks the pinned `caddy.exe` hash, generates the token matcher from the token file (optional now), `-Api` = bb-api address (loopback only, default `127.0.0.1:8095`), binds 127.0.0.1 + the private LAN address (never 0.0.0.0), validates the config, runs Caddy in the foreground or `-Background` (`-Stop` ends it) |

## Paths (outside the repo)
| Path | What |
|---|---|
| `E:\Bronzebeard\tools\caddy\v2.11.7\caddy.exe` | Caddy v2.11.7 (2026-10-03), zip SHA-512 checked against `caddy_2.11.7_checksums.txt` (kept beside it); exe SHA-256 pinned in `start-feed.ps1` |
| `E:\Bronzebeard\feed\` | feed root (`channels/`, `releases/`, `history/`, `objects/`, later `realm/`, `news/`, `keys/`, `launcher/`) |
| `E:\Bronzebeard\secrets\feed-tokens.env` | one `device=token` per line; delete a line + restart = revoke |
| `E:\Bronzebeard\secrets\feed-tokens.caddy` | generated matcher (contains the tokens; never commit) |
| `E:\Bronzebeard\feed-logs\` | `access.log` (rolled 10 MiB × 5), `caddy.err.log`, `caddy.pid` |

## Use
```powershell
cd E:\Bronzebeard\repo\server\feed
.\start-feed.ps1 -NewToken laptop      # optional static device token (owner bootstrap); signed-in launchers use their feed token
.\start-feed.ps1 -Background           # http://127.0.0.1:8380/ and http://<LAN IP>:8380/
.\start-feed.ps1 -Stop
.\start-feed.ps1 -LoopbackOnly         # this PC only
```
Launcher setting `feedUrl`: `http://127.0.0.1:8380/` on this PC, `http://<LAN IP>:8380/` on another PC in the house.
(The launcher accepts plain http only for loopback / private LAN / tailnet addresses.)

## Owner tasks (need admin / a decision)
1. **Firewall**: the "Ethernet" network profile is *Public*. To reach the feed from another PC, set it to *Private*
   and allow TCP 8380 from the LAN only, e.g. (admin PowerShell):
   `New-NetFirewallRule -DisplayName "Bronzebeard feed (LAN)" -Direction Inbound -Protocol TCP -LocalPort 8380 -RemoteAddress LocalSubnet -Action Allow -Profile Private`
2. **Run as a service** (survives logoff/reboot): e.g. a Task Scheduler task "At startup" running
   `powershell -NoProfile -ExecutionPolicy Bypass -File E:\Bronzebeard\repo\server\feed\start-feed.ps1` (foreground mode).
3. **TLS** (spec §5 wants TLS on every non-loopback hop): install Tailscale and serve the feed with the tailnet
   certificate (`https://<host>.<tailnet>.ts.net`), or `tls internal` with the launcher's `feedCaPin`. The launcher side of
   `feedCaPin` is done and tested live against a scratch Caddy (audit L3, `docs/evidence/P16-L3-feed-ca-pin.txt`): give the
   https site `tls { issuer internal { sign_with_root } }` (Caddy's default chain never includes the root), then
   `.\ca-pin.ps1` prints the pin (Caddy root, `%APPDATA%\Caddy\pki\authorities\local\root.crt` by default) for `feed.json` /
   the launcher settings. This Caddyfile still serves http; until the owner switches it, device and feed tokens travel in
   clear text on the home LAN.
4. **Stop / start order**: bb-api (WSL, `85-api.sh start`) should run before signed-in launchers update; without it only   static device tokens work.

## Publishing elsewhere (P17)
`bb-publish sync --feed E:\Bronzebeard\feed --to <dir | user@host:/srv/bronzebeard/feed> --keys launcher\keys\feed-keys.pub.json`
verifies the feed, then copies objects → releases → history → realm/news/keys/launcher → channels (last), never deletes,
never sends dot-files. On Linux: `server/scripts/90-publish.sh sync …` (refuses signing commands on the server).

Launcher self-update (P16.6): `launcher/<channel>/update.json` + `launcher/files/<installer>` (+ `.sig`) are public like `/launcher/*`
always was (no token; the minisign signature inside is what the app trusts). `/downloads/launcher/*` (the path D-011 names) is the
same tree (Caddyfile `uri strip_prefix /downloads`). Written by `bb-publish launcher-publish` (launcher/IMPLEMENTATION-NOTES 87).
