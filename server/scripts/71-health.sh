#!/usr/bin/env bash
# Realm health check (audit O3). Writes $RUN_DIR/health.json and exits 0 OK · 1 WARN · 2 CRIT.
#   ./71-health.sh            human-readable table + JSON file
#   ./71-health.sh --json     print the JSON
#   ./71-health.sh --quiet    one summary line only
#   ./71-health.sh --alert    also alert (lib/ops.sh bb_alert) when the status or its problem list changes, and again
#                             every BB_HEALTH_REALERT_MIN (60) minutes while it stays bad. 62-watchdog.sh runs it so,
#                             every BB_HEALTH_INTERVAL (60) s.
# Checks: authserver/worldserver processes, ports AUTH_PORT/WORLD_PORT, MySQL, bb-api /v1/health, free disk, available
# memory, the last "World Initialized" line of the running worldserver, players online + uptime, newest backup age,
# watchdog give-up state, maintenance flag. Under a maintenance "stop" flag, down servers/ports are reported but not
# counted as problems (an intended stop); under a "hold" flag (gate running) they are.
source "$(dirname "$0")/common.sh"
source "$SCRIPTS_DIR/lib/ops.sh"
set +e

mode=table; alert=0
for a in "$@"; do case "$a" in --json) mode=json;; --quiet) mode=quiet;; --alert) alert=1;; *) die "usage: $0 [--json|--quiet] [--alert]";; esac; done

DISK_WARN_GB="${BB_HEALTH_DISK_WARN_GB:-20}"; DISK_CRIT_GB="${BB_HEALTH_DISK_CRIT_GB:-5}"
MEM_WARN_MB="${BB_HEALTH_MEM_WARN_MB:-1024}"; MEM_CRIT_MB="${BB_HEALTH_MEM_CRIT_MB:-256}"
BACKUP_MAX_H="${BB_HEALTH_BACKUP_MAX_H:-26}"
API_ADDR="${BB_API_ADDR:-127.0.0.1:8095}"
REALERT_MIN="${BB_HEALTH_REALERT_MIN:-60}"
mkdir -p "$BB_STATE_DIR"

