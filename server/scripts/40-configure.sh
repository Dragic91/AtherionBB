#!/usr/bin/env bash
# Plan P6.1 — generate worldserver.conf, authserver.conf, dbimport.conf and modules/*.conf
# from the installed .dist files + server/conf/*.overrides.conf + bronzebeard.env.
# Idempotent: it always regenerates from .dist, so never hand-edit the generated files.
source "$(dirname "$0")/common.sh"

[[ -f "$ETC_DIR/worldserver.conf.dist" ]] || die "no $ETC_DIR/worldserver.conf.dist — run 20-build.sh"
mkdir -p "$LOGS_DIR" "$DATA_DIR"

db_info() { printf '"%s;%s;%s;%s;%s"' "$DB_HOST" "$DB_PORT" "$DB_USER" "$DB_PASS" "$1"; }

gen() {  # gen <dist> <out>
  cp "$1" "$2"; chmod 600 "$2"   # holds the DB password
}

# --- worldserver.conf -------------------------------------------------------------------
ws="$ETC_DIR/worldserver.conf"
gen "$ETC_DIR/worldserver.conf.dist" "$ws"
conf_apply_file "$ws" "$CONF_DIR/worldserver.overrides.conf"
conf_set "$ws" RealmID               "$REALM_ID"
conf_set "$ws" WorldServerPort       "$WORLD_PORT"
conf_set "$ws" LoginDatabaseInfo     "$(db_info "$DB_AUTH")"
conf_set "$ws" WorldDatabaseInfo     "$(db_info "$DB_WORLD")"
conf_set "$ws" CharacterDatabaseInfo "$(db_info "$DB_CHARS")"
conf_set "$ws" DataDir               "\"$DATA_DIR\""
conf_set "$ws" LogsDir               "\"$LOGS_DIR\""
conf_set "$ws" SourceDirectory       "\"$SRC_DIR\""      # needed for the CoA world package + updates
conf_set "$ws" PidFile               "\"$RUN_DIR/worldserver.pid\""
# Module keys in worldserver.conf are ignored by the server; refuse to generate a misleading file.
if grep -Eq '^[[:space:]]*(CoA|CoAChallenges|HighRisk|Ascension)\.' "$CONF_DIR/worldserver.overrides.conf"; then
  die "worldserver.overrides.conf contains module keys — move them to realm.conf or coa.overrides.conf"
fi

# --- authserver.conf --------------------------------------------------------------------
as="$ETC_DIR/authserver.conf"
gen "$ETC_DIR/authserver.conf.dist" "$as"
conf_apply_file "$as" "$CONF_DIR/authserver.overrides.conf"
conf_set "$as" RealmServerPort   "$AUTH_PORT"
conf_set "$as" LoginDatabaseInfo "$(db_info "$DB_AUTH")"
conf_set "$as" LogsDir           "\"$LOGS_DIR\""
conf_set "$as" SourceDirectory   "\"$SRC_DIR\""
conf_set "$as" PidFile           "\"$RUN_DIR/authserver.pid\""
[[ "${CARD_DESC_SPELL:-0}" =~ ^[0-9]+$ ]] || die "CARD_DESC_SPELL must be a number"
conf_set "$as" "RealmCards.Realm.$REALM_ID.DescriptionSpell" "${CARD_DESC_SPELL:-0}"

# --- dbimport.conf ----------------------------------------------------------------------
di="$ETC_DIR/dbimport.conf"
if [[ -f "$ETC_DIR/dbimport.conf.dist" ]]; then
  gen "$ETC_DIR/dbimport.conf.dist" "$di"
  conf_set "$di" LoginDatabaseInfo     "$(db_info "$DB_AUTH")"
  conf_set "$di" WorldDatabaseInfo     "$(db_info "$DB_WORLD")"
  conf_set "$di" CharacterDatabaseInfo "$(db_info "$DB_CHARS")"
  conf_set "$di" SourceDirectory       "\"$SRC_DIR\""
  conf_set "$di" LogsDir               "\"$LOGS_DIR\""
  conf_set "$di" Updates.EnableDatabases 7
  conf_set "$di" Updates.AutoSetup     1
else
  warn "dbimport.conf.dist not installed (TOOLS_BUILD must be all or db-only)"
fi

