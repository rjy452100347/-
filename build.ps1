$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$pythonExe = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonExe)) { throw 'Create .venv and install requirements-build.txt first.' }
$env:TEMP = Join-Path $projectRoot '.build-temp'
$env:TMP = $env:TEMP
$env:PYINSTALLER_CONFIG_DIR = Join-Path $env:TEMP 'pyinstaller-cache'
New-Item -ItemType Directory -Path $env:TEMP -Force | Out-Null
Push-Location $projectRoot
try {
    $env:MONITOR_ONEFILE = '0'
    & $pythonExe -m PyInstaller --noconfirm --clean LieDetectorMonitor.spec
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed.' }
    $output = Join-Path $projectRoot 'dist\LieDetectorMonitor'
    Copy-Item -LiteralPath (Join-Path $projectRoot 'README.md') -Destination (Join-Path $output '使用说明.md')
    Copy-Item -LiteralPath (Join-Path $projectRoot 'THIRD_PARTY_NOTICES.md') -Destination $output
    Copy-Item -LiteralPath (Join-Path $projectRoot 'reports\RELEASE_VALIDATION.md') -Destination $output
    & $pythonExe tools/collect_licenses.py $output
    if ($LASTEXITCODE -ne 0) { throw 'License collection failed.' }
    Compress-Archive -LiteralPath $output -DestinationPath (Join-Path $projectRoot 'dist\LieDetectorMonitor-portable.zip') -Force
    $env:MONITOR_ONEFILE = '1'
    & $pythonExe -m PyInstaller --noconfirm --clean LieDetectorMonitor.spec
    if ($LASTEXITCODE -ne 0) { throw 'Standalone PyInstaller build failed.' }
} finally { $env:MONITOR_ONEFILE = '0'; Pop-Location }
