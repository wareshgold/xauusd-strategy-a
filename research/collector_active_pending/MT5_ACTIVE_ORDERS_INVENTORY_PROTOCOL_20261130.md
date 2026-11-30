# MT5 Active Orders Inventory — Read-only Protocol

Date: 2026-11-30
Status: research-only utility; synthetic tests to be run locally before use

## Purpose

Inventory all currently active orders for XAUUSD.ecn on the already-running OtetGroup demo terminal. Unlike the bounded history probe, this utility does not require exactly one BUY_LIMIT and does not filter by magic or order type. This makes active orders with unexpected magic values or order types visible without changing the existing probe's safety gate.

## Safety boundary

- Verify the already-running terminal executable at C:\Program Files\Otet Group MT5 Terminal\terminal64.exe.
- Attach using the exact terminal path and verify terminal directory, server OtetGroup-MT5, and demo trade mode.
- Call only initialize, terminal_info, account_info, orders_get, last_error (only when the active-order query returns None), and shutdown.
- Query orders_get(symbol="XAUUSD.ecn") once. Do not query history.
- Never call order_send, cancel/modify APIs, position-close APIs, or any other trade operation.
- Do not stop, restart, pause, or reconfigure the Runner, Observer, or MT5 terminal.
- Do not read or write Runner state, event logs, or configuration.
- Report login only in masked form.
- Preserve each successful result as a uniquely named JSON file with a SHA-256 sidecar; never overwrite evidence.

## Report fields

For every active order, report only:
- ticket;
- symbol;
- numeric order type and mapped MT5 constant name;
- magic;
- current volume (falling back to initial volume only if current volume is unavailable);
- setup timestamp as epoch seconds, UTC ISO timestamp, and milliseconds when available.

Also report counts by order type and magic. Do not report prices, SL/TP, comments, account credentials, or full login.

## Interpretation

- An empty successful result means there were no active orders for XAUUSD.ecn at the instant of the snapshot.
- orders_get returning None is a failed/inconclusive snapshot, not an empty inventory.
- A BUY_LIMIT with a magic other than 26092301, or a different order type with the expected magic, can explain why the existing strict probe found zero candidates. This is a diagnostic observation only, not a reason to alter the probe or Runner.
- A single snapshot does not establish why a previously observed order disappeared, nor does it establish any MT5 history API semantics.

## Implementation

Script: scripts/sp2l_mt5_read_only_active_orders_inventory.py
Tests: tests/test_sp2l_mt5_read_only_active_orders_inventory.py

The utility does not contain history-query or trade-operation calls. It is intended to be run with the existing Runner Python interpreter, without installing packages or changing the active Runner environment.
