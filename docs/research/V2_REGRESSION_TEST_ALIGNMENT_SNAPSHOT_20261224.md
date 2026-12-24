# V2 Regression Test Alignment Snapshot — 2026-12-24

## Purpose

Record why two existing V2 test files were adjusted during the MT5 lifecycle integration regression pass. This is a test-alignment snapshot, not a strategy-rule change.

## Evidence reviewed

- Matrix implementation history: commit `6da2f6fd`, “Align matrix symbols with XAUUSD and FX population”.
- Before that commit, the matrix generated `ROBUSTNESS_DIAGNOSTIC` cases across BTCUSD/USTEC/DJ30 and M1/M5/M15.
- Commit `6da2f6fd` deliberately changed the matrix to:
  - `PRIMARY`: XAUUSD, M1, four session windows.
  - `FX_M1`: USDJPY, EURJPY, GBPUSD, GBPJPY, EURUSD, USDCHF, USDCAD; M1, full-day (no session bounds).
- The old matrix test still expected the retired `ROBUSTNESS_DIAGNOSTIC`, BTCUSD and M15 population, so it no longer described the implementation after that commit.
- The V2 detector tests compared floating-point arithmetic results to decimal literals with exact equality. For example, subtracting 99.9 from 105.0 yields the binary float representation `5.099999999999994`, not an exactly representable `5.1`.

## Changes made

1. In `tests/test_sp2l_strategy_a_v2_detector.py`, use `pytest.approx` for the calculated BUY/SELL risk and TP values. This preserves the expected numeric values while allowing normal floating-point representation tolerance.
2. In `tests/test_sp2l_v2_test_matrix.py`, replace the stale legacy robustness assertions with assertions for the current `FX_M1` population: the seven configured FX symbols, M1 only, and no session bounds.
3. No production or research strategy implementation was changed. In particular, no detector formula, entry/SL/TP behavior, symbol universe, timeframe, or matrix generator logic was modified.

## Validation status

- Before this alignment: broad targeted regression reported 97 passed and 3 failed.
- The two detector failures were exact-float assertion failures.
- The matrix failure was a stale test expectation relative to commit `6da2f6fd`.
- Re-run the two affected test files after pulling this commit. Passing tests will validate test/code consistency only; they do not establish a canonical SP2L rule or trading edge.

## Scope and safety

- Branch: `research/mt5-lifecycle-runner-integration-20261224`
- Base before these edits: `56824f27edf80d3da647e3f399652bfaa830cf79`
- Test-only changes plus this explanatory snapshot.
- No merge, no MT5 terminal interaction, and no modification to the protected V3.1 runner.
