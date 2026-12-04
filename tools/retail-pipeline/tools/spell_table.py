"""The per-spell table the owner asked for: every class ability, each of geometry, motion, alpha, texture and sound by value, read or not read, its fault named. docs/ledger/LR44_spells.tsv.

  python -I pipeline/tools/spell_table.py <EffectGeom.log | EffectWatch.log> ... [--out docs/ledger/LR44_spells.tsv]

Rows: pipeline's spell_visual_sweep_list (client/Tools/Parity/sweep/spellvisuals_list.lua), class by class. For each ability:
  models     models read of those its visuals' rows hold, by the tables; `unread` names the rest: a row of an event this cast did not meet, or a drop. Not a verdict alone
  answer     what the realm said to the cast: cast, refused (why), or not cast
  geometry   by spell_geom_read's rules over this cast's window: `ok <models>`, or the rule and model; `not read` with no window
  motion     z source and the emitters' velocities: `ok`, or the rule; not read as above
  alpha      each model's alpha range from EffectWatch's records: `ok` when each model drawn reached over 0.01; the names of those that stayed at 0
  texture    EffectWatch's texNull, texFailed, texPending past load; `ok`, or the model
  sound      kits' sound rows and whether their files are in the archives, by data: runs with -nosound, so never `read`
Never writes `ok` for what no record covers. The verdict is `fault` when any column names one, `read` when all five were reached, else `partial`.
"""
import argparse
import collections
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import spell_geom_read as reader  # noqa: E402

LIST = os.path.join(HERE, "..", "..", "client", "Tools", "Parity", "sweep", "spellvisuals_list.lua")


def abilities():
    out = []
    with open(LIST, encoding="utf-8") as f:
        for m in re.finditer(r'\{ "(\w+)", (\d+), "([^"]*)", (true|false) \}', f.read()):
            out.append((m.group(1), int(m.group(2)), m.group(3), m.group(4) == "true"))
    return out


def windows(path):
    """{spell: (rows, notes, attaches)} by the walk's CAST and CAST-END notes: all it read in that window, the triggered spells' too; attaches: the kit rows made at all, a model loaded or not: an instant's precast is made and let go within a frame"""
    out = collections.defaultdict(lambda: ([], [], set()))
    current = None
    with open(path, errors="replace") as f:
        for line in f:
            if line.startswith("N|"):
                parts = line.strip().split("|")[-1].split()
                if parts[:1] == ["CAST"]:
                    current = int(parts[1])
                    out[current][1].append(line.strip())
                elif parts[:1] == ["CAST-END"]:
                    if current is not None:
                        out[current][1].append(line.strip())
                    current = None
                elif current is not None:
                    out[current][1].append(line.strip())
                continue
            if current is None or not line.startswith("G|"):
                continue
            made = re.search(r"\|ra=(\d+)", line)
            if made and ("|spell=%d|" % current) in line:
                out[current][2].add(int(made.group(1)))
            if "loaded=1" not in line:
                continue
            fields = {}
            for part in line.strip().split("|")[1:]:
                key, sep, value = part.partition("=")
                if sep:
                    fields[key] = value
            # a kit's aura on a far unit stands in every window: only what started in this one
            out[current][0].append(fields)
    return out


def watch_records(path):
    """EffectWatch.log's E lines by (spell, file)"""
    out = collections.defaultdict(list)
    with open(path, errors="replace") as f:
        for line in f:
            at = line.find("E|")
            if at < 0:
                continue
            fields = {}
            for part in line[at:].strip().split("|")[1:]:
                key, sep, value = part.partition("=")
                if sep:
                    fields[key] = value
            if "spell" in fields:
                out[fields["spell"]].append(fields)
    return out


