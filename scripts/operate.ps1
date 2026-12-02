# Scheduled entry point (Windows). Runs one operation cycle; safe to call every 30 minutes.
# Register with Task Scheduler only after reviewing: see docs/operations.md.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
$env:NEXT_TELEMETRY_DISABLED = "1"
Set-Location $root
# The GitHub CLI token lives in Windows Credential Manager; expose it to gh and to git's gh credential helper
# (the task's session may not see gh's hosts.yml). Nothing is written to disk.
try { $tok = & gh auth token 2>$null; if ($LASTEXITCODE -eq 0 -and $tok) { $env:GH_TOKEN = $tok.Trim() } } catch { }
# Never block an unattended run on an interactive credential prompt.
$env:GIT_TERMINAL_PROMPT = "0"
$env:GCM_INTERACTIVE = "never"
& "$root\.venv\Scripts\python.exe" -m nflcast operate
$opExit = $LASTEXITCODE
# Private trial P1 (user 2026-12-02; research only, never published): record the frozen trial lines in the background.
# Detached, so it can never block or delay a cycle; it records only every 3 h or near a lock and logs to private_trial/.
try {
    if (Test-Path "$root\private_trial\artifacts\manifest.json") {
        Start-Process -FilePath "$root\.venv\Scripts\python.exe" -ArgumentList "reports\research\private_trial\record_p1.py" `
            -WorkingDirectory $root -WindowStyle Hidden | Out-Null
    }
} catch { }
exit $opExit
