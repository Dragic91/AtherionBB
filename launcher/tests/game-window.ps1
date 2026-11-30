<#
.SYNOPSIS
  T-LAUNCH helper: capture, click and type into ONE window (the game or the launcher) by process name.
  Captures use PrintWindow on that window only (never the rest of the screen).
.EXAMPLE
  game-window.ps1 -Process Ascension -Shot out.png
  game-window.ps1 -Process Ascension -ClickX 0.5 -ClickY 0.6          # fractions of the client area
  game-window.ps1 -Process Ascension -ClickX 0.5 -ClickY 0.6 -Right   # right-click (talk to an NPC, open a chest)
  game-window.ps1 -Process Ascension -TypeEnv BBL_ACCOUNT              # types the value of an env var (never printed)
  game-window.ps1 -Process Ascension -Keys "{ENTER}"
  game-window.ps1 -Process Ascension -Close                           # WM_CLOSE (CloseMainWindow)
  game-window.ps1 -Process Atherion -Shot out.png                     # the 64-bit client (D-042): same switches
#>
param(
  [Parameter(Mandatory)] [string] $Process,
  [string] $Shot = "",
  [double] $ClickX = -1,
  [double] $ClickY = -1,
  [string] $TypeEnv = "",
  [string] $Keys = "",
  [switch] $Right,
  [switch] $Close,
  [switch] $Info
)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing, System.Windows.Forms
Add-Type @"
using System; using System.Runtime.InteropServices;
public static class W {
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
  [StructLayout(LayoutKind.Sequential)] public struct POINT { public int X, Y; }
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref POINT p);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint dx, uint dy, uint d, UIntPtr e);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
}
"@
[W]::SetProcessDPIAware() | Out-Null
$p = Get-Process $Process -ErrorAction Stop | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
if (-not $p) { throw "no window for $Process" }
$h = $p.MainWindowHandle
$cr = New-Object W+RECT; [W]::GetClientRect($h, [ref]$cr) | Out-Null
$o = New-Object W+POINT; [W]::ClientToScreen($h, [ref]$o) | Out-Null
$cw = $cr.R - $cr.L; $ch = $cr.B - $cr.T
if ($Info) { "pid $($p.Id) title '$($p.MainWindowTitle)' client ${cw}x${ch} at $($o.X),$($o.Y)" }
if ($Shot) {
  $wr = New-Object W+RECT; [W]::GetWindowRect($h, [ref]$wr) | Out-Null
  $bmp = New-Object Drawing.Bitmap ($wr.R - $wr.L), ($wr.B - $wr.T)
  $g = [Drawing.Graphics]::FromImage($bmp); $hdc = $g.GetHdc()
  [W]::PrintWindow($h, $hdc, 2) | Out-Null   # PW_RENDERFULLCONTENT (DirectX content)
  $g.ReleaseHdc($hdc); $g.Dispose()
  # crop to the client area (drop the frame), so the image is the window content only
  $cx = $o.X - $wr.L; $cy = $o.Y - $wr.T
  $crop = $bmp.Clone((New-Object Drawing.Rectangle $cx, $cy, $cw, $ch), $bmp.PixelFormat)
  $crop.Save($Shot, [Drawing.Imaging.ImageFormat]::Png); $crop.Dispose(); $bmp.Dispose()
  "shot $Shot (${cw}x${ch}, window only)"
}
if ($ClickX -ge 0 -or $TypeEnv -or $Keys) { [W]::ShowWindow($h, 9) | Out-Null; [W]::SetForegroundWindow($h) | Out-Null; Start-Sleep -Milliseconds 300 }
if ($ClickX -ge 0) {
  [W]::SetCursorPos([int]($o.X + $cw * $ClickX), [int]($o.Y + $ch * $ClickY)) | Out-Null
  Start-Sleep -Milliseconds 120
  $down, $up = if ($Right) { 0x8, 0x10 } else { 0x2, 0x4 }
  [W]::mouse_event($down, 0, 0, 0, [UIntPtr]::Zero); Start-Sleep -Milliseconds 60; [W]::mouse_event($up, 0, 0, 0, [UIntPtr]::Zero)
  Start-Sleep -Milliseconds 250
  "clicked $ClickX,$ClickY"
}
if ($TypeEnv) {
  $v = [Environment]::GetEnvironmentVariable($TypeEnv)
  if (-not $v) { throw "env $TypeEnv empty" }
  $esc = ($v.ToCharArray() | ForEach-Object { if ("+^%~(){}[]".Contains($_)) { "{$_}" } else { "$_" } }) -join ""
  [Windows.Forms.SendKeys]::SendWait($esc)
  "typed $TypeEnv ($($v.Length) chars)"
}
if ($Keys) { [Windows.Forms.SendKeys]::SendWait($Keys); "keys $Keys" }
if ($Close) { $p.CloseMainWindow() | Out-Null; "WM_CLOSE sent to pid $($p.Id)" }
