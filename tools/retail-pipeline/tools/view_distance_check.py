"""Retail's View Distance against the shipping source, no client (docs/ledger/LR52.md).

  python -I pipeline/tools/view_distance_check.py

Retail, read in IDA (macOS 12.1.0.69933): the rows of 0x1037fc7f0 (fog_curve.py's RETAIL_FAR_CLIP, RETAIL_HORIZON_START), and where they go:
farClip into 0x1013F5680 (clamped 1000 .. 50000), horizonStart into 0x1013F56C0 (400 .. 6000); 0x1014577e0 makes the view's +1212 from them,
min(horizonStart, farClip - 66.67) clamped 400 .. 6000; 0x1014534d0 passes +1212 (1300 at most on a map without the WDT's 0x100) to DayNight's
+68, which 0x1005b7550 ends every fog at; 0x1014758d0 gives the far objects +1212 + 33.33.

The source's own expressions are cut out of the files and evaluated (fog_curve.py's parser): WorldFrame.cpp's fogFar, World.cpp's
RetailHorizonStart, MapFarObjects.cpp's reach, GraphicsQuality.cpp's rows, WorldParam_CVar.cpp's switch. FAULT where any level's value is not
retail's, where retailViewDistance 0 does not give the far view of before, or where the switch is not on as it ships. Then each mutation below
is applied to a copy in memory and must be caught. It cannot say what a client draws: that is LR52's client read (rendering/view_read.py).
"""
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fog_curve import RETAIL_FAR_CLIP, RETAIL_HORIZON_START, intrinsic_env, parse, retail_fog_end  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "client")
FRAME = "WoW/Source/Ui/WorldFrame.cpp"
WORLD = "WoW/Source/WorldClient/World.cpp"
FAROBJ = "WoW/Source/WorldClient/MapFarObjects.cpp"
QUALITY = "WoW/Source/Retail/Core/GraphicsQuality.cpp"
PARAM = "WoW/Source/WorldClient/WorldParam_CVar.cpp"
FILES = [FRAME, WORLD, FAROBJ, QUALITY, PARAM]

MUTATIONS = [
    ("DayNight's far clip the full terrain's", FRAME, "info->m_farClip = fogFar;", "info->m_farClip = World::s_farClip;"),
    ("the fog ending at the horizon's far clip, not retail's horizonStart", FRAME, "World::s_retailViewDistance ? World::RetailHorizonStart() :", "World::s_retailViewDistance ? World::s_horizonFarClipScale * World::s_farClip :"),
    ("the switch at 0 not the far view of before", FRAME, ": World::s_horizonFarClipScale * World::s_farClip;\n", ": World::RetailHorizonStart();\n"),
    ("retail's horizonStart not under the far clip", WORLD, "World::s_horizonStart < farClip ? World::s_horizonStart : farClip - 66.666664f;", "World::s_horizonStart;"),
    ("retail's clamp of horizonStart gone", WORLD, "return start < 400.0f ? 400.0f : (start > 6000.0f ? 6000.0f : start);", "return start;"),
    ("a level's horizonStart not retail's", QUALITY, "kHorizonStart[] = { 400.0f, 600.0f, 800.0f, 1000.0f, 1400.0f, 1700.0f, 1900.0f, 2400.0f, 3000.0f, 4000.0f };", "kHorizonStart[] = { 400.0f, 600.0f, 800.0f, 1000.0f, 1400.0f, 1700.0f, 1900.0f, 2400.0f, 3000.0f, 10000.0f };"),
    ("a level's horizon not retail's farClip", QUALITY, "kHorizon[] = { 1500.0f, 2000.0f, 3000.0f, 5000.0f, 6000.0f, 6000.0f, 7000.0f, 8000.0f, 8000.0f, 10000.0f };", "kHorizon[] = { 1500.0f, 2000.0f, 3000.0f, 5000.0f, 6000.0f, 6000.0f, 7000.0f, 8000.0f, 8000.0f, 12000.0f };"),
    ("horizonStart not set by the level", QUALITY, 'SetCVar("horizonStart", kHorizonStart[value], "%.0f");', ""),
    ("far objects past retail's horizonStart", FAROBJ, "std::min(World::RetailHorizonStart() + 33.333332f, horizon) : horizon;", "horizon : horizon;"),
    ("the switch's default the far view of before", PARAM, 'as before (ledger LR52)", 1, "1", [](CVar*', 'as before (ledger LR52)", 1, "0", [](CVar*'),
    ("the switch not reaching the engine", PARAM, "World::s_retailViewDistance = SStrToInt(value) != 0 ? 1 : 0;", "(void)value;"),
    ("horizonStart's clamp gone from its variable", PARAM, "World::s_horizonStart = start < 400.0f ? 400.0f : (start > 6000.0f ? 6000.0f : start);", "World::s_horizonStart = start;"),
]


def grab(text, pattern):
    found = re.search(pattern, text, re.S)
    if not found:
        raise ValueError("no line %s" % pattern)
    return found.group(1)


def floats(text):
    return [float(v.replace("f", "")) for v in text.split(",")]


