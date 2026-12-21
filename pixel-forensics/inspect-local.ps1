param(
    [Parameter(Mandatory=$true, Position=0)][string]$Image,
    [switch]$Diffusion,
    [switch]$ResearchDetector,
    [string]$Mask,
    [string[]]$References
)
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot 'backend\.venv\Scripts\python.exe'
if (!(Test-Path $python)) { throw 'Install backend dependencies first. See README.md.' }
$output = Join-Path $PSScriptRoot ("local-output\" + (New-Guid).Guid)
$params = @((Join-Path $PSScriptRoot 'backend\local.py'),(Resolve-Path -LiteralPath $Image).Path,$output)
if ($Mask) { $params += @('--mask',(Resolve-Path -LiteralPath $Mask).Path) }
foreach ($ref in $References) { $params += @('--reference',(Resolve-Path -LiteralPath $ref).Path) }
$vars = 'ENABLE_DIFFUSION','ENABLE_DETECTOR','DETECTOR_PATH','DDPM_PATH','OMP_NUM_THREADS'
$saved = @{}
foreach ($v in $vars) { $saved[$v] = [Environment]::GetEnvironmentVariable($v) }
try {
    $env:OMP_NUM_THREADS='4'
    $env:ENABLE_DETECTOR='0'
    if ($Diffusion) {
        $env:ENABLE_DIFFUSION='1'
        $dir = Join-Path $PSScriptRoot 'models\ddpm'
        if (Test-Path $dir) { $env:DDPM_PATH=$dir }
        $params += '--diffusion'
    }
    if ($ResearchDetector) {
        $env:ENABLE_DETECTOR='1'
        $dir = Join-Path $PSScriptRoot 'models\detector'
        if (Test-Path $dir) { $env:DETECTOR_PATH=$dir }
    }
    & $python @params
    if ($LASTEXITCODE -ne 0) { throw 'Processing failed.' }
    Write-Output (Join-Path $output 'report.pdf')
} finally {
    foreach ($v in $vars) { [Environment]::SetEnvironmentVariable($v,$saved[$v]) }
}
