"""The files a Manastorm asset pulls in, read from its own bytes: M2 (3.3.5 MD20 v264), WMO root, WDT, ADT, TOC, XML, Lua.

Each reader returns [(dependency path, why)] and a list of notes (a format feature a reader met and did not follow, said by name).
Layouts: the 3.3.5 client's own (wowdecomp's Model2 and Map sources in client/Engine and client/WoW), stated beside each offset.
"""
import re
import struct

BSL = "\\"


def _arr(data, off):
    return struct.unpack_from("<II", data, off)


def _cstr(data, off, n=None):
    end = data.index(b"\0", off) if n is None else off + n
    return data[off:end].split(b"\0")[0].decode("latin-1")


def normpath_like(path):
    """A reference as the file system resolves it: backslashes, '..' steps collapsed (the walk's normpath)."""
    parts = []
    for part in path.replace("/", BSL).split(BSL):
        if part == "..":
            if parts:
                parts.pop()
        elif part not in ("", "."):
            parts.append(part)
    return BSL.join(parts)


def model_path(name):
    """A record's model name as the client opens it: .mdx / .mdl are read as .m2 (CM2Shared, as 3.3.5)."""
    n = name.replace("/", BSL)
    low = n.lower()
    if low.endswith(".mdx") or low.endswith(".mdl"):
        n = n[:-4] + ".m2"
    return n


def m2(path, data):
    """3.3.5 MD20 header (v264): 0x1C sequences (64 bytes each: id u16, sub u16, ..., flags u32 at +0x0C), 0x44 skin profile count,
    0x50 textures (16 bytes: type, flags, name M2Array). Dependencies: every skin <base>NN.skin, every sequence without flag 0x20
    (not in the file) and not an alias (0x40) as <base><id:04>-<sub:02>.anim, every type-0 texture by name. Particle and ribbon textures
    are indices into the same texture list, so they are covered by it."""
    deps, notes = [], []
    if data[:4] == b"MD21":
        notes.append("MD21 (chunked) model: our engine reads it natively (M2Retail); its FileDataID chunks are not followed here")
        return deps, notes
    if data[:4] != b"MD20":
        notes.append("not an M2 (magic %r)" % data[:4])
        return deps, notes
    version = struct.unpack_from("<I", data, 4)[0]
    if version != 264:
        notes.append("M2 version %d (3.3.5 writes 264)" % version)
    base = path[:-3] if path.lower().endswith(".m2") else path
    nseq, oseq = _arr(data, 0x1C)
    for i in range(nseq):
        o = oseq + i * 64
        sid, sub = struct.unpack_from("<HH", data, o)
        flags = struct.unpack_from("<I", data, o + 0x0C)[0]
        if not flags & 0x20 and not flags & 0x40:
            deps.append(("%s%04d-%02d.anim" % (base, sid, sub), "sequence %d.%d outside the model (flags 0x%x)" % (sid, sub, flags)))
    nskin = struct.unpack_from("<I", data, 0x44)[0]
    for i in range(nskin):
        deps.append(("%s%02d.skin" % (base, i), "skin profile %d" % i))
    ntex, otex = _arr(data, 0x50)
    for i in range(ntex):
        ttype, tflags, nlen, nofs = struct.unpack_from("<IIII", data, otex + i * 16)
        if ttype == 0 and nlen > 1:
            deps.append((_cstr(data, nofs, nlen).replace("/", BSL), "texture %d" % i))
        elif ttype != 0:
            notes.append("texture %d is replaceable type %d (named by the record that shows the model)" % (i, ttype))
    nev, oev = _arr(data, 0x100)
    if nev:
        notes.append("%d animation events (sound events name SoundEntries ids at run time; not followed)" % nev)
    return deps, notes


def chunks(data):
    i = 0
    while i + 8 <= len(data):
        tag = data[i:i + 4][::-1].decode("latin-1")
        size = struct.unpack_from("<I", data, i + 4)[0]
        yield tag, data[i + 8:i + 8 + size]
        i += 8 + size


def _strings(block):
    return [s.decode("latin-1") for s in block.split(b"\0") if s]


def wmo_root(path, data):
    """WMO root: MOHD (nGroups at +4), MOTX textures, MODN doodads (.mdx -> .m2), MOSB skybox; groups <base>_NNN.wmo."""
    deps, notes = [], []
    base = path[:-4]
    ngroups = 0
    for tag, body in chunks(data):
        if tag == "MOHD":
            ngroups = struct.unpack_from("<I", body, 4)[0]
        elif tag == "MOTX":
            deps += [(s.replace("/", BSL), "MOTX texture") for s in _strings(body)]
        elif tag == "MODN":
            deps += [(model_path(s), "MODN doodad") for s in _strings(body)]
        elif tag == "MOSB":
            deps += [(model_path(s), "MOSB skybox") for s in _strings(body)]
        elif tag == "MOGP":
            notes.append("a group chunk in a root file")
    for g in range(ngroups):
        deps.append(("%s_%03d.wmo" % (base, g), "group %d" % g))
    return deps, notes


