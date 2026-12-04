"""Every retail item display the realm carries, swept: what each of its models draws and whether the client has it.

  python tools/retail_item_sweep.py [request]        (default midnight) -> out/retail_items_sweep.md and .json

For every display of the request (retail_items.plan), every model file its resources name (every race's, sex's and
position's), read as retail stores it (MD21, TXID, AFID, SFID; the first skin's batches):
  * each batch's textures by type: 0 a file (TXID) -- packed?; 2 the display's model texture (ModelMaterialResourcesID
    or ItemDisplayInfoModelMatRes type 2); 3, 4, 5, 24 ItemDisplayInfoModelMatRes of that type and model index; any
    other type an item model is not given (the client draws it white) -- named;
  * each batch's shader: an explicit row (0x8000 | row) inside retail's table (36 rows), or the combiner bits;
  * texture motion: each batch's texture transform tracks (the client animates them), weight tracks;
  * animation: each sequence that is external (not resident, not an alias) has its .anim named (AFID) and packed, or
    none (played without keys: M2Retail::ResidentWithoutFile);
  * particles and ribbons: their textures packed.
Every gap is counted by kind, with up to five examples each.
"""
import collections
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import retail_files  # noqa: E402
import retail_items  # noqa: E402
from paths import GAME_DATA, OUT  # noqa: E402

ITEM_TYPES = (2, 3, 4, 5, 24)
# a collection (a model on the body's bones) is given the body's composites, every canvas type (CharacterApply)
BODY_TYPES = (1, 6, 8, 19, 20, 21, 22, 23, 25, 26, 27, 28, 29, 30)
COLLECTIONS = set()   # the collection models (item/objectcomponents/collections), filled by main


def held_files():
    import glob
    from storm import Archive
    held = set()
    for p in glob.glob(os.path.join(GAME_DATA, "Atherion", "*.MPQ")):
        try:
            with Archive(p) as a:
                held.update(n.lower() for n in a.names() if n.lower().startswith("filedata\\"))
        except Exception:
            pass
    return held


def arr(md, off):
    return struct.unpack_from("<II", md, off)


