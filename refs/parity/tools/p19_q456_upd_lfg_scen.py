"""Update the upstream LFG scenarios to the live Bronzebeard reward table (P19.Q5)."""
import json
import os

D = '/home/bronzebeard/bb-runtime/wt/p19-q456/apps/coa-gameplay-test/scenarios/'
NOTE = (" P19.Q5: live Bronzebeard pays the reward quest of the client's LFGData.json row of the assigned dungeon "
        "(or of the Random Classic Dungeon band), with the Bronzebeard quest cache's rewards: {what}.")
# file -> (default new quest, per-actor override, old->label text, what)
PLAN = {
    'lfg-final-boss-reward.json': ('90055', {}, 'Classic Random 24-34 (1st) [Scarlet Monastery - Graveyard]', '90055, 250 Runes of Ascension, no Adventurer\'s Cache'),
    'lfg-non-final-boss-no-reward.json': ('90055', {}, 'Classic Random 24-34 (1st) [Scarlet Monastery - Graveyard]', 'the Graveyard quest 90055'),
    'lfg-ordinary-group-no-reward.json': ('90055', {}, 'Classic Random 24-34 (1st) [Scarlet Monastery - Graveyard]', 'the Graveyard quest 90055'),
    'lfg-other-wing-boss-no-reward.json': ('90055', {}, 'Classic Random 24-34 (1st) [Scarlet Monastery - Graveyard]', '90055, 250 Runes of Ascension, no Adventurer\'s Cache'),
    'lfg-level-60-reward.json': ('90079', {}, 'Classic Random 46-55 (1st) [Blackrock Depths - Prison]', '90079, 250 Runes of Ascension, no Adventurer\'s Cache'),
    'lfg-sibling-wing-boss-7378.json': ('90019', {}, 'Classic Random 15-25 (1st) [Wailing Caverns]', '90019, 250 Runes of Ascension, no Adventurer\'s Cache'),
    'quest-5614-bfd-lfg-objective-akumai.json': ('90039', {}, 'Classic Random 24-34 (1st) [Blackfathom Deeps]', '90039'),
    'quest-5621-gnomeregan-wing-lfg-objective.json': ('90047', {}, 'Classic Random 24-34 (1st) [Gnomeregan]', '90047'),
    'bb-A09-lfg-completion-xp-on-bosses.json': ('90055', {}, 'Classic Random 24-34 (1st) [Scarlet Monastery - Graveyard]', '90055 (XP difficulty 0 on live; the bosses pay difficulty 8 at its level 34)'),
    'lfg-random-classic-heroic-reward.json': ('90189', {'p1': '90190', 'p2': '90190'}, None, 'the tank (p1) and healer (p2) get the tank/healer quest 90190, damage dealers 90189; both pay 350 runes and the Heroic Dungeon Spoils'),
    'lfg-random-classic-mythic-reward.json': ('90209', {'p1': '90210', 'p2': '90210'}, None, 'the tank (p1) and healer (p2) get the tank/healer quest 90210, damage dealers 90209; both pay 550 runes'),
    'lfg-random-classic-normal-spoils-level-scaled.json': ('90019', {'p1': '90020', 'p2': '90020'}, 'Classic Random 15-25 (1st) [Wailing Caverns] (tank/healer variant)', 'level 20 = band 24, the tank/healer quest 90020 for p1; the quest pays no spoils, the final boss gives the one Dungeon Spoils'),
    'lfg-random-classic-queue-level-60.json': ('90123', {'p1': '90124', 'p2': '90124'}, 'Classic Random 60 (1st) [Random Classic Dungeon]', '90123 (tank/healer 90124), 250 Runes of Ascension, no Adventurer\'s Cache'),
}
OLD = {'24881', '24882', '24883', '24884', '24885', '24886', '24889', '24890', '24891', '24892', '24893', '24894'}
for f, (new, per, title, what) in PLAN.items():
    p = D + f
    d = json.load(open(p))
    changed = 0
    steps = []
    for s in d['steps']:
        if str(s.get('quest')) in OLD:
            q = per.get(s.get('actor'), new)
            s['quest'] = int(q)
            if title and 'label' in s:
                s['label'] = s['label'].replace('Classic Random 56-60 quest', f'{title} quest {q}') \
                    .replace('Classic Random 15-25 (1st) 24882', f'{title} {q}').replace('Classic Random 24-34 (1st) 24883', f'{title} {q}') \
                    .replace('Classic Random 15-25 quest', f'{title} quest {q}').replace('Classic Random (20-25) quest', f'{title} quest {q}')
            changed += 1
        elif str(s.get('quest')) in ('90189', '90209') and s.get('actor') in per:
            s['quest'] = int(per[s['actor']])
            s['label'] = s.get('label', '').replace('(1st) quest', '(1st) tank/healer quest ' + per[s['actor']])
            changed += 1
        if s.get('metric') == 'item_count' and s.get('item') == 1397886 and s.get('equals') == 1:
            s['item'] = 375250
            s['equals'] = 250
            s['label'] = s['label'].replace("holds the Adventurer's Cache from the completion", 'holds the 250 Runes of Ascension of the completion quest')
            changed += 1
        steps.append(s)
    d['steps'] = steps
    note = NOTE.format(what=what)
    if isinstance(d.get('contract'), list):
        d['contract'].append(note.strip())
    else:
        d['contract'] = (d.get('contract') or '') + note
    if f.startswith('bb-A09'):
        d['contract'] = [c.replace('here 24882 at level 20', 'here 90055 at level 20; live sends it with XP difficulty 0, so the bosses pay its difficulty 8 XP') for c in d['contract']]
    raw = open(p).read()
    indent = 1 if '\n "' in raw[:40] else 2
    json.dump(d, open(p, 'w'), indent=indent, ensure_ascii=False)
    open(p, 'a').write('\n')
    print(f, changed)
