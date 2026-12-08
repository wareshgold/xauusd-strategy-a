#requires -Version 5.1
$ErrorActionPreference = 'Stop'

function Assert-Equal([string]$Name, $Expected, $Actual) {
    if ($Expected -ne $Actual) {
        throw "$Name mismatch. Expected=[$Expected] Actual=[$Actual]"
    }
}

$repoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$sourceLauncher = Join-Path $repoRoot 'scripts\start_sp2l_v31_xauusd_foreground.ps1'
if (-not (Test-Path -LiteralPath $sourceLauncher -PathType Leaf)) {
    throw "Launcher source not found: $sourceLauncher"
}

$tempRoot = Join-Path ([IO.Path]::GetTempPath()) ("sp2l-foreground-test-" + [Guid]::NewGuid().ToString('N'))
$scriptsDir = Join-Path $tempRoot 'scripts'
New-Item -ItemType Directory -Path $scriptsDir -Force | Out-Null
$launcher = Join-Path $scriptsDir 'start_sp2l_v31_xauusd_foreground.ps1'
$runner = Join-Path $scriptsDir 'run_sp2l_v3_1_xauusd_forward_test.py'
$fakePython = Join-Path $tempRoot 'python.exe'
Copy-Item -LiteralPath $sourceLauncher -Destination $launcher
Set-Content -LiteralPath $runner -Value '# fake runner fixture' -Encoding ASCII

