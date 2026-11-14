#!/usr/bin/env python3
"""Read-only security audit rules for server/scripts/76-security.sh (P17.3).

  security_audit.py <dir>                      dir holds listen.txt, users.tsv, grants.txt, vars.tsv, facts.txt
  security_audit.py --selftest <filter.conf>   regex + rule tests on fixtures
Exit 0 = no HIGH finding, 1 = at least one HIGH.
"""
import os, re, sys

LOOPBACK = re.compile(r"^(127\.\d+\.\d+\.\d+|\[?::1\]?|localhost)$")


def split_addr(a):
    """'0.0.0.0:3724' / '[::]:22' / '127.0.0.53%lo:53' -> (host, port)."""
    host, _, port = a.rpartition(":")
    return host.split("%")[0].strip("[]"), port


def audit(listen, users, grants, mysql_vars, facts, env):
    """Pure. Returns a list of (severity, area, message). severity: HIGH, MED, INFO, OK."""
    F = []
    wsl = facts.get("wsl") == "yes"
    dev = "INFO" if wsl else "MED"   # findings that are expected on the dev PC but not on the server
    auth_p, world_p = env["AUTH_PORT"], env["WORLD_PORT"]
    api_p = env["API_ADDR"].rsplit(":", 1)[-1]
    feed_p = env.get("FEED_PORT", "8443")
    # --- listening sockets ---------------------------------------------------------------------------
    for proto, addr in listen:
        host, port = split_addr(addr)
        public = not LOOPBACK.match(host)
        if not public:
            continue
        if port in ("3306", "33060"):
            F.append(("HIGH", "network", f"MySQL listens on {addr} ({proto}): bind it to 127.0.0.1"))
        elif port == api_p:
            F.append(("HIGH", "network", f"bb-api listens on {addr}: it must stay on loopback behind Caddy"))
        elif port in (auth_p, world_p):
            F.append(("OK", "network", f"{'authserver' if port == auth_p else 'worldserver'} on {addr} (players need it; firewall + fail2ban guard it)"))
        elif port in ("80", "443"):
            F.append(("OK", "network", f"web on {addr} (Caddy)"))
        elif port == feed_p:
            F.append(("INFO", "network", f"feed port {addr}: must be reachable on the tailnet only (nftables iifname rule)"))
        elif port == "53" and (wsl or host.startswith("127.")):
            F.append(("INFO", "network", f"resolver on {addr} (WSL/systemd-resolved)"))
        else:
            F.append(("MED", "network", f"unexpected listener {addr} ({proto}): close it or add it to the firewall plan"))
    # --- MySQL users --------------------------------------------------------------------------------
    if facts.get("can_mysql") != "1":
        F.append(("MED", "mysql", "could not read mysql.user (needs sudo -n mysql): users/grants NOT audited"))
    for u, h, plugin, locked in users:
        who = f"'{u}'@'{h}'"
        if u == "":
            F.append(("HIGH", "mysql", f"anonymous user {who}: DROP USER"))
        if h not in ("localhost", "127.0.0.1", "::1"):
            F.append(("HIGH", "mysql", f"{who} may connect from {h}: restrict to localhost/127.0.0.1"))
        if u == "root" and plugin != "auth_socket":
            F.append(("MED", "mysql", f"root uses {plugin}, not auth_socket: password login for root is possible"))
        if re.search(r"(_test|_e2e)$", u):
            F.append((dev, "mysql", f"test user {who} exists" + (" (dev PC: used by verification)" if wsl else ": drop it on the server")))
    core = {env["DB_AUTH"], env["DB_WORLD"], env["DB_CHARS"]}
    for who, g in grants:
        u = who.split("@", 1)[0]
        if u.startswith("mysql.") or u in ("root", "debian-sys-maint"):
            continue
        m = re.match(r"GRANT (.+?) ON (\S+)\.(\S+) TO", g)
        if not m:
            continue
        privs, db, tbl = m.group(1), m.group(2).strip("`"), m.group(3).strip("`")
        if db == "*":
            if privs.strip() != "USAGE":
                F.append(("HIGH", "mysql", f"{who} has global privileges: {privs}"))
            continue
        if u == env["DB_USER"]:
            if db.replace("\\", "") in core:
                continue
            if db.replace("\\", "").startswith("coa_test"):
                F.append((dev, "mysql", f"{who} has {privs} on {db}.* (verification test schemas)" + ("" if wsl else ": revoke on the server")))
            else:
                F.append(("MED", "mysql", f"{who} has {privs} on {db}.{tbl}: outside its three schemas"))
        if u == env["API_USER"]:
            dangerous = re.findall(r"\b(ALL PRIVILEGES|DROP|ALTER|CREATE|GRANT OPTION|DELETE|INDEX|TRIGGER|REFERENCES)\b", privs)
            if db.replace("\\", "") in core and dangerous:
                if dangerous == ["DELETE"] and tbl == "shop_wishlist":
                    F.append(("OK", "mysql", f"{who}: DELETE on {db}.shop_wishlist only (documented exception, grants-shop.sql.in)"))
                else:
                    F.append(("HIGH", "mysql", f"{who} has {', '.join(dangerous)} on core table {db}.{tbl}"))
    api_rows = [g for who, g in grants if who.split("@", 1)[0] == env["API_USER"]]
    if api_rows and not any(f[0] == "HIGH" and env["API_USER"] in f[2] for f in F):
        F.append(("OK", "mysql", f"{env['API_USER']}: {len(api_rows)} grant lines, column-level on the core schemas, no DDL"))
    # --- MySQL variables ------------------------------------------------------------------------------
    if mysql_vars:
        bind, xbind, infile = (mysql_vars + ["", "", ""])[:3]
        for name, v in (("bind_address", bind), ("mysqlx_bind_address", xbind)):
            if v and not all(LOOPBACK.match(x.strip()) for x in v.split(",")):
                F.append(("HIGH", "mysql", f"{name} = {v}: set 127.0.0.1"))
            elif v:
                F.append(("OK", "mysql", f"{name} = {v}"))
        if infile == "1":
            F.append(("MED", "mysql", "local_infile = 1: set local_infile=0"))
    # --- authserver + host tools --------------------------------------------------------------------------
    wp = facts.get("wrongpass_maxcount", "unknown")
    if wp in ("0", "unknown"):
        F.append(("MED", "auth", f"WrongPass.MaxCount = {wp}: no built-in wrong-password ban (proposed 10 / 900 s, plus the fail2ban jail)"))
    else:
        F.append(("OK", "auth", f"WrongPass.MaxCount = {wp}"))
    fw = facts.get("tool.nft") == "yes" or facts.get("tool.ufw") == "yes"
    if not fw:
        F.append((dev, "host", "no nft/ufw on this host" + (" (dev PC: the Windows firewall is in front of WSL)" if wsl else ": install nftables")))
    if facts.get("fail2ban_active") != "active":
        F.append((dev, "host", "fail2ban not running" + (" (dev PC)" if wsl else ": install it and the bronzebeard jails")))
    return F


