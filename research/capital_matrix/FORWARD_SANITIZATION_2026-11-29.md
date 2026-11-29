# SP2L V3.1 forward artifact sanitizer

This is a local, read-only pseudonymization utility for the three forward-runner
artifacts. It does not upload data, connect to MT5, alter the runner, or make
trading decisions.

## Safety model

- Original artifacts are read-only.
- Output must be a new directory and cannot be nested inside a source file.
- Sensitive fields (account/login, credentials, contact/network identifiers,
  host and local path fields) are replaced with `[REDACTED]`.
- Recognized free-text fields (`comment`, `note`, `description`, `message`,
  `reason`, and `details`) are fully replaced with `[REDACTED]`; their contents
  are not needed for numeric trade research and may contain private annotations.
- Order/deal/position/ticket identifiers are replaced with stable HMAC-SHA256
  aliases. The 32-byte key remains local and must not be published.
- Price, timestamps, volume, profit, commission, swap, fees and other ordinary
  numeric research fields are retained.
- A structural parse gate runs before writing output.
- The manifest includes source and sanitized hashes, but no source values.

This is pseudonymization, not encryption or a guarantee of complete anonymity.
Unrecognized free-text keys and unfamiliar schemas still require manual review.
Never publish the output without inspecting the report and all three sanitized files.

## Local PowerShell usage

Run from the repository root after the change is available:

```powershell
$ErrorActionPreference = "Stop"
$root = Join-Path $env:USERPROFILE "Desktop\SP2L_FORWARD_INTAKE_20261129"
$out = Join-Path $env:USERPROFILE "Desktop\SP2L_FORWARD_PUBLIC_20261129"
$key = Join-Path $env:USERPROFILE "Desktop\.sp2l_forward_sanitizer.key"

python -m research.capital_matrix.forward_sanitizer `
  --events (Join-Path $root "SP2L_V3_1_XAUUSD_RR4_ACT40_FORWARD_EVENTS.jsonl") `
  --forward-state (Join-Path $root "sp2l_v3_1_xauusd_rr4_act40_forward_state.json") `
  --trailing-state (Join-Path $root "sp2l_v3_1_xauusd_rr4_act40_trailing_state.json") `
  --output-dir $out `
  --key-file $key

if ($LASTEXITCODE -ne 0) { throw "Sanitization failed; do not publish." }
Get-ChildItem -LiteralPath $out -File | Get-FileHash -Algorithm SHA256 |
  Format-Table Algorithm, Hash, Path -AutoSize
```

The output directory must not already exist. Keep the key file private and
reuse it for later batches if stable aliases across batches are required.
