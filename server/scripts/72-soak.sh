#!/usr/bin/env bash
# Read-only soak test of the RUNNING realm (GOAL §1 "crash-free over a 24 h soak", audit O6).
#   ./72-soak.sh start [--hours N] [--id ID]   install + start the systemd --user timer "<prefix>-soak.timer":
#                                              one sample a minute for N hours (default 24), then the report
#   ./72-soak.sh sample                        one sample (what the timer runs); after the end time: report + stop
#   ./72-soak.sh status                        current soak: id, samples so far, time left, last sample
#   ./72-soak.sh report [--id ID]              (re)write the report of a soak (also works part-way through)
#   ./72-soak.sh stop                          stop the timer early (the samples stay; run report yourself)
#   ./72-soak.sh selftest                      report logic against synthetic samples (no realm needed)
#
# READ-ONLY: it never starts, stops, restarts or signals a server, never sets the maintenance flag and never alerts.
# Per sample: 71-health.sh --json (written to the soak's own health file, never $RUN_DIR/health.json), authserver/
# worldserver pid + RSS + CPU% since the last sample (from /proc), MemAvailable, swap used, load average.
# Data: $RUN_DIR/soak/<id>/{soak.env,samples.jsonl,health.json,report.txt}; the report is also copied to
# docs/evidence/O6-soak-<id>.txt (not committed by this script).
#
# Verdict PASS needs: >= N h covered, >= 95 % of the expected minute samples, no unplanned restart (a server pid
# that changed or vanished while no maintenance flag was set), no CRIT health sample outside maintenance, no new
# watchdog crash tail. Planned restarts (maintenance stop/hold set, e.g. 95-gate.sh) are listed, not failed, and
# split the run into segments; the longest crash-free segment is reported.
source "$(dirname "$0")/common.sh"
source "$SCRIPTS_DIR/lib/ops.sh"

SOAK_ROOT="$RUN_DIR/soak"
SOAK_UNIT="$BB_TMUX_PREFIX-soak"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
CURRENT="$SOAK_ROOT/current"

soak_dir() { local id="${1:-}"; [[ -n "$id" ]] || id="$(cat "$CURRENT" 2>/dev/null || true)"; [[ -n "$id" ]] || die "no soak running (72-soak.sh start)"; echo "$SOAK_ROOT/$id"; }

# /proc/<pid>/stat fields 14+15 = utime+stime in clock ticks; RSS from status (kB)
proc_line() {  # proc_line <name> -> "pid ticks rss_kb" or "- - -"
  local p; p="$(live_pids "$1" | head -n1)"
  if [[ -n "$p" && -r /proc/$p/stat ]]; then
    local t r
    t="$(awk '{print $14+$15}' "/proc/$p/stat" 2>/dev/null || true)"
    r="$(awk '/^VmRSS:/ {print $2}' "/proc/$p/status" 2>/dev/null || true)"
    echo "$p ${t:--} ${r:--}"
  else echo "- - -"; fi
}

