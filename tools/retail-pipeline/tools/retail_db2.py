"""Retail DB2 tables (WDC5), read with their column names.

  from retail_db2 import Tables
  tables = Tables()                       # the pinned build (pipeline/retail/build.ini)
  for row in tables["ItemDisplayInfo"]:   # rows are dicts: {"ID": 1, "ModelResourcesID": [..], ...}
      ...
  tables["ItemDisplayInfo"].get(12345)

Layouts come from WoWDBDefs at a pinned commit (downloaded once, SHA-256 checked): the definition whose BUILD
lists our version is used, and the file's layout hash must equal the definition's LAYOUT. A table is read once
per build and kept as a pickle beside the download cache.

Everything WDC5 stores is read: bit-packed, common-data, pallet and pallet-array columns, signed fields, inline
and non-inline ids, copy tables, relationship (parent) ids, sparse tables (records of their own length, strings
inline), and sections encrypted for a key nobody published (those come zero-filled from the CDN and are skipped,
as the game skips them). Format: https://wowdev.wiki/DB2#WDC5
"""
import hashlib
import io
import os
import pickle
import struct
import sys
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402

DBDEFS_COMMIT = "bce0806d7f27c198f7aa14ccf11bb9613ce14e1f"
DBDEFS_SHA256 = "de7f5153b2de226d5a6b376208ac8bfd3fba5234d4a4ec28da38f01969c2d8fc"
DBDEFS_URL = "https://codeload.github.com/wowdev/WoWDBDefs/zip/" + DBDEFS_COMMIT
READER_VERSION = 4  # bump when a change here changes what a table reads as; old pickles are then ignored

SPARSE = 0x1
NONINLINE_ID = 0x4


class Db2Error(Exception):
    pass


# ---- WoWDBDefs --------------------------------------------------------------------------------------------------

class Column:
    def __init__(self, name, kind):
        self.name = name
        self.kind = kind  # "int", "float", "string", "locstring"


class Field:
    """One field of a layout: a physical WDC5 field unless non-inline."""

    def __init__(self, name, size, signed, array, noninline, is_id, relation):
        self.name = name
        self.size = size        # bits (8/16/32/64) for integers; None for float / string
        self.signed = signed
        self.array = array      # element count, 1 for a scalar
        self.noninline = noninline
        self.is_id = is_id
        self.relation = relation
        self.kind = None        # from COLUMNS


def _definitions_zip():
    path = os.path.join(retail_cdn.WORK, "wowdbdefs-%s.zip" % DBDEFS_COMMIT[:12])
    if not os.path.exists(path):
        data = urllib.request.urlopen(DBDEFS_URL, timeout=300).read()
        if hashlib.sha256(data).hexdigest() != DBDEFS_SHA256:
            raise Db2Error("WoWDBDefs archive does not match its pinned SHA-256")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "wb") as f:
            f.write(data)
        os.replace(path + ".tmp", path)
    return path


_dbd_texts = None


def _dbd_text(table):
    global _dbd_texts
    if _dbd_texts is None:
        _dbd_texts = {}
        with zipfile.ZipFile(_definitions_zip()) as z:
            for name in z.namelist():
                if "/definitions/" in name and name.endswith(".dbd"):
                    _dbd_texts[os.path.basename(name)[:-4].lower()] = z.read(name).decode("utf-8")
    text = _dbd_texts.get(table.lower())
    if text is None:
        raise Db2Error("WoWDBDefs has no definition for %s" % table)
    return text


def layout(table, version):
    """(layout hash, [Field]) of `table` for the build `version`."""
    blocks = _dbd_text(table).replace("\r", "").split("\n\n")
    columns = {}
    for line in blocks[0].split("\n")[1:]:
        line = line.strip()
        if not line:
            continue
        kind, name = line.split()[:2]
        kind = kind.split("<")[0]
        columns[name.rstrip("?")] = Column(name.rstrip("?"), kind)
    for block in blocks[1:]:
        lines = [l.strip() for l in block.split("\n") if l.strip()]
        builds = [l for l in lines if l.startswith("BUILD ")]
        if not any(version in [b.strip() for b in l[6:].split(",")] for l in builds):
            continue
        hashes = [l[7:].split(",") for l in lines if l.startswith("LAYOUT ")]
        layout_hash = int(hashes[0][0].strip(), 16) if hashes else None
        fields = []
        for l in lines:
            if l.startswith(("LAYOUT ", "BUILD ", "COMMENT ")):
                continue
            annotations = []
            if l.startswith("$"):
                end = l.index("$", 1)
                annotations = l[1:end].split(",")
                l = l[end + 1:]
            array = 1
            if "[" in l:
                l, count = l[:-1].split("[")
                array = int(count)
            size, signed = None, True
            if "<" in l:
                l, spec = l[:-1].split("<")
                signed = not spec.startswith("u")
                size = int(spec.lstrip("u"))
            name = l.rstrip("?")
            f = Field(name, size, signed, array, "noninline" in annotations, "id" in annotations,
                      "relation" in annotations)
            column = columns.get(name)
            if column is None:
                raise Db2Error("%s: layout field %s has no column" % (table, name))
            f.kind = column.kind
            fields.append(f)
        return layout_hash, fields
    raise Db2Error("WoWDBDefs has no %s layout for build %s" % (table, version))


