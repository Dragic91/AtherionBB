"""Every playable body retail draws, swept: what its model and its collections sample and whether the look gives it.

  python tools/retail_race_sweep.py            -> out/retail_races_sweep.md and .json

For every playable race and sex (PlayableRaceBit 0..31) and its other form (UnalteredVisualRaceID), the body's
ChrModel with retail's default look for a warrior, through the client's own resolver (AtherionRetailLook: the very
Customization.cpp Atherion.exe compiles), and every collection model any of the body's choices names
(ChrCustomizationSkinnedModel):
  * each texture type the model's batches sample (MD21 textures through the skin's texture combos), and what gives
    it: a composite the look builds (a canvas with layers), a canvas with no layer in the default look (the client
    builds no composite for it: the engine's default texture shows), an item's texture type (2, 3, 4, 5, 24 on a
    collection), a file of the model's own (type 0), or nothing;
  * the shader rows past retail's table, the textures and skins not packed (as retail_item_sweep);
  * the default look's layers each with a file.
Every gap is counted by kind, with up to five examples each.
"""
import collections
import json
import os
import re
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import retail_db2  # noqa: E402
import retail_files  # noqa: E402
from paths import OUT, ROOT  # noqa: E402
from retail_item_sweep import held_files  # noqa: E402

LOOK = os.path.join(ROOT, "..", "client", "out", "build", "x64-Release", "bin", "AtherionRetailLook.exe")
ITEM_TYPES = {2, 3, 4, 5, 24}


def look(race, sex):
    """(canvas types, types with layers) of the body's default look, as the client resolves it."""
    out = subprocess.run([LOOK, retail_cdn.files_dir(), str(race), str(sex), "1"], capture_output=True, text=True)
    canvases = {int(m) for m in re.findall(r"canvas type\s+(\d+)", out.stdout)}
    layered = {int(m) for m in re.findall(r"layer type\s+(\d+)", out.stdout)}
    untextured = len(re.findall(r"texture\s+0\s+rect", out.stdout))
    return canvases, layered, untextured