rows="$(mktemp)"; trap 'rm -f "$rows"' EXIT
# add <name> <ok|warn|crit|info> <value> <detail>
add() { printf '%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$4" >> "$rows"; }

mstop=0; maint_active && [[ "$(maint_get mode)" != hold ]] && mstop=1
down_sev() { (( mstop )) && echo info || echo crit; }   # severity of a server being down
listening() { ss -ltn 2>/dev/null | awk '{print $4}' | grep -Eq "[:.]$1\$"; }

# --- processes + ports --------------------------------------------------------------------------
for svc in authserver worldserver; do
  p="$(live_pids "$svc" | head -n1)"
  if [[ -n "$p" ]]; then add "process.$svc" ok "$p" "pid $p, up $(ps -o etime= -p "$p" | tr -d ' ')"
  else add "process.$svc" "$(down_sev)" "" "not running"; fi
done
for pp in "auth:$AUTH_PORT" "world:$WORLD_PORT"; do
  if listening "${pp#*:}"; then add "port.${pp%%:*}" ok "${pp#*:}" "listening"
  else add "port.${pp%%:*}" "$(down_sev)" "${pp#*:}" "nothing listening on ${pp#*:}"; fi
done

# --- MySQL --------------------------------------------------------------------------------------
if bb_mysql -e "SELECT 1" >/dev/null 2>&1; then db=1; add mysql ok up "$DB_HOST:$DB_PORT as $DB_USER"
else db=0; add mysql crit down "cannot connect to $DB_HOST:$DB_PORT as $DB_USER"; fi

# --- bb-api ---------------------------------------------------------------------------------------
if [[ "${BB_HEALTH_API:-1}" == 1 ]]; then
  h="$(curl -fsS --max-time 3 "http://$API_ADDR/v1/health" 2>/dev/null)"
  if [[ -n "$h" ]]; then add api ok up "$API_ADDR/v1/health: ${h:0:120}"
  else add api warn down "no answer from http://$API_ADDR/v1/health (85-api.sh status)"; fi
fi

# --- disk + memory ---------------------------------------------------------------------------------
declare -A seen_fs=()
for d in "$RUN_DIR" "$INSTALL_DIR" /var/lib/mysql; do
  [[ -e "$d" ]] || continue
  read -r fs avail_k pct mnt < <(df -Pk "$d" 2>/dev/null | awk 'NR==2 {print $1, $4, $5, $6}')
  [[ -n "$fs" && -z "${seen_fs[$fs]:-}" ]] || continue; seen_fs[$fs]=1
  gb=$(( avail_k / 1024 / 1024 ))
  sev=ok; (( gb < DISK_WARN_GB )) && sev=warn; (( gb < DISK_CRIT_GB )) && sev=crit
  add "disk.$mnt" "$sev" "$gb" "${gb} GB free ($pct used) on $mnt (for $d)"
done
mem_mb=$(( $(awk '/^MemAvailable:/ {print $2}' /proc/meminfo) / 1024 ))
sev=ok; (( mem_mb < MEM_WARN_MB )) && sev=warn; (( mem_mb < MEM_CRIT_MB )) && sev=crit
add memory "$sev" "$mem_mb" "${mem_mb} MB available"

# --- World Initialized of the RUNNING worldserver ---------------------------------------------------
wpid="$(live_pids worldserver | head -n1)"
if [[ -n "$wpid" ]]; then
  wstart="$(date -d "$(ps -o lstart= -p "$wpid")" +%s 2>/dev/null || echo 0)"
  line=""
  for f in "$LOGS_DIR/world.out" "$LOGS_DIR/world.out.1"; do   # .1 = after a copytruncate rotation (63-logrotate.sh)
    [[ -f "$f" ]] || continue
    (( $(stat -c %Y "$f") + 5 >= wstart )) || continue          # a file older than this process is another run
    line="$(grep -a "World Initialized In" "$f" | tail -n1 | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g; s/^[[:space:]]*//')"
    [[ -n "$line" ]] && break
  done
  if [[ -n "$line" ]]; then add world_initialized ok "${line%% INFO*}" "$line"
  else add world_initialized warn "" "worldserver pid $wpid has not logged 'World Initialized' (starting, or log rotated away)"; fi
else
  add world_initialized info "" "worldserver not running"
fi

# --- players + realm row --------------------------------------------------------------------------------
if (( db )); then
  online="$(bb_mysql -e "SELECT COUNT(*) FROM characters WHERE online <> 0" "$DB_CHARS" 2>/dev/null)"
  add players_online info "${online:-?}" "${online:-?} characters online (from $DB_CHARS.characters)"
  read -r up_s maxp < <(bb_mysql -e "SELECT uptime, maxplayers FROM uptime WHERE realmid=$REALM_ID ORDER BY starttime DESC LIMIT 1" "$DB_AUTH" 2>/dev/null)
  [[ -n "${up_s:-}" ]] && add uptime info "$up_s" "worldserver uptime ${up_s}s by $DB_AUTH.uptime (peak players this run: ${maxp:-?})"
  flag="$(bb_mysql -e "SELECT flag FROM realmlist WHERE id=$REALM_ID" "$DB_AUTH" 2>/dev/null)"
  if [[ -n "$flag" ]]; then
    if (( (flag & 2) == 0 )); then add realm_flag ok "$flag" "realm online in realmlist"
    elif [[ -n "$wpid" ]] && (( $(date +%s) - wstart > 180 )); then add realm_flag warn "$flag" "realmlist flag has the OFFLINE bit 3 min after the worldserver started"
    else add realm_flag info "$flag" "realmlist flag has the OFFLINE bit"; fi
  fi
fi

# --- backups ---------------------------------------------------------------------------------------------
newest="$(ls -1t "$BACKUP_DIR"/*-"$DB_CHARS".sql.gz 2>/dev/null | head -n1)"
if [[ -n "$newest" ]]; then
  age_h=$(( ($(date +%s) - $(stat -c %Y "$newest")) / 3600 ))
  sev=ok; (( age_h > BACKUP_MAX_H )) && sev=warn
  add backup_age_h "$sev" "$age_h" "newest characters dump ${newest##*/} is ${age_h} h old (limit ${BACKUP_MAX_H} h)"
else
  add backup_age_h warn "" "no $DB_CHARS dump in $BACKUP_DIR"
fi

# --- watchdog ------------------------------------------------------------------------------------------------
for g in "$BB_STATE_DIR"/*.giveup; do
  [[ -f "$g" ]] || continue
  s="${g##*/}"; add "watchdog.${s%.giveup}" crit "gave up" "watchdog gave up restarting ${s%.giveup} at $(cat "$g") (crash loop)"
done
if flock -n "$BB_STATE_DIR/watchdog.lock" true 2>/dev/null; then wd=stopped; else wd=running; fi
if [[ "${BB_WATCHDOG:-off}" != off && "$wd" == stopped ]]; then add watchdog warn stopped "BB_WATCHDOG=$BB_WATCHDOG but no watchdog holds its lock"
else add watchdog info "$wd" "watchdog $wd (BB_WATCHDOG=${BB_WATCHDOG:-off})"; fi

