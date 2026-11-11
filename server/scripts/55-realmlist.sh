#!/usr/bin/env bash
# Plan P6.2 — write the Bronzebeard realmlist row into the auth DB (the card comes from RealmCards.* in authserver.conf).
# Re-run after changing REALM_NAME / REALM_ADDRESS / ports, then restart the authserver.
source "$(dirname "$0")/common.sh"
need mysql

for v in REALM_ID REALM_NAME REALM_ADDRESS WORLD_PORT; do
  [[ -n "${!v:-}" ]] || die "$v is empty in bronzebeard.env"
done
[[ "$REALM_NAME" != *"'"* && "$REALM_NAME" != *"!"* ]] || die "REALM_NAME may not contain ' or !"
(( ${#REALM_NAME} <= 32 )) || die "REALM_NAME is longer than realmlist.name varchar(32)"
[[ "$REALM_ID" =~ ^[0-9]+$ && "$WORLD_PORT" =~ ^[0-9]+$ ]] || die "REALM_ID and WORLD_PORT must be numbers"

sed -e "s#@REALM_ID@#$REALM_ID#g" -e "s#@REALM_NAME@#$REALM_NAME#g" \
    -e "s#@REALM_ADDRESS@#$REALM_ADDRESS#g" -e "s#@WORLD_PORT@#$WORLD_PORT#g" \
    "$SERVER_DIR/sql/realmlist.sql.template" | bb_mysql --table --column-names "$DB_AUTH"

log "realmlist written. Restart the authserver (61-stop.sh && 60-start.sh) so the client sees it."
