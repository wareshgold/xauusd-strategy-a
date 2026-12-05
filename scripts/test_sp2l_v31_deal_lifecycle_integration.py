"""Integration tests for the V3.1 deal lifecycle function with mocked MT5/Gateway.

The real lifecycle function is compiled from the runner source, while its
external runtime dependencies are injected. No MT5 terminal or Telegram API
is imported or contacted by these tests.
"""
from __future__ import annotations

import ast
import json
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from sp2l_deal_lifecycle_dedupe import claim_deal_lifecycle_event
from sp2l_deal_notification_outbox import (
    DealNotificationOutbox,
    enqueue_and_deliver_notification,
    lifecycle_event_is_logged,
    retry_pending_notifications,
)

RUNNER_PATH = Path(__file__).with_name("run_sp2l_v3_1_xauusd_forward_test.py")


class _HistoryFailureGate:
    def should_log(self, query, target, detail):
        return True

    def mark_success(self):
        pass


def _load_actual_lifecycle_function(namespace):
    tree = ast.parse(RUNNER_PATH.read_text(encoding="utf-8"))
    function = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "_run_scoped_symbol_lifecycle"
    )
    module = ast.Module(body=[function], type_ignores=[])
    exec(compile(ast.fix_missing_locations(module), str(RUNNER_PATH), "exec"), namespace)
    return namespace["_run_scoped_symbol_lifecycle"]


