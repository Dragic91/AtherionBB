#!/usr/bin/env bash
# Shared helpers for every server script. Source it; don't run it.
set -euo pipefail

SCRIPTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVER_DIR="$(cd "$SCRIPTS_DIR/.." && pwd)"
REPO_ROOT="$(cd "$SERVER_DIR/.." && pwd)"
ENV_FILE="${BB_ENV_FILE:-$SERVER_DIR/bronzebeard.env}"

if [[ -t 1 ]]; then c_red=$'\e[31m'; c_grn=$'\e[32m'; c_yel=$'\e[33m'; c_off=$'\e[0m'
else c_red=""; c_grn=""; c_yel=""; c_off=""; fi   # plain text in cron logs and evidence files
log()  { printf '%s[bb]%s %s\n' "$c_grn" "$c_off" "$*"; }
warn() { printf '%s[bb] WARN:%s %s\n' "$c_yel" "$c_off" "$*" >&2; }
die()  { printf '%s[bb] ERROR:%s %s\n' "$c_red" "$c_off" "$*" >&2; exit 1; }

if [[ ! -f "$ENV_FILE" ]]; then
  die "missing $ENV_FILE — run: cp $SERVER_DIR/bronzebeard.env.example $ENV_FILE  (then edit it)"
fi
# shellcheck source=/dev/null
source "$ENV_FILE"

SRC_DIR="${SRC_DIR:-$REPO_ROOT/core/azerothcore-wotlk-coa}"
BUILD_DIR="${BUILD_DIR:-$SERVER_DIR/build}"
INSTALL_DIR="${INSTALL_DIR:-$SERVER_DIR/install}"
RUN_DIR="${RUN_DIR:-$SERVER_DIR/run}"
DATA_DIR="$RUN_DIR/data"
LOGS_DIR="$RUN_DIR/logs"
BACKUP_DIR="$RUN_DIR/backups"
ETC_DIR="$INSTALL_DIR/etc"
BIN_DIR="$INSTALL_DIR/bin"
CONF_DIR="$SERVER_DIR/conf"
VERIFY_BUILD_DIR="${VERIFY_BUILD_DIR:-${BUILD_DIR}-verify}"   # 25-build-verify.sh (D-023)
VERIFY_ETC_DIR="${VERIFY_ETC_DIR:-$RUN_DIR/verify-etc}"      # its compiled-in CONF_DIR
JOBS="${JOBS:-$(nproc)}"

