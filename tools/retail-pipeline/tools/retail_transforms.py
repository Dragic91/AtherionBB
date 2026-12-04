"""Retail's toys' creatures on the realm: the creatures retail's toy spells turn their user into (the transform aura,
56 in both: its misc value a creature) and summon (the summon effect, 28 in both) that the realm's world has not got --
each one's creature and displays, its models and skins Blizzard's own files.

  python tools/retail_transforms.py tdb <TDB_full_world.sql>  the creatures' models (pipeline/retail/
                                                              creature_models_tdb.tsv) and templates
                                                              (creature_templates_tdb.tsv)
  python tools/retail_transforms.py build                     the client's tables (work/retail_transforms.json), the
                                                              world's out/sql/world_retail_transforms.sql
  python tools/retail_transforms.py pack <archive>            the client's tables into <archive>
  python tools/retail_transforms.py files <archive-stem>      every file the displays draw, fetched and packed

Which display a creature shows is the realm's, not the client's: retail's Creature table lists 23,000 creatures, the
transformations' all but two of them not. Their models come from TrinityCore's world database (TDB 1210.26091, of
12.1.0: creature_template_model, sniffed from retail's realms; read once into creature_models_tdb.tsv) -- retail's
values, read from retail's packets rather than Blizzard's files. Each creature keeps retail's id (none of them is one
of AzerothCore's), its models every one TDB lists with a 3.3.5 form, with their scale and probability (the realm keeps more than
3.3.5's four: atherion_creature_models_unbounded.sql). A display 3.3.5 has already is
3.3.5's; one the mounts ported (pipeline/ledger/mounts.tsv) is theirs; any other is built as the mounts build theirs
(retail_mounts.py: CreatureDisplayInfo / CreatureModelData naming FileData\\<id>.m2 and its skins, geosets packed as
3.3.5 packs them, model flags 3.3.5 has), into the client's appendix and the realm's creaturedisplayinfo_dbc /
creaturemodeldata_dbc. A display retail draws as a character (an ExtendedDisplayInfoID: a race's body, customized,
dressed) keeps retail's id with its ExtendedDisplayInfoID 0 in 3.3.5's row: the client dresses it from retail's own
record of that id (CCharacterComponent::s_retailMonsterSkins: the race's body, the display's customization choices);
the items an NPC display wears (NPCModelItemSlotDisplayInfo) are owed.

A creature's template is TDB's too (creature_template, creature_templates_tdb.tsv): its name and subname, faction,
walking and running speeds, scale, class, family and type. A faction template 3.3.5 has not got is retail's
(FactionTemplate, ported into the client's appendix and the realm's factiontemplate_dbc when its faction is one of
3.3.5's), else the creature is the realm's friendly 35 (inferred, counted).

The gameobjects the toys summon (the summon object effects, 50 and 76) that the realm has not got are TDB's
(gameobject_template and its addon, gameobject_templates_tdb.tsv): their type, name, size, 3.3.5's 24 data fields
(retail's past them counted), faction, flags and art kits. A display 3.3.5 has not got is retail's GameObjectDisplayInfo
(its model FileData\\<id>.m2 or .wmo, its box), into the client's appendix and the realm's gameobjectdisplayinfo_dbc.
An object TDB has not sniffed is counted, owed.
"""
import json
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402
from retail_items import Ledger, game_table, sql_str  # noqa: E402
from retail_mounts import MODEL_FLAGS_335  # noqa: E402
from retail_spells import encode, schema  # noqa: E402

TSV = os.path.join(os.path.dirname(paths.OUT), "retail", "creature_models_tdb.tsv")
TEMPLATES_TSV = os.path.join(os.path.dirname(paths.OUT), "retail", "creature_templates_tdb.tsv")
TEMPLATE_FIELDS = ("name", "subname", "faction", "speed_walk", "speed_run", "scale", "unit_class", "family", "type")
TDB_TEMPLATE_COLUMNS = {"name": 3, "subname": 5, "faction": 10, "speed_walk": 12, "speed_run": 13, "scale": 14,
                        "unit_class": 21, "family": 25, "type": 27}   # TDB 1210's creature_template, 0-based
EFFECT_SUMMON = 28
EFFECTS_SUMMON_OBJECT = (50, 76)
OBJECTS_TSV = os.path.join(os.path.dirname(paths.OUT), "retail", "gameobject_templates_tdb.tsv")
OBJECT_FIELDS = (["type", "displayId", "name", "IconName", "castBarCaption", "unk1", "size"]
                 + ["Data%d" % n for n in range(35)] + ["faction", "flags", "artkit0", "artkit1", "artkit2", "artkit3",
                                                         "artkit4"])
