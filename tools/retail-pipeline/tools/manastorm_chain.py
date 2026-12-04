"""The archive chains Manastorm's assets are read from, as each client opens them. Read-only: nothing here writes an archive or starts a client.

Three chains:
  coa      the official Ascension/CoA client, D:/COA TEST (release descension-names-20260924, revision 8). Ascension wins where the copies differ.
  repack   the CoA repack client, D:/CONQUEST OF AZEROTH REPACK/CoA Client, compared file by file against `coa`.
  ours     our game folder, Azeroth Core Client, in the order offline/common.py's chain_order() gives (Client.cpp's OpenArchives).

Ascension.exe's archive order, read statically (IDA, on a copy; SHA-256 e7c2a69cb86804eb):
  - sub_405AB0 (the PATCHARCHIVESPEC list, stock Wow.exe's code at the same address) lists "Data\\patch-*.MPQ" where stock 3.3.5 has
    "Data\\patch-?.MPQ" (the string at file offset 0x5E0F10, VA 0x9E2710, its only reference 0x405B7D); everything else in the list is stock:
    pass 0 "Data\\patch-*.MPQ" and "Data\\<locale>\\patch-<locale>-?.MPQ", sorted together by sub_47B800 with sub_401200 = -SStrCmpI
    (sub_76E780, case-insensitive), so descending by path; pass 1 "Data\\patch.MPQ", "Data\\<locale>\\patch-<locale>.MPQ", appended unsorted
    (the patch-4/3/2 specs need the third argument, 0 at the call in sub_405DD0).
  - sub_405DD0 opens that list from its last entry to its first at rising priorities from 127 (stock 63: the one changed byte, 0x405E2F),
    so the first entry (the highest name) is the highest archive; the base archives follow under it.
  - Ascension's .text differs from stock 3.3.5's in 107 bytes over 24 places, none of them in sub_405AB0's sort or loop.
  - Realm data archives (Data\\<path>\\listarchive: Data\\area-52\\patch-D.MPQ) open at 0x200+ only when SMSG_REALM_INFO names a data path
    (Extensions reconstruction, AscRealmData.cpp). CoA's server sends none (apps/coa-tests/extension_packets/harness.cpp:527, upstream
    029d5025e): area-52 is outside CoA's chain, read only to record how it differs.
"""
import glob
import hashlib
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "offline"))
import paths  # noqa: E402
import storm  # noqa: E402

COA = os.environ.get("MANASTORM_COA_CLIENT", r"D:\COA TEST")
REPACK = os.environ.get("MANASTORM_REPACK_CLIENT", r"D:\CONQUEST OF AZEROTH REPACK\CoA Client")
OURS = paths.GAME
WORK = os.path.join(paths.ROOT, "work", "manastorm")
BSL = "\\"
DELETE_MARKER = 0x02000000
os.makedirs(WORK, exist_ok=True)

BASE_ARCHIVES = ("alternate.MPQ", "interface.MPQ", "misc.MPQ", "model.MPQ", "texture.MPQ", "terrain.MPQ", "wmo.MPQ", "sound.MPQ", "fonts.MPQ", "dbc.MPQ",
                 "speech.MPQ", "expansionloc.MPQ", "lichkingloc.MPQ", "expansionspeech.MPQ", "lichkingspeech.MPQ", "expansion.MPQ", "lichking.MPQ",
                 "common.MPQ", "common-2.MPQ", "{L}/locale-{L}.MPQ", "{L}/speech-{L}.MPQ", "{L}/expansion-locale-{L}.MPQ", "{L}/lichking-locale-{L}.MPQ",
                 "{L}/expansion-speech-{L}.MPQ", "{L}/lichking-speech-{L}.MPQ", "development.MPQ", "streaming.MPQ", "streamingloc.MPQ")


