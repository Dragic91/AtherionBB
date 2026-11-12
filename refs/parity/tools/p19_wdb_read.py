#!/usr/bin/env python3
"""Read npccache.wdb / pagetextcache.wdb (3.3.5a) records as data. Usage: wdb_npc.py <npc|page> <file.wdb.gz> [ids...]"""
import gzip
import struct
import sys


def records(path):
    b = gzip.open(path, 'rb').read()
    off = 24
    while off + 8 <= len(b):
        eid, size = struct.unpack_from('<II', b, off)
        off += 8
        if eid == 0 and size == 0:
            break
        yield eid, b[off:off + size]
        off += size


def cstr(d, o):
    e = d.index(b'\0', o)
    return d[o:e].decode('utf-8', 'replace'), e + 1


def npc(d):
    o, out = 0, []
    for _ in range(8):
        p, = struct.unpack_from('<f', d, o); o += 4
        t0, o = cstr(d, o)
        t1, o = cstr(d, o)
        lang, = struct.unpack_from('<I', d, o); o += 4
        em = struct.unpack_from('<6I', d, o); o += 24
        out.append((p, t0, t1, lang, em))
    return out


def page(d):
    t, o = cstr(d, 0)
    nxt, = struct.unpack_from('<I', d, o)
    return t, nxt


if __name__ == '__main__':
    kind, path = sys.argv[1], sys.argv[2]
    want = set(map(int, sys.argv[3:]))
    for eid, d in records(path):
        if want and eid not in want:
            continue
        print(eid, repr(npc(d)[0] if kind == 'npc' else page(d))[:400])
