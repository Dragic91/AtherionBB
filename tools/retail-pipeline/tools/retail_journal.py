"""The adventure guide's journal: the realm's 3.3.5 instances, bosses, abilities and loot, generated offline.
Writes client/WoW/Source/Retail/Game/World/JournalData.inc, which the client compiles in.

  python tools/retail_journal.py                    (from pipeline/; no database, no worldserver.conf)

Sources, every one a file: the realm's DBCs (server/dbc), azerothcore-wotlk/data/sql (the base world dump with every update
applied in order, world_sql.current), azerothcore-wotlk/src/server/scripts (realm_boss_kits.py), and retail's journal tables
for the art, the lore and the layout where they match the realm.

  * Instances: 3.3.5's DungeonEncounter maps. A map 3.3.5 divides into dungeons of their own (WINGS) gives one each, under
    LFGDungeons.dbc's names. The name otherwise is retail's journal's, the art always retail's journal's instance, the level
    range LFGDungeons.dbc's suggested levels.
  * Bosses: DungeonEncounter's rows, in its order, per difficulty merged. REBUILT instances (Cataclysm and Mists remade them)
    match only retail's Timewalking copies of the originals; there an unmatched boss has no retail text at all.
  * Abilities: how the journal tells what is 3.3.5. A boss's kit is what the realm's code and data cast
    (realm_boss_kits.py): its creatures' SmartAI rows, the C++ AI of their ScriptName, their spell bar. Every ability shown
    is in that kit, and its text is 3.3.5's Spell.dbc description, read by the game's parser for the difficulty chosen
    (SpellDifficulty.dbc gives the difficulty's own spell). A retail section is kept only where its spell -- by id, else by
    name -- is in the kit; a retail overview bullet only when every spell it names is, the link rewritten to the realm's
    spell; retail's prose only where it names no other spell. What the realm casts that retail's journal never listed
    is added after them. Retail's journal has no sections at all for most of Naxxramas and the older raids: there all of
    it comes from the kit.
  * Loot: creature_template.lootid of the boss's creatures at each difficulty (difficulty_entry_<n>), references followed,
    and the chests the realm's scripts open for the boss (CHESTS: the script's GO_ constants name each difficulty), by the
    realm's difficulty. Retail's JournalEncounterItem is not read. Nothing outside item_template's dump and updates can enter:
    the realm's retail wardrobe items are the pipeline's own SQL, which world_sql.current does not read.
  * Item sets: ItemSet.dbc against item_template.
"""
import collections
import difflib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dbc  # noqa: E402
import paths  # noqa: E402
import realm_boss_kits  # noqa: E402
import retail_db2  # noqa: E402
import world_sql  # noqa: E402

OUT = os.path.join(paths.ROOT, "..", "client", "WoW", "Source", "Retail", "Game", "World", "JournalData.inc")
DBC = os.path.join(paths.SERVER, "dbc")

# retail's tiers of the realm's expansions, in the journal's order (EJ_GetTierInfo's indices 1 to 3)
TIERS = [68, 70, 72]
INSTANCE_BASE = 20000       # an instance retail's journal has no row for: this + its map id
ENCOUNTER_BASE = 100000     # a boss made from the realm's data: this + its first DungeonEncounter id
CREATURE_BASE = 1000000     # its creature: this + the creature's entry
SECTION_BASE = 3000000      # a section of the journal's: this + its index
TIMEWALKING = 24

# retail journal instances Cataclysm or Mists rebuilt: their encounters describe the rebuilt bosses
REBUILT = {
    63,   # Deadmines
    64,   # Shadowfang Keep
    226,  # Ragefire Chasm
    227,  # Blackfathom Deeps
    233,  # Razorfen Downs
    234,  # Razorfen Kraul
    237,  # The Temple of Atal'hakkar
    238,  # The Stockade
    246,  # Scholomance
    311,  # Scarlet Halls
    316,  # Scarlet Monastery
    76,   # Zul'Gurub
    77,   # Zul'Aman
}

# retail journal instances of a realm map retail's MapID no longer says (the maps were rebuilt under new ids)
INSTANCE_OF_MAP = {189: 316, 289: 246, 309: 76}

# a map 3.3.5 divides into dungeons of their own: (journal instance, LFGDungeons name, the realm's first boss of it by
# DungeonEncounter order). Retail keeps the same division under its own names for Dire Maul.
WINGS = {
    229: [(229, "Lower Blackrock Spire", -1000000), (559, "Upper Blackrock Spire", 9000)],
    329: [(236, "Stratholme - Main Gate", -1000000), (1292, "Stratholme - Service Entrance", 7000)],
    429: [(1276, "Dire Maul - East", -1000000), (230, "Dire Maul - West", 3500), (1277, "Dire Maul - North", 8000)],
}

# the realm's boss names (DungeonEncounter.dbc's spelling) retail spells otherwise, or a boss retail lists as several
ALIASES = {
    "Skarvold & Dalronn": ["Skarvald & Dalronn"],
    "Overlrod Tyrannus": ["Scourgelord Tyrannus"],
    "Blood Council": ["Blood Prince Council"],
    "Queen Lana'thel": ["Blood-Queen Lana'thel"],
    "Faction Champions": ["Champions of the Alliance", "Champions of the Horde"],
    "Val'kyr Twins": ["Twin Val'kyr"],
    "The Iron Council": ["The Assembly of Iron"],
    "Argent Champion": ["Eadric the Pure", "Argent Confessor Paletress"],
    "Escaped from Arthas": ["Escape from Arthas"],
    "First Prisoner": ["Erekem", "Moragg", "Ichoron", "Xevozz", "Lavanthor", "Zuramat the Obliterator"],
    "Second Prisoner": [],
    "Frozen Commander": ["Commander Stoutbeard", "Commander Kolurg"],
    "Ormrok the Tree-Shaper": ["Ormorok the Tree-Shaper"],
    "Salram the Fleshcrafter": ["Salramm the Fleshcrafter"],
    "Zul'jin": ["Daakara"],
    "Overlord Ramtusk": ["Warlord Ramtusk"],
    "Northrend Beasts": ["The Northrend Beasts"],
}

# DungeonEncounter.dbc's misspellings and the two rows that name one thing, as the game's own creature names spell them
NAMES = {
    "Ramnstein the Gorger": "Ramstein the Gorger",
    "Ghaz'rilla": "Gahz'rilla",
    "Overlrod Tyrannus": "Scourgelord Tyrannus",
    "Ormrok the Tree-Shaper": "Ormorok the Tree-Shaper",
    "Salram the Fleshcrafter": "Salramm the Fleshcrafter",
    "Skarvold & Dalronn": "Skarvald the Constructor & Dalronn the Controller",
    "Maiden of the Virtue": "Maiden of Virtue",
    "Krick": "Ick & Krick",
    "C'thun": "C'Thun",
    "Escaped from Arthas": "Escape from Arthas",
    "Queen Lana'thel": "Blood-Queen Lana'thel",
}

