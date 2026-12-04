"""Retail's own interface code for the glue screens (login, character selection and creation), as retail ships it.

  python tools/retail_glue.py list              the addons the glue loads and their files
  python tools/retail_glue.py pack <archive>    fetch them and pack them at their own paths

Retail's glue screens are its Blizzard_* addons whose table of contents allows them in the glue (## AllowLoad: Glue
or Both), with every addon they depend on (## Dependencies, ## RequiredDep, ## Dep), followed to the end -- read from
the tables of contents themselves, fetched from the CDN. Each addon's folder is taken whole (every file the listfile
names under it): its code names files by path (a table of contents' lines, <Include file=>, <Script file=>), so the
files are packed at those paths, Interface\\AddOns\\<addon>\\..., Blizzard's bytes unchanged.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402

ADDONS = "interface/addons/"


def listfile():
    """Every interface file of the listfile: path (lower case, '/') -> FileDataID."""
    path = os.path.join(os.path.dirname(retail_cdn.root()), "community-listfile.csv")
    out = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            fdid, _, name = line.rstrip("\r\n").partition(";")
            if name.startswith(ADDONS) and fdid.isdigit():
                out[name] = int(fdid)
    return out


def loose_files(chosen):
    """The interface files outside the addon folders that the addons' code names by path ("Interface\\Glues\\...",
    "Interface/Common/..."): path in the archive -> FileDataID. A name without an extension is a texture (.blp).
    Retail's file is taken wherever retail has one, the game's own path too: Atherion's archives are read first."""
    path = os.path.join(os.path.dirname(retail_cdn.root()), "community-listfile.csv")
    interface = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            fdid, _, name = line.rstrip("\r\n").partition(";")
            if name.startswith("interface/") and not name.startswith(ADDONS) and fdid.isdigit():
                interface[name] = int(fdid)
    named = set()
    for name, fdid in chosen.items():
        if not name.endswith((".lua", ".xml")) or not os.path.exists(retail_cdn.path(fdid)):
            continue
        with open(retail_cdn.path(fdid), "rb") as f:
            text = f.read().decode("utf-8", errors="replace")
        for found in re.findall(r"(?i)interface[\\/]+[A-Za-z0-9_\-\\/ .!]+", text):
            named.add(re.sub(r"[\\/]+", "/", found.strip()).lower().rstrip("."))
    out = {}
    for name in sorted(named):
        for candidate in (name, name + ".blp"):
            if candidate in interface:
                out[candidate.replace("/", "\\")] = interface[candidate]
                break
    return out


CLIENT = os.environ.get("ATHERION_GAME", r"E:\WOW FRESH AZEROTH CORE SERVER\Azeroth Core Client")


# retail's own interface archives, which these tools rebuild: what they hold is not the client's own
OWN_ARCHIVES = {"retail-glue.mpq", "retail-game.mpq"}


def client_has(names):
    """The names any archive of the client (its Data folder and below, retail's own interface archives excepted)
    holds."""
    import ctypes
    import storm
    found = set()
    for base, _, files in os.walk(os.path.join(CLIENT, "Data")):
        for f in files:
            if not f.lower().endswith(".mpq") or f.lower() in OWN_ARCHIVES:
                continue
            handle = storm.HANDLE()
            if not storm.SFileOpenArchive(os.path.join(base, f).encode("mbcs"), 0, storm.STREAM_FLAG_READ_ONLY,
                                          ctypes.byref(handle)):
                continue
            try:
                for name in names:
                    if name not in found and storm.SFileHasFile(handle, name.encode("latin-1")):
                        found.add(name)
            finally:
                storm.SFileCloseArchive(handle)
    return found


def tocs(files, environment="glue"):
    """addon -> its tables of contents' directives (every flavour's toc of the addon, merged)."""
    names = [n for n in files if n.endswith(".toc") and n.count("/") == 3]
    failed = retail_cdn.fetch(files[n] for n in names)
    out = {}
    for name in names:
        if files[name] in failed:
            continue
        addon = name.split("/")[2]
        toc = os.path.basename(name)[:-4]
        # A flavour's own toc (_Classic, _Vanilla, _Mists ...) is not the mainline one; the plain or _Mainline toc is.
        flavour = toc[len(addon):].lstrip("_").lower()
        if flavour not in ("", "mainline"):
            continue
        with open(retail_cdn.path(files[name]), "rb") as f:
            text = f.read().decode("utf-8", errors="replace")
        directives = out.setdefault(addon, {})
        for line in text.splitlines():
            m = re.match(r"\s*##\s*([A-Za-z-]+)\s*:\s*(.*)", line)
            if not m:
                continue
            key, value = m.group(1).lower(), m.group(2).strip()
            if key in DEP_KEYS:
                # "## Dep:" repeats, each entry with conditions of its own (glue_addons reads them)
                directives[key] = directives[key] + ", " + value if directives.get(key) else value
                continue
            # "## AllowLoad: both [AllowLoadGameType mainline]": a directive only where its conditions allow
            conditions = re.findall(r"\[([^\]]*)\]", value)
            if all(allowed(c, environment) for c in conditions):
                directives[key] = re.sub(r"\[[^\]]*\]", "", value).strip()
    return out