class V31DealLifecycleIntegrationTests(unittest.TestCase):
    def _harness(
        self, deals, send_results, *, history_orders_result=None,
        fail_lifecycle_log_once=False, fail_state_save_once=False,
    ):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        events_path = root / "events.jsonl"
        outbox = DealNotificationOutbox(root / "outbox.json")
        sent_messages = []
        call_order = []
        logged = []
        saved = []
        faults = {
            "lifecycle_log": bool(fail_lifecycle_log_once),
            "state_save": bool(fail_state_save_once),
        }
        send_results = list(send_results)

        def send_telegram(message, parse_mode=None):
            sent_messages.append((message, parse_mode))
            result = send_results.pop(0)
            if isinstance(result, Exception):
                raise result
            return SimpleNamespace(success=result, detail="mock-result")

        gateway = SimpleNamespace(send_telegram_message=send_telegram)

        def log_event(event):
            if event.get("event") == "TELEGRAM_DEAL_LIFECYCLE" and faults["lifecycle_log"]:
                faults["lifecycle_log"] = False
                raise OSError("simulated event journal write failure")
            logged.append(dict(event))
            with events_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event, sort_keys=True) + "\n")

        def save_state(state):
            if faults["state_save"]:
                faults["state_save"] = False
                raise OSError("simulated state save failure")
            saved.append(set(state.get("deals", set())))

        order = SimpleNamespace(
            ticket=7001, symbol="XAUUSD.ecn", position_id=8001
        )

        def history_orders_get(*, ticket):
            call_order.append("history_orders")
            if history_orders_result is not None:
                return history_orders_result
            return [order] if ticket == 7001 else []

        def history_deals_get(*, position):
            call_order.append("history_deals")
            return list(deals) if position == 8001 else []

        mt5 = SimpleNamespace(
            DEAL_ENTRY_IN=0,
            history_orders_get=history_orders_get,
            history_deals_get=history_deals_get,
            last_error=lambda: (0, "ok"),
        )
        runner = SimpleNamespace(
            EVENTS=events_path,
            gateway=gateway,
            save_state=save_state,
            log_event=log_event,
            lifecycle_message=lambda deal, symbol, pip, magic: (
                f"deal={int(deal.ticket)};symbol={symbol}"
            ),
            position_entry_price=lambda deal, magic: 2000.0,
            _remember_position_links=lambda state, deal: state.setdefault(
                "position_orders", {}
            ).setdefault(str(int(deal.position_id)), set()).add(int(deal.order)),
        )
        cfg = SimpleNamespace(
            VERSION="V31-INTEGRATION-TEST",
            XAU_PIP_SIZE_PRICE=0.1,
        )
        state = {
            "deals": set(), "deal_events": set(), "orders": {7001},
            "positions": set(), "position_orders": {}, "signal_orders": {},
        }

        def retry_outbox(current_state, symbol):
            call_order.append("retry_outbox")
            return retry_pending_notifications(
                outbox,
                symbol=symbol,
                send_message=lambda message: gateway.send_telegram_message(
                    message, parse_mode="HTML"
                ),
                event_exists=lambda ticket: lifecycle_event_is_logged(
                    events_path, ticket
                ),
                log_event=log_event,
                save_state=save_state,
                state=current_state,
                version=cfg.VERSION,
            )

        namespace = {
            "runner": runner,
            "cfg": cfg,
            "mt5": mt5,
            "_retry_deal_notification_outbox": retry_outbox,
            "_HISTORY_QUERY_FAILURE_LOG_GATE": _HistoryFailureGate(),
            "_RUN_STARTED_UTC": datetime.now(timezone.utc) - timedelta(seconds=30),
            "_deal_notification_outbox": lambda: outbox,
            "claim_deal_lifecycle_event": claim_deal_lifecycle_event,
            "enqueue_and_deliver_notification": enqueue_and_deliver_notification,
            "lifecycle_event_is_logged": lifecycle_event_is_logged,
        }
        lifecycle = _load_actual_lifecycle_function(namespace)
        return {
            "temp": temp, "outbox": outbox, "sent": sent_messages,
            "calls": call_order, "logged": logged, "saved": saved,
            "faults": faults, "events_path": events_path,
            "state": state, "lifecycle": lifecycle,
        }

    @staticmethod
    def _deal(ticket, *, entry, deal_time=None):
        return SimpleNamespace(
            ticket=ticket,
            time=int(deal_time or time.time()),
            order=7001,
            position_id=8001,
            entry=entry,
            reason=0,
            symbol="XAUUSD.ecn",
            price=2001.25 if entry == 0 else 2002.50,
            profit=12.0,
            commission=-0.5,
            swap=0.0,
        )

    def test_actual_lifecycle_delivers_mt5_deal_and_audits_it(self):
        deal = self._deal(9001, entry=0)
        h = self._harness([deal], [True])
        h["lifecycle"](
            {"symbol": "XAUUSD.ecn", "magic": 26092301, "pip_size": 0.1},
            h["state"],
        )

        self.assertEqual(h["sent"], [("deal=9001;symbol=XAUUSD.ecn", "HTML")])
        self.assertEqual(h["state"]["deals"], {9001})
        self.assertEqual(len(h["outbox"]), 0)
        lifecycle_events = [
            event for event in h["logged"]
            if event.get("event") == "TELEGRAM_DEAL_LIFECYCLE"
        ]
        self.assertEqual(len(lifecycle_events), 1)
        self.assertTrue(lifecycle_events[0]["telegram"]["success"])
        self.assertEqual(h["calls"][0], "retry_outbox")
        self.assertLess(h["calls"].index("retry_outbox"), h["calls"].index("history_orders"))

    def test_failed_send_is_recovered_before_history_on_next_poll(self):
        deal = self._deal(9002, entry=0)
        h = self._harness([deal], [False, True])
        config = {"symbol": "XAUUSD.ecn", "magic": 26092301, "pip_size": 0.1}

        h["lifecycle"](config, h["state"])
        self.assertEqual(h["state"]["deals"], set())
        self.assertEqual([x["deal"] for x in h["outbox"].pending_items()], [9002])
        self.assertFalse(next(
            event for event in h["logged"]
            if event.get("event") == "TELEGRAM_DEAL_LIFECYCLE"
        )["telegram"]["success"])

        h["calls"].clear()
        h["lifecycle"](config, h["state"])

        self.assertEqual(h["state"]["deals"], {9002})
        self.assertEqual(len(h["outbox"]), 0)
        self.assertEqual(
            h["sent"],
            [
                ("deal=9002;symbol=XAUUSD.ecn", "HTML"),
                ("deal=9002;symbol=XAUUSD.ecn", "HTML"),
            ],
        )
        self.assertEqual(
            len([e for e in h["logged"] if e.get("event") == "TELEGRAM_DEAL_LIFECYCLE"]),
            1,
        )
        self.assertEqual(h["calls"][0], "retry_outbox")
        self.assertLess(h["calls"].index("retry_outbox"), h["calls"].index("history_orders"))

    def test_event_journal_failure_is_repaired_from_durable_outbox(self):
        deal = self._deal(9004, entry=0)
        h = self._harness([deal], [True, True], fail_lifecycle_log_once=True)
        config = {"symbol": "XAUUSD.ecn", "magic": 26092301, "pip_size": 0.1}

        with self.assertRaisesRegex(OSError, "event journal write failure"):
            h["lifecycle"](config, h["state"])

        self.assertEqual(len(h["outbox"]), 1)
        self.assertEqual(h["state"]["deals"], set())
        self.assertFalse(lifecycle_event_is_logged(h["events_path"], 9004))

        # Retry uses the durable payload and consults the journal, rather than
        # trusting the in-memory deal_events claim made before the failed append.
        h["lifecycle"](config, h["state"])

        self.assertEqual(len(h["outbox"]), 0)
        self.assertEqual(h["state"]["deals"], {9004})
        self.assertEqual(len(h["sent"]), 2)  # at-least-once after uncertain send
        lifecycle_events = [
            event for event in h["logged"]
            if event.get("event") == "TELEGRAM_DEAL_LIFECYCLE"
        ]
        self.assertEqual(len(lifecycle_events), 1)
        self.assertTrue(lifecycle_events[0]["telegram"]["success"])
        self.assertTrue(lifecycle_events[0]["telegram"]["recovered_from_durable_outbox"])

    def test_state_save_failure_after_delivery_keeps_audited_completion(self):
        deal = self._deal(9005, entry=0)
        h = self._harness([deal], [True], fail_state_save_once=True)
        config = {"symbol": "XAUUSD.ecn", "magic": 26092301, "pip_size": 0.1}

        with self.assertRaisesRegex(OSError, "state save failure"):
            h["lifecycle"](config, h["state"])

        self.assertEqual(len(h["outbox"]), 0)
        self.assertEqual(h["state"]["deals"], {9005})
        self.assertTrue(lifecycle_event_is_logged(h["events_path"], 9005))

        # The deal is already marked in memory and its durable audit exists;
        # the next poll must not resend the completed notification.
        h["lifecycle"](config, h["state"])
        self.assertEqual(len(h["sent"]), 1)
        self.assertEqual(len(h["outbox"]), 0)

    def test_opened_then_closed_deals_are_delivered_in_chronological_order(self):
        now = int(time.time())
        opened = self._deal(9101, entry=0, deal_time=now)
        closed = self._deal(9102, entry=1, deal_time=now + 1)
        # Deliberately return the close first: collection must sort by broker
        # deal time before the notification loop processes lifecycle events.
        h = self._harness([closed, opened], [True, True])

        h["lifecycle"](
            {"symbol": "XAUUSD.ecn", "magic": 26092301, "pip_size": 0.1},
            h["state"],
        )

        self.assertEqual(
            h["sent"],
            [
                ("deal=9101;symbol=XAUUSD.ecn", "HTML"),
                ("deal=9102;symbol=XAUUSD.ecn", "HTML"),
            ],
        )
        self.assertEqual(h["state"]["deals"], {9101, 9102})
        self.assertEqual(len(h["outbox"]), 0)
        lifecycle_events = [
            event for event in h["logged"]
            if event.get("event") == "TELEGRAM_DEAL_LIFECYCLE"
        ]
        self.assertEqual(
            [(event["deal"], event["entry"]) for event in lifecycle_events],
            [(9101, 0), (9102, 1)],
        )

    def test_durable_outbox_recovers_after_simulated_process_restart(self):
        deal = self._deal(9103, entry=0)
        h = self._harness([deal], [False])
        config = {"symbol": "XAUUSD.ecn", "magic": 26092301, "pip_size": 0.1}

        # Process A observes the broker deal, but Telegram delivery fails.
        h["lifecycle"](config, h["state"])
        self.assertEqual(len(h["outbox"]), 1)
        self.assertEqual(h["state"]["deals"], set())

        # Process B starts with fresh in-memory State and reloads only the
        # durable notification outbox from the same isolated test directory.
        restarted_outbox = DealNotificationOutbox(h["outbox"].path)
        restarted_state = {"deals": set()}
        retry_sent = []

        def log_after_restart(event):
            h["logged"].append(dict(event))
            with h["events_path"].open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event, sort_keys=True) + "\\n")

        def save_after_restart(state):
            h["saved"].append(set(state.get("deals", set())))

        result = retry_pending_notifications(
            restarted_outbox,
            symbol="XAUUSD.ecn",
            send_message=lambda message: (
                retry_sent.append(message)
                or SimpleNamespace(success=True, detail="accepted-after-restart")
            ),
            event_exists=lambda ticket: lifecycle_event_is_logged(
                h["events_path"], ticket
            ),
            log_event=log_after_restart,
            save_state=save_after_restart,
            state=restarted_state,
            version="V31-INTEGRATION-TEST",
        )

        self.assertTrue(result)
        self.assertEqual(retry_sent, ["deal=9103;symbol=XAUUSD.ecn"])
        self.assertEqual(restarted_state["deals"], {9103})
        self.assertEqual(len(restarted_outbox), 0)
        self.assertEqual(
            len([
                event for event in h["logged"]
                if event.get("event") == "TELEGRAM_DEAL_LIFECYCLE"
                and event.get("deal") == 9103
            ]),
            1,
        )

        # A further poll after successful recovery is idempotent: no resend,
        # no second lifecycle audit, and no state regression.
        second_result = retry_pending_notifications(
            restarted_outbox,
            symbol="XAUUSD.ecn",
            send_message=lambda message: self.fail("delivered item was resent"),
            event_exists=lambda ticket: lifecycle_event_is_logged(
                h["events_path"], ticket
            ),
            log_event=log_after_restart,
            save_state=save_after_restart,
            state=restarted_state,
            version="V31-INTEGRATION-TEST",
        )
        self.assertTrue(second_result)
        self.assertEqual(restarted_state["deals"], {9103})
        self.assertEqual(len(restarted_outbox), 0)

    def test_mt5_history_none_defers_without_sending(self):
        deal = self._deal(9003, entry=0)
        h = self._harness([deal], [True], history_orders_result=None)
        # An empty valid history result is not a failure; return None to
        # verify the actual lifecycle's fail-closed query-error path.
        def failed_history_orders(*, ticket):
            h["calls"].append("history_orders")
            return None

        # Replace the injected MT5 callback without importing the production runner.
        # The compiled function resolves mt5 through its injected globals.
        # Access the namespace through the function's globals for this one fault.
        h["lifecycle"].__globals__["mt5"].history_orders_get = failed_history_orders
        h["lifecycle"](
            {"symbol": "XAUUSD.ecn", "magic": 26092301, "pip_size": 0.1},
            h["state"],
        )

        self.assertEqual(h["sent"], [])
        self.assertEqual(h["state"]["deals"], set())
        self.assertEqual(len(h["outbox"]), 0)
        self.assertTrue(any(
            event.get("event") == "MT5_DEAL_HISTORY_QUERY_FAILED"
            for event in h["logged"]
        ))


if __name__ == "__main__":
    unittest.main()
