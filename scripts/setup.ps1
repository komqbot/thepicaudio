param([string]$Python)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$venvPython = '.\.venv\Scripts\python.exe'

function Run([string]$Executable, [string[]]$Arguments) {
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Executable failed ($LASTEXITCODE)" }
}

if (!(Test-Path $venvPython)) {
    $options = @()
    if (!$Python) {
        if (Get-Command py -ErrorAction SilentlyContinue) {
            $Python = 'py'
            $options += '-3.12'
        } else {
            $Python = 'python'
        }
    }
    Run $Python ($options + @('-c', 'import sys; sys.exit(sys.version_info[:2] != (3,12))'))
    Run $Python ($options + @('-m', 'venv', '.venv'))
}
Run $venvPython @('-c', 'import sys; sys.exit(sys.version_info[:2] != (3,12) or sys.prefix == sys.base_prefix)')
Run $venvPython @('-m', 'pip', 'install', '--only-binary=:all:', '-r', 'requirements.txt')
Run $venvPython @('-m', 'pip', 'check')
Run $venvPython @('scripts/check_environment.py')
