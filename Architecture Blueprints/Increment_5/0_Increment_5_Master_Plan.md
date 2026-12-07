# AgriGrid — Increment 5 Master Plan (DRAFT v0.1 for owner approval)

**Plan ID:** AG-PLAN-INC5-001
**Date:** 2026-12-07
**Status:** APPROVED v1.0 — owner rulings on §11 recorded 2026-12-07 (all five recommendations adopted as put)
**Baseline:** main @ `77da9ea` · schema v7 (migrations 001–007) · 184 requirements (161 FR + 23 NFR) · gate **158/158 across 13 suites** via `python backend/run_gate.py` only
**Schedule intent (owner, Dec 7):** build completes this week; presentation preparation follows.

---

## 1. What Increment 5 is

Two parts, built in dependency order:

- **Part A — Platform Admin portal.** The `compliance_officer` role (portrayed as Platform Admin) grows from a single verification desk into the full operations console defined in the Dec 6 reframing decision: dispute adjudication with escrow unfreezing, account suspension for cause, privileged-account provisioning, and a master read-only audit — every decision a permanent record naming the officer.
- **Part B — Delivered-quantity settlement.** The Dec 7 settlement decision, built on Part A's adjudication: transporter-recorded loaded quantity, buyer-entered received quantity, ±3% tolerance, pro-rata escrow split inside tolerance, automatic dispute outside it.

**Explicitly out of scope:** the agronomist role (deferred to post-presentation Increment 6 by owner decision Dec 7; the Increment 3 registration block stays untouched and is presented as a designed seam); OTP transporter verification (future swap, seam already built); self-service password recovery (parked); binary photo upload infrastructure (see Q1).

## 2. Decisions already made (pinned — not open)

| # | Decision | Source |
|---|---|---|
| D1 | Admin is an operations admin, not a superuser: no money button (adjudication *triggers* the existing service-layer primitives; the system moves the money), no record editing, every decision a permanent record naming a person | Reframing note, Dec 6 |
| D2 | Console structure: one page per job, nav pills, one script per page | Owner rule, Dec 6 |
| D3 | Settlement: dual attestation, tolerance ±3%, settled = received within tolerance, pro-rata release + automatic shortfall refund, fee paid whole on genuine delivery, out-of-tolerance ⇒ auto-Dispute (never completion) | Settlement note, Dec 7 |
| D4 | Compatibility seam: all new quantity fields optional at the API level (unrecorded loaded defaults to listed; confirm without received settles exactly as today). No existing test file is modified | Settlement note, Dec 7 |
| D5 | New business logic lives in a NEW service module; existing services are called, not rewritten (the Inc 4 `payments_service` precedent) | Inc 4 pattern |
| D6 | Money references keep existing formats: release `TRIGGER:<trigger>;REF:TX-<order_id>-SETTLE`, refund `…-REFUND`, fee `…-FEE` / `…-FEE-REFUND` | Inc 2/4 contracts |

## 3. Part A — data model (migration 008)

**New table `officer_decisions`** (append-only; no UPDATE/DELETE paths exist):

| Column | Notes |
|---|---|
| `id` INTEGER PK | |
| `officer_user_id` INTEGER NOT NULL → users | the named person (D1) |
| `decision_type` TEXT | `adjudication` \| `suspension` \| `reinstatement` \| `provisioning` |
| `subject_type` TEXT | `order` \| `user` |
| `subject_id` INTEGER | order id or user id |
| `outcome` TEXT | ruling / action outcome (e.g. `release`, `refund`, `suspended`, `reinstated`, `created`) |
| `reason` TEXT NOT NULL | free text, required on every decision |
| `settled_quantity_kg` REAL NULL | reserved; populated by Part B rulings |
| `created_at` TEXT | UTC ISO |

**`users` gains** `suspended_reason TEXT NULL`, `suspended_by INTEGER NULL`, `suspended_at TEXT NULL`. Enforcement uses the EXISTING `is_active` flag — login already rejects inactive accounts (app.py), so suspension takes effect through a path the gate already covers. Migration 008 must be executed against a scratch DB before Phase 0 closes (standing DDL rule).

## 4. Part A — backend

New module **`backend/services/admin_service.py`** + new blueprint **`backend/admin.py`** (`/api/admin/*`), following the `compliance.py` pattern exactly: `@token_required`, role check, pinned 403 `{"success": False, "error": "Access denied."}` for non-officers. `compliance.py` and the verification suite are not touched.

