"""Every SpellVisualEvent row of every spell's visual against what the client made of it: retail's rules, read through IDA, walked over the engine's own stages.

  python -I tools/spell_runtime_check.py <RetailVisualStages.txt> [--mutate rule|flags|extra|drop]

The file is the client's (ATHERION_DEV_VIS('visualdump'), Retail::VisualStagesDump, in Logs/): one line per row of each stage of each visual it built.
No file, or one with no rows, is a failure: a pass that read nothing is no pass. --mutate changes one thing the walk expects, and it must then fail; run it to see the check can.

The rules (docs/ledger/LR27.md gives each address):
  0x101829eb0   TargetType: 1 the caster, 2 the target, 3 the caster where the cast has a place, 4 the target unless that is the caster
  0x101823bb0   StartEvent 1 precast; kit type 4 * (EndEvent != 13)
  0x1018246f0   StartEvent 3 cast
  0x1019e9d40   StartEvent 4 from a missile's firing to its arrival
  0x1019ee540   StartEvent 5 a missile's arrival; 0x101822d40's case 5 plays no row, so a visual with no missile set never plays one
  0x10182af90   StartEvent 6, each target: 2 on it, 4 on it unless it is the caster, 1 on the caster when it is the one hit
  0x101827260   StartEvent 7, 0x1018279a0 StartEvent 8: played only where the resolved object is the aura's holder
  0x101bc71d0   StartEvent 11 on the channelling unit, 4 skipped when the target is the caster
  0x101823500   a delay's each end is the larger of the event's and the kit's
"""
import collections
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from retail_db2 import Tables  # noqa: E402

RULE_OBJECT, RULE_CAST_TARGET, RULE_CAST_TARGET_NOT_SELF, RULE_CAST_PLACE, RULE_ONLY_CASTER, RULE_NOT_CASTER = range(6)
FLAG_MASK = 0x7FF
# Kit rows a stage takes from an event; a list of (stage, rule, kit type)


def stages_of(event, has_missiles, mutate=None):
    start, end, kind = event["StartEvent"], event["EndEvent"], event["TargetType"]
    cast_rule = {2: RULE_CAST_TARGET, 4: RULE_CAST_TARGET_NOT_SELF, 3: RULE_CAST_PLACE}.get(kind, RULE_OBJECT)
    if start == 1:
        return [("precast", cast_rule, 0 if end == 13 else -1)]
    if start == 3:
        if kind == 3:
            return [("instantArea", RULE_OBJECT, -1)]
        return [("cast", cast_rule, -1)]
    if start == 4:      # 0x1019e9d40: from the missile's firing to its arrival
        return [("flight", RULE_OBJECT, -1)] if has_missiles else []
    if start in (5, 6):
        if kind == 3:
            return [("impactArea", RULE_OBJECT, -1)] if start == 6 or has_missiles else []
        rows = []
        if kind in (1, 2):
            rows.append(("casterImpact", RULE_OBJECT, -1))
        if kind in (2, 4):
            rows.append(("targetImpact", RULE_OBJECT, -1))
        if mutate == "rule" and kind == 4:      # the old rule: 4 on the caster
            rows = [("casterImpact", RULE_OBJECT, -1)]
        return rows
    if start in (7, 8):
        rule = {1: RULE_ONLY_CASTER, 4: RULE_NOT_CASTER}.get(kind, RULE_OBJECT)
        return [("state" if start == 7 else "stateDone", rule, -1)]
    if start == 9:
        return [("area", RULE_OBJECT, -1)]
    if start == 11:
        return [("channel", RULE_NOT_CASTER if kind == 4 else RULE_OBJECT, -1)]
    return []


