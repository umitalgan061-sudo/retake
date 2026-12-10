<#
.SYNOPSIS
  Retake "Yeniden üret" için Gemini (veya OpenAI) API anahtarını bu bilgisayara kaydeder.

.DESCRIPTION
  Anahtar yalnız Retake klasöründeki .env dosyasına yazılır (git tarafından yok sayılır,
  sitede yayınlanmaz). Motor anahtarı her istekte bu dosyadan okur; yeniden başlatma gerekmez.
  Anahtar ekrana yazılmaz, tarayıcıya veya GitHub'a gitmez.

  Gemini görüntü modellerinin ücretsiz API kotası yoktur: Google AI Studio'da
  (https://aistudio.google.com/apikey) faturalandırması açık bir proje için anahtar oluşturun.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tools\setup_retake_gemini.ps1
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tools\setup_retake_gemini.ps1 -Model gemini-nano-banana-3
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tools\setup_retake_gemini.ps1 -Provider openai
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tools\setup_retake_gemini.ps1 -Remove
#>
[CmdletBinding()]
param(
    [ValidateSet("gemini", "openai")]
    [string]$Provider = "gemini",
    [ValidatePattern('^$|^[a-z0-9][a-z0-9.-]{2,63}$')]
    [string]$Model = "",
    [switch]$Remove,
    [switch]$SkipCheck
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$EnvFile = Join-Path $Root ".env"
if ($Provider -eq "gemini") {
    $KeyName = "GEMINI_API_KEY"
    $ModelName = "RETAKE_GEMINI_MODEL"
    $DefaultModel = "gemini-3.1-flash-image"
} else {
    $KeyName = "RETAKE_OPENAI_API_KEY"
    $ModelName = "RETAKE_OPENAI_IMAGE_MODEL"
    $DefaultModel = "gpt-image-2"
}

function Write-EnvLines([string[]]$Lines) {
    # UTF-8 without BOM; the engine also reads UTF-16 and UTF-8 with BOM.
    $encoding = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllLines($EnvFile, $Lines, $encoding)
}

function Read-EnvLines {
    if (-not (Test-Path -LiteralPath $EnvFile)) { return @() }
    return @(Get-Content -LiteralPath $EnvFile)
}

function Test-Ignored {
    try {
        Push-Location $Root
        git check-ignore -q .env 2>$null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $true
    } finally {
        Pop-Location
    }
}

$keep = @(Read-EnvLines | Where-Object {
    $name = ($_ -replace '^\s*export\s+', '').Split('=')[0].Trim()
    $name -ne $KeyName -and $name -ne $ModelName -and -not ($Provider -eq "gemini" -and $name -eq "RETAKE_GEMINI_API_KEY")
})

if ($Remove) {
    Write-EnvLines $keep
    Write-Host "$KeyName bu bilgisayardan kaldırıldı. Yeniden üretim paneli bir sonraki motor kontrolünde gizlenir." -ForegroundColor Yellow
    exit 0
}

if (-not (Test-Ignored)) {
    Write-Host "UYARI: .env dosyası git tarafından yok sayılmıyor görünüyor. Anahtarı kaydetmeden önce .gitignore'u kontrol et." -ForegroundColor Red
    exit 1
}

if ($Provider -eq "gemini") {
    Write-Host "Gemini API anahtarını yapıştır (ekranda görünmez). Anahtar: https://aistudio.google.com/apikey"
    Write-Host "Not: Görüntü üretimi ücretlidir (Gemini 3.1 Flash Image: görsel başına 1K yaklaşık 0,067 $, 2K yaklaşık 0,101 $)."
} else {
    Write-Host "OpenAI API anahtarını yapıştır (ekranda görünmez). Görüntü üretimi OpenAI hesabına faturalanır."
}
$secure = Read-Host -Prompt "API anahtarı" -AsSecureString
$pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer).Trim()
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
}
if ($key.Length -lt 8 -or $key -match '\s') {
    Write-Host "Anahtar geçersiz görünüyor; hiçbir şey kaydedilmedi." -ForegroundColor Red
    exit 1
}

$useModel = if ($Model) { $Model } else { $DefaultModel }
if (-not $SkipCheck) {
    try {
        if ($Provider -eq "gemini") {
            # Model bilgisi okumak ücretsizdir; anahtarı ve model adını doğrular.
            $info = Invoke-RestMethod -Method Get -TimeoutSec 30 `
                -Uri "https://generativelanguage.googleapis.com/v1/models/$useModel" `
                -Headers @{ "x-goog-api-key" = $key }
            Write-Host "Anahtar doğrulandı: $($info.displayName) ($useModel)." -ForegroundColor Green
        } else {
            $null = Invoke-RestMethod -Method Get -TimeoutSec 30 -Uri "https://api.openai.com/v1/models/$useModel" `
                -Headers @{ "Authorization" = "Bearer $key" }
            Write-Host "Anahtar doğrulandı ($useModel)." -ForegroundColor Green
        }
    } catch {
        $status = $null
        if ($_.Exception.Response) { $status = [int]$_.Exception.Response.StatusCode }
        if ($status -eq 401 -or $status -eq 403) {
            Write-Host "Sağlayıcı anahtarı reddetti (HTTP $status); hiçbir şey kaydedilmedi." -ForegroundColor Red
            exit 1
        }
        if ($status -eq 404) {
            Write-Host "Model bulunamadı: $useModel (HTTP 404); hiçbir şey kaydedilmedi. -Model ile başka bir model adı ver." -ForegroundColor Red
            exit 1
        }
        Write-Host "Anahtar şu an doğrulanamadı ($($_.Exception.Message)). Yine de kaydediliyor; ilk üretimde denenecek." -ForegroundColor Yellow
    }
}

$lines = @($keep) + @("$KeyName=$key")
if ($Model) { $lines += "$ModelName=$Model" }
Write-EnvLines $lines
$key = $null
Write-Host "Kaydedildi: $EnvFile ($KeyName$(if ($Model) { ", $ModelName=$Model" }))." -ForegroundColor Green
Write-Host "Motoru yeniden başlatman gerekmez. Retake sayfasını yenile; 'Yeniden üret' paneli açılır."
