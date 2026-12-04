"""Manastorm's id blocks against our id allocators (S3 review 4, finding 2).

Our pipeline hands out new ids for some client tables through ledgers (`pipeline/ledger/<name>.tsv`, `retail_items.Ledger`): `get`
returns `max([floor] + [every id the ledger holds or the caller calls taken, >= floor]) + 1`, or a preferred id (retail's own) when
neither holds it. A ledger may feed several tables from one counter (`mounts.tsv`: creatures, spells, icons, models, displays,
abilities). A Manastorm block (`assets_id_ranges.tsv`: the rows that collide with ours, moved to new ids) inside a ledger's ids, or above
the next id a ledger would hand out for that table, would be handed out again by the next build. So every block is reserved in every
ledger whose allocator hands out that table's ids: one row per moved row, key `manastorm:<Table>:<CoA id>`, value its new id
(`assets_ledger_reservations.tsv`, the rows main writes into the ledgers).

  python -I pipeline/tools/manastorm_ledgers.py                     writes assets_ledger_reservations.tsv and assets_ledger_kept_ids.tsv;
                                                                    exit 1 on a fault
  python -I pipeline/tools/manastorm_ledgers.py --check             the same, nothing written
  python -I pipeline/tools/manastorm_ledgers.py --ledger-dir DIR    read the ledgers from DIR instead of pipeline/ledger
  python -I pipeline/tools/manastorm_ledgers.py --apply DIR         copy pipeline/ledger to DIR with the reservations added (a scratch
                                                                    copy: the check against it shows what main's rows make of it)
  python -I pipeline/tools/manastorm_ledgers.py --mutate X          (with --ledger-dir) one fault on purpose, must exit 1:
      overlap      a ledger feeding the first block holds one of its ids under another key
      unreserved   the first block's first reservation dropped from its ledger
      block        a block of a ledger-fed table put back at 9,104,000 (inside the mounts counter)

Faults: a block of a table some ledger feeds that overlaps an id that ledger holds under any other key; a block id at or above a feeding
ledger's next allocation for that table with no reservation there; a row kept under CoA's own id (no block) that a ledger could hand out
later -- at or above its next allocation, or a retail id its allocator prefers when free -- with no reservation there
(`assets_ledger_kept_ids.tsv`; reserved under its own id); a reservation whose value is not the row's id; the withdrawn Item block present.
"""
import argparse
import collections
import csv
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import manastorm_chain as mc  # noqa: E402
import paths  # noqa: E402

DATA = os.path.join(os.path.dirname(paths.ROOT), "docs", "manastorm", "data")
LEDGER_DIR = os.environ.get("MANASTORM_LEDGER_DIR") or os.path.join(paths.ROOT, "ledger")   # the variable: a scratch copy, for a test only