def sound_by_data():
    """{spell: (kits' sound kits, their files, files the archives hold)}: by the tables, the client runs -nosound"""
    import retail_db2
    import retail_files
    import spell_flat_walk
    from retail_items import held_names
    t = retail_db2.Tables()
    spell_flat_walk.reach()
    held = held_names(())
    entries = collections.defaultdict(list)
    for r in t["SoundKitEntry"]:
        entries[r["SoundKitID"]].append(r["FileDataID"])
    events = collections.defaultdict(list)
    for r in t["SpellVisualEvent"]:
        events[r["SpellVisualID"]].append(r["SpellVisualKitID"])
    kits = collections.defaultdict(list)
    for r in t["SpellVisualKitEffect"]:
        if r["EffectType"] == 5:
            kits[r["ParentSpellVisualKitID"]].append(r["Effect"])
    out = {}
    for spell, visuals in spell_flat_walk.SPELL_VISUALS.items():
        sounds = {s for v in visuals for k in events[v] for s in kits[k]}
        files = {f for s in sounds for f in entries[s]}
        have = sum(1 for f in files if retail_files.name(f, "ogg").lower() in held or retail_files.name(f, "mp3").lower() in held)
        out[spell] = (len(sounds), len(files), have)
    return out


def expected_models():
    """{spell: {file: (events, attach rows)}}: the models a realm spell's retail visuals hold, kit by kit, by the tables; `missile` for a missile's"""
    import retail_db2
    import retail_mounts
    import spell_flat_walk
    t = retail_db2.Tables()
    spell_flat_walk.reach()
    visuals = retail_mounts.Visuals(t)
    per_visual = {}
    out = {}

    def of(visual):
        got = per_visual.get(visual)
        if got is None:
            got = collections.defaultdict(lambda: (set(), set()))
            for event in visuals.events.get(visual, []):
                files = {}
                visuals.kit_files(event["SpellVisualKitID"], files)
                for f, kind in files.items():
                    if kind == "m2":
                        got[f][0].add(str(event["StartEvent"]))
                for e in visuals.effects.get(event["SpellVisualKitID"], []):
                    if e["EffectType"] == 2:
                        attach = t["SpellVisualKitModelAttach"].get(e["Effect"])
                        name = attach and t["SpellVisualEffectName"].get(attach["SpellVisualEffectNameID"])
                        if name and name["ModelFileDataID"]:
                            got[name["ModelFileDataID"]][1].add(e["Effect"])
            row = t["SpellVisual"].get(visual)
            if row and row["SpellVisualMissileSetID"]:
                for missile in visuals.missiles.get(row["SpellVisualMissileSetID"], []):
                    files = {}
                    visuals.name_files(t["SpellVisualEffectName"].get(missile["SpellVisualEffectNameID"]), files)
                    for f, kind in files.items():
                        if kind == "m2":
                            got[f][0].add("missile")
            per_visual[visual] = got
        return got

    for spell, spell_visuals in spell_flat_walk.SPELL_VISUALS.items():
        merged = collections.defaultdict(lambda: (set(), set()))
        for visual in spell_visuals:
            for f, (events, attaches) in of(visual).items():
                merged[f][0].update(events)
                merged[f][1].update(attaches)
        out[spell] = merged
    return out


REACH = {}


def reach_of(name):
    """file_reach of a retail file by its name, a number.m2; None for what can't be read"""
    if name in REACH:
        return REACH[name]
    m = re.match(r"(\d+)\.m2$", name or "")
    value = None
    if m:
        try:
            import struct
            import retail_cdn
            d = retail_cdn.read(int(m.group(1)))
            at = 0
            md = d
            while d[:4] != b"MD20" and at + 8 <= len(d):
                tag, size = struct.unpack_from("<4sI", d, at)
                if tag == b"MD21":
                    md = d[at + 8:at + 8 + size]
                    break
                at += 8 + size
            value = reader.file_reach(md)
        except Exception:
            value = None
    REACH[name] = value
    return value


def read_skin(name):
    """The first skin a retail model's SFID names, or None"""
    m = re.match(r"(\d+)\.m2$", name or "")
    if not m:
        return None
    import struct
    import retail_cdn
    d = retail_cdn.read(int(m.group(1)), lenient=True)
    at = 0
    while d and at + 8 <= len(d):
        tag, size = struct.unpack_from("<4sI", d, at)
        if tag == b"SFID" and size >= 4:
            return retail_cdn.read(struct.unpack_from("<I", d, at + 8)[0], lenient=True)
        at += 8 + size
    return None


def read_md(name):
    m = re.match(r"(\d+)\.m2$", name or "")
    if not m:
        return None
    import struct
    import retail_cdn
    d = retail_cdn.read(int(m.group(1)))
    at = 0
    while d[:4] != b"MD20" and at + 8 <= len(d):
        tag, size = struct.unpack_from("<4sI", d, at)
        if tag == b"MD21":
            return d[at + 8:at + 8 + size]
        at += 8 + size
    return d


