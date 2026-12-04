"""Every aspect of retail's spells, recorded for porting them (the toys' first, every class spell later).

  python tools/retail_spell_ledger.py toys            the toys' items and their spells
  python tools/retail_spell_ledger.py spells <id> ... those spells

For each spell everything retail's tables say of it -- name, subtext, description, aura text; its misc row
(attributes, school, cast time, duration, range, speed, icons); cooldowns, categories, aura options (stacks, procs),
power costs, levels, reagents, required equipment, casting requirements, aura restrictions, target restrictions,
interrupts, shapeshift, class options, labels; every effect (index, type, aura, base points, misc values, targets,
radius, trigger spell, period, chain targets, item, mechanic) and its visuals (SpellXSpellVisual) -- and how each
effect and aura stands against 3.3.5's (AzerothCore's enums by number: the same name, a 3.3.5 number with another
name, or past 3.3.5's last). Written to out/retail_spells/<set>.json and a summary <set>.md.
"""
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402

AC = os.path.join(os.path.dirname(paths.ROOT) if hasattr(paths, "ROOT") else os.path.join(__import__("paths").WORKSPACE),
                  "azerothcore-wotlk")
AC = os.path.join(__import__("paths").WORKSPACE, "azerothcore-wotlk")
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "retail_spells")

CREATE_ITEM_EFFECTS = (24, 157)    # SPELL_EFFECT_CREATE_ITEM, _CREATE_ITEM_2 (the same numbers in both)
EFFECT_DUMMY, AURA_DUMMY, AURA_TRANSFORM, EFFECT_SUMMON = 3, 4, 56, 28
# the Flags of Victory (a dummy at the corpses of enemy players in front of the user, as 3.3.5's Taunt Flag Targeting
# 51640): each its Taunt Flag, the one placing the flag at its target's spot (target 87, as 3.3.5's 52605 that
# AzerothCore's spell_the_flag_of_ownership casts) -- by the flag's name (Warlord's 238893, Breaker's, Forged,
# Galactic), the two plain Flags of Victory by their spells' ids (inferred)
FLAG_TOYS = {176897: 177736, 177739: 177740, 177759: 177760, 396058: 396061, 457156: 457165, 1272178: 1272188}
AURA_OVERRIDE_SPELLS = 293          # SPELL_AURA_OVERRIDE_SPELLS (the same number in both): misc value an OverrideSpellData

# the tables keyed by SpellID (DifficultyID 0 rows first) and what of each is recorded
PER_SPELL = ["SpellMisc", "SpellCooldowns", "SpellCategories", "SpellAuraOptions", "SpellLevels", "SpellReagents",
             "SpellEquippedItems", "SpellCastingRequirements", "SpellAuraRestrictions", "SpellTargetRestrictions",
             "SpellInterrupts", "SpellShapeshift", "SpellClassOptions"]


def ac_enum(path, prefix, total):
    """AzerothCore's enum names by number (3.3.5's)"""
    names = {}
    text = open(path, encoding="utf-8", errors="replace").read()
    for m in re.finditer(r"\b(%s[A-Z0-9_]+)\s*=\s*(\d+)" % prefix, text):
        value = int(m.group(2))
        if value < total and value not in names:
            names[value] = m.group(1)
    return names