# table -> [(ledger, allocator sites, floor and taken as the allocator builds them, prefers retail's id)]
#   "base"         the table the client reads (DBFilesClient\<table>.dbc, never an appendix: retail_items.game_table)
#   "base+mounts:" that, and the ids the mounts ledger holds under keys of that prefix (retail_transforms.py:379-380)
#   int            a fixed floor and nothing taken
FEEDS = {
    "CreatureDisplayInfo": [
        ("mounts", "pipeline/tools/retail_mounts.py:441 (display:, floor and taken the base table, prefer retail's id)", "base", True),
        ("transforms", "pipeline/tools/retail_transforms.py:447 (display:, the base table and the mounts' displays, prefer retail's id)",
         "base+mounts:display:", True)],
    "CreatureModelData": [
        ("mounts", "pipeline/tools/retail_mounts.py:423 (model:, the base table, prefer retail's id)", "base", True),
        ("transforms", "pipeline/tools/retail_transforms.py:405 (model:, the base table and the mounts' models, prefer retail's id)",
         "base+mounts:model:", True),
        ("creatures", "pipeline/tools/retail_creatures.py:1083 (model:, floor MODEL_FLOOR 50,000 :340, nothing taken)", 50000, False)],
    "GameObjectDisplayInfo": [
        ("transforms", "pipeline/tools/retail_transforms.py:322 (objectdisplay:, the base table, prefer retail's id)", "base", True)],
    "SpellIcon": [
        ("mounts", "pipeline/tools/retail_mounts.py:416 (icon:, the base table)", "base", False),
        ("spell_icons", "pipeline/tools/retail_spells.py:613 (retail:, floor the base table's top :608, nothing taken)", "base-top", False)],
    "ItemDisplayInfo": [
        ("item_displays", "pipeline/tools/retail_items.py:462 (retail:, the base table) and pipeline/tools/retail_toys.py:138 (icon:, "
                          "the base table)", "base", False)],
    "Item": [
        ("items", "pipeline/tools/retail_items.py:471 and pipeline/tools/retail_toys.py:123 (the base table and the world's entries when "
                  "read, prefer retail's id)", "base", True)],
    "Spell": [
        ("mounts", "pipeline/tools/retail_mounts.py:389, :408 (flight, spell:; floor and taken the base table and the realm's Spell.dbc, "
                   "prefer the mount's SourceSpellID)", "base", "mount spells"),
        ("spell_parts", "pipeline/tools/retail_spells.py:657 (sid:k; floor PART_FLOOR 2,000,000 :112, nothing taken)", 2000000, False),
        # retail_spells.py ports a retail spell under retail's own id, no ledger asked (:652-653 values["ID"] = sid for a spell the game
        # has not; :633-651 replaces only a base row, never a Manastorm id): any retail spell id the base table lacks can be written there.
        # Its reservations go in spell_parts.tsv (the ledger retail_spells.py already opens), for a guard there to read
        ("spell_parts", "pipeline/tools/retail_spells.py:652-653 (a retail spell under its own id: values['ID'] = sid; no allocator, "
                        "only `known` = the ported ones and the base table :616-617)", "retail-own", True)],
}
WITHDRAWN = {"Item": "the three Item collisions are CoA's Scrolls of Fortune, not ported (MANASTORM_DATABASE_MIGRATIONS.md)"}
RETAIL_TABLE = {"CreatureDisplayInfo": "CreatureDisplayInfo", "CreatureModelData": "CreatureModelData",
                "GameObjectDisplayInfo": "GameObjectDisplayInfo", "Item": "Item", "Spell": "SpellName"}


def retail_id_set(table, prefer, cache):
    """The retail ids an allocator may take for `table`: the table's own retail rows, or (mounts) retail's mount spells."""
    key = prefer if isinstance(prefer, str) else table
    if key not in cache:
        import retail_db2
        t = retail_db2.Tables()
        if key == "mount spells":
            cache[key] = {r["SourceSpellID"] for r in t["Mount"].rows.values() if r["SourceSpellID"]}
        else:
            cache[key] = set(t[RETAIL_TABLE[table]].rows.keys())
    return cache[key]


