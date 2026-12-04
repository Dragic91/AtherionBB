"""Generate the client's retail table records: client/WoW/Source/DB/Retail/Records.{h,cpp} and Tables.inc.

  python tools/retail_db2_records.py            (rewrites the three files; run again when the pinned build changes)

Each table the client reads becomes a record class, `Retail::<Table>Rec`, with one member per WoWDBDefs column in
layout order, typed as the build stores it (int8..int64, float, strings as `const char*`), and the metadata the
WDC5 decoder (client/WoW/Source/DB/Retail/Db2Format.cpp) fills it by: the file's FileDataID, its layout hash and,
per field, where it lives in the record and how it is stored. Layouts come from the same pinned WoWDBDefs as
retail_db2.py, so the client and the pipeline read every table alike; retail_db2_cpp_check.py proves the client's
decoder against wago.tools.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import retail_db2  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.environ.get("ATHERION_CLIENT_DB", "E:/Bronzebeard/wt/coa64-retail/WoW/Source/DB/Retail")

# The tables the client reads: every table retail's character creator, customization and character renderer read.
TABLES = [
    # races and their bodies
    # the name generator of every race (0x10174f510)
    "NameGen",
    "ChrRaces", "ChrRaceXChrModel", "ChrModel", "ChrRaceRacialAbility", "ChrRacesCreateScreenIcon", "CharBaseInfo",
    "ChrClassUIChrModelInfo", "ChrCreateClassAnimTarget", "ChrCreateClassAnimTargetInfo", "ChrSelectBackgroundCDI",
    "CreatureDisplayInfo", "CreatureModelData", "ModelFileData", "TextureFileData",
    # an NPC drawn as a body: the items it wears, by its CreatureDisplayInfoExtra (NpcModelID) and slot
    "NPCModelItemSlotDisplayInfo",
    # an item's name and quality as retail's client knows them before the realm answers (the Toy Box, the wardrobe)
    "ItemSparse",
    # an item's use spells (a toy's, cast before the realm describes its item)
    "ItemXItemEffect", "ItemEffect",
    # a creature drawn as a body of the customization system (retail's customizable mounts: a race of their own, the
    # display's choices)
    "CreatureDisplayInfoExtra", "CreatureDisplayInfoOption",
    # retail's animations: their fallback chains past 3.3.5's 506 ids (a mount's flight and swim clips, skyriding's)
    "AnimationData",
    # retail's spell visuals, played natively for the spells whose ids are retail's (a mount's summon, skyriding's
    # glide events): visuals, their events and kits, the kits' effects (attached models, animations, sounds)
    "SpellXSpellVisual", "SpellVisual", "SpellVisualEvent", "SpellVisualKit", "SpellVisualKitEffect",
    "SpellVisualKitModelAttach", "SpellVisualEffectName", "SpellVisualAnim", "AnimKit", "AnimKitSegment",
    "SoundKit", "SoundKitEntry",
    # the rest of retail's visual runtime: the AnimKit system (configs, bone sets, priorities, replacements), the
    # sound engine's advanced parameters and mixing, missiles and their motion, positioners, every kit effect type
    # (procedural, camera, shadowy, dissolve, edge glow, gradient, emission, beam, outline, clone, barrage, rope,
    # screen and colour effects, area models), clutter limits, conditions
    "AnimKitConfig", "AnimKitConfigBoneSet", "AnimKitBoneSet", "AnimKitBoneSetAlias", "AnimKitPriority",
    "AnimKitReplacement", "AnimReplacement", "AnimReplacementSet",
    "SoundKitAdvanced", "SoundMixGroup", "SoundBus", "SoundBusOverride", "SoundEnvelope", "SoundParameter",
    "SoundOverride",
    "SpellVisualMissile", "SpellMissileMotion", "SpellChainEffects", "Positioner", "PositionerState",
    "PositionerStateEntry", "TransformMatrix", "Curve", "CurvePoint",
    "SpellProceduralEffect", "CameraEffect", "CameraEffectEntry", "ShadowyEffect", "DissolveEffect", "EdgeGlowEffect",
    "GradientEffect", "SpellEffectEmission", "BeamEffect", "OutlineEffect", "CloneEffect", "BarrageEffect", "RopeEffect",
    "SpellVisualScreenEffect", "SpellVisualColorEffect", "SpellVisualKitAreaModel", "ScreenEffect", "ScreenEffectType",
    "SpellClutterAreaEffectCounts", "SpellClutterFrameRates", "SpellClutterImpactModelCounts",
    "SpellClutterKitDistances", "SpellClutterMissileDist", "SpellClutterWeaponTrailDist",
    "PlayerCondition", "UnitCondition",
    # a unit's voice and body sounds (kit effect type 10 plays one: a Battle Shout's shout)
    "CreatureSoundData", "CreatureSoundFidget",
    # the effects a unit shows for the game's own events (a level gained, a mount's poof, a reputation ...)
    "SpellSpecialUnitEffect",
    # customization
    "ChrCustomization", "ChrCustomizationCategory", "ChrCustomizationOption", "ChrCustomizationChoice",
    "ChrCustomizationElement", "ChrCustomizationGeoset", "ChrCustomizationSkinnedModel", "ChrCustomizationMaterial",
    "ChrCustomizationBoneSet", "ChrCustomizationCondModel", "ChrCustomizationDisplayInfo", "ChrCustomizationVoice",
    "ChrCustomizationReq", "ChrCustomizationReqChoice", "ChrCustomizationVisReq", "ChrCustomizationConversion",
    "ChrCustClientChoiceConversion", "ChrCustItemGeoModify", "ChrCustGeoComponentLink",
    # (ChrModelAltVariant, -Choice, -Option arrive with 12.1.7: added when the pinned build reaches it.)
    # the body's textures
    "ChrModelMaterial", "ChrModelTextureLayer", "CharComponentTextureLayouts",
    "CharComponentTextureSections", "CharBaseSection",
    # the interface: texture atlases and model scenes (retail's glue and frame code draw with them)
    "UiTextureAtlas", "UiTextureAtlasMember", "UiTextureAtlasElement", "UiTextureAtlasElementSliceData", "UiTextureKit",
    "UiModelScene", "UiModelSceneActor", "UiModelSceneActorDisplay", "UiModelSceneCamera", "UiCamera", "UiCameraType",
    # the interface's strings and colours (retail fills its global environment from them) and the classes' display
    "GlobalStrings", "GlobalColor", "ChrClasses", "ChrSpecialization", "UiScriptedAnimationEffect",
    # the transmogrifier's outfit slots (retail's C_TransmogOutfitInfo)
    "TransmogOutfitSlotInfo", "TransmogOutfitSlotOption",
    # an effect's item model: its display's particle colours and item visual (0x1000795d0)
    "ParticleColor", "ItemVisuals",
    # a kit's weapon trail (procedural 27), and a dissolve's textures
    "WeaponTrail", "WeaponTrailParam", "TextureBlendSet",
    # the cameras retail frames an appearance with, by race, sex and item type, and by weapon
    "UiCamFbackTransmogChrRace", "UiCamFbackTransmogWeapon",
    # the collections journal: retail's mounts, battle pets, toys and heirlooms (their text, types and displays)
    "Mount", "MountXDisplay", "BattlePetSpecies", "Toy", "Heirloom",
    # retail's item displays, as its character renderer dresses a body: section textures, models and their textures
    # by race and sex, a helm's hidden geosets
    "ItemDisplayInfo", "ItemDisplayInfoMaterialRes", "ItemDisplayInfoModelMatRes", "ComponentTextureFileData", "ComponentModelFileData",
    "HelmetGeosetData", "HelmetAnimScaling",
    # the warband's camps: their scenes (map, camera, ambience), the places characters, pets and chairs stand, the
    # animations they play, what unlocks a camp, and the maps the camps are (retail WDTs by FileDataID)
    "WarbandScene", "WarbandScenePlacement", "WarbandScenePlacementOption", "WarbandScenePlacementFilterReq",
    "WarbandSceneAnimation", "WarbandSceneAnimChrSpec", "WarbandScenePlcmntAnimOverride",
    "WarbandPlacementDisplayInfo", "WarbandSceneSourceInfo", "Map",
    # battlegrounds: retail's game types and icons of the game's battlegrounds (PvpApi.cpp)
    "BattlemasterList",
    # a retail map's light, as retail's client lights it: its lights, their parameters, the colours and fog of each
    # hour (LightData), the skies they name
    "Light", "LightParams", "LightData", "LightSkybox",
    # a retail map's liquids: their types, objects (MH2O names one in place of a vertex format) and materials
    "LiquidType", "LiquidObject", "LiquidMaterial",
    # a guild's tabard as retail's interface draws it: the background, border and emblem colours by the game's indices,
    # the emblems' textures (C_GuildInfo.GetGuildTabardInfo, GetGuildLogoInfo)
    "GuildColorBackground", "GuildColorBorder", "GuildColorEmblem", "GuildEmblem",
    # the override action bar's art by the game's OverrideSpellData id (C_ActionBar.GetOverrideBarSkin)
    "OverrideSpellData",
    # character services' display (boosts, trials): retail's dialogs read them though the realm offers none
    "CharacterServiceInfo",
    # the adventure guide's journal: tiers, instances, encounters, their sections, creatures and loot, the difficulties
    # they have, and the encounters' places on the map (EncounterJournalApi.cpp)
    "JournalTier", "JournalTierXInstance", "JournalInstance", "JournalEncounter", "JournalEncounterSection",
    "JournalEncounterCreature", "JournalEncounterItem", "JournalEncounterXDifficulty", "JournalItemXDifficulty",
    "JournalSectionXDifficulty", "JournalEncounterXMapLoc", "JournalInstanceEntrance", "DungeonEncounter",
    "Difficulty", "MapDifficulty", "UiMapAssignment", "UiMapGroupMember", "AreaTable",
    # currencies as retail's interface shows them: names, descriptions, icons, qualities, categories (CurrencyApi.cpp;
    # the game's own currencies keep their IDs in retail's table)
    "CurrencyTypes", "CurrencyCategory",
    # professions as retail's interface shows them: the skill lines (a profession and its parent), each recipe's line
    # and category, the categories' names and order (TradeSkillApi.cpp)
    "SkillLine", "SkillLineAbility", "TradeSkillCategory",
    # the level-up toasts and the other event toasts retail's EventToastManager shows (their texts, icons, kits and
    # sounds), and retail's dungeons for their icons (EventToastApi.cpp)
    "UIEventToast", "LFGDungeons",
]

KINDS = {"int": "DB2_INT", "float": "DB2_FLOAT", "string": "DB2_STRING", "locstring": "DB2_STRING"}


# Records.h keeps their classes; Tables.inc does not load them, as no code names them: 46 MiB, docs/ledger/LR13.md. Naming one in code means taking it off this list.
NOT_LOADED = {
    "ChrSelectBackgroundCDI",
    "SpellXSpellVisual",
    "AnimKitBoneSetAlias",
    "AnimKitReplacement",
    "AnimReplacementSet",
    "SoundMixGroup",
    "SoundBus",
    "SoundBusOverride",
    "SoundEnvelope",
    "SoundParameter",
    "SoundOverride",
    "GradientEffect",
    "SpellEffectEmission",
    "OutlineEffect",
    "CloneEffect",
    "BarrageEffect",
    "RopeEffect",
    "SpellVisualScreenEffect",
    "ScreenEffectType",
    "SpellClutterAreaEffectCounts",
    "SpellClutterFrameRates",
    "SpellClutterImpactModelCounts",
    "SpellClutterKitDistances",
    "SpellClutterMissileDist",
    "SpellClutterWeaponTrailDist",
    "PlayerCondition",
    "UnitCondition",
    "ChrCustomization",
    "ChrCustomizationVoice",
    "ChrCustomizationVisReq",
    "ChrCustomizationConversion",
    "ChrCustClientChoiceConversion",
    "ChrCustGeoComponentLink",
    "CharComponentTextureLayouts",
    "CharBaseSection",
    "UiCameraType",
    "WarbandPlacementDisplayInfo",
    "LiquidObject",
    "JournalTierXInstance",
    "JournalEncounterSection",
    "JournalEncounterCreature",
    "JournalEncounterItem",
    "JournalItemXDifficulty",
    "JournalSectionXDifficulty",
    "TradeSkillCategory",
}


def member(name):
    """A WoWDBDefs column name as this client's member name: Name_female_lang -> m_nameFemale, ID -> m_id."""
    parts = [p for p in name.split("_") if p and p != "lang"]
    out = []
    for i, p in enumerate(parts):
        if p[0].isdigit():
            out.append("_" + p)
        elif i == 0:
            run = len(re.match(r"[A-Z]*", p).group(0))
            if run == len(p):
                out.append(p.lower())
            elif run > 1:
                out.append(p[:run - 1].lower() + p[run - 1:])
            else:
                out.append(p[0].lower() + p[1:])
        else:
            out.append(p[0].upper() + p[1:])
    return "m_" + "".join(out)


