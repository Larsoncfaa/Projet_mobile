param([switch]$RestoreTest, [string]$BackupDirectory)
$ErrorActionPreference = 'Stop'
$taskRoot = Split-Path -Parent $PSScriptRoot
Push-Location $taskRoot
try {
    $python = Join-Path $taskRoot '.venv/Scripts/python.exe'
    $arguments = @('-B', 'scripts/backup_project.py')
    if ($RestoreTest) { $arguments += '--restore-test' }
    if ($BackupDirectory) { $arguments += @('--existing-backup', $BackupDirectory) }
    & $python @arguments
    if ($LASTEXITCODE -ne 0) { throw 'Backup or isolated restoration failed; inspect private diagnostics.' }
} finally { Pop-Location }
