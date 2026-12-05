"""Tests for durable V3.1 deal-notification outbox behavior."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from sp2l_deal_notification_outbox import (
    DealNotificationOutbox,
    lifecycle_event_is_logged,
)


class DealNotificationOutboxTests(unittest.TestCase):
    def test_enqueue_is_persisted_and_survives_reload(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "outbox.json"
            first = DealNotificationOutbox(path)
            self.assertTrue(first.enqueue(
                64045947, message="<b>Deal 64045947</b>", symbol="XAUUSD.ecn",
                deal_time=1796420160, order=67462265, position=67462265,
            ))
            reloaded = DealNotificationOutbox(path)
            self.assertEqual(len(reloaded), 1)
            self.assertEqual(reloaded.pending_items()[0]["message"], "<b>Deal 64045947</b>")

    def test_lifecycle_event_payload_survives_reload(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "outbox.json"
            event = {
                "event": "TELEGRAM_DEAL_LIFECYCLE",
                "deal": 101,
                "symbol": "XAUUSD.ecn",
                "telegram": {"success": False, "detail": "PENDING_DURABLE_OUTBOX"},
            }
            first = DealNotificationOutbox(path)
            first.enqueue(
                101, message="message", symbol="XAUUSD.ecn",
                deal_time=10, order=201, position=301,
                lifecycle_event=event,
            )
            reloaded = DealNotificationOutbox(path)
            self.assertEqual(reloaded.pending_items()[0]["lifecycle_event"], event)

    def test_duplicate_enqueue_does_not_replace_original_message(self):
        with tempfile.TemporaryDirectory() as directory:
            outbox = DealNotificationOutbox(Path(directory) / "outbox.json")
            self.assertTrue(outbox.enqueue(
                101, message="original", symbol="XAUUSD.ecn",
                deal_time=10, order=201, position=301,
            ))
            self.assertFalse(outbox.enqueue(
                101, message="replacement", symbol="XAUUSD.ecn",
                deal_time=11, order=202, position=302,
            ))
            self.assertEqual(outbox.pending_items()[0]["message"], "original")

    def test_pending_items_are_ordered_by_deal_time_then_ticket(self):
        with tempfile.TemporaryDirectory() as directory:
            outbox = DealNotificationOutbox(Path(directory) / "outbox.json")
            for ticket, deal_time in ((12, 20), (11, 10), (10, 10)):
                outbox.enqueue(
                    ticket, message=str(ticket), symbol="XAUUSD.ecn",
                    deal_time=deal_time, order=0, position=0,
                )
            self.assertEqual([x["deal"] for x in outbox.pending_items()], [10, 11, 12])

    def test_mark_delivered_is_persisted(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "outbox.json"
            outbox = DealNotificationOutbox(path)
            outbox.enqueue(
                101, message="message", symbol="XAUUSD.ecn",
                deal_time=10, order=201, position=301,
            )
            self.assertTrue(outbox.mark_delivered(101))
            self.assertFalse(outbox.mark_delivered(101))
            self.assertEqual(len(DealNotificationOutbox(path)), 0)

    def test_corrupt_or_unknown_schema_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "outbox.json"
            path.write_text(json.dumps({"schema_version": 99, "pending": {}}), encoding="utf-8")
            with self.assertRaises(RuntimeError):
                DealNotificationOutbox(path)

    def test_lifecycle_journal_lookup_ignores_malformed_lines(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            path.write_text(
                "{not-json}\\n"
                + json.dumps({"event": "TELEGRAM_DEAL_LIFECYCLE", "deal": "bad"}) + "\\n"
                + json.dumps({"event": "OTHER_EVENT", "deal": 101}) + "\\n"
                + json.dumps({"event": "TELEGRAM_DEAL_LIFECYCLE", "deal": 101}) + "\\n",
                encoding="utf-8",
            )
            self.assertTrue(lifecycle_event_is_logged(path, 101))
            self.assertFalse(lifecycle_event_is_logged(path, 102))

    def test_lifecycle_journal_lookup_handles_missing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.jsonl"
            self.assertFalse(lifecycle_event_is_logged(path, 101))

    def test_invalid_pending_item_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "outbox.json"
            path.write_text(json.dumps({
                "schema_version": 2,
                "pending": {"101": {"message": "", "symbol": "XAUUSD.ecn"}},
            }), encoding="utf-8")
            with self.assertRaises(RuntimeError):
                DealNotificationOutbox(path)


if __name__ == "__main__":
    unittest.main()
