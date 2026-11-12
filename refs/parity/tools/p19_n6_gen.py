#!/usr/bin/env python3
"""P19.N6: npc_text / page_text restore SQL from the Bronzebeard (warcraft-reborn) npccache / pagetextcache.

Usage (WSL): python3 -I p19_n6_gen.py <dbdir with db_npc_text_differs.tsv + db_bct.tsv> <outdir>
The two DB files are SELECT exports of bb_world (npc_text rows of the 21 differing ids, and the broadcast_text rows
their BroadcastTextIDs point at). Nothing from refs-data is executed; the caches are read as TSV.
"""
import csv
import gzip
import os
import re
import struct
import sys

csv.field_size_limit(1 << 30)
DBD, OUT = sys.argv[1], sys.argv[2]
WCR = '/mnt/e/Bronzebeard/refs-data/hertigservices__ascension-data/cachedata/by-mode/warcraft-reborn'
TSV = '/mnt/e/Bronzebeard/repo/refs/parity/P19-gossip-pagetext.tsv'
SRCN = 'ascension-data/cachedata/by-mode/warcraft-reborn/npccache.tsv.gz'
SRCP = 'ascension-data/cachedata/by-mode/warcraft-reborn/pagetextcache.tsv.gz'


def read_cache(p):
    with gzip.open(p, 'rt', encoding='utf-8', errors='replace', newline='') as fh:
        rd = csv.DictReader(fh, delimiter='\t', quoting=csv.QUOTE_NONE)
        out = {}
        for n, r in enumerate(rd, start=2):
            r['_row'] = n
            out[r['entry']] = r
        return out


def read_tsv(p):
    with open(p, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh, delimiter='\t', quoting=csv.QUOTE_NONE))


def txt(v):
    """parity.py normalisation (what counts as the same text)."""
    v = (v or '').replace('\\n', '\n').replace('\r', '')
    v = re.sub(r'\$[bB]', ' ', v)
    v = re.sub(r'\$([A-Za-z])', lambda m: '$' + m.group(1).lower(), v)
    v = v.replace('’', "'").replace('‘', "'").replace('“', '"').replace('”', '"').replace('…', '...')
    return re.sub(r'\s+', ' ', v).strip()


def q(v):
    return "'" + v.replace('\\', '\\\\').replace("'", "\\'").replace('\r', '\\r').replace('\n', '\\n') + "'"


def num(v, f=False):
    v = (v or '0').strip() or '0'
    return repr(float(v)) if f else str(int(float(v)))


def wdb_records(path):
    """Records of a merged 3.3.5a .wdb (24-byte header, then entry/size/data), read as data."""
    b = gzip.open(path, 'rb').read()
    off = 24
    while off + 8 <= len(b):
        eid, size = struct.unpack_from('<II', b, off)
        off += 8
        if eid == 0 and size == 0:
            break
        yield eid, b[off:off + size]
        off += size


def cstr(d, o):
    e = d.index(b'\0', o)
    return d[o:e].decode('utf-8', 'replace'), e + 1


def wdb_npc(d):
    o, out = 0, {}
    for i in range(8):
        o += 4  # probability (taken from the TSV)
        out[f'text{i}_0'], o = cstr(d, o)
        out[f'text{i}_1'], o = cstr(d, o)
        o += 28  # language + 3 emote pairs (taken from the TSV)
    return out


def wdb_page(d):
    return {'Text': cstr(d, 0)[0]}


NC = read_cache(f'{WCR}/npccache.tsv.gz')
PC = read_cache(f'{WCR}/pagetextcache.tsv.gz')
# The TSV export flattens the line breaks the server sent ("\r\n") into spaces. The merged .wdb of the same mode keeps
# them, so its strings are used wherever they are the same text as the TSV row after whitespace normalisation.
WDB_RAW = '/mnt/e/Bronzebeard/refs-data/hertigservices__ascension-data/cachedata/wdb/warcraft-reborn'
RAWUSE = {'npc': 0, 'page': 0, 'tsv_only': []}
for kind, cache, fname, fn in (('npc', NC, 'npccache', wdb_npc), ('page', PC, 'pagetextcache', wdb_page)):
    for eid, d in wdb_records(f'{WDB_RAW}/{fname}.wdb.gz'):
        c = cache.get(str(eid))
        if not c:
            continue
        for f, v in fn(d).items():
            if txt(v) == txt(c[f]):
                if v != c[f]:
                    c[f] = v
                    RAWUSE[kind] += 1
            else:
                RAWUSE['tsv_only'].append((kind, eid, f))
rows = read_tsv(TSV)
missing = sorted({int(r['id']) for r in rows if r['kind'] == 'missing' and r['field'] == 'npc_text'})
differs = sorted({int(r['id']) for r in rows if r['kind'] == 'differs' and r['field'] not in ('page_text.Text', 'NextPageID')})
pmiss = sorted({int(r['id']) for r in rows if r['kind'] == 'missing' and r['field'] == 'page_text'})
pdiff = sorted({int(r['id']) for r in rows if r['kind'] == 'differs' and r['field'] in ('page_text.Text', 'NextPageID')})
db = {r['ID']: r for r in read_tsv(f'{DBD}/db_npc_text_differs.tsv')}
bct = {r['ID']: r for r in read_tsv(f'{DBD}/db_bct.tsv')}
assert (len(missing), len(differs), len(pmiss), len(pdiff)) == (285, 21, 7, 1), (len(missing), len(differs), len(pmiss), len(pdiff))


def slot_cols(i):
    return [f'text{i}_0', f'text{i}_1', f'BroadcastTextID{i}', f'lang{i}', f'Probability{i}'] + [f'em{i}_{k}' for k in range(6)]


