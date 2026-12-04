"""Manastorm S3 review 3, finding 4: the stage's paid reward multiplier (a part of manastorm_load_checks.py).

In native mode CoA pays max(end, encounter) of the segment's Manastorm.dbc row, words 4 and 5, never the SQL
reward_multiplier (ManastormRewards.cpp:1297-1350: "Native Mode 2 must pay the same stage/map reward percentage that the
untouched Ascension client derives from Manastorm.dbc"; an invalid or non-positive value fails the reward). Main's rule:
a stage's paid multiplier is max(w4, w5) of the decided DBC row, derived at load. The decided row is CoA's
Manastorm.dbc row (dbc_Manastorm.tsv) with Ascension's values where Bronzebeard and CoA differ (dbc_ascension_vs_coa.tsv;
MANASTORM_SERVER_PORT.md section 9).
Output: stage_reward_multiplier.tsv, every segment. The check: every enabled segment has a decided row, its paid value
is positive and finite, and the migration's derivation (paid()) equals max(w4, w5) read again from the decided row on all
of them. --mutate stagereward makes one stage pay its SQL multiplier.
"""
from __future__ import annotations

import math
import re


def decided_rows(lc):
    rows = {int(r['segment_id']): dict(r) for r in lc.read_tsv(lc.DATA / 'dbc_Manastorm.tsv')}
    changed = {}
    for r in lc.read_tsv(lc.DATA / 'dbc_ascension_vs_coa.tsv'):
        if r['dbc'] != 'Manastorm' or not r['id'] or not r['status'].startswith('differs'):
            continue
        sid = int(r['id'])
        for m in re.finditer(r'(w\d+f?_\w+): ([-\d.]+) -> ([-\d.]+)', r['words (CoA -> Ascension)']):
            if sid in rows and m.group(1) in rows[sid]:
                rows[sid][m.group(1)] = m.group(3)
                changed.setdefault(sid, []).append(f'{m.group(1)} {m.group(2)} -> {m.group(3)}')
    return rows, changed


def paid(row):
    """the migration's derivation: what atherion_run_stage carries as the stage's reward multiplier"""
    return max(float(row['w4f_reward_end_mult']), float(row['w5f_reward_encounter_mult']))


def check_stage_rewards(lc, mutate=False):
    rows, changed = decided_rows(lc)
    segs = [r for r in lc.read_tsv(lc.DATA / 'custom_manastorm_segment.tsv') if r['final'] == 'module']
    out, fails = [], []
    victim = next(int(s['segment_id']) for s in segs if s['enabled'] == '1' and int(s['segment_id']) in rows and
                  abs(float(s['reward_multiplier'] or 0) - paid(rows[int(s['segment_id'])])) > 1e-6) if mutate else None
    if mutate:
        print(f'mutation: segment {victim} pays its SQL reward_multiplier')
    enabled = differ = 0
    for s in segs:
        sid = int(s['segment_id'])
        en = s['enabled'] == '1'
        d = rows.get(sid)
        sql = float(s['reward_multiplier'] or 0)
        if d is None:
            if en:
                fails.append(f'segment {sid}: enabled, and no Manastorm.dbc row (CoA disables a native segment with no row)')
            out.append([sid, s['enabled'], sql, '', '', '', 'no Manastorm.dbc row', ''])
            continue
        value = sql if sid == victim else paid(d)
        again = max(float(d['w4f_reward_end_mult']), float(d['w5f_reward_encounter_mult']))
        if en:
            enabled += 1
            if not math.isfinite(value) or value <= 0:
                fails.append(f'segment {sid}: paid multiplier {value} is not positive')
            if abs(value - again) > 1e-6:
                fails.append(f'segment {sid}: the stage pays {value}, the decided row max(w4, w5) is {again}')
            if abs(sql - again) > 1e-6:
                differ += 1
        out.append([sid, s['enabled'], sql, d['w4f_reward_end_mult'], d['w5f_reward_encounter_mult'], value,
                    '; '.join(changed.get(sid, [])) or "CoA's row (Ascension's equal)",
                    'differs from the SQL reward_multiplier' if abs(sql - again) > 1e-6 else ''])
    lc.write_tsv(lc.OUT / 'stage_reward_multiplier.tsv', ['segment', 'enabled', 'SQL reward_multiplier (not paid in native mode)',
                                                          'decided w4 (end)', 'decided w5 (encounter)', 'paid: max(w4, w5)',
                                                          'decided row', 'note'], out)
    print(f'stage rewards: {enabled} enabled segments paid max(w4, w5) of the decided row; {differ} differ from the SQL '
          f'reward_multiplier; {len(changed)} decided rows take Ascension\'s values')
    for f in fails[:10]:
        print('FAIL stage rewards', f)
    return not fails
