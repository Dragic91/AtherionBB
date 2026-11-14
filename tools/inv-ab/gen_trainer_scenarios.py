#!/usr/bin/env python3
"""Generate the A03/A06 Reborn trainer scenarios from the client DBCs (inventory rows A03, A06).

The expectation comes only from the live client data (CharacterAdvancement.dbc + its ClassTypes, Spell.dbc),
not from the server's trainer builder: a Character Advancement 'Ability' row of a Reborn class type that the
client shows as trained (flag 0x20000, not 0x80000 hidden, not 0x100000 automatic, and visible on a live realm)
must be on that class's trainer at its CA RequiredLevel (owner default A06-a), unavailable below it and
available from it (already known when the level is 1), with the Reborn id (stock id + 1,100,000) and never its
stock twin.

usage: gen_trainer_scenarios.py <dbc dir> <scenario dir> <tsv out>
"""
import json
import struct
import sys

REBORN = 1100000
CLASSES = {1: 'warrior', 2: 'paladin', 3: 'hunter', 4: 'rogue', 5: 'priest', 7: 'shaman', 8: 'mage',
           9: 'warlock', 11: 'druid'}
# (race, trainer creature) per class; trainers from creature_default_trainer (base world data).
FIXTURE = {1: (1, 914), 2: (1, 928), 3: (1, 5515), 4: (1, 918), 5: (1, 376), 7: (11, 3344), 8: (1, 331),
           9: (1, 461), 11: (4, 5504)}
LEVELS = (10, 20, 40, 60)
# The Reborn trainer sells Tame Beast 1101579 as one lesson that grants the four pet spells CA lists one by one
# (AscensionWarcraftRebornRules.cpp Grants(); stock: the level-10 hunter pet quest line).
BUNDLES = {3: (1101579, 'Tame Beast', 10, (1101515, 1100883, 1102641, 1100982))}
# Faction-only CA abilities: the Alliance (Draenei) shaman fixture gets Heroism 1132182, not Bloodlust 1102825
# (stock trainer rows 14/15 list both; the faction picks one).
OTHER_FACTION = {7: (1102825,)}
# Prerequisites a trainer row checks (stock spell_required / trainer ReqAbility): bear and cat abilities need
# their form, Nature's Grasp needs Entangling Roots. The fixture learns them first, so the window shows them known.
PREREQUISITES = {11: (1105487, 1100768, 1100339)}
PARTS = ((1, 2, 3, 4, 5), (7, 8, 9, 11))
# Named spells of the live research (refs/bronzebeard-live/A03.md, A06.md): bought or known per class.
NAMED = {1: (1157755, 'Heroic Throw'), 2: (1125780, 'Righteous Fury'), 3: (1121004, 'Quick Shot'),
         4: (1131224, 'Cloak of Shadows'), 5: None, 7: None, 8: (1100116, 'Frostbolt'),
         9: (1101454, 'Life Tap'), 11: None}


def load(path):
    data = open(path, 'rb').read()
    _, count, fields, size, _ = struct.unpack('<4s4I', data[:20])
    return count, fields, size, data[20:20 + count * size], data[20 + count * size:]


def text(strings, offset):
    end = strings.find(b'\0', offset)
    return strings[offset:end].decode('utf-8', 'replace')


def spells(dbc):
    count, _, size, rows, strings = load(dbc + '/Spell.dbc')
    names, levels = {}, {}
    for i in range(count):
        sid = struct.unpack_from('<I', rows, i * size)[0]
        names[sid] = text(strings, struct.unpack_from('<I', rows, i * size + 544)[0])
        levels[sid] = struct.unpack_from('<I', rows, i * size + 156)[0]
    return names, levels


def trained_abilities(dbc):
    count, fields, size, rows, _ = load(dbc + '/CharacterAdvancementClassTypes.dbc')
    types = {}
    for i in range(count):
        v = struct.unpack_from('<%dI' % fields, rows, i * size)
        types[v[0]] = v
    count, _, size, rows, strings = load(dbc + '/CharacterAdvancement.dbc')
    u = lambda i, o: struct.unpack_from('<I', rows, i * size + o)[0]
    out = {c: {} for c in CLASSES}
    for i in range(count):
        t = types.get(u(i, 128))
        if not t or not t[5] or t[2] not in CLASSES:
            continue
        flags = u(i, 479)
        if rows[i * size + 483] == 0 or flags & 0x9:
            continue
        if text(strings, u(i, 4)) != 'Ability' or not flags & 0x20000 or flags & 0x80000 or flags & 0x100000:
            continue
        spell = u(i, 20)
        if spell:
            out[t[2]][spell] = (max(u(i, 104), 1), text(strings, u(i, 188)))
    return out


def player(cls, level):
    race, _ = FIXTURE[cls]
    return {'id': CLASSES[cls], 'race': race, 'class': cls, 'level': level}


