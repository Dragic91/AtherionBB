"""Where a spell's emitters aim: a retail file's z source is EXP2's, not its old track's 255 (0x1010c2810, 0x1010da030), and the geometry reader fails on a read of the old fault. docs/ledger/LR44.md
# spell_zsource_walk.py counts the emitters; a client's read is spells/geom_cast.lua through spell_geom_read.py, which this does not replace.
"""
import os
import re
import tempfile

import common


def source_faults(render, model, particle):
    """What must stand in the source, each fact from retail's address. check_mutations replaces each and must see it."""
    faults = []
    exp2 = re.search(r'retail->Chunk\(Tag\("EXP2"\)\)\) \{(.*?)\n    \}\n', render, re.S)
    if not exp2 or "SetZsource(zsource)" not in exp2.group(1) or "exp2->data() + at, 4" not in exp2.group(1) or "m_exp2 = true" not in exp2.group(1):
        faults.append("an emitter of EXP2 does not take its z source from the entry's first float (0x1010c2810)")
    if exp2 and not re.search(r"float zsource = 0\.0f;\s+if \(index < count", exp2.group(1)):
        faults.append("an emitter past EXP2's count, or a cut entry, keeps the filler: it must have none (0x1010c2810 tests only the chunk)")
    if "if (!own.m_exp2) {" not in render or "emitter->SetZsource(emitter->m_params.m_zsource);" not in render:
        faults.append("a retail file with no EXP2 does not read its track's first value by retail's rule (0x1011a8f10: up to 0.001 is none)")
    if not re.search(r"!emitter->m_retailParticle\.m_exp2 && \(count > 1", model):
        faults.append("each frame's update writes the old track over EXP2's z source (0x1010da030 tests the emitter's +752)")
    if not re.search(r"m_retailParticle\.m_retail && zsource <= MIN_ZSOURCE", particle):
        faults.append("a retail emitter's z source of 0.001 or under, negative too, is not none (0x1011a8a90, 0x1011a8f10)")
    return faults


def spell_faults(visuals):
    if "rec.m_attachmentID = attach->m_positionerID ? -1" not in visuals:
        return ["a row with a positioner is hung on its attachment as well: at twice its caster's coordinates (0x1019773F0)"]
    return []


def area_faults(objects):
    faults = []
    if "kit->m_id >= Retail::RETAIL_KIT_BASE" not in objects or "SpellVisualsBlizzardCreateRetail" not in objects:
        faults.append("a retail kit's procedural 9 is read as 3.3.5's density and rate: a row by the byte at a rate of 0 (0x101a07c50 case 9)")
    return faults


def gravity_faults(retail):
    if "decodedGravity.find(key)" not in retail or "decodedGravity[key] = " not in retail:
        return ["a compressed gravity array two sequences or emitters share is decoded twice in place: 2.08 down becomes hundreds a second squared (0x1011088f0 decodes at each read)"]
    return []


def tint_faults(unit):
    faults = []
    if "effect->m_tintFade = FrameTime::s_curTimeMs + duration;" not in unit or "effect->m_tintEnd = effect->m_tintFade + FloatToInt64(param2 * 1000.0f);" not in unit or "duration = 500;" not in unit:
        faults.append("a retail kit's tint does not take its duration, its fade, or 500 ms under the kit's flag 0x20 (0x101a07c50 case 1, 0x10197C8D0)")
    if "tints++;" not in unit or "for (CEffect* effect = this->m_procEffects; effect; )" not in unit:
        faults.append("the tints in force are not a running mean (0x101B91650)")
    return faults


