"""Manastorm S3 review 2, findings 3 and 4: the creature overlay by provenance, and CoA's run-only SmartAI (a part of
manastorm_load_checks.py).

Main's rule: the overlay carries only Ascension's and CoA's changes to Manastorm's content and the bosses' Ascension
kits. Every other difference is excluded with its reason: AzerothCore version drift (ours is the AzerothCore we run),
CoA's realm-wide tuning for classless characters (section 1b: our 3.3.5 classes), CoA's own heroic and mythic
difficulties (a run's difficulty is 0), and the world scaling for CoA's level-60 cap.

The creatures: scope "dungeon floors" is the first pass's 850 (every creature on an enabled floor's instance map and
every segment route GUID's: world_data_diffs.tsv), and scope "native floor population" is the creatures the 15
native-map floors copy from CoA's continents (floor_spawn_remap.tsv), less those already in the first scope.

Every difference between CoA's row (the repack copy) and ours (ale_world, SELECT only) in creature_template,
smart_scripts, conditions (SmartAI conditions), creature_template_resistance, creature_template_model,
creature_loot_template and the reference loot under it, and the whole of creature_classlevelstats and spell_threat, is
traced to the statement of CoA's SQL that set it last (manastorm_provenance.py). `git blame` of that line gives the
commit. Each commit is classified once (COMMITS below, with its reason), and every row takes its commit's class:
kept, adjusted or excluded.

Inputs: overlay_coa_rows.tsv (CoA's rows of those tables for those creatures; --live-coa writes it from the copy).
Outputs:
  overlay_diffs.tsv          every difference: scope, table, key, field, ours, CoA's, the statement, the commit, class
  overlay_commits.tsv        every commit behind a difference: rows per table, its class and the reason
  overlay_summary.tsv        counts per scope, table, class
  run_smart_scripts.tsv      the run-only SmartAI store: per creature, CoA's whole row set as it loads at difficulty 0
  run_smart_entries.tsv      per creature: rows CoA has, rows that load at difficulty 0, dead rows, broken links, and why
                             the creature is or is not in the store
  smart_id_collisions.tsv    CoA's SmartAI rows whose key our realm uses for another row: new ids, links rewritten
"""
from __future__ import annotations

import collections
import json
import re

TABLES = ('creature_template', 'smart_scripts', 'conditions', 'creature_template_resistance', 'creature_template_model',
          'creature_loot_template', 'reference_loot_template', 'creature_classlevelstats', 'spell_threat')
SKIP_FIELDS = {'VerifiedBuild', 'comment', 'Comment'}
# SmartAI event flags (SmartScriptMgr.h:1961-1972) and the loading rule (SmartScript.cpp:5383-5392 in ours, 5407-5416 in CoA's):
# a row with any difficulty flag loads only on a dungeon map whose spawn mode's flag it carries; on any other map never
FLAG_DIFFICULTY = {0: 0x02, 1: 0x04, 2: 0x08, 3: 0x10}
FLAG_DIFFICULTY_ALL = 0x1E
FLAG_DEBUG_ONLY = 0x80

# Each CoA commit behind a difference, decided once: (class, reason). A commit our AzerothCore also has is upstream.
UPSTREAM = ('excluded', "AzerothCore version drift: the commit is upstream AzerothCore's (our checkout has it); ours is the AzerothCore we run")
COMMITS = {}   # filled from overlay_commit_rules.tsv (committed, one row per CoA commit, with main's rule as its reason)


def load_rules(lc):
    """commit -> [(table or '*', field or '*', class, reason)], the most specific first."""
    p = lc.DATA / 'overlay_commit_rules.tsv'
    out = collections.defaultdict(list)
    if p.exists():
        for r in lc.read_tsv(p):
            out[r['commit']].append((r['table'], r['field'], r['class'], r['reason']))
    for v in out.values():
        v.sort(key=lambda x: (x[0] == '*', x[1] == '*'))
    return out


def rule_for(rules, commit, table, field):
    for t, f, cls, reason in rules.get(commit, []):
        if t in ('*', table) and f in ('*', field):
            return cls, reason
    return None


def our_spells(lc):
    import struct
    b = (lc.OUR_DBC / 'Spell.dbc').read_bytes()
    _, n, _, rs, _ = struct.unpack('<4s4I', b[:20])
    return {struct.unpack_from('<I', b, 20 + i * rs)[0] for i in range(n)}


def scopes(lc, cols):
    a, _, _, _ = lc.enabled_floor_creatures(cols)
    b = {int(r['entry']) for r in lc.read_tsv(lc.prior('floor_spawn_remap.tsv')) if r['kind'] == 'creature' and r['disposition'] == 'copied'}
    return sorted(a), sorted(b - set(a))


