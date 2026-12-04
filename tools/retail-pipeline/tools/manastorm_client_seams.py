"""The run's seams in our client's source (docs/manastorm/MANASTORM_SERVER_PORT.md section 9; S7): each reader the committed walks
mark "yes, here" asks the run, as the design says, and nothing else does.

  python -I pipeline/tools/manastorm_client_seams.py --check            every seam in place
  python -I pipeline/tools/manastorm_client_seams.py --check --mutate   the same with one seam taken out of the source as read (must fail)

What it reads: client_account_currency_readers.tsv (the four count seams ask RunAccountCurrency / RunAccountItemCount, the three
known-bit readers RunKnownCurrencyBits), client_range_readers.tsv (the six lift sites: RunRangeFlags, RunSkipsModalClick,
RunAutoShotMelee), client_unit_readers.tsv (0x07A6's store: every g_creatureDBCache.GetRecord in a reader's file goes through
RunCreatureRecord, and the unit takes its record through it), maps_retail_readers.tsv is held by manastorm_retail_maps.py --check.
The function bodies are found from each row's defined_at line to the brace that closes it.
"""
import argparse
import csv
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(REPO, "docs", "manastorm", "data")

RANGE_SEAMS = {"SpellRec::IsMinimumRange": "RunRangeFlags", "SpellRec::GetMinRange": "RunRangeFlags", "Spell_C_GetMinMaxRange/6": "RunRangeFlags",
               "Spell_C_ClickSpell": "RunSkipsModalClick", "CGUnit_C::IsInMelee": "RunAutoShotMelee", "CGUnit_C::IsInMeleeRange": "RunAutoShotMelee"}
CALL = "g_creatureDBCache.GetRecord("


def rows(name):
    with open(os.path.join(DATA, name), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


_texts = {}


def text(path):
    if path not in _texts:
        with open(os.path.join(REPO, path), encoding="utf-8", errors="replace") as f:
            _texts[path] = f.read().split("\n")
    return _texts[path]


def body(defined_at):
    path, line = defined_at.rsplit(":", 1)
    lines = text(path)
    i = int(line) - 1
    depth, started, out = 0, False, []
    while i < len(lines):
        l = re.sub(r'"(\\.|[^"\\])*"', '""', lines[i].split("//")[0])
        out.append(lines[i])
        for ch in l:
            if ch == "{":
                depth += 1
                started = True
            elif ch == "}":
                depth -= 1
        if started and depth <= 0:
            break
        i += 1
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--mutate", action="store_true")
    a = ap.parse_args()
    faults, held = [], 0

    def need(where, src, token, what):
        nonlocal held
        if a.mutate and what.startswith("CGBag_C::GetItemTypeCount"):
            src = src.replace(token, "")
        if token in src:
            held += 1
        else:
            faults.append("%s (%s) does not ask %s" % (what, where, token))

    if a.mutate:
        print("MUTATION: CGBag_C::GetItemTypeCount's seam taken out of the source as read")

    for r in rows("client_account_currency_readers.tsv"):
        if r["verdict"].startswith("yes, here"):
            src = body(r["defined_at"])
            if "known bits" in r["verdict"]:
                need(r["defined_at"], src, "RunKnownCurrencyBits", r["function"] + " (known bits)")
            else:
                need(r["defined_at"], src, "RunAccountItemCount" if "GetItemTypeCount" in r["function"] else "RunAccountCurrency", r["function"] + " (count)")

    for r in rows("client_range_readers.tsv"):
        if r["lift_must_reach"].startswith("yes, here"):
            token = RANGE_SEAMS.get(r["function"])
            if not token:
                faults.append("%s: a lift site with no seam named in this check" % r["function"])
                continue
            need(r["defined_at"], body(r["defined_at"]), token, r["function"])

    files = set()
    for r in rows("client_unit_readers.tsv"):
        if r["store_must_reach"].startswith("yes, here"):
            files.add(r["defined_at"].rsplit(":", 1)[0])
    for path in sorted(files):
        for n, l in enumerate(text(path), 1):
            at = l.find(CALL)
            while at != -1:
                if "RunCreatureRecord(" not in l[:at]:
                    faults.append("%s:%d reads the creature cache past 0x07A6's store" % (path, n))
                else:
                    held += 1
                at = l.find(CALL, at + 1)
    unit = "client/WoW/Source/Object/ObjectClient/Unit_C.cpp"
    lines = text(unit)
    for n, l in enumerate(lines, 1):
        if "m_creatureCacheEntry =" in l and "nullptr" not in l:
            m = re.search(r"m_creatureCacheEntry = (\w+);", l)
            # a record the store gave a line or a few before (CreatureQueryCallback's `stats`)
            came = m and any(re.search(r"%s = Retail::RunCreatureRecord\(" % m.group(1), q) for q in lines[max(0, n - 16):n - 1])
            if "RunCreatureRecord(" in l or came:
                held += 1
            else:
                faults.append("%s:%d the unit takes its record past 0x07A6's store" % (unit, n))

    for f in faults:
        print("FAULT " + f)
    print("seams in place %d, faults %d" % (held, len(faults)))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
