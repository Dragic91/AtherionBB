#!/usr/bin/env bash
# Log rotation (audit O5) — user-level logrotate, no sudo. Config template: server/conf/logrotate.conf.in.
#   ./63-logrotate.sh             rotate now (what cron runs) + age out per-run logs
#   ./63-logrotate.sh --dry       show what logrotate would do (logrotate -d), change nothing
#   ./63-logrotate.sh --force     force a rotation of every log now (logrotate -f)
#   ./63-logrotate.sh --install   add the hourly cron block (idempotent; other crontab lines are kept)
#   ./63-logrotate.sh --remove    remove the cron block
#   ./63-logrotate.sh --show      print the cron block
# Per-run files: gate-*.log / deploy-*.log gzipped after BB_LOG_GZIP_DAYS (7), deleted after BB_LOG_KEEP_DAYS (90);
# watchdog crash tails deleted after BB_LOG_KEEP_DAYS.
source "$(dirname "$0")/common.sh"
need logrotate

CONF_OUT="$RUN_DIR/logrotate.conf"; STATE="$RUN_DIR/logrotate.state"
BEGIN="# >>> bronzebeard logrotate (server/scripts/63-logrotate.sh) >>>"
END="# <<< bronzebeard logrotate <<<"
CRON="${BB_LOGROTATE_CRON:-17 * * * *}"

render() {
  mkdir -p "$LOGS_DIR"
  sed "s|@LOGS_DIR@|$LOGS_DIR|g" "$CONF_DIR/logrotate.conf.in" > "$CONF_OUT.tmp" && mv -f "$CONF_OUT.tmp" "$CONF_OUT"
  chmod 644 "$CONF_OUT"
}
age_out() {
  local gz="${BB_LOG_GZIP_DAYS:-7}" keep="${BB_LOG_KEEP_DAYS:-90}"
  find "$LOGS_DIR" -maxdepth 1 -type f \( -name 'gate-*.log' -o -name 'deploy-*.log' \) -mtime +"$gz" -exec gzip -f {} + 2>/dev/null || true
  find "$LOGS_DIR" -maxdepth 1 -type f \( -name 'gate-*.log.gz' -o -name 'deploy-*.log.gz' \) -mtime +"$keep" -delete 2>/dev/null || true
  find "$RUN_DIR/watchdog/crash" -maxdepth 1 -type f -name '*.log' -mtime +"$keep" -delete 2>/dev/null || true
  return 0
}

cron_block() {
  local envp=""; [[ -n "${BB_ENV_FILE:-}" ]] && envp="BB_ENV_FILE=$(printf %q "$ENV_FILE") "
  printf '%s\n# managed block — edit server/scripts/63-logrotate.sh, not this text\nSHELL=/bin/bash\n%s cd %s && %s./scripts/63-logrotate.sh >> %s 2>&1\n%s\n' \
    "$BEGIN" "$CRON" "$(printf %q "$SERVER_DIR")" "$envp" "$(printf %q "$LOGS_DIR/logrotate.log")" "$END"
}
current_cron() { crontab -l 2>/dev/null || true; }
without_block() { current_cron | awk -v b="$BEGIN" -v e="$END" '$0==b{skip=1;next} $0==e{skip=0;next} !skip'; }

case "${1:-}" in
  "")      render; rc=0; logrotate -s "$STATE" "$CONF_OUT" || rc=$?; age_out; exit "$rc" ;;
  --dry)   render; logrotate -d -s "$STATE" "$CONF_OUT" 2>&1 ;;
  --force) render; logrotate -f -s "$STATE" "$CONF_OUT"; age_out; log "forced rotation done"; ls -l "$LOGS_DIR" | grep -E '\.(out|log)\.[0-9]' || true ;;
  --install)
    need crontab; render
    new="$(without_block)"; [[ -n "$new" ]] && new+=$'\n'; new+="$(cron_block)"
    printf '%s\n' "$new" | crontab -
    log "hourly log rotation installed for $(id -un):"; current_cron | awk -v b="$BEGIN" -v e="$END" '$0==b{p=1} p{print "   " $0} $0==e{p=0}' ;;
  --remove)
    need crontab; new="$(without_block)"
    if [[ -n "$new" ]]; then printf '%s\n' "$new" | crontab -; else crontab -r 2>/dev/null || true; fi
    log "log rotation cron block removed" ;;
  --show)  current_cron | awk -v b="$BEGIN" -v e="$END" '$0==b{p=1} p{print} $0==e{p=0}' ;;
  *) sed -n '2,10p' "$0"; exit 2 ;;
esac
