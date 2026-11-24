#!/usr/bin/env bash
# Plan P4.2 / P7.5 — the verification build used by the core's tools/verify_all.py (D-023).
#   ./25-build-verify.sh           configure (if needed) + build VERIFY_BUILD_DIR
#   ./25-build-verify.sh --clean   wipe it first
# Same source and flags as 20-build.sh, plus BUILD_TESTING=ON and CONF_DIR=$VERIFY_ETC_DIR. The worldserver reads
# module configs from its compiled-in CONF_DIR/modules, and the gameplay runner stages its own module configs there,
# so this build must not share CONF_DIR with the live server (install/etc). It is never installed.
source "$(dirname "$0")/common.sh"
source "$SCRIPTS_DIR/lib/lua.sh"
need cmake; need clang++; need rsync

[[ -d "$SRC_DIR" ]] || die "no source at $SRC_DIR — run 10-fetch-source.sh"
[[ -f "$VERIFY_ETC_DIR/worldserver.conf" ]] || die "no $VERIFY_ETC_DIR/worldserver.conf — run 40-configure.sh"
[[ "${1:-}" == "--clean" ]] && { log "removing $VERIFY_BUILD_DIR"; rm -rf "$VERIFY_BUILD_DIR"; }
mkdir -p "$VERIFY_BUILD_DIR"

lua=($(lua_fetchcontent_arg))
gen=(); command -v ninja >/dev/null && [[ ! -f "$VERIFY_BUILD_DIR/CMakeCache.txt" ]] && gen=(-G Ninja)
cmake -S "$SRC_DIR" -B "$VERIFY_BUILD_DIR" "${gen[@]}" \
  -DCMAKE_INSTALL_PREFIX="$INSTALL_DIR" \
  -DCONF_DIR="$VERIFY_ETC_DIR" \
  -DCMAKE_BUILD_TYPE="${CMAKE_BUILD_TYPE:-RelWithDebInfo}" \
  -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ \
  -DSCRIPTS=static -DMODULES=static \
  -DAPPS_BUILD=all -DTOOLS_BUILD=all \
  -DBUILD_TESTING=ON \
  -DWITH_WARNINGS=0 \n  "${lua[@]}"

drop_stale_pch "$VERIFY_BUILD_DIR"
cmake --build "$VERIFY_BUILD_DIR" --parallel "$JOBS"
grep -q "^CONF_DIR:.*=$VERIFY_ETC_DIR\$" "$VERIFY_BUILD_DIR/CMakeCache.txt" || die "CONF_DIR in $VERIFY_BUILD_DIR is not $VERIFY_ETC_DIR"
[[ -x "$VERIFY_BUILD_DIR/src/server/apps/worldserver" ]] || die "no worldserver in $VERIFY_BUILD_DIR"
log "verification build OK at $(git -C "$SRC_DIR" rev-parse --short HEAD) → $VERIFY_BUILD_DIR (CONF_DIR $VERIFY_ETC_DIR)"
