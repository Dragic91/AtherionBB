#!/usr/bin/env bash
# Server verification for the CURRENT run. Ends with "VERIFY: PASSED" or "VERIFY: FAILED (n)".
# Proves loading/config only. In-game acceptance is separate (docs/feature-inventory.md).
source "$(dirname "$0")/common.sh"

fails=0; warns=0
pass() { printf '  %sPASS%s  %s\n' "$c_grn" "$c_off" "$*"; }
fail() { printf '  %sFAIL%s  %s\n' "$c_red" "$c_off" "$*"; fails=$((fails + 1)); }
note() { printf '  %sWARN%s  %s\n' "$c_yel" "$c_off" "$*"; warns=$((warns + 1)); }
check() { local msg="$1"; shift; if "$@" >/dev/null 2>&1; then pass "$msg"; else fail "$msg"; fi; }

wlog="$LOGS_DIR/world.out"
# After a log rotation (63-logrotate.sh, copytruncate) the boot lines of this run sit in world.out.1: check both.
if [[ -f "$wlog" && -f "$wlog.1" ]] && ! grep -q "World Initialized In" "$wlog" && grep -q "World Initialized In" "$wlog.1"; then
  wcat="$(mktemp)"; trap 'rm -f "$wcat"' EXIT
  cat "$wlog.1" "$wlog" > "$wcat"; echo "(world.out was rotated: checking world.out.1 + world.out)"; wlog="$wcat"
fi
listening() { ss -ltn 2>/dev/null | awk '{print $4}' | grep -Eq "[:.]$1\$"; }
q() { bb_mysql -e "$1" "${2:-$DB_AUTH}" 2>/dev/null || true; }

echo "== processes & ports"
check "authserver running"                running authserver
check "worldserver running"               running worldserver
check "authserver listening on $AUTH_PORT"  listening "$AUTH_PORT"
check "worldserver listening on $WORLD_PORT" listening "$WORLD_PORT"

echo "== worldserver log ($wlog)"
if [[ -f "$wlog" ]]; then
  check "World Initialized" grep -q "World Initialized In" "$wlog"
  while IFS=$'\t' read -r key _; do
    var="$(key_to_env "$key")"
    check "env override $key ← $var" grep -qF "Found config value '$key' from environment variable '$var'" "$wlog"
  done < <(read_kv_file "$CONF_DIR/realm.conf")
  if grep -q "Warcraft Reborn class spells are unavailable" "$wlog"; then
    fail "Warcraft Reborn class spells did not load (DataDir/dbc is not the Ascension DBC set)"
  else
    pass "no 'Warcraft Reborn class spells are unavailable' error"
  fi
  if grep -aq "FATAL ERROR" "$wlog"; then fail "FATAL ERROR lines present"; else pass "no FATAL ERROR lines"; fi
  allowed="$(sed -e 's/#.*//' -e 's/[[:space:]]//g' "$CONF_DIR/allowed-missing-properties.txt" 2>/dev/null | grep . || true)"
  missing="$(grep -aoE 'Missing property [^ ]+' "$wlog" | awk '{print $3}' | sort -u | grep -vxF -f <(printf '%s\n' $allowed) || true)"
  if [[ -n "$missing" ]]; then fail "missing config properties: $(echo $missing)"; else pass "no unexpected missing config properties"; fi
  errs="$(grep -c -E '\bERROR\b|\[ERROR\]' "$wlog" || true)"
  (( errs == 0 )) && pass "0 ERROR lines" || note "$errs ERROR lines — compare with the last known-good run (world.out.prev)"
else
  fail "no world.out — was the worldserver started with 60-start.sh?"
fi

echo "== configuration"
check "modules/coa.conf: CoA.Enable = 1"   grep -Eq '^CoA\.Enable *= *1' "$ETC_DIR/modules/coa.conf"
check 'modules/coa.conf: CoA.ClassModel = "wcr" (D-019)' grep -Eq '^CoA\.ClassModel *= *"wcr"$' "$ETC_DIR/modules/coa.conf"
if [[ -n "$(env | grep -E '^AC_CO_A_CLASS_MODEL=' | grep -v '=wcr$' || true)" ]]; then
  fail "AC_CO_A_CLASS_MODEL is set to something other than wcr in this shell"
