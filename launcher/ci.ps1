<#
.SYNOPSIS
  Local CI for the Bronzebeard launcher (LAUNCHER.md §6.5): UI install/check/build, ui-v3 shop UI tests + axe, cargo fmt --check,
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
    # shared engine bindings first (both UIs import them through the $engine alias)
    $eng = Join-Path $PSScriptRoot 'engine-ts'
    Run 'engine-ts: npm ci' 'npm ci --no-audit --no-fund' $eng
    Run 'engine-ts: tsc' 'npm run check' $eng
    # settings save rules (P16.6 PTR -> Live channel bug)
    Run 'engine-ts: tests' 'npm test' $eng
    $ui = Join-Path $PSScriptRoot 'ui'
    Run 'ui: npm ci' 'npm ci --no-audit --no-fund' $ui
    Run 'ui: svelte-check' 'npm run check' $ui
    Run 'ui: build' 'npm run build' $ui
    # ui-v2 (previous design) keeps building against engine-ts until it is retired
    $ui2 = Join-Path $PSScriptRoot 'ui-v2'
    Run 'ui-v2: npm ci' 'npm ci --no-audit --no-fund' $ui2
    Run 'ui-v2: svelte-check' 'npm run check' $ui2
    Run 'ui-v2: build (real engine)' 'npm run build' $ui2
    # ui-v3 is the UI src-tauri embeds (tauri.conf.json frontendDist; build.rs UI_DIST); its build strips
    # static/client-art and fails if any client-origin art would be bundled (D-032)
    $ui3 = Join-Path $PSScriptRoot 'ui-v3'
    Run 'ui-v3: npm ci' 'npm ci --no-audit --no-fund' $ui3
    Run 'ui-v3: svelte-check' 'npm run check' $ui3
    # P20.16 shop: the mock build drives the shop UI tests (buy, gift, wishlist, badge, keyboard-only purchase, offline,
    # test payment, public build) and the axe check of every page and shop state; the real build below replaces it
    Run 'ui-v3: build:mock (shop tests + axe)' 'npm run build:mock' $ui3
    Run 'ui-v3: shop UI tests (mock /v1/shop)' 'node scripts/shop-test.mjs' $ui3
    Run 'ui-v3: axe (WCAG 2.x A/AA, every page + shop state)' 'node scripts/axe.mjs' $ui3
    Run 'ui-v3: build (real engine, no client art)' 'npm run build' $ui3
}

Run 'cargo fmt --check' 'cargo fmt --all -- --check'
Run 'cargo clippy -D warnings' 'cargo clippy --workspace --all-targets --features bb-update/failpoints --locked -- -D warnings'
Run 'cargo test' 'cargo test --workspace --features bb-update/failpoints --locked'
# the release configuration embeds ui-v3/build: check the embedded asset table holds no client art (D-032)
Run 'cargo test: release bundle has no client art' 'cargo test -p bronzebeard-launcher --lib --features tauri/custom-protocol --locked -- bundle_contains_no_client_art'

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
