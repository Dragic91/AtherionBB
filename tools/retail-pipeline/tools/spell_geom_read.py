"""Where a spell's models and particles went, against where their row says. Reads Logs/EffectGeom.log (ATHERION_DEV_EFFECTWATCH "geom"). docs/ledger/LR44.md.

  python -I pipeline/tools/spell_geom_read.py <EffectGeom.log> [--table] [--spell N]

The outlier rules, fixed before any read:
  zsource    an emitter of EXP2 whose generator reads a z source over 0.001 where its file's entry holds none: every particle along the model's Z
  column     an emitter of EXP2 with 8 or more live, whose velocities are over 90% one world axis Z when its file spreads them (the mean size of Z against X and Y): the old fault's look, by value
  arrival    a missile's impact point over 3 yards from its target's frame, read horizontally, or more than the target's height + 3 above its feet
  launch     a missile's launch over 5 yards from its caster
  sky        a placed effect's model over its unit's height + 4 yards above the unit's feet
  origin     a model that has played (time over 100 ms) at the world's origin: a matrix no one set. A model let go by its parent as
             retail lets one go is not (let_go_as_retail: unhung, its own lighting where it was let go, not drawn since)
  particles  live particles over 12 yards above the unit's feet (a model of its own height aside: 12 is over any rule above)
  ground     a placed effect of a spell cast at a place (a CLICK note) over 14 yards from the click, or over 8 yards above or 3 under it; a row may fall from above, as Blizzard's does: so 8. A row at the caster's hand, within 3 yards of the caster, is not the place's
  kept       a model let go as retail lets one go still read when its rows end, or read let go over 10 s: never released
  far        an effect of a unit's over 20 yards from that unit, read flat, where no place was asked (Fan of Knives' 1271314 at twice its caster's coordinates); a hung
             model against the unit it hangs on (`pu`), where the watch names it
  feet       a body of particles wholly under its unit's feet by over 3 yards, for its whole life: an effect under the ground
  area       a spell whose row says it rains (an EXPECT note, the row's EmissionRate a second): under half that many new shards a second while its cast's window stood
A log with no G line, or no spell asked for, exits 2: a pass that read nothing counts as nothing.
"""
import argparse
import collections
import re
import sys


def vec(text):
    return [float(x) for x in text.split(",")]


def parse(path):
    notes, rows = [], []
    unborn = set()
    with open(path, errors="replace") as f:
        for line in f:
            if line.startswith("N|"):
                notes.append(line.strip())
            # an effect read before its model loaded: its key's next loaded read is that effect's first (`born`)
            if line.startswith("G|") and "|loaded=0|" in line:
                m = re.search(r"\|key=([^|]+)", line)
                if m:
                    unborn.add(m.group(1))
                continue
            if not line.startswith("G|") or "loaded=1" not in line:
                continue
            fields = {}
            for part in line.strip().split("|")[1:]:
                key, sep, value = part.partition("=")
                if sep:
                    fields[key] = value
            if fields.get("key") in unborn:
                fields["born"] = "1"
                unborn.discard(fields["key"])
            rows.append(fields)
    return notes, rows


def clicks_of(notes):
    """{spell: (x, y, z)} from the walk's CAST and CLICK notes"""
    out, spell = {}, None
    for note in notes:
        parts = note.split("|")[-1].split()
        if parts[:1] == ["CAST"]:
            spell = parts[1]
        if parts[:1] == ["CLICK"] and spell:
            out[spell] = (float(parts[1]), float(parts[2]), float(parts[3]))
    return out


def area_faults(rows, notes, faults, seen):
    expected, ends, starts = {}, {}, {}
    for note in notes:
        head = note.split("|")
        parts = head[-1].split()
        at = int(head[1][2:])
        if parts[:1] == ["EXPECT"]:
            expected[parts[1]] = float(parts[2])
        if parts[:1] == ["CAST"]:
            starts[parts[1]] = at
        if parts[:1] == ["CAST-END"]:
            ends[parts[1]] = at
    shards = collections.defaultdict(set)
    for r in rows:
        if r.get("k") == "S":
            shards[r.get("spell")].add(r.get("key"))
    for spell, rate in expected.items():
        seconds = (ends.get(spell, 0) - starts.get(spell, 0)) / 1000.0
        count = len(shards.get(spell, ()))
        key = (spell, "area", rate, "rate")
        seen[key]["reads"] = count
        seen[key]["top"] = count / seconds if seconds > 0 else 0
        # the last 2 seconds of a window are its shards' ends, and the first its cast: half of what the row's rate gives over the whole, at the default density of 1
        if count < 0.5 * rate * seconds * 0.5:
            faults["area"][key] += 1


