"""Bounded read-only probe for an already-active SP2L demo BUY_LIMIT.

This utility never places, modifies, cancels, or closes an order. It only
attaches to an already-running MT5 terminal and reads account/terminal
metadata, active orders, order history, and last_error().
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EXPECTED_SERVER = "OtetGroup-MT5"
EXPECTED_TERMINAL_DIR = r"C:\Program Files\Otet Group MT5 Terminal"
SYMBOL = "XAUUSD.ecn"
MAGIC = 26092301
MAX_SAMPLES = 3
SAMPLE_INTERVAL_SECONDS = 3


class ProbeAbort(RuntimeError):
    pass


def _now() -> dict[str, str]:
    return {
        "local": datetime.now().astimezone().isoformat(),
        "utc": datetime.now(timezone.utc).isoformat(),
    }


def _last_error(mt5: Any) -> Any:
    try:
        value = mt5.last_error()
        return list(value) if isinstance(value, tuple) else repr(value)
    except Exception as exc:  # diagnostics must not hide the primary result
        return {"capture_exception": type(exc).__name__}


def _active_orders(mt5: Any) -> list[Any]:
    try:
        rows = mt5.orders_get(symbol=SYMBOL)
    except Exception as exc:
        error = _last_error(mt5)
        raise ProbeAbort(
            f"orders_get raised {type(exc).__name__}; last_error={error!r}"
        ) from exc
    if rows is None:
        error = _last_error(mt5)
        raise ProbeAbort(f"orders_get returned None; last_error={error!r}")
    return list(rows)


def _owned_order_ids(rows: list[Any]) -> set[int]:
    result = set()
    for row in rows:
        try:
            if (
                str(getattr(row, "symbol", "") or "") == SYMBOL
                and int(getattr(row, "magic", 0) or 0) == MAGIC
            ):
                ticket = int(getattr(row, "ticket", 0) or 0)
                if ticket > 0:
                    result.add(ticket)
        except (TypeError, ValueError):
            continue
    return result


def _history_sample(mt5: Any, ticket: int) -> dict[str, Any]:
    sampled_at = _now()
    try:
        rows = mt5.history_orders_get(ticket=ticket)
    except Exception as exc:
        # Capture immediately after the failed API call.
        error = _last_error(mt5)
        return {
            "sampled_at": sampled_at,
            "classification": "QUERY_EXCEPTION",
            "exception_type": type(exc).__name__,
            "last_error": error,
        }

    # Capture immediately after the API call, before any other MT5 operation.
    error = _last_error(mt5)
    if rows is None:
        classification = "RESULT_NONE"
        row_count = None
        ticket_present = None
    else:
        materialized = list(rows)
        row_count = len(materialized)
        ticket_present = any(
            int(getattr(row, "ticket", 0) or 0) == ticket
            for row in materialized
        )
        classification = "RESULT_ROWS" if materialized else "RESULT_EMPTY"

    return {
        "sampled_at": sampled_at,
        "classification": classification,
        "row_count": row_count,
        "requested_ticket_present": ticket_present,
        "last_error": error,
    }


def _verify_existing_terminal(mt5: Any) -> dict[str, Any]:
    # Verify the exact terminal executable is already running before attaching.
    # This avoids attaching to or launching a different/default terminal.
    expected_exe = os.path.join(EXPECTED_TERMINAL_DIR, "terminal64.exe")
    try:
        process_check = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "Get-CimInstance Win32_Process -Filter \"Name='terminal64.exe'\" "
                "| Select-Object -ExpandProperty ExecutablePath",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
    except Exception as exc:
        raise ProbeAbort(
            f"Could not verify exact terminal process path: {type(exc).__name__}"
        ) from exc
    if process_check.returncode != 0:
        raise ProbeAbort("Could not inspect terminal process paths")
    running_paths = {
        os.path.normcase(os.path.normpath(line.strip()))
        for line in process_check.stdout.splitlines()
        if line.strip()
    }
    expected_normalized = os.path.normcase(os.path.normpath(expected_exe))
    if expected_normalized not in running_paths:
        raise ProbeAbort(
            "The expected Otet terminal executable is not already running; "
            "refusing to initialize or launch another terminal"
        )

    if not mt5.initialize(path=expected_exe):
        raise ProbeAbort(f"MT5 initialize failed; last_error={_last_error(mt5)!r}")

    terminal = mt5.terminal_info()
    account = mt5.account_info()
    if terminal is None or account is None:
        raise ProbeAbort("terminal_info/account_info unavailable after initialize")

    actual_path = str(getattr(terminal, "path", "") or "")
    expected = os.path.normcase(os.path.normpath(EXPECTED_TERMINAL_DIR))
    actual = os.path.normcase(os.path.normpath(actual_path))
    if actual != expected:
        raise ProbeAbort(
            "Connected terminal path mismatch; refusing to query another terminal"
        )

    server = str(getattr(account, "server", "") or "")
    if server != EXPECTED_SERVER:
        raise ProbeAbort(f"Unexpected account server: {server!r}")

    trade_mode = getattr(account, "trade_mode", None)
    demo_mode = getattr(mt5, "ACCOUNT_TRADE_MODE_DEMO", object())
    if trade_mode != demo_mode:
        raise ProbeAbort("Connected account is not verified as a demo account")

    login = str(getattr(account, "login", "") or "")
    masked_login = ("*" * max(0, len(login) - 4) + login[-4:]) if login else "UNAVAILABLE"

    return {
        "server": server,
        "account_demo": True,
        "account_login_masked": masked_login,
        "terminal_path_verified": True,
        "terminal_build": getattr(terminal, "build", None),
        "python_version": sys.version.split()[0],
        "mt5_package_version": getattr(mt5, "__version__", "unavailable"),
    }


def run_probe(mt5: Any) -> dict[str, Any]:
    metadata = _verify_existing_terminal(mt5)
    buy_limit_type = getattr(mt5, "ORDER_TYPE_BUY_LIMIT", None)
    if buy_limit_type is None:
        raise ProbeAbort("MT5 BUY_LIMIT constant is unavailable")

    initial_rows = _active_orders(mt5)
    candidates = [
        row for row in initial_rows
        if (
            str(getattr(row, "symbol", "") or "") == SYMBOL
            and int(getattr(row, "magic", 0) or 0) == MAGIC
            and int(getattr(row, "type", -1)) == int(buy_limit_type)
            and int(getattr(row, "ticket", 0) or 0) > 0
        )
    ]
    if len(candidates) != 1:
        raise ProbeAbort(
            "Expected exactly one active BUY_LIMIT for the configured symbol/magic; "
            f"found {len(candidates)}. No history probe was run."
        )

    ticket = int(getattr(candidates[0], "ticket"))
    result: dict[str, Any] = {
        "protocol": "MT5_READ_ONLY_ACTIVE_PENDING_PROBE_20261130",
        "started_at": _now(),
        "environment": metadata,
        "symbol": SYMBOL,
        "magic": MAGIC,
        "order_ticket": ticket,
        "order_type": "BUY_LIMIT",
        "samples": [],
        "terminal_status": None,
        "read_only": True,
        "trade_operations_invoked": False,
    }

    for sample_index in range(1, MAX_SAMPLES + 1):
        before_rows = _active_orders(mt5)
        before_ids = _owned_order_ids(before_rows)
        before_present = ticket in before_ids

        sample: dict[str, Any] = {
            "sample_index": sample_index,
            "sampled_at": _now(),
            "active_before_history_query": before_present,
        }

        # Query the same ticket even if it has naturally disappeared since the
        # prior poll; that transition is the observation of interest.
        sample["history"] = _history_sample(mt5, ticket)

        after_rows = _active_orders(mt5)
        after_ids = _owned_order_ids(after_rows)
        after_present = ticket in after_ids
        sample["active_after_history_query"] = after_present
        result["samples"].append(sample)

        if not after_present:
            if before_present:
                # The post-query snapshot confirms a natural transition out of
                # the active set. Make one additional history query now that
                # the ticket is no longer active.
                sample["history_after_active_disappearance"] = _history_sample(
                    mt5, ticket
                )
                result["terminal_status"] = "ORDER_NO_LONGER_ACTIVE_DURING_PROBE"
            else:
                # It had already disappeared before this sample; this sample's
                # history query is therefore the post-transition observation.
                result["terminal_status"] = "ORDER_ALREADY_NOT_ACTIVE_AT_SAMPLE"
            break

        result["terminal_status"] = "ORDER_REMAINED_ACTIVE_THROUGH_SAMPLES"
        if sample_index < MAX_SAMPLES:
            time.sleep(SAMPLE_INTERVAL_SECONDS)

    result["finished_at"] = _now()
    return result


def _write_immutable_evidence(payload: dict[str, Any]) -> tuple[Path, str]:
    repo_root = Path(__file__).resolve().parents[1]
    output_dir = (
        repo_root
        / "research"
        / "collector_active_pending"
        / "probe_runs"
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    evidence_path = output_dir / f"mt5_read_only_probe_{stamp}.json"
    manifest_path = evidence_path.with_suffix(".json.sha256")
    raw = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()

    # Exclusive creation prevents accidental overwrite of prior evidence.
    with evidence_path.open("xb") as handle:
        handle.write(raw)
    with manifest_path.open("x", encoding="ascii", newline="\n") as handle:
        handle.write(f"{digest}  {evidence_path.name}\n")

    return evidence_path, digest


def main() -> int:
    try:
        import MetaTrader5 as mt5
    except Exception as exc:
        print(f"PROBE_ABORT=MetaTrader5 import failed: {type(exc).__name__}")
        return 2

    initialized = False
    try:
        payload = run_probe(mt5)
        initialized = True
        evidence_path, digest = _write_immutable_evidence(payload)
        print(json.dumps(payload, indent=2, sort_keys=True))
        print(f"EVIDENCE_JSON={evidence_path}")
        print(f"EVIDENCE_SHA256={digest}")
        print(f"PROBE_STATUS={payload['terminal_status']}")
        return 0
    except ProbeAbort as exc:
        print(f"PROBE_ABORT={exc}")
        return 3
    except Exception as exc:
        print(f"PROBE_ERROR={type(exc).__name__}: {exc}")
        return 4
    finally:
        # Disconnects this Python API session only; it does not stop the terminal.
        try:
            mt5.shutdown()
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
