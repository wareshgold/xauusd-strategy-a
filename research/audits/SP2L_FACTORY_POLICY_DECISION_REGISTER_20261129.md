# SP2L Factory Policy Decision Register

**Date:** 2026-11-29  
**Status:** OPEN — decision inventory only; no policy-owner approvals recorded  
**Classification:** Research governance / software policy; NOT canonical strategy geometry; NOT production authority  
**Parent evidence:** PR #434, commit `975f98d2f7ce83afada094639900aff082e2995e`  
**Purpose:** Consolidate unresolved Factory governance decisions into an explicit, reviewable register so implementation does not silently turn code behavior, historical wording, or AI proposals into policy.

---

## 1. Authority and operating rules

This register is a decision queue, not a specification that authorizes implementation.

1. **Source meaning outranks backtest performance.** A software convenience, passing test, favorable result, or existing implementation does not establish strategy or policy meaning.
2. **Only explicit source-confirmed or human-approved decisions may become canonical.** Each decision must retain its evidence, authority, scope, and approval record.
3. **Observed code is not approved policy.** Existing behavior is recorded as `CODE-OBSERVED`; it must not be described as intended merely because it executes.
4. **Proposals are non-binding.** Any option listed below is a question for the policy owner, not a default, recommendation, or implementation instruction.
5. **Fail closed on unresolved authority.** Do not add guards, allowlists, lifecycle transitions, migrations, or route behavior based on an unanswered question.
6. **No strategy geometry is decided here.** P-Gap, AB=CD anchors/tolerance, fill semantics, entry/exit semantics, SL/TP anchors, pending lifetime, and execution semantics belong to source resolution.
7. **No production authority.** This register does not freeze a strategy, establish statistical edge, approve a dataset as Validation/Holdout, or authorize BUY/SELL decisions or MT5 execution.
8. **Human decision record required.** An approval must identify the decision ID, exact selected rule, evidence/source, approver/authority, date, effective revision, and any superseded decision. Silence or a merged documentation PR is not approval.

### Status vocabulary

- `SOURCE-CONFIRMED`: directly supported by an authoritative source for the stated scope.
- `CODE-OBSERVED`: behavior verified in inspected source; intent/policy not thereby approved.
- `HISTORICAL-SNAPSHOT`: statement found in a named historical project record; current applicability must be assessed.
- `UNRESOLVED — OWNER DECISION`: requires explicit human decision or authoritative source.
- `PROPOSED OPTION — NON-BINDING`: possible approach to evaluate; not approved and not canonical.
- `APPROVED`: may be used only after an explicit, attributable human decision is recorded here or in a linked signed decision record.

No item in this initial register is marked `APPROVED`.

---

## 2. Evidence baseline

This register is based on the following repository evidence already reviewed in the stacked research branch:

| Evidence | What it supports | What it does not establish |
|---|---|---|
| `research/contracts/SP2L_FACTORY_PROVENANCE_BINDING_CONTRACT_V2_20261124.md` | Provenance design baseline; proposed Freeze Record, Dataset Binding, handoff lineage, lifecycle and durability concerns; explicit non-goals and human authority boundary. | A signed policy decision, implemented durable storage, canonical geometry, or production approval. |
| `research/audits/SP2L_FACTORY_SNAPSHOT_LINE_RECONCILIATION_20261125.md` | Full-text reconciliation of four named historical snapshots; source/code discrepancy inventory; unresolved route, Freeze, Purpose, Holdout and lifecycle questions. | Formal policy sign-off. |
| `research/audits/SP2L_FACTORY_HOLDOUT_PRIOR_USE_CALL_PATH_AUDIT_20261125.md` | Reviewed prior-use call-path findings: helper exists but no reviewed automatic call site; same-ID repeat not rejected by helper; ledgers are in-memory; Purpose uses a limited blocklist. | Proof that a real Holdout was reused/contaminated, exhaustive review of every possible entry point, or the intended reuse policy. |
| `research/audits/SP2L_FACTORY_SYNTHETIC_CHARACTERIZATION_FIXTURE_PLAN_20261125.md` and PR #433 tests | Proposed/observed synthetic characterization boundaries; examples of current behavior that should not be confused with approval. | Permission to resolve policy questions or evidence of market edge. |
| Historical Handoff Snapshot `20261028` (as reconciled in the snapshot audit) | Fresh Holdout boundary date and interval recorded there; protected research/production boundary; preservation of historical journal anomalies. | Exact interval overlap, timezone, partial/derived-data, or prior-use semantics beyond what is explicitly written. |

