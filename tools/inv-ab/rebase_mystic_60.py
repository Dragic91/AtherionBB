#!/usr/bin/env python3
"""Copy the level-80 Reborn Mystic Enchant proc scenarios to level-60 Bronzebeard cases (inventory B01).

Bronzebeard caps at 60 (D-022/D-024), so the upstream reborn-mystic-* cases (level-80 fixtures) are out of the
Bronzebeard scope. The enchant mechanics they hold are level independent; each copy keeps every step and assertion
and only moves the player and creature fixtures from 80 to 60.

usage: rebase_mystic_60.py <scenario dir>
"""
import json
import sys

# reborn-mystic-cauterize is left out: its 4 s survival window is tuned to a level-80 health pool; at 60 the
# attacker's follow-up hits after Cauterize can kill the mage inside it (failed 1 of 2 runs, B01 evidence).
# reborn-mystic-seed-of-life is left out: its driver is Regrowth rank 1148443, a level-80 rank (see B01 evidence).
CASES = ('reborn-mystic-heavy-thunder',
         'reborn-mystic-shadow-mastery-crit', 'reborn-mystic-shield-masters-resolve',
         'reborn-mystic-glyph-of-life-tap-dark-pact')
# Level-80 fixture gear (item level 200+, required level 80) and the level-1 item of the same kind that a
# level-60 character can equip: Worn Shortsword 25, Bent Staff 35, Worn Wooden Shield 2362.
GEAR = {36528: 25, 36500: 35, 36458: 2362}


def main():
    root = sys.argv[1]
    for case in CASES:
        with open(f'{root}/{case}.json') as handle:
            data = json.load(handle)
        for fixture in data.get('players', []) + data.get('creatures', []):
            if fixture.get('level', 80) == 80:
                fixture['level'] = 60
        for step in data.get('steps', []):
            if step.get('item') in GEAR:
                step['item'] = GEAR[step['item']]
        data['name'] = 'Bronzebeard (wcr) level 60: ' + data['name']
        data['contract'] = list(data.get('contract', [])) + [
            f'Bronzebeard copy of {case} (tools/inv-ab/rebase_mystic_60.py): the same steps and assertions with the',
            'level-80 fixtures moved to the Bronzebeard cap of 60 and their level-80 gear swapped for the same kind of',
            'item a level-60 character can wear (inventory B01, proc scenarios).']
        target = case.replace('reborn-mystic-', 'bb-B01-reborn-mystic-') + '-60'
        with open(f'{root}/{target}.json', 'w') as handle:
            json.dump(data, handle, indent=2)
            handle.write('\n')
        print(target)


if __name__ == '__main__':
    main()
