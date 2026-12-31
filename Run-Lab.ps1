$ErrorActionPreference = 'Stop'
$runtime = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
$venv = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (Test-Path -LiteralPath $venv) {
    $runtime = $venv
} elseif (-not (Test-Path -LiteralPath $runtime)) {
    $runtime = (Get-Command python.exe -ErrorAction Stop).Source
}
if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot '..\curve-reference\curve_lab\models.py'))) {
    throw 'Missing curve-reference. See docs/LAB.md'
}
Push-Location $PSScriptRoot
try {
    & $runtime -m lab @args
    if ($LASTEXITCODE -ne 0) { throw "Lab exited with code $LASTEXITCODE" }
} finally {
    Pop-Location
}