cmd_sample() {
  local dir; dir="$(soak_dir)"; [[ -f "$dir/soak.env" ]] || die "$dir/soak.env missing"
  exec 7>"$dir/sample.lock"; flock -n 7 || exit 0   # never two samples at once
  # shellcheck source=/dev/null
  source "$dir/soak.env"
  local now; now="$(date +%s)"
  if (( now >= SOAK_END )); then
    SOAK_FINAL=1 cmd_report "$SOAK_ID" >/dev/null || true
    rm -f "$CURRENT"
    systemctl --user disable --now "$SOAK_UNIT.timer" >/dev/null 2>&1 || true
    exit 0
  fi
  local hj="$dir/health.json" hrc=0
  BB_HEALTH_JSON="$hj" timeout 50 "$SCRIPTS_DIR/71-health.sh" --quiet >/dev/null 2>&1 || hrc=$?
  read -r wpid wtick wrss < <(proc_line worldserver)
  read -r apid atick arss < <(proc_line authserver)
  local memav swapu load
  memav=$(( $(awk '/^MemAvailable:/ {print $2}' /proc/meminfo) / 1024 ))
  swapu=$(( ( $(awk '/^SwapTotal:/ {print $2}' /proc/meminfo) - $(awk '/^SwapFree:/ {print $2}' /proc/meminfo) ) / 1024 ))
  load="$(cut -d' ' -f1-3 /proc/loadavg)"
  local crash_n; crash_n="$(find "$BB_STATE_DIR/crash" -maxdepth 1 -type f -name "*.log" 2>/dev/null | wc -l || true)"
  TS="$now" HJ="$hj" HRC="$hrc" WPID="$wpid" WTICK="$wtick" WRSS="$wrss" APID="$apid" ATICK="$atick" ARSS="$arss" \
  MEMAV="$memav" SWAPU="$swapu" LOAD="$load" CRASHN="$crash_n" HZ="$(getconf CLK_TCK)" OUT="$dir/samples.jsonl" \
  python3 -I - <<'PY'
import json, os
e = os.environ
def num(k):
    v = e.get(k, "-")
    try: return int(v)
    except ValueError: return None
h = {}
try:
    with open(e["HJ"], encoding="utf-8") as f: h = json.load(f)
except Exception as x:
    h = {"status": "error", "problems": [f"71-health.sh gave no JSON (rc {e['HRC']}): {x}"]}
checks = {c.get("name"): c for c in h.get("checks", [])}
up = checks.get("uptime", {}).get("value")
rec = {
  "t": int(e["TS"]), "status": h.get("status"), "problems": h.get("problems", []),
  "maint": (h.get("maintenance") or {}).get("mode"), "maint_owner": (h.get("maintenance") or {}).get("owner"),
  "players": h.get("players_online"), "db_uptime_s": int(up) if (up or "").isdigit() else None,
  "world": {"pid": num("WPID"), "ticks": num("WTICK"), "rss_kb": num("WRSS")},
  "auth": {"pid": num("APID"), "ticks": num("ATICK"), "rss_kb": num("ARSS")},
  "mem_avail_mb": int(e["MEMAV"]), "swap_used_mb": int(e["SWAPU"]), "load": [float(x) for x in e["LOAD"].split()],
  "crash_tails": int(e["CRASHN"]), "hz": int(e["HZ"]),
}
with open(e["OUT"], "a", encoding="utf-8") as f: f.write(json.dumps(rec, separators=(",", ":")) + "\n")
PY
}

