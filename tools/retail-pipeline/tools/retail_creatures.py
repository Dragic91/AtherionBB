"""Every creature display of the realm drawn as retail draws that creature: Blizzard's own model and textures, by id.

  python tools/retail_creatures.py tdb <TDB_full_world.sql>  TDB's creature_template_model of the realm's entries
                                                             (pipeline/retail/creature_displays_tdb.tsv)
  python tools/retail_creatures.py map                       every row of 3.3.5's CreatureDisplayInfo to its retail
                                                             counterpart (docs/verification/RETAIL_CREATURES_MAP.tsv)
  python tools/retail_creatures.py files                     every file those rows draw, fetched from the CDN, with
                                                             what they cost (work/retail_creatures_files.json)
  python tools/retail_creatures.py tables <archive>          the client's tables into <archive> (DBFilesClient\\Atherion)
  python tools/retail_creatures.py pack <stem>               the files no other archive holds into <stem>-N.MPQ
  python tools/retail_creatures.py compat                    the models against 3.3.5's states, points and vehicle seats
  python tools/retail_creatures.py cost                      what the capital cities cost, by counting
  python tools/retail_creatures.py check                     every display, every dependency, against the archives
  python tools/retail_creatures.py realm                     every display the realm's tables and scripts name

The realm's ids stay. Its tables on the server stay 3.3.5's (combat reach, bounding, collision: its gameplay). The client
gets, per display of 3.3.5's table, a row naming FileData\\<id>.m2 and its skins:

  A  retail's display of the same id, its model the same creature's (same file, or the same creature's newer file: the
     same model id, the same name, or the file most rows of the old model moved to; or retail's realms show that display
     on that entry -- TDB's creature_template_model, sniffed);
  B  retail's realms show every entry of the display another display of the same family: retail's current look of the
     creature, that display;
  C  no retail row of that id or one of another creature: the entry's display on retail's realms; else
     a humanoid (a bake and items, no retail row): retail's display of its race and sex wearing the most of its items; else
  D  retail's file of the very path 3.3.5 named (the CDN holds nearly every old model), its skins by name beside it; else
  E  the closest retail model by name and family, listed one by one in the report.

Nothing falls back at run time: 3.3.5's file is never named again. The stock archives stay as they are; nothing reaches
their creature files. What retail's tables give past 3.3.5's row (a body's choices, an NPC's items, its bake, sounds,
geosets, particle colours, state kit) the client reads from retail's record of the display named by
DBFilesClient\\Atherion\\RetailCreatureDisplay.dbc (Retail::RetailDisplayOf).
"""
import csv
import json
import math
import os
import re
import struct
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402
import retail_cdn  # noqa: E402
import retail_files  # noqa: E402
from retail_items import Ledger, game_table, listfile_names  # noqa: E402

DOCS = os.path.join(os.path.dirname(paths.ROOT), "docs", "verification")
MAP_TSV = os.path.join(DOCS, "RETAIL_CREATURES_MAP.tsv")
TDB_TSV = os.path.join(paths.ROOT, "retail", "creature_displays_tdb.tsv")
WORK_JSON = os.path.join(paths.WORK, "retail_creatures.json")
APPENDIX = "DBFilesClient\\Atherion\\"


# The rows no file of retail carries the name of and no entry shows: chosen one by one, by name and family. Each is in
# docs/verification/RETAIL_CREATURES.md. Old path -> retail's file.
CHOSEN = {
    "creature/crystalspider/crystalspider.mdx": (1513627, "no retail file; no creature shows it: minespider2, the spider family's current model"),
    "creature/lavaspider/lavaspider.mdx": (516498, "no retail file; no creature of the world shows it: firespider, the burning spider of retail's family"),
    "creature/ridingwyvern_armored/ridingwyvern_armored.mdx": (125729, "the same model under retail's name (ridingwyvernarmored)"),
    "creature/northrendskeleton/northrendskeleton.mdx": (233367, "the same model under retail's folder (character/northrendskeleton/male)"),
    "soundtest.mdx": (1113034, "3.3.5's test row; retail's row of the same id draws murloc2"),
}


def stem(path):
    """a model path's name, lower case, without folder or extension"""
    name = path.replace("\\", "/").lower().rsplit("/", 1)[-1]
    return re.sub(r"\.(mdx|mdl|m2)$", "", name)


def full_stem(path):
    return re.sub(r"\.(mdx|mdl|m2)$", "", path.replace("\\", "/").lower())


def family(path):
    """the creature a model's name means: letters only, without the marks of a newer file"""
    name = re.sub(r"[^a-z]", "", stem(path))
    return re.sub(r"(hd|new|mount|low|high|nofx)$", "", name)


def same_family(a, b):
    a, b = family(a), family(b)
    if not a or not b:
        return False
    return a == b or (len(a) >= 4 and len(b) >= 4 and (a in b or b in a))


def tdb_extract(path):
    """entry -> displays on retail's realms, for the entries the realm's world holds"""
    import world_sql
    wanted = {r["CreatureID"] for r in world_sql.rows("creature_template_model")}
    row = re.compile(r"\((\d+),(\d+),(\d+),([\d.e+-]+),([\d.e+-]+),(\d+)\)")
    out = defaultdict(list)
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("INSERT INTO `creature_template_model`"):
                for m in row.finditer(line):
                    if int(m.group(1)) in wanted:
                        out[int(m.group(1))].append((int(m.group(2)), int(m.group(3))))
    with open(TDB_TSV, "w", encoding="utf-8", newline="\n") as f:
        f.write("# entry\tindex\tdisplay -- TrinityCore's TDB 1210.26091 (12.1.0), creature_template_model, sniffed from "
                "retail's realms, of the entries of the realm's world (tools/retail_creatures.py tdb)\n")
        for entry in sorted(out):
            for idx, display in sorted(out[entry]):
                f.write("%d\t%d\t%d\n" % (entry, idx, display))
    print("%s: %d entries of %d" % (TDB_TSV, len(out), len(wanted)))


def tdb_displays():
    out = defaultdict(list)
    with open(TDB_TSV, encoding="utf-8") as f:
        for line in f:
            if not line.startswith("#"):
                entry, _, display = line.rstrip("\n").split("\t")
                out[int(entry)].append(int(display))
    return out


