"""Which animation each class ability asks of its caster, and of each model it spawns, against what retail resolves and what our client plays. Docs: docs/ledger/LR46.md.

  python -I pipeline/tools/spell_anim_census.py [--out <folder>] [--all] [--mutate <name>]

The asks, by retail's tables down the client's own visual choice (retail_spell_walk.prepare, the deployed rule):
  caster  each event's kit, its SpellVisualAnim rows (kit effect type 6): InitialAnimID, LoopAnimID, or the AnimKitID's segments (AnimKitSegment.AnimID, its config's flags)
  model   each SpellVisualKitModelAttach row with an AnimKitID: the kit's segments on the attached model (LR38 left these out: "plays an AnimKit first (not compared)")
  missile SpellVisualMissile.AnimKitID, played on the caster at launch (0x1019e9d40)

Each ask is resolved on every playable body (ChrRaceXChrModel -> ChrModel -> its model and skeleton chain, SKS1 sequences, SKPD parents), and on the attached model for `model`:
  retail  0x101920bd0: a two-handed cast id goes to its left or right hand (0x10192cd40, by the unit's strafe or a draw seeded by the kit's start), a precast's Special1H / Special2H to
          the weapon's (0x101b93400), the unit's lists (0x10192aef0), the model's chain by retail's AnimationData (0x1010b2530); then the segment's admission (0x101930610): with a
          fallback, config flags 0x10 refuse, 0x80000 refuses one that fell to Stand, 0x8 skips, 0x40000 skips one that fell to Stand
  ours    what the client's code does with the same ask, read from its source: which of those rules it holds (`source_rules`). A rule it lacks makes ours differ by that rule's cause

Each difference is a cause; causes are counted by abilities affected, then rows. A body that lacks an ask altogether is counted whatever both sides do: it is the data's, not a fault.
--mutate breaks one input and the run must then report it (offline/check_spellanim.py runs them): `source` reads a client source with every ported rule taken out, `bodies` drops
every body's Stand and casts (0, 53, 54), `admission` clears the config flags of every segment.
"""
import argparse
import collections
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "offline"))
import common  # noqa: E402
import paths  # noqa: E402

ANIMKIT_CPP = os.path.join(common.CLIENT, "WoW", "Source", "Retail", "Visuals", "AnimKit.cpp")
UNIT_CPP = os.path.join(common.CLIENT, "WoW", "Source", "Object", "ObjectClient", "Unit_C.cpp")

# 0x10192cd40: a cast of both hands -> (left, right) as the unit's +1076 is 1, 2; any other: a draw, the right when the seed is 0
HANDS = {1288: (1106, 1108), 1289: (1107, 1109), 1290: (1112, 1110), 1291: (1113, 1111), 1292: (1116, 1114), 1293: (1117, 1115), 1294: (1118, 1148), 1295: (1119, 1149),
         1698: (1600, 1602), 1700: (1640, 1642)}
# 0x10192aef0's lists (Unit_C.cpp ResolveAnimForModel's kLists)
UNIT_LISTS = {229: [229, 193, 548, 41, 532, 0], 422: [422, 229, 193, 548, 41, 532, 0], 240: [240, 229, 193, 548, 41, 532, 0], 241: [241, 229, 193, 548, 41, 532, 0], 320: [320, 91, 0],
              364: [364, 271, 233, 229, 135, 556, 560, 558, 42, 540, 544, 542, 4, 0], 558: [558, 556, 560, 542, 540, 544, 364, 135, 531, 525, 527, 530, 524, 526, 42, 229, 0],
              360: [360, 230, 131, 1, 0], 361: [361, 360, 235, 230, 132, 131, 6, 1, 0]}
PHASES = {1: "precast", 2: "precast end", 3: "cast", 4: "flight", 5: "arrival", 6: "impact", 7: "aura", 8: "aura end", 9: "area", 10: "area end", 11: "channel", 12: "channel end", 13: "end"}
SEQ_RESIDENT = 0x20


def chunks(data):
    out, at = {}, 0
    while at + 8 <= len(data):
        tag, size = struct.unpack_from("<4sI", data, at)
        at += 8
        if at + size > len(data):
            break
        out[tag.decode("latin-1")] = data[at:at + size]
        at += size
    return out