def file_reach(md):
    """The furthest a particle of this MD21 can get from its emitter, in yards of the model's own scale, by its tracks: top speed with its variation, top life, drag, gravity. An upper bound, whatever direction the spread gives. A file of no emitter is 0.
    The 12 yards of the particles rule stay the rule: this only says whose number it is, in the table's words (spell_table.py). A read above the bound is a fault."""
    import math
    import struct

    def values(at):
        out = []
        _i, _g, _tn, _to, vn, vo = struct.unpack_from("<HhIIII", md, at)
        for s in range(min(vn, 64)):
            n, o = struct.unpack_from("<II", md, vo + s * 8)
            if n > 100000 or o + n * 4 > len(md):
                continue
            out.extend(struct.unpack_from("<%df" % n, md, o))
        return out

    # an emitter's bone and its parents scale what comes off it: Starfire's 166973 holds a scale of 12.4 on its root
    nbones, obones = struct.unpack_from("<II", md, 0x2C)

    def bone_scale(bone):
        total = 1.0
        for _ in range(64):
            if bone >= nbones or obones + bone * 88 + 88 > len(md):
                break
            at = obones + bone * 88
            top = 1.0
            _ti, _tg, _tn, _to, vn, vo = struct.unpack_from("<HhIIII", md, at + 0x38)
            for s in range(min(vn, 64)):
                n, o = struct.unpack_from("<II", md, vo + s * 8)
                if n > 100000 or o + n * 12 > len(md):
                    continue
                for k in range(n):
                    top = max(top, max(map(abs, struct.unpack_from("<3f", md, o + k * 12))))
            total *= top
            parent = struct.unpack_from("<H", md, at + 8)[0]
            if parent == 0xFFFF:
                break
            bone = parent
        return total

    npart, opart = struct.unpack_from("<II", md, 0x128)
    best = 0.0
    for i in range(min(npart, 4096)):
        at = opart + i * 492
        if at + 492 > len(md):
            break
        flags = struct.unpack_from("<I", md, at + 4)[0]
        grown = bone_scale(struct.unpack_from("<H", md, at + 20)[0])
        speed = max(map(abs, values(at + 0x34)), default=0.0)
        spread = max(map(abs, values(at + 0x48)), default=0.0)
        life = max(values(at + 0x98), default=0.0)
        life *= 1.0 + abs(struct.unpack_from("<f", md, at + 0xAC)[0])
        drag = abs(struct.unpack_from("<f", md, at + 0x174)[0])
        gravity = 0.0
        _i, _g, _tn, _to, vn, vo = struct.unpack_from("<HhIIII", md, at + 0x84)
        for s in range(min(vn, 64)):
            n, o = struct.unpack_from("<II", md, vo + s * 8)
            if n > 100000 or o + n * 4 > len(md):
                continue
            for j in range(n):
                if flags & 0x800000:
                    gravity = max(gravity, abs(struct.unpack_from("<h", md, o + j * 4 + 2)[0]) * 0.042385526)
                else:
                    gravity = max(gravity, abs(struct.unpack_from("<f", md, o + j * 4)[0]))
        v = speed * (1.0 + spread)
        far = v * (1.0 - math.exp(-drag * life)) / drag if drag > 0.000001 else v * life
        # where it starts: its offset, its bone's pivot, a spline's points (0x1C0): Holy Fire's 166189 starts 9.6 up its spline, a pivot of 2.9 under it
        start = abs(struct.unpack_from("<f", md, at + 16)[0])
        bone = struct.unpack_from("<H", md, at + 20)[0]
        if bone < nbones and obones + bone * 88 + 88 <= len(md):
            start += abs(struct.unpack_from("<f", md, obones + bone * 88 + 0x54)[0])
        count, offset = struct.unpack_from("<II", md, at + 0x1C0)
        if 0 < count <= 4096 and offset + count * 12 <= len(md):
            start += max(abs(struct.unpack_from("<f", md, offset + k * 12 + 8)[0]) for k in range(count))
        best = max(best, (far + 0.5 * gravity * life * life + start) * grown)
    return best