def run(result, shared):
    tools = common.TOOLS
    render = common.read_text(os.path.join(common.CLIENT, "Engine", "Source", "Model2", "Retail", "M2RetailRender.cpp"))
    model = common.read_text(os.path.join(common.CLIENT, "Engine", "Source", "Model2", "M2Model.cpp"))
    particle = common.read_text(os.path.join(common.CLIENT, "Engine", "Source", "Services", "ParticleSystem2.cpp"))
    for fault in source_faults(render, model, particle):
        result.fault(fault)
    cases = [
        ("EXP2's entry not read", (render.replace("emitter->SetZsource(zsource);", ""), model, particle)),
        ("the per-frame write back", (render, model.replace("!emitter->m_retailParticle.m_exp2 && (count > 1", "(count > 1"), particle)),
        ("a negative z source taken as one", (render, model, particle.replace("this->m_retailParticle.m_retail && zsource <= MIN_ZSOURCE", "false"))),
        ("the no-entry rule taken out", (render.replace("if (!own.m_exp2) {", "if (false) {"), model, particle)),
        ("an emitter past the count keeps the filler", (render.replace("float zsource = 0.0f;\n\n        if (index < count", "float zsource = emitter->m_params.m_zsource;\n\n        if (index < count").replace("float zsource = 0.0f;\r\n\r\n        if (index < count", "float zsource = emitter->m_params.m_zsource;\r\n\r\n        if (index < count"), model, particle)),
    ]
    for label, texts in cases:
        if source_faults(*texts):
            result.note("mutation seen: " + label)
        else:
            result.fault("mutation not seen: " + label)
    visuals = common.read_text(os.path.join(common.CLIENT, "WoW", "Source", "Retail", "Visuals", "SpellVisuals.cpp"))
    objects = common.read_text(os.path.join(common.CLIENT, "WoW", "Source", "Object", "ObjectClient", "DynamicObject_C.cpp"))
    for fault in spell_faults(visuals) + area_faults(objects):
        result.fault(fault)
    if spell_faults(visuals.replace("rec.m_attachmentID = attach->m_positionerID ? -1", "rec.m_attachmentID = attach->m_attachmentID")):
        result.note("mutation seen: a positioner's row hung as well")
    else:
        result.fault("mutation not seen: a positioner's row hung as well")
    if area_faults(objects.replace("SpellVisualsBlizzardCreateRetail", "SpellVisualsBlizzardCreate")):
        result.note("mutation seen: a retail area kit read as 3.3.5's")
    else:
        result.fault("mutation not seen: a retail area kit read as 3.3.5's")
    # a shared gravity array, read once: the source, and the walk that counts them must find Far Sight's
    retail_source = common.read_text(os.path.join(common.CLIENT, "Engine", "Source", "Model2", "Retail", "M2Retail.cpp"))
    for fault in gravity_faults(retail_source):
        result.fault(fault)
    if gravity_faults(retail_source.replace("decodedGravity.find(key)", "decodedGravity.end()")):
        result.note("mutation seen: a shared gravity array decoded twice")
    else:
        result.fault("mutation not seen: a shared gravity array decoded twice")
    code, text = common.run_tool([os.path.join(tools, "spell_gravity_walk.py"), "--files", "1385623"])
    if code or "emitters with a shared array, not zero   1" not in text:
        result.fault("spell_gravity_walk.py does not find Far Sight's shared array: " + text[-200:])
    else:
        result.note("Far Sight's shared gravity array found")
    # a retail kit's tint: its duration and fade, a mean over all in force (0x10197C8D0, 0x101980C70, 0x101B91650)
    unit = common.read_text(os.path.join(common.CLIENT, "WoW", "Source", "Object", "ObjectClient", "Unit_C.cpp"))
    for fault in tint_faults(unit):
        result.fault(fault)
    for label, text in (("a tint with no end", unit.replace("effect->m_tintEnd = effect->m_tintFade +", "effect->m_tintFade = 0; effect->m_tintEnd = 0 +")), ("the latest tint alone", unit.replace("tints++;", ""))):
        if tint_faults(text):
            result.note("mutation seen: " + label)
        else:
            result.fault("mutation not seen: " + label)
    # the table's naming of a particles outlier: within the file's numbers it is the file's; over them it stays a fault
    import sys
    sys.path.insert(0, tools)
    import spell_geom_read
    if not spell_geom_read.named_particles(13.0, 3.0, 1.5, 7.0) or spell_geom_read.named_particles(14.0, 3.0, 1.5, 6.0):
        result.fault("named_particles: 13 under 3 + 1.5 * 7 is the file's, 14 over 3 + 1.5 * 6 is not")
    else:
        result.note("a particles outlier over the file's reach stays a fault")
    if not spell_geom_read.column_is_files((0.0, 6.28)) or not spell_geom_read.column_is_files((1.0, 6.28), 2.0) or spell_geom_read.column_is_files((0.5, 0.0)) or spell_geom_read.column_is_files((1.0, 6.28, 0.015, 0.0089), 0.0, 0.0):
        result.fault("column_is_files: no spread, or gravity, is the file's line; a spread and no gravity is not")
    else:
        result.note("a column with a spread and no gravity stays a fault")
    # the cone by the real file: 166994 e5 computes 0.0082 sideways (2 sin 0.003491 x 0.6361 x 1.85 x 1.0), 1.18 along: the file draws a column; its vertical spread mutated to 0.5, 1.128 sideways, it does not
    import struct
    import retail_cdn
    data = retail_cdn.read(166994, lenient=True)
    if not data:
        result.fault("166994.m2 not read: the cone's arithmetic is unexercised")
    else:
        md = bytearray(data[8:] if data[:4] == b"MD21" else data)
        spreads = spell_geom_read.file_spreads(bytes(md))
        npart, opart = struct.unpack_from("<II", md, 0x128)
        at = opart + 5 * 492 + 0x5C
        _i, _g, _tn, _to, vn, vo = struct.unpack_from("<HhIIII", md, at)
        n, o = struct.unpack_from("<II", md, vo)
        for k in range(n):
            struct.pack_into("<f", md, o + k * 4, 0.5)
        mutated = spell_geom_read.file_spreads(bytes(md))
        if not (0.0081 < spreads[5][2] < 0.0083) or not spell_geom_read.column_is_files(spreads[5], 0.0, 0.0) or spell_geom_read.column_is_files(mutated[5], 0.0, 0.0):
            result.fault("file_spreads on 166994 e5: %.4f sideways, wants 0.0082, the read of 0.00 its line; mutated to %.3f it must not be" % (spreads[5][2], mutated[5][2]))
        else:
            result.note("166994 e5: the file's cone 0.0082 sideways; mutated 0.5 rad, %.3f, a fault" % mutated[5][2])
    # a dark read is the file's fade only when the file's own bound over that window, batch by batch, is under 0.01: a synthetic colour track, 1 to 0 by 500 ms then 0; the real 5757244: its late window 0.005 by every batch, the file's;
    # the review's case, alpha 0.005 from 800 of 1,000 ms, 0.82 by the file there: dark; held on its last frame: dark
    md = bytearray(0x200)
    struct.pack_into("<II", md, 0x48, 1, 0x100)
    struct.pack_into("<HhIIII", md, 0x100 + 20, 1, -1, 1, 0x140, 1, 0x150)
    struct.pack_into("<II", md, 0x140, 3, 0x160)
    struct.pack_into("<II", md, 0x150, 3, 0x180)
    struct.pack_into("<3I", md, 0x160, 0, 500, 1000)
    struct.pack_into("<3h", md, 0x180, 32767, 0, 0)
    import spell_table
    late, early = spell_geom_read.file_alpha_bound(bytes(md), 0, 600, 1000), spell_geom_read.file_alpha_bound(bytes(md), 0, 400, 1000)
    record = {"file": "5757244.m2", "timeAtFirstDraw": "1282", "maxTime": "1499", "seqs": "0"}
    real = spell_table.files_fade(record)
    held = spell_table.files_fade(dict(record, timeAtFirstDraw="1499"))
    review = spell_table.files_fade(dict(record, timeAtFirstDraw="800", maxTime="1000"))
    if late is None or late >= 0.01 or early is None or early < 0.19 or not real or held or review:
        result.fault("file_alpha_bound: a fade's tail %s wants under 0.01, before it %s wants 0.2; 5757244 at 1,282 of 1,499 %s wants the file's, held %s and 800 of 1,000 %s not" % (late, early, real, held, review))
    else:
        result.note("a dark read is the file's fade only under the file's own bound: synthetic %.3f and %.3f; 5757244 late the file's, 800 of 1,000 and held stay dark" % (late, early))
    kin = spell_table.kin_of([{"spell": "29131"}, {"spell": "59725"}, {"spell": "0"}], 2687)
    if kin != frozenset({"2687", "29131"}):
        result.fault("kin_of: Bloodrage 2687's window holds its aura 29131, its own; Spell Reflection's 59725 is another's: %s" % sorted(kin))
    else:
        result.note("a spell's own rows: its id and its name's in the window (Bloodrage's aura 29131), no other")
    if spell_table.row_drawn([{"gathered": "0"}, {"gathered": "0"}]) or spell_table.row_drawn([]) or not spell_table.row_drawn([{"gathered": "0"}, {"gathered": "148"}]):
        result.fault("row_drawn: a spell whose models were never drawn is not read")
    else:
        result.note("a spell whose models stood undrawn reads `not drawn`")
    if not spell_geom_read.count_fault(40, 20, 0) or spell_geom_read.count_fault(30, 20, 0):
        result.fault("count_fault: 40 alive of 20 the file allows is a fault; 30 is not (1.5 times and 4)")
    else:
        result.note("a count over the file's tracks is a fault")
    # the reader: a line of the old fault must be an outlier, the same line with none must not, and no line is no pass
    code, text = common.run_tool([os.path.join(tools, "spell_zsource_walk.py"), "--files", "6211620", "6211617", "1571475"])
    if code or "old track differs" not in text:
        result.fault("spell_zsource_walk.py read nothing of Lightning Bolt's models: " + text[-200:])
    else:
        result.note(" ".join(l.strip() for l in text.split("\n") if l.startswith(("EXP2 entry", "old track differs")))[:200])
    code, text = common.run_tool([os.path.join(tools, "spell_zsource_walk.py"), "--files", "6211620", "--mutate"])
    if code or "old track differs" in text:
        result.fault("spell_zsource_walk.py --mutate should read no fault: " + text[-200:])
    base = "G|t=1|k=E|key=1|spell=403|kit=5|attach=6|at=-1|loaded=1|hung=0|drawn=0|file=f.m2|seq=0|time=200|w=1.00,2.00,3.00|x=1,0,0|z=0,0,1|scale=1|live=9|box=|mesh=|got=1|em=%s|u=1.00,2.00,3.00,h2.00\n"
    for label, em, wants in (("the old fault", "0:255.00:1:9:0.10,0.10,4.00:4.00", 1), ("a generator by EXP2", "0:0.00:1:9:1.10,1.10,1.00:0.10", 0)):
        with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as f:
            f.write(base % em)
        code, text = common.run_tool([os.path.join(tools, "spell_geom_read.py"), f.name])
        os.unlink(f.name)
        if code != wants:
            result.fault("spell_geom_read.py on %s exits %d, wants %d: %s" % (label, code, wants, text[-160:]))
        else:
            result.note("reader on %s: exit %d" % (label, code))
    # a hang past retail's chain at the map's origin, its height aside: that line must be an outlier, and the source must raise it in the parent's frame
    effect = common.read_text(os.path.join(common.CLIENT, "WoW", "Source", "Object", "ObjectClient", "Effect_C.cpp"))
    if "transform.d2 += this->m_hangRaise;" not in effect or "this->m_offset = C3Vector(0.0f, 0.0f, height" in effect:
        result.fault("a body lacking its attachment hangs its effect by AttachToParent's third argument: at the map's origin")
    line = "G|t=1|k=E|key=1|spell=42833|kit=5|attach=6|at=19|loaded=1|hung=1|drawn=1|file=f.m2|seq=0|time=200|w=0.00,0.00,1.60|x=1,0,0|z=0,0,1|scale=1|live=0|box=|mesh=|got=0|em=|u=-9476.00,62.00,56.17,h2.00\n"
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as f:
        f.write(line)
    code, text = common.run_tool([os.path.join(tools, "spell_geom_read.py"), f.name])
    os.unlink(f.name)
    if code != 1:
        result.fault("spell_geom_read.py on a hang at the map's origin exits %d, wants 1: %s" % (code, text[-160:]))
    else:
        result.note("reader on a hang at the map's origin: exit 1")
    # retail's detach (0x1010C1AA0) gives the let-go model its own lighting, at its place: each of 3.3.5's three detach sites must
    model_src = common.read_text(os.path.join(common.CLIENT, "Engine", "Source", "Model2", "M2Model.cpp"))
    sites = model_src.count("LetGoLighting(this);") + model_src.count("LetGoLighting(model);") + model_src.count("LetGoLighting(child);")
    if sites != 3 or "model->m_currentLighting = &model->m_lighting;" not in model_src or "RepointLighting(model, old, &model->m_lighting);" not in model_src:
        result.fault("a model let go by its parent takes its own lighting at its place in each of the three detach sites (retail 0x1010C1AA0): %d" % sites)
    else:
        result.note("let-go lighting in the three detach sites")
    # a model let go as retail lets one go (0x1010C1AA0: its matrix kept, its own lighting where it was let go, not drawn since)
    # stands at the origin and reads none; each part of that taken away is the fault again. Real lines, the Druid walk of
    # 2026-11-07: Moonkin Aura's 620834, its last hung read and a let-go read (their `em` and pose cut)
    hung = "G|t=399522416|k=E|key=00000247461ADC80|spell=24907|kit=366838|attach=13854|at=19|loaded=1|hung=1|drawn=1|file=620834.m2|seq=0|time=3100|w=-9468.00,62.00,55.94|x=1.000,-0.000,0.000|z=-0.000,0.000,1.000|scale=1.353|live=139|box=-9468.56,61.23,55.96,-9467.32,62.83,59.78|mesh=|got=180|em=|u=-9468.00,62.00,55.94,h6.60|lit=parent|lc=0.00,0.00,0.00\n"
    let = "G|t=399522525|k=E|key=00000247461ADC80|spell=24907|kit=366838|attach=13854|at=19|loaded=1|hung=0|drawn=0|file=620834.m2|seq=0|time=3117|w=0.00,0.00,0.00|x=1.000,0.000,0.000|z=0.000,0.000,1.000|scale=1.000|live=140|box=-9468.56,61.23,55.97,-9467.31,62.83,59.78|mesh=|got=181|em=|u=-9468.00,62.00,55.94,h5.55|lit=own|lc=-9468.00,62.00,55.94\n"
    # a later read of another model: the let-go one has gone before the rows end
    later = hung.replace("t=399522416", "t=399525000").replace("key=00000247461ADC80", "key=00000247461A0000")
    born = "G|t=399534000|k=E|key=00000247461ADC80|spell=24907|kit=366838|attach=13854|at=19|loaded=0|u=-9468.00,62.00,55.94,h6.60\n"
    latest = later.replace("t=399525000", "t=399535000")
    for label, text_in, wants in (("as retail", hung + let + let.replace("t=399522525", "t=399522600") + later, 0),
                                  ("still read when its rows end, kept", hung + let + let.replace("t=399522525", "t=399522600"), 1),
                                  ("read let go over 10 s, kept", hung + let + let.replace("t=399522525", "t=399533000") + later.replace("t=399525000", "t=399540000"), 1),
                                  ("drawn after its hung read, before its first let-go read", hung + let.replace("got=181", "got=183") + later, 1),
                                  ("lit by another's block", hung + let.replace("lit=own", "lit=other") + later, 1),
                                  ("its block 5 yards off", hung + let.replace("lc=-9468.00,62.00", "lc=-9463.00,62.00") + later, 1),
                                  ("drawn after it was let go", hung + let + let.replace("got=181", "got=183") + later, 1),
                                  ("never read hung, at its unit", let + later, 0),
                                  ("never read hung, 5 yards off its unit", let.replace("lc=-9468.00,62.00", "lc=-9463.00,62.00") + later, 1),
                                  ("never read hung, over its unit's head", let.replace("lc=-9468.00,62.00,55.94", "lc=-9468.00,62.00,63.00") + later, 1),
                                  ("a log of no lighting", hung + let.replace("|lit=own|lc=-9468.00,62.00,55.94", "") + later, 1),
                                  # a later effect at a freed address is its own instance (`generations`): made unloaded, or its frames
                                  # taken started again; the same key read 11.6 s on with neither is the one effect, kept
                                  ("its key taken by a new effect, made unloaded", hung + let + born + let.replace("t=399522525", "t=399534100") + latest, 0),
                                  ("its key taken by a new effect, its frames from 5", hung + let + let.replace("t=399522525", "t=399534100").replace("got=181", "got=5") + latest, 0),
                                  ("the same key 11.6 s on, neither", hung + let + let.replace("t=399522525", "t=399534100") + latest, 1),
                                  # the window's own end (its CAST-END note): a model let go and gone 0.2 s before it, the last read of the window, is not kept
                                  # (Teleport: Stormwind's 5757244, the character alone there); one read to 20 ms before it is
                                  ("gone 0.2 s before its window's end", hung + let + let.replace("t=399522525", "t=399522600") + "N|t=399522800|CAST-END 24907\n", 0),
                                  ("read to 20 ms before its window's end, kept", hung + let + let.replace("t=399522525", "t=399522600") + "N|t=399522620|CAST-END 24907\n", 1)):
        with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as f:
            f.write(text_in)
        code, text = common.run_tool([os.path.join(tools, "spell_geom_read.py"), f.name])
        os.unlink(f.name)
        if code != wants:
            result.fault("spell_geom_read.py on a let-go model %s exits %d, wants %d: %s" % (label, code, wants, text[-160:]))
        else:
            result.note("reader on a let-go model %s: exit %d" % (label, code))
    # a player's trap is retail's area trigger: it wears its spell's area kit model, found by the summon that names its entry
    go_src = common.read_text(os.path.join(common.CLIENT, "WoW", "Source", "Object", "ObjectClient", "GameObject_C.cpp"))
    sv_src = common.read_text(os.path.join(common.CLIENT, "WoW", "Source", "Retail", "Visuals", "SpellVisuals.cpp"))
    sc_src = common.read_text(os.path.join(common.CLIENT, "WoW", "Source", "Magic", "MagicClient", "Spell_C.cpp"))
    # the table built at the tables' load, the spell picked by its creator's cast (main's review of ac765a71)
    if ("this->RetailTrapSpell(&areaFile)" not in go_src or "Retail::TrapSpell(this->m_obj->m_entryID, this->m_gameObject->m_createdBy.m_guid)" not in go_src
            or "s_summoners[spell.m_effectMiscValue[e]].push_back(spell.m_id);" not in sv_src or "Retail::TrapCastSeen(caster.m_guid, spellId);" not in sc_src
            or "Retail::EffectWatchModel(this, this->m_worldModel, spellId, -3, 0);" not in go_src):
        result.fault("a player's trap wears its spell's retail area model and is watched (GameObject_C.cpp RetailTrapSpell)")
    else:
        result.note("a player's trap wears its spell's retail area model, read by the watch")
    # the same hang not drawn still stands at the map's origin: an outlier
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as f:
        f.write(line.replace("hung=1|drawn=1", "hung=0|drawn=0"))
    code, text = common.run_tool([os.path.join(tools, "spell_geom_read.py"), f.name])
    os.unlink(f.name)
    if code != 1:
        result.fault("spell_geom_read.py on a hang at the map's origin, not drawn, exits %d, wants 1: %s" % (code, text[-160:]))
    else:
        result.note("reader on a hang at the map's origin, not drawn: exit 1")
    # a unit's model 4,960 yards off it: an outlier, drawn or not; the frame its unit jumped on, by that frame, not drawn, last frame's matrix, is not
    near = "G|t=1|k=E|key=1|spell=3562|kit=5|attach=6|at=19|loaded=1|hung=1|drawn=1|file=f.m2|seq=0|time=200|w=-9476.41,61.73,57.21|x=1,0,0|z=0,0,1|scale=1|live=0|box=|mesh=|got=0|em=|u=-9476.00,62.00,56.17,h2.00\n"
    far = "G|t=2|k=E|key=1|spell=3562|kit=5|attach=6|at=19|loaded=1|hung=1|drawn=%s|file=f.m2|seq=0|time=283|w=-9476.41,61.73,57.21|x=1,0,0|z=0,0,1|scale=1|live=0|box=|mesh=|got=0|em=|u=-4613.62,-915.38,501.06,h2.00\n"
    for label, text_in, wants in (("drawn, after a near read", near + far % "1", 1), ("not drawn, no read before", far % "0", 1), ("not drawn, on its unit's jump", near + far % "0", 0)):
        with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as f:
            f.write(text_in)
        code, text = common.run_tool([os.path.join(tools, "spell_geom_read.py"), f.name])
        os.unlink(f.name)
        if code != wants:
            result.fault("spell_geom_read.py on a far model %s exits %d, wants %d: %s" % (label, code, wants, text[-160:]))
        else:
            result.note("reader on a far model %s: exit %d" % (label, code))
    # a hung model is measured against the unit it hangs on, the watch's `pu`, where it names one: Howl of Terror's 5372439
    # on a feared creature 20 yards from the warlock (the Warlock walk of 2026-11-07, cut) is not far; the same model 20
    # yards from its own unit is, and so is one whose unit the watch could not name (pw=n, no pu), against its caster
    howl = "G|t=403455990|k=E|key=0000027274D45F70|spell=17928|kit=567676|attach=13611|at=18|loaded=1|hung=1|drawn=1|file=5372439.m2|seq=0|time=62|w=-9467.38,51.66,57.95|x=0.905,-0.426,0.000|z=0.000,0.000,1.000|scale=1.000|live=4|box=|mesh=|got=1|em=|u=-9476.00,71.00,56.17,h2.00|pw=%s|pg=%s%s\n"
    for label, text_in, wants in (("on its feared creature, 20 yards from its caster", howl % ("t", "f130000000001234", "|pu=-9467.40,51.70,56.00,h1.80"), 0),
                                  ("20 yards from the unit it hangs on", howl % ("t", "f130000000001234", "|pu=-9476.00,71.00,56.00,h1.80"), 1),
                                  ("its unit not named, 20 yards from its caster", howl % ("n", "0", ""), 1),
                                  ("let go, a pu of no use, 20 yards from its caster", howl.replace("hung=1", "hung=0") % ("t", "f130000000001234", "|pu=-9467.40,51.70,56.00,h1.80"), 1)):
        with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as f:
            f.write(text_in)
        code, text = common.run_tool([os.path.join(tools, "spell_geom_read.py"), f.name])
        os.unlink(f.name)
        if code != wants:
            result.fault("spell_geom_read.py on a hung model %s exits %d, wants %d: %s" % (label, code, wants, text[-160:]))
        else:
            result.note("reader on a hung model %s: exit %d" % (label, code))
    # the watch names a hung model's unit (EffectWatch.cpp), and position style 10 not hung on an attachment takes the source's cast point (retail 0x100729d80)
    watch_src = common.read_text(os.path.join(common.CLIENT, "WoW", "Source", "Retail", "Visuals", "EffectWatch.cpp"))
    pos_src = common.read_text(os.path.join(common.CLIENT, "WoW", "Source", "Retail", "Visuals", "Positioner.cpp"))
    pe_src = common.read_text(os.path.join(common.CLIENT, "WoW", "Source", "Retail", "Visuals", "PositionerEffects.cpp"))
    if '"|pw=%s|pg=%llx%s%s"' not in watch_src or "w.ObjectCastPoint(from, out1, event) && event" not in pos_src or "0x44534324u, 0x4C534324u, 0x52534324u, 0x54534324u" not in pe_src:
        result.fault("the watch names a hung model's unit, and style 10 off an attachment takes the cast point $CSD, $CSL, $CSR, $CST in that order")
    else:
        result.note("the watch names a hung model's unit; style 10 off an attachment takes its source's cast point")
    # a missile past its target is an outlier unless its flag says it missed
    arrival = "G|t=1|k=M|key=1|spell=47860|kit=-1|attach=0|at=34|loaded=1|hung=0|drawn=0|file=f.m2|seq=0|time=200|w=1.00,2.00,3.00|x=1,0,0|z=0,0,1|scale=1|live=0|box=|mesh=|got=0|em=|u=0.00,0.00,0.00,h2.00|v=10.00,0.00,0.00,h3.00|pos=1.00,2.00,3.00|launch=0.50,0.00,1.00|impact=22.00,0.00,2.00|speed=24.00|fire=1|arrive=2|mflags=%s\n"
    for flags, wants in (("200001", 1), ("200008", 0)):
        with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as f:
            f.write(arrival % flags)
        code, text = common.run_tool([os.path.join(tools, "spell_geom_read.py"), f.name])
        os.unlink(f.name)
        if code != wants:
            result.fault("spell_geom_read.py on a missile 12 past its target, flags %s, exits %d, wants %d: %s" % (flags, code, wants, text[-160:]))
    result.note("a missile past its target: a fault unless its flag says it missed")
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as f:
        f.write("N|t=1|nothing\n")
    code, _ = common.run_tool([os.path.join(tools, "spell_geom_read.py"), f.name])
    os.unlink(f.name)
    if code != 2:
        result.fault("spell_geom_read.py on a log of no read exits %d, wants 2" % code)
    result.cannot("how a particle system looks: spells/geom_cast.lua reads its z source and velocities by value on a client; the look stays the owner's")