# --- JSON -------------------------------------------------------------------------------------------------------
maint_json="null"
if maint_active; then
  maint_json="$(MODE="$(maint_get mode)" OWNER="$(maint_get owner)" SINCE="$(maint_get since)" REASON="$(maint_get reason)" \
    python3 -I -c 'import json,os; print(json.dumps({k.lower(): os.environ[k] for k in ("MODE","OWNER","SINCE","REASON")}))')"
fi
summary="$(MAINT="$maint_json" PREFIX="$BB_TMUX_PREFIX" REALM="$REALM_NAME" OUT="$HEALTH_JSON" python3 -I -c '
import json, os, sys, socket, datetime
checks = []
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    n, s, v, d = (line.rstrip("\n").split("\t") + ["", "", "", ""])[:4]
    checks.append({"name": n, "status": s, "value": v, "detail": d})
rank = {"ok": 0, "info": 0, "warn": 1, "crit": 2}
worst = max([rank.get(c["status"], 0) for c in checks] + [0])
status = ["ok", "warn", "crit"][worst]
problems = [c["name"] + ": " + c["detail"] for c in checks if rank.get(c["status"], 0) > 0]
val = {c["name"]: c["value"] for c in checks}
doc = {
  "ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
  "host": socket.gethostname(), "prefix": os.environ["PREFIX"], "realm": os.environ["REALM"],
  "status": status, "problems": problems,
  "maintenance": json.loads(os.environ["MAINT"]),
  "players_online": int(val["players_online"]) if val.get("players_online", "").isdigit() else None,
  "world_initialized": next((c["detail"] for c in checks if c["name"] == "world_initialized" and c["status"] == "ok"), None),
  "backup_age_h": int(val["backup_age_h"]) if val.get("backup_age_h", "").isdigit() else None,
  "checks": checks,
}
out = os.environ["OUT"]; tmp = out + ".tmp"
with open(tmp, "w", encoding="utf-8") as f: json.dump(doc, f, indent=1)
os.replace(tmp, out)
print(status.upper() + "\t" + "; ".join(problems))
' "$rows")"
status="${summary%%$'\t'*}"; problems="${summary#*$'\t'}"
case "$status" in OK) rc=0;; WARN) rc=1;; *) rc=2;; esac
players="$(awk -F'\t' '$1=="players_online"{print $3}' "$rows")"
printf '%s %s players=%s %s\n' "$(date -Iseconds)" "$status" "${players:-?}" "$problems" >> "$LOGS_DIR/health.log"

# --- alert on change -----------------------------------------------------------------------------------------------
# A new bad state must be seen on BB_HEALTH_ALERT_AFTER (2) runs in a row before it alerts: a crash the watchdog fixes
# within a minute then produces only the watchdog's own restart alert, not a CRIT + "OK again" pair as well.
if (( alert )); then
  last_f="$BB_STATE_DIR/health.last"; pend_f="$BB_STATE_DIR/health.pending"
  key="$status|$(printf '%s' "$problems" | sed 's/[0-9]\+/#/g')"   # numbers (GB, MB, ages) changing is not a new problem
  prev="$(sed -n 1p "$last_f" 2>/dev/null)"; prev_t="$(sed -n 2p "$last_f" 2>/dev/null)"
  now="$(date +%s)"; send=0
  if [[ "$key" != "$prev" ]]; then
    if [[ "$status" == OK ]]; then send=1
    else
      seen=1; [[ "$(sed -n 1p "$pend_f" 2>/dev/null)" == "$key" ]] && seen=$(( $(sed -n 2p "$pend_f") + 1 ))
      printf '%s\n%s\n' "$key" "$seen" > "$pend_f"
      (( seen >= ${BB_HEALTH_ALERT_AFTER:-2} )) && send=1
    fi
  elif [[ "$status" != OK ]] && (( now - ${prev_t:-0} >= REALERT_MIN * 60 )); then send=1; fi
  [[ "$status" == OK ]] && rm -f "$pend_f"
  if (( send )); then
    if [[ "$status" == OK ]]; then [[ -n "$prev" && "${prev%%|*}" != OK ]] && bb_alert info "health OK again (was: ${prev%%|*})"
    else bb_alert "${status,,}" "health $status: $problems"; fi
    printf '%s\n%s\n' "$key" "$now" > "$last_f"; rm -f "$pend_f"
  fi
fi

# --- output ------------------------------------------------------------------------------------------------------------
case "$mode" in
  json)  cat "$HEALTH_JSON" ;;
  quiet) printf 'HEALTH: %s%s\n' "$status" "${problems:+ — $problems}" ;;
  table)
    awk -F'\t' '{ printf "  %-5s %-28s %s\n", toupper($2), $1, $4 }' "$rows"
    echo "  maintenance: $(maint_describe || echo off)"
    printf '\nHEALTH: %s%s  (%s)\n' "$status" "${problems:+ — $problems}" "$HEALTH_JSON" ;;
esac
exit "$rc"
