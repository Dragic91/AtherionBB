#!/usr/bin/env bash
# Plan P14.1 — restore drill: prove the newest dumps restore, WITHOUT touching the live schemas.
#   ./82-restore-drill.sh [--keep]
# For auth, characters, world (and web if a dump exists): restore the newest $BACKUP_DIR/*-<db>.sql.gz into a scratch
# schema bb_restore_<role>, then compare against the live schema: table list, exact row counts (COUNT(*) per table)
# and CHECKSUM TABLE for the key tables. The scratch schemas are dropped at the end (--keep leaves them for inspection).
# Live schemas are only READ. Rows written to the live DB after the dump (e.g. auth.uptime every minute) show up as
# "changed since dump" and are listed; a table missing from the restore or a key-table checksum mismatch on a table that
# did not change is a FAIL. Uses `sudo mysql` (root) because bb_web belongs to the bb-api user.
# Ends with "RESTORE DRILL: PASSED" or "RESTORE DRILL: FAILED (n)".
source "$(dirname "$0")/common.sh"
need mysql
export LC_ALL=C   # sort/join/comm must agree on the order

keep=0; [[ "${1:-}" == "--keep" ]] && keep=1
WEB_DB="${BB_API_DB_WEB:-bb_web}"
root() { sudo mysql --batch --skip-column-names "$@"; }
SCRATCH_PREFIX="bb_restore_"
# Tables the running servers write continuously; a difference there is expected, not a restore defect.
VOLATILE="uptime realmlist account logs logs_ip_actions characters character_stats character_aura character_spell_cooldown creature_respawn gameobject_respawn worldstates world_state instance character_instance account_data character_account_data status_sample session audit_log captcha_used"

declare -A KEY_TABLES=(
  [auth]="account account_access realmcharacters realmlist"
  [characters]="characters character_inventory item_instance character_spell character_queststatus guild"
  [world]="creature_template item_template quest_template creature gameobject smart_scripts"
  [web]="account_profile registration feed_token"
)
declare -A LIVE=([auth]="$DB_AUTH" [characters]="$DB_CHARS" [world]="$DB_WORLD" [web]="$WEB_DB")

fails=0; changed_total=0
fail() { echo "  FAIL  $*"; fails=$((fails + 1)); }
pass() { echo "  PASS  $*"; }

drop_scratch() {
  local s="$1"
  [[ "$s" == "$SCRATCH_PREFIX"* ]] || die "refusing to drop $s (not a $SCRATCH_PREFIX* scratch schema)"
  root -e "DROP DATABASE IF EXISTS \`$s\`"
}

tables_of() { root -e "SELECT table_name FROM information_schema.tables WHERE table_schema='$1' AND table_type='BASE TABLE' ORDER BY 1"; }
count_rows() {  # count_rows <schema> → "table<TAB>rows" (exact)
  local s="$1" t sql=""
  for t in $(tables_of "$s"); do sql+="SELECT '$t', COUNT(*) FROM \`$s\`.\`$t\` UNION ALL "; done
  [[ -n "$sql" ]] && root -e "${sql% UNION ALL }" | sort
}
checksum() { root -e "CHECKSUM TABLE \`$1\`.\`$2\`" | awk '{print $2}'; }
# Content hash, independent of the physical row layout: rows:XOR of MD5(QUOTE(col1)|QUOTE(col2)|…) over all rows,
# columns in the LIVE table's order. CHECKSUM TABLE alone differed for 4 bb_world tables with equal row counts in the
# 2026-11-12 drill (it hashes the physical record; UNVERIFIED which layout detail differs), so the content hash decides.
# Columns the running services rewrite on every use (bb-api feed authorize, authserver login) are left
# out of that table's hash; every other column is still compared.
declare -A SKIP_COLS=([feed_token]="last_seen_at" [session]="last_seen_at"
  [account]="last_ip last_attempt_ip failed_logins online last_login totaltime os locale")   # set at every login
rowhash() {  # rowhash <schema> <table> <column-source schema>
  local cols skip="''" c
  for c in ${SKIP_COLS[$2]:-}; do skip+=",'$c'"; done
  cols="$(root -e "SET SESSION group_concat_max_len = 1048576; SELECT GROUP_CONCAT(CONCAT('QUOTE(\`', column_name, '\`)') ORDER BY ordinal_position SEPARATOR ',') FROM information_schema.columns WHERE table_schema='$3' AND table_name='$2' AND column_name NOT IN ($skip)")"
  root -e "SELECT CONCAT(COUNT(*), ':', LPAD(HEX(BIT_XOR(CAST(CONV(LEFT(MD5(CONCAT_WS('|', $cols)), 16), 16, 10) AS UNSIGNED))), 16, '0')) FROM \`$1\`.\`$2\`"
}

