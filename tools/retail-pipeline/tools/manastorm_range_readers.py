"""Every function of our client that reads a spell range's minimum or flags, answers range or melee for a spell, or holds the auto-ranged
click, and whether Manastorm's run-scoped minimum-range lift must reach it to match what Ascension's client changes (S3 review 2, finding 7).

  python -I pipeline/tools/manastorm_range_readers.py            writes docs/manastorm/data/client_range_readers.tsv
  python -I pipeline/tools/manastorm_range_readers.py --check    fails on a reader the committed table lacks or a row it no longer finds
  python -I pipeline/tools/manastorm_range_readers.py --check --mutate   the same with one committed row dropped (must fail)

What Ascension's client changes in a run (IDA on the official Extensions.dll copy 7f7505e2; MANASTORM_ASSET_INVENTORY.md finding 5): the
0x660 handler writes SpellRange 114's and 445's record flags (+0x14) to 0 on entering and back to 2 on leaving (sub_102D6F40), so every
reader of that record sees the change; it writes 0x80DB37 (Spell_C_ClickSpell, 0x80DA80) to EB; and two hooks answer for a pending Auto
Shot (0xD397D0 == 75) in a run: CGUnit_C::IsInMelee (0x71AF90) 1, CGUnit_C::IsInMeleeRange (0x71B820) 0 (sub_1038AE40, sub_1038AEB0).
Its hook on Spell_C::GetSpellRange (0x802C30, sub_1038B330) zeroes the minimum only under aura 312 (byte_10692CF1, set by aura 312's
apply hook), never for the run. So the lift belongs where the record's flags are read and where those three functions are; every other
function gets it through them.
"""
import argparse
import collections
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths  # noqa: E402

REPO = os.path.dirname(paths.ROOT)
SRC = os.path.join(REPO, "client", "WoW", "Source")
DATA = os.path.join(REPO, "docs", "manastorm", "data")
OUT = os.path.join(DATA, "client_range_readers.tsv")

# what a line does, by the call or read it makes
PATTERNS = (
    ("reads the SpellRange record", re.compile(r"g_spellRangeDB\.GetRecord\(")),
    ("calls Spell_C_GetMinMaxRange", re.compile(r"\bSpell_C_GetMinMaxRange\(caster|\bSpell_C_GetMinMaxRange\(player|\bSpell_C_GetMinMaxRange\(\w+, &?spell")),
    ("calls Spell_C::GetSpellRange", re.compile(r"Spell_C::GetSpellRange\(\w")),
    ("calls SpellRec::IsMinimumRange / GetMinRange", re.compile(r"SpellRec::(IsMinimumRange|GetMinRange)\((&?spell|spell)")),
    ("calls RangeCheck", re.compile(r"\bRangeCheck\(caster")),
    ("calls Spell_C_RangeCheckSelected", re.compile(r"Spell_C_RangeCheckSelected\(\w+, &?spell")),
    ("calls CGActionBar::HasValidTarget", re.compile(r"CGActionBar::HasValidTarget\(slot")),
    ("calls the game's IsActionInRange / IsSpellInRange native", re.compile(r'(CallGameNative|CallBook)\(L, "(IsActionInRange|IsSpellInRange)"')),
    ("is CGUnit_C::IsInMeleeRange", re.compile(r"^int32_t CGUnit_C::IsInMeleeRange\(")),
    ("calls IsInMeleeRange", re.compile(r"->IsInMeleeRange\(")),
    ("calls IsInMelee", re.compile(r"(->|\.|::)IsInMelee\(\)")),
    ("calls GetModalNextSpell", re.compile(r"== GetModalNextSpell\(\)")),
)
OFFSET_NOTE = {"Spell_C_CastSpell": "0x0080CCE0"}   # its OFFSET line sits above NoteCastAbort, a helper of ours placed before it
FN = re.compile(r"^[A-Za-z_][\w:<>\*&\s,]*?\b([\w:~]+)\s*\([^;]*$")

# the functions the lift must be written in, and why; every other row is reached through one of them or is untouched by the change
DIRECT = {
    "Spell_C_GetMinMaxRange/6": ("yes, here", "reads the record's flags itself (`m_flags & 1`, `m_flags & 2`): every range answer of the game goes "
                                 "through it; Ascension's record write reaches it, so must the lift"),
    "SpellRec::IsMinimumRange": ("yes, here", "reads `m_flags & 2`: Script_GetSpellInfo and the spell tooltip ask it"),
    "SpellRec::GetMinRange": ("yes, here", "reads the flags (the original's `add ecx, ecx; jz` at 0x7FF453: any bit but 1 adds 5 yards)"),
    "CGUnit_C::IsInMelee": ("yes, here", "Ascension hooks it (0x71AF90, sub_1038AE40): 1 for a pending Auto Shot in a run"),
    "CGUnit_C::IsInMeleeRange": ("yes, here", "Ascension hooks it (0x71B820, sub_1038AEB0): 0 for a pending Auto Shot in a run"),
    "Spell_C_ClickSpell": ("yes, here", "holds 0x80DB37 (`if (spellId == GetModalNextSpell())`), which Ascension writes to EB in a run"),
    "Spell_C::GetSpellRange": ("no", "Ascension's hook here (sub_1038B330) zeroes the minimum only under aura 312 (byte_10692CF1, its "
                                     "apply hook), never for a run; no Manastorm row carries aura 312. Reached through Spell_C_GetMinMaxRange"),
    "SpellRec::IsMeleeRange": ("no", "reads flag 1 only, which the change leaves"),
    "SpellParserReplaceText": ("no", "reads the maximum only (`m_rangeMax[0]`)"),
    "Script_SpellHasRange@Retail": ("no", "reads the range's values, never its flags; the change leaves the values"),
}


