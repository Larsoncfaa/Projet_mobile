<# Nettoyage limite aux artefacts regenerables. Sans -Apply : diagnostic uniquement. #>
[CmdletBinding()]
param([switch]$Apply)
$ErrorActionPreference = 'Stop'
$workspaceRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..')).TrimEnd('\')
$workspacePrefix = $workspaceRoot + '\'
$candidates = [Collections.Generic.List[object]]::new()
$cacheNames = @('__pycache__', '.pytest_cache', '.mypy_cache', '.ruff_cache')
$excludedNames = @('.git', '.venv', '.tools', '.foundation-work', '.security-work', '.kind-lab', 'data', 'results', 'backups', 'secrets', 'node_modules')

function Assert-WorkspacePath([string]$Path) {
    $absolute = [IO.Path]::GetFullPath($Path)
    if (-not $absolute.StartsWith($workspacePrefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Target outside workspace: $absolute"
    }
    $relative = $absolute.Substring($workspacePrefix.Length)
    $cursor = $workspaceRoot
    foreach ($part in $relative.Split('\')) {
        $cursor = Join-Path $cursor $part
        $entry = Get-Item -LiteralPath $cursor -Force
        if ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Link excluded: $cursor" }
    }
    return $absolute
}

function Add-Candidate([string]$Path, [string]$Reason) {
    if (-not (Test-Path -LiteralPath $Path)) { return }
    $absolute = Assert-WorkspacePath $Path
    $relative = $absolute.Substring($workspacePrefix.Length).Replace('\', '/')
    $tracked = @(& git -C $workspaceRoot ls-files -- $relative)
    if ($LASTEXITCODE -ne 0) { throw 'Cannot verify tracked files; cleanup stopped.' }
    if ($tracked.Count -gt 0) { Write-Warning "Tracked content preserved: $relative"; return }
    $entry = Get-Item -LiteralPath $absolute -Force
    $files = @($entry)
    if ($entry.PSIsContainer) {
        $children = @(Get-ChildItem -LiteralPath $absolute -Force -Recurse)
        if (@($children | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }).Count) {
            throw "Directory containing links excluded: $relative"
        }
        $files = @($children | Where-Object { -not $_.PSIsContainer })
    }
    $bytes = ($files | Measure-Object -Property Length -Sum).Sum
    if ($null -eq $bytes) { $bytes = 0 }
    $candidates.Add([pscustomobject]@{ path=$relative; reason=$Reason; files=$files.Count; bytes=[long]$bytes; removed=$false })
}

function Find-Caches([string]$Directory) {
    foreach ($child in Get-ChildItem -LiteralPath $Directory -Directory -Force) {
        if ($child.Attributes -band [IO.FileAttributes]::ReparsePoint) { continue }
        if ($child.Name -in $cacheNames) { Add-Candidate $child.FullName 'Regenerable Python/test cache'; continue }
        if ($child.Name -notin $excludedNames) { Find-Caches $child.FullName }
    }
}

Find-Caches $workspaceRoot

# Only Fanal (layer analysis cache), not the DBs required by offline scan scripts.
$fanal = Join-Path $workspaceRoot '.security-work\cache\fanal'
if (Test-Path -LiteralPath $fanal) {
    $runningIds = @(& docker ps -q)
    if ($LASTEXITCODE -ne 0) { throw 'Docker inventory unavailable; cleanup stopped before deleting anything.' }
    $mountInUse = $false
    if ($runningIds.Count -gt 0) {
        $inventory = & docker inspect @runningIds
        if ($LASTEXITCODE -ne 0) { throw 'Docker mount inventory failed; cleanup stopped.' }
        foreach ($container in ($inventory | ConvertFrom-Json)) {
            foreach ($mount in $container.Mounts) {
                $source = ([string]$mount.Source).Replace('\','/').ToLowerInvariant()
                if ($source.Contains('/.security-work/cache') -or $source.EndsWith('/.security-work')) { $mountInUse = $true }
            }
        }
    }
    if (-not $mountInUse) { Add-Candidate $fanal 'Unused regenerable Trivy layer cache; vulnerability DBs retained' }
    else { Write-Warning 'Trivy cache mounted by an active container: preserved.' }
}

$download = Join-Path $workspaceRoot '.foundation-work\dashboard-redesign\taxi_zones_download.geojson'
$asset = Join-Path $workspaceRoot 'dashboard\assets\taxi_zones.geojson'
if ((Test-Path -LiteralPath $download) -and (Test-Path -LiteralPath $asset)) {
    if ((Get-FileHash -LiteralPath $download -Algorithm SHA256).Hash -eq (Get-FileHash -LiteralPath $asset -Algorithm SHA256).Hash) {
        Add-Candidate $download 'Byte-identical download; dashboard asset and provenance retained'
    }
}

$candidates | Format-Table path, files, bytes, reason -AutoSize
$totalBytes = [long](($candidates | Measure-Object -Property bytes -Sum).Sum)
Write-Output ("Selected: {0} targets, {1:N2} MiB" -f $candidates.Count, ($totalBytes / 1MB))
if (-not $Apply) { Write-Output 'Diagnostic only. Add -Apply to remove these exact categories.'; return }

foreach ($candidate in $candidates) {
    $target = Assert-WorkspacePath (Join-Path $workspaceRoot $candidate.path)
    Remove-Item -LiteralPath $target -Recurse -Force
    if (Test-Path -LiteralPath $target) { throw "Removal incomplete: $($candidate.path)" }
    $candidate.removed = $true
}
$report = [ordered]@{
    utc=[DateTime]::UtcNow.ToString('o'); targets=$candidates.Count; files=($candidates | Measure-Object -Property files -Sum).Sum
    removed_bytes=$totalBytes; items=@($candidates.ToArray())
    preserved=@('production data and volumes','backups','audit reports','Python dependencies','Kubernetes tools and credentials','Trivy vulnerability DBs','all tracked source files')
}
$report | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $workspaceRoot 'docs\nettoyage-resultats.json') -Encoding utf8
Write-Output 'Cleanup complete. Report: docs/nettoyage-resultats.json'
