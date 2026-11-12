"""P19.N4/N5 shared loaders (read-only on every input).

Inputs: the live Bronzebeard creature/quest caches (ascension-data, source #1), Questie-X Bronzebeard (#3), the client
DataDir DBCs, a SELECT-only bb_world export (export_db.sh), the stock ACDB base dump and the CoA exiles-db table export
(#9, SECONDARY: level/faction of Ascension-custom NPCs only).
"""
import collections
import csv
import gzip
import json
import math
import os
import re
import struct
import sys

csv.field_size_limit(1 << 30)
TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
from luatable import parse_assignment, lst  # noqa: E402

WORK = os.environ.get('P19N45', '/home/bronzebeard/p19n45')
DB = os.environ.get('P19N45_DB', WORK + '/live/db/')
DBC = '/home/bronzebeard/bb-runtime/run/data/dbc/'
REFS = '/mnt/e/Bronzebeard/refs-data'
WCR = REFS + '/hertigservices__ascension-data/cachedata/by-mode/warcraft-reborn'
QX = REFS + '/Xurkon__Questie-X-AscensionDB'
EXILES = REFS + '/hertigservices__exiles-db-export/tables/tables'
ACDB = '/mnt/e/Bronzebeard/repo/core/azerothcore-wotlk-coa/data/sql/base/db_world'
PARITY = '/mnt/e/Bronzebeard/repo/refs/parity'
SRC_CC = 'ascension-data/cachedata/by-mode/warcraft-reborn/creaturecache.tsv.gz'
SRC_QC = 'ascension-data/cachedata/by-mode/warcraft-reborn/questcache.tsv.gz'
SRC_QN = 'Questie-X-AscensionDB/Bronzebeard/AscensionNpcDB.lua'
SRC_EX = 'ascension-data supplemental/exiles-db-export 2026-09-13 tables/creature.csv.gz (CoA, SECONDARY)'
BS = chr(92)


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


def dbc(name):
    b = open(DBC + name, 'rb').read()
    _, cnt, f, rs, ss = struct.unpack_from('<4s4I', b, 0)
    strings = b[20 + cnt * rs:]
    rows = [(struct.unpack_from('<%dI' % f, b, 20 + i * rs), struct.unpack_from('<%df' % f, b, 20 + i * rs)) for i in range(cnt)]
    return rows, strings


def dbc_str(strings, off):
    e = strings.find(b'\0', off)
    return strings[off:e].decode('utf-8', 'replace')


def rd(t, d=None):
    f = open((d or DB) + t + '.tsv', encoding='utf-8', errors='replace')
    h = f.readline().rstrip('\n').split('\t')
    for line in f:
        p = line.rstrip('\n').split('\t')
        if len(p) == len(h):
            yield dict(zip(h, p))


def cols(t, d=None):
    return open((d or DB) + t + '.tsv', encoding='utf-8').readline().rstrip('\n').split('\t')


def cache(name):
    out = {}
    with gzip.open(f'{WCR}/{name}.tsv.gz', 'rt', encoding='utf-8', errors='replace', newline='') as fh:
        for i, r in enumerate(csv.DictReader(fh, delimiter='\t', quoting=csv.QUOTE_NONE), start=2):
            r['_row'] = i
            out[r['entry']] = r
    return out


def exiles(table):
    with gzip.open(f'{EXILES}/{table}.csv.gz', 'rt', encoding='utf-8', newline='') as fh:
        yield from csv.DictReader(fh)


def questie_npcs():
    t = open(f'{QX}/Bronzebeard/AscensionNpcDB.lua', encoding='utf-8', errors='replace').read()
    data = parse_assignment(t, 'AscensionDB.npcData = AscensionDB.npcData or {')
    lines = {}
    for k in data:
        m = re.search(r'^\s*\[%d\]\s*=' % k, t, re.M)
        lines[k] = t.count('\n', 0, m.start()) + 1 if m else ''
    return data, lines


def sql_rows(path):
    """Rows of a mysqldump INSERT (one '(...)' per line) as lists of python values (str/None)."""
    out = []
    with open(path, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            if not line.startswith('('):
                continue
            s = line.rstrip().rstrip(',;')
            assert s[0] == '(' and s[-1] == ')', s[:80]
            s = s[1:-1]
            vals, i, cur, q = [], 0, [], False
            while i < len(s):
                ch = s[i]
                if q:
                    if ch == BS:
                        cur.append(s[i + 1]); i += 2; continue
                    if ch == "'":
                        if i + 1 < len(s) and s[i + 1] == "'":
                            cur.append("'"); i += 2; continue
                        q = False; i += 1; continue
                    cur.append(ch); i += 1; continue
                if ch == "'":
                    q = True; i += 1; continue
                if ch == ',':
                    v = ''.join(cur).strip(); vals.append(None if v == 'NULL' else v); cur = []; i += 1; continue
                if ch == ' ' and not cur:  # "a, b" style lists
                    i += 1; continue
                cur.append(ch); i += 1
            v = ''.join(cur).strip(); vals.append(None if v == 'NULL' else v)
            out.append(vals)
    return out


STOCK_CT_COLS = ['entry', 'difficulty_entry_1', 'difficulty_entry_2', 'difficulty_entry_3', 'KillCredit1', 'KillCredit2', 'name',
                 'subname', 'IconName', 'gossip_menu_id', 'minlevel', 'maxlevel', 'exp', 'faction', 'npcflag', 'speed_walk',
                 'speed_run', 'speed_swim', 'speed_flight', 'detection_range', 'rank', 'dmgschool', 'DamageModifier',
                 'BaseAttackTime', 'RangeAttackTime', 'BaseVariance', 'RangeVariance', 'unit_class', 'unit_flags', 'unit_flags2',
                 'dynamicflags', 'family', 'type', 'type_flags', 'lootid', 'pickpocketloot', 'skinloot', 'PetSpellDataId',
                 'VehicleId', 'mingold', 'maxgold', 'AIName', 'MovementType', 'HoverHeight', 'HealthModifier', 'ManaModifier',
                 'ArmorModifier', 'ExperienceModifier', 'RacialLeader', 'movementId', 'RegenHealth', 'CreatureImmunitiesId',
                 'flags_extra', 'ScriptName', 'VerifiedBuild']


def stock_templates():
    out = {}
    for v in sql_rows(ACDB + '/creature_template.sql'):
        assert len(v) == len(STOCK_CT_COLS), len(v)
        out[v[0]] = dict(zip(STOCK_CT_COLS, v))
    return out


def norm_name(s):
    return re.sub(r'\s+', ' ', (s or '').replace('’', "'")).strip().lower()


def quest_nodes():
    """quest id -> (turn-in node (map,x,y,z) or None, [objective nodes]) from the client's QuestSuperTrack/SuperTrack."""
    st = {i[0]: (i[1], fl[2], fl[3], fl[4]) for i, fl in dbc('SuperTrack.dbc')[0]}
    out = {}
    for i, _ in dbc('QuestSuperTrack.dbc')[0]:
        q = str(i[1])
        end = st.get(i[82]) if i[82] else None
        objs = [(v, st[v]) for v in i[2:82] if v and v in st]
        out[q] = (i[82], end, objs)
    return out


def display_ids():
    rows, _ = dbc('CreatureDisplayInfo.dbc')
    return {r[0][0] for r in rows}
