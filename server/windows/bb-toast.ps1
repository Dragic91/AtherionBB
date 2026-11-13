# Show one Windows toast for a Bronzebeard alert (called from WSL by server/scripts/lib/ops.sh bb_alert when
# BB_ALERT_TOAST=1). Title/text come from the environment (BB_TOAST_TITLE / BB_TOAST_TEXT, passed through WSLENV),
# so no quoting crosses the WSL/Windows boundary.
#   -DryRun  build the toast but do not show it (self-test)
param([switch]$DryRun)
$ErrorActionPreference = 'Stop'
$title = if ($env:BB_TOAST_TITLE) { $env:BB_TOAST_TITLE } else { 'Bronzebeard' }
$text  = if ($env:BB_TOAST_TEXT)  { $env:BB_TOAST_TEXT }  else { '(no text)' }

[void][Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
$xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$nodes = $xml.GetElementsByTagName('text')
[void]$nodes.Item(0).AppendChild($xml.CreateTextNode($title))
[void]$nodes.Item(1).AppendChild($xml.CreateTextNode($text))
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
if ($DryRun) { Write-Output "toast built (dry run): $title | $text"; exit 0 }
# Windows PowerShell's own AppUserModelID: a toast needs a registered app id to be shown.
$appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)