class Mapper:
    def __init__(self):
        from retail_db2 import Tables
        import world_sql
        self.t = Tables(lean=("CreatureDisplayInfoOption", "NPCModelItemSlotDisplayInfo", "ItemDisplayInfoMaterialRes", "ItemDisplayInfoModelMatRes", "TextureFileData",
                              "ModelFileData", "ComponentTextureFileData", "ComponentModelFileData", "ItemDisplayInfo", "CreatureDisplayInfo", "CreatureDisplayInfoExtra",
                              "CreatureDisplayInfoGeosetData", "CreatureModelData", "ChrCustomizationElement"))
        self.cdi = game_table("CreatureDisplayInfo")
        self.cmd = game_table("CreatureModelData")
        self.extra = game_table("CreatureDisplayInfoExtra")
        self.old_models = {self.cmd.u32(i, 0): i for i in range(self.cmd.count)}
        self.old_paths = {m: self.cmd.str(i, 2).replace("\\", "/").lower() for m, i in self.old_models.items()}
        self.displays = {r["ID"]: r for r in self.t["CreatureDisplayInfo"]}
        self.models = {r["ID"]: r for r in self.t["CreatureModelData"]}
        # models and the skins beside creatures and bodies: the whole listfile is over a gigabyte in dicts
        self.names = {f: n for f, n in listfile_names("", (".m2", ".blp")).items() if n.endswith(".m2") or n.startswith(("creature/", "character/"))}
        self.by_name = {}
        for fdid, name in self.names.items():
            self.by_name.setdefault(name if name.islower() else name.lower(), fdid)
        self.tdb = tdb_displays()
        self.body_index = None
        self.entries = defaultdict(set)
        for r in world_sql.rows("creature_template_model"):
            self.entries[r["CreatureDisplayID"]].add(r["CreatureID"])
        self.models_by_file = defaultdict(list)
        for m in self.models.values():
            if m["FileDataID"]:
                self.models_by_file[m["FileDataID"]].append(m["ID"])
        self.displays_by_model = defaultdict(list)
        for d in self.displays.values():
            self.displays_by_model[d["ModelID"]].append(d["ID"])
        self.votes = defaultdict(Counter)
        for i in range(self.cdi.count):
            d, m = self.cdi.u32(i, 0), self.cdi.u32(i, 1)
            r = self.displays.get(d)
            f = self.file_of(r)
            if f:
                self.votes[self.old_paths.get(m, "")][f] += 1

    def file_of(self, display):
        m = self.models.get(display["ModelID"]) if display else None
        return m["FileDataID"] if m else 0

    def name_of(self, fdid):
        return self.names.get(fdid, "")

    def lineage(self, d, old_model, old_path):
        """why retail's display of id `d` is the same creature's, "" when nothing says so"""
        r = self.displays.get(d)
        f = self.file_of(r)
        if not f:
            return ""
        name = self.name_of(f)
        if any(d in self.tdb.get(e, ()) for e in self.entries.get(d, ())):
            return "entry"
        if full_stem(name) == full_stem(old_path):
            return "file"
        if name and same_family(name, old_path):
            return "family"
        votes = self.votes[old_path]
        total = sum(votes.values())
        if r["ModelID"] == old_model and votes[f] >= 2:
            return "model id"
        if votes[f] >= 3 and votes[f] * 10 >= total:
            return "vote %d/%d" % (votes[f], total)
        return ""

    def sex_of(self, display):
        r = self.displays.get(display)
        if not r:
            return -1
        e = self.t["CreatureDisplayInfoExtra"].get(r["ExtendedDisplayInfoID"]) if r["ExtendedDisplayInfoID"] else None
        return e["DisplaySexID"] if e else -1

    def by_entry(self, d, old_path, old_sex):
        """the display retail's realms show on the display's entries, when every entry of it agrees on another"""
        counts = Counter()
        for e in self.entries.get(d, ()):
            shown = self.tdb.get(e, [])
            if d in shown:
                return 0
            good = [x for x in shown if self.file_of(self.displays.get(x)) and
                    (same_family(self.name_of(self.file_of(self.displays[x])), old_path) or
                     self.votes[old_path][self.file_of(self.displays[x])] >= 3)]
            same_sex = [x for x in good if old_sex < 0 or self.sex_of(x) in (old_sex, -1)]
            if same_sex:
                counts[same_sex[0]] += 1
        return counts.most_common(1)[0][0] if counts else 0

    def closest_body(self, old_extra):
        """a humanoid of 3.3.5 retail has no row of: the display of its race and sex whose NPC items are most like its own, the lowest id on a tie"""
        if self.body_index is None:
            self.body_index = defaultdict(list)
            self.old_extra_rows = self.extra.index()
            slots = defaultdict(set)
            for r in self.t["NPCModelItemSlotDisplayInfo"]:
                slots[r["NpcModelID"]].add(r["ItemDisplayInfoID"])
            extras = {r["ID"]: r for r in self.t["CreatureDisplayInfoExtra"]}
            for d in sorted(self.displays.values(), key=lambda r: r["ID"]):
                e = extras.get(d["ExtendedDisplayInfoID"]) if d["ExtendedDisplayInfoID"] else None
                if e and self.file_of(d):
                    self.body_index[(e["DisplayRaceID"], e["DisplaySexID"])].append((d["ID"], slots.get(e["ID"], set())))
        j = self.old_extra_rows.get(old_extra)
        if j is None:
            return 0, 0
        worn = {self.extra.u32(j, 8 + k) for k in range(11)} - {0}
        best, best_score = 0, -1
        for d, items in self.body_index.get((self.extra.u32(j, 1), self.extra.u32(j, 2)), []):
            score = len(worn & items)
            if score > best_score:
                best, best_score = d, score
        return best, best_score

    def same_path_file(self, old_path):
        return self.by_name.get(full_stem(old_path) + ".m2", 0)

    def closest_model(self, old_path):
        """the file most rows of the old model moved to, else the nearest name of any creature model"""
        votes = self.votes[old_path].most_common(1)
        if votes:
            return votes[0][0], "the file %d rows of this old model moved to" % votes[0][1]
        fam = family(old_path)
        best, best_score = 0, 0
        for fdid in self.models_by_file:
            name = self.name_of(fdid)
            other = family(name)
            if not other or not name.startswith("creature/"):
                continue
            common = _common_prefix(fam, other)
            if fam in other or other in fam:
                common += 2
            if common > best_score:
                best, best_score = fdid, common
        return best, "nearest model name"

    def skins_by_name(self, fdid, old_row):
        folder = self.name_of(fdid).rsplit("/", 1)[0]
        skins = []
        for k in range(3):
            text = self.cdi.str(old_row, 6 + k)
            f = self.by_name.get("%s/%s.blp" % (folder, text.lower())) if text else 0
            skins.append(f or 0)
        return skins

    def row(self, i):
        d, old_model = self.cdi.u32(i, 0), self.cdi.u32(i, 1)
        old_path = self.old_paths.get(old_model, "")
        old_extra = self.cdi.u32(i, 3)
        out = {"display": d, "old_model": old_model, "old_path": old_path, "old_extra": old_extra}
        # a trigger of the realm's stays one: retail's file of the same path, which draws nothing
        if "invisible" in old_path and self.same_path_file(old_path):
            same = self.same_path_file(old_path)
            own = self.displays.get(d)
            if own and self.file_of(own) == same:
                return dict(out, cls="A", retail=d, file=same, why="file")
            return dict(out, cls="D", retail=0, file=same, skins=[0, 0, 0], why="a trigger stays one: retail's file of the old path")
        why = self.lineage(d, old_model, old_path)
        retail = self.displays.get(d) if why else None
        if retail is not None:
            other = self.by_entry(d, old_path, self.sex_of(d))
            if other and other != d and why != "entry":
                return dict(out, cls="B", retail=other, file=self.file_of(self.displays[other]),
                            why="retail's realms show %d on its entries (id's own row: %s)" % (other, why))
            return dict(out, cls="A", retail=d, file=self.file_of(retail), why=why)
        other = self.by_entry(d, old_path, -1)
        if other:
            return dict(out, cls="C", retail=other, file=self.file_of(self.displays[other]),
                        why="retail's realms show %d on its entries" % other)
        if old_extra:
            other, overlap = self.closest_body(old_extra)
            if other:
                return dict(out, cls="C", retail=other, file=self.file_of(self.displays[other]),
                            why="a humanoid no retail row names: retail's display of its race and sex wearing the most of its items (%d)" % overlap)
        same = self.same_path_file(old_path)
        if same and old_path.startswith("character/"):
            # a race's old-generation body is no ChrModel's, its textures gone from every build: the HD body
            same = self.by_name.get(full_stem(old_path) + "_hd.m2", same)
        if same:
            models = self.models_by_file.get(same, [])
            shown = [x for m in models for x in self.displays_by_model.get(m, [])]
            skins = self.skins_by_name(same, i)
            for x in sorted(shown):
                if set(s for s in skins if s) and set(s for s in skins if s) <= set(self.displays[x]["TextureVariationFileDataID"]):
                    return dict(out, cls="D", retail=x, file=same, why="retail's file of the old path; retail's display %d has its skins" % x)
            return dict(out, cls="D", retail=0, file=same, skins=skins, why="retail's file of the old path, skins by name %s" % skins)
        if old_path in CHOSEN:
            file, why = CHOSEN[old_path]
        else:
            file, why = self.closest_model(old_path)
        models = self.models_by_file.get(file, [])
        shown = sorted(x for m in models for x in self.displays_by_model.get(m, []))
        return dict(out, cls="E", retail=shown[0] if shown else 0, file=file, why=why)

    def all_rows(self):
        return [self.row(i) for i in range(self.cdi.count)]


def _common_prefix(a, b):
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def write_map(rows, mapper):
    os.makedirs(DOCS, exist_ok=True)
    with open(MAP_TSV, "w", encoding="utf-8", newline="\n") as f:
        f.write("# display\tclass\tretail display\tretail file\tretail file name\t3.3.5 model\twhy "
                "(tools/retail_creatures.py map; classes in docs/verification/RETAIL_CREATURES.md)\n")
        for r in rows:
            f.write("%d\t%s\t%d\t%d\t%s\t%s\t%s\n" % (r["display"], r["cls"], r["retail"], r["file"],
                                                     mapper.name_of(r["file"]), r["old_path"], r["why"]))

# ---- what a row draws ----------------------------------------------------------------------------------------------

MODEL_FLAGS = 0xF7F     # the bits 3.3.5 has of CreatureModelData.Flags (retail_mounts.py); bit 4, the character component, below
FLAG_COMPONENT = 0x4
MODEL_FLOOR = 50000     # ids of the model rows past a row's first: above every id of 3.3.5's, retail's and the mounts'
# ITEM_SLOT (CharacterComponent) -> its row in retail's table 0x103719FA0 (ItemDisplays.cpp ModelKind)
SLOT_ROW = {0: (1, 4), 1: (1, 1), 2: (4, 0), 3: (4, 0), 4: (1, 4), 5: (4, 0), 6: (4, 0), 7: (4, 0), 8: (4, 0), 9: (0, 0), 10: (6, 8)}


