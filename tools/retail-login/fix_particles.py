import math
import struct
import sys

OLD = 476
NEW = 492
GRAVITY_COMPRESSED = 0x800000
MULTI_TEXTURE = 0x10000000
UNKNOWN_TO_WOTLK = 0xE0000000 | MULTI_TEXTURE | GRAVITY_COMPRESSED
TRACKS = (0x34, 0x48, 0x5C, 0x70, 0x84, 0x98, 0xB0, 0xC8, 0xDC, 0xF0, 0x1C8)
GRAVITY = 0x84
ZSOURCE = 0xF0


def md20(raw):
    if raw[:4] == b'MD20':
        return raw
    pos = 0
    while pos < len(raw):
        tag, size = raw[pos:pos + 4], struct.unpack_from('<I', raw, pos + 4)[0]
        if tag == b'MD21':
            return raw[pos + 8:pos + 8 + size]
        pos += 8 + size
    raise SystemExit('no MD21 chunk')


def gravity_scalar(packed):
    x, y, z = struct.unpack('<bbh', packed)
    dx, dy = x / 128.0, y / 128.0
    dz = math.sqrt(max(0.0, 1.0 - dx * dx - dy * dy))
    mag = z * 0.04238648
    if mag < 0:
        dz, mag = -dz, -mag
    return -dz * mag


def track_values(out, p, track):
    n_anim, anim_ofs = struct.unpack_from('<II', p, track + 0xC)
    for a in range(n_anim):
        n_val, val_ofs = struct.unpack_from('<II', out, anim_ofs + 8 * a)
        for v in range(n_val):
            yield val_ofs + 4 * v


def convert(raw_path, out_path):
    src = md20(open(raw_path, 'rb').read())
    out = bytearray(open(out_path, 'rb').read())
    if out[:4] != b'MD20' or struct.unpack_from('<I', out, 4)[0] != 264:
        raise SystemExit('converted file must be MD20 v264')
    if struct.unpack_from('<I', out, 0x128)[0]:
        raise SystemExit('emitters already present: run on fresh converter output only')
    count, ofs = struct.unpack_from('<II', src, 0x128)
    if struct.unpack_from('<I', src, 4)[0] < 272 or count == 0:
        print('no emitters to convert')
        return
    if out[ofs:ofs + NEW * count] != src[ofs:ofs + NEW * count]:
        raise SystemExit('emitter data moved during conversion')
    n_tex = struct.unpack_from('<I', out, 0x50)[0]
    n_bones = struct.unpack_from('<I', out, 0x2C)[0]
    seen = set()
    block = bytearray()
    for i in range(count):
        p = bytearray(src[ofs + i * NEW:ofs + i * NEW + OLD])
        for track in TRACKS:
            for sub in (4, 0xC):
                n, at = struct.unpack_from('<II', p, track + sub)
                if n:
                    if at in seen:
                        raise SystemExit(f'emitter {i}: shared track array {at:#x}')
                    seen.add(at)
        flags = struct.unpack_from('<I', p, 4)[0]
        if flags & MULTI_TEXTURE:
            struct.pack_into('<H', p, 0x16, struct.unpack_from('<H', p, 0x16)[0] & 0x1F)
        if flags & GRAVITY_COMPRESSED:
            for at in track_values(out, p, GRAVITY):
                struct.pack_into('<f', out, at, gravity_scalar(bytes(out[at:at + 4])))
        # Retail zSource (255 here) flings 3.3.5 particles off-screen; emit along the emitter normal instead.
        for at in track_values(out, p, ZSOURCE):
            struct.pack_into('<f', out, at, 0.0)
        struct.pack_into('<I', p, 4, flags & ~UNKNOWN_TO_WOTLK)
        p[0x28] = min(p[0x28], 6)
        p[0x29] = min(max(p[0x29], 1), 3)
        p[0x2C] = 0
        p[0x2D] = 0
        tex, bone = struct.unpack_from('<H', p, 0x16)[0], struct.unpack_from('<H', p, 0x14)[0]
        if tex >= n_tex or bone >= n_bones:
            raise SystemExit(f'emitter {i}: texture {tex} or bone {bone} out of range')
        block += p
    while len(out) % 16:
        out.append(0)
    struct.pack_into('<II', out, 0x128, count, len(out))
    out += block
    open(out_path, 'wb').write(out)
    print(f'{count} emitters restored at {struct.unpack_from("<I", out, 0x12C)[0]:#x}')


if __name__ == '__main__':
    convert(sys.argv[1], sys.argv[2])
