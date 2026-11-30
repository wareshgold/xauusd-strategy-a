# SP2L Deal-History Collector — Caller Safety Audit

Date: 2026-11-30
Status: source audit complete; recommendation only; no implementation change
Audited research branch: `research/deal-history-active-pending-20261130`
Audited branch HEAD before this document: `19095dc8ef04f9b81450dd0b8306748c052b5661`

## Scope

This audit evaluates whether the tracked-deal collector can safely change from its current fail-fast exception contract (Option A) to an explicit partial-result contract (Option B). It is limited to repository source and synthetic control-flow implications. It does not establish MT5 API behavior and does not modify the active runner.

## Caller inventory

The repository tree and source references identify one direct runtime caller of `collect_tracked_deals`:

- `scripts/run_sp2l_v3_1_xauusd_forward_test.py::_run_scoped_symbol_lifecycle`

The test module `tests/test_sp2l_tracked_deal_history.py` imports the collector for unit tests; it is not a runtime consumer.

The V3.1 wrapper imports `DealHistoryQueryError` and `collect_tracked_deals` locally inside `_run_scoped_symbol_lifecycle`. It supplies the current tracked order and position sets, the configured symbol, MT5 history functions, and `last_error`.

## Relevant call sequence and data flow

The base runner invokes callbacks in this order on each symbol loop:

1. pending-order expiry;
2. pending-order lifecycle;
3. position lifecycle;
4. symbol/deal lifecycle.

Before the symbol/deal lifecycle runs, the V3.1 pending-lifecycle callback obtains `mt5.orders_get(symbol=symbol)`, filters active limit orders by symbol and this runner's magic number, and adds their ticket IDs to `state["orders"]`.

The symbol/deal lifecycle then copies `state["orders"]` and `state["positions"]` and passes those IDs to the collector. The collector has no active-order snapshot or active-order-ID input, so it currently calls `history_orders_get(ticket=...)` for every tracked order, including a ticket just observed as active in the preceding callback.

This establishes the active-order-to-history-query path. It does not establish why MT5 returned `None` for the observed ticket.

## Caller behavior on a query failure

The caller catches `DealHistoryQueryError`, logs a deduplicated `MT5_DEAL_HISTORY_QUERY_FAILED` event, saves the state, and returns before processing any deals from that collector call.

Consequences:

- The current caller is fail-fast at the collector boundary.
- A failed order or position query defers the entire lifecycle pass, not just the affected ID.
- Tracked order and position IDs remain in state for a later poll; the failure is not converted into an empty history result.
- The caller has no partial-result status or failed-ID collection because the current collector raises on the first failure.

## Why Option B is not currently safe

The caller processes returned deals in deterministic `(time, ticket)` order. It records lifecycle-event observation separately from successful Telegram delivery. The caller also explicitly stops the current delivery loop after a failed Telegram send to preserve chronological OPENED-to-CLOSED delivery and retry behavior.

A partial collector result cannot prove that the returned deals are globally chronological with respect to the omitted/failed IDs. For example, a failed order-history lookup may hide a position whose older entry or close deal predates a deal returned from another successfully queried position. Processing the visible subset could therefore emit a later lifecycle event before an earlier event that becomes available on a subsequent poll.

The current state model has no watermark or reorder buffer that proves all earlier lifecycle events have been observed before delivery. Merely returning successful deals plus failed IDs would expose partial status, but would not make processing that partial subset safe.

Option B could be reconsidered only after a separately designed and tested ordering/replay mechanism guarantees that partial observations cannot overtake unresolved lifecycle events. That mechanism is outside this audit and must not be inferred or added implicitly.

## Recommendation

**Retain Option A (fail-fast) for lifecycle processing. Do not implement partial-result processing in the current caller.**

Separately investigate a narrow active-order deferral input:

- The pending-lifecycle callback already obtains an active-order snapshot and identifies runner-owned active limit-order tickets.
- A future collector API may accept those active IDs explicitly and defer/skip historical resolution for them during that poll.
- The same-poll active snapshot must be passed with an explicit success/availability state. If the snapshot query fails or is unavailable, the collector must not assume the active set is empty.
- Active IDs must remain tracked and be eligible for historical resolution on a later poll after they are no longer in the active snapshot.
- All non-active history query failures must retain the existing fail-closed distinction: `None`, raised exceptions, and missing functions remain failures; `[]` remains a valid empty result.

This is a candidate infrastructure design for synthetic testing only. It is not yet implemented or validated against MT5.

## Required tests before implementation

1. Active pending ID in a successful active snapshot is explicitly deferred and is not sent to `history_orders_get(ticket=...)` in that poll.
2. A later poll with the same ID absent from the active snapshot resolves it through history normally.
3. Active and historical IDs coexist: active IDs are deferred while historical IDs and already tracked positions are still queried and reconciled.
4. An unavailable/failed active snapshot is not treated as an empty active set.
5. A non-active order-history failure remains fail-fast and prevents partial lifecycle delivery.
6. A position-deal query returning `None` remains distinguishable from a valid empty list.
7. Symbol and runner-ownership isolation, uniqueness, and deterministic sorting remain unchanged.

## Boundaries

- No production/default-branch changes, merge, or runtime edits.
- No changes to the active Runner, Observer, MT5 terminal, account, orders, positions, or runtime state.
- No change to canonical SP2L geometry, P-Gap, AB=CD, fill semantics, or execution rules.
- No claim that the active-pending timing hypothesis is confirmed.


## Implementation follow-up — 2026-11-30

The original audit above records the pre-implementation state. Its recommendation has since been implemented on the same research branch, without changing the fail-fast decision:

- Added `scripts/sp2l_active_order_snapshot.py` for poll-scoped availability and one-shot consumption.
- Updated the V3.1 wrapper to reset the snapshot at the start of each pending callback, publish only after a successful non-None `orders_get`, and consume/pass the same-poll IDs to the collector.
- Added helper-contract and structural caller-wiring tests.
- Collector behavior remains fail-fast for unavailable snapshots and all non-active history query failures. No partial-result processing was introduced.

Relevant implementation commits:
- `a4744070b4e970064705c5ff86e5b2d5b56415e9`
- `aef7033d6a37cd8767883270df1269c58f23ed55`
- `8575a4d2083a44967bc2c97953234a2c37c14b36`

The user reports local synchronization succeeded, exact HEAD matched `6b907c94aa27f1e33439ac8e04422df6f1d1b85f`, the targeted pytest command exited 0, and the worktree remained clean. The captured summary did not include pytest's per-file pass count/output, so no exact pass count is asserted here.

This is still research-branch test evidence only. No MT5 integration test, production merge, or runtime deployment is established. The active-pending timing explanation remains unconfirmed.