def regenerate(lc, out, cols):
    a, b = scopes(lc, cols)
    entries = a + b
    cdb = lc.coa_db()
    rows = []

    def grab(table, where, label=None):
        c = cdb.columns('acore_world', table)
        got = cdb.select('acore_world', table, c, where)
        for r in got:
            rows.append([label or table, json.dumps(r, separators=(',', ':'))])
        return got
    inl = lambda ids: ','.join(map(str, sorted(ids))) or '0'   # noqa: E731
    for i in range(0, len(entries), 2000):
        part = inl(entries[i:i + 2000])
        ct = grab('creature_template', f'entry IN ({part})')
        grab('smart_scripts', f'source_type=0 AND entryorguid IN ({part})')
        grab('conditions', f'SourceTypeOrReferenceId=22 AND SourceEntry IN ({part})')
        grab('creature_template_resistance', f'CreatureID IN ({part})')
        grab('creature_template_model', f'CreatureID IN ({part})')
        loot = {int(r['lootid']) for r in ct if r.get('lootid') not in (None, '0')}
        refs = {int(r['Reference']) for r in grab('creature_loot_template', f'Entry IN ({inl(loot)})') if r.get('Reference') not in (None, '0')}
        seen = set()
        while refs - seen:
            new = refs - seen
            seen |= new
            refs |= {int(r['Reference']) for r in grab('reference_loot_template', f'Entry IN ({inl(new)})') if r.get('Reference') not in (None, '0')}
    grab('creature_classlevelstats', '1=1')
    grab('coa_boss_flex', '1=1')   # mod-coa-raid-difficulty's flex health (FlexHealth.cpp)
    grab('spell_threat', '1=1')
    lc.write_tsv(out / 'overlay_coa_rows.tsv', ['table', 'row'], rows)
    print(f'overlay: --live-coa wrote {len(rows)} rows of CoA\'s for {len(a)} + {len(b)} creatures')


FLEX_MIN_PLAYERS, FLEX_MAX_PLAYERS = 10, 25   # FlexHealth.cpp:49-50
RUN_MAX_MEMBERS = 5                           # ManastormLimits::MaxMembers


def flex_table(lc, coa):
    """review 2 finding 3: coa_boss_flex inside a run, read from FlexHealth.cpp to the line. ApplyFlex (132-163) runs at
    OnCreatureSelectLevel (170-173) and again at every OnUnitEnterCombat (181-185), on any raid map (134: IsRaid, no
    private-instance test), keyed by entry % 100000 (81-84), for the map's spawn mode (144: a run's is 0, so hp_d0). It
    counts the map's non-GM players clamped to 10..25 (55-64), multiplies hp_d0 by them and by the rank's health rate
    (115-130, 151: 1 in CoA's worldserver.conf), and keeps the health percentage (154-159). Manastorm multiplies a
    creature's health by its depth and group curves (and the objective by Chaotic Link) when the stage activates
    (ManastormMgr.cpp:6581-6662, from 6060-6090), from the health it has then; at the pull ApplyFlex sets the base value
    again and UpdateMaxHealth (156-158) drops those multipliers. Manastorm's own OnUnitEnterCombat (ManastormMgr.cpp:8248)
    rescales nothing. So a flex creature's health in a CoA run, from the pull on, is hp_d0 x 10."""
    segs = [r for r in lc.read_tsv(lc.DATA / 'custom_manastorm_segment.tsv') if r['final'] == 'module' and r['enabled'] == '1']
    on = collections.defaultdict(set)
    for r in segs:
        for e in (r['objective_creature_entry'], r['runtime_objective_creature_entry']):
            if e not in (None, '', '0'):
                on[int(e)].add(f'{r["segment_id"]} (map {r["map_id"]})')
    ct = {int(k[0]): d for k, d in coa['creature_template'].items()}
    rows = []
    players = max(FLEX_MIN_PLAYERS, min(FLEX_MAX_PLAYERS, RUN_MAX_MEMBERS))
    for k, d in sorted(coa.get('coa_boss_flex', {}).items(), key=lambda x: int(x[0][0])):
        e = int(d['entry'])
        hp0 = int(d['hp_d0'])
        t = ct.get(e) or {}
        rank = t.get('rank')
        if hp0 == 0:
            health = "no flex at difficulty 0: the template's health, then Manastorm's curves"
        elif hp0 < 0:
            health = f'{-hp0} x 25 = {-hp0 * 25} (a negative column: always 25 players)'
        else:
            health = f'{hp0} x {players} = {hp0 * players}'
        rows.append([e, t.get('name', ''), rank, t.get('HealthModifier', ''), hp0, d['hp_d1'], d['hp_d2'], d['hp_d3'], players, 1, health,
                     ', '.join(sorted(on.get(e, []))) or "not a floor objective (an add or trash on the floor's map)"])
    lc.write_tsv(lc.OUT / 'flex_health.tsv', ['entry', 'name', 'rank', "CoA's HealthModifier", 'hp_d0 (per player)', 'hp_d1', 'hp_d2', 'hp_d3',
                                              'players counted in a run (clamped 10..25)', "health rate (CoA's worldserver.conf)",
                                              'health in a CoA run from the pull on (hp_d0 x players x rate)', 'objective of segments'], rows)
    print(f'flex: {len(rows)} creatures with flex health; {sum(1 for r in rows if r[4])} flexed at difficulty 0')
    return True


