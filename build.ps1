param([switch]$Run)
$ErrorActionPreference = 'Stop'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
if (-not (Test-Path $compiler)) {
    $compiler = Join-Path $env:WINDIR 'Microsoft.NET/Framework/v4.0.30319/csc.exe'
}
if (-not (Test-Path $compiler)) {
    throw '.NET Framework C# compiler is required.'
}
$output = Join-Path $PSScriptRoot 'bin'
New-Item -ItemType Directory -Force -Path $output | Out-Null
$sourceFiles = Get-ChildItem (Join-Path $PSScriptRoot 'src') -Filter '*.cs'
$executable = Join-Path $output 'KTB_Alerts.exe'
& $compiler /nologo /codepage:65001 /target:winexe /optimize+ "/out:$executable" $sourceFiles.FullName
if ($LASTEXITCODE -ne 0) { throw 'Build failed.' }
Write-Output $executable
if ($Run) {
    Start-Process -FilePath $executable
}
