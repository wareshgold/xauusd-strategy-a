"""Tests for durable V3.1 deal-notification outbox behavior."""
from __future__ import annotations

import ast
import json
import tempfile
import unittest
from pathlib import Path

from sp2l_deal_notification_outbox import (
    DealNotificationOutbox,
    enqueue_and_deliver_notification,
    lifecycle_event_is_logged,
    retry_pending_notifications,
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

    def test_delivery_uses_original_persisted_message_for_duplicate_ticket(self):
        with tempfile.TemporaryDirectory() as directory:
            outbox = DealNotificationOutbox(Path(directory) / "outbox.json")
            original_event = {
                "event": "TELEGRAM_DEAL_LIFECYCLE", "deal": 111,
                "symbol": "XAUUSD.ecn", "source": "original",
            }
            outbox.enqueue(
                111, message="original durable body", symbol="XAUUSD.ecn",
                deal_time=10, order=211, position=311,
                lifecycle_event=original_event,
            )
            sent = []
            logged = []
            delivered = enqueue_and_deliver_notification(
                outbox, 111, message="replacement body", symbol="EURUSD",
                deal_time=99, order=299, position=399,
                lifecycle_event={"event": "WRONG_REPLACEMENT_EVENT", "deal": 111},
                first_observation=True,
                send_message=lambda body: (
                    sent.append(body)
                    or type("Result", (), {"success": True, "detail": "accepted"})()
                ),
                log_event=logged.append, save_state=lambda state: None,
                state={"deals": set()}, version="TEST",
                event_exists=lambda ticket: False,
            )
            self.assertTrue(delivered)
            self.assertEqual(sent, ["original durable body"])
            self.assertEqual(logged[0]["source"], "original")
            self.assertEqual(logged[0]["symbol"], "XAUUSD.ecn")

    def test_enqueue_persistence_failure_prevents_external_send(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "outbox.json"
            outbox = DealNotificationOutbox(path)
            sent = []
            outbox._persist = lambda: (_ for _ in ()).throw(
                OSError("simulated enqueue disk failure")
            )
            with self.assertRaisesRegex(OSError, "enqueue disk failure"):
                enqueue_and_deliver_notification(
                    outbox, 112, message="must not send", symbol="XAUUSD.ecn",
                    deal_time=10, order=212, position=312,
                    lifecycle_event={"event": "TELEGRAM_DEAL_LIFECYCLE", "deal": 112},
                    first_observation=True,
                    send_message=lambda body: sent.append(body),
                    log_event=lambda event: None, save_state=lambda state: None,
                    state={"deals": set()}, version="TEST",
                )
            self.assertEqual(sent, [])
            self.assertEqual(len(outbox), 0)
            self.assertFalse(path.exists())

    def test_retry_journal_write_failure_keeps_item_and_recovery_can_duplicate(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "outbox.json"
            outbox = DealNotificationOutbox(path)
            audit = {
                "event": "TELEGRAM_DEAL_LIFECYCLE", "deal": 113,
                "symbol": "XAUUSD.ecn",
            }
            outbox.enqueue(
                113, message="accepted before audit failure", symbol="XAUUSD.ecn",
                deal_time=10, order=213, position=313, lifecycle_event=audit,
            )
            accepted = []
            state = {"deals": set()}

            def accepted_send(body):
                accepted.append(body)
                return type("Result", (), {"success": True, "detail": "accepted"})()

            with self.assertRaisesRegex(OSError, "journal append failure"):
                retry_pending_notifications(
                    outbox, symbol="XAUUSD.ecn", send_message=accepted_send,
                    event_exists=lambda ticket: False,
                    log_event=lambda event: (_ for _ in ()).throw(
                        OSError("journal append failure")
                    ),
                    save_state=lambda value: None, state=state, version="TEST",
                )
            self.assertEqual(len(DealNotificationOutbox(path)), 1)
            self.assertEqual(state["deals"], set())

            # A fresh process retries because no durable lifecycle audit exists.
            restarted = DealNotificationOutbox(path)
            logged = []
            self.assertTrue(retry_pending_notifications(
                restarted, symbol="XAUUSD.ecn", send_message=accepted_send,
                event_exists=lambda ticket: False,
                log_event=logged.append, save_state=lambda value: None,
                state=state, version="TEST",
            ))
            self.assertEqual(accepted, [
                "accepted before audit failure", "accepted before audit failure",
            ])
            self.assertEqual(len(restarted), 0)
            self.assertEqual(state["deals"], {113})
            self.assertEqual(
                len([event for event in logged
                     if event.get("event") == "TELEGRAM_DEAL_LIFECYCLE"]),
                1,
            )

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
                "{not-json}\n"
                + json.dumps({"event": "TELEGRAM_DEAL_LIFECYCLE", "deal": "bad"}) + "\n"
                + json.dumps({"event": "OTHER_EVENT", "deal": 101}) + "\n"
                + json.dumps({"event": "TELEGRAM_DEAL_LIFECYCLE", "deal": 101}) + "\n",
                encoding="utf-8",
            )
            self.assertTrue(lifecycle_event_is_logged(path, 101))
            self.assertFalse(lifecycle_event_is_logged(path, 102))

    def test_lifecycle_journal_lookup_handles_missing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.jsonl"
            self.assertFalse(lifecycle_event_is_logged(path, 101))

    def test_production_delivery_transaction_persists_before_send_and_updates_state(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "outbox.json"
            outbox = DealNotificationOutbox(path)
            state = {"deals": set()}
            logged = []
            saved = []
            observed = {
                "event": "TELEGRAM_DEAL_LIFECYCLE", "deal": 501,
                "symbol": "XAUUSD.ecn",
            }
            send_observations = []

            def send(message):
                # The exact payload must already be durable before external send.
                persisted = json.loads(path.read_text(encoding="utf-8"))
                send_observations.append(persisted["pending"]["501"]["message"])
                return type("Result", (), {"success": True, "detail": "ok"})()

            delivered = enqueue_and_deliver_notification(
                outbox, 501, message="exact telegram body", symbol="XAUUSD.ecn",
                deal_time=100, order=601, position=701,
                lifecycle_event=observed, first_observation=True,
                send_message=send, log_event=logged.append,
                save_state=lambda value: saved.append(set(value["deals"])),
                state=state, version="TEST",
            )
            self.assertTrue(delivered)
            self.assertEqual(send_observations, ["exact telegram body"])
            self.assertEqual(len(DealNotificationOutbox(path)), 0)
            self.assertEqual(state["deals"], {501})
            self.assertTrue(logged[0]["telegram"]["success"])
            self.assertEqual(saved, [{501}])

    def test_event_journal_is_authoritative_over_memory_observation_flag(self):
        with tempfile.TemporaryDirectory() as directory:
            outbox = DealNotificationOutbox(Path(directory) / "outbox.json")
            state = {"deals": set()}
            logged = []
            delivered = enqueue_and_deliver_notification(
                outbox, 506, message="repair missing audit", symbol="XAUUSD.ecn",
                deal_time=105, order=606, position=706,
                lifecycle_event={"event": "TELEGRAM_DEAL_LIFECYCLE", "deal": 506},
                first_observation=False,
                send_message=lambda message: type(
                    "Result", (), {"success": True, "detail": "accepted"}
                )(),
                log_event=logged.append, save_state=lambda value: None,
                state=state, version="TEST",
                event_exists=lambda ticket: False,
            )
            self.assertTrue(delivered)
            self.assertEqual(logged[0]["event"], "TELEGRAM_DEAL_LIFECYCLE")
            self.assertTrue(logged[0]["telegram"]["success"])

            # If the durable journal already contains the event, do not append
            # another lifecycle record even if the caller's flag says first.
            existing = []
            enqueue_and_deliver_notification(
                outbox, 507, message="already audited", symbol="XAUUSD.ecn",
                deal_time=106, order=607, position=707,
                lifecycle_event={"event": "TELEGRAM_DEAL_LIFECYCLE", "deal": 507},
                first_observation=True,
                send_message=lambda message: type(
                    "Result", (), {"success": True, "detail": "accepted"}
                )(),
                log_event=existing.append, save_state=lambda value: None,
                state=state, version="TEST",
                event_exists=lambda ticket: True,
            )
            self.assertEqual(existing, [])

    def test_production_delivery_failure_keeps_durable_item_and_does_not_mark_deal(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "outbox.json"
            outbox = DealNotificationOutbox(path)
            state = {"deals": set()}
            logged = []
            delivered = enqueue_and_deliver_notification(
                outbox, 502, message="retry me", symbol="XAUUSD.ecn",
                deal_time=101, order=602, position=702,
                lifecycle_event={"event": "TELEGRAM_DEAL_LIFECYCLE", "deal": 502},
                first_observation=True,
                send_message=lambda message: type(
                    "Result", (), {"success": False, "detail": "offline"}
                )(),
                log_event=logged.append, save_state=lambda value: None,
                state=state, version="TEST",
            )
            self.assertFalse(delivered)
            reloaded = DealNotificationOutbox(path)
            self.assertEqual(reloaded.pending_items()[0]["message"], "retry me")
            self.assertEqual(state["deals"], set())
            self.assertFalse(logged[0]["telegram"]["success"])

    def test_delivery_transaction_send_exception_keeps_item_and_records_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "outbox.json"
            outbox = DealNotificationOutbox(path)
            state = {"deals": set()}
            logged = []
            saved = []
            delivered = enqueue_and_deliver_notification(
                outbox, 505, message="retry transport error", symbol="XAUUSD.ecn",
                deal_time=104, order=605, position=705,
                lifecycle_event={"event": "TELEGRAM_DEAL_LIFECYCLE", "deal": 505},
                first_observation=True,
                send_message=lambda message: (_ for _ in ()).throw(TimeoutError("timeout")),
                log_event=logged.append,
                save_state=lambda value: saved.append(set(value["deals"])),
                state=state, version="TEST",
            )
            self.assertFalse(delivered)
            self.assertEqual(DealNotificationOutbox(path).pending_items()[0]["deal"], 505)
            self.assertEqual(state["deals"], set())
            self.assertFalse(logged[0]["telegram"]["success"])
            self.assertIn("TimeoutError: timeout", logged[0]["telegram"]["detail"])
            self.assertEqual(saved, [set()])

    def test_delivery_transaction_keeps_item_when_outbox_delete_fails_and_restart_duplicates(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "outbox.json"
            outbox = DealNotificationOutbox(path)
            outbox.enqueue(
                503, message="may resend", symbol="XAUUSD.ecn",
                deal_time=102, order=603, position=703,
                lifecycle_event={
                    "event": "TELEGRAM_DEAL_LIFECYCLE", "deal": 503,
                    "symbol": "XAUUSD.ecn",
                },
            )
            original_persist = outbox._persist
            calls = {"count": 0}

            def fail_delete_persist():
                calls["count"] += 1
                if calls["count"] == 1:
                    raise OSError("simulated disk failure")
                return original_persist()

            outbox._persist = fail_delete_persist
            accepted = []
            logged = []
            with self.assertRaisesRegex(OSError, "simulated disk failure"):
                enqueue_and_deliver_notification(
                    outbox, 503, message="may resend", symbol="XAUUSD.ecn",
                    deal_time=102, order=603, position=703,
                    lifecycle_event={"event": "TELEGRAM_DEAL_LIFECYCLE", "deal": 503},
                    first_observation=True,
                    send_message=lambda message: (
                        accepted.append(message)
                        or type("Result", (), {"success": True, "detail": "accepted"})()
                    ),
                    log_event=logged.append, save_state=lambda value: None,
                    state={"deals": set()}, version="TEST",
                )
            self.assertEqual(accepted, ["may resend"])
            self.assertEqual(len(outbox), 1)
            self.assertEqual(DealNotificationOutbox(path).pending_items()[0]["deal"], 503)

            # Simulate process death after Telegram acceptance and failed local
            # deletion. The new process has no memory of the first acceptance.
            restarted = DealNotificationOutbox(path)
            state = {"deals": set()}
            self.assertTrue(retry_pending_notifications(
                restarted, symbol="XAUUSD.ecn",
                send_message=lambda message: (
                    accepted.append(message)
                    or type("Result", (), {"success": True, "detail": "accepted-again"})()
                ),
                event_exists=lambda ticket: any(
                    event.get("event") == "TELEGRAM_DEAL_LIFECYCLE"
                    and event.get("deal") == ticket for event in logged
                ),
                log_event=logged.append, save_state=lambda value: None,
                state=state, version="TEST",
            ))
            self.assertEqual(accepted, ["may resend", "may resend"])
            self.assertEqual(len(restarted), 0)
            self.assertEqual(state["deals"], {503})
            self.assertEqual(
                len([event for event in logged
                     if event.get("event") == "TELEGRAM_DEAL_LIFECYCLE"]),
                1,
            )

    def test_retry_send_exception_leaves_item_pending(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "outbox.json"
            outbox = DealNotificationOutbox(path)
            outbox.enqueue(
                504, message="retry after exception", symbol="XAUUSD.ecn",
                deal_time=103, order=604, position=704,
            )
            state = {"deals": set()}
            result = retry_pending_notifications(
                outbox, symbol="XAUUSD.ecn",
                send_message=lambda message: (_ for _ in ()).throw(TimeoutError("timeout")),
                event_exists=lambda ticket: False,
                log_event=lambda event: None, save_state=lambda value: None,
                state=state, version="TEST",
            )
            self.assertFalse(result)
            self.assertEqual(state["deals"], set())
            self.assertEqual(DealNotificationOutbox(path).pending_items()[0]["deal"], 504)

    def test_runner_wires_retry_before_history_and_uses_delivery_transaction(self):
        runner_path = Path(__file__).with_name("run_sp2l_v3_1_xauusd_forward_test.py")
        tree = ast.parse(runner_path.read_text(encoding="utf-8"))
        lifecycle = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "_run_scoped_symbol_lifecycle"
        )
        calls = [
            node.func.id for node in ast.walk(lifecycle)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        ]
        self.assertIn("_retry_deal_notification_outbox", calls)
        self.assertIn("enqueue_and_deliver_notification", calls)
        retry_line = next(
            node.lineno for node in ast.walk(lifecycle)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "_retry_deal_notification_outbox"
        )
        history_line = next(
            node.lineno for node in ast.walk(lifecycle)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "collect_tracked_deals"
        )
        self.assertLess(retry_line, history_line)

    def test_retry_success_repairs_audit_and_marks_delivered(self):
        with tempfile.TemporaryDirectory() as directory:
            outbox = DealNotificationOutbox(Path(directory) / "outbox.json")
            audit = {
                "event": "TELEGRAM_DEAL_LIFECYCLE", "deal": 101,
                "symbol": "XAUUSD.ecn",
            }
            outbox.enqueue(
                101, message="message", symbol="XAUUSD.ecn",
                deal_time=10, order=201, position=301,
                lifecycle_event=audit,
            )
            state = {"deals": set()}
            logged = []
            saved = []
            result = retry_pending_notifications(
                outbox, symbol="XAUUSD.ecn",
                send_message=lambda message: type("Result", (), {"success": True, "detail": "ok"})(),
                event_exists=lambda ticket: False,
                log_event=logged.append, save_state=lambda value: saved.append(dict(value)),
                state=state, version="TEST",
            )
            self.assertTrue(result)
            self.assertEqual(len(outbox), 0)
            self.assertEqual(state["deals"], {101})
            self.assertEqual(logged[0]["event"], "TELEGRAM_DEAL_LIFECYCLE")
            self.assertTrue(logged[0]["telegram"]["success"])
            self.assertEqual(logged[1]["event"], "TELEGRAM_DEAL_NOTIFICATION_DELIVERED")
            self.assertEqual(len(saved), 1)

    def test_retry_failure_keeps_item_and_stops_before_later_items(self):
        with tempfile.TemporaryDirectory() as directory:
            outbox = DealNotificationOutbox(Path(directory) / "outbox.json")
            for ticket in (101, 102):
                outbox.enqueue(
                    ticket, message=str(ticket), symbol="XAUUSD.ecn",
                    deal_time=ticket, order=201, position=301,
                )
            attempted = []
            logged = []
            state = {"deals": set()}
            result = retry_pending_notifications(
                outbox, symbol="XAUUSD.ecn",
                send_message=lambda message: (
                    attempted.append(message)
                    or type("Result", (), {"success": False, "detail": "offline"})()
                ),
                event_exists=lambda ticket: True,
                log_event=logged.append, save_state=lambda value: None,
                state=state, version="TEST",
            )
            self.assertFalse(result)
            self.assertEqual(attempted, ["101"])
            self.assertEqual(len(outbox), 2)
            self.assertEqual(state["deals"], set())
            self.assertEqual(logged, [])

    def test_retry_skips_other_symbols(self):
        with tempfile.TemporaryDirectory() as directory:
            outbox = DealNotificationOutbox(Path(directory) / "outbox.json")
            outbox.enqueue(
                101, message="other", symbol="EURUSD",
                deal_time=10, order=201, position=301,
            )
            attempted = []
            result = retry_pending_notifications(
                outbox, symbol="XAUUSD.ecn",
                send_message=lambda message: attempted.append(message),
                event_exists=lambda ticket: False,
                log_event=lambda event: None, save_state=lambda value: None,
                state={"deals": set()}, version="TEST",
            )
            self.assertTrue(result)
            self.assertEqual(attempted, [])
            self.assertEqual(len(outbox), 1)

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
