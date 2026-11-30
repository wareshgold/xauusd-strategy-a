"""Poll-scoped active-order snapshot contract for the V3.1 lifecycle caller.

These tests specify availability and freshness semantics independently of MT5.
They intentionally do not import the V3.1 runner or initialize a terminal.
"""
from types import SimpleNamespace

from scripts.sp2l_active_order_snapshot import ActiveOrderSnapshot


SYMBOL = "XAUUSD.ecn"
MAGIC = 26092301
BUY_LIMIT = 2
SELL_LIMIT = 3
BUY_STOP = 4


def order(ticket, *, symbol=SYMBOL, magic=MAGIC, order_type=BUY_LIMIT):
    return SimpleNamespace(
        ticket=ticket, symbol=symbol, magic=magic, type=order_type
    )


def test_successful_snapshot_publishes_only_owned_active_limit_ids():
    snapshot = ActiveOrderSnapshot()
    snapshot.begin_poll()
    snapshot.publish(
        [
            order(10),
            order(11, order_type=SELL_LIMIT),
            order(12, magic=MAGIC + 1),
            order(13, symbol="EURUSD"),
            order(14, order_type=BUY_STOP),
            order(0),
        ],
        symbol=SYMBOL,
        magic=MAGIC,
        buy_limit_type=BUY_LIMIT,
        sell_limit_type=SELL_LIMIT,
    )

    assert snapshot.consume() == {10, 11}


def test_successful_empty_snapshot_is_distinct_from_unavailable():
    snapshot = ActiveOrderSnapshot()
    snapshot.begin_poll()
    snapshot.publish(
        [],
        symbol=SYMBOL,
        magic=MAGIC,
        buy_limit_type=BUY_LIMIT,
        sell_limit_type=SELL_LIMIT,
    )

    assert snapshot.consume() == set()


def test_none_snapshot_remains_unavailable_not_empty():
    snapshot = ActiveOrderSnapshot()
    snapshot.begin_poll()
    snapshot.publish(
        None,
        symbol=SYMBOL,
        magic=MAGIC,
        buy_limit_type=BUY_LIMIT,
        sell_limit_type=SELL_LIMIT,
    )

    assert snapshot.consume() is None


def test_exception_path_after_begin_poll_remains_unavailable():
    snapshot = ActiveOrderSnapshot()
    snapshot.begin_poll()
    # The caller returns from its exception handler without publishing.
    assert snapshot.consume() is None


def test_snapshot_is_consumed_once_and_cannot_leak_to_next_poll():
    snapshot = ActiveOrderSnapshot()
    snapshot.begin_poll()
    snapshot.publish(
        [order(21)],
        symbol=SYMBOL,
        magic=MAGIC,
        buy_limit_type=BUY_LIMIT,
        sell_limit_type=SELL_LIMIT,
    )

    assert snapshot.consume() == {21}
    assert snapshot.consume() is None

    # A new poll starts unavailable until its own query succeeds.
    snapshot.begin_poll()
    assert snapshot.consume() is None


def test_new_poll_discards_previous_success_even_if_previous_was_not_consumed():
    snapshot = ActiveOrderSnapshot()
    snapshot.begin_poll()
    snapshot.publish(
        [order(31)],
        symbol=SYMBOL,
        magic=MAGIC,
        buy_limit_type=BUY_LIMIT,
        sell_limit_type=SELL_LIMIT,
    )

    snapshot.begin_poll()
    assert snapshot.consume() is None