def file_counts(md):
    """Per emitter of this MD21 the most particles alive by its tracks: top rate with its variation by top life with its variation, in order. 0 for one with no rate"""
    import struct

    def values(at):
        out = []
        _i, _g, _tn, _to, vn, vo = struct.unpack_from("<HhIIII", md, at)
        for s in range(min(vn, 64)):
            n, o = struct.unpack_from("<II", md, vo + s * 8)
            if n > 100000 or o + n * 4 > len(md):
                continue
            out.extend(struct.unpack_from("<%df" % n, md, o))
        return out

    npart, opart = struct.unpack_from("<II", md, 0x128)
    out = []
    for i in range(min(npart, 4096)):
        at = opart + i * 492
        if at + 492 > len(md):
            break
        # a particle's life is its track + a seed of -1 to 1 by the variation, added, not scaled: retail's 0x101199120 (seed * +20 + +32), ours ParticleSystem2.cpp's
        life = max(values(at + 0x98), default=0.0) + abs(struct.unpack_from("<f", md, at + 0xAC)[0])
        rate = max(values(at + 0xB0), default=0.0) + abs(struct.unpack_from("<f", md, at + 0xC4)[0])
        out.append(rate * life)
    return out


def file_gravity(md):
    """Per emitter of this MD21 the largest gravity by its tracks, a compressed key's magnitude or a plain float"""
    import struct
    npart, opart = struct.unpack_from("<II", md, 0x128)
    out = []
    for i in range(min(npart, 4096)):
        at = opart + i * 492
        if at + 492 > len(md):
            break
        flags = struct.unpack_from("<I", md, at + 4)[0]
        best = 0.0
        _i, _g, _tn, _to, vn, vo = struct.unpack_from("<HhIIII", md, at + 0x84)
        for s in range(min(vn, 64)):
            n, o = struct.unpack_from("<II", md, vo + s * 8)
            if n > 100000 or o + n * 4 > len(md):
                continue
            for j in range(n):
                if flags & 0x800000:
                    best = max(best, abs(struct.unpack_from("<h", md, o + j * 4 + 2)[0]) * 0.042385526)
                else:
                    best = max(best, abs(struct.unpack_from("<f", md, o + j * 4)[0]))
        out.append(best)
    return out


def file_spreads(md):
    """Per emitter of this MD21 the largest vertical and horizontal spread by its tracks: (0, 0) sends each particle along the emitter's own axis, a column by the file's own asking"""
    import struct

    def largest(at):
        best = 0.0
        _i, _g, _tn, _to, vn, vo = struct.unpack_from("<HhIIII", md, at)
        for s in range(min(vn, 64)):
            n, o = struct.unpack_from("<II", md, vo + s * 8)
            if n > 100000 or o + n * 4 > len(md):
                continue
            for value in struct.unpack_from("<%df" % n, md, o):
                best = max(best, abs(value))
        return best

    npart, opart = struct.unpack_from("<II", md, 0x128)
    out = []
    for i in range(min(npart, 4096)):
        at = opart + i * 492
        if at + 492 > len(md):
            break
        # the third: how far apart sideways the file's cone can put two particles at their farthest: 2 sin(vertical) times speed and its variation times life and its (both added: 0x101199120)
        import math
        vertical = largest(at + 0x5C)
        reach = largest(at + 0x34) * (1.0 + largest(at + 0x48)) * (largest(at + 0x98) + abs(struct.unpack_from("<f", md, at + 0xAC)[0]))
        # the fourth: how far along its axis a particle can go, the same reach
        out.append((vertical, largest(at + 0x70), 2.0 * math.sin(min(vertical, math.pi / 2)) * reach, reach))
    return out


