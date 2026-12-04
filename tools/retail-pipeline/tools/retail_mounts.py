"""Retail's mounts on the realm, natively: every mount retail's journal has that 3.3.5 has not got, ridden in the world
as the realm's own spell, creature and display, drawn from Blizzard's files.

  python tools/retail_mounts.py plan                       how many mounts, displays and files
  python tools/retail_mounts.py build                      ids through the ledger; the client's tables, the world's
                                                           SQL, the files' list
  python tools/retail_mounts.py pack <archive>             the client's tables and the mounts' icons into <archive>
  python tools/retail_mounts.py files <archive-stem> [--skip <glob> ...]
                                                           every file the displays draw (models, skins, animations,
                                                           skeletons), fetched and packed
  python tools/retail_mounts.py server                     the server's DBCs written (server/dbc; each old one kept
                                                           once as <name>.dbc.pre-mounts, the rows appended to it)

A mount (retail's Mount row with a display, whose SourceSpellID 3.3.5's Spell.dbc has not got) becomes:
  * a spell, a copy of 3.3.5's Brown Horse (458): effect 0 the mounted aura showing its creature, effect 1 the mounted
    speed aura, named, described and iconed as retail's spell (SpellIcon.dbc, Interface\\Icons\\<name>). The realm's
    scripts (mod-atherion-characters MountScripts.cpp, spell_atherion_mount / _flying_mount) set the speed by riding skill as 3.3.5's
    scaling mounts do (spell_gen_mount, the Celestial Steed: 0 / 60 / 100). A mount whose type flies (a capability of
    its MountTypeXCapability flagged Flying, 0x2) has effect 2 a dummy aura whose trigger spell is the realm's flight
    aura: the script casts it where and when 3.3.5 lets a scaling mount fly (decided on mounting, as spell_gen_mount
    decides), its amount 150 / 280 / 310 by riding skill and a 310 flyer known. Its visual is retail's own: SpellVisualID
    200000 + the visual retail plays for the source spell (SpellXSpellVisual, no condition, first by priority), the
    client building the engine's records of it (Retail/Visuals: precast, cast, aura kits, their models, sounds and
    AnimKits); every file those kits play is packed with the mount's, and those of the kits a display or mount names
    (CreatureDisplayInfo.MountPoofSpellVisualKitID / StateSpellVisualKitID, Mount.MountSpecialSpellVisualKitID);
  * the realm's flight aura (a copy of the Swift Blue Gryphon, 32242, its flight speed aura alone, hidden);
  * the game's own flying mounts (a 3.3.5 spell with the mounted aura, 78, and the mounted flight speed aura, 207 --
    the gryphons, drakes, nether rays ...) laid out the same, with retail's attribute words: retail summons a flying mount anywhere it may ride and
    flies it where flying is allowed, where 3.3.5 refuses the spell where it cannot fly. The spell keeps its own
    name, texts, icon, visual and creature; its effect 1 the mounted speed aura (32), its effect 2 the dummy aura
    triggering the realm's flight aura, its script spell_atherion_flying_mount (inferred: the layout is the realm's,
    the rule retail's -- MountTypeXCapability flies a flying mount only where flying is allowed);
  * a creature (creature_template as 3.3.5's mount creatures, creature_template_model, creature_model_info) of
    retail's first display without a condition (MountXDisplay), its model and skins retail's: CreatureDisplayInfo /
    CreatureModelData rows naming FileData\\<id>.m2 and its texture variations (<id>, read as FileData\\<id>.blp beside
    the model), its geosets (CreatureDisplayInfoGeosetData: group (index + 1) * 100, value) packed as 3.3.5 packs
    them (four bits a group, 100 to 800), its model data (flags, mount height, collision, geometry box, scales) retail's;
  * a SkillLineAbility row of the Mounts skill line (777): the companion list (and the journal) lists it.
What 3.3.5 has no table for stays out, each counted in the build's notes (all inferred): retail's sound kits (the
display's and model's sounds 0), its footprints, blood and foley ids (another table's ids), its particle colours, a
geoset beyond group 800 or above value 15, a fourth skin, a description using retail's variables (3.3.5's own wording
instead). A model flag 3.3.5 has not got (0x80 and above 0x800) is cleared: of the 1,300 models both have, 3.3.5's
flags are retail's with those bits cleared.

Ids come from pipeline/ledger/mounts.tsv (`spell:<mount>`, `flight`, `creature:<mount>`, `display:<retail display>`,
`model:<retail model>`, `icon:<FileDataID>`, `ability:<mount>`). A spell, display and model keep retail's id where
3.3.5 has none of it (the client then finds retail's own record of a display by its id: its fourth skin,
CCharacterComponent::s_retailMonsterSkins); otherwise, and for icons and abilities, the client's tables dense above
every id in use; creatures above 9100000 (the realm's world is not read; AzerothCore's own entries end far below).
"""
import json
import os
import shutil
import struct
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402
import retail_cdn  # noqa: E402
import retail_files  # noqa: E402
from dbc import Dbc, StringBlock, build  # noqa: E402
from retail_items import Ledger, game_table, listfile_names, sql_str  # noqa: E402