def open_window(cls, steps, first, tag=''):
    who = CLASSES[cls]
    if not first:
        steps.append({'action': 'snapshot', 'actor': who, 'metric': 'trainer_list_packets', 'save_as': who + '_w' + tag})
    steps.append({'action': 'gossip_hello', 'actor': who, 'target': who + '_trainer'})
    steps.append({'action': 'gossip_select', 'actor': who, 'option': 0})
    check = {'action': 'assert', 'label': f'The {who} trainer window opened', 'actor': who,
             'metric': 'trainer_list_packets', 'min': 1, 'within_ms': 2000}
    if not first:
        check['relative_to'] = who + '_w' + tag
    steps.append(check)


def trainer_scenario(part, classes, abilities, names):
    players = [player(c, LEVELS[0]) for c in classes]
    creatures = [{'id': CLASSES[c] + '_trainer', 'owner': CLASSES[c], 'entry': FIXTURE[c][1], 'distance': 2,
                  'faction': 35} for c in classes]
    steps = [{'action': 'wait', 'label': 'Let the fixtures settle', 'ms': 3000}]
    count = 0
    for cls in classes:
        who = CLASSES[cls]
        bundle = BUNDLES.get(cls)
        skip = set(bundle[3]) if bundle else set()
        skip |= set(OTHER_FACTION.get(cls, ()))
        rows = sorted((lvl, sid, nm) for sid, (lvl, nm) in abilities[cls].items() if lvl <= 60 and sid not in skip)
        if bundle:
            rows = sorted(rows + [(bundle[2], bundle[0], bundle[1] + ' (pet lesson)')])
        known = set(PREREQUISITES.get(cls, ()))
        for spell in sorted(known):
            steps.append({'action': 'learn', 'label': f'{who} prerequisite {spell}', 'actor': who, 'spell': spell})
        for index, level in enumerate(LEVELS):
            if index:
                steps.append({'action': 'set_level', 'actor': who, 'value': level})
            open_window(cls, steps, index == 0, str(level))
            for spell in OTHER_FACTION.get(cls, ()) if index == len(LEVELS) - 1 else ():
                steps.append({'action': 'assert', 'label': f'{who}: the other faction spell {spell} is not listed',
                              'actor': who, 'metric': 'trainer_window_state', 'spell': spell, 'equals': -1})
            for lvl, sid, nm in rows:
                if lvl <= 1:
                    if index == 0:
                        steps.append({'action': 'assert', 'label': f'{who} knows its level-1 {nm} {sid} from creation',
                                      'actor': who, 'metric': 'knows_spell', 'spell': sid, 'equals': 1})
                        if sid - REBORN in names:
                            steps.append({'action': 'assert',
                                          'label': f'{who}: the stock twin {sid - REBORN} is not sold',
                                          'actor': who, 'metric': 'trainer_window_state', 'spell': sid - REBORN,
                                          'equals': -1})
                    continue
                state = 2 if sid in known else 0 if lvl <= level else 1
                word = {0: 'available', 1: 'unavailable', 2: 'known'}[state]
                if index == 0:
                    steps.append({'action': 'assert', 'label': f'{who} {nm} {sid} is listed at its CA level {lvl}',
                                  'actor': who, 'metric': 'trainer_window_level', 'spell': sid, 'equals': lvl})
                    if sid - REBORN in names:
                        steps.append({'action': 'assert', 'label': f'{who}: the stock twin {sid - REBORN} is not sold',
                                      'actor': who, 'metric': 'trainer_window_state', 'spell': sid - REBORN,
                                      'equals': -1})
                steps.append({'action': 'assert', 'label': f'{who} at {level}: {nm} {sid} (CA {lvl}) is {word}',
                              'actor': who, 'metric': 'trainer_window_state', 'spell': sid, 'equals': state})
                count += 1
        if bundle:
            steps.append({'action': 'money', 'actor': who, 'copper': 100000000})
            steps.append({'action': 'trainer_buy', 'actor': who, 'target': who + '_trainer', 'spell': bundle[0]})
            for spell in bundle[3]:
                steps.append({'action': 'assert', 'label': f'{who}: the pet lesson teaches {spell}', 'actor': who,
                              'metric': 'knows_spell', 'spell': spell, 'equals': 1, 'within_ms': 3000})
    contract = [
        'Inventory A06 (news 497: every class skill is learnable from the class trainer) and owner default A06-a',
        '(the trainer lists an ability at the Character Advancement RequiredLevel the live client showed). Generated',
        'by tools/inv-ab/gen_trainer_scenarios.py from the client CharacterAdvancement.dbc alone: every trained,',
        'live-visible, non-automatic Ability row of the Reborn class type is on the class trainer with its Reborn',
        'id at its CA level; the window marks it unavailable below that level and available from it; a level-1',
        'ability is known from creation. Its stock twin (id - 1,100,000) is never listed. Each class is checked at',
        'levels 10, 20, 40 and 60. Data-backed exceptions: the hunter pet spells (Tame Beast, Call/Dismiss/Revive',
        'Pet) are one Tame Beast 1101579 lesson at 10 that teaches all four; an Alliance shaman gets Heroism, not',
        'Bloodlust; the druid first learns Bear Form, Cat Form and Entangling Roots, which its feral rows and',
        "Nature's Grasp require, as on the stock trainer.",
    ]
    return {'schema': 1, 'name': f'Bronzebeard (wcr): Reborn class trainer lists at 10/20/40/60, part {part}',
            'contract': contract, 'timeout_ms': 300000,
            'location': {'map': 0, 'x': -8413.0, 'y': 545.0, 'z': 96.0, 'o': 0},
            'players': players, 'creatures': creatures, 'steps': steps}, count


