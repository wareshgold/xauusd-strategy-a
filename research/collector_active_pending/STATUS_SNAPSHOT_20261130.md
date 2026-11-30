# SP2L Deal-History Collector — Research Snapshot
Date: 2026-11-30
Status: investigation in progress; research-only

## Scope and safety boundary

- Repository: `wareshgold/xauusd-strategy-a`
- Snapshot base commit: `11c080df1c935285ee96b8ecd688e073f61a8746`
- Research branch: `research/deal-history-active-pending-20261130`
- Local research worktree: `F:\\Mirzaei\\Private\\1\\_sp2l_deal_history_active_pending_research_20261130`
- Local research worktree was clean at the time of the source audit.
- Active V3.1 Runner, Observer, live/demo configuration, canonical strategy rules, and evidence files were not modified.
- No merge or production change is authorized by this snapshot.

## Current finding

The V3.1 callback sequence is:

1. `enforce_pending_order_expiry`
2. `monitor_pending_order_lifecycle`
3. `monitor_position_lifecycle`
4. `monitor_symbol_lifecycle`

The pending-lifecycle callback obtains an active MT5 order snapshot and adds owned active limit-order tickets to `state["orders"]`. The symbol-lifecycle callback then passes those tracked order IDs to `collect_tracked_deals`. The collector currently calls `history_orders_get(ticket=order_id)` for every tracked order ID, without receiving an active-orders snapshot or active-order ID set.

This confirms that a still-active pending order can reach the history-order lookup in the same runner loop. It does **not** establish why MT5 returned `None` for the observed query.

## Observed MT5 incident

On 2026-11-30, order `66964509` was successfully placed and observed as an active pending order. The collector then logged:

- Query: `history_orders_get(ticket=66964509)`
- Result: MT5 returned `None`
- MT5 last_error: `(-2, 'Terminal: Invalid params')`

A later read-only probe successfully retrieved that same order from history. The sequence is consistent with a possible active-vs-history timing/availability issue, but this remains a hypothesis. No conclusion is made about MT5 API semantics for active pending orders returning `None` versus `[]`.

## Collector behavior and reliability limitation

Current collector behavior:

- Normalizes tracked order and position IDs.
- Resolves each tracked order through `history_orders_get(ticket=...)`.
- Adds linked positive `position_id` values.
- Queries `history_deals_get(position=...)`.
- Filters by symbol and linked order/position, then returns sorted unique deals.
- Treats `None`, missing query functions, and raised exceptions as `DealHistoryQueryError`; a valid empty list remains valid.

The V3.1 caller catches `DealHistoryQueryError`, logs `MT5_DEAL_HISTORY_QUERY_FAILED`, saves state, and returns from that lifecycle pass. Consequently, one failing tracked order can defer reconciliation for all tracked IDs in that collector call. This fail-fast behavior is confirmed by source inspection and is distinct from the unresolved MT5 root cause.

## Research work already completed

- Audited `scripts/sp2l_tracked_deal_history.py`.
- Audited the V3.1 pending-lifecycle and symbol-lifecycle wrappers.
- Verified callback assignment and base-runner callback order.
- Reviewed existing tests:
  - `tests/test_sp2l_tracked_deal_history.py`
  - `tests/test_sp2l_history_query_failure_log.py`
  - `tests/test_sp2l_lifecycle_query_diagnostics.py`
- Verified the local research worktree is clean at base commit `11c080df1c935285ee96b8ecd688e073f61a8746`.

## Test status

Two tests-only characterization fixtures were added to `tests/test_sp2l_tracked_deal_history.py`:

- An active pending ticket currently enters `history_orders_get(ticket=...)`; a `None` result is surfaced as `DealHistoryQueryError`.
- A failure on the first tracked order currently aborts processing of later order IDs and tracked positions (fail-fast; no silent partial result).

These tests characterize existing behavior; they do not prescribe the final fix and do not claim the active-pending hypothesis is proven.

Baseline pytest was executed locally in an isolated research-only virtual environment at:

`C:\\Users\\Gilan Gloves\\AppData\\Local\\SP2L\\deal-history-pytest-venv`

Exact tested revision: `712d28d5a7fe9212e012f1c5b849395308422a1f`

Command: `python -m pytest -q tests/test_sp2l_tracked_deal_history.py`

Result: **7 passed in 0.06s**; process exit code `0`.

