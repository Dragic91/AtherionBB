#!/bin/bash
# run_build.sh - port the scoped set pieces (scope_gaps.py) through Eclipse's bb line. Git Bash, run in the background.
# Resumable: each finished step appends a marker to $L/build.status and is skipped on a rerun.
#   plan    midnight_plan (inventory + fetch plan) -> fast_fetch (Blizzard CDN, pinned build) -> deps -> fetch -> Eclipse fetch fill
#   rows    midnight_build --stage rows for the scoped NON-head displays, 150 a process
#   helms   the scoped head displays, ONE display a process, 2 at a time (RAM; run_helms_serial.sh rule), stop below 6 GB free
#   pieces  midnight_pieces --phase classic for every built display with retail 3D parts that has none yet (pieces_todo.py)
set -uo pipefail
ECL=/e/Bronzebeard/external/Eclipse-DEV
T=/e/Bronzebeard/work/transmog
H=$(cd "$(dirname "$0")" && pwd)
O=/d/atherion-work/wardrobe-sets
L=$O/logs; S=$L/build.status
mkdir -p $L; touch $S
cd $ECL
export ECLIPSE_LINE=bb PYTHONUNBUFFERED=1
unset ECLIPSE_SOFT_LOST
step() { grep -qx "$1" $S; }
mark() { echo "$1" >> $S; echo "$(date +%H:%M:%S) DONE $1" >> $L/build.log; }
fail() { echo "$(date +%H:%M:%S) FAIL $1" >> $L/build.log; echo "FAIL $1"; exit 1; }
echo "$(date +%H:%M:%S) start" >> $L/build.log
W=work/bb
step plan || {
  python tools/midnight/midnight_plan.py > $L/plan1.log 2>&1 || fail plan1
  python $T/tools/fast_fetch.py $W/fetch_plan.json > $L/fetch1.log 2>&1 || fail fetch1
  python tools/midnight/midnight_plan.py --deps > $L/plan2.log 2>&1 || fail plan2
  # files the 69933 CDN cannot have (12.1.5-only rows of overlay_70961.py): from the local install, when WARDROBE_LOCAL_FETCH=1
  [ "${WARDROBE_LOCAL_FETCH:-0}" = 1 ] && { python -I $H/overlay_70961.py --fetch-plans > $L/fetch_local.log 2>&1 || fail fetch_local; }
  python $T/tools/fast_fetch.py $W/fetch_plan.json $W/fetch_plan2.json > $L/fetch2.log 2>&1 || fail fetch2
  python tools/midnight/midnight_plan.py --deps --fetch --workers 16 > $L/fetch3.log 2>&1 || fail fetch3
  mark plan; }
step todo || { python -I $H/build_todo.py $O/scope_displays.txt $L > $L/todo.log 2>&1 || fail todo; mark todo; }
step rows || {
  rm -f $L/rows_chunk_*
  split -l 150 -d $L/rows_todo.txt $L/rows_chunk_
  for f in $L/rows_chunk_*; do
    ARGS=""; for d in $(cat $f); do ARGS="$ARGS --display $d"; done
    [ -z "$ARGS" ] && continue
    python $T/tools/shim_run.py tools/midnight/midnight_build.py --stage rows $ARGS >> $L/rows_build.log 2>&1
    echo "$(date +%H:%M:%S) $(basename $f) done" >> $L/build.log
  done
  mark rows; }
free_kb() { powershell.exe -NoProfile -Command "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory" | tr -d '\r'; }
one() {
  local d=$1
  if python $H/eclipse_local.py tools/midnight/midnight_build.py --stage rows --display $d > $L/helm_d_$d.log 2>&1 && grep -q "1 built, 0 errors" $L/helm_d_$d.log; then
    echo $d >> $L/helm_done.txt
  else
    echo "$(date +%H:%M:%S) FAIL $d" >> $L/helm_fail.txt
  fi
}
step helms || {
  touch $L/helm_done.txt
  for d in $(cat $L/helm_todo.txt); do
    grep -qx $d $L/helm_done.txt && continue
    while [ "$(jobs -rp | wc -l)" -ge ${HELM_JOBS:-2} ]; do sleep 2; done
    F=$(free_kb)
    if [ "${F:-0}" -lt ${MIN_FREE_KB:-6000000} ]; then wait; F=$(free_kb); [ "${F:-0}" -lt ${MIN_FREE_KB:-6000000} ] && fail "helms: low memory $F"; fi
    one $d &
  done
  wait
  echo "$(date +%H:%M:%S) helms $(wc -l < $L/helm_done.txt)/$(wc -l < $L/helm_todo.txt)" >> $L/build.log
  mark helms; }
step pieces || {
  python $T/tools/pieces_todo.py > $L/pieces_todo.log 2>&1 || fail pieces_todo
  cp $T/logs/pieces_todo.txt $L/pieces_todo.txt
  rm -f $L/pcs_chunk_*
  split -l 200 -d $L/pieces_todo.txt $L/pcs_chunk_
  for f in $L/pcs_chunk_*; do
    ARGS=""; for d in $(cat $f); do ARGS="$ARGS --display $d"; done
    [ -z "$ARGS" ] && continue
    python $T/tools/shim_run.py tools/midnight/midnight_pieces.py --phase classic $ARGS >> $L/pieces_build.log 2>&1
    echo "$(date +%H:%M:%S) $(basename $f) done" >> $L/build.log
  done
  mark pieces; }
echo "$(date +%H:%M:%S) BUILD-DONE" >> $L/build.log; echo BUILD-DONE
