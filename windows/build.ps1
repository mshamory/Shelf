# Builds dist\Shelf-Setup-<version>.exe from a Shelf wheel. Needs uv and Inno Setup 6 or 7.
#   windows\build.ps1 -Wheel dist\shelf-0.4.0-py3-none-any.whl
param([Parameter(Mandatory)][string]$Wheel)

$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$root = (Resolve-Path "$here\..").Path
$Wheel = (Resolve-Path $Wheel).Path
$work = "$root\build\windows"
$python = "$work\venv\Scripts\python.exe"

function Invoke-Step([scriptblock]$Command) {
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "Failed ($LASTEXITCODE): $Command" }
}

New-Item -ItemType Directory -Force $work | Out-Null
Set-Location $root
Invoke-Step { uv export --locked --no-dev --no-emit-project --quiet -o "$work\requirements.txt" }
# 3.14: PyYAML has no Windows build for 3.15 yet.
Invoke-Step { uv venv --clear --python 3.14 "$work\venv" }
Invoke-Step { uv pip install --python $python -r "$work\requirements.txt" }
Invoke-Step { uv pip install --python $python -r "$here\requirements.txt" }
Invoke-Step { uv pip install --python $python --no-deps $Wheel }

# From another folder, so "import shelf" finds the installed wheel, not src\.
Set-Location $work
Invoke-Step { & $python -m PyInstaller --noconfirm --clean --distpath "$root\dist" --workpath "$work\pyinstaller" "$here\shelf.spec" }
$version = (& $python -c "from shelf.version import build_info; print(build_info()['version'])").Trim()
$release = (& $python -c "import shelf; print(shelf.__version__)").Trim()
# Windows wants plain numbers: "0.4.0rc1" is 0.4.0.0.
$numeric = [regex]::Match($release, "^\d+\.\d+\.\d+").Value + ".0"
Set-Location $root

$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6", "$env:ProgramFiles\Inno Setup 7",
          "${env:ProgramFiles(x86)}\Inno Setup 7", "$env:LOCALAPPDATA\Programs\Inno Setup 6",
          "$env:LOCALAPPDATA\Programs\Inno Setup 7") |
    ForEach-Object { "$_\ISCC.exe" } | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup isn't installed: https://jrsoftware.org/isdl.php" }
$icon = (Get-ChildItem "$work\pyinstaller" -Recurse -Filter shelf.ico | Select-Object -First 1).FullName
Invoke-Step { & $iscc /Qp "/DAppVersion=$version" "/DNumericVersion=$numeric" "/DIconFile=$icon" "$here\shelf.iss" }

$setup = "$root\dist\Shelf-Setup-$version.exe"
$size = [math]::Round((Get-Item $setup).Length / 1MB, 1)
$folder = [math]::Round((Get-ChildItem "$root\dist\Shelf" -Recurse -File | Measure-Object Length -Sum).Sum / 1MB, 1)
Write-Host "Built $setup ($size MB; $folder MB installed)"
