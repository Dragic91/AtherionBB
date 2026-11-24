#!/usr/bin/env bash
# Plan P4.1 — configure, build and install the CoA server (worldserver, authserver, dbimport, extractors).
#   ./20-build.sh           incremental build + install
#   ./20-build.sh --clean   wipe build/ first (use after a pin bump that adds source files)
source "$(dirname "$0")/common.sh"
source "$SCRIPTS_DIR/lib/lua.sh"
need cmake; need clang++; need rsync

[[ -d "$SRC_DIR" ]] || die "no source at $SRC_DIR — run 10-fetch-source.sh"
[[ "${1:-}" == "--clean" ]] && { log "removing $BUILD_DIR"; rm -rf "$BUILD_DIR"; }
mkdir -p "$BUILD_DIR"

lua=($(lua_fetchcontent_arg))
gen=(); command -v ninja >/dev/null && [[ ! -f "$BUILD_DIR/CMakeCache.txt" ]] && gen=(-G Ninja)

# Always (re)configure: a new module .cpp needs CMake source discovery (.agents/docs/build.md).
cmake -S "$SRC_DIR" -B "$BUILD_DIR" "${gen[@]}" \
  -DCMAKE_INSTALL_PREFIX="$INSTALL_DIR" \
  -DCMAKE_BUILD_TYPE="${CMAKE_BUILD_TYPE:-RelWithDebInfo}" \
  -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ \
  -DSCRIPTS=static -DMODULES=static \
  -DAPPS_BUILD=all -DTOOLS_BUILD=all \
  -DBUILD_TESTING=OFF \
  -DWITH_WARNINGS=0 \n  "${lua[@]}"
# Tests are built separately by 25-build-verify.sh: module configs are read from the compiled-in CONF_DIR
# (Config.cpp GetConfigPath), and verify_all.py's gameplay runner needs a CONF_DIR/modules of its own (D-023).

drop_stale_pch "$BUILD_DIR"
cmake --build "$BUILD_DIR" --parallel "$JOBS"
cmake --install "$BUILD_DIR"

for b in authserver worldserver dbimport map_extractor vmap4_extractor vmap4_assembler mmaps_generator; do
  [[ -x "$BIN_DIR/$b" ]] || die "missing $BIN_DIR/$b after install"
done
[[ -f "$ETC_DIR/modules/coa.conf.dist" ]] || die "coa.conf.dist was not installed to $ETC_DIR/modules"
install_lua_scripts
[[ -f "$BIN_DIR/mmaps-config.yaml" ]] || die "mmaps-config.yaml was not installed to $BIN_DIR (src/tools/CMakeLists.txt:189)"
log "build OK at $(git -C "$SRC_DIR" rev-parse --short HEAD) → $INSTALL_DIR"