COUNTS = {}


SPELL_NAMES = {}


def spell_name(spell):
    """Spell.dbc's name of a realm spell id, or ''"""
    if not SPELL_NAMES:
        from retail_items import game_table
        t = game_table("Spell")
        for i in range(t.count):
            SPELL_NAMES[str(t.u32(i, 0))] = t.str(i, 136)
    return SPELL_NAMES.get(str(spell), "")


def kin_set(spell):
    """The ids a row of these counts as its own: one id, or the set kin_of made"""
    return spell if isinstance(spell, (set, frozenset)) else {str(spell)}


def kin_of(rows, spell):
    """The ability and every spell of its window that bears its name in Spell.dbc: what its effect triggers (Bloodrage 2687's aura 29131) or the realm's
    script casts for it (Spell Reflection 23920's 59725), each carrying the ability's own look. Other names stay others'"""
    name = spell_name(spell)
    out = {str(spell)}
    if name:
        out |= {r.get("spell") for r in rows if r.get("spell") and r.get("spell") != "0" and spell_name(r.get("spell")) == name}
    return frozenset(out)


def count_faults(rows, spell):
    """Live particles per emitter, the most read, against what the file's tracks allow. `counts` names those over: more than the file asks"""
    best = {}
    for r in rows:
        if r.get("spell") not in kin_set(spell) or not r.get("em"):
            continue
        for entry in filter(None, r["em"].split(";")):
            i, _zs, _exp2, live, _size, _rise = entry.split(":")
            key = (r.get("file"), int(i))
            best[key] = max(best.get(key, 0), int(live))
    out = []
    checked = 0
    for (file, index), live in best.items():
        if file not in COUNTS:
            try:
                md = read_md(file)
                COUNTS[file] = reader.file_counts(md) if md else None
            except Exception:
                COUNTS[file] = None
        counts = COUNTS[file]
        if counts is None or index >= len(counts):
            continue
        checked += 1
        if reader.count_fault(live, counts[index], 0):
            out.append("count %s e%d %d of %.0f" % (file, index, live, counts[index]))
    return out, checked


SPREADS = {}
GRAVITY = {}


def row_drawn(watched):
    """One of a spell's own models whose batches the scene took (the watch's `gathered`: the G line's `drawn` is the model's flag at the read, which a model drawn every frame can read 0, Holy Light's 148 frames taken, 0 flagged): else the owner saw nothing of it"""
    return any(int(r.get("gathered", 0) or 0) > 0 for r in watched)


def files_fade(record):
    """A dark instance whose window of reads, first draw to its latest time, the file itself holds under 0.01 by every batch's bound (spell_geom_read.file_alpha_bound): the file's own fade.
    A window of no length (held on its last frame), a file not read, an external .anim's sequence: not proven, it stays dark"""
    t0, t1 = int(record.get("timeAtFirstDraw", 0)), int(record.get("maxTime", 0))
    if t1 <= t0:
        return False
    try:
        md = read_md(record.get("file"))
    except Exception:
        return False
    if not md:
        return False
    # the watch names its sequence by animation id; one id, held by one sequence of the file, or not proven
    import struct
    ids = [x for x in (record.get("seqs") or "").split(",") if x]
    if len(ids) != 1:
        return False
    count, base = struct.unpack_from("<II", md, 0x1C)
    index = [i for i in range(min(count, 4096)) if base + i * 64 + 2 <= len(md) and struct.unpack_from("<H", md, base + i * 64)[0] == int(ids[0])]
    if len(index) != 1:
        return False
    bound = reader.file_alpha_bound(md, index[0], t0, t1, read_skin(record.get("file")))
    return bound is not None and bound < 0.01


