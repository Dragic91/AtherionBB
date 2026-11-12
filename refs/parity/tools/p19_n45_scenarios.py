#!/usr/bin/env python3
"""P19.N4/N5 scenarios. Usage: p19_n45_scenarios.py <scenario dir> [--probe]

1. bb-P19-N45-creature-query-matches-cache: data check. Every template this batch adds answers CMSG_CREATURE_QUERY with
   the live Bronzebeard creature-cache row (name, subname, IconName, type, family, rank, KillCredit, displays,
   Health/Mana multiplier), plus the kill credit the batch restores on Atal'zul 67532.
2. bb-P19-N45-new-creatures-in-game: a sample of the new elites, rares, a boss, normal mobs and NPCs exist in game
   (summoned as world creatures), with the cache rank and the health base x cache multiplier gives, and the faction
   the named source gives (attackable or not); the world-boss Heroic of Atal'zul picks the cached difficulty
   template 267532 through the new difficulty_entry_2.
--probe writes an exploratory copy that records instead of asserting (health is read, not compared).
"""
import sys
sys.path.insert(0, '/mnt/e/Bronzebeard/repo/refs/parity/tools')
from p19_n45_common import *  # noqa
from p19_n23_health import create_health, multiplier, scaled  # noqa

OUT = sys.argv[1]
PROBE = '--probe' in sys.argv
CC = cache('creaturecache')
DEC = json.load(open(WORK + '/decisions.json'))
SQLD = WORK + '/sql/'
cls = {(int(r['level']), int(r['class'])): r for r in rd('creature_classlevelstats')}

# the rows as written by p19_n45_gen.py (parse the INSERTs back, so the check follows the SQL, not a second derivation)
CT_COLS = cols('creature_template')
written, models = {}, collections.defaultdict(list)
for f in sorted(os.listdir(SQLD)):
    t = open(SQLD + f, encoding='utf-8').read()
    tmp = WORK + '/_rows.tmp'
    rows = []
    for line in t.split('\n'):
        if line.startswith('INSERT INTO `creature_template` ('):
            rows.append('(' + line.split(') VALUES (', 1)[1].rstrip(';'))
        elif re.match(r'^\(\d+, \d+, \d+, [\d.]+, 1, 0\)[,;]$', line) and 'creature_template_model' in t:
            e, i, m = line[1:].split(', ')[:3]
            models[e].append(int(m))
    open(tmp, 'w', encoding='utf-8').write('\n'.join(rows) + '\n')
    for v in sql_rows(tmp):
        written[v[0]] = dict(zip(CT_COLS, v))