# the creatures of an encounter whose credit is one creature or a spell: they are shown, their kits and their loot read.
# Their names resolve on the instance's map first.
MEMBERS = {
    "The Lost Dwarves": ["Baelog", "Olaf", "Eric \"The Swift\""],
    "Ring of Law": ["High Justice Grimstone", "Anub'shiah", "Eviscerator", "Gorosh the Dervish", "Grizzle", "Hedrum the Creeper",
                    "Ok'thor the Breaker"],
    "The Seven": ["Anger'rel", "Seeth'rel", "Dope'rel", "Gloom'rel", "Vile'rel", "Hate'rel", "Doom'rel"],
    "Silithid Royalty": ["Vem", "Lord Kri", "Princess Yauj"],
    "Twin Emperors": ["Emperor Vek'lor", "Emperor Vek'nilash"],
    "Edge of Madness": ["Gri'lek", "Hazza'rah", "Renataki", "Wushoolay"],
    "The Four Horsemen": ["Baron Rivendare", "Lady Blaumeux", "Thane Korth'azz", "Sir Zeliek"],
    "The Iron Council": ["Steelbreaker", "Runemaster Molgeim", "Stormcaller Brundir"],
    "Blood Council": ["Prince Valanar", "Prince Keleseth", "Prince Taldaram"],
    "Val'kyr Twins": ["Fjola Lightbane", "Eydis Darkbane"],
    "Northrend Beasts": ["Gormok the Impaler", "Acidmaw", "Dreadscale", "Icehowl"],
    "Grand Champions": ["Marshal Jacob Alerius", "Ambrose Boltspark", "Colosos", "Jaelyne Evensong", "Lana Stouthammer",
                        "Mokra the Skullcrusher", "Eressea Dawnsinger", "Runok Wildmane", "Zul'tore", "Deathstalker Visceri"],
    "Argent Champion": ["Eadric the Pure", "Argent Confessor Paletress"],
    "The Black Knight": ["The Black Knight"],
    "Tribunal of Ages": ["Brann Bronzebeard"],
    "Mal'ganis": ["Mal'Ganis"],
    "Escaped from Arthas": ["The Lich King"],
    "Hodir": ["Hodir"],
    "Thorim": ["Thorim"],
    "Freya": ["Freya"],
    "Mimiron": ["Mimiron", "Leviathan Mk II", "VX-001", "Aerial Command Unit"],
    "The Prophet Tharon'ja": ["The Prophet Tharon'ja"],
    "Reliquary of Souls": ["Essence of Suffering", "Essence of Desire", "Essence of Anger"],
    "The Illidari Council": ["Gathios the Shatterer", "High Nethermancer Zerevor", "Lady Malande", "Veras Darkshadow"],
    "Kalecgos": ["Kalecgos", "Sathrovarr the Corruptor"],
    "Eredar Twins": ["Lady Sacrolash", "Grand Warlock Alythess"],
    "M'uru": ["M'uru", "Entropius"],
    "Krick": ["Krick", "Ick"],
    "Opera Event": ["Romulo", "Julianne", "The Crone", "The Big Bad Wolf", "Dorothee", "Tito", "Roar", "Strawman", "Tinhead"],
    "Chess Event": [],
    "Faction Champions": ["Tyrius Duskblade", "Kavina Grovesong", "Melador Valestrider", "Alyssia Moonstalker", "Noozle Whizzlestick",
                          "Velanaa", "Baelnor Lightbearer", "Anthar Forgemender", "Brienna Nightfell", "Irieth Shadowstep",
                          "Saamul", "Shaabad", "Serissa Grimdabbler", "Shocuul"],
    "Icecrown Gunship Battle": ["Muradin Bronzebeard", "High Overlord Saurfang"],
    "Valithria Dreamwalker": ["Valithria Dreamwalker"],
    "Blackwing Technician": [],
    "Skarvold & Dalronn": ["Skarvald the Constructor", "Dalronn the Controller"],
    "Svala Sorrowgrave": ["Svala Sorrowgrave", "Svala"],
    "First Prisoner": ["Erekem", "Moragg", "Ichoron", "Xevozz", "Lavanthor", "Zuramat the Obliterator"],
    "Frozen Commander": ["Commander Stoutbeard", "Commander Kolurg"],
    "Attumen the Huntsman": ["Attumen the Huntsman", "Midnight"],
    "Vazruden the Herald": ["Vazruden", "Nazan"],
    "Thorngrin the Tender": ["Thorngrin the Tender"],
    "Hydromancer Thespia": ["Hydromancer Thespia"],
    "Lord Marrowgar": ["Lord Marrowgar"],
}

# the chests a boss's script opens: the realm's difficulty index -> entries (GO_ constants of its script, which name each
# difficulty; a list where a hard mode or a faction has one of its own)
CHESTS = {
    (409, "Majordomo Executus"): {0: [179703]},
    (230, "The Seven"): {0: [169243]},
    (429, "King Gordok"): {0: [179564]},
    (532, "Chess Event"): {0: [185119]},
    (543, "Vazruden the Herald"): {0: [185168], 1: [185169]},
    (554, "Mechano-Lord Capacitus"): {0: [184465], 1: [184849]},
    (578, "Ley-Guardian Eregos"): {0: [191349], 1: [193603]},
    (599, "Tribunal of Ages"): {0: [190586], 1: [193996]},
    (595, "Mal'ganis"): {0: [190663], 1: [193597]},
    (603, "Kologarn"): {0: [195046], 1: [195047]},
    (603, "Hodir"): {0: [194307, 194200], 1: [194308, 194201]},
    (603, "Thorim"): {0: [194312, 194313], 1: [194314, 194315]},
    (603, "Freya"): {0: [194324, 194325, 194326, 194327], 1: [194328, 194329, 194330, 194331]},
    (603, "Mimiron"): {0: [194789, 194957], 1: [194956, 194958]},
    (603, "Algalon the Observer"): {0: [194821], 1: [194822]},
    (533, "The Four Horsemen"): {0: [181366], 1: [193426]},
    (616, "Malygos"): {0: [193905], 1: [193967]},
    (631, "Icecrown Gunship Battle"): {0: [201873, 202178], 1: [201874, 202180], 2: [201872, 202177], 3: [201875, 202179]},
    (631, "Deathbringer Saurfang"): {0: [202239], 1: [202240], 2: [202238], 3: [202241]},
    (631, "Valithria Dreamwalker"): {0: [201959], 1: [202339], 2: [202338], 3: [202340]},
    (649, "Faction Champions"): {0: [195631], 1: [195632], 2: [195633], 3: [195635]},
    (649, "Anub'arak"): {2: [195665, 195666, 195667, 195668], 3: [195669, 195670, 195671, 195672]},
    (650, "Grand Champions"): {0: [195709], 1: [195710]},
    (650, "Argent Champion"): {0: [195374, 195323], 1: [195375, 195324]},
    (668, "Escaped from Arthas"): {0: [201710, 202212], 1: [202336, 202337]},
}

WORLD_DROP_OWNERS = 8       # the most creatures and chests a reference of one boss's or one tier's loot has
ALLIANCE_RACES = 0x44D
HORDE_RACES = 0x2B2

# Spell.dbc's columns (3.3.5)
S_ATTR, S_EFFECT, S_AURA, S_ICON, S_NAME, S_RANK, S_DESC, S_AURADESC = 4, 71, 95, 133, 136, 153, 170, 187
ATTR_PASSIVE, ATTR_HIDDEN, ATTR_HIDE_LOG = 0x40, 0x80, 0x100
EFFECT_DUAL_WIELD = 40
# the spells the realm's scripts name that nobody sees as an ability: visuals, markers, credit
NOT_ABILITY = re.compile(r"\b(visual|cosmetic|dummy|credit|dnd|emote|channel|bunny|trigger|transform|invisib|kill all|"
                         r"instakill|ride|vehicle|teleport|despawn|clear all|periodic|stealth detection|root self)\b|\(.*\)|^\[", re.I)


