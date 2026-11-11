#!/usr/bin/env bash
# Plan P6.2 — create the MySQL user + empty schemas, then populate them with dbimport.
#   ./50-databases.sh             create user/schemas (idempotent), then import if the schemas are empty
#   ./50-databases.sh --import    run dbimport again (applies pending updates)
#   ./50-databases.sh --recreate-world   DROP and recreate bb_world (failed import) — asks first
# Needs: 20-build.sh (dbimport) and 40-configure.sh (dbimport.conf). Root access through `sudo mysql`.
source "$(dirname "$0")/common.sh"
need mysql

root_sql() { sudo mysql --batch "$@"; }

if [[ "${1:-}" == "--recreate-world" ]]; then
  read -r -p "DROP database $DB_WORLD and recreate it empty? type yes: " ok
  [[ "$ok" == "yes" ]] || die "aborted"
  "$SCRIPTS_DIR/80-backup.sh" world || warn "backup failed (empty schema?) — continuing"
  root_sql -e "DROP DATABASE IF EXISTS \`$DB_WORLD\`;"
fi

log "creating user '$DB_USER' and schemas (idempotent)"
root_sql <<SQL
CREATE USER IF NOT EXISTS '$DB_USER'@'localhost' IDENTIFIED BY '$DB_PASS';
CREATE USER IF NOT EXISTS '$DB_USER'@'127.0.0.1' IDENTIFIED BY '$DB_PASS';
ALTER USER '$DB_USER'@'localhost' IDENTIFIED BY '$DB_PASS';
ALTER USER '$DB_USER'@'127.0.0.1' IDENTIFIED BY '$DB_PASS';
CREATE DATABASE IF NOT EXISTS \`$DB_AUTH\`  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS \`$DB_WORLD\` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE DATABASE IF NOT EXISTS \`$DB_CHARS\` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
GRANT ALL PRIVILEGES ON \`$DB_AUTH\`.*  TO '$DB_USER'@'localhost', '$DB_USER'@'127.0.0.1';
GRANT ALL PRIVILEGES ON \`$DB_WORLD\`.* TO '$DB_USER'@'localhost', '$DB_USER'@'127.0.0.1';
GRANT ALL PRIVILEGES ON \`$DB_CHARS\`.* TO '$DB_USER'@'localhost', '$DB_USER'@'127.0.0.1';
-- verify_all.py gameplay stage creates/drops coa_test_<run>_<role> schemas (apps/coa-gameplay-test/run.py:1560).
GRANT ALL PRIVILEGES ON \`coa\\_test\\_%\`.* TO '$DB_USER'@'localhost', '$DB_USER'@'127.0.0.1';
FLUSH PRIVILEGES;
SQL

bb_mysql -e "SELECT 1" >/dev/null || die "cannot log in as $DB_USER@$DB_HOST:$DB_PORT"

tables() { bb_mysql -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='$1'"; }
if [[ "${1:-}" == "--import" || "$(tables "$DB_WORLD")" == "0" || "$(tables "$DB_AUTH")" == "0" || "$(tables "$DB_CHARS")" == "0" ]]; then
  [[ -f "$ETC_DIR/dbimport.conf" ]] || die "no $ETC_DIR/dbimport.conf — run 40-configure.sh first"
  log "dbimport: populating/updating auth, characters, world (an empty world imports the CoA package: 5+ min)"
  mkdir -p "$LOGS_DIR"
  ( cd "$BIN_DIR" && ./dbimport -c "$ETC_DIR/dbimport.conf" ) 2>&1 | tee "$LOGS_DIR/dbimport.out"
  [[ "${PIPESTATUS[0]}" == "0" ]] || die "dbimport failed — read $LOGS_DIR/dbimport.out. A failed world import leaves a partial schema: ./50-databases.sh --recreate-world"
fi

for s in "$DB_AUTH" "$DB_WORLD" "$DB_CHARS"; do printf '   %-16s %s tables\n' "$s" "$(tables "$s")"; done

log "realmlist rows + realm card"
"$SCRIPTS_DIR/55-realmlist.sh"
