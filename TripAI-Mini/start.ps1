$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

if (-not (Get-Command corepack -ErrorAction SilentlyContinue)) {
    throw "Corepack is required. Install Node.js 24, then run this script again."
}

$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython) -and -not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw "Python 3.13 is required. Install Python 3.13 or create the project .venv."
}

$envFile = Join-Path $PSScriptRoot ".env"
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $PSScriptRoot ".env.example") $envFile
    Write-Warning "Created .env from .env.example. Add your GEMINI_API_KEY to enable trip generation."
}

$previousPort = $env:PORT
$previousBasePath = $env:BASE_PATH
try {
    $env:PORT = "5173"
    $env:BASE_PATH = "/"
    & corepack pnpm --filter @workspace/tripai-mini run build
    if ($LASTEXITCODE -ne 0) {
        throw "Frontend build failed with exit code $LASTEXITCODE."
    }
}
finally {
    if ($null -eq $previousPort) {
        Remove-Item Env:PORT -ErrorAction SilentlyContinue
    }
    else {
        $env:PORT = $previousPort
    }

    if ($null -eq $previousBasePath) {
        Remove-Item Env:BASE_PATH -ErrorAction SilentlyContinue
    }
    else {
        $env:BASE_PATH = $previousBasePath
    }
}

Write-Host "Starting TripAI Mini at http://localhost:8080"
if (Test-Path $venvPython) {
    & $venvPython -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8080
}
else {
    & py -3.13 -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8080
}

if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
