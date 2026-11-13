# shellcheck shell=bash
# Ops helpers (audit O3/O4/O5): maintenance flag, alerts, watchdog state. Source AFTER common.sh.
#   60-start.sh / 61-stop.sh / 62-watchdog.sh / 63-logrotate.sh / 71-health.sh / 95-gate.sh use it.
#
# Maintenance flag ($RUN_DIR/maintenance) — while it exists the watchdog NEVER restarts anything:
#   mode=stop  an intended stop (61-stop.sh sets it, a successful 60-start.sh clears it); a down realm is silent
#   mode=hold  the servers should stay up but must not be restarted (95-gate.sh: the install holds an unverified build
#              while the gate runs); a server that dies under a hold raises a crit alert instead of a restart
# Manual control: 62-watchdog.sh maintenance on|off|status

BB_STATE_DIR="${BB_STATE_DIR:-$RUN_DIR/watchdog}"
MAINT_FLAG="$RUN_DIR/maintenance"
HEALTH_JSON="${BB_HEALTH_JSON:-$RUN_DIR/health.json}"
WATCHDOG_LOG="$LOGS_DIR/watchdog.log"
ALERT_LOG="$LOGS_DIR/alerts.log"
TMUX_WATCHDOG="$BB_TMUX_PREFIX-watchdog"
WATCHDOG_UNIT="$BB_TMUX_PREFIX-watchdog.service"

maint_active() { [[ -f "$MAINT_FLAG" ]]; }
maint_get() {  # maint_get <mode|owner|since|pid|reason>
  [[ -f "$MAINT_FLAG" ]] || return 1
  sed -n "s/^$1=//p" "$MAINT_FLAG" 2>/dev/null | head -n1
}
maint_set() {  # maint_set <stop|hold> <owner> <reason...>
  local mode="$1" owner="$2"; shift 2
  mkdir -p "$RUN_DIR"
  printf 'mode=%s\nowner=%s\nsince=%s\npid=%s\nreason=%s\n' "$mode" "$owner" "$(date -Iseconds)" "$$" "$*" \
    > "$MAINT_FLAG.tmp.$$" && mv -f "$MAINT_FLAG.tmp.$$" "$MAINT_FLAG"
}
maint_clear() {  # maint_clear [owner] — with an owner, only clears a flag that owner set
  [[ -f "$MAINT_FLAG" ]] || return 0
  if [[ -n "${1:-}" && "$(maint_get owner)" != "$1" ]]; then return 0; fi
  rm -f "$MAINT_FLAG"
}
maint_describe() { maint_active && printf 'mode=%s owner=%s since=%s reason=%s' \
  "$(maint_get mode)" "$(maint_get owner)" "$(maint_get since)" "$(maint_get reason)"; }

# Forget crash-loop history and give-up state (an operator start or 62-watchdog.sh reset).
watchdog_reset_state() { rm -f "$BB_STATE_DIR"/*.giveup "$BB_STATE_DIR"/*.restarts 2>/dev/null || true; }

wdlog() {  # one line to watchdog.log (and stdout when attached to a terminal / journal)
  mkdir -p "$LOGS_DIR"
  local line; line="$(date -Iseconds) $*"
  printf '%s\n' "$line" >> "$WATCHDOG_LOG"
  [[ "${BB_WD_QUIET:-0}" == 1 ]] || printf '%s\n' "$line"
}

_alert_rank() { case "$1" in crit) echo 2;; warn) echo 1;; *) echo 0;; esac; }

# bb_alert <info|warn|crit> <message>
#   always: one line in $LOGS_DIR/alerts.log
#   optional (bronzebeard.env, off by default), only at >= BB_ALERT_MIN_LEVEL (default warn):
#     BB_ALERT_WEBHOOK_URL   POST {"content": …, "text": …} (Discord and Slack-compatible incoming webhooks)
#     BB_ALERT_TOAST=1       Windows toast through WSL interop (server/windows/bb-toast.ps1)
bb_alert() {
  local level="$1"; shift
  local msg="$*" text
  mkdir -p "$LOGS_DIR"
  printf '%s %-4s %s\n' "$(date -Iseconds)" "$level" "$msg" >> "$ALERT_LOG"
  (( $(_alert_rank "$level") >= $(_alert_rank "${BB_ALERT_MIN_LEVEL:-warn}") )) || return 0
  text="[Bronzebeard ${BB_TMUX_PREFIX} $(hostname -s 2>/dev/null || echo host)] ${level^^}: $msg"
  if [[ -n "${BB_ALERT_WEBHOOK_URL:-}" ]] && command -v curl >/dev/null 2>&1; then
    BB_ALERT_TEXT="$text" python3 -I -c 'import json, os; t = os.environ["BB_ALERT_TEXT"]; print(json.dumps({"content": t[:1900], "text": t}))' \
      | curl -fsS --max-time 10 -H 'Content-Type: application/json' --data-binary @- "$BB_ALERT_WEBHOOK_URL" >/dev/null 2>&1 \
      || printf '%s warn alert webhook delivery FAILED\n' "$(date -Iseconds)" >> "$ALERT_LOG"
  fi
  if [[ "${BB_ALERT_TOAST:-0}" == 1 ]]; then
    # systemd units have no Windows dirs on PATH: fall back to the absolute path (interop itself works there, tested)
    local ps1 pwsh; pwsh="$(command -v powershell.exe 2>/dev/null || echo /mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe)"
    ps1="$(wslpath -w "$SERVER_DIR/windows/bb-toast.ps1" 2>/dev/null)" || ps1=""
    if [[ -n "$ps1" && -x "$pwsh" ]]; then
      # WSLENV without a flag: the two variables cross from WSL into the Windows process
      BB_TOAST_TITLE="Bronzebeard ${level^^}" BB_TOAST_TEXT="$msg" WSLENV="BB_TOAST_TITLE:BB_TOAST_TEXT${WSLENV:+:$WSLENV}" \
        timeout 30 "$pwsh" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "$ps1" >/dev/null 2>&1 \
        || printf '%s warn alert toast delivery FAILED\n' "$(date -Iseconds)" >> "$ALERT_LOG"
    fi
  fi
  return 0
}
