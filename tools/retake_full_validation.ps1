<#
.SYNOPSIS
  Retake tam dogrulama: kurulu surum / GitHub / yerel motor / web sitesi
  surumlerini ayri ayri karsilastirir; motor baglantisi, CUDA ve VRAM, model
  butunlugu (CRC32), test katalogu (hazir ve eksik senaryolar), deneysel
  bayraklar ve istenirse hazir senaryolarin gercek GPU calistirmasi.
.DESCRIPTION
  JSON ve HTML rapor %USERPROFILE%\.retake\validation altina yazilir.
  Rapor fotograf, dosya adi, yerel yol, EXIF/GPS, jeton veya kullanici adi
  icermez. Fotograflar bilgisayardan cikmaz. Hicbir ayari degistirmez (yalniz -KalibrasyonuSifirla verilirse ogrenilmis siralamayi yedekleyip sifirlar),
  hicbir sey indirmez/kurmaz, baska uygulamalari kapatmaz.
.EXAMPLE
  .\tools\retake_full_validation.ps1
.EXAMPLE
  .\tools\retake_full_validation.ps1 -Calistir hizli
  (Katalogdaki hazir senaryolari yerel motorda calistirir ve oncekiyle karsilastirir.)
.EXAMPLE
  .\tools\retake_full_validation.ps1 -Calistir tam -Senaryo paris-gozluk,plaj-sac
.EXAMPLE
  .\tools\retake_full_validation.ps1 -Cevrimdisi -ModelHashAtla
.EXAMPLE
  .\tools\retake_full_validation.ps1 -KalibrasyonuSifirla
  (Ogrenilmis Ultra sirasini sifirlar; eski kayit yedeklenir, fotograf silinmez.)
#>
param(
    [ValidateSet("", "hizli", "tam")][string]$Calistir = "",
    [string]$Senaryo = "hepsi",
    [switch]$Cevrimdisi,
    [switch]$ModelHashAtla,
    [switch]$NoClipboard,
    [switch]$KalibrasyonuSifirla
)
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$RetakeDir = Join-Path $HOME ".retake"
$Validator = Join-Path $PSScriptRoot "retake_full_validation.py"
if (-not (Test-Path -LiteralPath $Validator)) { throw "retake_full_validation.py bulunamadi: once git pull --ff-only origin main" }

# Windows-only facts, collected here and passed as JSON. Only booleans,
# states and numbers: no command lines, paths or user names.
$facts = [ordered]@{ powershell = [string]$PSVersionTable.PSVersion }
try {
    if (Get-Command Get-ScheduledTask -ErrorAction SilentlyContinue) {
        $sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
        $task = Get-ScheduledTask -TaskName ("Retake Local Engine-" + $sid) -ErrorAction SilentlyContinue
        if ($task) {
            $info = Get-ScheduledTaskInfo -TaskName $task.TaskName -ErrorAction SilentlyContinue
            $dirs = @($task.Actions | ForEach-Object { $_.WorkingDirectory } | Where-Object { $_ })
            $sameRoot = ($dirs.Count -eq 1) -and ([System.IO.Path]::GetFullPath($dirs[0]).TrimEnd("\") -eq $Root.TrimEnd("\"))
            $last = $null
            if ($info) { $last = [int64]$info.LastTaskResult }
            $facts.task = [ordered]@{ exists = $true; state = [string]$task.State; last_result = $last; working_dir_matches = [bool]$sameRoot }
        } else {
            $facts.task = [ordered]@{ exists = $false }
        }
    }
} catch { }
try {
    if (Get-Command Get-NetTCPConnection -ErrorAction SilentlyContinue) {
        $listener = Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($listener) {
            $owner = Get-CimInstance Win32_Process -Filter ("ProcessId=" + [int]$listener.OwningProcess) -ErrorAction SilentlyContinue
            $isRetake = [bool]($owner -and $owner.CommandLine -and ($owner.CommandLine -match 'facefusion_local_server\.py|retake_background\.py'))
            $facts.port = [ordered]@{ listening = $true; owner_is_retake = $isRetake }
        } else {
            $facts.port = [ordered]@{ listening = $false }
        }
    }
} catch { }

# Prefer the engine's own Python (its packages are what matters).
$python = $null
$useConda = $false
$configPath = Join-Path $RetakeDir "background-config.json"
if (Test-Path -LiteralPath $configPath) {
    try {
        $cfg = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
        if ($cfg.python -and (Test-Path -LiteralPath ([string]$cfg.python))) { $python = [string]$cfg.python }
    } catch { }
}
if (-not $python -and (Get-Command conda -ErrorAction SilentlyContinue)) { $useConda = $true }
if (-not $python -and -not $useConda) {
    foreach ($name in @("python", "py")) {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) { $python = $command.Source; break }
    }
}
if (-not $python -and -not $useConda) { throw "Python bulunamadi. Conda PowerShell penceresinden calistirin." }

$stamp = [guid]::NewGuid().ToString("N")
$factsPath = Join-Path ([System.IO.Path]::GetTempPath()) ("retake-validation-" + $stamp + ".json")
$facts | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $factsPath -Encoding UTF8
$validatorArgs = @($Validator, "--root", $Root, "--windows-facts", $factsPath)
if ($Cevrimdisi) { $validatorArgs += "--offline" }
if ($ModelHashAtla) { $validatorArgs += "--skip-model-hash" }
if ($KalibrasyonuSifirla) { $validatorArgs += "--reset-calibration" }
if ($Calistir) { $validatorArgs += @("--run", $Calistir, "--scenarios", $Senaryo) }
$env:PYTHONIOENCODING = "utf-8"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
try {
    Write-Host "Retake tam dogrulama basliyor (model butunlugu birkac dakika surebilir)..." -ForegroundColor Cyan
    if ($useConda) {
        & conda run --no-capture-output -n facefusion python @validatorArgs | Tee-Object -Variable output
    } else {
        & $python @validatorArgs | Tee-Object -Variable output
    }
    $exitCode = $LASTEXITCODE
    $text = ($output | Out-String)
    if (-not $NoClipboard) {
        try {
            Set-Clipboard -Value $text
            Write-Host "Rapor ozeti panoya kopyalandi; sohbete yapistirabilirsiniz." -ForegroundColor Green
        } catch {
            Write-Host "Panoya kopyalanamadi; yukaridaki metni secip kopyalayin." -ForegroundColor Yellow
        }
    }
    if ($exitCode -ne 0) { Write-Host "Dogrulama sorun buldu (cikis kodu $exitCode); ayrintilar raporda." -ForegroundColor Yellow }
} finally {
    Remove-Item -LiteralPath $factsPath -ErrorAction SilentlyContinue
}
