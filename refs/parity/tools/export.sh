#!/usr/bin/env bash
# P19 read-only export of bb_world tables (SELECT only). Output: TSV with header, tabs/newlines in text replaced.
source /mnt/e/Bronzebeard/repo/server/scripts/common.sh
set +e
OUT="${1:?usage: export.sh <outdir>}"
mkdir -p "$OUT"
exp() {  # table [where]
  local t="$1" w="${2:-}"
  local cols
  cols=$(bb_mysql information_schema -e "SELECT COLUMN_NAME, DATA_TYPE FROM COLUMNS WHERE TABLE_SCHEMA='bb_world' AND TABLE_NAME='$t' ORDER BY ORDINAL_POSITION")
  if [ -z "$cols" ]; then echo "$t MISSING"; return; fi
  local sel="" hdr=""
  while IFS=$'\t' read -r c ty; do
    case "$ty" in
      char|varchar|text|tinytext|mediumtext|longtext) e="REPLACE(REPLACE(REPLACE(IFNULL(\`$c\`,''),'\t',' '),'\n','\\n'),'\r','')";;
      *) e="IFNULL(\`$c\`,'')";;
    esac
    sel+="${sel:+,}$e"; hdr+="${hdr:+$'\t'}$c"
  done <<< "$cols"
  { echo "$hdr"; bb_mysql bb_world -e "SELECT $sel FROM \`$t\` $w"; } > "$OUT/$t.tsv"
  echo "$t $(($(wc -l < "$OUT/$t.tsv")-1))"
}
for t in quest_template quest_template_addon creature_queststarter creature_questender gameobject_queststarter gameobject_questender \
         creature_template creature_template_model creature gameobject_template gameobject item_template npc_text gossip_menu page_text \
         gameobject_loot_template reference_loot_template creature_loot_template game_event_creature broadcast_text smart_scripts; do
  exp "$t"
done