def ascension_order(client, locale="enUS"):
    """Ascension.exe's order (see the module's text), highest first."""
    data = os.path.join(client, "Data")
    pass0 = [p for p in glob.glob(os.path.join(data, "*.*")) if re.fullmatch(r"patch-.+\.mpq", os.path.basename(p), re.I)]
    pass0 += [p for p in glob.glob(os.path.join(data, locale, "*.*")) if re.fullmatch(r"patch-%s-.\.mpq" % locale, os.path.basename(p), re.I)]
    rel = lambda p: os.path.relpath(p, client).upper()  # noqa: E731  (SStrCmpI over "Data\\..." paths)
    pass0.sort(key=rel, reverse=True)
    pass1 = [p for p in (os.path.join(data, "patch.MPQ"), os.path.join(data, locale, "patch-%s.MPQ" % locale)) if os.path.exists(p)]
    # sub_405DD0 opens from the list's end upward at rising priority: pass 1 (appended last) lowest, so the list as written is highest first
    base = [os.path.join(data, n.replace("{L}", locale).replace("/", os.sep)) for n in BASE_ARCHIVES]
    return pass0 + pass1 + [p for p in base if os.path.exists(p)]


def ours_order():
    import common  # offline/common.py: our client's order, Client.cpp's OpenArchives
    return common.chain_order()


def _key(path):
    st = os.stat(path)
    return hashlib.sha1(("%s|%d|%d" % (os.path.abspath(path).lower(), st.st_size, int(st.st_mtime))).encode()).hexdigest()[:16]


def entries(path):
    """(name, size, flags) of each file in an archive, kept in WORK per archive state."""
    cache = os.path.join(WORK, "entries2", _key(path) + ".tsv")
    if os.path.exists(cache):
        with open(cache, encoding="latin-1", newline="\n") as f:
            return [(a, int(b), int(c)) for a, b, c in (line.rstrip("\n").split("\t") for line in f)]
    rows = []
    ctypes = storm.ctypes

    # StormLib's SFILE_FIND_DATA as this Windows build lays it out: MAX_PATH (260) bytes of name, then the sizes (offline/common.py's
    # entries_of reads it the same way; storm.py's 1024-byte name is right for the name alone and puts the sizes in the wrong place)
    class FindData(ctypes.Structure):
        _fields_ = [("cFileName", ctypes.c_char * 260), ("szPlainName", ctypes.c_char_p), ("dwHashIndex", ctypes.c_ulong), ("dwBlockIndex", ctypes.c_ulong),
                    ("dwFileSize", ctypes.c_ulong), ("dwFileFlags", ctypes.c_ulong), ("dwCompSize", ctypes.c_ulong), ("dwFileTimeLo", ctypes.c_ulong),
                    ("dwFileTimeHi", ctypes.c_ulong), ("lcLocale", ctypes.c_ulong), ("pad", ctypes.c_char * 1024)]
    first, next_, close = storm._storm.SFileFindFirstFile, storm._storm.SFileFindNextFile, storm._storm.SFileFindClose
    first.restype, first.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_char_p]
    next_.restype, next_.argtypes = ctypes.c_bool, [ctypes.c_void_p, ctypes.c_void_p]
    close.restype, close.argtypes = ctypes.c_bool, [ctypes.c_void_p]
    with storm.Archive(path) as a:
        data = FindData()
        find = first(a.handle, b"*", ctypes.byref(data), None)
        if find:
            try:
                while True:
                    rows.append((data.cFileName.decode("latin-1"), data.dwFileSize, data.dwFileFlags))
                    if not next_(find, ctypes.byref(data)):
                        break
            finally:
                close(find)
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    with open(cache, "w", encoding="latin-1", newline="\n") as f:
        for r in rows:
            f.write("%s\t%d\t%d\n" % r)
    return rows


def norm(name):
    return name.replace("/", BSL).lower()


