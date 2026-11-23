#!/usr/bin/env bash
# Crash auto-restart for authserver + worldserver (audit O4), plus the 1-minute health check (O3).
#
#   ./62-watchdog.sh run                 loop forever (systemd --user unit, tmux session, or the Windows logon task)
#   ./62-watchdog.sh once                one pass: restart what crashed, run the health check
#   ./62-watchdog.sh boot                Windows logon task: 60-start.sh, then `run` (keeps the WSL VM alive)
#   ./62-watchdog.sh status              maintenance flag, give-up state, recent restarts, where the watchdog runs
#   ./62-watchdog.sh maintenance on [reason] | off | status
#   ./62-watchdog.sh reset               forget crash-loop history and give-up state
#   ./62-watchdog.sh install-unit | remove-unit   systemd --user unit "<prefix>-watchdog.service"
#   ./62-watchdog.sh ensure              start the watchdog the way BB_WATCHDOG says (off|systemd|tmux) — 60-start.sh calls it
#   ./62-watchdog.sh stop                stop the tmux / systemd watchdog
#   ./62-watchdog.sh test-alert          send one "info→warn" test alert through the configured channels
#
# Rules:
#   - It only restarts a server that was seen running during THIS boot of the WSL VM (state/<svc>.up holds the boot id),
#     so it never starts a realm nobody started. Boot start is 60-start.sh's job (Windows task / by hand).
#   - It never restarts anything while $RUN_DIR/maintenance exists (lib/ops.sh): 61-stop.sh, 60-start.sh and the
#     95-gate.sh deploy set it. A server that dies under a "hold" flag (gate running) raises a crit alert instead.
#   - Before a restart it waits for MySQL (this morning's abort: "Failed to reconnect to the MySQL server").
#   - Crash-loop backoff: at most BB_WATCHDOG_MAX_RESTARTS restarts per BB_WATCHDOG_WINDOW_MIN minutes, each one later
#     than the last (BB_WATCHDOG_RESTART_DELAY × n s); then it gives up on that server and sends a crit alert until
#     `62-watchdog.sh reset` or a successful manual 60-start.sh.
#   - Every event goes to $LOGS_DIR/watchdog.log; alerts to $LOGS_DIR/alerts.log (+ webhook / toast if configured).
source "$(dirname "$0")/common.sh"
source "$SCRIPTS_DIR/lib/ops.sh"
set +e   # a watchdog must survive every failing check; errors are handled explicitly

INTERVAL="${BB_WATCHDOG_INTERVAL:-15}"
MAX_RESTARTS="${BB_WATCHDOG_MAX_RESTARTS:-3}"
WINDOW_MIN="${BB_WATCHDOG_WINDOW_MIN:-15}"
RESTART_DELAY="${BB_WATCHDOG_RESTART_DELAY:-10}"
MYSQL_ALERT_S="${BB_WATCHDOG_MYSQL_ALERT_S:-120}"
HEALTH_INTERVAL="${BB_HEALTH_INTERVAL:-60}"   # 0 = no health checks from the watchdog
SERVICES="${BB_WATCHDOG_SERVICES:-authserver worldserver}"
BOOT_ID="$(cat /proc/sys/kernel/random/boot_id 2>/dev/null || echo unknown)"
LOCK="$BB_STATE_DIR/watchdog.lock"
UNIT_FILE="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/$WATCHDOG_UNIT"
mkdir -p "$BB_STATE_DIR/crash" "$LOGS_DIR"

svc_log() { case "$1" in authserver) echo "$LOGS_DIR/auth.out";; *) echo "$LOGS_DIR/world.out";; esac; }

