# R105: Retake yerel test laboratuvarı. Fotoğraflar bu bilgisayardan çıkmaz.
#   .\tools\run_retake_benchmark.ps1                       # katalogu göster
#   .\tools\run_retake_benchmark.ps1 -Mod hizli -Senaryo kar,gece
#   .\tools\run_retake_benchmark.ps1 -Mod tam -Senaryo hepsi
#   .\tools\run_retake_benchmark.ps1 -Mod tam -Tur cizim -Senaryo kar   # R115: yerel FLUX yeniden çizim kaydı
#   .\tools\run_retake_benchmark.ps1 -Devam 20261217-170500
#   .\tools\run_retake_benchmark.ps1 -Mod rapor -Calisma 20261217-170500
#   .\tools\run_retake_benchmark.ps1 -Mod karsilastir -Onceki 20261217-170500 -Yeni 20261218-090000
param(
    [ValidateSet("katalog","hizli","tam","rapor","karsilastir")][string]$Mod="katalog",
    [string]$Senaryo="hepsi",
    [ValidateSet("degistirme","cizim")][string]$Tur="degistirme",
    [string]$Devam,
    [string]$Calisma,
    [string]$Onceki,
    [string]$Yeni,
    [switch]$Cevrimdisi,
    [switch]$GoruntuKaydetme
)
$ErrorActionPreference="Stop"
$script=Join-Path $PSScriptRoot "retake_benchmark.py"
$python=$null
$config=Join-Path $HOME ".retake\background-config.json"
if(Test-Path -LiteralPath $config){
    $cfg=Get-Content -LiteralPath $config -Raw | ConvertFrom-Json
    if($cfg.python -and (Test-Path -LiteralPath ([string]$cfg.python))){$python=[string]$cfg.python}
}
if($Devam){
    $benchArgs=@($script,"calistir","--devam",$Devam)
} elseif($Mod -eq "katalog"){
    $benchArgs=@($script,"katalog")
} elseif($Mod -eq "rapor"){
    if(-not $Calisma){throw "-Calisma gerekli (ör. 20261217-170500)."}
    $benchArgs=@($script,"rapor","--calisma",$Calisma)
} elseif($Mod -eq "karsilastir"){
    if(-not $Onceki -or -not $Yeni){throw "-Onceki ve -Yeni gerekli (çalışma kimliği veya rapor dosyası)."}
    $benchArgs=@($script,"karsilastir","--onceki",$Onceki,"--yeni",$Yeni)
} else {
    $benchArgs=@($script,"calistir","--mod",$Mod,"--senaryo",$Senaryo,"--tur",$Tur)
}
if($Cevrimdisi -and $benchArgs[1] -eq "calistir"){$benchArgs+="--cevrimdisi"}
if($GoruntuKaydetme -and $benchArgs[1] -eq "calistir"){$benchArgs+="--goruntu-kaydetme"}
$env:PYTHONIOENCODING="utf-8"
if($python){& $python @benchArgs}
elseif(Get-Command conda -ErrorAction SilentlyContinue){& conda run --no-capture-output -n facefusion python @benchArgs}
else {throw "Retake Python ortamı bulunamadı; kurulum yapılmadı."}
exit $LASTEXITCODE
