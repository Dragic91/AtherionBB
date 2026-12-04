"""Every file a retail asset needs, and the archives that carry them.

  python tools/retail_files.py closure <id>.m2 ...            the files a model names, by kind
  python tools/retail_files.py pack <archive> <id>.<ext> ...   fetch the closure and pack it, Blizzard's bytes
                                                              unchanged, at FileData\\<id>.<ext>
  python tools/retail_files.py pack <archive> tables           every retail table the client reads (Records.h)
  python tools/retail_files.py pack <archive> warband          every warband camp: its map (WDT and all it names) and
                                                              the skies of its lights (Light -> LightParams -> LightSkybox)

A model names its files by FileDataID in chunks: SFID (skins, then LOD skins), TXID (textures), AFID (external
animations), SKID (shared skeleton), BFID (bone sets), PFID (physics), GPID / RPID (models its particles emit). A
skeleton names its parent (SKPD), animations (AFID) and bone sets (BFID). Everything is packed at
FileData\\<FileDataID>.<ext>; Atherion.exe reads it there (AGENTS.md, "Retail content"). A table (.db2) with
sections encrypted for keys nobody published is packed as the CDN gives it, those sections zero-filled: the client
skips them as the game does.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402

ARCHIVE_FOLDER = "FileData"


def name(fdid, ext):
    return "%s\\%d.%s" % (ARCHIVE_FOLDER, fdid, ext)


def chunks(data):
    """(tag, payload) of a chunked file; tags read as text ('MD21', 'SFID', ...)."""
    out, p = [], 0
    while p + 8 <= len(data):
        tag, size = struct.unpack_from("<4sI", data, p)
        p += 8
        if size > len(data) - p:
            raise ValueError("chunk %r runs past the file" % tag)
        out.append((tag.decode("ascii", "replace"), data[p:p + size]))
        p += size
    return out


def map_chunks(data):
    """chunks() of a map file (.wdt, .adt, .wmo), whose tags are stored reversed ('REVM')."""
    return [(tag[::-1], payload) for tag, payload in chunks(data)]


def ids(payload, stride=4, at=0):
    return [struct.unpack_from("<I", payload, i + at)[0] for i in range(0, len(payload) - stride + 1, stride)]


class Closure:
    """The files reachable from a set of roots, each with its extension."""

    def __init__(self):
        self.files = {}      # fdid -> ext
        self.missing = {}    # fdid -> reason
        self._pending = []   # models and skeletons not read yet

    def add(self, fdid, ext):
        if not fdid or fdid in self.files:
            return
        self.files[fdid] = ext
        if ext in ("m2", "skel", "wdt", "adt", "wmo"):
            self._pending.append(fdid)

    def resolve(self):
        """Read every model and skeleton reached, level by level: one download per level, not per file (opening
        the build costs seconds)."""
        while self._pending:
            level, self._pending = self._pending, []
            self.missing.update(retail_cdn.fetch(level))
            for fdid in level:
                if fdid in self.missing:
                    continue
                with open(retail_cdn.path(fdid), "rb") as f:
                    data = f.read()
                try:
                    {"m2": self._model, "skel": self._skeleton, "wdt": self._wdt, "adt": self._adt,
                     "wmo": self._wmo}[self.files[fdid]](data)
                except ValueError as e:
                    # a file whose content the CDN gives zero-filled (encrypted for a key nobody published)
                    self.missing[fdid] = "unreadable: %s" % e

    def _model(self, data):
        if data[:4] == b"MD20":
            return  # a pre-Legion model names its files by path; none are in retail's tables
        for tag, payload in chunks(data):
            if tag == "SFID":
                for f in ids(payload):
                    self.add(f, "skin")
            elif tag == "TXID":
                for f in ids(payload):
                    self.add(f, "blp")
            elif tag == "AFID":
                for f in ids(payload, 8, 4):
                    self.add(f, "anim")
            elif tag == "SKID":
                self.add(ids(payload)[0], "skel")
            elif tag == "BFID":
                for f in ids(payload):
                    self.add(f, "bone")
            elif tag == "PFID":
                self.add(ids(payload)[0], "phys")
            elif tag in ("GPID", "RPID"):
                for f in ids(payload):
                    self.add(f, "m2")

    def _skeleton(self, data):
        for tag, payload in chunks(data):
            if tag == "SKPD":
                self.add(struct.unpack_from("<I", payload, 8)[0], "skel")
            elif tag == "AFID":
                for f in ids(payload, 8, 4):
                    self.add(f, "anim")
            elif tag == "BFID":
                for f in ids(payload):
                    self.add(f, "bone")

    def _wdt(self, data):
        # MPHD: flags, then the map's own files (lights, occlusion, fogs, MPV, .tex, .wdl, PD4); MAID: per tile its
        # root, _obj0, _obj1, _tex0, _lod, map texture, map normal texture and minimap texture
        for tag, payload in map_chunks(data):
            if tag == "MPHD":
                for f, ext in zip(ids(payload[4:32]), ("lgt", "occ", "fogs", "mpv", "tex", "wdl", "pd4")):
                    self.add(f, ext)
            elif tag == "MAID":
                for i, f in enumerate(ids(payload)):
                    self.add(f, "adt" if i % 8 < 5 else "blp")
            elif tag == "MODF":
                self.add(ids(payload)[0], "wmo")

    def _adt(self, data):
        # one reader for the three kinds of tile: _tex0 (MDID / MHID textures), _obj0 / _obj1 (MDDF models named by
        # FileDataID with flag 0x40, MODF map objects with flag 0x8); the root names nothing
        for tag, payload in map_chunks(data):
            if tag in ("MDID", "MHID"):
                for f in ids(payload):
                    self.add(f, "blp")
            elif tag in ("MDDF", "MLDD"):
                for i in range(0, len(payload) - 35, 36):
                    if struct.unpack_from("<H", payload, i + 34)[0] & 0x40:
                        self.add(struct.unpack_from("<I", payload, i)[0], "m2")
            elif tag in ("MODF", "MLMD"):
                stride = 64 if tag == "MODF" else 40
                flag_at = 56 if tag == "MODF" else 32
                for i in range(0, len(payload) - stride + 1, stride):
                    if tag == "MLMD" or struct.unpack_from("<H", payload, i + flag_at)[0] & 0x8:
                        self.add(struct.unpack_from("<I", payload, i)[0], "wmo")

    def _wmo(self, data):
        # a root names its groups (GFID), material textures (MOMT, three and the shader's run-time ones), doodads
        # (MODI) and skybox (MOSI); a group names nothing
        for tag, payload in map_chunks(data):
            if tag == "GFID":
                for f in ids(payload):
                    self.add(f, "wmo")
            elif tag == "MOMT":
                # three textures; the parallax and Dragonflight shaders (22, 23) two more (0x28, 0x2C) and run-time
                # ones (0x30, the Dragonflight shader's 0x30-0x3C) -- where the other shaders keep colours and flags
                for i in range(0, len(payload) - 63, 64):
                    shader = struct.unpack_from("<I", payload, i + 4)[0]
                    slots = (12, 24, 36) + ((40, 44, 48) if shader in (22, 23) else ()) + ((52, 56, 60) if shader == 23 else ())
                    for at in slots:
                        self.add(struct.unpack_from("<I", payload, i + at)[0], "blp")
            elif tag == "MODI":
                for f in ids(payload):
                    self.add(f, "m2")
            elif tag == "MOSI":
                self.add(ids(payload)[0], "m2")

    def fetch(self):
        """Download every file of the closure; returns {fdid: reason} for those the CDN could not give."""
        self.resolve()
        wanted = [f for f in self.files if f not in self.missing]
        failed = retail_cdn.fetch([f for f in wanted if self.files[f] != "db2"])
        failed.update(retail_cdn.fetch([f for f in wanted if self.files[f] == "db2"], lenient=True))
        failed.update(self.missing)
        return failed


def warband_roots():
    """Every warband camp's map (WarbandScene -> Map.WdtFileDataID) and the skies its lights show (Light by the map,
    and the world's default light 1 a map without its own falls back to -> LightParams -> LightSkybox: the skybox and
    the celestial skybox models)."""
    from retail_db2 import Tables
    tables = Tables()
    maps = sorted({row["MapID"] for row in tables["WarbandScene"]})
    roots = [(tables["Map"].get(m)["WdtFileDataID"], "wdt") for m in maps if tables["Map"].get(m)]
    params = set()
    for light in tables["Light"]:
        if light["ContinentID"] in maps or light["ID"] == 1:
            params.update(p for p in light["LightParamsID"] if p)
    for p in sorted(params):
        row = tables["LightParams"].get(p)
        sky = tables["LightSkybox"].get(row["LightSkyboxID"]) if row and row["LightSkyboxID"] else None
        if sky:
            roots += [(f, "m2") for f in (sky["SkyboxFileDataID"], sky["CelestialSkyboxFileDataID"]) if f]
    return roots


def source(fdid, ext):
    """The cached file to pack: the whole file, or for a table the CDN's lenient read of it."""
    if os.path.exists(retail_cdn.path(fdid)):
        return retail_cdn.path(fdid)
    if ext == "db2" and os.path.exists(retail_cdn.partial_path(fdid)):
        return retail_cdn.partial_path(fdid)
    return None


