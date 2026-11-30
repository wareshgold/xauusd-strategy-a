"""Poll-scoped active-order snapshot state for lifecycle reconciliation.

This module contains no MT5 dependency. Callers must begin each poll before
querying the broker, publish only a successful result, and consume exactly
once in the downstream lifecycle callback.
"""
from __future__ import annotations


class ActiveOrderSnapshot:
    """Hold one poll of owned active limit-order IDs with explicit availability.

    None means unavailable/not yet successfully observed. An empty set means
    a successful snapshot contained no qualifying active orders.
    """

    def __init__(self):
        self._ids = None

    def begin_poll(self):
        """Discard any prior poll result and return to unavailable state."""
        self._ids = None

    def publish(
        self,
        orders,
        *,
        symbol,
        magic,
        buy_limit_type,
        sell_limit_type,
    ):
        """Publish a snapshot after applying runner-ownership filters.

        Passing None records an unavailable snapshot. A valid empty iterable
        records a successful empty snapshot.
        """
        if orders is None:
            self._ids = None
            return

        owned_ids = set()
        for order in orders:
            ticket = int(getattr(order, "ticket", 0) or 0)
            if ticket <= 0:
                continue
            if str(getattr(order, "symbol", "") or "") != str(symbol):
                continue
            if int(getattr(order, "magic", 0) or 0) != int(magic):
                continue
            if int(getattr(order, "type", -1)) not in (
                int(buy_limit_type),
                int(sell_limit_type),
            ):
                continue
            owned_ids.add(ticket)
        self._ids = owned_ids

    def consume(self):
        """Return this poll IDs (or None) and clear the stored result."""
        result = None if self._ids is None else set(self._ids)
        self._ids = None
        return result