# --- per-service state -----------------------------------------------------------------------
mark_up() {  # mark_up <svc> <pids>
  local f="$BB_STATE_DIR/$1.up" pid="${2%% *}" old
  old="$(cat "$f" 2>/dev/null)"
  if [[ "$old" != "$BOOT_ID $pid "* ]]; then
    printf '%s %s %s\n' "$BOOT_ID" "$pid" "$(date +%s)" > "$f"
    wdlog "$1 up (pid $pid)"
  fi
  rm -f "$BB_STATE_DIR/$1.notice"
}
seen_this_boot() { [[ "$(cut -d' ' -f1 "$BB_STATE_DIR/$1.up" 2>/dev/null)" == "$BOOT_ID" ]]; }
notice_once() {  # notice_once <svc> <key> <level> <message> — log/alert once per down-state
  local f="$BB_STATE_DIR/$1.notice"
  [[ "$(cat "$f" 2>/dev/null)" == "$2" ]] && return 0
  echo "$2" > "$f"; wdlog "$4"
  [[ "$3" == log ]] || bb_alert "$3" "$4"
}
recent_restarts() {  # number of restarts of <svc> within the window
  local f="$BB_STATE_DIR/$1.restarts" now cutoff
  now="$(date +%s)"; cutoff=$(( now - WINDOW_MIN * 60 ))
  [[ -f "$f" ]] || { echo 0; return; }
  awk -v c="$cutoff" '$1 >= c' "$f" > "$f.tmp" && mv -f "$f.tmp" "$f"
  wc -l < "$f" | tr -d ' '
}

mysql_up() { bb_mysql -e "SELECT 1" >/dev/null 2>&1; }
# Wait until MySQL answers. Returns 1 if a maintenance flag appears meanwhile (someone took over).
wait_mysql() {
  local waited=0 alerted=0 tried=0
  while ! mysql_up; do
    maint_active && return 1
    if (( waited % 60 == 0 )); then wdlog "MySQL ($DB_HOST:$DB_PORT) is down — waiting before restarting ($waited s)"; fi
    if (( ! alerted && waited >= MYSQL_ALERT_S )); then
      bb_alert crit "MySQL down for ${waited}s — realm restart is waiting for it"; alerted=1
    fi
    if [[ "${BB_WATCHDOG_START_MYSQL:-0}" == 1 ]] && (( ! tried && waited >= 30 )); then
      tried=1; wdlog "trying: sudo -n systemctl start mysql"
      sudo -n systemctl start mysql >> "$WATCHDOG_LOG" 2>&1 || wdlog "could not start MySQL (sudo -n): $?"
    fi
    sleep 5; waited=$(( waited + 5 ))
  done
  (( waited > 0 )) && wdlog "MySQL is up again after ${waited}s"
  (( alerted )) && bb_alert info "MySQL is up again after ${waited}s"
  return 0
}

save_crash_log() {  # keep the tail of the dead server's console (60-start.sh rotates world.out → .prev)
  local svc="$1" out
  out="$BB_STATE_DIR/crash/$svc-$(date +%Y%m%d-%H%M%S).log"
  tail -n 300 "$(svc_log "$svc")" 2>/dev/null | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g' > "$out"
  ls -1t "$BB_STATE_DIR/crash/$svc-"*.log 2>/dev/null | tail -n +21 | xargs -r rm -f
  echo "$out"
}

