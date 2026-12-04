"""Every DBC and DB2 the client reads, as the archive chain gives it: header and size against the layout in client/WoW/Source/DB, string offsets inside the block, appendices that join, foreign keys that resolve."""
import collections
import hashlib
import os
import re
import struct

import common
import retail_cdn
from retail_db2 import Tables

BSL = common.BSL
# table.field -> table its value names; 0 and below are none. Field names as the Rec headers spell them.
FOREIGN = [
    ("CreatureDisplayInfo", "m_modelID", "CreatureModelData"),
    ("CreatureDisplayInfo", "m_soundID", "CreatureSoundData"),
    ("CreatureDisplayInfo", "m_extendedDisplayInfoID", "CreatureDisplayInfoExtra"),
    ("CreatureDisplayInfoExtra", "m_displayRaceID", "ChrRaces"),
    ("CreatureModelData", "m_soundID", "CreatureSoundData"),
    ("Item", "m_displayInfoID", "ItemDisplayInfo"),
    ("ItemSet", "m_itemID", "Item"),
    ("Spell", "m_spellIconID", "SpellIcon"),
    ("Spell", "m_activeIconID", "SpellIcon"),
    ("Spell", "m_spellVisualID", "SpellVisual"),
    ("Spell", "m_castingTimeIndex", "SpellCastTimes"),
    ("Spell", "m_durationIndex", "SpellDuration"),
    ("Spell", "m_rangeIndex", "SpellRange"),
    ("Spell", "m_category", "SpellCategory"),
    ("SpellVisual", "m_castKit", "SpellVisualKit"),
    ("SpellVisual", "m_impactKit", "SpellVisualKit"),
    ("SpellVisual", "m_stateKit", "SpellVisualKit"),
    ("SpellVisual", "m_channelKit", "SpellVisualKit"),
    ("SpellVisual", "m_missileModel", "SpellVisualEffectName"),
    ("SpellItemEnchantment", "m_itemVisual", "ItemVisuals"),
    ("SpellShapeshiftForm", "m_creatureDisplayID", "CreatureDisplayInfo"),
    ("ChrRaces", "m_maleDisplayID", "CreatureDisplayInfo"),
    ("ChrRaces", "m_femaleDisplayID", "CreatureDisplayInfo"),
    ("AreaTable", "m_continentID", "Map"),
    ("AreaTable", "m_parentAreaID", "AreaTable"),
    ("WorldMapArea", "m_mapID", "Map"),
    ("WorldMapArea", "m_areaID", "AreaTable"),
    ("LfgDungeons", "m_mapID", "Map"),
    ("Light", "m_continentID", "Map"),
    ("LightParams", "m_lightSkyboxID", "LightSkybox"),
    ("TaxiNodes", "m_continentID", "Map"),
    ("TaxiPathNode", "m_continentID", "Map"),
    ("Vehicle", "m_seatID", "VehicleSeat"),
    ("CharSections", "m_raceID", "ChrRaces"),
    ("CharHairGeosets", "m_raceID", "ChrRaces"),
    ("GameObjectDisplayInfo", "m_sound", "SoundEntries"),
    ("Achievement", "m_instanceID", "Map"),
    ("ItemDisplayInfo", "m_spellVisualID", "SpellVisual"),
    ("ItemDisplayInfo", "m_groupSoundIndex", "ItemGroupSounds"),
]


class Rec:
    def __init__(self, name, columns, row, generated, filename, fields):
        self.name = name
        self.columns = columns
        self.row = row
        self.generated = generated
        self.filename = filename
        self.fields = fields        # (offset, type, member, count)


FIELD = re.compile(r"/\*\s*([0-9A-Fa-f]+)\s*\*/\s*([\w:]+(?:\s+\w+)*\s*\*?)\s+(\w+)\s*(?:\[(\d+)\])?\s*;")


