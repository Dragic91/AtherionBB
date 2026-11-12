#!/usr/bin/env bash
# SELECT-only export of a world DB's tables to TSV. usage: export_db.sh <db> <outdir> [tables...]
source /mnt/e/Bronzebeard/repo/server/scripts/common.sh
set +e
DB="$1"; OUT="$2"; shift 2
mkdir -p "$OUT"
exp() {
  local t="$1" cols sel="" hdr=""
  cols=$(bb_mysql information_schema -e "SELECT COLUMN_NAME, DATA_TYPE FROM COLUMNS WHERE TABLE_SCHEMA='$DB' AND TABLE_NAME='$t' ORDER BY ORDINAL_POSITION")
  if [ -z "$cols" ]; then echo "$t MISSING"; return; fi
  while IFS=$'\t' read -r c ty; do
    case "$ty" in
      char|varchar|text|tinytext|mediumtext|longtext) e="REPLACE(REPLACE(REPLACE(IFNULL(\`$c\`,''),'\t',' '),'\n','\\n'),'\r','')";;
      *) e="IFNULL(\`$c\`,'')";;
    esac
    sel+="${sel:+,}$e"; hdr+="${hdr:+$'\t'}$c"
  done <<< "$cols"
  { echo "$hdr"; bb_mysql "$DB" -e "SELECT $sel FROM \`$t\`"; } > "$OUT/$t.tsv"
  echo "$t $(($(wc -l < "$OUT/$t.tsv")-1))"
}
TABLES="$*"
[ -z "$TABLES" ] && TABLES="item_template quest_template quest_template_addon creature_template creature gameobject_template gameobject creature_loot_template gameobject_loot_template reference_loot_template item_loot_template npc_vendor game_event_creature game_event_gameobject spell_dbc trainer trainer_spell creature_default_trainer item_set_names creature_queststarter gameobject_queststarter pickpocketing_loot_template skinning_loot_template disenchant_loot_template prospecting_loot_template milling_loot_template fishing_loot_template mail_loot_template spell_loot_template"
for t in $TABLES; do exp "$t"; done