class Chain:
    """Files as a client finds them: the highest archive holding a name wins; a delete marker there means no file."""

    def __init__(self, name, order, root):
        self.name = name
        self.order = order
        self.root = root
        self._where = None
        self._base = None
        self.open = {}

    def rel(self, path):
        return os.path.relpath(path, self.root).replace(os.sep, "/")

    def where(self):
        if self._where is None:
            self._where = {}
            for i, p in enumerate(self.order):
                for n, size, flags in entries(p):
                    self._where.setdefault(norm(n), (-1 if flags & DELETE_MARKER else i, n, size))
        return self._where

    def by_basename(self):
        """lower basename -> [lower full name]: to find a file by its name alone (item models, whose folder the record does not say)."""
        if self._base is None:
            self._base = {}
            for k in self.where():
                self._base.setdefault(k.rsplit(BSL, 1)[-1], []).append(k)
        return self._base

    def find(self, name):
        """(archive path, stored name, size) of the file the client reads, or None."""
        hit = self.where().get(norm(name))
        if not hit or hit[0] < 0:
            return None
        return self.order[hit[0]], hit[1], hit[2]

    def holders(self, name):
        """Every archive holding the name, highest first (to record what a higher archive shadows)."""
        if getattr(self, "_per", None) is None:
            self._per = [{norm(n): flags for n, size, flags in entries(p)} for p in self.order]
        key = norm(name)
        return [(p, per[key] & DELETE_MARKER != 0) for p, per in zip(self.order, self._per) if key in per]

    def read(self, name):
        hit = self.find(name)
        if not hit:
            return None
        path = hit[0]
        if path not in self.open:
            self.open[path] = storm.Archive(path, listfile=False)
        return self.open[path].read(hit[1])

    def read_from(self, archive, name):
        if archive not in self.open:
            self.open[archive] = storm.Archive(archive, listfile=False)
        return self.open[archive].read(name)

    def close(self):
        for a in self.open.values():
            a.close()
        self.open.clear()


_chains = {}


def chain(name):
    if name not in _chains:
        if name == "coa":
            _chains[name] = Chain(name, ascension_order(COA), COA)
        elif name == "repack":
            _chains[name] = Chain(name, ascension_order(REPACK), REPACK)
        elif name == "area52":
            _chains[name] = Chain(name, [os.path.join(COA, "Data", "area-52", "patch-D.MPQ")] + ascension_order(COA), COA)
        elif name == "ours":
            _chains[name] = Chain(name, ours_order(), OURS)
        else:
            raise KeyError(name)
    return _chains[name]


def sha(data):
    return hashlib.sha256(data).hexdigest()


# --- WDBC -------------------------------------------------------------------------------------------------------------------------------


class Dbc:
    def __init__(self, data, name=""):
        if not data or data[:4] != b"WDBC":
            raise ValueError("%s: not a WDBC file" % name)
        self.name = name
        self.count, self.fields, self.record_size, self.string_size = struct.unpack_from("<4I", data, 4)
        self.data = data
        self.start = 20
        self.strings_at = 20 + self.count * self.record_size
        self._index = None

    def u32(self, i, col):
        return struct.unpack_from("<I", self.data, self.start + i * self.record_size + col * 4)[0]

    def i32(self, i, col):
        return struct.unpack_from("<i", self.data, self.start + i * self.record_size + col * 4)[0]

    def f32(self, i, col):
        return struct.unpack_from("<f", self.data, self.start + i * self.record_size + col * 4)[0]

    def str(self, i, col):
        off = self.u32(i, col)
        if off >= self.string_size:
            return ""
        a = self.strings_at + off
        return self.data[a:self.data.index(b"\0", a)].decode("utf-8", "replace")

    def raw(self, i):
        a = self.start + i * self.record_size
        return self.data[a:a + self.record_size]

    def index(self):
        if self._index is None:
            self._index = {self.u32(i, 0): i for i in range(self.count)}
        return self._index

    def row(self, rid):
        return self.index().get(rid)

    def ids(self):
        return list(self.index())


_dbcs = {}


def dbc(chain_name, table):
    """A client table as that client reads it: DBFilesClient\\<table>.dbc from its chain. None if absent."""
    key = (chain_name, table)
    if key not in _dbcs:
        c = chain(chain_name)
        data = c.read("DBFilesClient\\%s.dbc" % table)
        _dbcs[key] = Dbc(data, table) if data else None
    return _dbcs[key]


def ours_appendices(table):
    """Our client's appendix rows for a table: DBFilesClient\\Atherion\\<table>.dbc and .2 .. .16 (story 85; WowClientDB::Append), each
    as (stored name, archive, Dbc)."""
    c = chain("ours")
    out = []
    for suffix in [""] + [".%d" % n for n in range(2, 17)]:
        name = "DBFilesClient\\Atherion\\%s%s.dbc" % (table, suffix)
        hit = c.find(name)
        if hit:
            out.append((name, hit[0], Dbc(c.read(name), name)))
    return out


def jdump(obj, path):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=1, sort_keys=True)
