# V3.1 Deal Notification Outbox

## Scope

The V3.1 forward runner intentionally starts with fresh in-memory research state and does not replay arbitrary pre-start broker history. Startup broker recovery restores only currently active orders and positions owned by the configured symbol + magic pair.

This outbox addresses a narrower delivery gap: a deal already observed by the running process whose Telegram notification did not complete successfully before a restart.

## Contract

- A notification is written to a dedicated JSON outbox before the Telegram send is attempted. If the enqueue write fails, the transaction aborts before calling Telegram.
- If a ticket is already pending, the transaction sends the original persisted message and audit payload; a newly rendered replacement for the same ticket is not substituted.
- The outbox stores the exact rendered message, the lifecycle audit payload, and the deal ticket, symbol, deal time, order, and position identifiers.
- On retry, if the append-only event journal does not yet contain that deal's `TELEGRAM_DEAL_LIFECYCLE` event, recovery writes the stored audit payload after the Telegram attempt, recording that attempt's actual success/failure result. This repairs a crash between durable enqueue and lifecycle-event logging without guessing the delivery outcome.
- Pending items are retried in deal-time/ticket order before new lifecycle history is processed.
- A failed retry remains queued and blocks later lifecycle notifications, preserving OPENED-before-CLOSED ordering.
- Telegram transport exceptions are converted into retryable failures; the runner keeps the item queued and continues its management loop instead of unwinding on the send exception.
- A successful send is removed from the outbox only after the Telegram client reports success; a separate delivery event records recovery completion.
- The append-only event journal, not the in-memory `deal_events` set, is authoritative for whether the lifecycle audit record exists. If an event-journal write fails after a send attempt, the durable outbox remains and a later retry repairs the missing audit record. Because the first send may already have been accepted by Telegram, this recovery can produce a duplicate notification; delivery remains at-least-once.
- If State persistence fails after the lifecycle event is journaled and the outbox item is durably removed, the in-memory deal marker is already updated. The runner fails closed on the persistence exception; a later poll in the same process does not resend the completed deal.
- The outbox is independent of the fresh research State and does not restore candidate, signal, order, position, or strategy state.
- Corrupt or unsupported outbox data fails closed; it is not silently discarded.
- Persistence writes a same-directory temporary file, flushes and `fsync`s that file, then replaces the target with `os.replace`. This supports atomic replacement against partial-file visibility, but the implementation does not `fsync` the containing directory and therefore does not claim an absolute power-loss durability guarantee for the rename.

## Delivery guarantee and boundary

This is at-least-once delivery, not exactly-once delivery. If Telegram accepts a message but the process stops before the local outbox removal is durably written, the message may be sent again after restart. Telegram's sendMessage API does not provide an idempotency key for this workflow.

The outbox only protects notifications after their payload has been durably enqueued. It does not claim to recover a broker deal that occurred while the process was stopped, or a deal discovered immediately before a crash but not yet enqueued. Broad historical replay remains disabled.

## Runtime artifact

runtime/sp2l_v3_1_xauusd_deal_notification_outbox.json

This file is operational delivery state, not strategy evidence and not a canonical strategy rule.

## Verification

The unit tests for the outbox transaction are in
`scripts/test_sp2l_deal_notification_outbox.py`. The actual V3.1 lifecycle
function also has a mocked integration harness in
`scripts/test_sp2l_v31_deal_lifecycle_integration.py`. That harness compiles
the lifecycle function from the runner source and injects mocked MT5 history
queries and a mocked Telegram gateway; it does not import/connect to a live
MT5 terminal or send Telegram messages. Fault-injection cases cover a
lifecycle event-journal write failure and a State-save failure after delivery,
including enqueue-write failure, journal-write failure during recovery, duplicate-ticket payload stability, and the explicit at-least-once duplicate window when Telegram accepts a message but local outbox deletion fails. These are fault-injected local tests, not proof of filesystem behavior under physical power loss.

Run both focused suites from the repository's `scripts` directory:

```powershell
python -m unittest test_sp2l_deal_notification_outbox test_sp2l_v31_deal_lifecycle_integration -v
```

These tests verify the local lifecycle wiring and retry contract only. They do
not replace a separately authorized demo-runtime smoke test.
