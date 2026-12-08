#requires -Version 5.1
<#
Runs the SP2L V3.1 research runner in the current PowerShell host.
Unlike start_sp2l_v31_xauusd_forward.ps1, this script does not detach the
runner or redirect its stdout/stderr. Native output remains visible here.

This launcher does not change runner logic, MT5 configuration, or strategy
configuration. Demo execution is opt-in and the runner's own DEMO-only,
identity, clock, symbol, inventory, and singleton-lock gates remain required.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateRange(-12, 14)]
    [int]$ServerOffsetHours,

    [string]$PythonExe = (Join-Path (Split-Path -Parent $PSScriptRoot) '.venv\Scripts\python.exe'),

    [switch]$EnableDemoExecution,

    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$ExpectedAccountLogin,

    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$ExpectedAccountServer
)

$ErrorActionPreference = 'Stop'
$scriptsRoot = $PSScriptRoot
$runnerScript = Join-Path $scriptsRoot 'run_sp2l_v3_1_xauusd_forward_test.py'

if (-not (Test-Path -LiteralPath $PythonExe -PathType Leaf)) {
    throw "Python executable not found: $PythonExe"
}
if (-not (Test-Path -LiteralPath $runnerScript -PathType Leaf)) {
    throw "Runner script not found: $runnerScript"
}

# Fast duplicate check. The runner's OS-level singleton lock remains authoritative.
$existing = @(Get-CimInstance Win32_Process | Where-Object {
    $_.CommandLine -and
    $_.CommandLine.IndexOf($runnerScript, [StringComparison]::OrdinalIgnoreCase) -ge 0
})
if ($existing.Count -gt 0) {
    $ids = ($existing | ForEach-Object { [string]$_.ProcessId }) -join ','
    throw "Runner already appears active (PID(s): $ids). No process was changed."
}

$envNames = @(
    'SP2L_PENDING_SERVER_OFFSET_HOURS',
    'LIVE_TRADING_ENABLE',
    'ALLOW_REAL_EXECUTION',
    'SP2L_EXPECTED_ACCOUNT_LOGIN',
    'SP2L_EXPECTED_ACCOUNT_SERVER'
)
$previous = @{}
foreach ($name in $envNames) {
    $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}

$executionValue = if ($EnableDemoExecution) { 'true' } else { 'false' }
$runnerExitCode = 1
$locationPushed = $false
$previousErrorActionPreference = $ErrorActionPreference

try {
    [Environment]::SetEnvironmentVariable('SP2L_PENDING_SERVER_OFFSET_HOURS', [string]$ServerOffsetHours, 'Process')
    [Environment]::SetEnvironmentVariable('LIVE_TRADING_ENABLE', $executionValue, 'Process')
    [Environment]::SetEnvironmentVariable('ALLOW_REAL_EXECUTION', $executionValue, 'Process')
    [Environment]::SetEnvironmentVariable('SP2L_EXPECTED_ACCOUNT_LOGIN', $ExpectedAccountLogin, 'Process')
    [Environment]::SetEnvironmentVariable('SP2L_EXPECTED_ACCOUNT_SERVER', $ExpectedAccountServer, 'Process')

    Push-Location -LiteralPath $scriptsRoot
    $locationPushed = $true

    Write-Host 'SP2L V3.1 FOREGROUND RUNNER'
    Write-Host ("ROOT=" + (Split-Path -Parent $scriptsRoot))
    Write-Host ("PYTHON=" + $PythonExe)
    Write-Host ("SERVER_OFFSET_HOURS=" + $ServerOffsetHours)
    Write-Host ("DEMO_EXECUTION_REQUESTED=" + [string][bool]$EnableDemoExecution)
    Write-Host 'OUTPUT_MODE=FOREGROUND | STDOUT=VISIBLE | STDERR=VISIBLE'
    Write-Host 'Press Ctrl+C in this PowerShell window to interrupt the runner.'

    # In Windows PowerShell 5.1, native stderr is surfaced on the error stream.
    # Keep it visible without allowing ErrorActionPreference=Stop to abort cleanup.
    $ErrorActionPreference = 'Continue'
    & $PythonExe -u $runnerScript
    $runnerExitCode = $LASTEXITCODE
    if ($null -eq $runnerExitCode) { $runnerExitCode = 1 }
}
finally {
    try {
        if ($locationPushed) {
            Pop-Location
        }
    }
    finally {
        $ErrorActionPreference = $previousErrorActionPreference
        foreach ($name in $envNames) {
            [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process')
        }
    }
}

$global:LASTEXITCODE = [int]$runnerExitCode
Write-Host ("RUNNER_PROCESS_EXIT_CODE=" + $runnerExitCode)
