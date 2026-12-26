<#
.SYNOPSIS
Create (or reuse) an isolated source-trial virtual environment for Convenient Silver Palace.

.DESCRIPTION
Installs the pinned runtime requirements from requirements.txt into a venv owned by
this checkout/build directory.  It never installs into, upgrades, or uninstalls
packages from the system Python that creates the venv.

By default the vgamepad build hook is told to skip the ViGEmBus MSI installer
(VGAMEPAD_SKIP_VIGEMBUS_INSTALL=true): vgamepad is sdist-only and otherwise runs
`msiexec /i ...ViGEmBusSetup_x64.msi` during pip metadata preparation on Windows,
which can show a UAC/installer dialog or change a kernel driver.  The packaged
release already bundles everything a player needs; this script is only for
running from source.  Use -InstallVigemDriver only if you explicitly want the
third-party vgamepad hook to attempt that system driver install.

.PARAMETER PythonExe
Base CPython 3.12 interpreter used only to create the venv.  Default: `py -3.12`
when the Windows Python launcher exists, otherwise `python` on PATH.

.PARAMETER VenvDir
Virtual environment directory.  Default: <repo>\.venv (git-ignored).

.PARAMETER InstallVigemDriver
Opt in to vgamepad's own ViGEmBus MSI install hook (not needed for the HTML
front end and not tested by the release verification).  Off by default.

.PARAMETER SkipSelfCheck
Do not run tools\check_runtime_deps.py after installing.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tools\setup_source_venv.ps1

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File tools\setup_source_venv.ps1 -VenvDir D:\csp-venv
#>
[CmdletBinding()]
param(
    [string]$PythonExe = "",
    [string]$PythonLauncherArgs = "",
    [string]$VenvDir = "",
    [switch]$InstallVigemDriver,
    [switch]$SkipSelfCheck
)

$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if (-not $VenvDir) { $VenvDir = Join-Path $repo ".venv" }
$VenvDir = [System.IO.Path]::GetFullPath($VenvDir)
$requirements = Join-Path $repo "requirements.txt"

Write-Host "[CSP] repository : $repo"
Write-Host "[CSP] venv       : $VenvDir"

# Resolve the base interpreter (used ONLY for `python -m venv`).
$baseArgs = @()
if (-not $PythonExe) {
    $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        $PythonExe = $pyLauncher.Source
        $baseArgs = @("-3.12")
    } else {
        $PythonExe = "python"
    }
} elseif ($PythonLauncherArgs) {
    $baseArgs = $PythonLauncherArgs -split "\s+"
}

$probe = & $PythonExe @baseArgs -c "import sys, struct; print('%d.%d.%d %d %s' % (sys.version_info[0], sys.version_info[1], sys.version_info[2], struct.calcsize('P') * 8, sys.executable))"
if ($LASTEXITCODE -ne 0 -or -not $probe) { throw "Cannot run base Python: $PythonExe $($baseArgs -join ' ')" }
Write-Host "[CSP] base python: $probe"
if ($probe -notmatch '^3\.12\.\d+ 64 ') {
    throw "Need 64-bit CPython 3.12 to create the tested source environment (found: $probe). Pass -PythonExe <path-to-python3.12>."
}

$venvPy = Join-Path $VenvDir "Scripts\python.exe"
if (-not (Test-Path -LiteralPath $venvPy)) {
    Write-Host "[CSP] creating venv (base interpreter stays untouched)"
    & $PythonExe @baseArgs -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) { throw "python -m venv failed with exit code $LASTEXITCODE" }
} else {
    Write-Host "[CSP] reusing existing venv"
}
if (-not (Test-Path -LiteralPath $venvPy)) { throw "venv interpreter missing after creation: $venvPy" }

# vgamepad is sdist-only.  Keep its build hook away from the system driver by default.
$hadSkip = Test-Path Env:VGAMEPAD_SKIP_VIGEMBUS_INSTALL
$oldSkip = if ($hadSkip) { $env:VGAMEPAD_SKIP_VIGEMBUS_INSTALL } else { $null }
if (-not $InstallVigemDriver) {
    $env:VGAMEPAD_SKIP_VIGEMBUS_INSTALL = "true"
    Write-Host "[CSP] VGAMEPAD_SKIP_VIGEMBUS_INSTALL=true (no ViGEmBus MSI / driver install during pip; use -InstallVigemDriver to opt in)"
} else {
    Remove-Item Env:VGAMEPAD_SKIP_VIGEMBUS_INSTALL -ErrorAction SilentlyContinue
    Write-Warning "vgamepad may launch the ViGEmBus MSI installer (possibly UAC); this path is not exercised by release verification."
}
try {
    Write-Host "[CSP] installing runtime requirements into the venv only"
    & $venvPy -m pip install --disable-pip-version-check --progress-bar off -r $requirements
    $installExit = $LASTEXITCODE
} finally {
    if ($hadSkip) { $env:VGAMEPAD_SKIP_VIGEMBUS_INSTALL = $oldSkip }
    else { Remove-Item Env:VGAMEPAD_SKIP_VIGEMBUS_INSTALL -ErrorAction SilentlyContinue }
}
if ($installExit -ne 0) { throw "pip install -r requirements.txt failed with exit code $installExit" }

if (-not $SkipSelfCheck) {
    & $venvPy -X utf8 -B (Join-Path $repo "tools\check_runtime_deps.py") --require-web
    if ($LASTEXITCODE -ne 0) { throw "runtime dependency self-check failed with exit code $LASTEXITCODE" }
}

Write-Host ""
Write-Host "[CSP] source environment ready.  The default UI is still native Qt Widgets."
Write-Host "  self-check : & '$venvPy' -X utf8 tools\check_runtime_deps.py"
Write-Host "  run (native, default): & '$venvPy' gui_launcher.py"
Write-Host "  try HTML in this process only (PowerShell):"
Write-Host "      `$env:SP_WEB_UI = 'overview'; & '$venvPy' gui_launcher.py"
