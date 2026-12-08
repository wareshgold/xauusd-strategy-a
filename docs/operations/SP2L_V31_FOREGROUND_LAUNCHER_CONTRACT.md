# SP2L V3.1 Foreground Launcher Contract

**Status:** Research implementation; not approved for operational use until the Windows PowerShell 5.1 contract test passes and the operator completes a local no-MT5 smoke test.

## Purpose

The existing `start_sp2l_v31_xauusd_forward.ps1` uses `Start-Process` with redirected stdout/stderr. That launches the Python runner detached from the invoking PowerShell host and does not satisfy the operator requirement that the live log remain visible in the existing PowerShell 1 window.

The separate `start_sp2l_v31_xauusd_foreground.ps1` uses the PowerShell call operator (`&`) to run Python in the current host. It does not open a new PowerShell or Python console and does not redirect child stdout/stderr to files.

## Contract

- Requires Windows PowerShell 5.1.
- Requires explicit `ServerOffsetHours`, `ExpectedAccountLogin`, and `ExpectedAccountServer`.
- Checks that the Python executable and V3.1 runner script exist.
- Performs a read-only CIM duplicate-process precheck. The runner's own OS-level singleton lock remains authoritative.
- Sets the same five process-scoped environment variables used by the existing launcher.
- `LIVE_TRADING_ENABLE` and `ALLOW_REAL_EXECUTION` default to `false`; both become `true` only when the operator explicitly supplies `-EnableDemoExecution`.
- The environment variables are restored in `finally`, including when the child returns a non-zero exit code or PowerShell unwinds the invocation.
- Child stdout and stderr remain attached to the invoking PowerShell host. Native stderr is allowed through without making cleanup fail under Windows PowerShell 5.1.
- The child's exit code is copied to `$global:LASTEXITCODE` and printed.
- It does not edit the existing launcher, Runner, strategy configuration, MT5 files, or operational state.

## Important Runner interaction

The V3.1 entry script currently uses `os.environ.setdefault("LIVE_TRADING_ENABLE", "true")` and `os.environ.setdefault("ALLOW_REAL_EXECUTION", "true")`. Therefore direct execution without a launcher can inherit those defaults. This foreground launcher explicitly sets both variables on every invocation, so omitting `-EnableDemoExecution` leaves them false and preserves the Gateway dry-run gate.

The switch name is intentionally `EnableDemoExecution`: it does not authorize a real account. The underlying Runner still requires its DEMO-only account check and the existing identity, clock, symbol, inventory, and singleton-lock guards. No guard is bypassed by this wrapper.

## Validation

The PowerShell test compiles a tiny fake child executable and invokes the launcher against a temporary fixture. It verifies:

1. stdout and stderr are visible to the caller;
2. the Python argument contract is `-u` followed by the runner script path;
3. the server offset and expected account identity are passed through;
4. execution flags are true only with the explicit demo switch;
5. the five process environment variables are restored after each invocation; and
6. a non-zero child exit code is propagated; and
7. an isolated nested PowerShell host restores its process environment after its fake native child is forcibly terminated and records a non-zero native child status; the nested PowerShell host's own exit code is not treated as portable across Windows host-unwinding behavior.

The test does not import Python, connect to MT5, access account data, create orders, or modify the operational Runner.

GitHub Actions runs this contract test on Windows PowerShell. A passing CI result is necessary but not sufficient for operational approval. The forced-termination case is not equivalent to an interactive Ctrl+C. A local no-MT5 smoke test and a separate interactive Ctrl+C/cleanup review are still required before considering use with the real Runner.

## Not in scope

- No changes to Runner defaults or Gateway execution code.
- No changes to the existing launcher.
- No Runner restart or MT5 connection.
- No changes to canonical or research strategy configuration.
- No claim that the observer or launcher is completely side-effect-free.
