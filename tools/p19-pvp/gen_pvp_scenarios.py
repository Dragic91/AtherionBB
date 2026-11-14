#!/usr/bin/env python3
"""P19 PvP: write the gameplay scenarios that prove the Bronzebeard PvP restoration in game.

Usage (WSL):  python3 -I gen_pvp_scenarios.py <CoA checkout> <DataDir/dbc>

Writes apps/coa-gameplay-test/scenarios/bb-p19-pvp-*.json. Winter Warsong Gulch is derived from the shipped Twin
Peaks scenario (same flag rules) with the Warsong Gulch coordinates; the rest is built here. Arena start points come
from the client WorldSafeLocs.dbc.
"""
import copy
import json
import struct
import sys

sys.path.insert(0, __file__.rsplit('/', 1)[0])
from gen_pvp_sql import ARENAS, load_dbc, as_float  # noqa: E402

LOCATION_SW = {'map': 0, 'x': -8809.6, 'y': 625.0, 'z': 94.979, 'o': 2.1}
SETTLE = {'action': 'wait', 'label': 'Let login scripts settle', 'ms': 3000}


def join(actor, bg_type, label):
    return {'action': 'client_packet', 'label': label, 'actor': actor, 'opcode': 750, 'consumed': False,
            'fields': [{'u64': 0}, {'u32': bg_type}, {'u32': 0}, {'u8': 0}]}


def accept(actor, label, bg_type=None):
    bg_field = {'invited_battleground_type': actor} if bg_type is None else {'u32': bg_type}
    return {'action': 'client_packet', 'label': label, 'actor': actor, 'opcode': 725, 'consumed': False,
            'fields': [{'u8': 0}, {'u8': 0}, bg_field, {'u8': 144}, {'u8': 31}, {'u8': 1}]}


def leave(actor, bg_type, label):
    return {'action': 'client_packet', 'label': label, 'actor': actor, 'opcode': 737, 'consumed': False,
            'fields': [{'u8': 0}, {'u8': 0}, {'u32': bg_type}, {'u8': 0}, {'u8': 0}]}


def check(actor, metric, label, **kw):
    return {'action': 'assert', 'label': label, 'actor': actor, 'metric': metric, **kw}


def player(pid, race, level=60):
    return {'id': pid, 'race': race, 'class': 1, 'level': level, 'expansion': 0}


def write(root, key, scenario):
    path = f'{root}/apps/coa-gameplay-test/scenarios/{key}.json'
    with open(path, 'w', newline='\n') as handle:
        json.dump(scenario, handle, indent=2)
        handle.write('\n')


