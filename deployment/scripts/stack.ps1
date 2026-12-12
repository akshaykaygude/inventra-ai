param([Parameter(Mandatory)][string]$Action)
$ErrorActionPreference = 'Stop'
python "$PSScriptRoot/stack.py" $Action
exit $LASTEXITCODE