WORK_JSON = os.path.join(paths.WORK, "retail_mounts.json")
SQL = os.path.join(paths.OUT, "sql", "world_retail_mounts.sql")
SERVER_DBC = os.path.join(paths.SERVER, "dbc")
APPENDIX = "DBFilesClient\\Atherion\\"
CREATURE_FLOOR = 9100000
SKILL_MOUNTS = 777

# 3.3.5 Spell.dbc columns (each effect column three wide)
C_ID, C_ATTR, C_CAST_TIME = 0, 4, 28
C_AURA_INTERRUPT = 32
AURA_INTERRUPT_NOT_ABOVEWATER = 0x80
C_EFFECT, C_BASE, C_TARGET_A, C_AURA, C_MISC, C_MISC_B, C_TRIGGER = 71, 80, 86, 95, 110, 113, 116
C_VISUAL, C_ICON, C_ACTIVE_ICON, C_NAME, C_RANK, C_DESC, C_TOOLTIP = 131, 133, 134, 136, 153, 170, 187
SPELL_ATTR0_DO_NOT_DISPLAY = 0x80
CAST_TIME_INSTANT = 1
EFFECT_APPLY_AURA = 6
AURA_DUMMY, AURA_FLIGHT, AURA_MOUNTED, AURA_MOUNTED_SPEED = 4, 207, 78, 32
TEMPLATE_GROUND = 458        # Brown Horse: mounted aura (78) and mounted speed (32)
TEMPLATE_FLIGHT = 32242      # Swift Blue Gryphon: its mounted flight speed aura (207) is effect 1
CAPABILITY_FLYING = 0x2      # MountCapability.Flags
MODEL_FLAGS_335 = 0xF7F      # CreatureModelData.Flags bits 3.3.5 has (see above)


def mounts_to_port(t, spell_ids):
    """(mount row, its display, its model, its type flies) of every retail mount with a display 3.3.5 has not got"""
    displays = defaultdict(list)
    for r in t["MountXDisplay"]:
        displays[r["MountID"]].append(r)
    caps = {r["ID"]: r for r in t["MountCapability"]}
    flies = defaultdict(bool)
    for r in t["MountTypeXCapability"]:
        c = caps.get(r["MountCapabilityID"])
        if c and c["Flags"] & CAPABILITY_FLYING:
            flies[r["MountTypeID"]] = True
    out = []
    for m in sorted(t["Mount"], key=lambda r: r["ID"]):
        rows = sorted(displays.get(m["ID"], []), key=lambda r: (r["PlayerConditionID"] != 0, r["ID"]))
        if not rows or m["SourceSpellID"] in spell_ids:
            continue
        display = t["CreatureDisplayInfo"].get(rows[0]["CreatureDisplayInfoID"])
        model = t["CreatureModelData"].get(display["ModelID"]) if display else None
        if not model or not model["FileDataID"]:
            continue
        out.append((m, display, model, flies[m["MountTypeID"]]))
    return out


def server_spells():
    """3.3.5's Spell.dbc as the server had it before the mounts"""
    path = os.path.join(SERVER_DBC, "Spell.dbc")
    return Dbc.load(path + ".pre-mounts" if os.path.exists(path + ".pre-mounts") else path)


# A spell names retail's visual so (the client builds the engine's records of it at startup, Retail/Visuals)
RETAIL_VISUAL_BASE = 200000


