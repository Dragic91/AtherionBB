#!/usr/bin/env bash
# Release gate (RUNBOOK "verify-then-deploy"): verify the checked-out core on the WHOLE Bronzebeard scope, deploy to the
# live install only if nothing regressed, restore the previous install when it did.
#   ./95-gate.sh              verify, then deploy on GATE: PASSED
#   ./95-gate.sh --no-deploy  verify only
#   GATE_SCENARIOS="a b" ./95-gate.sh --no-deploy   verify only, gameplay limited to the named scenarios
#
# Gate rule (no regression):
#   - source and unit stages PASSED
#   - harness stage PASSED, or its failures are a subset of $RUN_DIR/harness-baseline.txt (if that file exists)
#   - gameplay PASSED, or at most GATE_MAX_RERUN (15) failures that all PASS when rerun alone (load flakes)
# 20-build installs and 40-configure regenerates etc/ BEFORE verification (new modules bring new .conf.dist files), so the
# live install is snapshotted first and restored on failure: a restart can never pick up an unverified build.
source "$(dirname "$0")/common.sh"
need rsync; need python3

deploy=1; [[ "${1:-}" == "--no-deploy" ]] && deploy=0
[[ -z "${GATE_SCENARIOS:-}" ]] || (( ! deploy )) || die "GATE_SCENARIOS runs a focused check: use it with --no-deploy (a deploy needs the whole scope)"
MAXR="${GATE_MAX_RERUN:-15}"
LIB="$SCRIPTS_DIR/lib"
stamp="$(date +%Y%m%d-%H%M%S)"
mkdir -p "$LOGS_DIR"
L="$LOGS_DIR/gate-$stamp.log"; R="$LOGS_DIR/gate-$stamp-rerun.log"
SNAP="${INSTALL_DIR}.gate-prev"

"$SCRIPTS_DIR/10-fetch-source.sh" 2>&1 | tail -2
rsync -a --delete "$INSTALL_DIR/" "$SNAP/" && log "snapshot: $INSTALL_DIR → $SNAP"
restore() { rsync -a --delete "$SNAP/" "$INSTALL_DIR/" && warn "restored $INSTALL_DIR from $SNAP (running servers keep their binaries)"; }

# From the build on, $INSTALL_DIR holds an unverified build: a watchdog restart (62-watchdog.sh) would start it.
# Hold the realm (no restarts; a server that dies meanwhile raises a crit alert) until the gate ends. The deploy's
# 61-stop/60-start take the flag over; the trap only clears a flag that is still ours (a failed deploy start keeps its own).
source "$LIB/ops.sh"
maint_set hold 95-gate.sh "release gate $stamp: $INSTALL_DIR holds an unverified build"
trap 'maint_clear 95-gate.sh' EXIT

JOBS="${JOBS:-10}" "$SCRIPTS_DIR/20-build.sh" 2>&1 | tail -1
"$SCRIPTS_DIR/40-configure.sh" > /dev/null 2>&1 || { "$SCRIPTS_DIR/40-configure.sh" 2>&1 | tail -3; restore; die "configure failed"; }
JOBS="${JOBS:-10}" "$SCRIPTS_DIR/25-build-verify.sh" 2>&1 | tail -2

cd "$SRC_DIR"
# A gameplay run killed by a reboot or crash leaves its world-cache lease, and every later run then fails at once
# ("World cache is leased", 2026-11-23: 1099 not run). While no test runner or test worldserver is alive, every lease
# is stale: remove it with its cache directory (the next run rebuilds the cache).
if ! pgrep -f "apps/coa-gameplay-test/batch.py|build-verify/src/server/apps/worldserver" > /dev/null; then
  for lease in "$SRC_DIR"/.cache/coa-gameplay-tests/world-cache/slots/*/*/lease.json; do
    [[ -f "$lease" ]] || continue
    warn "removing stale gameplay world-cache lease $lease (no test runner or test worldserver is running)"
    rm -rf "$(dirname "$lease")"
  done
fi
if [[ -n "${GATE_SCENARIOS:-}" ]]; then
  read -r -a scen <<< "$GATE_SCENARIOS"
  log "core $(git log --oneline -1); focused (GATE_SCENARIOS): ${#scen[@]} scenarios; log $L"