fi
check "worldserver.conf: RealmID = $REALM_ID" grep -Eq "^RealmID *= *$REALM_ID\$" "$ETC_DIR/worldserver.conf"
check "worldserver.conf: SourceDirectory set" grep -Eq '^SourceDirectory *= *"/' "$ETC_DIR/worldserver.conf"
check "worldserver.conf: Logger.coa enabled"  grep -Eq '^Logger\.coa *= *4' "$ETC_DIR/worldserver.conf"
if grep -Eq '^[[:space:]]*CoA\.' "$ETC_DIR/worldserver.conf"; then fail "CoA.* keys in worldserver.conf (ignored there)"; else pass "no CoA.* keys in worldserver.conf"; fi
check "DataDir/dbc/Spell.dbc present"       test -f "$DATA_DIR/dbc/Spell.dbc"
for d in maps vmaps mmaps; do check "DataDir/$d populated" test -n "$(ls -A "$DATA_DIR/$d" 2>/dev/null)"; done

echo "== databases"
check "MySQL reachable as $DB_USER" bb_mysql -e "SELECT 1"
wt="$(q "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='$DB_WORLD'")"
[[ "${wt:-0}" -gt 100 ]] && pass "world DB has $wt tables" || fail "world DB has ${wt:-0} tables (import incomplete?)"
row="$(q "SELECT CONCAT_WS('|', name, port, gamebuild, flag) FROM realmlist WHERE id=$REALM_ID")"
IFS='|' read -r r_name r_port r_build r_flag <<<"$row"
[[ "$r_name" == "$REALM_NAME" ]] && pass "realmlist[$REALM_ID] name = '$REALM_NAME'" || fail "realmlist[$REALM_ID] name = '${r_name:-<none>}'"
[[ "$r_port" == "$WORLD_PORT" ]] && pass "realmlist port = $WORLD_PORT" || fail "realmlist port = '${r_port:-<none>}'"
[[ "$r_build" == "12340" ]] && pass "realmlist gamebuild = 12340" || fail "realmlist gamebuild = '${r_build:-<none>}' (black screen at realm select)"
if [[ -n "$r_flag" ]] && (( (r_flag & 2) == 0 )); then pass "realm is online (flag $r_flag)"
else note "realm flag ${r_flag:-?} has OFFLINE bit — normal for up to UpdateUptimeInterval (1 min) after an authserver start"; fi
bang="$(q "SELECT COUNT(*) FROM realmlist WHERE name LIKE '%!%'")"
[[ "${bang:-0}" == "0" ]] && pass "no hand-made card rows in realmlist" || fail "$bang realmlist row(s) contain '!' (old card rows — re-run 55-realmlist.sh)"

echo "== realm card (authserver.conf)"
acf="$ETC_DIR/authserver.conf"
check "RealmCards.Enable = 1"      grep -Eq '^RealmCards\.Enable *= *1$' "$acf"
check "RealmCards.Expansion = 0"   grep -Eq '^RealmCards\.Expansion *= *0$' "$acf"
check "RealmCards.GameMode = 12"   grep -Eq '^RealmCards\.GameMode *= *12$' "$acf"
check "RealmCards.Image = Atherion" grep -Eq '^RealmCards\.Image *= *"Atherion"$' "$acf"   # needs client patch-ZYBB >= 0.4.0
check "RealmCards.Realm.$REALM_ID.DescriptionSpell = ${CARD_DESC_SPELL:-0}" \
  grep -Eq "^RealmCards\.Realm\.$REALM_ID\.DescriptionSpell *= *${CARD_DESC_SPELL:-0}\$" "$acf"

echo
if (( fails == 0 )); then printf '%sVERIFY: PASSED%s (%d warnings)\n' "$c_grn" "$c_off" "$warns"; exit 0
else printf '%sVERIFY: FAILED (%d)%s (%d warnings)\n' "$c_red" "$fails" "$c_off" "$warns"; exit 1; fi
