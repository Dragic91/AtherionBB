"""inventory.py - retail's visible transmog sets against our client tables: which are complete and drawable, which we list today,
and for every set that is not complete, what it lacks.

  python -I inventory.py [--dbc <DBFilesClient dir>] [--stage <extra stage root> ...] [--tag <name>]

Writes D:\\atherion-work\\wardrobe-sets\\inventory[-<tag>].json (per set, per piece) and gap_report[-<tag>].md.
Full = every distinct appearance of the set's TransmogSetItem rows (primary AND alternate looks; sources of one appearance are
interchangeable, as in retail's collection and AtherionWoW's source_of_ima) resolves to one of our items whose display draws on
all 22 bodies (tsets.display_problems). A TransmogSetItem whose ItemModifiedAppearance retail's own table lacks fails the set."""
import argparse
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tsets  # noqa: E402
from retail_tables import load, OUT  # noqa: E402

ECL = r'E:\Bronzebeard\external\Eclipse-DEV\work\bb'
ECL_DB2 = os.path.join(r'E:', os.sep, 'Bronzebeard', 'external', 'Eclipse-DEV', 're', 'out', 'races', 'db2-12.1.0.69933')


_old = None


def old_ias():
    """ItemAppearance ids of the 12.1.0.69933 tables the Eclipse bb line was planned from"""
    global _old
    if _old is None:
        import csv
        p = os.path.join(ECL_DB2, 'ItemAppearance.csv')
        _old = {int(r['ID']) for r in csv.DictReader(open(p, encoding='utf-8', newline=''))}
    return _old


