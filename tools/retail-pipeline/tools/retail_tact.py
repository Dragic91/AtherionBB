"""Retail files straight from Blizzard's CDN by HTTP range: exactly each file's bytes, many at once.

  python tools/retail_tact.py fetch <fdid> ...     put those files in the cache (retail_cdn.path)
  python tools/retail_tact.py verify <count>       refetch that many cached files and compare them byte for byte

CascLib's online storage downloads whole CDN archives (hundreds of MB each) to give one file, so a few thousand small
files cost tens of gigabytes. This reads the build's manifests once -- root (FileDataID -> content key), encoding
(content key -> encoding key) and the archive indices (encoding key -> archive, offset, size) -- then asks the CDN
for each file's own bytes, neighbours in one archive in one request, many requests at once. Archives CascLib
already holds are read from disk. Every file is checked against its content key (the MD5 of its bytes) before it is
written. What this cannot give (an encrypted block, a file in no index) is left to CascLib (retail_cdn.fetch).
"""
import hashlib
import os
import struct
import sys
import threading
import time
import urllib.error
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402

HOSTS = ["http://level3.blizzard.com", "http://us.cdn.blizzard.com"]
CDN_PATH = "tpr/wow"
LOCALE_ENUS = 0x2
CFLAG_LOW_VIOLENCE = 0x80
CFLAG_DONT_LOAD = 0x100
CFLAG_NO_NAME_HASH = 0x10000000
MERGE_GAP = 256 * 1024          # neighbours closer than this in one archive share a request
MAX_SPAN = 16 * 1024 * 1024     # but no request grows past this
WORKERS = 24


def storage():
    return os.path.join(retail_cdn.root(), "storage")


def tact_dir():
    d = os.path.join(retail_cdn.root(), "tact")
    os.makedirs(d, exist_ok=True)
    return d


def build_ini():
    out = {}
    with open(os.path.join(storage(), "build.ini")) as f:
        for line in f:
            if "=" in line and not line.startswith("#"):
                k, v = line.strip().split("=", 1)
                out[k] = v
    return out


def http(url, rng=None, tries=6):
    last = None
    for t in range(tries):
        for host in HOSTS:
            req = urllib.request.Request(host + url, headers={"User-Agent": "Atherion"})
            if rng:
                req.add_header("Range", "bytes=%d-%d" % rng)
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = r.read()
                if rng and len(data) != rng[1] - rng[0] + 1:
                    raise IOError("short read %d of %d" % (len(data), rng[1] - rng[0] + 1))
                return data
            except urllib.error.HTTPError as e:
                last = e
                if e.code == 404:
                    continue
            except Exception as e:  # noqa: BLE001 -- a network fault: try the next host, then again
                last = e
        time.sleep(1 + t)
    raise IOError("%s: %s" % (url, last))


def local(kind, h, suffix=""):
    """CascLib's copy of a CDN file (config, index, archive), if it has one."""
    p = os.path.join(storage(), kind, h[:2], h[2:4], h + suffix)
    return p if os.path.exists(p) else None


def cdn_file(kind, h, suffix=""):
    p = local(kind, h, suffix)
    if p:
        with open(p, "rb") as f:
            return f.read()
    return http("/%s/%s/%s/%s/%s%s" % (CDN_PATH, kind, h[:2], h[2:4], h, suffix))


def config(h):
    out = {}
    for line in cdn_file("config", h).decode().splitlines():
        if " = " in line:
            k, v = line.split(" = ", 1)
            out[k] = v.split()
    return out


class Undecodable(Exception):
    pass


def blte(d):
    if d[:4] != b"BLTE":
        raise Undecodable("not BLTE")
    header = struct.unpack(">I", d[4:8])[0]
    if header == 0:
        return block(d[8:])
    count = struct.unpack(">I", d[8:12])[0] & 0xFFFFFF
    out, at, p = [], 12, header
    for _ in range(count):
        csize, _usize = struct.unpack(">II", d[at:at + 8])
        out.append(block(d[p:p + csize]))
        at += 24
        p += csize
    return b"".join(out)


def block(b):
    mode = b[:1]
    if mode == b"N":
        return b[1:]
    if mode == b"Z":
        return zlib.decompress(b[1:])
    if mode == b"F":
        return blte(b[1:])
    raise Undecodable("block mode %r" % mode)


