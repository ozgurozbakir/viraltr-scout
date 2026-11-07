$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$bin = Get-ChildItem -LiteralPath "$PSScriptRoot\tools\ffmpeg" -Filter ffmpeg.exe -Recurse | Select-Object -First 1 -ExpandProperty DirectoryName
if (-not $bin) { throw 'FFmpeg not found' }
$env:PATH = "$bin;$env:PATH"
& "$PSScriptRoot\.venv\Scripts\python.exe" -m pytest -q
if ($LASTEXITCODE -ne 0) { throw 'Local tests failed' }
