"""How far a clip moves any bone by its keys, from the archives: S_bones and S_far_bones judge a pose that stands by it (docs/ledger/LR36.md, LR40.md).

Clips().amplitude(file, sequence id): degrees, or None for what can't be read here: an external clip, a clip of a parent skeleton, a stock file.
"""
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def decode(v):
    return (v + 32768 if v < 0 else v - 32767) / 32767.0


class Clips:
    """How far the clip moves any bone by its keys, from the archives"""

    def __init__(self):
        import body_walk
        from retail_db2 import Tables
        from retail_npc_textures import Chain, views_of
        self.b = body_walk
        self.views = views_of
        self.chain = Chain()
        self.rigs = body_walk.Rigs(self.chain)
        self.table = body_walk.AnimTable(Tables())
        self.cache = {}

    def amplitude(self, name, seq):
        """degrees, or None for what cannot be read here (external clip, a clip of a parent skeleton, a stock file)"""
        key = (name.lower(), seq)
        if key in self.cache:
            return self.cache[key]
        answer = None
        data = self.chain.read(name)
        if data and data[:4] == b"MD21":
            rig = self.rigs.of(name)
            got = self.b.resolve_retail(rig, self.table, seq)[0] if not rig.problem else None
            md = bytes(self.views(data)["MD21"])
            count, offset = self.b.u32(md, 0x1C), self.b.u32(md, 0x20)
            records = self.b.seq_records(md, count, offset) or []
            record = next((r for r in records if r["id"] == got and r["var"] == 0), None)
            if record and record["flags"] & self.b.SEQ_RESIDENT:
                answer = self.keyed(md, record["index"])
        self.cache[key] = answer
        return answer

    def held(self, name, seq):
        """Does retail's table hold this clip at its end (0x1010B2530: AnimationData's flag 0x20, modes 2 and 3)? A body lying dead, a kneel: its pose stands by design"""
        rig = self.rigs.of(name)
        if rig.problem:
            return False
        return self.b.resolve_retail(rig, self.table, seq)[1] in (2, 3)

    def keyed(self, md, index):
        u32 = self.b.u32
        n, at = u32(md, 0x2C), u32(md, 0x30)
        best = 0.0
        for b in range(n):
            p = at + b * 88 + 0x24
            times, offset = u32(md, p + 12), u32(md, p + 16)
            if index < times and offset + (index + 1) * 8 <= len(md):
                keys, keys_at = struct.unpack_from("<II", md, offset + index * 8)
                if keys >= 2 and keys_at + keys * 8 <= len(md):
                    first = [decode(v) for v in struct.unpack_from("<4h", md, keys_at)]
                    for k in range(1, keys):
                        q = [decode(v) for v in struct.unpack_from("<4h", md, keys_at + k * 8)]
                        norm = (math.sqrt(sum(x * x for x in q)) or 1.0) * (math.sqrt(sum(x * x for x in first)) or 1.0)
                        best = max(best, 2.0 * math.degrees(math.acos(min(1.0, abs(sum(a * b_ for a, b_ in zip(q, first))) / norm))))
        return best
