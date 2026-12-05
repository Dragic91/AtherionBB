"""stage_tools.py - bring a new Eclipse bb build into work\\transmog\\out-full\\stage WITHOUT touching the per-archive stage dirs
(stage_patch-ZYBT..ZYCA hold what 0.4.27/0.4.28 shipped). Everything new or changed goes into ONE new archive later (collect_new).

  python -I stage_tools.py sync        new build files (Eclipse work\\bb\\build\\Item + Interface) -> stage (copies)
  python -I stage_tools.py bounds      header bounds of the NEW m2 files cover their vertices (fix_bounds.py rule)
  python -I stage_tools.py links       piece textures -> Collections\\EclipseBB, buckle textures/models -> Waist\\EclipseBB,
                                       a ported body texture that exists for one sex only -> the other sex's name (retail: one
                                       entry serves both) -- stage only
  python -I stage_tools.py fill        every 3D piece row (ItemDisplayInfoCollections, ported) gets a model for each of the 22
                                       bodies: an invisible stand-in where retail's piece has none (fill_piece_races.py rule)
  python -I stage_tools.py collect <snapshot.json> <dst stage dir>
                                       every stage file new or changed since the snapshot + the 6 DBCs -> hard links in <dst>
Every command appends what it wrote to D:\\atherion-work\\wardrobe-sets\\logs\\stage_<cmd>.txt."""
import collections
import json
import math
import os
import re
import shutil
import struct
import sys

TM = r'E:\Bronzebeard\work\transmog'
OUT = os.path.join(TM, 'out-full')
STAGE = os.path.join(OUT, 'stage')
BUILD = r'E:\Bronzebeard\external\Eclipse-DEV\work\bb\build'
LOGS = os.path.join(os.environ.get('WARDROBE_SETS_OUT', r'D:\atherion-work\wardrobe-sets'), 'logs')
NEW_LIST = os.path.join(LOGS, 'stage_sync.txt')
BS = chr(92)
RACES = ['hu', 'or', 'dw', 'ni', 'sc', 'ta', 'gn', 'tr', 'be', 'dr', 'go']
TABLES = ('Item', 'ItemDisplayInfo', 'Appearances', 'ItemAppearances', 'ItemSet', 'ItemDisplayInfoCollections')


def log(cmd, lines):
    os.makedirs(LOGS, exist_ok=True)
    with open(os.path.join(LOGS, 'stage_%s.txt' % cmd), 'a', encoding='utf-8', newline='\n') as f:
        for x in lines:
            f.write(x + '\n')


def sync():
    new = []
    for sub in ('Item', 'Interface'):
        for root, _, fs in os.walk(os.path.join(BUILD, sub)):
            for fn in fs:
                s = os.path.join(root, fn)
                rel = os.path.join(sub, os.path.relpath(s, os.path.join(BUILD, sub)))
                low = rel.lower()
                if (os.sep + 'src' + os.sep) in low or low.endswith(os.sep + 'src'):
                    continue                       # converter intermediates, never shipped
                if not os.path.exists(os.path.join(STAGE, rel)):
                    new.append((s, rel))
    for s, rel in new:
        d = os.path.join(STAGE, rel)
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(s, d)
    log('sync', [rel for _, rel in new])
    print('new build files copied into stage:', len(new), '(%d MB)' % (sum(os.path.getsize(s) for s, _ in new) >> 20))


def new_files():
    return [l.strip() for l in open(NEW_LIST, encoding='utf-8') if l.strip()] if os.path.exists(NEW_LIST) else []


def bounds():
    st = collections.Counter()
    fixed = []
    for rel in new_files():
        if not rel.lower().endswith('.m2'):
            continue
        p = os.path.join(STAGE, rel)
        b = open(p, 'rb').read()
        if b[:4] != b'MD20':
            continue
        nv, ov = struct.unpack_from('<II', b, 0x3C)
        if nv == 0:
            continue
        vs = [struct.unpack_from('<3f', b, ov + i * 48) for i in range(nv)]
        lo = [min(v[k] for v in vs) for k in range(3)]
        hi = [max(v[k] for v in vs) for k in range(3)]
        far = max(math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2) for v in vs)
        bb = list(struct.unpack_from('<6f', b, 0xA0))
        rad = struct.unpack_from('<f', b, 0xB8)[0]
        if far == 0.0:
            nbb, nrad = [0.0] * 6, 0.0
        else:
            nbb = [min(bb[k], lo[k]) for k in range(3)] + [max(bb[3 + k], hi[k]) for k in range(3)]
            nrad = max(rad, far * 1.01) if rad < far else rad
        if nbb == bb and nrad == rad:
            st['ok'] += 1
            continue
        nb = bytearray(b)
        struct.pack_into('<6f', nb, 0xA0, *nbb)
        struct.pack_into('<f', nb, 0xB8, nrad)
        os.remove(p)
        open(p, 'wb').write(nb)
        st['fixed'] += 1
        fixed.append(rel)
    log('bounds', fixed)
    print('bounds of new models:', dict(st))


def _link(src, dst, out):
    if os.path.exists(dst):
        return
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    os.link(src, dst)
    out.append(os.path.relpath(dst, STAGE))