class Visuals:
    """Retail's spell visuals of the mounts: a spell's visual, and every file its kits play (attached models, their
    textures, sounds), with the kits a display or a mount names directly (its poof, its state, its special)."""

    def __init__(self, t):
        from collections import defaultdict
        from retail_items import listfile_names
        self.t = t
        self.by_spell = defaultdict(list)
        for r in t["SpellXSpellVisual"]:
            self.by_spell[r["SpellID"]].append(r)
        self.events = defaultdict(list)
        for r in t["SpellVisualEvent"]:
            self.events[r["SpellVisualID"]].append(r)
        self.effects = defaultdict(list)
        for r in t["SpellVisualKitEffect"]:
            self.effects[r["ParentSpellVisualKitID"]].append(r)
        self.entries = defaultdict(list)
        for r in t["SoundKitEntry"]:
            self.entries[r["SoundKitID"]].append(r["FileDataID"])
        self.missiles = defaultdict(list)
        for r in t["SpellVisualMissile"]:
            self.missiles[r["SpellVisualMissileSetID"]].append(r)
        self.sound_names = listfile_names("sound/")
        self.conditional = 0
        self.effect_items = set()
        self._resource_models = self._resource_of = self._material_textures = self._item_rows = None

    def of_spell(self, spell):
        """the visual retail plays for `spell` with no condition met (its first by priority); conditional visuals
        (PlayerCondition / UnitCondition) are counted, not chosen"""
        rows = [r for r in self.by_spell.get(spell, []) if r["DifficultyID"] == 0]
        plain = [r for r in rows if not (r["CasterPlayerConditionID"] or r["ViewerPlayerConditionID"]
                                         or r["CasterUnitConditionID"] or r["ViewerUnitConditionID"])]
        self.conditional += len(rows) - len(plain)
        plain.sort(key=lambda r: (-r["Priority"], r["ID"]))
        return plain[0]["SpellVisualID"] if plain else 0

    def kit_files(self, kit, files):
        for e in self.effects.get(kit, []):
            if e["EffectType"] == 2:
                attach = self.t["SpellVisualKitModelAttach"].get(e["Effect"])
                name = attach and self.t["SpellVisualEffectName"].get(attach["SpellVisualEffectNameID"])
                self.name_files(name, files)
            elif e["EffectType"] == 5:
                self.sound_files(e["Effect"], files)
            elif e["EffectType"] == 13:
                beam = self.t["BeamEffect"].get(e["Effect"])
                if beam:
                    self.chain_files(beam["BeamID"], files)
            elif e["EffectType"] == 1:
                proc = self.t["SpellProceduralEffect"].get(e["Effect"])
                if proc and proc["Type"] == 26:
                    self.chain_files(int(proc["Value"][0]), files)
                elif proc and proc["Type"] == 27:
                    self.trail_files(int(proc["Value"][0]), files)
                elif proc and proc["Type"] == 9:
                    # 0x101a07c50 case 9: values are rows of SpellVisualKitAreaModel, each a model falling on the ground (0x101838240). docs/ledger/LR44.md
                    for value in proc["Value"][:2]:
                        row = self.t["SpellVisualKitAreaModel"].get(int(value))
                        if row and row["ModelFileDataID"]:
                            files[row["ModelFileDataID"]] = "m2"
            elif e["EffectType"] == 11:
                effect = self.t["DissolveEffect"].get(e["Effect"])
                blend = effect and self.t["TextureBlendSet"].get(effect["TextureBlendSetID"])
                for fdid in (blend["TextureFileDataID"] if blend else []):
                    if fdid:
                        files[fdid] = "blp"

    def trail_files(self, trail, files):
        """a weapon trail's textures, and its FileDataID when ModelFileData has it (retail's kind 11, 0x1019789B0). Any other value of that column is read by nothing: kind 14 draws its
        first texture, else 1089595, the white trail (0x1017AF1C0)"""
        row = self.t["WeaponTrail"].get(trail)
        if not row:
            return
        for fdid in row["TextureFileDataID"]:
            if fdid:
                files[fdid] = "blp"
        if row["FileDataID"] and self.resource_of().get(row["FileDataID"]) is not None:
            files[row["FileDataID"]] = "m2"
        elif not row["TextureFileDataID"][0]:
            files[1089595] = "blp"

    def chain_files(self, chain, files, seen=None):
        """a chain effect's textures (its three and its particles'), its sound and its layers' (SpellChainEffectID)"""
        seen = seen if seen is not None else set()
        row = self.t["SpellChainEffects"].get(chain)
        if not row or chain in seen:
            return
        seen.add(chain)
        for fdid in list(row["TextureFileDataID"]) + [row["TextureParticleFileDataID"]]:
            if fdid:
                files[fdid] = "blp"
        if row["SoundKitID"]:
            self.sound_files(row["SoundKitID"], files)
        for sub in row["SpellChainEffectID"]:
            if sub:
                self.chain_files(sub, files, seen)

    def name_files(self, name, files):
        if not name:
            return
        if name["ModelFileDataID"]:
            files[name["ModelFileDataID"]] = "m2"
            # Flags 0x10: its model is the caster's race's and sex's of the same resource (retail's 0x10005f690)
            if name["Flags"] & 0x10:
                for fdid in self.resource_models().get(self.resource_of().get(name["ModelFileDataID"]) or None, []):
                    files[fdid] = "m2"
        if name["TextureFileDataID"]:
            files[name["TextureFileDataID"]] = "blp"
        # Type 1 draws an item, type 2 a creature's display (retail's 0x1000796b0)
        if name["Type"] == 1:
            self.effect_items.add(name["GenericID"])
            self.item_display_files(self.item_display(name["GenericID"]), files)
        elif name["Type"] == 2:
            self.creature_display_files(name["GenericID"], files)

    def resource_models(self):
        if self._resource_models is None:
            self._resource_models = defaultdict(list)
            self._resource_of = {}
            for row in self.t["ModelFileData"]:
                self._resource_models[row["ModelResourcesID"]].append(row["FileDataID"])
                self._resource_of[row["FileDataID"]] = row["ModelResourcesID"]
        return self._resource_models

    def resource_of(self):
        self.resource_models()
        return self._resource_of

    def material_textures(self):
        if self._material_textures is None:
            self._material_textures = defaultdict(list)
            for row in self.t["TextureFileData"]:
                self._material_textures[row["MaterialResourcesID"]].append(row["FileDataID"])
        return self._material_textures

    def item_display(self, item):
        """an item's ItemDisplayInfo as it drops: retail's 0x1001152c0 (GenericID, modifier 0)"""
        if self._item_rows is None:
            self._item_rows = defaultdict(list)
            for row in self.t["ItemModifiedAppearance"]:
                self._item_rows[row["ItemID"]].append(row)
        rows = sorted(self._item_rows.get(item, []), key=lambda r: (r["ItemAppearanceModifierID"] != 0, r["OrderIndex"], r["ID"]))
        for row in rows:
            appearance = self.t["ItemAppearance"].get(row["ItemAppearanceID"])
            if appearance and appearance["ItemDisplayInfoID"]:
                return appearance["ItemDisplayInfoID"]
        return 0

    def item_display_files(self, display, files):
        row = self.t["ItemDisplayInfo"].get(display)
        if not row:
            return
        for resource in row["ModelResourcesID"]:
            # 0 is no model, as ItemDisplays.cpp reads it: ModelFileData's three rows of resource 0 (5569152, 5916032, 6022679) belong to no display
            for fdid in (self.resource_models().get(resource, []) if resource else []):
                files[fdid] = "m2"
        for material in row["ModelMaterialResourcesID"]:
            for fdid in self.material_textures().get(material, []):
                files[fdid] = "blp"

    def creature_display_files(self, display, files):
        row = self.t["CreatureDisplayInfo"].get(display)
        model = row and self.t["CreatureModelData"].get(row["ModelID"])
        if model and model["FileDataID"]:
            files[model["FileDataID"]] = "m2"
        for fdid in (row["TextureVariationFileDataID"] if row else []):
            if fdid:
                files[fdid] = "blp"

    def sound_files(self, sound_kit, files):
        for fdid in self.entries.get(sound_kit, []):
            path = self.sound_names.get(fdid, "")
            files[fdid] = os.path.splitext(path)[1][1:].lower() if path else "ogg"

    def visual_files(self, visual, files):
        for event in self.events.get(visual, []):
            self.kit_files(event["SpellVisualKitID"], files)
        row = self.t["SpellVisual"].get(visual)
        if row and row["AnimEventSoundID"]:
            self.sound_files(row["AnimEventSoundID"], files)
        if row and row["MissileTargetingKit"]:
            self.kit_files(row["MissileTargetingKit"], files)
        if row and row["SpellVisualMissileSetID"]:
            for missile in self.missiles.get(row["SpellVisualMissileSetID"], []):
                self.name_files(self.t["SpellVisualEffectName"].get(missile["SpellVisualEffectNameID"]), files)
                if missile["SoundEntriesID"]:
                    self.sound_files(missile["SoundEntriesID"], files)


