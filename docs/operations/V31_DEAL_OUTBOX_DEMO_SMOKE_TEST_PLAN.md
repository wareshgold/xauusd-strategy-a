# V3.1 Deal Notification Outbox — Demo Smoke-Test Plan

## Status

Historical transport smoke test: the isolated Telegram/outbox check was executed
on the earlier review revision `9ea6e587`; the operator confirmed the labeled
test message in the configured destination. A read-only Demo preflight was also
completed separately. Those results do not validate subsequent source revisions
or the hardening changes in this branch. This document remains a test plan and
does not authorize or perform a new runner launch, Telegram send, or MT5 order
operation.

## Objective

Verify the durable deal-notification outbox against the configured Demo
environment while keeping strategy execution disabled. The smoke test is
limited to the notification transport and local outbox persistence. It is not
a strategy-performance test and does not validate canonical SP2L geometry.

## Hard safety boundaries

- Use the dedicated V3.1 review worktree and its pinned revision. Do not copy
  code into the active runner or modify production/runtime configuration.
- Do not start the full forward runner for this test.
- Do not call `order_send`, place/cancel/modify an order, close a position, or
  create a test trade.
- Before importing the gateway in any smoke-test process, explicitly set both
  `LIVE_TRADING_ENABLE=false` and `ALLOW_REAL_EXECUTION=false`. The V3.1
  launcher uses `setdefault(..., "true")`; therefore relying on defaults is
  unsafe, and both variables must be explicitly overridden in the process
  environment.
- MT5 access, if used, is read-only: initialize, inspect account identity and
  trade mode, inspect symbol metadata, query orders/positions, then shut down.
- Never print or copy credentials, bot tokens, account login, or private chat
  identifiers into logs or test artifacts.
- Use an isolated temporary directory for the outbox, event journal, and
  transient state. Do not point the smoke test at the active runner's runtime
  directory or existing outbox.
- No test message may be sent until the operator confirms the destination and
  explicitly authorizes one clearly labeled test notification.
- Stop immediately on an unexpected account mode, account/server mismatch,
  existing exposure not explicitly accounted for, missing symbol metadata,
  unreadable state, unexpected network behavior, or any attempt to enter the
  order-execution path.

## Test sequence

### 1. Immutable preflight

Record, without secrets:
- repository and branch;
- exact commit SHA actually under test (record the full SHA; do not assume the historical `9ea6e587` revision is current);
- Python interpreter path and version;
- hashes of the outbox module and V3.1 runner source;
- confirmation that the review worktree is clean.

Do not proceed if the tested source revision differs from the recorded revision. After any source change, rerun the focused unit and mocked integration suites; the historical Telegram smoke-test result must not be carried forward as evidence for changed code.

### 2. Read-only Demo identity check

If a live MT5 connection is separately authorized:
- initialize only the configured Demo terminal;
- read account trade mode and compare it with the operator-confirmed Demo
  account/server identity without emitting the account login;
- read `XAUUSD.ecn` symbol metadata;
- read current orders and positions;
- perform no trade operation;
- shut down the MT5 connection in a `finally` block.

A Demo account is a necessary condition, not permission to trade. Any identity
or inventory ambiguity is a hard stop.

### 3. Isolated outbox transport check

Only after explicit authorization for one Telegram test message:
- create a unique temporary directory outside the runner runtime;
- create a single synthetic outbox item with an unmistakable
  `TEST ONLY — NOT A BROKER DEAL` message label and synthetic identifiers;
- use the production `DealNotificationOutbox` and
  `enqueue_and_deliver_notification` functions with the actual configured
  Telegram transport callback;
- use temporary event-journal and state callbacks only;
- verify the exact test message is accepted by the transport;
- verify the temporary outbox is empty after successful delivery;
- verify one lifecycle audit record exists in the temporary journal and the
  temporary state records the synthetic ticket;
- verify no MT5 trade API was called;
- remove only the temporary test directory after evidence is captured.

If Telegram reports failure or raises, verify the item remains queued and do
not repeatedly retry against the real destination. A retry/recovery scenario
remains covered by the mocked tests; no duplicate real Telegram sends are
needed for this smoke test.

### 4. Evidence and acceptance

The smoke test passes only if all of the following are true:
- Demo identity check passes, if MT5 was used;
- no order, position, or account state was changed;
- exactly one clearly labeled test message is accepted, if Telegram send was
  authorized;
- temporary outbox transitions from one pending item to zero;
- temporary lifecycle journal contains exactly one matching lifecycle event;
- temporary state contains the synthetic deal marker;
- no production runner files, runtime files, or strategy configuration changed.

Report each check as PASS, FAIL, or NOT RUN. Do not infer success from a
successful process exit alone.

## Explicitly out of scope

- Starting the V3.1 forward runner;
- enabling Demo order execution;
- placing a real Demo order to manufacture an MT5 deal;
- testing real broker OPENED/CLOSED deal discovery;
- production deployment, merge, or PR;
- strategy geometry, signal quality, or statistical validation.

A separate authorization is required before any of these operations.
