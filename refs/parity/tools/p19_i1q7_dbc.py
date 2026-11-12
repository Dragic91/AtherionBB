"""P19.I1/Q7: minimal WDBC reader (read-only) for the server DataDir DBCs."""
import struct
DBCDIR = "/home/bronzebeard/bb-runtime/run/data/dbc"

def read(name):
    with open(f"{DBCDIR}/{name}", "rb") as fh:
        b = fh.read()
    magic, nrec, nf, rs, ss = struct.unpack_from("<4s4I", b)
    assert magic == b"WDBC", name
    recs = [b[20 + i * rs: 20 + (i + 1) * rs] for i in range(nrec)]
    strings = b[20 + nrec * rs:]
    return nf, rs, recs, strings

def u32(rec, i):
    return struct.unpack_from("<I", rec, i * 4)[0]

def i32(rec, i):
    return struct.unpack_from("<i", rec, i * 4)[0]

def f32(rec, i):
    return struct.unpack_from("<f", rec, i * 4)[0]

def s(strings, off):
    e = strings.index(b"\0", off)
    return strings[off:e].decode("utf-8", "replace")
