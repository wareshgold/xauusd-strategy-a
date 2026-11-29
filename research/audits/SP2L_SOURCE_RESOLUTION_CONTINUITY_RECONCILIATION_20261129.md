# SP2L Source-Resolution Continuity Reconciliation

**Date:** 2026-11-29  
**Status:** READ-ONLY HISTORICAL EVIDENCE RECONCILIATION — NO NEW ADJUDICATION  
**Scope:** Existing primary-source archive and prior source-resolution records for SP2L Strategy A  
**Authority:** Research evidence only; NOT canonical geometry; NOT a Freeze Record; NOT production authority  
**Source artifact identity:** `strtjy_sp2l_strategy_subtitle_7hec5mo3d3u_7899aa08.mp4`  
**Registered SHA-256:** `ef50f60bb55b388fd18762811f3e4e5173ccc188f77606ea6fe95623806a71d9`  
**Parent:** PR #435, commit `7aa4ee27b9af48eea66c02ecfeac3df9a864aeec`

---

## 1. Why this reconciliation exists

The current Factory governance work must not restart or overwrite the earlier SP2L source-resolution effort. The repository contains substantial historical evidence work, including a preserved primary video, transcript cross-resolution, frame audits, source-discrimination fixtures, author-implementation crosswalks, negative-resolution passes, and explicit stop/freeze gates.

This document consolidates the relevant historical state into one continuity record so subsequent work can:
- reuse the existing evidence rather than repeat broad searches;
- distinguish source-confirmed concepts from executable geometry;
- distinguish primary-source evidence from author-implementation evidence and secondary-hosted candidates;
- preserve known disagreements and unresolved dimensions;
- avoid treating a completed search/coverage audit as a geometry freeze.

**This is a read-only reconciliation of existing records. It does not inspect new source material, adjudicate candidates, define geometry, or change any implementation.**

---

## 2. Evidence hierarchy and immutable source identity

### 2.1 Primary source archive

The Library archive `SP2L Original Source Archive — 2026-09-17` records:

- Original video filename: `strtjy_sp2l_strategy_subtitle_7hec5mo3d3u_7899aa08.mp4`
- Duration: `4155.666667` seconds (~69:15.67)
- Video: 640×360, 30 fps; 124,670 frames
- Registered SHA-256: `ef50f60bb55b388fd18762811f3e4e5173ccc188f77606ea6fe95623806a71d9`
- Evidence package: 30 preserved frames, source metadata, visual evidence ledger, geometry status register, frame register, and source hash record.

The source archive states that the hash was recomputed from the uploaded source file on 2026-09-17 and matched the research record. The original source is not to be replaced with a re-encoded copy when fidelity matters.

### 2.2 Evidence classes used in this reconciliation

| Class | Meaning | Permitted use |
|---|---|---|
| **TIER-1 PRIMARY VIDEO / TRANSCRIPT** | User-supplied original training video and its archived transcript/frame observations. | Establish only what is explicit or uniquely visible/audible in the source. |
| **AUTHOR-ASSOCIATED PAGE** | Author-associated SP2L page; historical retrieval note records indexed text while direct retrieval returned HTTP 403. | Source evidence with retrieval limitation explicitly retained. |
| **AUTHOR-OWNED IMPLEMENTATION** | Public PythonTraderBot code crosswalk attributed to its author. | Implementation comparison and candidate characterization only; not automatic proof of current teaching-source meaning. |
| **AUTHOR-ATTRIBUTED LEGACY MATERIAL** | Legacy educational material attributed to the author but surfaced via secondary hosting. | Candidate evidence only unless tied directly and unambiguously to the current SP2L source. |
| **CODE-OBSERVED / RESEARCH CANDIDATE** | Expressions used by a repository implementation or research runner. | Reproducibility/implementation analysis only; cannot define source meaning. |
| **GENERIC TA / THIRD-PARTY CONVENTION** | General trading terminology or conventional harmonic/gap/pivot rules. | Not an authority for Strategy A geometry. |

A source statement can confirm a concept without determining an executable OHLC formula. The existence of an implementation that calculates a value does not make that value source-confirmed.