def dump(name, sc):
    with open(os.path.join(OUT, name + '.json'), 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(sc, fh, indent=2, ensure_ascii=False)
        fh.write('\n')


def expect_of(e):
    w = written[e]
    x = {'name': w['name'], 'subname': w['subname'] or '', 'icon_name': w['IconName'] or '', 'type': int(w['type']),
         'family': int(w['family']), 'rank': int(w['rank']), 'kill_credit1': int(w['KillCredit1']),
         'kill_credit2': int(w['KillCredit2']), 'models': models[e], 'health_modifier': float(w['HealthModifier']),
         'mana_modifier': float(w['ManaModifier'])}
    c = CC[e]
    assert x['name'] == c['name'] and x['rank'] == int(n(c['rank'])) and x['type'] == int(n(c['type'])), e
    return x


# ------------------------------------------------------------------ 1. data check
ents = sorted(written, key=int)
steps = [{'action': 'wait', 'ms': 1000}]
for e in ents + ['67532']:
    steps.append({'action': 'client_packet', 'label': f'CMSG_CREATURE_QUERY {e}', 'actor': 'p', 'opcode': 96,
                  'fields': [{'u32': int(e)}, {'u64': 0}], 'consumed': False})
for e in ents:
    steps.append({'action': 'assert', 'label': f"{e} {CC[e]['name']} matches the Bronzebeard creature cache row {CC[e]['_row']}",
                  'actor': 'p', 'metric': 'creature_query_mismatches', 'entry': int(e), 'expect': expect_of(e), 'equals': 0,
                  'within_ms': 5000})
steps.append({'action': 'assert', 'label': "67532 Atal'zul, the Soulreaver credits 7529 (KillCredit1, cache row "
                                           f"{CC['67532']['_row']}; the target template is new)", 'actor': 'p',
              'metric': 'creature_query_mismatches', 'entry': 67532, 'expect': {'kill_credit1': 7529}, 'equals': 0, 'within_ms': 5000})
dump('bb-P19-N45-creature-query-matches-cache', {
    'schema': 1,
    'name': 'Bronzebeard P19.N4/N5 data check: the new creature templates answer like the live Bronzebeard cache',
    'contract': [
        'Drift guard for refs/parity/P19-creatures.tsv kind=missing (P19.N4/N5). rev_20261116_45_bb_p19_n45_01-03 add',
        f'{len(ents)} creature templates the live Bronzebeard creature cache has and our DB lacked. For each the client sends',
        'CMSG_CREATURE_QUERY and the SMSG_CREATURE_QUERY_RESPONSE must equal the warcraft-reborn cache row: name, subname,',
        'IconName, type, family, rank, KillCredit1/2 (without self or missing targets), the displays the client has, and',
        'the Health/Mana multipliers. Without the templates the server answers nothing and every case fails. The kill',
        "credit 67532 -> 7529 that P19.N2 had to leave open (no target template) is checked too."],
    'timeout_ms': 300000,
    'players': [{'id': 'p', 'race': 1, 'class': 1, 'level': 60}],
    'steps': steps})

# ------------------------------------------------------------------ 2. in game
SAMPLES = [  # entry, what it shows
    ('64601', 'world boss (rank 3), stock-named Azuregos copy'),
    ('80629', 'elite (rank 1) humanoid, hostile'),
    ('427501', 'elite (rank 1) beast'),
    ('666998', 'elite (rank 1) friendly NPC'),
    ('148047', 'normal dragonkin'),
    ('312705', 'normal Horde guard'),
    ('110296', 'difficulty template (rank 3) of Vaelan 10296'),
]
FRIENDLY = {'666998', '110296'}  # faction 35 (stock Finkle Einhorn 10776 / base entry Vaelan 10296)
steps = [{'action': 'wait', 'ms': 1000},
         {'action': 'set_phase', 'label': 'Join world phase 1, where the shrines and bosses are spawned', 'actor': 'p', 'value': 1},
         {'action': 'set_health', 'actor': 'p', 'value': 50000000, 'maximum': 50000000}]
rows = []
for e, what in SAMPLES:
    w = written[e]
    lv = int(w['minlevel'])
    assert lv == int(w['maxlevel']), e
    base = int(cls[(lv, int(w['unit_class']))]['basehp' + str(min(2, int(w['exp'])))])
    raw = create_health(base, float(w['HealthModifier']))
    mult = multiplier(0, lv, set())  # summoned on map 0: CoA world scaling 1.17 + 0.013 x level (creature_scaling on)
    hp = scaled(raw, mult)
    rows.append((e, w['name'], lv, base, w['HealthModifier'], raw, round(mult, 4), hp))
    steps += [
        {'action': 'summon', 'label': f"Summon {w['name']} {e} ({what}) as a world creature", 'actor': 'p', 'entry': int(e),
         'as': 'c' + e, 'distance': 6, 'unowned': True},
        {'action': 'assert', 'label': f"{w['name']} {e} exists", 'actor': 'p', 'metric': 'nearby_creature_count', 'entry': int(e),
         'min': 1, 'max': 1, 'within_ms': 3000},
        {'action': 'assert', 'label': (f"DISCRIMINATING: {w['name']} has {hp} health = level {lv} base {base} x cache HealthModifier "
                                       f"{w['HealthModifier']} = {raw}, x CoA world scaling {mult:.3f}") if not PROBE else f'PROBE health {e}',
         'actor': 'p', 'metric': 'nearby_creature_max_health', 'entry': int(e),
         **({'min': hp - 1, 'max': hp + 1} if not PROBE else {'min': -1e12, 'max': 1e12}), 'within_ms': 3000},
        {'action': 'client_packet', 'label': f'CMSG_CREATURE_QUERY {e}', 'actor': 'p', 'opcode': 96,
         'fields': [{'u32': int(e)}, {'u64': 0}], 'consumed': False},
        {'action': 'assert', 'label': f"... and the client is told rank {w['rank']} (cache row {CC[e]['_row']})", 'actor': 'p',
         'metric': 'creature_query_rank', 'entry': int(e), 'equals': int(w['rank']), 'within_ms': 5000},
        {'action': 'assert', 'label': f"... faction {w['faction']}: {'friendly' if e in FRIENDLY else 'hostile'} to an "
                                      "Alliance player" if not PROBE else f'PROBE can_attack {e}',
         'actor': 'p', 'metric': 'nearby_creature_can_attack', 'entry': int(e),
         **({'equals': 0 if e in FRIENDLY else 1} if not PROBE else {'min': -5, 'max': 5}), 'within_ms': 3000},
        {'action': 'wait', 'ms': 200},
    ]
# Atal'zul world-boss map: Heroic (raid difficulty 2) picks difficulty_entry_2 = 267532
steps += [
    {'action': 'teleport', 'label': 'Go to the Shrine of Atal\'zul in the Eastern Plaguelands', 'actor': 'p', 'map': 0,
     'x': 3356.02, 'y': -4844.59, 'z': 168.438},
    {'action': 'wait', 'ms': 1500},
    {'action': 'raid_difficulty_packet', 'actor': 'p', 'value': 2},
    {'action': 'wait', 'ms': 500}]
for m in ('m1', 'm2', 'm3', 'm4', 'm5'):
    steps.append({'action': 'group', 'actor': 'p', 'target': m})
steps += [
    {'action': 'wait', 'ms': 500},
    {'action': 'teleport', 'actor': 'p', 'map': 0, 'x': 3356.02, 'y': -4844.59, 'z': 168.438},
    {'action': 'wait', 'ms': 1500},
    {'action': 'use_nearby_gameobject', 'actor': 'p', 'entry': 9610004},
    {'action': 'gossip_select', 'actor': 'p', 'option': 0, 'label': "Challenge Atal'zul, the Soulreaver"},
    {'action': 'assert', 'label': 'the shrine takes the raid into map 890', 'actor': 'p', 'metric': 'map_id', 'equals': 890, 'within_ms': 8000},
    {'action': 'assert', 'label': '... on Heroic', 'actor': 'p', 'metric': 'map_difficulty', 'equals': 2},
    {'action': 'teleport', 'label': "Walk up to Atal'zul (spawn 9780104)", 'actor': 'p', 'map': 890, 'x': 3300.0, 'y': -4844.6, 'z': 168.7},
    {'action': 'wait', 'ms': 1500},
    {'action': 'assert', 'label': ("DISCRIMINATING: on Heroic Atal'zul uses the cached difficulty template 267532 \"Atal'zul, the "
                                   "Soulreaver (2)\" (before: 67532, no difficulty entry)") if not PROBE else 'PROBE template',
     'actor': 'p', 'metric': 'nearby_creature_template', 'entry': 67532,
     **({'equals': 267532} if not PROBE else {'min': -1, 'max': 1e9}), 'within_ms': 5000}]
dump(('PROBE-' if PROBE else '') + 'bb-P19-N45-new-creatures-in-game', {
    'schema': 1,
    'name': ('PROBE ' if PROBE else '') + 'Bronzebeard P19.N4/N5: new creatures exist in game with the live rank, health and faction',
    'contract': [
        'rev_20261116_45_bb_p19_n45_01-03 add the creature templates the live Bronzebeard cache has and our DB lacked',
        '(level/faction from a named source). A world boss, three elites, two normal creatures and a difficulty template',
        'are summoned as world creatures: each exists, has ceil(level base health x cache HealthModifier) x CoA world',
        'scaling (1.17 + 0.013 x level, creature_scaling on) health, the'
        'client is told the cache rank, and the faction source makes it attackable (hostile) or not (friendly NPC). On',
        "Atal'zul's world-boss map, Heroic now picks the cached template 267532 through the new difficulty_entry_2",
        '(rev_..._04; the core takes a difficulty template only through the base entry, Creature::InitEntry).'],
    'creature_scaling': True,
    'timeout_ms': 240000,
    'location': {'map': 0, 'x': -8914.0, 'y': -133.0, 'z': 80.6},
    'players': [{'id': 'p', 'race': 1, 'class': 1, 'level': 60}] + [{'id': m, 'race': 1, 'class': 1, 'level': 60}
                                                                     for m in ('m1', 'm2', 'm3', 'm4', 'm5')],
    'steps': steps})
for r in rows:
    print('sample', r)
print('data check entries', len(ents))
