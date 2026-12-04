"""Agent 1's spell set against the client's: the same spells, both ways (S3 review 2 follow-up).

  python -I pipeline/tools/manastorm_spell_set.py                    exit 1 on a fault
  python -I pipeline/tools/manastorm_spell_set.py --mutate client    one of agent 1's spells dropped from the client's rows (must fail)
  python -I pipeline/tools/manastorm_spell_set.py --mutate server    one appended client spell dropped from agent 1's set (must fail)
  python -I pipeline/tools/manastorm_spell_set.py --mutate renumber  a renumbered spell appended by the client under its old id (must fail)
  python -I pipeline/tools/manastorm_spell_set.py --mutate required  a spell the design requires dropped from the client's rows (must fail)
  python -I pipeline/tools/manastorm_spell_set.py --mutate adjusted  one of agent 1's adjusted references given another new id (must fail)

Agent 1's set is `spell_append.tsv` alone (every Manastorm spell the migrations append as a new row); a spell agent 1 renumbered is listed
under its new id with its CoA id in the "old id" column, and the client's row for it must be appended under that new id
(`assets_dbc_collisions.tsv` proposed_id). The client's set is the walk's own Spell rows (`assets_dbc_rows.tsv`) that are appended:
status absent or collision in `assets_dbc_collisions.tsv`. A stock spell our table already has, or keeps ours (same, kept-ours), is used by
Manastorm but appended by neither, and is listed apart. Faults: a spell of agent 1's set with no appended client row, and an appended client
row agent 1's set lacks.

The design's spells (`spell_required.tsv`, agent 1: every spell the design or the architecture names, S3 review 3 finding 1): one marked
"appended" (or "appended as <id>") must be an appended client row under that id; one marked "ours" must be a row of our client's own Spell
table (its base file or an appendix), not appended. Either missing on the client's side is a fault.

The references agent 1 adjusts (S3 review 4): where an appended spell names a row the client's collision plan moves, and the realm reads
that column too (SpellVisual[0] 131, SpellIconID 133, ActiveIconID 134, DurationIndex 40), `spell_append.tsv`'s client and realm rows say
"field N (...) old -> new (Table moved ...)". Each new id must be the plan's (`assets_dbc_collisions.tsv` proposed_id for that table and
old id), and every such reference of an appended spell must be adjusted: the realm and the client name one id.
"""
import argparse
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths  # noqa: E402
import manastorm_chain as mc  # noqa: E402

DATA = os.path.join(os.path.dirname(paths.ROOT), "docs", "manastorm", "data")


def rows(name):
    path = os.path.join(DATA, name)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


ADJUSTED = {131: "SpellVisual", 133: "SpellIcon", 134: "SpellIcon", 40: "SpellDuration"}
ADJ = re.compile(r"field (\d+) \(([^)]*)\) (\d+) -> (\d+) \((\w+)")