$originalNames = @(
    'SP2L_PENDING_SERVER_OFFSET_HOURS',
    'LIVE_TRADING_ENABLE',
    'ALLOW_REAL_EXECUTION',
    'SP2L_EXPECTED_ACCOUNT_LOGIN',
    'SP2L_EXPECTED_ACCOUNT_SERVER'
)
$original = @{}
foreach ($name in $originalNames) {
    $original[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
    [Environment]::SetEnvironmentVariable($name, "sentinel-$name", 'Process')
}
$oldFakeExit = [Environment]::GetEnvironmentVariable('FAKE_EXIT_CODE', 'Process')

try {
    $fakeSource = @'
using System;
public class FakePython {
    public static int Main(string[] args) {
        Console.WriteLine("FAKE_PYTHON_STDOUT");
        Console.Error.WriteLine("FAKE_PYTHON_STDERR");
        Console.WriteLine("FAKE_OFFSET=" + Environment.GetEnvironmentVariable("SP2L_PENDING_SERVER_OFFSET_HOURS"));
        Console.WriteLine("FAKE_LIVE=" + Environment.GetEnvironmentVariable("LIVE_TRADING_ENABLE"));
        Console.WriteLine("FAKE_ALLOW_REAL=" + Environment.GetEnvironmentVariable("ALLOW_REAL_EXECUTION"));
        Console.WriteLine("FAKE_LOGIN=" + Environment.GetEnvironmentVariable("SP2L_EXPECTED_ACCOUNT_LOGIN"));
        Console.WriteLine("FAKE_SERVER=" + Environment.GetEnvironmentVariable("SP2L_EXPECTED_ACCOUNT_SERVER"));
        Console.WriteLine("FAKE_ARG0=" + (args.Length > 0 ? args[0] : "<missing>"));
        Console.WriteLine("FAKE_ARG1=" + (args.Length > 1 ? args[1] : "<missing>"));
        int code;
        return Int32.TryParse(Environment.GetEnvironmentVariable("FAKE_EXIT_CODE"), out code) ? code : 0;
    }
}
'@
    Add-Type -TypeDefinition $fakeSource -Language CSharp -OutputAssembly $fakePython -OutputType ConsoleApplication

    [Environment]::SetEnvironmentVariable('FAKE_EXIT_CODE', '0', 'Process')
    $firstOutput = @(& $launcher -ServerOffsetHours 2 -PythonExe $fakePython -EnableDemoExecution -ExpectedAccountLogin '123456' -ExpectedAccountServer 'OtetGroup-MT5' 2>&1 | ForEach-Object { "$_" }) -join [Environment]::NewLine
    if ($firstOutput -notmatch 'FAKE_PYTHON_STDOUT') { throw 'Foreground stdout marker was not visible to the caller.' }
    if ($firstOutput -notmatch 'FAKE_PYTHON_STDERR') { throw 'Foreground stderr marker was not visible to the caller.' }
    foreach ($expected in @('FAKE_OFFSET=2','FAKE_LIVE=true','FAKE_ALLOW_REAL=true','FAKE_LOGIN=123456','FAKE_SERVER=OtetGroup-MT5','FAKE_ARG0=-u')) {
        if ($firstOutput -notmatch [regex]::Escape($expected)) { throw "Missing expected child evidence: $expected" }
    }
    if ($firstOutput -notmatch [regex]::Escape("FAKE_ARG1=$runner")) { throw 'Runner script path was not passed as the second child argument.' }
    Assert-Equal 'First child exit code' 0 $global:LASTEXITCODE

    foreach ($name in $originalNames) {
        Assert-Equal "Environment restore after demo run: $name" "sentinel-$name" ([Environment]::GetEnvironmentVariable($name, 'Process'))
    }

    [Environment]::SetEnvironmentVariable('FAKE_EXIT_CODE', '7', 'Process')
    $secondOutput = @(& $launcher -ServerOffsetHours 2 -PythonExe $fakePython -ExpectedAccountLogin '654321' -ExpectedAccountServer 'OtetGroup-MT5' 2>&1 | ForEach-Object { "$_" }) -join [Environment]::NewLine
    foreach ($expected in @('FAKE_LIVE=false','FAKE_ALLOW_REAL=false','FAKE_LOGIN=654321')) {
        if ($secondOutput -notmatch [regex]::Escape($expected)) { throw "Missing expected default-off evidence: $expected" }
    }
    Assert-Equal 'Non-zero child exit code propagation' 7 $global:LASTEXITCODE

    foreach ($name in $originalNames) {
        Assert-Equal "Environment restore after default-off run: $name" "sentinel-$name" ([Environment]::GetEnvironmentVariable($name, 'Process'))
    }

    # Exercise cleanup when an isolated fake native child is forcibly terminated.
    # This is a process-termination test, not a claim that it reproduces an interactive Ctrl+C.
    $longRunningSource = @'
using System;
using System.IO;
using System.Threading;
using System.Diagnostics;
public class LongRunningFakePython {
    public static int Main(string[] args) {
        File.WriteAllText(Environment.GetEnvironmentVariable("FAKE_PID_FILE"),
            Process.GetCurrentProcess().Id.ToString());
        Thread.Sleep(Timeout.Infinite);
        return 0;
    }
}
'@
    $longRunningPython = Join-Path $tempRoot 'long-running-python.exe'
    $pidFile = Join-Path $tempRoot 'fake-child.pid'
    $reportFile = Join-Path $tempRoot 'termination-report.json'
    $nestedOutput = Join-Path $tempRoot 'nested-powershell.out'
    $nestedError = Join-Path $tempRoot 'nested-powershell.err'
    Add-Type -TypeDefinition $longRunningSource -Language CSharp -OutputAssembly $longRunningPython -OutputType ConsoleApplication

    $wrapperFile = Join-Path $tempRoot 'invoke-launcher-and-report.ps1'
    $wrapperSource = @'
$ErrorActionPreference = 'Stop'
$names = @(
    'SP2L_PENDING_SERVER_OFFSET_HOURS',
    'LIVE_TRADING_ENABLE',
    'ALLOW_REAL_EXECUTION',
    'SP2L_EXPECTED_ACCOUNT_LOGIN',
    'SP2L_EXPECTED_ACCOUNT_SERVER'
)
foreach ($name in $names) {
    [Environment]::SetEnvironmentVariable($name, "termination-sentinel-$name", 'Process')
}
[Environment]::SetEnvironmentVariable('FAKE_PID_FILE', '__PID_FILE__', 'Process')
& '__LAUNCHER__' -ServerOffsetHours 2 -PythonExe '__FAKE_PYTHON__' -ExpectedAccountLogin '777777' -ExpectedAccountServer 'OtetGroup-MT5'
$report = @{}
foreach ($name in $names) {
    $report[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}
$report['LASTEXITCODE'] = $global:LASTEXITCODE
$report | ConvertTo-Json | Set-Content -LiteralPath '__REPORT_FILE__' -Encoding UTF8
'@
    $wrapperSource = $wrapperSource.Replace('__PID_FILE__', $pidFile)
    $wrapperSource = $wrapperSource.Replace('__LAUNCHER__', $launcher)
    $wrapperSource = $wrapperSource.Replace('__FAKE_PYTHON__', $longRunningPython)
    $wrapperSource = $wrapperSource.Replace('__REPORT_FILE__', $reportFile)
    Set-Content -LiteralPath $wrapperFile -Value $wrapperSource -Encoding UTF8

    $powershellExe = Join-Path $PSHOME 'powershell.exe'
    $nestedArgs = '-NoProfile -ExecutionPolicy Bypass -File "' + $wrapperFile + '"'
    $nested = Start-Process -FilePath $powershellExe -ArgumentList $nestedArgs -PassThru -WindowStyle Hidden -RedirectStandardOutput $nestedOutput -RedirectStandardError $nestedError

    $deadline = [DateTime]::UtcNow.AddSeconds(20)
    while (-not (Test-Path -LiteralPath $pidFile) -and [DateTime]::UtcNow -lt $deadline -and -not $nested.HasExited) {
        Start-Sleep -Milliseconds 100
        $nested.Refresh()
    }
    if (-not (Test-Path -LiteralPath $pidFile)) {
        if (-not $nested.HasExited) { Stop-Process -Id $nested.Id -Force }
        throw 'Timed out waiting for the isolated fake native child to start.'
    }

    $fakeChildId = [int](Get-Content -LiteralPath $pidFile -Raw)
    Stop-Process -Id $fakeChildId -Force
    if (-not $nested.WaitForExit(20000)) {
        Stop-Process -Id $nested.Id -Force
        throw 'Nested PowerShell did not return after fake child termination.'
    }
    $nested.Refresh()
    if (-not (Test-Path -LiteralPath $reportFile)) {
        $errText = if (Test-Path -LiteralPath $nestedError) { Get-Content -LiteralPath $nestedError -Raw } else { '' }
        throw "Cleanup report missing after child termination. NestedExit=$($nested.ExitCode) Error=$errText"
    }
    $terminationReport = Get-Content -LiteralPath $reportFile -Raw | ConvertFrom-Json
    foreach ($name in $originalNames) {
        Assert-Equal "Environment restore after forced child termination: $name" "termination-sentinel-$name" $terminationReport.$name
    }
    # Forced termination should produce a non-zero child status. The nested host
    # intentionally propagates that status; it is not a harness failure.
    if ([int]$terminationReport.LASTEXITCODE -eq 0) {
        throw 'Forced child termination did not produce a non-zero runner exit status.'
    }
    Assert-Equal 'Nested host exit matches propagated child exit' ([int]$terminationReport.LASTEXITCODE) ([int]$nested.ExitCode)

    # Clear the intentionally propagated non-zero status so the test host exits successfully.
    $global:LASTEXITCODE = 0
    Write-Output 'FOREGROUND_LAUNCHER_TESTS=PASS'
    Write-Output 'STDOUT_VISIBLE=True'
    Write-Output 'STDERR_VISIBLE=True'
    Write-Output 'DEMO_SWITCH_EXPLICIT=True'
    Write-Output 'DEFAULT_EXECUTION_FLAGS=false'
    Write-Output 'ENVIRONMENT_RESTORED=True'
    Write-Output 'CHILD_EXIT_CODE_PROPAGATED=True'
}
finally {
    foreach ($name in $originalNames) {
        [Environment]::SetEnvironmentVariable($name, $original[$name], 'Process')
    }
    [Environment]::SetEnvironmentVariable('FAKE_EXIT_CODE', $oldFakeExit, 'Process')
    if (Test-Path -LiteralPath $tempRoot) {
        Remove-Item -LiteralPath $tempRoot -Recurse -Force
    }
}