The worktree was clean after the test run. This is a passing baseline for this one test file only; it is not a full repository test-suite result, an MT5 integration test, or evidence that the suspected root cause is proven.

## Next research steps

1. Define and review synthetic fixture/API expectations before changing collector production code.
2. Cover at minimum:
   - active pending order not yet available in history;
   - pending-to-filled transition with history resolution;
   - active and historical orders coexisting, ensuring completed lifecycles are not unnecessarily blocked;
   - explicit and observable handling when one ticket query fails.
4. Implement tests first in the isolated research worktree.
5. Review test semantics and results before any implementation change.

## Open questions — intentionally unresolved

- Does the MT5 Python API return `None` or an empty sequence for `history_orders_get(ticket=...)` while the order remains active?
- Is the observed `(-2, 'Terminal: Invalid params')` caused by querying an active pending ticket, transient terminal state, or another condition?
- Should the collector receive active-order IDs/snapshot and skip/defer history resolution for those IDs?
- Should per-ticket failures be isolated while preserving explicit fail-closed diagnostics for the failed ticket?

No canonical SP2L geometry, P-Gap formula, AB=CD anchors/tolerance, fill semantics, or execution rules are defined or changed by this investigation.


## Caller-safety audit update — 2026-11-30

Caller audit report: `research/collector_active_pending/CALLER_AUDIT_20261130.md`

- One direct runtime caller was identified: `scripts/run_sp2l_v3_1_xauusd_forward_test.py::_run_scoped_symbol_lifecycle`.
- The caller catches the collector's first `DealHistoryQueryError`, logs it, saves state, and defers the complete lifecycle pass.
- The caller delivers returned deals in sorted order and deliberately breaks after a Telegram delivery failure to preserve OPENED-to-CLOSED delivery ordering.
- A partial result could omit an earlier lifecycle event from a failed position while allowing a later event from a successful position to be delivered. The current caller has no watermark/reorder buffer to make partial-subset delivery safe.

**Recommendation after caller audit: retain Option A (fail-fast); do not implement Option B partial-result processing in the current caller.**

A separate candidate for synthetic testing is explicit same-poll active-order snapshot input to the collector. Successfully observed active pending IDs would be deferred from historical-order lookup for that poll and remain tracked for a later poll. An unavailable/failed active snapshot must not be interpreted as an empty active set. This is not implemented and is not a claim about MT5 API return semantics.

No source implementation, active Runner, Observer, MT5 state, trading configuration, canonical SP2L rule, or production branch was changed. The prior 7-test baseline remains the only executed test evidence; documentation updates do not constitute a new test run.

## Updated next gate

1. Review the caller-audit recommendation and the explicit active-snapshot candidate.
2. Add/adjust deterministic synthetic tests for active deferral, later history resolution, mixed active/historical IDs, unavailable active snapshot, and retained fail-fast behavior.
3. Run the isolated relevant test file and record exact output/exit code.
4. Only after the fixture behavior is reviewed, consider a research-branch implementation change. No merge or runtime deployment is implied.


## Test-first fixture update — 2026-11-30

- Added active-snapshot candidate tests in `tests/test_sp2l_tracked_deal_history.py`.
- Test commit: `924c263c3d614bdb39532acf4a1202384f3c9dc4`.
- Updated fixture contract with explicit API candidate semantics:
  - empty set = successful snapshot with no active owned tickets;
  - non-empty set = successful snapshot with those active tickets deferred;
  - `None` = unavailable snapshot and must fail closed before history queries.
- Contract documentation commit: `3e0cbc2f99e6db66b8382f0ff516f7cc6fc3018a`.

The tests are intentionally test-first and are expected to fail against the unchanged collector because it does not yet accept `active_order_ids`. No implementation code or V3.1 caller has been changed. A local test run is now needed to verify collection/syntax and capture the expected pre-implementation failure; after that, the fixture/API can be reviewed before a separate research-only implementation commit.


## Collector implementation checkpoint — 2026-11-30

Research-only implementation commit: `417bc1bf5b953958b7f2b4c530429833f3d791f0`

Changed file: `scripts/sp2l_tracked_deal_history.py`

- Added required `active_order_ids` input.
- `None` raises `DealHistoryQueryError(query="active_orders_snapshot", target=0, ...)` before any history query.
- Positive tracked IDs present in a successfully supplied active snapshot are skipped for historical-order lookup during that poll.
- Those IDs remain in the caller's tracked state and are eligible for lookup on a later poll when absent from the next successful snapshot.
- Other historical order and position-deal query failure semantics remain fail-fast; no partial-result behavior was added.

