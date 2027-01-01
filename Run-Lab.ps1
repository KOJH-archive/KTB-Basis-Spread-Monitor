$ErrorActionPreference = 'Stop'
if ($PSVersionTable.PSEdition -eq 'Desktop') {
    Import-Module "$PSHOME\Modules\Microsoft.PowerShell.Utility\Microsoft.PowerShell.Utility.psd1"
}
Push-Location $PSScriptRoot
try {
    $runtime = & (Join-Path $PSScriptRoot 'Setup-Lab.ps1')
    if ($args.Count -eq 0) {
        & $runtime -m lab.auto
    } elseif ($args[0] -eq 'auto') {
        $options = @($args | Select-Object -Skip 1)
        & $runtime -m lab.auto --require-data @options
    } elseif ($args[0] -eq 'show-demo') {
        & $runtime -m lab.launch
    } elseif ($args[0] -eq 'setup') {
        & $runtime -c 'import lab.daily, numpy, openpyxl, sys; print(sys.executable, sys.version, numpy.__version__, openpyxl.__version__)'
    } elseif ($args[0] -eq 'test') {
        & $runtime -m unittest lab.test_lab lab.test_acceptance lab.test_operations lab.test_sources lab.test_auto
        if ($LASTEXITCODE -ne 0) { throw "Python tests failed: $LASTEXITCODE" }
        & (Join-Path $PSScriptRoot 'test.ps1')
        & (Join-Path $PSScriptRoot 'build.ps1')
    } else {
        & $runtime -m lab @args
    }
    if ($LASTEXITCODE -ne 0) { throw "Lab exited with code $LASTEXITCODE" }
} finally {
    Pop-Location
}
