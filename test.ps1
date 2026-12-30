$ErrorActionPreference = 'Stop'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
if (-not (Test-Path $compiler)) {
    $compiler = Join-Path $env:WINDIR 'Microsoft.NET/Framework/v4.0.30319/csc.exe'
}
$output = Join-Path $PSScriptRoot 'bin'
New-Item -ItemType Directory -Force -Path $output | Out-Null
$test = Join-Path $output 'CarryTests.exe'
$sources = Get-ChildItem (Join-Path $PSScriptRoot 'src') -Filter '*.cs'
$checks = Get-ChildItem (Join-Path $PSScriptRoot 'tests') -Filter '*.cs'
& $compiler /nologo /codepage:65001 /target:exe /main:CarryTests "/out:$test" $sources.FullName $checks.FullName
if ($LASTEXITCODE -ne 0) { throw 'Test compilation failed.' }
& $test
if ($LASTEXITCODE -ne 0) { throw 'Carry tests failed.' }