def read_tsv(name):
    with open(os.path.join(DATA, name), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def read_ledger(folder, name):
    path = os.path.join(folder, name + ".tsv")
    out = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip() and not line.startswith("#"):
                    k, v = line.rstrip("\n").split("\t")
                    out[k] = int(v)
    return out


def ledger_names():
    return sorted({n for feeds in FEEDS.values() for n, _, _, _ in feeds})


def next_id(ledger, floor_kind, table, ledgers):
    """The id the allocator would hand out next for `table` (Ledger.get with no preference)."""
    base = mc.dbc("ours", table)
    base_ids = set(base.ids()) if base else set()
    if floor_kind == "retail-own":
        return 1 << 62   # no counter: the id is retail's own
    if isinstance(floor_kind, int):
        floor, taken = floor_kind, set()
    elif floor_kind == "base-top":
        floor, taken = max(base_ids), set()
    elif floor_kind.startswith("base+mounts:"):
        prefix = floor_kind[len("base+mounts:"):]
        taken = base_ids | {v for k, v in ledgers["mounts"].items() if k.startswith(prefix)}
        floor = max(taken)
    else:
        floor, taken = max(base_ids), base_ids
    used = set(ledger.values()) | taken
    return max([floor] + [v for v in used if v >= floor]) + 1


def blocks_of(ranges, collisions):
    """table -> [(CoA id, new id)] of the moved rows, and table -> (start, end) of its block."""
    moved = collections.defaultdict(list)
    for r in collisions:
        if r["status"].startswith("collision") and r["proposed_id"] not in ("", "None") and int(r["proposed_id"]) != int(r["id"]):
            moved[r["table"]].append((int(r["id"]), int(r["proposed_id"])))
    spans = {r["table"]: (int(r["range_start"]), int(r["range_end"])) for r in ranges if r["range_start"] not in ("", "None")}
    return moved, spans


def reservation_key(table, coa_id):
    return "manastorm:%s:%d" % (table, coa_id)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--ledger-dir", default=LEDGER_DIR)
    ap.add_argument("--apply", default=None)
    ap.add_argument("--mutate", choices=["overlap", "unreserved", "block", "retail-spell"])
    a = ap.parse_args()
    ranges, collisions = read_tsv("assets_id_ranges.tsv"), read_tsv("assets_dbc_collisions.tsv")
    moved, spans = blocks_of(ranges, collisions)
    if a.mutate == "block":
        t = next(t for t in sorted(FEEDS) if t in spans)
        n = spans[t][1] - spans[t][0]
        spans[t] = (9104000, 9104000 + n)
        moved[t] = [(c, 9104000 + k) for k, (c, _) in enumerate(sorted(moved[t]))]
        print("mutation block: %s's block put back at 9,104,000-%d" % (t, 9104000 + n))
    ledgers = {n: read_ledger(a.ledger_dir, n) for n in ledger_names()}
    first = next(t for t in sorted(FEEDS) if t in spans)
    if a.mutate == "overlap":
        name = FEEDS[first][0][0]
        ledgers[name]["mutation:another"] = spans[first][0]
        print("mutation overlap: ledger %s holds %d (in %s's block) under another key" % (name, spans[first][0], first))
    if a.mutate == "unreserved":
        name = FEEDS[first][0][0]
        coa, new = sorted(moved[first])[0]
        ledgers[name].pop(reservation_key(first, coa), None)
        print("mutation unreserved: %s dropped from ledger %s" % (reservation_key(first, coa), name))

    if a.mutate == "retail-spell":
        victim = next((k for k in sorted(ledgers["spell_parts"]) if k.startswith("manastorm:Spell:")
                       and int(k.split(":")[2]) < 2000000), None)
        if victim:
            ledgers["spell_parts"].pop(victim)
            print("mutation retail-spell: %s dropped from ledger spell_parts" % victim)

    faults, rows, kept = [], [], []
    for table in sorted(spans):
        if table in WITHDRAWN:
            faults.append("%s has a block (%d-%d), withdrawn: %s" % (table, spans[table][0], spans[table][1], WITHDRAWN[table]))
    for table, feeds in sorted(FEEDS.items()):
        if table not in spans or table in WITHDRAWN:
            continue
        lo, hi = spans[table]
        for name, site, floor_kind, _prefer in feeds:
            led = ledgers[name]
            mine = {reservation_key(table, c): n for c, n in moved[table]}
            # overlap: an id of the block the ledger holds under a key that is not this block's reservation of it
            # (a reservation of this table's own, manastorm:<Table>:..., is one of its ids: a row the plan moved before and no longer
            # moves leaves its id reserved, a hole of the block that nothing else takes)
            hits = sorted(v for k, v in led.items() if lo <= v <= hi and mine.get(k) != v and not k.startswith("manastorm:%s:" % table))
            if hits:
                faults.append("%s's block %d-%d overlaps %d ids ledger %s already holds (first %d): move it above the ledger's ids" % (
                    table, lo, hi, len(hits), name, hits[0]))
            nxt = next_id({k: v for k, v in led.items() if not k.startswith("manastorm:")}, floor_kind, table, ledgers)
            for coa, new in sorted(moved[table]):
                key = reservation_key(table, coa)
                rows.append({"ledger": name + ".tsv", "key": key, "our id": new, "table": table, "allocator": site,
                             "next allocation without it": nxt})
                if key in led and led[key] != new:
                    faults.append("ledger %s reserves %s as %d, the block gives %d" % (name, key, led[key], new))
                elif key not in led and new >= nxt:
                    faults.append("%s %d (CoA %d) is at or above ledger %s's next allocation for it (%d) and %s does not reserve it" % (
                        table, new, coa, name, nxt, name))
    # rows kept under CoA's id that a ledger could hand out later: above its next allocation, or a retail id its allocator prefers when
    # free; each is reserved in that ledger under its own id, as a block is
    retail_ids, next_full = {}, {}
    for r in collisions:
        table = r["table"]
        if table not in FEEDS or not r["status"].startswith("absent"):
            continue
        rid = int(r["proposed_id"] or r["id"])
        for name, site, floor_kind, prefer in FEEDS[table]:
            # the id Ledger.get hands out next, as it reads the ledger: every id it holds counts, but for this row's own reservation (a
            # reservation of a row below the counter would otherwise answer for itself)
            ck = (name, table)
            if ck not in next_full:
                next_full[ck] = next_id(ledgers[name], floor_kind, table, ledgers)
            nxt = next_full[ck]
            own = ledgers[name].get(reservation_key(table, rid))
            if own is not None and own + 1 == nxt:
                nxt = next_id({k: v for k, v in ledgers[name].items() if k != reservation_key(table, rid)}, floor_kind, table, ledgers)
            why = []
            if rid >= nxt:
                why.append("at or above the next allocation (%d)" % nxt)
            if prefer and table in RETAIL_TABLE:
                base = mc.dbc("ours", table)
                others = {v for k, v in ledgers[name].items() if k != reservation_key(table, rid)}
                if rid in retail_id_set(table, prefer, retail_ids) and rid not in set(base.ids()) and rid not in others:
                    why.append("a retail id the allocator prefers when free" if floor_kind != "retail-own" else
                               "a retail spell id retail_spells.py would port under its own id")
            if why and rid in {v for k, v in ledgers[name].items() if k.startswith("manastorm:") and k != reservation_key(table, rid)}:
                continue   # already reserved by main under a key of its own (spell_parts.tsv manastorm:9336100 = 2,000,073)
            if why:
                key = reservation_key(table, rid)
                kept.append({"table": table, "id": rid, "ledger": name + ".tsv", "hazard": "; ".join(why), "allocator": site})
                rows.append({"ledger": name + ".tsv", "key": key, "our id": rid, "table": table, "allocator": site,
                             "next allocation without it": nxt})
                led = ledgers[name]
                if key in led and led[key] != rid:
                    faults.append("ledger %s reserves %s as %d, the row keeps CoA's id %d" % (name, key, led[key], rid))
                elif key not in led:
                    faults.append("%s %d (kept under CoA's id) is %s of ledger %s, which does not reserve it" % (
                        table, rid, "; ".join(why), name))
    if not a.check and not a.mutate and a.ledger_dir == LEDGER_DIR:
        for r in rows:
            r["in the ledger"] = "yes" if ledgers[r["ledger"][:-4]].get(r["key"]) == r["our id"] else "no: main adds it"
        for name, data, cols in (("assets_ledger_reservations.tsv", rows, ["ledger", "key", "our id", "table", "allocator",
                                                                           "next allocation without it", "in the ledger"]),
                                 ("assets_ledger_kept_ids.tsv", kept, ["table", "id", "ledger", "hazard", "allocator"])):
            with open(os.path.join(DATA, name), "w", encoding="utf-8", newline="\n") as f:
                f.write("\t".join(cols) + "\n")
                for r in data:
                    f.write("\t".join(str(r[c]) for c in cols) + "\n")
    if a.apply:
        os.makedirs(a.apply, exist_ok=True)
        for fn in os.listdir(LEDGER_DIR):
            shutil.copyfile(os.path.join(LEDGER_DIR, fn), os.path.join(a.apply, fn))
        by = collections.defaultdict(list)
        for r in rows:
            by[r["ledger"]].append(r)
        for fn, rs in by.items():
            with open(os.path.join(a.apply, fn), "a", encoding="utf-8", newline="\n") as f:
                for r in rs:
                    f.write("%s\t%d\n" % (r["key"], r["our id"]))
        print("applied %d reservations to a copy of the ledgers in %s" % (len(rows), a.apply))
    for f in faults[:40]:
        print("FAULT " + f)
    per = collections.Counter((r["ledger"], r["table"]) for r in rows)
    missing = sum(1 for r in rows if ledgers[r["ledger"][:-4]].get(r["key"]) != r["our id"])
    print("blocks of ledger-fed tables: %s; reservations %d, %d of them not in the ledgers yet (%s); kept CoA ids a ledger could hand out later: %d (%s); faults %d" % (
        ", ".join("%s %d-%d" % (t, spans[t][0], spans[t][1]) for t in sorted(spans) if t in FEEDS), len(rows), missing,
        ", ".join("%s %s %d" % (l, t, n) for (l, t), n in sorted(per.items())), len(kept),
        ", ".join("%s %d" % kv for kv in sorted(collections.Counter(k["table"] for k in kept).items())), len(faults)))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
