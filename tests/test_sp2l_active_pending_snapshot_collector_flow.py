"""End-to-end synthetic flow from active-order snapshot to deal collector.

No MT5 module or terminal is imported. These tests exercise the concrete
helper and collector together across consecutive poll states.
"""
from types import SimpleNamespace

import pytest

from scripts.sp2l_active_order_snapshot import ActiveOrderSnapshot
from scripts.sp2l_tracked_deal_history import (
    DealHistoryQueryError,
    collect_tracked_deals,
)


SYMBOL = "XAUUSD.ecn"
MAGIC = 26092301
BUY_LIMIT = 2
SELL_LIMIT = 3


def active_order(ticket):
    return SimpleNamespace(
        ticket=ticket, symbol=SYMBOL, magic=MAGIC, type=BUY_LIMIT
    )


def test_active_order_is_deferred_then_resolved_after_disappearing():
    snapshot = ActiveOrderSnapshot()
    order_calls = []
    deal_calls = []
    expected_deal = SimpleNamespace(
        ticket=701, time=10, symbol=SYMBOL, order=66964509, position_id=70
    )

    def history_orders_get(**kwargs):
        order_calls.append(kwargs)
        return [SimpleNamespace(
            ticket=kwargs["ticket"], symbol=SYMBOL, position_id=70
        )]

    def history_deals_get(**kwargs):
        deal_calls.append(kwargs)
        return [expected_deal]

    # Poll 1: successful active snapshot includes the tracked order.
    snapshot.begin_poll()
    snapshot.publish(
        [active_order(66964509)],
        symbol=SYMBOL,
        magic=MAGIC,
        buy_limit_type=BUY_LIMIT,
        sell_limit_type=SELL_LIMIT,
    )
    first_ids = snapshot.consume()
    first_result = collect_tracked_deals(
        history_deals_get=history_deals_get,
        history_orders_get=history_orders_get,
        symbol=SYMBOL,
        tracked_orders={66964509},
        tracked_positions=set(),
        active_order_ids=first_ids,
    )

    assert first_ids == {66964509}
    assert first_result == []
    assert order_calls == []
    assert deal_calls == []

    # Poll 2: successful empty snapshot; same tracked ticket is now historical.
    snapshot.begin_poll()
    snapshot.publish(
        [],
        symbol=SYMBOL,
        magic=MAGIC,
        buy_limit_type=BUY_LIMIT,
        sell_limit_type=SELL_LIMIT,
    )
    second_ids = snapshot.consume()
    second_result = collect_tracked_deals(
        history_deals_get=history_deals_get,
        history_orders_get=history_orders_get,
        symbol=SYMBOL,
        tracked_orders={66964509},
        tracked_positions=set(),
        active_order_ids=second_ids,
    )

    assert second_ids == set()
    assert [deal.ticket for deal in second_result] == [701]
    assert order_calls == [{"ticket": 66964509}]
    assert deal_calls == [{"position": 70}]


@pytest.mark.parametrize("failure_mode", ["exception", "none"])
def test_failed_active_snapshot_fails_closed_before_history_queries(failure_mode):
    snapshot = ActiveOrderSnapshot()
    order_calls = []
    deal_calls = []
    snapshot.begin_poll()

    if failure_mode == "none":
        snapshot.publish(
            None,
            symbol=SYMBOL,
            magic=MAGIC,
            buy_limit_type=BUY_LIMIT,
            sell_limit_type=SELL_LIMIT,
        )
    # Exception path intentionally does not publish after begin_poll().

    with pytest.raises(DealHistoryQueryError) as exc:
        collect_tracked_deals(
            history_deals_get=lambda **kwargs: deal_calls.append(kwargs) or [],
            history_orders_get=lambda **kwargs: order_calls.append(kwargs) or [],
            symbol=SYMBOL,
            tracked_orders={66964509},
            tracked_positions=set(),
            active_order_ids=snapshot.consume(),
        )

    assert exc.value.query == "active_orders_snapshot"
    assert order_calls == []
    assert deal_calls == []
