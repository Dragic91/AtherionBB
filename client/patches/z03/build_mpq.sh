#!/bin/bash
# Z03: rebuild Data\patch-ZYBB.MPQ from the work tree (WSL). No client content lives in the repo; every input is
# under $Z (outside git). Steps: build_stage.py -> validate.sh (Lua 5.1 / xmllint / only the atherion_dbc.py + charbaseinfo.py tables) -> mpqcli 0.12.0
# create (D-017a) -> read every member back and compare with stage-manifest.tsv -> copy to the release overlay.
# Usage: build_mpq.sh <version>      e.g. build_mpq.sh 0.2.1
set -euo pipefail
VER=${1:?version}
Z=/mnt/e/Bronzebeard/work/z03
HERE=$(cd "$(dirname "$0")" && pwd)
MPQCLI=${MPQCLI:-$HOME/bb-runtime/tools/mpqcli}
OUT=$Z/out/$VER; OVL=/mnt/e/Bronzebeard/build/client-overlay/$VER/Data
"$MPQCLI" version | grep -q '^0\.12\.0' || { echo "mpqcli must be v0.12.0 (D-017a)"; exit 1; }

python3 -I "$HERE/build_stage.py"
bash "$HERE/validate.sh" | tee "$Z/logs/validate-$VER.txt"
grep -q '^fail=0$' "$Z/logs/validate-$VER.txt" || { echo "validation failed"; exit 1; }

mkdir -p "$OUT"; rm -f "$OUT/patch-ZYBB.MPQ"
"$MPQCLI" create -g wow-wotlk -o "$OUT/patch-ZYBB.MPQ" "$Z/stage"
"$MPQCLI" info "$OUT/patch-ZYBB.MPQ"

# read-back: every staged member must come out of the archive byte-identical; nothing else may be inside
RB=$(mktemp -d); trap 'rm -rf "$RB"' EXIT
"$MPQCLI" extract -o "$RB" "$OUT/patch-ZYBB.MPQ" >/dev/null
python3 -I - "$Z/stage-manifest.tsv" "$RB" "$HERE" <<'PY'
import sys, os, hashlib
man, rb = sys.argv[1], sys.argv[2]
want = {}
for line in open(man, encoding='utf-8'):
    rel, sha = line.split('\t')[:2]; want[rel.replace('\\', '/').lower()] = sha
got = {}
for root, _, files in os.walk(rb):
    for f in files:
        rel = os.path.relpath(os.path.join(root, f), rb).replace('\\', '/').lower()
        if rel in ('(listfile)', '(attributes)'):
            continue
        got[rel] = hashlib.sha256(open(os.path.join(root, f), 'rb').read()).hexdigest()
bad = [k for k in want if got.get(k) != want[k]]; extra = [k for k in got if k not in want]
# DBFilesClient: only the text-reworded tables of atherion_dbc.py (0.4.3) and charbaseinfo.py (0.4.14), nothing else
sys.path.insert(0, sys.argv[3]); import atherion_dbc, charbaseinfo
ALLOWED = {f"dbfilesclient/{n.lower()}.dbc" for n in atherion_dbc.TABLES} | {f"dbfilesclient/{charbaseinfo.NAME.lower()}.dbc"}
dbc = [k for k in got if k.startswith('dbfilesclient/') and k not in ALLOWED]
print(f'read-back: {len(got)} members, manifest {len(want)}, mismatches {len(bad)}, extra {len(extra)}, DBFilesClient {len(dbc)}')
sys.exit(1 if bad or extra or dbc or len(got) != len(want) else 0)
PY
mkdir -p "$OVL"; cp "$OUT/patch-ZYBB.MPQ" "$OVL/patch-ZYBB.MPQ"
sha256sum "$OUT/patch-ZYBB.MPQ" "$OVL/patch-ZYBB.MPQ"
echo "BUILD MPQ $VER: OK"
