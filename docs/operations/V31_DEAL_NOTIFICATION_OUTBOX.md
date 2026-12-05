# V3.1 Deal Notification Outbox

## Scope

The V3.1 forward runner intentionally starts with fresh in-memory research state and does not replay arbitrary pre-start broker history. Startup broker recovery restores only currently active orders and positions owned by the configured symbol + magic pair.

This outbox addresses a narrower delivery gap: a deal already observed by the running process whose Telegram notification did not complete successfully before a restart.

## Contract

- A notification is written to a dedicated JSON outbox before the Telegram send is attempted.
- The outbox stores the exact rendered message, the lifecycle audit payload, and the deal ticket, symbol, deal time, order, and position identifiers.
- On retry, if the append-only event journal does not yet contain that deal's `TELEGRAM_DEAL_LIFECYCLE` event, recovery writes the stored audit payload after the Telegram attempt, recording that attempt's actual success/failure result. This repairs a crash between durable enqueue and lifecycle-event logging without guessing the delivery outcome.
- Pending items are retried in deal-time/ticket order before new lifecycle history is processed.
- A failed retry remains queued and blocks later lifecycle notifications, preserving OPENED-before-CLOSED ordering.
- Telegram transport exceptions are converted into retryable failures; the runner keeps the item queued and continues its management loop instead of unwinding on the send exception.
- A successful send is removed from the outbox only after the Telegram client reports success; a separate delivery event records recovery completion.
- The outbox is independent of the fresh research State and does not restore candidate, signal, order, position, or strategy state.
- Corrupt or unsupported outbox data fails closed; it is not silently discarded.

## Delivery guarantee and boundary

This is at-least-once delivery, not exactly-once delivery. If Telegram accepts a message but the process stops before the local outbox removal is durably written, the message may be sent again after restart. Telegram's sendMessage API does not provide an idempotency key for this workflow.

The outbox only protects notifications after their payload has been durably enqueued. It does not claim to recover a broker deal that occurred while the process was stopped, or a deal discovered immediately before a crash but not yet enqueued. Broad historical replay remains disabled.

## Runtime artifact

runtime/sp2l_v3_1_xauusd_deal_notification_outbox.json

This file is operational delivery state, not strategy evidence and not a canonical strategy rule.
