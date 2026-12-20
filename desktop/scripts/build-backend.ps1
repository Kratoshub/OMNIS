$ErrorActionPreference = "Stop"

$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$pythonExecutable = $env:OMNIS_BUILD_PYTHON
if (-not $pythonExecutable) {
  $pythonExecutable = Join-Path $repositoryRoot ".venv\Scripts\python.exe"
}
if (-not (Test-Path -LiteralPath $pythonExecutable)) {
  $commonGitDir = (& git -C $repositoryRoot rev-parse --git-common-dir 2>$null)
  if ($commonGitDir) {
    $resolvedGitDir = if ([System.IO.Path]::IsPathRooted($commonGitDir)) {
      (Resolve-Path -LiteralPath $commonGitDir).Path
    } else {
      (Resolve-Path -LiteralPath (Join-Path $repositoryRoot $commonGitDir)).Path
    }
    $mainRepoRoot = Split-Path -Parent $resolvedGitDir
    $sharedPython = Join-Path $mainRepoRoot ".venv\Scripts\python.exe"
    if (Test-Path -LiteralPath $sharedPython) {
      $pythonExecutable = $sharedPython
    }
  }
}
if (-not (Test-Path -LiteralPath $pythonExecutable)) {
  $python = Get-Command python -ErrorAction SilentlyContinue
  if (-not $python) {
    throw "Python 3.11+ is required to build the OMNIS backend sidecar."
  }
  $pythonExecutable = $python.Source
}

$backendOutput = Join-Path $repositoryRoot "desktop\backend-dist\omnis-backend"
if (Test-Path -LiteralPath $backendOutput) {
  Remove-Item -LiteralPath $backendOutput -Recurse -Force
}

$omnisUiPath = Join-Path $repositoryRoot "app\omnis_ui"
$omnisLogoPath = Join-Path $repositoryRoot "assets\omnis-logo.png"
$workPath = Join-Path $env:TEMP "omnis-pyinstaller-work"
$specPath = Join-Path $env:TEMP "omnis-pyinstaller-spec"
Push-Location $repositoryRoot
try {
  & $pythonExecutable -m PyInstaller `
    --clean `
    --noconfirm `
    --onedir `
    --name omnis-backend `
    --distpath (Join-Path $repositoryRoot "desktop\backend-dist") `
    --workpath $workPath `
    --specpath $specPath `
    --add-data "${omnisUiPath};app\omnis_ui" `
    --add-data "${omnisLogoPath};assets" `
    --collect-all duckdb `
    --collect-all fastapi `
    --collect-all PIL `
    --collect-all pydantic `
    --collect-all pydantic_settings `
    --collect-all pypdf `
    --collect-all sqlalchemy `
    --collect-all uvicorn `
    --collect-submodules app `
    scripts\start_backend.py
  if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
  }
} finally {
  Pop-Location
}

$backendExecutable = Join-Path $backendOutput "omnis-backend.exe"
if (-not (Test-Path -LiteralPath $backendExecutable)) {
  throw "PyInstaller completed without producing $backendExecutable."
}
Write-Host "Built OMNIS backend sidecar: $backendExecutable"
