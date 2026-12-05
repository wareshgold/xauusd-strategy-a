"""Durable, at-least-once outbox for V3.1 deal Telegram notifications.

Only already-observed, runner-owned deal notifications are persisted here.
This does not restore trading state or broaden broker-history eligibility.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any
from types import SimpleNamespace


class DealNotificationOutbox:
    SCHEMA_VERSION = 2

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._pending: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            self._pending = {}
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise RuntimeError(
                f"deal notification outbox is unreadable: {self.path}"
            ) from exc
        if not isinstance(payload, dict) or payload.get("schema_version") != self.SCHEMA_VERSION:
            raise RuntimeError("deal notification outbox schema is invalid")
        pending = payload.get("pending")
        if not isinstance(pending, dict):
            raise RuntimeError("deal notification outbox pending map is invalid")

        normalized: dict[str, dict[str, Any]] = {}
        for raw_ticket, raw_item in pending.items():
            try:
                ticket = int(raw_ticket)
            except (TypeError, ValueError) as exc:
                raise RuntimeError("deal notification outbox contains an invalid ticket") from exc
            if ticket <= 0 or not isinstance(raw_item, dict):
                raise RuntimeError("deal notification outbox contains an invalid item")
            message = raw_item.get("message")
            symbol = raw_item.get("symbol")
            if not isinstance(message, str) or not message or not isinstance(symbol, str) or not symbol:
                raise RuntimeError(f"deal notification outbox item {ticket} is incomplete")
            try:
                deal_time = int(raw_item.get("deal_time", 0) or 0)
                order = int(raw_item.get("order", 0) or 0)
                position = int(raw_item.get("position", 0) or 0)
            except (TypeError, ValueError) as exc:
                raise RuntimeError(f"deal notification outbox item {ticket} has invalid metadata") from exc
            lifecycle_event = raw_item.get("lifecycle_event")
            if lifecycle_event is not None and not isinstance(lifecycle_event, dict):
                raise RuntimeError(f"deal notification outbox item {ticket} has invalid lifecycle event")
            normalized[str(ticket)] = {
                "deal": ticket,
                "symbol": symbol,
                "deal_time": deal_time,
                "order": order,
                "position": position,
                "message": message,
                "lifecycle_event": lifecycle_event,
            }
        self._pending = normalized

    def _persist(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"schema_version": self.SCHEMA_VERSION, "pending": self._pending}
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", newline="\n",
                dir=str(self.path.parent), prefix=f"{self.path.name}.",
                suffix=".tmp", delete=False,
            ) as handle:
                temp_path = Path(handle.name)
                json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(str(temp_path), str(self.path))
        except Exception:
            if temp_path is not None:
                try:
                    temp_path.unlink(missing_ok=True)
                except OSError:
                    pass
            raise

    def enqueue(
        self, ticket: int, *, message: str, symbol: str,
        deal_time: int, order: int, position: int,
        lifecycle_event: dict[str, Any] | None = None,
    ) -> bool:
        key = str(int(ticket))
        if int(ticket) <= 0:
            raise ValueError("deal ticket must be positive")
        if not isinstance(message, str) or not message:
            raise ValueError("deal notification message must be non-empty")
        if not isinstance(symbol, str) or not symbol:
            raise ValueError("deal notification symbol must be non-empty")
        if lifecycle_event is not None and not isinstance(lifecycle_event, dict):
            raise ValueError("lifecycle_event must be a dictionary or None")
        if key in self._pending:
            return False
        self._pending[key] = {
            "deal": int(ticket), "symbol": symbol,
            "deal_time": int(deal_time or 0), "order": int(order or 0),
            "position": int(position or 0), "message": message,
            "lifecycle_event": lifecycle_event,
        }
        try:
            self._persist()
        except Exception:
            self._pending.pop(key, None)
            raise
        return True

    def pending_items(self) -> list[dict[str, Any]]:
        return sorted(
            (dict(item) for item in self._pending.values()),
            key=lambda item: (int(item["deal_time"]), int(item["deal"])),
        )

    def get_pending(self, ticket: int) -> dict[str, Any] | None:
        """Return a copy of the durable item for a ticket, if it is queued."""
        item = self._pending.get(str(int(ticket)))
        return dict(item) if item is not None else None

    def mark_delivered(self, ticket: int) -> bool:
        key = str(int(ticket))
        item = self._pending.pop(key, None)
        if item is None:
            return False
        try:
            self._persist()
        except Exception:
            self._pending[key] = item
            raise
        return True

    def __len__(self) -> int:
        return len(self._pending)



def _attempt_notification_send(send_message, message: str):
    """Convert transport exceptions into retryable delivery failures."""
    try:
        return send_message(message)
    except Exception as exc:
        return SimpleNamespace(
            success=False,
            detail=f"{type(exc).__name__}: {exc}",
        )


def enqueue_and_deliver_notification(
    outbox: DealNotificationOutbox,
    ticket: int,
    *,
    message: str,
    symbol: str,
    deal_time: int,
    order: int,
    position: int,
    lifecycle_event: dict[str, Any],
    first_observation: bool,
    send_message,
    log_event,
    save_state,
    state: dict[str, Any],
    version: str,
    event_exists=None,
) -> bool:
    """Run the production path for one newly observed deal notification."""
    outbox.enqueue(
        ticket, message=message, symbol=symbol, deal_time=deal_time,
        order=order, position=position, lifecycle_event=lifecycle_event,
    )
    # A duplicate enqueue must deliver the original durable payload, never a
    # newly rendered message or audit record for the same broker deal ticket.
    item = outbox.get_pending(ticket)
    if item is None:
        raise RuntimeError(f"deal notification {int(ticket)} is not pending after enqueue")
    message = item["message"]
    symbol = item["symbol"]
    position = int(item["position"])
    lifecycle_event = item.get("lifecycle_event") or lifecycle_event

    # The durable journal is authoritative. In-memory observation can outlive
    # a failed journal append, so use it when the caller provides a lookup.
    should_log_event = bool(first_observation)
    if event_exists is not None:
        should_log_event = not event_exists(int(ticket))
    result = _attempt_notification_send(send_message, message)
    delivered = bool(getattr(result, "success", False))
    if should_log_event:
        observed_event = dict(lifecycle_event)
        observed_event["telegram"] = {
            "success": delivered, "detail": getattr(result, "detail", None)
        }
        log_event(observed_event)
    if delivered:
        # A failed local delete can cause a duplicate on restart: at-least-once.
        outbox.mark_delivered(ticket)
        state.setdefault("deals", set()).add(int(ticket))
        if not first_observation:
            log_event({
                "event": "TELEGRAM_DEAL_NOTIFICATION_DELIVERED",
                "version": version, "symbol": str(symbol),
                "deal": int(ticket), "position": int(position),
                "canonical": False,
            })
    save_state(state)
    return delivered


def lifecycle_event_is_logged(events_path: str | Path, ticket: int) -> bool:
    """Return whether the append-only journal already contains this deal event."""
    path = Path(events_path)
    if not path.exists():
        return False
    target = int(ticket)
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(event, dict) or event.get("event") != "TELEGRAM_DEAL_LIFECYCLE":
                continue
            try:
                event_ticket = int(event.get("deal", 0) or 0)
            except (TypeError, ValueError):
                continue
            if event_ticket == target:
                return True
    return False



def retry_pending_notifications(
    outbox: DealNotificationOutbox,
    *,
    symbol: str,
    send_message,
    event_exists,
    log_event,
    save_state,
    state: dict[str, Any],
    version: str,
) -> bool:
    """Retry queued messages and repair missing lifecycle audit events."""
    for item in outbox.pending_items():
        if item["symbol"] != str(symbol):
            continue
        ticket = int(item["deal"])
        lifecycle_event = item.get("lifecycle_event")
        result = _attempt_notification_send(send_message, item["message"])
        delivered = bool(getattr(result, "success", False))
        if lifecycle_event and not event_exists(ticket):
            recovered_event = dict(lifecycle_event)
            recovered_event["telegram"] = {
                "success": delivered,
                "detail": getattr(result, "detail", None),
                "recovered_from_durable_outbox": True,
            }
            log_event(recovered_event)
        if not delivered:
            return False
        outbox.mark_delivered(ticket)
        state.setdefault("deals", set()).add(ticket)
        log_event({
            "event": "TELEGRAM_DEAL_NOTIFICATION_DELIVERED",
            "version": version,
            "symbol": str(symbol),
            "deal": ticket,
            "order": int(item["order"]),
            "position": int(item["position"]),
            "recovered_from_durable_outbox": True,
            "canonical": False,
        })
        save_state(state)
    return True
