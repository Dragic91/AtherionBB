"""Every mount and every playable body, walked by value over the real archives: what each state the game asks plays, by retail's rule and by ours.

  python -I tools/body_walk.py [--json <path>] [--mutate <name>]

What it reads: retail's Mount, MountXDisplay, CreatureDisplayInfo, AnimationData, ChrRaceXChrModel; the client's tables as it merges them (base, then its appendices,
a later one winning by id); the realm's world SQL for 3.3.5's own mount spells; each model's file, its skeleton chain (SKPD), its AFID list, in the client's archive order.

Rules ported, each with retail's address (docs/ledger/LR30.md):
  resolve_retail   0x1010B2530: a sequence of the id, else AnimationData.Fallback, tracking direction by the row's flags (0x10 reversed, 0x20 held); a chain that ends takes Stand,
                   then Closed (147), then the file's first sequence
  retail_kind      0x10192AEF0: the replacement lists of 0x101935040, tried before 0x1010B2530 (FlyStand and its kin, the mount's flight, the gun's)
  LOCOMOTION       0x101B5F540, chosen by 0x101B5A580: which clip each state asks
What is counted as fine: a clip the model holds, or one retail's own chain reaches. Everything else is a named drop. A fault is what a body would draw wrong:
  no model file, no skin, a skeleton or parent not in the chain, a clip's .anim not in the chain, a rider's seat that does not exist, a texture type nothing fills.

A check that can fail: --mutate breaks one input and the run must report it (offline/check_motion.py runs them all).
"""
import argparse
import collections
import json
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_files  # noqa: E402
from dbc import Dbc  # noqa: E402
from retail_db2 import Tables  # noqa: E402
from retail_npc_textures import Chain, Models, views_of  # noqa: E402
import paths  # noqa: E402

APPENDIX = "DBFilesClient\\Atherion\\"
SEQ_STRIDE = 64
SEQ_RESIDENT, SEQ_ALIAS = 0x20, 0x40
ANIM_COUNT_335 = 0x1FA
BONE_STRIDE = 88

# 0x101B5F540: the 27 ids of a locomotion table: stand; shuffle left, right; walk, run, sprint each forward, back, left, right, and two more modes; jump start, jump, jump end, land run; fall; special
T_MOUNTED_GROUND = [0, 11, 12, 4, 13, 4, 4, 4, 4, 5, 13, 5, 5, 5, 5, 143, 13, 143, 143, 143, 143, 37, 38, 39, 187, 40, 94]         # 0x10446111E
T_MOUNTED_CAN_FLY = [0, 11, 12, 4, 13, 4, 4, 4, 4, 5, 13, 5, 5, 5, 5, 143, 13, 143, 143, 143, 143, 564, -1, 572, 574, 40, 94]      # 0x10446118A
T_MOUNTED_SWIM = [532, -1, -1, 544, 546, 536, 538, 544, 544, 540, 546, 536, 538, 540, 540, 542, 546, 536, 538, 542, 542] + [-1] * 6  # 0x1044611C0
T_MOUNTED_FLY = [548, -1, -1, 560, 562, 552, 554, 560, 560, 556, 562, 552, 554, 556, 556, 558, 562, 552, 554, 558, 558, 564, -1, 572, 574, 40, -1]  # 0x10446122C
T_MOUNTED_GLIDE = [548, 1520, 1522, 1524, 1526, 1532, 1532, 1528, 1530, 1524, 1526, 1532, 1532, 1528, 1530, 1524, 1526, 1532, 1532, 1528, 1530, 564, -1, 572, 574, 40, -1]  # 0x104461262
T_ON_FOOT = [0, 11, 12, 4, 13, 4, 4, 4, 4, 5, 1146, 5, 5, 5, 5, 143, 1146, 143, 143, 143, 143, 37, 38, 39, 187, 40, -1]            # 0x104461010
SLOT_NAMES = ["stand", "shuffle left", "shuffle right", "walk", "walk back", "walk left", "walk right", "walk 4", "walk 5", "run", "run back", "run left", "run right", "run 4", "run 5",
              "sprint", "sprint back", "sprint left", "sprint right", "sprint 4", "sprint 5", "jump start", "jump", "jump end", "land run", "fall", "special"]
TABLES = [("ground", T_MOUNTED_GROUND), ("ground, may fly", T_MOUNTED_CAN_FLY), ("swim", T_MOUNTED_SWIM), ("fly", T_MOUNTED_FLY), ("glide", T_MOUNTED_GLIDE)]
# 0x101B5A0E0 and 0x101B50800's glide branch, as SKYRIDING_AUDIT.md and Skyriding.cpp name them
SKYRIDING_CLIPS = [1722, 1678, 1530, 1532, 1704, 1680, 1702, 1726, 1032]
# Asked of the pinned build's CDN by retail_files.py: "not in the build (CascLib error 2)". The Sun Roc family's kits name them; retail has nothing to draw there either.
NOT_IN_BUILD = {5569152, 6022679}

# 0x101935040, the replacement lists; (id, flag): a flag 0x10 reversed, 0x20 held, 0x80 the bit 0x100 of the segment, 0xFFFF the end of a hold's run
KIND1 = {229: [229, 193, 548, 41, 532, 0], 422: [422, 229, 193, 548, 41, 532, 0], 240: [240, 229, 193, 548, 41, 532, 0], 241: [241, 229, 193, 548, 41, 532, 0], 320: [320, 91, 0],
         364: [364, 271, 233, 229, 135, 556, 560, 558, 42, 540, 544, 542, 4, 0], 558: [558, 556, 560, 542, 540, 544, 364, 135, 531, 525, 527, 530, 524, 526, 42, 229, 0], 360: [360, 230, 131, 1, 0],
         361: [361, 360, 235, 230, 132, 131, 6, 1, 0]}


def u16(b, at):
    return struct.unpack_from("<H", b, at)[0]


def u32(b, at):
    return struct.unpack_from("<I", b, at)[0]


class Rig:
    """A model's sequences as the client's M2Retail merges them: the child's, then what its parents add"""

    def __init__(self):
        self.sequences = {}       # (id, variation) -> dict
        self.ids = set()
        self.files = {}           # (id, variation) -> .anim FileDataID
        self.attachments = set()
        self.problem = None
        self.skeletons = []
        self.anim_names = set()
        self.version = 0


