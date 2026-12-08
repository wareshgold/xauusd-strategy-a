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

    # The non-zero child code was asserted above; clear it so the test host exits successfully.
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