def sweep_model(fdid, data, held, model_types, add):
    chunks = dict(retail_files.chunks(data))
    md = chunks.get("MD21")
    if md is None:
        add("model: not chunked (no MD21)", fdid)
        return
    txid = struct.unpack_from("<%dI" % (len(chunks.get("TXID", b"")) // 4), chunks.get("TXID", b""))
    sfid = struct.unpack_from("<%dI" % (len(chunks.get("SFID", b"")) // 4), chunks.get("SFID", b""))
    afid = chunks.get("AFID", b"")
    anims = {}
    for i in range(0, len(afid) - 7, 8):
        aid, var, f = struct.unpack_from("<HHI", afid, i)
        anims[(aid, var)] = f

    n, o = arr(md, 0x50)
    textures = [struct.unpack_from("<II", md, o + i * 16) for i in range(n)]
    for i, (ttype, _flags) in enumerate(textures):
        if ttype == 0:
            f = txid[i] if i < len(txid) else 0
            if not f:
                add("texture: type 0 with no TXID file", fdid)
            elif "filedata\\%d.blp" % f not in held:
                add("texture: TXID file not packed", "%d (%d)" % (fdid, f))

    cn, co = arr(md, 0x80)
    combos = struct.unpack_from("<%dH" % cn, md, co) if cn else ()
    tn, to = arr(md, 0x98)
    xform_combos = struct.unpack_from("<%dh" % tn, md, to) if tn else ()
    xn, _ = arr(md, 0x60)

    if not sfid or "filedata\\%d.skin" % sfid[0] not in held:
        add("skin: first skin not packed", fdid)
        return
    skin = retail_cdn.read(sfid[0])
    # each batch's section's geoset id (M2SkinSection.skinSectionId): 0 the base geometry every model draws, else a
    # variant (group * 100 + n) drawn only when its group shows it
    sn_, so_ = struct.unpack_from("<II", skin, 0x1C)
    section_ids = [struct.unpack_from("<H", skin, so_ + i * 48)[0] for i in range(sn_)]
    collection = fdid in COLLECTIONS
    bn, bo = struct.unpack_from("<II", skin, 36)
    for b in range(bn):
        (flags, prio, shader, section, geoset, color, material, layer, count, combo, coord, weight,
         transform) = struct.unpack_from("<BbHHHHHHHHHHH", skin, bo + b * 24)
        if shader & 0x8000 and (shader & 0x7FFF) >= 36:
            add("shader: row past retail's table", "%d batch %d 0x%04X" % (fdid, b, shader))
        add("shader: count by row", "row %d" % (shader & 0x7FFF) if shader & 0x8000 else "combiner 0x%04X" % shader, count_only=True)
        for k in range(count):
            if combo + k >= len(combos) or combos[combo + k] >= len(textures):
                add("batch: texture combo out of range", "%d batch %d" % (fdid, b))
                continue
            ttype = textures[combos[combo + k]][0]
            if ttype == 0:
                continue
            where = section_ids[section] if section < len(section_ids) else 0
            part = "base geometry" if where == 0 else "a geoset variant"
            if ttype in ITEM_TYPES:
                if ttype not in model_types:
                    add("texture: type %d the display does not give, on %s" % (ttype, part),
                        "%d batch %d geoset %d" % (fdid, b, where))
            elif collection and ttype in BODY_TYPES:
                add("texture: type %d of a collection: the body's composite (CharacterApply)" % ttype, "", count_only=True)
            else:
                add("texture: type %d an item model is never given" % ttype, "%d batch %d" % (fdid, b))
            if transform + k < len(xform_combos) and xform_combos[transform + k] >= 0:
                if xform_combos[transform + k] >= xn:
                    add("motion: transform past the model's", "%d batch %d" % (fdid, b))
                else:
                    add("motion: animated textures (batches)", "", count_only=True)

    sn, so = arr(md, 0x1C)
    for i in range(sn):
        p = so + i * 64
        aid, var = struct.unpack_from("<HH", md, p)
        flags = struct.unpack_from("<I", md, p + 12)[0]
        if flags & 0x40 or flags & 0x20:
            continue
        f = anims.get((aid, var))
        if not f:
            add("animation: external, no file (played without keys)", "%d seq %d-%d" % (fdid, aid, var), count_only=True)
        elif "filedata\\%d.anim" % f not in held:
            add("animation: .anim not packed", "%d (%d)" % (fdid, f))


def main():
    request = sys.argv[1] if len(sys.argv) > 1 else "midnight"
    tables, index, sets, items, variants, displays, files = retail_items.plan(request)
    held = held_files()
    COLLECTIONS.update(retail_items.listfile_names("item/objectcomponents/collections/"))
    modelmat = collections.defaultdict(set)
    for r in tables["ItemDisplayInfoModelMatRes"]:
        modelmat[r["ItemDisplayInfoID"]].add((r["TextureType"], r["ModelIndex"]))

    gaps = collections.defaultdict(list)
    counts = collections.Counter()
    seen_models = set()

    def add(kind, example, count_only=False):
        counts[kind] += 1
        if not count_only and len(gaps[kind]) < 5:
            gaps[kind].append(example)
        elif count_only and example and len(gaps[kind]) < 40 and example not in gaps[kind]:
            gaps[kind].append(example)

    for d in displays:
        rec = tables["ItemDisplayInfo"].get(d)
        if not rec:
            add("display: not in retail's table", d)
            continue
        for mi, res in enumerate(rec["ModelResourcesID"]):
            if not res:
                continue
            types = {t for t, m in modelmat.get(d, ()) if m == mi}
            if rec["ModelMaterialResourcesID"][mi] or rec["ModelMaterialResourcesID"][0]:
                types.add(2)
            for f in index["models"].get(res, []):
                key = (f, tuple(sorted(types)))
                if key in seen_models:
                    continue
                seen_models.add(key)
                if "filedata\\%d.m2" % f not in held:
                    add("model: file not packed", "%d (display %d)" % (f, d))
                    continue
                data = retail_cdn.read(f)
                if not data:
                    add("model: unreadable", f)
                    continue
                try:
                    sweep_model(f, data, held, types, add)
                except Exception as e:  # noqa: BLE001 -- a broken file is a finding
                    add("model: unreadable structure", "%d (%s)" % (f, e))
        for mat in rec["ModelMaterialResourcesID"]:
            for f in index["textures"].get(mat, []) if mat else []:
                if "filedata\\%d.blp" % f not in held:
                    add("texture: model texture not packed", "%d (display %d)" % (f, d))
        for mat in index["materials"].get(d, []):
            for f in index["textures"].get(mat, []):
                if "filedata\\%d.blp" % f not in held:
                    add("texture: section texture not packed", "%d (display %d)" % (f, d))

    os.makedirs(OUT, exist_ok=True)
    lines = ["# Retail item sweep (%s)" % request, "",
             "%d displays, %d model files with their texture sets" % (len(displays), len(seen_models)), ""]
    for kind in sorted(counts):
        lines.append("- **%s**: %d%s" % (kind, counts[kind], ("  e.g. " + ", ".join(map(str, gaps[kind]))) if gaps[kind] else ""))
    with open(os.path.join(OUT, "retail_items_sweep.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(OUT, "retail_items_sweep.json"), "w", encoding="utf-8") as f:
        json.dump({"counts": counts, "examples": gaps}, f, indent=1)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
