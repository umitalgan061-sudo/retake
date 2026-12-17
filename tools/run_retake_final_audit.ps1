param(
    [Parameter(Mandatory=$true)][string]$PrivateDir,
    [Parameter(Mandatory=$true)][string]$Manifest,
    [switch]$Run,
    [switch]$EngineStopped
)
$ErrorActionPreference="Stop"
$script=Join-Path $PSScriptRoot "final_png_audit.py"
$config=Join-Path $HOME ".retake\background-config.json"
$python=$null
if(Test-Path -LiteralPath $config){
    $cfg=Get-Content -LiteralPath $config -Raw | ConvertFrom-Json
    if($cfg.python -and (Test-Path -LiteralPath ([string]$cfg.python))){$python=[string]$cfg.python}
}
$auditArgs=@($script,"--private-dir",$PrivateDir,"--manifest",$Manifest)
if($Run){$auditArgs+="--run"}
if($EngineStopped){$auditArgs+="--engine-stopped"}
if($python){& $python @auditArgs}
elseif(Get-Command conda -ErrorAction SilentlyContinue){& conda run --no-capture-output -n facefusion python @auditArgs}
else {throw "Retake Python ortami bulunamadi; kurulum yapilmadi."}
exit $LASTEXITCODE
