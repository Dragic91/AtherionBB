#!/usr/bin/env python3
"""P19-REST: read-only lookup of ids in the db.exil.es export (refs-data/hertigservices__exiles-db-export, SECONDARY).
Usage: p19_rest_exiles.py <kind> <id> [<id> ...]   kind = creature | go | quest | item
Prints every row that names the id: templates, spawns, quest starts/ends, objective hotspots, loot, vendors."""
import csv, gzip, sys, os
csv.field_size_limit(1 << 30)
EX = '/mnt/e/Bronzebeard/refs-data/hertigservices__exiles-db-export/tables/tables/'
def rows(t):
    with gzip.open(EX + t + '.csv.gz', 'rt', encoding='utf-8', errors='replace', newline='') as f:
        yield from csv.DictReader(f)
def show(t, keys, ids, cols=None):
    for r in rows(t):
        for k in keys:
            if r.get(k) in ids:
                d = {c: r[c] for c in (cols or r.keys()) if c in r}
                print(f'{t}[{k}={r[k]}]', {c: (v[:120] if isinstance(v, str) else v) for c, v in d.items() if v not in ('', None, '{}', '[]')})
kind, ids = sys.argv[1], set(sys.argv[2:])
if kind == 'creature':
    show('creature', ['id'], ids, ['id', 'name', 'sub_name', 'min_level', 'max_level', 'faction_id', 'npc_flags', 'rank', 'type', 'display_ids', 'loot_id'])
    show('creature_spawn', ['entry'], ids)
    show('creature_quest_starts', ['id'], ids); show('creature_quest_ends', ['id'], ids)
    show('quest_objective_hotspot', ['target_id'], ids)
    show('quest_startend', ['type_id'], ids)
elif kind == 'go':
    show('gameobject', ['id'], ids)
    show('gameobject_loot', ['entry'], ids)
    show('quest_startend', ['type_id'], ids)
    show('quest_objective_hotspot', ['target_id'], ids)
elif kind == 'quest':
    show('quest', ['id'], ids, ['id', 'title', 'level', 'min_level', 'quest_sort_id', 'flags', 'prev_quest_id', 'next_quest_id', 'source_item_id'])
    show('quest_startend', ['quest_id'], ids)
    show('creature_quest_starts', ['quest_id'], ids); show('creature_quest_ends', ['quest_id'], ids)
    show('quest_objective_hotspot', ['quest_id'], ids)
elif kind == 'item':
    show('items', ['id'], ids, ['id', 'name', 'quality', 'start_quest_id', 'source_label', 'phase', 'map_id', 'area_id'])
    show('gameobject_loot', ['item_id'], ids); show('item_loot', ['item_id'], ids)
    show('npc_vendor', ['item_id'], ids); show('reference_loot', ['item_id'], ids)
    show('pickpocket_loot', ['item_id'], ids); show('skinning_loot', ['item_id'], ids)
    if os.environ.get('CLOOT'): show('creature_loot', ['item_id'], ids)