AC_OBJECTS = os.path.join(__import__("paths").WORKSPACE, "azerothcore-wotlk", "data", "sql", "base", "db_world", "gameobject_template.sql")
AC_OBJECT_DATA = 24     # AzerothCore's Data0 .. Data23 (3.3.5's); retail's past them the realm has no field for
# the data fields holding an object's spells and its linked traps, by type (the same places in both): a trap's spell
# (6: data3), a goober's (10: data10), a spellcaster's (22: data0), a ritual's (18: data1), an aura generator's two
# (30: data2, data4); a chest's (3: data7), a spell focus' (8: data2) and a goober's (10: data12) linked trap
OBJECT_SPELL_FIELDS = {6: (3,), 10: (10,), 22: (0,), 18: (1,), 30: (2, 4)}
OBJECT_TRAP_FIELDS = {3: (7,), 8: (2,), 10: (12,)}
WORK_JSON = os.path.join(paths.WORK, "retail_transforms.json")
SQL = os.path.join(paths.OUT, "sql", "world_retail_transforms.sql")
LEDGER_DIR = os.path.join(paths.OUT, "retail_spells")
AC_CREATURES = os.path.join(__import__("paths").WORKSPACE, "azerothcore-wotlk", "data", "sql", "base", "db_world", "creature_template.sql")
AURA_TRANSFORM = 56
AURA_MOD_FACTION = 243


def transforms():
    """{creature: [toy spells turning their user into it]} of the toys' spells (retail_spell_ledger.py)"""
    ledger = json.load(open(os.path.join(LEDGER_DIR, "toys.json"), encoding="utf-8"))
    out = defaultdict(list)
    for sid, spell in ledger.items():
        for e in spell["effects"]:
            if e.get("DifficultyID", 0) == 0 and e["EffectAura"] == AURA_TRANSFORM and e["EffectMiscValue"][0]:
                out[e["EffectMiscValue"][0]].append(int(sid))
    return out


def summons():
    """{creature: [toy spells summoning it]} of the toys' spells"""
    ledger = json.load(open(os.path.join(LEDGER_DIR, "toys.json"), encoding="utf-8"))
    out = defaultdict(list)
    for sid, spell in ledger.items():
        for e in spell["effects"]:
            if e.get("DifficultyID", 0) == 0 and e["Effect"] == EFFECT_SUMMON and e["EffectMiscValue"][0]:
                out[e["EffectMiscValue"][0]].append(int(sid))
    return out


def toy_creatures():
    """every creature the toys turn into or summon"""
    out = defaultdict(list)
    for source in (transforms(), summons()):
        for creature, spells in source.items():
            out[creature].extend(spells)
    return out


def toy_objects():
    """{gameobject: [toy spells summoning it]} of the toys' spells (the summon object effects, 50 and 76 in both)"""
    ledger = json.load(open(os.path.join(LEDGER_DIR, "toys.json"), encoding="utf-8"))
    out = defaultdict(list)
    for sid, spell in ledger.items():
        for e in spell["effects"]:
            if e.get("DifficultyID", 0) == 0 and e["Effect"] in EFFECTS_SUMMON_OBJECT and e["EffectMiscValue"][0]:
                out[e["EffectMiscValue"][0]].append(int(sid))
    # the traps they link (a campfire's warmth, a brazier's), as TDB's templates name them
    rows = tdb_objects() if os.path.exists(OBJECTS_TSV) else {}
    queue = list(out)
    while queue:
        for trap in object_traps(rows.get(queue.pop()) or {}):
            if trap not in out:
                out[trap] = []
                queue.append(trap)
    return out


def object_values(row, fields):
    """a gameobject template's values (a TSV row) of the data fields its type keeps them in"""
    if not row:
        return []
    return [v for v in (int(row.get("Data%d" % n) or 0) for n in fields.get(int(row["type"]), ())) if v]


def object_spells(row):
    return object_values(row, OBJECT_SPELL_FIELDS)


def object_traps(row):
    return object_values(row, OBJECT_TRAP_FIELDS)


def ac_objects():
    text = open(AC_OBJECTS, encoding="utf-8", errors="replace").read()
    return {int(m) for m in re.findall(r"\n\((\d+),", text)}


def file_exts(fdids):
    """{file: its extension} of retail's files, by the community listfile"""
    import retail_cdn
    wanted, out = {str(f) for f in fdids}, {}
    with open(os.path.join(os.path.dirname(retail_cdn.root()), "community-listfile.csv"), encoding="utf-8",
              errors="replace") as f:
        for line in f:
            fdid, _, name = line.rstrip("\r\n").partition(";")
            if fdid in wanted:
                out[int(fdid)] = os.path.splitext(name)[1][1:].lower()
    return out


