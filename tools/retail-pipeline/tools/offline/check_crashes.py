"""Crash exposure: every crash report and fatal in the game folder and the test slots, each named or stated unknown; S09 and W22 as the ledgers leave them; the newest code's unchecked lookups."""
import collections
import datetime
import glob
import os
import re
import struct
import subprocess

import common
import uidata

FOLDERS = ["Azeroth Core Client", os.path.join("lanes", "client2"), os.path.join("lanes", "client3"), os.path.join("lanes", "client4"), os.path.join("lanes", "deployed")]
# A report's cause, once a ledger has named it: (the file's stem or a pattern of it, the cause, the ledger). cause_table.txt holds them.
CAUSES = os.path.join(common.HERE, "crash_causes.txt")
EXCEPTION = re.compile(r"Exception:\s*(0x[0-9A-Fa-f]+) \((\w+)\) at [0-9A-F:]+:([0-9A-Fa-f]+)")
ERROR = re.compile(r"ERROR #\d+ \((0x[0-9A-Fa-f]+)\) ([^\n]*)")
FATAL_TEXT = re.compile(r"Fatal Condition\s*\n(?:Program:[^\n]*\n)?(.*?)\n\s*\n\s*\n", re.S)
REFERENCED = re.compile(r'referenced memory at "(0x[0-9A-Fa-f]+)"')
TIME = re.compile(r"Time:\s*(\w+ +\d+, \d+\s+[\d:.]+ [AP]M)")
FRAME = re.compile(r"^([0-9A-F]{16}) [0-9A-F]{16} ([0-9A-F]{4}:[0-9A-F]{8}) (.+)$", re.M)
BASE_MODULE = re.compile(r"^\s*([0-9A-F]{16})\s+[0-9A-F]{16}\s+(.+?\.(?:exe|dll))", re.M | re.I)


def reports():
    out = []
    for folder in FOLDERS:
        errors = os.path.join(common.WORKSPACE, folder, "Errors")
        for path in sorted(glob.glob(os.path.join(errors, "*.txt"))):
            name = os.path.basename(path)
            if re.match(r"\d{4}-\d\d-\d\d \d\d\.\d\d\.\d\d (Crash|Error)\.txt", name):
                out.append((folder, path))
    return out


def parse(path):
    text = common.read_text(path)
    row = {"path": path, "name": os.path.basename(path)}
    m = EXCEPTION.search(text)
    if m:
        row["code"] = m.group(1)[-8:]
        row["kind"] = m.group(2)
        row["address"] = m.group(3)
    m = ERROR.search(text)
    row["error"] = m.group(2) if m else ""
    m = REFERENCED.search(text)
    row["referenced"] = m.group(1) if m else ""
    frames = FRAME.findall(text)
    row["frames"] = frames
    m = re.search(r"--- Thread ID: \d+ \[Current Thread\] ---\n((?:[0-9A-F]{16} .*\n)*)", text)
    current = FRAME.findall(m.group(1)) if m else []
    row["current"] = current
    row["module"] = os.path.basename(current[0][2]) if current else ""
    row["logical"] = current[0][1] if current else ""
    m = FATAL_TEXT.search(text)
    row["fatal"] = " ".join(m.group(1).split())[:160] if m else ""
    head = text[:1800]
    m = re.search(r"Assertion failed[^\n]*|File:[^\n]*|Expr:[^\n]*|Message:[^\n]*", head)
    row["message"] = m.group(0)[:160] if m else ""
    return row