### 2.3 Principal historical repository records

The following records were inspected for this continuity reconciliation:

- PR #123 — G384 source-required closure / current-corpus stop condition.
- PR #142 — F8–F15 source-resolution consolidation and finite next-gate plan.
- PR #151 — authoritative transcript cross-resolution and transcript artifact registration.
- PR #157 — Frozen Geometry readiness gate.
- PR #167 — evidence candidate package and conservative manual-adjudication worksheet.
- PR #173 — project state snapshot and manual-adjudication gate/template.
- PR #179 — post-adjudication Frozen Geometry review gate.
- PR #185 — source-video frame audit and C01–C08 adjudication briefs.
- PR #222 — trigger/order lifecycle forensic and temporal pending-order reconstruction.
- PR #227 — Batch 34 primary sequence geometry forensic.
- PR #228 — Batch 35 author-associated P-Gap / trigger / SL / 2X source pass.
- PR #229 — Batch 36 P-Gap candidate construction forensic.
- PR #230 — Batch 37 P-Gap mirror/indexing negative resolution.
- PR #231 — Batch 38 author-implementation crosswalk.
- PR #232 — Batch 39 primary-video AB=CD forensic.
- PR #242 — Batch 39 AB=CD closure attempt.
- PR #261 — later source-reconstruction package, including F8/F10/F11/F14 audits and source/frozen-geometry gate reconciliation.

The PR numbers identify historical evidence records; their existence or merge status is not a human geometry adjudication.

---

## 3. Important distinction: search closure is not geometry closure

The historical records use more than one meaning of “Source Resolution”:

1. **Search-process closure:** PR #123 / G384 states `SOURCE RESOLUTION: PASS / CLOSED FOR CURRENT CORPUS`. Its stated meaning is that the open-ended search across the then-current primary corpus was stopped because no authoritative artifact supplied the missing executable boundaries. It explicitly keeps Frozen Geometry BLOCKED and canonical DEV, historical optimization, live signals, and production unauthorized.
2. **Executable-geometry readiness:** PR #142, PR #157, PR #173, PR #179, and the 2026-09-20/21 audits use Source Resolution to describe whether executable dimensions have been uniquely source-discriminated. Those records keep the required dimensions PARTIAL/UNRESOLVED and Frozen Geometry BLOCKED.

These statements are compatible when their scopes are kept separate:

- The search of the existing corpus can be closed.
- The source-supported semantic core can be recorded.
- Executable geometry can still remain unresolved.
- New source-resolution work should reopen only when genuinely new Tier-1/Tier-2 evidence becomes available.
- No further synthetic-fixture cycle or backtest may be used to manufacture a missing source discriminator.

**Current continuity disposition:** EXISTING-CORPUS SEARCH STOP CONDITION PRESERVED; EXECUTABLE GEOMETRY NOT FROZEN.

---

## 4. Reconciled source-supported semantic core

The records consistently support the following concepts/relationships. They are not, by themselves, complete executable rules:

1. SP2L means Spike → 2 Leg: a directional spike, correction, and subsequent second leg.
2. Breakout/follow-through is part of the taught sequence; P-Gap is a source-recognized validity concept and is distinguished from E-Gap/Common-Gap.
3. Correction is a meaningful phase in the entry sequence; the source teaches a Pending Limit concept rather than permitting a market-close convention to be substituted arbitrarily.
4. The second-leg trigger concept is directionally described: in the bullish example the corrective candle reaches the prior candle's low; in the bearish example it reaches the prior candle's high.
5. Entry direction follows the spike direction after the second-leg trigger concept.
6. Entry and the lower SL/risk reference are distinct concepts.
7. SL is described as being behind the candle from which the spike originated; exact executable price boundary is not fixed.
8. Pending orders can persist and may be deleted/replaced as later candles form; the mandatory predicate is not fixed.
9. The source describes one-, two-, and three-candle constructions and Bar/Key-Bar confirmation variants; a complete machine classifier and precedence are not fixed.
10. AB=CD is explicitly part of SP2L; Leg 2 is expected to be approximately/effectively equal in magnitude to Leg 1.
11. 2X is a distinct, optional second-position concept in the transcript/source material; the exact universal anchor, sizing, and lifecycle remain unresolved.
12. TP1 and TP2 are named source concepts; exact universal formulas and lifecycle remain unresolved.
13. Bearish worked examples exist; they do not establish a complete field-by-field deterministic mirror for every unresolved geometry dimension.
14. Round Level is a source concept with multiple spacing examples; no universal spacing/rounding algorithm is established.