def winter_warsong_gulch(root):
    tp = json.load(open(f'{root}/apps/coa-gameplay-test/scenarios/bb-e06-twin-peaks-flag-capture-win.json'))
    swap = {(2117.637, 191.6823, 44.05199): (1540.423, 1481.325, 351.8284),   # Alliance flag stand
            (2119.637, 191.6823, 44.05199): (1542.423, 1481.325, 351.8284),   # beside it (dropped flag)
            (1578.337, 344.0451, 2.418409): (916.0226, 1434.405, 345.413)}    # Horde flag stand
    steps = []
    for step in tp['steps']:
        step = copy.deepcopy(step)
        if step.get('metric') == 'zone_id':
            continue  # the winter map reuses the original zone ids; the map id is what identifies it
        if step['action'] == 'teleport':
            step['map'] = 1682
            key = (step['x'], step['y'], step['z'])
            step['x'], step['y'], step['z'] = swap[key]
        if step.get('metric') == 'map_id' and step.get('equals') == 726:
            step['equals'] = 1682
        for field in step.get('fields', []):
            if field.get('u32') == 108:
                field['u32'] = 35
        label = step.get('label', '')
        step['label'] = (label.replace('Twin Peaks (108)', 'Winter Warsong Gulch (35)')
                         .replace('Twin Peaks (map 726)', 'Winter Warsong Gulch (map 1682)')
                         .replace('Twin Peaks', 'Winter Warsong Gulch')
                         .replace('Wildhammer flag room', 'Silverwing flag room')
                         .replace('Dragonmaw flag room', 'Warsong flag room'))
        steps.append(step)
        if step['action'] == 'release_spirit':
            steps.append(check('horde', 'map_id', 'The released Horde player stays on the winter map: its own graveyards '
                               '(WorldSafeLocs 5974-5977), not Warsong Gulch map 489', equals=1682, within_ms=5000))
        if step.get('label', '').startswith('The Horde player gets the same final scoreboard'):
            steps.append(check('alliance', 'honor_points', 'The winners are paid the Warsong Gulch win honor', min=1,
                               within_ms=10000))
    tp['steps'] = steps
    tp['name'] = ('Bronzebeard P19 PvP: Winter Warsong Gulch queues, plays the Warsong Gulch flag rules on map 1682 '
                  'and ends at three captures')
    tp['contract'] = [
        'Winter Warsong Gulch (BattlemasterList 35, map 1682 "WSGWinter") was a Bronzebeard battleground next to the',
        'original (alpha article 484; the client gives it the Warsong Gulch WorldSafeLocs coordinates as 5974-5977 and',
        'the Warsong Gulch score frame in WorldStateUI). Level-60 Classic players queue through CMSG_BATTLEMASTER_JOIN',
        'for 35 and enter map 1682 on their own sides; after the preparation the Horde player takes the Alliance flag',
        '(Silverwing Flag aura 23335), drops it on death and releases to a winter-map graveyard; the Alliance player',
        'returns the flag (world state 2338 2 carried, 3 dropped, 1 home). The Alliance player then captures the Horde',
        'flag three times at the Alliance flag stand (no AreaTrigger.dbc point exists on map 1682, so the original capture',
        'point is checked by position); world state 1581 counts 1, 2, 3, the third capture ends the match with the',
        'Alliance as winner on the final scoreboard, the winners get honor, and both players leave to the open world.']
    write(root, 'bb-p19-pvp-winter-warsong-gulch-capture-win', tp)


AB_NODES = [  # banner entry, node position (BG_AB_NodePositions), label
    (180087, (1166.785, 1200.132, -56.70859), 'Stables'),
    (180088, (977.0156, 1046.616, -44.80923), 'Blacksmith'),
    (180089, (806.1821, 874.2723, -55.99371), 'Farm'),
    (180090, (856.1419, 1148.902, 11.18469), 'Lumber Mill'),
    (180091, (1146.923, 848.1782, -110.917), 'Gold Mine'),
]


