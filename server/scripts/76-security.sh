#!/usr/bin/env bash
# Security hardening, P17.3 — prepared for the dedicated server, nothing here changes network exposure by itself.
#   ./76-security.sh audit [--out FILE]   READ-ONLY: listening sockets, MySQL users + grants (least privilege), MySQL
#                                         bind/local_infile, authserver WrongPass policy, firewall/fail2ban presence.
#                                         Prints findings; exit 0 = no HIGH finding, 1 = at least one HIGH.
#   ./76-security.sh render [--dir DIR]   write the proposed configs for review (default $RUN_DIR/security/):
#                                         nftables.conf, fail2ban jail.d/bronzebeard.local + filter.d, mysql-cleanup.sql,
#                                         authserver-wrongpass.conf. Nothing is installed.
#   ./76-security.sh selftest             filter regexes against sample Auth.log lines + audit rules on fixtures
#   ./76-security.sh apply                refuses unless BB_SECURITY_APPLY=P17.6-approved on a non-WSL host (owner step;
#                                         see docs/SECURITY-HARDENING.md). Never run on the dev PC.
# Settings (bronzebeard.env, all optional): BB_SSH_PORT (22), BB_SSH_ALLOW ("" = tailnet only), BB_TAILNET_IF
# (tailscale0), BB_FEED_PORT (8443), BB_API_ADDR (127.0.0.1:8095).
source "$(dirname "$0")/common.sh"

SEC_CONF="$CONF_DIR/security"
SSH_PORT="${BB_SSH_PORT:-22}"; SSH_ALLOW="${BB_SSH_ALLOW:-}"; TAILNET_IF="${BB_TAILNET_IF:-tailscale0}"
FEED_PORT="${BB_FEED_PORT:-8443}"; API_ADDR="${BB_API_ADDR:-127.0.0.1:8095}"
API_USER="${BB_API_DB_USER:-bb_api}"

is_wsl() { grep -qi microsoft /proc/version 2>/dev/null; }
root_mysql() { sudo -n mysql --batch --skip-column-names "$@"; }   # read-only queries only

cmd_audit() {
  local out=""; [[ "${1:-}" == --out ]] && out="${2:-}"
  local tmp; tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' RETURN
  ss -ltnuH 2>/dev/null | awk '{print $1, $5}' > "$tmp/listen.txt" || true
  local can_mysql=0
  if root_mysql -e "SELECT 1" >/dev/null 2>&1; then
    can_mysql=1
    root_mysql -e "SELECT user, host, plugin, account_locked FROM mysql.user" > "$tmp/users.tsv"
    : > "$tmp/grants.txt"
    while IFS=$'\t' read -r u h _ _; do
      root_mysql -e "SHOW GRANTS FOR '$u'@'$h'" 2>/dev/null | sed "s/^/$u@$h\t/" >> "$tmp/grants.txt" || true
    done < "$tmp/users.tsv"
    root_mysql -e "SELECT @@bind_address, @@mysqlx_bind_address, @@local_infile" > "$tmp/vars.tsv"
  fi
  local wp; wp="$(grep -E '^\s*WrongPass\.MaxCount' "$ETC_DIR/authserver.conf" 2>/dev/null | tail -n1 | sed 's/.*=\s*//')"
  {
    echo "host=$(hostname)"; echo "wsl=$(is_wsl && echo yes || echo no)"; echo "date=$(date -Iseconds)"
    echo "wrongpass_maxcount=${wp:-unknown}"
    echo "can_mysql=$can_mysql"
    for t in nft ufw fail2ban-client sshd; do echo "tool.$t=$(command -v "$t" >/dev/null && echo yes || echo no)"; done
    echo "fail2ban_active=$(systemctl is-active fail2ban 2>/dev/null || true)"
  } > "$tmp/facts.txt"
  local rc=0
  AUTH_PORT="$AUTH_PORT" WORLD_PORT="$WORLD_PORT" API_ADDR="$API_ADDR" API_USER="$API_USER" DB_USER="$DB_USER" \
  DB_AUTH="$DB_AUTH" DB_WORLD="$DB_WORLD" DB_CHARS="$DB_CHARS" FEED_PORT="$FEED_PORT" \
    python3 -I "$SCRIPTS_DIR/lib/security_audit.py" "$tmp" > "$tmp/report.txt" || rc=$?
  cat "$tmp/report.txt"
  [[ -n "$out" ]] && cp "$tmp/report.txt" "$out" && log "report written to $out"
  return $rc
}

