"""The retail download cache: Blizzard's files at the pinned build, unchanged, fetched once.

  python tools/retail_cdn.py fetch <FileDataID> ...      fetch (or confirm) files
  python tools/retail_cdn.py fetch --lenient <id> ...     DB2 tables: sections encrypted for an unpublished key
                                                          read as zeros (the game skips them too)
  python tools/retail_cdn.py keys                         -> out/retail_keys.md, what each unpublished key still locks
  python tools/retail_cdn.py walk <product>:<version> ... -- <id> ...
                                                          which older or PTR builds' manifests hold those files
                                                          (references/retail-re/builds.json names the builds)

Where: <ATHERION_RETAIL or <workspace>\\retail>\\<version>\\ — storage\\ (CascLib's own indexes and archive data)
and files\\<FileDataID> (each file as the CDN gives it after its content key check). The build is
pipeline/retail/build.ini; client\\out\\build\\x64-Release\\bin\\AtherionCdn.exe does the downloading
(client/Tools/Cdn). Nothing here is ever converted.
"""
import hashlib
import os
import subprocess
import sys
import tempfile
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT, WORKSPACE  # noqa: E402

BUILD_INI = os.path.join(ROOT, "retail", "build.ini")
DB2_IDS = os.path.join(ROOT, "retail", "db2.tsv")
WORK = os.environ.get("ATHERION_RETAIL", os.path.join(WORKSPACE, "retail"))
TOOL = os.environ.get("ATHERION_CDN_TOOL", os.path.join(os.path.dirname(ROOT), "client", "out", "build",
                                                        "x64-Release", "bin", "AtherionCdn.exe"))


# Blizzard publishes no encryption keys; wowdev/TACTKeys collects them once content is live. Pinned like every
# other input: a new key list is a deliberate change, and the files it unlocks are fetched again.
TACTKEYS_COMMIT = "e435c8b7af90e2d4d15e065eebbd7dc63957571b"
TACTKEYS_SHA256 = "ee17de6fe0f626c5868ad1c4c9b3e20ea438297d1cfcd1e237f37b2373e72250"
TACTKEYS_URL = "https://raw.githubusercontent.com/wowdev/TACTKeys/%s/WoW.txt" % TACTKEYS_COMMIT


class CdnError(Exception):
    pass


