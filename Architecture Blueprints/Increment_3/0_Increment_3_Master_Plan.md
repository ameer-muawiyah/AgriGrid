# Master Document: Increment 3 Master Architecture & Execution Plan
## Physical Bridge (Logistics & Cold-Chain)

| Field | Value |
|---|---|
| **Project Name** | AgriGrid: Smart Agriculture & Food Security Ecosystem |
| **Document ID** | `AG-PLAN-INC3-001` |
| **Version** | 1.0 (APPROVED by the owner, 2026-12-05) |
| **Prepared By** | Muse (draft for Ameer Muawiyah, Scrum Master + Core Backend Engineer) |
| **Reviewed By** | Ameer Muawiyah (Scrum Master) — approved §13, 2026-12-05 |
| **Date** | 2026-12-05 |
| **Target Stage** | Increment 3 (Physical Bridge: Logistics & Cold-Chain) |
| **Methodology** | Agile-Incremental Hybrid with V-Model Continuous Verification & Validation |
| **Source Documents** | `AG-PLAN-INC2-001` (v1.1), `Documentation/Increment_2_SRS_Addendum.md`, `Documentation/Increment_2_API_Contracts_Delta.md`, `Documentation/Increment_2_Sequence_Diagrams.md`, `AG-SRS-INC1-001` |

> **Status: APPROVED (v1.0, 2026-12-05).** The owner reviewed the draft and adopted every recommendation in §13.2. The plan is approved for Phase 0. No code is written before Phase 0 completes; Phase 1 starts only after the Phase 0 deliverables are signed.

---

