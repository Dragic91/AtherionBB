#!/usr/bin/env bash
# P19.G1/G3 read-only export (SELECT only) of the tables the G1/G3 generator and parity.py read.
# Usage: DBN=<schema> p19_g13_export.sh <outdir>   (DBN = a verify world-cache schema, never the live bb_world for writes)
source /mnt/e/Bronzebeard/repo/server/scripts/common.sh
set +e
OUT="${1:?usage: p19_g13_export.sh <outdir>}"
DBN="${DBN:?set DBN}"
mkdir -p "$OUT"
exp() {  # table [where] [cols]
  local t="$1" w="${2:-}" only="${3:-}"
  local cols
  cols=$(bb_mysql information_schema -e "SELECT COLUMN_NAME, DATA_TYPE FROM COLUMNS WHERE TABLE_SCHEMA='$DBN' AND TABLE_NAME='$t' ORDER BY ORDINAL_POSITION")
  if [ -z "$cols" ]; then echo "$t MISSING"; return; fi
  local sel="" hdr=""
  while IFS=$'\t' read -r c ty; do
    if [ -n "$only" ] && [[ ",$only," != *",$c,"* ]]; then continue; fi
    case "$ty" in
      char|varchar|text|tinytext|mediumtext|longtext) e="REPLACE(REPLACE(REPLACE(IFNULL(\`$c\`,''),'\t',' '),'\n','\n'),'\r','')";;
      *) e="IFNULL(\`$c\`,'')";;
    esac
    sel+="${sel:+,}$e"; hdr+="${hdr:+$'\t'}$c"
  done <<< "$cols"
  { echo "$hdr"; bb_mysql "$DBN" -e "SELECT $sel FROM \`$t\` $w"; } > "$OUT/$t.tsv"
  echo "$t $(($(wc -l < "$OUT/$t.tsv")-1))"
}
for t in quest_template quest_template_addon creature_queststarter creature_questender gameobject_queststarter gameobject_questender \
         creature_template creature_template_model creature gameobject_template gameobject item_template npc_text gossip_menu page_text \
         gameobject_loot_template reference_loot_template creature_loot_template game_event_creature broadcast_text smart_scripts \
         gameobject_template_addon gameobject_questitem gameobject_addon event_scripts game_event_gameobject pool_gameobject \
         spell_dbc gameobject_template_locale conditions spell_script_names; do
  exp "$t"
done