restart_svc() {  # restart_svc <svc> — svc is down, was up this boot, no flag, not given up
  local svc="$1" last n delay rc crash
  last="$(cat "$BB_STATE_DIR/$svc.up" 2>/dev/null)"
  crash="$(save_crash_log "$svc")"
  wdlog "$svc DOWN — unexpected exit (last: pid $(echo "$last" | cut -d' ' -f2), up since $(date -d "@$(echo "$last" | cut -d' ' -f3)" -Iseconds 2>/dev/null)); console tail: $crash"
  n="$(recent_restarts "$svc")"
  if (( n >= MAX_RESTARTS )); then
    date -Iseconds > "$BB_STATE_DIR/$svc.giveup"
    wdlog "$svc: crash loop — $n restarts in ${WINDOW_MIN} min, GIVING UP"
    bb_alert crit "$svc crash loop: $n restarts in ${WINDOW_MIN} min — watchdog gave up. Fix it, then: 60-start.sh (or 62-watchdog.sh reset). Last console: $crash"
    return 1
  fi
  wait_mysql || { wdlog "$svc: maintenance flag appeared while waiting for MySQL — not restarting"; return 1; }
  delay=$(( RESTART_DELAY * (n + 1) ))
  wdlog "$svc: restart $((n + 1))/$MAX_RESTARTS in this ${WINDOW_MIN}-min window, after ${delay}s"
  sleep "$delay"
  maint_active && { wdlog "$svc: maintenance flag appeared ($(maint_describe)) — not restarting"; return 1; }
  running "$svc" && { wdlog "$svc: came back by itself / someone started it — nothing to do"; return 0; }
  date +%s >> "$BB_STATE_DIR/$svc.restarts"
  bb_alert warn "$svc died unexpectedly — watchdog restart $((n + 1))/$MAX_RESTARTS (window ${WINDOW_MIN} min). Console tail: $crash"
  # fd 8 (our lock) must not leak into the tmux server 60-start.sh spawns, or it would hold the lock forever.
  BB_WATCHDOG_CHILD=1 "$SCRIPTS_DIR/60-start.sh" >> "$WATCHDOG_LOG" 2>&1 8>&-
  rc=$?
  if (( rc == 0 )) && running "$svc"; then
    mark_up "$svc" "$(live_pids "$svc" | tr '\n' ' ')"
    wdlog "$svc: restart OK"
    bb_alert info "$svc restarted by the watchdog (pid $(live_pids "$svc" | head -n1))"
  else
    if maint_active; then wdlog "$svc: restart interrupted (60-start.sh rc=$rc): a maintenance flag was set meanwhile ($(maint_describe)) — not retrying"
    else wdlog "$svc: restart FAILED (60-start.sh rc=$rc) — see above in $WATCHDOG_LOG; next try on the next pass"; fi
  fi
  return 0
}

check_services() {
  local svc pids mode
  for svc in $SERVICES; do
    pids="$(live_pids "$svc" | tr '\n' ' ')"
    if [[ -n "${pids// /}" ]]; then mark_up "$svc" "$pids"; continue; fi
    seen_this_boot "$svc" || continue                    # never ran this boot: not ours to start
    if maint_active; then
      mode="$(maint_get mode)"
      if [[ "$mode" == hold ]]; then
        notice_once "$svc" "maint-$(maint_get since)" crit "$svc is DOWN under a maintenance HOLD ($(maint_describe)) — not restarted (the install may hold an unverified build)"
      else
        notice_once "$svc" "maint-$(maint_get since)" log "$svc is down; maintenance flag set ($(maint_describe)) — not restarting"
      fi
      continue
    fi
    if [[ -f "$BB_STATE_DIR/$svc.giveup" ]]; then
      notice_once "$svc" "giveup" log "$svc is down and the watchdog gave up at $(cat "$BB_STATE_DIR/$svc.giveup") — waiting for an operator"
      continue
    fi
    restart_svc "$svc"
  done
}

last_health=0
run_health() {
  (( HEALTH_INTERVAL > 0 )) || return 0
  local now; now="$(date +%s)"
  (( now - last_health >= HEALTH_INTERVAL )) || return 0
  last_health="$now"
  "$SCRIPTS_DIR/71-health.sh" --alert --quiet >/dev/null 2>&1 8>&-
}

tick() { check_services; run_health; }

take_lock() {
  exec 8>"$LOCK"
  if ! flock -n 8; then
    wdlog "watchdog: another instance holds $LOCK — standing by (pid $$)"
    flock 8
  fi
  wdlog "watchdog started (pid $$, boot $BOOT_ID, interval ${INTERVAL}s, max $MAX_RESTARTS restarts / ${WINDOW_MIN} min, health every ${HEALTH_INTERVAL}s)"
}

run_loop() {
  local nap=""
  trap '[[ -n "$nap" ]] && kill "$nap" 2>/dev/null; wdlog "watchdog stopping (pid $$, signal)"; exit 0' TERM INT HUP
  take_lock
  while :; do
    tick
    sleep "$INTERVAL" & nap=$!; wait "$nap"; nap=""
  done
}

watchdog_where() {
  local w=""
  if [[ -f "$UNIT_FILE" ]]; then w+="systemd --user $WATCHDOG_UNIT: $(systemctl --user is-active "$WATCHDOG_UNIT" 2>/dev/null)"; fi
  tmux has-session -t "=$TMUX_WATCHDOG" 2>/dev/null && w+="${w:+; }tmux session $TMUX_WATCHDOG"
  if flock -n "$LOCK" true 2>/dev/null; then w+="${w:+; }lock FREE (no watchdog running)"; else w+="${w:+; }lock held (a watchdog is running)"; fi
  echo "$w"
}

