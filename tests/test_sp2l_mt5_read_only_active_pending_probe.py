from types import SimpleNamespace

import pytest

from scripts import sp2l_mt5_read_only_active_pending_probe as probe


ACTIVE = SimpleNamespace(
    ticket=66964509,
    symbol="XAUUSD.ecn",
    magic=26092301,
    type=2,
)


class FakeMT5:
    ORDER_TYPE_BUY_LIMIT = 2
    ACCOUNT_TRADE_MODE_DEMO = 0

    def __init__(self, order_snapshots, history_result):
        self.order_snapshots = list(order_snapshots)
        self.history_result = history_result
        self.orders_calls = 0
        self.history_calls = []
        self.calls = []

    def initialize(self, path=None):
        self.calls.append("initialize")
        assert path == probe.os.path.join(
            probe.EXPECTED_TERMINAL_DIR, "terminal64.exe"
        )
        return True

    def terminal_info(self):
        self.calls.append("terminal_info")
        return SimpleNamespace(
            path=probe.EXPECTED_TERMINAL_DIR,
            build=5555,
        )

    def account_info(self):
        self.calls.append("account_info")
        return SimpleNamespace(
            server=probe.EXPECTED_SERVER,
            trade_mode=self.ACCOUNT_TRADE_MODE_DEMO,
            login=12347788,
        )

    def orders_get(self, **kwargs):
        self.calls.append("orders_get")
        assert kwargs == {"symbol": probe.SYMBOL}
        index = min(self.orders_calls, len(self.order_snapshots) - 1)
        self.orders_calls += 1
        return self.order_snapshots[index]

    def history_orders_get(self, **kwargs):
        self.calls.append("history_orders_get")
        self.history_calls.append(kwargs)
        assert kwargs == {"ticket": ACTIVE.ticket}
        return self.history_result

    def last_error(self):
        self.calls.append("last_error")
        return (1, "Success")


def allow_existing_terminal(monkeypatch):
    monkeypatch.setattr(
        probe.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0,
            stdout=probe.EXPECTED_TERMINAL_DIR + r"\\terminal64.exe",
        ),
    )
    monkeypatch.setattr(probe.time, "sleep", lambda _seconds: None)


def test_probe_stays_read_only_and_samples_active_ticket_three_times(monkeypatch):
    allow_existing_terminal(monkeypatch)
    mt5 = FakeMT5(
        order_snapshots=[[ACTIVE]] * 7,
        history_result=[SimpleNamespace(ticket=ACTIVE.ticket)],
    )

    result = probe.run_probe(mt5)

    assert result["environment"]["account_demo"] is True
    assert result["order_ticket"] == ACTIVE.ticket
    assert result["terminal_status"] == "ORDER_REMAINED_ACTIVE_THROUGH_SAMPLES"
    assert len(result["samples"]) == 3
    assert all(
        sample["history"]["classification"] == "RESULT_ROWS"
        for sample in result["samples"]
    )
    assert mt5.history_calls == [{"ticket": ACTIVE.ticket}] * 3
    assert set(mt5.calls) <= {
        "initialize", "terminal_info", "account_info",
        "orders_get", "history_orders_get", "last_error",
    }


def test_probe_queries_history_again_after_natural_active_disappearance(monkeypatch):
    allow_existing_terminal(monkeypatch)
    mt5 = FakeMT5(
        order_snapshots=[[ACTIVE], [ACTIVE], []],
        history_result=[SimpleNamespace(ticket=ACTIVE.ticket)],
    )

    result = probe.run_probe(mt5)

    assert result["terminal_status"] == "ORDER_NO_LONGER_ACTIVE_DURING_PROBE"
    sample = result["samples"][0]
    assert sample["active_before_history_query"] is True
    assert sample["active_after_history_query"] is False
    assert sample["history_after_active_disappearance"]["classification"] == "RESULT_ROWS"
    assert len(mt5.history_calls) == 2


@pytest.mark.parametrize(
    ("history_result", "expected_classification"),
    [
        (None, "RESULT_NONE"),
        ([], "RESULT_EMPTY"),
        ([SimpleNamespace(ticket=ACTIVE.ticket)], "RESULT_ROWS"),
    ],
)
def test_probe_preserves_none_empty_and_rows_semantics(
    monkeypatch, history_result, expected_classification
):
    allow_existing_terminal(monkeypatch)
    mt5 = FakeMT5(
        order_snapshots=[[ACTIVE]] * 7,
        history_result=history_result,
    )

    result = probe.run_probe(mt5)

    assert result["samples"][0]["history"]["classification"] == expected_classification


def test_probe_aborts_without_history_query_when_no_unique_active_buy_limit(monkeypatch):
    allow_existing_terminal(monkeypatch)
    mt5 = FakeMT5(order_snapshots=[[]], history_result=[])

    with pytest.raises(probe.ProbeAbort, match="found 0"):
        probe.run_probe(mt5)

    assert mt5.history_calls == []
