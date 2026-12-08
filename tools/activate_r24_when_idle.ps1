param([int]$PollSeconds = 30)
$ErrorActionPreference = "Stop"
$healthUrl = "http://127.0.0.1:8765/health"
$startScript = Join-Path $PSScriptRoot "start_facefusion_retake.ps1"

while ($true) {
    try {
        $health = Invoke-RestMethod $healthUrl -TimeoutSec 5
        if (-not $health.busy) { break }
    } catch {
        # An absent bridge is also safe to replace.
        break
    }
    Start-Sleep -Seconds ([Math]::Max(10, $PollSeconds))
}

$bridges = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine -match 'facefusion_local_server\.py' })
$pairing = $false
foreach ($bridge in $bridges) {
    if ($bridge.CommandLine -match '--enable-pairing') { $pairing = $true }
    Stop-Process -Id $bridge.ProcessId -ErrorAction SilentlyContinue
}
Start-Sleep -Seconds 2

$arguments = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $startScript)
if ($pairing) { $arguments += '-EnablePairing' }
Start-Process powershell.exe -ArgumentList $arguments -WindowStyle Hidden