render_one() {  # render_one <template> <dest>
  sed -e "s|@SSH_PORT@|$SSH_PORT|g" -e "s|@SSH_ALLOW@|${SSH_ALLOW:-127.0.0.1}|g" -e "s|@SSH_ALLOW_SPACE@|${SSH_ALLOW//,/ }|g" \
      -e "s|@TAILNET_IF@|$TAILNET_IF|g" -e "s|@AUTH_PORT@|$AUTH_PORT|g" -e "s|@WORLD_PORT@|$WORLD_PORT|g" \
      -e "s|@FEED_PORT@|$FEED_PORT|g" -e "s|@API_PORT@|${API_ADDR##*:}|g" -e "s|@LOGS_DIR@|$LOGS_DIR|g" "$1" > "$2"
}

cmd_render() {
  local dir="$RUN_DIR/security"; [[ "${1:-}" == --dir ]] && dir="${2:-}"
  mkdir -p "$dir/fail2ban/jail.d" "$dir/fail2ban/filter.d"
  render_one "$SEC_CONF/nftables.conf.in" "$dir/nftables.conf"
  render_one "$SEC_CONF/fail2ban-jail.local.in" "$dir/fail2ban/jail.d/bronzebeard.local"
  cp "$SEC_CONF/fail2ban-filter-authserver.conf" "$dir/fail2ban/filter.d/bronzebeard-authserver.conf"
  cat > "$dir/authserver-wrongpass.conf" <<EOF
# Proposed lines for server/conf/authserver.overrides.conf (P17.3) — AzerothCore's own wrong-password ban, as a second
# layer under fail2ban. Takes effect on the next authserver start; owner decision (docs/SECURITY-HARDENING.md §4).
WrongPass.MaxCount = 10
WrongPass.BanTime = 900
WrongPass.BanType = 0
WrongPass.Logging = 1
EOF
  cat > "$dir/mysql-cleanup.sql" <<EOF
-- Proposed least-privilege clean-up for the PRODUCTION MySQL (P17.3). Review, then run with: sudo mysql < this file.
-- Never on the dev PC: the test users and coa_test_* grants below are what the dev verification needs.
-- 1) test/e2e users have no place on prod (created by 85-api.sh test-db / the website e2e)
$(root_mysql -e "SELECT CONCAT('DROP USER IF EXISTS \`', user, '\`@\`', host, '\`;') FROM mysql.user WHERE user REGEXP '(_test|_e2e)\$' ORDER BY user, host" 2>/dev/null || echo "-- (MySQL not readable here: list the *_test / *_e2e users on the server and drop them)")
-- 2) the realm user keeps ALL on its three schemas only (AzerothCore's updater runs DDL); no test-schema wildcard
REVOKE ALL PRIVILEGES ON \`coa\\_test\\_%\`.* FROM '$DB_USER'@'localhost';
REVOKE ALL PRIVILEGES ON \`coa\\_test\\_%\`.* FROM '$DB_USER'@'127.0.0.1';
-- 3) bb-api: re-apply its column-level grants (server/scripts/85-api.sh grant) — nothing else to change
EOF
  log "rendered for review into $dir (nothing installed):"
  find "$dir" -type f | sort | sed 's/^/  /'
}

cmd_selftest() { python3 -I "$SCRIPTS_DIR/lib/security_audit.py" --selftest "$SEC_CONF/fail2ban-filter-authserver.conf"; }

cmd_apply() {
  is_wsl && die "apply refused: this is the WSL dev host. Hardening is for the dedicated server (P17), after P17.6."
  [[ "${BB_SECURITY_APPLY:-}" == "P17.6-approved" ]] || die "apply refused: set BB_SECURITY_APPLY=P17.6-approved (owner decision P17.6 recorded) — see docs/SECURITY-HARDENING.md"
  local dir="$RUN_DIR/security"; cmd_render --dir "$dir"
  need nft; need fail2ban-client
  sudo nft -c -f "$dir/nftables.conf" || die "nftables.conf does not parse"
  warn "about to replace the host firewall with $dir/nftables.conf and install the fail2ban jails"
  sudo install -m 0644 "$dir/nftables.conf" /etc/nftables.conf
  sudo install -m 0644 "$dir/fail2ban/jail.d/bronzebeard.local" /etc/fail2ban/jail.d/bronzebeard.local
  sudo install -m 0644 "$dir/fail2ban/filter.d/bronzebeard-authserver.conf" /etc/fail2ban/filter.d/bronzebeard-authserver.conf
  sudo systemctl enable --now nftables && sudo systemctl restart nftables
  sudo systemctl enable --now fail2ban && sudo fail2ban-client reload
  sudo fail2ban-client status
}

case "${1:-}" in
  audit) shift; cmd_audit "$@" ;;
  render) shift; cmd_render "$@" ;;
  selftest) cmd_selftest ;;
  apply) cmd_apply ;;
  *) die "usage: $0 audit [--out FILE] | render [--dir DIR] | selftest | apply" ;;
esac
