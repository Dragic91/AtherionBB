"""A client's Logs/EffectWatch.log held to what each file's own tracks say: which effect froze, which never played, which went flat. Docs: docs/ledger/LR38.md.

  python -I pipeline/tools/spell_effect_read.py <EffectWatch.log> <spell_effect_expected.json> [--since "<note>"] [--mutate]

The log is the client's per-effect read (client/WoW/Source/Retail/Visuals/EffectWatch.cpp), a line an effect: its sequences, its time, how often its bones and UV matrices changed, its alpha, its
emitters' live particles, each batch's posed box, its textures. spell_effect_walk.py writes what the file says the same sequence holds. A row is an outlier when the file says it moves and the read says not.

An outlier is named with its spell, kit, model and sequence. A read of no record fails: a pass that read nothing counts for nothing. --mutate drops the read's movement from every record and must fail: the
client's own mutation is ATHERION_EFFECTWATCH_MUTATE=1, which holds each model's time in the client.
"""
import argparse
import collections
import json
import re
import sys

MIN_STEPS = 6       # frames animated before a record is asked to have moved


def parse(line):
    parts = line.rstrip("\n").split("|")
    out = {"how": parts[1]}
    for part in parts[2:]:
        key, _, value = part.partition("=")
        out[key] = value
    for key in ("spell", "kit", "attach", "at", "first", "loaded", "last", "released", "firstDrawn", "timeAtFirstDraw", "reads", "shown", "gathered", "gatheredAfter", "stepped", "paused", "timeMoved", "timeHeld", "maxTime", "boneMoved", "uvMoved", "emitters", "ribbons", "liveMax",
                "liveReads", "particlesMoved", "ribbonLive", "batches", "shownBatches", "projected", "boxReads", "flat", "collapsed", "flatAtRest", "gone", "texNull", "texPending", "texFailed"):
        out[key] = int(out.get(key) or 0)
    out["speed"] = float(out.get("speed") or 0)
    out["boxMax"] = float(out.get("boxMax") or 0)
    for key in ("alpha", "modelAlpha", "color"):
        lo, _, hi = (out.get(key) or "0,0").partition(",")
        out[key] = (float(lo), float(hi))
    out["seqs"] = [int(x) for x in (out.get("seqs") or "").split(",") if x]
    return out


def model_id(name):
    m = re.search(r"(\d+)$", name.lower().replace(".m2", ""))
    return m.group(1) if m else name.lower()


def retail_first(ids, attach):
    start = attach["start"] if attach else -1
    if start >= 0 and start in ids:
        return start
    if 127 in ids:
        return 127
    return 0 if 0 in ids else 158