**Review boundary:** The parent audit and snapshot reconciliation are scoped evidence. They do not claim every possible code entry point, every historical local command, or all current operational state has been re-audited.

---

## 3. Decision register

### GOV-001 — Fresh Holdout prior-use semantics

- **Status:** `UNRESOLVED — OWNER DECISION`
- **Evidence:** Prior-use Call-Path Audit §§1–5; Provenance Contract §§7, 9; Snapshot Reconciliation §§3–6.
- **Code-observed:** `DatasetRegistry.assert_no_holdout_reuse` checks matching content SHA or dataset fingerprint under a different Dataset ID within the current Registry instance. It does not reject same-ID matches. No reviewed Factory/Runner call path invokes it. Usage/Run/Registry ledgers are in-memory.
- **Decision required:** What exactly counts as a prior use of a Fresh Holdout, and is the Holdout single-use?
- **Questions to resolve:**
  1. Is any second research consumption prohibited, or are specific read-only/audit/recovery operations permitted?
  2. Does identity mean Dataset ID, content SHA-256, DatasetArtifact ID, composite fingerprint, time interval, derived-data lineage, or an explicit combination?
  3. Is repeat use under the same Dataset ID treated the same as reuse under a different ID?
  4. Does a failed, rejected, interrupted, or incomplete run consume the Holdout?
  5. Is a retry of the same immutable job a recovery of one use, or a new use?
  6. Does Validation share the same policy or have a separate rule?
- **Non-binding options for owner evaluation:** single-use by immutable content identity; single-use by registered Dataset identity; explicitly classified retry/recovery; or a separately defined audit-only access class. These options are not recommendations or defaults.
- **Implementation gate:** No new prior-use guard, policy test, allowlist, or consumption-state transition until the owner selects the identity and lifecycle semantics.

### GOV-002 — Durable prior-use and research ledgers

- **Status:** `UNRESOLVED — OWNER DECISION`
- **Evidence:** Prior-use Audit §5; Provenance Contract §§3.2, 3.6, 4, 9.
- **Code-observed:** Dataset Registry, Usage Ledger, and Run Ledger are process-local in-memory structures; Runner duplicate-job protection is instance-local.
- **Decision required:** Which persisted record is authoritative across restarts, machines, and concurrent workers?
- **Questions to resolve:** Required durability scope; authoritative storage/root of trust; append-only and tamper-evidence requirements; concurrency/locking; backup/restore; crash consistency; failed/incomplete run representation; idempotency and retry behavior; retention and audit access.
- **Non-binding options:** transactional database; append-only event journal with verified snapshots; or another explicitly specified durable store. Hash chaining alone must not be represented as tamper-proof.
- **Implementation gate:** No persistence migration or claim of restart-safe Holdout enforcement until storage authority, recovery, concurrency, and failure semantics are approved.

### GOV-003 — Purpose authorization by station and Dataset role

- **Status:** `UNRESOLVED — OWNER DECISION`
- **Evidence:** Prior-use Audit §4; Snapshot Reconciliation §§3–6; Provenance Contract §8.
- **Code-observed:** Validation/Holdout roles currently reject a limited blocklist (`DEVELOPMENT`, `OPTIMIZATION`, `PARAMETER_FIT`). The characterization test in PR #433 shows an unknown non-empty Purpose is accepted by the current code.
- **Decision required:** Exact allowed Purpose vocabulary for each station × Dataset role × operation, including read, validation, holdout, forward preparation, audit, retry, and recovery where applicable.
- **Questions to resolve:** Whether Purpose is an enum or versioned policy; whether combinations are allowed; treatment of unknown/legacy values; migration of existing records; who may authorize exceptions.
- **Non-binding options:** exhaustive allowlist per station/role; versioned Purpose policy; explicit exception records. No option is approved.
- **Implementation gate:** Do not add guessed enum members or convert the blocklist into an assumed allowlist before approval.

