"""The wardrobe's every appearance against retail's tables and the game's archives, offline: no client.

  python tools/transmog_audit.py [--deep]       -> out/transmog_audit.md, the lists in out/transmog_audit.json

For every source of Atherion\\Wardrobe.bin, on every body (each race and sex a character can be drawn as):
  * its item has a row in the client's table (Item.dbc and its appendices), with the source's display and inventory type;
  * its display resolves: a link to retail's display (ItemDisplayLink), or 3.3.5's own row and files;
  * every file the body picks, by the rule of ItemDisplays.cpp (PickFor, PickFile, ModelKind, retail's 0x10005f2a0, 0x10005f080,
    0x10005ec70, 0x10005b2b0, 0x1000657e0), is in the archives. --deep opens each model and asks after its skin, skeleton and textures;
  * the camera row exists, by the rule of TransmogCollectionApi.cpp's SourceCamera (retail's 0x102398720).
For every body: the transmog skin (the Transmog choice of each option of Flags 16, retail's 0x100088460) and its files; the setup gear.
For every set: its pieces. For every illusion: its visual and models.

A body with no file for an item may be retail's own gap (retail draws nothing there): those are "no file for this body", listed apart
from "picked, not packed", which is ours.
"""
import collections
import glob
import json
import os
import re
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_db2  # noqa: E402
from dbc import Dbc  # noqa: E402
from paths import GAME_DATA, OUT, ROOT  # noqa: E402
from storm import Archive  # noqa: E402

BS = chr(92)
CLIENT = os.path.join(os.path.dirname(ROOT), "client", "WoW", "Source", "Retail") if not os.path.isdir(os.path.join(ROOT, "client")) else os.path.join(ROOT, "client", "WoW", "Source", "Retail")
HEAD, SHOULDER, SHIRT, CHEST, BELT, PANTS, BOOTS, WRISTS, GLOVES, TABARD, CAPE = range(11)
SLOT_OF_TYPE = {1: HEAD, 3: SHOULDER, 4: SHIRT, 5: CHEST, 20: CHEST, 6: BELT, 7: PANTS, 8: BOOTS, 9: WRISTS, 10: GLOVES, 19: TABARD, 16: CAPE}
WEAPON_TYPES = {13, 14, 15, 17, 21, 22, 23, 25, 26}
K_ROW = [[1, 4], [1, 1], [4, 0], [4, 0], [1, 4], [4, 0], [4, 0], [4, 0], [4, 0], [0, 0], [6, 8]]   # ItemDisplays.cpp, table 0x103719FA0
SETUP_GEAR = [78420, 78425, 78427, 78426, 78416]                                                   # Blizzard_TransmogShared.lua:44


def load_archives():
    """name (lower) -> archive path, later archives last: enough to say what exists; and the open archives"""
    paths = sorted(glob.glob(os.path.join(GAME_DATA, "Atherion", "*.MPQ"))) + sorted(glob.glob(os.path.join(GAME_DATA, "*.MPQ"))) + \
        sorted(glob.glob(os.path.join(GAME_DATA, "enUS", "*.MPQ")))
    names = {}
    opened = {}
    for path in paths:
        try:
            archive = Archive(path)
        except OSError:
            continue
        opened[path] = archive
        for name in archive.names("*"):
            names[name.lower()] = path
    return names, opened


def read(names, opened, name):
    path = names.get(name.lower())
    return opened[path].read(name) if path else None


