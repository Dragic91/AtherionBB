<#
.SYNOPSIS
  Windows wrapper for bb-publish (LAUNCHER.md §4.1). Builds the publisher in release mode on first
  use and forwards every argument. Keys live in E:\Bronzebeard\secrets\signing\ (never in the repo).
.EXAMPLE
  .\publish.ps1 build releases\1.0.0.toml --feed E:\Bronzebeard\feed --dry-run
  .\publish.ps1 build releases\1.0.0.toml --feed E:\Bronzebeard\feed --key E:\Bronzebeard\secrets\signing\bb-feed-2026a.key.json --mpqcli E:\Bronzebeard\tools\mpqcli\v0.12.0\mpqcli.exe
  .\publish.ps1 verify --feed E:\Bronzebeard\feed --keys ..\..\launcher\keys\feed-keys.pub.json --deep
.EXAMPLE
  # pre-download (LAUNCHER.md 3.13): schedule, then move the channel pointer at/after go-live, or cancel
  .\publish.ps1 build releases\1.1.0.toml --feed E:\Bronzebeard\feed --key E:\Bronzebeard\secrets\signing\bb-feed-2026a.key.json --go-live 2026-11-20T19:00:00+01:00
  .\publish.ps1 go-live --feed E:\Bronzebeard\feed
  .\publish.ps1 unschedule --feed E:\Bronzebeard\feed --channel test
#>
$ErrorActionPreference = 'Stop'
$launcher = Resolve-Path (Join-Path $PSScriptRoot '..\..\launcher')
$exe = Join-Path $launcher 'target\release\bb-publish.exe'
$cargoBin = Join-Path $env:USERPROFILE '.cargo\bin'
if (Test-Path $cargoBin) { $env:PATH = "$cargoBin;$env:PATH" }
if (-not (Test-Path $exe) -or $env:BB_PUBLISH_REBUILD) {
    Push-Location $launcher
    try {
        cmd /c "cargo build --release --locked -p bb-publish 2>&1"   # stderr merged: PowerShell 5.1 would throw on cargo progress lines
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    } finally { Pop-Location }
}
& $exe @args
exit $LASTEXITCODE
