# One scripted session: clean logs, start, log in as BBPLAYER, pick realm if shown, enter world, screenshots, save logs.
param([string]$tag, [switch]$EnterWorld)
$ErrorActionPreference = 'Stop'
$c = 'E:\Bronzebeard\work\z03\client-test'; $t = 'E:\Bronzebeard\work\z03\tools\wowctl.ps1'; $s = 'E:\Bronzebeard\work\z03\shots'
function W($a, $b, $d) { powershell -NoProfile -ExecutionPolicy Bypass -File $t $a $b $d }
W stop | Out-Null; Start-Sleep 3
Remove-Item -Recurse -Force "$c\Logs", "$c\Errors" -ErrorAction SilentlyContinue
$pw = (Select-String -Path 'E:\Bronzebeard\secrets\game-accounts.txt' -Pattern 'BBPLAYER\s*/\s*(\S+)').Matches[0].Groups[1].Value
W start | Out-Null; Start-Sleep 25; W shot "$s\$tag-1-login.png"
W click 640 418 | Out-Null; W key '^a' | Out-Null; W type 'BBPLAYER' | Out-Null; W click 640 509 | Out-Null; W type $pw | Out-Null; W key '{ENTER}' | Out-Null
Start-Sleep 15; W shot "$s\$tag-2-after-login.png"
W click 640 637 | Out-Null; Start-Sleep 12; W shot "$s\$tag-3-charselect.png"
if ($EnterWorld) {
  W key '{ENTER}' | Out-Null; Start-Sleep 45; W shot "$s\$tag-4-world.png"
  W key '{ENTER}' | Out-Null; W type '/logout' | Out-Null; W key '{ENTER}' | Out-Null; Start-Sleep 25; W shot "$s\$tag-5-logout.png"
}
W stop | Out-Null; Start-Sleep 3
New-Item -ItemType Directory -Force "E:\Bronzebeard\work\z03\logs\$tag" | Out-Null
Copy-Item "$c\Logs\*" "E:\Bronzebeard\work\z03\logs\$tag\" -ErrorAction SilentlyContinue
"session $tag done"
