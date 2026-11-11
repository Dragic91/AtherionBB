#!/usr/bin/env bash
# Disposable fixtures for the website's Playwright suite against the REAL bb-api (API_TARGET=real). Runs in WSL
# (tests/e2e/real/setup.ts and teardown.ts call it through wsl.exe).
#
#   fixtures.sh seed      after setup.ts registered the BBWTEST* accounts through the API: GM flag, ban, the old rules
#                         version, a hidden armory profile, and synthetic characters/guilds/items (same names as
#                         dev/mock-api/fixtures.mjs) in guid/guild-id ranges no real character uses
#   fixtures.sh cleanup   delete every BBWTEST* account and every row hanging off it, plus the synthetic rows
#   fixtures.sh check     count leftovers (all must be 0 after cleanup)
#
# Credentials are read from server/bronzebeard.env (core user, bb_auth/bb_characters) and server/api/api.env
# (bb_api, the only user with write rights on bb_web) — like server/api/tests/live.rs, and never printed.
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
source "$REPO/server/bronzebeard.env"
API_ENV="${BB_API_ENV_FILE:-$REPO/server/api/api.env}"
WEB_DB="${BB_API_DB_WEB:-bb_web}"
API_PASS="$(grep -E '^BB_API_DB_PASS=' "$API_ENV" | head -1 | cut -d= -f2- | tr -d '"')"

core() { MYSQL_PWD="$DB_PASS" mysql -h"$DB_HOST" -P"$DB_PORT" -u"$DB_USER" --batch --skip-column-names "$@"; }
web() { MYSQL_PWD="$API_PASS" mysql -h"$DB_HOST" -P"$DB_PORT" -u"${BB_API_DB_USER:-bb_api}" --batch --skip-column-names "$@"; }

A="\`$DB_AUTH\`"; C="\`$DB_CHARS\`"; WB="\`$WEB_DB\`"
ACCTS="SELECT id FROM $A.account WHERE username LIKE 'BBWTEST%'"
# synthetic id ranges (the realm has no characters near these; checked in seed)
GUIDS="guid BETWEEN 990000 AND 990999"; GUILDS="guildid BETWEEN 99000 AND 99099"; ITEMS="guid BETWEEN 99000000 AND 99000999"

