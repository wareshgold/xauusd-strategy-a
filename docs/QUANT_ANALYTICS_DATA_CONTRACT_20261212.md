# SP2L Factory → Quant Analytics Adapter Contract

**Date:** 2026-12-12  
**Status:** DESIGN / RESEARCH ONLY — NOT IMPLEMENTED  
**Repository:** `wareshgold/xauusd-strategy-a`  
**Base commit:** `8b59316a48f53b1c04c009919b7ed47c7a1bf1c3`  
**Branch:** `research/quant-analytics-data-contract-20261212`

## 1. Purpose and scope

Define a deterministic, read-only export boundary from the SP2L Factory to optional analytics/research libraries such as QuantStats and (only if separately license-cleared) VectorBT Community.

This document does not authorize:
- Installing dependencies or importing third-party code.
- Changing Factory, Runner, MT5, canonical strategy rules, execution semantics, or production configuration.
- Reconstructing missing trades, fills, costs, timestamps, R values, or market prices.
- Using a library as an execution simulator or source of truth for broker fills.
- Optimizing unresolved SP2L geometry or changing the canonical strategy.
- Using untouched validation or fresh holdout data for tuning.

Only validated, provenance-complete research outputs may be exported. Analytics adapters are consumers, never authorities.

## 2. Source inspection and concrete finding

The reviewed Factory baseline is commit `8b59316a48f53b1c04c009919b7ed47c7a1bf1c3`.

Inspected source:
- `src/strategy_factory/handoff.py`
- `src/strategy_factory/robustness_factory.py`
- `src/strategy_factory/test_contract.py`
- `src/strategy_factory/datasets.py`
- `src/strategy_factory/metrics.py`
- `src/strategy_factory/research_record.py`
- `tests/test_robustness_factory.py`

### 2.1 Existing strengths

The inspected code already has meaningful provenance controls:
- SHA-256 validation of dataset bytes at the Robustness input boundary.
- Dataset artifact ID checks against the handoff.
- Readiness snapshot fingerprint checks.
- Strategy ID/revision, manifest revision, and execution-semantics checks.
- Immutable ResearchRecord fields including dataset identity, role, revision, dataset fingerprint, content SHA, artifact ID, byte size, and a dataset-binding fingerprint.
- A DatasetRegistry that fingerprints metadata and content, locks registered identities, and rejects role/revision drift within one registry.

### 2.2 Confirmed metadata-binding gap in the inspected path

The current `RobustnessFactory.prepare_and_run` validates the handoff's content SHA and artifact ID against the supplied context, then validates the upstream ResearchRecord and source event. It does **not** compare the incoming `context.spec.dataset` metadata against the dataset identity recorded in the upstream ResearchRecord before registering that spec in the downstream registry.

The existing tests added at the base commit explicitly characterize acceptance of:
- A changed dataset ID, data revision, and time window while reusing the same Stability handoff and same bytes.
- A changed dataset role (including an untouched-validation role) while reusing the same Stability handoff and same bytes.

Those tests assert acceptance as current behavior; their comments explicitly say this is characterization, not approval. This is a provenance identity-binding defect for downstream handoffs, not proof of data corruption or a trading defect.

**Required disposition:** treat this as a blocking contract gap for any cross-stage analytics export or downstream stage handoff. Do not silently relabel a dataset using the same bytes.

### 2.3 Required invariant before adapter qualification

For a downstream consumer, the dataset identity must match the upstream record exactly across all fields available in the source contract:

| Field | Required comparison |
|---|---|
| dataset_id | exact equality |
| dataset_role | exact equality |
| data_revision | exact equality |
| start / end | exact equality |
| source | exact equality |
| dataset_fingerprint | exact equality |
| content SHA-256 | exact equality |
| artifact ID | exact equality |
| byte size | exact equality when recorded |
| execution semantics | exact equality |

The check must be performed against the validated upstream ResearchRecord / handoff binding, not merely by registering the caller-supplied dataset spec in a new registry.

A future fix should first add failing synthetic tests for every field above, then implement the narrowest source-identity check, then run the relevant Factory test suite. That code change is not part of this document.

## 3. Proposed export envelope

The export should be an immutable package with a canonical JSON manifest and separate data files. The exact serialized schema version must be explicit and versioned.

