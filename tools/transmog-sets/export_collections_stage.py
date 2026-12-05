r"""export_collections_stage.py (work\transmog\tools\export_collections.py reading the piece sizes from stage, not stage_patch-ZYBZ) - the realm-native 3D armour pieces for our displays.

The realm's Extensions.dll attaches a per-limb model to a body attachment point for every row of DBFilesClient\\ItemDisplayInfoCollections.dbc
(col0 id, col1 ItemDisplayInfo id, col2 attach id legacy body, col3 attach id realm HD body, col4 model '<name>.mdx', col5 texture '.blp',
col6 scale legacy, col7 scale HD) and loads Item\\ObjectComponents\\Collections\\<name>_<race code>_<m|f>.m2 for the wearer.
Eclipse's midnight_pieces.py --phase classic builds exactly those files (one rigid piece per limb region, 11 classic races x 2 sexes) and records
them in plan.json 'pieces' (attach / attachLegacy / model / texture / scale / bodies). This writes the rows (appended to the realm's own table,
ref\\realm_tables\\ItemDisplayInfoCollections.dbc) for every display whose pieces are built, and stages the texture links.
usage: export_collections.py            (writes out-full\\stage\\DBFilesClient\\ItemDisplayInfoCollections.dbc + links the piece textures)"""
import os, sys, json, struct, collections
sys.path.insert(0, r'E:\Bronzebeard\work\transmog\tools')
from dbcio import DBC
TM = r'E:\Bronzebeard\work\transmog'
OUT = TM + r'\out-full'
W = r'E:\Bronzebeard\external\Eclipse-DEV\work\bb'
BS = chr(92)
DISP_BASE = 2_000_000
ID_BASE = 1_000_000
P = json.load(open(W + r'\plan.json'))
base = DBC(TM + r'\ref\realm_tables\ItemDisplayInfoCollections.dbc')
strs = bytearray(base.strs)
cache = {}
def S(x):
    if not x:
        return 0
    if x in cache:
        return cache[x]
    off = len(strs); strs.extend(x.encode('utf-8') + bytes(1)); cache[x] = off
    return off
fbits = lambda f: struct.unpack('<I', struct.pack('<f', float(f)))[0]
rows = [list(r) for r in base.rows]
used_ids = {r[0] for r in rows}
nid = ID_BASE
stats = collections.Counter(); tex_links = set()
ZD = OUT + r'\stage\Item\ObjectComponents\Collections\EclipseBB'
RS = [a + '_' + g for a in ['hu', 'or', 'dw', 'ni', 'sc', 'ta', 'gn', 'tr', 'be', 'dr', 'go'] for g in 'mf']


def piece_size(model):
    """largest extent (m) of a piece over every race/sex file; 0 when none is built"""
    mx = 0.0
    for rs in RS:
        p = os.path.join(ZD, model + '_' + rs + '.m2')
        if not os.path.exists(p):
            continue
        b = open(p, 'rb').read(); nv, ov = struct.unpack_from('<II', b, 0x3C)
        if nv <= 5:
            continue
        v = [struct.unpack_from('<3f', b, ov + i * 48) for i in range(nv)]
        mx = max(mx, max(max(x[k] for x in v) - min(x[k] for x in v) for k in range(3)))
    return mx


# 2026-11-23 audit_piece_float/audit_cape_pieces: rigid conversions of retail skinned capes come out 2.9-5.8 m wide (a giant sheet);
# such back pieces are not exported (the classic cape texture still draws); a back display left with nothing is hidden by rebuild_itemsets
MAX_BACK = 2.0
oversize = []
for d, e in sorted(P.items(), key=lambda kv: int(kv[0])):
    if not isinstance(e, dict) or not e.get('ok') or not e.get('pieces_classic'):
        continue
    if e.get('slot') not in ('chest', 'legs', 'feet', 'hands', 'wrist', 'back', 'waist'):
        continue
    did = DISP_BASE + int(d)
    n = 0
    for p in e.get('pieces') or []:
        if p.get('retail_garment') or not p.get('bodies') or p.get('shared'):
            continue                      # the retail-body garment / the shared belt are not classic realm pieces
        model = (p.get('model') or '').replace('/', BS).split(BS)[-1]
        tex = (p.get('texture') or '').replace('/', BS).split(BS)[-1]
        if not model:
            continue
        if e.get('slot') == 'back' and piece_size(model) > MAX_BACK:
            if DISP_BASE + int(d) not in oversize:
                oversize.append(DISP_BASE + int(d))
            stats['back piece oversize dropped'] += 1
            continue
        while nid in used_ids:
            nid += 1
        used_ids.add(nid)
        rows.append([nid, did, int(p.get('attachLegacy') or 0), int(p['attach']), S('EclipseBB' + BS + model + '.mdx'),
                     S('EclipseBB' + BS + tex) if tex else 0, fbits(p.get('scaleLegacy') or 1.0), fbits(p.get('scale') or 1.0)])
        if tex:
            tex_links.add(tex)
        n += 1
    stats[e['slot']] += 1 if n else 0
    stats['rows'] += n
rows.sort(key=lambda r: r[0])
dst = OUT + r'\stage\DBFilesClient\ItemDisplayInfoCollections.dbc'
if os.path.exists(dst):
    os.remove(dst)
with open(dst, 'wb') as o:
    o.write(struct.pack('<4s4I', base.m, len(rows), base.fc, base.rs, len(strs)))
    for r in rows:
        o.write(struct.pack('<%dI' % base.fc, *r))
    o.write(bytes(strs))
print('ItemDisplayInfoCollections: %d rows (%d native + %d new)' % (len(rows), base.rc, len(rows) - base.rc), dict(stats), '| piece textures', len(tex_links))
json.dump(sorted(tex_links), open(TM + r'\ref\collection_textures.json', 'w'))
json.dump(oversize, open(TM + r'\ref\oversize_back_displays.json', 'w'))
print('back displays with an oversize piece dropped:', len(oversize))