def file_alpha_bound(md, sequence, t0, t1, skin=None):
    """The most any batch of this MD21 can show over [t0, t1] ms of a sequence, as the watch reads a batch (EffectWatch.cpp): its colour's alpha by its
    texture weight where the engine applies it (M2BatchAlphaByWeight: a batch with textures, not a retail one of flag 0x40). Each track: its keys inside
    the window and its values at the ends (linear; any other interpolation, or a global sequence, every key of it). With no skin, the largest colour
    alpha by the largest weight, looser. An upper bound: below 0.01 it proves a fade the file asks. None when a track isn't in this file (an external
    .anim's sequence) or the skin can't be read: unproven"""
    import struct

    def track_max(at):
        interp, glob, tn, to, vn, vo = struct.unpack_from("<HhIIII", md, at)
        if tn == 0:
            return 1.0      # no track: the default, 1
        index = sequence if glob < 0 else glob
        if index >= tn or index >= vn or tn > 65536:
            return None
        n, o = struct.unpack_from("<II", md, to + index * 8)
        m, q = struct.unpack_from("<II", md, vo + index * 8)
        if n != m or n > 100000 or o + n * 4 > len(md) or q + n * 2 > len(md):
            return None
        if n == 0:
            return None
        times = struct.unpack_from("<%dI" % n, md, o)
        values = [v / 32767.0 for v in struct.unpack_from("<%dh" % n, md, q)]
        if interp != 1 or glob >= 0:
            return max(values)
        def at_time(t):
            if t <= times[0]:
                return values[0]
            for k in range(1, n):
                if t <= times[k]:
                    span = times[k] - times[k - 1]
                    f = (t - times[k - 1]) / span if span else 1.0
                    return values[k - 1] + (values[k] - values[k - 1]) * f
            return values[-1]
        inside = [values[k] for k in range(n) if t0 <= times[k] <= t1]
        return max(inside + [at_time(t0), at_time(t1)])

    def largest(count_at, size, offset):
        count, base = struct.unpack_from("<II", md, count_at)
        if count == 0:
            return 1.0
        best = 0.0
        for i in range(min(count, 4096)):
            if base + i * size + size > len(md):
                return None
            v = track_max(base + i * size + offset)
            if v is None:
                return None
            best = max(best, v)
        return best

    if skin is None:
        colour = largest(0x48, 40, 20)
        weight = largest(0x58, 20, 0)
        if colour is None or weight is None:
            return None
        return colour * weight
    nc, oc = struct.unpack_from("<II", md, 0x48)
    nw, ow = struct.unpack_from("<II", md, 0x58)
    nwc, owc = struct.unpack_from("<II", md, 0x90)
    if len(skin) < 0x2C:
        return None
    nb, ob = struct.unpack_from("<II", skin, 0x24)
    if nb > 4096 or ob + nb * 24 > len(skin) or owc + nwc * 2 > len(md) or oc + nc * 40 > len(md) or ow + nw * 20 > len(md):
        return None
    best = 0.0
    for i in range(nb):
        flags, _prio, _shader, _sect, _geo, colour_index, _mat, _layer, textures, _tc, _tcc, weight_combo, _ttc = struct.unpack_from("<BbHHHHHHHHHHH", skin, ob + i * 24)
        alpha = 1.0
        if colour_index < nc:
            value = track_max(oc + colour_index * 40 + 20)
            if value is None:
                return None
            alpha *= value
        if textures and not (flags & 0x40) and weight_combo < nwc:
            weight = struct.unpack_from("<H", md, owc + weight_combo * 2)[0]
            if weight < nw:
                value = track_max(ow + weight * 20)
                if value is None:
                    return None
                alpha *= value
        best = max(best, alpha)
    return best