def plan():
    from retail_db2 import Tables
    t = Tables()
    spells = server_spells()
    mounts = mounts_to_port(t, set(spells.ids()))
    visuals = Visuals(t)
    files = {}
    for m, display, model, _ in mounts:
        files[model["FileDataID"]] = "m2"
        for f in display["TextureVariationFileDataID"]:
            if f:
                files[f] = "blp"
        visual = visuals.of_spell(m["SourceSpellID"])
        if visual:
            visuals.visual_files(visual, files)
        for kit in (display["MountPoofSpellVisualKitID"], display["StateSpellVisualKitID"],
                    m["MountSpecialSpellVisualKitID"]):
            if kit:
                visuals.kit_files(kit, files)
    return t, spells, mounts, files, visuals


def put(row, col, value, fmt="<I"):
    struct.pack_into(fmt, row, col * 4, value)


def get(row, col):
    return struct.unpack_from("<I", row, col * 4)[0]


def strings_of(row, col, block, text):
    """the localized string column `col` (enUS) of `row` set to `text` in `block`, the other locales empty"""
    for k in range(16):
        put(row, col + k, block.add(text) if k == 0 else 0)


def clear_effect(row, k):
    for col in (C_EFFECT, C_AURA, C_BASE, C_MISC, C_MISC_B, C_TRIGGER, C_TARGET_A):
        put(row, col + k, 0)