### GOV-004 — Route policy and Validation → Robustness mismatch

- **Status:** `UNRESOLVED — OWNER DECISION`
- **Evidence:** Provenance Contract §3.3; Snapshot Reconciliation §§3–6.
- **Code-observed:** Global handoff declarations include Validation → Robustness, while the inspected RobustnessFactory accepts only a Stability source handoff. Stability → Robustness currently checks same SHA and Artifact ID; Validation → Robustness is therefore declared but not executable through that factory path.
- **Decision required:** Is Validation → Robustness intended, obsolete, or missing implementation? What are the approved source/destination Dataset transition rules for every route?
- **Questions to resolve:** Intended route graph; station authority; same-vs-distinct Dataset identity per route; role and interval binding; secondary input lineage; exact source event requirements; treatment of legacy handoffs.
- **Non-binding options:** remove/retire the declared route; implement it under a separately approved contract; or retain it as unavailable until source/owner evidence exists.
- **Implementation gate:** No route added, removed, or generalized from another route. In particular, do not assume every downstream stage reuses or replaces the upstream Dataset.

### GOV-005 — Human-authorized Strategy Freeze Record

- **Status:** `UNRESOLVED — OWNER DECISION`
- **Evidence:** Provenance Contract §§3.5, 4.1, 6; Snapshot Reconciliation §§3–6.
- **Code-observed:** Existing strategy revision/readiness binding and caller-supplied Boolean flags are not independently verifiable human authorization.
- **Decision required:** Who can freeze a Strategy revision, what exact evidence is signed, and how can a Freeze be independently verified and superseded?
- **Questions to resolve:** Authorized identity/role; exact strategy and manifest digests; source commit; timestamp/time standard; signature mechanism; revocation/supersession; freeze scope; relationship to Validation/Holdout eligibility; immutable audit record.
- **Non-binding options:** signed Freeze Record; approval through a controlled review workflow; or another independently verifiable human authorization mechanism.
- **Implementation gate:** A Boolean, readiness snapshot, PR merge, or AI-authored record must not be treated as Freeze authority.

### GOV-006 — Fresh Holdout temporal independence and derived-data lineage

- **Status:** `UNRESOLVED — OWNER DECISION`
- **Evidence:** Historical Handoff Snapshot interval/boundary as reconciled in Snapshot Reconciliation §2; Provenance Contract §7.
- **Historical evidence:** The Handoff Snapshot records the Raw Tick Bid/Ask interval `[2026-08-21T00:00:00Z, 2026-09-19T00:00:00Z)` and a Fresh Holdout boundary beginning `2026-09-19`. This attribution is to the Handoff Snapshot, not the Candidate Lab Snapshot.
- **Decision required:** What proves temporal independence for a candidate Validation or Fresh Holdout dataset?
- **Questions to resolve:** Timestamp source; timezone normalization; interval inclusivity; gaps and overlapping partitions; boundary equality; late-arriving/corrected records; tick vs M1 lineage; partial-window reuse; resampling/aggregation; features, labels, caches, and derived artifacts built from pre-boundary or post-boundary observations.
- **Non-binding options:** interval-based disjointness plus explicit lineage graph; source-event lineage; or another evidence-backed independence test. No interval or derived-data rule is inferred here.
- **Implementation gate:** Do not infer independence from different Dataset IDs, different hashes, a date label, or a nominal boundary alone.

### GOV-007 — Dataset identity and station handoff binding

- **Status:** `UNRESOLVED — OWNER DECISION`
- **Evidence:** Provenance Contract §§3.3–3.4, 4.2–4.6; Snapshot Reconciliation §§3–4.
- **Code-observed:** Current handoff and record structures bind several identities, including job/run/record/evidence and in some paths Dataset SHA and Artifact ID. Contract v2 identifies missing or optional first-class bindings and route-specific differences.
- **Decision required:** Which Dataset fields must be carried and compared on each route?
- **Questions to resolve:** Dataset ID, role, data revision, interval/window, content SHA, artifact ID, byte size, composite fingerprint, observation identity, secondary inputs, derived-data parents, and source event. Define route-specific equality/distinctness rather than a universal rule.
- **Non-binding options:** route-specific typed Dataset Binding; explicit input-binding collection for multi-input adapters; versioned handoff schemas.
- **Implementation gate:** No field is declared mandatory or equal/different on all routes without route-level source/owner evidence.