def seq_records(blob, count, offset):
    out = []
    if offset + count * SEQ_STRIDE > len(blob):
        return None
    for i in range(count):
        p = offset + i * SEQ_STRIDE
        out.append({"id": u16(blob, p), "var": u16(blob, p + 2), "duration": u32(blob, p + 4), "speed": struct.unpack_from("<f", blob, p + 8)[0], "flags": u32(blob, p + 12),
                    "alias": u16(blob, p + 62), "index": i, "bounds": struct.unpack_from("<6f", blob, p + 32)})
    return out


def attachment_ids(blob, count, offset):
    # the 40 byte record of 3.3.5 and retail: id at 0 (M2Retail R_ATTACHMENT)
    if offset + count * 40 > len(blob):
        return None
    return {struct.unpack_from("<I", blob, offset + i * 40)[0] for i in range(count)}


class Rigs:
    def __init__(self, chain, mutate=None):
        self.chain = chain
        self.mutate = mutate
        self.cache = {}

    def of(self, name):
        key = name.lower()
        if key not in self.cache:
            self.cache[key] = self._read(name)
        return self.cache[key]

    def _read(self, name):
        rig = Rig()
        data = self.chain.read(name)
        if data is None:
            rig.problem = "model not in the chain"
            return rig
        try:
            if data[:4] == b"MD20":
                self._stock(data, rig, name)
            elif data[:4] == b"MD21":
                self._retail(data, rig)
            else:
                rig.problem = "model of format %r" % data[:4]
        except (struct.error, ValueError, IndexError, KeyError) as e:
            rig.problem = "unreadable: %s" % e
        return rig

    def _take(self, rig, records, files):
        for r in records:
            key = (r["id"], r["var"])
            if key not in rig.sequences:
                r["file"] = files.get(key, 0)
                rig.sequences[key] = r
                rig.ids.add(r["id"])

    def _stock(self, md, rig, name):
        rig.version = u32(md, 4)
        records = seq_records(md, u32(md, 0x1C), u32(md, 0x20))
        if records is None:
            raise ValueError("sequence table past the file")
        self._take(rig, records, {})
        rig.attachments = attachment_ids(md, u32(md, 0xF0), u32(md, 0xF4)) or set()
        stem = name.rsplit(".", 1)[0]
        # 3.3.5's own external clips: <stem><id>-<variation>.anim
        for key, r in rig.sequences.items():
            if not (r["flags"] & (SEQ_RESIDENT | SEQ_ALIAS)):
                r["stock_anim"] = "%s%04d-%02d.anim" % (stem, key[0], key[1])

    def _retail(self, data, rig):
        chunks = views_of(data)
        md = chunks["MD21"]
        rig.version = u32(md, 4)
        files = {}
        if "AFID" in chunks:
            a = bytes(chunks["AFID"])
            for p in range(0, len(a) - 7, 8):
                files[(u16(a, p), u16(a, p + 2))] = u32(a, p + 4)
        count, offset = u32(md, 0x1C), u32(md, 0x20)
        if count:
            records = seq_records(md, count, offset)
            if records is None:
                raise ValueError("sequence table past the body")
            self._take(rig, records, files)
        attachments = attachment_ids(md, u32(md, 0xF0), u32(md, 0xF4))
        rig.attachments |= attachments or set()
        skel = retail_files.ids(bytes(chunks["SKID"]))[0] if "SKID" in chunks else 0
        seen = []
        while skel:
            if skel in seen or len(seen) >= 8:
                rig.problem = "skeleton parents loop"
                return
            seen.append(skel)
            name = "FileData\\%d.skel" % skel
            rig.skeletons.append(skel)
            blob = self.chain.read(name)
            if blob is None:
                rig.problem = "skeleton %d not in the chain" % skel
                return
            parts = views_of(blob)
            sfiles = {}
            if "AFID" in parts:
                a = bytes(parts["AFID"])
                for p in range(0, len(a) - 7, 8):
                    sfiles[(u16(a, p), u16(a, p + 2))] = u32(a, p + 4)
            if "SKS1" in parts:
                s = bytes(parts["SKS1"])
                records = seq_records(s, u32(s, 8), u32(s, 12))
                if records is None:
                    raise ValueError("a skeleton's sequences past its chunk")
                self._take(rig, records, sfiles)
            if "SKA1" in parts:
                s = bytes(parts["SKA1"])
                rig.attachments |= attachment_ids(s, u32(s, 0), u32(s, 4)) or set()
            skel = u32(bytes(parts["SKPD"]), 8) if "SKPD" in parts else 0


class AnimTable:
    """AnimationData as retail holds it: id -> (fallback, flags, behaviour, tier)"""

    def __init__(self, tables):
        self.rows = {r["ID"]: (r["Fallback"], r["Flags"][0], r["BehaviorID"], r["BehaviorTier"]) for r in tables["AnimationData"]}


def resolve_retail(rig, table, anim):
    """0x1010B2530: (sequence id, mode, chain, fell). Mode 0 plain, 1 reversed, 2 and 3 held (the engine's SequenceFallbackById has the same three)."""
    ids = rig.ids
    if not ids:
        return None, 0, [], True
    # 0x10192AEF0: a unit's lists come first
    for listed in KIND1.get(anim, ()):
        if listed in ids:
            return listed, 0, [anim, listed], False
    visited = set()
    direction, reversals = 1, 0
    id_ = anim
    chain = [id_]
    while id_ not in ids:
        row = table.rows.get(id_)
        if id_ in visited or row is None or id_ > 0x749 or row[0] == id_:
            default = 0 if 0 in ids else 147 if 147 in ids else min(k[0] for k, r in rig.sequences.items() if r["index"] == 0) if False else first_id(rig)
            return default, 0, chain + [default], True
        visited.add(id_)
        fallback, flags = row[0], row[1]
        if flags & 0x10:
            reversals += direction
            direction = -direction
        if flags & 0x20:
            reversals += direction
            direction = 0
        id_ = fallback
        chain.append(id_)
    mode = 0 if direction > 0 else 1 if direction < 0 else (reversals > 0) + 2
    return id_, mode, chain, False


def clip_speed(rig, table, anim):
    """vtable +80, 0x1010CD9A0: the speed of what the id plays; 0 when nothing"""
    got, _, _, _ = resolve_retail(rig, table, anim)
    r = rig.sequences.get((got, 0))
    return abs(r["speed"]) if r else 0.0