def catalogue(data):
    assert data[:4] == b"ATWD"
    counts = struct.unpack_from("<8I", data, 8)
    at = 52
    sources = []
    for i in range(counts[0]):
        rec = struct.unpack_from("<10I8B", data, at)
        at += 48
        sources.append(dict(id=rec[0], item=rec[1], visual=rec[2], display=rec[3], collection=rec[10], invtype=rec[11],
                            flags=rec[14], itemclass=rec[15], subclass=rec[16]))
    sets = []
    for i in range(counts[1]):
        rec = struct.unpack_from("<10I4B", data, at)
        at += 44
        sets.append(dict(id=rec[0], classmask=rec[3], flags=rec[7]))
    items = []
    for i in range(counts[2]):
        items.append(struct.unpack_from("<3I", data, at))
        at += 12
    illusions = []
    for i in range(counts[3]):
        rec = struct.unpack_from("<8I", data, at)
        at += 32
        illusions.append(dict(id=rec[0], enchant=rec[1], visual=rec[2], flags=rec[4]))
    return sources, sets, items, illusions


class Picker:
    """ItemDisplays.cpp's PickFor and PickFile"""

    def __init__(self, t):
        self.model = {r["ID"]: r for r in t["ComponentModelFileData"]}
        self.texture = {r["ID"]: r for r in t["ComponentTextureFileData"]}
        self.races = {r["ID"]: r for r in t["ChrRaces"]}

    def pick_for(self, files, table, race, sex, klass, position):
        best = 0
        best_rank = 1 << 30
        for f in files:
            r = table.get(f)
            fsex = r["GenderIndex"] if r else 3
            fclass = r["ClassID"] if r else 0
            frace = r["RaceID"] if r else 0
            fpos = r.get("PositionIndex", -1) if r else -1
            sex_own = sex <= 1 and fsex == sex
            class_own = klass and fclass == klass
            race_own = race and frace == race
            pos_own = position != -1 and fpos == position
            if (not sex_own and fsex < 2) or (not class_own and fclass) or (not race_own and frace) or \
                    (not pos_own and position != -1 and fpos != -1):
                continue
            rank = (0 if class_own else 8) + (0 if race_own else 4) + (2 if sex_own else 0) + (0 if pos_own else 1)
            if rank <= best_rank:
                best_rank = rank
                best = f
        return best

    def pick(self, files, table, race, sex, klass, position, texture):
        f = self.pick_for(files, table, race, sex, klass, position)
        rec = None if (f or not race) else self.races.get(race)
        guard = 0
        kind = "Texture" if texture else "Model"
        while rec and guard < 16:
            male = rec["Male%sFallbackRaceID" % kind]
            female = rec["Female%sFallbackRaceID" % kind]
            nxt = male if sex == 0 else female if sex == 1 else (male if male == female else 0)
            nsex = rec["Male%sFallbackSex" % kind] if sex == 0 else rec["Female%sFallbackSex" % kind] if sex == 1 else sex
            if not nxt:
                return 0
            f = self.pick_for(files, table, nxt, nsex, klass, position)
            if f:
                return f
            rec = self.races.get(nxt)
            guard += 1
        return f


def drawn_as():
    """Races.cpp's kDrawnAs: a retail race as the 3.3.5 race it is drawn as"""
    text = open(os.path.join(CLIENT, "Bodies", "Races.cpp"), encoding="utf-8").read()
    block = text[text.index("kDrawnAs[]"):]
    block = block[:block.index("};")]
    out = {}
    for race, base in re.findall(r"\{\s*(\d+)\s*,\s*(\d+)", block):
        out[int(race)] = int(base)
    return out


def weapon_subclass():
    text = open(os.path.join(CLIENT, "Wardrobe", "WeaponCameraSubclass.inc"), encoding="utf-8").read()
    return {int(a): int(b) for a, b in re.findall(r"\{\s*(\d+)\s*,\s*(\d+)\s*\}", text)}


