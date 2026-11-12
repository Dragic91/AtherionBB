#!/usr/bin/env bash
# Plan P14.1 — install the backup schedule as the CURRENT user's crontab (WSL user bronzebeard), idempotently.
#   ./81-backup-schedule.sh            install / refresh the schedule (replaces only the block between the markers)
#   ./81-backup-schedule.sh --show     print the installed block
#   ./81-backup-schedule.sh --remove   remove the block (other crontab lines are kept)
# Schedule (local time of the WSL distro; override with BB_BACKUP_DAILY_CRON / BB_BACKUP_WEEKLY_CRON):
#   daily  03:30          80-backup.sh        auth + characters + web
#   weekly Sunday 04:15   80-backup.sh all    + world
# Output is appended to $LOGS_DIR/backup.log. flock keeps two runs from overlapping.
# WSL note: cron runs only while the WSL VM is up (it is, as long as the realm runs). A missed slot is not re-run.
source "$(dirname "$0")/common.sh"
need crontab; need flock

[[ "$(id -u)" != "0" ]] || die "run as the server user (bronzebeard), not root — the crontab belongs to that user"
BEGIN="# >>> bronzebeard backups (server/scripts/81-backup-schedule.sh) >>>"
END="# <<< bronzebeard backups <<<"
daily="${BB_BACKUP_DAILY_CRON:-30 3 * * *}"
weekly="${BB_BACKUP_WEEKLY_CRON:-15 4 * * 0}"
logf="$LOGS_DIR/backup.log"
lock="$RUN_DIR/backup.lock"

current="$(crontab -l 2>/dev/null || true)"
without="$(printf '%s\n' "$current" | awk -v b="$BEGIN" -v e="$END" '$0==b{skip=1;next} $0==e{skip=0;next} !skip' | sed -e :a -e '/^\n*$/{$d;N;ba' -e '}')"

case "${1:-}" in
  --show)   printf '%s\n' "$current" | awk -v b="$BEGIN" -v e="$END" '$0==b{p=1} p{print} $0==e{p=0}'; exit 0 ;;
  --remove) if [[ -n "$without" ]]; then printf '%s\n' "$without" | crontab -; else crontab -r 2>/dev/null || true; fi
            log "backup schedule removed"; exit 0 ;;
  "") ;;
  *) die "usage: $0 [--show|--remove]" ;;
esac

q() { printf %q "$1"; }
envp=""; [[ -n "${BB_ENV_FILE:-}" ]] && envp="BB_ENV_FILE=$(q "$ENV_FILE") "
job() {  # job <args>
  printf 'cd %s && %sflock -n %s ./scripts/80-backup.sh %s >> %s 2>&1' \
    "$(q "$SERVER_DIR")" "$envp" "$(q "$lock")" "$1" "$(q "$logf")"
}
block="$BEGIN
# managed block — edit server/scripts/81-backup-schedule.sh, not this text
SHELL=/bin/bash
$daily $(job "")
$weekly $(job all)
$END"

mkdir -p "$LOGS_DIR"
new="$without"; [[ -n "$new" ]] && new+=$'\n'
new+="$block"
if [[ "$new" == "$current" ]]; then
  log "backup schedule already installed (unchanged)"
else
  printf '%s\n' "$new" | crontab -
  log "backup schedule installed for $(id -un)"
fi
crontab -l | awk -v b="$BEGIN" -v e="$END" '$0==b{p=1} p{print "   " $0} $0==e{p=0}'

# cron must be running (WSL with systemd: enabled by default on Ubuntu 24.04)
if [[ -d /run/systemd/system ]]; then
  systemctl is-active --quiet cron || { warn "cron is not active — starting it"; sudo systemctl enable --now cron; }
else
  pgrep -x cron >/dev/null || { warn "cron is not running — starting it"; sudo service cron start; }
fi
log "cron: $(systemctl is-active cron 2>/dev/null || (pgrep -x cron >/dev/null && echo running))  log: $logf"
