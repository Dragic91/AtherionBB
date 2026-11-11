#!/usr/bin/env python3
"""Find code references (imm32 = VA) to strings at given file offsets in a PE32 file."""
import struct, sys
data = open(sys.argv[1], 'rb').read()
pe = struct.unpack_from('<I', data, 0x3c)[0]
nsec = struct.unpack_from('<H', data, pe + 6)[0]
optsz = struct.unpack_from('<H', data, pe + 20)[0]
base = struct.unpack_from('<I', data, pe + 24 + 28)[0]
secs = []
o = pe + 24 + optsz
for i in range(nsec):
    name = data[o:o + 8].rstrip(b'\0').decode()
    vsize, va, rsize, raw = struct.unpack_from('<IIII', data, o + 8)
    secs.append((name, va, vsize, raw, rsize)); o += 40
def off2va(off):
    for n, va, vs, raw, rs in secs:
        if raw <= off < raw + rs:
            return base + va + off - raw
def va2off(v):
    for n, va, vs, raw, rs in secs:
        if base + va <= v < base + va + rs:
            return v - base - va + raw
print('base %x' % base, secs)
for s in sys.argv[2:]:
    off = int(s, 16); va = off2va(off)
    pat = struct.pack('<I', va)
    refs = []
    i = data.find(pat)
    while i >= 0:
        refs.append(off2va(i)); i = data.find(pat, i + 1)
    print('str off %x va %x refs %s' % (off, va, ['%x' % r for r in refs if r]))
