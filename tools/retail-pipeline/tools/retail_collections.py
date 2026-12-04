"""The collections journal's mounts and companions over the realm (client/WoW/Source/Retail/Wardrobe/CollectionData.inc).

  python tools/retail_collections.py          write CollectionData.inc
  python tools/retail_collections.py traits   write CollectionTraits.inc (retail's data alone)

The game knows a character's mounts and companions (its companion list: GetCompanionInfo); what it does not know is
every one the realm has -- the journal lists the uncollected too. That catalogue is 3.3.5's own:

  - a mount is a spell of 3.3.5's Spell.dbc applying the mounted aura (78) -- its creature that aura's value --
    and a companion one summoning into the companion slot (effect 28 by summon properties of slot 5);
  - every one of the game's Mounts and Companion Pets skill lines (SkillLineAbility 777, 778: what its companion
    list is made of) is in the catalogue, and every other one an item of the realm teaches (item_template, a spell
    triggered on learn, 6) or retail's journal has (Mount.SourceSpellID, BattlePetSpecies.SummonSpellID);
  - the realm offers it when a vendor sells a teaching item, a loot table drops one, a quest or achievement rewards
    one, or a trainer or quest teaches its spell (following spells that teach spells, effect 36). One it does not
    offer is listed only once the character has it, as retail lists its legacy mounts;
  - its faction is its teaching items' (AllowableRace one side's races only), its display its creature's first
    model (creature_template_model), its retail record the one of its spell.

Each row: spell, retail id (Mount.ID / BattlePetSpecies.ID, 0 for none), the first teaching item, the races the
teaching items allow (0: all), creature, display, whether 3.3.5 flies it (a mount with the mounted flight speed aura,
207, or triggering a spell with it: retail's flying mounts, retail_mounts.py), and whether the realm offers it.

The realm's world is read from its SQL (world_sql: AzerothCore's base dump and the pipeline's out/sql), not the
database; retail's mounts on the realm (retail_mounts.py, pipeline/work/retail_mounts.json) give their spells'
retail records.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402
import retail_db2  # noqa: E402
import world_sql  # noqa: E402
from dbc import Dbc  # noqa: E402

RETAIL_MOUNTS_JSON = os.path.join(paths.WORK, "retail_mounts.json")

OUT = os.path.join(paths.ROOT, "..", "client", "WoW", "Source", "Retail", "Wardrobe", "CollectionData.inc")
SPELL_DBC = os.path.join(paths.SERVER, "dbc", "Spell.dbc")
SUMMON_PROPERTIES_DBC = os.path.join(paths.SERVER, "dbc", "SummonProperties.dbc")
SKILL_LINE_ABILITY_DBC = os.path.join(paths.SERVER, "dbc", "SkillLineAbility.dbc")
SKILL_MOUNTS, SKILL_COMPANIONS = 777, 778

# Spell.dbc (3.3.5): Effect[3], EffectApplyAuraName[3], EffectMiscValue[3], EffectMiscValueB[3], EffectTriggerSpell[3]
COL_EFFECT, COL_AURA, COL_MISC, COL_MISC_B, COL_TRIGGER = 71, 95, 110, 113, 116
EFFECT_APPLY_AURA, EFFECT_SUMMON, EFFECT_LEARN_SPELL = 6, 28, 36
AURA_MOUNTED, AURA_MOUNTED_FLIGHT_SPEED = 78, 207
SLOT_MINIPET = 5
TRIGGER_LEARN = 6

ALLIANCE = 1 | 4 | 8 | 64 | 1024
HORDE = 2 | 16 | 32 | 128 | 512
ALL_RACES = ALLIANCE | HORDE

LOOT_TABLES = ("creature", "gameobject", "item", "reference", "pickpocketing", "fishing", "mail", "disenchant",
               "prospecting", "milling", "skinning", "spell", "player")


def spells():
    """mount spell -> (creature, flies); companion spell -> creature; spell -> the spells it teaches"""
    props = Dbc.load(SUMMON_PROPERTIES_DBC)
    minipet = {props.u32(i, 0) for i in range(props.count) if props.u32(i, 4) == SLOT_MINIPET}
    d = Dbc.load(SPELL_DBC)
    flight = {d.u32(i, 0) for i in range(d.count) if AURA_MOUNTED_FLIGHT_SPEED in [d.i32(i, COL_AURA + k) for k in range(3)]}
    mounts, companions, learns = {}, {}, {}
    for i in range(d.count):
        spell = d.u32(i, 0)
        effects = [d.i32(i, COL_EFFECT + k) for k in range(3)]
        auras = [d.i32(i, COL_AURA + k) for k in range(3)]
        learns[spell] = [d.i32(i, COL_TRIGGER + k) for k in range(3) if effects[k] == EFFECT_LEARN_SPELL]
        for k in range(3):
            if effects[k] == EFFECT_APPLY_AURA and auras[k] == AURA_MOUNTED:
                flies = spell in flight or any(d.i32(i, COL_TRIGGER + j) in flight for j in range(3))
                mounts[spell] = (d.i32(i, COL_MISC + k), flies)
                break
            if effects[k] == EFFECT_SUMMON and d.i32(i, COL_MISC_B + k) in minipet:
                companions[spell] = d.i32(i, COL_MISC + k)
                break
    return mounts, companions, learns


def skill_spells():
    """the spells of the Mounts skill line, and of the Companion Pets one"""
    d = Dbc.load(SKILL_LINE_ABILITY_DBC)
    lines = {SKILL_MOUNTS: set(), SKILL_COMPANIONS: set()}
    for i in range(d.count):
        if d.u32(i, 1) in lines:
            lines[d.u32(i, 1)].add(d.u32(i, 2))
    return lines[SKILL_MOUNTS], lines[SKILL_COMPANIONS]


def offered(learns):
    """The items the realm hands out and the spells it teaches (closed over spells teaching spells)."""
    items, taught_spells = set(), set()
    items.update(r["item"] for r in world_sql.rows("npc_vendor"))
    items.update(r["item"] for r in world_sql.rows("game_event_npc_vendor"))
    for table in LOOT_TABLES:
        items.update(r["Item"] for r in world_sql.rows("%s_loot_template" % table) if r.get("Reference", 0) == 0)
    for row in world_sql.rows("quest_template", "ID"):
        items.update(row.get(c) or 0 for c in ["RewardItem%d" % n for n in range(1, 5)] +
                     ["RewardChoiceItemID%d" % n for n in range(1, 7)])
        taught_spells.update(row.get(c) or 0 for c in ("RewardSpell", "RewardDisplaySpell"))
    items.update(r["ItemID"] for r in world_sql.rows("achievement_reward"))
    taught_spells.update(r["SpellId"] for r in world_sql.rows("trainer_spell"))
    taught_spells.update(r["SpellID"] for r in world_sql.rows("npc_trainer") if (r.get("SpellID") or 0) > 0)
    pending = list(taught_spells)
    while pending:
        for taught in learns.get(pending.pop(), ()):
            if taught > 0 and taught not in taught_spells:
                taught_spells.add(taught)
                pending.append(taught)
    items.discard(0)
    taught_spells.discard(0)
    return items, taught_spells


def realm(learns):
    """spell -> (first teaching item, races its items allow); creature -> its first display; the offered spells"""
    taught, teaching, entries = {}, {}, set()
    for row in sorted(world_sql.rows("item_template", "entry"), key=lambda r: r["entry"]):
        entry, races = row["entry"], row.get("AllowableRace", -1)
        entries.add(entry)
        races = ALL_RACES if races in (-1, 0, None) or (races & ALL_RACES) == ALL_RACES else races & ALL_RACES
        for n in range(1, 6):
            spell, trigger = row.get("spellid_%d" % n) or 0, row.get("spelltrigger_%d" % n)
            if spell > 0 and trigger == TRIGGER_LEARN:
                item, allowed = taught.get(spell, (entry, 0))
                taught[spell] = (item, allowed | races)
                teaching.setdefault(spell, []).append(entry)
    displays = {}
    for row in sorted(world_sql.rows("creature_template_model"), key=lambda r: (r["CreatureID"], r["Idx"])):
        displays.setdefault(row["CreatureID"], row["CreatureDisplayID"])
    items, taught_spells = offered(learns)
    available = set(taught_spells)
    available.update(spell for spell, by in teaching.items() if any(e in items for e in by))
    return taught, displays, available, entries, items



TRAITS = os.path.join(os.path.dirname(OUT), "CollectionTraits.inc")


def traits():
    """What retail's tables hold of a mount or a pet that the journals read, from retail's data alone (no realm world
    is needed, so a tree without `core` can write it): CollectionTraits.inc."""
    tables = retail_db2.Tables()
    attributes = {}
    for row in tables["SpellMisc"]:
        if row["DifficultyID"] == 0:
            attributes[row["SpellID"]] = row["Attributes"]
    mounts = []
    for row in tables["Mount"]:
        words = attributes.get(row["SourceSpellID"]) or [0] * 11
        horde, alliance = bool(words[7] & 0x100), bool(words[7] & 0x200)
        # 0x1020f1500: exactly one of the two: Horde 0, Alliance 1; 0x1020f6950: canSetFavorite is not word 10's 0x20000000
        faction = -1 if horde == alliance else (0 if horde else 1)
        mounts.append((row["ID"], faction, bool(words[10] & 0x20000000)))
    creatures = tables["Creature"]
    pets = []
    for row in tables["BattlePetSpecies"]:
        creature = creatures.get(row["CreatureID"])
        pets.append((row["ID"], row["Flags"], bool(creature and creature["CreatureType"] == 14),
                     creature["Name_lang"] if creature else ""))
    with open(TRAITS, "w", encoding="utf-8", newline="\n") as f:
        f.write("// Generated by pipeline/tools/retail_collections.py traits: from retail's Mount, SpellMisc, MountType,\n")
        f.write("// BattlePetSpecies and Creature tables. Do not edit.\n\n")
        f.write("// Mount.ID, faction (-1 none, 0 Horde, 1 Alliance: SpellMisc Attributes[7]), no favourite (Attributes[10])\n")
        f.write("const MountTrait kMountTraits[] = {\n")
        for mount, faction, no_favorite in sorted(mounts):
            f.write("    { %d, %d, %s },\n" % (mount, faction, "true" if no_favorite else "false"))
        f.write("};\n\n// MountType.ID, its flags\n")
        f.write("const MountTypeFlags kMountTypeFlags[] = {\n")
        for row in sorted(tables["MountType"], key=lambda r: r["ID"]):
            f.write("    { %d, %d },\n" % (row["ID"], row["Type"]))
        f.write("};\n\n// BattlePetSpecies.ID, its flags, wild (Creature.CreatureType 14), the creature's name\n")
        f.write("const PetTrait kPetTraits[] = {\n")
        for species, flags, wild, name in sorted(pets):
            f.write("    { %d, %d, %s, %s },\n" % (species, flags, "true" if wild else "false", json.dumps(name)))
        f.write("};\n")
    print("traits: %d mounts, %d species -> %s" % (len(mounts), len(pets), TRAITS))


def generate():
    mounts, companions, learns = spells()
    taught, displays, available, entries, handed_out = realm(learns)
    tables = retail_db2.Tables()
    retail_mounts, retail_species = {}, {}
    for row in tables["Mount"]:
        retail_mounts.setdefault(row["SourceSpellID"], row["ID"])
    # retail's mounts on the realm: their spells are the realm's (retail's id where it was free)
    if os.path.exists(RETAIL_MOUNTS_JSON):
        with open(RETAIL_MOUNTS_JSON, encoding="utf-8") as f:
            for record in json.load(f)["mounts"]:
                retail_mounts[record["spell"]] = record["mount"]
    for row in tables["BattlePetSpecies"]:
        retail_species.setdefault(row["SummonSpellID"], row["ID"])

    skill_mounts, skill_companions = skill_spells()

    # Every mounting and companion spell is a row: the game lists any a character knows (a scripted one -- the Magic
    # Broom -- included). Offered only when the realm hands it out and it is a journal's (its skill line, a teaching
    # item or retail's record): a quest's passing mount aura is not.
    def rows(catalogue, retail, skill):
        out = []
        for spell in sorted(catalogue):
            item, races = taught.get(spell, (0, 0))
            races = 0 if races in (0, ALL_RACES) else races
            value = catalogue[spell]
            creature, flies = value if isinstance(value, tuple) else (value, False)
            journal = spell in skill or spell in taught or spell in retail
            out.append((spell, retail.get(spell, 0), item, races, creature, displays.get(creature, 0), flies,
                        journal and spell in available))
        return out

    # Toys and heirlooms are items: retail's (Toy, Heirloom) the realm's world has. A toy is listed as retail's box lists
    # it (every one but those hidden until collected) with its item's expansion (ItemSparse.ExpansionID: the box's
    # expansion filter); an heirloom offered when the realm hands it out
    sparse = tables["ItemSparse"]
    # (the toys the realm cannot make work left out: retail_toys_dropped.py)
    from retail_toys_dropped import read as read_dropped
    dropped = read_dropped()
    # (whether a toy is a cosmetic, the box's only toys unless the realm says otherwise: retail_toys_cosmetic.py)
    from retail_toys_cosmetic import read as read_cosmetic
    cosmetic = read_cosmetic()
    toy_rows = sorted((row["ItemID"], sparse.get(row["ItemID"])["ExpansionID"] if sparse.get(row["ItemID"]) else 0,
                       cosmetic.get(row["ItemID"], True))
                      for row in tables["Toy"] if row["ItemID"] in entries and row["ItemID"] not in dropped)
    # retail re-issued the old heirlooms under new items, the realm's in LegacyItemID
    heirloom_rows = sorted({(item, item in handed_out) for row in tables["Heirloom"]
                            for item in (row["LegacyItemID"], row["ItemID"]) if item and item in entries})

    mount_rows = rows(mounts, retail_mounts, skill_mounts)
    companion_rows = rows(companions, retail_species, skill_companions)
    unlisted = (skill_mounts - set(mounts)) | (skill_companions - set(companions))
    if unlisted:
        print("skill line spells neither mounting nor summoning a companion:", sorted(unlisted))

    with open(OUT, "w", newline="\r\n") as f:
        f.write("// Generated by pipeline/tools/retail_collections.py: the realm's mounts and companions (the spells of\n")
        f.write("// 3.3.5's Spell.dbc its items teach or retail's journal lists), each with its retail record, first\n")
        f.write("// teaching item, the races its items allow (0: all), creature, display, whether it flies and whether\n")
        f.write("// the realm offers it. Do not edit.\n\n")
        f.write("// spell, retail id, item, races, creature, display, flies, offered\n")
        for name, table in (("kRealmMounts", mount_rows), ("kRealmCompanions", companion_rows)):
            f.write("const CollectionSpell %s[] = {\n" % name)
            for r in table:
                f.write("    { %d, %d, %d, %d, %d, %d, %s, %s },\n" % (
                    r[:6] + tuple("true" if v else "false" for v in r[6:8])))
            f.write("};\n\n")
        f.write("// item, expansion (LE_EXPANSION_*), a cosmetic (retail_toys_cosmetic.py)\n")
        f.write("const CollectionToy kRealmToys[] = {\n")
        for item, expansion, is_cosmetic in toy_rows:
            f.write("    { %d, %d, %s },\n" % (item, expansion, "true" if is_cosmetic else "false"))
        f.write("};\n\n")
        f.write("// item, offered\n")
        f.write("const CollectionItem kRealmHeirlooms[] = {\n")
        for item, offered_item in heirloom_rows:
            f.write("    { %d, %s },\n" % (item, "true" if offered_item else "false"))
        f.write("};\n")
    missing = [r for r in mount_rows + companion_rows if not r[5]]
    print("%d mounts (%d offered, %d with a retail record), %d companions (%d offered, %d with a retail record); "
          "%d without a display: %s" % (
              len(mount_rows), sum(1 for r in mount_rows if r[7]), sum(1 for r in mount_rows if r[1]),
              len(companion_rows), sum(1 for r in companion_rows if r[7]),
              sum(1 for r in companion_rows if r[1]), len(missing), [r[0] for r in missing][:20]))
    print("%d toys (%d cosmetics), %d heirlooms (%d offered)" % (
        len(toy_rows), sum(1 for r in toy_rows if r[2]), len(heirloom_rows), sum(1 for r in heirloom_rows if r[1])))
    print("wrote", os.path.normpath(OUT))


if __name__ == "__main__":
    if sys.argv[1:2] == ["traits"]:
        traits()
    else:
        generate()
