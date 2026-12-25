param(
    [ValidateRange(1, 60)][int]$TimeoutMinutes = 15,
    [switch]$FailOnPolicy,
    [switch]$Resume,
    [switch]$RetryBlocked
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location $projectRoot
try {
    $scanArguments = @('scripts/security_scan.py', '--timeout-minutes', "$TimeoutMinutes")
    if ($FailOnPolicy) { $scanArguments += '--fail-on-policy' }
    if ($Resume) { $scanArguments += '--resume' }
    if ($RetryBlocked) { $scanArguments += '--retry-blocked' }
    & python @scanArguments
    if ($LASTEXITCODE -ne 0) { throw "Security analysis failed or policy rejected findings (exit $LASTEXITCODE). See security/reports." }
} finally { Pop-Location }