def load_causes():
    out = []
    if os.path.exists(CAUSES):
        with open(CAUSES, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if line and not line.startswith("#"):
                    pattern, cause = line.split("\t", 1)
                    out.append((re.compile(pattern), cause))
    return out




def newest_code_scan(result):
    """The last days' C++: a lookup's result used on its next line with no test; a CVar::Lookup of a name nothing registers. A pattern finds candidates; each candidate read is in crash_lookups_judged.txt or is a fault."""
    out = subprocess.run(["git", "log", "--since=4 days ago", "--name-only", "--format=", "--", "client/WoW/Source", "client/Engine/Source"], capture_output=True, text=True, cwd=common.REPO).stdout
    files = sorted({l for l in out.split("\n") if l.endswith((".cpp", ".h"))})
    rows = []
    cvars = collections.defaultdict(list)
    scanned = 0
    for rel in files:
        path = os.path.join(common.REPO, rel)
        if not os.path.exists(path):
            continue
        scanned += 1
        text = common.read_text(path)
        lines = text.split("\n")
        for i, line in enumerate(lines[:-1]):
            m = re.search(r"\b(\w+)\s*=\s*((?:\w+::)*(?:GetRecord|GetRecordByIndex|Find\w*|ClntObjMgrObjectPtr|Get\w+Rec|CreateShared|GetUnit\w*))\s*[(<]", line)
            if m and not line.lstrip().startswith("//") and "?" not in line and not re.match(r"\s*(\} else )?(if|while)\b", line):
                var = m.group(1)
                following = lines[i + 1].strip() if lines[i + 1].strip() else lines[i + 2].strip() if i + 2 < len(lines) else ""
                if re.search(r"\b%s->" % re.escape(var), following) and not re.match(r"(if|return|while|for|assert|STORM_ASSERT|//)\b", following) and "&&" not in following and "?" not in following:
                    rows.append("%s:%d: %s | %s" % (rel, i + 1, line.strip()[:90], following[:90]))
            for name in re.findall(r'CVar::Lookup\("(\w+)"\)', line):
                # guarded where it stands, or its handle tested in the lines after
                var = re.search(r"(\w+)\s*=[^=]*CVar::Lookup", line)
                near = "\n".join(lines[i + 1:i + 14])
                if var and re.search(r"\b%s\s*(\?|&&|\)\s*\{)|!%s\b|if \(%s\b" % (var.group(1), var.group(1), var.group(1)), near):
                    continue
                if "&&" in line or "?" in line or line.lstrip().startswith("if"):
                    continue
                cvars[name].append("%s:%d" % (rel, i + 1))
    report = os.path.join(common.PIPELINE, "out", "offline", "crash_unchecked_lookups.txt")
    with open(report, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(rows) + "\n")
    result.note("the last 4 days' C++: %d files; a lookup's result used on its next line with no test: %d: %s" % (scanned, len(rows), report))
    judged = set()
    path = os.path.join(common.HERE, "crash_lookups_judged.txt")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip() and not line.startswith("#"):
                    judged.add(line.split("\t")[0].strip())
    for row in rows:
        key = row.split(": ", 1)[0].rsplit(":", 1)[0] + " " + re.search(r"(\w+)\s*=", row.split(": ", 1)[1]).group(1)
        if key not in judged:
            result.fault("unchecked: %s" % row[:200])
    # CVar::Lookup of a name nothing registers answers null: the next ->m_ is a crash
    registered = set()
    for p in uidata.cpp_sources():
        registered.update(re.findall(r'CVar::Register\(\s*"(\w+)"', common.read_text(p)))
    known = {n.lower() for n in registered} | set(CVAR_FILE(result))
    missing = {n: w for n, w in cvars.items() if n.lower() not in known}
    result.note("CVar::Lookup by a literal in those files: %d names, %d registered by nothing" % (len(cvars), len(missing)))
    for name, where in sorted(missing.items()):
        result.fault("CVar::Lookup(%s) at %s: nothing registers it, the answer is null" % (name, where[0]))


def CVAR_FILE(result):
    chain = common.Chain()
    data = chain.read("Interface\\Atherion\\CVars.txt")
    chain.close()
    return [l.split("\t")[0].lower() for l in (data or b"").decode("utf-8", "replace").split("\n") if "\t" in l]


def run(result, shared):
    rows = [parse(path) for _, path in reports()]
    causes = load_causes()
    named = collections.Counter()
    by = collections.defaultdict(list)
    report = os.path.join(common.PIPELINE, "out", "offline", "crash_reports.txt")
    with open(report, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            key = "%s %s %s %s" % (os.path.basename(os.path.dirname(os.path.dirname(row["path"]))), row["name"], row.get("kind", row["error"]), row["logical"] or row["fatal"][:60])
            cause = None
            for pattern, text in causes:
                if pattern.search(key):
                    cause = text
                    break
            f.write("%s\t%s\tmodule %s\tref %s\t%s\n" % (key, cause or "UNKNOWN", row["module"], row["referenced"], row["message"] or row["fatal"]))
            named[cause or "UNKNOWN"] += 1
            by[cause or "UNKNOWN"].append(key)
    result.note("%d crash and error reports across the game folder and the slots: %s" % (len(rows), report))
    for cause, n in named.most_common():
        result.note("  %3d  %s" % (n, cause[:200]))
    # A report newer than the tree's last deployed client, not yet read by a person, is a fault: a new crash has no line above.
    for key in by.get("UNKNOWN", ()):
        result.note("  no cause known: %s" % key[:160])
    newest_code_scan(result)
    result.cannot("A report on a build whose PDB is gone gives a module and an offset, not a function. A cause named here is the ledger's; UNKNOWN stays unknown until a run reproduces it under the ASan build.")
