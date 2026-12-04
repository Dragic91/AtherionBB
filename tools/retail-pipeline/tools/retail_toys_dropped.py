"""The toys the realm cannot make work, left out of the Toy Box (Aleksa, 2026-10-29: "drop the one not compatible or
missing logic"): pipeline/retail/toys_dropped.tsv, read by retail_toys.py (the realm's atherion_toy) and
retail_collections.py (the client's kRealmToys).

  python tools/retail_toys_dropped.py

A toy is dropped when what it does is not retail's data to port:
  * its spell is a dummy without a visual and without companions (retail's server script does its work: the
    Loot-A-Rangs, Honorary Brewmaster Keg, Flip It, Hunter's Call ...);
  * it places a gameobject TrinityCore's TDB 1210 has not sniffed (the pillows, the tea sets' cousins ...);
  * it creates loot no spell_loot_template holds (Conjure Familiar, the Ogre Brewing Kit, the Steamy Romance Novel Kit);
  * its item has no spell on use (the Stormforged Grapple Launcher).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402

LEDGER = os.path.join(paths.OUT, "retail_spells", "toys.json")
DROPPED = os.path.join(os.path.dirname(paths.OUT), "retail", "toys_dropped.tsv")
EFFECT_DUMMY, AURA_DUMMY = 3, 4
EFFECTS_SUMMON_OBJECT = (50, 76)
EFFECTS_CREATE_ITEM = (24, 157)


def ac_scripted():
    """the spells AzerothCore's world binds a script to (spell_script_names: 3.3.5's Flag of Ownership, Throw ...)"""
    import re
    path = os.path.join(os.path.join(__import__("paths").WORKSPACE), "azerothcore-wotlk", "data", "sql", "base", "db_world",
                        "spell_script_names.sql")
    text = open(path, encoding="utf-8", errors="replace").read()
    return {abs(int(m)) for m in re.findall(r"\((-?\d+),\s*'", text)}


def dropped():
    """{item: reason} of the toys the realm cannot make work"""
    from retail_db2 import Tables
    from retail_transforms import ac_objects, tdb_objects
    t = Tables()
    ledger = json.load(open(LEDGER, encoding="utf-8"))
    visual_spells = {r["SpellID"] for r in t["SpellXSpellVisual"]}
    objects = ac_objects() | set(tdb_objects())
    loot_spells = set()     # the spells spell_loot_template holds (AzerothCore's world; none of the toys' retail ones)
    scripted = ac_scripted()
    out = {}

    def closure(sid, seen):
        """a spell and every spell its effects trigger, of the ledger"""
        if sid in seen or str(sid) not in ledger:
            return seen
        seen.add(sid)
        for e in ledger[str(sid)]["effects"]:
            if e.get("EffectTriggerSpell"):
                closure(e["EffectTriggerSpell"], seen)
        for c in ledger[str(sid)].get("companions") or []:
            closure(c, seen)
        return seen

    for key, spell in ledger.items():
        sid = int(key)
        for toy in spell.get("toys") or []:
            effects = [e for e in spell["effects"] if e.get("DifficultyID", 0) == 0]
            if effects and not spell.get("companions") and sid not in visual_spells and sid not in scripted and all(
                    e["Effect"] == EFFECT_DUMMY or e["EffectAura"] == AURA_DUMMY for e in effects) \
                    and not any(e["EffectTriggerSpell"] for e in effects):
                out[toy["item"]] = "a dummy without a visual or companions: retail's server script"
                continue
            for s in closure(sid, set()):
                for e in ledger[str(s)]["effects"]:
                    if e.get("DifficultyID", 0):
                        continue
                    if e["Effect"] in EFFECTS_SUMMON_OBJECT and e["EffectMiscValue"][0] \
                            and e["EffectMiscValue"][0] not in objects:
                        out[toy["item"]] = "its gameobject %d unsniffed (TDB 1210)" % e["EffectMiscValue"][0]
                    elif e["Effect"] in EFFECTS_CREATE_ITEM and not e["EffectItemType"] and s not in loot_spells:
                        out[toy["item"]] = "its loot (spell %d) unsniffed" % s
    with_spell = {toy["item"] for spell in ledger.values() for toy in spell.get("toys") or []}
    for row in t["Toy"]:
        if row["ItemID"] not in with_spell:
            out.setdefault(row["ItemID"], "its item has no spell on use")
    return out


def main():
    out = dropped()
    os.makedirs(os.path.dirname(DROPPED), exist_ok=True)
    with open(DROPPED, "w", encoding="utf-8", newline="\n") as f:
        f.write("# item\treason -- the toys left out of the Toy Box (pipeline/tools/retail_toys_dropped.py)\n")
        for item in sorted(out):
            f.write("%d\t%s\n" % (item, out[item]))
    print("%s: %d toys dropped" % (DROPPED, len(out)))


def read():
    """the dropped toys' items (empty before the tool has run)"""
    if not os.path.exists(DROPPED):
        return set()
    with open(DROPPED, encoding="utf-8") as f:
        return {int(line.split("\t")[0]) for line in f if line.strip() and not line.startswith("#")}


if __name__ == "__main__":
    main()
