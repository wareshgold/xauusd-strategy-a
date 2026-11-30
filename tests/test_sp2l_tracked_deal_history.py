from types import SimpleNamespace

import pytest

from scripts.sp2l_tracked_deal_history import (
    DealHistoryQueryError,
    collect_tracked_deals,
)


SYMBOL = "XAUUSD.ecn"


def test_resolves_order_to_position_and_returns_sorted_unique_deals():
    calls = []

    def history_orders_get(**kwargs):
        calls.append(("order", kwargs))
        return [SimpleNamespace(ticket=7, symbol=SYMBOL, position_id=70)]

    deals = [
        SimpleNamespace(ticket=702, time=20, symbol=SYMBOL, order=7, position_id=70),
        SimpleNamespace(ticket=701, time=10, symbol=SYMBOL, order=7, position_id=70),
        SimpleNamespace(ticket=701, time=10, symbol=SYMBOL, order=7, position_id=70),
        SimpleNamespace(ticket=999, time=5, symbol="EURUSD", order=7, position_id=70),
    ]

    result = collect_tracked_deals(
        history_deals_get=lambda **kwargs: deals,
        history_orders_get=history_orders_get,
        symbol=SYMBOL,
        tracked_orders={7},
        tracked_positions=set(),
        active_order_ids=set(),
    )

    assert [deal.ticket for deal in result] == [701, 702]
    assert calls == [("order", {"ticket": 7})]


def test_valid_empty_results_are_not_query_failures():
    result = collect_tracked_deals(
        history_deals_get=lambda **kwargs: [],
        history_orders_get=lambda **kwargs: [],
        symbol=SYMBOL,
        tracked_orders={7},
        tracked_positions={70},
        active_order_ids=set(),
    )
    assert result == []


def test_none_position_history_result_fails_closed():
    with pytest.raises(DealHistoryQueryError) as exc:
        collect_tracked_deals(
            history_deals_get=lambda **kwargs: None,
            history_orders_get=lambda **kwargs: [],
            symbol=SYMBOL,
            tracked_orders=set(),
            tracked_positions={70},
            active_order_ids=set(),
        )
    assert exc.value.query == "history_deals_get(position)"
    assert exc.value.target == 70


def test_query_exception_includes_mt5_last_error():
    def fail(**kwargs):
        raise RuntimeError("broker unavailable")

    with pytest.raises(DealHistoryQueryError) as exc:
        collect_tracked_deals(
            history_deals_get=fail,
            history_orders_get=lambda **kwargs: [],
            symbol=SYMBOL,
            tracked_orders=set(),
            tracked_positions={70},
            active_order_ids=set(),
            last_error=lambda: (-1, "terminal disconnected"),
        )
    assert "broker unavailable" in exc.value.detail
    assert "terminal disconnected" in exc.value.detail


def test_missing_query_function_is_not_treated_as_empty():
    with pytest.raises(DealHistoryQueryError, match="query function unavailable"):
        collect_tracked_deals(
            history_deals_get=None,
            history_orders_get=None,
            symbol=SYMBOL,
            tracked_orders=set(),
            tracked_positions={70},
            active_order_ids=set(),
        )


def test_active_pending_order_is_deferred_without_history_lookup():
    """An explicitly active ticket is deferred, not queried as historical."""
    order_calls = []
    deal_calls = []

    def history_orders_get(**kwargs):
        order_calls.append(kwargs)
        return None

    def history_deals_get(**kwargs):
        deal_calls.append(kwargs)
        return []

    result = collect_tracked_deals(
        history_deals_get=history_deals_get,
        history_orders_get=history_orders_get,
        symbol=SYMBOL,
        tracked_orders={66964509},
        tracked_positions=set(),
        active_order_ids={66964509},
    )

    assert result == []
    assert order_calls == []
    assert deal_calls == []


def test_order_resolves_on_later_poll_after_leaving_active_snapshot():
    """The same ticket is eligible for history resolution on a later poll."""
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

    # Poll 1: the order is explicitly active and must be deferred.
    first_poll = collect_tracked_deals(
        history_deals_get=history_deals_get,
        history_orders_get=history_orders_get,
        symbol=SYMBOL,
        tracked_orders={66964509},
        tracked_positions=set(),
        active_order_ids={66964509},
    )
    assert first_poll == []
    assert order_calls == []
    assert deal_calls == []

    # Poll 2: a successful active snapshot no longer contains the ticket.
    second_poll = collect_tracked_deals(
        history_deals_get=history_deals_get,
        history_orders_get=history_orders_get,
        symbol=SYMBOL,
        tracked_orders={66964509},
        tracked_positions=set(),
        active_order_ids=set(),
    )
    assert [deal.ticket for deal in second_poll] == [701]
    assert order_calls == [{"ticket": 66964509}]
    assert deal_calls == [{"position": 70}]


def test_active_and_historical_orders_coexist_without_blocking_each_other():
    order_calls = []
    deal_calls = []

    def history_orders_get(**kwargs):
        order_calls.append(kwargs["ticket"])
        return [SimpleNamespace(
            ticket=kwargs["ticket"], symbol=SYMBOL,
            position_id=kwargs["ticket"] * 10,
        )]

    def history_deals_get(**kwargs):
        deal_calls.append(kwargs["position"])
        return [SimpleNamespace(
            ticket=kwargs["position"] + 1,
            time=kwargs["position"],
            symbol=SYMBOL,
            order=kwargs["position"] // 10,
            position_id=kwargs["position"],
        )]

    result = collect_tracked_deals(
        history_deals_get=history_deals_get,
        history_orders_get=history_orders_get,
        symbol=SYMBOL,
        tracked_orders={10, 20},
        tracked_positions={90},
        active_order_ids={10},
    )

    assert order_calls == [20]
    assert deal_calls == [90, 200]
    assert [deal.ticket for deal in result] == [91, 201]


def test_unavailable_active_snapshot_is_not_treated_as_empty():
    order_calls = []

    def history_orders_get(**kwargs):
        order_calls.append(kwargs)
        return []

    with pytest.raises(DealHistoryQueryError) as exc:
        collect_tracked_deals(
            history_deals_get=lambda **kwargs: [],
            history_orders_get=history_orders_get,
            symbol=SYMBOL,
            tracked_orders={10},
            tracked_positions=set(),
            active_order_ids=None,
        )

    assert exc.value.query == "active_orders_snapshot"
    assert exc.value.target == 0
    assert order_calls == []


def test_non_active_order_history_failure_remains_fail_fast():
    order_calls = []
    deal_calls = []

    def history_orders_get(**kwargs):
        order_calls.append(kwargs["ticket"])
        if kwargs["ticket"] == 10:
            return None
        return [SimpleNamespace(
            ticket=kwargs["ticket"],
            symbol=SYMBOL,
            position_id=kwargs["ticket"] * 10,
        )]

    def history_deals_get(**kwargs):
        deal_calls.append(kwargs["position"])
        return []

    with pytest.raises(DealHistoryQueryError) as exc:
        collect_tracked_deals(
            history_deals_get=history_deals_get,
            history_orders_get=history_orders_get,
            symbol=SYMBOL,
            tracked_orders={10, 20},
            tracked_positions={300},
            active_order_ids=set(),
        )

    assert exc.value.query == "history_orders_get"
    assert exc.value.target == 10
    assert order_calls == [10]
    assert deal_calls == []