def enclosing(lines, i):
    for j in range(i, -1, -1):
        l = lines[j]
        if l and not l[0].isspace() and l[0] not in "/#}{" and "(" in l and not l.startswith(("if", "for", "while", "return")):
            m = FN.match(l)
            if m:
                off = "none (ours or inlined)"
                for k in range(j - 1, max(j - 8, -1), -1):
                    mm = re.search(r"(OFFSET|STATIC): (0x[0-9A-Fa-f]+)", lines[k])
                    if mm:
                        off = mm.group(2)
                        break
                    if "INLINED" in lines[k]:
                        off = "inlined"
                        break
                name = m.group(1)
                off = OFFSET_NOTE.get(name, off)
                if name == "Spell_C_GetMinMaxRange":
                    name += "/6" if "int32_t friendly" in l else "/5"
                return name, j + 1, off
    return "?", 0, ""


def scan():
    rows = collections.OrderedDict()
    for root, _, names in os.walk(SRC):
        for n in sorted(names):
            if not n.endswith(".cpp") or "DB" + os.sep + "Rec" in root:
                continue
            path = os.path.join(root, n)
            rel = os.path.relpath(path, os.path.join(REPO)).replace(os.sep, "/")
            lines = open(path, encoding="utf-8", errors="replace").read().split("\n")
            for i, l in enumerate(lines):
                if l.lstrip().startswith("//"):
                    continue
                for what, pat in PATTERNS:
                    if pat.search(l):
                        name, at, off = enclosing(lines, i)
                        if "Retail" + os.sep in path and name == "Script_SpellHasRange":
                            name += "@Retail"
                        key = (name, rel)
                        r = rows.setdefault(key, {"function": name, "offset": off, "defined_at": "%s:%d" % (rel, at), "reads": set(), "sites": []})
                        r["reads"].add(what)
                        r["sites"].append(str(i + 1))
    out = []
    for (name, rel), r in rows.items():
        if name in DIRECT:
            verdict, why = DIRECT[name]
        else:
            via = sorted(r["reads"])[0].replace("calls ", "")
            if any("RangeCheck" in x or "GetSpellRange" in x or "GetMinMaxRange" in x or "HasValidTarget" in x or "native" in x for x in r["reads"]):
                verdict, why = "through Spell_C_GetMinMaxRange", "its range comes from %s, which reads the flags in Spell_C_GetMinMaxRange" % via
            elif any("IsInMelee" in x for x in r["reads"]):
                verdict, why = "through IsInMelee / IsInMeleeRange", "asks %s, where the lift is" % via
            elif any("GetModalNextSpell" in x for x in r["reads"]):
                verdict, why = "no", "compares with the auto-ranged spell outside Spell_C_ClickSpell; Ascension changes only 0x80DB37"
            else:
                verdict, why = "through the readers above", via
        out.append({"function": r["function"], "offset": r["offset"], "defined_at": r["defined_at"], "lines": ",".join(r["sites"]),
                    "reads": "; ".join(sorted(r["reads"])), "lift_must_reach": verdict, "why": why})
    out.sort(key=lambda r: (0 if r["lift_must_reach"].startswith("yes") else 1 if r["lift_must_reach"].startswith("through") else 2,
                            r["defined_at"]))
    return out


COLS = ["function", "offset", "defined_at", "lines", "reads", "lift_must_reach", "why"]


def render(rows):
    return "\t".join(COLS) + "\n" + "".join("\t".join(r[c] for c in COLS) + "\n" for r in rows)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--mutate", action="store_true")
    a = ap.parse_args()
    rows = scan()
    c = collections.Counter(r["lift_must_reach"] for r in rows)
    print("functions %d: %s" % (len(rows), dict(c)))
    if not a.check:
        open(OUT, "w", encoding="utf-8", newline="\n").write(render(rows))
        return 0
    have = open(OUT, encoding="utf-8", newline="").read().replace("\r\n", "\n").split("\n")
    if a.mutate:
        have = [l for l in have if not l.startswith("CGUnit_C::IsInMeleeRange\t")]
        print("MUTATION: the IsInMeleeRange row dropped from the committed table")
    now = render(rows).split("\n")
    key = lambda l: tuple(l.split("\t")[:3])
    hk, nk = {key(l) for l in have if l}, {key(l) for l in now if l}
    faults = ["a reader the committed table lacks: %s" % " ".join(k) for k in sorted(nk - hk)] + \
             ["a committed row the source no longer has: %s" % " ".join(k) for k in sorted(hk - nk)]
    if not faults and have != now:
        faults.append("rows differ in their lines or verdicts: regenerate and review")
    for f in faults:
        print("FAULT " + f)
    print("the committed client_range_readers.tsv equals the source" if not faults else "faults %d" % len(faults))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