# Building on a Windows drive (/mnt/c, /mnt/d …) through WSL is 5-20x slower and breaks file permissions.
if [[ "$REPO_ROOT" == /mnt/* ]]; then
  for v in SRC_DIR BUILD_DIR INSTALL_DIR RUN_DIR; do
    [[ "${!v}" == /mnt/* ]] && die "$v=${!v} is on a Windows drive. Set $v under \$HOME (e.g. \$HOME/bb-runtime/...) in bronzebeard.env"
  done
fi

# tmux session names. A second install on the same host (P14.4 reproduce, staging) MUST set its own BB_TMUX_PREFIX:
# 60-start/61-stop kill a stale session of this name, so a shared name would stop the other install's servers.
BB_TMUX_PREFIX="${BB_TMUX_PREFIX:-bb}"
[[ "$BB_TMUX_PREFIX" =~ ^[A-Za-z0-9_-]+$ ]] || die "BB_TMUX_PREFIX may only contain letters, digits, _ and -"
TMUX_AUTH="$BB_TMUX_PREFIX-auth"
TMUX_WORLD="$BB_TMUX_PREFIX-world"
TMUX_API="$BB_TMUX_PREFIX-api"

case "${DB_PASS:-}${DB_USER:-}" in *[\;\"\'\ ]*) die "DB_USER/DB_PASS may not contain ; quotes or spaces (they go into AzerothCore's \"host;port;user;pass;db\" strings)";; esac
[[ "${DB_PASS:-}" == "change-me-now" ]] && warn "DB_PASS is still the example value — change it in $ENV_FILE"

# mysql with the server user; the password goes through the environment, not argv.
bb_mysql() { MYSQL_PWD="$DB_PASS" mysql -h"$DB_HOST" -P"$DB_PORT" -u"$DB_USER" --batch --skip-column-names "$@"; }

# AzerothCore's IniKeyToEnvVarKey (src/common/Configuration/Config.cpp), reimplemented:
#   CoA.ClassModel -> AC_CO_A_CLASS_MODEL ; CoA.MapClass10ToWarrior -> AC_CO_A_MAP_CLASS_10_TO_WARRIOR
# Line-for-line port of IniKeyToEnvVarKey (src/common/Configuration/Config.cpp:390-448), no post-processing.
key_to_env() {
  local LC_ALL=C k="$1" r="" i n c nx
  n=${#k}
  for (( i = 0; i < n; i++ )); do
    c="${k:i:1}"
    if [[ "$c" == " " || "$c" == "." || "$c" == "-" ]]; then r+="_"; continue; fi
    if (( i < n - 1 )); then
      nx="${k:i+1:1}"
      if [[ "$c" != [[:upper:]] && "$nx" == [[:upper:]] ]]; then r+="${c^^}_"; continue; fi
      if [[ "$c" != [[:digit:]] && "$nx" == [[:digit:]] ]]; then r+="${c^^}_"; continue; fi
      if [[ "$c" == [[:digit:]] && "$nx" != [[:digit:]] ]]; then r+="${c^^}_"; continue; fi
    fi
    r+="${c^^}"
  done
  printf 'AC_%s' "$r"
}

# Trim whitespace and one pair of surrounding double quotes.
unquote() { local v="$1"; v="${v#"${v%%[![:space:]]*}"}"; v="${v%"${v##*[![:space:]]}"}"
  if [[ ${#v} -ge 2 && "$v" == \"*\" ]]; then v="${v:1:${#v}-2}"; fi; printf '%s' "$v"; }

# Read "Key = value" lines (comments with #, blank lines ignored) → prints "key<TAB>value".
read_kv_file() {
  local f="$1" line key val
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%$'\r'}"
    [[ "$line" =~ ^[[:space:]]*(#|$) ]] && continue
    [[ "$line" != *=* ]] && continue
    key="$(unquote "${line%%=*}")"; val="${line#*=}"
    val="${val#"${val%%[![:space:]]*}"}"; val="${val%"${val##*[![:space:]]}"}"
    printf '%s\t%s\n' "$key" "$val"
  done < "$f"
}

# Set "Key = value" in an AzerothCore .conf: replaces the active (uncommented) line, or appends it.
conf_set() {
  local file="$1" key="$2" value="$3" tmp
  tmp="$(mktemp)"
  KEY="$key" VAL="$value" awk '
    BEGIN { k = ENVIRON["KEY"]; v = ENVIRON["VAL"]; done = 0 }
    {
      line = $0
      if (line !~ /^[ \t]*#/ && index(line, "=") > 0) {
        lhs = substr(line, 1, index(line, "=") - 1); gsub(/^[ \t]+|[ \t]+$/, "", lhs)
        if (lhs == k) { if (!done) print k " = " v; done = 1; next }
      }
      print line
    }
    END { if (!done) print k " = " v }' "$file" > "$tmp"
  cat "$tmp" > "$file"; rm -f "$tmp"
}

# Apply every "Key = value" of an overrides file to a .conf.
conf_apply_file() {
  local conf="$1" overrides="$2" key val
  [[ -f "$overrides" ]] || return 0
  while IFS=$'\t' read -r key val; do conf_set "$conf" "$key" "$val"; done < <(read_kv_file "$overrides")
}

# Build "VAR=value" pairs for every key of realm.conf (used by 60-start.sh).
realm_env_pairs() {
  local key val
  while IFS=$'\t' read -r key val; do printf '%s=%s\n' "$(key_to_env "$key")" "$(unquote "$val")"; done \
    < <(read_kv_file "$CONF_DIR/realm.conf")
}

need() { command -v "$1" >/dev/null 2>&1 || die "'$1' not found — run scripts/00-install-deps.sh"; }

# PIDs of THIS install's authserver/worldserver only: the executable must be $BIN_DIR/<name>. Matching by name alone
# also catches verify_all's test worldservers (build-verify, build-fix*) that run as the same user (bug seen 2026-11-11).
live_pids() {  # live_pids <authserver|worldserver>
  local name="$1" exe pid
  exe="$(readlink -f "$BIN_DIR/$name")"
  for pid in $(pgrep -u "$(id -u)" -x "$name" 2>/dev/null); do
    # a rebuild replaces the binary on disk while it runs: the kernel then reports "<path> (deleted)"
    local run; run="$(readlink "/proc/$pid/exe" 2>/dev/null)"
    [[ "$run" == "$exe" || "$run" == "$exe (deleted)" ]] && echo "$pid"
  done
  return 0
}
running() { [[ -n "$(live_pids "$1")" ]]; }

# A tmux server started from a systemd unit (a gate run with systemd-run, a tool shell) lives in that unit's cgroup and
# is killed with everything in it when the unit ends: the realm went down the second gate57 finished (2026-11-25 00:08:41).
# Sessions are therefore created from their own transient scope, which outlives the caller; plain tmux without systemd.
tmux_new() {  # tmux_new <tmux new-session arguments…>
  if command -v systemd-run >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
    systemd-run --user --scope --quiet --collect -- tmux new-session "$@"
  else
    tmux new-session "$@"
  fi
}

# Refuse to touch a tmux session that hosts an authserver/worldserver of ANOTHER install (other $BIN_DIR): two installs
# with the same BB_TMUX_PREFIX would otherwise stop or kill each other's servers (P14.4).
guard_session() {  # guard_session <session>
  local s="$1" pane child run
  tmux has-session -t "=$s" 2>/dev/null || return 0
  for pane in $(tmux list-panes -s -t "=$s" -F '#{pane_pid}' 2>/dev/null); do
    for child in $pane $(pgrep -P "$pane" 2>/dev/null); do
      run="$(readlink "/proc/$child/exe" 2>/dev/null || true)"; run="${run% (deleted)}"
      case "${run##*/}" in
        authserver|worldserver)
          [[ "$run" == "$(readlink -f "$BIN_DIR")/${run##*/}" ]] \
            || die "tmux session '$s' runs $run, not this install's $BIN_DIR — set a different BB_TMUX_PREFIX in $ENV_FILE" ;;
      esac
    done
  done
  return 0
}

