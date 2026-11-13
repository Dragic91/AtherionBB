"""P19-ONY ground probe: writes an exploratory scenario (not committed) that reads point_ground_gap for every event point.

usage: python3 -I p19_ony_probe.py <scenarios dir>     then: p19_ony_probe.py --read <verify run>/gameplay/cases <out.tsv>
Each point is probed at its own Z and 6 yd higher (an upper floor); the gap is Z minus the ground found below.
"""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from p19_ony_data import WINDSOR_WP, REGINALD_WP, SW_POINTS

GUARD_OFFSETS = [(-4.0, 3.0), (-4.0, -3.0), (3.0, 5.0), (3.0, -5.0)]


def points():
    for wp in WINDSOR_WP:
        yield f'w9023_{wp[0]}', 230, wp[1], wp[2], wp[3]
    for wp in REGINALD_WP:
        yield f'r12580_{wp[0]}', 0, wp[1], wp[2], wp[3]
    for name, (x, y, z) in SW_POINTS.items():
        yield f'sw_{name}', 0, x, y, z
    px, py, _ = SW_POINTS['prestor_node']
    for i, (dx, dy) in enumerate(GUARD_OFFSETS):
        yield f'sw_throne_guard_{i}', 0, px + dx, py + dy, 122.58


def write(outdir, chunk=6):
    pts = list(points())
    for n in range(0, len(pts), chunk):
        write_one(os.path.join(outdir, f'PROBE-bb-P19-ONY-ground-{n // chunk:02d}.json'), pts[n:n + chunk], n // chunk)
    print(len(pts), 'points')


def write_one(out, pts, idx):
    steps = [{'action': 'wait', 'ms': 500}]
    for name, m, x, y, z in pts:
        for dz in (0.0, 6.0):
            steps.append({'action': 'assert', 'label': f'probe {name} dz{dz:g}', 'actor': 'p', 'metric': 'point_ground_gap',
                          'map': m, 'x': x, 'y': y, 'z': round(z + dz, 3), 'min': -100000, 'max': 100000})
    sc = {'schema': 1, 'name': f'P19-ONY ground probe {idx} (exploratory, not committed)',
          'contract': ['Reads the ground under the Jail Break / Great Masquerade event points.'],
          'timeout_ms': 300000, 'players': [{'id': 'p', 'race': 1, 'class': 1, 'level': 60}], 'steps': steps}
    json.dump(sc, open(out, 'w'), indent=1)


def read(casesdir, out):
    with open(out, 'w') as f:
        f.write('name\tdz\tgap\tstatus\tmessage\n')
        for case in sorted(os.listdir(casesdir)):
            if not case.startswith('PROBE-bb-P19-ONY-ground'):
                continue
            r = json.load(open(os.path.join(casesdir, case, 'result.json')))
            for s in r['steps']:
                if s.get('action') != 'assert':
                    continue
                _, name, dz = s['label'].split(' ')
                f.write(f"{name}\t{dz[2:]}\t{s.get('actual', '')}\t{s['status']}\t{s.get('message', '')}\n")


if __name__ == '__main__':
    if sys.argv[1] == '--read':
        read(sys.argv[2], sys.argv[3])
    else:
        write(sys.argv[1])
