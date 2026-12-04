"""WoW Forever's open data, read-only, from the local CASC install: no client is run or touched.

  python -I tools/forever_casc.py info                      the build, its root and encoding
  python -I tools/forever_casc.py diff <old shader_index>   which named files changed against an earlier build's index
  python -I tools/forever_casc.py get <fdid> ...            copy those files to downloads/wowforever/<build>/files

The install is opened read-only (every file with "rb"); nothing is written under C:. What is read goes to
E:/WOW FRESH AZEROTH CORE SERVER/downloads/wowforever/<build>. For method only: none of it enters the tree or a pack.

Local CASC: Data/config holds the build config named by .build.info; Data/data, Data/wow, Data/wowf hold the
bucket indices (the newest version of each bucket wins), each entry 9 bytes of encoding key, 5 bytes big-endian
(archive << 30 | offset), 4 bytes little-endian size. A data.NNN entry is a 30-byte header, then BLTE. Root and
encoding are parsed by retail_tact's own readers; every file is checked against its content key.
"""
import glob
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_tact  # noqa: E402

INSTALL = os.environ.get("FOREVER_INSTALL", r"C:/Program Files (x86)/World of Warcraft")
OUT = os.environ.get("FOREVER_OUT", os.path.join(__import__("paths").WORKSPACE, "downloads", "wowforever"))
PRODUCT = os.environ.get("FOREVER_PRODUCT", "wowf")  # "wow" reads retail's own install, the same rules
MAX_FILE = 512 * 1024 * 1024


def build_info():
    with open(os.path.join(INSTALL, ".build.info"), "rb") as f:
        lines = f.read().decode().splitlines()
    head = [h.split("!")[0] for h in lines[0].split("|")]
    for line in lines[1:]:
        row = dict(zip(head, line.split("|")))
        if row.get("Product") == PRODUCT:
            return row
    raise IOError("no %s row in .build.info" % PRODUCT)


def config(h):
    p = os.path.join(INSTALL, "Data", "config", h[:2], h[2:4], h)
    out = {}
    with open(p, "rb") as f:
        for line in f.read().decode().splitlines():
            if " = " in line:
                k, v = line.split(" = ", 1)
                out[k] = v.split()
    return out


class Local:
    def __init__(self):
        self.info = build_info()
        self.version = self.info["Version"]
        self.build = config(self.info["Build Key"])
        self.index = {}
        for sub in ("data", "wowf", "wow"):
            newest = {}
            for p in glob.glob(os.path.join(INSTALL, "Data", sub, "*.idx")):
                n = os.path.basename(p)
                if len(n) != 14:
                    continue
                b, v = int(n[:2], 16), int(n[2:10], 16)
                if b not in newest or v > newest[b][0]:
                    newest[b] = (v, p)
            for _, p in newest.values():
                self._read_idx(p, sub)
        self._roots = None
        enc_ckey, enc_ekey = self.build["encoding"][:2]
        self.encoding = self.read_ekey(bytes.fromhex(enc_ekey), bytes.fromhex(enc_ckey))

    def _read_idx(self, p, sub):
        with open(p, "rb") as f:
            d = f.read()
        hsize = struct.unpack_from("<I", d, 0)[0]
        if hsize < 16 or hsize > 64 or len(d) < 8 + hsize + 8:
            return
        _ver, _bucket, _extra, szb, offb, keyb = struct.unpack_from("<HBBBBB", d, 8)
        if (szb, offb, keyb) != (4, 5, 9):
            return
        at = (8 + hsize + 15) & ~15
        esize = struct.unpack_from("<I", d, at)[0]
        at += 8
        end = min(len(d), at + esize)
        n = 18
        for i in range(at, end - n + 1, n):
            k = d[i:i + 9]
            hi = d[i + 9:i + 14]
            v = int.from_bytes(hi, "big")
            size = struct.unpack_from("<I", d, i + 14)[0]
            if k not in self.index:
                self.index[k] = (sub, v >> 30, v & 0x3FFFFFFF, size)

    def raw(self, ekey):
        hit = self.index.get(ekey[:9])
        if not hit:
            raise KeyError("encoding key %s in no local index" % ekey.hex())
        _sub, archive, offset, size = hit
        if size < 30 or size > MAX_FILE:
            raise IOError("bad entry size %d" % size)
        p = os.path.join(INSTALL, "Data", "data", "data.%03d" % archive)
        with open(p, "rb") as f:
            f.seek(offset)
            d = f.read(size)
        if len(d) != size:
            raise IOError("short read")
        return d[30:]

    def read_ekey(self, ekey, ckey=None):
        data = retail_tact.blte(self.raw(ekey))
        if ckey is not None and hashlib.md5(data).digest() != ckey:
            raise IOError("content key mismatch for %s" % ekey.hex())
        return data

    def ekeys(self, ckeys):
        b = retail_tact.Build.__new__(retail_tact.Build)
        b.encoding = self.encoding
        return retail_tact.Build.ekeys(b, ckeys)

    def roots(self):
        if self._roots is None:
            ck = bytes.fromhex(self.build["root"][0])
            ek = self.ekeys([ck])[ck]
            self._roots = retail_tact.parse_root(self.read_ekey(ek, ck))
        return self._roots

    def ckeys(self, fdids):
        b = retail_tact.Build.__new__(retail_tact.Build)
        b._roots = self.roots()
        return retail_tact.Build.ckeys(b, fdids)

    def read(self, fdid):
        ck = self.ckeys([fdid]).get(fdid)
        if ck is None:
            raise KeyError("FileDataID %d not in root" % fdid)
        ek = self.ekeys([ck]).get(ck)
        if ek is None:
            raise KeyError("content key not in encoding")
        return self.read_ekey(ek, ck)


def out_dir(version):
    d = os.path.join(OUT, version, "files")
    os.makedirs(d, exist_ok=True)
    return d


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    L = Local()
    cmd = sys.argv[1]
    if cmd == "info":
        ids, _ = L.roots()
        print("version", L.version, "build-name", L.build.get("build-name"), "root ids", len(ids),
              "index entries", len(L.index))
        return 0
    if cmd == "diff":
        rows = []
        with open(sys.argv[2], encoding="utf-8") as f:
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) >= 3 and p[0].isdigit():
                    rows.append((int(p[0]), p[1], p[2]))
        now = L.ckeys([r[0] for r in rows])
        for fdid, ck, name in rows:
            n = now.get(fdid)
            state = "gone" if n is None else ("same" if n.hex() == ck else "changed")
            print("%s\t%d\t%s\t%s\t%s" % (state, fdid, ck, n.hex() if n is not None else "-", name))
        return 0
    if cmd == "get":
        d = out_dir(L.version)
        bad = 0
        for a in sys.argv[2:]:
            fdid = int(a)
            try:
                data = L.read(fdid)
            except (KeyError, IOError, retail_tact.Undecodable) as e:
                print("fail", fdid, e)
                bad += 1
                continue
            with open(os.path.join(d, str(fdid)), "wb") as f:
                f.write(data)
            print("ok", fdid, len(data))
        return 1 if bad else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
