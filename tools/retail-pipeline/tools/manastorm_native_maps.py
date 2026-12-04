#!/usr/bin/env python3
"""Manastorm S3 (main's decision 21:25): the open-world floors run on Ascension's own maps, not CoA's continent override.

Lists every segment on maps 821, 908 and 1760-1806 with CoA's enabled flag, its start teleport (CoA's game_tele: the
only coordinates either side holds; Manastorm.dbc has none: 9 words, no position), the map as Ascension's own Map.dbc
names it (directory = the WDT folder agent 2 compares against the continent's tiles), and whether CoA runs it on a
continent instead (runtime_map_override). Writes docs/manastorm/data/native_map_segments.tsv.

  python -I pipeline/tools/manastorm_native_maps.py
"""
import csv
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
DATA = HERE.parents[2] / 'docs' / 'manastorm' / 'data'
ASC = Path('D:/WOW FILE BITNO/Ascension DBC Bronzebeard')
COA = Path('E:/WOW COA COMPILE SOURCE AND GAME/CoA-MOJ-SERVER/Data/dbc')
csv.field_size_limit(1 << 30)


def unesc(s):
    return None if s == '\\N' else re.sub(r'\\(.)', lambda m: {'t': '\t', 'n': '\n'}.get(m.group(1), m.group(1)), s)


def read_tsv(p):
    with open(p, encoding='utf-8', newline='') as f:
        r = csv.reader(f, delimiter='\t', quoting=csv.QUOTE_NONE)
        h = next(r)
        return [dict(zip(h, (unesc(c) for c in row))) for row in r]


def maps(p):
    b = p.read_bytes()
    _, n, f, rs, ss = struct.unpack('<4s4I', b[:20])
    sb = b[20 + n * rs:]
    s = lambda o: sb[o:sb.index(bytes(1), o)].decode('utf-8', 'replace') if 0 < o < len(sb) else ''
    out = {}
    for i in range(n):
        u = struct.unpack_from(f'<{f}I', b, 20 + i * rs)
        out[u[0]] = (s(u[1]), u[2], s(u[5]))
    return out


def main():
    am, cm = maps(ASC / 'Map.dbc'), maps(COA / 'Map.dbc')
    cols = {r['table'].lower(): r['columns'].split(',') for r in read_tsv(DATA / 'table_columns.tsv')}
    tele = {}
    import json
    for r in read_tsv(DATA / 'areatriggers_teleports.tsv'):
        if r['table'].lower() == 'game_tele' and 'db' in (r['sources'] or '').split(';'):
            d = json.loads(r['data'])
            d = dict(zip(cols['game_tele'], d)) if isinstance(d, list) else d
            tele[d['id']] = d
    rows = []
    for s in read_tsv(DATA / 'custom_manastorm_segment.tsv'):
        if s['final'] != 'module':
            continue
        m = int(s['map_id'])
        if not (m in (821, 908) or 1760 <= m <= 1806):
            continue
        t = tele.get(s['start_game_tele_id'], {})
        a = am.get(m, ('', '', ''))
        rows.append([s['segment_id'], m, a[0], a[2], a[1], (cm.get(m) or ('',))[0], s['difficulty'], s['enabled'],
                     s['runtime_map_override_enabled'], s['runtime_map_id'], s['start_game_tele_id'], t.get('name'), t.get('map'),
                     t.get('position_x'), t.get('position_y'), t.get('position_z'), t.get('orientation')])
    with open(DATA / 'native_map_segments.tsv', 'w', encoding='utf-8', newline='\n') as f:
        f.write('\t'.join(['segment', 'native map', "Ascension Map.dbc directory (WDT folder)", "Ascension's name", 'instance type',
                           "CoA Map.dbc directory", 'track (0 normal, 2 endgame)', 'enabled in CoA', 'runtime override', 'runtime map',
                           'start game_tele', 'tele name', 'tele map', 'x', 'y', 'z', 'o']) + '\n')
        for r in rows:
            f.write('\t'.join('' if v is None else str(v) for v in r) + '\n')
    en = [r for r in rows if r[7] == '1']
    print(f'{len(rows)} segments on maps 821, 908, 1760-1806; {len(en)} enabled in CoA:')
    for r in en:
        print(' ', r[0], 'native', r[1], r[2], '|', r[3], '| CoA runs it on map', r[9], '| tele', r[10], r[11], 'map', r[12], r[13], r[14], r[15])
    return 0


if __name__ == '__main__':
    sys.exit(main())
