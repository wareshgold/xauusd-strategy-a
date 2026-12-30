# Claude Independent SP2L Research Handoff

## Required checkout

Repository: https://github.com/wareshgold/xauusd-strategy-a
Branch: `research/claude-independent-sp2l-audit-20261230`
Base commit: `11c080df1c935285ee96b8ecd688e073f61a8746`

Claude must clone this exact branch, not `main` and not another branch:

```bash
git clone --branch research/claude-independent-sp2l-audit-20261230 --single-branch https://github.com/wareshgold/xauusd-strategy-a.git
cd xauusd-strategy-a
git status --short --branch
git rev-parse HEAD
```

Expected starting commit before any Claude-created research commits:
`11c080df1c935285ee96b8ecd688e073f61a8746`

## What this branch contains

This branch is based on the verified SP2L V3.1 runner commit and therefore contains the repository's tracked source, tests, and configuration as of that commit. Key reference files include:

- `scripts/run_sp2l_v3_1_xauusd_forward_test.py`
- `scripts/sp2l_v3_1_rr4_act40_config.py`
- `run_sp2l_author_replica_multi_symbol_forward_test.py` (locate and inspect in repository)
- V3.1 trailing/state/lifecycle helpers and associated tests (locate by imports and references).

Known reference configuration in `scripts/sp2l_v3_1_rr4_act40_config.py`:
- Version: `SP2L_V3_1_XAUUSD_RR4_ACT40_TRAIL40_20261101`
- Symbol base: XAUUSD
- Timeframe: M1
- P-Gap parameter: 1.0 price units
- Spike multiplier: 1.5
- Maximum SL distance: 10.0
- TP_R: 4.0
- Trailing distance: 4.0 pips / 0.4 price units
- Order mode: PENDING_LIMIT_RESEARCH
- SL anchor label: SPIKE_CANDLE_EXTREME_RESEARCH
- Pending TTL: 30 minutes
- Session policy: ALL_MARKET_HOURS
- Reference volume: 0.01 lots

These are implementation/configuration facts, not proof that every item is canonical source-confirmed strategy geometry. Audit the actual source and classify unresolved semantics explicitly.

## Critical safety notice

The runner source is included for inspection and independent reconstruction only. It is not an instruction to run the MT5 runner. Do not execute the live/forward runner, import it in a way that initializes MT5, connect to any account, submit orders, or use credentials. Some runner source contains execution-related environment defaults; never execute it.

Do not modify production or protected branches. Do all work in a separate local research workspace and, if needed, a new branch created from this handoff branch.

## Previous backtest status

The latest completed local Matrix/backtest package is NOT yet verified as present in this GitHub branch. Do not invent its metrics, infer a report filename, or treat a preliminary population/matrix as a completed backtest. Search this repository and the cloned checkout for committed reports and artifacts. If the latest completed backtest cannot be found, state that it is missing and request the exact artifact rather than claiming verification.

A local research workspace previously referenced by the owner is:
`F:\Mirzaei\Private\1\sp2l-mt5-market-data\20261228-DUKASCOPY-MATRIX-RUN`

This path is informational only and will not exist on another computer. Do not assume its contents are available. The owner must separately provide/commit the verified final report, trade ledger, config, dataset manifest, and hashes if they are not already tracked in this repository.

## Required research governance

- Source meaning outranks backtest performance.
- Do not invent P-Gap formula, AB=CD anchors/tolerance, fill semantics, or execution rules.
- Keep source-confirmed rules separate from research hypotheses and unresolved geometry.
- Reproduce the baseline before changing anything.
- Test entry, money management, and exit changes separately.
- Use chronological development/validation/fresh-holdout partitions.
- Include realistic spread, commission, slippage, tick/point/contract specs.
- No look-ahead, no optimistic intrabar ordering, no fabricated candles.
- Pending TTL starts at hypothetical MT5 order placement time; do not add setup-to-trigger timeout.
- Use evidence-supported dynamic broker/UTC offset only; otherwise mark affected intervals unresolved.
- Initial simulation capital: USD 1,000.
- Deliver reproducible code, configs, tests, per-trade ledger, equity/drawdown curves, dataset hashes, and a statistical report.
- No production BUY/SELL decisions and no live deployment.

Read `CLAUDE_PROMPT.md` before starting.