def column_is_files(spread, gravity=0.0, read_side=None):
    """The column rule's outlier by the file: no vertical spread sends a particle along its emitter's axis, and gravity pulls every one down the same line: either way a line of the file's own. Else the file's own
    farthest shape by its cone (file_spreads: sideways 2 sin(vertical) x reach, along the axis the reach) put to the read's own test, along over 0.9 of the three: a cone the file draws as a column (Felsteed's
    166994 e5: 0.0082 sideways, 1.18 along; Magma Totem's 166401 e1: 0.033, 1.92) is its line. A wide cone, fast or slow, is not: its sideways passes its reach. read_side is kept for callers, unread"""
    if spread[0] < 0.001 or gravity > 0.001:
        return True
    if len(spread) < 4:
        return False
    side, along = spread[2], spread[3]
    return along > 0.0 and along > 0.9 * (along + 2.0 * side)


def count_fault(live, expected, seconds, life_of_it=1.0):
    """A count against the file: over 1.5 times what its tracks allow and by over 4 is more than the file asks. Under is not read as a fault: a rate is a track of its sequence's time, a burst, a body's cut. Named, not ruled"""
    return live > 1.5 * expected + 4


def named_particles(read_top, mesh_top, scale, reach):
    """The particles rule's outlier by the file's own numbers: a read within the model's top and its particles' reach is the file's; over is a fault"""
    return read_top <= mesh_top + scale * reach + 0.5


def let_go_as_retail(r, s):
    """A model its parent let go stands at the origin as retail's does: retail's detach (0x1010C1AA0) keeps the model's own matrix, its
    offset while hung, which the unhung animate puts on the scene's (0x1010D3560): the origin. What retail does give it is its own lighting,
    set where it was let go (0x1010AA4C0, 0x1010BCCF0). So the origin is retail's only for a model unhung, lit by its own block, that
    block within 2 yards of the model's last hung read (none read: within its unit's frame), and not taken by the scene since it
    was let go (its `got` as at its first let-go read). Any of those missing, or a log without them, is the fault it was"""
    # by the instance (its key): two auras of one row each let go their own
    instance = r.get("key")
    hw = s.get("hung_w", {}).get(instance)
    if r.get("hung") != "0" or r.get("lit") != "own" or not r.get("lc"):
        return False
    lc = vec(r["lc"])
    if hw is not None:
        if sum((lc[i] - hw[i]) ** 2 for i in range(3)) ** 0.5 > 2.0:
            return False
    else:
        # its hung reads in an earlier window of the table's (Moonkin Aura's, let go at the next cast): within its unit's
        # frame, 2 yards flat and from a yard under the feet to a yard over the head
        if not r.get("u"):
            return False
        parts = r["u"].split(",")
        ux, uy, uz, uh = float(parts[0]), float(parts[1]), float(parts[2]), float(parts[3][1:])
        if ((lc[0] - ux) ** 2 + (lc[1] - uy) ** 2) ** 0.5 > 2.0 or not (uz - 1.0 <= lc[2] <= uz + uh + 1.0):
            return False
    # not taken by the scene since it hung: its count at its last hung read and that frame's own draw (a frame's read comes
    # before the scene draws it: Moonkin's 180 read hung, 181 on every let-go read); none read hung, its first let-go read's
    got = int(r.get("got") or 0)
    hung_got = s.get("hung_got", {}).get(instance)
    if hung_got is not None:
        return got <= hung_got + 1
    first = s.setdefault("letgo_got", {}).setdefault(instance, got)
    return got == first


def generations(rows):
    """Each effect's own reads: the watch's key is the effect's address, and a later effect may take a freed one (Moonfire's
    166524 at the address of the cast before it, every cast of a walk). A new effect at a key starts with its model unloaded
    (a `loaded=0` read after loaded ones: parse's `born`), or its frames taken start again (`got` lower than the key's last): the key then
    names a generation, `key#n`, for the rules kept per instance"""
    gen, last = {}, {}
    out = []
    for r in rows:
        key = r.get("key")
        if key is None:
            out.append(r)
            continue
        got = int(r.get("got") or 0)
        if key in last and (r.get("born") or got < last[key]):
            gen[key] = gen.get(key, 0) + 1
        last[key] = got
        if gen.get(key):
            r = dict(r)
            r["key"] = "%s#%d" % (key, gen[key])
        out.append(r)
    return out


