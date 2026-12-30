param(
    [string]$Python = ".venv\Scripts\python.exe",
    [string]$Out = "Report replay reproduction"
)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$selection = Get-Content -Raw -LiteralPath ".\evidence-step10\report\replay_selection.json" | ConvertFrom-Json
foreach ($entry in $selection.PSObject.Properties) {
    foreach ($job in $entry.Value.jobs) {
        $folder = Join-Path $Out "$($entry.Name)-$job"
        & $Python .\run10.py --out $folder --replay $job
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath (Join-Path $folder ("replay-{0:d4}.json.gz" -f [int]$job)))) {
            throw "Replay failed for job $job"
        }
    }
}
