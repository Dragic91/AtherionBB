"""Skyborne (WoW Forever's race: ChrRaces 95 High Order, Alliance; 96 Windshaper, Horde) for the 64-bit client, which
reads retail 12.1.5's tables only: retail's tables with Forever's Skyborne rows merged in, the files those rows reach,
one archive.

  python -I tools/forever_merge.py [--no-pack]      (ATHERION_LOCAL_CASC=wow: retail is read from the local install)

What is merged. Forever (1.60.1, a 12.2 branch) drifts from retail 12.1.5 almost everywhere, so "every Forever row that
differs" is most of both games; what is merged is what the race owns, walked as retail_races.py walks a race, from
Forever's tables:
  the race:      ChrRaces 95/96 and the rows keyed by them (RACE_CHILDREN: bodies, names, base classes, racial
                 abilities, create-screen icons, helmet geosets, transmog cameras ...)
  its bodies:    ChrModel (218 / 219) -> options -> choices -> elements, requirement links, the bodies' texture layouts
  what they name (DBD foreign keys of every merged row, followed when the target is in FOLLOW): displays, model data,
                 materials and their TextureFileData groups, bone sets, skinned models, geosets, requirements,
                 categories, UI atlas icons and cameras.
A row is merged as one of
  new       retail has no row of that id: added as is
  override  retail's row of that id is the same logical row (a child keyed by the same parent: retail's placeholder
            ChrRaces 95/96 "TBD NPC Race" and their ChrRaceXChrModel / create-screen icon rows): Forever's replaces it
  remap     retail's row of that id is something else (an ID collision): Forever's row moves to a free id and every
            merged row that names it is rewritten
A followed row that differs from retail's in a SHARED table (requirements, categories, choices of other races) keeps
retail's: it is the same thing drifted, other races use it. Rows retail does not have in tables not followed are listed
as not merged. Each row is converted to retail's columns by name: a column Forever lacks gets 0 / 0.0 / "", a column
retail lacks is dropped (both listed per table).

Written as WDC5, retail's layout hash, one section, every field stored whole (storage "none"), an id list, the
relationship map of a non-inline relation column, one string table. Each file is read back by retail_db2.read_wdc5
with retail's layout and by the client's own decoder (Db2Format.cpp built with forever_merge_check.cpp), both compared
field by field with the rows meant.

Files: every file the merged rows reach (retail_races.Roots over Forever's tables, every FileData column of a merged
row, then retail_files' model / skeleton walk over Forever's bytes) is classed by content key: same as retail's file
of that id (retail's bytes; packed only when retail-races-*.MPQ lacks it), Forever only (Forever's bytes), or different
from retail's (reported: packing it would replace retail's file for retail's own users).

The archive is PACK_NAME in PACKS: the client opens Data\\Atherion\\*.MPQ by name, highest first and highest priority
(Client.cpp OpenArchives, _strnicmp descending), so the name must sort above retail-tables.MPQ ('retail-skyborne' sorts
below it: 's' < 't').
"""
import collections
import glob
import os
import re
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import forever_casc  # noqa: E402
import forever_db2  # noqa: E402
import retail_cdn  # noqa: E402
import retail_db2  # noqa: E402
import retail_db2_records  # noqa: E402
import retail_files  # noqa: E402
import retail_races  # noqa: E402
import realm_customizations  # noqa: E402
import storm  # noqa: E402

RACES = (95, 96)
WORK = os.environ.get("BB_SKYBORNE_WORK", r"D:\atherion-work\skyborne")
PACKS = os.environ.get("BB_PACKS", r"D:\atherion-work\packs")
PACK_NAME = os.environ.get("BB_SKYBORNE_PACK", "retail-z-skyborne.MPQ")
CLIENT_SRC = os.environ.get("ATHERION_CLIENT_SRC", r"E:\Bronzebeard\wt\coa64-retail")
VCVARS = os.environ.get("VCVARS64", r"C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat")
TABLES = retail_db2_records.TABLES

# the rows a race owns, by the column naming it
RACE_CHILDREN = [("ChrRaceXChrModel", "ChrRacesID"), ("NameGen", "RaceID"), ("CharBaseInfo", "RaceID"),
                 ("ChrRaceRacialAbility", "ChrRacesID"), ("ChrRacesCreateScreenIcon", "ChrRacesID"),
                 ("ChrSelectBackgroundCDI", "RaceID"), ("ChrCreateClassAnimTargetInfo", "ChrRacesID"),
                 ("HelmetGeosetData", "RaceID"), ("HelmetAnimScaling", "RaceID"), ("UiCamFbackTransmogChrRace", "ChrRaceID"),
                 ("ComponentModelFileData", "RaceID"), ("ComponentTextureFileData", "RaceID"),
                 ("ChrCustomizationConversion", "ChrRacesID"), ("ChrCustomization", "RaceID")]
