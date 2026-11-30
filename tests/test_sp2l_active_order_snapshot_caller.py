"""Structural caller tests for same-poll active-order snapshot propagation.

The runner module is parsed rather than imported so these tests never load MT5,
initialize a terminal, or execute the forward-runner entry point.
"""
import ast
from pathlib import Path


RUNNER_PATH = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "run_sp2l_v3_1_xauusd_forward_test.py"
)
RUNNER_TREE = ast.parse(RUNNER_PATH.read_text(encoding="utf-8"))
FUNCTIONS = {
    node.name: node
    for node in RUNNER_TREE.body
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
}


def _calls(node, attribute):
    return [
        child
        for child in ast.walk(node)
        if isinstance(child, ast.Call)
        and isinstance(child.func, ast.Attribute)
        and child.func.attr == attribute
    ]


def _top_level_call_index(function, attribute):
    for index, statement in enumerate(function.body):
        if any(
            isinstance(child, ast.Call)
            and isinstance(child.func, ast.Attribute)
            and child.func.attr == attribute
            for child in ast.walk(statement)
        ):
            return index
    raise AssertionError(f"call .{attribute}() not found")


def test_pending_callback_resets_snapshot_before_querying_mt5():
    function = FUNCTIONS["_run_scoped_pending_lifecycle"]
    reset_index = _top_level_call_index(function, "begin_poll")
    query_index = next(
        index
        for index, statement in enumerate(function.body)
        if any(
            isinstance(child, ast.Call)
            and isinstance(child.func, ast.Attribute)
            and child.func.attr == "orders_get"
            for child in ast.walk(statement)
        )
    )
    assert reset_index < query_index


def test_exception_and_none_paths_return_without_publishing_snapshot():
    function = FUNCTIONS["_run_scoped_pending_lifecycle"]
    publish_index = _top_level_call_index(function, "publish")
    try_statement = next(
        statement for statement in function.body if isinstance(statement, ast.Try)
    )
    assert try_statement.handlers
    assert any(isinstance(node, ast.Return) for node in ast.walk(try_statement.handlers[0]))
    none_guard = next(
        statement
        for statement in function.body
        if isinstance(statement, ast.If)
        and isinstance(statement.test, ast.Compare)
        and isinstance(statement.test.left, ast.Name)
        and statement.test.left.id == "active_snapshot"
    )
    assert any(isinstance(node, ast.Return) for node in ast.walk(none_guard))
    assert function.body.index(none_guard) < publish_index


def test_success_path_publishes_snapshot_with_ownership_filters():
    function = FUNCTIONS["_run_scoped_pending_lifecycle"]
    publish_calls = _calls(function, "publish")
    assert len(publish_calls) == 1
    keywords = {keyword.arg: keyword.value for keyword in publish_calls[0].keywords}
    assert set(keywords) == {
        "symbol", "magic", "buy_limit_type", "sell_limit_type"
    }
    assert isinstance(keywords["symbol"], ast.Name)
    assert keywords["symbol"].id == "symbol"
    assert isinstance(keywords["magic"], ast.Name)
    assert keywords["magic"].id == "magic"


def test_symbol_callback_consumes_once_and_passes_ids_to_collector():
    function = FUNCTIONS["_run_scoped_symbol_lifecycle"]
    consume_index = _top_level_call_index(function, "consume")
    early_return_index = next(
        index
        for index, statement in enumerate(function.body)
        if isinstance(statement, ast.If)
        and any(isinstance(node, ast.Return) for node in ast.walk(statement))
    )
    assert consume_index < early_return_index
    collector_calls = [
        call
        for call in ast.walk(function)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Name)
        and call.func.id == "collect_tracked_deals"
    ]
    assert len(collector_calls) == 1
    active_arg = next(
        keyword.value
        for keyword in collector_calls[0].keywords
        if keyword.arg == "active_order_ids"
    )
    assert isinstance(active_arg, ast.Name)
    assert active_arg.id == "active_order_ids"
