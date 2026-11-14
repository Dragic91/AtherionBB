#!/usr/bin/env python3
"""P19-REST: per-quest blocker analysis for the open quest rows of the deployed P19 batches (q01, Q23, q456, N5i).
Read-only on every input. For each quest: the cached quest row (questcache, warcraft-reborn), what our DB has
(template, giver/ender, objective templates/spawns, objective item sources), and every secondary source
(db.exil.es export: quest_startend, creature_spawn, creature/gameobject loot, vendors; stock ACDB is in our DB already).

Usage: P19REST_DB=<export dir> p19_rest_quests.py <quest id> ... > out.json
"""
import csv, gzip, json, os, sys, collections
csv.field_size_limit(1 << 30)
DB = os.environ.get('P19REST_DB', '/home/bronzebeard/p19n5r/db/')
WCR = '/mnt/e/Bronzebeard/refs-data/hertigservices__ascension-data/cachedata/by-mode/warcraft-reborn/'
EX = '/mnt/e/Bronzebeard/refs-data/hertigservices__exiles-db-export/tables/tables/'


def rd(t, cols=None):
    p = DB + t + '.tsv'
    if not os.path.exists(p):
        return
    with open(p, encoding='utf-8', errors='replace') as f:
        h = f.readline().rstrip('\n').split('\t')
        for l in f:
            v = l.rstrip('\n').split('\t')
            if len(v) == len(h):
                yield dict(zip(h, v))


def cache(name):
    out = {}
    with gzip.open(WCR + name + '.tsv.gz', 'rt', encoding='utf-8', errors='replace', newline='') as f:
        for n, r in enumerate(csv.DictReader(f, delimiter='\t', quoting=csv.QUOTE_NONE), start=2):
            r['_row'] = n
            out[r['entry']] = r
    return out


def ex(t):
    with gzip.open(EX + t + '.csv.gz', 'rt', encoding='utf-8', errors='replace', newline='') as f:
        yield from csv.DictReader(f)


def main(qids):
    qc, cc, gc, ic = cache('questcache'), cache('creaturecache'), cache('gameobjectcache'), cache('itemcache')
    qt = {r['ID']: r for r in rd('quest_template')}
    ct = {r['entry']: r for r in rd('creature_template')}
    gt = {r['entry']: r for r in rd('gameobject_template')}
    it = set(r['entry'] for r in rd('item_template', ))
    cspawn = collections.Counter(r['id'] for r in rd('creature'))
    gspawn = collections.Counter(r['id'] for r in rd('gameobject'))
    starters = collections.defaultdict(list); enders = collections.defaultdict(list)
    for t, d in (('creature_queststarter', starters), ('gameobject_queststarter', starters),
                 ('creature_questender', enders), ('gameobject_questender', enders)):
        for r in rd(t):
            d[r['quest']].append(('c' if t.startswith('creature') else 'g') + r['id'])
    src = collections.defaultdict(list)
    for t in ('creature_loot_template', 'gameobject_loot_template', 'item_loot_template', 'reference_loot_template',
              'pickpocketing_loot_template', 'skinning_loot_template'):
        for r in rd(t):
            src[r['Item']].append(f"{t.split('_')[0]}:{r['Entry']}")
    for r in rd('npc_vendor'):
        src[r['item']].append(f"vendor:{r['entry']}")
    need_items, need_cr = set(), set()
    out = {}
    for q in qids:
        c = qc.get(q)
        o = out[q] = {'cache_row': c['_row'] if c else None, 'title': c['Title'] if c else None,
                      'in_db': q in qt, 'starters': starters.get(q, []), 'enders': enders.get(q, [])}
        if not c:
            continue
        objs = []
        for i in range(1, 5):
            v = int(c[f'RequiredNpcOrGo{i}'] or 0)
            if not v:
                continue
            if v & 0x80000000 or v < 0:
                g = str(v & 0x7fffffff if v > 0 else -v)
                objs.append({'go': g, 'count': c[f'RequiredNpcOrGoCount{i}'], 'tmpl': g in gt, 'spawns': gspawn[g],
                             'cache_name': gc.get(g, {}).get('name')})
            else:
                g = str(v)
                need_cr.add(g)
                objs.append({'cr': g, 'count': c[f'RequiredNpcOrGoCount{i}'], 'tmpl': g in ct, 'spawns': cspawn[g],
                             'cache_name': cc.get(g, {}).get('name'), 'db_name': ct.get(g, {}).get('name')})
        o['objectives'] = objs
        items = []
        for i in range(1, 7):
            v = c[f'RequiredItemId{i}']
            if v and v != '0':
                need_items.add(v)
                items.append({'item': v, 'count': c[f'RequiredItemCount{i}'], 'tmpl': v in it, 'sources': src.get(v, [])[:8],
                              'cache_name': ic.get(v, {}).get('name')})
        o['items'] = items
        s = c.get('SrcItemId')
        if s and s != '0':
            o['src_item'] = {'item': s, 'tmpl': s in it, 'sources': src.get(s, [])[:8]}
            need_items.add(s)
        o['level'] = (c['QuestLevel'], c['MinLevel'], c['ZoneOrSort'])
    # secondary: exiles
    qs = set(qids)
    exq = collections.defaultdict(list)
    for r in ex('quest_startend'):
        if r['quest_id'] in qs:
            exq[r['quest_id']].append(f"type{r['type']}:{r['type_id']}:m{r['method']}")
    exsp = collections.defaultdict(list)
    for r in ex('creature_spawn'):
        if r['entry'] in need_cr:
            exsp[r['entry']].append({k: r[k] for k in ('guid', 'map_id', 'x', 'y', 'z', 'area_id', 'zone_x_pct', 'zone_y_pct')})
    exl = collections.defaultdict(list)
    for t, k in (('creature_loot', 'entry'), ('gameobject_loot', 'entry'), ('item_loot', 'entry'), ('npc_vendor', 'entry'),
                 ('reference_loot', 'entry'), ('pickpocket_loot', 'entry'), ('skinning_loot', 'entry')):
        for r in ex(t):
            if r['item_id'] in need_items:
                exl[r['item_id']].append(f"{t}:{r[k]}:{r.get('chance', '')}")
    for q, o in out.items():
        o['ex_startend'] = exq.get(q, [])
        for ob in o.get('objectives', []):
            if 'cr' in ob:
                ob['ex_spawns'] = exsp.get(ob['cr'], [])[:6]
        for itm in o.get('items', []) + ([o['src_item']] if 'src_item' in o else []):
            l = exl.get(itm['item'], [])
            itm['ex_sources'] = l[:12]
            itm['ex_sources_n'] = len(l)
            itm['ex_sources_ours'] = sum(1 for x in l if x.split(':')[1] in ct or x.split(':')[1] in gt)
    json.dump(out, sys.stdout, indent=1)


if __name__ == '__main__':
    main(sys.argv[1:])