class Bodies:
    """A humanoid display's files, by retail's tables as the client reads them (ItemDisplays.cpp, Customization.cpp)."""

    def __init__(self, t, extras=None, also_items=()):
        """extras: the extras a job can ask about (the NPC tables hold over a million rows of displays the realm never shows); then the item displays are theirs and also_items"""
        self.t = t
        self.models_by_resource = defaultdict(list)
        for r in t["ModelFileData"]:
            self.models_by_resource[r["ModelResourcesID"]].append(r["FileDataID"])
        self.textures_by_material = defaultdict(list)
        self.all_textures_by_material = defaultdict(list)
        for r in t["TextureFileData"]:
            self.all_textures_by_material[r["MaterialResourcesID"]].append(r["FileDataID"])
            if r["UsageType"] == 0:
                self.textures_by_material[r["MaterialResourcesID"]].append(r["FileDataID"])
        self.model_components = {r["ID"]: r for r in t["ComponentModelFileData"]}
        self.texture_components = {r["ID"]: r for r in t["ComponentTextureFileData"]}
        self.races = {r["ID"]: r for r in t["ChrRaces"]}
        self.slots = defaultdict(list)
        for r in t["NPCModelItemSlotDisplayInfo"] if extras is None else t.rows_where("NPCModelItemSlotDisplayInfo", "NpcModelID", extras):
            self.slots[r["NpcModelID"]].append(r)
        self.options = defaultdict(list)
        for r in t["CreatureDisplayInfoOption"] if extras is None else t.rows_where("CreatureDisplayInfoOption", "CreatureDisplayInfoExtraID", extras):
            self.options[r["CreatureDisplayInfoExtraID"]].append(r)
        self.chr_models = {r["ID"]: r for r in t["ChrModel"]}
        self.race_models = {}
        for r in t["ChrRaceXChrModel"]:
            self.race_models[(r["ChrRacesID"], r["Sex"])] = r["ChrModelID"]
        self.elements = defaultdict(list)
        for r in t["ChrCustomizationElement"]:
            self.elements[r["ChrCustomizationChoiceID"]].append(r)
        wanted = None
        if extras is not None:
            wanted = {r["ItemDisplayInfoID"] for rows in self.slots.values() for r in rows} | set(also_items)
            t["ItemDisplayInfo"].rows = {i: r for i, r in t["ItemDisplayInfo"].rows.items() if i in wanted}
        self.material_rows = defaultdict(list)
        for r in t["ItemDisplayInfoModelMatRes"] if wanted is None else t.rows_where("ItemDisplayInfoModelMatRes", "ItemDisplayInfoID", wanted):
            self.material_rows[r["ItemDisplayInfoID"]].append(r)
        self.displays = {r["ID"]: r for r in t["CreatureDisplayInfo"]}
        self.models = {r["ID"]: r for r in t["CreatureModelData"]}
        self.items = {r["ID"]: r for r in t["ItemDisplayInfo"]}

    def chr_model_of(self, race, sex):
        return self.chr_models.get(self.race_models.get((race, sex)))

    def body_file(self, chr_model):
        d = self.displays.get(chr_model["DisplayID"]) if chr_model else None
        m = self.models.get(d["ModelID"]) if d else None
        return m["FileDataID"] if m else 0

    def body_scale(self, race, sex):
        """retail's 0x10010D070: the scale of the display of the race's and sex's ChrModel"""
        c = self.chr_model_of(race, sex)
        d = self.displays.get(c["DisplayID"]) if c else None
        return d["CreatureModelScale"] if d and d["CreatureModelScale"] > 0 else 1.0

    def _pick_for(self, files, components, race, sex, cls, position, model):
        best, rank_best = 0, 1 << 30
        for f in files:
            r = components.get(f)
            fsex = r["GenderIndex"] if r else 3
            fcls = r["ClassID"] if r else 0
            frace = r["RaceID"] if r else 0
            fpos = r["PositionIndex"] if r and model else -1
            sex_own = sex <= 1 and fsex == sex
            cls_own = cls and fcls == cls
            race_own = race and frace == race
            pos_own = position != -1 and fpos == position
            if (not sex_own and fsex < 2) or (not cls_own and fcls) or (not race_own and frace) or \
                    (not pos_own and position != -1 and fpos != -1):
                continue
            rank = (0 if cls_own else 8) + (0 if race_own else 4) + (2 if sex_own else 0) + (0 if pos_own else 1)
            if rank <= rank_best:
                rank_best, best = rank, f
        return best

    def pick_model(self, files, race, sex, cls, position):
        """ItemDisplays.cpp PickFile for a model: retail's 0x10005f080 over 0x10005f2a0"""
        f = self._pick_for(files, self.model_components, race, sex, cls, position, True)
        rec = self.races.get(race) if not f and race else None
        for _ in range(16):
            if not rec:
                break
            male, female = rec["MaleModelFallbackRaceID"], rec["FemaleModelFallbackRaceID"]
            nxt = male if sex == 0 else female if sex == 1 else (male if male == female else 0)
            nsex = rec["MaleModelFallbackSex"] if sex == 0 else rec["FemaleModelFallbackSex"] if sex == 1 else sex
            if not nxt:
                return 0
            f = self._pick_for(files, self.model_components, nxt, nsex, cls, position, True)
            if f:
                return f
            rec = self.races.get(nxt)
        return f

    def model_texture(self, material):
        """ItemDisplays.cpp ModelTexture: the material's file for every body"""
        return self._pick_for(self.textures_by_material.get(material, []), self.texture_components, 0, 3, 0, -1, False)

    def kind(self, slot, k, item):
        """ItemDisplays.cpp ModelKind (retail's 0x1000657E0)"""
        t = item["ModelType"][k]
        if t == -1:
            return 4
        if 1 <= t <= 4:
            return t - 1
        return 0 if slot in SLOT_ROW and SLOT_ROW[slot][k] & 4 else 4

    def item_files(self, slot, item_id, race, sex, cls, roots):
        item = self.items.get(item_id)
        if not item:
            return
        for k in range(2):
            resource = item["ModelResourcesID"][k]
            if not resource:
                continue
            position = k if slot == 1 else -1
            f = self.pick_model(self.models_by_resource.get(resource, []), race, sex, cls, position)
            if f:
                roots[f] = "m2"
            material = item["ModelMaterialResourcesID"][k] or item["ModelMaterialResourcesID"][0]
            f = self.model_texture(material) if material else 0
            if f:
                roots[f] = "blp"
        for row in self.material_rows.get(item_id, []):
            f = self.model_texture(row["MaterialResourcesID"])
            if f:
                roots[f] = "blp"

    def extra_files(self, extra, roots):
        """what a body display adds to its model: its bake, its choices' elements, its items"""
        race, sex, cls = extra["DisplayRaceID"], extra["DisplaySexID"], extra["DisplayClassID"]
        for material in (extra["HDBakeMaterialResourcesID"], extra["BakeMaterialResourcesID"]):
            if material:
                for f in self.all_textures_by_material.get(material, []):
                    roots[f] = "blp"
                break
        chr_model = self.chr_model_of(race, sex)
        if chr_model:
            f = self.body_file(chr_model)
            if f:
                roots[f] = "m2"
            if chr_model["SkeletonFileDataID"]:
                roots[chr_model["SkeletonFileDataID"]] = "skel"
        for o in self.options.get(extra["ID"], []):
            for e in self.elements.get(o["ChrCustomizationChoiceID"], []):
                self.element_files(e, roots)
        for slot in self.slots.get(extra["ID"], []):
            self.item_files(slot["ItemSlot"], slot["ItemDisplayInfoID"], race, sex, cls, roots)

    def element_files(self, e, roots):
        t = self.t
        m = t["ChrCustomizationMaterial"].get(e["ChrCustomizationMaterialID"]) if e["ChrCustomizationMaterialID"] else None
        if m:
            for f in self.all_textures_by_material.get(m["MaterialResourcesID"], []):
                roots[f] = "blp"
        s = t["ChrCustomizationSkinnedModel"].get(e["ChrCustomizationSkinnedModelID"]) if e["ChrCustomizationSkinnedModelID"] else None
        if s and s["CollectionsFileDataID"]:
            roots[s["CollectionsFileDataID"]] = "m2"
        b = t["ChrCustomizationBoneSet"].get(e["ChrCustomizationBoneSetID"]) if e["ChrCustomizationBoneSetID"] else None
        if b:
            if b["BoneFileDataID"]:
                roots[b["BoneFileDataID"]] = "bone"
            if b["ModelFileDataID"]:
                roots[b["ModelFileDataID"]] = "m2"


SOUND_COLUMNS = ["SoundExertionID", "SoundExertionCriticalID", "SoundInjuryID", "SoundInjuryCriticalID",
                 "SoundInjuryCrushingBlowID", "SoundDeathID", "SoundStunID", "SoundStandID", "SoundFootstepID",
                 "SoundAggroID", "SoundWingFlapID", "SoundWingGlideID", "SoundAlertID"]
SOUND_COLUMNS_2 = ["SoundJumpStartID", "SoundJumpEndID", "SoundPetAttackID", "SoundPetOrderID", "SoundPetDismissID"]
SOUND_COLUMNS_3 = ["BirthSoundID", "SpellCastDirectedSoundID", "SubmergeSoundID", "SubmergedSoundID"]
RETAIL_SOUNDKIT_BASE = 0x01000000  # SoundInterface2.h


def sound_kits(row):
    kits = [row[c] for c in SOUND_COLUMNS + SOUND_COLUMNS_2 + SOUND_COLUMNS_3] + list(row["SoundFidget"]) + \
        list(row["CustomAttack"]) + [row["LoopSoundID"]]
    return [k for k in kits if k]


def sound_row(row, kit):
    """3.3.5's CreatureSoundData (38 columns, 152 bytes) of retail's row, its kits retail's"""
    k = lambda v: kit(v) if v else 0
    out = struct.pack("<I", row["ID"])
    out += struct.pack("<13I", *[k(row[c]) for c in SOUND_COLUMNS])
    out += struct.pack("<5I", *[k(v) for v in row["SoundFidget"]])
    out += struct.pack("<4I", *[k(v) for v in row["CustomAttack"]])
    out += struct.pack("<3I", row["NPCSoundID"], k(row["LoopSoundID"]), row["CreatureImpactType"])
    out += struct.pack("<5I", *[k(row[c]) for c in SOUND_COLUMNS_2])
    out += struct.pack("<2f", row["FidgetDelaySecondsMin"], row["FidgetDelaySecondsMax"])
    out += struct.pack("<4I", *[k(row[c]) for c in SOUND_COLUMNS_3])
    out += struct.pack("<I", row["CreatureSoundDataIDPet"])
    assert len(out) == 152
    return out


# ---- size ----------------------------------------------------------------------------------------------------------

SIZE_TOLERANCE = 0.05   # past this a display is scaled to the size 3.3.5 drew it at (the owner's order: the realm's world keeps its sizes)
SIZES_JSON = os.path.join(paths.WORK, "retail_creature_sizes.json")


def default_look_box(md, skin):
    """the box of a model's vertices its default look shows, bind pose: each geoset group's base and first variant. An M2's own box and
    CreatureModelData.GeoBox hold every variant, cape and animation, so neither compares across a remade file."""
    if not skin or len(skin) < 48:
        return None
    n_map, o_map = struct.unpack_from("<2I", skin, 4)
    n_sub, o_sub = struct.unpack_from("<2I", skin, 28)
    n_vert, o_vert = struct.unpack_from("<2I", md, 0x3C)
    if not n_vert or o_vert + n_vert * 48 > len(md):
        return None
    wanted = []
    for i in range(n_sub):
        at = o_sub + i * 48
        if at + 12 > len(skin):
            break
        geoset, level, start, count = struct.unpack_from("<4H", skin, at)
        wanted.append((geoset, start + (level << 16), count))
    chosen = [w for w in wanted if w[0] % 100 <= 1] or wanted
    lo, hi = [1e30] * 3, [-1e30] * 3
    seen = False
    for _, start, count in chosen:
        for k in range(start, start + count):
            if k >= n_map:
                break
            v = struct.unpack_from("<H", skin, o_map + k * 2)[0]
            if v >= n_vert:
                continue
            x = struct.unpack_from("<3f", md, o_vert + v * 48)
            seen = True
            for c in range(3):
                lo[c] = min(lo[c], x[c])
                hi[c] = max(hi[c], x[c])
    return lo + hi if seen else None


def all_vertices_box(md):
    n_vert, o_vert = struct.unpack_from("<2I", md, 0x3C)
    if not n_vert or o_vert + n_vert * 48 > len(md):
        return None
    lo, hi = [1e30] * 3, [-1e30] * 3
    for v in range(n_vert):
        x = struct.unpack_from("<3f", md, o_vert + v * 48)
        for c in range(3):
            lo[c] = min(lo[c], x[c])
            hi[c] = max(hi[c], x[c])
    return lo + hi


def box_size(box):
    return ((box[3] - box[0]) ** 2 + (box[4] - box[1]) ** 2 + (box[5] - box[2]) ** 2) ** 0.5 if box else 0.0


class Sizes:
    def __init__(self):
        self.boxes = {}
        if os.path.exists(SIZES_JSON):
            with open(SIZES_JSON, encoding="utf-8") as f:
                self.boxes = json.load(f)
        self._base = None

    def _stock(self, name):
        if self._base is None:
            from retail_items import client_archives
            # 3.3.5's archives as they stood: neither ours nor Project Reforged's
            self._base = [a for a in client_archives() if "atherion" not in a.path.lower() and
                          (not re.search(r"patch-[a-z]\.mpq$", a.path.lower()))]
        for a in self._base:
            d = a.read(name)
            if d is not None:
                return d
        return None

    def old(self, path):
        key = "old:" + path
        if key not in self.boxes:
            stem_ = re.sub(r"\.(mdx|mdl|m2)$", "", path).replace("/", "\\")
            md = self._stock(stem_ + ".m2")
            skin = self._stock(stem_ + "00.skin") if md else None
            self.boxes[key] = default_look_box(md, skin) if md and md[:4] == b"MD20" else None
        return self.boxes[key]

    def old_all(self, path):
        key = "oldall:" + path
        if key not in self.boxes:
            md = self._stock(re.sub(r"\.(mdx|mdl|m2)$", "", path).replace("/", "\\") + ".m2")
            self.boxes[key] = all_vertices_box(md) if md and md[:4] == b"MD20" else None
        return self.boxes[key]

    def old_attachments(self, path):
        return read_old_attachments(self._stock, path)

    def new_all(self, fdid):
        key = "newall:%d" % fdid
        if key not in self.boxes:
            box = None
            p = retail_cdn.path(fdid)
            if os.path.exists(p):
                with open(p, "rb") as f:
                    data = f.read()
                if data[:4] == b"MD21":
                    box = all_vertices_box(dict(retail_files.chunks(data))["MD21"])
            self.boxes[key] = box
        return self.boxes[key]

    def new(self, fdid):
        key = "new:%d" % fdid
        if key not in self.boxes:
            box = None
            p = retail_cdn.path(fdid)
            if os.path.exists(p):
                with open(p, "rb") as f:
                    data = f.read()
                if data[:4] == b"MD21":
                    chunks = dict(retail_files.chunks(data))
                    skins = retail_files.ids(chunks["SFID"]) if "SFID" in chunks else []
                    if skins and os.path.exists(retail_cdn.path(skins[0])):
                        with open(retail_cdn.path(skins[0]), "rb") as f:
                            box = default_look_box(chunks["MD21"], f.read())
            self.boxes[key] = box
        return self.boxes[key]

    def save(self):
        os.makedirs(paths.WORK, exist_ok=True)
        with open(SIZES_JSON, "w", encoding="utf-8") as f:
            json.dump(self.boxes, f)


