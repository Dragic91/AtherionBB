<#
.SYNOPSIS
  P16.6 in-app live test helper: a disposable core account BBLTEST<6 digits> (+ one offline test character) for driving
  the real launcher app against the running bb-api, and the cleanup that removes every row again.

.DESCRIPTION
  setup   : makes BBLTEST<6 digits> with a random 12-character password through the worldserver console
            (server/scripts/65-account.sh, gmlevel 1 = PTR/test feed channel; password via WSLENV, never on a command line),
            then inserts ONE offline level-1 dwarf warrior "Bbltest<4 letters>" for it into the characters DB (there is no
            console command that creates a character; the row has only the columns the core needs to list it) and sets
            realmcharacters.numchars. State (names, account id, DPAPI-protected password) goes to -StateFile.
  password: stored DPAPI-protected in the state file (`password`); read it with
            ConvertTo-SecureString $st.password and Marshal.SecureStringToBSTR into $env:BBL_PW, never print it.
  cleanup : ALWAYS safe to re-run: deletes the test character (guarded: account id + name LIKE 'Bbltest%'), every
            account-keyed bb_characters row of that account id (CoA collections, account_data, ...), the bb_web rows
            (session, feed_token, launch_ticket, account_profile, audit_log, email_token, hidden_character), realmcharacters,
            account_access and the account row (guarded: username LIKE 'BBLTEST%'), then checks nothing remains.

.EXAMPLE
  powershell -File launcher\tests\p166-live-account.ps1 setup   -StateFile $env:TEMP\bbl.json
  powershell -File launcher\tests\p166-live-account.ps1 cleanup -StateFile $env:TEMP\bbl.json
#>
[CmdletBinding()]
param(
  [Parameter(Mandatory)][ValidateSet("setup", "cleanup")] [string] $Action,
  [Parameter(Mandatory)] [string] $StateFile
)
$ErrorActionPreference = "Stop"
$serverWsl = "/mnt/e/Bronzebeard/repo/server"
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
function RandInt([int] $max) { $b = New-Object byte[] 4; $rng.GetBytes($b); [BitConverter]::ToUInt32($b, 0) % $max }

function WslScript([string] $body, [string[]] $argv) {
  $tmp = [IO.Path]::Combine([IO.Path]::GetTempPath(), "bb-p166-$PID-$(RandInt 100000).sh")
  [IO.File]::WriteAllText($tmp, ($body -replace "`r`n", "`n"), (New-Object Text.UTF8Encoding $false))
  try {
    $wslPath = (& wsl -- wslpath -u ($tmp -replace '\\', '/')).Trim()
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    $lines = & wsl -- bash $wslPath @argv 2>&1 | ForEach-Object { "$_" }
    $ErrorActionPreference = $prev
    return @{ code = $LASTEXITCODE; lines = $lines }
  } finally { Remove-Item $tmp -Force -ErrorAction SilentlyContinue }
}

$common = @'
set -euo pipefail
cd /mnt/e/Bronzebeard/repo/server
source scripts/common.sh >/dev/null
'@

if ($Action -eq "setup") {
  $name = "BBLTEST{0:D6}" -f (RandInt 1000000)
  $letters = "abcdefghijklmnopqrstuvwxyz"
  $char = "Bbltest" + (-join (1..4 | ForEach-Object { $letters[(RandInt 26)] }))
  $alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
  $pw = -join (1..12 | ForEach-Object { $alphabet[(RandInt $alphabet.Length)] })
  $env:BBL_PW = $pw; $env:WSLENV = "BBL_PW/u"
  $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
  $out = & wsl -- bash -lc "cd $serverWsl && ./scripts/65-account.sh $name `$BBL_PW 1" 2>&1 | ForEach-Object { "$_".Replace($pw, "<password>") }
  $code = $LASTEXITCODE; $ErrorActionPreference = $prev
  Remove-Item Env:\BBL_PW, Env:\WSLENV
  $out | ForEach-Object { Write-Host "  $_" }
  if ($code -ne 0) { throw "65-account.sh failed ($code)" }
  $mk = $common + @'

name="$1"; char="$2"
[[ "$name" =~ ^BBLTEST[0-9]{6}$ && "$char" =~ ^Bbltest[a-z]{4}$ ]] || { echo "refusing $name/$char"; exit 2; }
id="$(bb_mysql -e "SELECT id FROM account WHERE username='$name'" "$DB_AUTH")"
[[ -n "$id" ]] || { echo "no account $name"; exit 3; }
guid="$(bb_mysql -e "SELECT COALESCE(MAX(guid),0)+1 FROM characters" "$DB_CHARS")"
# offline level-1 dwarf warrior in Coldridge Valley (Dun Morogh), only the columns the core needs to list it
bb_mysql -e "INSERT INTO characters (guid, account, name, race, class, gender, level, map, zone, position_x, position_y, position_z, orientation, taximask, innTriggerId, online, at_login) VALUES ($guid, $id, '$char', 3, 1, 0, 1, 0, 1, -6240.32, 331.033, 382.758, 6.17716, '', 0, 0, 0)" "$DB_CHARS"
bb_mysql -e "INSERT INTO realmcharacters (realmid, acctid, numchars) VALUES (1, $id, 1) ON DUPLICATE KEY UPDATE numchars = 1" "$DB_AUTH"
echo "ACCOUNT_ID=$id"; echo "CHAR_GUID=$guid"
'@
  $r = WslScript $mk @($name, $char)
  $r.lines | ForEach-Object { Write-Host "  $_" }
  if ($r.code -ne 0) { throw "character insert failed ($($r.code))" }
  $id = ($r.lines | Where-Object { $_ -match '^ACCOUNT_ID=' }) -replace '^ACCOUNT_ID=', ''
  $guid = ($r.lines | Where-Object { $_ -match '^CHAR_GUID=' }) -replace '^CHAR_GUID=', ''
  $sec = ConvertTo-SecureString $pw -AsPlainText -Force | ConvertFrom-SecureString   # DPAPI, CurrentUser
  @{ account = $name; accountId = [int]$id; character = $char; guid = [int]$guid; password = $sec } | ConvertTo-Json | Set-Content -Encoding utf8 $StateFile
  Write-Host "setup: $name (id $id), character $char (guid $guid); state -> $StateFile (password DPAPI-protected)"
  exit 0
}