def retail_clip(rig, anim_table, table, mode, speed, walk, scale):
    """The moving branch of 0x101B50800 (Unit_C.cpp RetailLocoClip): the id it asks"""
    EPS = 2.3841858e-7
    to_run, to_sprint = walk + walk, 11.0
    w = clip_speed(rig, anim_table, table[3 + mode])
    if w < EPS and mode:
        w = clip_speed(rig, anim_table, table[3])
    if w >= EPS:
        to_run = w * 1.75 / scale
    r = clip_speed(rig, anim_table, table[9 + mode])
    run_own = r >= EPS
    if r < EPS and mode:
        r = clip_speed(rig, anim_table, table[9])
    if r >= EPS:
        to_sprint = r * 1.65 / scale
    p = clip_speed(rig, anim_table, table[15 + mode])
    if p < EPS and mode:
        p = clip_speed(rig, anim_table, table[15])
    if p < 4.7683716e-7:
        p = 0.0
    slow = False
    if abs(scale - 1.0) >= 4.7683716e-7:
        if scale > 1.0:
            got, _, _, _ = resolve_retail(rig, anim_table, 0)
            q = rig.sequences.get((got, 0))
            grow = (scale - 1.0) * 0.15 + 1.0
            if q:
                b = q["bounds"]
                if b[3] >= b[0] and b[4] >= b[1] and b[5] >= b[2]:
                    size = min(b[4] - b[1], b[3] - b[0]) * scale
                    grow = 0.15 * size + 0.4 if size > 4.0 else 1.0
            slow = speed > to_run
        else:
            grow = (scale - 1.0) * 0.6 + 1.0
        to_sprint *= grow
        to_run *= grow
    if speed >= (min(p, to_sprint) if p else to_sprint):
        gait, slow = 2, False
    elif speed > to_run:
        gait, slow = 1, False
    else:
        gait = 1 if slow else 0
    clip = table[3 + gait * 6 + mode]
    if mode == 1 and gait == 1 and not run_own:
        clip = table[4]
    if slow:
        clip = {5: 1346, 234: 1347}.get(clip, clip)
    return clip


def old_clip(table_name, mode, speed, walk):
    """What Unit_C.cpp asked before ledger LR30: ChooseMovementAnim's fixed speeds, RetailMountAnim's fly and swim slots"""
    if table_name in ("fly", "swim"):
        ids = {"fly": (556, 550, 552, 554), "swim": (540, 534, 536, 538)}[table_name]
        return ids[mode]
    if mode == 1:
        return 13
    if speed >= 11.0:
        return 143
    return 5 if walk + walk < speed else 4


def first_id(rig):
    best = None
    for r in rig.sequences.values():
        if best is None or r["index"] < best["index"]:
            best = r
    return best["id"]


def motion_problem(rig, chain_, anim_id):
    """Why a sequence of the rig would play no motion: its .anim not in the chain. A sequence with no file plays at the tracks' values (M2Retail::ResidentWithoutFile): reported apart."""
    r = rig.sequences.get((anim_id, 0))
    if r is None:
        return "no such sequence"
    seen = 0
    # an alias plays another row's motion: M2Retail::AnimationOwner
    while r["flags"] & SEQ_ALIAS:
        seen += 1
        target = next((o for o in rig.sequences.values() if o["index"] == r["alias"]), None)
        if target is None or seen > 64:
            return None
        r = target
    if r["flags"] & SEQ_RESIDENT:
        return None
    if r.get("stock_anim"):
        return None if chain_.owner(r["stock_anim"]) else "stock .anim not in the chain"
    if not r.get("file"):
        return "external with no file"
    return None if chain_.owner("FileData\\%d.anim" % r["file"]) else ".anim %d not in the chain" % r["file"]