def keyof(table, r):
    import manastorm_provenance as mp
    return tuple(str(r.get(c)) if r.get(c) is not None else None for c in mp.KEYS[table])


def check_overlay(lc, ours, cols, mutate=False):
    import manastorm_provenance as mp
    D, OUT = lc.DATA, lc.OUT
    rules = load_rules(lc)
    a, b = scopes(lc, cols)
    scope_of = {e: 'dungeon floors' for e in a}
    scope_of.update({e: 'native floor population' for e in b})
    coa = collections.defaultdict(dict)
    for r in lc.read_tsv(lc.prior('overlay_coa_rows.tsv')):
        d = json.loads(r['row'])
        coa[r['table']][keyof(r['table'], d)] = d
    # our rows, the same keys
    our = collections.defaultdict(dict)
    entries = a + b

    def sel(table, where):
        c = ours.columns(ours.schema, table)
        for r in ours.select(ours.schema, table, c, where):
            our[table][keyof(table, r)] = r
        return c
    inl = lambda ids: ','.join(map(str, sorted(ids))) or '0'   # noqa: E731
    our_cols = {}
    for i in range(0, len(entries), 2000):
        part = inl(entries[i:i + 2000])
        our_cols['creature_template'] = sel('creature_template', f'entry IN ({part})')
        our_cols['smart_scripts'] = sel('smart_scripts', f'source_type=0 AND entryorguid IN ({part})')
        our_cols['conditions'] = sel('conditions', f'SourceTypeOrReferenceId=22 AND SourceEntry IN ({part})')
        our_cols['creature_template_resistance'] = sel('creature_template_resistance', f'CreatureID IN ({part})')
        our_cols['creature_template_model'] = sel('creature_template_model', f'CreatureID IN ({part})')
    loot_ids = {int(r['lootid']) for r in our['creature_template'].values() if r.get('lootid') not in (None, '0')} | \
               {int(r['lootid']) for r in coa['creature_template'].values() if r.get('lootid') not in (None, '0')}
    our_cols['creature_loot_template'] = sel('creature_loot_template', f'Entry IN ({inl(loot_ids)})')
    ref_ids = {int(k[0]) for k in coa['reference_loot_template']}
    ref_ids |= {int(r['Reference']) for r in our['creature_loot_template'].values() if r.get('Reference') not in (None, '0')}
    our_cols['reference_loot_template'] = sel('reference_loot_template', f'Entry IN ({inl(ref_ids)})')
    our_cols['creature_classlevelstats'] = sel('creature_classlevelstats', '1=1')
    our_cols['spell_threat'] = sel('spell_threat', '1=1')
    # which creature a loot row belongs to
    loot_owner = collections.defaultdict(set)
    for side in (coa, our):
        for r in side['creature_template'].values():
            if r.get('lootid') not in (None, '0'):
                loot_owner[r['lootid']].add(int(r['entry']))

    def scope(table, key):
        if table in ('creature_template',):
            return scope_of.get(int(key[0]), '?')
        if table == 'smart_scripts' or table == 'conditions':
            e = int(key[0] if table == 'smart_scripts' else key[2])
            return scope_of.get(e, '?')
        if table in ('creature_template_resistance', 'creature_template_model'):
            return scope_of.get(int(key[0]), '?')
        if table == 'creature_loot_template':
            owners = loot_owner.get(key[0], set())
            return 'dungeon floors' if owners & set(a) else 'native floor population' if owners else '?'
        if table == 'reference_loot_template':
            return 'loot references (both scopes)'
        return 'realm-wide table'
    diffs = []
    for table in TABLES:
        common = [c for c in (our_cols.get(table) or []) if c not in SKIP_FIELDS]
        ks = set(coa[table]) | set(our[table])
        for k in sorted(ks, key=lambda x: [int(v) if v and re.fullmatch(r'-?\d+', v) else 0 for v in x]):
            c, o = coa[table].get(k), our[table].get(k)
            if table == 'reference_loot_template' and c is None:
                continue   # a reference CoA never names from these creatures
            if c is None:
                diffs.append([table, k, '(row)', 'present', 'absent in CoA'])
            elif o is None:
                if table == 'creature_template':
                    continue   # CoA's own creature: added, not changed (world_id_ranges.tsv)
                diffs.append([table, k, '(row)', 'absent', 'present'])
            elif table != 'conditions':
                for f in common:
                    if not lc.same(o.get(f), c.get(f)):
                        diffs.append([table, k, f, o.get(f), c.get(f)])
    if mutate == 'overlay':
        diffs.append(['creature_template', ('999999',), 'HealthModifier', '1', '9'])
        print('mutation: a difference on creature 999999, which no statement of CoA sets')
    # provenance
    ix = mp.Index(lc.REF, TABLES)
    oix = mp.Index(lc.OUR_CORE, TABLES)
    bl, obl = mp.Blame(lc.REF, lc.OUR_CORE), mp.Blame(lc.OUR_CORE, lc.OUR_CORE)
    out, fails = [], []
    # SmartAI rows of source type 1 (gameobject) and 9 (timed action list) a kept commit writes (review 3): the overlay
    # carries creature (source type 0) rows only, so a kept commit's row of another source type would be lost; there must
    # be none. Every applied statement on such a key is blamed; a commit kept by the rules is listed and fails.
    other = []
    seen = set()
    for (table, key), evs in ix.rows.items():
        if table != 'smart_scripts' or key[1] not in ('1', '9'):
            continue
        for order, rel, line, op, cols_, vals in evs:
            if order[0] == 1 or (rel, line) in seen:
                continue
            seen.add((rel, line))
            other.append((key, rel, line, op))
    for (table, k0), pats in ix.patterns.items():
        if table != 'smart_scripts':
            continue
        for order, rel, off, op, fields, pins, st, line_of in pats:
            stp = pins.get('source_type')
            if order[0] == 1 or stp is None or not ({'1', '9'} & stp.vals):
                continue
            ln = line_of(off)
            if (rel, ln) not in seen:
                seen.add((rel, ln))
                other.append((('?', ','.join(sorted(stp.vals))), rel, ln, op))
    if mutate == 'overlay_sai':
        k = next(c for c, cl in ((c, r) for c, rs in rules.items() for r in rs) if cl[2] == 'kept')
        other.append((('99999', '9', '0', '0'), 'MUTATION', 0, 'INSERT'))
        print(f'mutation: a source type 9 row written by kept commit {k}')
    other_rows = []
    for key, rel, line, op in other:
        if rel == 'MUTATION':
            c, d = k, 'injected'
        else:
            c = bl.line(rel, line)
            d = bl.describe(c)[0] if c else ''
            c = c[:9] if c else ''
        rule = rule_for(rules, c, 'smart_scripts', '*') if c else None
        cls = (rule[0] if rule else 'kept' if rel.startswith('modules/mod-manastorm-endless/') else
               'excluded (upstream or a commit with no rule)')
        if cls in ('kept', 'adjusted'):
            other_rows.append(['|'.join(key), rel, line, op, d, cls])
            fails.append(f'smart_scripts source type {key[1]} row {"|".join(key)} written by kept commit {c} ({rel}:{line})')
    lc.write_tsv(OUT / 'kept_smart_other_sources.tsv', ['key', 'file', 'line', 'op', 'commit', 'class'], other_rows)
    print(f'smart scripts of source type 1 and 9: {len(other)} applied statements; {len(other_rows)} written by a kept commit')
    spells = our_spells(lc)
    per_commit = collections.defaultdict(collections.Counter)
    subj = {}
    for table, k, field, ov, cv in diffs:
        fld = None if field == '(row)' else field
        crow, orow = coa[table].get(k), our[table].get(k)
        note = ''
        if field == '(row)' and cv.startswith('absent'):
            ev = ix.last_delete(table, k, orow)
            if ev:
                where, side = ev, 'coa'
            else:
                win, _, _, _ = oix.last_setter(table, k, None, orow)
                where, side = win, 'ours'
                note = 'CoA never deletes it: our AzerothCore adds it'
        else:
            win, free, arch, _ = ix.last_setter(table, k, fld, crow)
            where, side = win, 'coa'
            if free:
                note = 'an UPDATE whose WHERE pins no key ran after it: ' + '; '.join(f'{e[1]}:{e[2]}' for e in free[:2])
            if win and win[0][0] == 0 and arch:
                note = (note + '; ' if note else '') + f'base dump value; the archived statement behind it: {arch[1]}:{arch[2]}'
        commit = desc = None
        upstream = False
        if where:
            b_ = bl if side == 'coa' else obl
            commit = b_.line(where[1], where[2])
            if commit:
                desc, upstream = b_.describe(commit)
                if side == 'ours':
                    upstream = True
        if commit is None and table == 'spell_threat' and field == '(row)' and int(k[0]) not in spells:
            cls, reason = ('excluded', "a threat row for a spell of CoA's own (absent in our Spell.dbc), which no statement of CoA's SQL at "
                           "029d5025e inserts (the repack's database holds it): there is no spell of ours for it to apply to")
        elif commit is None and table in ('creature_loot_template', 'reference_loot_template'):
            cls, reason = ('excluded', "CoA's loot (its items and drop tables): section 1b, a run's rewards come from our catalogue; no statement of "
                           "CoA's SQL at 029d5025e makes the row (the repack's database holds it)")
        elif commit is None:
            cls, reason = 'UNRESOLVED', 'no statement of CoA\'s SQL sets this value'
        elif where and 'pins no key' in where[3]:
            cls, reason = ('UNRESOLVED', "only an UPDATE whose WHERE pins no key could have set it, and its other terms could not be tested "
                           "on a row of CoA's")
        elif upstream:
            cls, reason = UPSTREAM
        elif rule_for(rules, commit[:9], table, field):
            cls, reason = rule_for(rules, commit[:9], table, field)
        elif where and where[1].startswith('modules/mod-manastorm-endless/'):
            cls, reason = 'kept', "Manastorm's own content (mod-manastorm-endless)"
        else:
            cls, reason = 'UNCLASSIFIED', 'a CoA commit with no rule in overlay_commit_rules.tsv'
        # A row CoA removes twice (S3 review 5, finding 1): when a later, excluded commit deletes again a row a kept commit
        # had already deleted, and nothing inserts it between, the removal is the kept commit's too (#7450's despawn row of
        # Ragglesnout 7354, deleted again by #7999's rewrite of its rows).
        if field == '(row)' and cv.startswith('absent') and where and side == 'coa' and cls not in ('kept', 'adjusted'):
            evs = [e for e in ix.events(table, k, None, orow) if e[0][0] != 1]
            last_ins = max((e[0] for e in evs if not e[3].startswith('DELETE')), default=None)
            for e in reversed([e for e in evs if e[3].startswith('DELETE') and (last_ins is None or e[0] > last_ins) and e != where]):
                c2 = bl.line(e[1], e[2])
                r2 = rule_for(rules, c2[:9], table, field) if c2 else None
                if r2 and r2[0] in ('kept', 'adjusted'):
                    note = (note + '; ' if note else '') + (f'also deleted later by {where[1]}:{where[2]} ({desc}, {cls}); the '
                                                            f'removal is the kept commit\'s')
                    where, commit = e, c2
                    desc, upstream = bl.describe(c2)
                    cls, reason = r2
                    break
        if cls in ('UNRESOLVED', 'UNCLASSIFIED'):
            fails.append(f'{table} {"|".join(map(str, k))} {field}: {cls} ({desc or "no commit"})')
        sc = scope(table, k)
        per_commit[(commit[:9] if commit else '-', desc or '-', cls, reason)][(sc, table)] += 1
        out.append([sc, table, '|'.join('' if v is None else v for v in k), field, ov, cv,
                    f'{where[1]}:{where[2]} ({where[3]})' if where else '', desc or '', 'upstream' if upstream else 'CoA' if commit else '',
                    cls, reason, note])
    lc.write_tsv(OUT / 'overlay_diffs.tsv', ['scope', 'table', 'key', 'field', 'ours (ale_world)', "CoA's (repack)", 'statement (file:line)',
                                             'commit (git blame of that line)', 'whose', 'class', 'reason', 'note'], out)
    crow = []
    for (c, d, cls, reason), cnt in sorted(per_commit.items(), key=lambda x: -sum(x[1].values())):
        crow.append([c, d, sum(cnt.values()), '; '.join(f'{s} {t} {n}' for (s, t), n in sorted(cnt.items())), cls, reason])
    lc.write_tsv(OUT / 'overlay_commits.tsv', ['commit', 'subject', 'differences', 'by scope and table', 'class', 'reason'], crow)
    summ = collections.Counter((r[0], r[1], r[9]) for r in out)
    lc.write_tsv(OUT / 'overlay_summary.tsv', ['scope', 'table', 'class', 'differences'], [[s, t, c, n] for (s, t, c), n in sorted(summ.items())])
    # a kept field that names a row of a table the overlay excludes would point a run at a row it never gets (review 3):
    # every loot table is excluded (section 1b), so a kept lootid, pickpocketloot or skinloot fails
    ref_fields = {'lootid': 'creature_loot_template', 'pickpocketloot': 'pickpocketing_loot_template', 'skinloot': 'skinning_loot_template'}
    kept_tables = {r[1] for r in out if r[9] in ('kept', 'adjusted')}
    if mutate == 'overlay_loot':
        for r in out:
            if r[1] == 'creature_template' and r[3] == 'lootid':
                r[9] = 'kept'
                print(f'mutation: creature {r[2]}\'s lootid difference made kept')
                break
    for r in out:
        if r[1] == 'creature_template' and r[3] in ref_fields and r[9] in ('kept', 'adjusted') and ref_fields[r[3]] not in kept_tables:
            fails.append(f'creature {r[2]}: {r[3]} is kept, and its table {ref_fields[r[3]]} is excluded')
    first = sum(1 for r in out if r[0] == 'dungeon floors' and r[1] in ('creature_template', 'smart_scripts', 'conditions'))
    committed = len(lc.read_tsv(D / 'world_data_diffs.tsv'))
    print(f'overlay: {len(out)} differences; the first pass\'s scope and tables {first} (world_data_diffs.tsv {committed}); '
          f'classes {dict(collections.Counter(r[9] for r in out))}; {len(crow)} commits')
    if not mutate and first != committed:
        fails.append(f'the first pass\'s scope has {first} differences, world_data_diffs.tsv {committed}')
    for f in fails[:10]:
        print('FAIL overlay', f)
    return not fails, out, coa, our