The implementation was verified by fetching the committed source from GitHub. The V3.1 wrapper has **not** been updated and currently does not supply `active_order_ids`; this research commit is therefore not a deployable/runtime-ready change. Before considering a caller update, inspect the exact active snapshot acquisition and failure path, verify symbol+magic ownership filtering, then run the isolated 10-test file locally. No MT5 integration result is available yet. No active Runner, Observer, account, MT5 state, canonical strategy rule, or production branch was changed.


## Local synthetic test result — 2026-11-30

Exact tested HEAD: `fa156562cbaaf485c7a9da41d74c7c3539d58569`

Command: `python -m pytest -q tests/test_sp2l_tracked_deal_history.py`

Result: **10 passed in 0.07s**; process exit code: `0`.

The local research worktree reported no changes (`git status --short` was empty). This validates the current collector implementation against the 10 deterministic synthetic tests in that file only. It is not a full test-suite result and does not validate MT5 integration or confirm the suspected MT5 root cause.

## Caller propagation safety finding — 2026-11-30

A further source review of `_run_scoped_pending_lifecycle` and `_run_scoped_symbol_lifecycle` found an important integration condition:

- The pending-lifecycle callback calls `mt5.orders_get(symbol=symbol)`.
- On exception or `None`, it logs the query failure and returns.
- The base callback sequence still proceeds to the symbol-lifecycle callback.
- Therefore, the caller must explicitly propagate snapshot availability to the collector. It is unsafe to default to an empty active-ID set when the pending callback failed or returned early.
- On a successful snapshot, only positive ticket IDs matching the configured symbol, this runner's magic, and BUY_LIMIT/SELL_LIMIT types should be supplied as active IDs.
- The availability marker must be refreshed for every poll so a previous successful snapshot cannot leak into a later failed poll.

This integration is not yet implemented. Before connecting the wrapper, add deterministic caller-level tests for success, exception, `None`, and stale-snapshot prevention. Keep collector fail-fast behavior and do not alter the active Runner or production branch.


## Caller snapshot propagation — test-first checkpoint (2026-11-30)

The base runner source confirms that the callback sequence is executed for each configured symbol in this order:

1. `enforce_pending_order_expiry`
2. `monitor_pending_order_lifecycle`
3. `monitor_position_lifecycle`
4. `monitor_symbol_lifecycle`

The V3.1 pending-lifecycle callback can return early on an exception or `None` from `orders_get`; the symbol-lifecycle callback still runs afterward. The propagation contract therefore requires:

- Reset snapshot availability to unavailable at the start of every pending-lifecycle callback/poll.
- Publish a set only after a successful `orders_get` result; an empty successful result must remain distinguishable from failure.
- Filter published IDs to positive tickets matching the configured symbol, runner magic, and BUY_LIMIT/SELL_LIMIT types.
- Consume the result once in symbol lifecycle; the next poll must not inherit it.
- Pass unavailable as `None` to the collector, preserving its fail-closed behavior.
- Keep collector query failures fail-fast; no partial-result delivery.

Test-first commit: `99c053b51bb87f6117b77a126d7e7a2d5c806859`

Added `tests/test_sp2l_active_order_snapshot.py`, specifying the poll-scoped snapshot contract without importing the runner or initializing MT5. It covers successful filtering, successful-empty versus unavailable, exception path, one-shot consumption, and stale-snapshot reset. The tests reference the not-yet-created helper module and are intentionally expected to fail at collection until the helper is implemented. No caller or collector code was changed in this checkpoint.

Next: implement the small poll-scoped snapshot helper in the research branch, then add caller-wiring tests around the wrapper's reset/publish/consume sequence before connecting it to the V3.1 callback. No MT5 runtime validation or production deployment is implied.


## Poll-scoped caller propagation implementation — research branch only (2026-11-30)

Implemented the explicit same-poll handoff in three parts:

- `scripts/sp2l_active_order_snapshot.py` adds a small MT5-independent holder:
  - `begin_poll()` clears prior data and sets availability to unavailable;
  - `publish(...)` filters positive tickets by symbol, magic, and BUY_LIMIT/SELL_LIMIT; `None` remains unavailable while an empty iterable becomes an available empty set;
  - `consume()` returns a copy once and resets to unavailable.
