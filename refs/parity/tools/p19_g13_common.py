"""P19.G1/G3 shared loaders (read-only on every input).

Inputs: the live Bronzebeard gameobject cache (ascension-data warcraft-reborn, source #1), Questie-X Bronzebeard
objects (#3), the client DataDir DBCs, a SELECT-only DB export (P19G13_DB, default the verify world export), the
stock ACDB base dump, refs/parity/P19-gameobjects.tsv.
"""
import collections
import csv
import gzip
import os
import struct
import sys

csv.field_size_limit(1 << 30)
TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)

WORK = os.environ.get('P19G13', '/home/bronzebeard/p19g13')
DB = os.environ.get('P19G13_DB', WORK + '/before/db/')
DBC = '/home/bronzebeard/bb-runtime/run/data/dbc/'
REFS = '/mnt/e/Bronzebeard/refs-data'
WCR = REFS + '/hertigservices__ascension-data/cachedata/by-mode/warcraft-reborn'
QX = REFS + '/Xurkon__Questie-X-AscensionDB'
ACDB = '/mnt/e/Bronzebeard/repo/core/azerothcore-wotlk-coa/data/sql/base/db_world'
PARITY = '/mnt/e/Bronzebeard/repo/refs/parity'
SRC_GC = 'ascension-data/cachedata/by-mode/warcraft-reborn/gameobjectcache.tsv.gz'
SRC_QO = 'Questie-X-AscensionDB/Bronzebeard/AscensionObjectDB.lua'
BS = chr(92)
CACHE_FIELDS = ['type', 'displayId', 'name', 'IconName', 'castBarCaption', 'unk1', 'size'] + [f'Data{i}' for i in range(24)]


def esc(s):
    return s.replace(BS, BS + BS).replace("'", BS + "'")


def n(v):
    v = (v or '').strip()
    if v == '':
        return '0'
    try:
        f = float(v)
        if f.is_integer():
            i = int(f)
            if i >= 2 ** 31:
                i -= 2 ** 32
            return str(i)
        return f"{f:.6f}".rstrip('0').rstrip('.')
    except ValueError:
        return v


def rd(t, d=None):
    f = open((d or DB) + t + '.tsv', encoding='utf-8', errors='replace')
    h = f.readline().rstrip('\n').split('\t')
    for line in f:
        p = line.rstrip('\n').split('\t')
        if len(p) == len(h):
            yield dict(zip(h, p))


def gocache():
    rows = {}
    with gzip.open(WCR + '/gameobjectcache.tsv.gz', 'rt', encoding='utf-8', errors='replace', newline='') as fh:
        for i, r in enumerate(csv.DictReader(fh, delimiter='\t', quoting=csv.QUOTE_NONE), start=2):
            r['_row'] = i
            rows[r['entry']] = r
    return rows


def dbc_ids(name):
    b = open(DBC + name, 'rb').read()
    _, cnt, f, rs, ss = struct.unpack_from('<4s4I', b, 0)
    return {str(struct.unpack_from("<I", b, 20 + i * rs)[0]) for i in range(cnt)}


def dbc_rows(name):
    b = open(DBC + name, 'rb').read()
    _, cnt, f, rs, ss = struct.unpack_from('<4s4I', b, 0)
    strings = b[20 + cnt * rs:]
    return [struct.unpack_from('<%dI' % f, b, 20 + i * rs) for i in range(cnt)], strings


def parity_rows(kind=None):
    with open(PARITY + '/P19-gameobjects.tsv', encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh, delimiter='\t', quoting=csv.QUOTE_NONE):
            if kind is None or r['kind'] == kind:
                yield r


# ------------------------------------------------------------------ Questie objects + map-percent conversion
# (same conversion as parity.py to_world: Questie uiMap bounds first, then the client WorldMapArea.dbc bounds)
def questie_objects():
    from luatable import parse_assignment
    t = open(QX + '/Bronzebeard/AscensionObjectDB.lua', encoding='utf-8', errors='replace').read()
    data = parse_assignment(t, 'AscensionDB.objectData = AscensionDB.objectData or {')
    lines = {}
    import re
    for k in data:
        m = re.search(r'^\s*\[%d\]\s*=' % k, t, re.M)
        lines[k] = t.count('\n', 0, m.start()) + 1 if m else ''
    return data, lines


_CONV = {}


def _conv_init():
    if _CONV:
        return
    from luatable import parse_assignment
    rows, strings = dbc_rows('WorldMapArea.dbc')
    b = open(DBC + 'WorldMapArea.dbc', 'rb').read()
    _, cnt, f, rs, ss = struct.unpack_from('<4s4I', b, 0)
    by_id, by_area = {}, {}
    for i in range(cnt):
        u = struct.unpack_from('<%dI' % f, b, 20 + i * rs)
        fl = struct.unpack_from('<%df' % f, b, 20 + i * rs)
        w = {'id': u[0], 'map': u[1], 'area': u[2], 'left': fl[4], 'right': fl[5], 'top': fl[6], 'bottom': fl[7]}
        by_id[w['id']] = w
        if w['area'] not in (0, 0xFFFFFFFF):
            by_area.setdefault(w['area'], w)
    _CONV['id'], _CONV['area'] = by_id, by_area
    t = open(QX + '/Zones/AscensionUiMapData.lua', encoding='utf-8', errors='replace').read()
    _CONV['ui'] = parse_assignment(t, 'AscensionUiMapData.uiMapData = {')
    t = open(QX + '/Zones/AscensionZoneTables.lua', encoding='utf-8', errors='replace').read()
    _CONV['ui2area'] = parse_assignment(t, 'AscensionZoneTables.uiMapIdToAreaId = AscensionZoneTables.uiMapIdToAreaId or {')


def to_world(zone, px, py):
    """Questie map percent -> (map, x, y) or None (identical to parity.py)."""
    _conv_init()
    UIMAP, UI2AREA, WMA_BY_AREA, WMA_BY_ID = _CONV['ui'], _CONV['ui2area'], _CONV['area'], _CONV['id']
    if zone in UIMAP and isinstance(UIMAP[zone].get(1), (int, float)):
        u = UIMAP[zone]
        w, h, left, top = u[1], u[2], u[3], u[4]
        return int(u.get('instance', 0)), top - py / 100.0 * h, left - px / 100.0 * w
    cand = []
    if zone not in UI2AREA and zone in WMA_BY_AREA:
        cand.append(WMA_BY_AREA[zone])
    if zone - 1 in WMA_BY_ID:
        cand.append(WMA_BY_ID[zone - 1])
    if zone in WMA_BY_AREA and WMA_BY_AREA[zone] not in cand:
        cand.append(WMA_BY_AREA[zone])
    for w in cand:
        if w['left'] == w['right'] or w['top'] == w['bottom']:
            continue
        x = w['top'] - py / 100.0 * (w['top'] - w['bottom'])
        y = w['left'] - px / 100.0 * (w['left'] - w['right'])
        return w['map'], x, y
    return None


def questie_points(q):
    from luatable import lst
    out = []
    sp = q.get(4) or {}
    for z, coords in (sp.items() if isinstance(sp, dict) else []):
        for pt in lst(coords):
            p = lst(pt)
            if len(p) < 2 or not isinstance(p[0], (int, float)) or p[0] < 0:
                continue
            out.append((z, p[0], p[1], to_world(z, p[0], p[1])))
    return out