def sql_tuples(values):
    """the value tuples of an INSERT's VALUES part: each a list of str / None (NULL)"""
    rows, row, field, i, n = [], None, None, 0, len(values)
    while i < n:
        c = values[i]
        if row is None:
            if c == "(":
                row, field = [], ""
            i += 1
            continue
        if c == "'":
            j, text = i + 1, []
            while values[j] != "'":
                if values[j] == "\\":
                    j += 1
                text.append(values[j])
                j += 1
            field = "".join(text)
            i = j + 1
            continue
        if c == ",":
            row.append(None if field == "NULL" else field)
            field = ""
        elif c == ")":
            row.append(None if field == "NULL" else field)
            rows.append(row)
            row = None
        else:
            field = (field or "") + c
        i += 1
    return rows


def ac_creatures():
    text = open(AC_CREATURES, encoding="utf-8", errors="replace").read()
    return {int(m) for m in re.findall(r"\n\((\d+),", text)}


def tdb(path):
    """the toys' creatures' models and templates out of TDB's world dump"""
    wanted = set(toy_creatures())
    wanted_objects = set(toy_objects())
    objects, addons, traps = {}, {}, {}
    models, names, templates = defaultdict(list), {}, {}
    row = re.compile(r"\((\d+),(\d+),(\d+),([\d.]+),([\d.]+),(\d+)\)")
    template = re.compile(r"\((\d+),\d+,\d+,'((?:[^'\\]|\\.)*)'")
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("INSERT INTO `creature_template_model`"):
                for m in row.finditer(line):
                    if int(m.group(1)) in wanted:
                        models[int(m.group(1))].append((int(m.group(2)), int(m.group(3)), m.group(4), m.group(5)))
            elif line.startswith("INSERT INTO `creature_template` "):
                for m in template.finditer(line):
                    if int(m.group(1)) in wanted:
                        names[int(m.group(1))] = m.group(2).replace("\\'", "'")
                for values in sql_tuples(line[line.index("VALUES") + 6:]):
                    if int(values[0]) in wanted:
                        templates[int(values[0])] = [values[TDB_TEMPLATE_COLUMNS[k]] or "" for k in TEMPLATE_FIELDS]
            elif line.startswith("INSERT INTO `gameobject_template` "):
                # entry, type, displayId, name, IconName, castBarCaption, unk1, size, Data0 .. Data34, ...
                for values in sql_tuples(line[line.index("VALUES") + 6:]):
                    if int(values[0]) in wanted_objects:
                        objects[int(values[0])] = [v or "" for v in values[1:43]]
                    elif values[1] == "6":
                        traps[int(values[0])] = [v or "" for v in values[1:43]]
            elif line.startswith("INSERT INTO `gameobject_template_addon` "):
                # entry, faction, flags, mingold, maxgold, artkit0 .. artkit4, WorldEffectID, AIAnimKitID
                for values in sql_tuples(line[line.index("VALUES") + 6:]):
                    if int(values[0]) in wanted_objects or int(values[0]) in traps:
                        addons[int(values[0])] = [values[1], values[2]] + values[5:10]
    # the traps the objects link (a campfire's warmth): TDB's too
    queue = list(objects)
    while queue:
        row = dict(zip(OBJECT_FIELDS, objects[queue.pop()]))
        for trap in object_traps(row):
            if trap not in objects and trap in traps:
                objects[trap] = traps[trap]
                wanted_objects.add(trap)
                queue.append(trap)
    with open(OBJECTS_TSV, "w", encoding="utf-8", newline="\n") as f:
        f.write("# gameobject\t%s -- TrinityCore's TDB 1210.26091 (12.1.0), gameobject_template and its addon, sniffed "
                "from retail's realms (pipeline/tools/retail_transforms.py tdb)\n" % "\t".join(OBJECT_FIELDS))
        for o in sorted(objects):
            row = objects[o] + (addons.get(o) or ["0"] * 7)
            f.write("%d\t%s\n" % (o, "\t".join(str(v).replace("\t", " ").replace("\n", " ") for v in row)))
    print("%s: %d of %d objects (none for %s)" % (OBJECTS_TSV, len(objects), len(wanted_objects),
                                                 sorted(wanted_objects - set(objects))))
    os.makedirs(os.path.dirname(TSV), exist_ok=True)
    with open(TSV, "w", encoding="utf-8", newline="\n") as f:
        f.write("# creature\tindex\tdisplay\tscale\tprobability\tname -- TrinityCore's TDB 1210.26091 (12.1.0), "
                "creature_template_model, sniffed from retail's realms (pipeline/tools/retail_transforms.py tdb)\n")
        for c in sorted(models):
            for idx, display, scale, probability in sorted(models[c]):
                f.write("%d\t%d\t%d\t%s\t%s\t%s\n" % (c, idx, display, scale, probability, names.get(c, "")))
    with open(TEMPLATES_TSV, "w", encoding="utf-8", newline="\n") as f:
        f.write("# creature\t%s -- TrinityCore's TDB 1210.26091 (12.1.0), creature_template, sniffed from retail's "
                "realms (pipeline/tools/retail_transforms.py tdb)\n" % "\t".join(TEMPLATE_FIELDS))
        for c in sorted(templates):
            f.write("%d\t%s\n" % (c, "\t".join(v.replace("\t", " ") for v in templates[c])))
    print("%s: %d of %d creatures (none for %s); %d templates" % (TSV, len(models), len(wanted),
                                                                   sorted(wanted - set(models)), len(templates)))


