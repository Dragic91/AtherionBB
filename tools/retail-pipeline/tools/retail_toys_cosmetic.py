"""The Toy Box holds cosmetics (the owner, 2026-11-01: "toys, drop all that are not cosmetics to player, like
transformation and cosmetics on player, drop all other useless shit").

  python tools/retail_toys_cosmetic.py      pipeline/retail/toys_cosmetic.tsv (read by retail_collections.py: the
                                            client's kRealmToys), out/retail_toys/cosmetic.md (counts, each toy's
                                            reason), the world's atherion_toys_cosmetic.sql (the dropped set)

A rule over retail's data, not a hand list: a toy stays only if using it changes how the user's own character looks.
Every spell a toy reaches counts (its use spell, what its effects trigger, its companions), DifficultyID 0's effects.
Kept, the first that holds:

  transform   aura 56 on the user, of a creature, or of misc value 0: the display is then retail's server's;
  size        aura 61 on the user;
  costume     the spell's or the item's own words say the user takes a look its effects do not show: retail's server
              script casts it (TEXT_LOOK);
  look        an aura on the user that lasts (LOOK_MIN_MS, or until cancelled), whose visual has an event from the aura's
              start to its end (StartEvent 7, EndEvent 8) on the aura's holder or caster, of a kit that shows on a
              unit: a model attached (the held and worn looks), a procedural (17: an item held or worn), a colour, a
              glow, a shadow, a dissolve, a clone (EffectType 1, 2, 7, 9, 11, 12, 15, 16, 17).

A look does not count when the same spell shows the toy is something else, so these are dropped even with a visual:
a meal (aura 20, 21, 84, 85), a ride (78, 241), a remote control (aura 321 or 37, the pets' controllers), a world
toy (the toy's own spell summons a creature or object, opens an area trigger or a scene, 28, 50, 76, 179, aura 395,
428, 430; or teleports, 252), a thrown thing (the use spell only launches a missile, effect 32: it lands on someone
else), furniture set around the user (FURNITURE, only models at no attachment), a channel (it is an act, not a look).
A target that is not the user cannot be a look: an enemy (6), a pet (5, 90), a critter (150), a creature by entry
(7, 8), a corpse. The user is target 1; or 21, 25, 57, which the user may pick as itself.

OVERRIDES holds what the spot check of every borderline toy found the rule wrong on, each with its reason.

The toys that hand out a look through a world object or an NPC (Barrel of Bandanas, Disposable Winter Veil Suits, the
Transmorpher Beacons) are world toys: what the user gets comes from a chest or an NPC retail's server runs.

A dropped toy's reason names what it is. The toy's name only labels that reason, it never decides keep or drop.
Dropped means out of the box: the item stays the realm's, an ordinary item that casts its spell; its toy record and
spells stay, and config Atherion.Wardrobe.Toys.CosmeticOnly = 0 brings the whole set back on realm and client.
"""
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402

LEDGER = os.path.join(paths.OUT, "retail_spells", "toys.json")
TSV = os.path.join(os.path.dirname(paths.OUT), "retail", "toys_cosmetic.tsv")
REPORT = os.path.join(paths.OUT, "retail_toys", "cosmetic.md")
SQL = os.path.join(paths.ROOT, "..", "server", "mod-atherion-wardrobe", "data", "sql", "db-world",
                   "atherion_toys_cosmetic.sql")

