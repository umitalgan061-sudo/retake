param([switch]$Check)
$ErrorActionPreference="Stop"
$script=Join-Path $PSScriptRoot "serve_retake_local.py"
$python=Get-Command python -ErrorAction SilentlyContinue
$labArgs=@($script)
if($Check){$labArgs+="--check"}
if($python){& $python.Source @labArgs}
elseif(Get-Command conda -ErrorAction SilentlyContinue){& conda run --no-capture-output -n facefusion python @labArgs}
else{throw "Python bulunamadi. Kurulum yapilmadi."}
exit $LASTEXITCODE