### GOV-008 — Lifecycle, retries, and contradictory terminal events

- **Status:** `UNRESOLVED — OWNER DECISION`
- **Evidence:** Snapshot Reconciliation §§2, 3, 6; Provenance Contract §§4.7, 9; historical DISCOVERY-1 journal anomaly recorded in Handoff Snapshot.
- **Historical evidence:** A duplicate COMPLETED event anomaly was recorded; the historical instruction is to preserve original evidence and not truncate, rewrite, replay, auto-repair, or infer trust.
- **Decision required:** Define authoritative lifecycle states and permitted transitions for queued, running, completed, failed, interrupted, rejected, retried, and recovered work.
- **Questions to resolve:** Exactly-once vs at-least-once semantics; idempotency key; duplicate terminal events; partial outputs; event ordering; crash recovery; retry lineage; operator intervention; preservation and reconciliation of conflicting history.
- **Non-binding options:** append-only lifecycle events with deterministic reducer and explicit conflict state; or another auditable state machine.
- **Implementation gate:** Do not auto-repair historical journals or treat duplicate terminal events as harmless without explicit evidence and authorization.

### GOV-009 — Evidence Integrity Monitor vs Research lineage

- **Status:** `UNRESOLVED — OWNER DECISION`
- **Evidence:** Snapshot Reconciliation §§3, 6; Provenance Contract §§4, 5, 13.
- **Decision required:** Define the boundary and interaction between evidence artifact integrity/version/duplicate monitoring and Dataset/Run/Record lineage.
- **Questions to resolve:** Which component owns artifact identity, content version, duplicate detection, provenance links, retention, and conflict resolution? How are artifact updates distinguished from new research observations?
- **Implementation gate:** Do not let a monitor's duplicate/version decision silently authorize, reject, or rewrite research Dataset/Run lineage.

### GOV-010 — Adapter trust boundary and undeclared inputs

- **Status:** `UNRESOLVED — OWNER DECISION`
- **Evidence:** Provenance Contract §§3.1, 4.2–4.6; Snapshot Reconciliation §§3–4.
- **Code/contract observation:** Before/after hashing a declared local artifact does not prove arbitrary Adapter code consumed only those bytes. Undeclared, indirect, remote, cached, or secondary inputs can fall outside the current observation contract.
- **Decision required:** What input boundary is required for a research result to be considered reproducible and provenance-complete?
- **Questions to resolve:** Declared input manifest; secondary artifact binding; remote/stream readers; cache and environment dependencies; deterministic transformation code; dependency versions; clock/randomness; network access; Adapter review/trust model.
- **Non-binding options:** strict declared-input sandbox; typed multi-input bindings; reproducible environment manifest; separately governed remote-reader contract.
- **Implementation gate:** Do not claim complete provenance from a single-file SHA check where the Adapter may consume additional inputs.

### GOV-011 — Evidence Integrity and historical journal preservation

- **Status:** `HISTORICAL-SNAPSHOT` + `UNRESOLVED — OWNER DECISION`
- **Evidence:** Handoff Snapshot historical DISCOVERY-1 anomaly; Snapshot Reconciliation §§2, 6.
- **Decision required:** What formal, non-destructive process authorizes reconciliation annotations for anomalous historical records without modifying original evidence?
- **Questions to resolve:** Who may attest; what immutable supplemental record is required; how conflicting events are represented; how corrected interpretations link to originals; what evidence must be retained.
- **Implementation gate:** Original journal bytes and historical artifacts remain untouched absent explicit authorization and a separately reviewed preservation plan.

---

## 4. Source-resolution items — deliberately outside this policy register

The following are not Factory governance choices and must not be settled by selecting a software design or by optimizing backtest outcomes. They require authoritative strategy-source resolution and, where source meaning remains ambiguous, remain `UNRESOLVED`.

