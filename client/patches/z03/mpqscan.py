#!/usr/bin/env python3
"""Minimal MPQ v1/v2 table reader: find block-table entries not referenced by the hash table and
byte ranges of the archive not covered by any block (data left behind by replaced members)."""
import struct, sys, zlib, bz2

def crypt_table():
    seed = 0x00100001
    t = [0] * 0x500
    for i in range(0x100):
        idx = i
        for _ in range(5):
            seed = (seed * 125 + 3) % 0x2AAAAB
            hi = (seed & 0xFFFF) << 16
            seed = (seed * 125 + 3) % 0x2AAAAB
            lo = seed & 0xFFFF
            t[idx] = hi | lo
            idx += 0x100
    return t
CT = crypt_table()

def hash_string(s, ht):
    s1, s2 = 0x7FED7FED, 0xEEEEEEEE
    for ch in s.upper().replace('/', '\\'):
        c = ord(ch)
        s1 = CT[(ht << 8) + c] ^ ((s1 + s2) & 0xFFFFFFFF)
        s2 = (c + s1 + s2 + (s2 << 5) + 3) & 0xFFFFFFFF
    return s1

def decrypt(data, key):
    out = bytearray()
    s2 = 0xEEEEEEEE
    n = len(data) // 4
    for i in range(n):
        s2 = (s2 + CT[0x400 + (key & 0xFF)]) & 0xFFFFFFFF
        v = struct.unpack_from('<I', data, i * 4)[0]
        d = v ^ ((key + s2) & 0xFFFFFFFF)
        key = ((((~key) << 0x15) + 0x11111111) & 0xFFFFFFFF) | (key >> 0x0B)
        s2 = (d + s2 + (s2 << 5) + 3) & 0xFFFFFFFF
        out += struct.pack('<I', d)
    return bytes(out) + data[n * 4:]

def read_tables(f):
    hdr = f.read(44)
    magic, hsize, asize, fver, sshift, htpos, btpos, htsize, btsize = struct.unpack_from('<4sIIHHIIII', hdr)
    assert magic == b'MPQ\x1a', magic
    hibt = htposhi = btposhi = 0
    if fver >= 1:
        hibt, htposhi, btposhi = struct.unpack_from('<QHH', hdr, 32)
    htpos |= htposhi << 32; btpos |= btposhi << 32
    f.seek(htpos); ht = decrypt(f.read(htsize * 16), hash_string('(hash table)', 3))
    f.seek(btpos); bt = decrypt(f.read(btsize * 16), hash_string('(block table)', 3))
    hashes = [struct.unpack_from('<IIHHI', ht, i * 16) for i in range(htsize)]
    blocks = [list(struct.unpack_from('<IIII', bt, i * 16)) for i in range(btsize)]
    hib = [0] * btsize
    if hibt:
        f.seek(hibt); raw = f.read(btsize * 2)
        hib = list(struct.unpack('<%dH' % btsize, raw))
    for i, b in enumerate(blocks):
        b[0] |= hib[i] << 32
    return dict(fver=fver, sector=512 << sshift, htpos=htpos, btpos=btpos, htsize=htsize, btsize=btsize,
                hashes=hashes, blocks=blocks, hibt=hibt, asize=asize)

if __name__ == '__main__':
    path = sys.argv[1]
    with open(path, 'rb') as f:
        t = read_tables(f)
        f.seek(0, 2); fsize = f.tell()
    used = set()
    for h in t['hashes']:
        bi = h[4]
        if bi < t['btsize']:
            used.add(bi)
    print('file size', fsize, 'fver', t['fver'], 'sector', t['sector'], 'hash', t['htsize'], 'blocks', t['btsize'],
          'referenced', len(used))
    unref = [(i, b) for i, b in enumerate(t['blocks']) if i not in used]
    print('unreferenced block entries:', len(unref))
    for i, b in unref[:50]:
        print('  block', i, 'off', b[0], 'csize', b[1], 'fsize', b[2], 'flags %08x' % b[3])
    # coverage
    ranges = sorted((b[0], b[0] + b[1]) for b in t['blocks'] if b[3] & 0x80000000 and b[1])
    ranges += [(t['htpos'], t['htpos'] + t['htsize'] * 16), (t['btpos'], t['btpos'] + t['btsize'] * 16)]
    if t['hibt']:
        ranges.append((t['hibt'], t['hibt'] + t['btsize'] * 2))
    ranges.append((0, 44))
    ranges.sort()
    gaps = []; cur = 0
    for a, b in ranges:
        if a > cur:
            gaps.append((cur, a))
        cur = max(cur, b)
    if cur < fsize:
        gaps.append((cur, fsize))
    total = sum(b - a for a, b in gaps)
    print('gaps:', len(gaps), 'bytes', total)
    for a, b in gaps[:40]:
        print('  gap', a, b, b - a)
