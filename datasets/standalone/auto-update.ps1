# Daily update of this folder, run by the Windows task "nfl-data-update". It only touches this folder.
#   Set up the task (once):  powershell -ExecutionPolicy Bypass -File auto-update.ps1 -Register
#   Remove it:               Unregister-ScheduledTask nfl-data-update
# last-update.txt says when it last ran and whether it worked; update-log.txt keeps the details.
param([switch]$Register, [string]$At = "12:32", [int]$RetryMinutes = 5)
$here = $PSScriptRoot
$task = "nfl-data-update"

if ($Register) {
    $run = "--headless powershell.exe -NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$here\auto-update.ps1`""
    $action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\conhost.exe" -Argument $run -WorkingDirectory $here
    $trigger = New-ScheduledTaskTrigger -Daily -At $At
    # A start missed while the PC was off runs as soon as the PC is back on.
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 45)
    Register-ScheduledTask -TaskName $task -Action $action -Trigger $trigger -Settings $settings -Force `
        -Description "Updates the NFL data library in $here once a day. Not connected to any forecast." | Select-Object TaskName, State
    exit 0
}

Set-Location $here
$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$log = "$here\update-log.txt"
foreach ($try in 1..3) {
    $lines = @(& "$here\packages\python\Scripts\python.exe" "$here\datasets.py" update 2>&1 | ForEach-Object { "$_" })
    $code = $LASTEXITCODE
    $now = Get-Date -Format "yyyy-MM-dd HH:mm"
    Add-Content $log (@("== $now, try $try, exit code $code") + $lines) -Encoding utf8
    if ($code -eq 0) { break }
    if ($try -lt 3) { Start-Sleep -Seconds (60 * $RetryMinutes) }        # the connection may not be up yet
}
$missing = @($lines | Where-Object { $_ -match "no file found at the source" })
$changed = ($lines | Where-Object { $_ -match "files published" } | Select-Object -First 1)
$state = if ($code -ne 0) { "FAILED. The files here are from an earlier update. See update-log.txt." }
         elseif ($missing) { "Worked, but some files were not found at the source:`r`n" + ($missing -join "`r`n") }
         else { "Worked." }
$note = "$here\last-update.txt"
$worked = if ($code -eq 0) { "Last worked: $now" }
          elseif (Test-Path $note) { Get-Content $note -Encoding utf8 | Where-Object { $_ -like "Last worked:*" } | Select-Object -First 1 }
Set-Content $note @(@("Last tried: $now", $worked, $state, $changed) | Where-Object { $_ }) -Encoding utf8
Set-Content $log (Get-Content $log -Encoding utf8 -Tail 1000) -Encoding utf8
exit $code
