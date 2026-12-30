param(
    [string]$Python = ".venv\Scripts\python.exe",
    [string]$Out = "Step 9 reproduction"
)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
if (Test-Path -LiteralPath $Out) { throw "Select a new output directory." }

function Invoke-StepNinePython {
    param([string[]]$Arguments)
    & $Python @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Step 9 command failed with exit code $LASTEXITCODE." }
}

$validationDir = Join-Path $Out "validation"
$validationFile = Join-Path $validationDir "validation.json"
$pilotDir = Join-Path $Out "pilot"
$networkTrace = Join-Path $pilotDir "p9-0-n16-m4-nominal-N5-C9A-net.gz"
Invoke-StepNinePython @("benchmark9.py","validation","--out",$validationDir)
Invoke-StepNinePython @("benchmark9.py","pilot","--out",$pilotDir,"--validation",$validationFile)
Invoke-StepNinePython @("summarize9.py",$pilotDir)
Invoke-StepNinePython @("audit9.py","--out",(Join-Path $Out "audit"),"--trace",$networkTrace)
Invoke-StepNinePython @("-m","unittest","discover","-s","tests","-p","test_benchmark9.py")

