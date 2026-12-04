"""Retail's M3 for the client: the models the census found, their libraries, textures and programs, by FileDataID (M3Model.cpp, LR28).

  python tools/retail_m3_pack.py <folder>     write <folder>\\retail-m3.MPQ, the main session's to deploy

Models go as FileData\\<id>.m3, libraries .mtl3lib, textures .blp. A program goes as FileData\\<id>.m3prog: a count, each program's size, then its
DXBC, byte for byte as retail's GXSH holds it, in the archive's order (M3Programs::Parse). The client has no use for retail's zlib wrapping.

5916032 goes too, and the client refuses it as retail does: its library's PS 6099348 is not in the build (0x1011290f0, "missing shader files").
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import retail_m3_check as check  # noqa: E402
from storm import write_archive  # noqa: E402


def proxy(box, radius):
    """The M2 a CM2Model holds for an M3 (M3WorldRender.cpp): one bone, one sequence, one vertex, no batch, M3DT's box. So the engine's model, with its
    parent, its attach, its fade and its lifetime, stands where retail's CM3Model and CM2Model share a base at 0x1010a8070, and it goes through the parser
    every model does. Returns the .m2 and its 00.skin. Layout: the 3.3.5 client's own M2 reader."""
    header = 0x130
    name = b"m3\0\0"
    at = header
    name_at = at
    at += len(name)
    seq_at = at
    sequence = struct.pack("<HHIfIhHIII6ffhH", 0, 0, 1000, 0.0, 0x20, 0x7fff, 0, 0, 0, 150, *box, radius, -1, 0)
    assert len(sequence) == 0x40
    at += len(sequence)
    lookup_at = at
    lookup = struct.pack("<hh", 0, 0)
    at += len(lookup)
    bone_at = at
    track = struct.pack("<HhIIII", 0, -1, 0, 0, 0, 0)
    bone = struct.pack("<iIhHI", -1, 0, -1, 0, 0) + track * 3 + struct.pack("<3f", 0.0, 0.0, 0.0)
    assert len(bone) == 0x58
    at += len(bone)
    vertex_at = at
    vertex = struct.pack("<3f4B4B3f2f2f", 0.0, 0.0, 0.0, 255, 0, 0, 0, 0, 0, 0, 0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0)
    assert len(vertex) == 48
    at += len(vertex)
    bones_at = at
    bones = struct.pack("<hh", 0, 0)
    at += len(bones)
    head = bytearray(header)
    struct.pack_into("<4sIII", head, 0, b"MD20", 264, len(name), name_at)
    struct.pack_into("<II", head, 0x1C, 1, seq_at)
    struct.pack_into("<II", head, 0x24, 1, lookup_at)
    struct.pack_into("<II", head, 0x2C, 1, bone_at)
    struct.pack_into("<II", head, 0x3C, 1, vertex_at)
    struct.pack_into("<I", head, 0x44, 1)
    struct.pack_into("<II", head, 0x78, 1, bones_at)
    struct.pack_into("<6ff", head, 0xA0, *box, radius)
    struct.pack_into("<6ff", head, 0xBC, *box, radius)
    model = bytes(head) + name + sequence + lookup + bone + vertex + bones
    skin_header = 0x30
    indices = struct.pack("<H", 0)
    triangles = struct.pack("<3H", 0, 0, 0)
    props = struct.pack("<4B", 0, 0, 0, 0)
    a, b, c = skin_header, skin_header + len(indices), skin_header + len(indices) + len(triangles)
    skin = struct.pack("<4s11I", b"SKIN", 1, a, 3, b, 1, c, 0, 0, 0, 0, 1) + indices + triangles + props
    return model, skin


def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else None
    if not folder:
        print(__doc__)
        return 2
    files, libs, programs, textures = [], {}, set(), set()
    for fid in check.MODELS:
        data = retail_cdn.read(fid)
        files.append(("FileData\\%d.m3" % fid, data))
        header = data[16:16 + 88]
        model, skin = proxy(struct.unpack_from("<6f", header, 28), struct.unpack_from("<f", header, 52)[0])
        files.append(("FileData\\%d.m2" % fid, model))
        files.append(("FileData\\%d00.skin" % fid, skin))
        for magic, body, _, _ in check.chunks16(data, check.TOP, "file"):
            if magic == b"M3SI":
                for inst in check.instances(body):
                    if inst["library"] not in libs:
                        libs[inst["library"]] = retail_cdn.read(inst["library"])
                        files.append(("FileData\\%d.mtl3lib" % inst["library"], libs[inst["library"]]))
                    textures.update(inst["block"]["textures"].values())
    for raw in libs.values():
        shaders, materials = check.library(raw)
        for s in shaders.values():
            programs.update((s["vs"], s["ps"]))
            textures.update(s["defaults"]["textures"].values())
        for m in materials.values():
            textures.update(m["block"]["textures"].values())
    held = 0
    for pid in sorted(programs):
        try:
            code = check.programs(check.tafg(retail_cdn.read(pid))[b"05XD"])
        except retail_cdn.CdnError:
            print("program %d is not in the build: its model is refused, as retail refuses it" % pid)
            continue
        files.append(("FileData\\%d.m3prog" % pid, struct.pack("<I", len(code)) + b"".join(struct.pack("<I", len(c)) for c in code) + b"".join(code)))
        held += 1
    count = 0
    for t in sorted(textures):
        if t:
            files.append(("FileData\\%d.blp" % t, retail_cdn.read(t)))
            count += 1
    os.makedirs(folder, exist_ok=True)
    archive = os.path.join(folder, "retail-m3.MPQ")
    write_archive(archive, files)
    print("%s: %d models, %d libraries, %d programs, %d textures, %d bytes" % (archive, len(check.MODELS), len(libs), held, count, sum(len(d) for _, d in files)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
