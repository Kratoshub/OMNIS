param(
  [Parameter(Mandatory = $true)]
  [string]$AppPath,
  [Parameter(Mandatory = $true)]
  [string]$DataRoot
)

$ErrorActionPreference = "Stop"
$executable = (Resolve-Path -LiteralPath $AppPath).Path
$resolvedDataRoot = [System.IO.Path]::GetFullPath($DataRoot)
$backendExecutable = Join-Path (Split-Path -Parent $executable) "resources\backend\omnis-backend.exe"
if (-not (Test-Path -LiteralPath $backendExecutable)) {
  throw "Packaged backend executable not found at $backendExecutable."
}
$backendExecutable = (Resolve-Path -LiteralPath $backendExecutable).Path
$existingListeners = @(Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue)
if ($existingListeners.Count -gt 0) {
  $owners = foreach ($listener in $existingListeners) {
    $owner = Get-CimInstance Win32_Process -Filter "ProcessId = $($listener.OwningProcess)" -ErrorAction SilentlyContinue
    if ($owner) {
      "$($listener.LocalAddress):8000 PID $($owner.ProcessId) ($($owner.ExecutablePath))"
    } else {
      "$($listener.LocalAddress):8000 PID $($listener.OwningProcess) (process path unavailable)"
    }
  }
  throw "Port 8000 is occupied; refusing to attribute its health response to the packaged backend. $($owners -join '; ')"
}
New-Item -ItemType Directory -Force -Path $resolvedDataRoot | Out-Null
$previousSmokeDataRoot = $env:OMNIS_SMOKE_TEST_DATA_ROOT
$previousApiUrl = $env:OMNIS_API_URL
$previousDisableAutoBackend = $env:OMNIS_DISABLE_AUTO_BACKEND
$env:OMNIS_SMOKE_TEST_DATA_ROOT = $resolvedDataRoot
$env:OMNIS_API_URL = "http://127.0.0.1:8000"
Remove-Item Env:OMNIS_DISABLE_AUTO_BACKEND -ErrorAction SilentlyContinue
$app = $null
$healthy = $false
$lastHealthError = "No health response was observed."

try {
  $app = Start-Process -FilePath $executable -ArgumentList @("--smoke-test", "--smoke-test-backend") -PassThru
  $databasePath = Join-Path $resolvedDataRoot "data\omnis.db"
  for ($attempt = 0; $attempt -lt 1200; $attempt++) {
    if ($app.HasExited) { break }
    try {
      $response = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:8000/health" -TimeoutSec 1
      if ($response.StatusCode -eq 200) {
        $healthy = $true
        break
      }
    } catch {
      $lastHealthError = $_.Exception.Message
    }
    Start-Sleep -Milliseconds 50
  }
  if (-not $healthy) {
    throw "Packaged Electron did not start its backend and receive a healthy response. Last probe: $lastHealthError"
  }
  if (-not $app.WaitForExit(60000)) {
    throw "Packaged Electron did not exit after its smoke-test page loaded."
  }
  if ($app.ExitCode -ne 0) {
    throw "Packaged Electron smoke test exited with code $($app.ExitCode)."
  }
  if (-not (Test-Path -LiteralPath $databasePath)) {
    throw "Packaged backend did not create its database at $databasePath."
  }
  Write-Output "Packaged Electron/backend startup passed; health: HTTP 200; database: $databasePath"
} finally {
  $env:OMNIS_SMOKE_TEST_DATA_ROOT = $previousSmokeDataRoot
  $env:OMNIS_API_URL = $previousApiUrl
  $env:OMNIS_DISABLE_AUTO_BACKEND = $previousDisableAutoBackend
  if ($app) {
    $children = Get-CimInstance Win32_Process -Filter "ParentProcessId = $($app.Id)"
    foreach ($child in $children) {
      Stop-Process -Id ([int]$child.ProcessId) -Force -ErrorAction SilentlyContinue
    }
    if (-not $app.HasExited) {
      Stop-Process -Id $app.Id -Force -ErrorAction SilentlyContinue
    }
  }
}