def main():
    args = [a for a in sys.argv[1:]]
    mutate = None
    if "--mutate" in args:
        i = args.index("--mutate")
        mutate = args[i + 1]
        del args[i:i + 2]
    if not args or not os.path.exists(args[0]):
        print("FAIL no stages file: %s" % (args[0] if args else "(none named)"))
        return 1

    got = collections.Counter()
    extras = {}
    flags = {}
    visuals = set()
    with open(args[0], encoding="ascii") as f:
        for line in f:
            part = line.split()
            if part[0] == "extra":
                extras[int(part[1])] = [int(x) for x in part[2:]]
            elif part[0] == "kitflags":
                flags[int(part[1])] = int(part[2])
            else:
                visual, stage = int(part[0]), part[1]
                visuals.add(visual)
                got[(visual, stage, int(part[2]), int(part[3]), int(part[4]), int(part[5]), int(part[6]))] += 1

    if not got:
        print("FAIL the file holds no rows")
        return 1

    tables = Tables()
    kits = {r["ID"]: r for r in tables["SpellVisualKit"]}
    spell_visuals = {r["ID"]: r for r in tables["SpellVisual"]}
    effects = collections.defaultdict(list)
    for r in tables["SpellVisualKitEffect"]:
        effects[r["ParentSpellVisualKitID"]].append(r)
    procs = {r["ID"]: r for r in tables["SpellProceduralEffect"]}

    want = collections.Counter()
    events = 0
    no_kit = 0
    per_stage = collections.Counter()
    for event in tables["SpellVisualEvent"]:
        visual = event["SpellVisualID"]
        if visual not in visuals:
            continue
        kit = kits.get(event["SpellVisualKitID"])
        if not kit or event["SpellVisualKitID"] <= 0:
            no_kit += 1
            continue
        events += 1
        record = spell_visuals.get(visual)
        has_missiles = bool(record and record["SpellVisualMissileSetID"])
        low = max(event["StartMinOffsetMs"], kit["DelayMin"])
        high = max(event["StartMaxOffsetMs"], kit["DelayMax"])
        if event["StartEvent"] == 4:    # the kit itself: its delay read (0x1019e9d40's 0x101823420) and not yet taken
            low = high = 0
        if mutate == "delay":
            low += kit["DelayMin"]
        for stage, rule, kit_type in stages_of(event, has_missiles, mutate):
            want[(visual, stage, event["SpellVisualKitID"], low, high, rule, kit_type)] += 1
            per_stage[stage] += 1

    # a stage of one row with nothing to say is the kit itself: its line has no delay, rule or type: the same key
    wrong = 0
    shown = 0
    for key in set(want) | set(got):
        if want[key] != got[key]:
            wrong += 1
            if shown < 12:
                print("  differ %s want %d got %d" % (key, want[key], got[key]))
                shown += 1

    # the kits whose only additions are a model effect or a trail: each must have its record (the guard that lost them)
    extra_wrong = 0
    extra_seen = 0
    for kit in {key[2] for key in want}:
        gradient = shadow = dissolve = trail = 0
        for effect in effects.get(kit, []):
            kind = effect["EffectType"]
            gradient += kind == 16
            shadow += kind == 7
            dissolve += kind == 11
            if kind == 1:
                proc = procs.get(effect["Effect"])
                trail += bool(proc and proc["Type"] == 27)
        if gradient or shadow or dissolve or trail:
            extra_seen += 1
            row = extras.get(kit)
            if mutate == "extra" and dissolve:
                dissolve += 1
            if not row or row[1:] != [gradient, shadow, dissolve, trail]:
                extra_wrong += 1
                if shown < 12:
                    print("  kit %d model effects want %s got %s" % (kit, [gradient, shadow, dissolve, trail], row))
                    shown += 1

    flag_wrong = 0
    for kit, value in flags.items():
        record = kits.get(kit)
        expected = (record["Flags"][0] & FLAG_MASK) if record else 0
        if mutate == "flags":
            expected ^= 0x20
        flag_wrong += value != expected

    print("%d visuals, %d events walked, %d naming no kit; rows wanted %d, got %d; by stage %s" % (len(visuals), events, no_kit, sum(want.values()), sum(got.values()), dict(per_stage)))
    print("row differences %d; kits with model effects %d, wrong %d; kit flags read %d, wrong %d" % (wrong, extra_seen, extra_wrong, len(flags), flag_wrong))
    if not events or not flags or not extra_seen:
        print("FAIL read nothing of a part")
        return 1
    if wrong or extra_wrong or flag_wrong:
        print("FAIL")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