DEP_KEYS = ("dependencies", "requireddep", "requireddeps", "dep")


def allowed(condition, environment="glue"):
    """Whether a TOC condition lets a line load in this client's glue (or game): mainline, any locale, every
    environment."""
    words = condition.replace(",", " ").lower().split()
    if not words:
        return True
    key, values = words[0], words[1:]
    if key == "allowload":
        return environment in values or "both" in values
    # mainline's client is both its flavour (mainline) and its game mode (standard)
    if key == "allowloadgametype":
        return "mainline" in values or "standard" in values
    if key == "excludeloadgametype":
        return "mainline" not in values and "standard" not in values
    return True


def glue_addons(directives, roots=None, environment="glue"):
    """The addons the glue may load (or, with `roots`, those addons in `environment`), with every dependency."""
    if roots is None:
        wanted = [a for a, d in directives.items() if d.get("allowload", "").lower() in ("glue", "both")]
        # Blizzard's generated API documentation: the client builds retail's Enum and Constants from it.
        wanted.append("blizzard_apidocumentationgenerated")
    else:
        wanted = list(roots)
    seen = set()
    while wanted:
        addon = wanted.pop()
        if addon in seen:
            continue
        seen.add(addon)
        d = directives.get(addon, {})
        for key in DEP_KEYS:
            # entries split at commas outside brackets ("Blizzard_X [AllowLoadGameType cata, mists]" is one entry)
            for dep in re.split(r",(?![^\[]*\])", d.get(key, "")):
                # "Blizzard_X [AllowLoad game] [AllowLoadGameType classic]": a dependency only where every condition
                # allows -- here, mainline's glue.
                m = re.match(r"\s*([^\s\[]+)", dep)
                if not m or not m.group(1):
                    continue
                if not all(allowed(c, environment) for c in re.findall(r"\[([^\]]*)\]", dep)):
                    continue
                dep = m.group(1).lower()
                if dep not in seen:
                    wanted.append(dep)
    return sorted(seen)


def in_build(files):
    """Only the files the pinned build has: the community listfile names every file any build ever had."""
    import retail_tact
    present = retail_tact.Build().ckeys(files.values())
    return {n: f for n, f in files.items() if f in present}


def closure():
    files = in_build(listfile())
    directives = tocs(files)
    addons = glue_addons(directives)
    chosen = {n: f for n, f in files.items() if n.split("/")[2] in addons}
    return addons, chosen


def main():
    args = sys.argv[1:]
    if not args or args[0] not in ("list", "pack") or (args[0] == "pack" and len(args) != 2):
        print(__doc__)
        return
    addons, chosen = closure()
    failed = retail_cdn.fetch(chosen.values())
    loose = loose_files(chosen)
    failed.update(retail_cdn.fetch(loose.values(), lenient=True))
    print("loose interface files named by the code: %d" % len(loose))
    size = sum(os.path.getsize(retail_cdn.path(f)) for f in chosen.values() if os.path.exists(retail_cdn.path(f)))
    print("glue addons: %d, files: %d, %.1f MiB" % (len(addons), len(chosen), size / 1048576.0))
    print(" ".join(addons))
    for fdid, reason in failed.items():
        print("  FAIL", fdid, reason)
    if args[0] == "pack":
        import storm
        out = []
        for name, fdid in sorted(chosen.items()):
            if os.path.exists(retail_cdn.path(fdid)):
                with open(retail_cdn.path(fdid), "rb") as f:
                    out.append((name.replace("/", "\\"), f.read()))
        for name, fdid in sorted(loose.items()):
            if os.path.exists(retail_cdn.path(fdid)):
                with open(retail_cdn.path(fdid), "rb") as f:
                    out.append((name, f.read()))
        # retail's enumerations its documentation lacks, run after the documented ones (GlueAddOns.cpp)
        import retail_enums
        enums, summary = retail_enums.build()
        out.append(("Interface\\Atherion\\Enums.lua", enums.encode("utf-8")))
        print("enums:", summary)
        # retail's console variables and their defaults, registered where the client lacks them (InterfaceApi.cpp)
        cvars, count = retail_enums.cvars()
        out.append(("Interface\\Atherion\\CVars.txt", cvars.encode("utf-8")))
        print("cvars:", count)
        storm.write_archive(args[1], out)
        print("packed %d files into %s" % (len(out), args[1]))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