cmd_start() {
  local hours=24 id=""
  while (($#)); do case "$1" in --hours) hours="$2"; shift 2;; --id) id="$2"; shift 2;; *) die "usage: $0 start [--hours N] [--id ID]";; esac; done
  [[ "$hours" =~ ^[0-9]+$ ]] && (( hours >= 1 )) || die "--hours must be a whole number >= 1"
  if [[ -f "$CURRENT" ]] && systemctl --user is-active --quiet "$SOAK_UNIT.timer"; then die "a soak is already running: $(cat "$CURRENT") (72-soak.sh status)"; fi
  local st; st="$(systemctl --user is-system-running 2>/dev/null || true)"
  [[ "$st" == running || "$st" == degraded ]] || die "no systemd --user manager here ($st)"
  [[ -n "$id" ]] || id="$(date +%Y%m%d-%H%M)"
  [[ "$id" =~ ^[A-Za-z0-9_-]+$ ]] || die "--id: letters, digits, _ and - only"
  local dir="$SOAK_ROOT/$id"; [[ -e "$dir/samples.jsonl" ]] && die "$dir already has samples; pick another --id"
  mkdir -p "$dir" "$UNIT_DIR"
  local t0; t0="$(date +%s)"
  cat > "$dir/soak.env" <<EOF
SOAK_ID=$id
SOAK_START=$t0
SOAK_END=$(( t0 + hours * 3600 + 120 ))
SOAK_HOURS=$hours
SOAK_HOST=$(hostname)
SOAK_PREFIX=$BB_TMUX_PREFIX
EOF
  echo "$id" > "$CURRENT"
  cat > "$UNIT_DIR/$SOAK_UNIT.service" <<EOF
# generated by server/scripts/72-soak.sh start — edit that script, not this file
[Unit]
Description=Bronzebeard read-only soak sampler ($BB_TMUX_PREFIX): one 71-health.sh + /proc sample

[Service]
Type=oneshot
WorkingDirectory=$SERVER_DIR
Environment=BB_ENV_FILE=$ENV_FILE
ExecStart=/bin/bash $SCRIPTS_DIR/72-soak.sh sample
Nice=10
TimeoutStartSec=55
EOF
  cat > "$UNIT_DIR/$SOAK_UNIT.timer" <<EOF
# generated by server/scripts/72-soak.sh start — edit that script, not this file
[Unit]
Description=Bronzebeard read-only soak: sample every minute ($BB_TMUX_PREFIX)

[Timer]
OnActiveSec=5s
OnUnitActiveSec=60s
AccuracySec=1s
Unit=$SOAK_UNIT.service

[Install]
WantedBy=timers.target
EOF
  systemctl --user daemon-reload
  systemctl --user enable --now "$SOAK_UNIT.timer" >/dev/null || die "could not start $SOAK_UNIT.timer"
  log "soak $id started: $hours h, one sample a minute, ends $(date -d "@$(( t0 + hours * 3600 ))" -Iseconds)"
  log "data: $dir   report: $dir/report.txt + $REPO_ROOT/docs/evidence/O6-soak-$id.txt"
  if [[ "$(loginctl show-user "$(id -un)" -p Linger --value 2>/dev/null)" != yes ]]; then
    warn "linger is OFF: the timer runs only while a WSL session of $(id -un) is open"
  fi
}

cmd_status() {
  local id; id="$(cat "$CURRENT" 2>/dev/null || true)"
  if [[ -z "$id" ]]; then echo "no soak running"; ls -1 "$SOAK_ROOT" 2>/dev/null | grep -v '^current$' | sed 's/^/  past: /' || true; return 0; fi
  # shellcheck source=/dev/null
  source "$SOAK_ROOT/$id/soak.env"
  local n=0; [[ -f "$SOAK_ROOT/$id/samples.jsonl" ]] && n="$(wc -l < "$SOAK_ROOT/$id/samples.jsonl")"
  echo "soak $id: $n samples, timer $(systemctl --user is-active "$SOAK_UNIT.timer" 2>/dev/null), $(( (SOAK_END - $(date +%s)) / 60 )) min left"
  [[ "$n" -gt 0 ]] && tail -n1 "$SOAK_ROOT/$id/samples.jsonl"
  return 0
}

cmd_report() {
  local id="${1:-}"; [[ "$id" == --id ]] && id="${2:-}"
  local dir; dir="$(soak_dir "$id")"
  # shellcheck source=/dev/null
  source "$dir/soak.env"
  local rc=0
  SOAK_ID="$SOAK_ID" SOAK_START="$SOAK_START" SOAK_HOURS="$SOAK_HOURS" SOAK_HOST="$SOAK_HOST" SOAK_FINAL="${SOAK_FINAL:-0}" \
    python3 -I "$SCRIPTS_DIR/lib/soak_report.py" "$dir/samples.jsonl" > "$dir/report.txt.tmp" || rc=$?
  mv -f "$dir/report.txt.tmp" "$dir/report.txt"
  mkdir -p "$REPO_ROOT/docs/evidence" && cp -f "$dir/report.txt" "$REPO_ROOT/docs/evidence/O6-soak-$SOAK_ID.txt"
  cat "$dir/report.txt"
  return $rc
}

cmd_stop() {
  systemctl --user disable --now "$SOAK_UNIT.timer" 2>/dev/null || true
  local id; id="$(cat "$CURRENT" 2>/dev/null || true)"; rm -f "$CURRENT"
  log "soak timer stopped${id:+ (soak $id: run 72-soak.sh report --id $id)}"
}

case "${1:-}" in
  start) shift; cmd_start "$@" ;;
  sample) cmd_sample ;;
  status) cmd_status ;;
  report) shift; cmd_report "$@" ;;
  stop) cmd_stop ;;
  selftest) python3 -I "$SCRIPTS_DIR/lib/soak_report.py" --selftest ;;
  *) die "usage: $0 start [--hours N] [--id ID] | sample | status | report [--id ID] | stop | selftest" ;;
esac
