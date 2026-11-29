# V3.1 Forward Runner → Capital Factory Input Contract

**Date:** 2026-11-29  
**Status:** RESEARCH INPUT CONTRACT — AWAITING OPERATOR DATA EXPORT  
**Repository:** `wareshgold/xauusd-strategy-a`  
**Runner identity:** `SP2L_V3_1_XAUUSD_RR4_ACT40_TRAIL40_20261101`  
**Scope:** XAUUSD.ecn forward-runner observations and broker-confirmed deal history  
**Authority:** Research-only. This contract does not confirm canonical SP2L geometry or authorize production capital settings.

---

## 1. Objective

Allow the Capital Management Factory to consume the **observed trade sequence produced by the current V3.1 XAUUSD forward runner** and study how alternative risk budgets and sizing modes would have affected the same sequence.

The first study is intentionally narrow:

- Keep the observed entry and exit decisions fixed.
- Convert each fully reconciled closed position into a net realized return in R.
- Replay that chronological R sequence with the existing capital assumptions:
  - initial research capital: USD 1,000;
  - risk fractions: 0.25%, 0.50%, 0.75%, 1.00%;
  - `COMPOUND`: current simulated equity × risk fraction;
  - `FIXED_BASE`: initial simulated capital × risk fraction.
- Compare capital curves, drawdown, losing streaks, exposure and sensitivity without changing the Runner.

This first study does **not** optimize entry geometry, signal filters, TP, SL, trailing or pending-order semantics. Those are a separate replay requiring complete price-path evidence.

## 2. Runner identity and observed configuration

The inspected V3.1 runner/configuration declares:

| Field | Declared value |
|---|---|
| Version | `SP2L_V3_1_XAUUSD_RR4_ACT40_TRAIL40_20261101` |
| Symbol scope | XAUUSD, broker-resolved symbol expected to be `XAUUSD.ecn` |
| Timeframe | M1 |
| Volume | 0.01 fixed lot |
| TP profile | 4R theoretical target |
| Trailing activation | 0.40 price units |
| Trailing distance | 0.40 price units |
| Initial SL anchor label | `SPIKE_CANDLE_EXTREME_RESEARCH` |
| Initial maximum SL distance | 10.0 price units |
| Order mode | `PENDING_LIMIT_RESEARCH` |
| Pending TTL | 30 minutes |
| Trailing observation | Latest completed M1 bar |
| Exit quote side | BUY: Bid; SELL: Ask |
| Portfolio exposure | Current gateway default is one exposure slot, counting pending and open exposure |

These are runner configuration/code observations, not source-confirmed canonical Strategy A rules.

The Factory must verify the exact runner version/config hash from the exported evidence bundle. It must not assume that every historical event was generated under the same configuration merely because the current file has this version string.

## 3. Evidence bundle required from the operator

All files must be copied as read-only evidence. Do not move, truncate, rotate, edit, or delete the Runner's active files.

### 3.1 Runner artifacts

Expected current-runner paths, relative to the active runner root:

1. `artifacts/forward-test/SP2L_V3_1_XAUUSD_RR4_ACT40_FORWARD_EVENTS.jsonl`
2. `runtime/sp2l_v3_1_xauusd_rr4_act40_forward_state.json`
3. `runtime/sp2l_v3_1_xauusd_rr4_act40_trailing_state.json`

The events file is append-only observational evidence. The two JSON state files are snapshots and may contain bounded/deduplicated identifiers; they are not complete historical ledgers and must not replace the events file or broker history.

### 3.2 Broker-confirmed history export

The Runner event file alone is not a complete broker-history export. Supply a read-only export for the exact account, symbol and requested UTC window with:

**Deals (one row per broker deal):**
- deal ticket;
- order ticket;
- position identifier;
- symbol and magic;
- deal time in UTC and millisecond epoch;
- deal entry classification (IN / OUT / INOUT / OUT_BY);
- deal type (BUY / SELL);
- volume and execution price;
- profit, commission, swap and fee as separate fields;
- broker reason code and comment.

