# Создаёт ярлык "Суфлёр" на рабочем столе -> run_sufler.bat
# Запуск: powershell -ExecutionPolicy Bypass -File make_desktop_shortcut.ps1
$bat = Join-Path $PSScriptRoot "run_sufler.bat"
$desktop = [Environment]::GetFolderPath("Desktop")
$lnk = Join-Path $desktop "Суфлёр.lnk"
$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut($lnk)
$sc.TargetPath = $bat
$sc.WorkingDirectory = $PSScriptRoot
$sc.Description = "Суфлёр офлайн — запуск"
$sc.Save()
Write-Host "Готово: $lnk"