Required manifest sections:

### 3.1 Export identity and provenance

- `schema_version`
- `export_id`
- `created_at_utc`
- `research_only: true`
- `strategy_id`
- `strategy_revision`
- `manifest_revision`
- `manifest_fingerprint` (when available)
- `source_repository`
- `source_commit`
- `source_run_id`
- `source_run_fingerprint`
- `source_record_fingerprint`
- `source_evidence_id`
- `source_evidence_fingerprint`
- `readiness_snapshot_fingerprint`
- `dataset_id`, `dataset_role`, `data_revision`
- `dataset_start_utc`, `dataset_end_utc`
- `dataset_source`
- `dataset_fingerprint`
- `dataset_artifact_id`
- `dataset_content_sha256`
- `dataset_byte_size`
- `execution_semantics` exactly as recorded by the Factory

Missing source values must remain explicitly absent/null/unknown. They must not be inferred from filenames, current configuration, or a third-party library.

### 3.2 Trade-level ledger

A QuantStats-compatible return series cannot be safely reconstructed from aggregate fields such as win rate, net R, profit factor, or maximum drawdown. The export therefore needs a validated, ordered trade/position ledger if the Factory has one.

Candidate fields (include only when present and source-defined):
- stable `trade_id` / `position_id`
- source order/deal identifiers, preserving their original meaning
- deterministic sequence number
- entry and exit timestamps in UTC
- side
- entry and exit prices
- filled quantity / volume
- gross P&L
- commission, swap, fees and other costs as separately identified fields
- net P&L and account currency
- explicit lifecycle status (open, closed, cancelled, rejected, ambiguous) where supported by the source record
- raw exit/result reason
- R multiple only when the risk denominator and calculation are already defined and validated by the source system

Do not derive an R multiple from a guessed initial risk, and do not convert a partial fill or order event into a completed trade without an explicit source contract. Preserve open trades and ambiguous outcomes as such; do not silently drop them from the export.

### 3.3 Market-data file

If a consumer requires market data, export the exact approved source dataset separately, with:
- UTC timestamp and original source timestamp where both exist
- symbol and timeframe
- OHLC values
- Bid/Ask or price basis only when the source explicitly records it
- volume and tick volume with their source meaning preserved
- source revision and data-quality status
- gaps, duplicate timestamps, and rejected rows represented in a separate quality report rather than silently normalized away

Do not transform bar data into tick data or infer Bid/Ask from OHLC.

### 3.4 Return-series file

A return series for QuantStats must be produced only from a validated equity/return construction contract. It requires explicit:
- sampling frequency and timezone
- starting equity / capital basis
- treatment of open positions
- realized versus unrealized P&L policy
- costs and account-currency treatment
- deposits, withdrawals, and other external cash flows
- missing/flat periods
- annualization convention

If these definitions are unavailable, QuantStats export status must be `BLOCKED`; trade-level P&L may still be exported for independent descriptive analysis without claiming portfolio-return compatibility.

## 4. Consumer compatibility matrix

| Data element | QuantStats | VectorBT Community | Gate |
|---|---|---|---|
| Aggregate ResearchMetrics only | Insufficient for a valid return series | Insufficient for meaningful event/portfolio simulation | Descriptive-only; no fabricated series |
| Ordered trade ledger with validated net P&L | Potentially usable after return construction is approved | May support exploratory record analysis with an explicit mapping | Read-only, metric parity required |
| Timestamped equity/return series with cash-flow policy | Primary input | Can be adapted to portfolio analysis | Require explicit sampling and accounting contract |
| OHLC bars | Not a substitute for portfolio returns | Useful for exploratory screening | Preserve source/time/price semantics |
| Tick Bid/Ask data | Not directly required for summary analytics | May support separate exploratory studies | Never treat as proof of fills |
| Broker order/deal events | Not a return series by themselves | Not a substitute for execution truth | Keep separate from completed trade ledger |
| Pending-order/fill assumptions | Not represented by a generic analytics adapter | Do not infer or delegate to Community simulation | Must remain in validated Factory execution harness |

VectorBT Community remains conditional on a separate commercial-license decision. Its output must never be treated as broker-accurate fill evidence.

## 5. Deterministic package and integrity requirements

