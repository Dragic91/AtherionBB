<#
.SYNOPSIS
  Start the Bronzebeard private update feed (Caddy) on this PC. LAUNCHER.md section 5.

.DESCRIPTION
  Serves -FeedRoot (default E:\Bronzebeard\feed) on 127.0.0.1 and, unless -LoopbackOnly, on the
  LAN address of this PC, port -Port (default 8380). Never binds 0.0.0.0.
  Feed tokens issued by bb-api at launcher login (P16.5) are checked by Caddy forward_auth against
  -Api (default 127.0.0.1:8095, /v1/feed/authorize). Static device tokens (owner bootstrap, and the
  fallback while bb-api is down): E:\Bronzebeard\secrets\feed-tokens.env, one "device=token" per line
  (token: 32-128 chars of A-Z a-z 0-9 _ -; the file is optional). Revoke a device by deleting its
  line and restarting.
  The Caddy token matcher is generated from that file into E:\Bronzebeard\secrets\feed-tokens.caddy
  (outside the repo). Access log: E:\Bronzebeard\feed-logs\access.log (no query strings, no
  Authorization header).

.EXAMPLE
  .\start-feed.ps1 -NewToken main-pc          # add a device token and print it once
  .\start-feed.ps1                            # foreground (Ctrl+C stops)
  .\start-feed.ps1 -Background                # detached; -Stop ends it
  .\start-feed.ps1 -LoopbackOnly -Background
#>
[CmdletBinding()]
param(
  [string] $FeedRoot = "E:\Bronzebeard\feed",
  [int]    $Port = 8380,
  [string] $LanIp = "auto",
  [switch] $LoopbackOnly,
  [string] $Caddy = "E:\Bronzebeard\tools\caddy\v2.11.7\caddy.exe",
  [string] $CaddySha256 = "5F93A9BD555F3AAC9D33AF2756BA14B3519D8CCA4FFD55256BDAEAB444C9DB2A",
  [string] $TokensEnv = "E:\Bronzebeard\secrets\feed-tokens.env",
  [string] $LogDir = "E:\Bronzebeard\feed-logs",
  [string] $Api = "127.0.0.1:8095",
  [string] $NewToken = "",
  [switch] $Background,
  [switch] $Stop
)
$ErrorActionPreference = "Stop"
$secrets = Split-Path $TokensEnv -Parent
$pidFile = Join-Path $LogDir "caddy.pid"

if ($Stop) {
  if (Test-Path $pidFile) {
    $p = Get-Process -Id ([int](Get-Content $pidFile)) -ErrorAction SilentlyContinue
    if ($p -and $p.Path -eq (Resolve-Path $Caddy).Path) { Stop-Process -Id $p.Id; Write-Host "[feed] stopped pid $($p.Id)" }
    Remove-Item $pidFile -Force
  } else { Write-Host "[feed] not running (no pid file)" }
  return
}