These semantic statements must not be expanded into exact candle indices, price fields, thresholds, tolerances, buffers, or fill rules unless the source itself uniquely supplies them.

---

## 5. Executable geometry status matrix

| Dimension | Reconciled source evidence | Non-canonical implementation/candidate evidence | Current executable status |
|---|---|---|---|
| **P-Gap** | P-Gap is a distinct SP2L concept and part of valid-breakout/spike validity; source distinguishes it from E-Gap/Common-Gap. | Legacy author-attributed material has a bullish candidate comparing an earlier candle high with a current candle low. Batch38 author-owned code uses fixed local indexing and a configurable threshold, including a bearish code mirror. | **UNRESOLVED.** Exact current-SP2L indexing, qualifying candle(s), OHLC boundary, equality/zero-width handling, threshold, and source-confirmed bearish P-Gap mirror are not frozen. |
| **F8 — swing selection** | Multiple local structural points are visibly marked; structural swings are relevant. | Batch38 author implementation uses a fixed `-4/-3/-2/-1` local candle window. | **PARTIAL / UNRESOLVED.** No source-confirmed universal swing selector, pivot window, wick/body field, candidate precedence, or dynamic update rule. |
| **F9 — entry / Leg-2 start** | Corrective Pending Limit and second-leg trigger concepts are supported; Entry is distinct from Leg-2 start. | Author implementation has a pending-setup-to-trigger state model and a concrete local trigger. | **PARTIAL / UNRESOLVED.** Exact entry price anchor, Leg-2 start endpoint, trigger/activation boundary, and fill semantics remain unresolved. |
| **F10 — invalidation / SL** | Entry and SL are distinct; SL is related to/behind the spike-origin candle; return through relevant structure relates to invalidation. | Author implementation uses the origin candle's low/high in inspected versions. | **PARTIAL / UNRESOLVED.** Exact OHLC field, wick/body choice, buffer, spread adjustment, touch/penetration/close event, and exact origin mapping remain unresolved. |
| **F11 — pending lifecycle** | Pending Limit can exist; deletion/new-order behavior is described when later candles and stop distance change. | Author implementation has a pending-state model. | **PARTIAL / UNRESOLVED.** Mandatory delete/retain/replace predicate, timeout, replacement price, modify-vs-cancel/recreate, multiple-candidate precedence, and full lifecycle are unresolved. |
| **F12 — trigger classifier** | P-Gap-valid BO, up/down previous-candle low/high trigger concept, and 1/2/3-candle / Bar/Key-Bar family are source-described. | Author implementation encodes one specific local trigger expression. | **PARTIAL / UNRESOLVED.** Exact exhaustive classifier, overlap/precedence, intrabar activation, fill event, and broker semantics are not established. |
| **F13 — 2X** | Optional second-position concept is source-supported. The transcript discusses approximately half-target-distance placement; the author-associated page records a 50%-of-entry-to-SL-distance relation. | Batch38 implementation calculates a half-risk offset and a 2.0 volume multiplier. | **PARTIAL / UNRESOLVED.** The reference-distance descriptions are not yet reconciled as the same universal anchor. Whether 2X is always used, exact anchor, sizing, activation, shared SL/TP, and lifecycle remain unresolved. |
| **F14 — AB=CD** | AB=CD is explicit; Leg2≈Leg1 magnitude relationship is source-confirmed. | No explicit A/B/C/D calculation was found in the inspected author Python implementation. | **PARTIAL / UNRESOLVED.** A/B/C/D endpoints, observed-vs-projected D, OHLC field, measurement convention, and tolerance remain unresolved. |
| **F15 — bearish mirror** | Bearish examples and the up/down second-leg trigger reference exist. | Author implementation contains a directional code mirror for some local expressions. | **PARTIAL / UNRESOLVED.** No complete independent source proof for every bearish P-Gap, swing, entry, invalidation, target, and lifecycle rule. |
| **F16 — Round Level** | Round Level is shown with multiple point-spacing examples. | No decisive universal author-code algorithm was identified in the inspected crosswalk. | **PARTIAL / UNRESOLVED.** Exact interval, rounding method, context, and role in setup qualification remain unresolved. |
| **TP1 / TP2** | Both are named and shown as distinct target concepts. | A particular author implementation uses configured target behavior. | **PARTIAL / UNRESOLVED.** Universal formula, anchors, ordering, optionality, and lifecycle remain unresolved. |
| **Fill / execution** | Pending Limit use and executed positions are demonstrated; this does not identify the precise fill event. | Live and backtest code paths use their own execution mechanisms. | **UNRESOLVED.** Touch, wick penetration, close, next-bar, Bid/Ask, spread, slippage, partial fills, and event ordering are not inferred. |