cmd_seed() {
  local id
  declare -A ID
  for n in PLAYER OLD SUSP SHY GM; do
    id="$(core -e "SELECT id FROM $A.account WHERE username = 'BBWTEST$n'")"
    [[ -n "$id" ]] || { echo "fixtures: BBWTEST$n not registered (setup.ts registers it through the API first)" >&2; exit 1; }
    ID[$n]="$id"
  done
  local clash
  clash="$(core -e "SELECT COUNT(*) FROM $C.characters WHERE ($GUIDS) OR name IN ('Thorgrim','Elyndra','Secretalt','Kaltrok','Shadowmoss','Gamemaster')")"
  [[ "$clash" == 0 ]] || { echo "fixtures: synthetic guid range or character names already in use ($clash rows) — run cleanup" >&2; exit 1; }
  local t; t="$(date +%s)"
  core <<SQL
INSERT INTO $A.account_access (id, gmlevel, RealmID) VALUES (${ID[GM]}, 3, -1);
INSERT INTO $A.account_banned (id, bandate, unbandate, bannedby, banreason, active)
  VALUES (${ID[SUSP]}, $((t - 86400)), 1798675200, 'BBWTEST fixture', 'BBWTEST fixture', 1);
INSERT INTO $C.guild (guildid, name, leaderguid, info, motd, createdate, BankMoney) VALUES
  (99001, 'Ironhold Vanguard', 990101, '', '', 1794355200, 0), (99002, 'Emberforge Tinkers', 990201, '', '', 1794355200, 0);
INSERT INTO $C.guild_rank (guildid, rid, rname, rights, BankMoneyPerDay) VALUES
  (99001,0,'Guild Master',0,0),(99001,1,'Officer',0,0),(99001,2,'Veteran',0,0),(99001,3,'Member',0,0),(99001,4,'Initiate',0,0),
  (99002,0,'Guild Master',0,0),(99002,1,'Officer',0,0),(99002,2,'Veteran',0,0),(99002,3,'Member',0,0),(99002,4,'Initiate',0,0);
-- online = 0 for all: the live realm's player count stays honest while the suite runs
INSERT INTO $C.characters (guid, account, name, race, class, gender, level, zone, map, online, totaltime, money, totalKills, logout_time, taximask, innTriggerId) VALUES
  (990101, ${ID[PLAYER]}, 'Thorgrim',   3, 1, 0, 60, 1, 0, 0, 216000, 600000, 412, $t, '', 0),
  (990102, ${ID[PLAYER]}, 'Elyndra',    4, 5, 1, 42, 1, 0, 0, 151200, 420000, 0, $((t - 3*86400)), '', 0),
  (990103, ${ID[PLAYER]}, 'Secretalt',  7, 8, 1, 12, 1, 0, 0, 43200, 120000, 0, $((t - 30*86400)), '', 0),
  (990201, ${ID[OLD]},    'Kaltrok',    2, 7, 0, 25, 1, 0, 0, 90000, 250000, 0, $((t - 30*86400)), '', 0),
  (990301, ${ID[SHY]},    'Shadowmoss', 5, 4, 0, 33, 1, 0, 0, 118800, 330000, 0, $t, '', 0),
  (990401, ${ID[GM]},     'Gamemaster', 1, 2, 0, 80, 1, 0, 0, 288000, 800000, 0, $t, '', 0);
INSERT INTO $C.guild_member (guildid, guid, \`rank\`, pnote, offnote) VALUES
  (99001,990101,0,'',''),(99001,990102,1,'',''),(99001,990103,3,'',''),(99002,990201,3,'',''),(99001,990301,3,'',''),(99001,990401,3,'','');
-- Thorgrim's gear: real item_template rows (Lionheart Helm q4, Thunderfury q5) — nothing is written to the world DB
INSERT INTO $C.item_instance (guid, itemEntry, owner_guid, enchantments) VALUES (99000001, 12640, 990101, ''), (99000002, 19019, 990101, '');
INSERT INTO $C.character_inventory (guid, bag, slot, item) VALUES (990101, 0, 0, 99000001), (990101, 0, 15, 99000002);
INSERT INTO $C.character_skills (guid, skill, value, max) VALUES (990101, 186, 300, 300), (990101, 164, 285, 300);
SQL
  web <<SQL
UPDATE $WB.account_profile SET rules_accepted_version = '0' WHERE account_id = ${ID[OLD]};
UPDATE $WB.account_profile SET armory_visibility = 'hidden' WHERE account_id = ${ID[SHY]};
INSERT INTO $WB.hidden_character (guid, account_id) VALUES (990103, ${ID[PLAYER]});
SQL
  echo "fixtures: seeded BBWTEST accounts ${ID[*]} + 6 characters, 2 guilds"
}

cmd_cleanup() {
  # bb_web first (needs the account ids), then the core rows (bb_api has no DELETE on the core schemas)
  web <<SQL
DELETE FROM $WB.session WHERE account_id IN ($ACCTS);
DELETE FROM $WB.feed_token WHERE account_id IN ($ACCTS);
DELETE FROM $WB.email_token WHERE account_id IN ($ACCTS);
DELETE FROM $WB.account_profile WHERE account_id IN ($ACCTS);
DELETE FROM $WB.hidden_character WHERE account_id IN ($ACCTS) OR ($GUIDS);
DELETE FROM $WB.audit_log WHERE account_id IN ($ACCTS) OR (account_id IS NULL AND detail LIKE 'BBWTEST%');
DELETE FROM $WB.registration WHERE username LIKE 'BBWTEST%';
SQL
  core <<SQL
DELETE FROM $C.character_inventory WHERE $GUIDS;
DELETE FROM $C.character_skills WHERE $GUIDS;
DELETE FROM $C.item_instance WHERE $ITEMS;
DELETE FROM $C.guild_member WHERE $GUILDS OR $GUIDS;
DELETE FROM $C.guild_rank WHERE $GUILDS;
DELETE FROM $C.guild WHERE $GUILDS;
DELETE FROM $C.characters WHERE ($GUIDS) OR account IN ($ACCTS);
DELETE FROM $A.realmcharacters WHERE acctid IN ($ACCTS);
DELETE FROM $A.account_access WHERE id IN ($ACCTS);
DELETE FROM $A.account_banned WHERE id IN ($ACCTS);
DELETE FROM $A.account WHERE username LIKE 'BBWTEST%';
SQL
  echo "fixtures: cleanup done"
}

cmd_check() {
  core -e "SELECT 'bb_auth.account BBWTEST%', COUNT(*) FROM $A.account WHERE username LIKE 'BBWTEST%'
    UNION ALL SELECT 'bb_characters.characters (synthetic)', COUNT(*) FROM $C.characters WHERE $GUIDS
    UNION ALL SELECT 'bb_characters.guild (synthetic)', COUNT(*) FROM $C.guild WHERE $GUILDS
    UNION ALL SELECT 'bb_characters.item_instance (synthetic)', COUNT(*) FROM $C.item_instance WHERE $ITEMS"
  web -e "SELECT 'bb_web.registration BBWTEST%', COUNT(*) FROM $WB.registration WHERE username LIKE 'BBWTEST%'
    UNION ALL SELECT 'bb_web.hidden_character (synthetic)', COUNT(*) FROM $WB.hidden_character WHERE $GUIDS
    UNION ALL SELECT 'bb_web.session/profile of missing accounts', (SELECT COUNT(*) FROM $WB.session s LEFT JOIN $A.account a ON a.id = s.account_id WHERE a.id IS NULL) + (SELECT COUNT(*) FROM $WB.account_profile p LEFT JOIN $A.account a ON a.id = p.account_id WHERE a.id IS NULL)"
  core -e "SELECT CONCAT('remaining accounts: ', GROUP_CONCAT(username ORDER BY id)) FROM $A.account"
}

case "${1:-}" in
  seed) cmd_seed ;;
  cleanup) cmd_cleanup ;;
  check) cmd_check ;;
  *) echo "usage: $0 seed|cleanup|check" >&2; exit 2 ;;
esac