def main():
    deep = "--deep" in sys.argv
    start = time.time()
    t = retail_db2.Tables()
    names, opened = load_archives()
    print("archives", len(opened), "names", len(names), flush=True)

    def has(fid, ext):
        return ("filedata" + BS + "%d.%s" % (fid, ext)) in names

    sources, sets, set_items, illusions = catalogue(read(names, opened, "Atherion" + BS + "Wardrobe.bin"))
    print("sources", len(sources), "sets", len(sets), "set items", len(set_items), "illusions", len(illusions), flush=True)

    # the client's tables: the last Item.dbc of the stock chain, then the appendices
    item = {}
    display35 = {}
    link = {}

    def tables(name):
        out = []
        for path in sorted(opened):
            if opened[path].has(name):
                out.append(path)
        return out

    stock = os.path.join(GAME_DATA, "enUS", "patch-enUS-3.MPQ")
    appendix_item = "DBFilesClient" + BS + "Atherion" + BS + "Item.dbc"
    appendix_display = "DBFilesClient" + BS + "Atherion" + BS + "ItemDisplayInfo.dbc"
    rows = [opened[stock].read("DBFilesClient" + BS + "Item.dbc")] + [opened[p].read(appendix_item) for p in tables(appendix_item)]
    for data in rows:
        count, fields, size, block = struct.unpack_from("<4I", data, 4)
        for i in range(count):
            r = struct.unpack_from("<8i", data, 20 + i * size)
            item[r[0]] = r
    print("Item rows", len(item), flush=True)

    # ItemDisplayInfo: id, model[2], texture[2], icon[2], geoset[3], flags, visual, sound, helm[2], section[8], itemvisual, particle
    disp_rows = [opened[stock].read("DBFilesClient" + BS + "ItemDisplayInfo.dbc")] + [opened[p].read(appendix_display) for p in tables(appendix_display)]
    for data in disp_rows:
        count, fields, size, block = struct.unpack_from("<4I", data, 4)
        strings = 20 + count * size

        def text(off):
            if not off:
                return ""
            end = data.index(b"\0", strings + off)
            return data[strings + off:end].decode("latin-1")

        for i in range(count):
            r = struct.unpack_from("<%di" % fields, data, 20 + i * size)
            display35[r[0]] = dict(model=[text(r[1]), text(r[2])], texture=[text(r[3]), text(r[4])], sections=[text(r[15 + k]) for k in range(8)], visual=r[23])
    print("ItemDisplayInfo rows", len(display35), flush=True)

    for name in ("ItemDisplayLink.dbc", "ItemDisplayLinkClassic.dbc"):
        full = "DBFilesClient" + BS + "Atherion" + BS + name
        for path in tables(full):
            data = opened[path].read(full)
            count = struct.unpack_from("<I", data, 4)[0]
            for i in range(count):
                a, b = struct.unpack_from("<2I", data, 20 + i * 8)
                link[a] = b
    print("links", len(link), flush=True)

    picker = Picker(t)
    info = {r["ID"]: r for r in t["ItemDisplayInfo"]}
    materials = collections.defaultdict(list)
    for r in t["ItemDisplayInfoMaterialRes"]:
        materials[r["ItemDisplayInfoID"]].append(r)
    textures = collections.defaultdict(list)
    for r in t["TextureFileData"]:
        if r["UsageType"] == 0:
            textures[r["MaterialResourcesID"]].append(r["FileDataID"])
    models = collections.defaultdict(list)
    for r in t["ModelFileData"]:
        models[r["ModelResourcesID"]].append(r["FileDataID"])
    model_mat = collections.defaultdict(list)
    for r in t["ItemDisplayInfoModelMatRes"]:
        model_mat[r["ItemDisplayInfoID"]].append(r)

    # the bodies
    races = {r["ID"]: r for r in t["ChrRaces"]}
    playable = {r["ID"] for r in races.values() if 0 <= r["PlayableRaceBit"] < 32}
    playable |= {races[r]["UnalteredVisualRaceID"] for r in list(playable) if races[r]["UnalteredVisualRaceID"] > 0}
    body_rows = [(r["ChrRacesID"], r["Sex"], r["ChrModelID"]) for r in t["ChrRaceXChrModel"] if r["ChrRacesID"] in playable]
    print("bodies", len(body_rows), flush=True)

    fails = collections.defaultdict(list)
    counts = collections.Counter()

    def fail(kind, row):
        counts[kind] += 1
        if len(fails[kind]) < 400:
            fails[kind].append(row)

    # ---- the catalogue against the tables
    by_id = {s["id"]: s for s in sources}
    unique_displays = {}
    for s in sources:
        if s["flags"] & 1:
            counts["hidden sources"] += 1
            continue
        r = item.get(s["item"])
        if not r:
            fail("source: item has no client row", s["id"])
            continue
        if r[5] != s["display"] or r[6] != s["invtype"]:
            fail("source: item's display or type differs from the catalogue", s["id"])
        if s["display"] not in display35:
            fail("source: display has no ItemDisplayInfo row", s["id"])
            continue
        unique_displays.setdefault((s["display"], s["invtype"]), s["id"])
    print("displays with type", len(unique_displays), flush=True)

    # ---- every display on every body
    def texture_files(display_id, retail, slot, race, sex):
        out = []
        for m in materials.get(retail["ID"], []):
            f = picker.pick(textures.get(m["MaterialResourcesID"], []), picker.texture, race, sex, 1, -1, True)
            out.append(("section %d" % m["ComponentSection"], f, "blp"))
        return out

    def model_kind(slot, k, d):
        kind = d["ModelType"][k]
        if kind == -1:
            return 4
        if 1 <= kind <= 4:
            return kind - 1
        return 0 if 0 <= slot < 11 and (K_ROW[slot][k] & 4) else 4

    def model_material_files(d, k):
        out = []
        material = d["ModelMaterialResourcesID"][k] or d["ModelMaterialResourcesID"][0]
        if material:
            files = textures.get(material, [])
            f = picker.pick_for(files, picker.texture, 0, 3, 0, -1)
            out.append(("model %d texture" % k, f, "blp"))
        for r in model_mat.get(d["ID"], []):
            if r["ModelIndex"] == k:
                f = picker.pick_for(textures.get(r["MaterialResourcesID"], []), picker.texture, 0, 3, 0, -1)
                out.append(("model %d texture type %d" % (k, r["TextureType"]), f, "blp"))
        return out

    picked_models = set()
    seen_files = set()

    empty = collections.Counter()

    def record(row, what, fid, ext):
        if not fid:
            fail("no file for this body: " + what.split()[0], row)
            if len(row) == 5:
                empty[(row[3], row[4], what.split()[0])] += 1
            return
        seen_files.add((fid, ext))
        if ext == "m2":
            picked_models.add(fid)
        if not has(fid, ext):
            fail("picked, not packed", row + (what, "%d.%s" % (fid, ext)))

    per_body = [(race, sex) for race, sex, model in body_rows]
    n = 0
    for (display_id, invtype), source in unique_displays.items():
        n += 1
        if n % 5000 == 0:
            print("displays", n, int(time.time() - start), "s", flush=True)
        retail_id = link.get(display_id)
        row35 = display35[display_id]
        d = info.get(retail_id) if retail_id else None
        if retail_id and not d:
            fail("link to a retail display retail lacks", (source, display_id, retail_id))
            continue
        if not d:
            # 3.3.5's own row and files
            counts["3.3.5 displays"] += 1
            folder = "Weapon" if invtype in WEAPON_TYPES and invtype != 14 else "Shield" if invtype == 14 else None
            if folder:
                base = row35["model"][0]
                path = "item" + BS + "objectcomponents" + BS + folder.lower() + BS + base.lower()
                base_m2 = re.sub(r"\.(mdx|mdl)$", ".m2", path)
                if not base:
                    fail("3.3.5 weapon display names no model", (source, display_id))
                elif base_m2 not in names:
                    fail("3.3.5 weapon model not in the archives", (source, display_id, base))
            continue
        if invtype in WEAPON_TYPES:
            # ShowItemModel, the cell's: a display named in the 3.3.5 row, then retail's file for no race
            if not row35["model"][0]:
                fail("weapon display: 3.3.5 row names no model, ShowItemModel draws nothing", (source, display_id, retail_id))
            res = d["ModelResourcesID"][0]
            if not res:
                fail("weapon display: retail names no model", (source, display_id, retail_id))
            else:
                f = picker.pick(models.get(res, []), picker.model, 0, 0, 0, -1, False)
                record((source, display_id, retail_id), "model weapon", f, "m2")
                for what, tf, ext in model_material_files(d, 0):
                    record((source, display_id, retail_id), what, tf, ext)
            continue
        slot = SLOT_OF_TYPE.get(invtype)
        if slot is None:
            fail("source: inventory type no slot wears", (source, invtype))
            continue
        for k in (0, 1):
            for what, tf, ext in (model_material_files(d, k) if d["ModelResourcesID"][k] else []):
                record((source, display_id, retail_id), what, tf, ext)
        for race, sex in per_body:
            row = (source, display_id, retail_id, race, sex)
            for what, f, ext in texture_files(display_id, d, slot, race, sex):
                record(row, what, f, ext)
            for k in (0, 1):
                res = d["ModelResourcesID"][k]
                if not res:
                    continue
                if slot == SHOULDER:
                    record(row, "model shoulder", picker.pick(models.get(res, []), picker.model, race, sex, 1, k, False), "m2")
                elif slot == HEAD and k == 0:
                    record(row, "model head", picker.pick(models.get(res, []), picker.model, race, sex, 1, -1, False), "m2")
                elif model_kind(slot, k, d) != 4:
                    record(row, "model body", picker.pick(models.get(res, []), picker.model, race, sex, 1, -1, False), "m2")

    # ---- the helmets, every head display on every body: 0x1000620B0 (the helm's model for the body, or its second when that is skinned), 0x100056270
    # (HelmetGeosetData's rows of the body's race, and those of no race with bit selection 3)
    helm_rows = collections.defaultdict(list)
    for r in t["HelmetGeosetData"]:
        helm_rows[r["HelmetGeosetVisDataID"]].append(r)
    helm_table = collections.Counter()
    helms = 0
    for (display_id, invtype), source in unique_displays.items():
        if invtype != 1:
            continue
        helms += 1
        d = info.get(link.get(display_id))
        if not d:
            fail("helmet: head display with no retail row", (source, display_id))
            continue
        for race, sex in per_body:
            shown = 0
            for k in (0, 1):
                if not shown and d["ModelResourcesID"][k] and (k == 0 or d["ModelType"][1] == 1):
                    shown = picker.pick(models.get(d["ModelResourcesID"][k], []), picker.model, race, sex, 1, -1, False)
            has_model = any(d["ModelResourcesID"])
            if has_model and not shown:
                fail("helmet: no model for this body", (source, display_id, race, sex))
                helm_table[(race, sex, "no model")] += 1
                continue
            if shown and not has(shown, "m2"):
                fail("helmet: model not packed", (source, display_id, race, sex, shown))
            vis = d["HelmetGeosetVis"][sex & 1]
            if not vis:
                helm_table[(race, sex, "hides nothing: no vis")] += 1
                continue
            rows = helm_rows.get(vis, [])
            own = [r for r in rows if r["RaceID"] == race]
            every = [r for r in rows if not r["RaceID"] and r["RaceBitSelection"] == 3]
            if not rows:
                fail("helmet: vis with no row in HelmetGeosetData", (source, display_id, vis))
            elif not own and not every:
                helm_table[(race, sex, "hides nothing: no row for the race")] += 1
            else:
                helm_table[(race, sex, "hides by its rows")] += 1
            for r in own + every:
                if (r["HideGeosetGroup"] & 0xFF & ~1) > 0x35:
                    fail("helmet: group past 0x35 (0x100056270 skips it)", (vis, r["ID"], r["HideGeosetGroup"]))
    counts["head displays"] = helms

    # ---- the cameras: SourceCamera, 0x102398720
    drawn = drawn_as()
    cam_rows = collections.defaultdict(list)
    cameras = {r["ID"]: r for r in t["UiCamera"]}
    for r in t["UiCamFbackTransmogChrRace"]:
        cam_rows[(r["ChrRaceID"], r["Gender"], r["InventoryType"], r["Variation"])].append(r["UiCameraID"])
    weapon_rows = {(r["ItemClass"], r["ItemSubclass"], r["InventoryType"]): r["UiCameraID"] for r in t["UiCamFbackTransmogWeapon"]}
    subclass = weapon_subclass()

    def body_camera(race, sex, invtype, variation, cam_type=0):
        for candidate in (race, drawn.get(race, race)):
            for cam in cam_rows.get((candidate, sex, invtype, variation), []):
                if not cam_type or (cameras.get(cam) or {}).get("UiCameraTypeID") == cam_type:
                    return cam
        return 0

    armour_types = set()
    weapon_seen = set()
    for s in sources:
        if s["flags"] & 1:
            continue
        if s["itemclass"] == 2 or (s["itemclass"] == 4 and s["subclass"] == 6) or s["invtype"] == 23:
            sub = subclass.get(s["item"], s["subclass"]) if s["itemclass"] == 2 else s["subclass"]
            kind = s["invtype"]
            if kind in (21, 22):
                kind = 17 if sub < 32 and (0x100562 >> sub & 1) else 13
            key = (s["itemclass"], sub, kind)
            if key not in weapon_seen:
                weapon_seen.add(key)
                if key not in weapon_rows:
                    fail("camera: no weapon row (class, subclass, type)", key + (s["id"],))
                elif weapon_rows[key] not in cameras:
                    fail("camera: weapon row names no UiCamera", key)
            elif key not in weapon_rows:
                counts["sources with no weapon camera"] += 1
        else:
            armour_types.add(s["invtype"])
    for race, sex, model in body_rows:
        asked = 2 if race == 36 else race
        for kind in sorted(armour_types):
            for variation in ((0, 1) if kind in (3, 16) else (0,)):
                cam = body_camera(asked, sex, kind, variation) or (body_camera(asked, sex, 5, variation) if kind == 20 else 0)
                if not cam:
                    fail("camera: no body row (race, sex, type, variation)", (race, sex, kind, variation))
                elif cam not in cameras:
                    fail("camera: body row names no UiCamera", (race, sex, kind, variation, cam))
        for cam_type, name in ((20, "details"), (19, "vendor")):
            if not body_camera(race, sex, 0, 0, cam_type):
                fail("camera: no set %s camera" % name, (race, sex))

    # ---- the transmog skin, every body
    options = collections.defaultdict(list)
    for o in t["ChrCustomizationOption"]:
        options[o["ChrModelID"]].append(o)
    choices = collections.defaultdict(list)
    for c in t["ChrCustomizationChoice"]:
        choices[c["ChrCustomizationOptionID"]].append(c)
    reqs = {r["ID"]: r for r in t["ChrCustomizationReq"]}
    elements = collections.defaultdict(list)
    for e in t["ChrCustomizationElement"]:
        elements[e["ChrCustomizationChoiceID"]].append(e)
    mats = {m["ID"]: m for m in t["ChrCustomizationMaterial"]}
    chrmodels = {m["ID"]: m for m in t["ChrModel"]}
    layer_targets = collections.defaultdict(set)
    for r in t["ChrModelTextureLayer"]:
        for target in r["ChrModelTextureTargetID"]:
            if target:
                layer_targets[r["CharComponentTextureLayoutsID"]].add(target)
    skin_rows = {}
    for race, sex, model in body_rows:
        skin = []
        for o in options.get(model, []):
            if not o["Flags"] & 16:
                continue
            found = [c for c in choices.get(o["ID"], []) if reqs.get(c["ChrCustomizationReqID"], {}).get("ReqType", 0) & 4]
            if not found:
                skin.append((o["ID"], o["Name_lang"], None))
                continue
            c = found[0]
            elems = elements.get(c["ID"], [])
            if not elems:
                fail("skin: Transmog choice with no element", (race, sex, model, o["ID"], c["ID"]))
            for e in elems:
                m = mats.get(e["ChrCustomizationMaterialID"])
                if m:
                    layout = chrmodels[model]["CharComponentTextureLayoutID"]
                    if m["ChrModelTextureTargetID"] not in layer_targets[layout]:
                        fail("skin: material's target has no layer on the body", (race, sex, model, m["ChrModelTextureTargetID"]))
                    files = textures.get(m["MaterialResourcesID"], [])
                    if not files:
                        fail("skin: material with no texture", (race, sex, model, m["ID"]))
                    for f in files:
                        if not has(f, "blp"):
                            fail("skin: texture not packed", (race, sex, model, f))
            skin.append((o["ID"], o["Name_lang"], c["ID"]))
        skin_rows[(race, sex, model)] = skin
        # SetUseTransmogChoices takes the Transmog choice of every option that has one: Flags 16 is only SetUseTransmogSkin's alone
        # (0x1000835A0). A body with no Flags 16 option (Worgen) still goes dark by its other options.
        others = [o for o in options.get(model, []) if any(reqs.get(c["ChrCustomizationReqID"], {}).get("ReqType", 0) & 4 for c in choices.get(o["ID"], []))]
        named = [s for s in skin if s[2]]
        if not others:
            fail("skin: the body has no Transmog choice at all", (race, sex, model))
        elif not named:
            counts["bodies with Transmog choices but no skin option (Flags 16)"] += 1
        for s in skin:
            if not s[2]:
                fail("skin: an option of Flags 16 has no Transmog choice", (race, sex, model, s[0], s[1]))

    # ---- the setup gear
    for gear in SETUP_GEAR:
        if gear not in by_id:
            fail("setup gear: source not in the catalogue", gear)

    # ---- the sets
    pieces = collections.defaultdict(list)
    for set_id, source, flags in set_items:
        pieces[set_id].append((source, flags))
        if source not in by_id:
            fail("set: piece not in the catalogue", (set_id, source))
    for s in sets:
        if not pieces.get(s["id"]):
            fail("set: no pieces", s["id"])
        elif not any(f & 1 for _, f in pieces[s["id"]]):
            counts["sets with no primary flag"] += 1

    # ---- the illusions: ItemVisuals -> ItemVisualEffects -> a model
    def dbc_rows(name):
        data = None
        for path in (os.path.join(GAME_DATA, "enUS", "patch-enUS-3.MPQ"), os.path.join(GAME_DATA, "enUS", "patch-enUS-2.MPQ"), os.path.join(GAME_DATA, "enUS", "patch-enUS.MPQ"), os.path.join(GAME_DATA, "enUS", "locale-enUS.MPQ")):
            if path in opened and opened[path].has(name):
                data = opened[path].read(name)
                break
        return data

    visuals = {}
    data = dbc_rows("DBFilesClient" + BS + "ItemVisuals.dbc")
    if data:
        count, fields, size, block = struct.unpack_from("<4I", data, 4)
        for i in range(count):
            r = struct.unpack_from("<6i", data, 20 + i * size)
            visuals[r[0]] = r[1:]
    effects = {}
    data = dbc_rows("DBFilesClient" + BS + "ItemVisualEffects.dbc")
    if data:
        count, fields, size, block = struct.unpack_from("<4I", data, 4)
        strings = 20 + count * size
        for i in range(count):
            r = struct.unpack_from("<2i", data, 20 + i * size)
            end = data.index(b"\0", strings + r[1])
            effects[r[0]] = data[strings + r[1]:end].decode("latin-1")
    for ill in illusions:
        if ill["flags"] & 8:
            continue
        v = visuals.get(ill["visual"])
        if not v:
            fail("illusion: no ItemVisuals row", (ill["id"], ill["visual"]))
            continue
        for e in v:
            if e and effects.get(e):
                path = re.sub(r"\.(mdx|mdl)$", ".m2", effects[e].lower())
                if path not in names:
                    fail("illusion: effect model not in the archives", (ill["id"], effects[e]))

    # ---- the deep pass: what a model file asks for
    if deep:
        import retail_files
        for fid in sorted(picked_models):
            name = "FileData" + BS + "%d.m2" % fid
            data = read(names, opened, name)
            if not data:
                continue
            try:
                chunks = dict(retail_files.chunks(data))
            except Exception as error:
                fail("model: cannot be read", (fid, str(error)))
                continue
            for skin in struct.unpack("<%dI" % (len(chunks.get(b"SFID", b"")) // 4), chunks.get(b"SFID", b""))[:1]:
                if skin and not has(skin, "skin"):
                    fail("model: first skin not packed", (fid, skin))
            for tx in struct.unpack("<%dI" % (len(chunks.get(b"TXID", b"")) // 4), chunks.get(b"TXID", b"")):
                if tx and not has(tx, "blp"):
                    fail("model: named texture not packed", (fid, tx))
            if b"SKID" in chunks:
                sk = struct.unpack("<I", chunks[b"SKID"][:4])[0]
                if sk and not has(sk, "skel"):
                    fail("model: skeleton not packed", (fid, sk))

    # ---- the report
    os.makedirs(OUT, exist_ok=True)
    lines = ["# The wardrobe against retail's tables and our archives", "",
             "`pipeline/tools/transmog_audit.py`%s. No client: the tables, `Atherion\\Wardrobe.bin` and the archives as they are in the game folder." % (" --deep" if deep else ""), "",
             "%d sources (%d displays with a type), %d sets, %d set pieces, %d illusions; %d bodies (race, sex); %d files picked, %d models." % (
                 len(sources), len(unique_displays), len(sets), len(set_items), len(illusions), len(body_rows), len(seen_files), len(picked_models)), "",
             "| Check | Count |", "|---|---:|"]
    for kind, count in sorted(counts.items()):
        lines.append("| %s | %d |" % (kind, count))
    lines.append("")
    for kind in sorted(fails):
        lines.append("## %s: %d" % (kind, counts[kind]))
        lines.append("")
        lines.append("First rows: `%s`" % (fails[kind][:12],))
        lines.append("")
    lines.append("## Items with no file for a body, by race, sex and kind")
    lines.append("")
    lines.append("| Race | Sex | Kind | Displays |")
    lines.append("|---:|---:|---|---:|")
    for (race, sex, kind), count in sorted(empty.items()):
        lines.append("| %d | %d | %s | %d |" % (race, sex, kind, count))
    lines.append("")
    lines.append("## Helmets, by race, sex and what the head displays do on the body")
    lines.append("")
    lines.append("| Race | Sex | Kind | Displays |")
    lines.append("|---:|---:|---|---:|")
    for (race, sex, kind), count in sorted(helm_table.items()):
        lines.append("| %d | %d | %s | %d |" % (race, sex, kind, count))
    lines.append("")
    lines.append("## The transmog skin by body")
    lines.append("")
    lines.append("| Race | Sex | ChrModel | Options of Flags 16: Transmog choice |")
    lines.append("|---:|---:|---:|---|")
    for (race, sex, model), skin in sorted(skin_rows.items()):
        lines.append("| %d | %d | %d | %s |" % (race, sex, model, ", ".join("%s %s" % (s[1], s[2]) for s in skin) or "**none**"))
    with open(os.path.join(OUT, "transmog_audit.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(OUT, "transmog_audit.json"), "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in fails.items()}, f)
    print("\n".join(lines[:60]))
    print("done", int(time.time() - start), "s")


if __name__ == "__main__":
    main()