# a merged row's children: rows that only exist for it
CHILDREN = {
    "ChrModel": [("ChrCustomizationOption", "ChrModelID"), ("ChrClassUIChrModelInfo", "ChrModelID")],
    "ChrCreateClassAnimTargetInfo": [("ChrCreateClassAnimTarget", "ChrCreateClassAnimTargetInfoID")],
    "ChrCustomizationOption": [("ChrCustomizationChoice", "ChrCustomizationOptionID")],
    "ChrCustomizationChoice": [("ChrCustomizationElement", "ChrCustomizationChoiceID"),
                               ("ChrCustomizationReqChoice", "ChrCustomizationChoiceID"),
                               ("ChrCustomizationConversion", "ChrCustomizationChoiceID")],
    "ChrCustomizationReq": [("ChrCustomizationReqChoice", "ChrCustomizationReqID")],
    "CharComponentTextureLayouts": [("CharComponentTextureSections", "CharComponentTextureLayoutID"),
                                    ("ChrModelMaterial", "CharComponentTextureLayoutsID"),
                                    ("ChrModelTextureLayer", "CharComponentTextureLayoutsID")],
    "UiTextureAtlasElement": [("UiTextureAtlasMember", "UiTextureAtlasElementID")],
    "SoundKit": [("SoundKitEntry", "SoundKitID")],
    "CreatureSoundData": [("CreatureSoundFidget", "CreatureSoundDataID")],
}
# The race's NPC looks (CreatureDisplayInfoExtra.DisplayRaceID and their CreatureDisplayInfoOption / item slots) are
# not walked: no player body reads them, and they pull Forever's NPC items in.
# followed forward: an asset a differing retail row of the same id cannot stand for (moved to a free id) ...
REMAP = {"ChrModel", "CreatureDisplayInfo", "CreatureModelData", "ChrCustomizationMaterial", "ChrCustomizationBoneSet",
         "ChrCustomizationSkinnedModel", "ChrCustomizationCondModel", "ChrCustomizationDisplayInfo",
         "ChrCustomizationGeoset", "ChrCustItemGeoModify", "ChrCustGeoComponentLink", "ChrCustomizationVoice",
         "CharComponentTextureLayouts", "UiCamera", "UiTextureAtlasElement", "UiTextureAtlasMember", "UiTextureAtlas",
         "CreatureSoundData"}
# ... or a shared thing whose drift keeps retail's row (added only when retail lacks it)
SHARED = {"ChrCustomizationReq", "ChrCustomizationVisReq", "ChrCustomizationCategory", "ChrCustomization",
          "ChrCustomizationChoice", "ChrCustomizationOption", "SoundKit"}
FOLLOW = REMAP | SHARED
# named by a merged row but never followed: other races and the classes are the realm's, not Skyborne's
NEVER = {"ChrRaces", "ChrClasses", "ChrSpecialization"}
# tables whose id is a FileDataID: a row cannot move
FILE_KEYED = {"TextureFileData", "ModelFileData", "ComponentModelFileData", "ComponentTextureFileData"}
MAGIC = {b"MD21": "m2", b"MD20": "m2", b"BLP2": "blp", b"SKIN": "skin", b"SKL1": "skel", b"AFM2": "anim",
         b"AFSA": "anim", b"AFSB": "anim", b"PHYS": "phys"}


def log(*args):
    print(*args, flush=True)


# ---- schema -----------------------------------------------------------------------------------------------------

def foreign_keys():
    """{table: [(column, target table, target column)]} from WoWDBDefs, targets among the client's tables."""
    out = {}
    for table in TABLES:
        head = retail_db2._dbd_text(table).replace("\r", "").split("\n\n")[0]
        out[table] = [(c, t, k) for t, k, c in re.findall(r"^\w+<(\w+)::(\w+)>\s+(\w+)", head, re.M) if t in TABLES]
    return out


def forever_fields(name):
    """Forever's layout of `name` (the WoWDBDefs layout its file's hash names)."""
    data = forever_db2.read(retail_cdn.db2_ids()[name.lower()])
    layout_hash = struct.unpack_from("<I", data, 4 + 4 + 128 + 4 * 5)[0]
    return retail_db2.layout(name, forever_db2._layout_version(name, layout_hash))[1]


