"""Every retail model the client can load, swept: what each needs and whether the client has it, whatever it belongs to
(a mount, a spell's effect, a missile, an item, a creature).

  python tools/retail_model_sweep.py [limit]         -> out/retail_models_sweep.md and .json

For every filedata\\*.m2 of Data\\Atherion's archives, read as retail stores it (MD21 and its chunks):
  * files: each skin (SFID), texture (TXID), animation (AFID), bone set (BFID), skeleton and its parents (SKID, SKPD),
    physics (PFID) and particle model (GPID, RPID) packed;
  * structure: version, a sequence naming no animation file while its skeleton's does;
  * what it draws: texture types, material flags and blend modes, particle emitter kinds, chunks present.
Every gap is counted by kind with examples; the features are counted so a drawing gap is measured by what uses it.
"""
import collections
import glob
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_files  # noqa: E402
from paths import GAME_DATA, OUT  # noqa: E402
from storm import Archive  # noqa: E402


def ids(payload, stride=4, offset=0):
    return [struct.unpack_from("<I", payload, i + offset)[0] for i in range(0, len(payload) - stride + 1, stride)]


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    archives = []
    owner = {}

    for path in sorted(glob.glob(os.path.join(GAME_DATA, "Atherion", "*.MPQ"))):
        try:
            archive = Archive(path)
        except Exception:  # noqa: BLE001 -- one the library cannot open is named below
            print("cannot open", path)
            continue
        archives.append(archive)
        for name in archive.names():
            lowered = name.lower()
            if lowered.startswith("filedata\\"):
                owner.setdefault(lowered, archive)

    print(len(owner), "files in", len(archives), "archives")
    gaps = collections.defaultdict(list)
    counts = collections.Counter()
    features = collections.Counter()

    def add(kind, example):
        counts[kind] += 1
        if len(gaps[kind]) < 8:
            gaps[kind].append(example)

    def has(fid, ext):
        return ("filedata\\%d.%s" % (fid, ext)) in owner

    models = sorted(n for n in owner if n.endswith(".m2"))

    if limit:
        models = models[:limit]

    for at, name in enumerate(models):
        if at % 5000 == 0:
            print(at, "/", len(models), flush=True)

        fid = int(name[len("filedata\\"):-3])

        try:
            data = owner[name].read(name)
        except Exception as e:  # noqa: BLE001
            add("model: unreadable", "%d (%s)" % (fid, e))
            continue

        if not data:
            add("model: empty", fid)
            continue

        try:
            chunks = dict(retail_files.chunks(data))
        except Exception as e:  # noqa: BLE001
            add("model: bad chunks", "%d (%s)" % (fid, e))
            continue

        md = chunks.get("MD21")

        if md is None:
            features["format: not chunked"] += 1
            continue

        version = struct.unpack_from("<I", md, 4)[0]
        features["version %d" % version] += 1

        for tag in chunks:
            features["chunk " + tag] += 1

        for f in ids(chunks.get("SFID", b"")):
            if f and not has(f, "skin"):
                add("file: skin not packed", "%d of %d" % (f, fid))

        for f in ids(chunks.get("TXID", b"")):
            if f and not has(f, "blp"):
                add("file: texture not packed", "%d of %d" % (f, fid))

        for f in ids(chunks.get("AFID", b""), 8, 4):
            if f and not has(f, "anim"):
                add("file: animation not packed", "%d of %d" % (f, fid))

        for f in ids(chunks.get("BFID", b"")):
            if f and not has(f, "bone"):
                add("file: bone set not packed", "%d of %d" % (f, fid))

        for f in ids(chunks.get("PFID", b"")):
            if f and not has(f, "phys"):
                add("file: physics not packed", "%d of %d" % (f, fid))

        for tag in ("GPID", "RPID"):
            for f in ids(chunks.get(tag, b"")):
                if f:
                    features["particle model %s" % tag] += 1
                    if not has(f, "m2"):
                        add("file: particle model not packed", "%d of %d" % (f, fid))

        for f in ids(chunks.get("SKID", b"")):
            walked = 0
            while f:
                if not has(f, "skel"):
                    add("file: skeleton not packed", "%d of %d" % (f, fid))
                    break
                skeleton = dict(retail_files.chunks(owner["filedata\\%d.skel" % f].read("filedata\\%d.skel" % f)))
                for a in ids(skeleton.get("AFID", b""), 8, 4):
                    if a and not has(a, "anim"):
                        add("file: skeleton's animation not packed", "%d of skeleton %d" % (a, f))
                parent = skeleton.get("SKPD")
                f = struct.unpack_from("<I", parent, 8)[0] if parent and len(parent) >= 12 else 0
                walked += 1
                if walked > 8:
                    add("structure: skeleton parents loop", fid)
                    break

        count, offset = struct.unpack_from("<II", md, 0x50)     # textures
        for i in range(count):
            features["texture type %d" % struct.unpack_from("<I", md, offset + i * 16)[0]] += 1

        count, offset = struct.unpack_from("<II", md, 0x70)     # materials
        for i in range(count):
            flags, blend = struct.unpack_from("<HH", md, offset + i * 4)
            features["blend mode %d" % blend] += 1
            for bit in range(16):
                if flags & (1 << bit):
                    features["material flag 0x%X" % (1 << bit)] += 1

        count, offset = struct.unpack_from("<II", md, 0x128)    # particles
        if count:
            size = 0x1EC     # M2Retail.cpp R_PARTICLE_RETAIL
            for i in range(count):
                p = offset + i * size
                flags = struct.unpack_from("<I", md, p + 4)[0]
                blend, kind = struct.unpack_from("<BB", md, p + 40)
                features["emitter type %d" % kind] += 1
                features["emitter blend %d" % blend] += 1
                for bit in range(32):
                    if flags & (1 << bit):
                        features["emitter flag 0x%X" % (1 << bit)] += 1

        count = struct.unpack_from("<I", md, 0x120)[0]          # ribbons
        if count:
            features["model with ribbons"] += 1

    os.makedirs(OUT, exist_ok=True)
    lines = ["# Retail model sweep", "", "%d models, %d files" % (len(models), len(owner)), "", "## Gaps", ""]
    for kind in sorted(counts):
        lines.append("- **%s**: %d  e.g. %s" % (kind, counts[kind], ", ".join(map(str, gaps[kind]))))
    lines += ["", "## What they use", ""]
    for kind in sorted(features):
        lines.append("- %s: %d" % (kind, features[kind]))
    with open(os.path.join(OUT, "retail_models_sweep.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(OUT, "retail_models_sweep.json"), "w", encoding="utf-8") as f:
        json.dump({"gaps": counts, "examples": gaps, "features": features}, f, indent=1)
    print("\n".join(lines[:60]))


if __name__ == "__main__":
    main()