**Historical orders (one row per broker order):**
- order ticket and linked position identifier, if supplied;
- symbol, magic, type and final state;
- setup and completion timestamps;
- initial and current volume;
- submitted price, SL and TP;
- comment.

Do not infer broker deal time from an event log timestamp. In the inspected Runner code, `ts_utc` is the time the process wrote/observed the event; it is not the broker deal's `time` or `time_msc`.

### 3.3 Instrument/account specification snapshot

Capture the actual `XAUUSD.ecn` specification and account currency from the same export session:

- tick size;
- tick value (profit and loss values separately if exposed);
- contract size;
- digits and point;
- volume minimum, maximum and step;
- account currency;
- commission convention and any available fee/swap schedule;
- capture timestamp and account/server identity in masked form.

Current contract metadata is not proof of historical contract metadata. Record it as the snapshot available at export time; do not silently project it backward.

### 3.4 Optional price-path evidence

M1 and preferably Bid/Ask Tick history for the same period is required before the Factory can replay alternative exit management (fixed TP, partial close, trailing variants) or determine intrabar event order. Runner events and closed-deal history alone do not contain every quote along each trade's path.

## 4. Event semantics observed in the Runner

The inspected runner emits, among others:

| Event | Meaning in the inspected code | Use / limitation |
|---|---|---|
| `TELEGRAM_DEAL_LIFECYCLE` | First observation of a broker deal, including deal/order/position IDs, entry classification, entry/exit price, profit, commission, swap, net, and some linked theoretical levels. | Join key and enrichment only. Event `ts_utc` is observation time; use broker history for deal time and complete raw fields. |
| `PENDING_ORDER_LIFECYCLE` | Order state observation with setup/done time, volume, price, SL/TP and position link. | Order lifecycle evidence; not a complete substitute for historical orders. |
| `POSITION_LIFECYCLE` | Snapshot of a currently open position, including current SL/TP and profit. | Current-state observation only. Its SL may already be trailed; never treat it as initial SL without corroboration. |
| `TRAIL_UPDATE` | Completed-bar trailing attempt, old/new SL, favorable extreme, quote and broker constraint fields, result/retcode. | Useful for trailing audit; does not provide every intervening tick or prove an exit fill. |
| `MT5_DEAL_HISTORY_QUERY_FAILED` | Runner could not obtain a broker deal-history query. | A data-integrity warning. It must not be interpreted as zero deals or a flat account. |
| `STARTUP_BROKER_RECOVERY` | Recovery count for currently owned broker objects. | Operational reconciliation only; not a complete trade ledger. |

The V3.1 runner intentionally starts a fresh per-process forward session and suppresses pre-start historical deal notifications. A process restart can therefore create separate event-observation epochs. The importer must reconcile all exported broker deals for the requested period independently of those process boundaries.

## 5. Join and reconciliation contract

The Factory ingestion layer must be deterministic and fail closed.

1. Hash every source file before parsing; record byte size, row/line count and UTC coverage.
2. Validate that all broker deals are for the requested symbol and the configured V3.1 magic number. Keep foreign/manual deals outside the dataset.
3. Use broker deal ticket as the unique deal identity; reject conflicting duplicates.
4. Join deals to orders by order ticket and to positions by position identifier. Retain unmatched records in a quarantine output; never silently discard them.
5. Join Runner events by deal/order/position IDs. Keep event observation time separate from broker event time.
6. Reconstruct each position from all its entry and exit deals, including partial exits and multiple entry deals. Preserve every raw deal row.
7. Calculate realized net P&L from the broker's separate profit, commission, swap and fee fields. Do not double count the Runner event's `net` field.
8. Obtain the **initial** SL from the submitted order / matching signal evidence. Do not substitute a later trailed position SL.
9. Calculate initial risk in account currency only when the initial SL, entry volume, and matching instrument tick-value/tick-size basis are present and internally consistent.
10. A position is eligible for closed-trade R analysis only when all entry volume is reconciled to exit volume, its net P&L is complete, and initial risk is calculable. Open, partially open, unmatched, missing-cost or ambiguous records remain separately labelled.
11. Validate that entry/exit timestamps are ordered and that every trade maps to one consistent symbol, magic and position ID.
12. Emit immutable normalized trade rows plus a manifest binding source hashes, parser version, config identity, requested period, reconciliation counts and quarantined records.