def winter_arathi_basin(root):
    steps = [SETTLE,
             join('alliance', 34, 'The Alliance player queues for Winter Arathi Basin (34)'),
             join('horde', 34, 'The Horde player queues for Winter Arathi Basin (34)'),
             {'action': 'wait', 'label': 'Let the queue invite both sides', 'ms': 5000},
             accept('alliance', 'The Alliance player accepts the invitation'),
             accept('horde', 'The Horde player accepts the invitation'),
             check('alliance', 'map_id', 'The Alliance player is in Winter Arathi Basin (map 1681)', equals=1681, within_ms=30000),
             check('horde', 'map_id', 'The Horde player is in Winter Arathi Basin (map 1681)', equals=1681, within_ms=30000),
             check('alliance', 'battleground_team', '... on the Alliance side', equals=0),
             check('horde', 'battleground_team', '... on the Horde side', equals=1),
             {'action': 'set_phase', 'label': 'Both players share the battleground phase', 'actor': 'alliance', 'value': 1},
             {'action': 'set_phase', 'label': 'Both players share the battleground phase', 'actor': 'horde', 'value': 1},
             check('alliance', 'aura', 'The match is in preparation', spell=44521, equals=1, within_ms=10000),
             check('alliance', 'aura', 'The match starts and Preparation fades', spell=44521, equals=0, within_ms=150000),
             {'action': 'learn', 'label': 'The banner opening spell (Lock 1479)', 'actor': 'alliance', 'spell': 21651}]
    for entry, (x, y, z), name in AB_NODES:
        steps += [{'action': 'teleport', 'label': f'The Alliance player runs to the {name} banner', 'actor': 'alliance',
                   'map': 1681, 'x': x + 2.0, 'y': y, 'z': z + 0.5, 'o': 3.1},
                  {'action': 'wait', 'label': 'Let the teleport land', 'ms': 1000},
                  {'action': 'cast', 'label': f'and assaults the {name} banner', 'actor': 'alliance', 'spell': 21651,
                   'target_gameobject': entry},
                  # Opening 21651 casts for 8 s (Spell.dbc CastingTimeIndex 170 = 8000 ms); the next teleport would
                  # interrupt a shorter wait
                  {'action': 'wait', 'label': 'The 8-second banner opening finishes', 'ms': 9000}]
    # SendNodeUpdate sends _iconCapture (1767) + state - 1: 1767 Alliance-held, 1768 Horde-held,
    # 1769 Alliance-contested (BG_AB_NODE_STATE_ALLY_CONTESTED = 3), 1770 Horde-contested
    steps += [check('alliance', 'server_packet_u32', 'The Stables show as assaulted by the Alliance (world state 1769)',
                    opcode=707, row=1769, index=1, equals=1, within_ms=5000),
              check('alliance', 'server_packet_u32', 'All five bases become Alliance-held after the capture time '
                    '(world state 1779 occupied bases = 5)', opcode=707, row=1779, index=1, equals=5, within_ms=90000),
              check('alliance', 'server_packet_u32', 'Alliance resources climb (world state 1776)', opcode=707, row=1776,
                    index=1, min=100, within_ms=20000),
              {'action': 'die', 'label': 'The Alliance player is killed at the Gold Mine', 'actor': 'alliance'},
              {'action': 'release_spirit', 'label': 'and releases', 'actor': 'alliance'},
              check('alliance', 'map_id', 'The ghost stays on the winter map: the node graveyards are its own '
                    'WorldSafeLocs 5967-5973, not Arathi Basin map 529', equals=1681, within_ms=5000),
              check('alliance', 'position_x', '... at the Gold Mine graveyard, the nearest one the Alliance holds '
                    '(WorldSafeLocs 5968, x 1211.5)', min=1201, max=1222, within_ms=5000),
              check('alliance', 'server_packets', 'Five bases reach 1600 resources and end the match: the final '
                    'scoreboard names the Alliance the winner (2 players)', opcode=736, row=33620224, min=1, within_ms=120000),
              check('horde', 'server_packets', 'The Horde player gets the same final scoreboard', opcode=736,
                    row=33620224, min=1, within_ms=10000),
              check('alliance', 'honor_points', 'The winners are paid honor', min=1, within_ms=10000),
              leave('alliance', 34, 'The Alliance player leaves the battleground'),
              leave('horde', 34, 'The Horde player leaves the battleground'),
              check('alliance', 'battleground_team', 'The Alliance player is outside', equals=-1, within_ms=30000),
              check('horde', 'battleground_team', 'The Horde player is outside', equals=-1, within_ms=30000)]
    write(root, 'bb-p19-pvp-winter-arathi-basin-assault', {
        'schema': 1,
        'name': 'Bronzebeard P19 PvP: Winter Arathi Basin queues, plays the Arathi Basin rules on map 1681 and ends at 1600',
        'contract': [
            'Winter Arathi Basin (BattlemasterList 34, map 1681 "ABWinter") was a Bronzebeard battleground next to the',
            'original (alpha article 484; the client gives it the Arathi Basin WorldSafeLocs coordinates as 5821/5822 and',
            '5967-5973 and the Arathi Basin score frame). Level-60 Classic players queue for 34 and enter map 1681; after',
            'the preparation the Alliance player assaults all five banners (world state 1769 Stables Alliance-contested), holds',
            'them after the capture time (1779 = 5 bases), resources climb (1776), a killed player releases to the nearest',
            'held node graveyard on the winter map, and 1600 resources end the match with the Alliance as winner and honor',
            'paid; both players leave to the open world.'],
        'timeout_ms': 600000, 'location': LOCATION_SW,
        'players': [player('alliance', 1), player('horde', 2)], 'steps': steps})