def tdb_models():
    out = defaultdict(list)
    with open(TSV, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            c, idx, display, scale, probability, name = line.rstrip("\n").split("\t")
            out[int(c)].append({"index": int(idx), "display": int(display), "scale": float(scale),
                                "probability": float(probability), "name": name})
    return out


def tdb_templates():
    out = {}
    with open(TEMPLATES_TSV, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            values = line.rstrip("\n").split("\t")
            out[int(values[0])] = dict(zip(TEMPLATE_FIELDS, values[1:]))
    return out


def tdb_objects():
    out = {}
    with open(OBJECTS_TSV, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            values = line.rstrip("\n").split("\t")
            out[int(values[0])] = dict(zip(OBJECT_FIELDS, values[1:]))
    return out


def build_objects(t, ledger, files, noted):
    """the toys' gameobjects the realm has not got: TDB's templates, their displays 3.3.5's or retail's (built:
    GameObjectDisplayInfo naming FileData\\<id>.m2 / .wmo, its box). Returns (display rows, templates, addons)."""
    wanted = toy_objects()
    known = ac_objects()
    tdb_rows = tdb_objects()
    client_displays = set(game_table("GameObjectDisplayInfo").ids())
    displays_done, display_rows, templates, addons = {}, [], [], []
    retail_displays = {int(tdb_rows[o]["displayId"]) for o in wanted if o in tdb_rows}
    exts = file_exts(t["GameObjectDisplayInfo"].get(d)["FileDataID"] for d in retail_displays
                     if t["GameObjectDisplayInfo"].get(d))

    def display_of(retail_display):
        if not retail_display or retail_display in client_displays:
            return retail_display
        if retail_display in displays_done:
            return displays_done[retail_display]
        display = t["GameObjectDisplayInfo"].get(retail_display)
        if not display or not display["FileDataID"]:
            noted["an object display retail's tables have not (or without a model)"] += 1
            return None
        ext = exts.get(display["FileDataID"])
        if ext not in ("m2", "wmo"):
            noted["an object display whose model the listfile names not (.m2 or .wmo)"] += 1
            return None
        our = ledger.get("objectdisplay:%d" % retail_display, max(client_displays), client_displays,
                         prefer=retail_display)
        displays_done[retail_display] = our
        files[display["FileDataID"]] = ext
        if display["ObjectEffectPackageID"] or display["AlternateDisplayType"] or display["ClientCreatureDisplayInfoID"]:
            noted["an object display's effect package, alternate display or creature (retail's ids)"] += 1
        box = display["GeoBox"]
        display_rows.append({"ID": our, "ModelName": "FileData\\%d.%s" % (display["FileDataID"], ext),
                             "GeoBoxMinX": box[0], "GeoBoxMinY": box[1], "GeoBoxMinZ": box[2],
                             "GeoBoxMaxX": box[3], "GeoBoxMaxY": box[4], "GeoBoxMaxZ": box[5]})
        return our

    for entry in sorted(wanted):
        if entry in known:
            continue
        row = tdb_rows.get(entry)
        if not row:
            noted["a toy's object TDB has not (owed: unsniffed)"] += 1
            continue
        display = display_of(int(row["displayId"]))
        if display is None:
            noted["an object left out (no display with a 3.3.5 form)"] += 1
            continue
        data = [int(row["Data%d" % n] or 0) for n in range(35)]
        if any(data[AC_OBJECT_DATA:]):
            noted["an object's data past 3.3.5's 24 (retail's fields the realm has none of)"] += 1
        templates.append("(%d,%d,%d,%s,%s,%s,%s,%s,%s)" % (
            entry, int(row["type"]), display, sql_str(row["name"][:100]), sql_str(row["IconName"]),
            sql_str(row["castBarCaption"]), sql_str(row["unk1"]), repr(float(row["size"] or 1)),
            ",".join(str(v) for v in data[:AC_OBJECT_DATA])))
        if int(row["faction"] or 0) or int(row["flags"] or 0) or any(int(row["artkit%d" % n] or 0) for n in range(5)):
            if int(row["artkit4"] or 0):
                noted["an object's fifth art kit (3.3.5 has four)"] += 1
            addons.append("(%d,%d,%d,0,0,%s)" % (entry, int(row["faction"] or 0), int(row["flags"] or 0),
                                                 ",".join(str(int(row["artkit%d" % n] or 0)) for n in range(4))))
    return display_rows, templates, addons


def build_all():
    from retail_db2 import Tables
    t = Tables()
    wanted = toy_creatures()
    templates = tdb_templates()
    game_templates = set(game_table("FactionTemplate").ids())
    game_factions = set(game_table("Faction").ids())
    game_types = set(game_table("CreatureType").ids())
    game_families = set(game_table("CreatureFamily").ids())
    from retail_items import listfile_names
    icon_names = listfile_names("interface/icons/")
    family_rows = {}
    faction_rows, faction_names, type_rows = {}, {}, {}
    known = ac_creatures()
    models_of = tdb_models()
    client_displays = set(game_table("CreatureDisplayInfo").ids())
    client_models = set(game_table("CreatureModelData").ids())
    mounts = Ledger("mounts")
    ledger = Ledger("transforms")
    taken_displays = client_displays | {v for k, v in mounts.ids.items() if k.startswith("display:")}
    taken_models = client_models | {v for k, v in mounts.ids.items() if k.startswith("model:")}
    from retail_items import build_index, display_files
    item_index = build_index(t)
    npc_items = defaultdict(list)       # CreatureDisplayInfoExtra -> the ItemDisplayInfo it wears
    for r in t["NPCModelItemSlotDisplayInfo"]:
        npc_items[r["NpcModelID"]].append(r["ItemDisplayInfoID"])
    textures_of = defaultdict(list)     # MaterialResources -> its textures (TextureFileData)
    for r in t["TextureFileData"]:
        textures_of[r["MaterialResourcesID"]].append(r["FileDataID"])
    geosets = defaultdict(list)
    for r in t["CreatureDisplayInfoGeosetData"]:
        geosets[r["CreatureDisplayInfoID"]].append(r)

    display_rows, model_rows, info_rows = [], [], []
    displays_done, models_done, files = {}, {}, {}
    creatures, creature_models = [], []
    noted = defaultdict(int)

    def model_of(retail_model):
        """our CreatureModelData id of a retail model (built when neither 3.3.5 nor the mounts have it)"""
        if "model:%d" % retail_model in mounts.ids:
            return mounts.ids["model:%d" % retail_model]
        if retail_model in models_done:
            return models_done[retail_model]
        model = t["CreatureModelData"].get(retail_model)
        our = ledger.get("model:%d" % retail_model, max(taken_models), taken_models, prefer=retail_model)
        models_done[retail_model] = our
        if model["SoundID"] or model["FootprintTextureID"] or model["BloodID"] or model["FoleyMaterialID"]:
            noted["model sounds, footprints, blood or foley (retail's ids)"] += 1
        box = model["GeoBox"]
        model_rows.append({
            "ID": our, "Flags": model["Flags"] & MODEL_FLAGS_335, "ModelName": "FileData\\%d.m2" % model["FileDataID"],
            "SizeClass": model["SizeClass"], "ModelScale": model["ModelScale"] or 1.0,
            "FootprintTextureLength": model["FootprintTextureLength"], "FootprintTextureWidth": model["FootprintTextureWidth"],
            "FootprintParticleScale": model["FootprintParticleScale"], "CollisionWidth": model["CollisionWidth"],
            "CollisionHeight": model["CollisionHeight"], "MountHeight": model["MountHeight"],
            "GeoBoxMinX": box[0], "GeoBoxMinY": box[1], "GeoBoxMinZ": box[2],
            "GeoBoxMaxX": box[3], "GeoBoxMaxY": box[4], "GeoBoxMaxZ": box[5],
            "WorldEffectScale": model["WorldEffectScale"], "AttachedEffectScale": model["AttachedEffectScale"],
            "MissileCollisionRadius": model["MissileCollisionRadius"], "MissileCollisionPush": model["MissileCollisionPush"],
            "MissileCollisionRaise": model["MissileCollisionRaise"]})
        files[model["FileDataID"]] = "m2"
        return our

    def display_of(retail_display):
        """our CreatureDisplayInfo id of a retail display; None when it has no 3.3.5 form"""
        if retail_display in client_displays:
            return retail_display
        if "display:%d" % retail_display in mounts.ids:
            return mounts.ids["display:%d" % retail_display]
        if retail_display in displays_done:
            return displays_done[retail_display]
        display = t["CreatureDisplayInfo"].get(retail_display)
        if not display:
            noted["a display retail's tables have not"] += 1
            return None
        model = t["CreatureModelData"].get(display["ModelID"])
        if not model or not model["FileDataID"]:
            noted["a display without a model file"] += 1
            return None
        extended = display["ExtendedDisplayInfoID"]
        if extended and (retail_display in taken_displays or ledger.ids.get("display:%d" % retail_display, retail_display)
                         != retail_display):
            # the client dresses a character display by retail's record of the same id: only under retail's id
            noted["a character display whose id 3.3.5 has (owed: dressed under another id)"] += 1
            return None
        model_id = model_of(display["ModelID"])
        our = ledger.get("display:%d" % retail_display, max(taken_displays), taken_displays, prefer=retail_display)
        if extended:
            noted["a display drawn as a character, dressed by the client (its bake, its NPC item slots)"] += 1
            # its baked skin (and clothes): the client draws it as the body's skin
            extra = t["CreatureDisplayInfoExtra"].get(extended)
            for resources in ((extra["BakeMaterialResourcesID"], extra["HDBakeMaterialResourcesID"]) if extra else ()):
                for fdid in textures_of.get(resources, []):
                    files[fdid] = "blp"
            # the items it wears (NPCModelItemSlotDisplayInfo): every file their displays draw
            for item_display in npc_items.get(extended, []):
                files.update(display_files(t, item_index, item_display))
        displays_done[retail_display] = our
        packed = 0
        for g in geosets.get(retail_display, []):
            if 0 <= g["GeosetIndex"] < 8 and 0 <= g["GeosetValue"] <= 15:
                packed |= g["GeosetValue"] << (g["GeosetIndex"] * 4)
            else:
                noted["geoset beyond 3.3.5's (group above 800 or value above 15)"] += 1
        skins = display["TextureVariationFileDataID"]
        if skins[3]:
            noted["fourth skin"] += 1
        for f in skins:
            if f:
                files[f] = "blp"
        if display["SoundID"] or display["NPCSoundID"] or display["ParticleColorID"]:
            noted["display sounds or particle colours (retail's ids)"] += 1
        row = {"ID": our, "ModelID": model_id, "CreatureModelScale": display["CreatureModelScale"] or 1.0,
               "CreatureModelAlpha": display["CreatureModelAlpha"], "BloodLevel": display["SizeClass"],
               "CreatureGeosetData": packed}
        row.update({"TextureVariation_%d" % (k + 1): str(f) if f else "" for k, f in enumerate(skins[:3])})
        display_rows.append(row)
        info_rows.append("(%d,%s,1.5,2,0)" % (our, repr(round(max(model["CollisionWidth"], 0.31), 4))))
        return our

    def port_faction(faction):
        """retail's faction template `faction` (and its faction, when it keeps no reputation) ported; whether it is"""
        r = t["FactionTemplate"].get(faction)
        # its faction, when 3.3.5 has not got it and it keeps no reputation, ported with it
        fr = t["Faction"].get(r["Faction"]) if r and r["Faction"] and r["Faction"] not in game_factions else None
        if fr and fr["ReputationIndex"] == -1 and r["Faction"] not in faction_names:
            faction_names[r["Faction"]] = {"ID": r["Faction"], "ReputationIndex": -1,
                                           "ParentFactionID": fr["ParentFactionID"],
                                           "ParentFactionMod_1": fr["ParentFactionMod"][0],
                                           "ParentFactionMod_2": fr["ParentFactionMod"][1],
                                           "ParentFactionCap_1": fr["ParentFactionCap"][0],
                                           "ParentFactionCap_2": fr["ParentFactionCap"][1],
                                           "Name_Lang_enUS": fr["Name_lang"], "Name_Lang_Mask": 16712190,
                                           "Description_Lang_enUS": fr["Description_lang"] or "",
                                           "Description_Lang_Mask": 16712190}
        if r and (r["Faction"] == 0 or r["Faction"] in game_factions or r["Faction"] in faction_names):
            row = {"ID": faction, "Faction": r["Faction"], "Flags": r["Flags"], "FactionGroup": r["FactionGroup"],
                   "FriendGroup": r["FriendGroup"], "EnemyGroup": r["EnemyGroup"]}
            row.update({"Enemies_%d" % (k + 1): v for k, v in enumerate(r["Enemies"][:4])})
            row.update({"Friend_%d" % (k + 1): v for k, v in enumerate(r["Friend"][:4])})
            if any(r["Enemies"][4:]) or any(r["Friend"][4:]):
                noted["a faction template's enemies or friends past 3.3.5's four"] += 1
            faction_rows[faction] = row
        return False

    for creature in sorted(wanted):
        if creature in known:
            continue
        rows = models_of.get(creature)
        if not rows:
            noted["a creature TDB has no model of"] += 1
            continue
        mine = []
        for r in rows:
            our = display_of(r["display"])
            if our:
                # the creature's own scale (TDB's creature_template.scale) on each of its models, where AzerothCore keeps it
                scale = r["scale"] * float(templates.get(creature, {}).get("scale") or 1)
                mine.append("(%d,%d,%d,%s,%s)" % (creature, len(mine), our, repr(scale), repr(r["probability"])))
        if not mine:
            noted["a creature left out (no display with a 3.3.5 form)"] += 1
            continue
        tpl = templates.get(creature, {})
        name = tpl.get("name") or rows[0]["name"] or "Creature %d" % creature
        # its faction template: 3.3.5's, else retail's ported when its faction is 3.3.5's, else friendly 35 (inferred)
        faction = int(tpl.get("faction") or 35)
        if faction not in game_templates and faction not in faction_rows and not port_faction(faction):
            if faction == 0:
                # TDB names none: a summon takes its summoner's faction (SummonProperties); the template's own is
                # the realm's friendly 35 (AzerothCore's creature needs one)
                noted["no faction of its own (a summon takes its summoner's; template 35)"] += 1
            else:
                noted["a faction template of a reputation faction 3.3.5 has not got (friendly 35, inferred)"] += 1
            faction = 35
        # its family: 3.3.5's, or retail's ported (the Hound, the Stag ...; the realm reads it past 127: core 07)
        family = int(tpl.get("family") or 0)
        if family and family not in game_families and family not in family_rows:
            r = t["CreatureFamily"].get(family)
            if r:
                icon = icon_names.get(r["IconFileID"], "")
                family_rows[family] = {
                    "ID": family, "MinScale": r["MinScale"], "MinScaleLevel": r["MinScaleLevel"],
                    "MaxScale": r["MaxScale"], "MaxScaleLevel": r["MaxScaleLevel"], "SkillLine_1": r["SkillLine"][0],
                    "SkillLine_2": r["SkillLine"][1], "PetFoodMask": r["PetFoodMask"], "PetTalentType": r["PetTalentType"],
                    "CategoryEnumID": r["CategoryEnumID"], "Name_Lang_enUS": r["Name_lang"], "Name_Lang_Mask": 16712190,
                    "IconFile": ("Interface\\Icons\\" + os.path.splitext(os.path.basename(icon))[0]) if icon else ""}
            else:
                noted["a family retail's tables have not (%d: none)" % family] += 1
                family = 0
        # its type: 3.3.5's, or retail's ported (Wild Pet, Aberration)
        ctype = int(tpl.get("type") or 10)
        if ctype and ctype not in game_types and ctype not in type_rows:
            r = t["CreatureType"].get(ctype)
            if r:
                type_rows[ctype] = {"ID": ctype, "Name_Lang_enUS": r["Name_lang"], "Name_Lang_Mask": 16712190,
                                    "Flags": r["Flags"]}
            else:
                noted["a creature type retail's tables have not (%d: not specified)" % ctype] += 1
                ctype = 10
        creatures.append("(%d,%s,%s,1,1,%d,%s,%s,%d,%d,%d,0,0)" % (
            creature, sql_str(name[:100]), sql_str((tpl.get("subname") or "")[:100]), faction,
            repr(float(tpl.get("speed_walk") or 1)), repr(float(tpl.get("speed_run") or 1.14286)),
            int(tpl.get("unit_class") or 1), family, ctype))
        creature_models.extend(mine)

    # the faction templates the toys' spells switch their user to (SPELL_AURA_MOD_FACTION, 243 in both: Servant of
    # N'Zoth's 3214)
    toy_ledger = json.load(open(os.path.join(LEDGER_DIR, "toys.json"), encoding="utf-8"))
    for spell in toy_ledger.values():
        for e in spell["effects"]:
            faction = (e.get("EffectMiscValue") or [0])[0]
            if e.get("DifficultyID", 0) == 0 and e["EffectAura"] == AURA_MOD_FACTION and faction                     and faction not in game_templates and faction not in faction_rows and not port_faction(faction):
                noted["a faction template a toy switches to, of a reputation faction 3.3.5 has not got"] += 1

    object_displays, objects, object_addons = build_objects(t, ledger, files, noted)

    tables = {}
    sql = {}
    for table, rows in (("CreatureDisplayInfo", display_rows), ("CreatureModelData", model_rows),
                        ("FactionTemplate", list(faction_rows.values())), ("Faction", list(faction_names.values())),
                        ("CreatureType", list(type_rows.values())), ("CreatureFamily", list(family_rows.values())),
                        ("GameObjectDisplayInfo", object_displays)):
        if rows:
            blob, values = encode(schema(table), rows)
            tables[table] = blob.hex()
            sql[table] = values
    os.makedirs(paths.WORK, exist_ok=True)
    with open(WORK_JSON, "w", encoding="utf-8") as f:
        json.dump({"tables": tables, "files": {str(k): v for k, v in sorted(files.items())}, "noted": noted}, f)
    os.makedirs(os.path.dirname(SQL), exist_ok=True)
    with open(SQL, "w", encoding="utf-8", newline="\n") as f:
        f.write("-- Retail's transformations on the realm (pipeline/tools/retail_transforms.py): the creatures retail's\n"
                "-- toys turn their user into, their displays and models.\n")
        f.write("SET NAMES utf8mb4;\nSTART TRANSACTION;\n")
        for table, values in sql.items():
            cols = ",".join("`%s`" % c for c, _, _ in schema(table))
            f.write("REPLACE INTO `%s_dbc` (%s) VALUES\n%s;\n" % (table.lower(), cols, ",\n".join(values)))
        if creatures:
            f.write("REPLACE INTO `creature_template` (`entry`,`name`,`subname`,`minlevel`,`maxlevel`,`faction`,"
                    "`speed_walk`,`speed_run`,`unit_class`,`family`,`type`,`movementId`,`flags_extra`) VALUES\n%s;\n"
                    % ",\n".join(creatures))
            f.write("DELETE FROM `creature_template_model` WHERE `CreatureID` IN (%s);\n" % ",".join(
                c.split(",")[0][1:] for c in creatures))
            f.write("INSERT INTO `creature_template_model` (`CreatureID`,`Idx`,`CreatureDisplayID`,`DisplayScale`,"
                    "`Probability`) VALUES\n%s;\n" % ",\n".join(creature_models))
        if info_rows:
            f.write("REPLACE INTO `creature_model_info` (`DisplayID`,`BoundingRadius`,`CombatReach`,`Gender`,"
                    "`DisplayID_Other_Gender`) VALUES\n%s;\n" % ",\n".join(info_rows))
        if objects:
            f.write("REPLACE INTO `gameobject_template` (`entry`,`type`,`displayId`,`name`,`IconName`,`castBarCaption`,"
                    "`unk1`,`size`,%s) VALUES\n%s;\n" % (",".join("`Data%d`" % n for n in range(AC_OBJECT_DATA)),
                                                         ",\n".join(objects)))
        if object_addons:
            f.write("REPLACE INTO `gameobject_template_addon` (`entry`,`faction`,`flags`,`mingold`,`maxgold`,`artkit0`,"
                    "`artkit1`,`artkit2`,`artkit3`) VALUES\n%s;\n" % ",\n".join(object_addons))
        f.write("COMMIT;\n")
    ledger.save()
    print("%d transformations' creatures (%d already the realm's), %d displays, %d models; %d objects, %d object "
          "displays; %d root files; noted: %s" % (
              len(creatures), sum(1 for c in wanted if c in known), len(display_rows), len(model_rows), len(objects),
              len(object_displays), len(files), dict(noted)))
    print(SQL)


def others(mine):
    """the names every other archive of the game's Atherion folder holds"""
    import glob
    from retail_items import held_names
    return held_names([p for p in glob.glob(os.path.join(paths.GAME_DATA, "Atherion", "*.MPQ"))
                       if not os.path.basename(p).lower().startswith(os.path.basename(mine).lower())])


def pack(archive):
    import storm
    from retail_spells import appendix_name
    data = json.load(open(WORK_JSON, encoding="utf-8"))
    held = others(archive)
    entries = [(appendix_name(name, held), bytes.fromhex(blob)) for name, blob in data["tables"].items()]
    storm.write_archive(archive, entries)
    print("%s: %d tables" % (archive, len(entries)))


def pack_files(stem):
    import retail_files
    from retail_items import write_part
    data = json.load(open(WORK_JSON, encoding="utf-8"))
    held = others(stem)
    closure = retail_files.Closure()
    for fdid, ext in data["files"].items():
        closure.add(int(fdid), ext)
    failed = closure.fetch()
    if failed:
        print("  %d files the CDN could not give (first: %s)" % (len(failed), sorted(failed.items())[:3]))
    batch = []
    for fdid, ext in sorted(closure.files.items()):
        if retail_files.name(fdid, ext).lower() in held:
            continue
        src = retail_files.source(fdid, ext)
        if src:
            batch.append((fdid, ext, src))
    write_part(stem, 1, batch)


def main():
    args = sys.argv[1:]
    if args[:1] == ["tdb"] and len(args) == 2:
        tdb(args[1])
    elif args[:1] == ["build"]:
        build_all()
    elif args[:1] == ["pack"] and len(args) == 2:
        pack(args[1])
    elif args[:1] == ["files"] and len(args) == 2:
        pack_files(args[1])
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
