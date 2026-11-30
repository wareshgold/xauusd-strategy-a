# Collector Active-Pending Research — Synthetic Fixture Contract

Date: 2026-11-30
Status: proposed test contract; review required
Scope: research-only characterization and candidate behavior tests

## Purpose

Define deterministic, MT5-independent fixtures for the tracked deal-history collector before any implementation change. These tests must separate confirmed collector behavior from unresolved MT5 API behavior.

This document does not define canonical SP2L rules, broker execution semantics, or a production fix.

## Invariants that must remain true

1. A valid empty history result (`[]`) is not a query failure.
2. A missing query function, raised query exception, or `None` result must remain explicitly observable; none may be silently converted to an empty result.
3. Only runner-owned, positive order/position identifiers may be reconciled.
4. Results remain restricted to the configured symbol and linked order/position identifiers.
5. Returned deals remain unique and deterministically sorted.
6. No partial result may be represented as a complete successful reconciliation when a required query failed.
7. Active-order handling must not be inferred from a fabricated MT5 return value. The fixture should represent active-order membership as an explicit input/snapshot only if the proposed API supports it.

## Required synthetic scenarios

### F01 — Active pending order, absent from history

Given an active pending order ticket explicitly present in an active-order snapshot, and no corresponding historical order record:

- The test must establish whether the candidate API can identify the ticket as active without querying it as historical.
- The active ticket must not create a false completed-position/deal lifecycle.
- The test must not assume whether the real MT5 history API returns `None` or `[]`; the fixture is testing collector control flow, not MT5 behavior.

### F02 — Pending order transitions to historical/filled

Given a ticket that is no longer active and is available through the history-order query with a positive linked position identifier:

- The collector resolves the order to that position.
- It queries position deals.
- Only matching-symbol, correctly linked deals are returned.
- Duplicate deals are removed and ordering is deterministic.

### F03 — Active and historical orders coexist

Given a mixed snapshot containing active pending tickets and separately resolvable historical tickets:

- Active tickets do not prevent historical tickets from being reconciled.
- Historical ticket results are retained.
- Active tickets remain explicitly pending/deferred rather than being mislabeled as failures or completed lifecycles.

### F04 — One historical ticket query fails

Given multiple historical ticket IDs and one query failure:

- The failure is visible with its ticket ID and query type.
- The test must explicitly assert the chosen failure-isolation contract.
- If isolation is selected, successful tickets may be reconciled only if the API clearly marks the overall result as partial and exposes failed IDs; no silent partial-success result is allowed.
- If fail-fast is retained, later IDs may be deferred, but the deferral must be explicit and deterministic.

### F05 — Position-deal query fails

Given a successfully resolved order/position but a failed position-deal query:

- The failure remains distinguishable from a valid empty deal list.
- The affected position ID is reported.
- No false successful empty lifecycle is returned.

### F06 — Symbol and ownership isolation

Given mixed-symbol orders/deals and unrelated identifiers:

- Foreign-symbol records are excluded.
- Unlinked deals are excluded.
- Only explicitly supplied tracked IDs contribute to the result.

## Candidate result contract to evaluate

Before implementation, compare these options in tests and document the choice:

- **Option A — fail-fast:** raise on the first failed historical query; all remaining IDs are deferred.
- **Option B — explicit partial result:** return successful records together with structured failed/deferred identifiers and an explicit partial status; callers must not mistake it for complete reconciliation.

Do not implement Option B unless all callers can safely consume and persist partial status without losing failed identifiers. Do not weaken the existing distinction between `None`, exceptions, missing functions, and valid empty results.

## Evidence required before a fix is considered

- Deterministic unit tests for the scenarios above.
- Full relevant test-file output and exit code from the isolated research environment.
- Source review of every caller affected by any collector API change.
- A separate read-only MT5 observation, if needed, to establish actual active/history API behavior. Record exact query, ticket state, returned value category (`None`, empty, populated, exception), terminal last_error, and timestamp. Do not infer API semantics from synthetic fixtures.
- A research snapshot update with commit SHA and test result.

## Explicit non-goals

- No changes to the active Runner, Observer, MT5 terminal, account, orders, positions, or runtime state.
- No live/demo execution changes.
- No changes to canonical SP2L geometry, P-Gap, AB=CD, fill semantics, or execution rules.
- No merge to the production/default branch.
- No claim that the active-pending timing hypothesis is confirmed.


## Caller-audit outcome — 2026-11-30

The V3.1 wrapper contains one direct runtime caller of this collector. It processes deals in `(time, ticket)` order and deliberately stops after a Telegram delivery failure to preserve OPENED-to-CLOSED delivery ordering. A partial result cannot establish that an unresolved position does not contain an earlier lifecycle event. The current caller has no watermark or reorder buffer to make partial-subset delivery safe.

**Current recommendation: retain Option A (fail-fast) for lifecycle processing. Do not adopt Option B partial-result processing in the current caller.** See `CALLER_AUDIT_20261130.md` for the source-level call graph and reasoning.

The next synthetic API candidate is to pass an explicit, successfully obtained active-order snapshot/ID set to the collector. IDs confirmed active in that same poll would be deferred from historical-order lookup; they remain tracked for resolution on a later poll. A failed or unavailable active snapshot must never be treated as an empty active set. This is a candidate for tests only, not an implementation decision or confirmed MT5 API semantic.

Required added coverage: active ID deferred; later transition to history; mixed active/historical IDs; unavailable active snapshot; non-active query failure remains fail-fast; position-deal `None` remains a failure. No runtime or strategy behavior is changed by this contract update.


## Test-first API candidate — 2026-11-30

The research test commit `924c263c3d614bdb39532acf4a1202384f3c9dc4` specifies the following candidate collector input:

- `active_order_ids=set()`: a successfully obtained active-order snapshot containing no runner-owned active order IDs.
- `active_order_ids={...}`: a successfully obtained snapshot; those IDs are explicitly deferred from historical-order lookup for this poll.
- `active_order_ids=None`: active-order snapshot unavailable; fail closed before any history query. It must not be interpreted as an empty set.

The candidate tests require:
1. Active pending ID is deferred without either order-history or deal-history lookup.
2. The same ID resolves on a later poll when absent from a successful active snapshot.
3. Active IDs do not block historical IDs or already tracked positions in the same poll.
4. An unavailable active snapshot fails closed before history lookup.
5. A non-active order-history failure remains fail-fast.
6. Existing empty-result, `None`, exception, missing-function, filtering, uniqueness, and sorting behavior remains intact.

These are deliberately test-first specifications. At this commit the collector has not been changed to accept `active_order_ids`; therefore the new tests are expected to fail until an implementation is separately reviewed. The V3.1 caller has not yet been changed to pass the active snapshot. No MT5 behavior is simulated as fact, and no runtime behavior has been changed.
