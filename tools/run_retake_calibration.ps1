param(
    [ValidateSet("quick","standard","eyewear","semantic","grain")][string]$Profile="quick",
    [string]$PrivateDir,
    [string]$Case,
    [switch]$Run
)
$ErrorActionPreference="Stop"
$script=Join-Path $PSScriptRoot "calibration_lab.py"
$python=$null
$config=Join-Path $HOME ".retake\background-config.json"
if(Test-Path -LiteralPath $config){
    $cfg=Get-Content -LiteralPath $config -Raw | ConvertFrom-Json
    if($cfg.python -and (Test-Path -LiteralPath ([string]$cfg.python))){$python=[string]$cfg.python}
}
$labArgs=@($script,"--profile",$Profile)
if($PrivateDir){$labArgs+=@("--private-dir",$PrivateDir)}
if($Case){$labArgs+=@("--case",$Case)}
if($Run){$labArgs+="--run"}
if($python){& $python @labArgs}
elseif(Get-Command conda -ErrorAction SilentlyContinue){& conda run --no-capture-output -n facefusion python @labArgs}
else {throw "Retake Python ortamı bulunamadı; kurulum yapılmadı."}
exit $LASTEXITCODE
