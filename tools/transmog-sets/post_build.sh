#!/bin/bash
# post_build.sh - after run_build.sh: new files into out-full\stage, tables, the new set rule, checks, the new archive's stage.
# Git Bash, resumable (markers in $L/post.status). Never writes the per-archive stage dirs (stage_patch-ZYBT..ZYCA) or an MPQ.
#   sync     stage_tools sync (new Eclipse build files -> stage)
#   shift    helm fit passes 1/2/3 on the new helm files (work tools apply_helm_shift.py: skips files already moved)
#   bounds   stage_tools bounds (new models)
#   tables   bb_export (BB_DBC_ONLY) -> export_collections_stage -> rebuild_itemsets.py (wardrobe rows, hidden broken looks)
#   links    stage_tools links (piece / buckle textures, other-sex textures)
#   fill     stage_tools fill (stand-ins for bodies retail's piece has none for)
#   sets     rebuild_sets.py --write (the retail-full rule) + inventory.py --tag final (per-set, per-piece, per-body check)
#   collect  stage_tools collect -> work\transmog\out-wardrobe\stage_patch-ZYCB (hard links)
set -uo pipefail
H=$(cd "$(dirname "$0")" && pwd)
T=/e/Bronzebeard/work/transmog
O=/d/atherion-work/wardrobe-sets
L=$O/logs; S=$L/post.status
mkdir -p $L; touch $S
step() { grep -qx "$1" $S; }
mark() { echo "$1" >> $S; echo "$(date +%H:%M:%S) DONE $1" >> $L/post.log; }
fail() { echo "$(date +%H:%M:%S) FAIL $1" >> $L/post.log; echo "FAIL $1"; exit 1; }
echo "$(date +%H:%M:%S) start" >> $L/post.log
step sync || { python -I $H/stage_tools.py sync >> $L/post.log 2>&1 || fail sync; mark sync; }
step shift || { cd $T; for p in "" --fit2 --fit3; do python -I tools/apply_helm_shift.py $p >> $L/post.log 2>&1 || fail "shift $p"; done; mark shift; }
step bounds || { python -I $H/stage_tools.py bounds >> $L/post.log 2>&1 || fail bounds; mark bounds; }
# other-sex textures before the tables (rebuild_itemsets hides a ported look with a one-sex gap); piece textures after export_collections
step links0 || { python -I $H/stage_tools.py links >> $L/post.log 2>&1 || fail links0; mark links0; }
# inventory icons the stage lacks (bb_export BB_DBC_ONLY names only icons the stage has)
step icons || { (cd /e/Bronzebeard/external/Eclipse-DEV && ECLIPSE_LINE=bb python $H/eclipse_local.py $H/publish_icons.py) >> $L/post.log 2>&1 || fail icons; mark icons; }
step tables || {
  cd $T
  BB_DBC_ONLY=1 python -I tools/shim_run.py tools/bb_export.py E:/Bronzebeard/external/Eclipse-DEV/work E:/Bronzebeard/work/transmog/out-full > $L/bb_export.log 2>&1 || fail bb_export
  python -I $H/export_collections_stage.py > $L/export_collections.log 2>&1 || fail export_collections
  python -I $H/rebuild_itemsets_stage.py > $L/rebuild_itemsets.log 2>&1 || fail rebuild_itemsets
  mark tables; }
step links || { python -I $H/stage_tools.py links >> $L/post.log 2>&1 || fail links; mark links; }
step fill || { python -I $H/stage_tools.py fill >> $L/post.log 2>&1 || fail fill; mark fill; }
step sets || {
  python -I $H/rebuild_sets.py --write --out $O > $L/rebuild_sets.log 2>&1 || fail rebuild_sets
  python -I $H/inventory.py --tag final > $L/inventory_final.log 2>&1 || fail inventory
  mark sets; }
step collect || {
  rm -rf $T/out-wardrobe/stage_patch-ZYCB
  mkdir -p $T/out-wardrobe
  python -I $H/stage_tools.py collect $O/backup-pre/stage_snapshot.json 'E:\Bronzebeard\work\transmog\out-wardrobe\stage_patch-ZYCB' >> $L/post.log 2>&1 || fail collect
  mark collect; }
echo "$(date +%H:%M:%S) POST-DONE" >> $L/post.log; echo POST-DONE