- `scripts/run_sp2l_v3_1_xauusd_forward_test.py` now resets the holder at the start of every pending-lifecycle callback, publishes only after a non-None successful active-orders query, consumes before the symbol-lifecycle early return, and passes the consumed value as `active_order_ids` to the collector.
- Added structural caller-wiring tests in `tests/test_sp2l_active_order_snapshot_caller.py`. The tests parse the runner source instead of importing it, so they do not initialize MT5 or execute the runner.

Commits:
- Snapshot helper: `a4744070b4e970064705c5ff86e5b2d5b56415e9`
- V3.1 caller wiring: `aef7033d6a37cd8767883270df1269c58f23ed55`
- Caller structural tests: `8575a4d2083a44967bc2c97953234a2c37c14b36`

The helper contract tests and structural caller tests have **not yet been executed locally**. No test pass is claimed. Next gate is a local isolated run of:
`python -m pytest -q tests/test_sp2l_active_order_snapshot.py tests/test_sp2l_active_order_snapshot_caller.py tests/test_sp2l_tracked_deal_history.py`

Expected coverage: success/filtering, successful-empty versus unavailable, exception path, None path, one-shot consumption, stale-poll reset, actual V3.1 callback reset/publish/consume wiring, collector receives the consumed same-poll IDs. The collector remains fail-fast. No MT5 integration test, root-cause confirmation, production deployment, or live-runner modification is implied.


## Expanded local regression checkpoint — 2026-11-30

User-reported local result for the expanded targeted regression command:

- `TEST_EXIT=0`
- `FINAL_HEAD=10db6530511afda6cea9832829eebabebc73657e`
- `DIRTY_COUNT=0`

The command covered:
- `tests/test_sp2l_active_order_snapshot.py`
- `tests/test_sp2l_active_order_snapshot_caller.py`
- `tests/test_sp2l_tracked_deal_history.py`
- `tests/test_sp2l_history_query_failure_log.py`
- `tests/test_sp2l_lifecycle_query_diagnostics.py`

The user-provided summary did not include pytest's per-file output or exact test count; therefore this checkpoint records exit code and clean-tree state only, not a numerical pass count. This remains local automated regression evidence. It does not establish MT5 integration behavior, confirm the active-order/history timing hypothesis, or authorize deployment.


## Combined synthetic handoff regression added — 2026-11-30

Added `tests/test_sp2l_active_pending_snapshot_collector_flow.py` (commit `f8766a0ca158cb3096af74922719c017c1f9000d`). Unlike the separate helper and collector unit tests, this test exercises their concrete handoff together across consecutive polls:

1. A successful snapshot contains the tracked active order; the consumed ID is passed to the collector and history lookup is skipped.
2. On the next poll, a successful empty snapshot is consumed; the same still-tracked order becomes eligible for history resolution and its linked position deals are returned.
3. Both a failed-query exception path (no publish after `begin_poll`) and an explicit `None` snapshot fail closed before either history function is called.

This is deterministic synthetic coverage only. It does not import the V3.1 runner, initialize MT5, prove broker API semantics, or establish production readiness. Local execution is pending.


## Combined synthetic regression result and MT5 probe gate — 2026-11-30

The combined snapshot-to-collector test was executed locally by the user at exact HEAD `df82a9e08c98e9b7a2696c46c3b13f8d065a2a02`:

- `TEST_EXIT=0`
- `FINAL_HEAD=df82a9e08c98e9b7a2696c46c3b13f8d065a2a02`
- `DIRTY_COUNT=0`

The command included:
- `tests/test_sp2l_active_pending_snapshot_collector_flow.py`
- `tests/test_sp2l_active_order_snapshot.py`
- `tests/test_sp2l_active_order_snapshot_caller.py`
- `tests/test_sp2l_tracked_deal_history.py`
- `tests/test_sp2l_history_query_failure_log.py`
- `tests/test_sp2l_lifecycle_query_diagnostics.py`

The user supplied exit code and clean-tree summary, not pytest stdout; no exact pass count is asserted.

### Post-test source audit

Reviewed the committed V3.1 caller and synthetic handoff:
- Pending callback calls `begin_poll()` before `orders_get`; exception and `None` return without publishing.
- A successful result is converted to a list, filtered/published by symbol, magic, and limit-order type.
- Symbol callback consumes the snapshot before its no-tracked-IDs early return and passes the consumed value to the collector.
- Collector rejects unavailable snapshot state before history queries; active tracked IDs are skipped for that poll, while other tracked orders and positions retain fail-fast history behavior.