def model_slot_types(fdid, cache={}):
    """the replaceable texture types a retail model's first skin's batches, its particles and ribbons draw"""
    if fdid not in cache:
        used = set()
        path = retail_cdn.path(fdid)
        data = None
        if os.path.exists(path):
            with open(path, "rb") as f:
                data = f.read()
        if data and data[:4] == b"MD21":
            chunks = dict(retail_files.chunks(data))
            md = chunks["MD21"]
            sfid = retail_files.ids(chunks["SFID"]) if "SFID" in chunks else []
            n, o = struct.unpack_from("<II", md, 0x50)
            types = [struct.unpack_from("<I", md, o + i * 16)[0] for i in range(n)]
            cn, co = struct.unpack_from("<II", md, 0x80)
            combos = struct.unpack_from("<%dH" % cn, md, co) if cn else ()
            if sfid and os.path.exists(retail_cdn.path(sfid[0])):
                with open(retail_cdn.path(sfid[0]), "rb") as f:
                    skin = f.read()
                bn, bo = struct.unpack_from("<II", skin, 36)
                for b in range(bn):
                    count, combo = struct.unpack_from("<HH", skin, bo + b * 24 + 14)
                    used.update(types[combos[combo + k]] for k in range(count) if combo + k < len(combos) and combos[combo + k] < len(types))
            pn, po = struct.unpack_from("<II", md, 0x128)
            for i in range(pn):
                at = po + i * 0x1EC
                flags, texture = struct.unpack_from("<I", md, at + 4)[0], struct.unpack_from("<H", md, at + 0x16)[0]
                for t in ((texture & 0x1F, (texture >> 5) & 0x1F, texture >> 10) if flags & 0x10000000 else (texture,)):
                    if t < len(types):
                        used.add(types[t])
            rn, ro = struct.unpack_from("<II", md, 0x120)
            for i in range(rn):
                tn, to = struct.unpack_from("<II", md, ro + i * 176 + 20)
                for k in range(tn):
                    t = struct.unpack_from("<H", md, to + k * 2)[0]
                    if t < len(types):
                        used.add(types[t])
        cache[fdid] = used - {0}
    return cache[fdid]


