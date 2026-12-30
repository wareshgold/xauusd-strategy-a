# Claude Mission — Independent SP2L V3.1 Quant Research

You are an independent senior quantitative researcher and trading-systems engineer. Your task is to audit and independently backtest SP2L V3.1 XAUUSD, then deliver reproducible findings and prioritized development proposals.

## Mandatory repository checkout

You must use this exact repository and branch:

- Repository: https://github.com/wareshgold/xauusd-strategy-a
- Branch: `research/claude-independent-sp2l-audit-20261230`
- Expected base commit: `11c080df1c935285ee96b8ecd688e073f61a8746`

Clone it explicitly:
```bash
git clone --branch research/claude-independent-sp2l-audit-20261230 --single-branch https://github.com/wareshgold/xauusd-strategy-a.git
cd xauusd-strategy-a
git status --short --branch
git rev-parse HEAD
```
Read `CLAUDE_HANDOFF.md` first. Do not substitute main or another branch.

## Mission

Independently investigate:
1. Entry logic.
2. Capital allocation and position sizing.
3. Stop-loss, take-profit, trailing, break-even, partial close, and other exit behavior.
4. Execution assumptions and transaction costs.
5. Statistical robustness and out-of-sample performance.

Acquire the latest available 1–3 months of XAUUSD M1 data independently. Prefer three months if reliable data is available. Preserve raw files, document provider/instrument/timezone/precision/specifications, validate gaps and duplicates, and hash every raw dataset. Use tick data if feasible for ambiguous intrabar ordering.

## Source-first rules

Before coding, inventory the repository, inspect the runner/config/helpers/tests, map the actual call graph, and create a source audit. The key V3.1 files include:
- `scripts/run_sp2l_v3_1_xauusd_forward_test.py`
- `scripts/sp2l_v3_1_rr4_act40_config.py`
- `scripts/run_sp2l_author_replica_multi_symbol_forward_test.py` (the imported generic runner), plus all imported strategy/trailing/lifecycle helpers.
- Tests that pin behavior.

Do not infer a rule from a parameter name alone. Explicitly classify every rule:
A. source-confirmed;
B. implementation-evidenced but not canonical/source-confirmed;
C. research hypothesis;
D. unresolved.

Never invent P-Gap formula, AB=CD anchors/tolerance, spike/two-leg geometry, fill semantics, execution rules, or intrabar ordering. If source semantics are unclear, retain competing hypotheses and label the case unresolved.

## Baseline configuration to verify against source