Important test boundary: the combined test exercises the concrete snapshot helper and collector over two synthetic polls; the caller-wiring tests are structural source tests. They do not execute the V3.1 callback against a live MT5 terminal. This must not be described as MT5 integration validation.

### Next gate

Added `research/collector_active_pending/MT5_READ_ONLY_PROBE_PROTOCOL_20261130.md` (commit `0d93eaaf7bc85d9c385a9b09c777c3d3e1c45628`). It specifies a bounded, read-only observation of active XAUUSD.ecn limit orders owned by magic 26092301 and their `history_orders_get(ticket=...)` results, including immediate `last_error()` capture and post-query active-state confirmation.

The protocol prohibits order placement, cancellation, modification, closing, runner/observer restart, and runtime/config edits. It is a proposal only; it has not been executed. If no qualifying active demo order exists, the probe must stop without creating one.

No MT5 root cause is confirmed. No merge, deployment, production decision, or change to the active Runner is authorized.


## Read-only MT5 probe utility prepared — 2026-11-30

The user confirmed that one active BUY_LIMIT exists now and has not yet been touched by price. This is a suitable naturally occurring observation candidate; no order will be created or manipulated.

Added:
- `scripts/sp2l_mt5_read_only_active_pending_probe.py`
- `tests/test_sp2l_mt5_read_only_active_pending_probe.py`

The utility is bounded to three samples, three seconds apart; verifies an already-running terminal, exact terminal path, OtetGroup-MT5 server and demo mode; selects exactly one active BUY_LIMIT matching XAUUSD.ecn + magic 26092301; distinguishes None/empty/rows; captures last_error immediately; checks active status before/after; and performs one further history query if the ticket naturally disappears between those checks. It writes a unique JSON artifact plus SHA-256 sidecar without overwriting existing evidence.

Static review found no order-send, cancel, modify, or close API calls in the utility or its tests. The utility has not yet been run against MT5. The synthetic tests use a fake API only and remain pending local execution.

Latest docs commit before this status update: `f2f8c45ed3bced4c1e2813973c061dbe347edbdc`.
No active runner, observer, terminal configuration, order, or position was modified.


## Read-only probe utility synthetic regression result — 2026-11-30

User executed the new probe tests together with the prior targeted regression suite:

- `TEST_EXIT=0`
- `FINAL_HEAD=4688726aa65dfe9c1d531291bb9cc8170e74444b`
- `DIRTY_COUNT=0`

The user supplied the exit code and clean-tree summary, not the detailed pytest output; no exact test count is asserted. The probe tests use a fake MT5 interface and validate bounded sampling, read-only API call surface, result classification, natural active-order disappearance handling, and refusal to query when no unique qualifying BUY_LIMIT exists.

This is synthetic test evidence only. The live MT5 probe remains unexecuted. No runner, terminal, order, or position was modified.


## Additional terminal-attachment safety hardening — 2026-11-30

Before any live execution, the probe was hardened to inspect running Windows processes and require the exact expected executable path `C:\\Program Files\\Otet Group MT5 Terminal\\terminal64.exe` to already be running. It then calls `mt5.initialize(path=expected_exe)` rather than relying on the terminal default. If that exact executable is not already running, the probe aborts without attempting initialization. The synthetic test fixture was updated to model this exact-path check.

Commits:
- Probe safety hardening: `586d2af3a2900af55cec66f9c675968ad5e3b0e7`
- Updated synthetic test: `be0f5a7ab9c571d7dc12ccfbafb9afc656332fc7`

The previously reported probe-test pass applies to the earlier revision, not this hardened revision. Re-run local regression is required before live read-only use.


## Regression failure and test-double correction — 2026-11-30

The first regression run against the exact-terminal-path hardening reported `6 failed, 28 passed`. All six failures shared one cause: the synthetic `FakeMT5.initialize()` test double did not accept the newly explicit `path` keyword. This was a test-interface mismatch, not evidence of an MT5 runtime failure. The probe correctly reached the explicit-path initialization call after the mocked exact-process-path check.

Updated the fake to accept `path` and assert that it equals `EXPECTED_TERMINAL_DIR\\terminal64.exe`:
- Test correction commit: `c61046efdd1d7100ba4fdde39131b0d78044c7ee`

The corrected regression suite has not yet been rerun. Live probe remains blocked until it passes.
