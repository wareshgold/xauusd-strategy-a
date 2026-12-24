"""Integration regression tests for the V3.1 runner lifecycle wiring.

The runner function is compiled from its AST so this test exercises the actual
function body without importing MetaTrader5, connecting to a terminal, or
starting the runner. All MT5 APIs and runner side effects are deterministic fakes.
"""
import ast
import importlib
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
RUNNER_PATH = REPO_ROOT / "scripts" / "run_sp2l_v3_1_xauusd_forward_test.py"


class FakeFailureGate:
    def __init__(self):
        self.logged = []

    def should_log(self, query, target, detail):
        self.logged.append((query, target, detail))
        return True

    def mark_success(self):
        pass


class FakeRunner:
    def __init__(self):
        self.events = []
        self.saved = 0

    def log_event(self, event):
        self.events.append(event)

    def save_state(self, state):
        self.saved += 1


def load_actual_runner_lifecycle(monkeypatch, mt5):
    """Compile the real lifecycle function with isolated dependency fakes."""
    helper = importlib.import_module("scripts.sp2l_tracked_deal_history")
    monkeypatch.setitem(sys.modules, "sp2l_tracked_deal_history", helper)

    tree = ast.parse(RUNNER_PATH.read_text(encoding="utf-8"))
    function = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "_run_scoped_symbol_lifecycle"
    )
    namespace = {
        "mt5": mt5,
        "cfg": SimpleNamespace(VERSION="integration-test"),
        "runner": FakeRunner(),
        "_HISTORY_QUERY_FAILURE_LOG_GATE": FakeFailureGate(),
        "_RUN_STARTED_UTC": datetime(2026, 1, 1, tzinfo=timezone.utc),
    }
    module = ast.Module(body=[function], type_ignores=[])
    exec(compile(module, str(RUNNER_PATH), "exec"), namespace)
    return namespace["_run_scoped_symbol_lifecycle"], namespace


def runtime_and_state():
    return (
        {"symbol": "XAUUSD.ecn", "magic": 26092301, "pip_size": 0.1},
        {"orders": {100}, "positions": set()},
    )


def test_runner_wiring_never_sends_active_pending_order_to_history(monkeypatch):
    history_order_calls = []
    active = [SimpleNamespace(ticket=100, symbol="XAUUSD.ecn", magic=26092301)]

    def forbidden_history_orders_get(**kwargs):
        history_order_calls.append(kwargs)
        raise AssertionError("active pending order leaked into historical lookup")

    mt5 = SimpleNamespace(
        orders_get=lambda **kwargs: active,
        history_orders_get=forbidden_history_orders_get,
        history_deals_get=lambda **kwargs: (),
        last_error=lambda: (0, "ok"),
    )
    lifecycle, _ = load_actual_runner_lifecycle(monkeypatch, mt5)
    runtime, state = runtime_and_state()

    lifecycle(runtime, state)

    assert history_order_calls == []


def test_runner_wiring_preserves_historical_filled_order_recovery(monkeypatch):
    history_order_calls = []
    position_calls = []

    def history_orders_get(**kwargs):
        history_order_calls.append(kwargs)
        assert kwargs == {"ticket": 100}
        return [SimpleNamespace(ticket=100, symbol="XAUUSD.ecn", position_id=200)]

    def history_deals_get(**kwargs):
        position_calls.append(kwargs)
        assert kwargs == {"position": 200}
        return ()

    mt5 = SimpleNamespace(
        orders_get=lambda **kwargs: [],
        history_orders_get=history_orders_get,
        history_deals_get=history_deals_get,
        last_error=lambda: (0, "ok"),
    )
    lifecycle, _ = load_actual_runner_lifecycle(monkeypatch, mt5)
    runtime, state = runtime_and_state()

    lifecycle(runtime, state)

    assert history_order_calls == [{"ticket": 100}]
    assert position_calls == [{"position": 200}]


def test_runner_wiring_fails_closed_when_active_inventory_is_none(monkeypatch):
    history_order_calls = []
    position_calls = []

    def forbidden_history_orders_get(**kwargs):
        history_order_calls.append(kwargs)
        raise AssertionError("unknown order state must not enter history lookup")

    def history_deals_get(**kwargs):
        position_calls.append(kwargs)
        return ()

    mt5 = SimpleNamespace(
        orders_get=lambda **kwargs: None,
        history_orders_get=forbidden_history_orders_get,
        history_deals_get=history_deals_get,
        last_error=lambda: (-2, "Terminal: Invalid params"),
    )
    lifecycle, namespace = load_actual_runner_lifecycle(monkeypatch, mt5)
    runtime, state = runtime_and_state()
    state["positions"] = {200}

    lifecycle(runtime, state)

    assert history_order_calls == []
    assert position_calls == [{"position": 200}]
    assert namespace["runner"].saved == 1
    assert any(event.get("query") == "orders_get" for event in namespace["runner"].events)


def test_runner_wiring_fails_closed_when_active_inventory_raises(monkeypatch):
    history_order_calls = []

    def failed_inventory(**kwargs):
        raise TimeoutError("inventory unavailable")

    def forbidden_history_orders_get(**kwargs):
        history_order_calls.append(kwargs)
        raise AssertionError("failed inventory must suppress history lookup")

    mt5 = SimpleNamespace(
        orders_get=failed_inventory,
        history_orders_get=forbidden_history_orders_get,
        history_deals_get=lambda **kwargs: (),
        last_error=lambda: (-10001, "IPC send failed"),
    )
    lifecycle, namespace = load_actual_runner_lifecycle(monkeypatch, mt5)
    runtime, state = runtime_and_state()

    lifecycle(runtime, state)

    assert history_order_calls == []
    assert namespace["runner"].saved == 1
    assert any(event.get("query") == "orders_get" for event in namespace["runner"].events)