class Plan:
    def __init__(self, also_displays=(), also_items=(), names=True):
        """also_displays, also_items: retail's displays and item displays past the rows a job asks about. names False: a job not naming files frees the listfile's"""
        self.mapper = Mapper()
        self.t = self.mapper.t
        self.rows = self.mapper.all_rows()
        self.mapper.body_index = None
        if not names:
            self.mapper.names = {}
            self.mapper.by_name = {}
        self.t.forget("NPCModelItemSlotDisplayInfo")
        shown = {r["retail"] for r in self.rows} | set(also_displays)
        displays = self.mapper.displays
        extras = {displays[d]["ExtendedDisplayInfoID"] for d in shown if d in displays}
        if not names:
            # what a walk of slots reads of the tables: the displays shown, their extras, no vote of the map's
            self.mapper.votes = None
            shown |= {c["DisplayID"] for c in self.t["ChrModel"]}
            self.mapper.displays = {d: displays[d] for d in shown if d in displays}
            displays = None
            self.mapper.displays_by_model = None
            self.t["CreatureDisplayInfo"].rows = self.mapper.displays
            table = self.t["CreatureDisplayInfoExtra"]
            table.rows = {e: table.rows[e] for e in extras if e in table.rows}
        self.bodies = Bodies(self.t, extras, also_items)
        self.t.forget("NPCModelItemSlotDisplayInfo", "CreatureDisplayInfoOption", "ModelFileData", "TextureFileData")
        self.native = set()
        self.spare_skins = {}
        self.blps_by_folder = defaultdict(dict)
        self.appendix_skins = set()
        self.known_sounds = None
        self._body_files = None
        races = game_table("ChrRaces")
        for i in range(races.count):
            self.native.update((races.u32(i, 4), races.u32(i, 5)))
        self.races = races
        self.old_races = races.index()
        self.old_rows = self.mapper.cdi.index()
        self.old_extras = self.mapper.extra
        self.old_extra = self.old_extras.index()
        self.sizes = Sizes()
        # a race's own display: the body its ChrModel names, which is what a player of it is drawn as (Retail::WorldBodyFile)
        by_id = {r["display"]: r for r in self.rows}
        for i in range(races.count):
            for sex in (0, 1):
                row = by_id.get(races.u32(i, 4 + sex))
                chr_model = self.bodies.chr_model_of(races.u32(i, 0), sex)
                file = self.bodies.body_file(chr_model) if chr_model else 0
                if row and file:
                    row.update(cls="A", retail=chr_model["DisplayID"], file=file, why="the race's ChrModel")

    def old_scale(self, row):
        """3.3.5's scale of a display (0x0071C110 without the family's): its race's display's, its own, its model's"""
        i, o = self.old_rows[row["display"]], self.mapper.old_models[row["old_model"]]
        cdi, cmd = self.mapper.cdi, self.mapper.cmd
        race_scale = 1.0
        e = cdi.u32(i, 3)
        if e in self.old_extra:
            j = self.old_extra[e]
            race, sex = self.old_extras.u32(j, 1), self.old_extras.u32(j, 2)
            if race in self.old_races and sex < 2:
                native = self.races.u32(self.old_races[race], 4 + sex)
                if native in self.old_rows:
                    race_scale = cdi.f32(self.old_rows[native], 4)
        return race_scale * cdi.f32(i, 4) * cmd.f32(o, 4)

    def new_scale(self, row):
        """retail's of its display: 0x10010D070 (its body's), its own, its model's"""
        r, m, e = self.retail_of(row), self.retail_model_of(row), self.extra_of(row)
        if not r:
            return self.mapper.cdi.f32(self.old_rows[row["display"]], 4) * (m["ModelScale"] or 1.0 if m else self.mapper.cmd.f32(self.mapper.old_models[row["old_model"]], 4))
        body = self.bodies.body_scale(e["DisplayRaceID"], e["DisplaySexID"]) if e else 1.0
        return (r["CreatureModelScale"] or 1.0) * (m["ModelScale"] or 1.0 if m else 1.0) * body

    def raw_ratio(self, row):
        """how large retail's file is against 3.3.5's, unscaled. For a model other than the same body three measures: the default look's vertices, all its vertices, the tables' GeoBox;
        each holds what the others do not (capes, spare geosets, particles), so a file counts as larger or smaller only by the one nearest to 1."""
        old_path, new_name = row["old_path"], self.mapper.name_of(row["file"])
        a, b = old_path.split("/"), new_name.split("/")
        if a[0] == "character" and b[0] == "character" and a[1:3] == b[1:3]:
            # the same race's and sex's body: the top of its default look, feet at 0 (Blizzard moved a race's 3.3.5 scale into the file: Tauren male 2.33 by 1.35
            # is 3.15, its retail file 3.19 by 1.0)
            old_box, new_box = self.sizes.old(old_path), self.sizes.new(row["file"])
            if old_box and new_box and old_box[5] > 0.05 and new_box[5] > 0.05:
                return new_box[5] / old_box[5]
        ratios = []
        pairs = [(box_size(self.sizes.old(old_path)), box_size(self.sizes.new(row["file"]))),
                 (box_size(self.sizes.old_all(old_path)), box_size(self.sizes.new_all(row["file"])))]
        o = self.mapper.old_models[row["old_model"]]
        m = self.retail_model_of(row)
        pairs.append((box_size([self.mapper.cmd.f32(o, 17 + k) for k in range(6)]), box_size(m["GeoBox"]) if m else 0.0))
        for old_size, new_size in pairs:
            if old_size > 0.05 and new_size > 0.05:
                ratios.append(new_size / old_size)
        if not ratios:
            return None
        return min(ratios, key=lambda r: abs(math.log(r)))

    def size_factor(self, row):
        """what the display's scale is multiplied by so it stands as 3.3.5 drew it, 1 within SIZE_TOLERANCE or where a size cannot be read"""
        raw = self.raw_ratio(row)
        if raw is None:
            return 1.0
        row["old_size"], row["new_size"] = self.old_scale(row), self.new_scale(row) * raw
        ratio = row["old_size"] / row["new_size"] if row["new_size"] > 0 else 1.0
        row["ratio"] = ratio
        return 1.0 if abs(ratio - 1.0) <= SIZE_TOLERANCE else ratio

    def retail_of(self, row):
        return self.mapper.displays.get(row["retail"]) if row["retail"] else None

    def retail_model_of(self, row):
        r = self.retail_of(row)
        if r:
            return self.mapper.models.get(r["ModelID"])
        models = self.mapper.models_by_file.get(row["file"], [])
        return self.mapper.models.get(models[0]) if models else None

    def extra_of(self, row):
        r = self.retail_of(row)
        return self.t["CreatureDisplayInfoExtra"].get(r["ExtendedDisplayInfoID"]) if r and r["ExtendedDisplayInfoID"] else None

    def skins_of(self, row):
        """the row's three skins and its fourth; a skin slot its model draws and retail's row leaves empty takes the spare (spare_skin): retail would draw that slot grey"""
        r = self.retail_of(row)
        skins = list(r["TextureVariationFileDataID"]) if r else list(row.get("skins") or [0, 0, 0]) + [0]
        d = row["display"]
        if d not in self.spare_skins:
            spare = {}
            if row["file"] and not all(skins[:3]):
                used = model_slot_types(row["file"])
                for k in range(3):
                    if not skins[k] and 11 + k in used:
                        spare[k] = self.spare_skin(row, k, skins)
            self.spare_skins[d] = spare
        for k, f in self.spare_skins[d].items():
            skins[k] = f
        return skins

    def spare_skin(self, row, k, skins):
        """3.3.5's skin of the slot by name beside the file or its old folder, else the skin of the slot another of retail's displays of the file gives, the one sharing this row's other skins first"""
        mapper = self.mapper
        text = mapper.cdi.str(self.old_rows[row["display"]], 6 + k).lower()
        if text:
            for folder in (mapper.name_of(row["file"]).rsplit("/", 1)[0], row["old_path"].rsplit("/", 1)[0]):
                f = mapper.by_name.get("%s/%s.blp" % (folder, text))
                if f:
                    return f
        others = sorted(x for m in mapper.models_by_file.get(row["file"], []) for x in mapper.displays_by_model.get(m, []))
        have = {s for s in skins[:3] if s}
        rows = [mapper.displays[x]["TextureVariationFileDataID"] for x in others]
        for variation in rows:
            if variation[k] and have <= set(variation):
                return variation[k]
        for variation in rows:
            if variation[k]:
                return variation[k]
        return self.skin_beside(row["file"], have)

    def skin_beside(self, file, have):
        """no name and no other display: a texture of the model's folder, named as its skin where one is"""
        mapper = self.mapper
        folder = mapper.name_of(file).rsplit("/", 1)[0] + "/"
        beside = sorted((n.rsplit("/", 1)[1], f) for f, n in self.folder_blps(folder).items())
        for name, f in beside:
            if "skin" in name and f not in have:
                return f
        for name, f in beside:
            if "skin" in name or stem(mapper.name_of(file))[:6] in name:
                return f
        return 0

    def folder_blps(self, folder):
        if not self.blps_by_folder:
            for f, name in self.mapper.names.items():
                if name.endswith(".blp") and name.startswith("creature/"):
                    self.blps_by_folder[name.rsplit("/", 1)[0] + "/"][f] = name
        return self.blps_by_folder.get(folder, {})

    def sound_ids(self):
        """the retail CreatureSoundData rows the displays name, and every 3.3.5 id retail's table has"""
        ids = set()
        for row in self.rows:
            r = self.retail_of(row)
            m = self.retail_model_of(row)
            if r and r["SoundID"]:
                ids.add(r["SoundID"])
            if m and m["SoundID"]:
                ids.add(m["SoundID"])
        table = {x["ID"]: x for x in self.t["CreatureSoundData"]}
        old = game_table("CreatureSoundData")
        ids.update(old.u32(i, 0) for i in range(old.count) if old.u32(i, 0) in table)
        # a data's pet sounds are another row of the table
        pending = list(ids)
        while pending:
            x = table.get(pending.pop())
            pet = x["CreatureSoundDataIDPet"] if x else 0
            if pet and pet not in ids:
                ids.add(pet)
                pending.append(pet)
        return sorted(i for i in ids if i in table), table

    def npc_sound_ids(self, sound_rows):
        ids = {x["ID"]: x for x in self.t["NPCSounds"]}
        wanted = set()
        for row in self.rows:
            r = self.retail_of(row)
            if r and r["NPCSoundID"]:
                wanted.add(r["NPCSoundID"])
        for x in sound_rows:
            if x["NPCSoundID"]:
                wanted.add(x["NPCSoundID"])
        old = game_table("NPCSounds")
        wanted.update(old.u32(i, 0) for i in range(old.count))
        return sorted(i for i in wanted if i in ids), ids

    def roots(self):
        """every file the rows name directly (retail_files.Closure follows the models)"""
        from retail_mounts import Visuals
        visuals = Visuals(self.t)
        roots = {}
        kits = set()
        for row in self.rows:
            if row["file"]:
                roots[row["file"]] = "m2"
            for s in self.skins_of(row):
                if s:
                    roots[s] = "blp"
            r = self.retail_of(row)
            if r:
                for k in (r["StateSpellVisualKitID"], r["MountPoofSpellVisualKitID"]):
                    if k:
                        kits.add(k)
            e = self.extra_of(row)
            if e:
                self.bodies.extra_files(e, roots)
        for k in sorted(kits):
            visuals.kit_files(k, roots)
        sound_ids, table = self.sound_ids()
        kit_ids = set()
        for i in sound_ids:
            kit_ids.update(sound_kits(table[i]))
        npc_ids, npcs = self.npc_sound_ids([table[i] for i in sound_ids])
        for i in npc_ids:
            kit_ids.update(v for v in npcs[i]["SoundID"] if v)
        for k in sorted(kit_ids):
            visuals.sound_files(k, roots)
        return roots, sorted(kit_ids)

    # -- the client's tables

    def appendix_rows(self, taken, dblock):
        """a display of the mounts' or the transforms' table whose model draws a skin its row leaves empty: the row again here, the later appendix wins, with the spare (spare_skin)"""
        import glob
        import storm
        from dbc import Dbc
        out = []
        chain = sorted(glob.glob(os.path.join(paths.GAME_DATA, "Atherion", "*.MPQ")), key=str.lower, reverse=True)
        tables = {}
        for name in ("CreatureDisplayInfo.2.dbc", "CreatureDisplayInfo.dbc", "CreatureModelData.2.dbc", "CreatureModelData.dbc", "CreatureModelData.3.dbc"):
            for p in chain:
                with storm.Archive(p) as a:
                    data = a.read(APPENDIX + name)
                if data is not None:
                    tables[name] = Dbc(data)
                    break
        models = {}
        for name in ("CreatureModelData.dbc", "CreatureModelData.2.dbc", "CreatureModelData.3.dbc"):
            t = tables.get(name)
            for i in range(t.count if t else 0):
                models[t.u32(i, 0)] = t.str(i, 2)
        seen = set(taken)
        for name in ("CreatureDisplayInfo.2.dbc", "CreatureDisplayInfo.dbc"):
            t = tables.get(name)
            for i in range(t.count if t else 0):
                d = t.u32(i, 0)
                if d in seen:
                    continue
                seen.add(d)
                model = models.get(t.u32(i, 1), "").lower()
                if not model.startswith("filedata\\"):
                    continue
                file = int(model[9:].split(".")[0])
                if file in {f for f in self.bodies_files()}:
                    continue
                skins = [int(t.str(i, 6 + k) or 0) if t.u32(i, 6 + k) else 0 for k in range(3)]
                used = model_slot_types(file)
                wanted = [k for k in range(3) if not skins[k] and 11 + k in used]
                if not wanted:
                    continue
                row = {"display": d, "file": file}
                for k in wanted:
                    skins[k] = self.spare_for_appendix(row, k, skins)
                    if skins[k]:
                        self.appendix_skins.add(skins[k])
                if not any(skins[k] for k in wanted):
                    continue
                values = list(struct.unpack("<16i", t.row(i)))
                for k in range(3):
                    values[6 + k] = dblock.add(str(skins[k])) if skins[k] else 0
                portrait = t.str(i, 9) if t.u32(i, 9) else ""
                values[9] = dblock.add(portrait) if portrait else 0
                out.append(struct.pack("<16i", *values))
        print("appendix rows given a spare skin:", len(out))
        return out

    def model_sound(self, m, old, file):
        """retail's sound of the model, else 3.3.5's. Models 2219 and 2619 name 2111 and 2483, which neither game's CreatureSoundData holds, and retail's rows of them name none:
        the client finds no row and the unit is silent. Such a row takes the sound of retail's other model row of the same file (2220: 2112, 2620: 2484); none, no id."""
        sound = (m["SoundID"] or old) if m else old
        if self.known_sounds is None:
            self.known_sounds = set(game_table("CreatureSoundData").ids()) | set(self.sound_ids()[0])
        if not sound or sound in self.known_sounds:
            return sound
        for other in self.mapper.models_by_file.get(file, []):
            s = self.mapper.models[other]["SoundID"]
            if s in self.known_sounds:
                return s
        return 0

    def bodies_files(self):
        """every file a ChrModel draws, dressed by the client"""
        if self._body_files is None:
            self._body_files = set()
            for c in self.bodies.chr_models.values():
                f = self.bodies.body_file(c)
                if f:
                    self._body_files.add(f)
        return self._body_files

    def spare_for_appendix(self, row, k, skins):
        mapper = self.mapper
        others = sorted(x for m in mapper.models_by_file.get(row["file"], []) for x in mapper.displays_by_model.get(m, []))
        have = {s for s in skins[:3] if s}
        rows = [mapper.displays[x]["TextureVariationFileDataID"] for x in others]
        for variation in rows:
            if variation[k] and have <= set(variation):
                return variation[k]
        for variation in rows:
            if variation[k]:
                return variation[k]
        return self.skin_beside(row["file"], have)

    def tables(self):
        from dbc import StringBlock, build
        old_cdi, old_cmd = self.mapper.cdi, self.mapper.cmd
        ledger = Ledger("creatures")
        dblock, mblock = StringBlock(), StringBlock()
        footprints = set(game_table("FootprintTextures").ids())
        # the model rows: one per old model, retail model and proportion, the old model's id on the row most of its displays show. Collision and
        # the box stand in the world as 3.3.5's did: the stored values by the display's scale (GetModelScale) come to what they came to.
        keys = defaultdict(Counter)
        finals = {}
        for row in self.rows:
            m = self.retail_model_of(row)
            native = row["display"] in self.native
            factor = self.size_factor(row)
            final = self.new_scale(row) * factor
            proportion = round(self.old_scale(row) / final, 3) if final > 0 else 1.0
            finals[row["display"]] = factor
            key = (m["ID"] if m else 0, row["file"], native, proportion)
            row["key"] = key
            keys[row["old_model"]][key] += 1
        self.sizes.save()
        model_ids = {}
        for old, counted in keys.items():
            for n, (key, _) in enumerate(sorted(counted.items(), key=lambda kv: (-kv[1], kv[0]))):
                model_ids[(old, key)] = old if n == 0 else ledger.get("model:%d:%d:%d:%d:%.3f" % (old, key[0], key[1], key[2], key[3]), MODEL_FLOOR, set())
        model_rows, retail_models = {}, {}

        def model_row(old, key):
            rm_id, file, native, proportion = key
            our = model_ids[(old, key)]
            if our in model_rows:
                return our
            i = self.mapper.old_models[old]
            m = self.mapper.models.get(rm_id)
            o = lambda col: old_cmd.i32(i, col)
            of = lambda col: old_cmd.f32(i, col)
            flags = (m["Flags"] if m else o(1)) & MODEL_FLAGS
            flags = (flags | FLAG_COMPONENT) if native else (flags & ~FLAG_COMPONENT)
            footprint = m["FootprintTextureID"] if m and m["FootprintTextureID"] in footprints else o(6)
            old_box = [of(17 + k) for k in range(6)]
            if box_size(old_box) > 0.01:
                box = [v * proportion for v in old_box]
            else:
                box = self.sizes.new(file) or (m["GeoBox"] if m else old_box)
            model_scale = of(4) if not m else (m["ModelScale"] or 1.0)
            model_rows[our] = struct.pack(
                "<2iIifiifffiiiifff6f5f",
                our, flags, mblock.add("FileData\\%d.m2" % file),
                m["SizeClass"] if m else o(3), model_scale, o(5),
                footprint, m["FootprintTextureLength"] if m else of(7), m["FootprintTextureWidth"] if m else of(8),
                m["FootprintParticleScale"] if m else of(9), o(10), o(11), o(12),
                self.model_sound(m, o(13), file),
                of(14) * proportion, of(15) * proportion, m["MountHeight"] if m else of(16),
                *box,
                *([m["WorldEffectScale"], m["AttachedEffectScale"], m["MissileCollisionRadius"],
                   m["MissileCollisionPush"], m["MissileCollisionRaise"]] if m else [of(23 + k) for k in range(5)]))
            if m and m["ID"] != our:
                retail_models[our] = m["ID"]
            return our

        display_rows = []
        display_map = {}
        by_old_row = {old_cdi.u32(i, 0): i for i in range(old_cdi.count)}
        for row in self.rows:
            d = row["display"]
            i = by_old_row[d]
            our_model = model_row(row["old_model"], row["key"])
            r = self.retail_of(row)
            skins = self.skins_of(row)
            # the row holds what its model's scale leaves: display by the body's (0x10010D070, a body's extra being retail's alone here)
            m = self.retail_model_of(row)
            scale = self.new_scale(row) * finals[d] / ((m["ModelScale"] or 1.0) if m else old_cmd.f32(self.mapper.old_models[row["old_model"]], 4))
            portrait = old_cdi.str(i, 9)
            display_rows.append(struct.pack(
                "<4ifi3Ii6i",
                d, our_model, r["SoundID"] if r else old_cdi.i32(i, 2), 0, scale,
                r["CreatureModelAlpha"] if r else old_cdi.i32(i, 5),
                *[dblock.add(str(s)) if s else 0 for s in skins[:3]], dblock.add(portrait) if portrait else 0,
                r["SizeClass"] if r else old_cdi.i32(i, 10), old_cdi.i32(i, 11),
                r["NPCSoundID"] if r else old_cdi.i32(i, 12), r["ParticleColorID"] if r else old_cdi.i32(i, 13),
                old_cdi.i32(i, 14) if not r else 0, old_cdi.i32(i, 15)))
            if row["retail"] != d:
                display_map[d] = row["retail"]
        display_rows += self.appendix_rows(by_old_row, dblock)
        # a model row no display names (an id only the realm's pet dismiss message says): retail's file of it
        for old, i in self.mapper.old_models.items():
            if old in keys:
                continue
            path = self.mapper.old_paths[old]
            same = self.mapper.same_path_file(path)
            file = CHOSEN[path][0] if path in CHOSEN else (same or self.mapper.closest_model(path)[0])
            ms = self.mapper.models_by_file.get(file, [])
            key = (ms[0] if ms else 0, file, False, 1.0)
            model_ids[(old, key)] = old
            model_row(old, key)
        # the mounts' displays that could not keep retail's id
        mounts = Ledger("mounts")
        for name, value in mounts.ids.items():
            if name.startswith("display:") and int(name[8:]) != value:
                display_map[value] = int(name[8:])
            if name.startswith("model:") and int(name[6:]) != value:
                retail_models[value] = int(name[6:])
        ledger.save()
        # geosets of retail's displays whose model shows them by display
        shown = {r["retail"] for r in self.rows}
        geosets = sorted({(g["CreatureDisplayInfoID"], g["GeosetIndex"], g["GeosetValue"]) for g in self.t["CreatureDisplayInfoGeosetData"]
                          if g["CreatureDisplayInfoID"] in shown})
        particles = {r["ParticleColorID"] for r in (self.retail_of(x) for x in self.rows) if r and r["ParticleColorID"]}
        old_particles = set(game_table("ParticleColor").ids())
        particle_rows = [struct.pack("<I9i", p["ID"], *p["Start"], *p["MID"], *p["End"])
                         for p in self.t["ParticleColor"] if p["ID"] in particles and p["ID"] not in old_particles]
        sound_ids, table = self.sound_ids()
        kit = lambda v: RETAIL_SOUNDKIT_BASE + v
        sounds = [sound_row(table[i], kit) for i in sound_ids]
        npc_ids, npcs = self.npc_sound_ids([table[i] for i in sound_ids])
        npc_rows = [struct.pack("<I4I", i, *[kit(v) if v else 0 for v in npcs[i]["SoundID"]]) for i in npc_ids]
        out = {
            "CreatureDisplayInfo.3.dbc": build(64, display_rows, dblock.bytes()),
            "CreatureModelData.3.dbc": build(112, [model_rows[k] for k in sorted(model_rows)], mblock.bytes()),
            "RetailCreatureDisplay.dbc": build(8, [struct.pack("<2I", d, r) for d, r in sorted(display_map.items())], b"\0"),
            "RetailCreatureModel.dbc": build(8, [struct.pack("<2I", d, r) for d, r in sorted(retail_models.items())], b"\0"),
            "RetailDisplayGeosets.2.dbc": build(12, [struct.pack("<3I", *g) for g in geosets], b"\0"),
            "CreatureSoundData.dbc": build(152, sounds, b"\0"),
            "NPCSounds.dbc": build(20, npc_rows, b"\0"),
        }
        if particle_rows:
            out["ParticleColor.dbc"] = build(40, particle_rows, b"\0")
        self.write_sizes(finals)
        print({k: len(v) for k, v in out.items()}, "displays", len(display_rows), "models", len(model_rows),
              "map", len(display_map), "model map", len(retail_models), "geosets", len(geosets), "sounds", len(sounds),
              "npc", len(npc_rows), "colours", len(particle_rows))
        return out


