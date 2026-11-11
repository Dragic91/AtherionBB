<#
  Tiny driver for the Z03 test client: start, screenshot (cropped to the client area), type, click, stop.
  Usage: wowctl.ps1 start|shot <png>|type <text>|key <sendkeys>|click <x> <y>  (x,y relative to client area)|stop
#>
param([string]$cmd, [string]$a1, [string]$a2)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing, System.Windows.Forms
if (-not ('Z03.W' -as [type])) {
Add-Type -Namespace Z03 -Name W -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool SetForegroundWindow(System.IntPtr h);
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool ShowWindow(System.IntPtr h, int c);
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool GetClientRect(System.IntPtr h, out RECT r);
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool ClientToScreen(System.IntPtr h, ref POINT p);
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern void mouse_event(uint f, uint x, uint y, uint d, System.UIntPtr e);
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern System.IntPtr GetForegroundWindow();
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern void keybd_event(byte v, byte s, uint f, System.UIntPtr e);
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool BringWindowToTop(System.IntPtr h);
public struct RECT { public int L, T, R, B; }
public struct POINT { public int X, Y; }
'@
}
[Z03.W]::SetProcessDPIAware() | Out-Null
$root = 'E:\Bronzebeard\work\z03\client-test'
function Get-Wnd {
  $p = Get-Process -Name Ascension -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$root*" -and $_.MainWindowHandle -ne 0 } | Select-Object -First 1
  if (-not $p) { throw 'test client window not found' }
  return $p.MainWindowHandle
}
function Get-Client($h) {
  $r = New-Object Z03.W+RECT; [Z03.W]::GetClientRect($h, [ref]$r) | Out-Null
  $pt = New-Object Z03.W+POINT; [Z03.W]::ClientToScreen($h, [ref]$pt) | Out-Null
  return @{ X = $pt.X; Y = $pt.Y; W = $r.R - $r.L; H = $r.B - $r.T }
}
function Focus($h) {
  for ($i = 0; $i -lt 5; $i++) {
    [Z03.W]::ShowWindow($h, 9) | Out-Null
    [Z03.W]::keybd_event(0x12, 0, 0, [UIntPtr]::Zero); [Z03.W]::keybd_event(0x12, 0, 2, [UIntPtr]::Zero)
    [Z03.W]::BringWindowToTop($h) | Out-Null; [Z03.W]::SetForegroundWindow($h) | Out-Null
    Start-Sleep -Milliseconds 500
    if ([Z03.W]::GetForegroundWindow() -eq $h) { return }
  }
  throw 'could not bring the test client to the foreground; no input sent'
}
switch ($cmd) {
  'start' { Start-Process -FilePath "$root\Ascension.exe" -WorkingDirectory $root; 'started' }
  'shot' {
    $h = Get-Wnd; Focus $h; $c = Get-Client $h
    $bmp = New-Object System.Drawing.Bitmap $c.W, $c.H
    $g = [System.Drawing.Graphics]::FromImage($bmp); $g.CopyFromScreen($c.X, $c.Y, 0, 0, $bmp.Size); $g.Dispose()
    $bmp.Save($a1, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose(); "saved $a1 ($($c.W)x$($c.H))"
  }
  'type' { $h = Get-Wnd; Focus $h; [System.Windows.Forms.SendKeys]::SendWait($a1); 'typed' }
  'key' { $h = Get-Wnd; Focus $h; [System.Windows.Forms.SendKeys]::SendWait($a1); 'key' }
  'click' {
    $h = Get-Wnd; Focus $h; $c = Get-Client $h
    [Z03.W]::SetCursorPos($c.X + [int]$a1, $c.Y + [int]$a2) | Out-Null; Start-Sleep -Milliseconds 150
    [Z03.W]::mouse_event(2, 0, 0, 0, [UIntPtr]::Zero); Start-Sleep -Milliseconds 60; [Z03.W]::mouse_event(4, 0, 0, 0, [UIntPtr]::Zero); 'clicked'
  }
  'stop' { Get-Process -Name Ascension -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$root*" } | Stop-Process -Force; 'stopped' }
}