# Overwrite every occurrence of a secret with '*' IN PLACE (same length, same inode), so a running `tee` keeps
# writing to the same file. Used after console commands that echo a password (65-account.sh).
scrub_secret() {  # scrub_secret <secret> <file>...
  local secret="$1"; shift
  [[ -n "$secret" ]] || return 0
  SECRET="$secret" python3 -I -c '
import os, sys
s = os.environ["SECRET"].encode()
for p in sys.argv[1:]:
    try:
        with open(p, "r+b") as f:
            data = f.read(); i = data.find(s); n = 0
            while i != -1:
                f.seek(i); f.write(b"*" * len(s)); n += 1; i = data.find(s, i + len(s))
        print(f"scrubbed {n} occurrence(s) in {p}") if n else None
    except FileNotFoundError:
        pass
' "$@"
}

# Precompiled headers go stale when a system update replaces glibc/compiler headers (2026-11-14: an unattended libc6-dev
# upgrade broke every build tree with "stdint.h ... has been modified since the precompiled header was built"; 2026-12-03
# the same with an unattended Boost 1.83 upgrade, so the -dev packages the PCHs include are watched too).
# Called by 20-build.sh / 25-build-verify.sh before building: drops *.pch older than the newest system header package.
drop_stale_pch() {
  local dir="$1" ref
  ref="$(ls -t /var/lib/dpkg/info/libc6-dev*.list /var/lib/dpkg/info/libstdc++-*-dev*.list /var/lib/dpkg/info/clang*.list \
    /var/lib/dpkg/info/libboost*-dev*.list /var/lib/dpkg/info/libssl-dev*.list /var/lib/dpkg/info/libmysqlclient-dev*.list \
    2>/dev/null | head -1)"
  [[ -n "$ref" && -d "$dir" ]] || return 0
  local n; n="$(find "$dir" -name '*.pch' ! -newer "$ref" 2>/dev/null | wc -l)"
  if (( n > 0 )); then find "$dir" -name '*.pch' ! -newer "$ref" -delete; log "removed $n stale precompiled headers in $dir (system headers updated: $(basename "$ref" .list))"; fi
}
