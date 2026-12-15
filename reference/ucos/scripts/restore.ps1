param(
    [Parameter(Mandatory = $true)]
    [string]$BackupArchive
)

$repoRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $repoRoot ".venv\Scripts\python.exe"
$resolvedArchive = (Resolve-Path -LiteralPath $BackupArchive).Path
Write-Host "Restore replaces the active UCOS database and merges product files. Stop the backend before continuing."
& $pythonPath (Join-Path $PSScriptRoot "restore.py") $resolvedArchive
if ($LASTEXITCODE -ne 0) { throw "UCOS restore failed with exit code $LASTEXITCODE" }