def build_all():
    t, spells, mounts, files, visuals = plan()
    client_spells = game_table("Spell")
    client_icons = game_table("SpellIcon")
    client_displays = game_table("CreatureDisplayInfo")
    client_models = game_table("CreatureModelData")
    client_abilities = game_table("SkillLineAbility")
    ledger = Ledger("mounts")
    taken_spells = set(client_spells.ids()) | set(spells.ids())
    spell_floor = max(taken_spells)

    names = {r["ID"]: r["Name_lang"] for r in t["SpellName"]}
    texts = {r["ID"]: r for r in t["Spell"]}
    misc = {}
    for r in t["SpellMisc"]:
        if r["DifficultyID"] == 0:
            misc.setdefault(r["SpellID"], r)
    icon_names = listfile_names("interface/icons/")
    geosets = defaultdict(list)
    for r in t["CreatureDisplayInfoGeosetData"]:
        geosets[r["CreatureDisplayInfoID"]].append(r)

    idx = spells.index()
    ground = bytes(spells.row(idx[TEMPLATE_GROUND]))
    flight_template = bytes(spells.row(idx[TEMPLATE_FLIGHT]))
    sla_row = next(bytes(client_abilities.row(i)) for i in range(client_abilities.count)
                   if client_abilities.u32(i, 2) == TEMPLATE_GROUND)

    sblock, iblock, dblock, mblock = StringBlock(), StringBlock(), StringBlock(), StringBlock()
    spell_rows, icon_rows, display_rows, model_rows, ability_rows = [], [], [], [], []
    icons, models_done, displays_done = {}, {}, {}
    sql_creatures, sql_models, sql_info, sql_scripts, records = [], [], [], [], []
    noted = defaultdict(int)

    # the realm's flight aura: the gryphon's effect 1 (its flight speed) moved to effect 0, alone, hidden, instant
    flight_id = ledger.get("flight", spell_floor, taken_spells)
    row = bytearray(flight_template)
    put(row, C_ID, flight_id)
    put(row, C_ATTR, get(row, C_ATTR) | SPELL_ATTR0_DO_NOT_DISPLAY)
    put(row, C_CAST_TIME, CAST_TIME_INSTANT)
    # entering water must not take flight from a rider who keeps a retail mount: retail's SpellInterrupts of the mounts are 0 (the realm: core patch 17)
    put(row, C_AURA_INTERRUPT, get(row, C_AURA_INTERRUPT) & ~AURA_INTERRUPT_NOT_ABOVEWATER)
    for first in range(C_EFFECT, C_TRIGGER + 6, 3):
        put(row, first, get(row, first + 1))
    clear_effect(row, 1)
    clear_effect(row, 2)
    put(row, C_VISUAL, 0)
    strings_of(row, C_NAME, sblock, "Flight")
    for col in (C_RANK, C_DESC, C_TOOLTIP):
        strings_of(row, col, sblock, "")
    spell_rows.append(bytes(row))

    for m, display, model, mount_flies in mounts:
        mid = m["ID"]
        sid = ledger.get("spell:%d" % mid, spell_floor, taken_spells, prefer=m["SourceSpellID"] or None)
        creature = ledger.get("creature:%d" % mid, CREATURE_FLOOR, set())
        # the icon: retail's spell's, by its listfile name
        fdid = misc.get(m["SourceSpellID"], {}).get("SpellIconFileDataID", 0)
        icon_name = os.path.splitext(os.path.basename(icon_names.get(fdid, "")))[0] if fdid else ""
        icon_id = 0
        if icon_name:
            if fdid not in icons:
                icons[fdid] = (ledger.get("icon:%d" % fdid, max(client_icons.ids()), set(client_icons.ids())), icon_name)
                icon_rows.append(struct.pack("<2I", icons[fdid][0], iblock.add("Interface\\Icons\\" + icon_name)))
            icon_id = icons[fdid][0]
        else:
            noted["no icon retail's listfile names"] += 1
        # its model data (3.3.5's CreatureModelData, 28 columns)
        if model["ID"] not in models_done:
            model_id = ledger.get("model:%d" % model["ID"], max(client_models.ids()), set(client_models.ids()),
                                  prefer=model["ID"])
            models_done[model["ID"]] = model_id
            if model["SoundID"] or model["FootprintTextureID"] or model["BloodID"] or model["FoleyMaterialID"]:
                noted["model sounds, footprints, blood or foley (retail's ids)"] += 1
            model_rows.append(struct.pack(
                "<2iIifiifffiiiifff6f5f",
                model_id, model["Flags"] & MODEL_FLAGS_335, mblock.add("FileData\\%d.m2" % model["FileDataID"]),
                model["SizeClass"], model["ModelScale"] or 1.0, 0,
                0, model["FootprintTextureLength"], model["FootprintTextureWidth"], model["FootprintParticleScale"],
                0, 0, 0, 0,
                model["CollisionWidth"], model["CollisionHeight"], model["MountHeight"],
                *model["GeoBox"],
                model["WorldEffectScale"], model["AttachedEffectScale"], model["MissileCollisionRadius"],
                model["MissileCollisionPush"], model["MissileCollisionRaise"]))
        model_id = models_done[model["ID"]]
        # its display (3.3.5's CreatureDisplayInfo, 16 columns)
        if display["ID"] not in displays_done:
            display_id = ledger.get("display:%d" % display["ID"], max(client_displays.ids()), set(client_displays.ids()),
                                    prefer=display["ID"])
            displays_done[display["ID"]] = display_id
            packed = 0
            for g in geosets.get(display["ID"], []):
                if 0 <= g["GeosetIndex"] < 8 and 0 <= g["GeosetValue"] <= 15:
                    packed |= g["GeosetValue"] << (g["GeosetIndex"] * 4)
                else:
                    noted["geoset beyond 3.3.5's (group above 800 or value above 15)"] += 1
            skins = display["TextureVariationFileDataID"]
            if skins[3]:
                noted["fourth skin"] += 1
            if display["SoundID"] or display["NPCSoundID"] or display["ParticleColorID"]:
                noted["display sounds or particle colours (retail's ids)"] += 1
            display_rows.append(struct.pack(
                "<4ifi3Ii6i",
                display_id, model_id, 0, 0, display["CreatureModelScale"] or 1.0, display["CreatureModelAlpha"],
                *[dblock.add(str(f)) if f else 0 for f in skins[:3]], 0,
                display["SizeClass"], 0, 0, 0, packed, 0))
            sql_info.append("(%d,%s,1.5,2,0)" % (display_id, repr(round(max(model["CollisionWidth"], 0.31), 4))))
        display_id = displays_done[display["ID"]]
        # the spell
        name = names.get(m["SourceSpellID"]) or m["Name_lang"]
        description = texts.get(m["SourceSpellID"], {}).get("Description_lang", "")
        if not description or "$" in description:
            if description:
                noted["description with retail's variables (3.3.5's own wording)"] += 1
            description = "Summons and dismisses a rideable %s." % name
        row = bytearray(ground)
        put(row, C_ID, sid)
        put(row, C_MISC + 0, creature)
        # retail's own visual of the summon (its precast, cast and aura kits; the client plays them natively)
        visual = visuals.of_spell(m["SourceSpellID"])
        if visual:
            put(row, C_VISUAL, RETAIL_VISUAL_BASE + visual)
        else:
            noted["no retail visual (3.3.5's Brown Horse's)"] += 1
        put(row, C_ICON, icon_id)
        put(row, C_ACTIVE_ICON, 0)
        clear_effect(row, 2)
        if mount_flies:
            put(row, C_EFFECT + 2, EFFECT_APPLY_AURA)
            put(row, C_AURA + 2, AURA_DUMMY)
            put(row, C_TARGET_A + 2, get(row, C_TARGET_A + 1))
            put(row, C_TRIGGER + 2, flight_id)
        strings_of(row, C_NAME, sblock, name)
        strings_of(row, C_RANK, sblock, "")
        strings_of(row, C_DESC, sblock, description)
        strings_of(row, C_TOOLTIP, sblock, "Increases speed based on your Riding skill.")
        spell_rows.append(bytes(row))
        # the companion list's row
        arow = bytearray(sla_row)
        put(arow, 0, ledger.get("ability:%d" % mid, max(client_abilities.ids()), set(client_abilities.ids())))
        put(arow, 2, sid)
        ability_rows.append(bytes(arow))
        # the world
        sql_creatures.append("(%d,%s,1,1,35,1,1.14286,1,2048,1,140,2)" % (creature, sql_str(name[:100])))
        sql_models.append("(%d,0,%d,1,1)" % (creature, display_id))
        sql_scripts.append("(%d,'%s')" % (sid, "spell_atherion_flying_mount" if mount_flies else "spell_atherion_mount"))
        records.append({"mount": mid, "spell": sid, "retail_spell": m["SourceSpellID"], "creature": creature,
                        "display": display_id, "retail_display": display["ID"], "flies": mount_flies})
    sql_scripts.append("(%d,'spell_atherion_mount_flight')" % flight_id)

    # the game's own flying mounts, laid out as the realm's flying mounts (above)
    own_flyers = 0
    for i in range(spells.count):
        auras = [spells.u32(i, C_AURA + k) if spells.u32(i, C_EFFECT + k) == EFFECT_APPLY_AURA else 0 for k in range(3)]
        sid = spells.u32(i, C_ID)
        if AURA_MOUNTED not in auras or AURA_FLIGHT not in auras or sid == flight_id:
            continue
        row = bytearray(spells.row(i))
        mounted = auras.index(AURA_MOUNTED)
        target = get(row, C_TARGET_A + mounted)
        for k in range(3):
            if k != mounted:
                clear_effect(row, k)
        if mounted != 0:
            for col in (C_EFFECT, C_AURA, C_BASE, C_MISC, C_MISC_B, C_TRIGGER, C_TARGET_A):
                put(row, col, get(row, col + mounted))
            clear_effect(row, mounted)
        put(row, C_EFFECT + 1, EFFECT_APPLY_AURA)
        put(row, C_AURA + 1, AURA_MOUNTED_SPEED)
        put(row, C_TARGET_A + 1, target)
        put(row, C_EFFECT + 2, EFFECT_APPLY_AURA)
        put(row, C_AURA + 2, AURA_DUMMY)
        put(row, C_TARGET_A + 2, target)
        put(row, C_TRIGGER + 2, flight_id)
        # retail's attribute words of the same spell (3.3.5's AttributesEx4 0x4000000 kept it to Outland and
        # Northrend; retail's has it not)
        attributes = misc.get(sid, {}).get("Attributes")
        if attributes:
            from retail_spells import RETAIL_ONLY_BITS
            for k in range(8):
                put(row, C_ATTR + k, attributes[k] & 0xFFFFFFFF & ~RETAIL_ONLY_BITS[k])
        # its texts and their locales, into the appendix's string block
        for col in (C_NAME, C_RANK, C_DESC, C_TOOLTIP):
            for k in range(16):
                text = spells.str(i, col + k) if get(row, col + k) else ""
                put(row, col + k, sblock.add(text) if text else 0)
        spell_rows.append(bytes(row))
        sql_scripts.append("(%d,'spell_atherion_flying_mount')" % sid)
        own_flyers += 1
    noted["the game's own flying mounts laid out as the realm's"] = own_flyers

    out = {
        "tables": {
            "Spell": build(spells.record_size, spell_rows, sblock.bytes()).hex(),
            "SpellIcon": build(8, icon_rows, iblock.bytes()).hex(),
            "CreatureDisplayInfo": build(64, display_rows, dblock.bytes()).hex(),
            "CreatureModelData": build(112, model_rows, mblock.bytes()).hex(),
            "SkillLineAbility": build(client_abilities.record_size, ability_rows).hex(),
        },
        "icons": {name: fdid for fdid, (_, name) in icons.items()},
        "files": {str(k): v for k, v in sorted(files.items())},
        "mounts": records,
        "flight": flight_id,
        "noted": noted,
    }
    os.makedirs(paths.WORK, exist_ok=True)
    with open(WORK_JSON, "w", encoding="utf-8") as f:
        json.dump(out, f)

    os.makedirs(os.path.dirname(SQL), exist_ok=True)
    with open(SQL, "w", encoding="utf-8", newline="\n") as f:
        f.write("-- Retail's mounts on the realm (pipeline/tools/retail_mounts.py): their creatures and their spells' scripts.\n")
        f.write("SET NAMES utf8mb4;\nSTART TRANSACTION;\n")
        for start in range(0, len(sql_creatures), 1000):
            f.write("REPLACE INTO `creature_template` (`entry`,`name`,`minlevel`,`maxlevel`,`faction`,`speed_walk`,"
                    "`speed_run`,`unit_class`,`unit_flags2`,`type`,`movementId`,`flags_extra`) VALUES\n%s;\n"
                    % ",\n".join(sql_creatures[start:start + 1000]))
            f.write("REPLACE INTO `creature_template_model` (`CreatureID`,`Idx`,`CreatureDisplayID`,`DisplayScale`,"
                    "`Probability`) VALUES\n%s;\n" % ",\n".join(sql_models[start:start + 1000]))
        for start in range(0, len(sql_info), 1000):
            f.write("REPLACE INTO `creature_model_info` (`DisplayID`,`BoundingRadius`,`CombatReach`,`Gender`,"
                    "`DisplayID_Other_Gender`) VALUES\n%s;\n" % ",\n".join(sql_info[start:start + 1000]))
        f.write("DELETE FROM `spell_script_names` WHERE `ScriptName` IN ('spell_atherion_mount','spell_atherion_flying_mount',"
                "'spell_atherion_mount_flight');\n")
        for start in range(0, len(sql_scripts), 1000):
            f.write("REPLACE INTO `spell_script_names` (`spell_id`,`ScriptName`) VALUES\n%s;\n"
                    % ",\n".join(sql_scripts[start:start + 1000]))
        f.write("COMMIT;\n")
    ledger.save()
    noted["visuals with a condition (not chosen)"] = visuals.conditional
    print("%d mounts (%d fly), %d displays, %d models, %d icons, %d root files; flight aura %d; noted: %s" % (
        len(records), sum(1 for r in records if r["flies"]), len(display_rows), len(model_rows), len(icon_rows),
        len(files), flight_id, dict(noted)))


