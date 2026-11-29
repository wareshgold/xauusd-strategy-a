from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from research.capital_matrix.forward_intake import IntakeError, inspect_bundle


class ForwardIntakeInspectionTests(unittest.TestCase):
    def _bundle(self, root: Path):
        events = root / "events.jsonl"
        forward = root / "forward.json"
        trailing = root / "trailing.json"
        events.write_bytes(
            b'{"event":"TRAIL_UPDATE","position":1}\n'
            b'{"event":"TRAIL_DEFERRED","position":1}\n'
            b'{"event":"TRAIL_UPDATE","position":2}\n'
        )
        forward.write_text('{"positions":{},"orders":[]}', encoding="utf-8")
        trailing.write_text('{"positions":{}}', encoding="utf-8")
        return events, forward, trailing

    def test_hashes_exact_source_bytes_and_counts_event_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            events, forward, trailing = self._bundle(Path(tmp))
            result = inspect_bundle(events, forward, trailing)
            self.assertEqual(result["inspection_status"], "STRUCTURE_VALID_ONLY")
            self.assertEqual(result["events"]["nonblank_jsonl_rows"], 3)
            self.assertEqual(result["events"]["event_counts"], {
                "TRAIL_DEFERRED": 1, "TRAIL_UPDATE": 2
            })
            self.assertEqual(result["artifacts"]["events"]["byte_size"], events.stat().st_size)
            self.assertEqual(len(result["artifacts"]["events"]["sha256"]), 64)
            self.assertEqual(result["state_snapshots"]["forward_state_top_level_keys"],
                             ["orders", "positions"])

    def test_malformed_event_line_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            events, forward, trailing = self._bundle(Path(tmp))
            events.write_bytes(b'{"event":"OK"}\nnot-json\n')
            with self.assertRaisesRegex(IntakeError, "MALFORMED_EVENT_JSONL_LINES"):
                inspect_bundle(events, forward, trailing)

    def test_non_object_state_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            events, forward, trailing = self._bundle(Path(tmp))
            trailing.write_text("[]", encoding="utf-8")
            with self.assertRaisesRegex(IntakeError, "JSON_ROOT_NOT_OBJECT"):
                inspect_bundle(events, forward, trailing)

    def test_missing_input_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            events, forward, trailing = self._bundle(Path(tmp))
            trailing.unlink()
            with self.assertRaisesRegex(IntakeError, "MISSING_INPUT"):
                inspect_bundle(events, forward, trailing)


if __name__ == "__main__":
    unittest.main()