def adjustments(mutate=False):
    """Agent 1's adjusted references against the collision plan, both ways. Returns (faults, the number of adjusted references read)."""
    moved = {(r["table"], int(r["id"])): int(r["proposed_id"]) for r in rows("assets_dbc_collisions.tsv")
             if r["status"].startswith("collision") and r["proposed_id"] not in ("", "None")}
    coa = mc.dbc("coa", "Spell")
    built = {int(r["spell"]): int(r["template"]) for r in rows("assets_built_spells.tsv")}
    faults, count, first, listing = [], 0, True, []
    for r in rows("spell_append.tsv"):
        if not r["spell"].isdigit():
            continue
        sid = int(r["spell"])
        old_id = next((v.strip() for k, v in r.items() if k and k.startswith("old id") and v and v.strip().isdigit()), "")
        src = int(old_id) if old_id else sid
        for side in ("client row", "realm row"):
            said = {}
            for m in ADJ.finditer(r.get(side) or ""):
                field, old, new, table = int(m.group(1)), int(m.group(3)), int(m.group(4)), m.group(5)
                if mutate and first:
                    new += 1
                    first = False
                    print("MUTATION adjusted: spell %d %s field %d now names %d" % (sid, side, field, new))
                said[field] = (old, new, table)
                count += 1
                want = moved.get((table, old))
                listing.append([sid, side, field, table, old, new, want if want is not None else "not moved",
                                "equal" if want == new else "DIFFERS"])
                if want is None:
                    faults.append("spell %d %s: field %d %d -> %d, but the plan does not move %s %d" % (sid, side, field, old, new, table, old))
                elif want != new:
                    faults.append("spell %d %s: field %d %d -> %d, the plan moves %s %d to %d" % (sid, side, field, old, new, table, old, want))
            i = coa.row(src) if coa.row(src) is not None else coa.row(built.get(sid, -1))
            if i is None or "mobility_rows" in (r.get(side) or ""):
                continue
            for field, table in ADJUSTED.items():
                v = coa.u32(i, field)
                if (table, v) in moved and field not in said:
                    faults.append("spell %d %s: field %d names %s %d, which the plan moves to %d, and is not adjusted" % (
                        sid, side, field, table, v, moved[(table, v)]))
    if not mutate:
        with open(os.path.join(DATA, "spell_adjusted_refs.tsv"), "w", encoding="utf-8", newline="\n") as f:
            f.write("\t".join(["spell", "side", "field", "table", "CoA id", "agent 1's new id", "the plan's new id", "verdict"]) + "\n")
            for row in listing:
                f.write("\t".join(map(str, row)) + "\n")
    return faults, count


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mutate", choices=["client", "server", "renumber", "required", "adjusted"])
    a = ap.parse_args()
    # agent 1's set, as Ascension's (CoA) ids, each with the id it is appended under: a renumbered spell is listed under its new id with
    # its CoA id in the "old id" column
    server = {}
    for r in rows("spell_append.tsv"):
        if not r["spell"].isdigit():
            continue
        old = next((v.strip() for k, v in r.items() if k and k.startswith("old id") and v and v.strip().isdigit()), "")
        server[int(old) if old else int(r["spell"])] = int(r["spell"])
    plan = {int(r["id"]): r for r in rows("assets_dbc_collisions.tsv") if r["table"] == "Spell"}
    status = {i: r["status"] for i, r in plan.items()}
    own = {int(r["id"]) for r in rows("assets_dbc_rows.tsv") if r["table"] == "Spell" and r["own"] == "1"}
    client = {i: int(plan[i]["proposed_id"]) for i in own if status.get(i, "").startswith(("absent", "collision"))}
    used_stock = sorted(i for i in own if i not in client)
    if a.mutate == "client":
        victim = sorted(set(server) & set(client))[0]
        del client[victim]
        print("MUTATION client: spell %d dropped from the client's appended rows" % victim)
    if a.mutate == "server":
        victim = sorted(client)[0]
        server.pop(victim, None)
        print("MUTATION server: spell %d dropped from spell_append.tsv" % victim)
    if a.mutate == "renumber":
        victim = next(i for i in sorted(server) if server[i] != i)
        client[victim] = victim
        print("MUTATION renumber: the client's row %d appended under its old id instead of %d" % (victim, server[victim]))
    required = []
    for r in rows("spell_required.tsv"):
        if not r["spell"].strip().isdigit():
            continue
        how = r["in the append set"]
        as_id = int(how.split("appended as ")[1].split()[0]) if "appended as " in how else int(r["spell"])
        required.append((int(r["spell"]), "ours" if how.startswith("ours") else "appended", as_id, r["named by"]))
    if a.mutate == "required":
        victim = next(x for x in required if x[1] == "appended")
        client = {k: v for k, v in client.items() if v != victim[2]}
        print("MUTATION required: spell %d (required by %s) dropped from the client's appended rows" % (victim[0], victim[3][:50]))
    ours_ids = set(mc.dbc("ours", "Spell").ids())
    for _name, _archive, d in mc.ours_appendices("Spell"):
        ours_ids |= set(d.ids())
    appended_as = set(client.values())
    req_faults = []
    for sid, kind, as_id, by in required:
        if kind == "appended" and as_id not in appended_as:
            req_faults.append("spell %d is required (%s) as appended row %d, which the client does not append" % (sid, by[:60], as_id))
        if kind == "ours" and sid not in ours_ids:
            req_faults.append("spell %d is required (%s) as a spell of ours, which our client's Spell table lacks" % (sid, by[:60]))
    faults = ["spell %d is in agent 1's set but has no appended client row (%s)" % (i, status.get(i, "not reached by the client walk"))
              for i in sorted(set(server) - set(client))]
    faults += ["spell %d is an appended client row agent 1's set lacks" % i for i in sorted(set(client) - set(server))]
    # the id each is appended under must be agent 1's: a renumbered spell carries its new id in the client's plan as in agent 1's tables
    faults += ["spell %d is appended by agent 1 as %d but by the client as %d" % (i, server[i], client[i])
               for i in sorted(set(server) & set(client)) if server[i] != client[i]]
    faults += req_faults
    adj_faults, adjusted = adjustments(a.mutate == "adjusted")
    faults += adj_faults
    for f in faults[:30]:
        print("FAULT " + f)
    moved = sorted((i, n) for i, n in server.items() if i != n)
    print("agent 1's set %d (%d under a new id: %s); the client's appended rows %d; equal, same id %d; Manastorm uses %d stock spells of ours "
          "(appended by neither: %s); the design's spells %d (%d appended, %d ours), %d missing on the client's side; adjusted references %d, "
          "%d not the plan's; faults %d" % (
              len(server), len(moved), ", ".join("%d -> %d" % m for m in moved), len(client), sum(1 for i in server if client.get(i) == server[i]),
              len(used_stock), ",".join(map(str, used_stock)), len(required), sum(1 for x in required if x[1] == "appended"),
              sum(1 for x in required if x[1] == "ours"), len(req_faults), adjusted, len(adj_faults), len(faults)))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
