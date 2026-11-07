# Local installation

Source: https://github.com/ozgurozbakir/viraltr-scout
Commit: 2b767c0e4e738190c56551076fbcce7642a61714
69 source files fetched through the connected GitHub reader. This is a source snapshot, not a Git clone. No remote write was performed.

Use `.venv/Scripts/python.exe` explicitly. Its base interpreter is currently managed by Codex; an independent Python installation is still needed for long-term operation outside Codex.

Run `Test-ViralTR-Local.ps1` to run offline unit tests. It sets FFmpeg PATH for that process only. It does not start Scout collection or the unattended Studio worker.

Do not run Run-ViralTR-Auto.ps1 on this snapshot: it expects a Git checkout and may start media downloads or API calls. No scheduled task was registered. No API keys were copied. Media downloads and paid API operations have not been authorized for a specific source or budget.

Goal Scout, Compact Storage quotas and Nova–Vega live coordination are subsequent development work; installing the existing repository does not implement those additions.
