<#
Lists generated project files by default. Use -Apply to remove the verified targets.
HBDS snapshots use embed_hbds_schema.py; this script never touches database storage,
migration archives, qualification reports, credentials, or tracked source files.
#>
[CmdletBinding()]
param([switch]$Apply)
$ErrorActionPreference = 'Stop'
$taskRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$taskPrefix = $taskRoot.TrimEnd('\') + '\'
$taskCandidates = @()
foreach ($taskName in @('tmp', '.codex_previews', '.pytest_cache', '.mypy_cache', '.ruff_cache', '.cache')) {
    $taskPath = Join-Path $taskRoot $taskName
    if (Test-Path -LiteralPath $taskPath) { $taskCandidates += Get-Item -LiteralPath $taskPath -Force }
}
$taskCandidates += Get-ChildItem -LiteralPath $taskRoot -Directory -Force | Where-Object {
    $_.Name -like '.tmp-collab-browser-profile-*' -or $_.Name -like '.tmp-edge-profile-*'
}
foreach ($taskFolder in @('.', 'scripts', 'tools', 'tests_and_integration/scripts')) {
    $taskPath = Join-Path $taskRoot $taskFolder
    if ($taskFolder -eq '.') {
        $taskCandidates += Get-ChildItem -LiteralPath $taskPath -Directory -Force | Where-Object { $_.Name -eq '__pycache__' }
    } elseif (Test-Path -LiteralPath $taskPath) {
        $taskCandidates += Get-ChildItem -LiteralPath $taskPath -Directory -Recurse -Force | Where-Object { $_.Name -eq '__pycache__' }
    }
}
$taskTargets = @()
foreach ($taskCandidate in ($taskCandidates | Sort-Object { $_.FullName.Length })) {
    $taskPath = (Resolve-Path -LiteralPath $taskCandidate.FullName).Path
    if (-not $taskPath.StartsWith($taskPrefix, [StringComparison]::OrdinalIgnoreCase)) { throw "Outside project: $taskPath" }
    $taskCovered = $false
    foreach ($taskParent in $taskTargets) {
        if ($taskPath -eq $taskParent -or $taskPath.StartsWith($taskParent + '\', [StringComparison]::OrdinalIgnoreCase)) { $taskCovered = $true }
    }
    if (-not $taskCovered) { $taskTargets += $taskPath }
}
$taskProcesses = Get-CimInstance Win32_Process | Where-Object { $_.Name -in @('python.exe', 'py.exe', 'msedge.exe', 'chrome.exe') }
$taskPlan = @()
foreach ($taskTarget in $taskTargets) {
    $taskItem = Get-Item -LiteralPath $taskTarget -Force
    if ($taskItem.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Linked target: $taskTarget" }
    $taskChildren = @(Get-ChildItem -LiteralPath $taskTarget -Recurse -Force)
    if ($taskChildren | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }) { throw "Linked child: $taskTarget" }
    if ($taskProcesses | Where-Object { $_.CommandLine -and $_.CommandLine.Contains($taskTarget) }) { throw "Active process uses $taskTarget" }
    $taskRelative = $taskTarget.Substring($taskPrefix.Length).Replace('\', '/')
    $taskTracked = @(git -C $taskRoot ls-files -- $taskRelative)
    if ($LASTEXITCODE -ne 0 -or $taskTracked.Count -gt 0) { throw "Cannot establish an untracked generated target: $taskRelative" }
    $taskFiles = @($taskChildren | Where-Object { -not $_.PSIsContainer })
    $taskBytes = 0L
    foreach ($taskFile in $taskFiles) { $taskBytes += $taskFile.Length }
    $taskPlan += [pscustomobject]@{ path=$taskRelative; files=$taskFiles.Count; bytes=$taskBytes }
}
$taskPlan | ConvertTo-Json -Depth 3
if ($Apply) {
    foreach ($taskTarget in $taskTargets) {
        $taskResolved = (Resolve-Path -LiteralPath $taskTarget).Path
        if ($taskResolved -ne $taskTarget -or -not $taskResolved.StartsWith($taskPrefix, [StringComparison]::OrdinalIgnoreCase)) { throw 'Cleanup path changed' }
        Remove-Item -LiteralPath $taskTarget -Recurse -Force
    }
}
