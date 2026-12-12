# Robustness Dataset Identity Guard

**Date:** 2026-12-12  
**Status:** IMPLEMENTED IN RESEARCH BRANCH — RUNTIME TESTS NOT YET EXECUTED  
**Repository:** `wareshgold/xauusd-strategy-a`  
**Branch:** `research/quant-analytics-data-contract-20261212`  
**Baseline:** `8b59316a48f53b1c04c009919b7ed47c7a1bf1c3`

## Change

The Stability → Robustness boundary now compares the incoming dataset against the validated upstream Stability `ResearchRecord` before downstream registry registration.

Checks added:
- Exact `dataset_id`, dataset role, and `data_revision`.
- Exact dataset fingerprint, which includes the source content hash, time window, source identifier, and data revision.
- Upstream content SHA-256 and artifact ID when present in the record.
- Actual artifact byte size against the upstream record when present.

A mismatch raises `RobustnessFactoryError` before downstream registration or execution.

## Regression coverage authored

The former characterization tests that accepted identity substitution were replaced with rejection tests for:
- dataset ID drift;
- role drift;
- data revision drift;
- start-time drift;
- end-time drift;
- source drift;
- artifact-byte drift.

Existing positive handoff, SHA mismatch, and readiness-snapshot drift tests remain.

## Important limits

- This is a narrow provenance guard at the inspected Stability → Robustness boundary.
- It does not establish that all Factory handoffs or all downstream stages are protected.
- It does not change strategy geometry, fill semantics, execution assumptions, or canonical configuration.
- Test source was committed, but no Python test suite or CI workflow has been executed in this environment. Runtime status remains **UNVERIFIED** until the branch is checked out and the targeted tests plus full Factory suite pass.
- No package was installed; no Runner, MT5, Telegram, or production service was touched.
