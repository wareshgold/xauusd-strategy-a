# MT5 Active-Pending History Probe — Read-only Protocol

Date: 2026-11-30
Status: protocol proposal; not executed

## Purpose

Determine whether the observed `history_orders_get(ticket=...)` failure is reproducibly associated with querying an order while that same order is still present in the terminal's active-order snapshot, and whether the same ticket becomes queryable after it leaves the active set.

This probe tests observed MT5 API behavior only. It does not define SP2L geometry, fill semantics, execution rules, or canonical strategy behavior.

## Safety boundary

- Use the existing OtetGroup MT5 **demo** terminal and the existing Python environment.
- Read-only calls only: `initialize`, `account_info`, `terminal_info`, `symbol_info`, `orders_get`, `history_orders_get`, and `last_error`.
- Never call `order_send`, `orders_send`, `order_check`, `positions_get` with any mutation wrapper, cancel/modify APIs, or any trade/execution function.
- Do not place, cancel, modify, close, or otherwise interact with orders or positions.
- Do not stop, restart, pause, or reconfigure the active Runner, Observer, or MT5 terminal.
- Do not edit the active runner worktree, runtime state, event logs, or configuration.
- Abort if the connected account is not the expected demo server, if the symbol/magic cannot be verified, or if terminal initialization would require changing terminal/account settings.
- Do not print account login, passwords, investor credentials, or other secrets.

## Sampling protocol

1. Attach to the already-running MT5 terminal using the existing Python MT5 package and terminal path. Verify only that the server is `OtetGroup-MT5` and the account is demo; report login only as masked.
2. Read `orders_get(symbol="XAUUSD.ecn")`. Treat `None` as a failed snapshot, not an empty set.
3. From a successful snapshot, select only positive-ticket orders matching symbol `XAUUSD.ecn`, magic `26092301`, and BUY_LIMIT/SELL_LIMIT types.
4. For each selected ticket, call `history_orders_get(ticket=ticket)` once. Immediately capture `last_error()` after the call. Record the result as exactly one of:
   - `RESULT_NONE`
   - `RESULT_EMPTY`
   - `RESULT_ROWS` (record matching row count and whether the requested ticket is present)
   - `QUERY_EXCEPTION`
5. Re-read active orders after the history query to identify whether the ticket remained active during the sample. Do not infer active status from history results.
6. Repeat at a conservative interval (at least 2 seconds), with a small fixed maximum number of samples. No tight polling.
7. If a sampled ticket naturally disappears from the active snapshot during normal broker operation, make one further read-only `history_orders_get(ticket=...)` query and record the result. Do not cause or accelerate the transition.
8. If no qualifying active pending order exists, report `NO_QUALIFYING_ACTIVE_ORDER` and stop. Do not wait by changing orders or creating a test order.

## Required evidence

For every sample, record:
- local timestamp with timezone and UTC timestamp;
- masked account/server/demo verification;
- symbol, magic, order ticket, order type;
- whether the pre-query active snapshot succeeded;
- whether the ticket was present before and after the history query;
- history result classification and row count;
- `last_error()` captured immediately after the history call;
- Python package version and terminal build if available.

Do not store account credentials or full account login in the report. Preserve the raw output as a new research artifact with a SHA-256 manifest; never overwrite prior evidence.

## Interpretation rules

- A `None` result while the ticket is confirmed active is evidence of an observed association, not proof of a universal MT5 rule or sole root cause.
- An empty sequence while active is distinct from `None`; preserve that distinction.
- A successful history result while active weakens the hypothesis that active status alone explains the earlier failure.
- A later successful result after the ticket leaves the active set is consistent with a lifecycle/timing explanation, but other terminal/broker conditions remain possible.
- A failed or unavailable active snapshot makes the sample inconclusive.
- One order or one short run is not sufficient to generalize API semantics.

## Gate after probe

Review raw observations and environment metadata first. If results are inconclusive, design a second controlled read-only sample; do not change the collector based on an ambiguous observation. Any further code change remains on this research branch and requires synthetic regression plus local tests. No merge, deployment, or active-runner modification is authorized by this protocol.


## Prepared bounded probe utility

Implementation is available at `scripts/sp2l_mt5_read_only_active_pending_probe.py`. It:
- refuses to proceed unless a `terminal64.exe` process is already present;
- attaches without supplying a terminal path (it does not request launching a terminal), then verifies the exact configured terminal directory, `OtetGroup-MT5`, and demo trade mode;
- requires exactly one active BUY_LIMIT matching `XAUUSD.ecn` + magic `26092301`;
- takes at most three samples, three seconds apart, preserving `None`, empty, and row-return semantics and capturing `last_error()` immediately after each history call;
- checks active status before and after each history query; if the ticket naturally disappears between those checks, it makes one additional history query after the disappearance;
- writes a uniquely named JSON evidence file and SHA-256 sidecar under `research/collector_active_pending/probe_runs/` using exclusive file creation to avoid overwriting evidence.

The utility contains no order placement, cancellation, modification, or close calls. It is not to be run unless the local worktree is clean and synchronized to the reviewed commit. Its output is research evidence and must be reviewed before any further code decision.

Added synthetic tests at `tests/test_sp2l_mt5_read_only_active_pending_probe.py`. These tests use a fake MT5 interface and do not connect to a terminal. Local execution is pending.