def alterac_valley_call_to_arms(root):
    steps = [SETTLE,
             {'action': 'game_event', 'label': 'No Call to Arms: Alterac Valley this weekend', 'event': 18, 'active': False},
             {'action': 'battleground_testing', 'label': 'Battleground test mode off: the minimum team size applies',
              'enabled': False},
             join('ava', 1, 'ava asks a battlemaster for Alterac Valley (1) outside its Call to Arms'),
             check('ava', 'system_message_contains', 'The queue is refused outside the Call to Arms weekend',
                   text='only available during the Call to Arms: Alterac Valley weekend', equals=1, within_ms=3000),
             join('wsg', 2, 'CONTROL: Warsong Gulch (2) queues as usual the same weekend'),
             check('wsg', 'system_message_contains', 'CONTROL: no Call to Arms refusal for Warsong Gulch',
                   text='Call to Arms', equals=0, within_ms=2000),
             {'action': 'game_event', 'label': 'The Call to Arms: Alterac Valley weekend starts', 'event': 18, 'active': True},
             join('ava', 1, 'ava queues for Alterac Valley'),
             join('avh', 1, 'avh queues for Alterac Valley'),
             join('low', 1, 'low (level 59) asks for Alterac Valley'),
             {'action': 'wait', 'label': 'One player a side is far below the 20-a-side minimum', 'ms': 20000},
             accept('ava', 'ava tries to enter without an invitation', bg_type=1),
             {'action': 'wait', 'label': 'Give a wrongful transfer time to happen', 'ms': 5000},
             check('ava', 'map_id', 'No Alterac Valley match starts with one player a side (minimum 20)', equals=0),
             {'action': 'battleground_testing', 'label': 'Battleground test mode waives the team-size minimum',
              'enabled': True},
             # The battleground queue is only re-run on a join or a leave (the periodic update is arena-only), so avh
             # leaves and re-joins: both updates now run with the minimum waived.
             accept('avh', 'avh leaves the Alterac Valley queue', bg_type=1) | {
                 'fields': [{'u8': 0}, {'u8': 0}, {'u32': 1}, {'u8': 144}, {'u8': 31}, {'u8': 0}]},
             {'action': 'wait', 'label': 'Let the queue update after the leave', 'ms': 2000},
             join('avh', 1, 'avh queues for Alterac Valley again'),
             {'action': 'wait', 'label': 'Let the queue invite both sides', 'ms': 8000},
             accept('ava', 'ava accepts the invitation'),
             accept('avh', 'avh accepts the invitation'),
             check('ava', 'map_id', 'ava enters Alterac Valley (map 30)', equals=30, within_ms=30000),
             check('avh', 'map_id', 'avh enters Alterac Valley (map 30)', equals=30, within_ms=30000),
             check('ava', 'battleground_team', '... on a side', min=0, max=1),
             accept('low', 'low tries to enter Alterac Valley', bg_type=1),
             {'action': 'wait', 'label': 'Give a wrongful transfer time to happen', 'ms': 5000},
             check('low', 'map_id', 'A level-59 character is not let in (Bronzebeard Alterac Valley is level 60)',
                   equals=0),
             leave('ava', 1, 'ava leaves Alterac Valley'),
             leave('avh', 1, 'avh leaves Alterac Valley'),
             check('ava', 'battleground_team', 'ava is back outside', equals=-1, within_ms=30000),
             check('avh', 'battleground_team', 'avh is back outside', equals=-1, within_ms=30000)]
    write(root, 'bb-p19-pvp-alterac-valley-call-to-arms', {
        'schema': 1,
        'name': 'Bronzebeard P19 PvP: Alterac Valley opens only on its Call to Arms weekend, 20-40 a side, level 60',
        'contract': [
            'Bronzebeard Alterac Valley (news 526, 2026-04-03) was available only on the weekends its Call to Arms was the',
            'chosen battleground and scaled from 20 v 20 to 40 v 40; its quests required level 60 (Bronzebeard questcache).',
            'Outside game event 18 (Call to Arms: Alterac Valley, the client Holidays.dbc 283 rotation) a join is refused',
            'with a system message while Warsong Gulch is not; during it two level-60 players queue but no match starts',
            'below 20 a side; with the team-size minimum waived (battleground test mode) both enter map 30, while a',
            'level-59 character is never let in.'],
        'timeout_ms': 300000, 'location': LOCATION_SW,
        'players': [player('ava', 1), player('avh', 2), player('wsg', 1), player('low', 1, 59)], 'steps': steps})