if ($NewToken) {
  if ($NewToken -notmatch '^[a-z0-9][a-z0-9._-]{0,31}$') { throw "device name must match ^[a-z0-9][a-z0-9._-]{0,31}$" }
  New-Item -ItemType Directory -Force $secrets | Out-Null
  if ((Test-Path $TokensEnv) -and (Select-String -Path $TokensEnv -Pattern "^$([regex]::Escape($NewToken))=" -Quiet)) { throw "device '$NewToken' already has a token" }
  $bytes = New-Object byte[] 32
  [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  $tok = [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
  Add-Content -Path $TokensEnv -Value "$NewToken=$tok" -Encoding ASCII
  Write-Host "[feed] token for '$NewToken' (shown once; paste it into the launcher settings):"
  Write-Host $tok
  return
}

# --- checks
if (-not (Test-Path $Caddy)) { throw "Caddy not found at $Caddy (see server\feed\README.md)" }
$h = (Get-FileHash -Algorithm SHA256 $Caddy).Hash
if ($h -ne $CaddySha256) { throw "caddy.exe hash $h does not match the pinned $CaddySha256" }
if (-not (Test-Path (Join-Path $FeedRoot "channels"))) { Write-Warning "$FeedRoot has no channels\ yet (nothing published)" }
if ($Api -notmatch '^(127\.0\.0\.1|localhost):\d{1,5}$') { throw "-Api must be a loopback host:port (bb-api listens on 127.0.0.1:8095)" }

$tokens = @()
foreach ($line in $(if (Test-Path $TokensEnv) { Get-Content $TokensEnv } else { @() })) {
  $t = $line.Trim()
  if (-not $t -or $t.StartsWith('#')) { continue }
  if ($t -notmatch '^([a-z0-9][a-z0-9._-]{0,31})=([A-Za-z0-9_-]{32,128})$') { throw "bad line in $TokensEnv (expected device=token)" }
  $tokens += $Matches[2]
}
if (-not $tokens) { Write-Warning "no static device tokens in ${TokensEnv} - only feed tokens issued by bb-api (launcher login) are accepted" }
# repeated `header` lines for one field inside one set are OR-ed by Caddy; requests that match @needs_token go to
# bb-api (forward_auth /v1/feed/authorize), so a static device token skips the API (owner bootstrap / API down)
$matcher = "@needs_token {`n`tnot path /launcher/* /news/* /keys/*`n"
if ($tokens) {
  $lines = ($tokens | ForEach-Object { "`t`theader Authorization `"Bearer $_`"" }) -join "`n"
  $matcher += "`tnot {`n$lines`n`t}`n"
}
$matcher += "}`n"
$tokCaddy = Join-Path $secrets "feed-tokens.caddy"
[IO.File]::WriteAllText($tokCaddy, $matcher, [Text.Encoding]::ASCII)

$bind = @("127.0.0.1")
if (-not $LoopbackOnly) {
  if ($LanIp -eq "auto") {
    $LanIp = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object {
        $_.IPAddress -match '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)' -and $_.InterfaceAlias -notmatch 'vEthernet|WSL|Loopback'
      } | Select-Object -First 1).IPAddress
  }
  if ($LanIp) {
    if ($LanIp -notmatch '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.|100\.)') { throw "$LanIp is not a private LAN/tailnet address; refusing to bind it" }
    $bind += $LanIp
  }
}
New-Item -ItemType Directory -Force $LogDir | Out-Null

$env:BB_FEED_ROOT = $FeedRoot
$env:BB_FEED_PORT = "$Port"
$env:BB_FEED_BIND = $bind -join ' '
$env:BB_FEED_TOKENS = $tokCaddy
$env:BB_FEED_API = $Api
$env:BB_FEED_LOG = Join-Path $LogDir "access.log"
$conf = Join-Path $PSScriptRoot "Caddyfile"

$ErrorActionPreference = "Continue"   # native stderr must not throw in Windows PowerShell 5.1
$v = & $Caddy validate --config $conf --adapter caddyfile 2>&1
$ErrorActionPreference = "Stop"
if ($LASTEXITCODE -ne 0) { $v | ForEach-Object { "$_" } | Select-Object -Last 10; throw "Caddyfile invalid" }
Write-Host "[feed] serving $FeedRoot on $($bind | ForEach-Object { "http://$($_):$Port/" }) ($($tokens.Count) static device token(s); feed tokens checked by bb-api at $Api)"

if ($Background) {
  if (Test-Path $pidFile) {
    $running = Get-Process -Id ([int](Get-Content $pidFile)) -ErrorAction SilentlyContinue
    if ($running -and $running.Path -eq (Resolve-Path $Caddy).Path) {
      Write-Host "[feed] already running in background, pid $($running.Id)"
      return
    }
  }
  $p = Start-Process -FilePath $Caddy -ArgumentList @("run", "--config", "`"$conf`"", "--adapter", "caddyfile") `
    -WindowStyle Hidden -PassThru -RedirectStandardError (Join-Path $LogDir "caddy.err.log") -RedirectStandardOutput (Join-Path $LogDir "caddy.out.log")
  Set-Content -Path $pidFile -Value $p.Id -Encoding ASCII
  Start-Sleep -Milliseconds 800
  if ($p.HasExited) { Get-Content (Join-Path $LogDir "caddy.err.log") -Tail 20; throw "caddy exited ($($p.ExitCode))" }
  Write-Host "[feed] running in background, pid $($p.Id) (stop: .\start-feed.ps1 -Stop)"
} else {
  & $Caddy run --config $conf --adapter caddyfile
}