def norm(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def c_string(text):
    """A C string literal: UTF-8 bytes, anything else octal-escaped (MSVC's source charset is not assumed)."""
    out = ['"']
    run = 0
    for b in text.encode("utf-8"):
        if run >= 4000:             # MSVC's limit on one literal's pieces
            out.append('" "')
            run = 0
        c = chr(b)
        if c in '"\\?':
            out.append("\\" + c)
        elif 32 <= b < 127:
            out.append(c)
        else:
            out.append("\\%03o" % b)
        run += 1
    out.append('"')
    return "".join(out)


class Spells:
    """The realm's Spell.dbc and SpellDifficulty.dbc."""

    def __init__(self):
        self.d = dbc.Dbc.load(os.path.join(DBC, "Spell.dbc"))
        self.row = {self.d.u32(i, 0): i for i in range(self.d.count)}
        self.by_name = collections.defaultdict(list)
        self.difficulty = {}
        sd = dbc.Dbc.load(os.path.join(DBC, "SpellDifficulty.dbc"))
        for i in range(sd.count):
            ids = [sd.u32(i, c) for c in range(1, 5)]
            for spell in ids:
                if spell:
                    self.difficulty[spell] = ids
        # the core reads this table over the DBC (DBCStores.cpp, LOAD_DBC of SpellDifficulty.dbc, "spelldifficulty_dbc")
        for row in world_sql.current("spelldifficulty_dbc")["spelldifficulty_dbc"]:
            ids = [row["DifficultySpellID_%d" % n] if row["DifficultySpellID_%d" % n] in self.row else 0 for n in range(1, 5)]
            for spell in ids:
                if spell:
                    self.difficulty[spell] = ids

    def name(self, spell):
        return self.d.str(self.row[spell], S_NAME)

    def description(self, spell):
        return self.d.str(self.row[spell], S_DESC)

    def aura(self, spell):
        return self.d.str(self.row[spell], S_AURADESC)

    def icon(self, spell):
        return self.d.u32(self.row[spell], S_ICON)

    def summary(self, spell):
        """The spell's text for an overview's line, its tokens naming the spell, as one text holds several spells'; empty
        for a text only its own spell's parse can read."""
        text = self.description(spell) or self.aura(spell)
        if not text or re.search(r"\$[<{?@*/\[]", text):
            return ""
        text = re.sub(r"\$(?![lLgG])([a-zA-Z])", lambda m: "$%d%s" % (spell, m.group(1)), text)
        return " ".join(text.split())

    def is_ability(self, spell):
        i = self.row.get(spell)
        if i is None:
            return False
        name = self.d.str(i, S_NAME)
        if not name or NOT_ABILITY.search(name):
            return False
        attr = self.d.u32(i, S_ATTR)
        effects = [self.d.u32(i, S_EFFECT + k) for k in range(3)]
        if EFFECT_DUAL_WIELD in effects:
            return False
        description = self.d.str(i, S_DESC)
        if description:
            return True
        if attr & (ATTR_HIDDEN | ATTR_HIDE_LOG | ATTR_PASSIVE):
            return False
        return bool(self.d.str(i, S_AURADESC))


def load_realm():
    maps = dbc.Dbc.load(os.path.join(DBC, "Map.dbc"))
    realm_maps = {}
    for i in range(maps.count):
        realm_maps[maps.u32(i, 0)] = {"name": maps.str(i, 5), "type": maps.u32(i, 2), "expansion": maps.u32(i, 63),
                                      "corpse_map": maps.i32(i, 59), "corpse": (maps.f32(i, 60), maps.f32(i, 61))}
    de = dbc.Dbc.load(os.path.join(DBC, "DungeonEncounter.dbc"))
    encounters = [{"id": de.u32(i, 0), "map": de.u32(i, 1), "difficulty": de.u32(i, 2), "order": de.i32(i, 3),
                   "name": de.str(i, 5).strip()} for i in range(de.count)]
    md = dbc.Dbc.load(os.path.join(DBC, "MapDifficulty.dbc"))
    map_difficulties = collections.defaultdict(set)
    for i in range(md.count):
        map_difficulties[md.u32(i, 1)].add(md.u32(i, 2))
    lf = dbc.Dbc.load(os.path.join(DBC, "LFGDungeons.dbc"))
    lfg = collections.defaultdict(list)
    for i in range(lf.count):
        row = {"id": lf.u32(i, 0), "name": lf.str(i, 1), "min": lf.i32(i, 18), "max": lf.i32(i, 19), "target": lf.i32(i, 20),
               "tmin": lf.i32(i, 21), "tmax": lf.i32(i, 22), "map": lf.i32(i, 23), "difficulty": lf.i32(i, 24),
               "type": lf.i32(i, 26), "flags": lf.i32(i, 25)}
        # LFG_FLAG_SEASONAL (4): the holiday bosses' rows of a dungeon's map
        if row["type"] in (1, 2) and row["difficulty"] == 0 and not row["flags"] & 4:
            lfg[row["map"]].append(row)
    cdi = dbc.Dbc.load(os.path.join(DBC, "CreatureDisplayInfo.dbc"))
    displays = set(cdi.ids())
    items = set(dbc.Dbc.load(os.path.join(DBC, "Item.dbc")).ids())
    return realm_maps, encounters, map_difficulties, lfg, displays, items


class World:
    """The realm's world tables, base dump and updates (world_sql.current)."""

    def __init__(self):
        t = world_sql.current("creature_loot_template", "reference_loot_template", "gameobject_loot_template",
                              "creature_template", "creature_template_model", "creature_template_spell", "smart_scripts",
                              "instance_encounters", "item_template", "gameobject_template", "creature")
        self.credit = {r["entry"]: (r["creditType"], r["creditEntry"]) for r in t["instance_encounters"]}
        self.templates = {r["entry"]: r for r in t["creature_template"]}
        self.items = {r["entry"]: r for r in t["item_template"]}
        self.objects = {r["entry"]: r for r in t["gameobject_template"]}
        self.models = {}
        for r in sorted(t["creature_template_model"], key=lambda r: (r["CreatureID"], r["Idx"])):
            self.models.setdefault(r["CreatureID"], r["CreatureDisplayID"])
        self.spawned = collections.defaultdict(set)
        self.positions = {}
        for r in sorted(t["creature"], key=lambda r: r["guid"]):
            self.spawned[r["map"]].add(r["id"])
            self.positions.setdefault((r["id"], r["map"]), (r["position_x"], r["position_y"], r["position_z"]))
        self.creature_loot = collections.defaultdict(list)
        for r in t["creature_loot_template"]:
            self.creature_loot[r["Entry"]].append(r)
        self.object_loot = collections.defaultdict(list)
        for r in t["gameobject_loot_template"]:
            self.object_loot[r["Entry"]].append(r)
        self.reference_loot = collections.defaultdict(list)
        for r in t["reference_loot_template"]:
            self.reference_loot[r["Entry"]].append(r)
        # a reference most of the world shares is a world drop, not this boss's loot (retail's journal lists none either)
        owners = collections.defaultdict(set)
        for table in (self.creature_loot, self.object_loot):
            for entry, rows in table.items():
                for row in rows:
                    if row.get("Reference"):
                        owners[row["Reference"]].add((id(table), entry))
        tokens = collections.defaultdict(bool)
        for entry, rows in self.reference_loot.items():
            tokens[entry] = all(self.items.get(r["Item"], {}).get("class") in (10, 15) for r in rows)
        self.world_drops = {reference for reference, who in owners.items() if len(who) > WORLD_DROP_OWNERS and not tokens[reference]}
        # so is a long list of green and blue items of one level, whoever shares it
        for entry, rows in self.reference_loot.items():
            quality = [self.items[r["Item"]]["Quality"] for r in rows if r["Item"] in self.items]
            if (entry >= 1000000 or 24000 <= entry < 24100) and len(quality) >= 20 and sum(q >= 4 for q in quality) * 4 < len(quality):
                self.world_drops.add(entry)
        self.by_name = collections.defaultdict(list)
        variants = set()
        for r in t["creature_template"]:
            variants.update(r[k] for k in ("difficulty_entry_1", "difficulty_entry_2", "difficulty_entry_3") if r[k])
        for r in t["creature_template"]:
            if r["entry"] not in variants:
                self.by_name[norm(r["name"])].append(r["entry"])
        self.kits = realm_boss_kits.Kits(t["creature_template"], t["smart_scripts"], t["creature_template_spell"])

    def resolve(self, name, map_id):
        """The realm's creature of a name: the one spawned on the map (the first of its name), else any."""
        entries = self.by_name.get(norm(name), [])
        on_map = [e for e in entries if e in self.spawned.get(map_id, ())]

        def scripted(entry):
            template = self.templates[entry]
            return (not template["ScriptName"].startswith("boss"), not template["lootid"], not template["ScriptName"], entry)

        return (sorted(on_map or entries, key=scripted) or [0])[0]

    def variant(self, entry, difficulty, raid):
        """A creature's template at a difficulty: Creature::InitEntry -- difficulty_entry_<n>, else the next lower
        difficulty's (a raid's heroic its normal first)."""
        template = self.templates.get(entry)
        d = difficulty
        while template and d > 0:
            other = template["difficulty_entry_%d" % d]
            if other and other in self.templates:
                return other
            d = d - 2 if d >= 2 and raid else d - 1
        return entry

    def drops(self, table, loot_id):
        """Every (item, row) a loot table drops, its references followed: a chance is its row's own."""
        out, seen = [], set()

        def walk(rows, depth):
            for row in rows:
                if row.get("Reference"):
                    if depth < 6 and row["Reference"] not in self.world_drops and "World Loot" not in (row.get("Comment") or ""):
                        walk(self.reference_loot.get(row.get("Reference"), ()), depth + 1)
                elif row["Item"] not in seen and (row.get("Chance", 100) or row.get("GroupId")):
                    # a row of chance 0 outside a group never drops
                    seen.add(row["Item"])
                    out.append((row["Item"], row))

        walk(table.get(loot_id, ()), 0)
        return out

    def shown(self, item, row):
        """Whether the journal lists a drop: equipment and recipes of uncommon quality or better, mounts, companions,
        tokens, quest items of rare quality or better. Vendor trash, cloth, potions and the like are no one's loot here."""
        template = self.items.get(item)
        if not template:
            return False
        cls, sub, quality = template["class"], template["subclass"], template["Quality"]
        if quality >= 6:
            return False        # the core's placeholder of empty references (Martin Fury)
        if 0 < row.get("Chance", 100) < 0.5:
            return False        # a world drop kept in the creature's own list, one kill in hundreds
        if cls in (2, 4):
            return quality >= 2
        if cls == 9:
            return quality >= 2
        if cls == 15:
            return quality >= 3 or sub in (2, 5)
        if cls == 12:
            return quality >= 3
        if cls == 10:
            return quality >= 3
        return quality >= 4


def faction_of(template):
    races = template["AllowableRace"]
    if races in (-1, 0):
        return 0
    masked = races & (ALLIANCE_RACES | HORDE_RACES)
    if masked and not masked & HORDE_RACES:
        return 1
    if masked and not masked & ALLIANCE_RACES:
        return 2
    return 0


def classes_of(template):
    """AllowableClass of an item for some classes only (retail's bit order: 1 << class - 1), else 0."""
    allowed = template["AllowableClass"]
    if allowed in (-1, 0) or allowed & 0x5FF == 0x5FF:
        return 0
    return allowed & 0x7FF


class Ability:
    def __init__(self, name):
        self.name = name
        self.spells = {}
        self.mask = 0
        self.ids = set()

    def base(self):
        return self.spells.get(0) or next(iter(sorted(self.spells.values())))


def abilities_of(entries, world, spells, raw):
    """A boss's abilities from its creatures' kits, one per spell name and text; `raw` collects every spell id they cast."""
    found = collections.OrderedDict()
    for entry in entries:
        kit = dict(world.kits.spells(entry))
        for spell, modes in sorted(kit.items()):
            if spell not in spells.row:
                continue
            raw.add(spell)
            raw.update(s for s in spells.difficulty.get(spell, ()) if s)
            if not spells.is_ability(spell):
                continue
            key = (norm(spells.name(spell)), norm(re.sub(r"\$\w+", "", spells.description(spell))))
            ability = found.get(key)
            if ability is None:
                ability = found[key] = Ability(spells.name(spell))
            ids = spells.difficulty.get(spell)
            if ids:
                for d in range(4):
                    if ids[d]:
                        ability.spells.setdefault(d, ids[d])
                        ability.ids.add(ids[d])
                ability.mask = 0xF
            elif modes:
                for d in modes:
                    ability.spells[d] = spell
                    ability.mask |= 1 << d
            else:
                ability.spells.setdefault(0, spell)
                ability.mask = 0xF
            ability.ids.add(spell)
    return list(found.values())


class Node:
    def __init__(self, kind, title, body="", ability=None, display=0, flags=0, mask=0xF, is_open=False):
        self.kind, self.title, self.body, self.ability, self.display = kind, title, body, ability, display
        self.flags, self.mask, self.open = flags, mask, is_open
        self.children = []


def link(spell, name):
    return "|cFF2959D3|Hspell:%d|h[%s]|h|r" % (spell, name)


class Rewriter:
    """Retail's text against a boss's kit: a piece that names only spells of the kit stays, the links the realm's."""

    def __init__(self, raw, abilities, spells, retail_names):
        self.spells = spells
        self.retail_names = retail_names
        self.by_id = {}
        self.by_name = {}
        for spell in sorted(raw):
            self.by_id[spell] = spell
            self.by_name.setdefault(norm(spells.name(spell)), spell)
        for ability in abilities:
            self.by_name[norm(ability.name)] = ability.base()

    def with_creature(self, creature, world):
        """This boss's spells and an add's: what the sections under that add may name."""
        other = Rewriter.__new__(Rewriter)
        other.spells, other.retail_names = self.spells, self.retail_names
        other.by_id, other.by_name = dict(self.by_id), dict(self.by_name)
        for spell in sorted(world.kits.spells(creature)):
            if spell in self.spells.row:
                other.by_id[spell] = spell
                other.by_name.setdefault(norm(self.spells.name(spell)), spell)
        return other

    def realm(self, retail_spell):
        """The realm's spell of a retail spell id: itself, or the kit's of its name; 0 for a spell no creature of this
        boss casts."""
        if retail_spell in self.by_id:
            return retail_spell
        name = self.retail_names.get(retail_spell)
        if name is None and retail_spell in self.spells.row:
            name = self.spells.name(retail_spell)
        return self.by_name.get(norm(name), 0) if name else 0

    def piece(self, text):
        out = text
        for m in re.finditer(r"\|Hspell:(\d+)[^|]*\|h\[([^\]]*)\]\|h", text):
            spell = self.realm(int(m.group(1)))
            if not spell:
                return None
            out = out.replace(m.group(0), "|Hspell:%d|h[%s]|h" % (spell, self.spells.name(spell)))
        for m in re.finditer(r"\$\{?\$?([1-9]\d*)[a-zA-Z]", text):
            spell = self.realm(int(m.group(1)))
            if not spell:
                return None
            out = out.replace(m.group(1), str(spell))
        return out

    def text(self, body):
        if not body:
            return ""
        parts = body.split("$bullet;")
        kept = [self.piece(p) for p in parts]
        out = kept[0] if kept[0] is not None else ""
        for piece in kept[1:]:
            if piece is not None and piece.strip():
                out += "$bullet;" + piece
        return out


def retail_nodes(root_id, sections, rewriter, abilities_by_spell, abilities_by_name, world, map_id, used, stats):
    """Retail's sections of an encounter that are the realm's boss's."""
    out = []
    section_id = root_id
    while section_id:
        s = sections[section_id]
        kind = s["Type"]
        under = rewriter
        if kind == 1:
            add = world.resolve(s["Title_lang"] or "", map_id)
            under = rewriter.with_creature(add, world) if add else rewriter
        children = retail_nodes(s["FirstChildSectionID"], sections, under, abilities_by_spell, abilities_by_name, world,
                                map_id, used, stats)
        node = None
        if kind == 2:
            # retail's older sections name their ability by title alone
            title = s["Title_lang"] or ""
            spell = rewriter.realm(s["SpellID"]) if s["SpellID"] else rewriter.by_name.get(norm(title), 0)
            if spell:
                stats["kept"] += 1
                ability = abilities_by_spell.get(spell) or abilities_by_name.get(norm(rewriter.spells.name(spell)))
                node = Node(2, rewriter.spells.name(spell), "", ability, 0, s["IconFlags"], ability.mask if ability else 0xF,
                            bool(s["Flags"] & 1))
                node.spell = ability.base() if ability else spell
                if ability:
                    used.add(id(ability))
                # a spell 3.3.5 gives no text: retail's, when it names only this boss's spells
                if not rewriter.spells.description(node.spell) and not rewriter.spells.aura(node.spell):
                    node.body = rewriter.text(s["BodyText_lang"] or "")
                # retail lists one ability twice, a rank under itself: its children stand for it
                kept = []
                for child in children:
                    if child.kind == 2 and getattr(child, "spell", 0) == node.spell:
                        kept += child.children
                    else:
                        kept.append(child)
                children = kept
            else:
                stats["dropped"] += 1
                stats["dropped_names"].append("%s: %s" % (stats["boss"], rewriter.retail_names.get(s["SpellID"], title)))
                children = [c for c in children if c.kind != 1]
        elif kind == 3:
            node = Node(3, s["Title_lang"], rewriter.text(s["BodyText_lang"] or ""), None, 0, s["IconFlags"], 0xF, False)
            if not node.body.strip() and not children and s["ParentSectionID"]:
                node = None
        else:
            title = s["Title_lang"] or ""
            creature = world.resolve(title, map_id) if kind == 1 else 0
            if kind == 1 and not creature:
                stats["dropped"] += 1
                children = []
            else:
                body = rewriter.text(s["BodyText_lang"] or "")
                if children or body.strip() or creature:
                    node = Node(kind, title, body, None, world.models.get(creature, 0), s["IconFlags"], 0xF, bool(s["Flags"] & 1))
        if node:
            node.children = children
            out.append(node)
        else:
            out += children
        section_id = s["NextSiblingSectionID"]
    return out


def boss_nodes(name, encounter, sections, rewriter, abilities, world, map_id, spells, stats):
    """The sections of a boss: retail's that match, then what the realm's kit has that they do not; an overview first."""
    by_spell = {}
    by_name = {}
    for ability in abilities:
        for spell in ability.ids:
            by_spell[spell] = ability
        by_name.setdefault(norm(ability.name), ability)
    used = set()
    nodes = []
    if encounter and encounter["FirstSectionID"]:
        nodes = retail_nodes(encounter["FirstSectionID"], sections, rewriter, by_spell, by_name, world, map_id, used, stats)
    nodes = [n for n in nodes if n.kind != 3 or n.body.strip() or n.children]
    rest = []
    for ability in abilities:
        if id(ability) not in used:
            stats["added"] += 1
            node = Node(2, ability.name, "", ability, 0, 0, ability.mask, False)
            node.spell = ability.base()
            rest.append(node)
    overview = [n for n in nodes if n.kind == 3]
    others = [n for n in nodes if n.kind != 3]
    if not overview:
        shown = collections.OrderedDict()

        def collect(group):
            for node in group:
                if node.kind == 2:
                    shown.setdefault(node.title, node.spell)
                collect(node.children)

        collect(others + rest)
        if shown:
            body = "%s fights with:" % name
            for title, spell in shown.items():
                text = spells.summary(spell)
                body += "$bullet;" + link(spell, title) + (": " + text if text else "") + chr(13) + chr(10)
        else:
            body = "%s fights with melee attacks alone: the realm gives this boss no spells." % name
        overview = [Node(3, "Overview", body)]
    return overview + others + rest


def flatten(nodes, encounter_id, parent, out):
    """Sections in retail's linked form; the first one's index."""
    first = None
    previous = None
    for node in nodes:
        index = len(out)
        row = {"node": node, "encounter": encounter_id, "parent": parent, "child": 0, "sibling": 0}
        out.append(row)
        if first is None:
            first = index
        if previous is not None:
            previous["sibling"] = SECTION_BASE + index
        previous = row
        if node.children:
            row["child"] = SECTION_BASE + flatten(node.children, encounter_id, SECTION_BASE + index, out)
    return first


def boss_order(rows):
    """A map's bosses in DungeonEncounter's order: the first difficulty's, a boss only another difficulty has after the one
    before it there."""
    ordered = []
    for difficulty in sorted({r["difficulty"] for r in rows}):
        previous = None
        for row in sorted((r for r in rows if r["difficulty"] == difficulty), key=lambda r: (r["order"], r["id"])):
            key = row["key"]
            if key not in ordered:
                ordered.insert(ordered.index(previous) + 1 if previous else 0, key)
            previous = key
    return ordered


def level_range(rows, is_raid):
    """LFGDungeons.dbc's suggested levels of a dungeon or a wing's rows: a raid its level."""
    if not rows:
        return 0, 0
    if is_raid:
        level = min(r["target"] or r["min"] for r in rows)
        return level, level
    return (min(r["tmin"] or r["target"] or r["min"] for r in rows), max(r["tmax"] or r["target"] or r["max"] for r in rows))


def generate():
    tables = retail_db2.Tables()
    realm_maps, realm_encounters, map_difficulties, lfg, realm_displays, realm_items = load_realm()
    world = World()
    spells = Spells()
    retail_names = {r["ID"]: r["Name_lang"] for r in tables["SpellName"]}

    instances = {r["ID"]: r for r in tables["JournalInstance"]}
    tier_of, tier_order = {}, {}
    for x in tables["JournalTierXInstance"]:
        if x["JournalTierID"] in TIERS and x["JournalInstanceID"] not in tier_of:
            tier_of[x["JournalInstanceID"]] = TIERS.index(x["JournalTierID"]) + 1
            tier_order[x["JournalInstanceID"]] = x["OrderIndex"]
    journal_encounters = list(tables["JournalEncounter"])
    by_instance = collections.defaultdict(list)
    for e in journal_encounters:
        by_instance[e["JournalInstanceID"]].append(e)
    difficulties = collections.defaultdict(set)
    for r in tables["JournalEncounterXDifficulty"]:
        difficulties[r["JournalEncounterID"]].add(r["DifficultyID"])
    journal_creatures = collections.defaultdict(list)
    for c in tables["JournalEncounterCreature"]:
        journal_creatures[c["JournalEncounterID"]].append(c)
    sections = {r["ID"]: r for r in tables["JournalEncounterSection"]}
    sections_of = collections.defaultdict(list)
    for r in sections.values():
        sections_of[r["JournalEncounterID"]].append(r)

    def credit_entry(de_id):
        kind, entry = world.credit.get(de_id, (None, 0))
        return entry if kind == 0 and entry in world.templates else 0

    # the realm's bosses: each boss of a map (its credited creature, else its name), its DungeonEncounter rows (one a
    # difficulty)
    bosses = collections.OrderedDict()
    by_map = collections.defaultdict(list)
    for e in sorted(realm_encounters, key=lambda e: (e["map"], e["difficulty"], e["order"], e["id"])):
        entry = credit_entry(e["id"])
        key = (e["map"], entry or norm(e["name"]))
        e["key"] = key
        boss = bosses.setdefault(key, {"map": e["map"], "name": e["name"], "order": e["order"], "ids": [], "rows": [],
                                       "entry": entry, "difficulties": set()})
        boss["ids"].append(e["id"])
        boss["rows"].append((e["difficulty"], e["id"]))
        boss["difficulties"].add(e["difficulty"])
        by_map[e["map"]].append(e)
    ordered_keys = {map_id: boss_order(rows) for map_id, rows in by_map.items()}
    for map_id, keys in ordered_keys.items():
        for n, key in enumerate(keys):
            bosses[key]["rank"] = n

    # the journal instances of each realm map
    map_instances = {}
    for map_id in by_map:
        if map_id in WINGS:
            map_instances[map_id] = [w[0] for w in WINGS[map_id]]
        elif map_id in INSTANCE_OF_MAP:
            map_instances[map_id] = [INSTANCE_OF_MAP[map_id]]
        else:
            same = [i for i in instances.values() if i["MapID"] == map_id]
            map_instances[map_id] = [i["ID"] for i in ([i for i in same if i["ID"] in tier_of] or same)]

    def is_original(e):
        if e["JournalInstanceID"] not in REBUILT:
            return True
        # retail's Timewalking-only copy of the original (an equal DungeonEncounter id is no proof: Zul'Gurub's Edge
        # of Madness and Cataclysm's Cache of Madness share theirs)
        return bool(e["Flags"] & 0x2) and difficulties[e["ID"]] == {TIMEWALKING}

    def rank(e):
        ids = {i for b in bosses.values() for i in b["ids"]}
        return (e["DungeonEncounterID"] not in ids, not (e["Flags"] & 0x2 and difficulties[e["ID"]] == {TIMEWALKING}),
                e["Flags"] & 0x2 != 0, e["ID"])

    # retail's encounter of each boss: names (and ALIASES) and DungeonEncounter ids for every boss first, then a
    # creature's name for those left (an encounter's add is no boss of its own)
    used_journal = set()
    found_of = {}
    for key, boss in bosses.items():
        candidates = [e for jid in map_instances[boss["map"]] for e in by_instance[jid] if is_original(e)]
        names = ALIASES.get(boss["name"], [boss["name"]])
        found = []
        for want in names:
            hits = sorted([e for e in candidates if norm(e["Name_lang"]) == norm(want)], key=rank)
            # faction twins share a name: both stay (the client shows the player's faction's)
            found += [e for e in hits if not (e["Flags"] & 0x2) or e is hits[0]] if hits else []
        if not found and boss["name"] not in ALIASES:
            found = sorted([e for e in candidates if e["DungeonEncounterID"] in boss["ids"]], key=rank)[:1]
        found_of[key] = [e for e in found if e["ID"] not in used_journal]
        used_journal.update(e["ID"] for e in found_of[key])
    for key, boss in bosses.items():
        if found_of[key] or boss["name"] in ALIASES:
            continue
        candidates = [e for jid in map_instances[boss["map"]] for e in by_instance[jid]
                      if is_original(e) and e["ID"] not in used_journal]
        found_of[key] = sorted([e for e in candidates
                                if any(norm(c["Name_lang"]) == norm(boss["name"]) for c in journal_creatures[e["ID"]])],
                               key=rank)[:1]
        used_journal.update(e["ID"] for e in found_of[key])

    out_instances = {}
    out_encounters = []
    out_creatures = []
    out_loot = []
    out_sections = []
    report = []
    stats = {"kept": 0, "dropped": 0, "added": 0, "dropped_names": []}
    no_loot, no_kit = [], []

    def wing_of(boss):
        wings = WINGS.get(boss["map"])
        if not wings:
            ids = map_instances[boss["map"]]
            return ids[0] if ids else INSTANCE_BASE + boss["map"]
        chosen = wings[0][0]
        for wing, _, first in wings:
            if boss["order"] >= first and 0 in boss["difficulties"]:
                chosen = wing
        return chosen

    def add_instance(instance_id, map_id):
        if instance_id in out_instances:
            return
        wing = next((w for w in WINGS.get(map_id, ()) if w[0] == instance_id), None)
        record = instances.get(instance_id)
        is_raid = realm_maps[map_id]["type"] == 2
        rows = lfg.get(map_id, [])
        if wing:
            rows = [r for r in rows if r["name"] == wing[1]] or rows
            name = wing[1]
        else:
            name = record["Name_lang"] if record else realm_maps[map_id]["name"]
        low, high = level_range(rows, is_raid)
        tier = tier_of.get(instance_id) or realm_maps[map_id]["expansion"] + 1
        lore = record["Description_lang"] if record else ""
        out_instances[instance_id] = {"id": instance_id, "map": map_id, "tier": tier, "raid": is_raid, "low": low, "high": high,
                                      "order": tier_order.get(instance_id, 1000), "name": name, "lore": lore or ""}

    for key in [k for map_id in sorted(ordered_keys) for k in ordered_keys[map_id]]:
        boss = bosses[key]
        map_id = boss["map"]
        if ALIASES.get(boss["name"]) == []:
            continue  # another boss's encounters are this one's (the Violet Hold's prisoners)
        raid = realm_maps[map_id]["type"] == 2
        entry = boss["entry"]
        instance_id = wing_of(boss)
        found = found_of[key]
        add_instance(instance_id, map_id)
        rows_of_realm = sorted(map_difficulties.get(map_id) or {0})
        name = NAMES.get(boss["name"], boss["name"])
        credit_name = world.templates.get(entry, {}).get("name", "")
        if credit_name and difflib.SequenceMatcher(None, norm(credit_name), norm(name)).ratio() > 0.75:
            name = credit_name

        # a found encounter of its own creature (the Violet Hold's prisoners, the two Argent Champions, the faction's
        # commander): its own loot and kit; any other encounter of several (faction twins) shares the boss's
        single = boss["name"] in ("First Prisoner", "Argent Champion", "Frozen Commander")
        for e in (found or [None]):
            encounter_id = e["ID"] if e else ENCOUNTER_BASE + boss["ids"][0]
            member_names = MEMBERS.get(boss["name"], [])
            if single and e:
                member_names = [e["Name_lang"]]
            members = []
            for n in member_names:
                c = world.resolve(n, map_id)
                if c and c not in members:
                    members.append(c)
            if entry and entry not in members and not single:
                members.insert(0, entry)
            if e and not single:
                pass
            portrait = list(members)
            extra_scene = {}
            if e:
                for c in sorted(journal_creatures[e["ID"]], key=lambda c: c["OrderIndex"]):
                    realm = world.resolve(c["Name_lang"], map_id)
                    if realm:
                        if realm not in portrait:
                            portrait.append(realm)
                        extra_scene.setdefault(realm, c)
            # the kit: the members' (a boss's adds are in its retail creatures when they cast what retail lists)
            raw = set()
            abilities = abilities_of(members or portrait[:1], world, spells, raw)
            adds = [c for c in portrait if c not in members]
            # the adds retail's sections name
            if e:
                for section in sections_of[e["ID"]]:
                    if section["Type"] == 1:
                        add = world.resolve(section["Title_lang"] or "", map_id)
                        if add and add not in members and add not in adds:
                            adds.append(add)
            extra_raw = set()
            abilities_of(adds, world, spells, extra_raw)
            # a rebuilt instance's retail text is a later fight's: there an add's spell counts only under that add
            rewriter = Rewriter(raw if e and e["JournalInstanceID"] in REBUILT else raw | extra_raw, abilities, spells, retail_names)

            display_name = (e["Name_lang"] if single and e else name)
            stats["boss"] = display_name
            nodes = boss_nodes(display_name, e, sections, rewriter, abilities, world, map_id, spells, stats)
            first = flatten(nodes, encounter_id, 0, out_sections)
            if not abilities and e is not None and not [n for n in nodes if n.kind == 2]:
                no_kit.append("%s (%s)" % (display_name, realm_maps[map_id]["name"]))
            elif not abilities and e is None:
                no_kit.append("%s (%s)" % (display_name, realm_maps[map_id]["name"]))

            where = next((world.positions[(c, map_id)] for c in (members + [entry])
                          if c and (c, map_id) in world.positions), (0.0, 0.0, 0.0))
            lore = (e["Description_lang"] or "") if e else ""
            lore = rewriter.text(lore) if "$" in lore else lore
            out_encounters.append({"id": encounter_id, "instance": e["JournalInstanceID"] if e and e["JournalInstanceID"] == instance_id
                                   else instance_id, "order": boss["rank"], "retail_order": e["OrderIndex"] if e else 0,
                                   "de": boss["ids"][0], "entry": entry or (members[0] if members else 0), "where": where,
                                   "first": SECTION_BASE + first, "name": display_name, "lore": lore, "map": map_id,
                                   # the faction retail shows it to, only where another encounter stands for the other faction
                                   "faction": (1 if e["Flags"] & 0x4 else 2 if e["Flags"] & 0x8 else 0) if e and len(found) > 1 else 0,
                                   # a boss with no row at the first difficulty is only met at the ones it has
                                   "mask": 0xF if 0 in boss["difficulties"] else sum(1 << d for d in boss["difficulties"])})

            # the list's portrait is the first creature's file (EncounterBossButtonMixin:Init); retail's row holding it can
            # be a creature the realm calls otherwise, or lists later, so it stands on our first row whichever matched
            boss_portrait = 0
            if e:
                boss_portrait = next((c["FileDataID"] for c in sorted(journal_creatures[e["ID"]], key=lambda c: c["OrderIndex"])
                                      if c["FileDataID"]), 0)

            for n, creature in enumerate(portrait[:9]):
                template = world.templates[creature]
                retail = extra_scene.get(creature)
                out_creatures.append({"encounter": encounter_id, "order": n + 1, "id": CREATURE_BASE + creature,
                                      "display": world.models.get(creature, 0), "creature": creature,
                                      "scene": (retail["UiModelSceneID"] if retail else 0) or 0,
                                      "icon": (retail["FileDataID"] if retail else 0) or (boss_portrait if n == 0 else 0),
                                      "name": template["name"],
                                      "lore": rewriter.text(retail["Description_lang"] or "") if retail else ""})

            # loot: each difficulty of the map this boss is fought at
            seen = {}
            looters = [c for c in members if c] or portrait[:1]
            for d in rows_of_realm:
                for creature in looters:
                    variant = world.variant(creature, d, raid)
                    loot_id = world.templates[variant]["lootid"] if variant in world.templates else 0
                    for item, row in world.drops(world.creature_loot, loot_id):
                        if world.shown(item, row) and item in realm_items:
                            seen.setdefault((item, d), row)
                for chest in CHESTS.get((map_id, boss["name"]), {}).get(d, ()):
                    template = world.objects.get(chest)
                    if not template:
                        report.append("chest %d of %s is not in the realm's gameobject_template" % (chest, boss["name"]))
                        continue
                    for item, row in world.drops(world.object_loot, template["Data1"]):
                        if world.shown(item, row) and item in realm_items:
                            seen.setdefault((item, d), row)
            if not seen:
                no_loot.append("%s (%s)" % (display_name, realm_maps[map_id]["name"]))
            for (item, d), row in seen.items():
                chance = row.get("Chance", 100) or 0
                out_loot.append({"encounter": encounter_id, "item": item, "difficulty": d,
                                 "faction": faction_of(world.items[item]), "rare": 1 if 0 < abs(chance) < 2 else 0,
                                 "classes": classes_of(world.items[item])})

    write(out_instances, out_encounters, out_creatures, out_sections, out_loot, tables, spells, world)
    print("%d instances, %d bosses (%d with retail's encounter, %d of the realm's alone), %d creatures, %d loot rows, "
          "%d sections" % (len(out_instances), len(out_encounters), sum(1 for e in out_encounters if e["id"] < ENCOUNTER_BASE),
                           sum(1 for e in out_encounters if e["id"] >= ENCOUNTER_BASE), len(out_creatures), len(out_loot),
                           len(out_sections)))
    print("retail ability sections kept %d, dropped as not this realm's %d; abilities the kit added %d"
          % (stats["kept"], stats["dropped"], stats["added"]))
    print("dropped:", "; ".join(stats["dropped_names"]))
    print("bosses without loot: %d: %s" % (len(no_loot), "; ".join(no_loot)))
    print("bosses without a spell: %d: %s" % (len(no_kit), "; ".join(no_kit)))
    for line in report:
        print("  " + line)
    return out_instances, out_encounters, out_loot


def write(out_instances, out_encounters, out_creatures, out_sections, out_loot, tables, spells, world):
    lines = ["// Generated by pipeline/tools/retail_journal.py: the adventure guide's journal, the realm's 3.3.5 content.",
             "// Do not edit.",
             "",
             "// instances: id, the realm's map, tier (1-3), raid, order in its tier, levels, name, lore",
             "static const JournalInstanceData kJournalInstances[] = {"]
    order = sorted(out_instances.values(), key=lambda i: (i["tier"], i["raid"], i["low"], i["high"], i["order"], i["id"]))
    for n, i in enumerate(order):
        lines.append("    { %d, %d, %d, %s, %d, %d, %d, %s, %s }," % (i["id"], i["map"], i["tier"], "true" if i["raid"] else "false",
                                                                     n, i["low"], i["high"], c_string(i["name"]), c_string(i["lore"])))
    lines += ["};", "",
              "// encounters: id (retail's, or %d + the realm's DungeonEncounter), instance, order, retail's order, the realm's"
              % ENCOUNTER_BASE,
              "// DungeonEncounter, the boss's creature, where it stands (x, y, z; 0 for nowhere), first section, faction (0 both,",
              "// 1 the Alliance's, 2 the Horde's), the realm's difficulties it is met at (bits), name, lore",
              "static const JournalEncounterData kJournalEncounters[] = {"]
    for e in out_encounters:
        lines.append("    { %d, %d, %d, %d, %d, %d, %.2ff, %.2ff, %.2ff, %d, %d, %d, %s, %s }," % (
            e["id"], e["instance"], e["order"], e["retail_order"], e["de"], e["entry"], e["where"][0], e["where"][1], e["where"][2],
            e["first"], e["faction"], e["mask"], c_string(e["name"]), c_string(e["lore"])))
    lines += ["};", "",
              "// creatures: encounter, order, id (%d + the realm's entry), the realm's display, entry, retail's model scene"
              % CREATURE_BASE,
              "// and portrait file (0 for none), name, lore",
              "static const JournalCreatureData kJournalCreatures[] = {"]
    for c in out_creatures:
        lines.append("    { %d, %d, %d, %d, %d, %d, %d, %s, %s }," % (c["encounter"], c["order"], c["id"], c["display"], c["creature"],
                                                                     c["scene"], c["icon"], c_string(c["name"]), c_string(c["lore"])))
    lines += ["};", "",
              "// sections, in retail's linked form: id (%d + index), encounter, parent, first child, next sibling, type" % SECTION_BASE,
              "// (0 header, 1 creature, 2 ability, 3 overview), the spell at the realm's difficulties 0-3, creature display, icon",
              "// flags, the difficulties it shows at (bit per the realm's difficulty), starts open, title, text (empty: the",
              "// spell's own, 3.3.5's Spell.dbc)",
              "static const JournalSectionData kJournalSections[] = {"]
    for n, row in enumerate(out_sections):
        node = row["node"]
        ability = node.ability
        ids = [0, 0, 0, 0]
        if node.kind == 2:
            base = getattr(node, "spell", 0)
            ids = [(ability.spells.get(d) if ability else 0) or base for d in range(4)]
        lines.append("    { %d, %d, %d, %d, %d, %d, { %d, %d, %d, %d }, %d, %d, %d, %s, %s, %s }," % (
            SECTION_BASE + n, row["encounter"], row["parent"], row["child"], row["sibling"], node.kind, ids[0], ids[1], ids[2], ids[3],
            node.display, node.flags, node.mask, "true" if node.open else "false", c_string(node.title), c_string(node.body)))
    lines += ["};", "",
              "// loot: encounter, item, the realm's difficulty (0-3), faction (0 both, 1 the Alliance's, 2 the Horde's), very rare, classes",
              "static const JournalLootData kJournalLoot[] = {"]
    for l in sorted(out_loot, key=lambda l: (l["encounter"], l["difficulty"], l["item"])):
        lines.append("    { %d, %d, %d, %d, %d, %d }," % (l["encounter"], l["item"], l["difficulty"], l["faction"], l["rare"], l["classes"]))
    lines += ["};", "",
              "// the items' names, as the realm's item_template spells them: the search reads these, and asks the realm for what it finds",
              "static const JournalItemData kJournalItems[] = {"]
    for item in sorted({l["item"] for l in out_loot}):
        lines.append("    { %d, %s }," % (item, c_string(world.items[item]["name"])))
    lines += ["};", ""]
    sets, set_specs, set_report = item_sets(tables, world)
    lines += ["// the loot journal's item sets: the realm's class sets (3.3.5's ItemSet.dbc, every item the realm's) -- set,",
              "// tier (1-3, its items' expansion in retail's ItemSparse), item level (the realm's), class mask (1 << class - 1)",
              "static const JournalItemSetData kJournalItemSets[] = {"]
    for s in sets:
        lines.append("    { %d, %d, %d, 0x%x }," % s)
    lines += ["};", "",
              "// their specializations (retail's ItemSpecOverride of their items); a set with none suits every one of its",
              "// classes'",
              "static const JournalItemSetSpecData kJournalItemSetSpecs[] = {"]
    for s in set_specs:
        lines.append("    { %d, %d }," % s)
    lines += ["};", ""]
    with open(OUT, "w", newline="\r\n", encoding="ascii") as f:
        f.write("\n".join(lines))
    print(set_report)


def item_sets(tables, world):
    """The loot journal's sets (C_LootJournal.GetItemSets): each set of the realm (3.3.5's ItemSet.dbc) whose items
    are all the realm's and are made for some classes only -- tier and arena sets; a set every class may wear is no
    class's set. Its tier is its items' expansion (retail's ItemSparse.ExpansionID, the realm's three), its item level
    the realm's items' highest, its specializations those retail names for its items (ItemSpecOverride)."""
    template = {entry: (r["AllowableClass"], r["ItemLevel"]) for entry, r in world.items.items()}
    expansion = {r["ID"]: r["ExpansionID"] for r in tables["ItemSparse"]}
    specs_of = collections.defaultdict(set)
    for r in tables["ItemSpecOverride"]:
        specs_of[r["ItemID"]].add(r["SpecID"])
    spec_class = {r["ID"]: r["ClassID"] for r in tables["ChrSpecialization"]}
    all_classes = 0x5FF  # 3.3.5's classes 1-11 (10 is none)
    d = dbc.Dbc.load(os.path.join(DBC, "ItemSet.dbc"))
    sets, set_specs, skipped = [], [], collections.Counter()
    for i in range(d.count):
        set_id = d.u32(i, 0)
        items = [d.u32(i, 18 + k) for k in range(17) if d.u32(i, 18 + k)]
        if not items or any(item not in template for item in items):
            skipped["an item the realm has not got"] += 1
            continue
        mask = 0
        for item in items:
            allowed = template[item][0] & all_classes
            mask |= all_classes if template[item][0] in (-1, 0) or allowed == all_classes else allowed
        if mask == all_classes or not mask:
            skipped["no class's"] += 1
            continue
        tiers = {expansion.get(item) for item in items} - {None}
        if not tiers or min(tiers) > 2:
            skipped["no expansion of the realm's"] += 1
            continue
        level = max(template[item][1] for item in items)
        sets.append((set_id, min(tiers) + 1, level, mask))
        for spec in sorted(set().union(*(specs_of[item] for item in items))):
            if mask & (1 << (spec_class.get(spec, 0) - 1)):
                set_specs.append((set_id, spec))
    sets.sort()
    by_tier = collections.Counter(s[1] for s in sets)
    return sets, set_specs, ("item sets: %d (tiers %s), %d set specializations; left out: %s"
                             % (len(sets), dict(sorted(by_tier.items())), len(set_specs), dict(skipped)))


def art_ids():
    """The retail art the journal shows (retail_game.py packs each as FileData/<id>.blp): the instances' backgrounds,
    buttons and lore pictures, the bosses' portraits -- of the journal JournalData.inc holds."""
    with open(OUT) as f:
        text = f.read()

    def block(name):
        start = text.index(name)
        return text[start:text.index("};", start)]

    instance_ids = {int(m.group(1)) for m in re.finditer(r"^\s*\{ (\d+), ", block("kJournalInstances"), re.M)}
    encounter_ids = {int(m.group(1)) for m in re.finditer(r"^\s*\{ (\d+), ", block("kJournalEncounters"), re.M)}
    tables = retail_db2.Tables()
    ids = set()
    for r in tables["JournalInstance"]:
        if r["ID"] in instance_ids:
            ids.update((r["BackgroundFileDataID"], r["ButtonFileDataID"], r["ButtonSmallFileDataID"], r["LoreFileDataID"]))
    for r in tables["JournalEncounterCreature"]:
        if r["JournalEncounterID"] in encounter_ids:
            ids.add(r["FileDataID"])
    ids.discard(0)
    return sorted(ids)


if __name__ == "__main__":
    generate()