def sks1(blob):
    """{(id, variation): flags} of a skeleton's sequence chunk, bounded by its bytes"""
    out = {}
    if len(blob) < 16:
        return out
    n, o = struct.unpack_from("<II", blob, 8)
    if o + n * 64 > len(blob):
        raise ValueError("SKS1's sequences run past the chunk")
    for i in range(n):
        p = o + i * 64
        sid, var = struct.unpack_from("<HH", blob, p)
        out[(sid, var)] = struct.unpack_from("<I", blob, p + 12)[0]
    return out


class Body:
    """A model's sequences as the engine merges them: its own (MD20 or MD21), else its skeleton's and every parent's (M2Retail.cpp LoadSkeleton). External ones and their .anim files counted."""

    def __init__(self, fdid, files, chain):
        self.fdid, self.problem, self.stock = fdid, None, False
        self.seqs, self.anims = {}, {}
        data = files.read(fdid, "m2")
        if data is None:
            self.problem = "no file"
            return
        try:
            if data[:4] == b"MD20":
                md = data
                c = {}
                self.stock = True
            else:
                c = chunks(data)
                md = c.get("MD21", b"")
            n, o = struct.unpack_from("<II", md, 0x1C)
            if o + n * 64 > len(md):
                raise ValueError("sequences past the file")
            for i in range(n):
                sid, var = struct.unpack_from("<HH", md, o + i * 64)
                self.seqs[(sid, var)] = struct.unpack_from("<I", md, o + i * 64 + 12)[0]
            self._afid(c.get("AFID", b""))
            if "SKID" in c:
                self._skeleton(struct.unpack_from("<I", c["SKID"])[0], files, 0)
        except (struct.error, ValueError) as e:
            self.problem = "unreadable: %s" % e
        self.ids = {k[0] for k in self.seqs}
        self.missing_anims = sum(1 for f in self.anims.values() if f and not chain.has("FileData\\%d.anim" % f) and files.read(f, "anim") is None)

    def _afid(self, blob):
        for p in range(0, len(blob) - 7, 8):
            sid, var, f = struct.unpack_from("<HHI", blob, p)
            self.anims.setdefault((sid, var), f)

    def _skeleton(self, fdid, files, depth):
        if depth >= 8:
            raise ValueError("skeleton parents nest too deep")
        data = files.read(fdid, "skel")
        if data is None:
            raise ValueError("skeleton %d missing" % fdid)
        c = chunks(data)
        for k, v in sks1(c.get("SKS1", b"")).items():
            self.seqs.setdefault(k, v)
        self._afid(c.get("AFID", b""))
        if "SKPD" in c and len(c["SKPD"]) >= 12:
            self._skeleton(struct.unpack_from("<I", c["SKPD"], 8)[0], files, depth + 1)


def code_of(text):
    """C++ with its comments and string literals taken out: a rule a comment names, or a call commented out, is no rule"""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    text = re.sub(r"//[^\n]*", " ", text)
    return re.sub(r'"(?:\\.|[^"\\])*"', '""', text)


def function_body(code, signature):
    """The body of the first function whose definition starts with `signature`, braces matched; '' when none"""
    at = code.find(signature)
    # a declaration (`...);`) is not the definition: the next one is
    while at >= 0 and 0 <= code.find(";", at) < code.find("{", at):
        at = code.find(signature, at + 1)
    if at < 0:
        return ""
    open_at = code.find("{", at)
    depth = 0
    for i in range(open_at, len(code)):
        depth += {"{": 1, "}": -1}.get(code[i], 0)
        if depth == 0:
            return code[open_at:i + 1]
    return ""


def hand_table(code):
    """HandVariant's table as the client holds it: {asked: (first, second)}"""
    body = function_body(code, "uint32_t HandVariant(")
    return {int(a): (int(b), int(c)) for a, b, c in re.findall(r"\{\s*(\d+),\s*(\d+),\s*(\d+)\s*\}", body)}


