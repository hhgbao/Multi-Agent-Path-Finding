param([string]$Out = "DAgger reproduction", [string]$Python = ".venv\Scripts\python.exe", [string]$Teacher = ".venv\Scripts\python.exe")
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
if (Test-Path -LiteralPath $Out) { throw "Select a new output directory" }
function Invoke-StageEight {
    param([string]$Interpreter,[string[]]$Arguments)
    & $Interpreter @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Failed $Arguments" }
}
$parent = "checkpoints/bc"
foreach ($i in 1,2) {
    $folder = Join-Path $Out "r$i"
    Invoke-StageEight $Python @("collect8.py",$parent,"$i",$folder)
    Invoke-StageEight $Teacher @("label8.py",$folder)
    Invoke-StageEight $Python @("train8.py",$Out,"$i")
    Invoke-StageEight $Python @("train8.py",$Out,"$i","--control")
    $parent = Join-Path $folder "model"
}
Invoke-StageEight $Teacher @("audit8.py",$Out)
Invoke-StageEight $Python @("evaluate8.py",$Out)
Get-Content -LiteralPath (Join-Path $Out "summary.json")