else
  python3 -B apps/coa-gameplay-test/bronzebeard_scope.py --summary 2>&1 | tail -15
  mapfile -t scen < <(python3 -B apps/coa-gameplay-test/bronzebeard_scope.py)
  log "core $(git log --oneline -1); Bronzebeard scope: ${#scen[@]} scenarios; log $L"
fi
python3 -B tools/verify_all.py --stages source,unit,harness,gameplay --gameplay-jobs 1 --gameplay-db-workers 4 \
  --scenario "${scen[@]}" > "$L" 2>&1 || true   # FAILED is decided below (set -e would skip restore)
grep -E "^(source|unit|harness|gameplay)|VERIFY ALL" "$L"
rep="$(grep -o '/[^ ]*report.json' "$L" | tail -1)"
[[ -n "$rep" ]] || { restore; die "no report in $L"; }

ok=1
for st in source unit; do grep -qE "^$st +PASSED" "$L" || { warn "GATE: $st not PASSED"; ok=0; }; done
if ! grep -qE "^harness +PASSED" "$L"; then
  now="$(grep -E '^== .*: failed' "${rep%/report.json}/harness.log" | sed 's/ (.*//' | sort)"
  base="$RUN_DIR/harness-baseline.txt"
  new="$(comm -13 <(sort "$base" 2>/dev/null) <(printf '%s\n' "$now" | sed '/^$/d'))"
  if [[ ! -f "$base" || -n "$new" ]]; then warn "GATE: harness failures not in the baseline:"; printf '%s\n' "${new:-$now}"; ok=0; fi
fi
if ! grep -qE "^gameplay +PASSED" "$L"; then
  mapfile -t fails < <(python3 -I "$LIB/gp_failures.py" "$rep" --ids)
  log "gameplay failures: ${#fails[@]} — ${fails[*]}"
  if (( ${#fails[@]} == 0 || ${#fails[@]} > MAXR )); then warn "GATE: gameplay failed (${#fails[@]} failures, rerun limit $MAXR)"; ok=0
  else
    python3 -B tools/verify_all.py --stages gameplay --gameplay-jobs 1 --gameplay-db-workers 4 --scenario "${fails[@]}" > "$R" 2>&1 || true
    grep -E "^gameplay|VERIFY ALL" "$R"
    if ! grep -q "VERIFY ALL: PASSED" "$R"; then
      warn "GATE: these fail even when run alone:"
      python3 -I "$LIB/gp_failures.py" "$(grep -o '/[^ ]*report.json' "$R" | tail -1)" | grep -A1 '^###'
      ok=0
    fi
  fi
fi

if (( ! ok )); then echo "GATE: FAILED"; restore; exit 1; fi
echo "GATE: PASSED"
[[ -z "${GATE_SCENARIOS:-}" ]] || { restore; log "focused check (GATE_SCENARIOS): install restored, not deploying"; exit 0; }
(( deploy )) || { log "verify only (--no-deploy): not deploying"; exit 0; }

log "backup + deploy"
"$SCRIPTS_DIR/80-backup.sh" all 2>&1 | grep -E "dumping|ERROR"
D="$LOGS_DIR/deploy-$stamp.log"
{
  echo "== deploy $(date -Iseconds) at $(git -C "$SRC_DIR" log --oneline -1)"
  "$SCRIPTS_DIR/61-stop.sh" 2>&1 | tail -3
  "$SCRIPTS_DIR/40-configure.sh" 2>&1 | tail -2
  "$SCRIPTS_DIR/60-start.sh" 2>&1 | tail -3
  "$SCRIPTS_DIR/70-verify.sh" 2>&1 | grep -vE '^\s+.*PASS' | tail -12
  echo "== database updates applied at this start:"
  sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' "$LOGS_DIR/world.out" | { grep -aE "Applying update|Applied [0-9]+ quer" || echo "  (none)"; } | tail -15
} 2>&1 | sed 's/\x1b\[[0-9;]*m//g' | tee "$D"
grep -q "VERIFY: PASSED" "$D" || die "deploy: 70-verify did not pass — see $D (backup: $BACKUP_DIR)"
log "deployed; log $D"