def clip_amplitude(md, sequence_index):
    """How far a resident clip moves its bones, in degrees: the largest rotation any bone's keys of it make from the clip's first key, and how many bones have keys. MD21's body: bones at 0x2C,
    88 bytes each, the rotation track at 0x24 (its keys compressed quaternions, 8 bytes). Reads nothing outside the body."""
    count, offset = u32(md, 0x2C), u32(md, 0x30)
    size = len(md)
    if offset + count * BONE_STRIDE > size:
        return None
    largest = 0.0
    keyed = 0
    for b in range(count):
        track = offset + b * BONE_STRIDE + 0x24
        if u16(md, track + 2) != 0xFFFF:
            continue            # a global loop runs whatever clip plays
        n, at = u32(md, track + 12), u32(md, track + 16)
        if sequence_index >= n or at + (sequence_index + 1) * 8 > size:
            continue
        keys, keys_at = struct.unpack_from("<II", md, at + sequence_index * 8)
        if keys < 2 or keys_at + keys * 8 > size:
            continue
        keyed += 1
        first = struct.unpack_from("<4h", md, keys_at)
        for k in range(1, keys, max(1, keys // 16)):
            q = struct.unpack_from("<4h", md, keys_at + k * 8)
            dot = abs(sum(first[i] * q[i] for i in range(4))) / (32767.0 * 32767.0)
            angle = 2.0 * math.degrees(math.acos(min(1.0, dot)))
            largest = max(largest, angle)
    return largest, keyed


def client_table(chain, name):
    """A table as the client merges it, DBClient.cpp: the base, then Atherion\\<name>.dbc, then .2 to .16, a later row winning by id: {id: (Dbc, row)}"""
    rows = {}
    base = chain.read("DBFilesClient\\%s.dbc" % name)
    if base:
        d = Dbc(base)
        for i in range(d.count):
            rows[d.u32(i, 0)] = (d, i)
    for n in range(1, 17):
        path = APPENDIX + (name + ".dbc" if n == 1 else "%s.%d.dbc" % (name, n))
        data = chain.read(path)
        if data:
            d = Dbc(data)
            for i in range(d.count):
                rows[d.u32(i, 0)] = (d, i)
    return rows


class HidingChain(Chain):
    """The chain with names taken out: what a mutated run walks"""

    def __init__(self):
        Chain.__init__(self)
        self.hidden = set()

    def owner(self, name):
        return None if name.lower().replace("/", "\\") in self.hidden else Chain.owner(self, name)

    def read(self, name):
        return None if name.lower().replace("/", "\\") in self.hidden else Chain.read(self, name)


def cpp_tables(text):
    """The locomotion tables as Unit_C.cpp holds them: {name: [27 ids]}"""
    import re
    out = {}
    for name, body in re.findall(r"static const int16_t (kLoco\w+)\[27\] = \{([^}]*)\}", text):
        out[name] = [int(x) for x in body.split(",")]
    return out


# Unit_C.cpp's name of each table of retail's the walk holds
CPP_NAMES = {"kLocoFoot": T_ON_FOOT, "kLocoMounted": T_MOUNTED_GROUND, "kLocoMountedCanFly": T_MOUNTED_CAN_FLY, "kLocoMountedSwim": T_MOUNTED_SWIM, "kLocoMountedFly": T_MOUNTED_FLY}


def table_faults(text):
    """Against retail's tables: a table Unit_C.cpp lacks, or one of its ids changed"""
    held = cpp_tables(text)
    out = []
    for name, ids in CPP_NAMES.items():
        if name not in held:
            out.append("Unit_C.cpp has no table %s" % name)
        elif held[name] != ids:
            out.append("Unit_C.cpp's %s differs from retail's 0x101B5F540: %s" % (name, [(i, a, b) for i, (a, b) in enumerate(zip(held[name], ids)) if a != b][:4]))
    return out


def walk_files(walk, label, rig):
    """Every clip of the model, the table's or any other (a spell's, an emote's): its .anim where it is external; a clip with no file plays at the tracks' values (M2Retail::ResidentWithoutFile)"""
    for key, r in rig.sequences.items():
        if r["flags"] & (SEQ_RESIDENT | SEQ_ALIAS):
            continue
        walk.counts["external clips walked"] += 1
        if r.get("stock_anim"):
            if not walk.chain.owner(r["stock_anim"]):
                walk.fault("an external clip's file not in the chain", "%s: %s: %s" % (label, key, r["stock_anim"]))
        elif r.get("file"):
            if not walk.chain.owner("FileData\\%d.anim" % r["file"]):
                walk.fault("an external clip's file not in the chain", "%s: %s: .anim %d" % (label, key, r["file"]))
        else:
            walk.counts["external clips no file names (they play the tracks' values)"] += 1
            walk.drop("external clip no file names", "%s: %s" % (label, key))


# What of retail's rule lives in source, not tables: (file under client/WoW/Source, the text that must stand, what breaks without it, a wrong value to prove the check sees it). A source check: it says the
# code still says this, not that a client does; proofs/S_loco.lua reads that.
SOURCE_FACTS = [
    ("Object/ObjectClient/Unit_C.cpp", "toRun = walkClip * 1.75f / scale;", "0x101B50800's walk to run", "toRun = walkClip * 1.5f / scale;"),
    ("Object/ObjectClient/Unit_C.cpp", "toSprint = runClip * 1.65f / scale;", "0x101B50800's run to sprint", "toSprint = runClip * 1.75f / scale;"),
    ("Object/ObjectClient/Unit_C.cpp", "return rate > 2.0f ? 0.25f * rate + 1.5f : rate;", "0x10191FC90's cap", "return rate;"),
    ("Object/ObjectClient/Unit_C.cpp", "targetRoll = -0.050000001f * facingDelta / elapsed;", "0x101B586A0's roll", "targetRoll = -0.15000001f * facingDelta / elapsed;"),
    ("Object/ObjectClient/Unit_C.cpp", "float rate = swimming ? 3.0f : 2.5f;", "0x101B586A0's pitch", "float rate = 12.566371f;"),
    ("Object/ObjectClient/Unit_C.cpp", "if (behavior == 37 || sequenceId == 564) {", "take off's state must end on a retail mount's clip", "if (behavior == 37) {"),
    ("Object/ObjectClient/Unit_C.cpp", "clip == ANIM_STAND ? 300 : 250", "kits 43 and 44's floors", "clip == ANIM_STAND ? 0 : 0"),
    ("Object/Movement.cpp", "if (untilBeat && untilBeat < step) {", "a step of 0 at the heartbeat froze the client", "if (untilBeat < step) {"),
    ("Object/MovementGlide.cpp", "if (until > 0) {", "a glide timer's step of 0 froze the client", "if (until >= -2147483647 - 1) {"),
    ("Retail/Bodies/CreatureDisplays.cpp", "return riderModel ? factor * riderModel->m_mountScaleOther[index] : factor;", "0x101C295D0's rider column", "return factor;"),
    ("Retail/Bodies/CreatureDisplays.cpp", "float factor = mountModel->m_mountScaleSelf;", "0x101C295D0's mount column", "float factor = 1.0f;"),
    ("Object/ObjectClient/Player_C.cpp", "box.t.z = std::max(fitHeight, modelData->m_collisionHeight) * scale + box.t.z;", "who is dismounted under a ceiling stays 3.3.5's: retail has no such test", "box.t.z = height * scale + box.t.z;"),
    ("Retail/Bodies/ModelSceneApi.cpp", "if (rider->m_model->m_attachParent) {", "an unattached rider's model deleted under its actor", "if (rider->m_model) {"),
    ("Retail/Bodies/ModelSceneApi.cpp", "if (above == rider->m_model) {", "a model on itself hangs AttachToParent", "if (false) {"),
    ("Object/ObjectClient/Unit_C.cpp", "if (this->m_awaitingEndAnimId != -1 && !(g_gxPerfOff & (1u << 27))) {", "a clip asked while its model loaded, played under another id, froze the body on its last frame: the Val'kyr of Acherus", "if (false) {"),
    # LR36, the creator. proofs/S_creator.py is the behaviour
    ("Retail/Glue/GlueKits.cpp", "model->SetAnimating(1);", "a kit's model placed by a positioner neither moved nor drew", "model->SetAnimating(0);"),
    ("Retail/Glue/GlueKits.cpp", "model->m_fFlags |= 0x8 | 0x10000;", "a kit's model placed by a positioner neither moved nor drew", "model->m_fFlags |= 0;"),
    ("Retail/Glue/GlueKits.cpp", "ended = std::find(s_attachedEnded.begin(), s_attachedEnded.end(), model) != s_attachedEnded.end();", "0x1017cf3a0: a kit's effect stood on its last frame until the kit ended", "ended = false;"),
    ("Retail/Glue/CharacterCreateApi.cpp", "s_creator.m_beginAnimations = true;", "0x1017cec10: a click on a class began nothing", "s_creator.m_beginAnimations = false;"),
    ("Retail/Glue/CharacterCreateApi.cpp", "GlueKits::Play(idle, s_creator.m_model, nullptr, true, noBlending ? ANIMKIT_NO_BLEND : 0);", "0x101806560: the class idle loops", "GlueKits::Play(idle, s_creator.m_model, nullptr, true, 0x10);"),
    ("Retail/Visuals/AnimKit.cpp", "if (!unit) {\n        for (const UnitKits::Hold& hold : released) {", "a model's kit held a key bone for good", "if (false) {\n        for (const UnitKits::Hold& hold : released) {"),
]


def source_faults(read):
    """`read(file)` gives a file's text: every fact that no longer stands"""
    return ["%s: no \"%s\": %s" % (path, text, why) for path, text, why, _ in SOURCE_FACTS if text not in read(path)]


class Walk:
    def __init__(self, mutate=None, only=None, hide=()):
        self.mutate = mutate
        self.only = only
        self.chain = HidingChain()
        self.chain.hidden.update(n.lower() for n in hide)
        self.t = Tables(lean=())
        self.rigs = Rigs(self.chain, mutate)
        self.models = Models(self.chain)
        self.anim = AnimTable(self.t)
        if mutate == "fallback":
            # the check must see a wrong chain: run's fallback cut
            f = self.anim.rows[5]
            self.anim.rows[5] = (5, f[1], f[2], f[3])
        self.counts = collections.Counter()
        self.faults = collections.defaultdict(list)
        self.drops = collections.defaultdict(list)
        self.state_table = collections.defaultdict(collections.Counter)
        self.fallbacks = collections.Counter()
        self.model_mount = {}
        self.table_compare = collections.defaultdict(collections.Counter)
        self.table_ids = collections.Counter()
        self.motion = collections.defaultdict(collections.Counter)
        self.motion_examples = collections.defaultdict(list)
        self.compared = collections.defaultdict(collections.Counter)
        self.compared_examples = collections.defaultdict(list)
        self.body_states = collections.defaultdict(collections.Counter)
        self.body_ended = collections.defaultdict(list)
        self.creator_files = set()

    def fault(self, kind, what):
        self.faults[kind].append(what)

    def drop(self, kind, what):
        self.drops[kind].append(what)

    # ---- which mounts the game can reach, and through what

    def mount_rows(self):
        t = self.t
        displays = collections.defaultdict(list)
        for r in t["MountXDisplay"]:
            displays[r["MountID"]].append(r)
        ledger = {}
        path = os.path.join(paths.ROOT, "ledger", "mounts.tsv")
        with open(path, encoding="utf-8") as f:
            for line in f:
                if not line.startswith("#") and "\t" in line:
                    k, v = line.rstrip("\n").split("\t")[:2]
                    ledger[k] = int(v)
        spell_table = client_table(self.chain, "Spell")
        realm = self.realm_mount_creatures()
        out = []
        for m in sorted(t["Mount"], key=lambda r: r["ID"]):
            rows = sorted(displays.get(m["ID"], []), key=lambda r: (r["PlayerConditionID"] != 0, r["ID"]))
            source = m["SourceSpellID"]
            sid = ledger.get("spell:%d" % m["ID"])
            row = {"mount": m["ID"], "name": m["Name_lang"], "spell": source, "type": m["MountTypeID"], "flags": m["Flags"], "retail_displays": [r["CreatureDisplayInfoID"] for r in rows]}
            if sid:
                row["path"] = "ported"
                row["our_spell"] = sid
                row["displays"] = [ledger.get("display:%d" % rows[0]["CreatureDisplayInfoID"])] if rows else []
            elif source in spell_table:
                # 3.3.5's own spell: the realm's creature names the display (effect 0's misc value through creature_template_model)
                row["path"] = "3.3.5 spell"
                d, i = spell_table[source]
                creature = 0
                for k in range(3):
                    if d.u32(i, 95 + k) == 78:
                        creature = d.u32(i, 110 + k)
                row["creature"] = creature
                row["displays"] = realm.get(creature, [])
            else:
                row["path"] = "not on the realm"
                row["displays"] = []
            if len(rows) > 1:
                # retail chooses among them by PlayerCondition (a class hall's mount by covenant, a mount by faction): the realm's creature shows one
                self.drop("displays by a condition the realm's creature cannot show", "mount %d (%s): shows %s of %s" % (m["ID"], m["Name_lang"], row["displays"][:1], [r["CreatureDisplayInfoID"] for r in rows]))
            out.append(row)
        return out

    def realm_mount_creatures(self):
        import world_sql
        out = collections.defaultdict(list)
        for r in world_sql.rows("creature_template_model"):
            out[r["CreatureID"]].append(r["CreatureDisplayID"])
        return out

    # ---- a display, its model, its clips

    def walk_display(self, row, display_id, display_rows, model_rows, retail_of):
        rec = display_rows.get(display_id)
        if not rec:
            self.fault("display not in the client's table", "mount %d (%s): display %s" % (row["mount"], row["name"], display_id))
            return None
        d, i = rec
        model = model_rows.get(d.u32(i, 1))
        if not model:
            self.fault("display names no model row", "mount %d: display %d model %d" % (row["mount"], display_id, d.u32(i, 1)))
            return None
        md, mi = model
        name = md.str(mi, 2).replace("/", "\\")
        low = name.lower()
        if low.endswith((".mdx", ".mdl")):
            name = name[:-4] + ".m2"
        rig = self.rigs.of(name)
        if rig.problem:
            self.fault("model: " + rig.problem.split(" %")[0].split(" not ")[-1 if " not " in rig.problem else 0], "mount %d (%s): %s: %s" % (row["mount"], row["name"], name, rig.problem))
            return None
        return {"name": name, "rig": rig, "display": display_id, "scale": d.f32(i, 4), "row": rec}

    def walk_clips(self, row, shown):
        rig = shown["rig"]
        flies = row.get("flies", True)
        results = {}
        for label, table in TABLES:
            for slot, anim in enumerate(table):
                if anim < 0:
                    continue
                got, mode, chain, fell = resolve_retail(rig, self.anim, anim)
                state = "%s: %s" % (label, SLOT_NAMES[slot])
                if got == anim:
                    verdict = "held"
                elif fell:
                    verdict = "chain ended: retail's default, %d" % got
                else:
                    verdict = "retail's chain to %d%s" % (got, " reversed" if mode == 1 else " held" if mode >= 2 else "")
                self.state_table[state]["held" if got == anim else "default" if fell else "chain"] += 1
                if got != anim:
                    self.fallbacks[(anim, got, mode, fell)] += 1
                results[anim] = (got, mode, fell, verdict)
                why = motion_problem(rig, self.chain, got)
                if why:
                    kind = "clip plays no motion: " + (".anim missing" if ".anim" in why else why)
                    if why == "external with no file":
                        self.counts["clips external with no file (retail plays the tracks' values)"] += 1
                    else:
                        self.fault(kind, "mount %d (%s) %s: %s -> %d: %s" % (row["mount"], row["name"], state, anim, got, why))
        # does what plays move? The owner's report, no movement animation in a glide: by the keys of the clip each glide and flight state resolves to
        data = self.chain.read(shown["name"])
        md = views_of(data).get("MD21") if data and data[:4] == b"MD21" else None
        if md is not None and not rig.skeletons:
            for anim in SKYRIDING_CLIPS[:4] + [556, 558, 548, 5, 143, 4]:
                got, _, _, _ = resolve_retail(rig, self.anim, anim)
                r = rig.sequences.get((got, 0))
                if not r or r["flags"] & SEQ_ALIAS or not r["flags"] & SEQ_RESIDENT:
                    self.motion[anim]["external or alias"] += 1
                    continue
                result = clip_amplitude(md, r["index"])
                if result is None:
                    self.motion[anim]["unread"] += 1
                    continue
                largest, keyed = result
                bucket = "still (no bone over 1 degree)" if largest < 1.0 else "under 10 degrees" if largest < 10.0 else "moves"
                self.motion[anim][bucket] += 1
                if bucket.startswith("still") and len(self.motion_examples[anim]) < 4:
                    self.motion_examples[anim].append("%s plays %d, %d bones keyed" % (shown["name"], got, keyed))
        del data, md
        for anim in SKYRIDING_CLIPS:
            got, mode, chain, fell = resolve_retail(rig, self.anim, anim)
            self.state_table["skyriding %d" % anim]["held" if got == anim else "default" if fell else "chain"] += 1
            if got != anim:
                self.fallbacks[(anim, got, mode, fell)] += 1
            why = motion_problem(rig, self.chain, got)
            if why and why != "external with no file":
                self.fault("clip plays no motion: .anim missing", "mount %d skyriding %d -> %d: %s" % (row["mount"], anim, got, why))
        # the seat
        if 0 not in rig.attachments:
            self.counts["models with no seat attachment 0 (the rider falls to his height: Unit_C.cpp:1398)"] += 1
            self.drop("no seat attachment", "mount %d (%s): %s" % (row["mount"], row["name"], shown["name"]))

    def walk_mounts(self):
        t = self.t
        display_rows = client_table(self.chain, "CreatureDisplayInfo")
        model_rows = client_table(self.chain, "CreatureModelData")
        retail_of = {}
        rows = self.mount_rows()
        self.counts["Mount rows of retail"] = len(rows)
        seen_models = set()
        self.walk_visuals([r for r in rows if not self.only or r["mount"] in self.only])
        for row in rows:
            if self.only and row["mount"] not in self.only:
                continue
            self.counts["mounts: " + row["path"]] += 1
            if row["path"] == "not on the realm":
                self.drop("mount not on the realm", "mount %d (%s) spell %d: %s" % (row["mount"], row["name"], row["spell"], "no display" if not row["retail_displays"] else "displays %s" % row["retail_displays"][:3]))
                continue
            if not row["displays"]:
                self.fault("mount reaches no display", "mount %d (%s) via %s" % (row["mount"], row["name"], row["path"]))
                continue
            for display in row["displays"]:
                shown = self.walk_display(row, display, display_rows, model_rows, retail_of)
                if not shown:
                    continue
                self.counts["mount displays walked"] += 1
                if shown["name"].lower() not in seen_models:
                    seen_models.add(shown["name"].lower())
                    self.model_mount[shown["name"].lower()] = row["mount"]
                    self.counts["distinct mount models"] += 1
                    self.walk_clips(row, shown)
                    self.compare_clips(row, shown, shown["scale"] or 1.0)
                    walk_files(self, "mount %d" % row["mount"], shown["rig"])
                    if shown["name"].lower().startswith("filedata\\"):
                        self.counts["models retail's"] += 1
                    else:
                        self.counts["models 3.3.5's or Reforged's"] += 1
                        self.drop("mount on a pre-retail model", "mount %d (%s): %s" % (row["mount"], row["name"], shown["name"]))

    def walk_visuals(self, rows):
        """The summon: the spell's visual, and the kits a display and a mount name (poof, state, special), each file those kits play in the chain"""
        import retail_mounts
        t = self.t
        visuals = retail_mounts.Visuals(t)
        displays = {}
        for r in t["MountXDisplay"]:
            displays.setdefault(r["MountID"], []).append(r["CreatureDisplayInfoID"])
        specials = {r["ID"]: r for r in t["Mount"]}
        for row in rows:
            files = {}
            visual = visuals.of_spell(row["spell"])
            if visual:
                self.counts["mounts with retail's summon visual"] += 1
                visuals.visual_files(visual, files)
            else:
                self.counts["mounts whose spell has no plain visual"] += 1
                self.drop("no plain SpellXSpellVisual row for the summon", "mount %d (%s) spell %d" % (row["mount"], row["name"], row["spell"]))
            kits = [specials[row["mount"]]["MountSpecialSpellVisualKitID"]]
            for display in displays.get(row["mount"], [])[:1]:
                d = t["CreatureDisplayInfo"].get(display)
                if d:
                    kits += [d["MountPoofSpellVisualKitID"], d["StateSpellVisualKitID"]]
            for kit in kits:
                if kit:
                    visuals.kit_files(kit, files)
            for fdid, ext in files.items():
                self.counts["summon files walked"] += 1
                if not self.chain.owner("FileData\\%d.%s" % (fdid, ext)):
                    if fdid in NOT_IN_BUILD:
                        self.drop("a mount's summon names a file retail's build itself has not got", "mount %d (%s): %d.%s" % (row["mount"], row["name"], fdid, ext))
                    elif ext in ("m2", "blp"):
                        self.fault("a mount's summon names a file not in the chain", "mount %d (%s): %d.%s" % (row["mount"], row["name"], fdid, ext))
                    else:
                        self.counts["summon sounds not in the chain"] += 1
                        self.drop("a mount's summon names a sound not in the chain", "mount %d: %d.%s" % (row["mount"], fdid, ext))

    def old_table(self):
        """AnimationData as ours read it before LR30: the client's 3.3.5 rows under 506, retail's past them"""
        if getattr(self, "_old", None) is None:
            rows = dict(self.anim.rows)
            for i, (d, row) in client_table(self.chain, "AnimationData").items():
                rows[i] = (d.u32(row, 5), d.u32(row, 4), d.u32(row, 6), d.u32(row, 7))
            self._old = AnimTable.__new__(AnimTable)
            self._old.rows = rows
        return self._old

    def compare_clips(self, row, shown, scale):
        """Old against retail's rule, at the speeds the game has: per speed and mode, whether the sequence on the screen differs"""
        rig = shown["rig"]
        old_rows = self.old_table()
        cases = [("ground", T_MOUNTED_GROUND, [(2.5, "walk"), (7.0, "run"), (11.2, "60%"), (14.0, "100%")]),
                 ("swim", T_MOUNTED_SWIM, [(4.72, "swim")]),
                 ("fly", T_MOUNTED_FLY, [(17.5, "150%"), (26.6, "280%"), (28.7, "310%")])]
        for name, table, speeds in cases:
            for speed, label in speeds:
                for mode, mode_name in enumerate(("forward", "back", "left", "right")):
                    want = retail_clip(rig, self.anim, table, mode, speed, 2.5, scale)
                    was = old_clip(name, mode, speed, 2.5)
                    a = resolve_retail(rig, self.anim, want)
                    b = resolve_retail(rig, old_rows, was)
                    key = "%s %s %s" % (name, label, mode_name)
                    self.compared[key]["same" if a[0] == b[0] and a[1] == b[1] else "other"] += 1
                    if a[0] != b[0] or a[1] != b[1]:
                        if len(self.compared_examples[key]) < 3:
                            self.compared_examples[key].append("%s: ours %d->%d, retail %d->%d" % (shown["name"], was, b[0], want, a[0]))

    def walk_bodies(self):
        t = self.t
        models = {r["ID"]: r for r in t["ChrModel"]}
        displays = t["CreatureDisplayInfo"]
        model_data = t["CreatureModelData"]
        client_races = client_table(self.chain, "ChrRaces")
        asks = {}
        for name in ("Emotes",):
            d = client_table(self.chain, name)
            for i, (tb, row) in d.items():
                if tb.u32(row, 2):
                    asks[tb.u32(row, 2)] = "emote"
        for i, (tb, row) in client_table(self.chain, "SpellVisualKit").items():
            for col in (1, 2):
                v = tb.i32(row, col)
                if v > 0:
                    asks[v] = "spell kit"
        fixed = {0: "stand", 1: "death", 3: "hold", 4: "walk", 5: "run", 6: "dead", 9: "dodge", 10: "attack unarmed", 11: "shuffle", 12: "shuffle", 13: "walk back", 14: "stun", 16: "attack 1h", 17: "attack 2h", 18: "attack 2hl",
                 19: "parry unarmed", 20: "parry 1h", 21: "parry 2h", 22: "parry 2hl", 23: "shield", 24: "ready unarmed", 25: "ready 1h", 26: "ready 2h", 27: "ready 2hl", 31: "spell precast", 32: "spell", 37: "jump start", 38: "jump",
                 39: "jump end", 40: "fall", 41: "swim idle", 42: "swim", 43: "swim left", 44: "swim right", 45: "swim back", 46: "attack bow", 47: "attack rifle", 48: "attack thrown", 49: "load bow", 50: "ready bow", 51: "spell directed",
                 52: "spell omni", 53: "cast directed", 55: "attack off", 56: "parry off", 89: "sheathe", 90: "hip sheathe", 91: "mount", 94: "mount special", 97: "sit", 98: "sit up", 99: "sit down", 100: "sleep", 101: "sleep", 102: "sleep up", 113: "kneel", 121: "knockdown", 143: "sprint", 187: "land run"}
        asks.update(fixed)
        needed_attachments = {0: "shield", 1: "right hand", 2: "left hand", 5: "right shoulder", 6: "left shoulder", 11: "helm", 26: "back right", 27: "back left", 28: "back", 29: "mounted seat", 30: "left hip", 31: "right hip"}
        self.counts["ids the realm's emotes, 3.3.5's spell kits and the game's states ask"] = len(asks)
        for r in t["ChrRaceXChrModel"]:
            m = models.get(r["ChrModelID"])
            d = displays.get(m["DisplayID"]) if m else None
            md = model_data.get(d["ModelID"]) if d else None
            label = "race %d sex %d" % (r["ChrRacesID"], r["Sex"])
            if not md:
                self.fault("body names no model", label)
                continue
            on_realm = r["ChrRacesID"] in client_races
            self.counts["bodies of ChrRaceXChrModel, on the client's races" if on_realm else "bodies of ChrRaceXChrModel, races the client has not"] += 1
            if not on_realm:
                continue
            name = "FileData\\%d.m2" % md["FileDataID"]
            rig = self.rigs.of(name)
            if rig.problem:
                self.fault("body: " + rig.problem, label + ": " + name)
                continue
            for anim, what in asks.items():
                got, mode, chain, fell = resolve_retail(rig, self.anim, anim)
                bucket = "held" if got == anim else "default" if fell else "chain"
                self.body_states[anim][bucket] += 1
                if bucket == "default":
                    self.body_ended[anim].append(label)
                why = motion_problem(rig, self.chain, got)
                if why and why != "external with no file":
                    self.fault("body clip plays no motion", "%s %s id %d -> %d: %s" % (label, what, anim, got, why))
            for attach, what in needed_attachments.items():
                if attach not in rig.attachments:
                    self.drop("body lacks attachment %d (%s)" % (attach, what), label + " " + name)
            self.counts["bodies walked"] += 1
            old_rows = self.old_table()
            for speed, mode, what, was in ((2.5, 0, "walk", 4), (7.0, 0, "run", 5), (8.4, 0, "run +20%", 5), (11.2, 0, "fast", 143), (14.0, 0, "sprint", 143), (2.5, 1, "back slow", 13), (4.5, 1, "back", 13), (7.0, 1, "back fast", 13)):
                want = retail_clip(rig, self.anim, T_ON_FOOT, mode, speed, 2.5, 1.0)
                a = resolve_retail(rig, self.anim, want)
                b = resolve_retail(rig, old_rows, was)
                key = "on foot %s" % what
                self.compared[key]["same" if a[0] == b[0] and a[1] == b[1] else "other"] += 1
                if a[0] != b[0] or a[1] != b[1]:
                    if len(self.compared_examples[key]) < 3:
                        self.compared_examples[key].append("%s: ours %d->%d, retail %d->%d" % (label, was, b[0], want, a[0]))
            walk_files(self, label, rig)

    def walk_creator(self):
        """The creator's class kits on every playable body: each AnimKit's clips by retail's chain, each clip's file. What a click plays: LR36, proofs/S_creator.py"""
        t = self.t
        effects = collections.defaultdict(list)
        for row in t["SpellVisualKitEffect"]:
            effects[row["ParentSpellVisualKitID"]].append(row)
        anims = {r["ID"]: r for r in t["SpellVisualAnim"]}
        segments = collections.defaultdict(list)
        for row in t["AnimKitSegment"]:
            segments[row["ParentAnimKitID"]].append(row)
        columns = ("MaleCharacterCreationVisualFallback", "MaleCharacterCreationIdleVisualFallback", "FemaleCharacterCreationVisualFallback", "FemaleCharacterCreationIdleVisualFallback", "AlteredFormCharacterCreationIdleVisualFallback")
        kits = {row[c]: row["Filename"] for row in t["ChrClasses"] for c in columns if row[c]}
        models = {r["ID"]: r for r in t["ChrModel"]}
        client_races = client_table(self.chain, "ChrRaces")
        for r in t["ChrRaceXChrModel"]:
            m = models.get(r["ChrModelID"])
            d = t["CreatureDisplayInfo"].get(m["DisplayID"]) if m else None
            md = t["CreatureModelData"].get(d["ModelID"]) if d else None
            if not md or r["ChrRacesID"] not in client_races:
                continue
            rig = self.rigs.of("FileData\\%d.m2" % md["FileDataID"])
            if rig.problem:
                self.fault("creator: a body: " + rig.problem, "race %d sex %d" % (r["ChrRacesID"], r["Sex"]))
                continue
            for kit, klass in kits.items():
                for effect in effects[kit]:
                    anim = anims.get(effect["Effect"]) if effect["EffectType"] == 6 else None
                    for segment in segments[anim["AnimKitID"]] if anim and anim["AnimKitID"] else ():
                        got, mode, _, fell = resolve_retail(rig, self.anim, segment["AnimID"])
                        where = "race %d sex %d %s kit %d clip %d -> %d" % (r["ChrRacesID"], r["Sex"], klass, kit, segment["AnimID"], got)
                        self.counts["creator: a kit's clips asked of a body"] += 1
                        self.counts["creator: by retail's chain" if got != segment["AnimID"] else "creator: held by the body"] += 1
                        if mode:
                            self.fault("creator: a kit's clip held still by the chain", where)
                        if fell:
                            self.counts["creator: the chain ended, Stand"] += 1
                        clip = rig.sequences.get((got, 0))
                        if clip and not clip["flags"] & (SEQ_RESIDENT | SEQ_ALIAS):
                            self.counts["creator: external clips"] += 1
                            self.creator_files.add(clip.get("file") or 0)
                            if not clip.get("file") or not self.chain.owner("FileData\\%d.anim" % clip["file"]):
                                self.fault("creator: a kit's clip has no file", where)

    def compare_tables(self):
        """Over every model walked and every id under 506: what plays by the client's 3.3.5 rows against retail's, the difference ledger LR30 closed on retail models"""
        old = self.old_table()
        for key, rig in self.rigs.cache.items():
            if rig.problem or not rig.ids or not key.startswith("filedata"):
                continue
            kind = "mount" if key in self.model_mount else "body"
            for anim in range(506):
                a = resolve_retail(rig, self.anim, anim)
                b = resolve_retail(rig, old, anim)
                self.table_compare[kind]["pairs"] += 1
                if a[0] != b[0] or a[1] != b[1]:
                    self.table_compare[kind]["differ"] += 1
                    self.table_ids[anim] += 1

    def report(self, out, limit=8):
        w = out.write
        for k, v in sorted(self.counts.items()):
            w("%8d  %s\n" % (v, k))
        w("\nSTATE by table: held / retail's chain / chain ended\n")
        for k in sorted(self.state_table):
            c = self.state_table[k]
            w("  %-28s %6d %6d %6d\n" % (k, c["held"], c["chain"], c["default"]))
        w("\nFALLBACKS most common (asked, plays, mode, chain ended): count\n")
        for k, v in self.fallbacks.most_common(40):
            w("  %s %d\n" % (k, v))
        w("\n3.3.5'S ANIMATIONDATA AGAINST RETAIL'S, models by id under 506: %s; ids most often different %s\n" % ({k: dict(v) for k, v in self.table_compare.items()}, self.table_ids.most_common(24)))
        w("\nDOES IT MOVE: the clip each id resolves to on each mount model, by its bones' keys\n")
        for anim in sorted(self.motion):
            w("  %5d %s  %s\n" % (anim, dict(self.motion[anim]), self.motion_examples[anim]))
        w("\nOURS BEFORE LR30 AGAINST RETAIL'S RULE, mounts, each speed and key: same / another sequence on the screen\n")
        for k in sorted(self.compared):
            c = self.compared[k]
            w("  %-28s %5d %5d  %s\n" % (k, c["same"], c["other"], "; ".join(self.compared_examples[k][:2])))
        w("\nBODIES: id, held / retail's chain / chain ended, of those that end the first few\n")
        for anim in sorted(self.body_states):
            c = self.body_states[anim]
            if c["default"] or c["chain"]:
                w("  %5d %4d %4d %4d %s\n" % (anim, c["held"], c["chain"], c["default"], self.body_ended[anim][:4]))
        w("\nDROPS\n")
        for k, v in sorted(self.drops.items()):
            w("%6d  %s; such as %s\n" % (len(v), k, "; ".join(v[:limit])))
        w("\nFAULTS %d\n" % sum(len(v) for v in self.faults.values()))
        for k, v in sorted(self.faults.items()):
            w("%6d  %s; such as %s\n" % (len(v), k, "; ".join(v[:limit])))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json")
    parser.add_argument("--mutate")
    parser.add_argument("--expect", nargs=4, metavar=("MODEL", "TABLE", "MODE", "SPEED"), help="what retail's rule asks of a model file at a ground speed; TABLE ground, fly, swim, foot; MODE 0 forward, 1 back, 2 left, 3 right")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    w = Walk(args.mutate)
    if args.expect:
        table = {"ground": T_MOUNTED_GROUND, "fly": T_MOUNTED_FLY, "swim": T_MOUNTED_SWIM, "foot": T_ON_FOOT, "canfly": T_MOUNTED_CAN_FLY}[args.expect[1]]
        rig = w.rigs.of(args.expect[0])
        asked = retail_clip(rig, w.anim, table, int(args.expect[2]), float(args.expect[3]), 2.5, 1.0)
        print(asked, resolve_retail(rig, w.anim, asked)[:2])
        return
    w.walk_mounts()
    w.walk_bodies()
    w.compare_tables()
    w.report(sys.stdout)


if __name__ == "__main__":
    main()
