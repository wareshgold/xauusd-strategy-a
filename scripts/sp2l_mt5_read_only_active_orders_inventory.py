"""Read-only inventory of active XAUUSD.ecn orders on the existing Otet demo terminal.

This utility never reads order history and never places, modifies, cancels, or
closes trades. It reports all active orders for the configured symbol without
filtering by magic or order type, so mismatched metadata remains visible.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EXPECTED_SERVER = "OtetGroup-MT5"
EXPECTED_TERMINAL_DIR = r"C:\Program Files\Otet Group MT5 Terminal"
SYMBOL = "XAUUSD.ecn"


class InventoryAbort(RuntimeError):
    """Raised when an environment or data-integrity safety check fails."""


def _now() -> dict[str, str]:
    return {
        "local": datetime.now().astimezone().isoformat(),
        "utc": datetime.now(timezone.utc).isoformat(),
    }


def _masked_login(value: Any) -> str:
    login = str(value or "")
    if not login:
        return "UNAVAILABLE"
    return ("*" * max(0, len(login) - 4)) + login[-4:]


def _order_type_name(mt5: Any, value: Any) -> str:
    try:
        numeric = int(value)
    except (TypeError, ValueError):
        return "UNKNOWN"
    names = (
        "ORDER_TYPE_BUY",
        "ORDER_TYPE_SELL",
        "ORDER_TYPE_BUY_LIMIT",
        "ORDER_TYPE_SELL_LIMIT",
        "ORDER_TYPE_BUY_STOP",
        "ORDER_TYPE_SELL_STOP",
        "ORDER_TYPE_BUY_STOP_LIMIT",
        "ORDER_TYPE_SELL_STOP_LIMIT",
    )
    for name in names:
        constant = getattr(mt5, name, None)
        if constant is not None and int(constant) == numeric:
            return name.removeprefix("ORDER_TYPE_")
    return f"UNKNOWN_{numeric}"


def _utc_epoch(value: Any) -> str | None:
    try:
        numeric = int(value)
        if numeric <= 0:
            return None
        return datetime.fromtimestamp(numeric, tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _verify_existing_demo_terminal(mt5: Any) -> dict[str, Any]:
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
        raise InventoryAbort(
            f"Could not verify exact terminal process path: {type(exc).__name__}"
        ) from exc

    if process_check.returncode != 0:
        raise InventoryAbort("Could not inspect terminal process paths")

    running_paths = {
        os.path.normcase(os.path.normpath(line.strip()))
        for line in process_check.stdout.splitlines()
        if line.strip()
    }
    expected_normalized = os.path.normcase(os.path.normpath(expected_exe))
    if expected_normalized not in running_paths:
        raise InventoryAbort(
            "Expected Otet terminal executable is not already running; "
            "refusing to initialize or launch another terminal"
        )

    if not mt5.initialize(path=expected_exe):
        try:
            error = mt5.last_error()
        except Exception as exc:
            error = f"last_error_capture_failed:{type(exc).__name__}"
        raise InventoryAbort(f"MT5 initialize failed; last_error={error!r}")

    terminal = mt5.terminal_info()
    account = mt5.account_info()
    if terminal is None or account is None:
        raise InventoryAbort("terminal_info/account_info unavailable after initialize")

    actual_path = str(getattr(terminal, "path", "") or "")
    expected_dir = os.path.normcase(os.path.normpath(EXPECTED_TERMINAL_DIR))
    actual_dir = os.path.normcase(os.path.normpath(actual_path))
    if actual_dir != expected_dir:
        raise InventoryAbort("Connected terminal path mismatch")

    server = str(getattr(account, "server", "") or "")
    if server != EXPECTED_SERVER:
        raise InventoryAbort(f"Unexpected account server: {server!r}")

    trade_mode = getattr(account, "trade_mode", None)
    demo_mode = getattr(mt5, "ACCOUNT_TRADE_MODE_DEMO", object())
    if trade_mode != demo_mode:
        raise InventoryAbort("Connected account is not verified as a demo account")

    return {
        "server": server,
        "account_demo": True,
        "account_login_masked": _masked_login(getattr(account, "login", None)),
        "terminal_path_verified": True,
        "terminal_build": getattr(terminal, "build", None),
        "python_version": sys.version.split()[0],
        "mt5_package_version": getattr(mt5, "__version__", "unavailable"),
    }


def collect_inventory(mt5: Any) -> dict[str, Any]:
    """Collect all active orders for SYMBOL, regardless of magic or order type."""
    started_at = _now()
    environment = _verify_existing_demo_terminal(mt5)

    try:
        rows = mt5.orders_get(symbol=SYMBOL)
    except Exception as exc:
        raise InventoryAbort(f"orders_get raised {type(exc).__name__}") from exc

    # None means the API query failed; never misreport it as an empty inventory.
    if rows is None:
        try:
            error = mt5.last_error()
        except Exception as exc:
            error = f"last_error_capture_failed:{type(exc).__name__}"
        raise InventoryAbort(f"orders_get returned None; last_error={error!r}")

    orders = []
    for row in rows:
        try:
            ticket = int(getattr(row, "ticket"))
            magic = int(getattr(row, "magic", 0) or 0)
            current_volume = getattr(row, "volume_current", None)
            if current_volume is None:
                current_volume = getattr(row, "volume_initial", 0.0)
            volume = float(current_volume or 0.0)
            order_type = int(getattr(row, "type"))
            symbol = str(getattr(row, "symbol", "") or "")
            setup_time = getattr(row, "time_setup", None)
            setup_time_msc = getattr(row, "time_setup_msc", None)
        except (AttributeError, TypeError, ValueError) as exc:
            raise InventoryAbort(
                f"Active order row could not be normalized: {type(exc).__name__}"
            ) from exc

        orders.append(
            {
                "ticket": ticket,
                "symbol": symbol,
                "type": order_type,
                "type_name": _order_type_name(mt5, order_type),
                "magic": magic,
                "volume": volume,
                "time_setup_epoch": int(setup_time) if setup_time is not None else None,
                "time_setup_utc": _utc_epoch(setup_time),
                "time_setup_msc": int(setup_time_msc) if setup_time_msc is not None else None,
            }
        )

    orders.sort(key=lambda item: (item["symbol"], item["magic"], item["type"], item["ticket"]))
    type_counts = Counter(item["type_name"] for item in orders)
    magic_counts = Counter(str(item["magic"]) for item in orders)

    return {
        "protocol": "MT5_READ_ONLY_ACTIVE_ORDERS_INVENTORY_20261130",
        "started_at": started_at,
        "finished_at": _now(),
        "environment": environment,
        "symbol_filter": SYMBOL,
        "filter_magic": None,
        "filter_order_type": None,
        "active_order_count": len(orders),
        "counts_by_type": dict(sorted(type_counts.items())),
        "counts_by_magic": dict(sorted(magic_counts.items())),
        "orders": orders,
        "read_only": True,
        "history_queries_invoked": False,
        "trade_operations_invoked": False,
    }


def write_immutable_evidence(payload: dict[str, Any]) -> tuple[Path, str]:
    repo_root = Path(__file__).resolve().parents[1]
    output_dir = repo_root / "research" / "collector_active_pending" / "inventory_runs"
    output_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    evidence_path = output_dir / f"mt5_active_orders_inventory_{stamp}.json"
    manifest_path = evidence_path.with_suffix(".json.sha256")
    raw = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()

    with evidence_path.open("xb") as handle:
        handle.write(raw)
    with manifest_path.open("x", encoding="ascii", newline="\n") as handle:
        handle.write(f"{digest}  {evidence_path.name}\n")

    return evidence_path, digest


def main() -> int:
    try:
        import MetaTrader5 as mt5
    except Exception as exc:
        print(f"INVENTORY_ABORT=MetaTrader5 import failed: {type(exc).__name__}")
        return 2

    try:
        payload = collect_inventory(mt5)
        evidence_path, digest = write_immutable_evidence(payload)
        print(json.dumps(payload, indent=2, sort_keys=True))
        print(f"EVIDENCE_JSON={evidence_path}")
        print(f"EVIDENCE_SHA256={digest}")
        print("INVENTORY_STATUS=SUCCESS")
        return 0
    except InventoryAbort as exc:
        print(f"INVENTORY_ABORT={exc}")
        return 3
    except Exception as exc:
        print(f"INVENTORY_ERROR={type(exc).__name__}: {exc}")
        return 4
    finally:
        # Disconnect this Python API session only; do not stop the terminal.
        try:
            mt5.shutdown()
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
