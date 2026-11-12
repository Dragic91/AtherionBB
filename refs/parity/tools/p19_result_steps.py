#!/usr/bin/env python3
"""Print step outcomes (label, status, actual) of the result.json files under a verify output dir."""
import glob
import json
import sys

only_failed = '--failed' in sys.argv
for f in sorted(glob.glob(sys.argv[1] + '/**/result.json', recursive=True)):
    d = json.load(open(f))
    print('==', f, d.get('status'), d.get('message', '')[:300])
    for s in d.get('steps', []):
        if only_failed and s.get('status') == 'completed':
            continue
        print(s.get('index'), s.get('status'), '|', s.get('label', '')[:110], '| actual', s.get('actual'), s.get('message', '')[:200] if s.get('message') else '')