def pack(path, closure):
    import storm
    files = []
    for fdid, ext in sorted(closure.files.items()):
        cached = source(fdid, ext)
        if cached:
            with open(cached, "rb") as f:
                files.append((name(fdid, ext), f.read()))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    # Tables are read whole at every start (Db2LoadAll): stored, they cost no inflating; everything else streams.
    storm.write_archive(path, files, compress=lambda archive_name: not archive_name.endswith(".db2"))
    return len(files), sum(len(d) for _, d in files)


def main():
    args = sys.argv[1:]
    if len(args) >= 2 and args[0] in ("closure", "pack"):
        roots = args[1:] if args[0] == "closure" else args[2:]
        closure = Closure()
        for root in roots:
            if root == "warband":
                for fdid, ext in warband_roots():
                    closure.add(fdid, ext)
                continue
            if root == "tables":
                import retail_db2_records
                ids = retail_cdn.db2_ids()
                for table in retail_db2_records.TABLES:
                    closure.add(ids[table.lower()], "db2")
                continue
            fdid, _, ext = root.partition(".")
            closure.add(int(fdid), ext or "m2")
        failed = closure.fetch()
        kinds = {}
        for ext in closure.files.values():
            kinds[ext] = kinds.get(ext, 0) + 1
        print("files:", len(closure.files), kinds)
        for fdid, reason in failed.items():
            print("FAIL", fdid, closure.files.get(fdid), reason)
        if args[0] == "pack":
            count, size = pack(args[1], closure)
            print("packed %d files (%.1f MiB) into %s" % (count, size / 1048576.0, args[1]))
        sys.exit(1 if failed else 0)
    print(__doc__)


if __name__ == "__main__":
    main()
