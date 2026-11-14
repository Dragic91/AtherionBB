#!/usr/bin/env python3
"""P19-REST: one line per quest from p19_rest_quests.py output: what still blocks it (ours) and what a secondary source adds."""
import json, sys
d = json.load(open(sys.argv[1]))
for q, o in sorted(d.items(), key=lambda x: int(x[0])):
    if o['cache_row'] is None:
        print(f"{q}\tNOCACHE\tin_db={o['in_db']}"); continue
    b = []
    for ob in o.get('objectives', []):
        if 'cr' in ob:
            st = 'ok' if ob['tmpl'] and ob['spawns'] else ('notmpl' if not ob['tmpl'] else 'nospawn')
            ex = f"+ex{len(ob['ex_spawns'])}" if ob.get('ex_spawns') else ''
            b.append(f"cr{ob['cr']}[{ob['cache_name'] or ob.get('db_name')}]:{st}{ex}")
        else:
            st = 'ok' if ob['tmpl'] and ob['spawns'] else ('notmpl' if not ob['tmpl'] else 'nospawn')
            b.append(f"go{ob['go']}[{ob['cache_name']}]:{st}")
    for itm in o.get('items', []) + ([dict(o['src_item'], src=1)] if 'src_item' in o else []):
        st = 'ok' if itm['tmpl'] and itm['sources'] else ('notmpl' if not itm['tmpl'] else 'nosrc')
        ex = f"+ex{itm['ex_sources_n']}/{itm['ex_sources_ours']}ours" if itm['ex_sources_n'] else ''
        b.append(f"{'SRC' if itm.get('src') else ''}it{itm['item']}[{itm.get('cache_name')}]:{st}{ex}")
    print(f"{q}\t{o['title']}\tL{o['level']}\tdb={int(o['in_db'])}\tS={','.join(o['starters']) or '-'}\tE={','.join(o['enders']) or '-'}\tEX={','.join(o['ex_startend']) or '-'}\t{' '.join(b)}")
