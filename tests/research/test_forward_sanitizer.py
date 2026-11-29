from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from research.capital_matrix.forward_sanitizer import SanitizationError, sanitize_bundle


class ForwardSanitizerTests(unittest.TestCase):
    def _inputs(self, root: Path):
        events = root / "events.jsonl"
        forward = root / "forward.json"
        trailing = root / "trailing.json"
        events.write_text(
            '{"event":"ORDER","order":123456,"position":987654,"price":2650.1,'
            '"account_login":847788,"account_server":"private-broker","comment":"private operator annotation","note":"C:\\\\Users\\\\Alice\\\\secret"}\n'
            '{"event":"DEAL","order":123456,"deal":222333,"profit":12.5}\n',
            encoding="utf-8",
        )
        forward.write_text(json.dumps({"positions": [{"position": 987654, "volume": 0.01}],
                                       "account": {"login": 847788}, "orders": []}), encoding="utf-8")
        trailing.write_text(json.dumps({"positions": {"987654": {"sl": 2640.0}}}), encoding="utf-8")
        return events, forward, trailing

    def test_redacts_sensitive_fields_preserves_metrics_and_stable_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            events, forward, trailing = self._inputs(root)
            output = root / "sanitized"
            key = root / "local.key"
            manifest = sanitize_bundle(events, forward, trailing, output, key)
            rows = [json.loads(line) for line in (output / "events.jsonl").read_text().splitlines()]
            self.assertEqual(rows[0]["account_login"], "[REDACTED]")
            self.assertEqual(rows[0]["account_server"], "[REDACTED]")
            self.assertEqual(rows[0]["comment"], "[REDACTED]")
            self.assertEqual(rows[0]["note"], "[REDACTED]")
            self.assertEqual(rows[0]["price"], 2650.1)
            self.assertEqual(rows[1]["profit"], 12.5)
            self.assertEqual(rows[0]["order"], rows[1]["order"])
            self.assertNotEqual(rows[0]["position"], "987654")
            clean_trailing = json.loads((output / "trailing_state.json").read_text())
            clean_position_key = next(iter(clean_trailing["positions"]))
            self.assertNotEqual(clean_position_key, "987654")
            self.assertTrue(clean_position_key.startswith("POSITION_"))
            self.assertTrue(key.exists())
            self.assertEqual(manifest["status"], "SANITIZED_STRUCTURALLY_VALID_REVIEW_REQUIRED")
            self.assertFalse((output / "local.key").exists())

    def test_refuses_existing_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            events, forward, trailing = self._inputs(root)
            output = root / "sanitized"
            output.mkdir()
            with self.assertRaisesRegex(SanitizationError, "OUTPUT_DIRECTORY_ALREADY_EXISTS"):
                sanitize_bundle(events, forward, trailing, output, root / "key")

    def test_malformed_jsonl_fails_before_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            events, forward, trailing = self._inputs(root)
            events.write_text("not-json\n", encoding="utf-8")
            output = root / "sanitized"
            with self.assertRaisesRegex(SanitizationError, "MALFORMED_EVENT_JSONL_LINE"):
                sanitize_bundle(events, forward, trailing, output, root / "key")
            self.assertFalse(output.exists())

    def test_original_files_remain_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            events, forward, trailing = self._inputs(root)
            before = [p.read_bytes() for p in (events, forward, trailing)]
            sanitize_bundle(events, forward, trailing, root / "sanitized", root / "key")
            self.assertEqual(before, [p.read_bytes() for p in (events, forward, trailing)])


if __name__ == "__main__":
    unittest.main()