def admission_faults(code):
    """What SegmentAdmitted must hold, each test by 0x101930610 and 0x101923910"""
    body = function_body(code, "int32_t SegmentAdmitted(")
    flat = re.sub(r"\s+", " ", body)
    faults = []
    if not re.search(r"constexpr uint32_t ADMISSION_FLAGS = 0xC00D8;", code):
        faults.append("the admission's mask is not 0xC00D8")
    for want, why in (("if (!configFound) { return 2; }", "a missing AnimKitConfig row refuses the kit"),
                      ("if (resolved == 0xFFFFFFFF) { return (configFlags & ADMISSION_FLAGS & 0x10) ? 2 : 1; }", "an animation nothing resolves: 0x10 refuses, else no instance"),
                      ("if (!(configFlags & ADMISSION_FLAGS)) { return 0; }", "no flag of the mask admits"),
                      ("if (fell && ((configFlags & 0x10) || (resolved == 0 && (configFlags & 0x80000)))) { return 2; }", "0x10, and 0x80000 fallen to Stand, refuse"),
                      ("if (fell && ((configFlags & 0x8) || (resolved == 0 && (configFlags & 0x40000)))) { return 1; }", "0x8, and 0x40000 fallen to Stand, leave out")):
        if want not in flat:
            faults.append("SegmentAdmitted: " + why)
    return faults


