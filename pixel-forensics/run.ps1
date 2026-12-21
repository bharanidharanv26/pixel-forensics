param([switch]$ResearchDetector)
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot 'backend\.venv\Scripts\python.exe'
if (!(Test-Path $python)) { throw 'Install the backend dependencies first. See README.md.' }
Push-Location $PSScriptRoot
try {
    if (!(Test-Path 'frontend\dist\index.html')) {
        npm.cmd --prefix frontend run build
        if ($LASTEXITCODE) { throw 'Frontend build failed.' }
    }
    $env:OMP_NUM_THREADS='4'
    $env:ENABLE_DIFFUSION='1'
    if (Test-Path 'models\ddpm') { $env:DDPM_PATH=(Resolve-Path 'models\ddpm').Path }
    if ($ResearchDetector) {
        $env:ENABLE_DETECTOR='1'
        if (Test-Path 'models\detector') { $env:DETECTOR_PATH=(Resolve-Path 'models\detector').Path }
    }
    & $python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log --limit-concurrency 16
} finally {
    Pop-Location
}