def load():
    with open(WORK_JSON, encoding="utf-8") as f:
        return json.load(f)


def pack(archive):
    import storm
    data = load()
    files = [(APPENDIX + name + ".dbc", bytes.fromhex(hexed)) for name, hexed in data["tables"].items()]
    missing = retail_cdn.fetch(list(data["icons"].values()))
    for name, fdid in sorted(data["icons"].items()):
        if fdid not in missing and os.path.exists(retail_cdn.path(fdid)):
            with open(retail_cdn.path(fdid), "rb") as f:
                files.append(("Interface\\Icons\\%s.blp" % name, f.read()))
    storm.write_archive(archive, files)
    print("%s: %d tables, %d icons" % (archive, len(data["tables"]), len(files) - len(data["tables"])))


# the string columns of each table the server's copies merge (their offsets move past the base's string block)
STRING_COLUMNS = {
    "Spell": [c + k for c in (C_NAME, C_RANK, C_DESC, C_TOOLTIP) for k in range(16)],
    "CreatureDisplayInfo": [6, 7, 8, 9],
    "CreatureModelData": [2],
    "SkillLineAbility": [],
    "SpellIcon": [1],
}


def server():
    """the server's DBCs: each base table (kept once as .pre-mounts) with the mounts' rows after its own"""
    data = load()
    for name in STRING_COLUMNS:
        path = os.path.join(SERVER_DBC, name + ".dbc")
        keep = path + ".pre-mounts"
        if not os.path.exists(keep):
            shutil.copyfile(path, keep)
        base = Dbc.load(keep)
        extra = Dbc(bytes.fromhex(data["tables"][name]))
        assert base.record_size == extra.record_size, name
        mine = set(extra.ids())
        rows = [base.row(i) for i in range(base.count) if base.u32(i, 0) not in mine]
        shift = len(base.strings)
        for i in range(extra.count):
            row = bytearray(extra.row(i))
            for col in STRING_COLUMNS[name]:
                if get(row, col):
                    put(row, col, get(row, col) + shift)
            rows.append(bytes(row))
        with open(path, "wb") as f:
            f.write(build(base.record_size, rows, base.strings + extra.strings))
        print("%s: %d + %d rows" % (path, len(rows) - extra.count, extra.count))


