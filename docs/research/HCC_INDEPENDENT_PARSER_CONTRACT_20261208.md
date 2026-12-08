# HCC Independent Parser Contract

Date: 2026-12-08
Status: DESIGN / SOURCE-RESOLUTION ONLY
Scope: research-only parsing of copied MT5 HCC artifacts; no live-terminal interaction.

## Decision

The currently inspected third-party parser is not accepted as an extraction authority. The independent reconstruction of `_find_m1_records` failed four adversarial cases and did not establish the one-record-block behavior. No historical records produced by that parser may be treated as valid research data.

This document defines the acceptance contract for a new independent parser. It does not assert that the HCC binary layout is known.

## Non-negotiable safety boundary

- Do not read, hash, copy, rename, lock, modify, or upload the live `2026.hcc` file while it is owned/locked by the running MT5 terminal.
- Do not stop, restart, reconfigure, or otherwise interact with MT5 or the SP2L Runner for parser development.
- Use only synthetic byte fixtures and independently obtained, already-authorized reference artifacts.
- Do not commit raw broker/terminal history, account identifiers, or private binary data to GitHub.
- Any future real-file work must use a separately authorized, stable copy and preserve its bytes; the copy procedure is a separate gate.
- No parser output is accepted as historical data until independently reconciled against a trusted reference export.

## Evidence status (not a binary specification)

| Item | Current status | Treatment |
|---|---|---|
| Header length 502 bytes / 0x1F6 | Unverified hypothesis from prior inspection | Do not hard-code as canonical |
| Record stride 60 bytes | Unverified hypothesis | Candidate only |
| Declared field widths sum to 56 bytes | Reported from current parser reconstruction | Does not establish record layout |
| Remaining 4 bytes | Unknown | Do not label padding/reserved without evidence |
| Block index structure and offset semantics | Unresolved | Must be source-resolved |
| Single-record block handling | Existing parser failed to find it | Mandatory positive fixture |

## Required parser architecture

1. **Byte source adapter** — accepts immutable bytes or a read-only fixture stream; never opens terminal-owned files.
2. **Header inspector** — reports candidate fields, offsets, widths, and confidence; unknown bytes remain opaque.
3. **Block index decoder** — enabled only after index layout and offset semantics are supported by evidence.
4. **Block boundary validator** — proves each decoded block lies inside the file and does not overlap another block unless the documented format explicitly permits it.
5. **Record decoder** — uses only source-confirmed offsets and widths. Unknown bytes remain preserved and uninterpreted.
6. **Semantic validator** — checks finite numeric values, OHLC relationships, timestamp validity, and chronology without silently repairing data.
7. **Evidence receipt** — records input fixture identity/hash, parser version, decoded boundaries, rejected records, and validation results.

No heuristic scan for byte patterns that merely resemble OHLC records may be used as a fallback.

## Mandatory behavior

- Preserve physical record order. Never sort records to conceal malformed chronology.
- Reject or explicitly quarantine records outside their declared block.
- Reject invalid OHLC geometry; for a conventional OHLC record require High >= max(Open, Close, Low) and Low <= min(Open, Close, High), but only after field mapping is source-confirmed.
- Distinguish an empty block, a one-record block, and a multi-record block.
- Reject truncated headers, truncated index entries, truncated records, impossible offsets, arithmetic overflow, overlapping ranges, and out-of-file ranges.
- Detect duplicate timestamps and non-monotonic timestamps; policy must be explicit and must not silently deduplicate.
- Do not infer the meaning of the unexplained 4 bytes.
- Fail closed when header/index/record geometry is unknown or ambiguous.

## Synthetic fixture matrix

| Fixture | Expected result |
|---|---|
| Two valid consecutive records in one valid block | Accept both, preserve order |
| OHLC-like bytes outside all declared blocks | Reject; do not discover as records |
| High below Open | Reject semantic validation |
| Non-monotonic timestamps | Reject/quarantine with chronology error; never sort |
| Exactly one valid record in a block | Accept exactly one |
| Empty valid block | Accept block metadata, zero records |
| Truncated final record | Reject block/file with truncation reason |
| Header shorter than minimum confirmed structure | Reject before index parsing |
| Index offset before data region / beyond EOF | Reject |
| Block end beyond EOF | Reject |
| Two blocks overlap | Reject unless authoritative format evidence explicitly allows it |
| Duplicate timestamps | Flag/reject according to a frozen explicit policy |
| Unknown 4-byte tail | Preserve opaque bytes; do not assign semantics |
| Record stride differs from candidate 60 bytes | Do not parse using 60-byte assumption; fail closed |
| NaN/Inf or impossible price values | Reject semantic validation |

## Required test properties

- Tests must execute against the actual independent parser implementation, not a separately re-created approximation of its logic.
- Positive and negative fixtures must be generated deterministically and checked into source as small synthetic byte arrays/builders.
- Each rejection must expose a stable machine-readable reason code and byte/block/record location where known.
- Property tests must prove that parsing is deterministic and does not mutate input bytes.
- Fuzzing may be added after deterministic boundary tests; fuzz success does not replace format evidence.

## Source-resolution gate

Before implementing a real decoder, produce an evidence table for:
- header fields and exact byte ranges;
- block-index entry structure and count source;
- offset base (file-relative, block-relative, or other);
- block length/end semantics;
- record field offsets, widths, signedness, endianness, scaling, and timestamp unit;
- record stride and the unexplained 4-byte difference;
- empty/single-record block representation.

Each item must cite an authoritative format source or be independently corroborated by multiple known-good reference samples. Unresolved items stay explicitly unresolved.

## Real-copy gate

Only after the synthetic parser suite passes and the source-resolution table is complete:
1. obtain explicit authorization for a stable copy of a non-live/closed artifact;
2. preserve original bytes and record source metadata without publishing the artifact;
3. parse the copy in an isolated offline process;
4. compare timestamps and OHLC values against an independent trusted MT5 export for the same symbol/date range;
5. report missing, extra, duplicate, and mismatched records;
6. keep the output quarantined until reconciliation passes.

## Exit criteria

This workstream is complete only when:
- format geometry is evidence-backed;
- all mandatory fixtures pass against the actual parser;
- the parser fails closed on malformed inputs;
- deterministic receipts are produced;
- independent reference reconciliation passes;
- no live MT5/Runner state was changed.

Until then, status remains **NOT VALIDATED — NOT FOR HISTORICAL DATASET USE**.
