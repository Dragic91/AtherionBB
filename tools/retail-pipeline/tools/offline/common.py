"""What the offline checks share: the archive chain as the client opens it, the C++ tables, the Lua compiler, a check's result."""
import collections
import ctypes
import fnmatch
import glob
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
PIPELINE = os.path.dirname(TOOLS)
REPO = os.path.dirname(PIPELINE)
sys.path.insert(0, TOOLS)
import paths  # noqa: E402
import storm  # noqa: E402

WORKSPACE = paths.WORKSPACE
GAME = paths.GAME
DATA = os.path.join(GAME, "Data")
WORK = os.path.join(PIPELINE, "work", "offline")
CLIENT = os.path.join(REPO, "client")
UI_SOURCE = os.path.join(WORKSPACE, "retail", "wow-ui-source", "Interface", "AddOns")
BSL = chr(92)
DELETE_MARKER = 0x02000000
os.makedirs(WORK, exist_ok=True)


class Result:
    """A check: faults fail the run; notes are counts as measured; `not_covered` says what it does not prove."""

    def __init__(self, name):
        self.name = name
        self.faults = []
        self.notes = []
        self.waived = []
        self.not_covered = []
        self.seconds = 0.0

    def fault(self, text):
        self.faults.append(str(text))

    def note(self, text):
        self.notes.append(str(text))

    def cannot(self, text):
        self.not_covered.append(str(text))


class Waivers:
    """pipeline/tools/offline/waivers.txt: `check<TAB>glob of the fault's text<TAB>why`. Each must still match something, or it is itself a fault:
    a waiver outlives its fault no longer than one run."""

    def __init__(self):
        self.rows = []
        path = os.path.join(HERE, "waivers.txt")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                for line in f:
                    line = line.rstrip("\n")
                    if line and not line.startswith("#"):
                        check, pattern, why = line.split("\t", 2)
                        self.rows.append([check, pattern, why, 0])

    def apply(self, result):
        kept = []
        for text in result.faults:
            for row in self.rows:
                if row[0] == result.name and fnmatch.fnmatchcase(text, row[1]):
                    row[3] += 1
                    result.waived.append("%s  [%s]" % (text, row[2]))
                    break
            else:
                kept.append(text)
        result.faults = kept
        for row in self.rows:
            if row[0] == result.name and not row[3]:
                result.faults.append("waiver no longer matches anything: %s" % row[1])


class Shared:
    """What the checks of one run share: the options, the archive chain, a cache."""

    def __init__(self, args):
        self.args = args
        self._chain = None
        self.cache = {}

    @property
    def chain(self):
        if self._chain is None:
            self._chain = Chain()
        return self._chain

    def close(self):
        if self._chain:
            self._chain.close()


def retail_interface_listfile():
    """Retail's community listfile: lower case paths with '/', of the texture-bearing folders only. id;path a line."""
    path = os.path.join(WORKSPACE, "retail", "community-listfile.csv")
    out = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            fdid, _, name = line.rstrip("\n").partition(";")
            name = name.lower()
            if name.startswith(("interface/", "fonts/")):
                out[name] = fdid
    return out


def run_tool(args, timeout=3600, cwd=None):
    """A tool of the tree, as its own process: exit status and text."""
    p = subprocess.run([sys.executable, "-I"] + args, cwd=cwd or REPO, capture_output=True, text=True, errors="replace", timeout=timeout)
    return p.returncode, p.stdout + p.stderr


# --- the archive chain --------------------------------------------------------------------------------------------------------------------


