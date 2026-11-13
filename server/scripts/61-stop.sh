#!/usr/bin/env bash
# Graceful stop: "server shutdown 1" on the worldserver console (saves characters), then the authserver.
#   ./61-stop.sh            worldserver + authserver
#   ./61-stop.sh --world    worldserver only
#   ./61-stop.sh --force    after the graceful attempt times out, kill (UNSAVED progress is lost)
# Sets the maintenance flag (lib/ops.sh, mode "stop") first, so the watchdog (62-watchdog.sh) never restarts what this
# stops. The flag stays until a successful 60-start.sh (or: 62-watchdog.sh maintenance off). BB_STOP_REASON names it.
source "$(dirname "$0")/common.sh"
source "$SCRIPTS_DIR/lib/ops.sh"
need tmux
guard_session "$TMUX_AUTH"; guard_session "$TMUX_WORLD"

world_only=0; force=0
for a in "$@"; do case "$a" in --world) world_only=1;; --force) force=1;; esac; done
maint_set stop 61-stop.sh "${BB_STOP_REASON:-intended stop${*:+ ($*)}}"
log "maintenance flag set: the watchdog will not restart the realm until 60-start.sh succeeds"
# A start already in flight (a watchdog restart, or another 60-start.sh) finishes first; then this stops what it started.
exec 9>"$RUN_DIR/start.lock"
flock -w "${BB_START_LOCK_WAIT:-2700}" 9 || warn "a 60-start.sh still holds $RUN_DIR/start.lock — stopping anyway"
exec 9>&-

if running worldserver; then
  tmux has-session -t "=$TMUX_WORLD" 2>/dev/null || die "worldserver runs outside tmux session $TMUX_WORLD — stop it from its own console"
  log "worldserver: server shutdown 1"
  tmux send-keys -t "=$TMUX_WORLD:" "server shutdown 1" Enter
  for _ in $(seq 1 120); do running worldserver || break; sleep 1; done
  if running worldserver; then
    if (( force )); then warn "graceful shutdown timed out — killing worldserver"; kill $(live_pids worldserver) 2>/dev/null || true
    else die "worldserver still running after 120 s — check 'tmux attach -t $TMUX_WORLD', or re-run with --force"; fi
  fi
  log "worldserver stopped"
else
  log "worldserver not running"
fi
tmux kill-session -t "=$TMUX_WORLD" 2>/dev/null || true

if (( ! world_only )); then
  if running authserver; then
    tmux send-keys -t "=$TMUX_AUTH:" C-c 2>/dev/null || true
    for _ in $(seq 1 15); do running authserver || break; sleep 1; done
    running authserver && kill $(live_pids authserver) 2>/dev/null || true   # stateless: safe to kill
    log "authserver stopped"
  fi
  tmux kill-session -t "=$TMUX_AUTH" 2>/dev/null || true
fi