# cleanup
$st = if (Test-Path $StateFile) { Get-Content $StateFile -Raw | ConvertFrom-Json } else { $null }
$names = @(); if ($st) { $names = @($st.account) }
$clean = $common + @'

APIPASS="$(grep -E '^BB_API_DB_PASS=' api/api.env | head -1 | cut -d= -f2- | tr -d '"')"
WEB="${BB_API_DB_WEB:-bb_web}"
web() { MYSQL_PWD="$APIPASS" mysql -h"$DB_HOST" -P"$DB_PORT" -u"${BB_API_DB_USER:-bb_api}" --batch --skip-column-names "$@"; }
for name in "$@"; do
  [[ "$name" =~ ^BBLTEST[0-9]{6}$ ]] || { echo "refusing to touch $name"; exit 2; }
  id="$(bb_mysql -e "SELECT id FROM account WHERE username='$name'" "$DB_AUTH")"
  if [[ -n "$id" ]]; then
    n="$(bb_mysql -e "DELETE FROM characters WHERE account=$id AND name LIKE 'Bbltest%'; SELECT ROW_COUNT()" "$DB_CHARS")"; echo "cleanup: $name test characters deleted: $n"
    for t in session feed_token launch_ticket account_profile audit_log email_token hidden_character; do
      n="$(web -e "DELETE FROM $t WHERE account_id=$id; SELECT ROW_COUNT()" "$WEB")"; echo "cleanup: $name bb_web.$t rows deleted: $n"
    done
    # CoA keeps account-wide rows (appearance/vanity collections, account_data, friend migration, ...) that the core's
    # account delete leaves behind: delete every row of this account id in any account-keyed column of bb_characters.
    bb_mysql -e "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema='$DB_CHARS' AND column_name IN ('account','account_id','accountId','acctid','accountid')" | while read -r t c; do
      n="$(bb_mysql -e "DELETE FROM \`$t\` WHERE \`$c\`=$id; SELECT ROW_COUNT()" "$DB_CHARS")"
      if [[ "$n" != "0" ]]; then echo "cleanup: $name bb_characters.$t rows deleted: $n"; fi
    done
    n="$(bb_mysql -e "DELETE FROM realmcharacters WHERE acctid=$id; SELECT ROW_COUNT()" "$DB_AUTH")"; echo "cleanup: $name realmcharacters rows deleted: $n"
    n="$(bb_mysql -e "DELETE FROM account_access WHERE id=$id; SELECT ROW_COUNT()" "$DB_AUTH")"; echo "cleanup: $name account_access rows deleted: $n"
    n="$(bb_mysql -e "DELETE FROM account WHERE id=$id AND username LIKE 'BBLTEST%'; SELECT ROW_COUNT()" "$DB_AUTH")"; echo "cleanup: $name bb_auth.account rows deleted: $n (id $id)"
  else
    echo "cleanup: $name has no bb_auth.account row"
  fi
done
echo "CHECK remaining bb_auth.account LIKE 'BBLTEST%': $(bb_mysql -e "SELECT COUNT(*) FROM account WHERE username LIKE 'BBLTEST%'" "$DB_AUTH")"
echo "CHECK remaining characters LIKE 'Bbltest%': $(bb_mysql -e "SELECT COUNT(*) FROM characters WHERE name LIKE 'Bbltest%'" "$DB_CHARS")"
'@
$r = WslScript $clean $names
$r.lines | ForEach-Object { Write-Host "  $_" }
$left = $r.lines | Where-Object { $_ -match "CHECK remaining" }
$ok = $r.code -eq 0 -and $left.Count -eq 2 -and -not ($left | Where-Object { $_ -notmatch ": 0$" })
if ($ok -and (Test-Path $StateFile)) { Remove-Item $StateFile -Force }
Write-Host "cleanup: $(if ($ok) { 'OK - no BBLTEST account or Bbltest character remains' } else { 'FAILED - check by hand' })"
if (-not $ok) { exit 1 }
