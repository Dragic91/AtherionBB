"""Exploratory copy of the zone/restored scenarios: every assert records instead of failing, plus quest_takeable before accept."""
import json, sys
SC = '/home/bronzebeard/bb-runtime/wt/p19-q23/apps/coa-gameplay-test/scenarios/'
for name in sys.argv[1:]:
    d = json.load(open(SC + name + '.json'))
    out = []
    for s in d['steps']:
        if s['action'] == 'quest_accept':
            out.append({'action': 'assert', 'label': f'PROBE takeable {s["quest"]}', 'actor': s['actor'], 'metric': 'quest_takeable', 'quest': s['quest'], 'min': -1e9, 'max': 1e9})
            out.append({'action': 'assert', 'label': f'PROBE alive {s["quest"]}', 'actor': s['actor'], 'metric': 'alive', 'min': -1e9, 'max': 1e9})
            out.append({'action': 'assert', 'label': f'PROBE status-before {s["quest"]}', 'actor': s['actor'], 'metric': 'quest_status', 'quest': s['quest'], 'min': -1e9, 'max': 1e9})
        if s['action'] == 'assert' and not s['label'].startswith('DISCRIMINATING'):
            s = {k: v for k, v in s.items() if k not in ('equals', 'min', 'max', 'within_ms')}
            s['min'], s['max'] = -1e9, 1e9
            if s['metric'] in ('quest_status', 'quest_rewarded', 'item_count', 'map_id'):
                out.append({'action': 'wait', 'ms': 1500})
        out.append(s)
    d['steps'] = out
    d['name'] = 'PROBE ' + d['name']
    json.dump(d, open(f'/home/bronzebeard/p19q23/probe-{name}.json', 'w'), indent=1)