def chain_order(locale="enUS"):
    """Every archive by the priority Client.cpp's OpenArchives gives it, highest first. PatchFiles.cpp: Data\\Atherion\\*.MPQ descending by name,
    then patch-?.MPQ with patch-<locale>-?.MPQ descending, then patch.MPQ; each patch above the one after. retail-game.MPQ last, so above all. The
    base archives below them, in s_archives' order, each lower than the one before."""
    # ATHERION_EXTRA_ARCHIVES: packs not deployed yet, read as the client's same variable reads them (PatchFiles.cpp)
    extra = os.environ.get("ATHERION_EXTRA_ARCHIVES")
    atherion = sorted(glob.glob(os.path.join(DATA, "Atherion", "*.MPQ")) + (glob.glob(os.path.join(extra, "*.MPQ")) if extra else []), key=lambda p: p.upper(), reverse=True)
    patches = glob.glob(os.path.join(DATA, "patch-?.MPQ")) + glob.glob(os.path.join(DATA, locale, "patch-%s-?.MPQ" % locale))
    patches.sort(key=lambda p: p.upper(), reverse=True)
    last = [p for p in (os.path.join(DATA, "patch.MPQ"), os.path.join(DATA, locale, "patch-%s.MPQ" % locale)) if os.path.exists(p)]
    game = [p for p in atherion if os.path.basename(p).lower() == "retail-game.mpq"]
    atherion = [p for p in atherion if p not in game]
    base = []
    for name in ("alternate.MPQ", "interface.MPQ", "misc.MPQ", "model.MPQ", "texture.MPQ", "terrain.MPQ", "wmo.MPQ", "sound.MPQ", "fonts.MPQ", "dbc.MPQ", "speech.MPQ",
                 "expansionloc.MPQ", "lichkingloc.MPQ", "expansionspeech.MPQ", "lichkingspeech.MPQ", "expansion.MPQ", "lichking.MPQ", "common.MPQ", "common-2.MPQ",
                 locale + "/locale-" + locale + ".MPQ", locale + "/speech-" + locale + ".MPQ", locale + "/expansion-locale-" + locale + ".MPQ",
                 locale + "/lichking-locale-" + locale + ".MPQ", locale + "/expansion-speech-" + locale + ".MPQ", locale + "/lichking-speech-" + locale + ".MPQ",
                 "development.MPQ", "streaming.MPQ", "streamingloc.MPQ"):
        path = os.path.join(DATA, name.replace("/", os.sep))
        if os.path.exists(path):
            base.append(path)
    # Client.cpp's base loop goes through s_archives with basePriority falling from 63, so the first base archive is the highest of them.
    return game + atherion + patches + last + base


def entries_of(path):
    """(name, size, compressed size, flags) of each file of an archive, by StormLib's own walk. Kept in WORK per archive state."""
    st = os.stat(path)
    key = "%s.%d.%d" % (re.sub(r"\W", "_", os.path.basename(path)), st.st_size, int(st.st_mtime))
    cache = os.path.join(WORK, "entries", key + ".txt")
    rows = []
    if os.path.exists(cache):
        with open(cache, encoding="latin-1", newline="\n") as f:
            for line in f:
                name, size, comp, flags = line.rstrip("\n").split("\t")
                rows.append((name, int(size), int(comp), int(flags)))
        return rows
    # storm.py's SFILE_FIND_DATA holds 1024 bytes of name, enough for the name alone; this Windows build's MAX_PATH is 260, and the sizes stand past that.
    class FindData(ctypes.Structure):
        _fields_ = [("cFileName", ctypes.c_char * 260), ("szPlainName", ctypes.c_char_p), ("dwHashIndex", ctypes.c_ulong), ("dwBlockIndex", ctypes.c_ulong),
                    ("dwFileSize", ctypes.c_ulong), ("dwFileFlags", ctypes.c_ulong), ("dwCompSize", ctypes.c_ulong), ("dwFileTimeLo", ctypes.c_ulong),
                    ("dwFileTimeHi", ctypes.c_ulong), ("lcLocale", ctypes.c_ulong), ("pad", ctypes.c_char * 1024)]
    first = storm._storm.SFileFindFirstFile
    next_ = storm._storm.SFileFindNextFile
    close = storm._storm.SFileFindClose
    first.restype, first.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_char_p]
    next_.restype, next_.argtypes = ctypes.c_bool, [ctypes.c_void_p, ctypes.c_void_p]
    close.restype, close.argtypes = ctypes.c_bool, [ctypes.c_void_p]
    with storm.Archive(path) as a:
        data = FindData()
        find = first(a.handle, b"*", ctypes.byref(data), None)
        if find:
            try:
                while True:
                    rows.append((data.cFileName.decode("latin-1"), data.dwFileSize, data.dwCompSize, data.dwFileFlags))
                    if not next_(find, ctypes.byref(data)):
                        break
            finally:
                close(find)
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    with open(cache, "w", encoding="latin-1", newline="\n") as f:
        for row in rows:
            f.write("%s\t%d\t%d\t%d\n" % row)
    return rows