def default(f):
    v = "" if f.kind in ("string", "locstring") else (0.0 if f.kind == "float" else 0)
    return [v] * f.array if f.array > 1 else v


def f32(v):
    return struct.unpack("<f", struct.pack("<f", float(v)))[0]


def fit(f, v):
    """`v` as retail's field stores it: its width and sign."""
    bits = f.size or 32
    u = int(v) & ((1 << bits) - 1)
    return u - (1 << bits) if f.signed and u >> (bits - 1) else u


def normalize(fields, row, notes=None, table="?"):
    """A row as retail's layout holds it: every field, arrays their length, ints their width, floats 32 bits."""
    out = {}
    for f in fields:
        v = row.get(f.name, None)
        if v is None:
            out[f.name] = default(f)
            continue
        values = list(v) if isinstance(v, (list, tuple)) else [v]
        if len(values) != f.array:
            if notes is not None and (len(values) > f.array and any(values[f.array:])):
                notes.add("%s.%s: %d elements in Forever, %d in retail (cut)" % (table, f.name, len(values), f.array))
            values = (values + [default(f) if f.array == 1 else default(f)[0]] * f.array)[:f.array]
        if f.kind in ("string", "locstring"):
            values = [x if isinstance(x, str) else "" for x in values]
        elif f.kind == "float":
            values = [f32(x) for x in values]
        else:
            fitted = [fit(f, x) for x in values]
            if notes is not None and fitted != [int(x) for x in values]:
                notes.add("%s.%s: Forever value %r does not fit retail's %s%d" % (
                    table, f.name, values, "int" if f.signed else "uint", f.size or 32))
            values = fitted
        out[f.name] = values if f.array > 1 else values[0]
    return out


# ---- the merge --------------------------------------------------------------------------------------------------