def name_columns(rows, spell):
    """Each column outlier of this spell's: which emitter, whether its file asks for it. Returns (faults' texts, named texts)"""
    bad, named = set(), set()
    for r in rows:
        if r.get("spell") not in kin_set(spell) or not r.get("em"):
            continue
        for entry in filter(None, r["em"].split(";")):
            i, _zs, exp2, live, size, _rise = entry.split(":")
            sx, sy, sz = reader.vec(size)
            if not (int(exp2) and int(live) >= 8 and sz > 0.5 and sz > 0.9 * (sx + sy + sz)):
                continue
            file = r.get("file")
            if file not in SPREADS:
                try:
                    md = read_md(file)
                    SPREADS[file] = reader.file_spreads(md) if md else None
                    GRAVITY[file] = reader.file_gravity(md) if md else None
                except Exception:
                    SPREADS[file] = None
                    GRAVITY[file] = None
            spreads = SPREADS[file]
            gravity = GRAVITY[file]
            index = int(i)
            if spreads is not None and index < len(spreads) and reader.column_is_files(spreads[index], gravity[index] if gravity and index < len(gravity) else 0.0, max(sx, sy)):
                named.add("column %s e%d" % (file, index))
            else:
                bad.add("column %s e%d" % (file, index))
    return sorted(bad), sorted(named)


