#!/usr/bin/env python3
"""Minimal read-only MPQ (v1/v2) reader: open once, look up by name in the hash table, read one file.

Why: mpqcli re-parses the whole archive (incl. its internal listfile) on every call; for archives with tens of
thousands of members (patch-I: 76k icons) a single extract takes seconds to minutes under parallel load.
Supports: hash/block tables (+ v2 high bits), encrypted files (incl. FIX_KEY), single-unit and sectored files,
zlib / bzip2 compression. Anything else (PKWARE implode, LZMA, Huffman, ADPCM) raises NotImplementedError so the
caller can fall back to mpqcli. Never writes to the archive (opened 'rb').
"""
import bz2, struct, zlib

_CRYPT = []


def _build():
    seed = 0x00100001
    tab = [0] * 0x500
    for i1 in range(0x100):
        i2 = i1
        for _ in range(5):
            seed = (seed * 125 + 3) % 0x2AAAAB
            t1 = (seed & 0xFFFF) << 16
            seed = (seed * 125 + 3) % 0x2AAAAB
            t2 = seed & 0xFFFF
            tab[i2] = t1 | t2
            i2 += 0x100
    return tab


_CRYPT = _build()


def mhash(s, kind):
    s1, s2 = 0x7FED7FED, 0xEEEEEEEE
    for ch in s.upper().encode("latin-1"):
        v = _CRYPT[(kind << 8) + ch]
        s1 = (v ^ (s1 + s2)) & 0xFFFFFFFF
        s2 = (ch + s1 + s2 + (s2 << 5) + 3) & 0xFFFFFFFF
    return s1


def decrypt(data, key):
    n = len(data) // 4
    words = list(struct.unpack_from(f"<{n}I", data))
    seed = 0xEEEEEEEE
    for i in range(n):
        seed = (seed + _CRYPT[0x400 + (key & 0xFF)]) & 0xFFFFFFFF
        ch = words[i] ^ ((key + seed) & 0xFFFFFFFF)
        key = ((((~key) << 0x15) + 0x11111111) | (key >> 0x0B)) & 0xFFFFFFFF
        seed = (ch + seed + (seed << 5) + 3) & 0xFFFFFFFF
        words[i] = ch
    return struct.pack(f"<{n}I", *words) + data[n * 4:]


class MPQ:
    def __init__(self, path):
        self.f = open(path, "rb")
        off = 0
        while True:
            self.f.seek(off)
            head = self.f.read(44)
            if len(head) < 32:
                raise ValueError("no MPQ header")
            if head[:4] == b"MPQ\x1a":
                break
            off += 512
        self.base = off
        (_, hsize, _, ver, shift, ht_off, bt_off, ht_n, bt_n) = struct.unpack_from("<4sIIHHIIII", head)
        ht_hi = bt_hi = 0
        if ver >= 1 and hsize >= 44:
            _, ht_hi, bt_hi = struct.unpack_from("<QHH", head, 32)
        self.sector = 512 << shift
        self.f.seek(off + (ht_hi << 32) + ht_off)
        ht = decrypt(self.f.read(ht_n * 16), mhash("(hash table)", 3))
        self.f.seek(off + (bt_hi << 32) + bt_off)
        bt = decrypt(self.f.read(bt_n * 16), mhash("(block table)", 3))
        self.hashes = {}
        for i in range(ht_n):
            a, b, loc, plat, blk = struct.unpack_from("<IIHHI", ht, i * 16)
            if blk < 0xFFFFFFFE:
                self.hashes.setdefault((a, b), []).append((loc, blk))
        self.blocks = [struct.unpack_from("<IIII", bt, i * 16) for i in range(bt_n)]

    def _find(self, name):
        cands = self.hashes.get((mhash(name, 1), mhash(name, 2)))
        if not cands:
            return None
        for loc, blk in cands:  # prefer neutral, then enUS (0x409)
            if loc == 0:
                return blk
        for loc, blk in cands:
            if loc == 0x409:
                return blk
        return cands[0][1]

    def read(self, name):
        blk = self._find(name)
        if blk is None:
            raise KeyError(name)
        boff, csize, usize, flags = self.blocks[blk]
        if not flags & 0x80000000:
            raise KeyError(name)
        if flags & 0x100:
            raise NotImplementedError("PKWARE implode")
        key = None
        if flags & 0x10000:
            key = mhash(name.replace("/", "\\").split("\\")[-1], 3)
            if flags & 0x20000:
                key = ((key + boff) ^ usize) & 0xFFFFFFFF
        self.f.seek(self.base + boff)
        raw = self.f.read(csize)
        if flags & 0x1000000 or not flags & 0x200 and not key:  # single unit, or plain stored
            if key:
                raw = decrypt(raw, key)
            return self._dec(raw, usize) if flags & 0x200 and len(raw) < usize else raw[:usize]
        nsec = -(-usize // self.sector)
        if flags & 0x200:
            tbl = raw[:(nsec + 1) * 4]
            if key:
                tbl = decrypt(tbl, (key - 1) & 0xFFFFFFFF)
            offs = struct.unpack_from(f"<{nsec + 1}I", tbl)
        else:
            offs = [min(i * self.sector, csize) for i in range(nsec)] + [csize]
        out = bytearray()
        for i in range(nsec):
            chunk = raw[offs[i]:offs[i + 1]]
            if key:
                chunk = decrypt(chunk, (key + i) & 0xFFFFFFFF)
            want = min(self.sector, usize - i * self.sector)
            out += self._dec(chunk, want) if (flags & 0x200 and len(chunk) < want) else chunk[:want]
        return bytes(out)

    @staticmethod
    def _dec(chunk, want):
        m, body = chunk[0], chunk[1:]
        if m == 0x02:
            return zlib.decompress(body)
        if m == 0x10:
            return bz2.decompress(body)
        raise NotImplementedError(f"compression mask 0x{m:02x}")