def sampled_types(fdid, held, add, label):
    """Texture types the model's first skin's batches sample (type 0 files checked as packed)."""
    data = retail_cdn.read(fdid)
    if not data:
        add("model: unreadable", label)
        return set()
    chunks = dict(retail_files.chunks(data))
    md = chunks.get("MD21")
    if md is None:
        add("model: not chunked (no MD21)", label)
        return set()
    txid = struct.unpack_from("<%dI" % (len(chunks.get("TXID", b"")) // 4), chunks.get("TXID", b""))
    sfid = struct.unpack_from("<%dI" % (len(chunks.get("SFID", b"")) // 4), chunks.get("SFID", b""))
    n, o = struct.unpack_from("<II", md, 0x50)
    textures = [struct.unpack_from("<II", md, o + i * 16)[0] for i in range(n)]
    cn, co = struct.unpack_from("<II", md, 0x80)
    combos = struct.unpack_from("<%dH" % cn, md, co) if cn else ()
    if not sfid or "filedata\\%d.skin" % sfid[0] not in held:
        add("skin: first skin not packed", label)
        return set()
    skin = retail_cdn.read(sfid[0])
    bn, bo = struct.unpack_from("<II", skin, 36)
    used = set()
    for b in range(bn):
        (flags, prio, shader, section, geoset, color, material, layer, count, combo, coord, weight,
         transform) = struct.unpack_from("<BbHHHHHHHHHHH", skin, bo + b * 24)
        if shader & 0x8000 and (shader & 0x7FFF) >= 36:
            add("shader: row past retail's table", "%s 0x%04X" % (label, shader))
        for k in range(count):
            if combo + k >= len(combos) or combos[combo + k] >= len(textures):
                add("batch: texture combo out of range", label)
                continue
            i = combos[combo + k]
            ttype = textures[i]
            if ttype == 0:
                f = txid[i] if i < len(txid) else 0
                if not f:
                    add("texture: type 0 with no TXID file", label)
                elif "filedata\\%d.blp" % f not in held:
                    add("texture: TXID file not packed", "%s (%d)" % (label, f))
            used.add(ttype)
    return used


def main():
    t = retail_db2.Tables()
    held = held_files()
    gaps = collections.defaultdict(list)
    counts = collections.Counter()
    rows = []

    def add(kind, example):
        counts[kind] += 1
        if len(gaps[kind]) < 5 and example not in gaps[kind]:
            gaps[kind].append(example)

    races = [r for r in t["ChrRaces"] if 0 <= r["PlayableRaceBit"] < 32]
    ids = sorted({r["ID"] for r in races} | {r["UnalteredVisualRaceID"] for r in races if r["UnalteredVisualRaceID"] > 0})
    by_model = {}
    for link in t["ChrRaceXChrModel"]:
        if link["ChrRacesID"] in ids:
            by_model.setdefault(link["ChrModelID"], (link["ChrRacesID"], link["Sex"]))

    options = collections.defaultdict(list)
    for o in t["ChrCustomizationOption"]:
        options[o["ChrModelID"]].append(o["ID"])
    choices = collections.defaultdict(list)
    for c in t["ChrCustomizationChoice"]:
        choices[c["ChrCustomizationOptionID"]].append(c["ID"])
    elements = collections.defaultdict(list)
    for e in t["ChrCustomizationElement"]:
        elements[e["ChrCustomizationChoiceID"]].append(e)

    for model_id, (race, sex) in sorted(by_model.items()):
        chr_model = t["ChrModel"].get(model_id)
        display = t["CreatureDisplayInfo"].get(chr_model["DisplayID"]) if chr_model else None
        data = t["CreatureModelData"].get(display["ModelID"]) if display else None
        name = "%s %s (ChrModel %d)" % (t["ChrRaces"].get(race)["ClientFileString"], "MF"[sex], model_id)
        if not data or not data["FileDataID"]:
            add("body: no model", name)
            continue
        canvases, layered, untextured = look(race, sex)
        if untextured:
            add("look: layer without a texture", name)
        body_types = sampled_types(data["FileDataID"], held, add, name)
        row = {"body": name, "model": data["FileDataID"], "canvases": sorted(canvases), "layered": sorted(layered),
               "samples": sorted(body_types), "collections": {}}
        for ty in sorted(body_types):
            if ty == 0:
                continue
            if ty in layered:
                continue
            add("body: type %d sampled, %s" % (ty, "a canvas with no layer in the default look" if ty in canvases
                                                     else "no canvas"), name)

        # every collection any of the body's choices names
        skinned = set()
        for option in options.get(model_id, []):
            for choice in choices.get(option, []):
                for e in elements.get(choice, []):
                    if e["ChrCustomizationSkinnedModelID"]:
                        s = t["ChrCustomizationSkinnedModel"].get(e["ChrCustomizationSkinnedModelID"])
                        if s and s["CollectionsFileDataID"]:
                            skinned.add(s["CollectionsFileDataID"])
        for fdid in sorted(skinned):
            label = "%s collection %d" % (name, fdid)
            if "filedata\\%d.m2" % fdid not in held:
                add("collection: model not packed", label)
                continue
            types = sampled_types(fdid, held, add, label)
            row["collections"][fdid] = sorted(types)
            for ty in sorted(types):
                if ty == 0 or ty in layered:
                    continue
                add("collection: type %d sampled, %s" % (ty, "a canvas with no layer in the default look" if ty in canvases
                                                           else "no canvas"), label)
        rows.append(row)

    os.makedirs(OUT, exist_ok=True)
    lines = ["# Retail race sweep", "", "%d bodies" % len(rows), ""]
    for kind in sorted(counts):
        lines.append("- **%s**: %d  e.g. %s" % (kind, counts[kind], ", ".join(map(str, gaps[kind]))))
    lines += ["", "| body | canvases | with layers | body samples |", "|---|---|---|---|"]
    for r in rows:
        lines.append("| %s | %s | %s | %s |" % (r["body"], r["canvases"], r["layered"], r["samples"]))
    with open(os.path.join(OUT, "retail_races_sweep.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(OUT, "retail_races_sweep.json"), "w", encoding="utf-8") as f:
        json.dump({"counts": counts, "examples": gaps, "bodies": rows}, f, indent=1)
    print("\n".join(lines[:60]))


if __name__ == "__main__":
    main()
