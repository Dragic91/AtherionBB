"""Every mount and every playable body against retail's animation rules: each state the game asks, by AnimationData's chain; each clip's files; the rider's seat; Unit_C.cpp's tables against 0x101B5F540."""
# Stream LR30. The walk is pipeline/tools/body_walk.py. A fallback counts as fine only where it is retail's own chain (0x1010B2530); anything else is a named drop, a fault where the body would draw wrong.
# The check proves it can fail: each mutation below takes something a real row needs and must produce the fault it names, or the check itself faults.
import os

import common


def walk_one(mount, hide):
    import body_walk
    w = body_walk.Walk(only={mount}, hide=hide)
    w.walk_mounts()
    return w


def run(result, shared):
    import body_walk
    w = body_walk.Walk()
    w.walk_mounts()
    w.walk_bodies()
    w.walk_creator()
    for kind, rows in sorted(w.faults.items()):
        for row in rows[:40]:
            result.fault("%s: %s" % (kind, row))
        if len(rows) > 40:
            result.fault("%s: and %d more" % (kind, len(rows) - 40))
    for key, value in sorted(w.counts.items()):
        result.note("%8d  %s" % (value, key))
    for kind, rows in sorted(w.drops.items()):
        result.note("named drop, %d: %s; such as %s" % (len(rows), kind, "; ".join(rows[:3])))
    if w.counts["distinct mount models"] < 600 or w.counts["bodies walked"] < 40:
        result.fault("the walk read too little: %d mount models, %d bodies" % (w.counts["distinct mount models"], w.counts["bodies walked"]))
    source = os.path.join(common.CLIENT, "WoW", "Source", "Object", "ObjectClient", "Unit_C.cpp")
    text = common.read_text(source)
    for fault in body_walk.table_faults(text):
        result.fault(fault)
    # the check can fail: the first mount whose model has a skeleton and a clip in an .anim of its own, each taken away
    with_skeleton = next(((name, mount, w.rigs.of(name).skeletons[0]) for name, mount in w.model_mount.items() if w.rigs.of(name).skeletons), None)
    with_anim = next(((name, mount, f) for name, mount in w.model_mount.items() for f in [next((r["file"] for r in w.rigs.of(name).sequences.values() if r.get("file") and not r["flags"] & 0x60), 0)] if f), None)
    if not with_skeleton or not with_anim:
        result.fault("no mount model with a skeleton (%s) or with a clip in an .anim (%s): the mutations have nothing to take" % (with_skeleton, with_anim))
    else:
        cases = [("the model not in the chain", with_anim[1], with_anim[0]), ("a skeleton not in the chain", with_skeleton[1], "filedata" + chr(92) + "%d.skel" % with_skeleton[2]), ("a clip's .anim not in the chain", with_anim[1], "filedata" + chr(92) + "%d.anim" % with_anim[2])]
        for label, mount, hide in cases:
            clean = walk_one(mount, ())
            if clean.faults or clean.counts["distinct mount models"] != 1:
                result.fault("the mutations' mount %d is not clean: %s" % (mount, dict(clean.faults)))
            if not walk_one(mount, [hide]).faults:
                result.fault("mutation not seen: %s (mount %d, %s)" % (label, mount, hide))
            else:
                result.note("mutation seen: %s (mount %d, %s)" % (label, mount, hide))
    # the creator's walk can fail: one of its clips' files taken away
    external = next(iter(sorted(w.creator_files)), None)
    if not external:
        result.fault("no creator clip in an .anim: the mutation has nothing to take")
    else:
        hidden = body_walk.Walk(hide=["filedata" + chr(92) + "%d.anim" % external])
        hidden.walk_creator()
        if hidden.faults.get("creator: a kit's clip has no file"):
            result.note("mutation seen: a creator clip's file taken away (.anim %d)" % external)
        else:
            result.fault("mutation not seen: a creator clip's file taken away (.anim %d)" % external)
    root = os.path.join(common.CLIENT, "WoW", "Source")
    held = {}

    def read(path):
        if path not in held:
            held[path] = common.read_text(os.path.join(root, *path.split("/")))
        return held[path]

    for fault in body_walk.source_faults(read):
        result.fault(fault)
    seen = 0
    for path, stands, why, wrong in body_walk.SOURCE_FACTS:
        mutated = lambda p, path=path, stands=stands, wrong=wrong: read(p).replace(stands, wrong) if p == path else read(p)
        if any(stands in f for f in body_walk.source_faults(mutated)):
            seen += 1
        else:
            result.fault("mutation not seen: %s" % why)
    result.note("mutation seen: %d of %d source facts, each replaced by a wrong value" % (seen, len(body_walk.SOURCE_FACTS)))
    changed = text.replace("143, 13, 143, 143, 143, 143, 37, 38, 39, 187, 40, 94", "143, 13, 143, 143, 143, 144, 37, 38, 39, 187, 40, 94", 1)
    if changed == text or not body_walk.table_faults(changed):
        result.fault("mutation not seen: an id of Unit_C.cpp's mounted table changed")
    else:
        result.note("mutation seen: an id of Unit_C.cpp's mounted table changed")
    result.cannot("A clip that resolves is not a clip that looks right. Which clip a client plays is read in the client (proofs/S_loco.lua). Retail's choice among a mount's conditional displays and its rows for flags 3.3.5 movement lacks are named, not walked.")
