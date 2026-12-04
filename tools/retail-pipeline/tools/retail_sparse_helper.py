"""F264: the wearable items with an appearance and no ItemSparse row, tested against a fork's hotfix `item_sparse` rows.

  python tools/retail_sparse_helper.py [<fork clone>]    -> out/retail_sparse_helper.md, work/retail_sparse_helper.json

HELPER: the rows are TrinityCore's old hotfix SQL (docs/verification/HELPER_INDEX.md, T2), not retail's table. What this names is a name to try,
never a retail fact: a row's build is its file's, 69497 at the newest against the pinned 12.1.5.
"""
import collections
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_db2  # noqa: E402
from paths import OUT, ROOT, WORK  # noqa: E402

FORK = os.path.join(__import__("paths").WORKSPACE, "downloads", "agatho-trinitycore")
INSERT = re.compile(r"INSERT\s+INTO\s+`item_sparse`\s*(\([^)]*\))?\s*VALUES", re.I)


def values(text, start):
    """the tuples of an INSERT from `start`, each a list of raw fields"""
    i, n = start, len(text)
    while i < n:
        while i < n and text[i] in " \r\n\t,":
            i += 1
        if i >= n or text[i] != "(":
            return
        i += 1
        field, fields, quoted = [], [], False
        while i < n:
            c = text[i]
            if quoted:
                if c == "\\":
                    field.append(text[i + 1])
                    i += 2
                    continue
                if c == "'":
                    if text[i + 1] == "'":
                        field.append("'")
                        i += 2
                        continue
                    quoted = False
                else:
                    field.append(c)
            elif c == "'":
                quoted = True
            elif c == ",":
                fields.append("".join(field).strip())
                field = []
            elif c == ")":
                fields.append("".join(field).strip())
                i += 1
                break
            else:
                field.append(c)
            i += 1
        yield fields


def rows(fork):
    found = {}
    columns = None

    for path in sorted(glob.glob(os.path.join(fork, "sql", "**", "*.sql"), recursive=True)):
        if "hotfix" not in path.replace("\\", "/"):
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        for m in INSERT.finditer(text):
            if m.group(1):
                columns = [c.strip(" `\r\n\t") for c in m.group(1).strip("()").split(",")]
            if not columns or "ID" not in columns or "Display" not in columns:
                continue
            at_id, at_name = columns.index("ID"), columns.index("Display")
            at_build = columns.index("VerifiedBuild") if "VerifiedBuild" in columns else -1
            for fields in values(text, m.end()):
                if len(fields) != len(columns):
                    continue
                found[int(fields[at_id])] = (fields[at_name], int(fields[at_build]) if at_build >= 0 else 0, os.path.basename(path))

    return found


def main():
    fork = sys.argv[1] if len(sys.argv) > 1 else FORK
    t = retail_db2.Tables()
    sparse = {r["ID"] for r in t["ItemSparse"]}
    ledger = set()

    with open(os.path.join(ROOT, "ledger", "items.tsv"), encoding="utf-8") as f:
        for line in f:
            m = re.match(r"retail:(\d+)\t", line)
            if m:
                ledger.add(int(m.group(1)))

    wearable = set()
    items = t["Item"]

    for r in t["ItemModifiedAppearance"]:
        item = items.get(r["ItemID"])
        if item and item["ClassID"] in (2, 4):
            wearable.add(r["ItemID"])

    unnamed = {i for i in wearable if i not in sparse and i not in ledger}
    fork_rows = rows(fork)
    named = sorted(i for i in unnamed if i in fork_rows and fork_rows[i][0])
    builds = collections.Counter(fork_rows[i][1] for i in named)
    lines = ["# Item names a fork's hotfix SQL holds (F264)", "",
             "Written by `pipeline/tools/retail_sparse_helper.py`. **HELPER**, TrinityCore's old hotfix rows, not retail's table.", "",
             "| What | Count |", "|---|---:|",
             "| wearable items with an appearance, of classes 2 and 4 | %d |" % len(wearable),
             "| of them no ItemSparse row and not on the realm | %d |" % len(unnamed),
             "| the fork's `item_sparse` ids | %d |" % len(fork_rows),
             "| of those, new to the realm's ledger | %d |" % sum(1 for i in fork_rows if i not in ledger),
             "| the unnamed ids the fork names | %d |" % len(named),
             "| left nameless | %d |" % (len(unnamed) - len(named)), "",
             "Builds of the rows named: %s." % ", ".join("%d: %d" % b for b in builds.most_common(8)), ""]

    with open(os.path.join(OUT, "retail_sparse_helper.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))

    os.makedirs(WORK, exist_ok=True)

    with open(os.path.join(WORK, "retail_sparse_helper.json"), "w", encoding="utf-8") as f:
        json.dump({str(i): fork_rows[i] for i in named}, f)

    print("\n".join(lines))


if __name__ == "__main__":
    main()
