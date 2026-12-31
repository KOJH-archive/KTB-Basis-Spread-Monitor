$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
if (-not [Environment]::Is64BitOperatingSystem) { throw '64-bit Windows is required.' }
$manifest = Join-Path $PSScriptRoot 'runtime-lock.json'
$version = (Get-FileHash -LiteralPath $manifest -Algorithm SHA256).Hash.Substring(0,16)
$root = Join-Path $PSScriptRoot '.ktb-runtime'
$cache = Join-Path $root 'downloads'
$target = Join-Path $root $version
$runtime = Join-Path $target 'python.exe'
if (-not (Test-Path -LiteralPath $runtime)) {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    New-Item -ItemType Directory -Force -Path $cache | Out-Null
    $stage = Join-Path $root ([guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $stage | Out-Null
    foreach ($item in (Get-Content -LiteralPath $manifest -Raw | ConvertFrom-Json)) {
        $name = [IO.Path]::GetFileName($item.url)
        $file = Join-Path $cache $name
        Write-Host "Setting up $name"
        if (-not (Test-Path -LiteralPath $file) -or (Get-FileHash -LiteralPath $file).Hash -ne $item.sha256) {
            $download = Join-Path $stage ($name + '.part')
            Invoke-WebRequest -UseBasicParsing -Uri $item.url -OutFile $download -TimeoutSec 180
            if ((Get-FileHash -LiteralPath $download).Hash -ne $item.sha256) {
                throw "SHA256 mismatch: $name"
            }
            Move-Item -LiteralPath $download -Destination $file -Force
        }
        [IO.Compression.ZipFile]::ExtractToDirectory($file,$stage)
    }
    # Resolve the project by relative path. Embedded Python ignores PYTHONPATH and user site packages.
    Set-Content -LiteralPath (Join-Path $stage 'python313._pth') -Encoding Ascii -Value @('python313.zip','.','..\..')
    & (Join-Path $stage 'python.exe') -B -c 'import sqlite3, numpy, openpyxl, et_xmlfile, lab.daily, lab.paper'
    if ($LASTEXITCODE -ne 0) { throw 'Runtime check failed. Check the x64 Visual C++ runtime.' }
    [IO.Directory]::Move($stage,$target)
}
$runtime
