param(
    [Parameter(Mandatory = $true)]
    [string]$InputPath,
    [string]$OutputPath = "",
    [ValidateRange(0, 3600)]
    [double]$PreviewSeconds = 5,
    [ValidateSet("512x512", "768x768", "1024x1024")]
    [string]$PixelBoost = "768x768",
    [ValidateSet("hyperswap_1b_256", "alphaface_256")]
    [string]$Model = "hyperswap_1b_256",
    [switch]$KeepTemp
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$PythonScript = Join-Path $PSScriptRoot "retake_video.py"

if (-not (Test-Path $PythonScript)) {
    throw "Video işleme betiği bulunamadı: $PythonScript"
}
if (-not (Test-Path $InputPath)) {
    throw "Girdi videosu bulunamadı: $InputPath"
}
if (-not (Get-Command conda -ErrorAction SilentlyContinue)) {
    throw "Conda bulunamadı. Anaconda/Miniconda PowerShell penceresini aç."
}
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    throw "FFmpeg bulunamadı. Önce FFmpeg kur ve PowerShell'i yeniden aç."
}

$PythonArgs = @(
    $PythonScript,
    "--input", (Resolve-Path $InputPath).Path,
    "--repo", $RepoRoot,
    "--facefusion", "C:\AI\FaceFusion",
    "--preview-seconds", $PreviewSeconds.ToString([System.Globalization.CultureInfo]::InvariantCulture),
    "--pixel-boost", $PixelBoost,
    "--model", $Model
)
if ($OutputPath.Trim()) {
    $PythonArgs += @("--output", $OutputPath)
}
if ($KeepTemp) {
    $PythonArgs += "--keep-temp"
}

Write-Host "Retake video yüz değiştirme başlıyor..." -ForegroundColor Cyan
Write-Host "İlk aşama: $PreviewSeconds saniyelik önizleme" -ForegroundColor Yellow
Write-Host "GPU: CUDA / RTX" -ForegroundColor Green
conda run --no-capture-output -n facefusion python @Args
if ($LASTEXITCODE -ne 0) {
    throw "Video işlemi başarısız oldu. Yukarıdaki FaceFusion/FFmpeg hatasını kontrol et."
}