def judge(rows, notes=()):
    faults = collections.defaultdict(lambda: collections.Counter())
    seen = collections.defaultdict(dict)
    clicks = clicks_of(notes)
    rows = generations(rows)
    area_faults(rows, notes, faults, seen)
    for r in rows:
        key = (r.get("spell"), r.get("kit"), r.get("attach"), r.get("file"))
        s = seen[key]
        s["reads"] = s.get("reads", 0) + 1
        if not r.get("w"):
            continue
        w = vec(r["w"])
        time = int(r.get("time", 0))
        click = clicks.get(r.get("spell"))
        if click and r.get("k") == "E" and r.get("hung") == "0" and time > 0:
            flat = ((w[0] - click[0]) ** 2 + (w[1] - click[1]) ** 2) ** 0.5
            s["click"] = (round(flat, 2), round(w[2] - click[2], 2))
            near_caster = False
            if r.get("u"):
                parts = r["u"].split(",")
                near_caster = ((w[0] - float(parts[0])) ** 2 + (w[1] - float(parts[1])) ** 2) ** 0.5 < 3
            if abs(w[0]) > 0.01 and not near_caster and (flat > 14 or w[2] - click[2] > 8 or w[2] - click[2] < -3):
                faults["ground"][key] += 1
        u = None
        if r.get("u"):
            parts = r["u"].split(",")
            u = [float(parts[0]), float(parts[1]), float(parts[2]), float(parts[3][1:])]
        if r.get("hung") == "1":
            s.setdefault("hung_w", {})[r.get("key")] = w
            s.setdefault("hung_got", {})[r.get("key")] = int(r.get("got") or 0)
        # let go as retail lets one go: its own offset about the origin (646783's 0, 0, 3; 6226103's -1, 0, 0.5), not drawn
        let_go = let_go_as_retail(r, s)
        if let_go:
            s["letgo"] = s.get("letgo", 0) + 1
            span = s.setdefault("letgo_t", {}).setdefault(r.get("key"), [int(r.get("t", 0)), 0])
            span[1] = int(r.get("t", 0))
        if time > 100 and abs(w[0]) < 0.01 and abs(w[1]) < 0.01 and abs(w[2]) < 0.01:
            if not let_go:
                faults["origin"][key] += 1
        # a model at the map's origin, its unit a long way off: placed in no frame, its height aside (Fireball's 1327010 at 0, 0, 1.60: its 0.01 above missed it)
        elif time > 100 and u and abs(w[0]) < 20 and abs(w[1]) < 20 and ((w[0] - u[0]) ** 2 + (w[1] - u[1]) ** 2) ** 0.5 > 100:
            if not let_go:
                faults["origin"][key] += 1
        # a model of a unit far from it: no spell of a unit's asks that but one cast at a place (a CLICK) or one flying (the missile rule)
        if r.get("k") == "E" and u and time > 0 and not click:
            # a hung model against the unit it hangs on (the watch's `pu`: the object whose model tops its hang), its caster
            # else: a feared creature's Howl of Terror stands where the creature ran, not at the warlock
            p = u
            if r.get("hung") == "1" and r.get("pu"):
                parts = r["pu"].split(",")
                p = [float(parts[0]), float(parts[1]), float(parts[2]), float(parts[3][1:])]
            flat = ((w[0] - p[0]) ** 2 + (w[1] - p[1]) ** 2) ** 0.5
            s["far"] = max(s.get("far", 0), flat)
            # the frame its unit jumped on, by that frame: the unit 20 yards past where this model's last read had it, the model not drawn, its matrix last frame's (Teleport: Ironforge, Astral Recall: one read each)
            jumped = "u_last" in s and ((u[0] - s["u_last"][0]) ** 2 + (u[1] - s["u_last"][1]) ** 2) ** 0.5 > 20 and r.get("drawn") == "0"
            if flat > 20 and abs(w[0]) > 0.01 and not jumped and not let_go:
                faults["far"][key] += 1
        if u:
            s["u_last"] = u
        if r.get("drawn") == "1":
            s["drawn"] = s.get("drawn", 0) + 1
        if r.get("k") == "E" and u and r.get("hung") == "0" and w[2] > u[2] + u[3] + 4 and time > 0:
            faults["sky"][key] += 1
        if r.get("box") and u:
            box = vec(r["box"])
            if box[5] > u[2] + 12:
                faults["particles"][key] += 1
            s["top"] = max(s.get("top", -1e9), box[5] - u[2])
            s["bottom"] = min(s.get("bottom", 1e9), box[2] - u[2])
        for entry in filter(None, r.get("em", "").split(";")):
            i, zs, exp2, live, size, rise = entry.split(":")
            sx, sy, sz = vec(size)
            zs, exp2, live = float(zs), int(exp2), int(live)
            if exp2 and zs > 0.001:
                faults["zsource"][key] += 1
            if exp2 and live >= 8 and sz > 0.5 and sz > 0.9 * (sx + sy + sz):
                faults["column"][key] += 1
        if r.get("k") == "M" and r.get("v") and r.get("impact"):
            parts = r["v"].split(",")
            v = [float(parts[0]), float(parts[1]), float(parts[2]), float(parts[3][1:])]
            impact = vec(r["impact"])
            flat = ((impact[0] - v[0]) ** 2 + (impact[1] - v[1]) ** 2) ** 0.5
            s["arrival"] = (round(flat, 2), round(impact[2] - v[2], 2))
            # a missile that missed flies on past its target: flag 8, CMissile::DetermineMissType (0x6FFBB0), result 1, 3 or 6. Not an arrival: Death Coil's 12 yards past on a MISS, 0.07 on the next cast's hit
            missed = int(r.get("mflags", "0"), 16) & 8
            if not missed and (flat > 3 or impact[2] - v[2] > v[3] + 3):
                faults["arrival"][key] += 1
            launch = vec(r["launch"])
            if u and ((launch[0] - u[0]) ** 2 + (launch[1] - u[1]) ** 2 + (launch[2] - u[2]) ** 2) ** 0.5 > 5:
                faults["launch"][key] += 1
    # a model let go must go: one still read when its rows end (the window's, the log's) or read let go over 10 s is kept, a leak
    # (ours lets an unanimated one go after 120 frames, Effect_C.cpp: Moonkin's read 2.0 s)
    end = max((int(r.get("t", 0)) for r in rows), default=0)
    # the window's own end where the walk wrote one (its CAST-END): the rows of a window can end before it, when nothing else is read there (Teleport: Stormwind,
    # the character alone in Stormwind, its 5757244 let go and ended 0.2 s before the row's end); a model read on to the window's end, within a frame or so, is still kept
    slack = 0
    for note in notes:
        t = re.match(r"N\|t=(\d+)\|CAST-END ", note)
        if t and int(t.group(1)) > end:
            end, slack = int(t.group(1)), 100
    for key, s in seen.items():
        for instance, (first, last) in s.get("letgo_t", {}).items():
            if last >= end - slack or last - first > 10000:
                faults["kept"][key] += 1
    return faults, seen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--spell")
    ap.add_argument("--table", action="store_true")
    args = ap.parse_args()
    notes, rows = parse(args.log)
    if args.spell:
        rows = [r for r in rows if r.get("spell") == args.spell]
    if not rows:
        print("no read of %s: a failure" % (args.spell or "any spell"))
        return 2
    faults, seen = judge(rows, notes)
    for key, s in seen.items():
        if s.get("top", 0) < -3:
            faults["feet"][key] += 1
    print("reads %d, models %d, notes %d" % (len(rows), len(seen), len(notes)))
    if args.table:
        for key, s in sorted(seen.items(), key=lambda kv: str(kv[0])):
            print("  spell %s kit %s attach %s %-14s reads %4d particles z over feet %s .. %s arrival %s click %s" % (key[0], key[1], key[2], key[3], s["reads"], round(s.get("bottom", 0), 2), round(s.get("top", 0), 2), s.get("arrival", "-"), s.get("click", "-")))
    bad = 0
    for rule, keys in sorted(faults.items()):
        print("%-10s %d models, %d reads" % (rule, len(keys), sum(keys.values())))
        for key, count in keys.most_common(12):
            print("   spell %s kit %s attach %s %s: %d" % (key[0], key[1], key[2], key[3], count))
        bad += len(keys)
    print("outliers", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
