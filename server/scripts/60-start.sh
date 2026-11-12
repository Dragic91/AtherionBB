#!/usr/bin/env bash
# Start MySQL → authserver → worldserver, each in its own tmux session (consoles stay usable).
#   tmux attach -t bb-world   (detach: Ctrl-b d)
# The worldserver gets every realm.conf key as an AC_* environment variable.
source "$(dirname "$0")/common.sh"
need tmux; need mysql

for f in worldserver.conf authserver.conf modules/coa.conf; do
  [[ -f "$ETC_DIR/$f" ]] || die "missing $ETC_DIR/$f — run 40-configure.sh"
done
[[ -f "$DATA_DIR/dbc/Spell.dbc" ]] || die "DataDir has no dbc/Spell.dbc — run 30-extract-data.sh"
mkdir -p "$LOGS_DIR"

# --- MySQL ------------------------------------------------------------------------------
if ! bb_mysql -e "SELECT 1" >/dev/null 2>&1; then
  log "starting MySQL"
  if command -v systemctl >/dev/null && systemctl is-system-running >/dev/null 2>&1; then
    sudo systemctl start mysql; else sudo service mysql start; fi
  for _ in $(seq 1 30); do bb_mysql -e "SELECT 1" >/dev/null 2>&1 && break; sleep 1; done
  bb_mysql -e "SELECT 1" >/dev/null || die "MySQL is not reachable as $DB_USER"
fi

session() { tmux has-session -t "=$1" 2>/dev/null; }
guard_session "$TMUX_AUTH"; guard_session "$TMUX_WORLD"

# --- authserver -------------------------------------------------------------------------
if running authserver; then
  log "authserver already running"
else
  session "$TMUX_AUTH" && tmux kill-session -t "=$TMUX_AUTH"
  [[ -f "$LOGS_DIR/auth.out" ]] && mv -f "$LOGS_DIR/auth.out" "$LOGS_DIR/auth.out.prev"
  log "starting authserver (port $AUTH_PORT)"
  tmux new-session -d -s "$TMUX_AUTH" -c "$BIN_DIR" \
    "./authserver -c $(printf %q "$ETC_DIR/authserver.conf") 2>&1 | tee -a $(printf %q "$LOGS_DIR/auth.out")"
  tmux set-option -t "=$TMUX_AUTH:" remain-on-exit on >/dev/null
  sleep 2; running authserver || die "authserver exited — see $LOGS_DIR/auth.out"
fi

# --- worldserver ------------------------------------------------------------------------
if running worldserver; then
  log "worldserver already running — use 61-stop.sh first to apply config changes"
  exit 0
fi
session "$TMUX_WORLD" && tmux kill-session -t "=$TMUX_WORLD"
[[ -f "$LOGS_DIR/world.out" ]] && mv -f "$LOGS_DIR/world.out" "$LOGS_DIR/world.out.prev"

envargs=""
while IFS= read -r pair; do envargs+=" $(printf %q "$pair")"; done < <(realm_env_pairs)
cmd="env$envargs ./worldserver -c $(printf %q "$ETC_DIR/worldserver.conf") 2>&1 | tee -a $(printf %q "$LOGS_DIR/world.out")"

log "starting worldserver (realm $REALM_ID '$REALM_NAME', port $WORLD_PORT) with:"
realm_env_pairs | sed 's/^/   /'
tmux new-session -d -s "$TMUX_WORLD" -x 200 -y 50 -c "$BIN_DIR" "$cmd"
tmux set-option -t "=$TMUX_WORLD:" remain-on-exit on >/dev/null

# First boot imports the world package and can take 5–30 minutes. Wait for readiness.
timeout_s="${BB_START_TIMEOUT:-2400}"; waited=0
while (( waited < timeout_s )); do
  if grep -q "World Initialized In" "$LOGS_DIR/world.out" 2>/dev/null; then
    log "$(grep -m1 'World Initialized In' "$LOGS_DIR/world.out" | sed 's/^.*WORLD: //')"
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