echo "== restore drill $(date '+%F %T %Z') — backups in $BACKUP_DIR"
for role in auth characters world web; do
  live="${LIVE[$role]}"; scratch="$SCRATCH_PREFIX$role"
  dump="$(ls -1t "$BACKUP_DIR"/*-"$live".sql.gz 2>/dev/null | head -1 || true)"
  echo
  echo "== $role: live $live ← $(basename "${dump:-<none>}")"
  if [[ -z "$dump" ]]; then
    if [[ "$role" == "web" ]]; then echo "  SKIP  no $live dump (no API on this install)"; continue; fi
    fail "no dump for $live"; continue
  fi
  gzip -t "$dump" || { fail "$dump is corrupt"; continue; }
  drop_scratch "$scratch"
  root -e "CREATE DATABASE \`$scratch\` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
  t0=$SECONDS
  if ! zcat "$dump" | sudo mysql "$scratch"; then fail "restore of $dump into $scratch failed"; continue; fi
  pass "restored into $scratch in $((SECONDS - t0)) s ($(du -h "$dump" | cut -f1) gz)"

  lt="$(tables_of "$live")"; rt="$(tables_of "$scratch")"
  missing="$(comm -23 <(echo "$lt") <(echo "$rt") | grep . || true)"
  extra="$(comm -13 <(echo "$lt") <(echo "$rt") | grep . || true)"
  [[ -z "$missing" ]] && pass "tables: $(echo "$rt" | grep -c .) restored = $(echo "$lt" | grep -c .) live" \
                      || fail "tables missing from the restore: $(echo $missing)"
  [[ -z "$extra" ]] || echo "  NOTE  tables in the dump but no longer live: $(echo $extra)"

  lc="$(count_rows "$live")"; rc_="$(count_rows "$scratch")"
  total_l="$(awk -F'\t' '{s+=$2} END{print s+0}' <<<"$lc")"; total_r="$(awk -F'\t' '{s+=$2} END{print s+0}' <<<"$rc_")"
  diffs="$(join -t $'\t' -a1 -e MISSING -o 0,1.2,2.2 <(echo "$lc") <(echo "$rc_") | awk -F'\t' '$2!=$3')"
  same=$(( $(echo "$lc" | grep -c .) - $(echo "$diffs" | grep -c . || true) ))
  echo "  rows: live $total_l, restored $total_r; $same tables with identical row counts"
  unexpected=0
  while IFS=$'\t' read -r t l r; do
    [[ -z "$t" ]] && continue
    if [[ " $VOLATILE " == *" $t "* ]]; then echo "  NOTE  $t: live $l, restored $r (written by the running server since the dump)"
      changed_total=$((changed_total + 1))
    else fail "$t: live $l rows, restored $r"; unexpected=$((unexpected + 1)); fi
  done <<<"$diffs"
  (( unexpected == 0 )) && pass "row counts: every non-volatile table identical"

  for t in ${KEY_TABLES[$role]}; do
    grep -qx "$t" <<<"$rt" || { echo "  SKIP  checksum $t (no such table)"; continue; }
    a="$(checksum "$live" "$t")"; b="$(checksum "$scratch" "$t")"
    ha="$(rowhash "$live" "$t" "$live")"; hb="$(rowhash "$scratch" "$t" "$live")"
    [[ -n "${SKIP_COLS[$t]:-}" ]] && echo "  NOTE  $t: content hash leaves out ${SKIP_COLS[$t]} (rewritten on every use)"
    if [[ "$a" == "$b" && "$ha" == "$hb" ]]; then pass "$t: CHECKSUM TABLE $b, content hash $hb — identical"
    elif [[ "$ha" == "$hb" ]]; then pass "$t: content hash $hb identical (CHECKSUM TABLE live $a ≠ restored $b: physical row format only)"
    elif [[ " $VOLATILE " == *" $t "* ]]; then echo "  NOTE  $t: content live $ha ≠ restored $hb (volatile table, written since the dump)"
    else fail "$t: content live $ha ≠ restored $hb (CHECKSUM TABLE $a / $b)"; fi
  done

  if (( keep )); then echo "  KEEP  $scratch left for inspection (drop it: sudo mysql -e 'DROP DATABASE $scratch')"
  else drop_scratch "$scratch"; pass "dropped $scratch"; fi
done

echo
echo "== scratch schemas left: $(root -e "SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name LIKE 'bb\\_restore\\_%'")"
if (( fails == 0 )); then echo "RESTORE DRILL: PASSED ($changed_total volatile difference(s) explained above)"; exit 0
else echo "RESTORE DRILL: FAILED ($fails)"; exit 1; fi
