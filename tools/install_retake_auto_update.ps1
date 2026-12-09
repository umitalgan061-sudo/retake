# R34: opt-in verified auto-update for the local Retake engine (per user, no elevation).
# Every IntervalMinutes it runs tools\retake_auto_update.py once. A new commit
# is installed only if it is a fast-forward of origin/main, GitHub "Web quality"
# passed on that exact SHA, it was never rolled back here, and the managed
# engine is idle. A photo in progress is never interrupted. If the engine does
# not verify the new quality revision, the previous commit is restored.
param(
    [ValidateSet("Install","Status","Remove","RunNow")][string]$Action = "Install",
    [ValidateRange(15,1440)][int]$IntervalMinutes = 30,
    [switch]$PublishWeb
)
$ErrorActionPreference = "Stop"
$identity = [System.Security.Principal.WindowsIdentity]::GetCurrent()
$taskName = "Retake Auto Update-" + $identity.User.Value
$engineTask = "Retake Local Engine-" + $identity.User.Value
$directory = Join-Path $HOME ".retake"
$configPath = Join-Path $directory "background-config.json"
$statePath = Join-Path $directory "auto-update.json"
$updater = Join-Path $PSScriptRoot "retake_auto_update.py"
$repoRoot = [System.IO.Path]::GetFullPath((Split-Path $PSScriptRoot -Parent)).TrimEnd("\")
$task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue

function Get-EnginePython {
    if (-not (Test-Path -LiteralPath $configPath)) {
        throw "Install the background engine first: .\tools\install_retake_autostart.ps1"
    }
    $cfg = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
    $python = [string]$cfg.python
    if (-not $python -or -not (Test-Path -LiteralPath $python)) { throw "Engine Python not found; reinstall the startup task." }
    $pythonw = Join-Path (Split-Path $python -Parent) "pythonw.exe"
    if (-not (Test-Path -LiteralPath $pythonw)) { throw "pythonw.exe not found next to the engine Python." }
    return @{ python = $python; pythonw = $pythonw }
}

if ($Action -eq "Status") {
    if ($task) {
        $info = Get-ScheduledTaskInfo -TaskName $taskName
        [pscustomobject]@{ Task = $taskName; State = [string]$task.State; LastRun = $info.LastRunTime; NextRun = $info.NextRunTime }
    } else {
        Write-Host "Auto-update is not installed."
    }
    if (Test-Path -LiteralPath $statePath) {
        $py = Get-EnginePython
        & $py.python $updater --status
    }
    return
}
if ($Action -eq "Remove") {
    if ($task) {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
        Write-Host "Auto-update task removed. The engine and its startup task were not changed."
    }
    if (Test-Path -LiteralPath $statePath) {
        $py = Get-EnginePython
        & $py.python $updater --disable
    }
    return
}
if ($Action -eq "RunNow") {
    if (-not $task) { throw "Install auto-update first." }
    Start-ScheduledTask -TaskName $taskName
    Write-Host "One verified update check started. Result: .\tools\install_retake_auto_update.ps1 -Action Status"
    return
}

if (-not (Test-Path -LiteralPath $updater)) { throw "retake_auto_update.py is missing." }
$engine = Get-ScheduledTask -TaskName $engineTask -ErrorAction SilentlyContinue
if (-not $engine) { throw "The managed engine task is required: .\tools\install_retake_autostart.ps1" }
$engineRoots = @($engine.Actions | ForEach-Object { $_.WorkingDirectory } | Where-Object { $_ })
if ($engineRoots.Count -ne 1 -or [System.IO.Path]::GetFullPath([string]$engineRoots[0]).TrimEnd("\") -ne $repoRoot) {
    throw "The engine task runs another folder. Run .\tools\install_retake_autostart.ps1 from this folder first."
}
Push-Location $repoRoot
try {
    $branch = (git rev-parse --abbrev-ref HEAD).Trim()
    if ($LASTEXITCODE -ne 0 -or $branch -ne "main") { throw "Auto-update follows main only; this worktree is on '$branch'." }
    $dirty = git status --porcelain --untracked-files=no
    if ($dirty) { throw "Tracked local changes exist; auto-update would never overwrite them. Commit or discard them first." }
} finally { Pop-Location }
if ($PublishWeb -and -not (Get-Command firebase -ErrorAction SilentlyContinue)) {
    throw "-PublishWeb needs the Firebase CLI signed in on this PC (firebase login)."
}
$py = Get-EnginePython
$arguments = '"' + $updater + '" --root "' + $repoRoot + '"'
if ($PublishWeb) { $arguments += " --publish-web" }
$taskAction = New-ScheduledTaskAction -Execute $py.pythonw -Argument $arguments -WorkingDirectory $repoRoot
$trigger = New-ScheduledTaskTrigger -Once -At ((Get-Date).AddMinutes(2)) -RepetitionInterval (New-TimeSpan -Minutes $IntervalMinutes)
$principal = New-ScheduledTaskPrincipal -UserId $identity.Name -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 45) -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $taskName -Action $taskAction -Trigger $trigger -Principal $principal -Settings $settings -Description "Retake verified auto-update (fast-forward main only after green CI; never interrupts a photo)" -Force | Out-Null
Write-Host ("Retake auto-update installed: every {0} minutes." -f $IntervalMinutes) -ForegroundColor Green
if ($PublishWeb) { Write-Host "Web hosting is also published from this PC after a verified engine update." }
Write-Host "Status: .\tools\install_retake_auto_update.ps1 -Action Status   Remove: -Action Remove"