def source_rules(animkit, unit):
    """Which of retail's resolution rules the client holds, read from its code (comments and strings out). A wrong hand table or default makes the rule absent"""
    kit, base = code_of(animkit), code_of(unit)
    hands_ok = hand_table(kit) == HANDS and bool(re.search(r"\buint32_t g_animOld = 0;", kit))
    play_on = function_body(kit, "uint32_t PlayOn(")
    return {
        "hands": hands_ok and "segment.m_anim = HandVariant(unit, segment.m_anim, now);" in play_on,
        "hands base": hands_ok and "Retail::HandVariant(this, uint32_t(kit->m_animID)" in base,
        "weapon": "Retail::WeaponSpecial(" in base,
        "admission": not admission_faults(kit) and "int32_t admitted = SegmentAdmitted(model, config != nullptr, configFlags, segment.m_anim);" in play_on
                     and "s.m_state == 2 || s.m_skipped" in kit and "segment.m_skipped" in function_body(kit, "void Schedule("),
        "lists": "kLists" in function_body(base, "uint32_t CGUnit_C::ResolveAnimForModel("),
        "mounted precast": "Retail::MountedPrecast(" in base,
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=paths.OUT)
    parser.add_argument("--mutate", default="")
    parser.add_argument("--all", action="store_true", help="every realm spell the rule reaches, not the 403 class abilities alone")
    args = parser.parse_args()
    from retail_db2 import Tables
    from retail_items import game_table
    from retail_mounts import Visuals
    import retail_spell_walk as walk
    import spell_table
    t = Tables()
    visuals = Visuals(t)
    spell_dbc = game_table("Spell")
    # SPELL_ATTR0_CASTABLE_WHILE_MOUNTED: any other cast dismounts first, so its precast never plays on a rider
    mounted_ok = {spell_dbc.u32(i, 0) for i in range(spell_dbc.count) if spell_dbc.u32(i, 4) & 0x1000000}
    shared = common.Shared(None)
    files = walk.Files(shared.chain)
    w = walk.prepare(t, visuals, spell_dbc, shared)
    rules = source_rules(common.read_text(ANIMKIT_CPP), common.read_text(UNIT_CPP))
    if args.mutate == "source":
        rules = {k: False for k in rules}
    abilities = [(c, s, n) for c, s, n, _ in spell_table.abilities()]
    if args.all:
        listed = {s for _, s, _ in abilities}
        abilities += [("", s, "") for s in sorted(w["rule"]) if isinstance(s, int) and s not in listed]

    fallback = {r["ID"]: r["Fallback"] for r in t["AnimationData"]}
    segments = collections.defaultdict(list)
    for r in t["AnimKitSegment"]:
        segments[r["ParentAnimKitID"]].append(r)
    configs = {r["ID"]: r["ConfigFlags"] for r in t["AnimKitConfig"]}

    # the playable bodies
    bodies = {}
    cdi, cmd = t["CreatureDisplayInfo"], t["CreatureModelData"]
    chr_models = {r["ChrModelID"] for r in t["ChrRaceXChrModel"]}
    for cm in sorted(chr_models):
        row = t["ChrModel"].get(cm)
        display = row and cdi.get(row["DisplayID"])
        model = display and cmd.get(display["ModelID"])
        if model and model["FileDataID"] and model["FileDataID"] not in bodies:
            bodies[model["FileDataID"]] = Body(model["FileDataID"], files, shared.chain)
    if args.mutate == "bodies":
        for b in bodies.values():
            b.ids -= {0, 53, 54}
    bad = [f for f, b in bodies.items() if b.problem or not b.ids]
    if bad:
        print("bodies unread:", bad)
    bodies = {f: b for f, b in bodies.items() if not b.problem and b.ids}
    if not bodies:
        print("no body read: no census")
        return 2

    def chain(ids, anim):
        """the model's own resolution (0x1010b2530 by retail's AnimationData), through the unit's lists first; -1 when nothing holds"""
        if anim in UNIT_LISTS:
            for x in UNIT_LISTS[anim]:
                if x in ids:
                    return x
        cur, steps = anim, 0
        while steps < 64:
            if cur in ids:
                return cur
            nxt = fallback.get(cur)
            if nxt is None or nxt == cur:
                return -1
            cur, steps = nxt, steps + 1
        return -1

    def admitted(flags, asked, got):
        """0x101930610's answer on a fallback: 'plays', 'skips', 'refused'"""
        if got == asked:
            return "plays"
        if flags & 0x10 or (got == 0 and flags & 0x80000):
            return "refused"
        if flags & 0x8 or (got == 0 and flags & 0x40000):
            return "skips"
        return "plays"

    asks = []   # (spell, class, phase, path, anim, config flags, model fdid or 0)
    for klass, sid, _ in abilities:
        rule = w["rule"].get(sid)
        vs = set(w["shown"].get(sid, ())) | ({rule[0]} if rule and rule[0] else set())
        for v in sorted(vs):
            record = t["SpellVisual"].get(v)
            for event in visuals.events.get(v, []):
                phase = PHASES.get(event["StartEvent"], str(event["StartEvent"]))
                for e in visuals.effects.get(event["SpellVisualKitID"], []):
                    if e["EffectType"] == 6:
                        row = t["SpellVisualAnim"].get(e["Effect"])
                        if not row:
                            continue
                        if row["AnimKitID"]:
                            for s in segments.get(row["AnimKitID"], []):
                                flags = configs.get(s["AnimKitConfigID"], 0) | s["OverrideConfigFlags"]
                                asks.append((sid, klass, phase, "kit %d" % row["AnimKitID"], s["AnimID"], 0 if args.mutate == "admission" else flags, 0))
                        for name in ("InitialAnimID", "LoopAnimID"):
                            if row[name] >= 0:
                                asks.append((sid, klass, phase, name, row[name], 0, 0))
                    elif e["EffectType"] == 2:
                        attach = t["SpellVisualKitModelAttach"].get(e["Effect"])
                        effect = attach and t["SpellVisualEffectName"].get(attach["SpellVisualEffectNameID"])
                        if attach and attach["AnimKitID"] and effect and effect["ModelFileDataID"]:
                            for s in segments.get(attach["AnimKitID"], []):
                                flags = configs.get(s["AnimKitConfigID"], 0) | s["OverrideConfigFlags"]
                                asks.append((sid, klass, phase, "model kit %d" % attach["AnimKitID"], s["AnimID"], 0 if args.mutate == "admission" else flags, effect["ModelFileDataID"]))
            if record and record["SpellVisualMissileSetID"]:
                for m in visuals.missiles.get(record["SpellVisualMissileSetID"], []):
                    for s in segments.get(m["AnimKitID"], []) if m["AnimKitID"] else []:
                        flags = configs.get(s["AnimKitConfigID"], 0) | s["OverrideConfigFlags"]
                        asks.append((sid, klass, "flight", "missile kit %d" % m["AnimKitID"], s["AnimID"], 0 if args.mutate == "admission" else flags, 0))

    models = {}
    causes = collections.defaultdict(lambda: {"spells": set(), "rows": 0, "examples": collections.Counter()})
    counted = collections.Counter()

    def cause(name, sid, example):
        c = causes[name]
        c["spells"].add(sid)
        c["rows"] += 1
        c["examples"][example] += 1

    for sid, klass, phase, path, anim, flags, model in asks:
        counted["asks"] += 1
        targets = {model: models.setdefault(model, Body(model, files, shared.chain))} if model else bodies
        is_unit = not model
        for fdid, body in targets.items():
            if body.problem or not body.ids:
                cause("model unread", sid, "%d %s" % (fdid, body.problem))
                continue
            counted["resolutions"] += 1
            retail_asks = [anim]
            if is_unit and anim in HANDS:
                retail_asks = list(HANDS[anim])
                if not rules["hands" if path.startswith(("kit", "model kit", "missile kit")) else "hands base"]:
                    cause("a two-handed cast played whole, not by its hand (0x10192cd40)", sid, "%s %s %d" % (phase, path, anim))
            if is_unit and phase == "precast" and path in ("InitialAnimID", "LoopAnimID") and anim in (57, 58):
                retail_asks = [118, 516, anim]
                if not rules["weapon"]:
                    cause("a precast's Special1H / Special2H not by the weapon held (0x101b93400)", sid, "%s %d" % (path, anim))
            for ask in retail_asks:
                got = chain(body.ids, ask)
                if got == -1:
                    cause("no sequence on the body at all, nor down its chain (the data's)", sid, "%s %s %d on %d" % (phase, path, ask, fdid))
                    continue
                if got != ask:
                    counted["fell back"] += 1
                    verdict = admitted(flags, ask, got) if path.startswith(("kit", "model kit", "missile kit")) else "plays"
                    if verdict != "plays" and not rules["admission"]:
                        cause("a segment's fallback played where retail's admission %s it (0x101930610)" % verdict, sid, "%s %s %d->%d flags %#x" % (phase, path, ask, got, flags))
                    elif verdict == "plays":
                        counted["fell back, played both sides"] += 1
                # a 3.3.5 file names its external sequences by its own name (<model><id>-<variation>.anim), not by AFID: not read here
                ext = [] if body.stock else [k for k in body.seqs if k[0] == got and not body.seqs[k] & SEQ_RESIDENT and not body.seqs[k] & 0x40]
                for k in ext:
                    f = body.anims.get(k)
                    if not f:
                        cause("an external sequence with no .anim named", sid, "%d %d" % (fdid, got))
                    elif not shared.chain.has("FileData\\%d.anim" % f) and files.read(f, "anim") is None:
                        cause("an external sequence's .anim not in the archives", sid, "%d %d: %d" % (fdid, got, f))
            if is_unit and path in ("InitialAnimID", "LoopAnimID") and anim >= 506:
                cause("not judged: a retail id that 3.3.5's kind tests (IsSpellCastAnim and kin) find no row for; retail's own tests are not read", sid, "%s %s %d" % (phase, path, anim))
            if anim > 0x749:
                cause("an id past the engine's retail fallback (0x749)", sid, "%s %d" % (path, anim))
        if not model and phase == "precast" and path in ("InitialAnimID", "LoopAnimID") and not rules["mounted precast"] and sid in mounted_ok:
            cause("a precast's animation not played mounted (retail: kits 121, 122, 0x101b938f0)", sid, "%s %d" % (path, anim))

    # each cause once per (spell, ask) for the mounted / weapon / hand rows counted per body above: report spells and distinct asks
    report = {"rules": rules, "abilities": len(abilities), "bodies": len(bodies), "models": len(models), "counted": dict(counted), "causes": {}}
    print("abilities %d, bodies %d (%s), spell models with a kit %d" % (len(abilities), len(bodies), " ".join(str(f) for f in sorted(bodies)), len(models)))
    print("rules the client holds:", ", ".join("%s %s" % (k, "yes" if v else "NO") for k, v in rules.items()))
    print("asks %d, resolutions %d, fell back %d (both sides alike %d)" % (counted["asks"], counted["resolutions"], counted["fell back"], counted["fell back, played both sides"]))
    for name, c in sorted(causes.items(), key=lambda kv: (-len(kv[1]["spells"]), -kv[1]["rows"])):
        print("%5d spells %7d rows  %s" % (len(c["spells"]), c["rows"], name))
        for ex, n in c["examples"].most_common(4):
            print("        %6d  %s" % (n, ex))
        report["causes"][name] = {"spells": sorted(c["spells"]), "rows": c["rows"], "examples": c["examples"].most_common(10)}
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "spell_anim_census.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1, default=str)
    shared.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