AURA_TRANSFORM, AURA_SCALE = 56, 61
USER_TARGETS = {1, 21, 25, 57}
LOOK_MIN_MS = 10000
LOOK_KIT_EFFECTS = {1, 2, 7, 9, 11, 12, 15, 16, 17}     # SpellVisualKitEffect.EffectType: RETAIL_RE.md's dispatcher
EVENT_AURA_START, EVENT_AURA_END = 7, 8
EVENT_TARGETS = {1, 2}                                  # caster, target (SpellVisuals.cpp's enum)
KIT_MODEL_ATTACH = 2
NO_ATTACHMENT = -1
AURAS_MEAL = {20, 21, 84, 85}
AURAS_RIDE = {78, 241}
AURAS_CONTROL = {321, 37}
AURAS_WORLD = {395, 428, 430}
EFFECTS_WORLD = {28, 50, 76, 179, 252}
EFFECT_MISSILE = 32
TEXT_LOOK = re.compile(
    r"\btransforms? (?:you|caster)\b|\btransforming into\b|\btransform into\b|\btransformations\b|"
    r"\btake on the\b.*\bappearance\b|\btake on the guise\b|\bdisguise yourself\b|\bchange your appearance to\b|"
    r"\bbecome a heroic statue\b|\bpossessed by\b|\byour breath\b|\bdon the wings\b", re.I)
FURNITURE = re.compile(r"chair|desk|stool|bench|table|shelf|rack|gravestone|book_open|blueprint", re.I)

# what reading every borderline toy found: item -> (class, why)
OVERRIDES = {
    188695: ("look", "Cranial Cooktop: a skillet worn on the head for 5 minutes; the object it places is the fire under it"),
    183856: ("look", "Meditation: the user floats in a sphere for a minute; a channel, but the look is the point"),
    141605: ("drop", "Flight Master's Whistle: the transform is the flight master it calls, not the user: utility"),
    # The owner's rule, non-working items get dropped (main session, 2026-11-02): measured by proofs/Z_toylooks.lua, their look is on
    # retail's realm alone, the creature in no table on disk. Listed with what is known: docs/systems/toys-without-looks.md
    86589: ("drop", "dead: cast and no look on this realm, retail's server script decides it"),
    103685: ("drop", "dead: cast and no look on this realm, retail's server script decides it"),
    118244: ("drop", "dead: cast and no look on this realm, retail's server script decides it"),
    119134: ("drop", "dead: cast and no look on this realm, retail's server script decides it"),
    120276: ("drop", "dead: cast and no look on this realm, retail's server script decides it"),
    122129: ("drop", "dead: cast and no look on this realm, retail's server script decides it"),
    127696: ("drop", "dead: cast and no look on this realm, retail's server script decides it"),
    166544: ("drop", "dead: cast and no look on this realm, retail's server script decides it"),
    166790: ("drop", "dead: cast and no look on this realm, retail's server script decides it"),
    200636: ("drop", "dead: cast and no look on this realm, retail's server script decides it"),
    200857: ("drop", "dead: cast and no look on this realm, retail's server script decides it"),
    202253: ("drop", "dead: cast and no look on this realm, retail's server script decides it"),
    206347: ("drop", "dead: cast and no look on this realm, retail's server script decides it"),
    208421: ("drop", "dead: cast and no look on this realm, retail's server script decides it"),
    226373: ("drop", "dead: cast and no look on this realm, retail's server script decides it"),
    245567: ("drop", "dead: cast and no look on this realm, retail's server script decides it"),
    35275: ("drop", "dead: an aura 56 of no creature, its display on retail's server"),
    79769: ("drop", "dead: an aura 56 of no creature, its display on retail's server"),
    115506: ("drop", "dead: an aura 56 of no creature, its display on retail's server"),
    128807: ("drop", "dead: an aura 56 of no creature, its display on retail's server"),
    166308: ("drop", "dead: an aura 56 of no creature, its display on retail's server"),
    208658: ("drop", "dead: an aura 56 of no creature, its display on retail's server"),
    235017: ("drop", "dead: an aura 56 of no creature, its display on retail's server"),
    249713: ("drop", "dead: an aura 56 of no creature, its display on retail's server"),
}