def load(d):
    rd = lambda n: open(os.path.join(d, n), encoding="utf-8", errors="replace").read() if os.path.exists(os.path.join(d, n)) else ""
    listen = [tuple(l.split()[:2]) for l in rd("listen.txt").splitlines() if len(l.split()) >= 2]
    users = [tuple((l.split("\t") + ["", "", "", ""])[:4]) for l in rd("users.tsv").splitlines() if l.strip()]
    grants = [tuple(l.split("\t", 1)) for l in rd("grants.txt").splitlines() if "\t" in l]
    mv = rd("vars.tsv").strip().split("\t") if rd("vars.tsv").strip() else []
    facts = dict(l.split("=", 1) for l in rd("facts.txt").splitlines() if "=" in l)
    for kv in rd("facts.txt").split():
        if "=" in kv:
            k, v = kv.split("=", 1); facts.setdefault(k, v)
    return listen, users, grants, mv, facts


def render(F, facts):
    order = {"HIGH": 0, "MED": 1, "INFO": 2, "OK": 3}
    out = [f"SECURITY AUDIT (read-only) — server/scripts/76-security.sh, P17.3 — {facts.get('date', '')} host {facts.get('host', '?')} wsl={facts.get('wsl', '?')}"]
    for sev, area, msg in sorted(F, key=lambda f: (order[f[0]], f[1])):
        out.append(f"  {sev:<4} {area:<8} {msg}")
    n = {s: sum(1 for f in F if f[0] == s) for s in order}
    out.append(f"SECURITY AUDIT: {'FAIL' if n['HIGH'] else 'PASS'} (HIGH {n['HIGH']}, MED {n['MED']}, INFO {n['INFO']}, OK {n['OK']})")
    return "\n".join(out)


def filter_regexes(path):
    txt = open(path, encoding="utf-8").read()
    defs = dict(re.findall(r"^([\w-]+)\s*=\s*(.*)$", txt, re.M))
    ip_port = defs["_ip_port"].replace("<HOST>", r"(?P<host>[0-9A-Fa-f.:]+)")
    return {k[5:]: re.compile(v.replace("%(_ip_port)s", ip_port)) for k, v in defs.items() if k.startswith("mdre-")}


