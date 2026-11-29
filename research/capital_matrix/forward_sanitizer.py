"""Conservative local anonymization for SP2L V3.1 forward artifacts.

Original files are read-only. Sanitized copies and a manifest are written to a
separate directory. This is pseudonymization, not encryption or a guarantee
that every possible identifying value has been detected.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import secrets
from pathlib import Path
from typing import Any


SCHEMA = "SP2L_FORWARD_SANITIZED_INTAKE_V1"
SENSITIVE_KEY = re.compile(
    r"(?:^|_)(?:account|login|username|user_name|password|passwd|token|secret|"
    r"api_key|authorization|email|phone|mobile|ip|hostname|computer_name|"
    r"machine_name|terminal_path|terminal|file_path|filepath|path|cwd|working_directory|broker_server|account_server|server|broker|company|company_name|user|comments?|commentary|notes?|descriptions?|messages?|reasons?|details?)(?:$|_)",
    re.IGNORECASE,
)
IDENTIFIER_KEY = re.compile(
    r"^(?:ticket|order|order_id|order_ticket|deal|deal_id|deal_ticket|position|position_id|position_ticket|request_id)$",
    re.IGNORECASE,
)
EMAIL_RE = re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b")
IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
WINDOWS_PATH_RE = re.compile(r"(?i)\b[A-Z]:\\(?:[^\s\"'<>|]+)")
UNIX_HOME_RE = re.compile(r"(?<![A-Za-z0-9])/(?:home|Users)/[^\s\"'<>]+")


class SanitizationError(ValueError):
    """Raised when inputs are invalid or the output would be unsafe."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().upper()


def _alias(key: bytes, namespace: str, value: Any) -> str:
    message = (namespace + "\0" + str(value)).encode("utf-8")
    digest = hmac.new(key, message, hashlib.sha256).hexdigest()[:16].upper()
    return f"{namespace.upper()}_{digest}"


def _scrub_string(value: str) -> tuple[str, list[str]]:
    findings: list[str] = []
    result = value
    for pattern, label in (
        (EMAIL_RE, "EMAIL_PATTERN"),
        (IPV4_RE, "IP_ADDRESS_PATTERN"),
        (WINDOWS_PATH_RE, "WINDOWS_PATH_PATTERN"),
        (UNIX_HOME_RE, "HOME_PATH_PATTERN"),
    ):
        if pattern.search(result):
            findings.append(label)
            result = pattern.sub("[REDACTED]", result)
    return result, findings


def _sanitize_value(value: Any, key_name: str, key: bytes, audit: dict[str, int]) -> Any:
    if SENSITIVE_KEY.search(key_name):
        audit["sensitive_fields_redacted"] += 1
        return "[REDACTED]"
    if IDENTIFIER_KEY.fullmatch(key_name):
        if value is None or isinstance(value, (dict, list, bool, float)):
            return _sanitize_nested(value, key_name, key, audit)
        audit["identifiers_pseudonymized"] += 1
        namespace = re.sub(r"[^A-Za-z0-9]+", "_", key_name).upper()
        return _alias(key, namespace, value)
    return _sanitize_nested(value, key_name, key, audit)


def _sanitize_nested(value: Any, key_name: str, key: bytes, audit: dict[str, int]) -> Any:
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        identifier_map = key_name.lower() in {"positions", "orders", "deals", "position_states"}
        for raw_name, item in value.items():
            name = str(raw_name)
            namespace = {"positions": "POSITION", "position_states": "POSITION", "orders": "ORDER", "deals": "DEAL"}.get(key_name.lower(), key_name.upper())
            output_name = _alias(key, namespace, name) if identifier_map and name.isdigit() else name
            result[output_name] = _sanitize_value(item, name, key, audit)
            if output_name != name:
                audit["mapping_keys_pseudonymized"] += 1
        return result
    if isinstance(value, list):
        return [_sanitize_nested(item, key_name, key, audit) for item in value]
    if isinstance(value, str):
        cleaned, findings = _scrub_string(value)
        for finding in findings:
            audit[finding.lower()] = audit.get(finding.lower(), 0) + 1
        return cleaned
    return value

def _load_json_object(path: Path) -> tuple[dict[str, Any], bytes]:
    raw = path.read_bytes()
    try:
        value = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SanitizationError(f"INVALID_JSON:{path.name}:{exc}") from exc
    if not isinstance(value, dict):
        raise SanitizationError(f"JSON_ROOT_NOT_OBJECT:{path.name}")
    return value, raw


def _load_key(key_path: Path) -> bytes:
    if key_path.exists():
        key = key_path.read_bytes()
        if len(key) != 32:
            raise SanitizationError("INVALID_LOCAL_KEY_LENGTH:expected_32_bytes")
        return key
    key_path.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_bytes(32)
    try:
        with key_path.open("xb") as stream:
            stream.write(key)
        try:
            os.chmod(key_path, 0o600)
        except OSError:
            pass
    except FileExistsError:
        key = key_path.read_bytes()
    if len(key) != 32:
        raise SanitizationError("INVALID_LOCAL_KEY_LENGTH:expected_32_bytes")
    return key