# the reason's label, by the first that holds. Only for the report: nothing here keeps or drops a toy
NAME_LABELS = (("hearthstone", r"Hearthstone|Hearthspore"), ("firework", r"Firework"), ("banner", r"Banner|Standard|Flag of|Pennant"),
               ("chair", r"Chair|Cushion|Bench|Love Seat|Beanbag|Pelt|Pillow|Throne|Lounge"),
               ("pet", r"\bPet\b|Leash|Treat"), ("bobber", r"Bobber"), ("balloon", r"Balloon"), ("map", r"Scouting Map"),
               ("mount or boat", r"Raft|Dinghy|Skiff|Barge|Boat"), ("hologram", r"Holoviewer|Hologram"))


def labelled(name):
    for label, pattern in NAME_LABELS:
        if re.search(pattern, name):
            return label
    return None


def read_ledger():
    return json.load(open(LEDGER, encoding="utf-8"))


class Kits:
    """the looks a spell's visuals keep on a unit while its aura lasts"""

    def __init__(self, t):
        self.t = t
        self.by_spell = collections.defaultdict(list)
        for r in t["SpellXSpellVisual"]:
            if r["DifficultyID"] == 0:
                self.by_spell[r["SpellID"]].append(r["SpellVisualID"])
        self.events = collections.defaultdict(list)
        for r in t["SpellVisualEvent"]:
            if r["StartEvent"] == EVENT_AURA_START and r["EndEvent"] == EVENT_AURA_END and r["TargetType"] in EVENT_TARGETS:
                self.events[r["SpellVisualID"]].append(r["SpellVisualKitID"])
        self.effects = collections.defaultdict(list)
        for r in t["SpellVisualKitEffect"]:
            self.effects[r["ParentSpellVisualKitID"]].append(r)

    def looks(self, spell):
        """[(EffectType, attachment or None, kit effect id)] of `spell`'s aura visuals that show on a unit"""
        out = []
        for visual in self.by_spell.get(spell, []):
            for kit in self.events.get(visual, []):
                for e in self.effects.get(kit, []):
                    if e["EffectType"] not in LOOK_KIT_EFFECTS:
                        continue
                    attachment = None
                    if e["EffectType"] == KIT_MODEL_ATTACH:
                        row = self.t["SpellVisualKitModelAttach"].get(e["Effect"])
                        attachment = row["AttachmentID"] if row else None
                    out.append((e["EffectType"], attachment, e["Effect"]))
        return out

    def model_names(self, looks, names):
        out = []
        for kind, _, effect in looks:
            if kind == KIT_MODEL_ATTACH:
                row = self.t["SpellVisualKitModelAttach"].get(effect)
                name = row and self.t["SpellVisualEffectName"].get(row["SpellVisualEffectNameID"])
                if name:
                    out.append(os.path.basename(names.get(name["ModelFileDataID"], "")))
        return out


def closure(ledger, sid, seen):
    if sid in seen or str(sid) not in ledger:
        return seen
    seen.add(sid)
    for e in main_effects(ledger[str(sid)]):
        if e.get("EffectTriggerSpell"):
            closure(ledger, e["EffectTriggerSpell"], seen)
    for c in ledger[str(sid)].get("companions") or []:
        closure(ledger, c, seen)
    return seen


def main_effects(spell):
    return [e for e in spell["effects"] if e.get("DifficultyID", 0) == 0]


def on_user(effect):
    return effect["ImplicitTarget"][0] in USER_TARGETS


def lasts(spell):
    ms = spell.get("durationMs")
    return ms is None or ms == -1 or ms >= LOOK_MIN_MS


