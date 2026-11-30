from types import SimpleNamespace

import pytest

from scripts import sp2l_mt5_read_only_active_orders_inventory as inventory


def active_order(ticket=101, symbol="XAUUSD.ecn", magic=26092301, order_type=2):
    return SimpleNamespace(
        ticket=ticket,
        symbol=symbol,
        magic=magic,
        type=order_type,
        volume_current=0.01,
        volume_initial=0.02,
        time_setup=1796025600,
        time_setup_msc=1796025600123,
    )


class FakeMT5:
    ACCOUNT_TRADE_MODE_DEMO = 0
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    ORDER_TYPE_BUY_LIMIT = 2
    ORDER_TYPE_SELL_LIMIT = 3
    ORDER_TYPE_BUY_STOP = 4
    ORDER_TYPE_SELL_STOP = 5
    ORDER_TYPE_BUY_STOP_LIMIT = 6
    ORDER_TYPE_SELL_STOP_LIMIT = 7
    __version__ = "test-package"

    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def initialize(self, path=None):
        self.calls.append(("initialize", path))
        assert path == inventory.os.path.join(
            inventory.EXPECTED_TERMINAL_DIR, "terminal64.exe"
        )
        return True

    def terminal_info(self):
        self.calls.append(("terminal_info",))
        return SimpleNamespace(path=inventory.EXPECTED_TERMINAL_DIR, build=5555)

    def account_info(self):
        self.calls.append(("account_info",))
        return SimpleNamespace(
            server=inventory.EXPECTED_SERVER,
            trade_mode=self.ACCOUNT_TRADE_MODE_DEMO,
            login=12347788,
        )

    def orders_get(self, **kwargs):
        self.calls.append(("orders_get", kwargs))
        assert kwargs == {"symbol": inventory.SYMBOL}
        return self.rows

    def last_error(self):
        self.calls.append(("last_error",))
        return (1, "Success")


def allow_existing_terminal(monkeypatch):
    expected_exe = inventory.os.path.join(
        inventory.EXPECTED_TERMINAL_DIR, "terminal64.exe"
    )
    monkeypatch.setattr(
        inventory.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0,
            stdout=expected_exe,
        ),
    )


def test_inventory_includes_all_magic_and_order_types_without_history_or_trade_calls(monkeypatch):
    allow_existing_terminal(monkeypatch)
    rows = [
        active_order(ticket=101, magic=26092301, order_type=2),
        active_order(ticket=202, magic=999, order_type=3),
        active_order(ticket=303, magic=26092301, order_type=4),
    ]
    mt5 = FakeMT5(rows)

    result = inventory.collect_inventory(mt5)

    assert result["active_order_count"] == 3
    assert result["filter_magic"] is None
    assert result["filter_order_type"] is None
    assert {row["ticket"] for row in result["orders"]} == {101, 202, 303}
    assert {row["magic"] for row in result["orders"]} == {26092301, 999}
    assert {row["type_name"] for row in result["orders"]} == {
        "BUY_LIMIT", "SELL_LIMIT", "BUY_STOP"
    }
    assert all(row["volume"] == 0.01 for row in result["orders"])
    assert all(row["time_setup_utc"] for row in result["orders"])
    assert result["history_queries_invoked"] is False
    assert result["trade_operations_invoked"] is False
    assert not any("history" in call[0] or "send" in call[0] for call in mt5.calls)


def test_empty_active_inventory_is_reported_as_successful_empty_result(monkeypatch):
    allow_existing_terminal(monkeypatch)
    mt5 = FakeMT5([])

    result = inventory.collect_inventory(mt5)

    assert result["active_order_count"] == 0
    assert result["orders"] == []
    assert result["counts_by_type"] == {}
    assert result["counts_by_magic"] == {}


def test_none_active_snapshot_aborts_and_preserves_last_error(monkeypatch):
    allow_existing_terminal(monkeypatch)
    mt5 = FakeMT5(None)

    with pytest.raises(inventory.InventoryAbort, match="orders_get returned None"):
        inventory.collect_inventory(mt5)

    assert ("last_error",) in mt5.calls


def test_inventory_masks_account_login(monkeypatch):
    allow_existing_terminal(monkeypatch)
    result = inventory.collect_inventory(FakeMT5([]))

    assert result["environment"]["account_login_masked"] == "****7788"
    assert "12347788" not in str(result)


def test_type_mapping_reports_unknown_values_without_guessing():
    assert inventory._order_type_name(FakeMT5([]), 987) == "UNKNOWN_987"


def test_volume_falls_back_to_initial_only_when_current_is_unavailable(monkeypatch):
    allow_existing_terminal(monkeypatch)
    row = active_order(ticket=404)
    row.volume_current = None

    result = inventory.collect_inventory(FakeMT5([row]))

    assert result["orders"][0]["volume"] == 0.02