def build():
    values = {}
    with open(BUILD_INI, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip()
    return values


def db2_ids():
    ids = {}
    with open(DB2_IDS, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            name, fdid = line.rstrip("\n").split("\t")
            ids[name.lower()] = int(fdid)
    return ids


def root():
    return os.path.join(WORK, build()["version"])


def files_dir():
    return os.path.join(root(), "files")


def path(fdid):
    return os.path.join(files_dir(), str(fdid))


def partial_path(fdid):
    """A file with blocks under a key nobody has published, those blocks zeroed (DB2 tables only)."""
    return path(fdid) + ".partial"


def _keys(storage):
    """Write the pinned key list into the storage folder; its SHA-256 stamps every partial file."""
    target = os.path.join(storage, "keys.txt")
    stamp = target + ".pin"
    if not os.path.exists(target) or not os.path.exists(stamp) or open(stamp).read().strip() != TACTKEYS_SHA256:
        data = urllib.request.urlopen(TACTKEYS_URL, timeout=120).read()
        if hashlib.sha256(data).hexdigest() != TACTKEYS_SHA256:
            raise CdnError("TACTKeys WoW.txt does not match its pinned SHA-256")
        # CascLib stops reading at a line with a name but no value: keep complete lines only.
        lines = [l for l in data.decode("ascii").splitlines() if len(l.split()) == 2]
        with open(target + ".tmp", "w", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
        os.replace(target + ".tmp", target)
        with open(stamp, "w") as f:
            f.write(TACTKEYS_SHA256)
    return TACTKEYS_SHA256


def _partial_current(fdid):
    stamp = partial_path(fdid) + ".keys"
    return os.path.exists(stamp) and open(stamp).read().strip() == TACTKEYS_SHA256


def fetch(fdids, lenient=False):
    """Make every FileDataID present in the cache. Returns {fdid: reason} for those the CDN could not give."""
    wanted = [f for f in dict.fromkeys(int(x) for x in fdids)
              if not os.path.exists(path(f)) and not (lenient and _partial_current(f))]
    if not wanted:
        return {}
    if os.environ.get("ATHERION_LOCAL_CASC"):
        return _fetch_local(wanted, lenient)
    if not lenient:
        # Exactly each file's bytes by HTTP range, in parallel (retail_tact); CascLib takes only what that cannot give.
        import retail_tact
        wanted = sorted(retail_tact.fetch(wanted))
        if not wanted:
            return {}
    if not os.path.exists(TOOL):
        raise CdnError("%s is missing: build the AtherionCdn target (AGENTS.md, Build and test)" % TOOL)
    storage = os.path.join(root(), "storage")
    os.makedirs(storage, exist_ok=True)
    os.makedirs(files_dir(), exist_ok=True)
    # The tool reads the pinned build from the storage folder; keep it identical to the repository's.
    with open(BUILD_INI, "rb") as src:
        pinned = src.read()
    target = os.path.join(storage, "build.ini")
    if not os.path.exists(target) or open(target, "rb").read() != pinned:
        with open(target, "wb") as dst:
            dst.write(pinned)
    keys = _keys(storage)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as listing:
        listing.write("\n".join(str(f) for f in wanted))
    try:
        args = [TOOL, "fetch", storage, files_dir(), listing.name] + (["--lenient"] if lenient else [])
        result = subprocess.run(args, capture_output=True, text=True)
    finally:
        os.unlink(listing.name)
    failures = {}
    for line in result.stdout.splitlines():
        if line.startswith("FAIL "):
            _, fdid, reason = line.split(" ", 2)
            failures[int(fdid)] = reason
        elif line.startswith("PARTIAL "):
            with open(partial_path(int(line.split()[1])) + ".keys", "w") as stamp:
                stamp.write(keys)
    if result.returncode not in (0, 1):
        raise CdnError("AtherionCdn failed: %s%s" % (result.stdout, result.stderr))
    return failures


_local = None


def _fetch_local(wanted, lenient=False):
    """Bronzebeard: every file from the installed client's own CASC (forever_casc.Local), content key checked;
    ATHERION_LOCAL_CASC names the product ("wow" retail, "wowf" Forever). No CDN, no key-locked partials."""
    global _local
    import forever_casc
    if _local is None:
        forever_casc.PRODUCT = os.environ["ATHERION_LOCAL_CASC"]
        _local = forever_casc.Local()
        if _local.version != build()["version"]:
            raise CdnError("local %s install is %s, build.ini pins %s" % (forever_casc.PRODUCT, _local.version,
                                                                         build()["version"]))
    import retail_tact
    os.makedirs(files_dir(), exist_ok=True)
    failures = {}
    for fdid in wanted:
        target = path(fdid)
        try:
            data = _local.read(fdid)
        except retail_tact.Undecodable:
            # Encrypted blocks: published keys decrypt, the rest come zeroed (as the game skips them), as a partial.
            try:
                ck = _local.ckeys([fdid])[fdid]
                raw = _local.raw(_local.ekeys([ck])[ck])
                data, missing = retail_tact.blte_lenient(raw, _local_keys())
            except Exception as e:  # noqa: BLE001
                failures[fdid] = str(e)
                continue
            if missing:
                if not lenient:
                    failures[fdid] = "encrypted under unpublished key(s) %s" % ",".join(sorted(missing))
                    continue
                target = partial_path(fdid)
                with open(target + ".keys", "w") as stamp:
                    stamp.write(TACTKEYS_SHA256)
        except Exception as e:  # noqa: BLE001 - reported per file, as the CDN path does
            failures[fdid] = str(e)
            continue
        with open(target + ".tmp", "wb") as f:
            f.write(data)
        os.replace(target + ".tmp", target)
    return failures


def local_build():
    """The installed client's CASC (forever_casc.Local) for ATHERION_LOCAL_CASC's product, opened once."""
    global _local
    import forever_casc
    if _local is None:
        forever_casc.PRODUCT = os.environ["ATHERION_LOCAL_CASC"]
        _local = forever_casc.Local()
    return _local


def build_ckeys(fdids):
    """{fdid: content key} of the pinned build's files among `fdids`: from the local install or the CDN's root."""
    if os.environ.get("ATHERION_LOCAL_CASC"):
        return local_build().ckeys(list(fdids))
    import retail_tact
    return retail_tact.Build().ckeys(fdids)


_tact_keys = None


def _local_keys():
    global _tact_keys
    if _tact_keys is None:
        storage = os.path.join(root(), "storage")
        os.makedirs(storage, exist_ok=True)
        _keys(storage)
        _tact_keys = {}
        with open(os.path.join(storage, "keys.txt"), encoding="ascii") as f:
            for line in f:
                name, key = line.split()
                _tact_keys[name.upper()] = bytes.fromhex(key)
    return _tact_keys


def use_build(version, build_config, cdn_config):
    """Point this process at another build: its own folder beside the pinned one, nothing shared with it."""
    import retail_tact
    global root, build
    root = lambda: os.path.join(WORK, version)                       # noqa: E731
    build = lambda: {"build": build_config, "cdn": cdn_config, "version": version}  # noqa: E731
    retail_tact.build_ini = lambda: {"build": build_config, "cdn": cdn_config}


def locked_quiet():
    """The key names of locked(), no report."""
    import retail_db2
    with open(os.path.join(root(), "storage", "keys.txt")) as f:
        keys = {line.split()[0].upper() for line in f if len(line.split()) == 2}
    out = set()
    for fdid in db2_ids().values():
        p = partial_path(fdid)
        if os.path.exists(p):
            with open(p, "rb") as f:
                data = f.read()
            for i in range(retail_db2.HEADER.unpack_from(data, 0)[-1]):
                section = retail_db2.SECTION.unpack_from(data, retail_db2.HEADER.size + i * retail_db2.SECTION.size)
                if section[0] and section[2] and "%016X" % section[0] not in keys:
                    out.add("%016X" % section[0])
    return out


def locked():
    """{key name: {table: records}} of every section of the pinned build's tables under a key the pinned list lacks,
    read from each table's section headers, and the keys in force. Written to out/retail_keys.md."""
    import retail_db2
    from paths import OUT
    with open(os.path.join(root(), "storage", "keys.txt")) as f:
        keys = {line.split()[0].upper() for line in f if len(line.split()) == 2}
    held, names = {}, {}
    published = 0
    for name, fdid in db2_ids().items():
        p = partial_path(fdid)
        if not os.path.exists(p):
            continue
        with open(p, "rb") as f:
            data = f.read()
        header = retail_db2.HEADER.unpack_from(data, 0)
        for i in range(header[-1]):
            section = retail_db2.SECTION.unpack_from(data, retail_db2.HEADER.size + i * retail_db2.SECTION.size)
            if not section[0]:
                continue
            key = "%016X" % section[0]
            if key in keys:
                published += section[2]
            elif section[2]:
                held.setdefault(key, {})
                held[key][name] = held[key].get(name, 0) + section[2]
                names[name] = names.get(name, 0) + section[2]
    lines = ["# Sections under unpublished keys", "",
             "Written by `pipeline/tools/retail_cdn.py keys` at %s, wowdev/TACTKeys %s: %d keys. Records under a published key, read: %d." % (
                 build()["version"], TACTKEYS_COMMIT[:8], len(keys), published), "",
             "| Key | Records | Tables |", "|---|---:|---|"]
    for key, tables in sorted(held.items(), key=lambda kv: -sum(kv[1].values())):
        lines.append("| %s | %d | %s |" % (key, sum(tables.values()), ", ".join(
            "%s %d" % t for t in sorted(tables.items(), key=lambda t: -t[1]))))
    lines += ["", "| Table | Records locked |", "|---|---:|"]
    lines += ["| %s | %d |" % t for t in sorted(names.items(), key=lambda t: -t[1])]
    with open(os.path.join(OUT, "retail_keys.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines[:30]))
    return held


def walk(names, fdids):
    """{version: [fdid held]}, each build's manifests read once and kept in its own folder."""
    import json
    import retail_tact
    with open(os.path.join(WORKSPACE, "Eclipse-DEV-latest", "references", "retail-re", "builds.json"), encoding="utf-8") as f:
        builds = json.load(f)
    out = {}
    for name in names:
        product, _, version = name.partition(":")
        row = next(r for r in builds[product] if r["version"] == version)
        use_build(version, row["build_config"], row["cdn_config"])
        try:
            out[version] = sorted(retail_tact.Build().ckeys(fdids))
        except IOError as e:
            out[version] = "unreadable: %s" % e
        print(version, out[version], flush=True)
    return out


def read(fdid, lenient=False):
    """The bytes of one file, fetched first when it is not in the cache yet."""
    failures = fetch([fdid], lenient)
    if fdid in failures:
        raise CdnError("FileDataID %d: %s" % (fdid, failures[fdid]))
    with open(path(fdid) if os.path.exists(path(fdid)) else partial_path(fdid), "rb") as f:
        return f.read()


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["fetch"]:
        lenient = "--lenient" in args
        ids = [a for a in args[1:] if a != "--lenient"]
        failed = fetch(ids, lenient)
        for fdid, reason in failed.items():
            print("FAIL", fdid, reason)
        print("%d requested, %d failed" % (len(ids), len(failed)))
        sys.exit(1 if failed else 0)
    if args[:1] == ["keys"]:
        locked()
    elif args[:1] == ["walk"]:
        split = args.index("--")
        walk(args[1:split], [int(a) for a in args[split + 1:]])
    else:
        print(__doc__)