def sanitize_bundle(
    events_path: str | Path,
    forward_state_path: str | Path,
    trailing_state_path: str | Path,
    output_dir: str | Path,
    key_path: str | Path,
) -> dict[str, Any]:
    inputs = {
        "events": Path(events_path),
        "forward_state": Path(forward_state_path),
        "trailing_state": Path(trailing_state_path),
    }
    destination = Path(output_dir)
    key_file = Path(key_path)

    for label, path in inputs.items():
        if not path.is_file():
            raise SanitizationError(f"MISSING_INPUT:{label}:{path}")
    if destination.exists():
        raise SanitizationError(f"OUTPUT_DIRECTORY_ALREADY_EXISTS:{destination}")
    resolved_destination = destination.resolve()
    for path in inputs.values():
        if resolved_destination == path.resolve() or resolved_destination in path.resolve().parents:
            raise SanitizationError("OUTPUT_MUST_NOT_OVERWRITE_OR_NEST_INSIDE_SOURCE")

    raw_events = inputs["events"].read_bytes()
    parsed_events: list[dict[str, Any]] = []
    for line_number, line in enumerate(raw_events.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line.decode("utf-8-sig" if line_number == 1 else "utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SanitizationError(f"MALFORMED_EVENT_JSONL_LINE:{line_number}") from exc
        if not isinstance(row, dict):
            raise SanitizationError(f"EVENT_ROW_NOT_OBJECT:{line_number}")
        parsed_events.append(row)

    forward_state, raw_forward = _load_json_object(inputs["forward_state"])
    trailing_state, raw_trailing = _load_json_object(inputs["trailing_state"])
    key = _load_key(key_file)
    audit: dict[str, int] = {
        "sensitive_fields_redacted": 0,
        "identifiers_pseudonymized": 0,
        "mapping_keys_pseudonymized": 0,
    }

    clean_events = [_sanitize_nested(row, "", key, audit) for row in parsed_events]
    clean_forward = _sanitize_nested(forward_state, "", key, audit)
    clean_trailing = _sanitize_nested(trailing_state, "", key, audit)

    outputs = {
        "events.jsonl": ("".join(
            json.dumps(row, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"
            for row in clean_events
        )).encode("utf-8"),
        "forward_state.json": (json.dumps(
            clean_forward, ensure_ascii=False, indent=2, sort_keys=True
        ) + "\n").encode("utf-8"),
        "trailing_state.json": (json.dumps(
            clean_trailing, ensure_ascii=False, indent=2, sort_keys=True
        ) + "\n").encode("utf-8"),
    }

    # Final structural gate: all outputs must parse, and obvious sensitive
    # key names / common identifying patterns must not survive.
    for name, data in outputs.items():
        try:
            if name.endswith(".jsonl"):
                for line_no, line in enumerate(data.splitlines(), 1):
                    json.loads(line)
            else:
                json.loads(data)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SanitizationError(f"OUTPUT_JSON_INVALID:{name}") from exc
        text_value = data.decode("utf-8")
        if EMAIL_RE.search(text_value) or IPV4_RE.search(text_value) or WINDOWS_PATH_RE.search(text_value) or UNIX_HOME_RE.search(text_value):
            raise SanitizationError(f"RESIDUAL_SENSITIVE_PATTERN:{name}")

    destination.mkdir(parents=True, exist_ok=False)
    for name, data in outputs.items():
        with (destination / name).open("xb") as stream:
            stream.write(data)

    source_bytes = {
        "events": raw_events,
        "forward_state": raw_forward,
        "trailing_state": raw_trailing,
    }
    manifest = {
        "schema_version": SCHEMA,
        "status": "SANITIZED_STRUCTURALLY_VALID_REVIEW_REQUIRED",
        "source_artifacts": {
            label: {"byte_size": len(data), "sha256": _sha256(data)}
            for label, data in source_bytes.items()
        },
        "sanitized_artifacts": {
            name: {"byte_size": len(data), "sha256": _sha256(data)}
            for name, data in outputs.items()
        },
        "event_rows": len(clean_events),
        "audit_counts": dict(sorted(audit.items())),
        "pseudonymization": {
            "method": "HMAC-SHA256 aliases using a local 32-byte key",
            "key_file_is_not_copied_to_output": True,
            "keep_local_key_for_stable_aliases_across_runs": True,
        },
        "limitations": [
            "This is pseudonymization, not encryption or guaranteed anonymization.",
            "Only recognized sensitive field names and common email/IP/path patterns are automatically redacted.",
            "Review all sanitized files before any publication; free-text and unusual identifiers may require manual review.",
            "No broker deal/order reconciliation, trade reconstruction, P&L, R, or strategy inference is performed.",
            "Original files are read-only and are never copied into the output directory.",
        ],
    }
    manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    with (destination / "sanitization_manifest.json").open("xb") as stream:
        stream.write(manifest_bytes)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", required=True, type=Path)
    parser.add_argument("--forward-state", required=True, type=Path)
    parser.add_argument("--trailing-state", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--key-file", required=True, type=Path)
    args = parser.parse_args(argv)

    manifest = sanitize_bundle(
        args.events, args.forward_state, args.trailing_state,
        args.output_dir, args.key_file,
    )
    print(f"STATUS={manifest['status']}")
    print(f"EVENT_ROWS={manifest['event_rows']}")
    print(f"REDACTED_FIELDS={manifest['audit_counts']['sensitive_fields_redacted']}")
    print(f"PSEUDONYMIZED_IDS={manifest['audit_counts']['identifiers_pseudonymized']}")
    print(f"OUTPUT_DIR={args.output_dir}")
    print(f"MANIFEST_SHA256={_sha256((args.output_dir / 'sanitization_manifest.json').read_bytes())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
