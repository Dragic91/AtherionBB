#!/usr/bin/env bash
# Plan P6.2 — write the Bronzebeard realmlist row and its realm card into the auth DB.
# Re-run after changing REALM_NAME / REALM_ADDRESS / ports, then restart the authserver.
source "$(dirname "$0")/common.sh"
need mysql

for v in REALM_ID REALM_NAME REALM_ADDRESS WORLD_PORT CARD_ID CARD_DESC_SPELL; do
  [[ -n "${!v:-}" ]] || die "$v is empty in bronzebeard.env"
done
[[ "$REALM_NAME" != *"'"* && "$REALM_NAME" != *"!"* ]] || die "REALM_NAME may not contain ' or !"
[[ "$REALM_ID" =~ ^[0-9]+$ && "$CARD_ID" =~ ^[0-9]+$ && "$WORLD_PORT" =~ ^[0-9]+$ && "$CARD_DESC_SPELL" =~ ^[0-9]+$ ]] \
  || die "REALM_ID, CARD_ID, WORLD_PORT and CARD_DESC_SPELL must be numbers"
[[ "$REALM_ID" != "$CARD_ID" ]] || die "CARD_ID must differ from REALM_ID"

sed -e "s#@REALM_ID@#$REALM_ID#g" -e "s#@REALM_NAME@#$REALM_NAME#g" \
    -e "s#@REALM_ADDRESS@#$REALM_ADDRESS#g" -e "s#@WORLD_PORT@#$WORLD_PORT#g" \
    -e "s#@CARD_ID@#$CARD_ID#g" -e "s#@CARD_DESC_SPELL@#$CARD_DESC_SPELL#g" \
    "$SERVER_DIR/sql/realmlist.sql.template" | bb_mysql --table --column-names "$DB_AUTH"

log "realmlist written. Restart the authserver (61-stop.sh && 60-start.sh) so the client sees it."