SIZES_TSV = os.path.join(DOCS, "RETAIL_CREATURES_SIZES.tsv")


def _write_sizes(plan, finals):
    """every display scaled past retail's own to keep 3.3.5's size, and the counts"""
    counts = Counter()
    with open(SIZES_TSV, "w", encoding="utf-8", newline="\n") as f:
        f.write("# display\t3.3.5 model\tretail file\t3.3.5 size (yd)\tretail's size (yd)\tscale applied (tools/retail_creatures.py tables)\n")
        for row in plan.rows:
            factor = finals[row["display"]]
            if "ratio" not in row:
                counts["size not readable"] += 1
            elif factor == 1.0:
                counts["within 5%"] += 1
            else:
                counts["scaled"] += 1
                f.write("%d\t%s\t%s\t%.3f\t%.3f\t%.4f\n" % (row["display"], row["old_path"], plan.mapper.name_of(row["file"]),
                                                             row["old_size"], row["new_size"], factor))
    print("sizes:", dict(counts))


Plan.write_sizes = _write_sizes


def held_files():
    import glob
    from retail_items import held_names
    return held_names([p for p in glob.glob(os.path.join(paths.GAME_DATA, "Atherion", "*.MPQ"))
                       if not os.path.basename(p).lower().startswith("retail-creatures")])


def plan_files(plan):
    """the closure of the rows; returns (closure, failed, roots, kits)"""
    roots, kits = plan.roots()
    closure = retail_files.Closure()
    for fdid, ext in sorted(roots.items()):
        closure.add(fdid, ext)
    failed = closure.fetch()
    return closure, failed, roots, kits


def files_command():
    plan = Plan()
    closure, failed, roots, kits = plan_files(plan)
    held = held_files()
    sizes = Counter()
    counts = Counter()
    missing = {}
    for fdid, ext in closure.files.items():
        name = retail_files.name(fdid, ext).lower()
        src = retail_files.source(fdid, ext)
        if name in held:
            counts["held " + ext] += 1
            continue
        if not src:
            missing[fdid] = ext
            continue
        counts[ext] += 1
        sizes[ext] += os.path.getsize(src)
    os.makedirs(paths.WORK, exist_ok=True)
    with open(WORK_JSON, "w", encoding="utf-8") as f:
        json.dump({"files": {str(k): v for k, v in closure.files.items()}, "failed": {str(k): str(v) for k, v in failed.items()},
                   "roots": len(roots), "kits": len(kits)}, f)
    print("roots %d, closure %d, failed %d, not cached %d" % (len(roots), len(closure.files), len(failed), len(missing)))
    print(counts)
    print({k: "%.1f MiB" % (v / 1048576.0) for k, v in sizes.items()}, "total %.2f GiB" % (sum(sizes.values()) / 1073741824.0))
    print(list(failed.items())[:20])


# ---- the archives -------------------------------------------------------------------------------------------------

def write_tables(plan, archive, more=()):
    """the tables, and with them the skins and files (`more`) their rows name that no other archive of the client holds: Blizzard's bytes, at FileData\\<id>.blp"""
    import glob
    import storm
    files = [(APPENDIX + name, data) for name, data in plan.tables().items()]
    wanted = {f for spare in plan.spare_skins.values() for f in spare.values() if f} | plan.appendix_skins | set(more)
    held = set()
    for p in glob.glob(os.path.join(paths.GAME_DATA, "Atherion", "*.MPQ")):
        if not os.path.basename(p).lower().startswith("retail-creatures-tables"):
            with storm.Archive(p) as a:
                held.update(n.lower().replace("/", "\\") for n in a.names("FileData*"))
    missing = sorted(f for f in wanted if ("filedata\\%d.blp" % f) not in held)
    if missing:
        failed = retail_cdn.fetch(missing)
        print("files for the tables' pack: %d, the CDN could not give %s" % (len(missing), failed))
        for f in missing:
            if f not in failed:
                with open(retail_cdn.path(f), "rb") as handle:
                    files.append(("FileData\\%d.blp" % f, handle.read()))
    storm.write_archive(archive, files)
    write_map(plan.rows, plan.mapper)
    print("%s: %d tables" % (archive, len(files)))


PACK_LIMIT = 3_800_000_000  # the pipeline's own limit of a part (retail_items.py, retail_mounts.py)


def pack_command(stem):
    from retail_items import write_part
    plan = Plan()
    closure, failed, _, _ = plan_files(plan)
    held = held_files()
    part, batch, size = 1, [], 0
    packed = 0
    for fdid, ext in sorted(closure.files.items()):
        if retail_files.name(fdid, ext).lower() in held:
            continue
        src = retail_files.source(fdid, ext)
        if not src:
            continue
        length = os.path.getsize(src)
        if batch and size + length > PACK_LIMIT:
            write_part(stem, part, batch)
            part, batch, size = part + 1, [], 0
        batch.append((fdid, ext, src))
        size += length
        packed += 1
    if batch:
        write_part(stem, part, batch)
    print("%d files in %d parts, %d the CDN could not give" % (packed, part, len(failed)))