| Endpoint | Behaviour |
|---|---|
| `GET /api/admin/disputes` | All Disputed orders with parties, amounts, escrow + fee status; optional `?order_id=` narrowing. Unknown query params → 400 `"Invalid filter parameters."` (verification pattern) |
| `POST /api/admin/disputes/<order_id>/adjudicate` | Body `{outcome: "release" \| "refund", reason}`. Guards: order exists (404) → order is Disputed (400 `"Only disputed orders can be adjudicated."`) → outcome valid (400 `"Invalid adjudication outcome."`) → reason present (400 `"A reason is required for every platform decision."`). **release:** `release_escrow(trigger="officer_adjudication")` + fee release; order → Completed. **refund:** `refund_escrow(trigger="officer_adjudication")` + fee refund; order → Cancelled. Decision record written in the SAME transaction |
| `GET /api/admin/users` | All accounts: username, role, is_active, suspension fields |
| `POST /api/admin/users/<user_id>/suspend` | Body `{reason}` (required, same pinned string). Sets `is_active = 0` + suspension columns + decision record. Guards (Q2/Q3 rulings): target is the caller → 400 `"You cannot suspend your own account."`; target is a `compliance_officer` → 400 `"Platform operator accounts cannot be suspended through the console."`; the target's in-flight orders are NOT touched |
| `POST /api/admin/users/<user_id>/reinstate` | `is_active = 1`, suspension columns cleared, decision record |
| `POST /api/admin/users` | Provisioning (Q5 ruling): creates a `compliance_officer` account ONLY, reusing registration's validation rules verbatim; decision record |
| `GET /api/admin/audit/orders` · `/audit/holdings` · `/audit/decisions` | Read-only master views (Q4 ruling: these three lists with status filters; no export). GET only — no mutation route exists under `/audit` |

**Fee-trigger parameterisation (flagged dependency):** `escrow_service.release_escrow`/`refund_escrow` already take a `trigger` argument. The `payments_service` fee primitives carry their trigger internally — Phase 1 adds an optional `trigger` parameter defaulting to the current value, so an officer ruling records `TRIGGER:officer_adjudication` on the fee leg too, and every existing caller/test is byte-identical in behaviour.

## 5. Part A — frontend

Per D2 (one page per job, shared nav pills, one script per page):

| Page | File | Job |
|---|---|---|
| Verification | `compliance_dashboard.html` (kept — route and contract tests untouched) | transporter verification desk (existing) |
| Disputes | `compliance_disputes.html` + `js/compliance_disputes.js` | disputed orders, adjudication form (outcome + reason) |
| Users | `compliance_users.html` + `js/compliance_users.js` | account list, suspend/reinstate, provisioning form |
| Audit | `compliance_audit.html` + `js/compliance_audit.js` | read-only orders / holdings / decisions views |

New dashboard routes in app.py follow the existing `/dashboard/compliance` pattern (`@role_required("compliance_officer")`). All four pages carry the same nav pills. Labels humanised (no raw enums) per the Dec 6 UI standard.

## 6. Part B — data model (migration 009)

- `deliveries.loaded_quantity_kg REAL NULL`, `deliveries.loaded_evidence_ref TEXT NULL` (Q1 ruling: evidence is a recorded text reference — weighbridge slip number / note; no upload infrastructure is built in this increment)
- `orders.received_quantity_kg REAL NULL`, `orders.settled_quantity_kg REAL NULL`
- Settlement amounts are derived (`settled × price_per_kg`); the escrow holding's held amount stays as the historical record; both money legs are proven by their wallet-ledger references (D6). No change to `escrow_holdings` columns.

## 7. Part B — backend

- **`logistics_service.confirm_pickup`** gains optional `loaded_quantity_kg` + `loaded_evidence_ref`. If supplied: must be a valid positive number, else 400 `"Loaded quantity must be a valid amount."` (mirrors the pinned fee-string style). Recorded on the delivery in the same transaction. Absent ⇒ NULL ⇒ settlement treats loaded as the listed quantity (D4).
- **`escrow_service` gains ONE new primitive** `settle_escrow_partial(conn, order_id, release_amount_pkr, trigger)`: credits the farmer `release_amount_pkr` (SETTLE reference), refunds the buyer the remainder `held − release_amount_pkr` (REFUND reference), holding → SETTLED, in one transaction, with a conservation assertion (release + refund == held, else rollback). `release_escrow`/`refund_escrow` are not modified.
- **`order_service.confirm_delivery`** gains optional `received_quantity_kg`:
  - Absent ⇒ today's path, byte-identical (D4).
  - Present: must be a valid positive number, else 400 `"Received quantity must be a valid amount."` Loaded = `deliveries.loaded_quantity_kg` if recorded, else the listing quantity. Deviation = `|received − loaded| / loaded`.
    - **Deviation ≤ 0.03:** settled = min(received, listed). Crop leg via `settle_escrow_partial` (release `settled × price`, refund the rest, trigger `buyer_confirmation`); fee releases whole via the existing path; order records received + settled quantities; order → Completed.
    - **Deviation > 0.03:** NO money moves. Received quantity is recorded on the order; the order transitions to Disputed with escrow → DISPUTED and fee frozen (the exact updates `dispute_order` performs today). Response: HTTP 200, order payload with `order_status: "Disputed"` and pinned message `"Received quantity differs from the loaded quantity by more than the allowed tolerance. The order has been placed in dispute for platform review."` — a successful transition, not an error.
  - Orders with no delivery record (cannot reach Delivered state) are unaffected.
