$ErrorActionPreference = "Stop"

$healthUrl = "http://127.0.0.1:8000/health"
try {
  $response = Invoke-WebRequest -UseBasicParsing -Uri $healthUrl -TimeoutSec 2
  if ($response.StatusCode -eq 200) {
    Write-Host "OMNIS backend already running at $healthUrl"
    while ($true) { Start-Sleep -Seconds 30 }
  }
} catch {
  # Start the existing FastAPI application below when the health endpoint is unavailable.
}

$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$pythonExecutable = Join-Path $repositoryRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $pythonExecutable)) {
  throw "OMNIS virtual environment not found at $pythonExecutable. Create the project .venv before starting the desktop app."
}

Set-Location $repositoryRoot
& $pythonExecutable (Join-Path $repositoryRoot "scripts\start_backend.py")
if ($LASTEXITCODE -ne 0) {
  exit $LASTEXITCODE
}