ensure() {
  case "${BB_WATCHDOG:-off}" in
    off|"") return 0 ;;
    systemd)
      [[ -f "$UNIT_FILE" ]] || { warn "BB_WATCHDOG=systemd but $UNIT_FILE is missing — run: ./scripts/62-watchdog.sh install-unit"; return 1; }
      systemctl --user is-active --quiet "$WATCHDOG_UNIT" || systemctl --user start "$WATCHDOG_UNIT"
      log "watchdog: $(systemctl --user is-active "$WATCHDOG_UNIT") ($WATCHDOG_UNIT)" ;;
    tmux)
      if tmux has-session -t "=$TMUX_WATCHDOG" 2>/dev/null; then log "watchdog: tmux session $TMUX_WATCHDOG running"; return 0; fi
      tmux new-session -d -s "$TMUX_WATCHDOG" -c "$SERVER_DIR" \
        "env BB_ENV_FILE=$(printf %q "$ENV_FILE") $(printf %q "$SCRIPTS_DIR/62-watchdog.sh") run" 8>&- 9>&-
      log "watchdog: started in tmux session $TMUX_WATCHDOG" ;;
    *) warn "BB_WATCHDOG=$BB_WATCHDOG: expected off, systemd or tmux"; return 1 ;;
  esac
}

install_unit() {
  local st; st="$(systemctl --user is-system-running 2>/dev/null)"
  [[ "$st" == running || "$st" == degraded ]] || die "no systemd --user manager here ($st) — use BB_WATCHDOG=tmux instead"
  mkdir -p "$(dirname "$UNIT_FILE")"
  cat > "$UNIT_FILE" <<EOF
# generated by server/scripts/62-watchdog.sh install-unit — edit that script, not this file
[Unit]
Description=Bronzebeard realm watchdog ($BB_TMUX_PREFIX): restart authserver/worldserver after a crash, health every minute
StartLimitIntervalSec=0

[Service]
Type=simple
WorkingDirectory=$SERVER_DIR
Environment=BB_ENV_FILE=$ENV_FILE
Environment=BB_WD_QUIET=1
ExecStart=/bin/bash $SCRIPTS_DIR/62-watchdog.sh run
Restart=always
RestartSec=10
# The servers live in tmux; a restart of the watchdog must never take a tmux server (and the realm) with it.
KillMode=process

[Install]
WantedBy=default.target
EOF
  systemctl --user daemon-reload && systemctl --user enable --now "$WATCHDOG_UNIT" || die "systemctl --user enable failed"
  log "installed $UNIT_FILE: $(systemctl --user is-active "$WATCHDOG_UNIT")"
  if [[ "$(loginctl show-user "$(id -un)" -p Linger --value 2>/dev/null)" != yes ]]; then
    warn "linger is OFF: the unit runs only while a WSL session of $(id -un) is open. For start at WSL boot: sudo loginctl enable-linger $(id -un)"
  fi
  log "set BB_WATCHDOG=\"systemd\" in $ENV_FILE so 60-start.sh keeps it running"
}