def smart_store(lc, ours, out_rows, coa, our, cols, mutate=False):
    """Per creature with a kept SmartAI difference: OUR rows with only the kept differences applied (main's decision, S3
    review 4 finding 1: excluded rows do not enter, excluded field changes stay ours), as the set loads at difficulty 0 on
    the map the floor runs on; every row set and decision listed. A store row carrying a difference that is not kept
    fails (--mutate store)."""
    OUT = lc.OUT
    segs = [r for r in lc.read_tsv(lc.DATA / 'custom_manastorm_segment.tsv') if r['final'] == 'module' and r['enabled'] == '1']
    # the map each creature runs on in a run: an instance map is a dungeon at difficulty 0 (the run type's); a native
    # floor's map is a dungeon too (Ascension's Map row, instance type 1) at difficulty 0, while CoA ran it on its
    # continent (not a dungeon: no difficulty-flagged row ever loads there)
    a, b = scopes(lc, cols)
    kept = collections.defaultdict(list)
    for r in out_rows:
        if r[1] == 'smart_scripts':
            kept[int(r[2].split('|')[0])].append(r)
    rows, entries = [], []
    index = []   # the store's own index (S3 review 5, finding 1): every entry in the store, its row count, even 0
    by_entry = collections.defaultdict(list)
    for k, d in coa['smart_scripts'].items():
        by_entry[int(k[0])].append(d)
    our_by = collections.defaultdict(list)
    for k, d in our['smart_scripts'].items():
        our_by[int(k[0])].append(d)
    ct = coa['creature_template']
    oct_ = our['creature_template']
    fails = []
    SS_KEY = ('entryorguid', 'source_type', 'id', 'link')
    allowed = {}   # (key, field) -> the value a kept difference gives; (key, '(row)') -> 'add' or 'remove'
    for e in sorted(set(by_entry) | set(kept)):
        diffs = kept.get(e, [])
        classes = collections.Counter(r[9] for r in diffs)
        cont = e in set(b)   # a native floor's creature: CoA ran it on the continent
        # our rows, then only the kept differences
        base = {tuple(str(d[c]) for c in SS_KEY): dict(d) for d in our_by.get(e, [])}
        coa_rows_e = {tuple(str(d[c]) for c in SS_KEY): d for d in by_entry.get(e, [])}
        for r in diffs:
            if r[9] not in ('kept', 'adjusted'):
                continue
            key = tuple(r[2].split('|'))
            if r[3] == '(row)' and r[5] == 'present':
                base[key] = dict(coa_rows_e[key])
                allowed[(key, '(row)')] = 'add'
            elif r[3] == '(row)':
                base.pop(key, None)
                allowed[(key, '(row)')] = 'remove'
            elif key in base:
                base[key][r[3]] = coa_rows_e[key][r[3]] if key in coa_rows_e else r[5]
                allowed[(key, r[3])] = base[key][r[3]]
        if mutate == 'store' and e == 3872:
            key = ('3872', '0', '9000', '0')
            if key in coa_rows_e:
                base[key] = dict(coa_rows_e[key])
                print('mutation: creature 3872\'s excluded row 9000 (#6477) put in the store')
        loads, dead = [], []
        for d in sorted(base.values(), key=lambda d: int(d['id'])):
            fl = int(d['event_flags'] or 0)
            if fl & FLAG_DEBUG_ONLY:
                dead.append((d, 'debug only'))
            elif fl & FLAG_DIFFICULTY_ALL:
                if cont:
                    dead.append((d, f'flags 0x{fl:x}: difficulty-flagged, and CoA ran this creature on its continent (not a dungeon)'))
                elif fl & FLAG_DIFFICULTY[0]:
                    loads.append(d)
                else:
                    dead.append((d, f'flags 0x{fl:x}: no difficulty-0 flag (0x02); FillScript skips it at difficulty 0'))
            else:
                loads.append(d)
        ids = {int(d['id']) for d in loads}
        broken = [d for d in loads if int(d['link'] or 0) and int(d['link']) not in ids]
        orphan = [d for d in loads if d['event_type'] == '61' and not any(int(x['link'] or 0) == int(d['id']) for x in loads)]
        n_kept = classes.get('kept', 0) + classes.get('adjusted', 0)
        # the store row set against ours: every row ours lacks, and every field that differs, must be a kept difference
        if n_kept:
            ours_e = {tuple(str(d[c]) for c in SS_KEY): d for d in our_by.get(e, [])}
            for d in loads:
                key = tuple(str(d[c]) for c in SS_KEY)
                o = ours_e.get(key)
                if o is None:
                    if allowed.get((key, '(row)')) != 'add':
                        fails.append(f'store row {"|".join(key)}: not a row of ours, and no kept difference adds it')
                    continue
                for c in d:
                    if c in ('comment',) or c not in o:
                        continue
                    if not lc.same(o.get(c), d.get(c)) and (key, c) not in allowed:
                        fails.append(f'store row {"|".join(key)} field {c}: {o.get(c)} -> {d.get(c)}, a difference that is not kept')
        ai_c, ai_o = (ct.get((str(e),)) or {}).get('AIName'), (oct_.get((str(e),)) or {}).get('AIName')
        sn_o = (oct_.get((str(e),)) or {}).get('ScriptName')
        in_store = n_kept > 0
        if in_store:
            kd = [r for r in diffs if r[9] in ('kept', 'adjusted')]
            if not loads:
                reason = ('empty: its kept differences remove every row of ours that would load ('
                          + '; '.join(f'{r[2]} {r[3]} by {r[6]}' for r in kd[:4]) + '); the seam uses the empty set, never ours')
            else:
                reason = f'ours with its {len(kd)} kept differences applied'
            index.append([e, 0, len(loads), reason])
            for d in loads:
                rows.append([1, e] + [d.get(c) for c in ('source_type', 'id', 'link', 'event_type', 'event_phase_mask', 'event_chance',
                                                          'event_flags', 'event_param1', 'event_param2', 'event_param3', 'event_param4',
                                                          'event_param5', 'event_param6', 'action_type', 'action_param1', 'action_param2',
                                                          'action_param3', 'action_param4', 'action_param5', 'action_param6', 'target_type',
                                                          'target_param1', 'target_param2', 'target_param3', 'target_param4', 'target_x',
                                                          'target_y', 'target_z', 'target_o', 'comment')])
        why = (f'in the store: {n_kept} of its {len(diffs)} differences are kept' if in_store else
               f'not in the store: none of its {len(diffs)} differences is kept ({", ".join(f"{c} {n}" for c, n in classes.items())}); '
               'ours runs in a run' if diffs else 'no difference from ours')
        if ai_c != ai_o:
            why += f'; AIName ours \'{ai_o or ""}\' (ScriptName \'{sn_o or ""}\'), CoA\'s \'{ai_c or ""}\''
        entries.append([e, 'native floor population' if cont else 'dungeon floors', len(by_entry.get(e, [])), len(our_by.get(e, [])),
                        len(loads), len(dead), '; '.join(f'id {d["id"]}: {w}' for d, w in dead[:6]) + (' ...' if len(dead) > 6 else ''),
                        ','.join(d['id'] + '->' + d['link'] for d in broken) or '', ','.join(d['id'] for d in orphan) or '',
                        dict(classes) if diffs else '', 'yes' if in_store else 'no', why])
    lc.write_tsv(OUT / 'run_smart_scripts.tsv', ['run_type', 'entryorguid', 'source_type', 'id', 'link', 'event_type', 'event_phase_mask',
                                                  'event_chance', 'event_flags', 'event_param1', 'event_param2', 'event_param3', 'event_param4',
                                                  'event_param5', 'event_param6', 'action_type', 'action_param1', 'action_param2',
                                                  'action_param3', 'action_param4', 'action_param5', 'action_param6', 'target_type',
                                                  'target_param1', 'target_param2', 'target_param3', 'target_param4', 'target_x', 'target_y',
                                                  'target_z', 'target_o', 'comment'], rows)
    if mutate == 'store_index':
        index = [x for x in index if x[0] != 1720]
        print('mutation: creature 1720 (Bruegal Ironknuckle, an empty store set) dropped from the store index')
    lc.write_tsv(OUT / 'run_smart_index.tsv', ['entry', 'source_type', 'rows', 'reason'], index)
    # the seam keys on this set (main's decision): every entry "in the store" must be in it, with its rows' count
    idx = {x[0]: x[2] for x in index}
    store_n = collections.Counter(r[1] for r in rows)
    for x in entries:
        if x[10] == 'yes' and x[0] not in idx:
            fails.append(f'entry {x[0]}: in the store, and missing from run_smart_index.tsv: the seam would fall back to ours')
        elif x[0] in idx and idx[x[0]] != store_n.get(x[0], 0):
            fails.append(f'entry {x[0]}: the index says {idx[x[0]]} rows, the store holds {store_n.get(x[0], 0)}')
    # #7450's bosses (rev_20261012_40_dungeon_rare_bosses_always_spawn.sql) for S6's test: each spawned N times in a run
    # instance must always be present
    sql = lc.REF / 'data/sql/updates/pending_db_world/rev_20261012_40_dungeon_rare_bosses_always_spawn.sql'
    t = sql.read_text(encoding='utf-8')
    names = {int(m.group(1)): m.group(2).strip() for m in re.finditer(r'(\d+) ([A-Z][\w\' ]+?)(?=\s{2,}|\s*\d|$)', t.split('DELETE')[0], re.M)}
    inl = [int(x) for x in re.findall(r'\d+', re.search(r'IN \(([^)]*)\)', t).group(1))]
    ent = {x[0]: x for x in entries}
    sp = []
    for e in inl:
        ours_rows = [d for d in our_by.get(e, []) if d['source_type'] == '0' and d['id'] == '0' and d['event_type'] == '37'
                     and d['action_type'] == '41']
        x = ent.get(e)
        st = ('in the store: its set ' + (f'has {idx[e]} rows' if idx.get(e) else 'is empty') + ', without our despawn row'
              if e in idx else 'not on an enabled floor\'s store' if x is None else 'not in the store')
        sp.append([e, names.get(e, ''), 'yes' if ours_rows else 'no', st,
                   'spawn N times in a run instance: present every time' if e in idx else 'S6: check the floor that holds it'])
    lc.write_tsv(OUT / 'test_always_spawn.tsv', ['entry', 'name', 'our despawn row (event 37 -> 41) exists', 'store', 'S6 test'], sp)
    if len(sp) != 22:
        fails.append(f'#7450 lists {len(sp)} bosses, not 22')
    lc.write_tsv(OUT / 'run_smart_entries.tsv', ['entry', 'scope', "CoA's rows", 'our rows', 'rows that load at difficulty 0 in the run',
                                                  'dead rows', 'why dead (first six)', 'loaded links to a dead row (id->link)',
                                                  'loaded link targets nothing reaches (event 61)', 'its differences by class', 'in the store',
                                                  'why'], entries)
    # the spells the store's rows cast or apply: ours, already on the port's list, or owed to it
    import struct
    ours_sp = our_spells(lc)
    b_ = (lc.COA_DBC / 'Spell.dbc').read_bytes()
    _, n, _, rs, _ = struct.unpack('<4s4I', b_[:20])
    coa_sp = {struct.unpack_from('<I', b_, 20 + i * rs)[0] for i in range(n)}
    port = {int(r['id']) for r in lc.read_tsv(lc.DATA / 'assets_dbc_rows.tsv') if r['table'] == 'Spell'}
    acts = {'11': 'cast', '85': 'self cast', '86': 'cross cast', '134': 'invoker cast', '75': 'add aura', '28': 'remove aura'}
    uses = collections.defaultdict(list)
    for r in rows:
        at = str(r[15])
        if at in acts and r[16] not in (None, '0'):
            uses[int(r[16])].append(f'{r[1]} id {r[3]} ({acts[at]})')
    sp_rows = []
    for s in sorted(uses):
        st = ('ours (our Spell.dbc)' if s in ours_sp else 'on the port\'s list (assets_dbc_rows.tsv)' if s in port else
              'OWED: in CoA\'s Spell.dbc, not on the port\'s list; the kit needs it added (main\'s Spell.dbc appendix and spell_dbc)'
              if s in coa_sp else 'MISSING: in neither our Spell.dbc nor CoA\'s')
        if st.startswith('MISSING'):
            fails.append(f'spell {s}: cast by the store, in no Spell.dbc')
        sp_rows.append([s, st, len(uses[s]), '; '.join(uses[s][:6])])
    lc.write_tsv(OUT / 'run_smart_spells.tsv', ['spell', 'status', 'store rows', 'used by (entry, row, action)'], sp_rows)
    owed = sum(1 for r in sp_rows if r[1].startswith('OWED'))
    print(f'smart store: {sum(1 for x in entries if x[10] == "yes")} creatures, {len(rows)} rows; index {len(index)} entries '
          f'({sum(1 for x in index if not x[2])} empty); #7450 bosses {len(sp)} ({sum(1 for x in sp if x[0] in idx)} in the store); '
          f'{sum(x[5] for x in entries)} dead rows over {len(entries)} creatures with CoA SmartAI; spells the store casts {len(sp_rows)}, '
          f'owed to the port\'s list {owed}')
    for f in fails[:10]:
        print('FAIL smart store', f)
    return not fails