def links():
    out = []
    src_dir = os.path.join(STAGE, 'Item', 'ObjectComponents', 'EclipseBB')
    # 1. piece textures (export_collections writes ref\collection_textures.json)
    miss = 0
    for t in json.load(open(os.path.join(TM, 'ref', 'collection_textures.json'))):
        s = os.path.join(src_dir, t)
        if not os.path.exists(s):
            miss += 1; continue
        _link(s, os.path.join(STAGE, 'Item', 'ObjectComponents', 'Collections', 'EclipseBB', t), out)
    n1 = len(out)
    # 2. buckle textures + models (link_waist_z.py rule)
    P = json.load(open(r'E:\Bronzebeard\external\Eclipse-DEV\work\bb\plan.json'))
    wd = os.path.join(STAGE, 'Item', 'ObjectComponents', 'Waist', 'EclipseBB')
    for d, e in P.items():
        if not isinstance(e, dict) or e.get('slot') != 'waist' or not e.get('ok'):
            continue
        for pc in e.get('pieces') or []:
            if pc.get('shared') and pc.get('attach') == 53:
                t = (pc.get('texture') or '').replace('/', BS).split(BS)[-1]
                if t and os.path.exists(os.path.join(src_dir, t)):
                    _link(os.path.join(src_dir, t), os.path.join(wd, t), out)
    n2 = len(out) - n1
    # 3. one-sex ported body textures -> the other sex (fix_gender_tex.py rule), only for the new build's displays
    reg_dirs = os.path.join(STAGE, 'Item', 'TextureComponents')
    n3 = 0
    for rel in new_files():
        m = re.match(r'(?i)item\\texturecomponents\\(\w+)\\eclipsebb\\(.+)_([mf])\.blp$', rel)
        if not m:
            continue
        reg, stem, g = m.group(1), m.group(2), m.group(3).upper()
        d = os.path.join(reg_dirs, reg, 'EclipseBB')
        other = os.path.join(d, stem + '_' + ('F' if g == 'M' else 'M') + '.blp')
        uni = os.path.join(d, stem + '_U.blp')
        if os.path.exists(uni) or os.path.exists(other) or os.path.exists(other.replace('_F.blp', '_f.blp').replace('_M.blp', '_m.blp')):
            continue
        _link(os.path.join(STAGE, rel), other, out)
        n3 += 1
    log('links', out)
    print('links: piece textures %d (no source %d), buckle files %d, other-sex textures %d' % (n1, miss, n2, n3))


def fill():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import tsets
    d = tsets.DBC(os.path.join(STAGE, 'DBFilesClient', 'ItemDisplayInfoCollections.dbc'))
    item = tsets.DBC(os.path.join(STAGE, 'DBFilesClient', 'Item.dbc'))
    folder_of = {}
    inv_of_disp = {}
    for r in item.rows:
        inv_of_disp.setdefault(r[5], r[6])
    names = {}
    for r in d.rows:
        if r[0] < 1_000_000:
            continue
        m = d.s(r[4])
        if not m:
            continue
        si = tsets.SLOT_INDEX.get(inv_of_disp.get(r[1], 0))
        if si is None or si == 4:
            continue
        folder = tsets.SLOT_FOLDERS[si]
        names[(folder, m.replace('/', BS)[:-4])] = 1
    out = []
    per = collections.Counter()
    tm = os.path.join(STAGE, 'Item', 'ObjectComponents', 'Collections', 'EclipseBB', 'piece_invisible__sbinv.m2')
    ts = tm[:-3] + '00.skin'
    body, skin = open(tm, 'rb').read(), open(ts, 'rb').read()
    for folder, m in sorted(names):
        sub, _, base = m.rpartition(BS)
        dd = os.path.join(STAGE, 'Item', 'ObjectComponents', folder, sub)
        have = {f.lower() for f in os.listdir(dd)} if os.path.isdir(dd) else set()
        present = [rc for rc in RACES for g in 'mf' if (base + '_' + rc + '_' + g + '.m2').lower() in have]
        if not present:
            per['NO BODY AT ALL (not filled)'] += 1
            continue
        for rc in RACES:
            for g in 'mf':
                if (base + '_' + rc + '_' + g + '.m2').lower() in have:
                    continue
                for data, ext in ((body, '.m2'), (skin, '00.skin')):
                    p = os.path.join(dd, base + '_' + rc + '_' + g + ext)
                    open(p, 'wb').write(data)          # real copies: NTFS caps hard links at 1023
                    out.append(os.path.relpath(p, STAGE))
                per[rc + g] += 1
    log('fill', out)
    print('piece names', len(names), '| stand-ins written per body', dict(per))


def collect(snapshot, dst):
    snap = json.load(open(snapshot))
    if os.path.isdir(dst):
        raise SystemExit(dst + ' exists: remove it first')
    n = size = 0
    lst = []
    for root, _, fs in os.walk(STAGE):
        for f in fs:
            p = os.path.join(root, f)
            rel = os.path.relpath(p, STAGE)
            s = os.stat(p)
            old = snap.get(rel)
            if rel.lower().startswith('dbfilesclient' + BS):
                if f[:-4] not in TABLES:
                    continue
            elif old and old[0] == s.st_size and old[1] == s.st_mtime_ns:
                continue
            q = os.path.join(dst, rel)
            os.makedirs(os.path.dirname(q), exist_ok=True)
            os.link(p, q)
            n += 1
            size += s.st_size
            lst.append(rel)
    log('collect', lst)
    print('new archive stage: %d files, %.2f GiB -> %s' % (n, size / 2 ** 30, dst))


if __name__ == '__main__':
    cmd = sys.argv[1]
    {'sync': sync, 'bounds': bounds, 'links': links, 'fill': fill}.get(cmd, lambda: collect(sys.argv[2], sys.argv[3]))()