def records():
    folder = os.path.join(common.CLIENT, "WoW", "Source", "DB", "Rec")
    out = {}
    for name in sorted(os.listdir(folder)):
        if not name.endswith("Rec.h"):
            continue
        text = common.read_text(os.path.join(folder, name))
        cols = re.search(r"s_numColumns\s*=\s*(\d+)", text)
        row = re.search(r"s_rowSize\s*=\s*(\d+)", text)
        gen = re.search(r"s_generatedID\s*=\s*(true|false)", text)
        cpp = os.path.join(folder, name[:-2] + ".cpp")
        if not (cols and row and os.path.exists(cpp)):
            continue
        file = re.search(r'return\s+"(DBFilesClient[^"]+)"', common.read_text(cpp))
        if not file:
            continue
        fields = [(int(o, 16), t.strip(), m, int(n) if n else 1) for o, t, m, n in FIELD.findall(text)]
        out[name[:-5]] = Rec(name[:-5], int(cols.group(1)), int(row.group(1)), gen and gen.group(1) == "true", file.group(1).replace("\\\\", BSL), fields)
    return out


def dbc_parts(data):
    if len(data) < 20 or data[:4] != b"WDBC":
        return None
    count, cols, size, strings = struct.unpack_from("<4I", data, 4)
    return count, cols, size, strings


def ids_of(data):
    count, cols, size, strings = dbc_parts(data)
    return set(struct.unpack_from("<%di" % count, data[20:20 + count * size:size]) if False else (struct.unpack_from("<i", data, 20 + i * size)[0] for i in range(count)))