def classify(item, name, roots, ledger, kits, model_files, item_text):
    """(kept, class, why)"""
    if item in OVERRIDES:
        kind, why = OVERRIDES[item]
        return kind != "drop", ("read: " + kind) if kind != "drop" else "read", why
    spells = sorted({s for r in roots for s in closure(ledger, r, set())})
    # transform
    for sid in spells:
        for e in main_effects(ledger[str(sid)]):
            if e["EffectAura"] == AURA_TRANSFORM and on_user(e):
                creature = e["EffectMiscValue"][0]
                if creature:
                    return True, "transform", "aura 56 of creature %d, spell %d %s" % (creature, sid, ledger[str(sid)]["name"])
                return True, "transform", "aura 56 by retail's server (misc 0), spell %d %s" % (sid, ledger[str(sid)]["name"])
    # size
    for sid in spells:
        for e in main_effects(ledger[str(sid)]):
            if e["EffectAura"] == AURA_SCALE and on_user(e):
                return True, "size", "aura 61, spell %d %s" % (sid, ledger[str(sid)]["name"])
    # costume
    text = " ".join([item_text] + [ledger[str(r)].get("description") or "" for r in roots])
    words = TEXT_LOOK.search(text)
    if words:
        return True, "costume", "retail's server script: \"%s\", spell %d" % (words.group(0), roots[0])
    # look
    root_effects = {e["Effect"] for r in roots for e in main_effects(ledger[str(r)])}
    world_root = bool(root_effects & EFFECTS_WORLD)
    thrown = root_effects == {EFFECT_MISSILE}
    rejected = None
    for sid in spells:
        spell = ledger[str(sid)]
        auras = [e for e in main_effects(spell) if e["EffectAura"]]
        kinds = {e["EffectAura"] for e in auras}
        mine = [e for e in auras if on_user(e)]
        looks = kits.looks(sid)
        if not looks:
            continue
        if not mine:
            rejected = rejected or "its visual is on another unit (target %d)" % (auras[0]["ImplicitTarget"][0] if auras else 0)
        elif thrown:
            rejected = rejected or "thrown: it lands on someone else"
        elif not lasts(spell):
            rejected = rejected or "its visual lasts %d ms" % spell.get("durationMs", 0)
        elif kinds & AURAS_MEAL:
            rejected = rejected or "a meal"
        elif kinds & AURAS_RIDE:
            rejected = rejected or "a ride"
        elif kinds & AURAS_CONTROL:
            rejected = rejected or "a remote control"
        elif world_root or kinds & AURAS_WORLD or {e["Effect"] for e in main_effects(spell)} & EFFECTS_WORLD:
            rejected = rejected or "a world toy"
        else:
            models = [m for m, (_, attachment, _) in zip(kits.model_names(looks, model_files), [
                x for x in looks if x[0] == KIT_MODEL_ATTACH]) if attachment == NO_ATTACHMENT]
            attached = [x for x in looks if x[0] != KIT_MODEL_ATTACH or x[1] != NO_ATTACHMENT]
            if models and not attached and any(FURNITURE.search(m) for m in models):
                rejected = rejected or "furniture around the user"
                continue
            shown = sorted({("model at attachment %s" % a) if k == KIT_MODEL_ATTACH else ("kit effect %d" % k)
                            for k, a, _ in looks})
            return True, "look", "aura visual on the user, spell %d %s: %s" % (sid, spell["name"], ", ".join(shown[:3]))
    return False, dropped_label(name, roots, spells, ledger), rejected or "no look"


def dropped_label(name, roots, spells, ledger):
    label = labelled(name)
    if label:
        return label
    effects = {e["Effect"] for s in spells for e in main_effects(ledger[str(s)])}
    auras = {e["EffectAura"] for s in spells for e in main_effects(ledger[str(s)])}
    if 252 in effects:
        return "teleport"
    if effects & {50, 76}:
        return "world object"
    if 179 in effects or auras & AURAS_WORLD:
        return "world object"
    if 28 in effects:
        return "summon"
    if effects & {131, 132}:
        return "sound"
    return "utility"


