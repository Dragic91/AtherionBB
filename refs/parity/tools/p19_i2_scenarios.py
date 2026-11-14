#!/usr/bin/env python3
"""P19.I2 scenarios: item-query data check of every item the batch changed (only the fields it changed, so the
scenarios do not carry whole cache rows), and in-game samples for bonding, stats + spells, prices and one item that
stays untouched because it is not obtainable on Bronzebeard.

usage: p19_i2_scenarios.py <db export dir> <work dir> <scenario out dir> [i2|i2b] [i2b-done.tsv]
(mode i2 with the P19.I2b done TSV: the not-obtainable control takes the live bonding P19.I2b gave it)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import csv  # noqa: E402
import json  # noqa: E402

from p19_i1q7_common import n, read_cache, read_tsv  # noqa: E402

DB, WORK, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
MODE = sys.argv[4] if len(sys.argv) > 4 else "i2"  # i2b: the P19.I2b data checks only
TAG = "I2b" if MODE == "i2b" else "I2"
US, RS = "\x1f", "\x1e"
expect = json.load(open(f"{WORK}/{MODE}-expect.json"))
done = list(csv.DictReader(open(f"{WORK}/{MODE}-done.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE))
changed = [r for r in done if r["status"] in ("fixed", "fixed (part open)")]
cache = read_cache("itemcache.tsv.gz")
items = read_tsv(f"{DB}/item_template.tsv", "entry")
laddered = {e for e, _, _ in json.load(open(f"{WORK}/{MODE}-ladder.json"))["ladder"]}

FIELD_KEYS = {"stats": ["stats"], "damage": [f"dmg_{k}{i}" for i in (1, 2) for k in ("min", "max", "type")],
              "spells": [f"{f}_{k}" for k in range(1, 6) for f in ("spellid", "spelltrigger", "spellcharges",
                                                                   "spellcooldown", "spellcategory",
                                                                   "spellcategorycooldown")]}


def changed_expect(r):
    exp = expect[r["id"]]
    out = {}
    for f in r["fields"].split(","):
        for k in FIELD_KEYS.get(f, [f]):
            if k in exp:
                out[k] = exp[k]
    return out


def text_of(exp):
    return RS.join(f"{k}{US}{v}" for k, v in sorted(exp.items()))


def write(name, sc):
    with open(f"{OUT}/{name}.json", "w", encoding="utf-8", newline="\n") as fh:
        json.dump(sc, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


# ------------------------------------------------------------------ data check
PART = 1000
rows = [r for r in changed if changed_expect(r)]
parts = [rows[i:i + PART] for i in range(0, len(rows), PART)]
for p, part in enumerate(parts, start=1):
    steps = [{"action": "wait", "ms": 1000}]
    for r in part:
        steps.append({"action": "client_packet", "label": f"CMSG_ITEM_QUERY_SINGLE {r['id']}", "actor": "p",
                      "opcode": 86, "fields": [{"u32": int(r["id"])}, {"u64": 0}], "consumed": False})
    for r in part:
        e = r["id"]
        steps.append({"action": "assert", "label": f"{e} {r['fields'][:40]} as itemcache row {cache[e]['_row']}",
                      "actor": "p", "metric": "item_query_mismatches", "item": int(e),
                      "text": text_of(changed_expect(r)), "equals": 0, "within_ms": 5000})
    write(f"bb-P19-{TAG}-item-query-matches-cache-{p}", {
        "schema": 1,
        "name": f"Bronzebeard P19.{TAG} data check {p}/{len(parts)}: obtainable Ascension items answer as live Bronzebeard did",
        "contract": [
            f"Drift guard for refs/parity/P19-items.tsv zone ascension (batch {TAG}, refs/parity/P19-{TAG}-done.tsv). For every",
            f"item the batch changed (entries {part[0]['id']}-{part[-1]['id']}, {len(part)} of {len(rows)}) the client",
            "sends CMSG_ITEM_QUERY_SINGLE and the SMSG_ITEM_QUERY_SINGLE_RESPONSE must carry the warcraft-reborn item",
            "cache value of each field the batch set (bonding, stats as the sent type:value list, spell slots as",
            "SendItemQuerySingleResponse resolves them, prices, damage, item level, ...). Fields the batch left alone are",
            "not compared. Any change that brings an old value back fails here."],
        "timeout_ms": 600000,
        "players": [{"id": "p", "race": 1, "class": 1, "level": 60}],
        "steps": steps})

if MODE == "i2b":
    print("data-check parts", len(parts), "items", len(rows))
    sys.exit(0)
# ------------------------------------------------------------------ in-game samples
by_id = {r["id"]: r for r in changed}


def C(e, f):
    return int(float(n(cache[e][f])))


def ours(e, f):
    return int(float(n(items[e][f])))


def pick(pred, prefer=()):
    for e in list(prefer) + sorted(by_id, key=int):
        if e in by_id and e not in laddered and pred(e, by_id[e]):
            return e
    raise SystemExit(f"no sample for a predicate (prefer {prefer})")


flds = lambda r: set(r["fields"].split(","))  # noqa: E731
boe = pick(lambda e, r: "bonding" in flds(r) and ours(e, "bonding") == 1 and C(e, "bonding") == 2
           and C(e, "class") == 2 and C(e, "RequiredLevel") <= 60, ("46410",))
bou = pick(lambda e, r: "bonding" in flds(r) and ours(e, "bonding") == 1 and C(e, "bonding") == 3
           and C(e, "class") == 15, ("10732",))
stat = pick(lambda e, r: {"stats", "spells"} <= flds(r) and C(e, "RequiredLevel") <= 60
            and items[e]["name"].startswith("Bloodforged ") and C(e, "class") == 4, ("220660",))
wf = pick(lambda e, r: "stats" in flds(r) and C(e, "RequiredLevel") <= 60 and C(e, "class") == 4
          and "worldforged_upgrade" in r["scope"], ("wf",))
price = pick(lambda e, r: "SellPrice" in flds(r) and C(e, "SellPrice") > 0 and ours(e, "SellPrice") != C(e, "SellPrice")
             and int(n(items[e]["stackable"])) <= 1, ("217860",))
kept = next(r["id"] for r in done if r["status"] == "kept (not obtainable)" and r["id"] in cache and r["id"] in items
            and ours(r["id"], "bonding") != C(r["id"], "bonding") and r["id"] not in laddered)


def query(actor, e, exp, label):
    return [{"action": "client_packet", "label": f"CMSG_ITEM_QUERY_SINGLE {e}", "actor": actor, "opcode": 86,
             "fields": [{"u32": int(e)}, {"u64": 0}], "consumed": False},
            {"action": "assert", "actor": actor, "metric": "item_query_mismatches", "item": int(e),
             "text": text_of(exp), "equals": 0, "within_ms": 5000, "label": label}]


def stat_steps(e, label):
    out = []
    for i in range(1, 11):
        t, v = C(e, f"stat_type{i}"), C(e, f"stat_value{i}")
        if v:
            out.append({"action": "assert", "actor": "p", "metric": "carried_item_stat", "item": int(e), "stat": t,
                        "equals": v, "label": f"{label}: stat {t} = {v} as live (ours was "
                                            f"{next((ours(e, f'stat_value{j}') for j in range(1, 11) if ours(e, f'stat_type{j}') == t), 0)})"})
    return out


nm = lambda e: cache[e]["name"]  # noqa: E731
steps = [{"action": "wait", "ms": 2000, "label": "Let the fixture settle"}]
samples = []
for e in (boe, bou, stat, wf, price, kept):
    steps.append({"action": "add_item", "actor": "p", "item": int(e)})
steps += query("p", boe, changed_expect(by_id[boe]), f"{nm(boe)}: bonding {C(boe, 'bonding')} as live")
steps.append({"action": "assert", "actor": "p", "metric": "item_soulbound", "item": int(boe), "equals": 0,
              "label": f"{nm(boe)} {boe} binds on equip as live (bonding 2): not bound on receipt (was bind on pickup)"})
steps += query("p", bou, changed_expect(by_id[bou]), f"{nm(bou)}: bonding {C(bou, 'bonding')} as live")
steps.append({"action": "assert", "actor": "p", "metric": "item_soulbound", "item": int(bou), "equals": 0,
              "label": f"{nm(bou)} {bou} binds on use as live (bonding 3): not bound on receipt (was bind on pickup)"})
steps += query("p", stat, changed_expect(by_id[stat]), f"{nm(stat)}: stats and spells as live")
steps += stat_steps(stat, nm(stat))
steps += query("p", wf, changed_expect(by_id[wf]), f"{nm(wf)}: Worldforged stats and armor as live")
steps += stat_steps(wf, nm(wf))
steps.append({"action": "assert", "actor": "p", "metric": "carried_item_armor", "item": int(wf), "equals": C(wf, "armor"),
              "label": f"{nm(wf)}: armor {C(wf, 'armor')} as live (was {ours(wf, 'armor')})"})
steps += query("p", price, changed_expect(by_id[price]), f"{nm(price)}: prices as live")
steps.append({"action": "assert", "actor": "p", "metric": "item_sell_price", "item": int(price),
              "equals": C(price, "SellPrice"),
              "label": f"{nm(price)} {price} sells for {C(price, 'SellPrice')} as live (was {ours(price, 'SellPrice')})"})
kb = ours(kept, "bonding")
# P19.I2b (owner rule 2026-11-14, restore everything): the not-obtainable control got the live bonding as well
I2B = {r["id"]: r for r in csv.DictReader(open(sys.argv[5], encoding="utf-8"), delimiter="	", quoting=csv.QUOTE_NONE)}     if len(sys.argv) > 5 else {}
kept_b = I2B.get(kept, {})
if kept_b.get("status") in ("fixed", "fixed (part open)") and "bonding" in kept_b["fields"].split(","):
    kb = C(kept, "bonding")
    steps += query("p", kept, {"bonding": str(kb)},
                   f"{nm(kept)} {kept}: not obtainable on Bronzebeard, bonding {kb} as live (P19.I2b; was {ours(kept, 'bonding')})")
    control = (f"Control: {nm(kept)} {kept} has no Bronzebeard source; I2 left it alone and P19.I2b (owner rule: restore "
               f"everything) gave it the live bonding {kb}.")
else:
    steps += query("p", kept, {"bonding": str(kb)},
                   f"{nm(kept)} {kept}: not obtainable on Bronzebeard, kept as it was (bonding {kb}; live {C(kept, 'bonding')})")
    control = f"Control: {nm(kept)} {kept} has no Bronzebeard source, so it keeps its CoA bonding although live differs."
steps.append({"action": "assert", "actor": "p", "metric": "item_soulbound", "item": int(kept), "equals": 1 if kb == 1 else 0,
              "label": f"{nm(kept)}: bonding {kb}"})
write("bb-P19-I2-items-in-game", {
    "schema": 1,
    "name": "Bronzebeard P19.I2: obtainable Ascension items bind, carry stats and sell as live Bronzebeard; "
            + ("a not-obtainable one as P19.I2b set it" if kept_b else "others untouched"),
    "contract": [
        "Batch I2 set the obtainable Ascension-range items to the warcraft-reborn item cache (refs/parity/P19-I2-done.tsv).",
        f"Samples (not on the native scaling ladder): {nm(boe)} {boe} (Ethereal Bazaar, bind on equip: not bound on",
        f"receipt), {nm(bou)} {bou} (bind on use mount), {nm(stat)} {stat} (High Risk Bloodforged drop: stats and",
        f"its PvP Power equip spell), {nm(wf)} {wf} (Worldforged upgrade: stats and armor), {nm(price)} {price} (sell",
        f"price). {control}",
        "Each item query matches the cache for the fields the batch set, and the server-side item carries the values."],
    "timeout_ms": 120000,
    "players": [{"id": "p", "race": 1, "class": 1, "level": 60}],
    "steps": steps})
print("data-check parts", len(parts), "items", len(rows))
print("samples", dict(boe=boe, bou=bou, stat=stat, wf=wf, price=price, kept=kept))
