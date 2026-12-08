"""Read-only characterization tests for the V3.1 signal de-duplication path.

These tests intentionally capture current source behavior; they do not declare
whether repeated entry for a source-level trigger is strategically permitted.
No MT5, broker, Telegram, or live runner code is executed.
"""
from __future__ import annotations

import ast
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "scripts" / "run_sp2l_author_replica_multi_symbol_forward_test.py"
SYMBOL = "XAUUSD.ecn"
SIGNAL_A = f"{SYMBOL}:100:BUY"
SIGNAL_B = f"{SYMBOL}:200:SELL"


def _tree():
    return ast.parse(RUNNER.read_text(encoding="utf-8"))


def _function(tree: ast.Module, name: str) -> ast.FunctionDef:
    return next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == name
    )


def _runtime_seen_comparison():
    main = _function(_tree(), "main")
    for node in ast.walk(main):
        if not isinstance(node, ast.Compare) or len(node.ops) != 1:
            continue
        left = node.left
        if not (
            isinstance(left, ast.Call)
            and isinstance(left.func, ast.Attribute)
            and left.func.attr == "get"
            and isinstance(left.func.value, ast.Name)
            and left.func.value.id == "seen_trigger"
            and len(node.comparators) == 1
            and isinstance(node.comparators[0], ast.Name)
            and node.comparators[0].id == "trigger_key"
        ):
            continue
        expression = ast.Expression(body=node)
        return compile(ast.fix_missing_locations(expression), str(RUNNER), "eval")
    raise AssertionError("runtime seen_trigger comparison was not found")


def _recovery_function(events_path: Path):
    function = _function(_tree(), "reconcile_state_from_events")
    module = ast.Module(body=[function], type_ignores=[])
    namespace = {"EVENTS": events_path, "json": json}
    exec(compile(ast.fix_missing_locations(module), str(RUNNER), "exec"), namespace)
    return namespace["reconcile_state_from_events"]


def _state():
    return {
        "seen": {},
        "notified": set(),
        "deals": set(),
        "orders": set(),
        "positions": set(),
        "order_states": set(),
        "signal_orders": {},
    }


def _order_result(signal_id: str) -> dict:
    return {
        "event": "ORDER_RESULT",
        "signal_id": signal_id,
        "symbol": SYMBOL,
        "success": True,
    }


def test_runtime_gate_characterizes_a_b_a_as_reallowing_a():
    """The one-slot per-symbol cache allows A again after B overwrites it."""
    gate = _runtime_seen_comparison()
    seen = {SYMBOL: SIGNAL_A}

    assert eval(gate, {"seen_trigger": seen, "symbol": SYMBOL, "trigger_key": SIGNAL_A}) is True

    # Characterize the source's successful-order update.
    seen[SYMBOL] = SIGNAL_B
    assert eval(gate, {"seen_trigger": seen, "symbol": SYMBOL, "trigger_key": SIGNAL_A}) is False


def test_recovery_characterizes_a_b_a_as_restoring_b_not_last_event_a(tmp_path):
    """Repeated dict assignment does not move A to the end of insertion order."""
    events_path = tmp_path / "events.jsonl"
    rows = [_order_result(SIGNAL_A), _order_result(SIGNAL_B), _order_result(SIGNAL_A)]
    events_path.write_text(
        "".join(json.dumps(row) + "\n" for row in rows),
        encoding="utf-8",
    )

    state = _state()
    _recovery_function(events_path)(state)

    assert state["seen"] == {SYMBOL: SIGNAL_B}


def test_recovery_keeps_signal_notification_tracking_separate(tmp_path):
    events_path = tmp_path / "events.jsonl"
    rows = [
        _order_result(SIGNAL_A),
        {
            "event": "TELEGRAM_SIGNAL",
            "signal_id": SIGNAL_A,
            "success": True,
        },
    ]
    events_path.write_text(
        "".join(json.dumps(row) + "\n" for row in rows),
        encoding="utf-8",
    )

    state = _state()
    _recovery_function(events_path)(state)

    assert state["seen"] == {SYMBOL: SIGNAL_A}
    assert SIGNAL_A in state["notified"]


def test_candidate_selector_is_recomputed_from_a_ten_bar_window():
    """The selector is a separate moving input; this test does not infer why B vanished."""
    tree = _tree()
    rates = _function(tree, "rates")
    count_arg = next(
        arg for arg in rates.args.kwonlyargs + rates.args.args
        if arg.arg == "count"
    )
    assert isinstance(count_arg, ast.arg)
    default = rates.args.defaults[-1]
    assert isinstance(default, ast.Constant) and default.value == 10

    selector = _function(tree, "find_latest_candidate")
    max_call = next(
        node for node in ast.walk(selector)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "max"
    )
    assert any(
        keyword.arg == "key"
        and isinstance(keyword.value, ast.Lambda)
        and "trigger_time" in ast.unparse(keyword.value)
        for keyword in max_call.keywords
    )

    main = _function(tree, "main")
    called = {
        node.func.id
        for node in ast.walk(main)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert "rates" in called
    assert "find_latest_candidate" in called



def test_selector_can_return_a_again_if_newer_b_is_no_longer_eligible():
    """Synthetic selector fixture: A-B-A is possible if B vanishes from eligibility.

    detect/find_first_entry are controlled stubs. This does not model or assert
    SP2L candle geometry and does not establish why a real candidate vanished.
    """
    selector = _function(_tree(), "find_latest_candidate")
    module = ast.Module(body=[selector], type_ignores=[])

    eligible_setup_ends = set()
    candidate_by_setup = {
        2: {"trigger_time": 100, "direction": "BUY", "theoretical_entry": 10.0},
        3: {"trigger_time": 200, "direction": "SELL", "theoretical_entry": 20.0},
    }

    def synthetic_detect(window, symbol):
        setup_end = int(window[-1]["index"])
        if setup_end not in eligible_setup_ends:
            return None
        return {"setup_id": setup_end, "symbol": symbol}

    def synthetic_find_first_entry(candles, setup_end, setup):
        return dict(candidate_by_setup[setup["setup_id"]])

    namespace = {
        "detect": synthetic_detect,
        "find_first_entry": synthetic_find_first_entry,
    }
    exec(compile(ast.fix_missing_locations(module), str(RUNNER), "exec"), namespace)
    find_candidate = namespace["find_latest_candidate"]
    candles = [{"index": i} for i in range(5)]

    eligible_setup_ends.add(2)
    first = find_candidate(candles, SYMBOL)
    assert first["trigger_time"] == 100
    assert first["direction"] == "BUY"

    eligible_setup_ends.add(3)
    second = find_candidate(candles, SYMBOL)
    assert second["trigger_time"] == 200
    assert second["direction"] == "SELL"

    eligible_setup_ends.remove(3)
    third = find_candidate(candles, SYMBOL)
    assert third["trigger_time"] == 100
    assert third["direction"] == "BUY"
