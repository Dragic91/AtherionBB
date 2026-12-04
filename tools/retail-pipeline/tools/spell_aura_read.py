"""An aura's models by state: on foot, mounted, in a form, over a teleport: client/Tools/Parity/spells/geom_aura.lua's notes over EffectGeom.log. docs/ledger/LR44.md.

  python -I pipeline/tools/spell_aura_read.py <EffectGeom.log>

Per aura and state: for each model of that spell read in the state's window, drawn or not, its height over the unit's feet against the unit's height, its flat distance, its scale.
Rules, each its line FAULT and exit 1, fixed before any read:
  gone      a model read on foot has no line in `mount`, `dismount`, a form's or `back`: the aura lost its model and no state brought it back. One let go in a state on purpose by retail's rule is named by hand, never dropped here.
  left      a model read after `gone` plus 1 second: it outlives its aura.
  far       a hung model over 6 yards flat from its unit's feet: the effect stayed behind a moving body.
  height    a hung model over 1.5 times its unit's height above its feet: an effect above the body.
Exits 2 with no read.
"""
import collections
import sys


def fields(line):
    out = {}
    for part in line.strip().split("|")[1:]:
        key, sep, value = part.partition("=")
        if sep:
            out[key] = value
    return out


def vec(text):
    return [float(x) for x in text.split(",")]


def read(path):
    state = {}
    windows = collections.defaultdict(lambda: collections.defaultdict(list))
    current = None
    with open(path, errors="replace") as f:
        for line in f:
            if line.startswith("N|"):
                parts = line.strip().split("|")[-1].split()
                if parts[:1] == ["AURA"]:
                    current = (parts[1], parts[2])
                    state[parts[1]] = int(line.split("|")[1][2:])
                elif parts[:1] == ["AURA-END"]:
                    current = None
                continue
            if not current or not line.startswith("G|"):
                continue
            row = fields(line)
            if row.get("spell") != current[0] or row.get("k") != "E" or row.get("loaded") != "1":
                continue
            windows[current[0]][current[1]].append(row)
    return windows


def judge(windows):
    faults = []
    report = []
    for spell, states in windows.items():
        foot = {r.get("file") for r in states.get("foot", []) if r.get("file")}
        for state, rows in states.items():
            models = collections.defaultdict(list)
            for r in rows:
                models[r.get("file")].append(r)
            for file, reads in models.items():
                last = reads[-1]
                line = "%s %-10s %-14s reads %4d hung %s scale %s" % (spell, state, file, len(reads), last.get("hung"), last.get("scale"))
                if last.get("w") and last.get("u"):
                    w = vec(last["w"])
                    parts = last["u"].split(",")
                    u = [float(parts[0]), float(parts[1]), float(parts[2]), float(parts[3][1:])]
                    flat = ((w[0] - u[0]) ** 2 + (w[1] - u[1]) ** 2) ** 0.5
                    line += " over feet %+.2f of h %.2f flat %.2f" % (w[2] - u[2], u[3], flat)
                    if last.get("hung") == "1" and abs(w[0]) > 0.01:
                        if flat > 6:
                            faults.append("far %s %s %s flat %.2f" % (spell, state, file, flat))
                        if w[2] - u[2] > 1.5 * u[3]:
                            faults.append("height %s %s %s %+.2f of h %.2f" % (spell, state, file, w[2] - u[2], u[3]))
                report.append(line)
        for state in states:
            if state in ("foot", "gone", "away"):
                continue
            lost = foot - {r.get("file") for r in states[state]}
            for file in sorted(x for x in lost if x):
                faults.append("gone %s %s %s" % (spell, state, file))
        gone = states.get("gone", [])
        if gone:
            start = int(gone[0]["t"])
            late = [r for r in gone if int(r["t"]) - start > 1000]
            for file in sorted({r.get("file") for r in late}):
                faults.append("left %s %s" % (spell, file))
    return faults, report


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    windows = read(sys.argv[1])
    if not windows:
        print("read nothing: a failure")
        return 2
    faults, report = judge(windows)
    for line in report:
        print(line)
    for line in faults:
        print("FAULT", line)
    print("%d auras, %d faults" % (len(windows), len(faults)))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
