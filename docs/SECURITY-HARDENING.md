# Security hardening (P17.3) — prepared, not applied

Status 2026-11-14: scripts, configs and this procedure are ready and tested; **nothing is applied** on any host. Applying
changes network exposure, so it waits for the owner's P17.6 decision (operate publicly or not) and the dedicated server
(P17.1). Evidence: `docs/evidence/P17.3-security-prep.txt`.

| Piece | File | What it does |
|---|---|---|
| Audit (read-only) | `server/scripts/76-security.sh audit` (rules: `server/scripts/lib/security_audit.py`) | listening sockets, MySQL users/grants/bind/local_infile, authserver wrong-password policy, firewall/fail2ban presence; HIGH/MED/INFO/OK, exit 1 on any HIGH |
| Render (review) | `76-security.sh render [--dir D]` | writes the proposed configs to `$RUN_DIR/security/` — installs nothing |
| Firewall | `server/conf/security/nftables.conf.in` | default-deny inbound; 3724/8085 with per-source new-connection limits; 80/443 (Caddy); SSH only from `BB_SSH_ALLOW` or the tailnet; feed only on the tailnet interface; MySQL and bb-api never opened |
| fail2ban | `server/conf/security/fail2ban-jail.local.in`, `fail2ban-filter-authserver.conf` | jails `bronzebeard-authserver` (8 wrong passwords / 10 min → 1 h, growing to 1 week), `bronzebeard-authserver-banned`, `sshd` |
| Least privilege | rendered `mysql-cleanup.sql` | drops the `*_test` / `*_e2e` users and the realm user's `coa_test_%` grant **on the server only** |
| Authserver | rendered `authserver-wrongpass.conf` | proposed `WrongPass.MaxCount = 10`, `BanTime = 900`, `BanType = 0` (IP), `Logging = 1` |
| Apply (owner) | `76-security.sh apply` | refuses on WSL and without `BB_SECURITY_APPLY=P17.6-approved`; checks `nft -c`, installs, enables, reloads |

## 1. Findings on the dev PC today (audit, 2026-11-14)
- HIGH: none. MySQL listens on 127.0.0.1 only (3306 and 33060); bb-api on 127.0.0.1 only; root uses `auth_socket`;
  no anonymous or remote-host MySQL user; `bb_api` has column-level grants only (78 lines), no DDL, and DELETE only on
  `shop_wishlist` (documented in `server/api/sql/grants-shop.sql.in`); the realm user `bb` has ALL on its three schemas
  (needed: AzerothCore's updater runs DDL) plus `coa_test_%` (verification).
- MED: `WrongPass.MaxCount = 0` — AzerothCore's own wrong-password ban is off.
- INFO (dev-only, MED on a server): five test users × two hosts (`bb_api_test`, `bb_e2e`, `bb_preview_test`, `bb_shop_test`,
  `bb_vote_test`), `bb`'s `coa_test_%` grant, no nftables/fail2ban (the Windows firewall sits in front of WSL).

## 2. Firewall (owner, on the dedicated server)
1. Set in `bronzebeard.env`: `BB_SSH_ALLOW="<your admin IPs, comma-separated>"` (empty = SSH only over the tailnet),
   `BB_TAILNET_IF` (default `tailscale0`), `BB_FEED_PORT` (Caddy's tailnet-only feed listener).
2. `./scripts/76-security.sh render` and read `run/security/nftables.conf`. Keep a console (provider web console) open
   in case SSH is cut.
3. After P17.6: `BB_SECURITY_APPLY=P17.6-approved ./scripts/76-security.sh apply`.
4. Check from outside: only 22 (admin IPs), 80/443, 3724, 8085 answer; 3306/8095 do not.

The dev PC needs nothing new: WSL ports reach the LAN only through the Windows port proxy/firewall rules of P14.2, which
stay the owner's decision (remote play, O9).

## 3. fail2ban
Installed by `apply` (`/etc/fail2ban/jail.d/bronzebeard.local`, `filter.d/bronzebeard-authserver.conf`). The authserver
filter matches AzerothCore's `'<ip>:<port>' [AuthChallenge] account X tried to login with invalid password!`
(`AuthSession.cpp`, logger `server.authserver.hack`, INFO → `Auth.log`). `Auth.log` has no timestamp (appender flags 0),
so the filter uses `datepattern = {NONE}` (time of reading). Test on the server: `fail2ban-regex <LOGS_DIR>/Auth.log
/etc/fail2ban/filter.d/bronzebeard-authserver.conf`. The same regexes are tested here by `76-security.sh selftest`
(fail2ban itself is not installed on the dev PC). Website/launcher logins are not jailed: bb-api rate-limits per IP and
asks for an ALTCHA proof-of-work from the third failure (WEBSITE §5.5/§5.8).

## 4. Authserver wrong-password ban
Copy the four lines of `run/security/authserver-wrongpass.conf` into `server/conf/authserver.overrides.conf`, run
`40-configure.sh`, restart the authserver in a maintenance window (`61-stop.sh` / `60-start.sh`). Owner decision because
it changes login behaviour for real players (10 wrong passwords from one IP → 15 min IP ban).

## 5. Least-privilege DB users
On the server only: review `run/security/mysql-cleanup.sql`, then `sudo mysql < run/security/mysql-cleanup.sql`, then
`./scripts/85-api.sh grant`, then `./scripts/76-security.sh audit` must show no MED in `mysql`.

## 6. Not covered here (other P17 rows)
TLS + security headers (Caddy, WEBSITE §5.7), the feed's token gate (LAUNCHER §5), backups off-machine (O1, done:
second disk copy), secrets handling (H10, signing keys offline backup), OS updates (unattended-upgrades on the server).
UNVERIFIED: `nft -c` of the rendered ruleset (nftables is not installed on the dev PC; `apply` runs the check before
installing anything).