### Net R definition for this first study

For an eligible closed position:

`realized_net = Σ(profit + commission + swap + fee)`

`initial_risk_cash = broker_contract_risk(entry_price, initial_SL, total_entry_volume)`

`realized_net_R = realized_net / initial_risk_cash`

The broker-contract risk function must use the actual captured tick size/value and volume convention. If those fields cannot support a defensible calculation, the trade is not assigned an invented R value.

## 6. What the first Factory experiment can and cannot answer

### Can answer, subject to adequate and reconciled sample size

- How the same observed R sequence compounds from USD 1,000 under the four agreed risk fractions.
- COMPOUND versus FIXED_BASE capital paths.
- Drawdown, recovery, volatility, longest losing streak and loss clustering for each risk policy.
- Sensitivity to excluding quarantined/ambiguous trades and to chronological sub-windows.
- Whether a risk level breaches an explicitly approved capital-protection constraint once the user defines that constraint.

### Cannot answer from deal/event records alone

- Whether a different TP, partial close, trailing distance, or SL rule would have performed better.
- Whether a different lot size would have received identical fills/slippage at the broker.
- Whether a new entry filter or geometry improves expectancy.
- Whether the observed forward sample is statistically sufficient to establish a durable edge.
- Whether any configuration is ready for Fresh Holdout or production.

Alternative exits require a complete quote path and a separately frozen replay contract. The existing 89-configuration and 27-partial-close matrix must not be presented as executed on this forward sample unless their required replay inputs and event semantics are actually supplied.

## 7. Initial analysis protocol

The first run is a **forward-sample development analysis**, not Validation or Fresh Holdout.

- User-selected UTC start/end boundaries must be recorded exactly.
- All eligible closed positions in the requested period are processed chronologically.
- Open positions at the end boundary are censored and excluded from closed-trade R statistics.
- Missing/ambiguous trades are reported, not imputed.
- The same ordered trade-R sequence is supplied to every sizing policy.
- Starting capital is the agreed research assumption of USD 1,000, not the actual MT5 account balance.
- Report both per-trade R and portfolio USD outcomes.
- Do not select a winner from raw net profit alone.
- Keep the sample period and all outputs immutable; a later period is a new dataset/run.
- Any later market-history replay, Validation, Robustness/Stability and Fresh Holdout must have separate dataset roles and provenance.

## 8. Explicit non-actions and safety

This contract does not:
- modify or restart the V3.1 Runner;
- connect to MT5 or query account/order state;
- create, modify or cancel orders or positions;
- change lot size, SL, TP, trailing, TTL, clock settings or production flags;
- infer missing broker history from Telegram messages or event observation timestamps;
- authorize any capital-management setting for live use;
- confirm canonical SP2L geometry or strategy edge.

**Current gate: CONTRACT READY FOR DATA INTAKE; NO FORWARD DATASET HAS BEEN INGESTED OR VALIDATED.**

---

## 9. Operator handoff required

Before the importer can be finalized and run, the operator must provide:

1. The exact UTC start and end dates to study (or explicitly authorize the entire available V3.1 forward period).
2. A read-only copy of the Runner events JSONL and both state snapshots.
3. Broker history exports for deals and historical orders for the same UTC window.
4. The instrument/account specification snapshot.

Do not upload account numbers, passwords, API keys, or other credentials. Mask login identifiers while preserving symbol, magic and server labels needed for evidence binding.