class Merge:
    def __init__(self):
        self.rt = retail_db2.Tables()
        self.version = self.rt.build["version"]
        self.fk = foreign_keys()
        self.fields = {}            # table -> retail fields
        self.forever = {}           # table -> {id: row} or None
        self.index = {}
        self.retail_norm = {}       # table -> {id: normalized row}
        self.rows = collections.defaultdict(dict)    # table -> {forever id: normalized forever row}
        self.action = collections.defaultdict(dict)  # table -> {forever id: (action, target id)}
        self.kept = collections.defaultdict(set)     # SHARED rows that differ: retail's kept
        self.not_merged = collections.Counter()      # (table, column, target): Forever-only rows not followed
        self.dangling = collections.Counter()        # (table, column, target): named, in neither
        self.notes = set()
        self.column_diff = {}
        self.groups = collections.Counter()

    # tables
    def retail_fields(self, table):
        if table not in self.fields:
            self.fields[table] = retail_db2.layout(table, self.version)[1]
        return self.fields[table]

    def ft(self, table):
        if table not in self.forever:
            try:
                self.forever[table] = forever_db2.table(table)
                ff = [f.name for f in forever_fields(table)]
                rf = [f.name for f in self.retail_fields(table)]
                self.column_diff[table] = ([c for c in rf if c not in ff], [c for c in ff if c not in rf])
            except (KeyError, StopIteration, retail_db2.Db2Error, IOError) as e:
                log("  Forever has no readable %s: %s" % (table, e))
                self.forever[table] = None
        return self.forever[table]

    def retail(self, table, rid):
        if table not in self.retail_norm:
            self.retail_norm[table] = {}
        cache = self.retail_norm[table]
        if rid not in cache:
            row = self.rt[table].get(rid)
            cache[rid] = None if row is None else normalize(self.retail_fields(table), row)
        return cache[rid]

    def by(self, table, column):
        key = (table, column)
        if key not in self.index:
            d = collections.defaultdict(list)
            for rid, row in (self.ft(table) or {}).items():
                v = row.get(column)
                for x in (v if isinstance(v, list) else [v]):
                    if x:
                        d[x].append(rid)
            self.index[key] = d
        return self.index[key]

    def converted(self, table, rid):
        return normalize(self.retail_fields(table), self.ft(table)[rid], self.notes, table)

    # walking
    def take(self, table, rid, action):
        if rid in self.action[table]:
            return False
        self.rows[table][rid] = self.converted(table, rid)
        self.action[table][rid] = (action, rid)
        self.queue.append((table, rid))
        return True

    def child(self, table, rid, column, parent):
        """A row owned by a merged parent: new, the same logical row as retail's (override), or a collision (remap)."""
        if rid in self.action[table]:
            return
        mine = self.converted(table, rid)
        theirs = self.retail(table, rid)
        if theirs is None:
            self.take(table, rid, "new")
        elif theirs == mine:
            self.take(table, rid, "same")  # nothing to write, but its own children are still walked
        elif theirs.get(column) == parent:
            self.take(table, rid, "override")
        else:
            self.take(table, rid, "remap")

    def forward(self, table, rid, column, target, value):
        if not value or value in self.action[target]:
            return
        rows = self.ft(target)
        if rows is None or value not in rows:
            if self.retail(target, value) is None:
                self.dangling[(table, column, target)] += 1
            return
        theirs = self.retail(target, value)
        if target not in FOLLOW:
            if theirs is None:
                self.not_merged[(table, column, target)] += 1
            return
        mine = self.converted(target, value)
        if theirs is None:
            self.take(target, value, "new")
        elif theirs == mine:
            return
        elif target in REMAP:
            self.take(target, value, "remap")
        else:
            self.kept[target].add(value)

    def walk(self):
        self.queue = []
        for r in RACES:
            theirs = self.retail("ChrRaces", r)
            self.take("ChrRaces", r, "new" if theirs is None else ("same" if theirs == self.converted("ChrRaces", r)
                                                                    else "override"))
        while self.queue:
            table, rid = self.queue.pop()
            row = self.ft(table)[rid]
            if table == "ChrRaces":
                for child, column in RACE_CHILDREN:
                    if self.ft(child) is not None:
                        for cid in self.by(child, column).get(rid, []):
                            self.child(child, cid, column, rid)
            for child, column in CHILDREN.get(table, []):
                if self.ft(child) is not None:
                    for cid in self.by(child, column).get(rid, []):
                        self.child(child, cid, column, rid)
            for column, target, key in self.fk[table]:
                if target in NEVER:
                    continue
                values = row.get(column)
                for v in (values if isinstance(values, list) else [values]):
                    if key == "ID":
                        self.forward(table, rid, column, target, v)
                    elif target == "TextureFileData" and key == "MaterialResourcesID":
                        self.material_group(v)
        self.queue = None

    def material_group(self, mrid):
        """TextureFileData rows of a material: a group by MaterialResourcesID (a relation, not an id)."""
        if not mrid or mrid in self.groups_seen():
            return
        self._groups.add(mrid)
        mine = sorted(self.by("TextureFileData", "MaterialResourcesID").get(mrid, []))
        if not mine:
            if not self.retail_group(mrid):
                self.dangling[("ChrCustomizationMaterial", "MaterialResourcesID", "TextureFileData")] += 1
            return
        theirs = self.retail_group(mrid)
        mine_rows = {f: self.converted("TextureFileData", f) for f in mine}
        if theirs == mine_rows:
            self.groups["same"] += 1
            return
        if theirs:
            raise SystemExit("MaterialResourcesID %d: Forever's group differs from retail's: a new id is needed (not "
                             "built: never seen)" % mrid)
        for f, row in mine_rows.items():
            other = self.retail("TextureFileData", f)
            if other is not None and other != row:
                raise SystemExit("TextureFileData %d: in Forever's material %d, in retail's %d" % (
                    f, mrid, other["MaterialResourcesID"]))
            if other is None:
                self.rows["TextureFileData"][f] = row
                self.action["TextureFileData"][f] = ("new", f)
        self.groups["new"] += 1

    def groups_seen(self):
        if not hasattr(self, "_groups"):
            self._groups = set()
        return self._groups

    def retail_group(self, mrid):
        if not hasattr(self, "_retail_groups"):
            self._retail_groups = collections.defaultdict(list)
            for row in self.rt["TextureFileData"]:
                self._retail_groups[row["MaterialResourcesID"]].append(row["FileDataID"])
        return {f: self.retail("TextureFileData", f) for f in self._retail_groups.get(mrid, [])}

    # ids
    def remap(self):
        """Free ids for the collisions, then every merged row's references to them rewritten."""
        self.moved = collections.defaultdict(dict)
        for table, actions in self.action.items():
            wanted = sorted(rid for rid, (a, _t) in actions.items() if a == "remap")
            if not wanted:
                continue
            if table in FILE_KEYED:
                raise SystemExit("%s %s: a FileDataID-keyed row collides; it cannot move" % (table, wanted[:5]))
            top = max(max(self.rt[table].rows, default=0), max(self.ft(table), default=0))
            for n, rid in enumerate(wanted, 1):
                self.moved[table][rid] = top + n
                self.action[table][rid] = ("remap", top + n)
        for table, rows in self.rows.items():
            for rid, row in rows.items():
                before = dict(row)
                for column, target, key in self.fk[table] + [("ID", table, "ID")]:
                    if key != "ID" or target not in self.moved or column not in row:
                        continue
                    v = row[column]
                    if isinstance(v, list):
                        row[column] = [self.moved[target].get(x, x) if x else x for x in v]
                    elif v:
                        row[column] = self.moved[target].get(v, v)
                if row != before and self.action[table][rid][0] == "same":
                    # retail's identical row would now name Forever's moved row: it would have to move too
                    raise SystemExit("%s %d: the same as retail's but names a remapped row" % (table, rid))

    def merged(self, table):
        """{id: row} retail's rows and the merged ones; None when nothing changes the table."""
        written = {rid: row for rid, row in self.rows[table].items() if self.action[table][rid][0] != "same"}
        if not written:
            return None
        fields = self.retail_fields(table)
        out = {rid: normalize(fields, row) for rid, row in self.rt[table].rows.items()}
        for rid, row in written.items():
            out[self.action[table][rid][1]] = row
        return out


