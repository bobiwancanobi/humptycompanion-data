# .claude/hooks/format.ps1: format the file Claude just edited; exit 2 sends errors back to Claude
$f = ([Console]::In.ReadToEnd() | ConvertFrom-Json).tool_input.file_path
if (-not $f) { exit 0 }
if ($f -notmatch '\.py$') { exit 0 }
# Reload PATH from the registry so a freshly installed uv is found without restarting.
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
$out = uv run ruff format $f 2>&1
if ($LASTEXITCODE) { [Console]::Error.WriteLine(($out | Out-String)); exit 2 }
exit 0