def salsa20(key, nonce, data):
    """Salsa20/20 with a 16-byte key, as TACT's encrypted blocks use it."""
    k = struct.unpack("<4I", key)
    n = struct.unpack("<2I", nonce)
    c = struct.unpack("<4I", b"expand 16-byte k")

    def rotl(v, b):
        v &= 0xFFFFFFFF
        return ((v << b) | (v >> (32 - b))) & 0xFFFFFFFF

    out = bytearray(len(data))
    for block in range((len(data) + 63) // 64):
        s = [c[0], k[0], k[1], k[2], k[3], c[1], n[0], n[1], block & 0xFFFFFFFF, block >> 32, c[2], k[0], k[1], k[2], k[3], c[3]]
        x = list(s)
        for _ in range(10):
            for a, b, d, e in ((0, 4, 8, 12), (5, 9, 13, 1), (10, 14, 2, 6), (15, 3, 7, 11),
                               (0, 1, 2, 3), (5, 6, 7, 4), (10, 11, 8, 9), (15, 12, 13, 14)):
                x[b] ^= rotl(x[a] + x[e], 7)
                x[d] ^= rotl(x[b] + x[a], 9)
                x[e] ^= rotl(x[d] + x[b], 13)
                x[a] ^= rotl(x[e] + x[d], 18)
        stream = struct.pack("<16I", *[(x[i] + s[i]) & 0xFFFFFFFF for i in range(16)])
        at = block * 64
        chunk = data[at:at + 64]
        out[at:at + len(chunk)] = bytes(p ^ q for p, q in zip(chunk, stream))
    return bytes(out)


def blte_lenient(d, keys):
    """BLTE with encrypted blocks: decrypted under `keys` {name as printed: key bytes}, or zeros when the key is
    unpublished, as the game skips them. Returns (bytes, {key name of a missing key: bytes zeroed})."""
    header = struct.unpack(">I", d[4:8])[0]
    count = struct.unpack(">I", d[8:12])[0] & 0xFFFFFF
    out, missing, at, p = [], {}, 12, header
    for i in range(count):
        csize, usize = struct.unpack(">II", d[at:at + 8])
        b = d[p:p + csize]
        at += 24
        p += csize
        if b[:1] != b"E":
            out.append(block(b))
            continue
        size = b[1]
        name = b[2:2 + size][::-1].hex().upper()
        iv_size = b[2 + size]
        iv = bytearray(b[3 + size:3 + size + iv_size])
        kind = b[3 + size + iv_size:4 + size + iv_size]
        if name not in keys:
            missing[name] = missing.get(name, 0) + usize
            out.append(bytes(usize))
            continue
        if kind != b"S":
            raise Undecodable("encrypted block of kind %r" % kind)
        for n in range(min(4, iv_size)):
            iv[n] ^= (i >> (8 * n)) & 0xFF
        out.append(block(salsa20(keys[name], bytes(iv).ljust(8, b"\0"), b[4 + size + iv_size:])))
    return b"".join(out), missing


def cached_manifest(name, ckey, ekey):
    """A manifest's decoded bytes (encoding, root), kept in tact/ after the first read."""
    p = os.path.join(tact_dir(), "%s-%s" % (name, ckey))
    if os.path.exists(p):
        with open(p, "rb") as f:
            return f.read()
    data = blte(cdn_file("data", ekey))
    if hashlib.md5(data).hexdigest() != ckey:
        raise IOError("%s does not match its content key" % name)
    with open(p + ".tmp", "wb") as f:
        f.write(data)
    os.replace(p + ".tmp", p)
    return data


class Build:
    def __init__(self):
        ini = build_ini()
        self.build = config(ini["build"])
        self.cdn = config(ini["cdn"])
        enc_ckey, enc_ekey = self.build["encoding"][:2]
        self.encoding = cached_manifest("encoding", enc_ckey, enc_ekey)
        self._roots = None

    def ekeys(self, ckeys):
        """content key (bytes) -> encoding key (bytes), for the wanted ones."""
        d = self.encoding
        if d[:2] != b"EN":
            raise IOError("not an encoding file")
        hk, he = d[3], d[4]
        page = struct.unpack(">H", d[5:7])[0] * 1024
        pages = struct.unpack(">I", d[9:13])[0]
        espec = struct.unpack(">I", d[18:22])[0]
        heads = 22 + espec
        first = []
        for i in range(pages):
            first.append(d[heads + i * (hk + 16):heads + i * (hk + 16) + hk])
        base = heads + pages * (hk + 16)
        want = sorted(set(ckeys))
        out = {}
        import bisect
        for ck in want:
            i = bisect.bisect_right(first, ck) - 1
            if i < 0:
                continue
            p, end = base + i * page, base + (i + 1) * page
            while p + 6 + hk <= end:
                n = d[p]
                if n == 0:
                    break
                key = d[p + 6:p + 6 + hk]
                if key == ck:
                    out[ck] = d[p + 6 + hk:p + 6 + hk + he]
                    break
                p += 6 + hk + he * n
        return out

    def roots(self):
        """FileDataID -> content key, as the client resolves it for enUS (CascLib's rules)."""
        if self._roots is None:
            ckey = self.build["root"][0]
            cache = os.path.join(tact_dir(), "root-%s.npz" % ckey)
            if os.path.exists(cache):
                z = np.load(cache)
                self._roots = (z["ids"], z["keys"])
            else:
                ekey = self.ekeys([bytes.fromhex(ckey)])[bytes.fromhex(ckey)].hex()
                ids, keys = parse_root(cached_manifest("root", ckey, ekey))
                np.savez(cache, ids=ids, keys=keys)
                self._roots = (ids, keys)
        return self._roots

    def ckeys(self, fdids):
        ids, keys = self.roots()
        want = np.array(sorted(set(fdids)), dtype=np.uint32)
        at = np.searchsorted(ids, want)
        out = {}
        for f, i in zip(want.tolist(), at.tolist()):
            if i < len(ids) and ids[i] == f:
                out[f] = keys[i].tobytes()
        return out

    def locate(self, ekeys):
        """encoding key -> (archive, offset, size) for the wanted ones; a key in no archive index is a loose file."""
        want = set(ekeys)
        prefix = {}
        for e in want:
            prefix.setdefault(struct.unpack("<Q", e[:8])[0], []).append(e)
        prefixes = np.array(sorted(prefix), dtype=np.uint64)
        out = {}
        for archive in self.cdn["archives"]:
            data = cdn_file("data", archive, ".index")
            blocks = (len(data) - 28) // 4096
            if blocks <= 0:
                continue
            table = np.frombuffer(data[:blocks * 4096], dtype=np.uint8).reshape(blocks, 4096)[:, :170 * 24]
            entries = table.reshape(blocks * 170, 24)
            heads = entries[:, :8].copy().view("<u8").ravel()
            hits = np.nonzero(np.isin(heads, prefixes))[0]
            for i in hits.tolist():
                row = entries[i].tobytes()
                key = row[:16]
                if key in want:
                    size, offset = struct.unpack(">II", row[16:24])
                    out[key] = (archive, offset, size)
            if len(out) == len(want):
                break
        return out


def parse_root(d):
    """MFST root (10.1.7+, version 1 or 2): FileDataID and content key arrays, sorted by id."""
    if d[:4] not in (b"TSFM", b"MFST"):
        raise IOError("unknown root format")
    header, version, total, named = struct.unpack_from("<IIII", d, 4)
    if version not in (1, 2):
        raise IOError("root version %d" % version)
    p = max(header, 4)
    found = {}
    passes = []
    while p < len(d):
        if version == 2:
            count, locale, c1, c2 = struct.unpack_from("<IIII", d, p)
            flags = c1 | c2 | (d[p + 16] << 17)
            p += 17
        else:
            count, flags, locale = struct.unpack_from("<III", d, p)
            p += 12
        deltas = np.frombuffer(d, dtype="<i4", count=count, offset=p)
        p += 4 * count
        keys = np.frombuffer(d, dtype=np.uint8, count=16 * count, offset=p).reshape(count, 16)
        p += 16 * count
        if not flags & CFLAG_NO_NAME_HASH:
            p += 8 * count
        ids = np.cumsum(deltas.astype(np.int64) + 1) - 1
        passes.append((flags, locale, ids, keys))
    # CascLib's order: the non-audio groups, then the audio ones; skipped flags and other locales never; the first
    # group naming an id wins.
    for audio in (0, 1):
        for flags, locale, ids, keys in passes:
            if flags & CFLAG_DONT_LOAD or flags & CFLAG_LOW_VIOLENCE or (flags >> 31) != audio:
                continue
            if locale and not locale & LOCALE_ENUS:
                continue
            for f, k in zip(ids.tolist(), range(len(ids))):
                if f not in found:
                    found[f] = keys[k]
    ids = np.array(sorted(found), dtype=np.uint32)
    keys = np.array([found[f] for f in ids.tolist()], dtype=np.uint8).reshape(len(ids), 16)
    return ids, keys


def fetch(fdids, workers=WORKERS, log=print):
    """Put every FileDataID in the cache. Returns {fdid: reason} for the ones left to CascLib."""
    wanted = [f for f in dict.fromkeys(int(x) for x in fdids) if not os.path.exists(retail_cdn.path(f))]
    if not wanted:
        return {}
    os.makedirs(retail_cdn.files_dir(), exist_ok=True)
    start = time.time()
    build = Build()
    ckeys = build.ckeys(wanted)
    failed = {f: "not in the root manifest" for f in wanted if f not in ckeys}
    ekeys = build.ekeys(ckeys.values())
    for f in list(ckeys):
        if ckeys[f] not in ekeys:
            failed[f] = "not in the encoding manifest"
            del ckeys[f]
    places = build.locate({ekeys[c] for c in ckeys.values()})
    by_archive = {}
    loose = []
    for f, c in ckeys.items():
        e = ekeys[c]
        if e in places:
            archive, offset, size = places[e]
            by_archive.setdefault(archive, []).append((offset, size, f, c))
        else:
            loose.append((f, c, e))
    # one job per run of neighbours in an archive
    jobs = []
    for archive, items in by_archive.items():
        items.sort()
        run = [items[0]]
        for it in items[1:]:
            lo = run[0][0]
            if it[0] - (run[-1][0] + run[-1][1]) <= MERGE_GAP and it[0] + it[1] - lo <= MAX_SPAN:
                run.append(it)
            else:
                jobs.append((archive, run))
                run = [it]
        jobs.append((archive, run))
    lock = threading.Lock()
    done = [0, 0]   # files, bytes

    def write(f, c, encoded):
        try:
            data = blte(encoded)
        except (Undecodable, zlib.error) as e:
            return "undecodable: %s" % e
        if hashlib.md5(data).digest() != c:
            return "bytes do not match the content key"
        p = retail_cdn.path(f)
        with open(p + ".tmp", "wb") as out:
            out.write(data)
        os.replace(p + ".tmp", p)
        with lock:
            done[0] += 1
            done[1] += len(data)
        return None

    def run_job(job):
        archive, run = job
        lo = run[0][0]
        hi = max(o + s for o, s, _, _ in run) - 1
        path = local("data", archive)
        problems = {}
        try:
            if path:
                with open(path, "rb") as fh:
                    fh.seek(lo)
                    span = fh.read(hi - lo + 1)
            else:
                span = http("/%s/data/%s/%s/%s" % (CDN_PATH, archive[:2], archive[2:4], archive), (lo, hi))
        except IOError as e:
            return {f: str(e) for _, _, f, _ in run}
        for offset, size, f, c in run:
            reason = write(f, c, span[offset - lo:offset - lo + size])
            if reason:
                problems[f] = reason
        return problems

    def run_loose(item):
        f, c, e = item
        try:
            reason = write(f, c, cdn_file("data", e.hex()))
        except IOError as err:
            reason = str(err)
        return {f: reason} if reason else {}

    with ThreadPoolExecutor(workers) as pool:
        for problems in pool.map(run_job, jobs):
            failed.update(problems)
        for problems in pool.map(run_loose, loose):
            failed.update(problems)
    took = time.time() - start
    log("tact: %d of %d files, %.1f MB in %.1f s (%d requests, %d loose), %d left to CascLib" % (
        done[0], len(wanted), done[1] / 1e6, took, len(jobs), len(loose), len(failed)))
    return failed


def verify(count):
    """Refetch `count` cached files into a scratch folder and compare them with the cache."""
    files = sorted(int(n) for n in os.listdir(retail_cdn.files_dir()) if n.isdigit())
    step = max(1, len(files) // count)
    sample = files[::step][:count]
    real_path = retail_cdn.path
    scratch = os.path.join(tact_dir(), "verify")
    os.makedirs(scratch, exist_ok=True)
    retail_cdn.path = lambda f: os.path.join(scratch, str(f))
    try:
        for f in sample:
            if os.path.exists(retail_cdn.path(f)):
                os.remove(retail_cdn.path(f))
        failed = fetch(sample)
    finally:
        retail_cdn.path = real_path
    same = differ = 0
    for f in sample:
        if f in failed:
            continue
        with open(os.path.join(scratch, str(f)), "rb") as a, open(real_path(f), "rb") as b:
            if a.read() == b.read():
                same += 1
            else:
                differ += 1
                print("DIFFERS", f)
    print("verify: %d identical, %d differ, %d left to CascLib %s" % (same, differ, len(failed), dict(list(failed.items())[:5])))
    return differ == 0


def main():
    args = sys.argv[1:]
    if len(args) >= 2 and args[0] == "fetch":
        failed = fetch(int(a) for a in args[1:])
        for f, reason in failed.items():
            print("FAIL", f, reason)
        sys.exit(1 if failed else 0)
    if len(args) == 2 and args[0] == "verify":
        sys.exit(0 if verify(int(args[1])) else 1)
    print(__doc__)


if __name__ == "__main__":
    main()