# ---- WDC5 -------------------------------------------------------------------------------------------------------

def write_wdc5(table, fields, layout_hash, rows, template):
    """rows {id: row} as one WDC5 section, every field stored whole. `template`: retail's file (schema string,
    table hash, locale)."""
    physical = [f for f in fields if not f.noninline]
    id_field = next(f for f in fields if f.is_id)
    relation = next((f for f in fields if f.noninline and f.relation), None)
    layout = []  # (field, byte offset, element bytes)
    offset = 0
    for f in physical:
        size = 4 if f.kind in ("float", "string", "locstring") else (f.size or 32) // 8
        layout.append((f, offset, size))
        offset += size * f.array
    record_size = offset
    ids = sorted(rows)
    n = len(ids)

    strings = bytearray(b"\0")  # offset 0 is never named: an empty string is stored as 0
    string_at = {}

    def text(s):
        if s not in string_at:
            string_at[s] = len(strings)
            strings.extend(s.encode("utf-8", "surrogateescape") + b"\0")
        return string_at[s]

    for rid in ids:
        for f, _o, _s in layout:
            if f.kind in ("string", "locstring"):
                for s in (rows[rid][f.name] if f.array > 1 else [rows[rid][f.name]]):
                    if s:
                        text(s)
    records_bytes = n * record_size
    records = bytearray(records_bytes)
    for r, rid in enumerate(ids):
        row = rows[rid]
        base = r * record_size
        for f, o, size in layout:
            values = row[f.name] if f.array > 1 else [row[f.name]]
            for e, v in enumerate(values):
                at = base + o + e * size
                if f.kind in ("string", "locstring"):
                    word = (records_bytes + string_at[v] - at) if v else 0
                    struct.pack_into("<I", records, at, word)
                elif f.kind == "float":
                    struct.pack_into("<f", records, at, v)
                else:
                    records[at:at + size] = (int(v) & ((1 << (size * 8)) - 1)).to_bytes(size, "little")

    id_list = struct.pack("<%dI" % n, *[rid & 0xFFFFFFFF for rid in ids])
    relationship = b""
    if relation is not None:
        entries = [(rows[rid][relation.name] & 0xFFFFFFFF, r) for r, rid in enumerate(ids) if rows[rid][relation.name]]
        values = [e[0] for e in entries]
        relationship = struct.pack("<3I", len(entries), min(values, default=0), max(values, default=0))
        relationship += b"".join(struct.pack("<2I", a, b) for a, b in entries)

    field_count = len(physical)
    header_end = retail_db2.HEADER.size + retail_db2.SECTION.size + field_count * (4 + 24)
    (_m, version, schema, _rc, _fc, _rs, _ss, table_hash, _lh, _mn, _mx, locale, _fl, _ii, _tf, _bo, _lc, _st, _cd, _pd,
     _sc) = retail_db2.HEADER.unpack_from(template, 0)
    flags = retail_db2.NONINLINE_ID if id_field.noninline else 0
    id_index = 0 if id_field.noninline else physical.index(id_field)
    header = retail_db2.HEADER.pack(b"WDC5", version, schema, n, field_count, record_size, len(strings), table_hash,
                                    layout_hash, (min(ids) if ids else 0) & 0xFFFFFFFF,
                                    (max(ids) if ids else 0) & 0xFFFFFFFF, locale, flags,
                                    id_index, field_count, record_size, 0, field_count * 24, 0, 0, 1)
    section = retail_db2.SECTION.pack(0, header_end, n, len(strings), 0, len(id_list), len(relationship), 0, 0)
    meta = b"".join(retail_db2.FIELD.pack(32 - size * 8, o) for f, o, size in layout)
    columns = b"".join(retail_db2.COLUMN.pack(o * 8, size * 8 * f.array, 0, 0, 0, 0, 0) for f, o, size in layout)
    data = header + section + meta + columns
    assert len(data) == header_end
    return data + bytes(records) + bytes(strings) + id_list + relationship


