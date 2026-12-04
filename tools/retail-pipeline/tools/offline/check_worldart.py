"""The world's art direction: every placement of every 3.3.5 tile against the table in the packs, each swap resolving, in its limits, colliding with its drawn file's own collision moved by the row (stock's where the drawn file has none, LR42); and the same walk over mutated copies (world_art.py check)."""
import os

import common


def run(result, shared):
    code, text = common.run_tool([os.path.join(common.TOOLS, "world_art.py"), "check", "--mutate"], timeout=1800)
    lines = [l for l in text.strip().split("\n") if l.strip()]
    for line in lines:
        if line.startswith("the walk:") or line.startswith(" mutated"):
            result.note(line.strip()[:240])
        if line.startswith(" FAULT"):
            result.fault(line.strip()[:300])
    if not any(l.startswith("the walk:") for l in lines):
        result.fault("world_art.py walked nothing: " + " | ".join(lines[-3:])[:400])
    if code and not result.faults:
        result.fault("world_art.py exits %d: %s" % (code, " | ".join(lines[-3:])[:400]))
    # every level of every drawn file, and the client's reader of them (LR35)
    code, text = common.run_tool([os.path.join(common.TOOLS, "level_skins.py")], timeout=600)
    for line in text.strip().split("\n"):
        if line.startswith("the walk:") or line.startswith("the table:"):
            result.note(line.strip()[:240])
        if line.startswith(" FAULT"):
            result.fault(line.strip()[:300])
    if code and not any(f for f in result.faults if "reader" in f or "skin" in f):
        result.fault("level_skins.py exits %d: %s" % (code, text.strip()[-300:]))
    code, text = common.run_tool([os.path.join(common.TOOLS, "level_skins.py"), "--mutate"], timeout=900)
    if code:
        result.fault("level_skins.py --mutate: a mutation not caught: %s" % text.strip()[-300:])
    # the owner's number: no old file in a zone's kind without its reason, each mutation caught (LR42)
    code, text = common.run_tool([os.path.join(common.TOOLS, "world_mix.py"), "check", "--mutate"], timeout=900)
    for line in text.strip().split(chr(10)):
        if line.startswith((" tree", " stump", " bush", " grass", " flower", " rock", " fence", " lamp", " sign", " cart", " prop", "old files", " mutated", "the packs' table", "the game folder")):
            result.note(line.strip()[:240])
        if line.startswith((" UNNAMED", " PACKDIFF")):
            result.fault(line.strip()[:300])
    if code and not any("UNNAMED" in f or "PACKDIFF" in f for f in result.faults):
        result.fault("world_mix.py check exits %d: %s" % (code, text.strip()[-300:]))
    # nothing floats: every tile's placement under a row against its tile's ground
    code, text = common.run_tool([os.path.join(common.TOOLS, "world_mix.py"), "ground"], timeout=900)
    for line in text.strip().split(chr(10)):
        if line.startswith("the ground:"):
            result.note(line.strip()[:240])
        if line.startswith(" FLOATS"):
            result.fault(line.strip()[:300])
    if code and not any("FLOATS" in f for f in result.faults):
        result.fault("world_mix.py ground exits %d: %s" % (code, text.strip()[-300:]))
    # what a player meets, of the tree's table as it stands
    code, text = common.run_tool([os.path.join(common.TOOLS, "world_mix.py"), "walls"], timeout=1800)
    for line in text.strip().split(chr(10)):
        if line.startswith("the walls:"):
            result.note(line.strip()[:240])
        if line.startswith(" WALL"):
            result.fault(line.strip()[:300])
    if code and not any("WALL" in f for f in result.faults):
        result.fault("world_mix.py walls exits %d: %s" % (code, text.strip()[-300:]))
    result.cannot("that a modern model looks right where it stands: the owner judges that on a client")
    result.cannot("what the drawn file does past its own files: its shaders are read on a client, Logs/M2Retail.log")