The tracked configuration identifies:
- `SP2L_V3_1_XAUUSD_RR4_ACT40_TRAIL40_20261101`
- XAUUSD / M1
- P-Gap parameter 1.0
- Spike multiplier 1.5
- Maximum SL distance 10.0
- TP_R 4.0
- Trailing distance 0.4 price units (4 pips under the config's convention)
- Pending limit research order mode
- SL anchor label `SPIKE_CANDLE_EXTREME_RESEARCH`
- Pending TTL 30 minutes
- All-market-hours session policy
- Reference volume 0.01 lots

These are reference implementation parameters, not automatic canonical strategy rules. Independently inspect exact code semantics.

## Strict execution safety

This is research only. Never run the MT5 live/forward runner, initialize/connect MT5, access credentials, submit orders, deploy, or generate production BUY/SELL decisions. Some source code has execution-related environment defaults; inspect statically and do not execute the runner. Build an isolated research engine using safe pure-data components or a clean independent reconstruction.

Do not modify protected/original branches. Do all development in a separate research workspace and a new branch if needed.

## Backtest reference verification

Search the cloned repository for the most recent completed SP2L profitability backtest, including reports, trade-level CSV/JSON, equity curve, config, dataset manifest, and hashes. Distinguish a completed backtest from a frozen entry population, a partial matrix, a forward-test log, or a preliminary experiment.

Important: the latest local Matrix research workspace may not be committed to this repository:
`F:\Mirzaei\Private\1\sp2l-mt5-market-data\20261228-DUKASCOPY-MATRIX-RUN`

That path is not available on your machine. Do not pretend to have read it. If the final completed report and trade ledger are absent, state precisely what is missing and continue with the independently acquired data. Do not invent prior metrics or force your results to agree with an earlier report.

Compare independently reconstructed results with the reference only when exact source artifacts are available. Explain every discrepancy; never tune the engine to force agreement.

## Research design

Freeze a baseline first. Then change one factor at a time:
- Baseline entry + baseline sizing + baseline exit.
- Baseline entry + alternative money management.
- Baseline entry + alternative exit.
- Alternative entry hypotheses as isolated experiments.
- Only then selected combinations.

Initial simulation capital: USD 1,000.

Compare fixed lot, fixed fractional, volatility-adjusted, drawdown-aware, and other defensible risk methods. Recovery/progression and martingale-like variants must include capital-at-risk, losing-streak, ruin-probability, drawdown, and tail-risk analysis. Do not assume doubling after a loss is safe or profitable.

Test exit hypotheses separately: fixed R targets, break-even, trailing activation/distance, partial exits, time exits, and volatility-aware exits. Do not mix entry, sizing, and exit changes in a single opaque experiment.

## Execution and time rules

- Deterministic results for identical data/config/code.
- No look-ahead or future-candle leakage.
- Realistic spread, commission, slippage, contract size, tick size, and broker constraints.
- If a candle touches both stop and target and tick evidence is absent, mark ambiguity or report conservative bounds; do not choose the favorable order.
- Pending-order TTL is 30 minutes from hypothetical MT5 order placement time, not setup or trigger formation.
- Do not add a setup-to-trigger timeout.
- Use a dynamic per-replay broker-versus-UTC offset only where supported by valid timestamp evidence. Do not assume fixed +2/+3 or invent interpolation/rounding. Insufficient evidence makes time-dependent reconstruction unresolved/invalid for that interval.
- Do not fabricate missing candles or price observations.

## Statistical validation

Report at minimum:
- Trade count, wins/losses, win rate.
- Average win/loss and expectancy in USD and R.
- Gross/net profit, profit factor.
- Maximum drawdown and recovery factor.
- Maximum consecutive losses.
- Holding time.
- Daily/monthly returns and volatility.
- Risk of ruin where assumptions permit.
- Bootstrap confidence intervals.
- Monte Carlo sequence analysis.
- Parameter sensitivity and regime breakdown.
- Chronological development, untouched validation, and fresh holdout.

Report the number of tested configurations and address multiple-testing/selection bias. Do not repeatedly optimize against holdout. A profitable backtest alone is not proof of an edge.

## Required outputs

Create a self-contained `SP2L_INDEPENDENT_RESEARCH/` package containing:
- README and executive summary.
- Source rules audit and unresolved issues.
- Data manifest with source, date range, quality checks, SHA256.
- Baseline reconstruction and reference-backtest audit.
- Reproducible source code, configs, tests.
- Experiment registry and results.
- Per-trade ledger CSV.
- Equity and drawdown curves.
- Statistical validation and robustness reports.
- Prioritized improvement proposals.
- Exact reproduction commands.

For each proposed change state the hypothesis, baseline weakness, measured effect, risk/downside, sample size, OOS result, robustness, implementation complexity, and next required test. Label proposals high-confidence, promising, inconclusive, rejected, or blocked by unresolved source semantics.

## Final questions

Answer whether:
1. A measurable edge is demonstrated.
2. The latest prior backtest is independently verifiable.
3. Entry logic contributes positive expectancy.
4. Current money management is efficient.
5. Exit logic can be improved.
6. Alternative risk methods improve risk-adjusted results.
7. Alternative exits improve results.
8. Any entry hypotheses deserve further research.
9. Results survive realistic costs and execution assumptions.
10. Results survive out-of-sample and fresh holdout testing.
11. The most important unresolved weaknesses remain.
12. Which exact development tasks should be done next.

Use a comparison table with baseline, best money-management variant, best exit variant, and best combined variant. Use N/A/UNRESOLVED rather than estimating missing values.

## Work autonomously, but do not overclaim

Proceed phase by phase. Save evidence at each stage. If a blocker prevents a phase, document it and continue independent work that does not depend on it. The deliverable is an actual reproducible research package, not merely an opinion.

**Evidence before optimization. Reproducibility before profitability claims. Statistical validation before development.**