def bits(f, v):
    if f.kind == "float":
        return struct.pack("<f", v)
    return v


def same_rows(fields, a, b):
    """The rows of two readings equal field by field, floats by their bits; the first difference or None."""
    if set(a) != set(b):
        return "ids differ: %d only written, %d only meant" % (len(set(a) - set(b)), len(set(b) - set(a)))
    for rid in b:
        for f in fields:
            x, y = a[rid][f.name], b[rid][f.name]
            xs = x if isinstance(x, list) else [x]
            ys = y if isinstance(y, list) else [y]
            if [bits(f, v) for v in xs] != [bits(f, v) for v in ys]:
                return "%d.%s: read %r, meant %r" % (rid, f.name, x, y)
    return None


def check_cpp(exe, table, path, fields, rows):
    """The client's decoder over `path`: its records, field by field, against `rows`."""
    out = path + ".tsv"
    run = subprocess.run([exe, table, path, out], capture_output=True, text=True)
    if run.returncode:
        return "refused: " + (run.stderr or run.stdout).strip()
    with open(out, encoding="utf-8", errors="surrogateescape", newline="\n") as f:
        lines = f.read().split("\n")
    head = lines[0].split("\t")
    got = {}
    for line in lines[1:]:
        if not line:
            continue
        cells = dict(zip(head, line.split("\t")))
        row = {}
        for f in fields:
            values = []
            for e in range(f.array):
                c = cells["%s[%d]" % (f.name, e) if f.array > 1 else f.name]
                if f.kind in ("string", "locstring"):
                    c = c.replace("\\t", "\t").replace("\\n", "\n").replace("\\r", "\r").replace("\\\\", "\\")
                    values.append(c)
                elif f.kind == "float":
                    values.append(struct.unpack("<f", struct.pack("<I", int(c[1:], 16)))[0])
                else:
                    values.append(int(c))
            row[f.name] = values if f.array > 1 else values[0]
        rid = next(row[f.name] for f in fields if f.is_id)
        if rid in got:
            return "id %d twice" % rid
        got[rid] = row
    os.remove(out)
    return same_rows(fields, got, rows)


def build_check():
    exe = os.path.join(WORK, "check", "forever_merge_check.exe")
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "forever_merge_check.cpp")
    os.makedirs(os.path.dirname(exe), exist_ok=True)
    retail_dir = os.path.join(CLIENT_SRC, "WoW", "Source", "DB", "Retail")
    # objects land in the working directory (the check folder)
    command = 'call "%s" >nul && cl /nologo /O2 /EHsc /std:c++17 /I "%s" "%s" "%s" "%s" /Fe"%s"' % (
        VCVARS, CLIENT_SRC, src, os.path.join(retail_dir, "Db2Format.cpp"), os.path.join(retail_dir, "Records.cpp"), exe)
    run = subprocess.run('cmd /s /c "%s"' % command, capture_output=True, text=True, cwd=os.path.dirname(exe))
    if run.returncode or not os.path.exists(exe):
        raise SystemExit("cannot build the decoder check: %s" % (run.stdout + run.stderr)[-2000:])
    return exe


# ---- files ------------------------------------------------------------------------------------------------------

class ForeverClosure(retail_files.Closure):
    """retail_files' model / skeleton walk over Forever's bytes."""

    def __init__(self, reader):
        super().__init__()
        self.reader = reader

    def resolve(self):
        while self._pending:
            level, self._pending = self._pending, []
            for fdid in level:
                data = self.reader(fdid)
                if data is None:
                    self.missing[fdid] = "not in Forever's install"
                    continue
                try:
                    {"m2": self._model, "skel": self._skeleton}[self.files[fdid]](data)
                except (ValueError, KeyError) as e:
                    self.missing[fdid] = "unreadable: %s" % e


