"""Each model a realm spell's kits hang or fly: which sequence ours plays against retail's rule, and what that sequence moves by its data. Docs: docs/ledger/LR38.md.

  python -I pipeline/tools/spell_effect_walk.py [--out <folder>] [--mutate <name>] [--limit N]

Why it exists: every earlier check asked "did the kit start?". The owner's play found effects that start and do not move. So this walks what a kit's model does once it stands:
  ours    what CEffect::CreateModelFromEffect asks (client/WoW/Source/Object/ObjectClient/Effect_C.cpp), read from the code, through the engine's fallback (M2Model.cpp SequenceFallbackById)
  retail  0x101977180, the effect's loaded callback: StartAnimID when the model holds it; else 127 when held, 0 when held, else 158. 0x1010CD750 is an exact test, no chain. Then 0x1010B2530's chain at the play
  motion  per sequence, from the file's tracks (and its .anim when the sequence is external): bones, UV transforms, colours, transparency, emitters, ribbons, global loops

A model whose chosen sequence moves nothing by its data is named "static": a frozen look the data asks for. A model whose retail sequence moves and whose played one doesn't is a fault of the code.

--mutate breaks one input, and the run must then report it (offline/check_spelleffects.py runs them all): `rule` plays retail's sequence in the "ours" column's place reversed, `source` reads a source with the retail lines cut.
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

EFFECT_C = os.path.join(common.CLIENT, "WoW", "Source", "Object", "ObjectClient", "Effect_C.cpp")
SEQ_STRIDE = 64
BONE_STRIDE = 88
SEQ_RESIDENT, SEQ_ALIAS = 0x20, 0x40
ANIM_NAMES = {0: "Stand", 127: "Birth", 145: "Open", 146: "Opened", 147: "Closed", 148: "Close", 158: "Hold", 159: "Decay", 191: "SpellPrecast?", 198: "?"}


def u16(b, at):
    return struct.unpack_from("<H", b, at)[0]


def u32(b, at):
    return struct.unpack_from("<I", b, at)[0]


class Model:
    """What a file says it can move. Bounds every count against its blob; a bad table is `problem`, never a read past the end."""

    def __init__(self, data):
        self.problem = None
        self.seqs = []
        self.chunks = {}
        self.md = None
        self.loops = []
        self.anim_files = {}
        self.emitters = self.ribbons = 0
        if data is None:
            self.problem = "no file"
            return
        try:
            self._read(data)
        except (struct.error, ValueError, IndexError) as e:
            self.problem = "unreadable: %s" % e

    def _read(self, data):
        if data[:4] == b"MD20":
            self.md = bytes(data)
            self.retail = False
        elif data[:4] == b"MD21":
            at = 0
            while at + 8 <= len(data):
                tag, size = struct.unpack_from("<4sI", data, at)
                at += 8
                if at + size > len(data):
                    break
                self.chunks[tag.decode("latin-1")] = data[at:at + size]
                at += size
            self.md = bytes(self.chunks["MD21"])
            self.retail = True
            a = self.chunks.get("AFID")
            if a:
                for p in range(0, len(a) - 7, 8):
                    self.anim_files[(u16(a, p), u16(a, p + 2))] = u32(a, p + 4)
        else:
            raise ValueError("format %r" % data[:4])
        md = self.md
        n, o = u32(md, 0x1C), u32(md, 0x20)
        if o + n * SEQ_STRIDE > len(md):
            raise ValueError("sequence table past the file")
        for i in range(n):
            p = o + i * SEQ_STRIDE
            self.seqs.append({"id": u16(md, p), "var": u16(md, p + 2), "duration": u32(md, p + 4), "flags": u32(md, p + 12), "alias": u16(md, p + 62), "next": struct.unpack_from("<h", md, p + 60)[0], "index": i})
        ln, lo = u32(md, 0x14), u32(md, 0x18)
        if lo + ln * 4 <= len(md):
            self.loops = list(struct.unpack_from("<%dI" % ln, md, lo))
        self.emitters = u32(md, 0x128)
        self.ribbons = u32(md, 0x120)

    def ids(self):
        return {s["id"] for s in self.seqs}

    def _track_moves(self, at, stride, kind, seq, blobs):
        """Does a track of `stride` key bytes change within sequence `seq`, or by a global loop? `kind` "q" is 4 shorts, "f" floats, compared within a hair."""
        md = self.md
        loop = u16(md, at + 2)
        n_times, _ = u32(md, at + 4), u32(md, at + 8)
        n_keys, keys_off = u32(md, at + 12), u32(md, at + 16)
        if not n_keys:
            return False
        if loop != 0xFFFF:
            # a global loop runs whatever the sequence: its one inner array, read at 0
            seq_index = 0
            blob = md
        else:
            seq_index = seq["index"]
            blob = blobs(seq_index)
        if seq_index >= n_keys or keys_off + (seq_index + 1) * 8 > len(md):
            return False
        keys, inner = struct.unpack_from("<II", md, keys_off + seq_index * 8)
        if keys < 2 or blob is None or inner + keys * stride > len(blob):
            return False
        first = blob[inner:inner + stride]
        for k in range(1, keys):
            cur = blob[inner + k * stride:inner + (k + 1) * stride]
            if cur != first:
                if kind == "f":
                    fa = struct.unpack("<%df" % (stride // 4), first)
                    fb = struct.unpack("<%df" % (stride // 4), cur)
                    if max(abs(x - y) for x, y in zip(fa, fb)) < 1e-4:
                        continue
                return True
        return False

    def motion(self, seq, anim_blob=None):
        """What sequence `seq` moves: a dict of counts"""
        md = self.md
        own = seq
        steps = 0
        while own["flags"] & SEQ_ALIAS and steps < 16:
            target = own["alias"]
            if target >= len(self.seqs):
                break
            own = self.seqs[target]
            steps += 1

        def blobs(index):
            if index >= len(self.seqs):
                return None
            s = self.seqs[index]
            if s["flags"] & SEQ_RESIDENT:
                return md
            return anim_blob

        out = {"bones": 0, "uv": 0, "alpha": 0, "color": 0, "emitters": self.emitters, "ribbons": self.ribbons, "duration": seq["duration"], "external": not (own["flags"] & SEQ_RESIDENT)}
        n, o = u32(md, 0x2C), u32(md, 0x30)
        if o + n * BONE_STRIDE <= len(md):
            for b in range(n):
                p = o + b * BONE_STRIDE
                if (self._track_moves(p + 0x24, 8, "q", own, blobs) or self._track_moves(p + 0x10, 12, "f", own, blobs) or self._track_moves(p + 0x38, 12, "f", own, blobs)):
                    out["bones"] += 1
        n, o = u32(md, 0x60), u32(md, 0x64)
        if o + n * 60 <= len(md):
            for i in range(n):
                p = o + i * 60
                if (self._track_moves(p, 12, "f", own, blobs) or self._track_moves(p + 20, 16, "f", own, blobs) or self._track_moves(p + 40, 12, "f", own, blobs)):
                    out["uv"] += 1
        n, o = u32(md, 0x48), u32(md, 0x4C)
        if o + n * 40 <= len(md):
            for i in range(n):
                p = o + i * 40
                if self._track_moves(p, 12, "f", own, blobs):
                    out["color"] += 1
                if self._track_moves(p + 20, 2, "s", own, blobs):
                    out["alpha"] += 1
        n, o = u32(md, 0x58), u32(md, 0x5C)
        if o + n * 20 <= len(md):
            for i in range(n):
                if self._track_moves(o + i * 20, 2, "s", own, blobs):
                    out["alpha"] += 1
        # an emitter this sequence lets emit: a rate over nothing while its visibility is on (0x1EC a record in a retail file, 0x1DC in 3.3.5's; the tracks sit alike). A file that says none is a kit with no particles here, by its own data
        stride = 0x1EC if self.retail else 0x1DC
        n, o = self.emitters, u32(md, 0x12C)
        out["emits"] = 0
        out["still"] = 0
        if o + n * stride <= len(md):
            for i in range(n):
                p = o + i * stride
                rates = self._floats(p + 0xB0, own, blobs)
                visible = self._bytes(p + 0x1C8, own, blobs)
                # on only at its last key (Stand's end of 165673): nothing is emitted within the sequence
                if any(x > 0.0 for x in rates) and (not visible or any(visible[:-1]) or len(visible) == 1 and visible[0]):
                    out["emits"] += 1
                    speed = self._floats(p + 0x34, own, blobs)
                    gravity = self._floats(p + 0x84, own, blobs)
                    if (not speed or all(abs(x) < 1e-4 for x in speed)) and (not gravity or all(abs(x) < 1e-4 for x in gravity)):
                        out["still"] += 1
        return out

    def _keys(self, at, seq, blobs, size):
        md = self.md
        loop = u16(md, at + 2)
        n_keys, keys_off = u32(md, at + 12), u32(md, at + 16)
        if not n_keys:
            return None, None, 0
        index = 0 if loop != 0xFFFF else seq["index"]
        blob = md if loop != 0xFFFF else blobs(index)
        if index >= n_keys or keys_off + (index + 1) * 8 > len(md) or blob is None:
            return None, None, 0
        keys, inner = struct.unpack_from("<II", md, keys_off + index * 8)
        if inner + keys * size > len(blob):
            return None, None, 0
        return blob, inner, keys

    def _floats(self, at, seq, blobs):
        blob, inner, keys = self._keys(at, seq, blobs, 4)
        return list(struct.unpack_from("<%df" % keys, blob, inner)) if keys else []

    def _bytes(self, at, seq, blobs):
        blob, inner, keys = self._keys(at, seq, blobs, 1)
        return list(blob[inner:inner + keys]) if keys else []


def stock_fallback(model, id_, anim_rows, table_retail):
    """SequenceFallbackById on what is asked: the id if held, else the chain, else Stand, Closed, the first"""
    ids = model.ids()
    if not model.seqs:
        return None
    default = 0 if 0 in ids else 147 if 147 in ids else model.seqs[0]["id"]
    seen = set()
    cur = id_
    while cur not in ids:
        if cur in seen or cur not in anim_rows or anim_rows[cur] == cur:
            return default
        seen.add(cur)
        cur = anim_rows[cur]
    return cur


def retail_start(model, start):
    """0x101977180"""
    ids = model.ids()
    if start is not None and start >= 0 and start in ids:
        return start
    if 127 in ids:
        return 127
    return 0 if 0 in ids else 158


def source_rule(text):
    """What the client's CreateModelFromEffect asks, read from its code: 'retail' once it follows 0x101977180, else 'attach' (the attach's start, its anim, else 0)"""
    body = re.search(r"void CEffect::CreateModelFromEffect\(.*?\n\}", text, re.S)
    if not body:
        raise ValueError("no CreateModelFromEffect in the source")
    return "retail" if "EffectStartAnim" in body.group(0) else "attach"


def kit_flags(t, kit):
    """0x10045A5D0's test of the kit's flag word: the first of SpellVisualKit's two"""
    row = t["SpellVisualKit"].get(kit)
    flags = row and row.get("Flags")
    if isinstance(flags, (list, tuple)):
        return flags[0] if flags else 0
    return flags or 0


