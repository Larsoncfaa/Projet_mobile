$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
$supervisorScript = Join-Path $PSScriptRoot 'phase_f_tunnels.py'
$statePath = Join-Path $taskRoot '.kind-lab/phase-f/tunnel-supervisor.json'
if (Test-Path -LiteralPath $statePath) {
    $state = Get-Content -LiteralPath $statePath -Raw | ConvertFrom-Json
    $existing = Get-CimInstance Win32_Process -Filter "ProcessId=$($state.pid)" -ErrorAction SilentlyContinue
    if ($existing -and $existing.CommandLine -like '*phase_f_tunnels.py*') {
        Write-Output 'Phase-F metrics tunnel already supervised.'
        exit 0
    }
}
$pythonExe = (Get-Command python).Source
Start-Process -FilePath $pythonExe -ArgumentList @('-B', "`"$supervisorScript`"") -WorkingDirectory $taskRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $taskRoot '.kind-lab/phase-f/tunnel-supervisor.out.log') -RedirectStandardError (Join-Path $taskRoot '.kind-lab/phase-f/tunnel-supervisor.err.log') | Out-Null
Write-Output 'Started localhost-only metrics tunnel supervisor.'