**No row above is a canonical executable rule.**

---

## 6. Specific evidence conflicts and interpretation boundaries

### 6.1 P-Gap: author code is not the teaching formula

Batch38 records author-implementation expressions:

- bullish candidate: `low[-2] > high[-4] + P_GAP_PRICE`;
- bearish code mirror: `high[-2] < low[-4] - P_GAP_PRICE`;
- the threshold is configurable/version-dependent.

Batch36/37 and the P-Gap Final Source Boundary Audit explicitly retain current-SP2L indexing, mirror, OHLC boundaries, zero-width handling, threshold, and qualifying-candle semantics as unresolved.

**Reconciliation:** Batch38 provides valuable author-implementation evidence, but it does not supersede the negative primary-source finding. The code expression and configured threshold remain non-canonical. Do not translate it into a canonical formula or use it to close the source gate.

### 6.2 F13 / 2X: reference-distance descriptions must not be conflated

The archived evidence records:
- transcript discussion of an optional second position and an approximately half-target-distance example;
- the author-associated page's 50%-of-entry-to-SL-distance description;
- author implementation using a half-risk offset and a volume multiplier.

These statements may describe related aspects or different contexts. The existing records do not establish that the target-distance reference and Entry-to-SL reference are always the same measurement or that the implementation's risk/2 expression is the universal source rule.

**Reconciliation:** retain the optional 2X concept as source-supported; keep the exact universal anchor, sizing, and lifecycle unresolved. Do not choose one expression by code or performance.

### 6.3 F14 / AB=CD: magnitude relation is not endpoint geometry

The transcript and primary video support Leg2≈Leg1. Batch39's primary-video closure attempt found no labelled A/B/C/D points, worked numerical measurement, or tolerance in the reviewed frames. The author implementation crosswalk found no explicit AB=CD detector in the inspected Python implementation.

**Reconciliation:** the magnitude concept is source-confirmed; no A/B/C/D anchor or tolerance is available to freeze.

### 6.4 G384 stop condition vs later partial status

G384 closed the broad search for the current corpus. Later source audits continued to classify executable fields as partial/unresolved. The correct reading is not “source geometry passed”; it is “the existing corpus has been searched sufficiently to stop repeating the same search, while executable geometry remains blocked pending genuinely new discriminating evidence.”

---

## 7. Manual adjudication and Frozen Geometry gate

Historical governance records define the following chain:

`Tier-1/Tier-2 evidence → evidence candidate intake → discriminator review → human manual adjudication → Frozen Geometry readiness review → separate human Freeze decision`

Important existing records:

- PR #167 candidate package: explicitly says it does not adjudicate or promote geometry.
- PR #167 worksheet: records conservative `REMAINS_BLOCKED` assessments for C01–C08 and says it is a worksheet, not a human approval.
- PR #173 manual-adjudication contract/template: AI may prepare evidence and questions; the human adjudicator must decide whether the source uniquely discriminates.
- PR #179 post-adjudication gate: all ten executable dimensions remain BLOCKED before attributable human records; `READY_FOR_FREEZE_REVIEW` is not itself a freeze.
- PR #157 readiness gate: only all required dimensions manually adjudicated can reach readiness for a separate freeze review.

**Reconciliation result:** the inspected historical worksheet is conservative pre-adjudication evidence, not a signed ManualAdjudication record. No source geometry is promoted by this continuity report. A later human record, if one exists outside the inspected evidence, must be independently retrieved and verified before any status changes.

### Ten required executable dimensions

`p_gap`, `entry_anchor`, `leg2_start`, `structural_invalidation`, `pending_refresh`, `trigger_classifier`, `abcd_anchors`, `abcd_tolerance`, `targets_2x`, `bearish_mirror`.

A partial pass or a code-level expression cannot make the gate READY.

---

## 8. Current project disposition

| Stage | Disposition | Reason |
|---|---|---|
| Source archive / evidence provenance | **PRESERVED** | Original source identity and historical frame/transcript records exist. |
| Source search over current corpus | **STOP CONDITION RECORDED** | G384 says do not repeat broad search without genuinely new authoritative material. |
| Source-supported semantic core | **RECORDED** | Concept-level meanings are supported as listed above. |
| Executable geometry | **BLOCKED** | No complete unique source-supported OHLC/execution specification. |
| Human adjudication | **REQUIRED / NOT IMPLIED BY THIS REPORT** | Worksheet and candidate briefs are not an attributable freeze approval. |
| Frozen Geometry | **BLOCKED** | Ten-dimension gate not demonstrated as passed. |
| Canonical development/validation | **LOCKED** | Must not use an unresolved candidate as canonical Strategy A. |
| Robustness/stability | **RESEARCH-ONLY / NOT A SOURCE DISCRIMINATOR** | Performance cannot resolve source ambiguity. |
| Fresh Holdout | **LOCKED UNTIL APPROVED GATES** | No geometry or eligibility is inferred here. |
| Production / BUY/SELL | **OFF / NOT AUTHORIZED** | No human Freeze and statistical evidence chain is established by this document. |

---

## 9. Next admissible work

1. Preserve this historical evidence and stop broad repeated source hunting.
2. Retrieve any genuinely new Tier-1/Tier-2 source artifact only if one becomes available; verify identity and provenance before interpretation.
3. If no new source exists, keep the relevant dimension unresolved rather than generate more competing fixtures or choose by backtest.
4. If a human adjudication record is supplied, verify the exact source reference, discriminator, decision authority, and scope; then update only the dimensions it actually resolves.
5. After all required dimensions are validly adjudicated, run the existing Frozen Geometry readiness review and require a separate human Freeze decision.
6. Only then plan canonical development and the untouched statistical validation chain.

### User decision boundary

The next human action is **not** to select a P-Gap formula or AB=CD tolerance from the alternatives. It is to confirm whether there is any genuinely new authoritative source material or attributable manual-adjudication record beyond the archived package. If not, the correct outcome is to preserve the existing unresolved statuses and continue with strategy-neutral Factory engineering only.

---

## 10. Safety / non-actions

This reconciliation:
- does not alter source code, tests, manifests, fixtures, runtime settings, or CI workflows;
- does not execute a Factory run, backtest, MT5, Runner, market-data job, Validation, Holdout, or Forward process;
- does not access or modify the original video binary, historical journal, or local MT5 state;
- does not infer or promote P-Gap, AB=CD, entry, SL, pending lifecycle, trigger, 2X, TP, Round Level, fill, or execution rules;
- does not authorize canonical BUY/SELL generation or production execution.

**Final status: HISTORICAL SOURCE EVIDENCE RECONCILED; CURRENT-CORPUS SEARCH STOP CONDITION PRESERVED; EXECUTABLE GEOMETRY BLOCKED; HUMAN ADJUDICATION / FREEZE AUTHORITY NOT IMPLIED.**
