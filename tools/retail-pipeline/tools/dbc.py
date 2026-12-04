"""WDBC tables: read, write, and typed column access."""
import struct


class Dbc:
    def __init__(self, data):
        if data[:4] != b"WDBC":
            raise ValueError("not a WDBC file")
        self.count, self.fields, self.record_size, self.string_size = struct.unpack_from("<4I", data, 4)
        start = 20
        end = start + self.count * self.record_size
        self.records = data[start:end]
        self.strings = data[end:end + self.string_size]

    @classmethod
    def load(cls, path):
        with open(path, "rb") as f:
            return cls(f.read())

    def row(self, i):
        o = i * self.record_size
        return self.records[o:o + self.record_size]

    def u32(self, i, col):
        return struct.unpack_from("<I", self.records, i * self.record_size + col * 4)[0]

    def i32(self, i, col):
        return struct.unpack_from("<i", self.records, i * self.record_size + col * 4)[0]

    def f32(self, i, col):
        return struct.unpack_from("<f", self.records, i * self.record_size + col * 4)[0]

    def str(self, i, col):
        off = self.u32(i, col)
        end = self.strings.find(b"\0", off)
        return self.strings[off:end].decode("utf-8", "replace")

    def ids(self):
        return [self.u32(i, 0) for i in range(self.count)]

    def index(self):
        return {self.u32(i, 0): i for i in range(self.count)}


def build(record_size, rows, strings=b"\0"):
    """rows: list of raw record bytes, each record_size long."""
    body = b"".join(rows)
    head = struct.pack("<4s4I", b"WDBC", len(rows), record_size // 4, record_size, len(strings))
    return head + body + strings


class StringBlock:
    def __init__(self):
        self.data = bytearray(b"\0")
        self.seen = {"": 0}

    def add(self, s):
        if s in self.seen:
            return self.seen[s]
        off = len(self.data)
        self.data += s.encode("utf-8") + b"\0"
        self.seen[s] = off
        return off

    def bytes(self):
        return bytes(self.data)