def selftest(filter_path):
    rx = filter_regexes(filter_path)
    assert set(rx) == {"normal", "banned"}, rx
    good = "'203.0.113.7:51234' [AuthChallenge] account BADGUY tried to login with invalid password!"
    m = rx["normal"].match(good); assert m and m.group("host") == "203.0.113.7", good
    assert rx["normal"].match("'2001:db8::5:40000' [AuthChallenge] account X tried to login with invalid password!")
    for bad in ("[AuthChallenge] 'BADGUY'", "'203.0.113.7:51234' [AuthChallenge] account BADGUY is using 'enUS' locale (0)",
                "x '203.0.113.7:1' [AuthChallenge] account A tried to login with invalid password!"):
        assert not rx["normal"].match(bad), bad
    assert rx["banned"].match("'198.51.100.2:6000' [AuthChallenge] Banned account EVIL tried to login!")
    assert rx["banned"].match("'198.51.100.2:6000' [AuthChallenge] Temporarily banned account EVIL tried to login!")
    assert not rx["banned"].match(good)
    env = {"AUTH_PORT": "3724", "WORLD_PORT": "8085", "API_ADDR": "127.0.0.1:8095", "API_USER": "bb_api", "DB_USER": "bb",
           "DB_AUTH": "bb_auth", "DB_WORLD": "bb_world", "DB_CHARS": "bb_characters", "FEED_PORT": "8443"}
    base_users = [("bb", "localhost", "caching_sha2_password", "N"), ("root", "localhost", "auth_socket", "N")]
    base_grants = [("bb@localhost", "GRANT USAGE ON *.* TO `bb`@`localhost`"),
                   ("bb@localhost", "GRANT ALL PRIVILEGES ON `bb_auth`.* TO `bb`@`localhost`"),
                   ("bb_api@localhost", "GRANT SELECT (id, username) ON `bb_auth`.`account` TO `bb_api`@`localhost`"),
                   ("bb_api@localhost", "GRANT SELECT, INSERT, UPDATE, DELETE ON `bb_auth`.`shop_wishlist` TO `bb_api`@`localhost`")]
    prod = {"wsl": "no", "can_mysql": "1", "wrongpass_maxcount": "10", "tool.nft": "yes", "fail2ban_active": "active"}
    clean = audit([("tcp", "0.0.0.0:3724"), ("tcp", "0.0.0.0:8085"), ("tcp", "127.0.0.1:3306"), ("tcp", "127.0.0.1:8095")],
                  base_users, base_grants, ["127.0.0.1", "127.0.0.1", "0"], prod, env)
    assert not [f for f in clean if f[0] in ("HIGH", "MED")], clean
    def highs(**kw):
        a = dict(listen=[], users=base_users, grants=base_grants, mysql_vars=["127.0.0.1", "127.0.0.1", "0"], facts=prod, env=env); a.update(kw)
        return [f for f in audit(**a) if f[0] == "HIGH"]
    assert highs(listen=[("tcp", "0.0.0.0:3306")])
    assert highs(listen=[("tcp", "[::]:8095")])
    assert highs(users=base_users + [("", "localhost", "x", "N")])
    assert highs(users=base_users + [("bb", "%", "caching_sha2_password", "N")])
    assert highs(grants=base_grants + [("bb_api@localhost", "GRANT DELETE ON `bb_auth`.`account` TO `bb_api`@`localhost`")])
    assert highs(grants=base_grants + [("bb@localhost", "GRANT SUPER ON *.* TO `bb`@`localhost`")])
    assert highs(mysql_vars=["0.0.0.0", "127.0.0.1", "0"])
    med = [f for f in audit([("tcp", "0.0.0.0:6000")], base_users + [("bb_e2e", "localhost", "c", "N")], base_grants,
                            ["127.0.0.1", "127.0.0.1", "1"], dict(prod, wrongpass_maxcount="0"), env) if f[0] == "MED"]
    assert len(med) == 4, med   # unexpected listener, test user on prod, local_infile, WrongPass 0
    dev = [f for f in audit([], base_users + [("bb_e2e", "localhost", "c", "N")], base_grants, ["127.0.0.1"] * 2 + ["0"],
                            dict(prod, wsl="yes", fail2ban_active="inactive", **{"tool.nft": "no"}), env) if f[0] == "MED"]
    assert not dev, dev           # the same test user on the WSL dev PC is INFO
    print("SECURITY SELFTEST: PASSED (filter 8 lines, audit 12 cases)")


def main():
    if sys.argv[1] == "--selftest":
        selftest(sys.argv[2]); return 0
    listen, users, grants, mv, facts = load(sys.argv[1])
    F = audit(listen, users, grants, mv, facts, os.environ)
    print(render(F, facts))
    return 1 if any(f[0] == "HIGH" for f in F) else 0


if __name__ == "__main__":
    sys.exit(main())
