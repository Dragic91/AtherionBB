"""Live end-to-end check of the launcher's one-time login tickets (P21, D-038), without the client or the launcher UI.

  python -I tools/e2e/autologin_live.py --secrets E:\\Bronzebeard\\secrets\\game-accounts.txt [--account BBPLAYER]
      [--api http://127.0.0.1:8095] [--auth 127.0.0.1:3724] [--password-only]

Does what the launcher and the client do, over the real sockets:
  1. password logon to the authserver (SRP6, build 12340): proves the client protocol in this script;
  2. bb-api POST /v1/auth/login (launcher session) and POST /v1/launch/ticket;
  3. authserver logon with the ticket as the password: must succeed and list the realm;
  4. the same ticket again: must be refused (used once);
  5. password logon again: still works (a used ticket never counts as a wrong password).
The password and the ticket are never printed. Exit code 0 = AUTOLOGIN E2E: PASSED.
"""

import argparse
import hashlib
import json
import re
import secrets
import socket
import struct
import sys
import urllib.request

BUILD = 12340


def sha1(*parts):
    h = hashlib.sha1()
    for p in parts:
        h.update(p)
    return h.digest()


def le(n, size=32):
    return n.to_bytes(size, 'little')


def from_le(b):
    return int.from_bytes(b, 'little')


def recv_exact(sock, n):
    buf = b''
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError('authserver closed the connection')
        buf += chunk
    return buf


def interleave(S):
    S = bytearray(S)
    p = 0
    while p < len(S) and S[p] == 0:
        p += 1
    if p & 1:
        p += 1
    S = S[p:]
    half = len(S) // 2
    even = sha1(bytes(S[0::2][:half]))
    odd = sha1(bytes(S[1::2][:half]))
    out = bytearray(40)
    out[0::2] = even
    out[1::2] = odd
    return bytes(out)


def logon(addr, account, password):
    """Returns (result, realm names). result 'ok' or an error string."""
    host, port = addr.rsplit(':', 1)
    account = account.upper()
    with socket.create_connection((host, int(port)), timeout=10) as s:
        name = account.encode()
        body = (b'WoW\0' + bytes([3, 3, 5]) + struct.pack('<H', BUILD) + b'68x\0' + b'niW\0' + b'SUne'
                + struct.pack('<I', 60) + socket.inet_aton('127.0.0.1') + bytes([len(name)]) + name)
        s.sendall(bytes([0x00, 0x08]) + struct.pack('<H', len(body)) + body)
        head = recv_exact(s, 3)
        if head[2] != 0:
            return f'challenge refused (result {head[2]})', []
        B = recv_exact(s, 32)
        g_len = recv_exact(s, 1)[0]
        g = from_le(recv_exact(s, g_len))
        n_len = recv_exact(s, 1)[0]
        N_bytes = recv_exact(s, n_len)
        N = from_le(N_bytes)
        salt = recv_exact(s, 32)
        recv_exact(s, 16)
        flags = recv_exact(s, 1)[0]
        if flags:
            return f'security flags {flags} (authenticator) — not supported here', []
        x = from_le(sha1(salt, sha1(f'{account}:{password.upper()}'.encode())))
        a = secrets.randbelow(N - 1) + 1
        A = pow(g, a, N)
        A_b = le(A, n_len)
        u = from_le(sha1(A_b, B))
        S = pow((from_le(B) - 3 * pow(g, x, N)) % N, a + u * x, N)
        K = interleave(le(S, n_len))
        hn, hg = sha1(N_bytes), sha1(le(g, g_len))
        M1 = sha1(bytes(i ^ j for i, j in zip(hn, hg)), sha1(name), salt, A_b, B, K)
        s.sendall(bytes([0x01]) + A_b + M1 + bytes(20) + bytes([0, 0]))
        head = recv_exact(s, 2)
        if head[0] != 0x01:
            return f'unexpected reply {head[0]:#x}', []
        if head[1] != 0:
            return f'proof refused (error {head[1]})', []
        M2 = recv_exact(s, 20)
        recv_exact(s, 10)
        if M2 != sha1(A_b, M1, K):
            return 'server proof mismatch', []
        s.sendall(bytes([0x10]) + bytes(4))
        head = recv_exact(s, 3)
        size = struct.unpack('<H', head[1:3])[0]
        data = recv_exact(s, size)
        count = struct.unpack('<H', data[4:6])[0]
        realms, off = [], 6
        for _ in range(count):
            realm_flags = data[off + 2]
            off += 3  # type, locked, flags
            end = data.index(b'\0', off)
            realms.append(data[off:end].decode('utf-8', 'replace'))
            off = data.index(b'\0', end + 1) + 1  # address
            off += 4 + 1 + 1 + 1  # population, characters, timezone, id
            if realm_flags & 0x04:  # REALM_FLAG_SPECIFYBUILD: major, minor, bugfix, build
                off += 5
        return 'ok', realms


def api(base, path, body, token=None):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method='POST',
                                 headers={'Content-Type': 'application/json',
                                          **({'Authorization': 'Bearer ' + token} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b'{}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--secrets', required=True)
    ap.add_argument('--account', default='BBPLAYER')
    ap.add_argument('--api', default='http://127.0.0.1:8095')
    ap.add_argument('--auth', default='127.0.0.1:3724')
    ap.add_argument('--password-only', action='store_true')
    o = ap.parse_args()
    text = open(o.secrets, encoding='utf-8').read()
    m = re.search(r'\b' + re.escape(o.account) + r'\s*/\s*(\S+)', text)
    if not m:
        sys.exit(f'no "{o.account} / <password>" line in {o.secrets}')
    password = m[1]
    fails = []

    def check(label, ok, detail=''):
        print(f'{"PASS" if ok else "FAIL"} {label}{(" — " + detail) if detail else ""}')
        if not ok:
            fails.append(label)

    r, realms = logon(o.auth, o.account, password)
    check('1 password logon', r == 'ok', r if r != 'ok' else 'realms: ' + ', '.join(realms))
    if not o.password_only:
        st, sess = api(o.api, '/v1/auth/login', {'account': o.account, 'password': password,
                                                 'deviceId': 'e2e-autologin', 'deviceName': 'autologin e2e'})
        check('2a bb-api launcher login', st == 200, f'HTTP {st}')
        token = (sess.get('session') or {}).get('token')
        st, t = api(o.api, '/v1/launch/ticket', {}, token) if token else (0, {})
        ticket = t.get('ticket', '')
        check('2b launch ticket issued', st == 200 and len(ticket) == 26,
              f'HTTP {st}, realm {t.get("realmName")!r}, ttl {t.get("ttlSecs")} s' if st == 200 else f'HTTP {st} {t}')
        if ticket:
            r, realms = logon(o.auth, o.account, ticket)
            check('3 ticket logon', r == 'ok' and len(realms) >= 1, r if r != 'ok' else 'realms: ' + ', '.join(realms))
            r, _ = logon(o.auth, o.account, ticket)
            check('4 ticket replay refused', r != 'ok', r)
        r, _ = logon(o.auth, o.account, password)
        check('5 password logon after the ticket', r == 'ok', r)
        if token:
            api(o.api, '/v1/auth/logout', {}, token)
    print('AUTOLOGIN E2E: ' + ('PASSED' if not fails else 'FAILED (' + ', '.join(fails) + ')'))
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