- **Adjudication extension (Part B contracts delta):** ruling outcome `settle_at_quantity` with `settled_quantity_kg` becomes valid for quantity disputes: crop leg settles pro-rata at the officer's figure via `settle_escrow_partial` (trigger `officer_adjudication`), fee releases whole (delivery genuine), order → Completed, decision record carries the quantity. `release`/`refund` rulings from Part A remain valid for all disputes.
- **Companion UI item:** the forecast range display + provenance labelling (Dec 7 decision) lands via the UI/UX team task OR the Part B frontend scope, whichever comes first — it is built once, not twice.

## 8. Part B — frontend

- Transporter My Deliveries: pickup confirmation gains optional loaded-quantity + evidence-reference fields.
- Buyer orders: the confirm-delivery dialog gains an optional received-quantity field with one line of guidance (*leave blank if the full loaded quantity arrived*); an auto-dispute outcome renders as the order entering Disputed with the pinned message shown.
- Order rows display received/settled quantities when present (humanised labels, single-pill status model unchanged).

## 9. Requirements & tests (Phase 0 pins the final text)

- **FR-ADM-001…010** (Part A): decision records; dispute listing; adjudication release; adjudication refund; suspension; reinstatement; provisioning; audit views; officer-only gating; console page-per-job structure. Totals: 184 + 17 new FR = **201 total (178 functional + 23 non-functional)**; this increment adds NO new non-functional requirements. Phase 0 reconciles the count exactly.
- **FR-QTY-001…007** (Part B): loaded-quantity recording; received-quantity confirmation; tolerance settlement; shortfall refund; auto-dispute; officer quantity ruling; legacy-seam behaviour.
- **TC-ADM-01…12** in new `backend/test_admin_portal.py` (~12 tests): gating (403 pinned), dispute listing, release ruling (money lands, refs carry `officer_adjudication`), refund ruling, non-Disputed 400, missing-reason 400, suspension blocks login, reinstatement restores it, provisioning creates a working officer login, audit endpoints are read-only and officer-only, decision records written for each action.
- **TC-QTY-01…10** in new `backend/test_delivered_quantity.py` (~10 tests): legacy confirm unchanged; pickup records loaded qty; within-tolerance split is exact (release + refund == held); boundary at exactly 3%; beyond-tolerance auto-dispute moves no money and freezes both holdings; officer `settle_at_quantity` completes an auto-disputed order; loaded > listed caps at listed; invalid quantities 400 with pinned strings; fee whole on within-tolerance settle; fee follows ruling on adjudicated settle.
- **Gate target: 158 → ~180** (13 → 15 suites). `run_gate.py` SUITES gains the two entries; no existing suite's expected count changes.

## 10. Phases & compressed schedule

| Phase | Scope | Day |
|---|---|---|
| 0 | SRS addendum (FR-ADM + FR-QTY), API contracts delta, architecture diagrams (admin console, adjudication sequence, settlement sequence); migration 008/009 DDL executed on scratch DB during the audit | Mon–Tue |
| 1 | Part A backend: migration 008, `admin_service` + `admin.py`, fee-trigger parameterisation, TC-ADM suite | Tue |
| 2 | Part A frontend: disputes / users / audit pages + nav restructure | Wed |
| 3 | Part B: migration 009, escrow split primitive, pickup/confirm changes, adjudication extension, TC-QTY suite, frontend fields | Thu |
| 4 | Integration report (Main Workspace), full-gate + live demo verification, sign-offs | Fri |

Each phase: prompt → builder agent builds (no commits) → owner commits → Muse verifies first-hand (gate on scratch copy + live probes) before the next phase starts.

## 11. Owner rulings (recorded 2026-12-07 — all five adopted as recommended)

- **Q1 — Loaded-quantity evidence. RULED (a):** an evidence **reference** (text: weighbridge slip number / note) recorded with the quantity — no upload infrastructure is built in this increment; the record preserves the evidence trail.
- **Q2 — Suspending officers. RULED (a):** officer accounts cannot be suspended through the console (pinned 400, §4); self-suspension is likewise blocked (pinned 400, §4).
- **Q3 — Suspended transporter mid-delivery. RULED (a):** in-flight orders are untouched — login is blocked and no new jobs can be claimed, but a load already on the road completes its flow; problems are adjudicated case-by-case.
- **Q4 — Audit scope. RULED (a):** read-only lists for orders, holdings (escrow + fee), and decisions, with status filters; users are audited through the Users page. No exports in this increment.
- **Q5 — Provisioning scope. RULED (a):** `compliance_officer` accounts only; agronomist provisioning arrives with Increment 6.

## 12. Risks

- `confirm_delivery` is the most-tested money path in the system (escrow, payments, and logistics suites all lean on it). Mitigation: D4 seam, legacy-path test first in TC-QTY, Phase 3 does not start until Part A is verified.
- Fee-trigger parameterisation touches `payments_service` — mitigated by default-value design; TC-PAY must pass unmodified.
- Schedule: Part B is the designed pressure valve — if the week squeezes, Part B splits into Increment 6 with zero damage to Part A (the dependency runs one way).
