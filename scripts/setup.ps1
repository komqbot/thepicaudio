param([string]$Python)
$ErrorActionPreference = 'Stop'
if ($Python -and (Test-Path -LiteralPath $Python -PathType Leaf)) {
    $Python = (Resolve-Path -LiteralPath $Python).Path
}
Push-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
try {
    $venvPython = '.\.venv\Scripts\python.exe'

    function Run([string]$Executable, [string[]]$Arguments) {
        & $Executable @Arguments
        if ($LASTEXITCODE -ne 0) {
            throw "$Executable $($Arguments[0]) failed ($LASTEXITCODE). Check 64-bit CPython 3.12, wheel availability and the errors above."
        }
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
        if (!(Get-Command $Python -ErrorAction SilentlyContinue)) {
            throw "Install 64-bit CPython 3.12 or pass -Python with the full path to python.exe."
        }
        Run $Python ($options + @('-c', 'import sys; sys.exit(sys.version_info[:2] != (3,12) or sys.maxsize <= 2**32)'))
        Run $Python ($options + @('-m', 'venv', '.venv'))
    }
    Run $venvPython @('-c', 'import sys; sys.exit(sys.version_info[:2] != (3,12) or sys.prefix == sys.base_prefix or sys.maxsize <= 2**32)')
    Run $venvPython @('-m', 'pip', 'install', '--only-binary=:all:', '-r', 'requirements.txt')
    Run $venvPython @('-m', 'pip', 'check')
    Run $venvPython @('scripts/check_environment.py')
} finally {
    Pop-Location
}