def wdt(path, data, directory):
    """WDT: MAIN 64x64 entries of 8 bytes (flags & 1 = the tile exists, index = y * 64 + x, file <dir>_<x>_<y>.adt), MWMO a global WMO.
    Also <dir>.wdl (the far terrain)."""
    deps, notes = [], []
    folder = path.rsplit(BSL, 1)[0]
    for tag, body in chunks(data):
        if tag == "MAIN":
            for i in range(min(4096, len(body) // 8)):
                if struct.unpack_from("<I", body, i * 8)[0] & 1:
                    x, y = i % 64, i // 64
                    deps.append(("%s%s%s_%d_%d.adt" % (folder, BSL, directory, x, y), "tile %d,%d" % (x, y)))
        elif tag == "MWMO":
            deps += [(s.replace("/", BSL), "global map object") for s in _strings(body)]
    deps.append(("%s%s%s.wdl" % (folder, BSL, directory), "far terrain"))
    return deps, notes


def adt(path, data):
    """ADT (3.3.5, one file a tile): MTEX textures, MMDX models (.mdx -> .m2), MWMO map objects."""
    deps, notes = [], []
    for tag, body in chunks(data):
        if tag == "MTEX":
            deps += [(s.replace("/", BSL), "terrain texture") for s in _strings(body)]
        elif tag == "MMDX":
            deps += [(model_path(s), "placed model") for s in _strings(body)]
        elif tag == "MWMO":
            deps += [(s.replace("/", BSL), "placed map object") for s in _strings(body)]
    return deps, notes


# --- interface --------------------------------------------------------------------------------------------------------------------------

PATHLIKE = re.compile(r"""["']((?:Interface|Sound|Textures|World|Fonts|Creature|Item|Spells|Character)[\\/][^"'\n]+?)["']""", re.I)
ASSET_EXT = (".blp", ".tga", ".wav", ".ogg", ".mp3", ".m2", ".mdx", ".ttf", ".lua", ".xml")


def interface_path(name):
    """A texture or file name as the interface's loader opens it: a texture without an extension is read as .blp (3.3.5)."""
    n = name.replace("/", BSL).strip()
    low = n.lower()
    if not low.endswith(ASSET_EXT):
        if low.startswith(("interface\\", "textures\\", "world\\", "spells\\", "item\\", "character\\", "creature\\")):
            n += ".blp"
    return n


def toc(path, data):
    folder = path.rsplit(BSL, 1)[0]
    deps = []
    for line in data.decode("latin-1").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            deps.append((folder + BSL + line.replace("/", BSL), "listed by the TOC"))
    return deps, []


def xml(path, data):
    """Script / Include files (relative to the XML's folder), and every attribute naming a file (file=, texture names, fonts)."""
    folder = path.rsplit(BSL, 1)[0]
    text = data.decode("latin-1")
    deps = []
    for m in re.finditer(r"<(Script|Include)\s+file\s*=\s*\"([^\"]+)\"", text):
        deps.append((folder + BSL + m.group(2).replace("/", BSL), "<%s file>" % m.group(1)))
    for m in re.finditer(r"\b(file|font)\s*=\s*\"([^\"]+)\"", text):
        if "<Script" in text[max(0, m.start() - 30):m.start()] or "<Include" in text[max(0, m.start() - 30):m.start()]:
            continue
        deps.append((interface_path(m.group(2)), "attribute %s=" % m.group(1)))
    for m in PATHLIKE.finditer(text):
        p = interface_path(m.group(1))
        if (p, "attribute file=") not in deps:
            deps.append((p, "a path in the XML"))
    seen, out = set(), []
    for d in deps:
        if d[0].lower() not in seen:
            seen.add(d[0].lower())
            out.append(d)
    return out, []


def lua(path, data):
    """String literals naming a file (Interface\\..., Sound\\..., ...). Paths built at run time are not seen: listed by the UI tables."""
    text = data.decode("latin-1")
    deps, seen = [], set()
    for m in PATHLIKE.finditer(text):
        p = interface_path(m.group(1).replace("\\\\", BSL))
        if p.lower() not in seen:
            seen.add(p.lower())
            deps.append((p, "a path in the Lua"))
    return deps, ["paths built at run time (string concatenation, atlas names) are not followed by this reader"]