def pack_files(stem, skip=()):
    from retail_items import held_names, write_part
    data = load()
    held = held_names(skip)
    closure = retail_files.Closure()
    for fdid, ext in data["files"].items():
        closure.add(int(fdid), ext)
    failed = closure.fetch()
    if failed:
        print("  %d files the CDN could not give -- encrypted for keys nobody published, or none (first: %s)" % (
            len(failed), sorted(failed.items())[:3]))
    limit = 3_800_000_000
    part, batch, size = 1, [], 0
    for fdid, ext in sorted(closure.files.items()):
        if retail_files.name(fdid, ext).lower() in held:
            continue
        src = retail_files.source(fdid, ext)
        if not src:
            continue
        length = os.path.getsize(src)
        if batch and size + length > limit:
            write_part(stem, part, batch)
            part, batch, size = part + 1, [], 0
        batch.append((fdid, ext, src))
        size += length
    if batch:
        write_part(stem, part, batch)


def main():
    args = sys.argv[1:]
    if args[:1] == ["plan"]:
        _, _, mounts, files, visuals = plan()
        print("%d mounts to port (%d fly), %d root files" % (len(mounts), sum(1 for m in mounts if m[3]), len(files)))
    elif args[:1] == ["build"]:
        build_all()
    elif args[:1] == ["pack"] and len(args) >= 2:
        pack(args[1])
    elif args[:1] == ["files"] and len(args) >= 2:
        pack_files(args[1], args[args.index("--skip") + 1:] if "--skip" in args else [])
    elif args[:1] == ["server"]:
        server()
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