class Files:
    def __init__(self):
        forever_casc.PRODUCT = "wow"
        self.retail_local = forever_casc.Local()
        if self.retail_local.version != retail_cdn.build()["version"]:
            raise SystemExit("local retail install is %s, build.ini pins %s" % (self.retail_local.version,
                                                                                retail_cdn.build()["version"]))
        self.forever_local = forever_db2._install()
        self.cache = {}

    def forever(self, fdid):
        if fdid not in self.cache:
            try:
                self.cache[fdid] = forever_db2.read(fdid)
            except (KeyError, IOError) as e:
                log("  Forever cannot give %d: %s" % (fdid, e))
                self.cache[fdid] = None
        return self.cache[fdid]

    def sniff(self, fdid, guess=None):
        data = self.forever(fdid)
        if data is None:
            return guess or "dat"
        return MAGIC.get(data[:4], guess or "dat")


def race_packs():
    return sorted(glob.glob(os.path.join(PACKS, "retail-races-*.MPQ")))


# ---- run --------------------------------------------------------------------------------------------------------

def main():
    args = sys.argv[1:]
    if not os.environ.get("ATHERION_LOCAL_CASC"):
        raise SystemExit("set ATHERION_LOCAL_CASC=wow: retail is read from the local install")
    os.makedirs(WORK, exist_ok=True)
    report = []

    def say(*a):
        line = " ".join(str(x) for x in a)
        report.append(line)
        log(line)

    m = Merge()
    log("walking Forever's tables from ChrRaces %s ..." % (RACES,))
    m.walk()

    # files: retail_races' walk over Forever's tables, every FileData column of a merged row, then the models' own
    files = Files()
    ft = realm_customizations.ForeverTables()
    race_ids, model_ids, n_options, n_choices, n_elements, roots = retail_races.roots(ft, RACES)
    say("retail_races over Forever: races %s, bodies %s, %d options, %d choices, %d elements, %d files named %s" % (
        race_ids, model_ids, n_options, n_choices, n_elements, len(roots.files), roots.why))
    for miss in roots.missing:
        say("  not in Forever's tables:", miss)
    wanted = dict(roots.files)
    fd_columns = collections.defaultdict(list)
    for table in m.rows:
        head = retail_db2._dbd_text(table).replace("\r", "").split("\n\n")[0]
        for c in re.findall(r"^\w+<FileData::ID>\s+(\w+)", head, re.M):
            fd_columns[table].append(c)
    for table, columns in fd_columns.items():
        for rid, row in m.rows[table].items():
            for c in columns:
                if c not in row:
                    continue
                for v in (row[c] if isinstance(row[c], list) else [row[c]]):
                    if v and v not in wanted:
                        wanted[v] = files.sniff(v)
    closure = ForeverClosure(files.forever)
    for fdid, ext in wanted.items():
        closure.add(fdid, ext)
    closure.resolve()
    # a model's ModelFileData row (its bounds), where retail has none
    for fdid, ext in closure.files.items():
        if ext == "m2" and m.ft("ModelFileData") and fdid in m.ft("ModelFileData"):
            theirs = m.retail("ModelFileData", fdid)
            mine = m.converted("ModelFileData", fdid)
            if theirs is None:
                m.rows["ModelFileData"][fdid] = mine
                m.action["ModelFileData"][fdid] = ("new", fdid)
            elif theirs != mine:
                m.kept["ModelFileData"].add(fdid)
    m.remap()

    # tables
    say("")
    say("TABLES (retail %s + Forever %s)" % (m.version, files.forever_local.version))
    ids = retail_cdn.db2_ids()
    exe = build_check()
    out_dir = os.path.join(WORK, "tables")
    os.makedirs(out_dir, exist_ok=True)
    packed = []
    written = {}
    failures = 0
    for table in TABLES:
        rows = m.merged(table)
        if rows is None:
            continue
        acts = collections.Counter(a for a, _t in m.action[table].values() if a != "same")
        fields = m.retail_fields(table)
        layout_hash = retail_db2.layout(table, m.version)[0]
        template = retail_cdn.read(ids[table.lower()], lenient=True)
        data = write_wdc5(table, fields, layout_hash, rows, template)
        path = os.path.join(out_dir, "%d.db2" % ids[table.lower()])
        with open(path, "wb") as f:
            f.write(data)
        back, _parents = retail_db2.read_wdc5(data, fields, layout_hash, table)
        py = same_rows(fields, {rid: normalize(fields, r) for rid, r in back.items()}, rows)
        cpp = check_cpp(exe, table, path, fields, rows)
        failures += bool(py) + bool(cpp)
        missing, extra = m.column_diff.get(table, ([], []))
        say("%-30s %7d retail + %s = %7d rows, %8d bytes  python: %s  client decoder: %s" % (
            table, len(m.rt[table]), dict(acts), len(rows), len(data), py or "same", cpp or "same"))
        if missing or extra:
            say("    columns Forever lacks (0/\"\"): %s; Forever's dropped: %s" % (missing or "-", extra or "-"))
        packed.append((retail_files.name(ids[table.lower()], "db2"), data))
        written[table] = rows

    # every merged row's references resolve in what the client will hold (a merged table, else retail's)
    broken = collections.Counter()
    materials = {row["MaterialResourcesID"] for row in (written.get("TextureFileData") or {}).values()} or \
        {row["MaterialResourcesID"] for row in m.rt["TextureFileData"]}
    checked = 0
    for table, actions in m.action.items():
        for rid, (a, target_id) in actions.items():
            if a == "same" or table not in written:
                continue
            row = written[table][target_id]
            for column, target, key in m.fk[table]:
                values = row.get(column)
                for v in (values if isinstance(values, list) else [values]):
                    if not v:
                        continue
                    checked += 1
                    if key == "ID":
                        ok = v in written[target] if target in written else m.rt[target].get(v) is not None
                    elif target == "TextureFileData" and key == "MaterialResourcesID":
                        ok = v in materials
                    else:
                        continue
                    if not ok:
                        broken[(table, column, target)] += 1
    say("references of merged rows checked: %d, unresolved: %s" % (checked, dict(broken) or "none"))

    say("")
    say("COLLISIONS")
    for table in sorted(m.action):
        for rid, (a, target) in sorted(m.action[table].items()):
            if a == "override":
                say("  %s %d: override (retail's row is the same logical row, Forever's replaces it)" % (table, rid))
        moved = sorted((rid, t) for rid, (a, t) in m.action[table].items() if a == "remap")
        if moved:
            say("  %s: %d remapped %s" % (table, len(moved), ", ".join("%d->%d" % p for p in moved)))
    for table, kept in sorted(m.kept.items()):
        say("  %s: %d differ from retail, retail's kept (shared): %s" % (table, len(kept), sorted(kept)[:40]))
    say("  TextureFileData groups: %s" % dict(m.groups))
    for (t, c, target), n in sorted(m.not_merged.items()):
        say("  not merged: %d %s rows only Forever has, named by %s.%s" % (n, target, t, c))
    for (t, c, target), n in sorted(m.dangling.items()):
        say("  dangling: %d %s.%s values name a %s row neither game has" % (n, t, c, target))
    for note in sorted(m.notes):
        say("  conversion:", note)

    # files
    say("")
    say("FILES")
    fdids = sorted(closure.files)
    fck = files.forever_local.ckeys(fdids)
    rck = files.retail_local.ckeys(fdids)
    archives = [storm.Archive(p, listfile=False) for p in race_packs()]
    classes = collections.Counter()
    differ = []
    for fdid in fdids:
        ext = closure.files[fdid]
        name = retail_files.name(fdid, ext)
        if fdid in closure.missing or fdid not in fck:
            classes[("missing", ext)] += 1
            say("  MISSING %s: %s" % (name, closure.missing.get(fdid, "not in Forever's root")))
            continue
        if fdid in rck and rck[fdid] == fck[fdid]:
            if any(a.has(name) for a in archives):
                classes[("retail, in retail-races", ext)] += 1
                continue
            classes[("retail, packed", ext)] += 1
            packed.append((name, retail_cdn.read(fdid)))
        elif fdid in rck:
            classes[("DIFFERS from retail", ext)] += 1
            differ.append((fdid, ext))
        else:
            classes[("Forever only, packed", ext)] += 1
            packed.append((name, files.forever(fdid)))
    for a in archives:
        a.close()
    for key, n in sorted(classes.items()):
        say("  %-28s %-5s %6d" % (key[0], key[1], n))
    for fdid, ext in differ:
        say("  DIFFERS %d.%s: Forever's and retail's content keys differ; not packed" % (fdid, ext))
    say("closure: %d files %s" % (len(closure.files), dict(collections.Counter(closure.files.values()))))

    if failures:
        say("ROUND TRIP FAILED: %d" % failures)
    if "--no-pack" not in args and not failures:
        path = os.path.join(PACKS, PACK_NAME)
        storm.write_archive(path, packed, compress=lambda n: not n.endswith(".db2"))
        say("")
        say("packed %d files (%d tables) into %s, %d bytes" % (len(packed), sum(1 for n, _d in packed if n.endswith(".db2")),
                                                              path, os.path.getsize(path)))
    with open(os.path.join(WORK, "report.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(report) + "\n")
    sys.exit(1 if failures or differ else 0)


if __name__ == "__main__":
    main()
