<#
.SYNOPSIS
  Local CI for the Bronzebeard launcher (LAUNCHER.md §6.5): UI install/check/build, cargo fmt --check,
  clippy -D warnings, workspace tests (with the apply failpoints), cargo deny when installed.
.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File launcher\ci.ps1 > ci.txt
  Ends with "CI: PASSED" (exit 0) or "CI: FAILED at <step>" (exit 1).
#>
param([switch]$SkipUi)

$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
$cargoBin = Join-Path $env:USERPROFILE '.cargo\bin'
if (Test-Path $cargoBin) { $env:PATH = "$cargoBin;$env:PATH" }
$env:CARGO_TERM_COLOR = 'never'
$env:NO_COLOR = '1'
$started = Get-Date

function Run([string]$Name, [string]$CmdLine, [string]$Dir = $PSScriptRoot) {
    Write-Output ""
    Write-Output "=== $Name"
    Write-Output "> $CmdLine"
    $sw = [Diagnostics.Stopwatch]::StartNew()
    Push-Location -LiteralPath $Dir
    # cmd /c merges stderr into stdout so the transcript is plain text (PowerShell 5.1 safe)
    cmd /c "$CmdLine 2>&1"
    $code = $LASTEXITCODE
    Pop-Location
    Write-Output ("--- {0}: exit {1} in {2:n0} s" -f $Name, $code, $sw.Elapsed.TotalSeconds)
    if ($code -ne 0) {
        Write-Output ""
        Write-Output "CI: FAILED at $Name"
        exit 1
    }
}

Write-Output ("Bronzebeard launcher CI - {0:u}" -f $started.ToUniversalTime())
Run 'toolchain' 'cargo --version && rustc --version && node --version && npm --version'

if (-not $SkipUi) {
    $ui = Join-Path $PSScriptRoot 'ui'
    Run 'ui: npm ci' 'npm ci --no-audit --no-fund' $ui
    Run 'ui: svelte-check' 'npm run check' $ui
    Run 'ui: build' 'npm run build' $ui
}

Run 'cargo fmt --check' 'cargo fmt --all -- --check'
Run 'cargo clippy -D warnings' 'cargo clippy --workspace --all-targets --features bb-update/failpoints --locked -- -D warnings'
Run 'cargo test' 'cargo test --workspace --features bb-update/failpoints --locked'

$deny = Get-Command cargo-deny -ErrorAction SilentlyContinue
if ($deny) {
    Run 'cargo deny' 'cargo deny check'
} else {
    Write-Output ""
    Write-Output "=== cargo deny"
    Write-Output "--- SKIPPED: cargo-deny is not installed (see IMPLEMENTATION-NOTES.md)"
}

Write-Output ""
Write-Output ("CI: PASSED in {0:n0} s" -f ((Get-Date) - $started).TotalSeconds)
exit 0