def reached_attaches(t, visuals, spell_visuals):
    """attach id -> (count of spells, example spell); missile rows -> effect name"""
    spells_of = collections.defaultdict(set)
    for sid, vs in spell_visuals.items():
        for v in vs:
            spells_of[v].add(sid)
    attach = collections.defaultdict(set)
    missiles = collections.defaultdict(set)
    kit_seen = {}

    def kit_attaches(kit):
        if kit in kit_seen:
            return kit_seen[kit]
        out = []
        for e in visuals.effects.get(kit, []):
            if e["EffectType"] == 2:
                out.append(e["Effect"])
        kit_seen[kit] = out
        return out

    for v, sids in spells_of.items():
        for event in visuals.events.get(v, []):
            for a in kit_attaches(event["SpellVisualKitID"]):
                attach[a] |= sids
        row = t["SpellVisual"].get(v)
        if row and row["SpellVisualMissileSetID"]:
            for m in visuals.missiles.get(row["SpellVisualMissileSetID"], []):
                if m["SpellVisualEffectNameID"]:
                    missiles[m["SpellVisualEffectNameID"]] |= sids
    return attach, missiles


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=paths.OUT)
    parser.add_argument("--mutate", default="")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    from retail_db2 import Tables
    from retail_items import game_table
    from retail_mounts import Visuals
    import retail_spell_walk as walk
    t = Tables()
    visuals = Visuals(t)
    table = game_table("Spell")
    shared = common.Shared(None)
    w = walk.prepare(t, visuals, table, shared)
    spell_visuals = {}
    for sid, row in w["rule"].items():
        if row and row[0]:
            spell_visuals.setdefault(sid, set()).add(row[0])
    for sid, vs in w["shown"].items():
        spell_visuals.setdefault(sid, set()).update(vs)
    attaches, missiles = reached_attaches(t, visuals, spell_visuals)
    files = walk.Files(shared.chain)
    anim_rows = {r["ID"]: r["Fallback"] for r in t["AnimationData"]}
    text = common.read_text(EFFECT_C)
    rule = source_rule(text)
    if args.mutate == "source":
        rule = "attach" if rule == "retail" else "retail"

    models = {}

    def model_of(fdid):
        if fdid not in models:
            models[fdid] = Model(files.read(fdid, "m2"))
        return models[fdid]

    def anim_of(model, fdid, seq):
        own = seq
        steps = 0
        while own["flags"] & SEQ_ALIAS and own["alias"] < len(model.seqs) and steps < 16:
            own = model.seqs[own["alias"]]
            steps += 1
        if own["flags"] & SEQ_RESIDENT:
            return None
        file = model.anim_files.get((own["id"], own["var"]))
        if not file:
            return None
        data = files.read(file, "anim")
        if data and data[:4] in (b"AFM2", b"AFSA", b"AFSB"):
            # chunked: the AFM2 chunk's bytes hold the keys
            at = 0
            while at + 8 <= len(data):
                tag, size = struct.unpack_from("<4sI", data, at)
                at += 8
                if tag == b"AFM2":
                    return data[at:at + size]
                at += size
        return data

    motions = {}

    def motion_of(fdid, seq_id):
        key = (fdid, seq_id)
        if key not in motions:
            m = model_of(fdid)
            seq = next((s for s in m.seqs if s["id"] == seq_id), None)
            if seq is None or m.problem:
                motions[key] = None
            else:
                motions[key] = m.motion(seq, anim_of(m, fdid, seq))
        return motions[key]

    def moves(motion):
        return bool(motion and (motion["bones"] or motion["uv"] or motion["alpha"] or motion["color"]))

    counts = collections.Counter()
    pairs = collections.Counter()
    rows = []
    ids = sorted(attaches)
    if args.limit:
        ids = ids[:args.limit]
    for i, aid in enumerate(ids):
        attach = t["SpellVisualKitModelAttach"].get(aid)
        if not attach:
            counts["attach row absent"] += 1
            continue
        name = t["SpellVisualEffectName"].get(attach["SpellVisualEffectNameID"])
        fdid = name and name["ModelFileDataID"]
        counts["attach rows"] += 1
        if not fdid:
            counts["attach of no model file (item, creature, none)"] += 1
            continue
        m = model_of(fdid)
        if m.problem:
            counts["model: " + m.problem.split(":")[0]] += 1
            rows.append(("problem", aid, fdid, len(attaches[aid]), m.problem))
            continue
        if not m.seqs:
            counts["model of no sequence"] += 1
            rows.append(("nosequence", aid, fdid, len(attaches[aid]), ""))
            continue
        start, anim = attach["StartAnimID"], attach["AnimID"]
        # ours, as CEffect::CreateModelFromEffect asks
        if attach["AnimKitID"]:
            counts["plays an AnimKit first (not compared)"] += 1
            continue
        ours_ask = start if start >= 0 else anim if anim >= 0 else 0
        if rule == "retail":
            ours_ask = retail_start(m, start)
        if args.mutate == "rule":
            ours_ask = 159
        ours = stock_fallback(m, ours_ask, anim_rows, m.retail)
        theirs = stock_fallback(m, retail_start(m, start), anim_rows, m.retail)
        counts["compared"] += 1
        counts["retail file" if m.retail else "3.3.5 file"] += 1
        mo, mt = motion_of(fdid, ours), motion_of(fdid, theirs)
        if ours != theirs:
            counts["another sequence than retail's"] += 1
            pairs[(ours, theirs)] += 1
            kind = "differs"
            if moves(mt) and not moves(mo):
                counts["FROZEN: retail's moves, ours moves nothing"] += 1
                kind = "frozen"
            rows.append((kind, aid, fdid, len(attaches[aid]), "%s->%s start %d anim %d" % (ours, theirs, start, anim)))
        if not moves(mt):
            counts["static by retail's own sequence too"] += 1
            if not (m.emitters or m.ribbons):
                counts["static, no emitter, no ribbon: nothing moves at all"] += 1
                rows.append(("static", aid, fdid, len(attaches[aid]), "seq %s duration %s" % (theirs, mt and mt["duration"])))
        if theirs in m.ids():
            seq = next(s for s in m.seqs if s["id"] == theirs)
            if not (seq["flags"] & SEQ_RESIDENT) and not seq["flags"] & SEQ_ALIAS:
                f = m.anim_files.get((seq["id"], seq["var"]))
                if not f:
                    counts["external sequence, no file named"] += 1
                    rows.append(("external-nofile", aid, fdid, len(attaches[aid]), str(theirs)))
                elif files.read(f, "anim") is None:
                    counts["external sequence, .anim not in the chain"] += 1
                    rows.append(("anim-missing", aid, fdid, len(attaches[aid]), "%s %s" % (theirs, f)))
    # what each file's own tracks say, for spell_effect_read.py: every sequence of each model a kit hangs or a missile flies
    expected = {"attaches": {}, "models": {}, "missiles": {}, "kits": [], "kitAttach": {}}
    # every kit with a model that a realm spell's events name: its stage as the engine's kit type, for rendering/effect_kit_walk.py (0x101823bb0: a precast 4, or 0 for a one-shot; 7 and 11 lasting, 2; the rest one-shots)
    seen_kits = {}
    for sid, vs in sorted(spell_visuals.items()):
        for visual in sorted(vs):
            for event in visuals.events.get(visual, []):
                kit = event["SpellVisualKitID"]
                if kit in seen_kits or not any(e["EffectType"] == 2 for e in visuals.effects.get(kit, [])):
                    continue
                start, end, target = event["StartEvent"], event["EndEvent"], event["TargetType"]
                kind = (4 if end != 13 else 0) if start == 1 else 2 if start in (4, 7, 11) else 1 if start in (5, 6) else 0
                seen_kits[kit] = True
                kit_rows = {}
                for e in visuals.effects.get(kit, []):
                    attach = t["SpellVisualKitModelAttach"].get(e["Effect"]) if e["EffectType"] == 2 else None
                    name = attach and t["SpellVisualEffectName"].get(attach["SpellVisualEffectNameID"])
                    if name and name["ModelFileDataID"]:
                        kit_rows.setdefault(str(name["ModelFileDataID"]), []).append({"start": attach["StartAnimID"], "kit": attach["AnimKitID"], "delay": attach["StartDelay"], "anim": attach["AnimID"], "flag20": bool(kit_flags(t, kit) & 0x20)})
                expected["kitAttach"][str(kit)] = kit_rows
                expected["kits"].append({"kit": kit, "type": kind, "spell": sid, "on": 2 if target == 2 and start in (6, 7) else 1, "start": start})
    # A creature's state kit, each row (WearStateKit, 0x101941670): the same machine, on a display of each. The ones whose file holds a sequence to go on to are read by spells/state_kit.lua
    state_displays = collections.defaultdict(list)
    for row in t["CreatureDisplayInfo"]:
        if row.get("StateSpellVisualKitID"):
            state_displays[row["StateSpellVisualKitID"]].append(row["ID"])
    state_models = set()
    state_placed = []
    for kit, displays in sorted(state_displays.items()):
        for e in visuals.effects.get(kit, []):
            attach = t["SpellVisualKitModelAttach"].get(e["Effect"]) if e["EffectType"] == 2 else None
            name = attach and t["SpellVisualEffectName"].get(attach["SpellVisualEffectNameID"])
            if name and name["ModelFileDataID"]:
                state_models.add(name["ModelFileDataID"])
                state_placed.append((kit, displays[0], name["ModelFileDataID"], attach))
                expected["kitAttach"].setdefault(str(kit), {}).setdefault(str(name["ModelFileDataID"]), []).append({"start": attach["StartAnimID"], "kit": attach["AnimKitID"], "delay": attach["StartDelay"], "anim": attach["AnimID"], "flag20": bool(kit_flags(t, kit) & 0x20)})
    for aid in ids:
        attach = t["SpellVisualKitModelAttach"].get(aid)
        name = attach and t["SpellVisualEffectName"].get(attach["SpellVisualEffectNameID"])
        fdid = name and name["ModelFileDataID"]
        if fdid:
            expected["attaches"][aid] = {"model": fdid, "start": attach["StartAnimID"], "anim": attach["AnimID"], "end": attach["EndAnimID"], "kit": attach["AnimKitID"], "flags": attach["Flags"]}
    names = {row["model"] for row in expected["attaches"].values()} | state_models
    for name_id in missiles:
        name = t["SpellVisualEffectName"].get(name_id)
        if name and name["ModelFileDataID"]:
            names.add(name["ModelFileDataID"])
            expected["missiles"][name["ModelFileDataID"]] = len(missiles[name_id])
    for fdid in sorted(names):
        m = model_of(fdid)
        if m.problem:
            expected["models"][fdid] = {"problem": m.problem}
            continue
        seqs = {}
        for s in m.seqs:
            if s["var"] == 0 or s["id"] not in seqs:
                mo = motion_of(fdid, s["id"])
                seqs[s["id"]] = dict(mo, flags=s["flags"]) if mo else None
        expected["models"][fdid] = {"emitters": m.emitters, "ribbons": m.ribbons, "sequences": seqs}
    # which rows go on from their first sequence, and how long that first is: each stood on one clip before LR38
    expected["statePlaced"] = []
    for kit, display, fdid, attach in state_placed:
        model = expected["models"].get(fdid) or {}
        sequences = model.get("sequences") or {}
        ids_held = set(sequences)
        if not ids_held or attach["AnimKitID"]:
            continue
        first = attach["StartAnimID"] if attach["StartAnimID"] >= 0 and attach["StartAnimID"] in ids_held else 127 if 127 in ids_held else 0 if 0 in ids_held else 158
        hold = attach["AnimID"] if attach["AnimID"] >= 0 and attach["AnimID"] in ids_held else 0 if kit_flags(t, kit) & 0x20 else 158 if 158 in ids_held else 0
        row = sequences.get(first)
        expected["statePlaced"].append({"kit": kit, "display": display, "placed": attach["AttachmentID"] == -1, "model": fdid, "first": first, "hold": hold, "duration": row["duration"] if row else 0, "advances": hold != first and hold in ids_held})
    print("state kits' rows: %d, %d placed; %d go on from their first sequence, %d of them placed" % (len(expected["statePlaced"]), sum(1 for r in expected["statePlaced"] if r["placed"]), sum(1 for r in expected["statePlaced"] if r["advances"]), sum(1 for r in expected["statePlaced"] if r["advances"] and r["placed"])))
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "spell_effect_expected.json"), "w", encoding="utf-8") as f:
        json.dump(expected, f)
    out = os.path.join(args.out, "spell_effect_walk.tsv")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("kind\tattach\tmodel\tspells\twhat\n")
        for row in sorted(rows, key=lambda r: (r[0], -r[3])):
            f.write("\t".join(str(x) for x in row) + "\n")
    print("source rule:", rule)
    print("models read:", len(models), "spells:", len(spell_visuals), "attach rows reached:", len(attaches), "missile names:", len(missiles))
    for k, v in sorted(counts.items(), key=lambda kv: -kv[1]):
        print("%7d  %s" % (v, k))
    print("ours -> retail's:", [("%s->%s" % k, v) for k, v in pairs.most_common(25)])
    print("written", out)
    shared.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