case "${1:-}" in
  run)  run_loop ;;
  once) BB_WD_QUIET=0; tick ;;
  boot)
    # bb-api (launcher sign-in, login tickets, armory, shop) and the launcher feed do not depend on the realm build,
    # so they come back even when an interrupted gate left the realm on HOLD.
    if [[ -f "$SERVER_DIR/api/api.env" ]]; then
      if "$SCRIPTS_DIR/85-api.sh" start >> "$LOGS_DIR/autostart.log" 2>&1; then wdlog "autostart: bb-api up"
      else bb_alert warn "autostart: bb-api did not start — see $LOGS_DIR/autostart.log"; fi
    fi
    if maint_active && [[ "$(maint_get mode)" == hold ]]; then
      bb_alert crit "autostart: maintenance HOLD is set ($(maint_describe)) — NOT starting the realm (gate interrupted?). Check the install, then: 62-watchdog.sh maintenance off && 60-start.sh"
    else
      wdlog "autostart: running 60-start.sh"
      if "$SCRIPTS_DIR/60-start.sh" >> "$LOGS_DIR/autostart.log" 2>&1; then wdlog "autostart: realm up"
      else bb_alert crit "autostart: 60-start.sh FAILED — see $LOGS_DIR/autostart.log"; fi
    fi
    # The feed starts after the realm and can never hold it up: Start-Process hands caddy the inherited stdin (the WSL
    # interop pipe), so powershell.exe did not return to WSL while caddy ran (2026-11-23: boot stuck 5 h, realm never started).
    if command -v powershell.exe >/dev/null 2>&1 && [[ -f "$SERVER_DIR/feed/start-feed.ps1" ]]; then
      timeout 30 powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(wslpath -w "$SERVER_DIR/feed/start-feed.ps1")" \
        -Background < /dev/null >> "$LOGS_DIR/autostart.log" 2>&1
      feed_rc=$?
      feed_http="$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "http://127.0.0.1:${BB_FEED_PORT:-8380}/" 2>/dev/null || true)"
      if [[ "$feed_http" =~ ^[1-5][0-9][0-9]$ ]]; then wdlog "autostart: launcher feed up (http $feed_http, start rc $feed_rc)"
      else bb_alert warn "autostart: launcher feed does not answer on port ${BB_FEED_PORT:-8380} (start rc $feed_rc) — see $LOGS_DIR/autostart.log"; fi
    fi
    run_loop ;;
  status)
    echo "maintenance: $(maint_describe || echo 'off')"
    echo "watchdog:    $(watchdog_where)"
    for s in $SERVICES; do
      echo "$s: $(running "$s" && echo "running (pid $(live_pids "$s" | head -n1))" || echo DOWN)" \
           "| seen this boot: $(seen_this_boot "$s" && echo yes || echo no)" \
           "| restarts in last ${WINDOW_MIN} min: $(recent_restarts "$s")" \
           "| gave up: $(cat "$BB_STATE_DIR/$s.giveup" 2>/dev/null || echo no)"
    done
    echo "--- last watchdog events ($WATCHDOG_LOG)"; tail -n 8 "$WATCHDOG_LOG" 2>/dev/null
    echo "--- last alerts ($ALERT_LOG)"; tail -n 5 "$ALERT_LOG" 2>/dev/null
    [[ -f "$HEALTH_JSON" ]] && { echo "--- health: $(python3 -I -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["status"], d["ts"], "; ".join(d["problems"]))' "$HEALTH_JSON")"; }
    exit 0 ;;
  maintenance)
    case "${2:-status}" in
      on)  maint_set stop "manual" "${3:-manual maintenance}"; log "maintenance ON: $(maint_describe)"; wdlog "maintenance ON by hand: $(maint_describe)" ;;
      off) maint_clear; log "maintenance OFF — the watchdog restarts any server that was up this boot"; wdlog "maintenance OFF by hand" ;;
      status) echo "${MAINT_FLAG}: $(maint_describe || echo 'not set')" ;;
      *) die "usage: $0 maintenance on [reason]|off|status" ;;
    esac ;;
  reset) watchdog_reset_state; wdlog "crash-loop history and give-up state cleared by hand"; log "watchdog state reset" ;;
  install-unit) install_unit ;;
  remove-unit)
    systemctl --user disable --now "$WATCHDOG_UNIT" 2>/dev/null; rm -f "$UNIT_FILE"; systemctl --user daemon-reload
    log "removed $WATCHDOG_UNIT" ;;
  ensure) set -e; ensure ;;
  stop)
    [[ -f "$UNIT_FILE" ]] && systemctl --user stop "$WATCHDOG_UNIT" 2>/dev/null
    tmux kill-session -t "=$TMUX_WATCHDOG" 2>/dev/null
    log "watchdog stopped: $(watchdog_where)" ;;
  test-alert) bb_alert warn "test alert from 62-watchdog.sh (ignore)"; log "sent; see $ALERT_LOG" ;;
  *) sed -n '2,15p' "$0"; exit 2 ;;
esac
