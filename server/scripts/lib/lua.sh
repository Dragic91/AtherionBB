# mod-ale (the Lua engine the Azzar Faire scripts run on) builds Lua 5.2 from the lua.org tarball through CMake
# FetchContent. lua_fetchcontent_arg keeps a hash-checked copy under $LUA_CACHE_DIR and hands CMake the unpacked source,
# so a build never downloads at configure time (offline builds, P14.4 reproducibility).
LUA_CACHE_DIR="${LUA_CACHE_DIR:-$HOME/bb-runtime/cache}"
LUA_VERSION_DIR="lua-5.2.4"
LUA_TARBALL_SHA256="b9e2e4aad6789b3b63a056d442f7b39f0ecfca3ae0f1fc0ae4e9614401b69f4b"

lua_source_dir() {
  local tarball="$LUA_CACHE_DIR/$LUA_VERSION_DIR.tar.gz" dir="$LUA_CACHE_DIR/$LUA_VERSION_DIR"
  mkdir -p "$LUA_CACHE_DIR"
  if [[ ! -f "$tarball" ]]; then
    curl -sfL --max-time 120 -o "$tarball.part" "https://www.lua.org/ftp/$LUA_VERSION_DIR.tar.gz" \
      && mv "$tarball.part" "$tarball" || { rm -f "$tarball.part"; die "cannot download $LUA_VERSION_DIR.tar.gz"; }
  fi
  echo "$LUA_TARBALL_SHA256  $tarball" | sha256sum -c --status || die "$tarball does not match its SHA-256"
  [[ -f "$dir/src/lapi.c" ]] || { rm -rf "$dir"; tar -xzf "$tarball" -C "$LUA_CACHE_DIR"; }
  echo "$dir"
}

lua_fetchcontent_arg() {
  [[ -d "$SRC_DIR/modules/mod-ale" ]] || return 0
  echo "-DFETCHCONTENT_SOURCE_DIR_LUA52=$(lua_source_dir)"
}

install_lua_scripts() {
  [[ -d "$SRC_DIR/data/lua_scripts" ]] || return 0
  mkdir -p "$INSTALL_DIR/lua_scripts"
  rsync -a --delete "$SRC_DIR/data/lua_scripts/" "$INSTALL_DIR/lua_scripts/"
  log "Lua scripts: $SRC_DIR/data/lua_scripts → $INSTALL_DIR/lua_scripts ($(find "$INSTALL_DIR/lua_scripts" -name '*.lua' | wc -l) files)"
}
