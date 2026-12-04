"""WoW Forever's tables from the owner's local install (product "wowf"), read with WoWDBDefs like retail_db2.

  from forever_db2 import table
  rows = table("ChrRaces")        # {id: {column: value}}

Forever stores its tables in layouts of its own (a 12.2 branch), so each file's layout is found by the layout hash
in its header, in the same pinned WoWDBDefs retail_db2 uses. Files are read from the install by forever_casc.Local
(content key checked) and cached in <ATHERION_RETAIL>/forever-<version>/files. Bronzebeard: the Skyborne race
(ChrRaces 95/96) exists only here.
"""
import os
import struct
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import forever_casc  # noqa: E402
import retail_cdn  # noqa: E402
import retail_db2  # noqa: E402
import retail_tact  # noqa: E402

_local = None
_cache = {}


def _install():
    global _local
    if _local is None:
        forever_casc.PRODUCT = "wowf"
        _local = forever_casc.Local()
    return _local


def files_dir():
    d = os.path.join(retail_cdn.WORK, "forever-%s" % _install().version, "files")
    os.makedirs(d, exist_ok=True)
    return d


def read(fdid):
    """A Forever file's bytes; encrypted blocks with no published key come zeroed, as the game skips them."""
    path = os.path.join(files_dir(), str(fdid))
    if not os.path.exists(path):
        local = _install()
        try:
            data = local.read(fdid)
        except retail_tact.Undecodable:
            ck = local.ckeys([fdid])[fdid]
            data, _missing = retail_tact.blte_lenient(local.raw(local.ekeys([ck])[ck]), retail_cdn._local_keys())
        with open(path + ".tmp", "wb") as f:
            f.write(data)
        os.replace(path + ".tmp", path)
    with open(path, "rb") as f:
        return f.read()


def _layout_version(name, layout_hash):
    with zipfile.ZipFile(retail_db2._definitions_zip()) as z:
        text = next(z.read(n).decode("utf-8") for n in z.namelist()
                    if n.lower().endswith("/definitions/%s.dbd" % name.lower()))
    for block in text.replace("\r", "").split("\n\n")[1:]:
        lines = [l.strip() for l in block.split("\n")]
        layouts = [l for l in lines if l.startswith("LAYOUT ")]
        if layouts and ("%08X" % layout_hash) in layouts[0].upper():
            builds = [l for l in lines if l.startswith("BUILD ")]
            return builds[0][6:].split(",")[0].strip().split("-")[0]
    raise retail_db2.Db2Error("WoWDBDefs has no %s layout %08X" % (name, layout_hash))


def table(name):
    """{id: row} of Forever's table `name`."""
    if name in _cache:
        return _cache[name]
    fdid = retail_cdn.db2_ids()[name.lower()]
    data = read(fdid)
    layout_hash = struct.unpack_from("<I", data, 4 + 4 + 128 + 4 * 5)[0]
    _hash, fields = retail_db2.layout(name, _layout_version(name, layout_hash))
    rows = retail_db2.read_wdc5(data, fields, None, name)
    while isinstance(rows, (tuple, list)) and rows and not isinstance(rows[0], dict):
        rows = rows[0]
    if isinstance(rows, (tuple, list)):
        rows = rows[0]
    _cache[name] = rows
    return rows