def faults_of(t):
    out = []
    full_row = floats(grab(t[QUALITY], r"kFullTerrain\[\] = \{ ([^}]*) \}"))
    reach_row = floats(grab(t[QUALITY], r"kHorizon\[\] = \{ ([^}]*) \}"))
    start_row = floats(grab(t[QUALITY], r"kHorizonStart\[\] = \{ ([^}]*) \}"))
    view = t[QUALITY][t[QUALITY].index("case ENGINE_VIEW_DISTANCE: {"):t[QUALITY].index("case ENGINE_ENVIRONMENT: {")]
    if 'SetCVar("horizonStart", kHorizonStart[value], "%.0f");' not in view:
        out.append("View Distance does not set horizonStart from its row")
    if tuple(reach_row) != RETAIL_FAR_CLIP:
        out.append("the levels' horizon %s, retail's farClip %s" % (reach_row, RETAIL_FAR_CLIP))
    if tuple(start_row) != RETAIL_HORIZON_START:
        out.append("the levels' horizonStart %s, retail's %s" % (start_row, RETAIL_HORIZON_START))
    # the variable's own clamp, 0x1013F56C0, by value
    clamp = parse(grab(t[PARAM], r"World::s_horizonStart = (.*?);"))
    for value, want in ((100.0, 400.0), (4000.0, 4000.0), (9000.0, 6000.0)):
        if float(clamp(dict(intrinsic_env(), start=value))) != want:
            out.append("horizonStart %.0f is held at %.0f, retail's clamp %.0f" % (value, float(clamp(dict(intrinsic_env(), start=value))), want))
    fog_far = parse(grab(t[FRAME], r"const float fogFar = (.*?);"))
    if "info->m_farClip = fogFar;" not in t[FRAME]:
        out.append("DayNight's far clip is not fogFar")
    body = t[WORLD][t[WORLD].index("float World::RetailHorizonStart() {"):]
    body = body[:body.index("\n}\n")]
    far_clip = parse(grab(body, r"const float farClip = (.*?);"))
    start = parse(grab(body, r"const float start = (.*?);"))
    ret = parse(grab(body, r"return (start.*?);"))
    reach_line = parse(grab(t[FAROBJ], r"const float reach = (World::s_retailViewDistance .*?);"))
    horizon_line = parse(grab(t[FAROBJ], r"const float horizon = (.*?);"))
    for level in range(10):
        full, reach = full_row[level], reach_row[level]
        for switch in (1, 0):
            env = dict(intrinsic_env(), **{"World::s_horizonFarClipScale": reach / full, "World::s_farClip": full, "World::s_horizonStart": start_row[level], "World::s_retailViewDistance": switch, "std::min": np.minimum})

            def retail(env=env):
                e = dict(env, farClip=float(far_clip(env)))
                return float(ret(dict(e, start=float(start(e)))))

            env["World::RetailHorizonStart"] = retail
            env["horizon"] = float(horizon_line(env))
            fog_end = max(float(fog_far(env)), full)    # WorldFrame.cpp takes it where it lies past the camera's far clip
            objects = float(reach_line(env))
            want_end = max(retail_fog_end(level), full) if switch else reach
            want_objects = min(retail_fog_end(level) + 33.333332, reach) if switch else reach
            if abs(fog_end - want_end) > 0.5:
                out.append("level %d, retailViewDistance %d: the fog ends at %.1f, %s %.1f" % (level + 1, switch, fog_end, "retail's" if switch else "before", want_end))
            if abs(objects - want_objects) > 0.5:
                out.append("level %d, retailViewDistance %d: far objects reach %.1f, %s %.1f" % (level + 1, switch, objects, "retail's" if switch else "before", want_objects))
    # a player's own horizonStart past the far clip, and under retail's least: 0x1014577e0 takes the far clip less 66.67, 0x1013F56E0 the clamp
    for level, own, want in ((0, 6000.0, 1433.333336), (9, 6000.0, 6000.0), (9, 200.0, 400.0)):
        env = dict(intrinsic_env(), **{"World::s_horizonFarClipScale": reach_row[level] / full_row[level], "World::s_farClip": full_row[level], "World::s_horizonStart": own})
        e = dict(env, farClip=float(far_clip(env)))
        got = float(ret(dict(e, start=float(start(e)))))
        if abs(got - want) > 0.01:
            out.append("level %d, horizonStart %.0f: +1212 is %.2f, retail's %.2f" % (level + 1, own, got, want))
    switch = re.search(r'CVar::Register\("retailViewDistance", "[^"]*", 1, "(\d)", \[\]\(CVar\*, const char\*, const char\* value, void\*\) -> bool \{\s*World::s_retailViewDistance = SStrToInt\(value\) != 0 \? 1 : 0;', t[PARAM])
    if not switch or switch.group(1) != "1":
        out.append("retailViewDistance is not on as it ships, or does not reach the engine")
    return out


def main():
    texts = {}
    for path in FILES:
        with open(os.path.join(ROOT, path), encoding="utf-8", errors="replace") as f:
            texts[path] = f.read()
    faults = faults_of(texts)
    for level in range(10):
        print("level %2d: farClip %5.0f, horizonStart %4.0f: retail's fog end %6.1f, far objects to %6.1f" % (level + 1, RETAIL_FAR_CLIP[level], RETAIL_HORIZON_START[level], retail_fog_end(level), min(retail_fog_end(level) + 33.333332, RETAIL_FAR_CLIP[level])))
    for text in faults:
        print("FAULT " + text)
    missed = 0
    for name, path, old, new in MUTATIONS:
        if old not in texts[path]:
            print("FAULT the mutation %r has no line to change in %s" % (name, path))
            missed += 1
            continue
        changed = dict(texts)
        changed[path] = texts[path].replace(old, new, 1)
        try:
            caught = faults_of(changed)
            caught = caught[0] if caught else None
        except (ValueError, KeyError, ZeroDivisionError, IndexError) as e:
            caught = "the source no longer reads: %s" % e
        print("%-6s %-62s %s" % ("caught" if caught else "MISSED", name, (caught or "")[:120]))
        if not caught:
            print("FAULT mutation passed: %s" % name)
            missed += 1
    print("view distance: %d faults, %d of %d mutations caught" % (len(faults), len(MUTATIONS) - missed, len(MUTATIONS)))
    return 1 if faults or missed else 0


if __name__ == "__main__":
    sys.exit(main())
