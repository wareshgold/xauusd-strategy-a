"""Read-only, deterministic intake inspection for SP2L V3.1 forward artifacts.

This module fingerprints source files and characterizes event/state structure.
It deliberately does not reconstruct broker deals, positions, fills, P&L, or R.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from typing import Any


class IntakeError(ValueError):
    """Raised when an input bundle is incomplete or structurally invalid."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _load_json_object(path: Path, data: bytes) -> dict[str, Any]:
    try:
        value = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise IntakeError(f"INVALID_JSON:{path.name}:{exc}") from exc
    if not isinstance(value, dict):
        raise IntakeError(f"JSON_ROOT_NOT_OBJECT:{path.name}")
    return value


def inspect_bundle(
    events_path: str | Path,
    forward_state_path: str | Path,
    trailing_state_path: str | Path,
) -> dict[str, Any]:
    """Inspect three read-only Runner artifacts and return a stable manifest."""
    paths = {
        "events": Path(events_path),
        "forward_state": Path(forward_state_path),
        "trailing_state": Path(trailing_state_path),
    }
    raw: dict[str, bytes] = {}
    for label, path in paths.items():
        if not path.is_file():
            raise IntakeError(f"MISSING_INPUT:{label}:{path}")
        raw[label] = path.read_bytes()

    event_counts: Counter[str] = Counter()
    event_lines = 0
    blank_lines = 0
    malformed_lines: list[int] = []
    for line_number, line in enumerate(raw["events"].splitlines(), start=1):
        if not line.strip():
            blank_lines += 1
            continue
        event_lines += 1
        try:
            row = json.loads(line.decode("utf-8-sig" if line_number == 1 else "utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            malformed_lines.append(line_number)
            continue
        if not isinstance(row, dict):
            malformed_lines.append(line_number)
            continue
        event_name = row.get("event")
        event_counts[event_name if isinstance(event_name, str) and event_name else "MISSING_OR_NON_STRING"] += 1

    if malformed_lines:
        preview = ",".join(str(n) for n in malformed_lines[:20])
        raise IntakeError(
            f"MALFORMED_EVENT_JSONL_LINES:{len(malformed_lines)}:line_numbers={preview}"
        )

    forward_state = _load_json_object(paths["forward_state"], raw["forward_state"])
    trailing_state = _load_json_object(paths["trailing_state"], raw["trailing_state"])

    artifacts = {}
    for label, path in paths.items():
        data = raw[label]
        artifacts[label] = {
            "file_name": path.name,
            "byte_size": len(data),
            "sha256": _sha256(data),
        }

    return {
        "schema_version": "SP2L_FORWARD_INTAKE_INSPECTION_V1",
        "inspection_status": "STRUCTURE_VALID_ONLY",
        "artifacts": artifacts,
        "events": {
            "nonblank_jsonl_rows": event_lines,
            "blank_lines": blank_lines,
            "event_counts": dict(sorted(event_counts.items())),
        },
        "state_snapshots": {
            "forward_state_top_level_keys": sorted(forward_state.keys()),
            "trailing_state_top_level_keys": sorted(trailing_state.keys()),
        },
        "explicit_limitations": [
            "No broker deal/order history was inspected.",
            "No trade or position reconstruction was performed.",
            "No fills, initial stops, commissions, swaps, fees, P&L, or R values were inferred.",
            "State snapshots are not treated as complete historical ledgers.",
            "No UTC study window or runner-configuration identity was inferred.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", required=True, type=Path)
    parser.add_argument("--forward-state", required=True, type=Path)
    parser.add_argument("--trailing-state", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)

    if args.output.exists():
        raise IntakeError(f"OUTPUT_ALREADY_EXISTS:{args.output}")
    manifest = inspect_bundle(args.events, args.forward_state, args.trailing_state)
    encoded = (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as stream:
        stream.write(encoded)
    print(f"INSPECTION_STATUS={manifest['inspection_status']}")
    print(f"EVENT_ROWS={manifest['events']['nonblank_jsonl_rows']}")
    print(f"MANIFEST_SHA256={_sha256(encoded)}")
    print(f"OUTPUT={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