def name_outliers(rows, faults, spell):
    # a read with no mesh of its model: its reach alone, from the unit's feet
    """Each particles outlier of this spell: `<file> read <top over feet>, file's <model top + scale * reach>`; fault or named. Returns (faults' texts, named texts)"""
    bad, named = [], []
    for key in faults.get("particles", {}):
        if key[0] not in kin_set(spell):
            continue
        read_top, mesh_top, scale, feet = -1e9, 0.0, 1.0, 0.0
        for r in rows:
            if (r.get("spell"), r.get("kit"), r.get("attach"), r.get("file")) != key or not r.get("box") or not r.get("u"):
                continue
            feet = float(r["u"].split(",")[2])
            top = reader.vec(r["box"])[5] - feet
            if top > read_top:
                read_top = top
                scale = float(r.get("scale") or 1.0)
            if r.get("mesh"):
                mesh_top = max(mesh_top, reader.vec(r["mesh"])[5] - feet)
        reach = reach_of(key[3])
        if reach is not None and reader.named_particles(read_top, mesh_top, scale, reach):
            named.append("particles %s +%.1f, the file's up to +%.1f" % (key[3], read_top, mesh_top + scale * reach))
        else:
            bad.append("particles %s +%.1f over the file's +%s" % (key[3], read_top, "unread" if reach is None else "%.1f" % (mesh_top + scale * reach)))
    return bad, named


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("logs", nargs="+")
    ap.add_argument("--watch", nargs="*", default=[])
    ap.add_argument("--out")
    args = ap.parse_args()
    wins = {}
    every = collections.defaultdict(list)
    for path in args.logs:
        for spell, value in windows(path).items():
            every[spell].append(value)
            # a spell walked at 12 yards and at 4: the read that met most of its models stands, the later on a tie
            had = wins.get(spell)
            if had is None or len({r.get("file") for r in value[0] if r.get("spell") == str(spell)}) >= len({r.get("file") for r in had[0] if r.get("spell") == str(spell)}):
                wins[spell] = value
    records = collections.defaultdict(list)
    for path in args.watch:
        for spell, rows in watch_records(path).items():
            records[spell].extend(rows)
    lines = ["class\tspell\tname\tanswer\tmodels\tgeometry\tmotion\talpha\ttexture\tsound\tverdict"]
    tally = collections.Counter()
    sounds = sound_by_data()
    expected = expected_models()
    for cls, spell, name, enemy in abilities():
        win = wins.get(spell)
        kits, files, have = sounds.get(spell, (0, 0, 0))
        sound = "data: %d kits, %d of %d files held; not played (-nosound)" % (kits, have, files)
        if not win:
            row = ["not cast", "-", "not read", "not read", "not read", "not read", sound, "not read"]
            tally["not read"] += 1
            lines.append("\t".join([cls, str(spell), name] + row))
            continue
        rows, notes, made = win
        text = " ".join(notes)
        refused = re.findall(r"(UI_ERROR_MESSAGE \d+ [^|]*|SPELL_FAILED_\w+)", text)
        succeeded = "UNIT_SPELLCAST_SUCCEEDED" in text or any(r.get("spell") == str(spell) for r in rows)
        answer = "cast" if succeeded else ("refused: " + refused[0][:50] if refused else "no answer")
        # the walk played the kits of a spell the realm refused: its own hit, its own aura, unread
        if ("PLAYED %s" % spell) in text and "UNIT_SPELLCAST_SUCCEEDED" not in text:
            answer = "kits played; " + (("refused: " + refused[0][:40]) if refused else "no answer")
        kin = kin_of(rows, spell)
        own = [r for r in rows if r.get("spell") in kin]
        faults, seen = reader.judge(rows, notes)
        for key, s in seen.items():
            if s.get("top", 0) < -3:
                faults["feet"][key] += 1
        geometry = [("%s %s" % (rule, key[3])) for rule, keys in faults.items() if rule not in ("zsource", "column", "particles") for key in keys if key[0] in kin]
        # a fault another walk's window of this spell read stands too: the read that met most models may not drop it (Moonfire's kept 166524, a walk at 4 yards)
        for other in every.get(spell, []):
            if other is win:
                continue
            other_faults, _ = reader.judge(other[0], other[1])
            other_kin = kin_of(other[0], spell)
            for rule, keys in other_faults.items():
                if rule in ("zsource", "column", "particles"):
                    continue
                for key in keys:
                    if key[0] in other_kin and ("%s %s" % (rule, key[3])) not in geometry:
                        geometry.append("%s %s (another walk)" % (rule, key[3]))
        motion = [("%s %s" % (rule, key[3])) for rule, keys in faults.items() if rule == "zsource" for key in keys if key[0] in kin]
        bad_columns, named_columns = name_columns(rows, kin)
        motion += bad_columns
        bad_particles, named_particles = name_outliers(rows, faults, kin)
        geometry += bad_particles
        over, _checked = count_faults(rows, kin)
        motion += over
        models = sorted({r.get("file", "?") for r in own})
        want = expected.get(spell, {})
        read_ones = {f for f in want if "%d.m2" % f in models}
        briefly = sorted("%d(%s)" % (f, ",".join(sorted(want[f][0]))) for f in want if f not in read_ones and want[f][1] & made)
        unread = sorted("%d(%s)" % (f, ",".join(sorted(want[f][0]))) for f in want if f not in read_ones and not want[f][1] & made)
        shown = "%d of %d" % (len(read_ones), len(want))
        if briefly:
            shown += " made, let go unloaded " + " ".join(briefly[:8])
        if unread:
            shown += " unread " + " ".join(unread[:8])
        if not own:
            # cast, and its retail visuals hold no model at all (their kits anim, sound, a glow): nothing to read, by the tables, not by a walk
            row = [answer, "0 of %d" % len(want), "not read", "not read", "not read", "not read", sound, "no model by data" if not want and (succeeded or answer.startswith("kits played")) else ("not read" if not succeeded else "no model read")]
            tally[row[-1]] += 1
            lines.append("\t".join([cls, str(spell), name] + row))
            continue
        alpha, texture = "not read", "not read"
        watched = [r for k in kin for r in records.get(k, []) if r.get("file") in models]
        if watched:
            dark = sorted({r["file"] for r in watched if int(r.get("gathered", 0)) and r.get("alpha") and float(r["alpha"].split(",")[1]) < 0.01 and int(r.get("batches", 0))
                           and not files_fade(r)})
            alpha = "ok %d" % len(watched) if not dark else "dark " + " ".join(dark)
            bad = sorted({r["file"] for r in watched if int(r.get("texNull", 0)) or int(r.get("texFailed", 0))})
            texture = "ok %d" % len(watched) if not bad else "bad " + " ".join(bad)
        verdict = "fault" if geometry or motion or alpha.startswith("dark") or texture.startswith("bad") else ("read" if watched else "partial")
        # read needs one drawn read of its own models: a spell all of whose models stood undrawn is a spell the owner doesn't see
        if verdict != "fault" and watched and not row_drawn(watched):
            verdict = "not drawn"
        named_text = (" (named: " + "; ".join(named_particles) + ")") if named_particles else ""
        named_motion = (" (named: " + "; ".join(named_columns[:4]) + ": the file's own line)") if named_columns else ""
        row = [answer, shown, ("; ".join(geometry) or "ok") + named_text, ("; ".join(motion) or "ok") + named_motion, alpha, texture, sound, verdict]
        tally[verdict] += 1
        lines.append("\t".join([cls, str(spell), name] + row))
    for k, v in sorted(tally.items()):
        print("%-16s %d" % (k, v))
    if not wins:
        print("no window read: a failure")
        return 2
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
