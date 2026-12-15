$repoRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $repoRoot ".venv\Scripts\python.exe"
& $pythonPath (Join-Path $PSScriptRoot "backup.py")
if ($LASTEXITCODE -ne 0) { throw "UCOS backup failed with exit code $LASTEXITCODE" }