def main():
    from retail_db2 import Tables
    from retail_items import game_table
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return
    t = Tables()
    effects_335 = ac_enum(os.path.join(AC, "src", "server", "shared", "SharedDefines.h"), "SPELL_EFFECT_", 165)
    auras_335 = ac_enum(os.path.join(AC, "src", "server", "game", "Spells", "Auras", "SpellAuraDefines.h"), "SPELL_AURA_", 317)
    spell_335 = game_table("Spell")
    known = {spell_335.u32(i, 0) for i in range(spell_335.count)}
    items_335 = game_table("Item")
    known_items = {items_335.u32(i, 0) for i in range(items_335.count)}

    # which spells, and for toys their items
    owner = {}
    if args[0] == "toys":
        name = "toys"
        link = collections.defaultdict(list)
        for r in t["ItemXItemEffect"]:
            link[r["ItemID"]].append(r["ItemEffectID"])
        item_effects = t["ItemEffect"]
        for toy in t["Toy"]:
            for eid in link.get(toy["ItemID"], []):
                e = item_effects.get(eid)
                if e and e["SpellID"]:
                    owner.setdefault(e["SpellID"], []).append({"toy": toy["ID"], "item": toy["ItemID"],
                        "trigger": e["TriggerType"], "charges": e["Charges"], "cooldown": e["CoolDownMSec"],
                        "categoryCooldown": e["CategoryCoolDownMSec"], "category": e["SpellCategoryID"],
                        "itemInGame": toy["ItemID"] in known_items, "source": toy["SourceTypeEnum"],
                        "flags": toy["Flags"]})
        wanted = sorted(owner)
    else:
        name = "spells-" + "-".join(args[1:4])
        wanted = [int(a) for a in args[1:]]

    # spells their effects trigger are recorded too (a toy's spell often casts another that does the work), the use
    # spells of the items they create (a toy's starfish thrown, its offering kit opened), and the spells of the
    # override bars their auras put up (a costume's punch, a camera's filters), and the spells of the gameobjects
    # they summon and those objects' linked traps (a tea set's cup, a campfire's warmth: TDB's templates,
    # retail_transforms.py tdb)
    from retail_transforms import EFFECTS_SUMMON_OBJECT, OBJECTS_TSV, object_spells, object_traps, tdb_objects
    objects = tdb_objects() if os.path.exists(OBJECTS_TSV) else {}

    def object_closure(entry, out):
        row = objects.get(entry)
        if row and entry not in out:
            out.add(entry)
            for trap in object_traps(row):
                object_closure(trap, out)
        return out

    # a toy whose spell is only a dummy, without a visual, does its work by retail's server script, which is not
    # retail's to read: its companions -- the spells of its name that transform or summon (Falanaar Echo's echoes,
    # Firim's specimens) -- are recorded and cast by the realm in its stead (inferred: mod-atherion-wardrobe's
    # spell_atherion_toy_companion, one at random)
    by_name = collections.defaultdict(list)
    for r in t["SpellName"]:
        by_name[r["Name_lang"]].append(r["ID"])
    visual_spells = {r["SpellID"] for r in t["SpellXSpellVisual"]}
    companions = {}

    def dummy_only(sid):
        effects = [e for e in by_spell.get(sid, []) if e["DifficultyID"] == 0]
        return bool(effects) and all(e["Effect"] == EFFECT_DUMMY or e["EffectAura"] == AURA_DUMMY for e in effects)             and not any(e["EffectTriggerSpell"] for e in effects) and sid not in visual_spells

    def does_work(sid):
        return any(e["DifficultyID"] == 0 and (e["Effect"] == EFFECT_SUMMON or e["EffectAura"] == AURA_TRANSFORM)
                   for e in by_spell.get(sid, []))

    names_table = t["SpellName"]
    overrides = t["OverrideSpellData"]
    by_spell = collections.defaultdict(list)
    for r in t["SpellEffect"]:
        by_spell[r["SpellID"]].append(r)
    item_spells = collections.defaultdict(list)
    for r in t["ItemXItemEffect"]:
        e = t["ItemEffect"].get(r["ItemEffectID"])
        if e and e["SpellID"]:
            item_spells[r["ItemID"]].append(e["SpellID"])
    queue = list(wanted)
    seen = set()
    while queue:
        s = queue.pop()
        if s in seen:
            continue
        seen.add(s)
        if s in FLAG_TOYS:
            companions[s] = [FLAG_TOYS[s]]
            queue.append(FLAG_TOYS[s])
        elif s in owner and dummy_only(s):
            name_of = names_table.get(s)
            mine = [x for x in by_name.get(name_of["Name_lang"] if name_of else "", []) if x != s and does_work(x)]
            if mine:
                companions[s] = sorted(mine)
                queue.extend(x for x in mine if x not in seen)
        for e in by_spell.get(s, []):
            if e["EffectTriggerSpell"] and e["EffectTriggerSpell"] not in seen:
                queue.append(e["EffectTriggerSpell"])
            if e["Effect"] in CREATE_ITEM_EFFECTS and e["EffectItemType"]:
                queue.extend(x for x in item_spells.get(e["EffectItemType"], []) if x not in seen)
            if e["EffectAura"] == AURA_OVERRIDE_SPELLS:
                bar = overrides.get((e.get("EffectMiscValue") or [0])[0])
                queue.extend(x for x in (bar["Spells"] if bar else []) if x and x not in seen)
            if e["Effect"] in EFFECTS_SUMMON_OBJECT and (e.get("EffectMiscValue") or [0])[0]:
                for entry in object_closure(e["EffectMiscValue"][0], set()):
                    queue.extend(x for x in object_spells(objects[entry]) if x not in seen)

    tables = {}
    for table in PER_SPELL + ["SpellPower", "SpellLabel", "SpellXSpellVisual"]:
        rows = collections.defaultdict(list)
        for r in t[table]:
            if r.get("SpellID") in seen:
                rows[r["SpellID"]].append(r)
        tables[table] = rows
    names = t["SpellName"]
    texts = t["Spell"]
    cast_times, durations, ranges, radii = t["SpellCastTimes"], t["SpellDuration"], t["SpellRange"], t["SpellRadius"]

    ledger = {}
    effect_use = collections.Counter()
    aura_use = collections.Counter()
    for sid in sorted(seen):
        n = names.get(sid)
        text = texts.get(sid) or {}
        entry = {"id": sid, "name": n["Name_lang"] if n else "", "subtext": text.get("NameSubtext_lang", ""),
                 "description": text.get("Description_lang", ""), "auraDescription": text.get("AuraDescription_lang", ""),
                 "inGame": sid in known, "toys": owner.get(sid, []), "triggered": sid not in owner and args[0] == "toys",
                 "companions": companions.get(sid, [])}
        for table, rows in tables.items():
            mine = sorted(rows.get(sid, []), key=lambda r: r.get("DifficultyID", 0))
            if mine:
                entry[table] = [{k: v for k, v in r.items() if k not in ("SpellID",)} for r in mine]
        misc = (entry.get("SpellMisc") or [{}])[0]
        if misc:
            ct = cast_times.get(misc.get("CastingTimeIndex"))
            du = durations.get(misc.get("DurationIndex"))
            ra = ranges.get(misc.get("RangeIndex"))
            entry["castTimeMs"] = ct["Base"] if ct else 0
            entry["durationMs"] = du["Duration"] if du else 0
            entry["range"] = [ra["RangeMin"], ra["RangeMax"]] if ra else None
        entry["effects"] = []
        for e in sorted(by_spell.get(sid, []), key=lambda r: (r["DifficultyID"], r["EffectIndex"])):
            rec = {k: v for k, v in e.items() if k not in ("SpellID",)}
            rad = [radii.get(x) for x in (e.get("EffectRadiusIndex") or [])]
            rec["radius"] = [r["Radius"] if r else 0 for r in rad]
            effect, aura = e["Effect"], e["EffectAura"]
            rec["effect335"] = effects_335.get(effect, "past 3.3.5" if effect >= 165 else "unnamed in 3.3.5")
            rec["aura335"] = (auras_335.get(aura, "past 3.3.5" if aura >= 317 else "unnamed in 3.3.5")) if aura else ""
            effect_use[(effect, rec["effect335"])] += 1
            if aura:
                aura_use[(aura, rec["aura335"])] += 1
            entry["effects"].append(rec)
        ledger[sid] = entry

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name + ".json"), "w", encoding="utf-8") as f:
        json.dump(ledger, f, indent=1, default=str)
    lines = ["# Retail spells: %s" % name, "",
             "%d spells (%d named, %d triggered by them); %d already in the game's Spell.dbc." % (
                 len(ledger), len(wanted), len(ledger) - len(wanted), sum(1 for e in ledger.values() if e["inGame"]))]
    if args[0] == "toys":
        toys = {o["toy"]: o for v in owner.values() for o in v}
        lines.append("%d toys, %d of whose items the game has." % (len(toys), sum(1 for o in toys.values() if o["itemInGame"])))
    lines += ["", "## Effects (retail number, 3.3.5's name: uses)", ""]
    lines += ["- %d %s: %d" % (k[0], k[1], v) for k, v in sorted(effect_use.items(), key=lambda kv: -kv[1])]
    lines += ["", "## Auras (retail number, 3.3.5's name: uses)", ""]
    lines += ["- %d %s: %d" % (k[0], k[1], v) for k, v in sorted(aura_use.items(), key=lambda kv: -kv[1])]
    with open(os.path.join(OUT, name + ".md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines[:4]))
    print("%s: %d spells recorded" % (os.path.join(OUT, name + ".json"), len(ledger)))


if __name__ == "__main__":
    main()
