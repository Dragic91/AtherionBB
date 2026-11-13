#!/usr/bin/env bash
# Consistent mysqldump of the realm databases → $RUN_DIR/backups/<timestamp>-<db>.sql.gz
#   ./80-backup.sh            auth + characters + web   (the irreplaceable data; daily, 81-backup-schedule.sh)
#   ./80-backup.sh all        auth + characters + web + world   (weekly, and before every deploy / pin bump)
#   ./80-backup.sh world|auth|characters|web
# Keeps the newest BB_BACKUP_KEEP (default 14) dumps per database.
# "web" = bb-api's own schema (BB_API_DB_WEB, default bb_web). The server user ($DB_USER) has no rights on it
# (D-031), so it is dumped as the bb-api user with the password from server/api/api.env. If that file or the
# schema does not exist (no API on this install), the web dump is skipped with a warning.
# Restore: docs/RUNBOOK.md §5 (never into a live schema while its server runs).
source "$(dirname "$0")/common.sh"
need mysqldump

WEB_DB="${BB_API_DB_WEB:-bb_web}"
API_USER="${BB_API_DB_USER:-bb_api}"
API_ENV="${BB_API_ENV_FILE:-$SERVER_DIR/api/api.env}"

case "${1:-default}" in
  default)    dbs=("$DB_AUTH" "$DB_CHARS" "@web") ;;
  all)        dbs=("$DB_AUTH" "$DB_CHARS" "@web" "$DB_WORLD") ;;
  auth)       dbs=("$DB_AUTH") ;;
  characters) dbs=("$DB_CHARS") ;;
  world)      dbs=("$DB_WORLD") ;;
  web)        dbs=("@web") ;;
  *) die "usage: $0 [all|auth|characters|world|web]" ;;
esac

mkdir -p "$BACKUP_DIR"; chmod 700 "$BACKUP_DIR"
umask 077
ts="$(date +%Y%m%d-%H%M%S)"; keep="${BB_BACKUP_KEEP:-14}"
log "backup $ts (${1:-default})"
rc=0
for db in "${dbs[@]}"; do
  user="$DB_USER"; pass="$DB_PASS"; extra=(--routines --triggers --events)
  if [[ "$db" == "@web" ]]; then
    db="$WEB_DB"
    pass="$(grep -E '^BB_API_DB_PASS=' "$API_ENV" 2>/dev/null | head -1 | cut -d= -f2- | tr -d '"' || true)"
    if [[ -z "$pass" ]]; then warn "no BB_API_DB_PASS in $API_ENV — skipping $db"; continue; fi
    user="$API_USER"
    # bb_api has no EVENT/TRIGGER/global routine rights; bb_web has none of those objects.
    extra=()
    if ! MYSQL_PWD="$pass" mysql -h"$DB_HOST" -P"$DB_PORT" -u"$user" -e "USE \`$db\`" 2>/dev/null; then
      warn "schema $db not reachable as $user — skipping"; continue
    fi
  fi
  out="$BACKUP_DIR/$ts-$db.sql.gz"
  log "dumping $db → $out"
  MYSQL_PWD="$pass" mysqldump -h"$DB_HOST" -P"$DB_PORT" -u"$user" \
    --single-transaction "${extra[@]}" --hex-blob --no-tablespaces "$db" | gzip -6 > "$out"
  if [[ "${PIPESTATUS[0]}" != "0" ]]; then rm -f "$out"; warn "mysqldump $db failed"; rc=1; continue; fi
  gzip -t "$out" || { warn "$out is corrupt"; rc=1; continue; }
  zcat "$out" | tail -n 1 | grep -q '^-- Dump completed' || { warn "$out has no 'Dump completed' trailer"; rc=1; continue; }
  # retention
  ls -1t "$BACKUP_DIR"/*-"$db".sql.gz 2>/dev/null | tail -n +"$((keep + 1))" | xargs -r rm -f
done
log "backups:"; ls -lh "$BACKUP_DIR" | tail -n +2 | sed 's/^/   /'

# Second copy on another physical disk (audit O1): BB_BACKUP_COPY_DIR, e.g. /mnt/c/BronzebeardBackups (the WSL disk is on
# E:, disk 1; C: is disk 0). Mirrors the dumps (same retention) and, if BB_BACKUP_COPY_EXTRA lists paths, those too
# (signing keys + secrets exist only on this PC). Each copied dump is re-checked with gzip -t.
if [[ -n "${BB_BACKUP_COPY_DIR:-}" ]]; then
  if mkdir -p "$BB_BACKUP_COPY_DIR/db" 2>/dev/null; then
    if rsync -rt --delete "$BACKUP_DIR"/ "$BB_BACKUP_COPY_DIR/db/"; then
      bad=0; for f in "$BB_BACKUP_COPY_DIR/db/$ts"-*.sql.gz; do [[ -e "$f" ]] && { gzip -t "$f" || bad=1; }; done
      (( bad == 0 )) && log "copied dumps → $BB_BACKUP_COPY_DIR/db" || { warn "copy check failed in $BB_BACKUP_COPY_DIR/db"; rc=1; }
    else warn "rsync to $BB_BACKUP_COPY_DIR failed"; rc=1; fi
    for extra_src in ${BB_BACKUP_COPY_EXTRA:-}; do
      [[ -e "$extra_src" ]] || { warn "BB_BACKUP_COPY_EXTRA: $extra_src missing"; continue; }
      mkdir -p "$BB_BACKUP_COPY_DIR/extra" && rsync -rt "$extra_src" "$BB_BACKUP_COPY_DIR/extra/" && log "copied $extra_src → $BB_BACKUP_COPY_DIR/extra"
    done
  else warn "BB_BACKUP_COPY_DIR $BB_BACKUP_COPY_DIR not writable"; rc=1; fi
fi
(( rc == 0 )) || die "one or more dumps failed (see above)"
log "backup $ts OK"
