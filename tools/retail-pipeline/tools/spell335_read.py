"""LR55's client read: every effect a cast made on a client (its Logs/EffectGeom.log, spells/geom_walk.lua with spells/rev335_list.lua) against stock 3.3.5's data for its spell: the
kit it came from is one of 3.3.5's own (an id under RETAIL_KIT_BASE) and of the spell's own visual (SpellVisual's kits), and the model file is one that visual's kits name (their
effects and attached models, the missile's model). Prints a row per spell and the faults; exit status the faults' count.

  python -I pipeline/tools/spell335_read.py <EffectGeom.log> [spell ...]
"""
import collections
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from retail_items import game_table  # noqa: E402

RETAIL_KIT_BASE = 300000
VISUAL_KITS = (1, 2, 3, 4, 5, 6, 14, 15, 22, 23, 24, 25)     # precast, cast, impact, state, state done, channel, caster impact, target impact, missile targeting, instant / impact / persistent area
KIT_EFFECTS = range(3, 15)                                    # head .. right weapon, the three specials, world
MISSILE_MODEL = 8


def norm(name):
    name = (name or "").replace("/", "\\").lower()
    base = name.rsplit("\\", 1)[-1]
    return re.sub(r"\.(mdx|mdl|m2)$", "", base)


class Stock:
    """3.3.5's own tables as the client's chain gives them (Spell.dbc's 49,839 rows and its visuals)"""

    def __init__(self):
        self.spell = game_table("Spell")
        self.visual = game_table("SpellVisual")
        self.kit = game_table("SpellVisualKit")
        self.attach = game_table("SpellVisualKitModelAttach")
        self.name = game_table("SpellVisualEffectName")
        self.spells = self.spell.index()
        self.visuals = self.visual.index()
        self.kits = self.kit.index()
        self.names = self.name.index()
        self.attaches = collections.defaultdict(list)
        for i in range(self.attach.count):
            self.attaches[self.attach.u32(i, 1)].append(self.attach.u32(i, 2))

    def file_of(self, name_id):
        i = self.names.get(name_id)
        return norm(self.name.str(i, 2)) if i is not None else None

    def closure(self, spell_id):
        """(the visual ids, the kit ids, the model files) of a spell's own two visuals"""
        i = self.spells.get(spell_id)
        if i is None:
            return set(), set(), set()
        visuals = {self.spell.u32(i, 131), self.spell.u32(i, 132)} - {0}
        kits, files = set(), set()
        for v in visuals:
            j = self.visuals.get(v)
            if j is None:
                continue
            files.add(self.file_of(self.visual.u32(j, MISSILE_MODEL)))
            for col in VISUAL_KITS:
                k = self.visual.u32(j, col)
                if k and k in self.kits:
                    kits.add(k)
        for k in kits:
            r = self.kits[k]
            for col in KIT_EFFECTS:
                files.add(self.file_of(self.kit.u32(r, col)))
            for name_id in self.attaches.get(k, ()):
                files.add(self.file_of(name_id))
        files.discard(None)
        return visuals, kits, files


def read_log(path):
    rows = []
    with open(path, encoding="latin-1") as f:
        for line in f:
            if not line.startswith("G|"):
                continue
            fields = dict(part.split("=", 1) for part in line.rstrip("\n").split("|")[1:] if "=" in part)
            rows.append(fields)
    return rows


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    path = sys.argv[1]
    wanted = {int(a) for a in sys.argv[2:]}
    stock = Stock()
    rows = read_log(path)
    seen = collections.defaultdict(lambda: {"effects": 0, "kits": set(), "files": set(), "faults": []})
    for row in rows:
        try:
            spell = int(row.get("spell", "0"))
            kit = int(row.get("kit", "0"))
        except ValueError:
            continue
        if wanted and spell not in wanted:
            continue
        s = seen[spell]
        s["effects"] += 1
        # a missile's row names no kit (k=M, kit -1): its file is the visual's missile model, judged with the rest
        if kit > 0:
            s["kits"].add(kit)
        f = norm(row.get("file", ""))
        if f:
            s["files"].add(f)
    faults = 0
    for spell in sorted(seen):
        if spell == 0:
            # no spell: the game's own special effects (the mount poof, MOUNTPOOF), judged against s_specialUnitEffectIDs by hand
            print("no spell: %d effects, kits %s, files %s" % (seen[0]["effects"], sorted(seen[0]["kits"]), sorted(seen[0]["files"])))
            continue
        visuals, kits, files = stock.closure(spell)
        s = seen[spell]
        retail_kits = sorted(k for k in s["kits"] if k >= RETAIL_KIT_BASE)
        foreign_kits = sorted(k for k in s["kits"] if k < RETAIL_KIT_BASE and k not in kits)
        foreign_files = sorted(f for f in s["files"] if f not in files)
        bad = []
        if retail_kits:
            bad.append("retail kits %s" % retail_kits)
        if foreign_kits:
            bad.append("kits not of its 3.3.5 visual %s" % foreign_kits)
        if foreign_files:
            bad.append("files not of its 3.3.5 visual %s" % foreign_files)
        faults += len(bad)
        print("%s spell %d: visual %s, %d effects read, kits %s, files %s%s" % ("FAULT" if bad else "ok", spell, sorted(visuals), s["effects"], sorted(s["kits"]), sorted(s["files"]),
                                                                          ("; " + "; ".join(bad)) if bad else ""))
    for spell in sorted(wanted - set(seen)):
        print("none read: spell %d (visual %s)" % (spell, sorted(stock.closure(spell)[0])))
    print("%d spells read, %d faults" % (len(seen), faults))
    return faults


if __name__ == "__main__":
    sys.exit(min(main(), 100))
