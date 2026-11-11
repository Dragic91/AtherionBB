#!/usr/bin/env bash
# Consistent mysqldump of the realm databases → server/run/backups/<timestamp>-<db>.sql.gz
#   ./80-backup.sh            auth + characters   (the irreplaceable data; daily)
#   ./80-backup.sh all        auth + characters + world
#   ./80-backup.sh world|auth|characters
# Keeps the newest BB_BACKUP_KEEP (default 14) dumps per database.
source "$(dirname "$0")/common.sh"
need mysqldump

case "${1:-default}" in
  default)    dbs=("$DB_AUTH" "$DB_CHARS") ;;
  all)        dbs=("$DB_AUTH" "$DB_CHARS" "$DB_WORLD") ;;
  auth)       dbs=("$DB_AUTH") ;;
  characters) dbs=("$DB_CHARS") ;;
  world)      dbs=("$DB_WORLD") ;;
  *) die "usage: $0 [all|auth|characters|world]" ;;
esac

mkdir -p "$BACKUP_DIR"; chmod 700 "$BACKUP_DIR"
ts="$(date +%Y%m%d-%H%M%S)"; keep="${BB_BACKUP_KEEP:-14}"
for db in "${dbs[@]}"; do
  out="$BACKUP_DIR/$ts-$db.sql.gz"
  log "dumping $db → $out"
  MYSQL_PWD="$DB_PASS" mysqldump -h"$DB_HOST" -P"$DB_PORT" -u"$DB_USER" \
    --single-transaction --routines --triggers --events --hex-blob --no-tablespaces "$db" | gzip -6 > "$out"
  [[ "${PIPESTATUS[0]}" == "0" ]] || { rm -f "$out"; die "mysqldump $db failed"; }
  gzip -t "$out" || die "$out is corrupt"
  # retention
  ls -1t "$BACKUP_DIR"/*-"$db".sql.gz 2>/dev/null | tail -n +"$((keep + 1))" | xargs -r rm -f
done
log "backups:"; ls -lh "$BACKUP_DIR" | tail -n +2 | sed 's/^/   /'
cat <<EOF
Restore one (worldserver stopped first):
  gunzip -c <file>.sql.gz | MYSQL_PWD=… mysql -h$DB_HOST -P$DB_PORT -u$DB_USER <db>
EOF