# ---- a retail model's own numbers ---------------------------------------------------------------------------------

def read_model(fdid):
    """what a model file holds, with its skeleton chain and first skin: sequences, attachments, events, bones, vertices, batches"""
    path = retail_cdn.path(fdid)
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        data = f.read()
    out = {"sequences": set(), "attachments": set(), "events": set(), "bones": 0, "vertices": 0, "skins": [], "lods": 0,
           "triangles": 0, "batches": 0, "sections": 0, "palette": 0, "particles": 0, "ribbons": 0, "anims": 0, "textures": 0, "size": len(data)}
    if data[:4] != b"MD21":
        out["format"] = data[:4].decode("latin-1")
        return out
    chunks = dict(retail_files.chunks(data))
    md = chunks["MD21"]
    u = lambda at: struct.unpack_from("<2I", md, at)
    n_seq, o_seq = u(0x1C)
    for i in range(n_seq):
        out["sequences"].add(struct.unpack_from("<H", md, o_seq + i * 0x40)[0])
    out["bones"], _ = u(0x2C)
    out["vertices"], _ = u(0x3C)
    n_att, o_att = u(0xF0)
    for i in range(n_att):
        out["attachments"].add(struct.unpack_from("<I", md, o_att + i * 40)[0])
    n_evt, o_evt = u(0x100)
    for i in range(n_evt):
        out["events"].add(md[o_evt + i * 36:o_evt + i * 36 + 4].decode("latin-1"))
    out["particles"], _ = u(0x128)
    out["ribbons"], _ = u(0x120)
    out["textures"], _ = u(0x50)
    if "SFID" in chunks:
        out["skins"] = retail_files.ids(chunks["SFID"])
    out["lods"] = struct.unpack_from("<I", md, 0x44)[0]
    if "AFID" in chunks:
        out["anims"] = len(chunks["AFID"]) // 8
    skeleton = retail_files.ids(chunks["SKID"])[0] if "SKID" in chunks else 0
    seen = set()
    while skeleton and skeleton not in seen:
        seen.add(skeleton)
        p = retail_cdn.path(skeleton)
        if not os.path.exists(p):
            break
        with open(p, "rb") as f:
            sk = dict(retail_files.chunks(f.read()))
        if "SKS1" in sk:
            s = sk["SKS1"]
            n, o = struct.unpack_from("<2I", s, 8)
            for i in range(n):
                out["sequences"].add(struct.unpack_from("<H", s, o + i * 0x40)[0])
        if "SKA1" in sk:
            s = sk["SKA1"]
            n, o = struct.unpack_from("<2I", s, 0)
            for i in range(n):
                out["attachments"].add(struct.unpack_from("<I", s, o + i * 40)[0])
        if "SKB1" in sk:
            s = sk["SKB1"]
            n, _ = struct.unpack_from("<2I", s, 0)
            out["bones"] = max(out["bones"], n)
        skeleton = struct.unpack_from("<I", sk["SKPD"], 8)[0] if "SKPD" in sk else 0
    if out["skins"]:
        p = retail_cdn.path(out["skins"][0])
        if os.path.exists(p):
            with open(p, "rb") as f:
                s = f.read()
            nv, _ = struct.unpack_from("<2I", s, 4)
            ni, _ = struct.unpack_from("<2I", s, 12)
            nsub, osub = struct.unpack_from("<2I", s, 28)
            nb, _ = struct.unpack_from("<2I", s, 36)
            out["triangles"], out["batches"], out["sections"] = ni // 3, nb, nsub
            for i in range(nsub):
                out["palette"] = max(out["palette"], struct.unpack_from("<H", s, osub + i * 48 + 18)[0])
    return out


def read_old_model(chain, path):
    """3.3.5's model of a path, the numbers read_model reads, from the client's own archives below Atherion's"""
    data = chain(path.replace("/", "\\").replace(".mdx", ".m2"))
    if not data or data[:4] != b"MD20":
        return None
    u = lambda at: struct.unpack_from("<2I", data, at)
    out = {"bones": u(0x2C)[0], "vertices": u(0x3C)[0], "particles": u(0x128)[0]}
    s = chain(path.replace("/", "\\").replace(".mdx", "00.skin"))
    if s:
        out["triangles"] = struct.unpack_from("<I", s, 12)[0] // 3
        out["batches"] = struct.unpack_from("<I", s, 36)[0]
        out["sections"] = struct.unpack_from("<I", s, 28)[0]
    return out


# Stock paths a model's data reaches: what each one wants of the file (Unit_C.cpp, CharacterComponent.cpp, Vehicle code)
STATES = {"stand": 0, "death": 1, "spell": 2, "stop": 3, "walk": 4, "run": 5, "dead": 6, "combat wound": 9, "combat critical": 10,
          "attack unarmed": 16, "attack 1h": 17, "attack 2h": 18, "ready unarmed": 25, "ready 1h": 26, "spell precast directed": 51,
          "spell cast directed": 53, "spell cast omni": 54, "battle roar": 55, "swim idle": 41, "swim": 42, "jump start": 37, "jump": 38, "jump end": 39,
          "fall": 40, "mount": 91, "sit ground": 96, "sleep": 100, "kneel": 115, "fly stand": 158, "fly run": 561}
ATTACH_USED = {"hand right": 1, "hand left": 2, "elbow r": 3, "shield": 0, "foot r": 4, "shoulder r": 5, "shoulder l": 6, "head": 11, "chest": 16, "ground": 17, "spell l": 25,
               "spell r": 26, "mount main": 18}


def stock_events():
    """the events CGUnit_C::HandleAnimEvent (Unit_C.cpp) has a case for, read from its source"""
    path = os.path.join(os.path.dirname(paths.ROOT), "client", "WoW", "Source", "Object", "ObjectClient", "Unit_C.cpp")
    text = open(path, encoding="utf-8", errors="replace").read()
    start = text.index("void CGUnit_C::HandleAnimEvent")
    body = text[start:text.index(chr(10) + "}" + chr(10), start)]
    return {struct.pack("<I", int(c, 16)).decode("latin-1") for c in re.findall(r"case 0x([0-9A-F]{8}):", body)}


def read_old_attachments(chain, path):
    data = chain(path.replace("/", "\\").replace(".mdx", ".m2"))
    if not data or data[:4] != b"MD20":
        return None
    n, o = struct.unpack_from("<2I", data, 0xF0)
    return {struct.unpack_from("<I", data, o + i * 40)[0] for i in range(n)}


def compat_command():
    plan = Plan()
    mapper = plan.mapper
    fallback = {r["ID"]: r["Fallback"] for r in plan.t["AnimationData"]}
    files = sorted({r["file"] for r in plan.rows if r["file"]})
    numbers = {}
    for f in files:
        n = read_model(f)
        if n:
            numbers[f] = n

    def reachable(model, anim):
        seen = set()
        while anim not in model["sequences"]:
            if anim in seen or anim == 0:
                return False
            seen.add(anim)
            anim = fallback.get(anim, 0)
        return True

    no_stand, missing_anims, missing_attach = [], Counter(), Counter()
    formats = Counter()
    events = Counter()
    for f, n in numbers.items():
        formats[n.get("format", "MD21")] += 1
        if n.get("format"):
            continue
        if not reachable(n, 0):
            no_stand.append(f)
        for state, anim in STATES.items():
            if not reachable(n, anim):
                missing_anims[state] += 1
        for point, a in ATTACH_USED.items():
            if a not in n["attachments"]:
                missing_attach[point] += 1
        events.update(n["events"])
    # vehicles: the realm's creatures with a vehicle id, the seats' attachment points on the model the display now names
    import world_sql
    vehicles = {r["entry"]: r.get("VehicleId", 0) for r in world_sql.rows("creature_template", key="entry") if r.get("VehicleId")}
    vehicle_table = game_table("Vehicle")
    vidx = vehicle_table.index()
    seats = game_table("VehicleSeat")
    sidx = seats.index()
    by_display = {r["display"]: r for r in plan.rows}
    vehicle_lacks = []
    vehicle_ok = 0
    models = world_sql.rows("creature_template_model")
    displays_of = defaultdict(list)
    for r in models:
        displays_of[r["CreatureID"]].append(r["CreatureDisplayID"])
    for entry, vid in sorted(vehicles.items()):
        if vid not in vidx:
            continue
        i = vidx[vid]
        points = []
        for k in range(8):
            seat = vehicle_table.u32(i, 6 + k)
            if seat and seat in sidx:
                points.append(seats.i32(sidx[seat], 2))
        for d in displays_of.get(entry, []):
            row = by_display.get(d)
            n = numbers.get(row["file"]) if row else None
            if not n:
                continue
            lacks = [p for p in points if p >= 0 and p not in n["attachments"]]
            old = plan.sizes.old_attachments(row["old_path"]) or set()
            lost = [p for p in lacks if p in old]
            if lost:
                vehicle_lacks.append((entry, vid, d, row["file"], mapper.name_of(row["file"]), lost))
            else:
                vehicle_ok += 1
    print("models", len(numbers), "formats", formats, "no stand", no_stand[:20])
    print("state unreachable by fallback (models):", missing_anims.most_common())
    print("attachment absent (models):", missing_attach.most_common())
    print("events:", events.most_common(60))
    stock = stock_events()
    print("events HandleAnimEvent passes over (default: return):", {k: v for k, v in events.items() if k not in stock and k.startswith("$")})
    print("vehicle displays ok (every seat's point the old file held is in the new)", vehicle_ok, "losing one", len(vehicle_lacks), vehicle_lacks[:30])
    print("max bones", max(n["bones"] for n in numbers.values()), "max vertices", max(n["vertices"] for n in numbers.values()),
          "models over 256 bones", sum(1 for n in numbers.values() if n["bones"] > 256),
          "largest section palette", max(n["palette"] for n in numbers.values()))
    with open(WORK_JSON + ".compat", "w", encoding="utf-8") as f:
        json.dump({"missing_anims": missing_anims, "missing_attach": missing_attach, "events": events, "vehicle_lacks": vehicle_lacks,
                   "vehicle_ok": vehicle_ok, "no_stand": no_stand, "formats": formats}, f)


# ---- what a city costs --------------------------------------------------------------------------------------------

CITIES = {"Stormwind": (0, -8833.0, 622.0, 400.0), "Orgrimmar": (1, 1600.0, -4400.0, 450.0), "Dalaran": (571, 5800.0, 640.0, 300.0),
          "Ironforge": (0, -4900.0, -950.0, 300.0), "Undercity": (0, 1600.0, 240.0, 250.0), "Thunder Bluff": (1, -1280.0, 120.0, 300.0),
          "Darnassus": (1, 9900.0, 2300.0, 350.0), "Silvermoon": (530, 9700.0, -7300.0, 300.0), "The Exodar": (530, -3950.0, -11700.0, 300.0)}


