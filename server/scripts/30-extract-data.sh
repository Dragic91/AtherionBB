#!/usr/bin/env bash
# Plan P5.2 — produce the worldserver DataDir: dbc/ maps/ vmaps/ mmaps/ Cameras/.
#
# Option A (fastest, known-good): RIG_DATADIR set → copy the old rig's DataDir.
# Option B: extract from the PRISTINE client snapshot (CLIENT_DIR), never from the HD-patched copy:
#   map_extractor reads every patch*.MPQ / patch-X.MPQ, so HD archives would leak into the server data.
#   DBCs come from apps/coa-dbc/client_dbc.py --original (the launcher's untouched NAME.ORIGINAL copies).
#
#   ./30-extract-data.sh            run whatever is missing
#   ./30-extract-data.sh --force    redo everything
source "$(dirname "$0")/common.sh"

force=0; [[ "${1:-}" == "--force" ]] && force=1
mkdir -p "$DATA_DIR"

have() { [[ -d "$DATA_DIR/$1" ]] && [[ -n "$(ls -A "$DATA_DIR/$1" 2>/dev/null)" ]]; }

if [[ -n "${RIG_DATADIR:-}" ]]; then
  [[ -f "$RIG_DATADIR/dbc/Spell.dbc" ]] || die "RIG_DATADIR=$RIG_DATADIR has no dbc/Spell.dbc"
  log "copying known-good DataDir from $RIG_DATADIR"
  for d in dbc maps vmaps mmaps Cameras; do
    [[ -d "$RIG_DATADIR/$d" ]] && rsync -a --delete "$RIG_DATADIR/$d/" "$DATA_DIR/$d/"
  done