def judge(r, expected, faults, notes):
    who = "spell %d kit %d model %s seqs %s" % (r["spell"], r["kit"], r["file"], r["seqs"])
    if not r["loaded"]:
        if r["how"] == "ended":
            notes["never loaded before it went"] += 1
        return
    model = expected["models"].get(model_id(r["file"]))
    played = []
    if model and model.get("sequences"):
        for s in r["seqs"]:
            row = model["sequences"].get(str(s))
            if row:
                played.append((s, row))
    else:
        notes["model the walk does not hold"] += 1
    # a world's model reads shown only inside the cull, so what the scene took counts as well
    enough = r["stepped"] >= MIN_STEPS and max(r["shown"], r["gathered"]) >= MIN_STEPS
    if r["stepped"] == 0:
        faults["never animated"].append(who + " reads %d" % r["reads"])
    # it had geometry to show, stood long enough, and the scene never took it: a kit that "played" and drew nothing. Off screen is its one honest reason, so the read says where it was
    if r["shownBatches"] and r["stepped"] >= 30 and not r["gathered"]:
        faults["batches never drawn"].append(who + " at %d flags %s reads %d shown %d" % (r["at"], r.get("flags"), r["reads"], r["shown"]))
    if enough and r["paused"] >= r["stepped"] - 2:
        faults["held: the engine's pause on it all its life"].append(who)
    # the file says its bones move in what it played, for longer than two frames
    long_enough = [p for p in played if p[1]["duration"] > 100]
    if enough and any(p[1]["bones"] for p in long_enough) and r["boneMoved"] == 0:
        faults["frozen bones"].append(who + " stepped %d timeMoved %d" % (r["stepped"], r["timeMoved"]))
    if enough and any(p[1]["uv"] for p in long_enough) and r["uvMoved"] == 0:
        faults["frozen UV"].append(who + " stepped %d" % r["stepped"])
    if enough and long_enough and r["timeMoved"] <= 1 and abs(r["speed"]) > 0.001:
        faults["sequence time stood"].append(who + " stepped %d timeHeld %d" % (r["stepped"], r["timeHeld"]))
    if enough and any(p[1]["alpha"] for p in long_enough) and r["alpha"][0] == r["alpha"][1]:
        notes["alpha by tracks, read one value (may be a key's flat stretch)"] += 1
    emits = sum(p[1].get("emits", 0) for p in played)
    still = sum(p[1].get("still", 0) for p in played)
    if not emits and r["emitters"] and not r["liveMax"]:
        notes["emitters that the played sequences' tracks keep off"] += 1
    if emits and r["stepped"] >= 30 and r["gathered"] >= 30 and not r["liveMax"]:
        faults["emitters never alive"].append(who + " emitters %d" % r["emitters"])
    elif r["liveMax"] and r["liveReads"] >= MIN_STEPS and not r["particlesMoved"] and emits > still:
        faults["particles alive and still"].append(who + " live %d" % r["liveMax"])
    if r["ribbons"] and r["stepped"] >= 30 and not r["ribbonLive"]:
        notes["ribbons not read alive"] += 1
    if r["gatheredAfter"] >= 12 and r["shownBatches"]:
        faults["a mesh drawn past its release"].append(who + " at %d flags %s frames %d" % (r["at"], r.get("flags"), r["gatheredAfter"]))
    if r["collapsed"]:
        faults["a batch flat that has a body at rest"].append(who + " boxes %d flat %d collapsed %d" % (r["boxReads"], r["flat"], r["collapsed"]))
    if r["gone"] and r["gone"] == r["boxReads"] and r["boxReads"] >= 3:
        faults["a shown batch with no size all its life"].append(who + " boxes %d" % r["boxReads"])
    if r["flat"] and not r["flatAtRest"] and not r["collapsed"]:
        notes["flat at some read, no batch flat at rest"] += 1
    if r["texNull"]:
        faults["a shown batch's texture slot empty"].append(who + " reads %d" % r["texNull"])
    if r["texFailed"]:
        faults["a shown batch's texture failed"].append(who + " reads %d" % r["texFailed"])
    if r["texPending"] > 60:
        faults["a texture not on the device past 60 reads"].append(who + " reads %d" % r["texPending"])
    if r["how"] == "standing":
        notes["standing at the flush"] += 1
    # a record the watch found running, its first sequence before the read
    if model and model.get("sequences") and not r.get("already"):
        ids = {int(k) for k in model["sequences"]}
        # the engine's attach ids are its own, so a kit's rows are found by retail's kit (engine's, past 300000) and this model
        rows = expected.get("kitAttach", {}).get(str(r["kit"] - 300000), {}).get(model_id(r["file"]))
        # 0x1019773F0: nothing of it before its StartDelay, and it starts from its first frame then (the read's frame takes up to 3 frames at 60 and a slow one)
        delays = [row.get("delay", 0) for row in (rows or [])]
        # an actor's kit (spell 0): its record starts only when its delay has passed
        if delays and min(delays) >= 0.1 and r["firstDrawn"] and r["how"] == "ended" and r["spell"]:
            if r["firstDrawn"] - r["first"] < min(delays) * 1000 - 50:  # the record starts at the effect's first sample, up to 3 frames after its play
                faults["drawn before its start delay"].append(who + " delay %.2f, drawn at +%d" % (min(delays), r["firstDrawn"] - r["first"]))
            elif r["timeAtFirstDraw"] > 200 and len(r["seqs"]) >= 1 and r["seqs"][0] in ids:
                faults["shown part way through after its delay"].append(who + " delay %.2f, first drawn at t=%d" % (min(delays), r["timeAtFirstDraw"]))
        if rows and r["seqs"] and r["kit"] != -1 and not any(row.get("kit") for row in rows):
            wants = {retail_first(ids, row) for row in rows}
            # an actor's kit goes by the creator's 0x1017cb270 (GlueKits): its row's AnimID, else its stand
            if r["seqs"][0] not in wants and wants & ids and r["spell"]:
                faults["first sequence not retail's"].append(who + " wants %s" % sorted(wants))
        # 0x101981060: a lasting effect goes on from its first sequence to AnimID, else Stand under the kit's flag 0x20, else Hold, else Stand; never the first again (a state kit's placed row looped its first clip until LR38)
        if rows and len(r["seqs"]) == 1 and r["kit"] != -1 and r["attach"] and not any(row.get("kit") for row in rows):
            first = r["seqs"][0]
            first_row = model["sequences"].get(str(first))
            holds = set()
            for row in rows:
                holds.add(row["anim"] if row.get("anim", -1) >= 0 and row["anim"] in ids else 0 if row.get("flag20") else 158 if 158 in ids else 0)
            lived = (r["released"] or r["last"]) - (r["loaded"] or r["first"])
            # read only where the scene took it: a model not drawn runs its time round with no callback, here (0x1010DB6D0's road unread for it), and goes on the next time its clip ends in view
            if first_row and first_row["duration"] and lived > first_row["duration"] + 1500 and r["gathered"] >= 30 and r["maxTime"] >= first_row["duration"] * 0.9 and first not in holds and holds & ids:
                faults["did not go on from its first sequence"].append(who + " lived %d of a first of %d, wants %s" % (lived, first_row["duration"], sorted(holds & ids)))


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("log")
    parser.add_argument("expected")
    parser.add_argument("--since", default="")
    parser.add_argument("--mutate", action="store_true")
    parser.add_argument("--list", type=int, default=12)
    args = parser.parse_args()
    with open(args.expected, encoding="utf-8") as f:
        expected = json.load(f)
    faults = collections.defaultdict(list)
    notes = collections.Counter()
    records = 0
    missile = 0
    last_note = ""
    last_note_at = 0
    by_note = collections.Counter()
    taking = not args.since
    with open(args.log, encoding="utf-8", errors="replace") as f:
        for line in f:
            at = line.find("N|")
            if at >= 0:
                last_note = line[at + 2:].split("|")[0]
                note_at = re.search(r"\|at=(\d+)", line)
                last_note_at = int(note_at.group(1)) if note_at else 0
                if args.since and args.since in last_note:
                    taking = True
                continue
            at = line.find("E|")
            if at < 0 or not taking:
                continue
            r = parse(line[at:])
            r["already"] = r["first"] == last_note_at
            if args.mutate:
                r["boneMoved"] = r["uvMoved"] = r["timeMoved"] = 0
            records += 1
            missile += r["kit"] == -1
            by_note[last_note] += 1
            judge(r, expected, faults, notes)
    print("records %d (missiles %d), under %d casts" % (records, missile, len(by_note)))
    for key, value in sorted(notes.items(), key=lambda kv: -kv[1]):
        print("note %6d  %s" % (value, key))
    total = 0
    for key, rows in sorted(faults.items(), key=lambda kv: -len(kv[1])):
        total += len(rows)
        print("FAULT %5d  %s" % (len(rows), key))
        for row in rows[:args.list]:
            print("    " + row)
    if not records:
        print("FAIL: no record read: nothing is proven")
        return 2
    print("outliers %d" % total)
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