def slot_vals(c, i, bcid):
    return ([q(c[f'text{i}_0']), q(c[f'text{i}_1']), str(bcid), num(c[f'lang{i}']), num(c[f'Probability{i}'], True)]
            + [num(c[f'em{i}_{k}']) for k in range(6)])


def hdr(title, src):
    return (f'-- P19.N6 {title}\n'
            f'-- Source: Bronzebeard client caches, mode warcraft-reborn ({src}); the row number is given per record. Line\n'
            '-- breaks ("\\r\\n", flattened to spaces in that TSV) come from the same mode\'s merged cachedata/wdb/warcraft-reborn .wdb.\n'
            '-- Fixes refs/parity/P19-gossip-pagetext.tsv rows of the same ids (the TSV lists each with its source_row).\n'
            '-- Generated by refs/parity/tools/p19_n6_gen.py; idempotent (DELETE+INSERT or UPDATE by primary key).\n')


os.makedirs(OUT, exist_ok=True)
allcols = ['ID'] + sum((slot_cols(i) for i in range(8)), [])
with open(f'{OUT}/rev_20261116_19_bb_p19_n6_01_npc_text_restore.sql', 'w', encoding='utf-8', newline='\n') as fh:
    fh.write(hdr('restore the 285 npc_text records live Bronzebeard sent that bb_world lacks (kind missing)', SRCN))
    fh.write('-- The client cache does not record BroadcastTextID (the server never sends it), so each restored row carries the\n'
             '-- text itself with BroadcastTextID 0, which QueryHandler sends unchanged. No gossip_menu row references these ids\n'
             '-- and no cache records which NPC showed them, so none is attached here (open items in P19-N16-done.tsv).\n')
    fh.write(f"DELETE FROM `npc_text` WHERE `ID` IN ({','.join(map(str, missing))});\n")
    fh.write(f"INSERT INTO `npc_text` (`{'`,`'.join(allcols)}`) VALUES\n")
    vals = []
    for e in missing:
        c = NC[str(e)]
        v = [str(e)] + sum((slot_vals(c, i, 0) for i in range(8)), [])
        vals.append((f"({','.join(v)})", c['_row']))
    for k, (v, r) in enumerate(vals):
        fh.write(f"{v}{';' if k == len(vals) - 1 else ','} -- npccache row {r}\n")

with open(f'{OUT}/rev_20261116_19_bb_p19_n6_02_npc_text_live_wording.sql', 'w', encoding='utf-8', newline='\n') as fh:
    fh.write(hdr('the 21 npc_text records whose sent text differs from what live Bronzebeard sent (kind differs)', SRCN))
    fh.write('-- Each differing slot is rewritten from the cache (text, language, probability, emotes). Its BroadcastTextID is kept\n'
             '-- only where that broadcast_text already gives the live wording; otherwise it is set to 0, because QueryHandler.cpp\n'
             '-- sends broadcast_text in preference to the npc_text columns.\n')
    for e in differs:
        c, d = NC[str(e)], db[str(e)]
        sets = []
        for i in range(8):
            b = bct.get(d[f'BroadcastTextID{i}'])
            s0, s1 = (b['MaleText'], b['FemaleText']) if b else (d[f'text{i}_0'], d[f'text{i}_1'])
            s0, s1 = (s0 or s1), (s1 or s0)
            same = txt(c[f'text{i}_0']) == txt(s0) and txt(c[f'text{i}_1']) == txt(s1)
            other = [num(c[f'lang{i}']) == num(d[f'lang{i}'])] + [num(c[f'em{i}_{k}']) == num(d[f'em{i}_{k}']) for k in range(6)]
            if same and all(other):
                continue
            keep = d[f'BroadcastTextID{i}'] if (b and same) else '0'
            for col, val in zip(slot_cols(i), slot_vals(c, i, keep)):
                sets.append(f'`{col}`={val}')
        if sets:
            fh.write(f"-- npc_text {e}: npccache row {c['_row']}\nUPDATE `npc_text` SET {', '.join(sets)} WHERE `ID`={e};\n")

with open(f'{OUT}/rev_20261116_19_bb_p19_n6_03_page_text_restore.sql', 'w', encoding='utf-8', newline='\n') as fh:
    fh.write(hdr('restore the 7 missing page_text records and the 1 differing one (kinds missing / differs)', SRCP))
    fh.write('-- 7020-7025 are the pages of the Blighthollow Guard Logbook (item 650200, whose PageText is already 7020).\n'
             '-- 20030 is the Memorial Plaque (gameobject 255078, type 9, Data0 20030 in the gameobject cache); bb_world has no\n'
             '-- template for that object (batch G1), so the page waits for it. 2461 is the Rune-Inscribed Parchment (item 9568).\n')
    ids = pmiss + pdiff
    fh.write(f"DELETE FROM `page_text` WHERE `ID` IN ({','.join(map(str, ids))});\n")
    fh.write('INSERT INTO `page_text` (`ID`,`Text`,`NextPageID`) VALUES\n')
    pv = [f"({e},{q(PC[str(e)]['Text'])},{num(PC[str(e)]['NextPageId'])})" for e in ids]
    fh.write(',\n'.join(pv) + ';\n')
    fh.write('-- pagetextcache rows: ' + ', '.join(f"{e}={PC[str(e)]['_row']}" for e in ids) + '\n')
print('ok', len(missing), len(differs), len(pmiss), len(pdiff), 'raw line breaks restored:', RAWUSE['npc'], RAWUSE['page'],
      'wdb text differs from tsv (tsv kept):', len(RAWUSE['tsv_only']), RAWUSE['tsv_only'][:10])
