# server/feed — the private update feed host (LAUNCHER.md §3.2, §5)

The feed is a static folder (`E:\Bronzebeard\feed\`, outside git) written by `bb-publish` and served by
Caddy on the owner's main PC. It holds client files (`origin: client`), so it is **private** (D-011):
loopback + the LAN address only, and every path except `/launcher/*`, `/news/*`, `/keys/*` needs a
device token. Never expose it to the internet, never forward a router port to it.

| File | What |
|---|---|
| `Caddyfile` | GET/HEAD only, no dot-files (`.publish-cache.json` holds local paths), token check, `no-store` for channels/realm/news/keys, `immutable` for releases/objects/history, Range supported, no compression, access log without query strings and without the `Authorization` header |
| `start-feed.ps1` | checks the pinned `caddy.exe` hash, generates the token matcher from the token file, binds 127.0.0.1 + the private LAN address (never 0.0.0.0), validates the config, runs Caddy in the foreground or `-Background` (`-Stop` ends it) |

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
.\start-feed.ps1 -NewToken laptop      # prints a new device token once; paste it into the launcher (Game folders → Device token)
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
   certificate (`https://<host>.<tailnet>.ts.net`), or `tls internal` with the launcher's `feedCaPin`. Neither is wired
   yet (P16.5/P16.6); until then the device token travels in clear text on the home LAN.

## Publishing elsewhere (P17)
`bb-publish sync --feed E:\Bronzebeard\feed --to <dir | user@host:/srv/bronzebeard/feed> --keys launcher\keys\feed-keys.pub.json`
verifies the feed, then copies objects → releases → history → realm/news/keys/launcher → channels (last), never deletes,
never sends dot-files. On Linux: `server/scripts/90-publish.sh sync …` (refuses signing commands on the server).
