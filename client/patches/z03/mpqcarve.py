#!/usr/bin/env python3
"""Carve unencrypted, compressed MPQ members out of the unreferenced gaps found by mpqscan.py."""
import struct, sys, zlib, bz2, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mpqscan

def decomp_sector(s, expect_max):
    if len(s) >= expect_max:  # stored
        return s
    t = s[0]
    if t == 0x02:
        return zlib.decompress(s[1:])
    if t == 0x10:
        return bz2.decompress(s[1:])
    raise ValueError('compression %02x' % t)

def carve(f, start, end, sector, outdir):
    pos = start; n = 0
    while pos < end - 8:
        f.seek(pos)
        first = struct.unpack('<I', f.read(4))[0]
        if first % 4 or first < 8 or first > 4 * 4096:
            print('  stop at', pos, 'first', first); break
        cnt = first // 4
        f.seek(pos)
        tab = struct.unpack('<%dI' % cnt, f.read(first))
        if any(tab[i] > tab[i + 1] for i in range(cnt - 1)) or pos + tab[-1] > end:
            # maybe CRC entry: try cnt-1
            print('  bad table at', pos, tab[:4], tab[-1]); break
        f.seek(pos); blob = f.read(tab[-1])
        data = bytearray()
        try:
            for i in range(cnt - 1):
                data += decomp_sector(blob[tab[i]:tab[i + 1]], sector)
        except Exception as e:
            print('  decompress fail at', pos, e); break
        name = os.path.join(outdir, 'carved_%d.bin' % pos)
        open(name, 'wb').write(data)
        print('  file at', pos, 'csize', tab[-1], 'usize', len(data), 'head', bytes(data[:60]))
        pos += tab[-1]; n += 1
    return n

if __name__ == '__main__':
    path, outdir = sys.argv[1], sys.argv[2]
    os.makedirs(outdir, exist_ok=True)
    with open(path, 'rb') as f:
        t = mpqscan.read_tables(f)
        for a, b in [tuple(map(int, g.split(':'))) for g in sys.argv[3:]]:
            print('gap', a, b)
            carve(f, a, b, t['sector'], outdir)