| ID | Subject | Required evidence before canonicalization |
|---|---|---|
| SRC-001 | P-Gap formula and measurement anchors | Exact authoritative source wording/diagram and deterministic interpretation; no inferred formula. |
| SRC-002 | AB=CD point anchors, leg construction, and tolerance | Source-defined points, measurement method, tolerance, and edge cases; no assumed textbook pattern. |
| SRC-003 | Spike definition and 2-Leg sequencing | Authoritative definitions, ordering, candle/timeframe semantics, and boundary cases. |
| SRC-004 | Fill semantics | Source-confirmed touch/penetration/price-side/order-fill meaning; OHLC approximation must not be silently substituted for tick evidence. |
| SRC-005 | Entry, SL, TP, and anchor semantics | Explicit source rules for price reference, candle extreme/body, spread, and order type. |
| SRC-006 | Pending-order lifetime and cancellation | Source-confirmed expiry, invalidation, and cancellation semantics. |
| SRC-007 | Execution semantics | Source-confirmed Bid/Ask, spread, slippage, commission, partial fills, gaps, and event ordering. |

**Boundary:** The Factory Policy Decision Register may govern how evidence and decisions are recorded, but it cannot decide any SRC item. No synthetic fixture is allowed to encode an unresolved geometry choice as expected truth; ambiguous cases must be labeled as characterization or deferred.

---

## 5. Decision record template

For every owner decision, add a dated record using this structure. Do not mark an item approved based on an informal inference.

| Field | Required content |
|---|---|
| Decision ID | Stable ID from this register. |
| Decision | Exact normative rule selected, including scope and exceptions. |
| Evidence | Source path, revision, page/line/figure, artifact digest, or explicit statement that no source exists and this is an owner policy decision. |
| Authority | Human approver and role; identify the policy owner. |
| Approval | Explicit approval reference (review, signed record, or equivalent attributable action). |
| Effective revision | Policy/schema version and effective date. |
| Supersedes | Prior decision ID, if any. |
| Implementation/test impact | Exact changes authorized; must not exceed the approved decision. |
| Open caveats | Remaining ambiguities and prohibited assumptions. |

### Decision log

| Date | Decision ID | Outcome | Authority/evidence | Effective revision |
|---|---|---|---|---|
| — | — | No approvals recorded in this initial register. | — | — |

---

## 6. Work sequencing and gates

1. **Owner review:** Resolve or explicitly defer the decision IDs in Sections 3–4. Related decisions may be grouped only when the authority and evidence are the same.
2. **Evidence completion:** For source-defined matters, capture exact source excerpts/figures and independent interpretation review. For owner policy matters, record the explicit policy decision.
3. **Contract update:** Only after approval, update the relevant contract with normative language and versioning.
4. **Synthetic fixtures:** Derive positive, negative, boundary, retry, restart, and conflict fixtures from the approved contract. Fixtures characterize approved rules; they do not create them.
5. **Implementation:** Make the smallest stage-specific code change, preserving existing evidence and avoiding unrelated refactors.
6. **Untouched validation:** Keep development and validation data roles/identities separated under the approved contract.
7. **Robustness/stability and Fresh Holdout:** Proceed only after route, Freeze, prior-use, temporal-independence, and durable-lineage gates are satisfied.
8. **Production readiness:** Requires a separate human decision and the full research evidence chain. This register grants no production permission.

## 7. Explicit non-goals and safety record

This change is documentation-only. It does not:
- alter Python source, tests, schemas, runtime configuration, CI workflows, or Factory behavior;
- create or approve any policy decision;
- define SP2L geometry, P-Gap, AB=CD, fill, order, or execution semantics;
- classify any actual dataset as Validation or Fresh Holdout;
- execute Factory, MT5, a Runner, market-data processing, Validation, Holdout, or Forward;
- modify historical journals, local files, terminal state, or production configuration;
- establish a statistical edge or authorize trading.

**Initial disposition:** All governance items remain open pending explicit owner decisions. Source-resolution items remain separate. This document is a decision inventory, not a canonical policy contract.
