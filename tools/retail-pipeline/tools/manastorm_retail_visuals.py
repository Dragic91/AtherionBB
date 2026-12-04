"""Manastorm's spells against our client's retail visual layer (S3 review suggestion 6).

  python -I pipeline/tools/manastorm_retail_visuals.py                 writes docs/manastorm/data/assets_retail_visuals.tsv; exit 1 on a fault
  python -I pipeline/tools/manastorm_retail_visuals.py --mutate spell  a non-stock Manastorm spell put into the retail visual table (must fail)
  python -I pipeline/tools/manastorm_retail_visuals.py --mutate visual a Manastorm visual in the retail range left without its new id (must fail)

Our client gives a spell retail's look three ways (docs/ledger/LR55.md; client/WoW/Source/Retail/Visuals/SpellVisuals.cpp):
  1. `GiveSpellsRetailVisuals` rewrites the SpellVisualID of every spell `DBFilesClient\\Atherion\\RetailSpellVisual.dbc` names (spell id,
     retail visual id): only with `retailSpells` 1; with 0 (this build, for everyone) it is not called;
  2. our Spell appendices (`DBFilesClient\\Atherion\\Spell.N.dbc`: the 2,990 spells 3.3.5 never had) name retail visuals, kept with 0;
  3. any row whose SpellVisualID lies in a range our client synthesizes from retail (RETAIL_VISUAL_BASE 200000 + retail's ids, to
     395,626) is read as a retail visual wherever the engine tests `m_id >= RETAIL_VISUAL_BASE`.
The rule: no Manastorm spell gets a retail visual unless its row is Manastorm's own, authored by Ascension. So, for every Manastorm spell
row of the inventory (assets_dbc_rows.tsv, own): a non-stock id named by 1 or 2 is a fault (a stock 3.3.5 spell there is ours, the layer's
own business, and stays ours by 1b); a row naming a visual in range 3 is a fault unless the collision plan gives that visual a new id
outside every synthesized range (then the row is repointed to Ascension's visual under the new id).
"""
import argparse
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import manastorm_chain as mc  # noqa: E402
import paths  # noqa: E402

DATA = os.path.join(os.path.dirname(paths.ROOT), "docs", "manastorm", "data")
RETAIL_VISUAL = (200000, 200000 + 195626)


def rows(name):
    with open(os.path.join(DATA, name), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mutate", choices=["spell", "visual"])
    a = ap.parse_args()
    own = sorted({int(r["id"]) for r in rows("assets_dbc_rows.tsv") if r["table"] == "Spell" and r["own"] == "1"})
    plan = {(r["table"], int(r["id"])): r for r in rows("assets_dbc_collisions.tsv")}
    ours = mc.chain("ours")
    rsv = mc.Dbc(ours.read("DBFilesClient\\Atherion\\RetailSpellVisual.dbc"), "RetailSpellVisual")
    retail_table = {rsv.u32(i, 0): rsv.u32(i, 1) for i in range(rsv.count)}
    stock = set(mc.dbc("ours", "Spell").ids())
    appendix = {}
    for name, archive, t in mc.ours_appendices("Spell"):
        for i in range(t.count):
            appendix[t.u32(i, 0)] = "%s (%s)" % (name, os.path.basename(archive))
    if a.mutate == "spell":
        victim = next(s for s in own if s not in stock)
        retail_table[victim] = 1
        print("MUTATION spell: %d put into RetailSpellVisual.dbc" % victim)
    coa = mc.dbc("coa", "Spell")
    # a row the port builds (the mobility support rows, assets_built_spells.tsv) has no CoA row: its visuals are its template's
    template = {int(r["spell"]): int(r["template"]) for r in rows("assets_built_spells.tsv")}
    out, faults = [], []
    for s in own:
        i = coa.row(s)
        if i is None and s in template:
            i = coa.row(template[s])
        if i is None:
            faults.append("spell %d has no CoA Spell row and is no built row with a template" % s)
            continue
        if s in retail_table:
            ok = s in stock
            out.append({"spell": s, "way": "1 RetailSpellVisual.dbc", "detail": "retail visual %d (applied only with retailSpells 1)" % retail_table[s],
                        "verdict": "ours: a stock 3.3.5 spell, kept ours (1b)" if ok else "FAULT: a Manastorm spell the retail table would repaint"})
            if not ok:
                faults.append("spell %d is in RetailSpellVisual.dbc" % s)
        if s in appendix:
            p = plan.get(("Spell", s))
            new = int(p["proposed_id"]) if p and p["status"].startswith("collision") and p["proposed_id"] not in ("", "None") else None
            if new is not None and new != s and new not in appendix and new not in retail_table:
                out.append({"spell": s, "way": "2 Spell appendix", "detail": appendix[s],
                            "verdict": "Ascension's row under its new id %d (the collision plan; repoint, S5)" % new})
            else:
                out.append({"spell": s, "way": "2 Spell appendix", "detail": appendix[s], "verdict": "FAULT: our appendix row holds this id"})
                faults.append("spell %d is a row of our Spell appendix %s with no new id outside it" % (s, appendix[s]))
        for col in (131, 132):
            v = coa.u32(i, col)
            if RETAIL_VISUAL[0] <= v <= RETAIL_VISUAL[1]:
                p = plan.get(("SpellVisual", v))
                new = int(p["proposed_id"]) if p and p["proposed_id"] not in ("", "None") else None
                if a.mutate == "visual" and v == 203660:
                    new = None
                good = new is not None and not (RETAIL_VISUAL[0] <= new <= RETAIL_VISUAL[1]) and new != v
                out.append({"spell": s, "way": "3 visual in the retail range", "detail": "SpellVisualID[%d] %d -> %s" % (col - 131, v, new),
                            "verdict": "Ascension's visual under its new id (repoint, S5)" if good else "FAULT: read as a retail visual"})
                if not good:
                    faults.append("spell %d names visual %d in the retail range with no new id outside it" % (s, v))
    if a.mutate == "visual":
        print("MUTATION visual: 203660's new id dropped")
    if not a.mutate:
        with open(os.path.join(DATA, "assets_retail_visuals.tsv"), "w", encoding="utf-8", newline="\n") as f:
            f.write("spell\tway\tdetail\tverdict\n")
            for r in out:
                f.write("%(spell)s\t%(way)s\t%(detail)s\t%(verdict)s\n" % r)
    for x in faults[:20]:
        print("FAULT " + x)
    print("Manastorm spell rows %d (stock %d); touched by the retail layer: %d rows; faults %d" % (
        len(own), sum(1 for s in own if s in stock), len(out), len(faults)))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
