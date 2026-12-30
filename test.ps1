$ErrorActionPreference = 'Stop'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
if (-not (Test-Path $compiler)) {
    $compiler = Join-Path $env:WINDIR 'Microsoft.NET/Framework/v4.0.30319/csc.exe'
}
$output = Join-Path $PSScriptRoot 'bin'
New-Item -ItemType Directory -Force -Path $output | Out-Null
$test = Join-Path $output 'CarryTests.exe'
& $compiler /nologo /codepage:65001 /target:exe "/out:$test" (Join-Path $PSScriptRoot 'src/Engine.cs') (Join-Path $PSScriptRoot 'tests/CarryTests.cs')
if ($LASTEXITCODE -ne 0) { throw 'Test compilation failed.' }
& $test
if ($LASTEXITCODE -ne 0) { throw 'Carry tests failed.' }
