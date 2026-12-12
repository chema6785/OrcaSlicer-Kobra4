# Builds the Spoolman folder for the Windows installer: embeddable Python + Spoolman release + its libraries.
#   build.ps1 -Out dist\Spoolman -SpoolmanZip spoolman.zip -PythonVersion 3.12.5
# The Python running this script must be the same minor version (its pip downloads the wheels).
param(
    [Parameter(Mandatory = $true)][string]$Out,
    [Parameter(Mandatory = $true)][string]$SpoolmanZip,
    [Parameter(Mandatory = $true)][string]$PythonVersion,
    [string]$Python = "python"
)
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if (Test-Path $Out) { Remove-Item -Recurse -Force $Out }
New-Item -ItemType Directory -Force "$Out\python", "$Out\app" | Out-Null

# Embeddable Python from python.org
$embed = Join-Path ([IO.Path]::GetTempPath()) "python-$PythonVersion-embed-amd64.zip"
if (-not (Test-Path $embed)) {
    Invoke-WebRequest "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip" -OutFile $embed
}
Expand-Archive $embed "$Out\python"
$tag = ($PythonVersion.Split(".")[0..1] -join "")
# Paths of the embeddable Python: its zip, the libraries and Spoolman itself (also for `python -m alembic`)
Set-Content -Encoding ascii "$Out\python\python$tag._pth" "python$tag.zip`r`n.`r`nLib\site-packages`r`n..\app`r`nimport site"
Copy-Item "$Out\python\pythonw.exe" "$Out\python\Spoolman.exe"

# Spoolman
Expand-Archive $SpoolmanZip "$Out\app"
foreach ($d in "tests", "tests_frontend", "tests_frontend_v2", "tests_integration", "scripts") {
    if (Test-Path "$Out\app\$d") { Remove-Item -Recurse -Force "$Out\app\$d" }
}
& $Python -m pip install --disable-pip-version-check --no-warn-script-location --only-binary=:all: `
    --target "$Out\python\Lib\site-packages" -r "$Out\app\requirements.txt"
if ($LASTEXITCODE -ne 0) { throw "pip failed" }
Remove-Item -Recurse -Force "$Out\python\Lib\site-packages\bin" -ErrorAction SilentlyContinue
# Precompiled .pyc, so the first start does not have to compile the app.
& $Python -m compileall -q "$Out\app" | Out-Null
$global:LASTEXITCODE = 0  # a file Python 3.12 cannot compile only costs that file its .pyc

Copy-Item "$here\spoolman_launcher.pyw" "$Out\spoolman_launcher.pyw"
Copy-Item "$Out\app\LICENSE" "$Out\LICENSE-Spoolman.txt"
(Get-Content "$Out\app\release_info.json" -Raw | ConvertFrom-Json).version