## Table of Contents
1. [Baseline Confirmation & Discrepancy Audit](#1-baseline-confirmation--discrepancy-audit)
2. [Scope Statement & Document Traces](#2-scope-statement--document-traces)
3. [System Integration Map](#3-system-integration-map)
4. [Architectural Gap-Closure Designs](#4-architectural-gap-closure-designs)
   - 4.1 Migration 005: Logistics & Cold-Chain Tables
   - 4.2 Logistics Service Layer
   - 4.3 Delivery State Machine (Extension of Inc-2 §4.3)
   - 4.4 Telemetry Source-Label Fix (Gated by Phase 0 Spec Check)
   - 4.5 Buyer-Registration Map Picker
5. [Data Model Delta & Persistence Schema](#5-data-model-delta--persistence-schema)
6. [API Contract Delta & JSON Envelopes](#6-api-contract-delta--json-envelopes)
7. [Frontend Plan & Human-Computer Interface](#7-frontend-plan--human-computer-interface)
8. [Role & Permission Matrix](#8-role--permission-matrix)
9. [Work Breakdown Structure & Sprint Phases](#9-work-breakdown-structure--sprint-phases)
10. [Verification & Validation Strategy (V-Model Gate)](#10-verification--validation-strategy-v-model-gate)
11. [Risk Analysis & Mitigation Engineering](#11-risk-analysis--mitigation-engineering)
12. [Future-Increment Readiness & Architectural Seams](#12-future-increment-readiness--architectural-seams)
13. [Scrum Master Decision List](#13-scrum-master-decision-list)

---

## 1. Baseline Confirmation & Discrepancy Audit

### 1.1 Baseline Status Confirmation
On 2026-12-05, a first-hand audit of the AgriGrid repository (`main`, HEAD `a45a706`, merge of `feature/ai-forecast-explainer`) confirmed that **Increments 1 and 2 are closed and certified, and the AI Forecast Explainer feature is merged to main**.

- **Backend Application Factory:** `backend/app.py` implements `create_app()`, registers `crops_bp`, `marketplace_bp`, `orders_bp`, `telemetry_bp`, `yield_bp`, `ai_bp`, wires error handlers, and serves RBAC-protected endpoints.
- **Security & Cryptography:** `backend/auth.py` enforces stateless HS256 JWT tokens, `bcrypt` hashing (cost 12) with backward-compatible PBKDF2 verification, and route decorators (`@token_required`, `@role_required`). Five roles exist in `VALID_ROLES` (`backend/auth.py:43`): `farmer`, `buyer`, `transporter`, `agronomist`, `compliance_officer`.
- **Data Persistence:** 11 tables (`users`, `farmers`, `listings`, `buyers`, `buyer_wallets`, `farmer_wallets`, `orders`, `escrow_holdings`, `telemetry_cache`, `yield_forecasts`, `ai_explanations`), schema version **4** (migrations 001–004 applied), `PRAGMA foreign_keys = ON`, WAL mode. The migrator (`backend/database/migrate.py`) enforces SHA-256 checksums and a whole-schema `foreign_key_check` before committing any migration.
- **Money Flows (Inc-2, unchanged since certification):** whole-listing checkout only; server-computed totals; escrow release exclusively via `release_escrow(conn, order_id, "buyer_confirmation")` (`backend/services/order_service.py:265`); order statuses `Escrow_Funded → Completed / Cancelled / Disputed` in live use.
- **AI Forecast Explainer (merged 2026-12-05, commit `a45a706`):** deterministic yield prediction unchanged; LLM explanation layer only, with number guard, per-forecast cache (`ai_explanations`), SSE draft-marked streaming, and launcher auto-detect/auto-start of Ollama. The explainer is **not modified** by this increment.
- **Automated V-Model Test Gate:** `backend/run_gate.py` runs 9 suites against an isolated temp-DB copy only (standing rule: never run suites directly in the live workspace). Current totals (`backend/run_gate.py:42-50`): auth 17, crops 23, frontend contract 5, marketplace 20, escrow orders 18, yield/telemetry 11, farmer wallet 4, AI explainer 14, launcher 8 — **120 / 120 passing**.

### 1.2 Discrepancy & Finding Report
The baseline scan verified each Increment 3 seam first-hand in code. Five findings must be explicitly acknowledged because the plan is built on them:

1. **Listing status transitions promised by Inc-2 §4.3 have no implementation and no QR mechanism (design decision required).**
   - *Inc-2 plan §4.3 matrix:* listing `Sold → In Transit` on "Transporter scans QR code" and `In Transit → Delivered` on "Transporter logs PoD"; Inc-2 §12 seam: "when a transporter scans the QR code at the farm, the system will bind `orders.id` directly to a new `deliveries` manifest row."
   - *Physical reality:* no `deliveries` table exists; no QR scanning code exists anywhere in the repo; no listing-status transition code exists (listing stays `Sold` after checkout). There is no camera/hardware path in this project.
   - *Plan impact:* this plan adopts the listing transitions (`Sold → In Transit → Delivered`, §4.3) but implements custody transfer as an authenticated console action by the assigned transporter — **no QR code, no camera**. QR handshake is formally deferred (§2.2, open question Q6). The `deliveries` manifest table is created by migration 005 (§5.2).
2. **The yield response discards the telemetry sources it computes (label-fix prerequisite).**
   - *Physical reality:* `generate_yield_forecast()` computes `weather_source` / `soil_source` (`backend/services/yield_service.py:122-137`) and uses them for the confidence score (`:194-197`), but the returned dict (`:245-258`) contains no source fields and no telemetry values. The forecast row in `yield_forecasts` likewise stores no telemetry payload.
   - *Plan impact:* candidate fix (a) in §4.4 — render the Telemetry Context panel from the forecast response — requires **additive** fields on the `POST /api/yield/predict` response (`weather_source`, `soil_source`, and the four displayed telemetry values). Additive fields are backward-compatible; the change is documented in §6.4.
3. **The telemetry contracts pin the exact behaviour candidate fix (b) would change (spec check mandatory).**
   - *Physical reality:* `fetch_weather` / `fetch_soil` (`backend/services/telemetry_service.py:248-322`) are cache-first and `INSERT OR REPLACE` the fresh payload into `telemetry_cache` with +6h expiry **regardless of source** — fixture payloads are cached and later served under the `"cache"` label. This is not a bug in the code; it is the documented behaviour: `Documentation/Increment_2_API_Contracts_Delta.md` §7.1 row 3 pins "Offline fixture (`source: \"offline_fixture\"`), cached for 6h", and `TC-CCH-01` (`backend/test_yield_telemetry.py:20`) pins "1st call offline_fixture, 2nd call cache".
   - *Plan impact:* fix (b) — cache only `live_api` results — **contradicts a pinned contract row and a pinned test**. It may only be adopted by a Phase 0 decision that amends the contract and the test together (§4.4, §9 Phase 0). Fix (a) alone touches no pinned behaviour and is the default recommendation.
4. **The transporter placeholder was never retired for any role (test impact).**
   - *Physical reality:* `GET /dashboard/transporter` returns 200 + `"Dashboard under construction — available in a future increment."` (`backend/app.py:618` loop), and `TC-17` (`backend/test_auth.py:352-389`) asserts that message for buyer, transporter, agronomist, and compliance alike — including the buyer, who has had a real console since Increment 2.
   - *Plan impact:* Increment 3 retires the placeholder **for transporter only** (the buyer leg stays as-is to avoid scope creep) and updates the transporter leg of TC-17 (§10.3). Agronomist and compliance placeholders are untouched.
5. **Buyer warehouse GPS is stored but unread (map-picker anchor).**
   - *Physical reality:* `buyers.warehouse_gps_latitude / warehouse_gps_longitude` exist (`migrations/002:38-39`), are populated at registration (`backend/services/buyer_service.py:32-33,66-67`), and are returned by the buyer serializer (`:121-122,142`), but **no code reads them** — no routing, no distance, no map.
   - *Plan impact:* the map picker (§4.5) writes the same two columns through the same registration payload; the columns become the delivery destination coordinates for the transporter console (§6.3).

---

## 2. Scope Statement & Document Traces

Increment 3 builds the **Physical Bridge**: the purchased crop physically moves from the farmer's field to the buyer's warehouse, with its temperature watched on the way, inside the escrow loop Increment 2 built.

```
┌────────────────────────────────────────────────────────────────────────┐
│                        INCREMENT 3 CORE PILLARS                        │
├────────────────────────┬───────────────────────────────────────────────┤
│ Transporter Activation │ The fifth role becomes real: a console, open │
│ (Supply Side)          │ jobs, claim, pickup, delivery.              │
├────────────────────────┼───────────────────────────────────────────────┤
│ Delivery Tracking      │ Orders move Escrow_Funded → In_Transit →    │
│ (Custody Chain)        │ Delivered → Completed, with timestamps and  │
│                        │ a deliveries manifest. Listing mirrors the  │
│                        │ move (Sold → In Transit → Delivered).       │
├────────────────────────┼───────────────────────────────────────────────┤
│ Cold-Chain Monitoring  │ Temperature readings logged against the     │
│ (Quality Assurance)    │ order's max temperature; breaches flagged   │
│                        │ to the buyer before settlement.             │
├────────────────────────┼───────────────────────────────────────────────┤
│ Telemetry Label Fix    │ The forecast panel shows the data the       │
│ (Correctness Repair)   │ forecast actually used — parked Nov 24.     │
├────────────────────────┼───────────────────────────────────────────────┤
│ Buyer Map Picker       │ Warehouse GPS picked on a map at            │
│ (Onboarding UX)        │ registration instead of typed numbers.      │
└────────────────────────┴───────────────────────────────────────────────┘
```

### 2.1 In-Scope Features & Document Traceability Matrix

| Feature ID | Feature Name | Detailed Description | Primary Actor |
|---|---|---|---|
| **FEAT-INC3-01** | Transporter Role Activation | Transporter login routes to a real console; placeholder retired; transporter sees open jobs and assigned deliveries. | Transporter |
| **FEAT-INC3-02** | Delivery Job Claim | Transporter claims an unassigned `Escrow_Funded` order; one delivery per order enforced by the database. | Transporter |
| **FEAT-INC3-03** | Pickup Handshake & In-Transit | Assigned transporter confirms pickup; order `Escrow_Funded → In_Transit`, listing `Sold → In Transit`, pickup timestamp recorded. | Transporter |
| **FEAT-INC3-04** | Proof of Delivery | Assigned transporter confirms delivery; order `In_Transit → Delivered`, listing `In Transit → Delivered`, `delivered_at` recorded; `auto_release_at` computed (+72h) and left dormant per D-INC3-01. | Transporter |
| **FEAT-INC3-05** | Buyer Settlement on Delivered Orders | `confirm-delivery` precondition moves from `Escrow_Funded` to `Delivered`; escrow release itself is unchanged (buyer confirmation only). | Buyer |
| **FEAT-INC3-06** | Cold-Chain Temperature Logging | Transporter logs °C readings at pickup, delivery, and optionally mid-route; range validated −25…30 °C. | Transporter |
| **FEAT-INC3-07** | Breach Flagging & Visibility | Any reading above the order's `max_temperature_celsius` flags the delivery; the flag and the temperature summary are visible to buyer, farmer, and transporter before settlement. | Buyer / Farmer / Transporter |
| **FEAT-INC3-08** | Telemetry Source-Label Fix | Forecast modal Telemetry Context renders the payload the forecast used (fix (a)); fix (b) only if Phase 0 approves amending the pinned contract. | Farmer |
| **FEAT-INC3-09** | Buyer-Registration Map Picker | Leaflet pin-drop on the registration form prefills warehouse GPS; manual number entry remains as fallback. | Buyer |

### 2.2 Explicitly Out-of-Scope (Deferred to Later Increments)
The following must not be built in Increment 3:
1. **Escrow auto-release activation.** Decided OFF by the owner (D-INC3-01, §13.1). No scheduler, no background job, no `auto_timeout` trigger call. The seam stays dormant.
2. **QR code / camera handshake.** No QR generation, no camera capture, no scan endpoint. Custody transfer is a console action (§1.2 finding 1). Deferred to a later increment, if ever.
3. **Truck temperature hardware telemetry.** No devices, no sensors, no IoT ingestion. Readings are manual entries by the transporter (self-reported; see risk RSK-INC3-04).
4. **Real-money payment gateways.** Escrow remains simulated (Inc-2 boundary, unchanged).
5. **Dispute resolution workflow.** Dispute flagging stays record-only (Inc-2 boundary). One extension only: dispute is allowed from `Delivered` as well as `Escrow_Funded` (FR-ORD-012), because a buyer must be able to flag damaged goods after delivery; adjudication remains Increment 4.
6. **Agronomist activation (and Compliance Officer beyond transporter verification).** Revised by Amendment A1 (D-INC3-02, 2026-12-05): the **Compliance Officer is activated for transporter verification only**; the Agronomist remains out of scope with its placeholder and 403s untouched.
7. **Route optimisation, distance, or ETA computation.** Warehouse GPS is recorded and displayed; no routing math is built. (GPS becomes the anchor for a future routing increment.)
8. **AI features.** The Forecast Explainer is untouched. No new AI scope in this increment.

### 2.3 New Requirements Summary
15 original Increment 3 functional requirements plus 7 functional requirements added by Amendment A1 (D-INC3-02, §10) = **22 new functional requirements** (no new non-functional requirements — existing NFR targets apply unchanged; see §10.1):

| Family | IDs | Count | Area |
|---|---|---|---|
| FR-LOG | FR-LOG-001 – FR-LOG-007 | 7 | Logistics / delivery tracking |
| FR-ORD | FR-ORD-010 – FR-ORD-012 | 3 | Order lifecycle changes |
| FR-CCL | FR-CCL-001 – FR-CCL-003 | 3 | Cold-chain monitoring |
| FR-TEL | FR-TEL-006 | 1 | Telemetry label fix (a) |
| FR-BYR | FR-BYR-007 | 1 | Buyer map picker |
| FR-TRN | FR-TRN-001 – FR-TRN-007 | 7 | Transporter onboarding & verification (Amendment A1) |
| FR-CCH | FR-CCH-006 | 0 committed | Cache-only-live fix (b) — formally rejected in Phase 0 |

**Requirements totals after Increment 3 (including Amendment A1):** 154 + 15 + 7 = **176** (131 + 15 + 7 = **153 functional**, **23 non-functional**).

Full requirement texts are in the Increment 3 SRS Addendum (Phase 0 deliverable, §9); the authoritative statements below are the plan-level summaries:
- **FR-LOG-001** — Transporter login routes to `transporter_dashboard.html`; `GET /dashboard/transporter` no longer returns the under-construction placeholder.
- **FR-LOG-002** — A transporter SHALL list open jobs: `Escrow_Funded` orders with no delivery row, newest first, paginated.
- **FR-LOG-003** — A transporter SHALL claim an open job; claiming creates exactly one `deliveries` row (`status = 'Assigned'`); a second claim of the same order SHALL fail.
- **FR-LOG-004** — The assigned transporter SHALL confirm pickup; order `Escrow_Funded → In_Transit`, listing `Sold → In Transit`, `picked_up_at` recorded.
- **FR-LOG-005** — The assigned transporter SHALL confirm delivery; order `In_Transit → Delivered`, listing `In Transit → Delivered`, `orders.delivered_at` set to the transporter's timestamp; `escrow_holdings.auto_release_at` SHALL be computed as `delivered_at + 72h` and left unused.
- **FR-LOG-006** — Farmer, buyer, and transporter SHALL see delivery status, transporter identity, and pickup/delivery timestamps on the order detail.
- **FR-LOG-007** — Only the assigned transporter SHALL pick up or deliver an order; any other caller or any other status transition SHALL be rejected with a full-sentence error and no state change.
- **FR-ORD-010** — `POST /api/orders/<id>/confirm-delivery` SHALL require `order_status = 'Delivered'` (was `Escrow_Funded`); it SHALL NOT overwrite `delivered_at`; escrow release SHALL remain `release_escrow(order_id, 'buyer_confirmation')` only.
- **FR-ORD-011** — Order cancellation SHALL remain permitted only from `Escrow_Funded` (unchanged).
- **FR-ORD-012** — Order dispute SHALL be permitted from `Escrow_Funded` or `Delivered` (before confirmation); escrow freezes as before.
- **FR-CCL-001** — The assigned transporter SHALL log temperature readings in °C at `pickup`, `mid_route` (optional), and `delivery` checkpoints; values SHALL validate to −25…30 °C. A `delivery`-checkpoint reading SHALL only be accepted once the order is `Delivered`.
- **FR-CCL-002** — Any reading above the order's `max_temperature_celsius` SHALL flag the delivery as breached; the flag SHALL be visible to the buyer on the confirmation view before settlement.
- **FR-CCL-003** — The order detail SHALL show a temperature summary (reading count, min, max, last reading, breach flag).
- **FR-TEL-006** — The forecast modal Telemetry Context panel SHALL render the weather/soil payload and sources the forecast used, from the `POST /api/yield/predict` response, without a second fetch.
- **FR-CCH-006 (CONDITIONAL)** — Only if Phase 0 approves: `fetch_weather` / `fetch_soil` SHALL cache only `live_api` results; fixture results SHALL NOT be written to `telemetry_cache`. Requires amending Contracts Delta §7.1 row 3 and TC-CCH-01.
- **FR-BYR-007** — The buyer registration form SHALL offer a Leaflet pin-drop map that prefills `warehouse_gps_latitude` / `warehouse_gps_longitude`; manual typed entry SHALL remain available and validated as today (−90…90, −180…180).

---

## 3. System Integration Map

Increment 3 does not operate in isolation. It attaches to the components built in Increments 1–2 and the merged AI feature:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        INCREMENT 3 INTEGRATION MAP                     │
├───────────────────────┬──────────────────────┬─────────────────────────┤
│ Existing Component    │ Mode of Attachment   │ Increment 3 Impact      │
├───────────────────────┼──────────────────────┼─────────────────────────┤
│ orders Table          │ Extension (no DDL)   │ In_Transit / Delivered  │
│                       │                      │ statuses activated;     │
│                       │                      │ delivered_at now set by │
│                       │                      │ transporter, not buyer. │
├───────────────────────┼──────────────────────┼─────────────────────────┤
│ listings Table        │ Status mirror        │ Sold → In Transit →   │
│                       │                      │ Delivered follows the   │
│                       │                      │ order (Inc-2 §4.3).     │
├───────────────────────┼──────────────────────┼─────────────────────────┤
│ escrow_holdings       │ Read-only (no DDL,   │ auto_release_at still   │
│                       │ no new trigger)      │ computed, still unused; │
│                       │                      │ release path untouched. │
├───────────────────────┼──────────────────────┼─────────────────────────┤
│ auth.py Security Core │ Reused intact        │ @role_required(         │
│                       │                      │ 'transporter') guards   │
│                       │                      │ new routes; JWT claims  │
│                       │                      │ unchanged (no new claim)│
├───────────────────────┼──────────────────────┼─────────────────────────┤
│ order_service.py      │ Surgical edit        │ confirm precondition +  │
│                       │                      │ dispute precondition    │
│                       │                      │ only; checkout, cancel, │
│                       │                      │ refund paths untouched. │
├───────────────────────┼──────────────────────┼─────────────────────────┤
│ yield_service.py      │ Additive fields only │ Response gains source + │
│                       │                      │ telemetry fields; the   │
│                       │                      │ formula is untouched.   │
├───────────────────────┼──────────────────────┼─────────────────────────┤
│ telemetry_service.py  │ Conditionally edited │ Untouched unless Phase  │
│                       │                      │ 0 approves FR-CCH-006.  │
├───────────────────────┼──────────────────────┼─────────────────────────┤
│ dashboard.html/js     │ Extended in place    │ Telemetry panel render  │
│ (Farmer Console)      │                      │ change only; no other   │
│                       │                      │ farmer behaviour.       │
├───────────────────────┼──────────────────────┼─────────────────────────┤
│ index.html / auth.js  │ Extended in place    │ Map picker added to the │
│ (Registration)        │                      │ buyer form; payload and │
│                       │                      │ validation unchanged.   │
├───────────────────────┼──────────────────────┼─────────────────────────┤
│ buyer/farmer orders   │ Extended in place    │ Delivery + breach badges│
│ pages                 │                      │ added; field names and  │
│                       │                      │ modal/toast systems     │
│                       │                      │ unchanged.              │
├───────────────────────┼──────────────────────┼─────────────────────────┤
│ Role Placeholders     │ Substituted (one)    │ /dashboard/transporter  │
│                       │                      │ becomes real; agronomist│
│                       │                      │ & compliance stay.      │
└───────────────────────┴──────────────────────┴─────────────────────────┘
```

1. **Authentication Gateway (`backend/auth.py`):** reused with zero breaking changes. No new JWT claim is needed: the transporter is identified by the existing `user_id` + `role` claims. `@token_required` and `@role_required('transporter')` guard all new logistics routes.
2. **Order Persistence (`backend/services/order_service.py`):** the `orders` table needs **no DDL** — every column the increment needs already exists. Only two preconditions change (§4.3): `confirm_delivery` (`:219`) requires `Delivered` instead of `Escrow_Funded`, and `dispute_order` (`:358`) accepts `Delivered` as well as `Escrow_Funded`. Checkout (`create_order`, `:92`), cancel (`:282`), and refund paths are untouched.
3. **Money Flows:** escrow release, refund, and wallet credit code (`backend/services/escrow_service.py`) is **not modified**. The only money-relevant change is *when* `confirm_delivery` may be called, not *what* it does. The release trigger stays `'buyer_confirmation'` (`order_service.py:265`); no other trigger string may appear in code.
4. **Error Handling & JSON Envelopes:** all new endpoints use the established envelopes (`{"success": true, "data": ...}` / `{"success": false, "error": "..."}`) and the Increment 1 list envelope for list endpoints. New error strings are full sentences, pinned in the Phase 0 contracts (§6.5).

---

## 4. Architectural Gap-Closure Designs

### 4.1 Migration 005: Logistics & Cold-Chain Tables (Gap 1 Closure)
Migration `005_increment_3_logistics_coldchain.sql` creates three new tables and no alterations to existing tables (§5.2 for full DDL). The migrator's existing rules apply unchanged: statement-by-statement execution inside `BEGIN IMMEDIATE` / `COMMIT`, SHA-256 checksum recorded in `schema_versions`, whole-schema `foreign_key_check` before commit. Schema version becomes **5**.

### 4.2 Logistics Service Layer (Gap 2 Closure)
New pure-business-logic module `backend/services/logistics_service.py`, following the Inc-2 service pattern (controllers stay thin; only services write SQL):

```text
backend/
├── app.py                     # Registers logistics_bp (same importlib pattern as yield_bp / ai_bp)
├── logistics.py               # HTTP Controller (transporter endpoints only)
├── orders.py                  # Unchanged routes; service preconditions change (§4.3)
└── services/
    ├── logistics_service.py   # NEW: claim, pickup, deliver, job queries, delivery detail
    ├── coldchain_service.py   # NEW: temperature logging, breach computation, summaries
    ├── order_service.py       # confirm/dispute preconditions only
    └── escrow_service.py      # UNTOUCHED
```

Rules:
1. `logistics_service.py` owns all `deliveries` writes and all order-status transitions for `In_Transit` / `Delivered`. No other module writes those statuses.
2. Every state-changing function runs inside an explicit `BEGIN IMMEDIATE` transaction (same pattern as `order_service.py:219-280`): claim, pickup, and delivery each update `orders`, `listings`, and `deliveries` atomically, so a failure mid-way rolls everything back.
3. The claim race is closed at two levels: the transaction lock, and `deliveries.order_id UNIQUE` (§5.2) — a second concurrent claim fails on the unique constraint even if it slips past the lock.
4. `coldchain_service.py` owns all `temperature_readings` writes and computes the breach flag as a pure function of (readings, `max_temperature_celsius`). The breach flag is derived, never stored as an independent truth — it is computed on read so it can never drift from the readings.

### 4.3 Delivery State Machine (Extension of Inc-2 §4.3, Gap 3 Closure)
This section **extends** the Inc-2 §4.3 matrix; rows not listed here are unchanged.

#### Master State Transition Matrix (new and changed rows only)

| Entity | Current Status | Allowed Target Status | Permitted Role | Triggering Action & Endpoint | Invariant / Validation Pre-Condition |
|---|---|---|---|---|---|
| **Order** | `Escrow_Funded` | `In_Transit` | `transporter` (assigned) | Pickup confirmed (`POST /api/logistics/orders/<id>/pickup`) | Caller is the claiming transporter; a `deliveries` row with `status = 'Assigned'` exists; order has no prior delivery. |
| **Order** | `In_Transit` | `Delivered` | `transporter` (assigned) | Delivery confirmed (`POST /api/logistics/orders/<id>/deliver`) | Caller is the assigned transporter; `deliveries.status = 'Picked_Up'`. Sets `orders.delivered_at` (transporter's timestamp) and `escrow_holdings.auto_release_at = delivered_at + 72h` (computed, dormant). |
| **Order** | `Delivered` | `Completed` | `buyer` | Buyer accepts quality (`POST /api/orders/<id>/confirm-delivery`) — **precondition changed** | Order is `Delivered` (was `Escrow_Funded`). Does NOT overwrite `delivered_at`. Releases escrow via `release_escrow(order_id, 'buyer_confirmation')` exactly as before. |
| **Order** | `Delivered` | `Disputed` | `buyer` / `farmer` | Dispute flagged (`POST /api/orders/<id>/dispute`) — **precondition extended** | Order is `Escrow_Funded` or `Delivered`; funds freeze as before. |
| **Order** | `In_Transit` | `Cancelled` | — | **Not permitted.** | Cancellation remains `Escrow_Funded`-only (FR-ORD-011). Once a crop is on the road, the only exit is delivery + confirm, or dispute. |
| **Listing** | `Sold` | `In Transit` | `system` (on pickup) | Mirrors the order transition. | Listing belongs to the picked-up order. |
| **Listing** | `In Transit` | `Delivered` | `system` (on delivery) | Mirrors the order transition. | Listing belongs to the delivered order. |

> **Contract-change warning (read this before Phase 2):** FR-ORD-010 is a **breaking change to a certified behaviour**. Today `confirm_delivery` requires `Escrow_Funded` (`order_service.py:240`) and sets `delivered_at` itself (`:250`). After Increment 3 it requires `Delivered` and preserves the transporter's `delivered_at`. Every existing test and every frontend flow that confirms straight from `Escrow_Funded` must be re-sequenced (create → claim → pickup → deliver → confirm). The affected suites are named in §10.3. The buyer-facing contract ("you confirm, the farmer gets paid") is unchanged; only the road in between is now real.

### 4.4 Telemetry Source-Label Fix (Gap 4 Closure — Gated by Phase 0 Spec Check)
The wart has two independent parts (§1.2 finding 3). The plan prescribes fix (a) and gates fix (b) behind evidence:

**Fix (a) — render the panel from the forecast response (FR-TEL-006, committed).**
- `POST /api/yield/predict` gains additive response fields: `weather_source`, `soil_source`, and the four values the panel displays (`temperature_c`, `relative_humidity_pct`, `topsoil_moisture_vol_pct`, `soil_ph`). Additive fields are backward-compatible; no existing consumer breaks.
- `openForecastModal()` (`frontend/js/dashboard.js`, call site ~line 1059) passes the forecast payload to the Telemetry Context renderer; `loadTelemetryContext(lat, lon)` (`:1218`) no longer fires its own `GET /api/telemetry/weather` + `/soil` calls in the forecast-modal path. The two standalone telemetry endpoints are untouched and remain available elsewhere.
- Result: the label the user sees is the source the forecast actually used, because it is the same fetch. No contract amendment is needed for this fix.

**Fix (b) — cache only `live_api` results (FR-CCH-006, CONDITIONAL).**
- `fetch_weather` / `fetch_soil` would skip the `INSERT OR REPLACE` (`telemetry_service.py:273-281`, `:309-317`) when the fresh source is `offline_fixture`, so fixture-born data is never later served as `"cache"`.
- **This fix contradicts two pinned artefacts** (Contracts Delta §7.1 row 3; TC-CCH-01). Phase 0 must produce a written decision note: either (i) amend both artefacts and adopt fix (b), or (ii) keep the current caching and adopt fix (a) alone. The owner ratifies the note. No code for fix (b) is written before that ratification.

### 4.5 Buyer-Registration Map Picker (Gap 5 Closure)
- The registration form (`frontend/index.html:202,211`) keeps its two GPS number inputs and their validation (`frontend/js/auth.js:418-428`: −90…90, −180…180). A Leaflet 1.9.4 pin-drop map is added above the inputs, reusing the crop-modal picker pattern (`frontend/js/dashboard.js:569`, Esri satellite default + OSM street, default Peshawar 34.0151, 71.5249).
- Dropping a pin writes the coordinates into the two inputs (same fields, same payload, same backend validation — zero API change). Manual typing still works and overrides the pin.
- Leaflet is currently loaded only on `dashboard.html` (`:28-29`, `:424-425`); `index.html` gains the same CDN links. No new dependency beyond what the project already uses.

---

## 5. Data Model Delta & Persistence Schema

Increment 3 applies migration `005_increment_3_logistics_coldchain.sql`, expanding the schema from 11 tables to **14 tables**. No existing table is altered.

### 5.1 SQLite-Legality Note (read before the build)
All DDL below is `CREATE TABLE` / `CREATE INDEX` — legal in SQLite. **No `ALTER TABLE … ADD COLUMN` is used in this increment**, so the known SQLite trap (an `ADD COLUMN` with `UNIQUE` is illegal — see the Inc-2 audit lesson) cannot occur. Had a column been needed on an existing table, the legal form would have been a plain `ADD COLUMN` plus a separate `CREATE UNIQUE INDEX`, as was done for `batch_id` in Increment 2. The build agent must still execute every DDL statement in this section against a scratch SQLite database during Phase 1 and report the result — claims are executed, not just read.

### 5.2 New Tables DDL Specification

```sql
-- ---------------------------------------------------------------------------
-- 1. TABLE: transporters
--    Minimal profile for users whose role = 'transporter'.
--    Mirrors the buyers pattern; vehicle/contact fields are deferred
--    (open question Q3) and must NOT be invented here.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS transporters (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE RESTRICT,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- ---------------------------------------------------------------------------
-- 2. TABLE: deliveries
--    One manifest row per order. order_id UNIQUE enforces one delivery
--    per order at the database level (claim-race backstop, §4.2 rule 3).
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS deliveries (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id        INTEGER NOT NULL UNIQUE REFERENCES orders(id) ON DELETE RESTRICT,
    transporter_id  INTEGER NOT NULL REFERENCES transporters(id) ON DELETE RESTRICT,
    status          TEXT NOT NULL DEFAULT 'Assigned'
                    CHECK(status IN ('Assigned', 'Picked_Up', 'Delivered', 'Cancelled')),
    assigned_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    picked_up_at    TEXT,
    delivered_at    TEXT,
    delivery_note   TEXT,
    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_deliveries_transporter
    ON deliveries(transporter_id, status);
CREATE INDEX IF NOT EXISTS idx_deliveries_order
    ON deliveries(order_id);

-- ---------------------------------------------------------------------------
-- 3. TABLE: temperature_readings
--    Manual temperature log. Range CHECK mirrors the checkout validation
--    (order_service.py:125: -25...30 C). Readings are self-reported by
--    the transporter; there is no hardware ingestion in this increment.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS temperature_readings (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    delivery_id     INTEGER NOT NULL REFERENCES deliveries(id) ON DELETE RESTRICT,
    temperature_c   REAL NOT NULL CHECK(temperature_c >= -25.0 AND temperature_c <= 30.0),
    checkpoint      TEXT NOT NULL CHECK(checkpoint IN ('pickup', 'mid_route', 'delivery')),
    recorded_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    recorded_by     INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_temp_readings_delivery
    ON temperature_readings(delivery_id, recorded_at);
```

### 5.3 Unchanged Tables (explicitly)
`orders`, `escrow_holdings`, `listings`, `buyers`, `telemetry_cache`, `yield_forecasts` gain **no columns**. In particular: `orders.delivered_at` and `escrow_holdings.auto_release_at` already exist and are used as designed; `telemetry_cache` gains no provenance column unless Phase 0 approves FR-CCH-006 *and* chooses a schema change over a code-only change (a code-only change — skip the insert — needs no DDL at all, and is the recommended form).

---

## 6. API Contract Delta & JSON Envelopes

### Universal Rules (unchanged)
All new endpoints use the established envelopes (`{"success": true, "data": ...}` / `{"success": false, "error": "..."}`) and the Increment 1 list envelope for list endpoints. Extending a contract is allowed; forking it is prohibited. Exact error strings are pinned in the Phase 0 contracts document; the strings below are the plan-level drafts and must match the contracts verbatim at build time.

### 6.1 Logistics Endpoints — NEW (`backend/logistics.py`, blueprint `logistics_bp`, prefix `/api/logistics`)

#### `GET /api/logistics/jobs`
- **Method / Auth:** `GET` | Authenticated (`transporter` only)
- **Description:** Open job board. Returns `Escrow_Funded` orders with no `deliveries` row, newest first, paginated (Increment 1 list envelope).
- **Response (200 OK):** each item carries `order_id`, `order_number`, `crop_name`, `ordered_quantity_kg`, `destination_warehouse`, `warehouse_gps_latitude`, `warehouse_gps_longitude`, `max_temperature_celsius`, `farmer_name`, `created_at`.

#### `POST /api/logistics/orders/<id>/claim`
- **Method / Auth:** `POST` | Authenticated (`transporter` only)
- **Description:** Claims an open job. Creates one `deliveries` row (`status = 'Assigned'`). Order status does not change.
- **Guards:** order must exist and be `Escrow_Funded` with no delivery row (else `404 "Order not found."` — unified anti-enumeration — or `409 "Order is already assigned."` for the claimed case; exact mapping pinned in Phase 0). A transporter profile row is created on first claim if missing (same lazy pattern as `get_farmer_wallet_balance` returning 0.0 for a missing wallet row).
- **Response (201 Created):** `{ "success": true, "data": { "delivery_id", "order_id", "order_number", "status": "Assigned", "assigned_at" } }`.

#### `POST /api/logistics/orders/<id>/pickup`
- **Method / Auth:** `POST` | Authenticated (`transporter` only — the assigned one)
- **Description:** Pickup handshake. Atomic: order `Escrow_Funded → In_Transit`, listing `Sold → In Transit`, `deliveries.status = 'Picked_Up'`, `picked_up_at` recorded.
- **Guards:** caller must be the assigned transporter (else `404 "Order not found."`); order must be `Escrow_Funded` with an `Assigned` delivery (else `409 "Order cannot be picked up in current status."`).
- **Response (200 OK):** `{ "success": true, "data": { "order_id", "order_status": "In_Transit", "picked_up_at" } }`.

#### `POST /api/logistics/orders/<id>/deliver`
- **Method / Auth:** `POST` | Authenticated (`transporter` only — the assigned one)
- **Description:** Proof of delivery. Atomic: order `In_Transit → Delivered`, listing `In Transit → Delivered`, `deliveries.status = 'Delivered'`, `delivered_at` recorded on both `deliveries` and `orders`; `escrow_holdings.auto_release_at` computed as `delivered_at + 72h` (stored, unused — D-INC3-01). Optional `delivery_note` in the request body (free text, max 500 chars).
- **Guards:** as pickup; order must be `In_Transit` (else `409 "Order cannot be delivered in current status."`). `delivery`-checkpoint temperature logging is only accepted once the order is `Delivered` (else `400 "A delivery temperature reading is only accepted once the order is Delivered."`).
- **Response (200 OK):** `{ "success": true, "data": { "order_id", "order_status": "Delivered", "delivered_at", "auto_release_at" } }`. The response carries `auto_release_at` for transparency; nothing acts on it.

#### `GET /api/logistics/assigned`
- **Method / Auth:** `GET` | Authenticated (`transporter` only)
- **Description:** The caller's deliveries (assigned, picked up, delivered), newest first, paginated. Each item carries delivery status, timestamps, and the temperature summary (§6.2).

#### `GET /api/logistics/orders/<id>`
- **Method / Auth:** `GET` | Authenticated (`transporter` assigned, `buyer` party, `farmer` party)
- **Description:** Delivery detail: order fields, delivery status and timestamps, transporter identity, warehouse GPS, temperature summary (§6.2). A party to the order who is not the assigned transporter sees the same detail; anyone else gets `404 "Order not found."`.

### 6.2 Cold-Chain Endpoints — NEW (same blueprint)

#### `POST /api/logistics/orders/<id>/temperature`
- **Method / Auth:** `POST` | Authenticated (`transporter` only — the assigned one)
- **Description:** Logs one temperature reading. Body: `{ "temperature_c": <number>, "checkpoint": "pickup" | "mid_route" | "delivery" }`.
- **Guards:** delivery must exist and belong to the caller; `temperature_c` must be a number in −25…30 (else `400 "Temperature must be between -25 and 30 degrees Celsius."`); `checkpoint` must be one of the three values (else `400 "Checkpoint must be pickup, mid_route, or delivery."`); a `delivery`-checkpoint reading is only accepted once the order is `Delivered` — readings are append-only, never edited or deleted.
- **Response (201 Created):** `{ "success": true, "data": { "reading_id", "temperature_c", "checkpoint", "recorded_at", "breach": <bool> } }` where `breach` is true when this reading exceeds the order's `max_temperature_celsius`.

#### `GET /api/logistics/orders/<id>/temperature`
- **Method / Auth:** `GET` | Authenticated (same parties as §6.1 detail)
- **Description:** Temperature summary + reading list. Response data: `{ "order_id", "max_temperature_celsius", "reading_count", "min_c", "max_c", "last_c", "last_recorded_at", "breach": <bool>, "readings": [...] }`. `breach` is true when ANY reading exceeds the max. Empty readings give `reading_count 0` and `breach false`.

### 6.3 Changed Endpoints (preconditions only — no new routes)

| Existing Endpoint | Increment 3 Mutation | Compatibility Status | Notes |
|---|---|---|---|
| `POST /api/orders/<id>/confirm-delivery` | Requires `Delivered` (was `Escrow_Funded`); preserves the transporter's `delivered_at` | **Breaking — deliberate** | Escrow release identical (`buyer_confirmation` only). Existing tests re-sequenced (§10.3). |
| `POST /api/orders/<id>/dispute` | Accepts `Escrow_Funded` **or** `Delivered` | **Extending** | Funds freeze as before; adjudication still Inc-4. |
| `POST /api/orders/<id>/cancel` | No change | **Unchanged** | Still `Escrow_Funded`-only. |
| `POST /api/orders` (checkout) | No change | **Unchanged** | Still whole-listing, still sets `max_temperature_celsius`. |
| `GET /api/orders/buyer` & `/farmer` | Serializers gain delivery + breach fields | **Extending (additive)** | New keys: `delivery_status`, `transporter_name`, `picked_up_at`, `delivered_at`, `temperature_breach`. |
| `POST /api/yield/predict` | Response gains additive fields | **Extending (additive)** | New keys: `weather_source`, `soil_source`, `temperature_c`, `relative_humidity_pct`, `topsoil_moisture_vol_pct`, `soil_ph`. Formula untouched. |
| `GET /api/telemetry/weather` & `/soil` | No change (unless FR-CCH-006) | **Unchanged** | Fix (a) does not touch these endpoints. |
| `POST /api/auth/register` (buyer) | No change | **Unchanged** | Same payload; the map picker only fills the existing GPS fields. |
| `GET /dashboard/transporter` | Returns transporter summary instead of the placeholder | **Changed** | TC-17 transporter leg updated (§10.3). |

### 6.4 Registration & Backward-Compatibility Matrix
Registration changes for the **transporter role only**, per Amendment A1 (D-INC3-02, §5): transporters submit five required identity/vehicle fields (`full_name`, `phone`, `cnic`, `vehicle_type`, `vehicle_plate`) and enter `pending` verification status. Buyer onboarding payload, validation (D-INC2-11 all-or-nothing company fields), and atomicity are untouched (the map picker is a frontend-only change to how two existing optional fields are filled); farmer registration is unchanged.

### 6.5 Pinned Error Strings (plan-level drafts — Phase 0 contracts pin the finals)
- `"Order is already assigned."` (claim of a claimed order — 409)
- `"Order cannot be picked up in current status."` (409)
- `"Order cannot be delivered in current status."` (409)
- `"Order cannot be confirmed in current status."` (existing string, unchanged — 400 via `InvalidOrderStatus` when confirming from `Escrow_Funded` or `In_Transit`)
- `"Only Escrow_Funded or Delivered orders can be disputed."` (400 via `InvalidOrderStatus`, replacing `"Only Escrow_Funded orders can be disputed."`)
- `"Temperature must be between -25 and 30 degrees Celsius."` (400)
- `"Checkpoint must be pickup, mid_route, or delivery."` (400)
- `"A delivery temperature reading is only accepted once the order is Delivered."` (400)
- `"Order not found."` (unified 404 for missing / not-yours / wrong-role order access — unchanged convention)

---

## 7. Frontend Plan & Human-Computer Interface

The frontend follows `FRONTEND_CHANGE_CHECKLIST.md` (Inc-2 §7 pattern) and the **Terra × Terracotta** design tokens. No new framework; vanilla ES6 only.

### 7.1 New Interface: Transporter Console (`frontend/transporter_dashboard.html` + `frontend/js/transporter.js`)
- **Page Layout:** New console replacing the transporter under-construction landing. `auth.js` routing (`frontend/js/auth.js:317`) sends `transporter` logins here instead of `dashboard.html?role=transporter`.
- **Navigation Shell:** Reuses the verified header architecture (avatar, username, role badge `"Transporter"`, logout). Role-based nav: Transporter sees Transporter Console only.
- **Sections:**
  - *Open Jobs* — table from `GET /api/logistics/jobs`: crop, quantity, destination warehouse, max temperature, farmer; `"Claim Job"` action button per row.
  - *My Deliveries* — table from `GET /api/logistics/assigned`: order number, status badge (`Assigned` / `Picked_Up` / `Delivered`), pickup/delivery timestamps, `"Confirm Pickup"` / `"Confirm Delivery"` actions (only the valid next action is shown), temperature entry (number input + checkpoint select + `"Log Temperature"` button).
  - *Delivery Detail* — expanding a row shows the temperature summary (count, min, max, last, breach flag) and the warehouse GPS with a read-only mini-map (Leaflet, same pattern as the crop modal).
- **Rules:** no `buyer_id` / `transporter_id` in request payloads (identity comes from the JWT); `textContent` only for rendered values; the modal/toast systems already used by the orders pages are reused, never re-invented; native `confirm()`/`prompt()` are forbidden (pre-Inc-3 fix-round rule).

### 7.2 Farmer & Buyer Orders Pages (extensions in place)
- `frontend/js/farmer_orders.js` and `frontend/js/buyer_orders.js`: each order row gains delivery status, transporter name, pickup/delivery timestamps, and a temperature-breach badge (shown only when breached). The buyer confirm action is shown only for `Delivered` orders (it was shown for `Escrow_Funded`); the existing `#orderActionModal` confirmation flow is reused unchanged.
- Field names follow the API (§6.3 additive keys). The pre-Inc-3 lesson applies: read the API's real field names, never invent ones.

### 7.3 Forecast Modal Telemetry Panel (label fix)
- `openForecastModal()` passes the forecast payload (including the new §6.3 fields) to the Telemetry Context renderer. The renderer displays the four values with `source: <weather_source>` / `source: <soil_source>` from the response. The separate fetch in `loadTelemetryContext` (`frontend/js/dashboard.js:1218`) is removed from the forecast-modal path. No other modal behaviour changes; the AI explanation block is untouched.

### 7.4 Buyer Registration Map Picker
- `frontend/index.html`: Leaflet 1.9.4 CDN links added (same integrity hashes as `dashboard.html:28-29,424-425`); a map div + pin-drop control added above the GPS inputs. `frontend/js/auth.js`: pin drop writes into the existing `warehouse_gps_latitude` / `warehouse_gps_longitude` inputs; manual typing still validated as today.

### 7.5 Frontend Quality & Invariant Gates
- **Zero Undefined Classes:** all new styles defined in `frontend/css/dashboard.css` (transporter console) or `frontend/css/auth.css` (map picker). The frontend contract suite's class/ID cross-checks (TC-F3/TC-F4) cover the new markup automatically — no new contract cases are needed for markup.
- **Currency Consistency:** `Rs.` throughout; no `$` literals.
- **Anti-FOUC & Zero-Trust:** transporter console has the inline synchronous auth check; no tenant IDs in payloads.

---

## 8. Role & Permission Matrix

New and changed rows only; all other rows are as Inc-2 §8.

| Endpoint / Operation | Farmer | B2B Buyer | Transporter | Agronomist | Compliance | Public / Anon |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| `GET /api/logistics/jobs` | ❌ (403) | ❌ (403) | ✅ | ❌ (403) | ❌ (403) | ❌ (401) |
| `POST /api/logistics/orders/<id>/claim` | ❌ (403) | ❌ (403) | ✅ | ❌ (403) | ❌ (403) | ❌ (401) |
| `POST /api/logistics/orders/<id>/pickup` | ❌ (403) | ❌ (403) | ✅ (assigned only) | ❌ (403) | ❌ (403) | ❌ (401) |
| `POST /api/logistics/orders/<id>/deliver` | ❌ (403) | ❌ (403) | ✅ (assigned only) | ❌ (403) | ❌ (403) | ❌ (401) |
| `POST /api/logistics/orders/<id>/temperature` | ❌ (403) | ❌ (403) | ✅ (assigned only) | ❌ (403) | ❌ (403) | ❌ (401) |
| `GET /api/logistics/orders/<id>` (+ `/temperature`) | ✅ (party) | ✅ (party) | ✅ (assigned) | ❌ (403) | ❌ (403) | ❌ (401) |
| `GET /api/logistics/assigned` | ❌ (403) | ❌ (403) | ✅ | ❌ (403) | ❌ (403) | ❌ (401) |
| `POST /api/orders/<id>/confirm-delivery` | ❌ (403) | ✅ (Delivered only) | ❌ (403) | ❌ (403) | ❌ (403) | ❌ (401) |
| `POST /api/orders/<id>/dispute` | ✅ (Escrow_Funded / Delivered) | ✅ (Escrow_Funded / Delivered) | ❌ (403) | ❌ (403) | ❌ (403) | ❌ (401) |
| `GET /dashboard/transporter` | ❌ (403) | ❌ (403) | ✅ (real summary) | ❌ (403) | ❌ (403) | ❌ (401) |
| `GET /api/telemetry/*` | ✅ | ✅ | ❌ (403) | ❌ (403) | ❌ (403) | ❌ (401) |
| `POST /api/yield/predict` | ✅ | ❌ (403) | ❌ (403) | ❌ (403) | ❌ (403) | ❌ (401) |

> **Standing Security Policy (unchanged):** roles scheduled for later increments (`agronomist`, `compliance_officer`) receive `401` / `403` or their placeholder experience on every endpoint, without exception, until their dedicated increment activates them. The transporter leaves the placeholder set in this increment only.

---

## 9. Work Breakdown Structure & Sprint Phases

The 7 team members execute Increment 3 across five sequential phases adhering to strict dependency ordering. Phase 0 produces paper only; no code is written before the owner signs §13.

```
┌────────────────────────────────────────────────────────────────────────┐
│                        INCREMENT 3 SPRINT PHASES                       │
├─────────────┬──────────────────────────────────────────┬───────────────┤
│ Phase 0     │ Contracts, Spec Check & SRS Addendum     │ Days 1–2      │
├─────────────┼──────────────────────────────────────────┼───────────────┤
│ Phase 1     │ Foundation: Migration 005 & Services     │ Days 3–5      │
├─────────────┼──────────────────────────────────────────┼───────────────┤
│ Phase 2     │ Delivery Tracking & Transporter Console  │ Days 6–9      │
├─────────────┼──────────────────────────────────────────┼───────────────┤
│ Phase 3     │ Cold-Chain Logging & Breach Visibility   │ Days 10–11    │
├─────────────┼──────────────────────────────────────────┼───────────────┤
│ Phase 4     │ Label Fix, Map Picker & Final V&V Gate   │ Days 12–14    │
└─────────────┴──────────────────────────────────────────┴───────────────┘
```

### Phase 0: Contracts, Spec Check & SRS Addendum (Days 1–2) — docs only, no code
- **Task 0.1: Telemetry spec-check decision note (owner-ratified)**
  - *Owner:* Ameer Muawiyah (Scrum Master) & Iqra Fayaz (API Designer)
  - *Deliverable:* One-page note answering, with citations: (a) the exact Contracts Delta §7.1 rows and TC-CCH-01 expectations that fix (b) would change; (b) whether fix (a) alone closes the user-visible wart; (c) recommendation: adopt (a) only, or adopt (a)+(b) with the contract + test amendments listed by file and line.
  - *Definition of Done:* Note signed by the owner; FR-CCH-006 is either committed (with its amendment list) or formally rejected for this increment.
- **Task 0.2: Increment 3 SRS Addendum (`Documentation/Increment_3_SRS_Addendum.md`)**
  - *Owner:* Manahil Sohail (Requirements Engineer)
  - *Deliverable:* Full requirement texts for FR-LOG-001–007, FR-ORD-010–012, FR-CCL-001–003, FR-TEL-006, FR-BYR-007 (+ FR-CCH-006 if committed), in the Inc-2 addendum's table format (ID, SHALL statement, source, verification method).
  - *Definition of Done:* Every requirement traces to a §2.1 feature and a §10 test case; requirement count reconciles to §2.3 (169 at Phase 0; updated to 176 including Amendment A1).
- **Task 0.3: API Contracts Delta (`Documentation/Increment_3_API_Contracts_Delta.md`)**
  - *Owner:* Iqra Fayaz (API Designer)
  - *Deliverable:* §6 of this plan written as contracts: every endpoint, request/response payload, error string, and role row, verbatim.
  - *Definition of Done:* The contracts document and this plan agree word-for-word on every error string and field name (grepped, not eyeballed).
- **Task 0.4: Sequence Diagrams (`Documentation/Increment_3_Sequence_Diagrams.md`)**
  - *Owner:* Iqra Fayaz (Software Architect)
  - *Deliverable:* Diagram 12 — Delivery Tracking (claim → pickup → deliver → confirm); Diagram 13 — Cold-Chain Logging & Breach; Diagram 14 — Telemetry Label Fix; plus an amendment note to Inc-2 Diagram 1 (buyer onboarding gains the map picker step). All diagrams parse/render (Mermaid rule: no literal `;` in text, always `&#59;`).
  - *Definition of Done:* Diagrams render with zero failures; traceability matrix maps each diagram to its FRs.

### Phase 1: Foundation — Migration 005 & Services (Days 3–5)
- **Task 1.1: Migration 005 (`005_increment_3_logistics_coldchain.sql`)**
  - *Owner:* Bareera Noor (Database Administrator)
  - *Deliverable:* The §5.2 DDL, applied via the existing migrator.
  - *Definition of Done:* Every statement in §5.2 executed against a scratch SQLite database with zero errors; `migrate.py` applies 001–005 on a clean database; schema version 5; `foreign_key_check` returns 0 violations; `init_db.py` seeds a transporter test account (username `ali_transporter`, password per the existing seed convention) the same way it seeds `tahir_farmer` / `sara_buyer`.
- **Task 1.2: Logistics + Cold-Chain Services (`backend/services/logistics_service.py`, `backend/services/coldchain_service.py`)**
  - *Owner:* Ameer Muawiyah (Core Backend Engineer)
  - *Deliverable:* Pure business logic per §4.2; `BEGIN IMMEDIATE` transactions; breach flag as a pure function.
  - *Definition of Done:* Service functions callable in isolation; claim race proven by a concurrent-claim test (TC-LOG-03's second-claim leg, §10.2).
- **Task 1.3: Logistics Blueprint Shell (`backend/logistics.py`, registration in `backend/app.py`)**
  - *Owner:* Ameer Muawiyah (Core Backend Engineer)
  - *Deliverable:* Blueprint registered by the same importlib pattern as `yield_bp` / `ai_bp`; routes return 404/403 correctly before Phase 2 wires the service calls.
  - *Definition of Done:* `GET /api/logistics/jobs` with a transporter token returns 200 with the list envelope (empty on a fresh DB).
- **Task 1.4: Phase 1 Regression Certification**
  - *Owner:* Muhammad Hashir (QA & DevOps Engineer)
  - *Definition of Done:* Full gate via `python backend/run_gate.py` only: **120 / 120** (no new cases yet) — the foundation changes nothing observable.

### Phase 2: Delivery Tracking & Transporter Console (Days 6–9)
- **Task 2.1: Claim / Pickup / Deliver Endpoints (`backend/logistics.py` + `logistics_service.py`)**
  - *Owner:* Ameer Muawiyah (Core Backend Engineer)
  - *Deliverable:* §6.1 endpoints with §4.3 transitions, listing mirror, and the §6.5 error strings verbatim.
  - *Definition of Done:* Full lifecycle executable by API calls: create order → claim → pickup → deliver; each step's status, timestamps, and listing status verified in the database.
- **Task 2.2: Confirm / Dispute Precondition Changes (`backend/services/order_service.py`)**
  - *Owner:* Ameer Muawiyah (Core Backend Engineer)
  - *Deliverable:* `confirm_delivery` requires `Delivered` and preserves `delivered_at`; `dispute_order` accepts `Delivered`; nothing else in the file changes (checkout, cancel, refund untouched — diff review must show exactly the two precondition hunks).
  - *Definition of Done:* The diff to `order_service.py` contains no change outside the two preconditions; `escrow_service.py` diff is empty.
- **Task 2.3: Transporter Console (`frontend/transporter_dashboard.html`, `frontend/js/transporter.js`, `frontend/js/auth.js` routing)**
  - *Owner:* Manahil Zardad (UI/UX Designer)
  - *Deliverable:* §7.1 console; placeholder retired; role nav updated.
  - *Definition of Done:* Conforms to the frontend checklist with zero console errors, zero undefined CSS classes, anti-FOUC guard; a transporter can complete a full delivery by clicking only.
- **Task 2.4: Orders Pages Delivery Badges (`farmer_orders.js`, `buyer_orders.js`)**
  - *Owner:* Manahil Zardad (UI/UX)
  - *Deliverable:* §7.2 extensions; buyer confirm shown only for `Delivered` orders.
  - *Definition of Done:* Farmer and buyer order rows show delivery status and timestamps; no invented field names (grepped against §6.3).
- **Task 2.5: Logistics Test Suite (`backend/test_logistics.py`, TC-LOG-01–11)**
  - *Owner:* Muhammad Hashir (QA & DevOps)
  - *Deliverable:* §10.2 cases.
  - *Definition of Done:* New suite passes 11/11; gate total 131/131 via `run_gate.py` only.

### Phase 3: Cold-Chain Logging & Breach Visibility (Days 10–11)
- **Task 3.1: Temperature Endpoints (`backend/logistics.py` + `coldchain_service.py`)**
  - *Owner:* Ameer Muawiyah (Core Backend Engineer)
  - *Deliverable:* §6.2 endpoints with −25…30 °C validation and append-only readings.
  - *Definition of Done:* Out-of-range reading rejected 400; reading by a non-assigned transporter rejected 404; breach computed correctly on both sides of the threshold.
- **Task 3.2: Breach UI (transporter console, buyer/farmer orders pages)**
  - *Owner:* Manahil Zardad (UI/UX)
  - *Deliverable:* §7.1 temperature entry; §7.2 breach badges; buyer confirmation view shows the breach warning before settlement.
  - *Definition of Done:* A breached delivery shows its flag in all three views; an unbreached delivery shows none.
- **Task 3.3: Cold-Chain Test Suite (`backend/test_coldchain.py`, TC-CCL-01–07)**
  - *Owner:* Muhammad Hashir (QA & DevOps)
  - *Deliverable:* §10.2 cases.
  - *Definition of Done:* New suite passes 7/7; gate total 138/138 via `run_gate.py` only.

### Phase 4: Label Fix, Map Picker & Final V&V Gate (Days 12–14)
- **Task 4.1: Telemetry Label Fix (FR-TEL-006; FR-CCH-006 only if committed in Phase 0)**
  - *Owner:* Ameer Muawiyah (Core Backend Engineer) & Hasnain Hamza (Lead Data Architect)
  - *Deliverable:* Additive yield-response fields (§6.3); forecast-modal panel renders from the response (§7.3); if committed, the cache-only-live change with its contract + test amendments.
  - *Definition of Done:* A forecast built from live data shows `source: live_api` in the modal (verified in the browser against never-queried coordinates); the yield formula output is byte-identical before/after (TC-YLD-01 benchmark 18,367.65 kg, 88% / 94% confidence unchanged).
- **Task 4.2: Buyer Map Picker (FR-BYR-007)**
  - *Owner:* Manahil Zardad (UI/UX)
  - *Deliverable:* §7.4 picker; Leaflet CDN added to `index.html`.
  - *Definition of Done:* Dropping a pin fills both GPS inputs; manual entry still works; registration with a picked location creates the buyer with the picked coordinates (verified end-to-end).
- **Task 4.3: Telemetry Label Test (TC-TEL-05) + Contract Suite Coverage**
  - *Owner:* Muhammad Hashir (QA & DevOps)
  - *Deliverable:* `test_yield_telemetry.py` gains TC-TEL-05 (yield response carries sources + values); frontend contract suite covers the new markup with zero new cases.
  - *Definition of Done:* Suite passes 12/12; gate total **148/148** via `run_gate.py` only (incorporating Phase 5's `TC-TRN-01–09` per Amendment A1).
- **Task 4.4: Master V-Model Integration Sign-Off**
  - *Owner:* Ameer Muawiyah (Scrum Master) & Muhammad Hashir (QA Lead)
  - *Definition of Done:* Full gate **148/148** (147/147 after Phase 5, 148/148 after Phase 4); live end-to-end demo (§10.4); sign off `INCREMENT_3_INTEGRATION_REPORT.md`.

---

## 10. Verification & Validation Strategy (V-Model Gate)

### 10.1 Standing Invariant Rules
1. The **120** automated checks established through the AI merge are sacrosanct: they must remain 100% green at every sprint boundary.
2. **No new NFRs.** Existing targets apply unchanged: telemetry endpoints keep their 6-hour cache behaviour unless Phase 0 amends it; temperature writes are plain inserts with no new latency target; the launcher and AI behaviour are untouched.
3. The gate runs **only** via `python backend/run_gate.py` (isolated temp-DB copy) or on a scratch copy — never by running suites directly in the live workspace (standing rule from the Dec 4, 2026 live-DB wipe incident).
4. Money flows are verified by the existing escrow suite plus the re-sequenced confirm path (§10.3): escrow release happens **only** via `buyer_confirmation` — proven by grep (`release_escrow(` call sites) and by test, at every phase boundary.

### 10.2 Automated Test Suites for Increment 3

1. **`backend/test_logistics.py` (NEW — 11 tests, TC-LOG):**
   - TC-LOG-01 — Open jobs: `Escrow_Funded` orders with no delivery listed; `Completed`/`Cancelled` orders excluded; RBAC (farmer/buyer 403, anon 401).
   - TC-LOG-02 — Claim: creates one `deliveries` row (`Assigned`); order status stays `Escrow_Funded`.
   - TC-LOG-03 — Claim race: second claim of the same order fails (409 `"Order is already assigned."`); exactly one delivery row exists.
   - TC-LOG-04 — Pickup happy path: order → `In_Transit`, listing `Sold → In Transit`, `picked_up_at` set, delivery `Picked_Up`.
   - TC-LOG-05 — Pickup guards: non-assigned transporter 404; pickup from `In_Transit` 409; pickup of an unclaimed order 409.
   - TC-LOG-06 — Deliver happy path: order → `Delivered`, listing `In Transit → Delivered`, `delivered_at` set on order and delivery, `auto_release_at = delivered_at + 72h` stored.
   - TC-LOG-07 — Deliver guards: non-assigned transporter 404; deliver from `Escrow_Funded` 409.
   - TC-LOG-08 — Confirm from `Delivered`: escrow RELEASED, farmer wallet credited, `release_tx_ref = TRIGGER:buyer_confirmation;...`, `delivered_at` preserved byte-identical.
   - TC-LOG-09 — Confirm from `Escrow_Funded` now rejected (400 `"Order cannot be confirmed in current status."`).
   - TC-LOG-10 — Cancel from `In_Transit` rejected (400); dispute from `Delivered` accepted and freezes escrow.
   - TC-LOG-11 — Delivery detail: assigned transporter, party buyer, party farmer see it; anyone else 404; `auto_release_at` present in the deliver response and nothing acts on it (no auto-release: assert no `auto_timeout` trigger string exists anywhere in `backend/`).
2. **`backend/test_coldchain.py` (NEW — 7 tests, TC-CCL):**
   - TC-CCL-01 — Log reading at pickup: 201, stored with checkpoint + timestamp.
   - TC-CCL-02 — Out-of-range reading rejected (400); non-number rejected (400); bad checkpoint rejected (400).
   - TC-CCL-03 — Reading by a non-assigned transporter rejected (404); reading for an order with no delivery rejected (404).
   - TC-CCL-04 — Breach: a reading above `max_temperature_celsius` sets `breach: true` on the summary and on the new reading's response.
   - TC-CCL-05 — No breach: all readings at or below max give `breach: false`.
   - TC-CCL-06 — Summary: count, min, max, last reading, and `last_recorded_at` correct across three readings.
   - TC-CCL-07 — Delivery checkpoint guard: a `delivery`-checkpoint reading logged while the order is not yet `Delivered` is rejected with 400 (`"A delivery temperature reading is only accepted once the order is Delivered."`); a `delivery`-checkpoint reading logged after delivery succeeds (201).
3. **`backend/test_yield_telemetry.py` (extended — +1 test, TC-TEL-05):**
   - TC-TEL-05 — Yield response carries `weather_source`, `soil_source`, and the four telemetry values the forecast used; values match the fixture values in offline mode; formula outputs unchanged (TC-YLD-01 benchmark still 18,367.65 kg / 88%).
4. **`backend/test_frontend_contract.py` (no new cases):** existing TC-F3/TC-F4 cross-checks cover the transporter console, the breach badges, and the map picker markup automatically. Any undefined class or ID fails the suite.
5. **`backend/run_gate.py`:** SUITES gains `("test_logistics.py", 11)`, `("test_coldchain.py", 7)`, and (per Amendment A1 Phase 5) `("test_transporter_verification.py", 9)`; `test_yield_telemetry.py` count 11 → 12. Phase 5 gate: **138 + 9 = 147**; Increment 3 final gate after Phase 4: **120 + 19 + 9 = 148** (FR-CCH-006 rejected in Phase 0).

### 10.3 Required Updates to Existing Tests (not new cases)
- **`backend/test_auth.py`, TC-17:** the transporter leg changes — `GET /dashboard/transporter` with a transporter token must now return 200 with a real summary, not `"under construction"`. Buyer, agronomist, and compliance legs are unchanged.
- **`backend/test_escrow_orders.py`, confirm-delivery cases:** every happy-path case that confirms straight from `Escrow_Funded` must be re-sequenced through claim → pickup → deliver first. The settlement assertions (wallet credit, `release_tx_ref`, `Completed`) are unchanged. The suite's case count does not change.
- **`backend/test_escrow_orders.py`, cancel/dispute cases:** cancel-from-`Escrow_Funded` cases are unchanged; dispute cases gain a `Delivered`-state leg.

### 10.4 Live End-to-End Demo (acceptance, by hand, on the demo laptop)
Farmer lists Wheat → buyer purchases (escrow funded) → transporter claims the job, confirms pickup (order `In_Transit`) → transporter logs a pickup temperature → transporter confirms delivery (order `Delivered`, `delivered_at` set) → buyer sees the delivery + temperature summary, confirms (escrow released, farmer wallet credited). Then a second run with a breaching temperature shows the breach flag on the buyer confirmation view. Then a forecast on a fresh listing shows `source: live_api` in the modal.

---

## 11. Risk Analysis & Mitigation Engineering

| Risk ID | Risk Description | Severity | Probability | Technical Mitigation Strategy |
|---|---|:---:|:---:|---|
| **RSK-INC3-01** | **Confirm-precondition change breaks certified flows:** existing tests, frontend, and the demo assume confirm works from `Escrow_Funded`. | High | High | Phase 0 lists every affected test and flow; Phase 2 re-sequences them before the gate runs; the buyer contract (confirm → paid) is unchanged, only the precondition moves. |
| **RSK-INC3-02** | **Claim race / double delivery:** two transporters claim the same order concurrently. | High | Medium | `BEGIN IMMEDIATE` transaction + `deliveries.order_id UNIQUE` (DB-level backstop); TC-LOG-03 proves it. |
| **RSK-INC3-03** | **Auto-release accidentally activated:** a builder wires the dormant seam into a scheduler or trigger. | High | Low | D-INC3-01 is explicit; TC-LOG-11 asserts no `auto_timeout` trigger string exists in `backend/`; §9 Task 2.2 diff review requires an empty `escrow_service.py` diff. |
| **RSK-INC3-04** | **Self-reported temperatures are not proof:** readings are manual entries; a transporter can type any in-range number. | Medium | High | Honest design: readings are a *record*, not a *proof*. The plan never claims sensor verification; the breach flag is advisory to the buyer. Any future hardware claim belongs to a later increment with real ingestion. |
| **RSK-INC3-05** | **Telemetry contract amendment breaks the yield confidence story:** changing what gets cached changes the confidence formula's inputs (`cache` vs `offline_fixture` counts). | Medium | Medium | Phase 0 gate: fix (b) is adopted only with the contract + test amendments and a re-run of TC-YLD-01/TC-YLD-04 (confidence benchmarks must be unchanged). Fix (a) alone has zero effect on confidence. |
| **RSK-INC3-06** | **Scope creep into QR / hardware / routing:** builders add scanning, devices, or ETA math. | Medium | Medium | §2.2 is explicit; the Scrum Master enforces the boundary; no QR library, no device code, no routing code in any phase's file list. |
| **RSK-INC3-07** | **Migration failure on existing installs:** migration 005 fails on team databases with real orders. | Medium | Low | New tables only — no ALTERs, no data migration; the migrator's checksum + `foreign_key_check` gates apply; Phase 1 proves it on a scratch DB before any team database sees it. |
| **RSK-INC3-08** | **Frontend field-name drift (repeat of the pre-Inc-3 orders-pages incident):** new pages read invented API field names. | Medium | Medium | §6.3 field names are pinned in Phase 0 contracts; Task 2.4 requires a grep proving every field read exists in the API serializers; the frontend contract suite fails on undefined IDs/classes. |

---

## 12. Future-Increment Readiness & Architectural Seams

Increment 3 intentionally leaves hooks for future increments without building them:

1. **Seam for Increment 4 (Agronomist & Compliance):** `deliveries` + `temperature_readings` give the Compliance Officer a complete custody-and-temperature audit trail for dispute adjudication; `order_status = 'Disputed'` from `Delivered` is the entry point. The `transporters` table is the anchor for any future transporter rating or licensing record.
2. **Seam for routing / ETA (future logistics work):** `buyers.warehouse_gps_latitude/longitude` (now genuinely populated via the map picker) plus the farmer listing GPS give a future increment both endpoints of every route. No routing math is built now.
3. **Seam for QR / proof-of-delivery media (future):** `deliveries.delivery_note` is the free-text slot where a future increment can attach a signature capture or photo reference; the `deliveries` row is the anchor a QR code would encode (`order_id` / `delivery_id`).
4. **Seam for auto-release (still dormant):** `escrow_holdings.auto_release_at` remains computed and stored, and `release_escrow(order_id, trigger)` still accepts a trigger parameter. Activation remains a future owner decision — this plan deliberately does not take it.
5. **Seam for consumer provenance (Increment 5):** the custody chain (`listings → orders → deliveries → temperature_readings`) extends the batch's story from farm to warehouse; a future consumer scan can traverse it.

---

## 13. Scrum Master Decision List

### 13.1 Status: DECIDED — Approved by the Scrum Master on 2026-12-05

#### Decision D-INC3-01: Escrow Auto-Release Stays OFF
- **Status:** **APPROVED — buyer confirmation only.**
- **Decision:** Escrow auto-release is **not activated** in Increment 3. Buyer confirmation (`POST /api/orders/<id>/confirm-delivery`) remains the **only** release trigger. The 72-hour `auto_release_at` seam (computed and stored at delivery) stays built but dormant: it is computed, returned in the deliver response for transparency, and acted on by nothing.
- **What this forbids:** no scheduler, no background job, no timer, no `auto_timeout` trigger call, no code path that releases escrow without a buyer confirmation. TC-LOG-11 enforces the absence by grep.
- **What this does not forbid:** computing and storing `auto_release_at` (already the Inc-2 behaviour); displaying it.

#### Decision D-INC3-02: Transporter Onboarding & Verification (Amendment A1)
- **Status:** **APPROVED by the owner (Ameer Muawiyah, Scrum Master) — 2026-12-05.**
- **Decision:** Transporters register through the product with identity and vehicle details (`full_name`, `phone`, `cnic`, `vehicle_type`, `vehicle_plate`) and are verified by a Compliance Officer (`officer_review`) before claiming delivery jobs (`verification_status == 'verified'`). Compliance Officer role is activated for transporter verification only; Agronomist stays out of scope. Verification outcomes flow through `verification_service.py` as status + method so a future phone-OTP swap changes only the decision step. Planning standard from this decision forward: production-ready, real-world scenarios in mind — not demo-scoped. Supersedes the minimal transporter profile recommendation in §13.2 Q3.

### 13.2 Status: DECIDED — Owner adopted all recommendations on 2026-12-05
The owner answered "do the recommended" on 2026-12-05: every recommendation below is adopted as the decision (subject to D-INC3-02 superseding Q3). Builders must not re-litigate these; the "If the owner decides otherwise" column is retained only as the record of what was considered and set aside.

**Decisions recorded:** Q1 claim model; Q2 flag only; Q3 minimal profile *(superseded by D-INC3-02, Amendment A1)*; Q4 pickup + delivery required, mid-route optional; Q5 name only; Q6 QR out; Q7 fix (a) alone — FR-CCH-006 is formally **REJECTED** for this increment (fix (b) not adopted); Q8 registration only. Requirements total becomes **176** (153 functional + 23 non-functional); final gate target becomes **148** (147 after Phase 5, 148 after Phase 4).

| # | Question | Plan's Recommendation | If the owner decides otherwise |
|---|---|---|---|
| **Q1** | **Job assignment model:** does a transporter *claim* open jobs from a board, or does the buyer/farmer *assign* a specific transporter? | **Claim model** — transporter picks from `GET /api/logistics/jobs`; no assignment UI for buyer/farmer. Simplest; no new role permissions. | Assignment model needs an assign endpoint + buyer/farmer UI + a new FR-LOG (assign) and a new TC-LOG case; Phase 2 grows by ~1 day. |
| **Q2** | **Breach consequence:** when a reading exceeds the max temperature, is the delivery only *flagged*, or does it *block* `confirm-delivery` / auto-dispute? | **Flag only** — the buyer sees the breach warning at confirmation and decides. Blocking settlement is a money-flow change. | Blocking needs a new guard in `confirm_delivery` + a new error string + TC-LOG cases; auto-dispute needs the Inc-4 adjudication design pulled forward — do not choose this lightly. |
| **Q3** | **Transporter profile:** minimal `transporters` table (`user_id` only) or a profile with vehicle/contact fields? | **Minimal** — `user_id` + `created_at` only (§5.2). Vehicle/contact fields deferred. *(**Superseded by D-INC3-02 / Amendment A1, 2026-12-05**: transporters now submit identity and vehicle fields via registration and undergo Compliance Officer verification.)* | Profile fields need a registration-form change + validation + new FR-LOG text; Phase 1 grows. |
| **Q4** | **Temperature checkpoints:** pickup + delivery required, mid-route optional — or a fixed number of required readings? | **Pickup + delivery required, mid-route optional.** The `delivery` checkpoint reading is required before `deliver` succeeds. | A fixed count (e.g. 3 readings) needs the count enforced in the deliver guard + a TC-CCL case. |
| **Q5** | **Transporter identity shown to buyer/farmer:** name only, or name + contact? | **Name only** (username) on the order detail. No phone number is collected from transporters in this increment. | Contact display needs a transporter contact field (ties to Q3). |
| **Q6** | **QR handshake:** in or out for this increment? | **Out** — custody transfer is a console action by the assigned transporter. QR stays deferred (Inc-2 §2.2). | In needs a QR library, a scan flow, and camera handling — a different increment's worth of scope; say so explicitly. |
| **Q7** | **Telemetry fix (b):** if Phase 0 finds the contract amendable, adopt fix (b) as well, or is fix (a) alone enough? | **Phase 0 decides with evidence; owner ratifies.** The plan's default is (a) alone. | Adopting (b) adds the §9 Task 4.1 amendments and one TC-CCH case update; gate becomes 140. |
| **Q8** | **Map picker placement:** registration form only, or also buyer profile editing later? | **Registration only** in Increment 3. There is no buyer profile-edit page today; building one is out of scope. | Profile editing is a separate feature (new page + endpoint + FR-BYR); do not fold it in silently. |

---
*End of Master Architecture & Execution Plan for Increment 3 (v1.0 APPROVED).*
**Status:** APPROVED 2026-12-05 — §13.1 (already decided) and §13.2 (all recommendations adopted) signed by the owner. Phase 0 may start; no code is written before Phase 0 completes.

---

## Amendment A1 — Transporter Onboarding & Verification (D-INC3-02, 2026-12-05)
### Status: APPROVED by the owner (Ameer Muawiyah, Scrum Master) — 2026-12-05
### Decision: D-INC3-02

This amendment adds transporter onboarding and verification to Increment 3. It is part of the plan from the moment it lands in the repo; where it conflicts with the plan body, this amendment wins.

---

### 1. Why this exists

The plan as approved treated transporters as actors who already exist: the registration form offered only Farmer and Buyer, the transporter profile was minimal (`user_id` + `created_at`), and the only way in was a seeded test account or a raw API call. That is a demo arrangement, not a product one. A role that real users cannot join is not a shipped feature.

**Decision D-INC3-02 (owner, 2026-12-05):** transporters register through the product, submit identity and vehicle details, and are verified before they can claim work. Planning standard from this decision forward: production-ready, real-world scenarios in mind — not demo-scoped.

### 2. What this supersedes

- **Plan §13.2 Q3 (minimal transporter profile)** — superseded. The profile gains identity and vehicle fields (§4 below). The lazy-creation fallback in `logistics_service._get_or_create_transporter_id` stays for pre-existing accounts; such profiles are `pending` and cannot claim until verified.
- **Plan §2.2 item 6 (Agronomist and Compliance Officer activation out of scope)** — revised. The **Compliance Officer is activated for transporter verification only**. The Agronomist remains out of scope, untouched.
- **Plan §6.4 ("No registration change")** — revised for the transporter role only. Buyer onboarding (payload, D-INC2-11 validation, atomicity) is unchanged; farmer registration is unchanged.

### 3. The verification method — officer review now, OTP-ready by construction

Verification is performed by a **compliance officer reviewing the submitted details** (approve / reject with a reason). This method is chosen deliberately:

- It works **fully offline** — no SMS provider, no external service, no internet — so it can be demonstrated anywhere, including the university presentation.
- It is a real verification: a named human checks identity and vehicle details before a stranger takes custody of a farmer's crop and an escrow-backed delivery.

**The OTP seam (binding design rule):** phone-OTP is the expected production upgrade, and the structure must make that swap small. Therefore:

1. Verification outcomes are recorded through one service (`verification_service.py`) as a **status** (`pending` / `verified` / `rejected`) plus **method** (`verification_method` — `officer_review` now; a future OTP provider writes its own method name), decision time, and decider.
2. **Enforcement reads the status only.** The claim gate checks `verification_status == 'verified'` and nothing else — never the method, never the decider. The transporter console likewise renders from the status.
3. A future OTP flow therefore changes only the *decision step* (who/what sets the status) — registration, the data model, the claim gate, and the console do not change.

No OTP is built in this increment. No document upload is built either: the officer reviews the submitted details as recorded; file uploads are a future hardening step, noted here so nobody mistakes the current review for document verification.

### 4. Data model — migration 006

New file `backend/database/migrations/006_transporter_verification.sql` (executed against a scratch database through the real `migrate.py` path before this amendment was written — applies cleanly, schema version 6, `foreign_key_check` clean, existing rows default to `pending`, duplicate CNIC blocked, CHECK and FK enforced):

```sql
ALTER TABLE transporters ADD COLUMN full_name TEXT;
ALTER TABLE transporters ADD COLUMN phone TEXT;
ALTER TABLE transporters ADD COLUMN cnic TEXT;
ALTER TABLE transporters ADD COLUMN vehicle_type TEXT;
ALTER TABLE transporters ADD COLUMN vehicle_plate TEXT;
ALTER TABLE transporters ADD COLUMN verification_status TEXT NOT NULL DEFAULT 'pending'
    CHECK (verification_status IN ('pending', 'verified', 'rejected'));
ALTER TABLE transporters ADD COLUMN verification_method TEXT;
ALTER TABLE transporters ADD COLUMN verified_at TEXT;
ALTER TABLE transporters ADD COLUMN verified_by INTEGER REFERENCES users(id) ON DELETE RESTRICT;
ALTER TABLE transporters ADD COLUMN rejection_reason TEXT;
CREATE UNIQUE INDEX idx_transporters_cnic ON transporters(cnic);
CREATE UNIQUE INDEX idx_transporters_phone ON transporters(phone);
```

(`ADD COLUMN` with a constant default and a CHECK the default satisfies is legal SQLite — verified by execution, unlike the Increment 2 `ADD COLUMN … UNIQUE` trap. NULL CNIC/phone values coexist under the unique indexes, so pre-existing profiles are unaffected.)

### 5. Registration — `POST /api/auth/register`, `role = "transporter"`

Mirrors the buyer pattern (route validates, service persists atomically).

**Fields — all required, all-or-nothing** (any missing/empty → 400):
`"Transporter name, phone, CNIC, vehicle type, and plate number are required."`

| Field | Rule | Stored as |
|---|---|---|
| `full_name` | 3–100 chars | trimmed |
| `phone` | spaces/dashes stripped; `03XXXXXXXXX` (11 digits) or `+923XXXXXXXXX` | normalized 11-digit `03…` form |
| `cnic` | 13 digits, or dashed `XXXXX-XXXXXXX-X` | normalized 13 digits |
| `vehicle_type` | one of `Truck`, `Pickup`, `Van`, `Tractor Trolley`, `Other` | as given |
| `vehicle_plate` | 3–12 chars: letters, digits, dash, space | trimmed, uppercased |

Any format failure → 400 `"Invalid transporter details."`

**Uniqueness** (checked inside the service transaction): normalized CNIC already present → 409 `"CNIC is already registered."`; normalized phone already present → 409 `"Phone number is already registered."`; username duplicate keeps the existing 409 `"Username already exists."`

**Success** → 201, profile created with `verification_status = 'pending'`:
```json
{ "success": true,
  "message": "Transporter registration successful. Your account is pending verification.",
  "user": { "user_id": …, "username": …, "role": "transporter",
            "farmer_id": null, "buyer_id": null,
            "transporter_id": …, "verification_status": "pending" } }
```

### 6. Verification service and compliance endpoints

**New module `backend/services/verification_service.py`** owns the transporter profile lifecycle:

- `create_transporter_account(conn, username, password_hash, email, full_name, phone, cnic, vehicle_type, vehicle_plate)` — atomic user + profile insert; pre-checks username/CNIC/phone and raises a typed 409 error carrying the pinned strings above.
- `list_verifications(conn, status=None)` — profiles joined to usernames; pending first, then newest.
- `approve_transporter(conn, transporter_id, officer_user_id)` — only from `pending` (else 409 `"Transporter is not pending verification."`); sets status `verified`, `verification_method = 'officer_review'`, `verified_by`, `verified_at`, clears `rejection_reason`.
- `reject_transporter(conn, transporter_id, officer_user_id, reason)` — reason required (empty → 400 `"A rejection reason is required."`); same 409 from non-pending; sets status `rejected`, method, decider, time, and the reason.
- `get_compliance_summary(conn)` — `{ pending_count, verified_count, rejected_count }`.
- `get_transporter_verification(conn, user_id)` — `{ verification_status, rejection_reason }` for the console banner.

**New blueprint `backend/compliance.py`** (registered in `app.py` by the same importlib pattern as `logistics_bp` / `ai_bp`, prefix `/api/compliance`):

- `GET /api/compliance/verifications?status=pending|verified|rejected` (no param = all) — compliance_officer only (other roles 403, anonymous 401). Data: list of `{ transporter_id, user_id, username, full_name, phone, cnic, vehicle_type, vehicle_plate, verification_status, verification_method, verified_at, rejection_reason, created_at }`.
- `POST /api/compliance/verifications/<transporter_id>/approve` — officer only; 200 with the updated profile; unknown id → 404 `"Transporter not found."`
- `POST /api/compliance/verifications/<transporter_id>/reject` — body `{ "reason": "…" }`; officer only; 200 updated profile; 400 missing reason; 404 unknown id.
- `GET /dashboard/compliance` (in `app.py`, replacing the compliance placeholder; the placeholder loop loses `"compliance"`) — officer only; data = the summary counts.

### 7. Enforcement — the claim gate

In `logistics_service.claim_job`, the transporter is resolved and their status checked **first**, before the order lookups:

- `pending` → 403 `"Your transporter account is pending verification."`
- `rejected` → 403 `"Your transporter verification was rejected."`

(New typed error in `logistics_service.py`, following the existing `LogisticsError` pattern.) Verified transporters see no change: the 409 already-assigned race behavior and every other claim rule are untouched. Pickup and deliver are **not** gated — status never moves backward, so a transporter holding a job is verified by construction. `escrow_service.py` is untouched; D-INC3-01 stands.

`get_transporter_dashboard_summary` gains two additive keys — `verification_status`, `rejection_reason` — with all existing keys and types unchanged (TC-17 must stay green).

### 8. Seeds (`backend/database/init_db.py`)

- New seed user: `compliance_officer` / `CompliancePass1` / role `compliance_officer` / `compliance@agrigrid.pk`.
- The seeded transporter profile is completed and verified (idempotent — only filled while its `cnic IS NULL`, so re-running init never overwrites a real decision): full_name `Ali Khan`, phone `03001234567`, cnic `3520212345671`, vehicle_type `Truck`, vehicle_plate `LEA-1234`, status `verified`, method `officer_review`, `verified_by` NULL (seeded, not officer-decided).

### 9. Frontend

- **Registration form** (`frontend/index.html`, `frontend/js/auth.js`): `Transporter` option in `#regRole`; new `#transporterFields` section mirroring `#buyerFields` (inputs `regFullName`, `regPhone`, `regCnic`, `regVehicleType` select with the five pinned types, `regVehiclePlate`). The role switcher and the submit handler gain the transporter branch in the existing style (client-side required check with the existing alert pattern; server stays the source of truth). On success the server's pending-verification message is shown. Login routing gains `compliance_officer` → `compliance_dashboard.html`. The sign-in colonnade's Transporter and Compliance Officer cards stop presenting as future/unavailable; the Agronomist card is unchanged.
- **Transporter console** (`frontend/transporter_dashboard.html`, `frontend/js/transporter.js`): a status banner driven by the dashboard summary's new keys. Pending → "Your account is pending verification. You can browse jobs, but claiming is enabled once a compliance officer verifies your details." Rejected → the banner shows the recorded reason. Verified → no banner. No client-side claim block is invented — the API 403 surfaces through the existing toast, as with every other claim error.
- **Compliance console** (NEW `frontend/compliance_dashboard.html` + `frontend/js/compliance.js`): follows the transporter console pattern (auth guard, anti-FOUC guard, role check). Summary counts, then the verifications table (username, name, phone, CNIC, vehicle, plate, status, submitted date) with Approve / Reject on pending rows. Reject collects the reason through the existing modal system with a text input — never `prompt()`. Actions call the compliance endpoints and refresh; feedback via the existing toast system.

### 10. Requirements added (new family FR-TRN)

- **FR-TRN-001** — The system SHALL offer Transporter as a registration role, requiring full name, phone, CNIC, vehicle type, and plate number, all-or-nothing.
- **FR-TRN-002** — The system SHALL validate transporter field formats and SHALL reject a registration whose CNIC or phone is already registered.
- **FR-TRN-003** — A newly registered transporter SHALL hold `pending` verification status with the submitted profile stored, until a verification decision is recorded.
- **FR-TRN-004** — A compliance officer SHALL be able to list transporter profiles, filterable by verification status.
- **FR-TRN-005** — A compliance officer SHALL be able to approve a pending transporter, or reject one with a recorded reason; each decision SHALL record the method, the decider, and the time.
- **FR-TRN-006** — Only a verified transporter SHALL be able to claim a delivery job; a pending or rejected transporter SHALL receive a clear refusal stating their status.
- **FR-TRN-007** — The transporter console SHALL display the transporter's verification status, including the rejection reason when rejected.

Totals: 169 + 7 = **176 requirements** (153 functional + 23 non-functional). No new NFRs.

### 11. Tests added — `backend/test_transporter_verification.py` (TC-TRN-01–09)

- **TC-TRN-01** — Register with all fields → 201; profile stored `pending`; login succeeds.
- **TC-TRN-02** — Missing/partial fields → 400 (pinned string); malformed CNIC → 400; malformed phone → 400; unknown vehicle_type → 400 (`"Invalid transporter details."`).
- **TC-TRN-03** — Duplicate CNIC → 409; duplicate phone → 409 (including dashed-vs-undashed CNIC normalization).
- **TC-TRN-04** — Pending transporter claims a funded order → 403 `"Your transporter account is pending verification."`
- **TC-TRN-05** — Verifications list: officer 200; farmer/buyer/transporter 403; anonymous 401.
- **TC-TRN-06** — Approve → status `verified`, method `officer_review`, `verified_by` set; the transporter then claims successfully (201).
- **TC-TRN-07** — Reject without reason → 400; reject with reason → `rejected`; claim → 403 `"Your transporter verification was rejected."`; approve on a non-pending profile → 409.
- **TC-TRN-08** — Seed regression: `ali_transporter` is `verified` and can claim; `compliance_officer` seed logs in with role `compliance_officer`.
- **TC-TRN-09** — `GET /dashboard/transporter` data includes `verification_status`; `GET /dashboard/compliance` returns the three counts for the officer and 403 for other roles.

Gate: 138 + 9 = **147** after this phase; Phase 4's TC-TEL-05 brings the increment final gate to **148**.

### 12. Sequencing

This work is numbered **Phase 5** (Phases 0–4 keep their numbers) but is **scheduled next**, before Phase 4: both touch the registration form, and this one is the user-facing gap. Phase 4 (telemetry label fix, buyer map picker, final V&V and the integration report) runs after and its V&V covers this phase too. Build order inside the phase: docs → backend → frontend (the frontend starts only after the backend is merged).