WAR_GAMES = [  # Teri option, BattlemasterList id, map
    (4, 757, 1134), (5, 832, 1007), (6, 828, 1552), (7, 827, 980), (8, 13, 982), (9, 14, 984),
    (10, 15, 985), (11, 16, 986), (12, 834, 1403), (13, 17, 983), (14, 829, 1504),
]


def war_games_match(option, bg_type, map_id, name):
    landing = (check('challenger', 'map_id', f'The challenger enters {name} (map {map_id})', equals=map_id, within_ms=30000)
               if map_id else check('challenger', 'in_arena', f'The challenger enters {name}', equals=1, within_ms=30000))
    steps = [{'action': 'gossip_hello', 'label': 'Talk to Teri', 'actor': 'challenger', 'target': 'teri'},
             {'action': 'gossip_select', 'label': f'Challenge the rival to {name}', 'actor': 'challenger',
              'option': option, 'code_actor': 'rival'},
             check('rival', 'gossip_options', 'The rival sees the challenge', equals=2, within_ms=3000),
             {'action': 'gossip_select', 'label': 'The rival accepts', 'actor': 'rival', 'option': 0},
             landing,
             check('rival', 'in_arena', 'and so does the rival', equals=1, within_ms=30000),
             {'action': 'wait', 'label': 'The preparation ends', 'ms': 75000},
             {'action': 'die', 'label': 'The rival falls and the match ends', 'actor': 'rival', 'revived': True},
             check('rival', 'alive', 'The match ends and the arena revives its dead', equals=1, within_ms=30000),
             check('challenger', 'player_setting', 'The War Games match is credited (Path to Ascension tutorial 32)',
                   source='core.ascension.tutorial_verified', index=32, equals=1, within_ms=30000)]
    if bg_type:
        steps += [leave('challenger', bg_type, 'The challenger leaves'), leave('rival', bg_type, 'The rival leaves')]
    else:
        steps += [check('challenger', 'map_id', 'Both return after the match', equals=0, within_ms=240000)]
    steps += [check('challenger', 'map_id', 'The challenger is back in Stormwind', equals=0, within_ms=240000),
              check('rival', 'map_id', 'The rival is back in Stormwind', equals=0, within_ms=240000)]
    return steps


def ascension_arenas(root, dbc):
    rows, string = load_dbc(f'{dbc}/WorldSafeLocs.dbc')
    locs = {r[0]: (r[1], as_float(r[2]), as_float(r[3]), as_float(r[4]), string(r[5])) for r in rows}
    bml_rows, bml_string = load_dbc(f'{dbc}/BattlemasterList.dbc')
    names = {r[0]: bml_string(r[11]) for r in bml_rows}
    ground = []
    for bg_type, pair in sorted(ARENAS.items()):
        for loc in pair:
            m, x, y, z, label = locs[loc]
            ground.append(check('challenger', 'point_ground_gap', f'{names[bg_type]} start WorldSafeLocs {loc} ({label}) '
                                'stands on ground in the map data', map=m, x=round(x, 3), y=round(y, 3), z=round(z, 3),
                                min=-2, max=10))
    halves = [WAR_GAMES[:6], WAR_GAMES[6:]]
    for part, matches in enumerate(halves, 1):
        steps = [SETTLE, {'action': 'gossip_hello', 'label': 'Talk to Teri', 'actor': 'challenger', 'target': 'teri'},
                 check('challenger', 'gossip_options', 'Teri lists the fifteen destinations and the explanation', equals=16)]
        if part == 1:
            steps += ground
            steps += war_games_match(0, 0, 0, 'a Random Arena')
        for option, bg_type, map_id in matches:
            steps += war_games_match(option, bg_type, map_id, names[bg_type])
        write(root, f'bb-p19-pvp-ascension-arenas-war-games-{part}', {
            'schema': 2,
            'name': f'Bronzebeard P19 PvP: the Ascension arenas host War Games matches (part {part} of 2)',
            'contract': [
                'Bronzebeard offered all TBC/WotLK arenas plus later-expansion and Ascension-original arena maps (alpha',
                'article 484); the Ascension client lists them in BattlemasterList (13-17, 757, 825-834) and War Games (Teri',
                'Glozilk) names eleven of them. Each start point of the sixteen arenas stands on ground in the map data' if part == 1
                else 'Each named destination is a working arena:',
                'and each named destination (and Random Arena) takes a challenge, moves both leaders into a private match on',
                'that map, ends when one side falls, credits the War Games match, and lets both players leave to Stormwind.'],
            'timeout_ms': 1200000, 'location': LOCATION_SW,
            'players': [player('challenger', 1), player('rival', 1)],
            'creatures': [{'id': 'teri', 'owner': 'challenger', 'entry': 9990001, 'distance': 2, 'faction': 35}],
            'steps': steps})


