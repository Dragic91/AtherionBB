#!/usr/bin/env python3
"""CharBaseInfo.dbc limited to the classic classes (client 0.4.14).

Why: the client's random race/class pick (ResetCharCustomize, called by CharacterCreate_OnShow every time the
character creation screen opens) copies the classes CharBaseInfo lists for the random race into a 30-slot stack array
without a bound (Ascension.exe 0x4E0F50). The Ascension table lists the CoA classes (IDs 12-32) for every race and
Troll gets 31, so a random Troll overwrites the saved frame pointer with its 31st class ID and the client dies with
ERROR #132 ACCESS_VIOLATION at 0x004E204F (EBP = 0x20 = class 32, the random class 25/27 in EAX is a Troll class;
crash logs 2026-11-18 17.18.33 and 2026-11-19 05.36.04, Lua stack ResetCharCustomize <- CharacterCreate_OnShow).
About one opening of the creation screen in ten (the random race) crashes.

What: Atherion is a Warcraft Reborn realm; its character creation offers only CLASSIC_CLASS_ORDER (class IDs 1-11,
C_CharacterCreate.CanCreateClass), so the rows of classes 12-32 can never be used here. They are dropped together
with exact duplicate rows; every row of classes 1-11 stays as it is, in its original order. At most 11 classes per
race remain. The server core does not read CharBaseInfo; the table still goes to the server DataDir as well
(CLAUDE.md 3.3: same DBC set).

The source is always the pristine extraction (run/client-dbc), so applying twice gives identical bytes.
  charbaseinfo.py check SRC_DIR            rows per race before/after, largest class list
  charbaseinfo.py apply SRC_DIR OUT_DIR    write CharBaseInfo.dbc to OUT_DIR
Python 3, standard library only."""
import os, struct, sys

SRC_DEFAULT = '/home/bronzebeard/bb-runtime/run/client-dbc'
NAME = 'CharBaseInfo'
HEADER = struct.Struct('<4s4I')
MAX_CLASS = 11
ENGINE_SLOTS = 30


def rows(data):
    magic, count, fields, size, strings = HEADER.unpack_from(data)
    if magic != b'WDBC' or fields != 2 or size != 2:
        raise SystemExit(f'{NAME}.dbc: unexpected layout {magic!r} fields={fields} size={size}')
    body = data[HEADER.size:HEADER.size + count * size]
    return [(body[i], body[i + 1]) for i in range(0, len(body), size)], data[HEADER.size + count * size:]


def per_race(pairs):
    out = {}
    for race, cls in pairs:
        out.setdefault(race, []).append(cls)
    return out


def table(src=SRC_DEFAULT):
    """-> (bytes, rows before, rows after)"""
    data = open(os.path.join(src, NAME + '.dbc'), 'rb').read()
    pairs, strings = rows(data)
    kept, seen = [], set()
    for pair in pairs:
        if pair[1] <= MAX_CLASS and pair not in seen:
            seen.add(pair)
            kept.append(pair)
    worst = max(len(v) for v in per_race(kept).values())
    if worst > ENGINE_SLOTS:
        raise SystemExit(f'{NAME}.dbc: a race still lists {worst} classes (> {ENGINE_SLOTS})')
    body = b''.join(bytes(p) for p in kept)
    return HEADER.pack(b'WDBC', len(kept), 2, 2, len(strings)) + body + strings, pairs, kept


def apply(src, dst):
    data, before, after = table(src)
    os.makedirs(dst, exist_ok=True)
    tmp = os.path.join(dst, NAME + '.dbc.tmp')
    with open(tmp, 'wb') as fh:
        fh.write(data)
    os.replace(tmp, os.path.join(dst, NAME + '.dbc'))
    return before, after


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == 'check':
        _, before, after = table(sys.argv[2])
        b, a = per_race(before), per_race(after)
        for race in sorted(b):
            print(f'race {race:2}: {len(b[race]):2} rows -> {len(a.get(race, [])):2} {sorted(a.get(race, []))}')
        print(f'{NAME}: {len(before)} rows -> {len(after)}; largest class list {max(len(v) for v in b.values())} -> '
              f'{max(len(v) for v in a.values())} (engine slots {ENGINE_SLOTS})')
    elif len(sys.argv) == 4 and sys.argv[1] == 'apply':
        before, after = apply(sys.argv[2], sys.argv[3])
        print(f'charbaseinfo: {NAME}.dbc {len(before)} rows -> {len(after)}')
    else:
        sys.exit(__doc__)
