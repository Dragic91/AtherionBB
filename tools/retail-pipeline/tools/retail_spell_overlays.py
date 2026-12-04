"""Spell activation overlays for the client (C_SpellActivationOverlay, SPELL_ACTIVATION_OVERLAY_*): writes
client/WoW/Source/Retail/Game/Hud/SpellOverlayRows.inc.

Mainline's SpellActivationOverlay.db2 has 11 rows with a spell 3.3.5 has. Cataclysm Classic's (wago.tools, build 4.4.2.60895), the same
table of the same era of spells, has them: pass that table's CSV. Its class masks are checked here against 3.3.5's own Spell.dbc: the
row's mask must name, among spells players learn (SkillLineAbility), what the row's aura is for. ADAPTED below are 3.3.5's own auras the
table has no row for, or whose mask names another spell in 3.3.5, each with the reason.

  python -I retail_spell_overlays.py <cata csv> [out]
  python -I retail_spell_overlays.py pack <archive>      the art at FileData\\<id>.blp
"""
import csv
import glob
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import storm  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROOT = REPO
while not os.path.isdir(os.path.join(ROOT, "retail", "wow-ui-source")):
    ROOT = os.path.dirname(ROOT)
DATA = ROOT + "/Azeroth Core Client/Data"
LOCATION = {0: 0, 1: 0, 3: 1, 4: 3, 5: 6, 6: 5, 8: 2, 9: 9, 11: 4, 12: 10, 116: 7, 118: 8, 119: 11}  # ScreenLocation.ID -> ScreenLocationType

# (aura, art, ScreenLocation.ID, minimum stacks, mask 0, 1, 2, why). Art by name in the listfile
ADAPTED = [
    (44401, 449486, 9, 0, 0x800, 0, 0, "Missile Barrage: 3.3.5's aura; the table's is 79683, a spell 3.3.5 lacks. Art arcane_missiles"),
    (53817, 450927, 4, 5, 0x1 | 0x2 | 0x40 | 0x80 | 0x100, 0, 0, "Maelstrom Weapon at 5: the table's 60349 is never on a 3.3.5 shaman"),
    (63167, 0, 0, 0, 0, 0x80, 0, "Decimation: Soul Fire lit, no art in the table"),
    (52437, 449493, 9, 0, 0x20000000, 0, 0, "Sudden Death: 3.3.5's lights Execute; the table's mask names Colossus Smash, which 3.3.5 lacks"),
    (59578, 450913, 9, 0, 0x40000000, 0x2, 0, "The Art of War: 3.3.5's makes Flash of Light instant as well as Exorcism; the table's mask has Exorcism alone"),
    (56453, 450926, 4, 0, 0x800, 0x80000000, 0, "Lock and Load: 3.3.5's frees Arcane Shot as well as Explosive Shot; the table's mask has Explosive Shot alone"),
]
# A row's mask replaced by the aura's effect masks in 3.3.5's Spell.dbc, where Cataclysm's flags had moved
FROM_AURA = {44544}
SKIP = {5143, 79683, 60349}


def dbc(name):
    data = None
    for path in sorted(glob.glob(DATA + "/*.MPQ") + glob.glob(DATA + "/enUS/*.MPQ")):
        try:
            archive = storm.Archive(path.replace("/", chr(92)))
        except OSError:
            continue
        inner = "DBFilesClient" + chr(92) + name
        if archive.has(inner):
            data = archive.read(inner)
        archive.close()
    return data


def table(name):
    d = dbc(name)
    _, rec, fields, size, _ = struct.unpack("<4s4I", d[:20])
    rows = [struct.unpack("<%dI" % fields, d[20 + i * size:20 + (i + 1) * size]) for i in range(rec)]
    return rows, d[20 + rec * size:]


def main(path, out):
    spells, strs = table("Spell.dbc")
    by = {v[0]: v for v in spells}

    def text(off):
        return strs[off:strs.index(b"\0", off)].decode("latin-1") if off < len(strs) else ""
    name_col = next(j for j, x in enumerate(by[64385]) if 0 < x < len(strs) and text(x) == "Spinning")
    fam_col = next(j for j, x in enumerate(by[11366]) if x == 0x400000) - 1
    abilities, _ = table("SkillLineAbility.dbc")
    learned = {a[2] for a in abilities}
    names = {}
    for sid in learned:
        v = by.get(sid)
        if v and (v[fam_col + 1] or v[fam_col + 2] or v[fam_col + 3]):
            names.setdefault(v[fam_col], []).append(v)

    def lit(aura, mask):
        hit = []
        for v in names.get(by[aura][fam_col], []):
            if (v[fam_col + 1] & mask[0]) or (v[fam_col + 2] & mask[1]) or (v[fam_col + 3] & mask[2]):
                n = text(v[name_col])
                if n not in hit:
                    hit.append(n)
        return hit

    rows = {}
    for r in csv.DictReader(open(path, encoding="utf-8")):
        sid, kind = int(r["SpellID"]), int(r["TriggerType"])
        mask = [int(r["IconHighlightSpellClassMask_%d" % i]) & 0xFFFFFFFF for i in range(3)]
        art = int(r["OverlayFileDataID"])
        if sid not in by or sid in SKIP or kind not in (0, 1) or not (art or any(mask)):
            continue
        rows[sid] = dict(spell=sid, art=art, loc=LOCATION.get(int(r["ScreenLocationID"]), 0), color=int(r["Color"]) & 0xFFFFFFFF,
                         scale=float(r["Scale"]), kind=kind, stacks=0, mask=mask, why="Cataclysm Classic's row")
    for sid, art, loc, stacks, m0, m1, m2, why in ADAPTED:
        rows[sid] = dict(spell=sid, art=art, loc=LOCATION[loc], color=0xFFFFFFFF, scale=1.0, kind=2 if stacks else 0, stacks=stacks,
                         mask=[m0, m1, m2], why="ADAPTED " + why)
    with open(out, "w", encoding="utf-8", newline="\n") as o:
        o.write("// Written by pipeline/tools/retail_spell_overlays.py. spell, art, ScreenLocationType, color ARGB, scale, TriggerType, stacks, masks\n")
        for sid, r in sorted(rows.items()):
            hit = lit(sid, r["mask"])
            print(sid, text(by[sid][name_col]), "kind", r["kind"], "art", r["art"], "->", hit[:8])
            o.write("{ %d, %d, %d, 0x%08Xu, %.3ff, %d, %d, { 0x%Xu, 0x%Xu, 0x%Xu } },  // %s: %s. %s\n" % (
                sid, r["art"], r["loc"], r["color"], r["scale"], r["kind"], r["stacks"], r["mask"][0], r["mask"][1], r["mask"][2],
                text(by[sid][name_col]), ", ".join(hit[:6]) or "no button", r["why"]))
    return rows


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "pack":
        import subprocess
        import re
        inc = os.path.join(REPO, "client/WoW/Source/Retail/Game/Hud/SpellOverlayRows.inc")
        arts = sorted({int(m) for m in re.findall(r"^\{ \d+, (\d+),", open(inc, encoding="utf-8").read(), re.M) if int(m)})
        sys.exit(subprocess.call([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "retail_files.py"), "pack", args[1]]
                                 + ["%d.blp" % a for a in arts]))
    main(args[0], args[1] if len(args) > 1 else os.path.join(REPO, "client/WoW/Source/Retail/Game/Hud/SpellOverlayRows.inc"))