Proposed package layout:

```text
export/
  manifest.json
  trades.jsonl              # only if validated trade ledger exists
  returns.csv               # only if return construction contract passes
  market_data.csv           # optional, exact source dataset
  data_quality.json
  integrity.sha256
```

Requirements:
1. Canonical JSON serialization: UTF-8, sorted keys, stable separators, explicit schema version.
2. Stable row ordering by source-defined event time and deterministic tie-breaker; do not invent ordering for events whose sequence is unknown.
3. SHA-256 and byte size for every file in the manifest and integrity file.
4. Include row counts and explicit null/unknown counts.
5. Preserve original numeric precision; no display rounding in machine-readable values.
6. No network access, package installation, or live MT5 access during export validation.
7. Re-exporting the same immutable inputs and same exporter revision must produce byte-identical outputs.
8. Export must be read-only and must not write back into Factory, Runner, MT5, Telegram, or canonical configuration.

## 6. Validation gates

### Gate A — Provenance identity

- Upstream ResearchRecord validates.
- Handoff validates.
- Every dataset metadata field matches the upstream record.
- Content SHA, artifact ID, byte size, and binding fingerprints match.
- Dataset role cannot be changed between Development, Untouched Validation, and Fresh Holdout.

### Gate B — Trade-ledger integrity

- Unique stable trade/position identity where source guarantees uniqueness.
- No duplicate rows introduced by export.
- Lifecycle state is preserved.
- Open, partial, rejected, cancelled, and ambiguous states are not misclassified as completed trades.
- Entry/exit timestamp ordering is checked without inventing missing times.
- Monetary values reconcile to the source ledger within a documented precision policy.

### Gate C — Return construction

- Return frequency and annualization are explicit.
- External cash flows and open-trade policy are explicit.
- Independent calculations reproduce core totals and drawdown.
- QuantStats output is compared against independent Factory metrics and synthetic edge cases.
- Any mismatch blocks the report from being marked validated.

### Gate D — Research isolation

- Development data may be used for exploration under the approved search protocol.
- Untouched Validation is used only for the frozen candidate evaluation.
- Fresh Holdout is accessed once after all rules, code, and analysis plans are frozen.
- No analytics package may write candidate settings into canonical/live configuration.
- AI and analytics tools may describe evidence; neither may generate production BUY/SELL decisions.

## 7. Synthetic fixture set required before implementation

1. Exact same dataset identity and bytes: accept.
2. Same bytes, changed dataset ID: reject.
3. Same bytes, changed data revision: reject.
4. Same bytes, changed start or end: reject.
5. Same bytes, changed source: reject.
6. Same bytes, changed role (Development ↔ Untouched Validation ↔ Fresh Holdout): reject.
7. Changed bytes, same metadata: reject.
8. Changed artifact ID or byte size: reject.
9. Missing source field: preserve as unknown or block if required; never infer.
10. Open trade at export boundary: preserve as open; do not fabricate exit.
11. Partial/ambiguous execution: preserve ambiguity; do not force a fill outcome.
12. Duplicate or out-of-order events: report quality defect; do not silently deduplicate/resequence without a source rule.
13. Zero trades / zero return periods: handle without division errors or fabricated observations.
14. Deposits/withdrawals and flat periods: test explicit return-construction policy.
15. Deterministic repeat export: same bytes and hashes.

## 8. Current decision

- **QuantStats:** candidate for read-only analytics only after a validated return-series contract and metric-parity tests.
- **VectorBT Community:** not approved for installation/integration; commercial-license clearance remains a prerequisite. If cleared, restrict to exploratory screening and keep execution/fill truth in the Factory's independent harness.
- **Factory adapter:** design only; no code implemented.
- **Dataset identity gap:** blocking issue discovered in the inspected Robustness handoff path; must be fixed and regression-tested before any downstream adapter qualification.
- **Canonical SP2L rules / Runner / MT5 / production:** unchanged.

## 9. Evidence and limitations

This is a source-level contract review based on the exact base commit stated above and the listed files. It is not a runtime test, full repository audit, broker execution qualification, statistical edge result, security audit, or legal opinion.

No package was installed. No tests were executed in this step. No Runner, MT5 account, production service, canonical configuration, or live Telegram channel was changed.