def eclipse_state(missing, plan, retail, a):
    """why we have no item for retail appearance a"""
    ia = retail.ia.get(a)
    disp = ia['ItemDisplayInfoID'] if ia else 0
    m = missing.get(str(a))
    if not m:
        if a not in old_ias():
            return 'new since 12.1.0 (not in the Eclipse build tables)', disp
        return 'Eclipse judged it native but no usable native item carries it', disp
    e = plan.get(str(m['display'])) or plan.get(str(disp))
    if not e or not isinstance(e, dict):
        return 'display never planned (missing.json, not plan.json)', disp
    if e.get('ok') in (False, 'False'):
        return 'build failed: ' + str(e.get('err') or e.get('error') or '')[:60], disp
    if e.get('ok'):
        return 'built but not exported as an item', disp
    return 'planned, never built', disp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dbc', default=os.path.join(tsets.TM, 'out-full', 'stage', 'DBFilesClient'))
    ap.add_argument('--stage', action='append', default=[])
    ap.add_argument('--tag', default='')
    args = ap.parse_args()
    t = load()
    retail = tsets.Retail(t)
    vis, exc = tsets.retail_visible(t)
    ours = tsets.Ours(args.dbc)
    files = tsets.Files([os.path.join(tsets.TM, 'out-full', 'stage')] + args.stage)
    missing = json.load(open(os.path.join(ECL, 'inventory', 'missing.json')))
    plan = json.load(open(os.path.join(ECL, 'plan.json')))

    listed = collections.defaultdict(list)          # retail set -> our ItemSet ids
    for r in ours.sets.rows:
        if r[0] >= tsets.SET_BASE:
            listed[(r[0] - tsets.SET_BASE) % 10000].append(r[0])
    cache = {}

    def check(a):
        if a in cache:
            return cache[a]
        cands = tsets.resolve(retail, ours, a)
        best, tried = None, []
        for i in cands:
            p, notes = tsets.display_problems(ours, files, i)
            tried.append({'item': i, 'problems': p, 'notes': notes})
            if not p:
                best = {'item': i, 'notes': notes, 'wardrobe_row': i in ours.wardrobe_items}
                break
        res = {'a': a, 'inv': retail.inv_of_ia(a), 'ok': best is not None, 'use': best, 'tried': tried}
        if not cands:
            res['gap'], res['display'] = eclipse_state(missing, plan, retail, a)
        elif not best:
            res['gap'] = 'not drawable: ' + '; '.join(tried[0]['problems'])[:200]
            res['display'] = (retail.ia.get(a) or {}).get('ItemDisplayInfoID', 0)
        cache[a] = res
        return res

    sets_out = {}
    st = collections.Counter()
    for sid, info in sorted(vis.items()):
        apps, lost = retail.set_appearances(sid)
        pieces = [dict(check(a), primary=prim, slot=tsets.SLOT_NAME.get(inv, str(inv))) for a, inv, prim in apps]
        bad = [p for p in pieces if not p['ok']]
        prim_bad = [p for p in bad if p['primary']]
        status = 'complete' if not bad and not lost else 'incomplete'
        sets_out[sid] = dict(info, status=status, retail_ima_lost=lost, pieces=pieces, listed=listed.get(sid, []),
                             primary_only_complete=not prim_bad and not lost)
        st[status] += 1
        st[status + (' / listed' if listed.get(sid) else ' / not listed')] += 1
    # our listed sets that are not (any more) retail-visible
    stale = {sid: ids for sid, ids in listed.items() if sid not in vis}

    # gap detail
    gap_pieces = {}
    for s in sets_out.values():
        if s['status'] == 'complete':
            continue
        for p in s['pieces']:
            if not p['ok']:
                g = gap_pieces.setdefault(p['a'], {'a': p['a'], 'slot': p['slot'], 'gap': p['gap'], 'display': p.get('display'),
                                                    'sets': []})
                g['sets'].append(s['id'])
    reason_sets = collections.Counter()
    for s in sets_out.values():
        if s['status'] == 'complete':
            continue
        rs = set()
        if s['retail_ima_lost']:
            rs.add('retail table lacks a piece (encrypted / removed ItemModifiedAppearance)')
        for p in s['pieces']:
            if not p['ok']:
                rs.add(p['gap'].split(':')[0] + ' (' + ('helm' if p['slot'] == 'head' else 'weapon/shield/held' if p['inv'] in tsets.WEAPON_INV else 'armour') + ')')
        for r in rs:
            reason_sets[r] += 1
    gap_by = collections.Counter((g['gap'].split(':')[0], g['slot']) for g in gap_pieces.values())

    tag = ('-' + args.tag) if args.tag else ''
    os.makedirs(OUT, exist_ok=True)
    json.dump({'build': t['_build'], 'visible': len(vis), 'excluded': collections.Counter(exc.values()), 'counts': st,
               'sets': sets_out, 'stale_listed': stale, 'gap_pieces': gap_pieces},
              open(os.path.join(OUT, 'inventory%s.json' % tag), 'w'), indent=0, default=list)
    tagc = collections.Counter(tg for s in vis.values() for tg in s['tags'])
    comp = [s for s in sets_out.values() if s['status'] == 'complete']
    tagc_ok = collections.Counter(tg for s in comp for tg in s['tags'])
    L = ['# Wardrobe sets gap report%s' % tag, '', 'Retail build %s, our tables %s' % (t['_build'], args.dbc), '',
         '## Retail visible sets', '', '- TransmogSet rows: %d' % len(t['TransmogSet']),
         '- excluded: ' + ', '.join('%s %d' % kv for kv in collections.Counter(exc.values()).most_common()),
         '- visible (rule in tsets.retail_visible): **%d**' % len(vis),
         '- tags among visible (complete): ' + ', '.join('%s %d (%d)' % (k, v, tagc_ok[k]) for k, v in tagc.most_common()), '',
         '## Against our tables', '']
    L += ['- %s: %d' % kv for kv in sorted(st.items())]
    L += ['- primary-only complete but an alternate look missing: %d' % sum(1 for s in sets_out.values()
                                                                             if s['status'] != 'complete' and s['primary_only_complete']),
          '- listed today but not retail-visible under this rule: %d retail ids (%d ItemSet rows)' % (len(stale), sum(map(len, stale.values()))),
          '', '## Incomplete sets by what they lack (a set counts once per reason)', '']
    L += ['- %s: %d' % kv for kv in reason_sets.most_common()]
    L += ['', '## Missing pieces (distinct appearances) by gap and slot', '', '| gap | slot | appearances |', '|---|---|---|']
    L += ['| %s | %s | %d |' % (k[0], k[1], v) for k, v in sorted(gap_by.items(), key=lambda kv: -kv[1])]
    L += ['', 'Distinct missing appearances: %d; their retail displays: %d' % (
        len(gap_pieces), len({g['display'] for g in gap_pieces.values()}))]
    open(os.path.join(OUT, 'gap_report%s.md' % tag), 'w', encoding='utf-8').write('\n'.join(L) + '\n')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