def sql_str(s):
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def main():
    from retail_db2 import Tables
    from retail_items import listfile_names
    from retail_toys_dropped import read as read_unworkable
    t = Tables()
    ledger = read_ledger()
    kits = Kits(t)
    model_files = listfile_names("")
    unworkable = read_unworkable()
    roots = collections.defaultdict(list)
    for key, spell in ledger.items():
        for toy in spell.get("toys") or []:
            roots[toy["item"]].append(int(key))

    rows = []       # item, name, kept, class, why
    for toy in sorted(t["Toy"], key=lambda r: r["ItemID"]):
        item = toy["ItemID"]
        sparse = t["ItemSparse"].get(item)
        name = (sparse["Display_lang"] if sparse else "") or "Item %d" % item
        if item in unworkable or not sparse or item not in roots:
            rows.append((item, name, False, "not on the realm", "retail_toys_dropped.py"))
            continue
        kept, kind, why = classify(item, name, sorted(roots[item]), ledger, kits, model_files,
                                   sparse["Description_lang"] or "")
        rows.append((item, name, kept, kind, why))

    os.makedirs(os.path.dirname(TSV), exist_ok=True)
    with open(TSV, "w", encoding="utf-8", newline="\n") as f:
        f.write("# item\tkept\tclass\treason -- pipeline/tools/retail_toys_cosmetic.py\n")
        for item, _, kept, kind, why in rows:
            f.write("%d\t%d\t%s\t%s\n" % (item, kept, kind, why))

    on_realm = [r for r in rows if r[3] != "not on the realm"]
    kept_rows = [r for r in on_realm if r[2]]
    drop_rows = [r for r in on_realm if not r[2]]
    counts = collections.Counter(r[3] for r in rows)
    lines = ["# The Toy Box: what stays, what goes", "",
             "Generated by `pipeline/tools/retail_toys_cosmetic.py`; its docstring is the rule. Do not edit by hand.", "",
             "%d retail toys. On the realm: %d. Kept: %d. Dropped: %d. Not on the realm before this rule: %d." % (
                 len(rows), len(on_realm), len(kept_rows), len(drop_rows), len(rows) - len(on_realm)), "",
             "| class | toys |", "|---|---:|"]
    for kind, count in counts.most_common():
        lines.append("| %s | %d |" % (kind, count))
    lines += ["", "| item | name | kept | class | reason |", "|---|---|---|---|---|"]
    for item, name, kept, kind, why in rows:
        lines.append("| %d | %s | %s | %s | %s |" % (item, name.replace("|", "/"), "yes" if kept else "no", kind,
                                                     why.replace("|", "/")))
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")

    values = ",\n".join("(%d,%s)" % (item, sql_str(kind)) for item, _, _, kind, _ in drop_rows)
    with open(os.path.normpath(SQL), "w", encoding="utf-8", newline="\n") as f:
        f.write("-- The Toy Box holds cosmetics: the toys that are not, out of it (pipeline/tools/retail_toys_cosmetic.py, its\n"
                "-- report pipeline/out/retail_toys/cosmetic.md). Read by the wardrobe module's catalogue while\n"
                "-- Atherion.Wardrobe.Toys.CosmeticOnly is 1; atherion_toy keeps every toy, so 0 brings these back.\n")
        f.write("CREATE TABLE IF NOT EXISTS `atherion_toy_dropped` (\n  `item` INT UNSIGNED NOT NULL,\n"
                "  `class` VARCHAR(32) NOT NULL DEFAULT '' COMMENT 'what the toy is',\n  PRIMARY KEY (`item`)\n"
                ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='toys out of the Toy Box while it holds cosmetics';\n")
        f.write("DELETE FROM `atherion_toy_dropped`;\n")
        f.write("INSERT INTO `atherion_toy_dropped` (`item`,`class`) VALUES\n%s;\n" % values)
    print("\n".join(lines[4:6 + 2 + len(counts)]))


def read():
    """{item: kept} of the classification (empty before the tool has run)"""
    if not os.path.exists(TSV):
        return {}
    with open(TSV, encoding="utf-8") as f:
        return {int(p[0]): p[1] == "1" for p in (line.split("\t") for line in f if line.strip() and not line.startswith("#"))}


if __name__ == "__main__":
    main()