def ctype(f):
    if f.kind in ("string", "locstring"):
        return "const char*", 8
    if f.kind == "float":
        return "float", 4
    bits = f.size or 32
    return "%sint%d_t" % ("" if f.signed else "u", bits), bits // 8


def generate():
    build = retail_cdn.build()
    version = build["version"]
    ids = retail_cdn.db2_ids()
    header = ["// Generated by pipeline/tools/retail_db2_records.py from WoWDBDefs %s for build %s. Do not edit."
              % (retail_db2.DBDEFS_COMMIT[:12], version),
              "#ifndef WOW_SOURCE_DB_RETAIL_RECORDS_H",
              "#define WOW_SOURCE_DB_RETAIL_RECORDS_H",
              "",
              "#include <cstdint>",
              "#include \"WoW/Source/DB/Retail/Db2Format.h\"",
              "",
              "namespace Retail {",
              ""]
    source = ["// Generated by pipeline/tools/retail_db2_records.py from WoWDBDefs %s for build %s. Do not edit."
              % (retail_db2.DBDEFS_COMMIT[:12], version),
              "#include \"WoW/Source/DB/Retail/Records.h\"",
              "#include <cstddef>",
              "",
              "namespace Retail {",
              ""]
    for table in TABLES:
        layout_hash, fields = retail_db2.layout(table, version)
        fdid = ids[table.lower()]
        names = [member(f.name) for f in fields]
        if len(set(names)) != len(names):
            raise SystemExit("%s: two columns share a member name" % table)
        header.append("class %sRec {" % table)
        header.append("    public:")
        offset = 0
        for f, name in zip(fields, names):
            t, size = ctype(f)
            offset = (offset + size - 1) // size * size
            array = " [%d]" % f.array if f.array > 1 else ""
            header.append("    /* %04X */ %s %s%s;" % (offset, t, name, array))
            offset += size * f.array
        header.append("")
        header.append("    static const Db2Field s_fields[%d];" % len(fields))
        header.append("    static const Db2Meta s_meta;")
        header.append("};")
        header.append("")

        source.append("const Db2Field %sRec::s_fields[%d] = {" % (table, len(fields)))
        for f, name in zip(fields, names):
            _, size = ctype(f)
            flags = []
            if not f.signed:
                flags.append("DB2_UNSIGNED")
            if f.noninline:
                flags.append("DB2_NONINLINE")
            if f.is_id:
                flags.append("DB2_ID")
            if f.relation:
                flags.append("DB2_RELATION")
            source.append("    { \"%s\", offsetof(%sRec, %s), %s, %d, %d, %s }," % (
                f.name, table, name, KINDS[f.kind], size, f.array, " | ".join(flags) or "0"))
        source.append("};")
        source.append("")
        source.append("const Db2Meta %sRec::s_meta = { \"%s\", %d, 0x%08X, sizeof(%sRec), %d, %sRec::s_fields };" % (
            table, table, fdid, layout_hash, table, len(fields), table))
        source.append("")

    header.append("// Every table above, in this order.")
    header.append("extern const Db2Meta* const g_tables[%d];" % len(TABLES))
    header.append("")
    header.append("}")
    header.append("")
    header.append("#endif")
    source.append("const Db2Meta* const g_tables[%d] = {" % len(TABLES))
    for table in TABLES:
        source.append("    &%sRec::s_meta," % table)
    source.append("};")
    source.append("")
    source.append("}")

    tables = ["// Generated by pipeline/tools/retail_db2_records.py for build %s. Do not edit." % version,
              "// RETAIL_DB2(record class, global): every table the client reads (Db2.h declares, Db2.cpp defines).",
              "// A table no code names is not loaded: its record class stays in Records.h for the day one does. 45 went on 2026-11-03, 46 MiB (docs/ledger/LR13.md)."]
    for table in TABLES:
        if table in NOT_LOADED:
            continue
        tables.append("RETAIL_DB2(%sRec, g_%sDB)" % (table, table[0].lower() + table[1:]))

    os.makedirs(OUT, exist_ok=True)
    for name, lines in (("Records.h", header), ("Records.cpp", source), ("Tables.inc", tables)):
        with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
    print("%d tables -> %s" % (len(TABLES), OUT))


def pack(archive, tables):
    """Tables the client gained, as FileData/<id>.db2, into their own archive (the client reads them by FileDataID)."""
    import storm
    ids = retail_cdn.db2_ids()
    files = [("FileData" + chr(92) + "%d.db2" % ids[t.lower()], retail_cdn.read(ids[t.lower()], True)) for t in tables]
    storm.write_archive(archive, files)
    print("%s: %s" % (archive, ", ".join(tables)))


if __name__ == "__main__":
    if sys.argv[1:2] == ["pack"]:
        pack(sys.argv[2], sys.argv[3:])
    else:
        generate()