def pvp_vendors_release_stage_2(root):
    def near(entry, label, max_yd=20):
        return check('hero', 'nearest_creature_distance', label, entry=entry, min=0, max=max_yd, within_ms=10000)
    steps = [{'action': 'set_phase', 'actor': 'hero', 'value': 1},
             {'action': 'teleport_to_spawn', 'actor': 'hero', 'guid': 9948053},
             near(48053, 'At startup: phase 2 Thorne 48053 stands at his spawn', 0.5),
             near(48066, 'At startup: phase 2 Vik "Angry" Smalls 48066 stands in Champion\'s Hall'),
             near(48051, 'At startup: phase 1 Thorne 48051 stays'),
             near(666682, 'At startup: phase 1 Quartermaster Hadwin stays'),
             {'action': 'teleport_to_spawn', 'actor': 'hero', 'guid': 9949053},
             near(49053, 'At startup: phase 2 Korgash 49053 stands at his spawn', 0.5),
             near(49066, 'At startup: phase 2 Vik "Angry" Smalls 49066 stands in the Hall of Legends'),
             near(49050, 'At startup: phase 1 Korgash 49050 stays (37.5 yd from the phase 2 spawn)', 40),
             near(666683, 'At startup: phase 1 Warbringer Krogash stays')]
    write(root, 'bb-p19-pvp-vendors-release-stage-2', {
        'schema': 1,
        'name': 'Bronzebeard P19 PvP: the realm starts at PvP vendor release stage 2 (Progression 2)',
        'contract': [
            'Bronzebeard ran PvP Progression 2 (news 520, Dec 2025; the warcraft-reborn creature cache holds Thorne 48053,',
            'Korgash 49053 and both Vik "Angry" Smalls 48066/49066 with their level-60 stock), so the realm config sets',
            'Ascension.PvPVendors.ReleaseStage = 2 (server/conf/coa.overrides.conf, owner row P19-PVP-c). With nothing',
            'changed by the case, the worldserver has started events 197 and 198 at startup: the phase 2 vendors stand at',
            'their spawns in Champion\'s Hall and the Hall of Legends and every phase 1 vendor stays. Needs the Bronzebeard',
            'configuration; pvp-vendors-release-stage covers the stage switching under any configured stage.'],
        'timeout_ms': 120000, 'location': {'map': 0, 'x': -8771.9, 'y': 412.5, 'z': 103.921, 'o': 1.57},
        'players': [{'id': 'hero', 'race': 1, 'class': 5, 'level': 60}], 'steps': steps})


def main():
    root, dbc = sys.argv[1], sys.argv[2]
    winter_warsong_gulch(root)
    winter_arathi_basin(root)
    alterac_valley_call_to_arms(root)
    ascension_arenas(root, dbc)
    pvp_vendors_release_stage_2(root)


if __name__ == '__main__':
    main()