def run(result, shared):
    chain = shared.chain
    recs = records()
    result.note("%d record layouts in client/WoW/Source/DB/Rec" % len(recs))
    tables = {}
    checked = rows_total = appendix_rows = 0
    shapes_bad = 0
    for name, rec in recs.items():
        parts = []
        data = chain.read(rec.filename)
        if data is None:
            if rec.generated:
                continue
            result.fault("%s: no archive holds it" % rec.filename)
            continue
        parts.append((rec.filename, data))
        base = rec.filename.rsplit(BSL, 1)[1]
        stem = base.rsplit(".", 1)[0]
        for n in range(1, 17):
            path = "DBFilesClient" + BSL + "Atherion" + BSL + (base if n == 1 else "%s.%d.dbc" % (stem, n))
            appendix = chain.read(path)
            if appendix is not None:
                parts.append((path, appendix))
        ok_parts = []
        for path, blob in parts:
            shape = dbc_parts(blob)
            checked += 1
            if not shape:
                result.fault("%s is not a WDBC file" % path)
                shapes_bad += 1
                continue
            count, cols, size, strings = shape
            if 20 + count * size + strings != len(blob):
                result.fault("%s: header says %d bytes, file holds %d" % (path, 20 + count * size + strings, len(blob)))
                shapes_bad += 1
                continue
            if cols != rec.columns or size != rec.row:
                # WowClientDB.h: LoadAppendixFile refuses it with a log line; the base table asserts
                result.fault("%s: %d columns of %d bytes, the client reads %d of %d" % (path, cols, size, rec.columns, rec.row))
                shapes_bad += 1
                continue
            rows_total += count
            if path != rec.filename:
                appendix_rows += count
            ok_parts.append((path, blob, count, size, strings))
            # string columns: an offset past the block gives a pointer past the block (Rec::Read adds it unchecked)
            start_strings = 20 + count * size
            bad = 0
            first = None
            for offset, kind, member, n in rec.fields:
                if "char" not in kind:
                    continue
                for k in range(n):
                    at = offset + 4 * k
                    if at + 4 > size:
                        continue
                    for i in range(count):
                        value = struct.unpack_from("<I", blob, 20 + i * size + at)[0]
                        if value >= strings and not (value == 0 and strings == 0):
                            bad += 1
                            first = first or (i, member, value)
            if bad:
                result.fault("%s: %d string offsets past its block of %d, first row %d %s %d: a pointer past the block in Rec::Read" % (path, bad, strings, first[0], first[1], first[2]))
            if strings and blob[start_strings + strings - 1] != 0:
                result.fault("%s: its string block does not end in a zero byte" % path)
        tables[name] = ok_parts
    result.note("%d DBC files read (stock's and appendices), %d rows, %d of them in our appendices; %d of a shape the client refuses" % (checked, rows_total, appendix_rows, shapes_bad))

    # ids repeated across a table's parts: the client's appendix adds them, the first found wins or not, by the table's index
    ids = {}
    for name, parts in tables.items():
        seen = {}
        rec = recs[name]
        if rec.generated:
            continue
        for path, blob, count, size, strings in parts:
            own = struct.unpack_from("<%s" % ("".join(["i"] + ["%dx" % (size - 4)]) * count), blob, 20) if count else ()
            for value in own:
                seen.setdefault(value, path)
        ids[name] = seen
    # A spell's visual past 200000 is retail's own: retail_spells.py VISUAL_BASE; the client builds its records from retail's SpellVisual.
    retail_visuals = {row["ID"] + 200000 for row in Tables()["SpellVisual"]}
    ids["SpellVisual"].update({v: "retail" for v in retail_visuals})
    # foreign keys
    total_refs = dangling_ours = dangling_stock = 0
    for table, member, target in FOREIGN:
        if table not in recs or target not in ids or table not in tables:
            result.fault("foreign key list: no table %s or %s: the list is stale" % (table, target))
            continue
        rec = recs[table]
        field = next((f for f in rec.fields if f[2].lower() == member.lower()), None)
        if not field:
            result.fault("foreign key list: %s has no field %s: the list is stale. It has: %s" % (table, member, " ".join(f[2] for f in rec.fields)[:400]))
            continue
        for path, blob, count, size, strings in tables[table]:
            ours = path != rec.filename
            missing = collections.Counter()
            for k in range(field[3]):
                at = field[0] + 4 * k
                for i in range(count):
                    value = struct.unpack_from("<i", blob, 20 + i * size + at)[0]
                    if value > 0:
                        total_refs += 1
                        if value not in ids[target]:
                            missing[value] += 1
            if missing:
                if ours:
                    dangling_ours += sum(missing.values())
                    result.fault("%s: %s names %d rows of %s that no part of it holds, %d distinct, such as %s" % (path, member, sum(missing.values()), target, len(missing), sorted(missing)[:5]))
                else:
                    dangling_stock += sum(missing.values())
    result.note("%d foreign key values walked over %d relations: dangling in our appendices %d, in the base tables %d (Blizzard's own dead links where the file is stock)" % (total_refs, len(FOREIGN), dangling_ours, dangling_stock))

    # DB2: every table Records.cpp reads, the winning copy byte for byte the pinned build's, its header's layout hash Records.cpp's
    src = common.read_text(os.path.join(common.CLIENT, "WoW", "Source", "DB", "Retail", "Records.cpp"))
    metas = re.findall(r'::s_meta = \{ "(\w+)", (\d+), (0x[0-9A-Fa-f]+)', src)
    if not metas:
        result.fault("Records.cpp: no s_meta rows found")
    same = differ = 0
    rows = 0
    for name, fdid, layout in metas:
        path = "FileData" + BSL + fdid + ".db2"
        data = chain.read(path)
        if data is None:
            result.fault("DB2 %s: %s in no archive" % (name, path))
            continue
        if data[:4] != b"WDC5":
            result.fault("DB2 %s: magic %r" % (name, data[:4]))
            continue
        # WDC5: magic, version, schema string[128], then the counts
        record_count, field_count, record_size, string_size, table_hash, layout_hash = struct.unpack_from("<6I", data, 4 + 4 + 128)
        rows += record_count
        if layout_hash != int(layout, 16):
            result.fault("DB2 %s: layout %08x, Records.cpp reads %s" % (name, layout_hash, layout))
        want = retail_cdn.read(int(fdid), lenient=True)
        if hashlib.sha256(want).digest() == hashlib.sha256(data).digest():
            same += 1
        else:
            differ += 1
            index = chain.where().get(path.lower())
            result.fault("DB2 %s: %s in %s differs from the pinned build's" % (name, path, os.path.basename(chain.order[index])))
    result.note("%d DB2 tables, %d rows by their headers: %d byte for byte the pinned build's in the archive that wins, %d differ" % (len(metas), rows, same, differ))
    result.cannot("A value in range may still be the wrong value; the relations walked are the list in check_data.py, not every column. A DB2's fields are read by retail_db2_check.py and the client's decoder by retail_db2_cpp_check.py, which needs AtherionDb2Check.exe.")
