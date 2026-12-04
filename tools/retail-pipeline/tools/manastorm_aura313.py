"""Aura 313 (cast while moving) on our client: no spell of ours carries it, in the base table or any appendix, and what the client's grace
covers against the realm's (S3 review 2, finding 17).

  python -I pipeline/tools/manastorm_aura313.py            writes docs/manastorm/data/aura313.tsv; exit 1 on a fault
  python -I pipeline/tools/manastorm_aura313.py --mutate   one row of ours made to carry aura 313 in memory (must fail)

The client's grace (Ascension's hooks on the cast entry and on Spell_C_CancelCastingSpellByMovement, ported as two "Not in the original"
lines asking CGUnit_C::AffectedByAura(313, spell), Unit_C.cpp:16333) covers a spell only when one of the caster's 313 auras affects it:
SpellRec::IsAffectedBy (Spell_C.cpp:3671) asks the same spell family (SpellClassSet, word 208) and a class-flag word in common with the
aura effect's mask (words 122-124 for effect 0). The realm's (CoA Unit.cpp:6175 HasManastormMovementGrace, :4951 CanCastSpellWhileMoving,
Spell.cpp:3642 / :4515) covers every spell while the player in a scripted private instance has any of the seven mixtures 1300179-1300185.
"""
import argparse
import collections
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import manastorm_chain as mc  # noqa: E402
import paths  # noqa: E402

DATA = os.path.join(os.path.dirname(paths.ROOT), "docs", "manastorm", "data")
AURA = (95, 96, 97)
FAMILY, FLAGS = 208, (209, 210, 211)
CAST_TIME, INTERRUPT, CHANNEL_INTERRUPT, ATTR1 = 28, 31, 33, 5
SUPPORT_FAMILIES = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34,
                    35, 36, 37, 38}   # CoA's 36 support rows 1300400-1300435 (ManastormMobilityClient.cpp FAMILIES), appended by S5


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mutate", action="store_true")
    a = ap.parse_args()
    tables = [("DBFilesClient\\Spell.dbc (base)", mc.dbc("ours", "Spell"))] + [("%s (%s)" % (n, os.path.basename(arch)), t)
                                                                              for n, arch, t in mc.ours_appendices("Spell")]
    ct = mc.dbc("ours", "SpellCastTimes")
    cast_ms = {ct.u32(i, 0): ct.i32(i, 1) for i in range(ct.count)}
    rows, faults = [], []
    uncovered = collections.Counter()
    examples = collections.defaultdict(list)
    for name, t in tables:
        n313 = n312 = 0
        for i in range(t.count):
            auras = [t.u32(i, c) for c in AURA]
            if a.mutate and name.endswith("(base)") and i == 0:
                auras[0] = 313
            if 313 in auras:
                n313 += 1
                faults.append("%s row %d carries aura 313" % (name, t.u32(i, 0)))
            if 312 in auras:
                n312 += 1
            if name.endswith("(base)"):
                cast = cast_ms.get(t.u32(i, CAST_TIME), 0) > 0
                channeled = bool(t.u32(i, ATTR1) & 0x44)   # SPELL_ATTR1_CHANNELED_1 | _2
                moves = (t.u32(i, INTERRUPT) & 1) or (channeled and t.u32(i, CHANNEL_INTERRUPT) & 0x8)
                if (cast or channeled) and moves:
                    fam = t.u32(i, FAMILY)
                    flags = any(t.u32(i, c) for c in FLAGS)
                    if fam not in SUPPORT_FAMILIES:
                        k = "family %d (no support row)" % fam
                    elif not flags:
                        k = "family %d, no class flag (no mask word can meet it)" % fam
                    else:
                        k = "covered"
                    uncovered[k] += 1
                    if len(examples[k]) < 6:
                        examples[k].append("%d %s" % (t.u32(i, 0), t.str(i, 136)))
        rows.append({"table": name, "rows": t.count, "aura_313": n313, "aura_312": n312})
    if a.mutate:
        print("MUTATION: the base table's first row read as carrying aura 313")
    out = os.path.join(DATA, "aura313.tsv")
    if not a.mutate:
        with open(out, "w", encoding="utf-8", newline="\n") as f:
            f.write("kind\tname\trows\taura_313\taura_312\texamples\n")
            for r in rows:
                f.write("table\t%(table)s\t%(rows)d\t%(aura_313)d\t%(aura_312)d\t\n" % r)
            for k, n in sorted(uncovered.items(), key=lambda x: -x[1]):
                f.write("cast-interrupted-by-moving spells of ours\t%s\t%d\t\t\t%s\n" % (k, n, "; ".join(examples[k])))
    for x in faults[:10]:
        print("FAULT " + x)
    print("tables %d, rows %d; carrying aura 313: %d, aura 312: %d; our movement-interrupted casts: %s" % (
        len(rows), sum(r["rows"] for r in rows), sum(r["aura_313"] for r in rows), sum(r["aura_312"] for r in rows), dict(uncovered)))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