else
  [[ -d "$CLIENT_DIR/Data" ]] || die "CLIENT_DIR=$CLIENT_DIR has no Data/ — point it at the pristine snapshot"
  # map_extractor opens fixed lower-case archive names; the client's are mixed-case (patch-A.MPQ, Patch-*.MPQ).
  # That only works on a case-insensitive mount, i.e. the Windows drive seen through WSL (/mnt/<drive>).
  [[ "$CLIENT_DIR" == /mnt/* ]] || die "CLIENT_DIR must be on a /mnt/<drive> Windows mount (case-insensitive), got $CLIENT_DIR"
  if ls "$CLIENT_DIR"/Data/[Pp]atch-ZZ*.MPQ >/dev/null 2>&1; then
    die "CLIENT_DIR contains Patch-ZZ*.MPQ (the Ultra-HD pack). Extract from the pristine snapshot only."
  fi
  work="$RUN_DIR/extract-work"; mkdir -p "$work"
  ln -sfn "$CLIENT_DIR/Data" "$work/Data"
  cd "$work"

  # DBCs first: they decide whether Warcraft Reborn can load (minutes), before maps/vmaps/mmaps (hours).
  if (( force )) || ! [[ -f "$DATA_DIR/dbc/Spell.dbc" && -f "$DATA_DIR/dbc/client-dbc.manifest.json" ]]; then
    [[ -n "${MPQCLI:-}" && -x "$MPQCLI" ]] || die "set MPQCLI in bronzebeard.env (https://github.com/TheGrayDot/mpqcli)"
    log "client DBCs via CoA client_dbc.py --original"
    out="$RUN_DIR/client-dbc"; rm -rf "$out"
    python3 -B "$SRC_DIR/apps/coa-dbc/client_dbc.py" extract "$CLIENT_DIR/Data" "$out" --original --mpqcli "$MPQCLI"
    python3 -B "$SRC_DIR/apps/coa-dbc/client_dbc.py" check "$out"
    rsync -a --delete "$out/" "$DATA_DIR/dbc/"
  fi
  # Atherion wording of the DBC texts that name the server (atherion_dbc.TABLES: Spell, ItemAddon, Achievement*, GameTips,
  # ChatChannels, ...; text fields only). Client patch-ZYBB >= 0.4.4 ships the same tables (CLAUDE.md 3.3: same DBC set).
  # Source is the pristine extraction, so re-running gives identical bytes.
  if [[ -f "$RUN_DIR/client-dbc/Achievement.dbc" ]]; then
    python3 -I "$REPO_ROOT/client/patches/z03/atherion_dbc.py" apply "$RUN_DIR/client-dbc" "$DATA_DIR/dbc"
  fi
  # CharBaseInfo without the CoA classes 12-32: client patch-ZYBB >= 0.4.14 ships the same table (charbaseinfo.py).
  if [[ -f "$RUN_DIR/client-dbc/CharBaseInfo.dbc" ]]; then
    python3 -I "$REPO_ROOT/client/patches/z03/charbaseinfo.py" apply "$RUN_DIR/client-dbc" "$DATA_DIR/dbc"
  fi
  # Transmog wardrobe (Eclipse-pipeline port, client patch-ZYBT..ZYBY >= 0.4.15): the five tables the client ships
  # (Appearances, ItemAppearances, ItemSet, Item, ItemDisplayInfo) go to the DataDir byte-identical. They live outside git
  # (never commit DBCs): TRANSMOG_DBC_DIR = <work>/transmog/out-full/stage/DBFilesClient.
  TM_DIR="${TRANSMOG_DBC_DIR:-/mnt/e/Bronzebeard/work/transmog/out-full/stage/DBFilesClient}"
  if [[ -f "$TM_DIR/Appearances.dbc" ]]; then
    for t in Appearances ItemAppearances ItemSet Item ItemDisplayInfo; do install -m 644 "$TM_DIR/$t.dbc" "$DATA_DIR/dbc/$t.dbc"; done
    log "transmog DBCs installed from $TM_DIR"
  fi

  if (( force )) || ! have maps; then
    log "map_extractor (maps, Cameras, stock dbc)"
    rm -rf dbc maps Cameras
    "$BIN_DIR/map_extractor"
    rsync -a --delete maps/ "$DATA_DIR/maps/"
    [[ -d Cameras ]] && rsync -a --delete Cameras/ "$DATA_DIR/Cameras/"
  fi
  if (( force )) || ! have vmaps; then
    log "vmap4_extractor + vmap4_assembler"
    rm -rf Buildings vmaps; mkdir -p vmaps
    "$BIN_DIR/vmap4_extractor"
    "$BIN_DIR/vmap4_assembler" Buildings vmaps
    rsync -a --delete vmaps/ "$DATA_DIR/vmaps/"
    rm -rf Buildings
  fi
  if (( force )) || ! have mmaps; then
    log "mmaps_generator (this can take hours)"
    rm -rf mmaps; mkdir -p mmaps
    # mmaps_generator reads maps/ and vmaps/ from the working directory.
    [[ -e maps ]]  || ln -s "$DATA_DIR/maps" maps
    [[ -e vmaps ]] || ln -s "$DATA_DIR/vmaps" vmaps
    # --config is required (PathGenerator.cpp:73, :169); </dev/null so a failure can't hang on "press ENTER".
    "$BIN_DIR/mmaps_generator" --config "$BIN_DIR/mmaps-config.yaml" </dev/null
    rsync -a --delete mmaps/ "$DATA_DIR/mmaps/"
  fi

fi

# Sanity: these are the folders the worldserver opens.
for d in dbc maps vmaps mmaps; do have "$d" || die "DataDir/$d is empty"; done
[[ -f "$DATA_DIR/dbc/Spell.dbc" ]] || die "DataDir/dbc/Spell.dbc missing"
log "DataDir ready: $DATA_DIR"
for d in dbc maps vmaps mmaps Cameras; do
  [[ -d "$DATA_DIR/$d" ]] && printf '   %-8s %6s files  %s\n' "$d" "$(find "$DATA_DIR/$d" -type f | wc -l)" "$(du -sh "$DATA_DIR/$d" | cut -f1)"
done
python3 -B "$SRC_DIR/apps/coa-dbc/client_dbc.py" check "$DATA_DIR/dbc" || warn "client_dbc.py check reported problems — read them before continuing"