def spell_id_scenario(part, classes, abilities, names):
    players, creatures = [], []
    steps = [{'action': 'wait', 'label': 'Let the fixtures settle', 'ms': 3000}]
    for cls in classes:
        who = CLASSES[cls]
        players.append(player(cls, 60))
        creatures.append({'id': who + '_trainer', 'owner': who, 'entry': FIXTURE[cls][1], 'distance': 2,
                          'faction': 35})
    for cls in classes:
        who = CLASSES[cls]
        pick = NAMED[cls]
        if pick is None:
            lvl, sid, nm = max((lvl, sid, nm) for sid, (lvl, nm) in abilities[cls].items()
                               if 1 < lvl <= 60 and sid - REBORN in names)
            pick = (sid, nm)
        sid, nm = pick
        lvl = abilities[cls][sid][0]
        steps.append({'action': 'money', 'actor': who, 'copper': 100000000})
        if lvl > 1:
            open_window(cls, steps, True)
            steps.append({'action': 'trainer_buy', 'actor': who, 'target': who + '_trainer', 'spell': sid})
        steps += [
            {'action': 'assert', 'label': f'THE RULE: the {who} knows Reborn {nm} {sid}', 'actor': who,
             'metric': 'knows_spell', 'spell': sid, 'equals': 1, 'within_ms': 3000},
            {'action': 'assert', 'label': f'The client spellbook holds Reborn {nm} {sid}', 'actor': who,
             'metric': 'client_knows_spell', 'spell': sid, 'equals': 1},
        ]
        if sid - REBORN in names:
            steps.append({'action': 'assert', 'label': f'The stock {nm} {sid - REBORN} is not known', 'actor': who,
                          'metric': 'knows_spell', 'spell': sid - REBORN, 'equals': 0})
    contract = [
        'Inventory A03: the nine classes play Warcraft Reborn spells, the client Spell.dbc rows at stock id +',
        '1,100,000, loaded from the client DBCs. A level-60 character of each class learns a named Reborn spell',
        '(refs/bronzebeard-live/A03.md: Heroic Throw, Righteous Fury at 10, Quick Shot, Cloak of Shadows, Frostbolt,',
        'Life Tap; the highest CA trained ability up to 60 for priest, shaman and druid) from its class trainer, or',
        'knows it from level 1, and ends with the Reborn id in its server and client spellbook and not the stock id.',
    ]
    return {'schema': 1, 'name': f'Bronzebeard (wcr): the nine classes learn Reborn spell ids, part {part}',
            'contract': contract, 'timeout_ms': 180000,
            'location': {'map': 0, 'x': -8413.0, 'y': 545.0, 'z': 96.0, 'o': 0},
            'players': players, 'creatures': creatures, 'steps': steps}


def main():
    dbc, out, tsv = sys.argv[1:4]
    names, _ = spells(dbc)
    abilities = trained_abilities(dbc)
    with open(tsv, 'w') as handle:
        handle.write('class\tspell\tname\tca_level\tstock_twin\n')
        for cls in CLASSES:
            for sid, (lvl, nm) in sorted(abilities[cls].items(), key=lambda kv: (kv[1][0], kv[0])):
                handle.write(f'{CLASSES[cls]}\t{sid}\t{nm}\t{lvl}\t{sid - REBORN if sid - REBORN in names else ""}\n')
    for part, classes in enumerate(PARTS, 1):
        scenario, count = trainer_scenario(part, classes, abilities, names)
        with open(f'{out}/bb-A06-reborn-trainer-lists-part-{part}.json', 'w') as handle:
            json.dump(scenario, handle, indent=2)
            handle.write('\n')
        print(f'part {part}: {count} state checks, {len(scenario["steps"])} steps')
        with open(f'{out}/bb-A03-reborn-spell-ids-part-{part}.json', 'w') as handle:
            json.dump(spell_id_scenario(part, classes, abilities, names), handle, indent=2)
            handle.write('\n')


if __name__ == '__main__':
    main()
