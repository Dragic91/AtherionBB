"""Every check that needs no game client and no GPU, as one command. Exit status 0 only if no check holds a fault.

  python -I pipeline/tools/offline_check.py                  all of it
  python -I pipeline/tools/offline_check.py --only lua,xml   those checks
  python -I pipeline/tools/offline_check.py --skip analyze   all but those
  python -I pipeline/tools/offline_check.py --list           the checks, and what each covers

Each check says three things: FAULT lines, which fail the run; counts as measured; and what it cannot prove. The whole of a check's
output goes to pipeline/out/offline/<check>.txt. A fault judged not to be one is written in pipeline/tools/offline/waivers.txt with its reason:
it is counted and printed as waived, and a waiver that no longer matches anything is itself a fault. Never loosen a check to get a pass.

The checks live in pipeline/tools/offline/check_*.py. Reads the game's archives read-only: safe beside a running client. Nothing here starts
a game client, opens a device, or writes to the game folder. One process, under 1 GB; it stops if the machine has under 3 GB free.
"""
import argparse
import ctypes
import importlib
import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "offline"))

import common  # noqa: E402

# In run order, cheap and independent first.
CHECKS = ["archives", "lua", "xml", "headless", "cvars", "data", "textures", "bodies", "collision", "motion", "spellwalk", "spell335", "spelleffects", "spellgeom", "spellanim", "light", "shaders", "shadermark", "shaderwait", "sky", "m2census", "flatwalk", "spelltex", "shadervalue", "m3", "worldart", "realm", "transmog_sets", "manastorm", "analyze", "crashes"]
CANNOT = """What an offline check cannot prove:
- That a client starts, draws or stays up. No device, no driver, no window, no timing: device loss, a shader's compile on this GPU's driver, frame cost, flicker and the look of anything are not read.
- What a native answers at run time. The Lua walk proves a name exists with the arguments it needs; a wrong value deep in a body is not seen. The headless run's natives are stand-ins.
- Whether the realm accepts a packet, or what it sends. Opcodes and columns are read; no message flows.
- Heap corruption on a path nothing scanned. No static check names S09's or W22's writer.
- That art looks right. A texture that resolves and decodes may still be the wrong texture on a model.
- That the game folder equals this tree's build: final_load_check.py on the final build is what shows it loads."""


def free_memory_gb():
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("total", ctypes.c_ulonglong), ("avail", ctypes.c_ulonglong),
                    ("pagetotal", ctypes.c_ulonglong), ("pageavail", ctypes.c_ulonglong), ("virttotal", ctypes.c_ulonglong), ("virtavail", ctypes.c_ulonglong), ("ext", ctypes.c_ulonglong)]
    m = MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(m)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.avail / (1 << 30)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    # Below normal, for this process and what it starts: a player's or a harness's client comes first.
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", default="")
    parser.add_argument("--skip", default="")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--deep", action="store_true", help="also read every byte of every archive (minutes of disk)")
    parser.add_argument("--faults", type=int, default=40, help="how many of a check's faults to print; all of them are in its file")
    args = parser.parse_args()
    only = [c for c in args.only.split(",") if c]
    skip = {c for c in args.skip.split(",") if c}
    unknown = [c for c in only + list(skip) if c not in CHECKS]
    if unknown:
        parser.error("no such check: %s (%s)" % (", ".join(unknown), ", ".join(CHECKS)))

    if args.list:
        for name in CHECKS:
            print("%-10s %s" % (name, (importlib.import_module("check_" + name).__doc__ or "").strip().split("\n")[0]))
        return 0

    out = os.path.join(common.PIPELINE, "out", "offline")
    os.makedirs(out, exist_ok=True)
    waivers = common.Waivers()
    results = []
    shared = common.Shared(args)
    for name in only or CHECKS:
        if name in skip:
            continue
        if free_memory_gb() < 3:
            print("STOP: under 3 GB free. Nothing more was checked.")
            return 3
        started = time.time()
        result = common.Result(name)
        print("--- %s" % name)
        try:
            importlib.import_module("check_" + name).run(result, shared)
        except Exception:
            result.fault("the check itself failed: " + traceback.format_exc().strip().replace("\n", " | "))
        result.seconds = time.time() - started
        waivers.apply(result)
        results.append(result)
        with open(os.path.join(out, name + ".txt"), "w", encoding="utf-8", errors="replace", newline="\n") as f:
            f.write("# %s, %.0f s: %d faults, %d waived\n\n" % (name, result.seconds, len(result.faults), len(result.waived)))
            for title, rows in (("FAULT", result.faults), ("WAIVED", result.waived), ("COUNT", result.notes), ("CANNOT PROVE", result.not_covered)):
                for row in rows:
                    f.write("%s  %s\n" % (title, row))
        for row in result.notes:
            print("  " + row)
        for row in result.faults[:args.faults]:
            print("  FAULT " + row)
        if len(result.faults) > args.faults:
            print("  ... and %d more: %s" % (len(result.faults) - args.faults, os.path.join(out, name + ".txt")))
        if result.waived:
            print("  waived %d: see its file" % len(result.waived))
        print("%s %s, %.0f s" % ("FAIL" if result.faults else "PASS", name, result.seconds))
    shared.close()

    print()
    bad = 0
    for result in results:
        bad += bool(result.faults)
        print("%-10s %-4s %6d faults %6d waived %6.0f s" % (result.name, "FAIL" if result.faults else "PASS", len(result.faults), len(result.waived), result.seconds))
    print()
    print(CANNOT)
    for result in results:
        for row in result.not_covered:
            print("- %s: %s" % (result.name, row))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