class Chain:
    """The chain's names, read once per archive state and kept in WORK; files read as the client would find them."""

    def __init__(self):
        self.order = chain_order()
        self.open = {}
        self._where = None

    def names(self, path):
        return [row[0] for row in entries_of(path)]

    def where(self):
        """lower case path -> index in order of the archive that wins. A delete marker (MPQ flag 0x2000000, SFileArchives.cpp 0x2000000: found, deleted) in the
        highest archive holding a name means no file: -1, and has() says so."""
        if self._where is None:
            self._where = {}
            for index, path in enumerate(self.order):
                for row in entries_of(path):
                    self._where.setdefault(row[0].lower().replace("/", BSL), -1 if row[3] & DELETE_MARKER else index)
        return self._where

    def has(self, name):
        return self.where().get(name.lower().replace("/", BSL), -1) >= 0

    def read(self, name):
        key = name.lower().replace("/", BSL)
        index = self.where().get(key, -1)
        if index < 0:
            return None
        path = self.order[index]
        if path not in self.open:
            self.open[path] = storm.Archive(path)
        return self.open[path].read(name.replace("/", BSL))

    def close(self):
        for a in self.open.values():
            a.close()
        self.open.clear()


# --- the Lua compiler ---------------------------------------------------------------------------------------------------------------------


def vcvars():
    where = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Microsoft Visual Studio", "Installer", "vswhere.exe")
    out = subprocess.run([where, "-latest", "-products", "*", "-property", "installationPath"], capture_output=True, text=True).stdout.strip().splitlines()[0]
    return os.path.join(out, "VC", "Auxiliary", "Build", "vcvars64.bat")


def luascan():
    """Builds luascan.exe from the client's own Lua sources when they or it changed. No engine, no GPU."""
    exe = os.path.join(WORK, "luascan.exe")
    src = os.path.join(CLIENT, "Engine", "Source", "lua-5.1", "src")
    mine = os.path.join(HERE, "lua", "luascan.cpp")
    sources = [os.path.join(src, f) for f in sorted(os.listdir(src)) if f.endswith(".c")]
    sources.append(os.path.join(CLIENT, "Engine", "Source", "Base", "ConvertUTF.cpp")) if os.path.exists(os.path.join(CLIENT, "Engine", "Source", "Base", "ConvertUTF.cpp")) else None
    newest = max(os.path.getmtime(p) for p in sources + [mine])
    if os.path.exists(exe) and os.path.getmtime(exe) >= newest:
        return exe
    folder = os.path.join(WORK, "luascan_obj")
    os.makedirs(folder, exist_ok=True)
    bat = os.path.join(folder, "build.bat")
    with open(bat, "w") as f:
        f.write('@call "%s" >nul\n@cl /nologo /TP /EHsc /std:c++17 /O1 /W0 /MP2 /I"%s" /I"%s" /I"%s" /Fe"%s" /Fo"%s\\\\" %s\n' % (
            vcvars(), os.path.join(HERE, "lua", "shim"), CLIENT, src, exe, folder, " ".join('"%s"' % s for s in sources + [mine])))
    p = subprocess.run(["cmd", "/c", bat], capture_output=True, text=True, errors="replace", cwd=folder)
    if p.returncode or not os.path.exists(exe):
        raise RuntimeError("luascan did not build:\n" + p.stdout[-3000:])
    return exe


# --- our C++: registered names ------------------------------------------------------------------------------------------------------------


def source_files(*folders, ext=(".cpp", ".inc", ".h", ".c")):
    for folder in folders:
        for root, _, names in os.walk(os.path.join(CLIENT, folder)):
            for name in names:
                if name.endswith(ext):
                    yield os.path.join(root, name)


def read_text(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        return f.read().replace("\r\n", "\n")
