#!/usr/bin/env bash
# Start MySQL → authserver → worldserver, each in its own tmux session (consoles stay usable).
#   tmux attach -t bb-world   (detach: Ctrl-b d)
# The worldserver gets every realm.conf key as an AC_* environment variable.
# Watchdog (62-watchdog.sh, lib/ops.sh): this script holds the maintenance flag while it starts and clears it once the
# realm is up, so the watchdog never races a start; on success it forgets the watchdog's crash-loop state and starts
# the watchdog the way BB_WATCHDOG says. A failed start leaves the flag set (the watchdog does not retry a broken start).
# A "hold" flag (95-gate.sh running) is left alone. The watchdog itself calls this with BB_WATCHDOG_CHILD=1.
source "$(dirname "$0")/common.sh"
source "$SCRIPTS_DIR/lib/ops.sh"
need tmux; need mysql; need flock

for f in worldserver.conf authserver.conf modules/coa.conf; do
  [[ -f "$ETC_DIR/$f" ]] || die "missing $ETC_DIR/$f — run 40-configure.sh"
done
[[ -f "$DATA_DIR/dbc/Spell.dbc" ]] || die "DataDir has no dbc/Spell.dbc — run 30-extract-data.sh"
mkdir -p "$LOGS_DIR"

# One start at a time (an operator start and a watchdog restart must not both create the tmux sessions).
# fd 9 is closed for every tmux call below, so the tmux server never inherits (and keeps) the lock.
exec 9>"$RUN_DIR/start.lock"
flock -w "${BB_START_LOCK_WAIT:-2700}" 9 || die "another 60-start.sh holds $RUN_DIR/start.lock"

child="${BB_WATCHDOG_CHILD:-}"
if [[ -z "$child" ]]; then
  if maint_active && [[ "$(maint_get mode)" == hold ]]; then
    warn "maintenance HOLD is set ($(maint_describe)) — starting anyway, the flag is left as it is"
  else
    maint_set stop 60-start.sh "starting (cleared when the realm is up)"
  fi
fi
started() {  # the realm is up: hand it to the watchdog
  [[ -n "$child" ]] && return 0
  maint_clear 60-start.sh
  watchdog_reset_state
  "$SCRIPTS_DIR/62-watchdog.sh" ensure 9>&- || warn "watchdog not started (BB_WATCHDOG=${BB_WATCHDOG:-off}) — see 62-watchdog.sh status"
}

# --- MySQL ------------------------------------------------------------------------------
if ! bb_mysql -e "SELECT 1" >/dev/null 2>&1; then
  log "starting MySQL"
  if command -v systemctl >/dev/null && systemctl is-system-running >/dev/null 2>&1; then
    sudo systemctl start mysql; else sudo service mysql start; fi
  for _ in $(seq 1 30); do bb_mysql -e "SELECT 1" >/dev/null 2>&1 && break; sleep 1; done
  bb_mysql -e "SELECT 1" >/dev/null || die "MySQL is not reachable as $DB_USER"
fi

session() { tmux has-session -t "=$1" 2>/dev/null 9>&-; }
guard_session "$TMUX_AUTH"; guard_session "$TMUX_WORLD"

# --- authserver -------------------------------------------------------------------------
if running authserver; then
  log "authserver already running"
else
  session "$TMUX_AUTH" && tmux kill-session -t "=$TMUX_AUTH"
  [[ -f "$LOGS_DIR/auth.out" ]] && mv -f "$LOGS_DIR/auth.out" "$LOGS_DIR/auth.out.prev"
  log "starting authserver (port $AUTH_PORT)"
  tmux_new -d -s "$TMUX_AUTH" -c "$BIN_DIR" \
    "./authserver -c $(printf %q "$ETC_DIR/authserver.conf") 2>&1 | tee -a $(printf %q "$LOGS_DIR/auth.out")" 9>&-
  tmux set-option -t "=$TMUX_AUTH:" remain-on-exit on >/dev/null
  sleep 2; running authserver || die "authserver exited — see $LOGS_DIR/auth.out"
fi

# --- worldserver ------------------------------------------------------------------------
if running worldserver; then
  log "worldserver already running — use 61-stop.sh first to apply config changes"
  started
  exit 0
fi
session "$TMUX_WORLD" && tmux kill-session -t "=$TMUX_WORLD"
# world.out.prev keeps the whole previous run, boot included: a daily logrotate (copytruncate) mid-run leaves world.out
# without the boot, so walk back through world.out.1, .2.gz, ... to the file holding "World Initialized" and join them.
if [[ -f "$LOGS_DIR/world.out" ]]; then
  parts=("$LOGS_DIR/world.out")
  if ! grep -aq "World Initialized" "$LOGS_DIR/world.out"; then
    for n in $(seq 1 14); do
      f="$LOGS_DIR/world.out.$n"; [[ -f "$f" ]] || f="$f.gz"; [[ -f "$f" ]] || break
      parts=("$f" "${parts[@]}")
      grep -aq "World Initialized" < <(zcat -f "$f") && break
    done
  fi
  if (( ${#parts[@]} > 1 )); then
    zcat -f "${parts[@]}" > "$LOGS_DIR/world.out.prev.tmp" && mv -f "$LOGS_DIR/world.out.prev.tmp" "$LOGS_DIR/world.out.prev" && rm -f "$LOGS_DIR/world.out"
  else
    mv -f "$LOGS_DIR/world.out" "$LOGS_DIR/world.out.prev"
  fi
fi

envargs=""
while IFS= read -r pair; do envargs+=" $(printf %q "$pair")"; done < <(realm_env_pairs)
cmd="env$envargs ./worldserver -c $(printf %q "$ETC_DIR/worldserver.conf") 2>&1 | tee -a $(printf %q "$LOGS_DIR/world.out")"

log "starting worldserver (realm $REALM_ID '$REALM_NAME', port $WORLD_PORT) with:"
realm_env_pairs | sed 's/^/   /'
tmux_new -d -s "$TMUX_WORLD" -x 200 -y 50 -c "$BIN_DIR" "$cmd" 9>&-
tmux set-option -t "=$TMUX_WORLD:" remain-on-exit on >/dev/null

# First boot imports the world package and can take 5–30 minutes. Wait for readiness.
timeout_s="${BB_START_TIMEOUT:-2400}"; waited=0
while (( waited < timeout_s )); do
  if grep -q "World Initialized In" "$LOGS_DIR/world.out" 2>/dev/null; then
    log "$(grep -m1 'World Initialized In' "$LOGS_DIR/world.out" | sed 's/^.*WORLD: //')"
    started
    log "now run: ./scripts/70-verify.sh"
    exit 0
  fi
  if ! running worldserver && (( waited > 5 )); then
    tail -n 40 "$LOGS_DIR/world.out" >&2 || true
    # stderr lines can land mid-line in world.out (stdout+stderr interleave), so list every ERROR/FATAL explicitly.
    echo "--- ERROR/FATAL lines:" >&2
    grep -aoE '(ERROR|FATAL)[^[:cntrl:]]*' "$LOGS_DIR/world.out" | tail -n 20 >&2 || true
    die "worldserver exited during startup — full log: $LOGS_DIR/world.out"
  fi
  sleep 5; waited=$((waited + 5))
  (( waited % 60 == 0 )) && log "still starting… ${waited}s ($(tail -n1 "$LOGS_DIR/world.out" 2>/dev/null | cut -c1-120))"
done
die "worldserver not ready after ${timeout_s}s — check: tmux attach -t $TMUX_WORLD"