def cost_command():
    import world_sql
    from retail_items import client_archives
    plan = Plan()
    mapper = plan.mapper
    by_display = {r["display"]: r for r in plan.rows}
    entry_display = defaultdict(list)
    for r in world_sql.rows("creature_template_model"):
        entry_display[r["CreatureID"]].append(r["CreatureDisplayID"])
    numbers, old_numbers = {}, {}
    base = [a for a in client_archives() if "atherion" not in a.path.lower()]

    def chain(name):
        for a in base:
            d = a.read(name)
            if d is not None:
                return d
        return None

    spawns = world_sql.rows("creature")
    print("spawns", len(spawns))
    lines = []
    for city, (m, x, y, radius) in CITIES.items():
        counts = Counter()
        for s in spawns:
            if s.get("map") == m and (s["position_x"] - x) ** 2 + (s["position_y"] - y) ** 2 < radius * radius:
                for d in entry_display.get(s["id1"], [])[:1]:
                    counts[d] += 1
        total_new, total_old = Counter(), Counter()
        unique_new, unique_old = set(), set()
        for d, c in counts.items():
            row = by_display.get(d)
            if not row:
                continue
            f = row["file"]
            if f not in numbers:
                numbers[f] = read_model(f) or {}
            n = numbers[f]
            p = row["old_path"]
            if p not in old_numbers:
                old_numbers[p] = read_old_model(chain, p) or {}
            o = old_numbers[p]
            e = plan.extra_of(row)
            extra = 0
            for key in ("vertices", "triangles", "bones", "batches", "particles"):
                total_new[key] += n.get(key, 0) * c
                total_old[key] += o.get(key, 0) * c
            total_new["units"] += c
            unique_new.add(f)
            unique_old.add(p)
        lines.append("%s: %d units, %d displays; retail vertices %d triangles %d bones %d batches %d, models %d; 3.3.5 vertices %d triangles %d bones %d batches %d, models %d" % (
            city, total_new["units"], len(counts), total_new["vertices"], total_new["triangles"], total_new["bones"], total_new["batches"], len(unique_new),
            total_old["vertices"], total_old["triangles"], total_old["bones"], total_old["batches"], len(unique_old)))
        print(lines[-1])
    with open(WORK_JSON + ".cost", "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


# ---- every display, every dependency ------------------------------------------------------------------------------

def check_command():
    import glob
    import storm
    from dbc import Dbc
    plan = Plan()
    mapper = plan.mapper
    held = {}
    atherion = glob.glob(os.path.join(paths.GAME_DATA, "Atherion", "*.MPQ"))
    for p in atherion:
        with storm.Archive(p) as a:
            for n in a.names():
                held.setdefault(n.lower().replace("/", "\\"), os.path.basename(p))
    tables = {}

    def table(name):
        if name not in tables:
            data = None
            for p in sorted(atherion, key=lambda x: x.lower(), reverse=True):
                with storm.Archive(p) as a:
                    data = a.read(APPENDIX + name)
                if data is not None:
                    break
            tables[name] = Dbc(data) if data is not None else None
        return tables[name]

    merged_displays = table("CreatureDisplayInfo.3.dbc")
    merged_models = table("CreatureModelData.3.dbc")
    report = Counter()
    problems = defaultdict(list)
    closure_cache = {}
    if not merged_displays or not merged_models:
        print("tables are not deployed")
        return
    model_by_id = {merged_models.u32(i, 0): i for i in range(merged_models.count)}
    display_by_id = {merged_displays.u32(i, 0): i for i in range(merged_displays.count)}
    for i in range(merged_models.count):
        name = merged_models.str(i, 2)
        if not name.lower().startswith("filedata\\"):
            problems["model row names an old path"].append((merged_models.u32(i, 0), name))
    for row in plan.rows:
        d = row["display"]
        report["displays"] += 1
        if d not in display_by_id:
            problems["display has no row"].append(d)
            continue
        i = display_by_id[d]
        m = merged_displays.u32(i, 1)
        if m not in model_by_id:
            problems["display names no model row"].append((d, m))
            continue
        name = merged_models.str(model_by_id[m], 2).lower()
        if name not in held:
            problems["model not in any archive"].append((d, name))
        for k in range(3):
            text = merged_displays.str(i, 6 + k) if merged_displays.u32(i, 6 + k) else ""
            if text and ("filedata\\%s.blp" % text.lower()) not in held:
                problems["skin not in any archive"].append((d, text))
        extra = plan.extra_of(row)
        if extra:
            report["bodies"] += 1
            roots = {}
            plan.bodies.extra_files(extra, roots)
            for fdid, ext in roots.items():
                if retail_files.name(fdid, ext).lower() not in held:
                    problems["body file not in any archive"].append((d, fdid, ext))
    # every file a model reaches
    files = {}
    for row in plan.rows:
        files[row["file"]] = "m2"
    closure = retail_files.Closure()
    for f, ext in files.items():
        closure.add(f, ext)
    closure.fetch()
    for fdid, ext in closure.files.items():
        report["files of models"] += 1
        if retail_files.name(fdid, ext).lower() not in held:
            problems["model dependency not in any archive"].append((fdid, ext))
    print(report)
    for k, v in problems.items():
        print(k, len(v), v[:25])
    with open(WORK_JSON + ".check", "w", encoding="utf-8") as f:
        json.dump({"report": report, "problems": {k: v[:2000] for k, v in problems.items()}, "counts": {k: len(v) for k, v in problems.items()}}, f)
    print("problems:", sum(len(v) for v in problems.values()))


# ---- what the realm names -----------------------------------------------------------------------------------------

def realm_displays():
    """every display id the realm's tables and scripts can send, with where it was named"""
    import glob
    import world_sql
    named = defaultdict(set)
    for r in world_sql.rows("creature_template_model"):
        named[r["CreatureDisplayID"]].add("creature_template_model")
    for r in world_sql.rows("creature_model_info"):
        if r.get("DisplayID"):
            named[r["DisplayID"]].add("creature_model_info")
        if r.get("DisplayID_Other_Gender"):
            named[r["DisplayID_Other_Gender"]].add("creature_model_info other gender")
    for table, column in (("creature_addon", "mount"), ("creature_template_addon", "mount"), ("creature", "modelid")):
        for r in world_sql.rows(table):
            if r.get(column):
                named[r[column]].add(table)
    for r in world_sql.rows("smart_scripts"):
        if r.get("action_type") in (3, 43) and r.get("action_param2"):  # morph / mount to model
            named[r["action_param2"]].add("smart_scripts")
    races = game_table("ChrRaces")
    for i in range(races.count):
        named[races.u32(i, 4)].add("ChrRaces")
        named[races.u32(i, 5)].add("ChrRaces")
    forms = game_table("SpellShapeshiftForm")
    for i in range(forms.count):
        for col in range(forms.record_size // 4):
            pass
    source = os.path.join(paths.CORE, "src", "server", "scripts")
    roots = [source, os.path.join(paths.CORE, "src", "server", "game")] + glob.glob(os.path.join(os.path.dirname(paths.ROOT), "server", "mod-*"))
    constant = re.compile(r"\b([A-Z][A-Z0-9_]*(?:MODEL|DISPLAY|MORPH|VISUAL_ID|TRANSFORM)[A-Z0-9_]*)\s*=\s*(\d+)")
    direct = re.compile(r"(?:SetDisplayId|SetNativeDisplayId|Mount|SetMountDisplayId)\s*\(\s*(\d+)")
    for root in roots:
        for folder, _, names in os.walk(root):
            for name in names:
                if name.endswith((".cpp", ".h")):
                    with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                        text = f.read()
                    for m in constant.finditer(text):
                        named[int(m.group(2))].add("script constant " + name)
                    for m in direct.finditer(text):
                        named[int(m.group(1))].add("script " + name)
    return named


def realm_command():
    from retail_items import client_archives
    plan = Plan()
    known = {r["display"] for r in plan.rows}
    for path in glob_atherion_tables("CreatureDisplayInfo"):
        known.update(path)
    named = realm_displays()
    absent = {d: sorted(w)[:3] for d, w in named.items() if d and d not in known}
    world = sum(1 for d, w in named.items() if any(not x.startswith("script") for x in w))
    print("named %d (%d by tables), in the client's table %d, absent %d" % (len(named), world, len(named) - len(absent), len(absent)))
    table_absent = {d: w for d, w in absent.items() if any(not x.startswith("script") for x in w)}
    print("absent, named by a table:", len(table_absent), sorted(table_absent.items())[:60])
    print("absent, only a script's constant:", len(absent) - len(table_absent), sorted(set(absent) - set(table_absent))[:60])
    classes = Counter()
    rows = {r["display"]: r for r in plan.rows}
    for d in named:
        if d in rows:
            classes[rows[d]["cls"]] += 1
    print("classes of what the realm names:", classes)
    with open(WORK_JSON + ".realm", "w", encoding="utf-8") as f:
        json.dump({"named": len(named), "absent": {str(k): v for k, v in absent.items()}, "classes": classes}, f)


def glob_atherion_tables(name):
    """the ids of a table's appendices 1 and 2 (the mounts', the transforms'): their rows are retail's already"""
    import glob
    import storm
    from dbc import Dbc
    out = []
    for p in glob.glob(os.path.join(paths.GAME_DATA, "Atherion", "*.MPQ")):
        if os.path.basename(p).lower().startswith("retail-creatures"):
            continue
        with storm.Archive(p) as a:
            for suffix in (".dbc", ".2.dbc"):
                data = a.read(APPENDIX + name + suffix)
                if data is not None:
                    out.append(set(Dbc(data).ids()))
    return out


def main():
    args = sys.argv[1:]
    if args[:1] == ["tdb"] and len(args) == 2:
        tdb_extract(args[1])
    elif args[:1] == ["map"]:
        mapper = Mapper()
        rows = mapper.all_rows()
        write_map(rows, mapper)
        print(Counter(r["cls"] for r in rows))
    elif args[:1] == ["files"]:
        files_command()
    elif args[:1] == ["tables"] and len(args) >= 2:
        write_tables(Plan(), args[1], [int(a) for a in args[2:]])
    elif args[:1] == ["pack"] and len(args) == 2:
        pack_command(args[1])
    elif args[:1] == ["compat"]:
        compat_command()
    elif args[:1] == ["cost"]:
        cost_command()
    elif args[:1] == ["check"]:
        check_command()
    elif args[:1] == ["realm"]:
        realm_command()
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
