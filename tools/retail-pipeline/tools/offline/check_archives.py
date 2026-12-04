"""Archive chain: each MPQ opens, each name's winner, what overrides what, listfile sanity, CLIENT_ASSETS.md against the disk."""
import collections
import os
import re

import common
import storm

SPECIAL = {"(listfile)", "(attributes)", "(signature)", "(patch_metadata)"}
REFORGED = re.compile(r"^patch-[a-z]\.mpq$", re.I)


def layer(path):
    base = os.path.basename(path)
    if os.path.basename(os.path.dirname(path)).lower() == "atherion":
        return "atherion"
    if REFORGED.match(base):
        return "reforged"
    return "stock"


def load_expected():
    """overrides_expected.txt: `winner<TAB>loser<TAB>why` for an override inside a layer that is meant."""
    path = os.path.join(common.HERE, "overrides_expected.txt")
    out = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if line and not line.startswith("#"):
                    a, b, why = line.split("\t", 2)
                    out[(a.lower(), b.lower())] = why
    return out


def run(result, shared):
    chain = shared.chain
    total_bytes = total_files = 0
    per = {}
    for path in chain.order:
        try:
            per[path] = common.entries_of(path)
        except OSError as e:
            result.fault("does not open: %s (%s)" % (path, e))
            continue
        total_bytes += os.path.getsize(path)
        total_files += len(per[path])
        rows = per[path]
        base = os.path.relpath(path, common.DATA)
        unnamed = [r[0] for r in rows if re.fullmatch(r"File\d{8}\.\w+", r[0])]
        if unnamed:
            result.fault("%s: %d files with no name in its listfile, such as %s" % (base, len(unnamed), unnamed[0]))
        slash = [r[0] for r in rows if "/" in r[0] or r[0].startswith(common.BSL) or r[0] != r[0].strip() or common.BSL * 2 in r[0]]
        if slash:
            result.fault("%s: %d names the client's hash would not find (forward slash, leading separator, doubled or padded), such as %r" % (base, len(slash), slash[0]))
        long_names = [r[0] for r in rows if len(r[0]) >= 260]
        if long_names:
            result.fault("%s: %d names past the client's 260 byte path, such as %s" % (base, len(long_names), long_names[0]))
        empty = [r[0] for r in rows if r[1] == 0 and r[0] not in SPECIAL and not r[3] & common.DELETE_MARKER]
        if empty:
            result.fault("%s: %d files of no bytes, such as %s" % (base, len(empty), empty[0]))
        past = [r[0] for r in rows if r[2] > os.path.getsize(path)]
        if past:
            result.fault("%s: %d files larger than the archive holding them, such as %s" % (base, len(past), past[0]))
    result.note("%d archives open, %d files, %.1f GB" % (len(per), total_files, total_bytes / 1e9))

    # Every name: who wins, who is hidden.
    holders = collections.defaultdict(list)
    for index, path in enumerate(chain.order):
        for row in per.get(path, ()):
            if row[0] not in SPECIAL:
                holders[row[0].lower().replace("/", common.BSL)].append((index, row[1]))
    pairs = collections.Counter()
    samples = {}
    same = differ = 0
    for key, row in holders.items():
        if len(row) < 2:
            continue
        winner = row[0]
        for loser in row[1:]:
            if winner[1] == loser[1]:
                same += 1
                continue
            differ += 1
            pair = (chain.order[winner[0]], chain.order[loser[0]])
            pairs[pair] += 1
            samples.setdefault(pair, key)
    result.note("%d distinct names; hidden copies: %d of the same size, %d of another size" % (len(holders), same, differ))
    rows = []
    expected = load_expected()
    used = set()
    for (win, lose), count in sorted(pairs.items(), key=lambda kv: -kv[1]):
        a, b = os.path.basename(win), os.path.basename(lose)
        rows.append("%-34s over %-34s %7d of another size, such as %s" % (a, b, count, samples[(win, lose)]))
        by_layers = (layer(win), layer(lose))
        if by_layers in (("atherion", "stock"), ("atherion", "reforged"), ("reforged", "stock"), ("stock", "stock")):
            continue  # the chain's purpose: retail's over Reforged's over stock's (PatchFiles.cpp, DEPLOY.md); 3.3.5's own patch order
        # A later pack of one family, tables2 over tables: how a stream replaces a pack the slots hold open. The name's order is the intent.
        if re.sub(r"\d*\.mpq$", "", a.lower()) == re.sub(r"\d*\.mpq$", "", b.lower()):
            continue
        used.add((a.lower(), b.lower()))
        if (a.lower(), b.lower()) in expected:
            continue
        result.fault("%s hides %d files of another size in %s, such as %s, and no line says it is meant" % (a, count, b, samples[(win, lose)]))
    on_disk = {os.path.basename(x).lower() for x in shared.chain.order}
    for pair in expected:
        # a pack the deploy has removed (ledger LR4) leaves no override to expect
        if pair not in used and all(n in on_disk for n in pair):
            result.fault("overrides_expected.txt: no such override any more: %s over %s" % pair)
    path = os.path.join(common.PIPELINE, "out", "offline", "overrides.txt")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(rows) + "\n")
    result.note("override pairs: %d, written to %s" % (len(rows), path))

    # CLIENT_ASSETS.md against the disk: file, size.
    assets = common.read_text(os.path.join(common.REPO, "docs", "deploy", "CLIENT_ASSETS.md"))
    listed = {}
    for name, size in re.findall(r"^\| `([^`]+)` \| ([\d,]+) \|", assets, re.M):
        listed[name.lower()] = int(size.replace(",", ""))
    unknown = re.findall(r"^\| `([^`]+)` \| [\d,]+ \| [^|]+ \| no rule", assets, re.M)
    on_disk = {}
    for sub in ("Data", "Data/enUS", "Data/Atherion"):
        folder = os.path.join(common.GAME, sub)
        for f in os.listdir(folder):
            if f.lower().endswith(".mpq"):
                on_disk[(sub + "/" + f).lower()] = os.path.getsize(os.path.join(folder, f))
    changed = sorted(k for k in on_disk if k in listed and listed[k] != on_disk[k])
    missing = sorted(k for k in on_disk if k not in listed)
    gone = sorted(k for k in listed if k.endswith(".mpq") and k not in on_disk)
    result.note("CLIENT_ASSETS.md: %d archives listed; on disk, %d of another size, %d not listed; listed and gone %d; rows with no rule %d" % (
        sum(k.endswith(".mpq") for k in listed), len(changed), len(missing), len(gone), len(unknown)))
    for k in missing:
        result.fault("CLIENT_ASSETS.md does not list %s: regenerate it, client_assets.py" % k)
    for k in gone:
        result.fault("CLIENT_ASSETS.md lists %s, not on disk: regenerate it, client_assets.py" % k)
    for k in unknown:
        result.fault("CLIENT_ASSETS.md has no rule for %s" % k)
    for k in changed:
        result.note("  size differs from the page, remade since: %s" % k)

    if shared.args.deep:
        bad = 0
        for path in chain.order:
            with storm.Archive(path) as a:
                for row in per.get(path, ()):
                    if row[0] in SPECIAL:
                        continue
                    data = a.read(row[0])
                    if data is None or len(data) != row[1]:
                        bad += 1
                        result.fault("%s: %s does not read whole" % (os.path.basename(path), row[0]))
        result.note("--deep: every byte read through StormLib, %d files failed" % bad)
    else:
        result.cannot("Without --deep, a file's bytes are read only where another check reads them; StormLib's reader is not the client's SFile2.")