# --- module configs: every *.conf.dist → *.conf (defaults), then coa overrides -------------
shopt -s nullglob
for dist in "$ETC_DIR"/modules/*.conf.dist; do
  out="${dist%.dist}"
  [[ -f "$out" ]] && cp "$out" "$out.prev"   # keep the previous generation for diffing
  cp "$dist" "$out"
done
[[ -f "$ETC_DIR/modules/coa.conf" ]] || die "no modules/coa.conf generated"
conf_apply_file "$ETC_DIR/modules/coa.conf" "$CONF_DIR/coa.overrides.conf"
# Per-module override files: conf/modules/<name>.overrides.conf → etc/modules/<name>.conf
for ov in "$CONF_DIR"/modules/*.overrides.conf; do
  target="$ETC_DIR/modules/$(basename "${ov%.overrides.conf}").conf"
  [[ -f "$target" ]] || die "$ov targets $target, which does not exist"
  conf_apply_file "$target" "$ov"
done
# Manastorm (N/A on Bronzebeard, D-020) reads Manastorm.NativeDBCPath with default <DataDir>/dbc/Manastorm.dbc; pin
# the same value so the start log has no "Missing property" notice (P7.3). Removed with the module under D-009.
[[ -f "$ETC_DIR/modules/manastorm-endless.conf" ]] && \
  conf_set "$ETC_DIR/modules/manastorm-endless.conf" Manastorm.NativeDBCPath "\"$DATA_DIR/dbc/Manastorm.dbc\""
# mod-ale (Azzar Faire Lua scripts): the live server runs the scripts 20-build.sh installed with the build.
[[ -f "$ETC_DIR/modules/mod_ale.conf" ]] && \
  conf_set "$ETC_DIR/modules/mod_ale.conf" ALE.ScriptPath "\"$INSTALL_DIR/lua_scripts\""
# realm.conf keys must NOT also be set in a file (the env var wins anyway, but keep one source).
while IFS=$'\t' read -r key _; do
  grep -Rqs "^[[:space:]]*${key//./\\.}[[:space:]]*=" "$CONF_DIR/coa.overrides.conf" "$CONF_DIR"/modules/ 2>/dev/null \
    && die "$key is in realm.conf and in an overrides file — keep it in exactly one place (realm.conf)"
done < <(read_kv_file "$CONF_DIR/realm.conf")

# --- verify_all.py settings inside the CoA checkout (gitignored there) ---------------------------
# The gameplay runner stages its own module configs into <worldserver_config dir>/modules and refuses a directory
# that already holds *.conf (verify_all.py module_staging_problems). So it gets its own copy of worldserver.conf in
# $RUN_DIR/verify-etc (empty modules/), while modules_config_dir points at our generated module configs.
# Test-only module configs: the live ones + deterministic pins (conf/verify-pins/<module>.overrides.conf), so
# scenarios do not depend on the date (e.g. the Hero's Call Board zone rotation). The live server is unaffected.
VERIFY_MODULES_DIR="$RUN_DIR/verify-modules"
rm -rf "$VERIFY_MODULES_DIR"; mkdir -p "$VERIFY_MODULES_DIR"
cp "$ETC_DIR"/modules/*.conf "$VERIFY_MODULES_DIR"/
for ov in "$CONF_DIR"/verify-pins/*.overrides.conf; do
  target="$VERIFY_MODULES_DIR/$(basename "${ov%.overrides.conf}").conf"
  [[ -f "$target" ]] || die "$ov targets $target, which does not exist"
  conf_apply_file "$target" "$ov"
done
# The gameplay runner tests the checkout's own Lua scripts.
[[ -f "$VERIFY_MODULES_DIR/mod_ale.conf" ]] && \
  conf_set "$VERIFY_MODULES_DIR/mod_ale.conf" ALE.ScriptPath "\"$SRC_DIR/data/lua_scripts\""
mkdir -p "$VERIFY_ETC_DIR/modules"
rm -f "$VERIFY_ETC_DIR"/modules/*.conf
cp "$ws" "$VERIFY_ETC_DIR/worldserver.conf"; chmod 600 "$VERIFY_ETC_DIR/worldserver.conf"
# verify_all harness stage: isolated-MySQL tests need a mysqld + mysql pair (mysql_server_bin). Ubuntu 24.04 ships the
# 8.0 client, which rejects the --no-login-paths flag the tests pass (8.2+), so the wrapper drops it (P10 batch 10).
VERIFY_MYSQL_BIN="$RUN_DIR/mysql-server-bin"
mkdir -p "$VERIFY_MYSQL_BIN"
ln -sfn "$(command -v mysqld || echo /usr/sbin/mysqld)" "$VERIFY_MYSQL_BIN/mysqld"
cat > "$VERIFY_MYSQL_BIN/mysql" <<'WRAP'
#!/bin/bash
# Drops --no-login-paths (MySQL 8.2+ client flag) for the 8.0 client; everything else goes to /usr/bin/mysql.
args=()
for value in "$@"; do [[ $value == --no-login-paths ]] || args+=("$value"); done
exec /usr/bin/mysql "${args[@]}"
WRAP
chmod 755 "$VERIFY_MYSQL_BIN/mysql"
if [[ -d "$SRC_DIR/conf" ]]; then
  sed -e "s#@ETC_DIR@#$ETC_DIR#g" -e "s#@VERIFY_MYSQL_BIN@#$VERIFY_MYSQL_BIN#g" -e "s#@DATA_DIR@#$DATA_DIR#g" -e "s#@VERIFY_BUILD_DIR@#$VERIFY_BUILD_DIR#g" -e "s#@VERIFY_ETC_DIR@#$VERIFY_ETC_DIR#g" -e "s#@VERIFY_MODULES_DIR@#$VERIFY_MODULES_DIR#g" \
    "$CONF_DIR/verify-all.json.template" > "$SRC_DIR/conf/verify-all.json"
fi

log "configs generated in $ETC_DIR (worldserver, authserver, dbimport, $(ls "$ETC_DIR"/modules/*.conf | wc -l) module configs)"
log "per-realm env overrides that 60-start.sh will export:"
realm_env_pairs | sed 's/^/   /'