# ---- WDC5 -------------------------------------------------------------------------------------------------------

HEADER = struct.Struct("<4sI128s9I2H7I")          # 204 bytes
SECTION = struct.Struct("<Q8I")                   # 40 bytes
FIELD = struct.Struct("<hH")
COLUMN = struct.Struct("<HHI4I")                  # 24 bytes


def _signed(value, bits):
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def _float(bits):
    return struct.unpack("<f", struct.pack("<I", bits & 0xFFFFFFFF))[0]


def _cstring(data, at):
    end = data.index(b"\0", at)
    return data[at:end].decode("utf-8", "surrogateescape")


def read_wdc5(data, fields, expected_layout=None, table="?"):
    """The rows of one WDC5 file as {id: {field: value}} plus {id: parent id} for relation columns."""
    if len(data) < HEADER.size:
        raise Db2Error("%s: smaller than the WDC5 header" % table)
    (magic, _version, _schema, record_count, field_count, record_size, _string_size, _table_hash, layout_hash,
     _min_id, _max_id, _locale, flags, id_index, total_fields, _bitpacked_offset, _lookups, storage_size,
     _common_size, _pallet_size, section_count) = HEADER.unpack_from(data, 0)
    if magic != b"WDC5":
        raise Db2Error("%s: not a WDC5 file (%r)" % (table, magic))
    if expected_layout is not None and layout_hash != expected_layout:
        raise Db2Error("%s: layout hash %08X, the definition says %08X" % (table, layout_hash, expected_layout))
    physical = [f for f in fields if not f.noninline]
    if len(physical) != field_count:
        raise Db2Error("%s: %d physical fields, the definition has %d" % (table, field_count, len(physical)))

    pos = HEADER.size
    sections = [SECTION.unpack_from(data, pos + i * SECTION.size) for i in range(section_count)]
    pos += section_count * SECTION.size
    field_meta = [FIELD.unpack_from(data, pos + i * FIELD.size) for i in range(field_count)]
    pos += field_count * FIELD.size
    if not record_count and not section_count and not storage_size:
        return {}, {}
    columns = [COLUMN.unpack_from(data, pos + i * COLUMN.size) for i in range(field_count)]
    pos += field_count * COLUMN.size

    # Every plain pallet, then every array pallet, then common data, each in column order: retail 0x10050dd10 makes
    # three passes, storage 3, 4, 2. An array pallet ahead of a plain one moves the plain one (PlayerCondition).
    pallets, commons = {}, {}
    for wanted in (3, 4):
        for i, (_o, _s, extra, kind, _v1, _v2, _v3) in enumerate(columns):
            if kind == wanted:
                pallets[i] = struct.unpack_from("<%dI" % (extra // 4), data, pos)
                pos += extra
    for i, (_o, _s, extra, kind, _v1, _v2, _v3) in enumerate(columns):
        if kind == 2:
            n = extra // 8
            values = struct.unpack_from("<%dI" % (n * 2), data, pos)
            commons[i] = dict(zip(values[0::2], values[1::2]))
            pos += extra

    rows, parents, copies = {}, {}, []
    id_field = None if flags & NONINLINE_ID else id_index
    # A string field holds the distance from its own place in one virtual block -- every section's records, then
    # every section's string table -- to its text. One section hides the difference from a file position.
    sparse = bool(flags & SPARSE)
    strings = Strings(data, sections, record_size) if not sparse else None
    record_base = 0  # this section's first record within the virtual block
    for (tact_key, file_offset, s_records, s_strings, records_end, id_list_size, relationship_size,
         offset_map_count, copy_count) in sections:
        section_base = record_base
        record_base += s_records * record_size
        if not s_records:
            continue
        p = file_offset
        if sparse:
            record_block = data[p:records_end]
            p = records_end
        else:
            record_block = data[p:p + s_records * record_size]
            p += s_records * record_size + s_strings
        ids = struct.unpack_from("<%dI" % (id_list_size // 4), data, p) if id_list_size else ()
        p += id_list_size
        section_copies = struct.unpack_from("<%dI" % (copy_count * 2), data, p) if copy_count else ()
        p += copy_count * 8
        offset_map = [struct.unpack_from("<IH", data, p + i * 6) for i in range(offset_map_count)]
        p += offset_map_count * 6
        relation = {}
        if relationship_size:
            n = struct.unpack_from("<I", data, p)[0]
            entries = struct.unpack_from("<%dI" % (n * 2), data, p + 12)
            relation = dict(zip(entries[1::2], entries[0::2]))  # record index -> parent id
            p += relationship_size
        offset_map_ids = struct.unpack_from("<%dI" % offset_map_count, data, p) if offset_map_count else ()
        copies += list(zip(section_copies[0::2], section_copies[1::2]))

        # A section encrypted for a key nobody published arrives zero-filled: skip it, as the game does.
        if tact_key and not any(record_block):
            continue

        for r in range(s_records):
            if sparse:
                offset, size = offset_map[r]
                row, rid = _sparse_row(data, offset, size, physical, table)
                rid = offset_map_ids[r] if offset_map_ids else (ids[r] if ids else rid)
            else:
                start = file_offset + r * record_size
                row, rid = _packed_row(data, start, record_size, physical, field_meta, columns, pallets, commons,
                                       ids[r] if ids else None, id_field, table, strings, section_base + r * record_size)
            if ids and not sparse:
                rid = ids[r]
            for f in fields:
                if f.noninline and f.is_id:
                    row[f.name] = rid
                elif f.noninline and f.relation:
                    row[f.name] = relation.get(r, 0)
            if relation:
                parents[rid] = relation.get(r, 0)
            rows[rid] = row
    for new_id, old_id in copies:
        if old_id in rows:
            row = dict(rows[old_id])
            for f in fields:
                if f.is_id:
                    row[f.name] = new_id
            rows[new_id] = row
            if old_id in parents:
                parents[new_id] = parents[old_id]
    return rows, parents


class Strings:
    """Every section's string table, addressed as the WDC5 virtual block after all records."""

    def __init__(self, data, sections, record_size):
        self.records = sum(s[2] * record_size for s in sections)
        self.blob = b"".join(data[s[1] + s[2] * record_size:s[1] + s[2] * record_size + s[3]] for s in sections)

    def text(self, virtual):
        at = virtual - self.records
        if at < 0 or at >= len(self.blob):
            return ""  # in a section encrypted for an unpublished key
        return _cstring(self.blob, at)


def _value(f, raw, bits):
    """`raw` as the field's type. Pallet and common-data words are 32 bits wide, but only the field's own width is
    meaningful (a u16 field's words carry junk above bit 15): the game reads the field's width, so do we."""
    if f.kind == "float":
        return _float(raw)
    raw &= (1 << bits) - 1
    return _signed(raw, bits) if f.signed else raw


def _packed_row(data, start, record_size, physical, field_meta, columns, pallets, commons, list_id, id_field, table,
                strings, virtual_start):
    record = int.from_bytes(data[start:start + record_size], "little")
    row = {}
    rid = list_id
    # The id first: common-data columns are looked up by it.
    order = list(range(len(physical)))
    if id_field is not None and list_id is None:
        order.remove(id_field)
        order.insert(0, id_field)
    for i in order:
        f = physical[i]
        bit_offset, size_bits, _extra, kind, v1, v2, v3 = columns[i]
        if kind == 0:
            width = 32 - field_meta[i][0]
            values = []
            for e in range(f.array):
                values.append((record >> (bit_offset + e * width)) & ((1 << width) - 1))
            bits = width
        elif kind in (1, 5):
            raw = (record >> bit_offset) & ((1 << v2) - 1)
            if kind == 5:
                raw = _signed(raw, v2) & 0xFFFFFFFF
            values, bits = [raw], 32
        elif kind == 2:
            values, bits = [commons[i].get(rid, v1)], 32
        elif kind == 3:
            index = (record >> bit_offset) & ((1 << v2) - 1)
            values, bits = [pallets[i][index]], 32
        elif kind == 4:
            index = (record >> bit_offset) & ((1 << v2) - 1)
            values, bits = list(pallets[i][index * v3:(index + 1) * v3]), 32
        else:
            raise Db2Error("%s: unknown column storage %d" % (table, kind))
        if f.kind in ("string", "locstring"):
            field_byte = virtual_start + bit_offset // 8
            values = [strings.text(field_byte + e * 4 + v) if v else "" for e, v in enumerate(values)]
        else:
            values = [_value(f, v, bits if kind == 0 else (f.size or 32)) for v in values]
        row[f.name] = values if f.array > 1 or kind == 4 else values[0]
        if i == id_field and list_id is None:
            rid = values[0]
    return row, rid


def _sparse_row(data, offset, size, physical, table):
    row, p = {}, offset
    for f in physical:
        values = []
        for _ in range(f.array):
            if f.kind in ("string", "locstring"):
                end = data.index(b"\0", p)  # advance by the bytes, not by a re-encoded text
                values.append(data[p:end].decode("utf-8", "surrogateescape"))
                p = end + 1
            elif f.kind == "float":
                values.append(struct.unpack_from("<f", data, p)[0])
                p += 4
            else:
                n = (f.size or 32) // 8
                v = int.from_bytes(data[p:p + n], "little", signed=f.signed)
                values.append(v)
                p += n
        row[f.name] = values if f.array > 1 else values[0]
    if p > offset + size:
        raise Db2Error("%s: sparse record read past its end" % table)
    return row, None


# ---- tables of the pinned build ---------------------------------------------------------------------------------

class Table:
    def __init__(self, name, rows, parents):
        self.name = name
        self.rows = rows
        self.parents = parents

    def __iter__(self):
        return iter(self.rows.values())

    def __len__(self):
        return len(self.rows)

    def get(self, rid, default=None):
        return self.rows.get(rid, default)


def lean_rows(rows):
    """A table's rows as tuples read by column name, one key map for the table: a tenth of the memory of a dict each, for a job walking hundreds of thousands (under 1 GB)"""
    first = next(iter(rows.values()), None)
    if first is None:
        return rows
    index = {k: i for i, k in enumerate(first)}
    names = tuple(first)

    class Row(tuple):
        __slots__ = ()

        def __getitem__(self, column):
            return tuple.__getitem__(self, index[column])

        def get(self, column, default=None):
            return tuple.__getitem__(self, index[column]) if column in index else default

        def __contains__(self, column):
            return column in index

        def keys(self):
            return names

        def items(self):
            return zip(names, tuple.__iter__(self))

    return {rid: Row(row.values()) for rid, row in rows.items()}


class Tables:
    """Every table of the pinned build, read on first use. `lean`: the names of tables to hold as lean_rows."""

    def __init__(self, lean=()):
        self.build = retail_cdn.build()
        self._ids = retail_cdn.db2_ids()
        self._tables = {}
        self._lean = {n.lower() for n in lean}

    def __getitem__(self, name):
        key = name.lower()
        if key not in self._tables:
            table = self._load(name)
            if key in self._lean:
                table.rows = lean_rows(table.rows)
            self._tables[key] = table
        return self._tables[key]

    def rows_where(self, name, column, wanted):
        """A table's rows whose `column` is in `wanted`, read and let go: none of it stays cached, and the rows it keeps are lean"""
        rows = self._load(name).rows
        return list(lean_rows({rid: row for rid, row in rows.items() if row[column] in wanted}).values())

    def forget(self, *names):
        """free tables a job has indexed; asked for again they are read again"""
        for name in names:
            self._tables.pop(name.lower(), None)

    def _load(self, name):
        version = self.build["version"]
        fdid = self._ids.get(name.lower())
        if fdid is None:
            raise Db2Error("no FileDataID known for %s.db2" % name)
        pickled = os.path.join(retail_cdn.WORK, version, "tables", "%s.v%d.pickle" % (name, READER_VERSION))
        if os.path.exists(pickled):
            with open(pickled, "rb") as f:
                rows, parents = pickle.load(f)
            return Table(name, rows, parents)
        data = retail_cdn.read(fdid, lenient=True)
        layout_hash, fields = layout(name, version)
        rows, parents = read_wdc5(data, fields, layout_hash, name)
        os.makedirs(os.path.dirname(pickled), exist_ok=True)
        with open(pickled + ".tmp", "wb") as f:
            pickle.dump((rows, parents), f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(pickled + ".tmp", pickled)
        return Table(name, rows, parents)


if __name__ == "__main__":
    tables = Tables()
    for table in sys.argv[1:]:
        t = tables[table]
        print("%s: %d rows" % (table, len(t)))
        for row in list(t)[:3]:
            print("  ", row)
