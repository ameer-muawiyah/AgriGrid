# Software Requirements Specification (SRS) Addendum
## Increment 3: Physical Bridge (Logistics & Cold-Chain)

| Field | Value |
|---|---|
| **Project Name** | Agri-Grid: Smart Agriculture & Food Security Ecosystem |
| **Document ID** | `AG-SRS-INC3-001` |
| **Version** | 1.1 (Increment 3 SRS Addendum — Updated for Amendment A1 / D-INC3-02) |
| **Prepared By** | Manahil Sohail (Requirements Engineer — RE Track Lead) |
| **Reviewed By** | Ameer Muawiyah (Scrum Master + Core Backend Engineer) |
| **Date** | 2026-12-05 |
| **Governing Document** | Increment 3 Master Plan (`AG-PLAN-INC3-001 v1.0`) + Amendment A1 (Decision D-INC3-02, approved 2026-12-05) |
| **Baseline Reference** | Increment 1 SRS (`AG-SRS-INC1-001 v1.1`), Increment 2 SRS Addendum (`AG-SRS-INC2-001 v1.3`), Phase 0 Telemetry Decision Note (`2026-12-05`) |
| **Location** | `./Documentation/Increment_3_SRS_Addendum.md` |

---

## Table of Contents

1. [Introduction & Governing Context](#1-introduction--governing-context)
   - 1.1 Purpose & Scope Boundary
   - 1.2 Document Conventions & Requirement Prefixes
   - 1.3 References & Source Document Hierarchy
   - 1.4 Baseline Confirmation & Invariant Rules
2. [Overall System Evolution & Explicit Scope Boundaries](#2-overall-system-evolution--explicit-scope-boundaries)
   - 2.1 System Actors Status in Increment 3
   - 2.2 Explicit Out-of-Scope Specifications
   - 2.3 Architectural Seams Preserved
3. [Module 1: Logistics & Delivery Tracking Requirements (`FR-LOG`)](#3-module-1-logistics--delivery-tracking-requirements-fr-log)
4. [Module 2: Order Lifecycle Precondition Changes (`FR-ORD`)](#4-module-2-order-lifecycle-precondition-changes-fr-ord)
5. [Module 3: Cold-Chain Temperature Monitoring Requirements (`FR-CCL`)](#5-module-3-cold-chain-temperature-monitoring-requirements-fr-ccl)
6. [Module 4: Telemetry Context & Buyer Onboarding Map Requirements (`FR-TEL`, `FR-BYR`)](#6-module-4-telemetry-context--buyer-onboarding-map-requirements-fr-tel-fr-byr)
7. [Module 5: Transporter Onboarding & Verification Requirements (`FR-TRN`)](#7-module-5-transporter-onboarding--verification-requirements-fr-trn)
8. [Non-Functional Requirements Status](#8-non-functional-requirements-status)
9. [Requirements Count Reconciliation & Feature Coverage Summary](#9-requirements-count-reconciliation--feature-coverage-summary)
10. [Revision History & V&V Sign-Off](#10-revision-history--vv-sign-off)

---

## 1. Introduction & Governing Context

### 1.1 Purpose & Scope Boundary
This document is the formal **Software Requirements Specification (SRS) Addendum** for **Increment 3 (Physical Bridge: Logistics & Cold-Chain)** of the Agri-Grid Smart Agriculture & Food Security Ecosystem. Extending the certified Increment 1 SRS (`AG-SRS-INC1-001 v1.1`) and Increment 2 SRS Addendum (`AG-SRS-INC2-001 v1.3`) without restating unchanged baseline specifications, it defines all **22** new functional requirements introduced in Increment 3 (15 initial + 7 under Amendment A1 / Decision D-INC3-02).

Increment 3 connects purchased crop listings from the farm to the buyer's warehouse by activating the **Transporter** role, tracking physical delivery custody and timestamps, recording and flagging cold-chain temperatures prior to settlement, repairing the forecast modal telemetry source-label mismatch, and adding a pin-drop map picker to buyer registration.

### 1.2 Document Conventions & Requirement Prefixes
Requirements in this addendum utilize standard RFC 2119 keyword semantics:
- **SHALL**: Absolute, mandatory system requirement.
- **SHOULD**: Strongly recommended engineering standard / target; deviation requires written Scrum Master approval.
- **MAY**: Permissible architectural extension.

New requirement families defined in this addendum:
- `FR-LOG`: Logistics & Delivery Tracking (`FEAT-INC3-01`, `FEAT-INC3-02`, `FEAT-INC3-03`, `FEAT-INC3-04`)
- `FR-ORD`: Order Lifecycle Precondition Changes (`FEAT-INC3-05`)
- `FR-CCL`: Cold-Chain Temperature Monitoring & Breach Flagging (`FEAT-INC3-06`, `FEAT-INC3-07`)
- `FR-TEL`: Telemetry Context Label Repair (`FEAT-INC3-08`)
- `FR-BYR`: Buyer Registration Map Picker (`FEAT-INC3-09`)
- `FR-TRN`: Transporter Onboarding & Verification (`FEAT: Transporter Onboarding & Verification`, Amendment A1 / Decision D-INC3-02)

### 1.3 References & Source Document Hierarchy
In case of ambiguity, precedence is resolved strictly in the following order:
1. `0_Increment_3_Master_Plan.md` (`AG-PLAN-INC3-001 v1.0`, approved 2026-12-05) — Governing Execution Plan.
2. `Increment_3_Telemetry_Decision_Note.md` (ratified 2026-12-05) — Phase 0 Telemetry Fix Decision.
3. `This Document` (`AG-SRS-INC3-001 v1.0`) — Increment 3 Detailed Requirements Specification.
4. `Documentation/Increment_2_SRS_Addendum.md` (`AG-SRS-INC2-001 v1.3`) and `Architecture Blueprints/Increment_1/1_Farmer_Dashboard_SRS.md` (`AG-SRS-INC1-001 v1.1`) — Prior Baseline Specifications.

### 1.4 Baseline Confirmation & Invariant Rules
1. **Sacrosanct Automated Gate**: All **120** certified checks through the AI Forecast Explainer merge (`main` @ `a45a706`) remain protected; affected existing tests are updated only as explicitly scoped in Plan §10.3 (`TC-17` transporter leg and confirm/dispute preconditions).
2. **Escrow Auto-Release Off (Decision D-INC3-01)**: Buyer confirmation (`POST /api/orders/<id>/confirm-delivery`) remains the sole trigger for `release_escrow()`; `auto_release_at` continues to be computed and stored dormant with zero schedulers or background release triggers.
3. **Zero-Trust Identity**: All actor identities (`farmer_id`, `buyer_id`, `user_id`) continue to be extracted exclusively from verified JWT claims, never from request bodies or query parameters.
4. **Canonical Database Anchor**: `backend/database/agrigrid.db` remains the sole SQLite database; migration `005` expands the schema from 11 tables to 14 tables and migration `006` (`006_transporter_verification.sql`) extends `transporters` with identity, vehicle, and verification columns plus unique CNIC/phone indexes under the checksum and `foreign_key_check` guards.

---

## 2. Overall System Evolution & Explicit Scope Boundaries

### 2.1 System Actors Status in Increment 3

| # | Actor | Increment 2 Status | Increment 3 Status | Permitted Operational Capabilities in Increment 3 |
|---|---|---|---|---|
| 1 | **Farmer** | Active | Active (Extended) | Existing crop CRUD, pricing, yield forecast (with repaired Telemetry Context panel), plus viewing delivery status, transporter identity, timestamps, and breach flags on incoming orders. |
| 2 | **B2B Buyer** | Active | Active (Extended) | Registration with Leaflet warehouse GPS map picker, catalog & escrow checkout, viewing delivery/temperature details and breach warnings before settlement, confirming `'Delivered'` orders, and disputing `'Escrow_Funded'` or `'Delivered'` orders. |
| 3 | **Transporter** | Placeholder | **Active (Activated)** | Dedicated console (`transporter_dashboard.html`), listing open jobs, claiming jobs, confirming pickup and proof of delivery, and logging cold-chain temperature readings. |
| 4 | **Agronomist** | Placeholder | Placeholder (Inc 4) | HTTP 403 Forbidden on all business routes; placeholder experience untouched. |
| 5 | **Compliance Officer** | Placeholder | **Active (Transporter Verification Only)** | Reviewing submitted transporter profiles (`GET /api/compliance/verifications`), approving or rejecting pending transporters with recorded reasons (`POST /api/compliance/verifications/<id>/approve`, `.../reject`), and viewing compliance queue counts (`/dashboard/compliance`, `compliance_dashboard.html`). All non-verification business routes remain HTTP 403 Forbidden. |
| 6 | **Public Consumer** | Not Implemented | Not Implemented (Inc 5) | Public provenance storyboard not yet implemented. |

### 2.2 Explicit Out-of-Scope Specifications
Per Plan §2.2 and §13.2, the following capabilities SHALL NOT be implemented in Increment 3:
1. **Escrow Auto-Release Activation**: No background scheduler, timer, or automatic timeout settlement trigger (Decision D-INC3-01).
2. **QR Code or Camera Handshake**: No QR code generation, camera scanning, or scan endpoint; custody transitions are authenticated console actions (Q6).
3. **Hardware Temperature Telemetry**: No IoT sensor ingestion or device integrations; readings are manual self-reported entries by the assigned transporter.
4. **Real-Money Payment Gateways**: Escrow and wallets remain simulated internal ledger records.
5. **Dispute Adjudication Workflow**: Dispute flagging remains record-only; arbitration and unfreezing remain deferred to Increment 4.
6. **Agronomist Out of Scope & Compliance Narrowing**: Agronomist placeholders and 403 boundaries remain untouched. Per Amendment A1 (Decision D-INC3-02), the Compliance Officer is activated exclusively for transporter verification only; all other compliance capabilities remain out of scope for Increment 3.
7. **Route Optimization, Distance, or ETA Math**: Warehouse GPS coordinates are captured and displayed; no routing computation is performed.
8. **AI Feature Changes**: The AI Forecast Explainer is untouched.
9. **Telemetry Caching Changes**: Per the Phase 0 Telemetry Decision Note (ratified 2026-12-05), telemetry caching behavior (`telemetry_cache` 6-hour TTL for all sources) remains unchanged; only the forecast modal label repair (`FEAT-INC3-08`, fix (a)) is in scope.

### 2.3 Architectural Seams Preserved
- `deliveries` and `temperature_readings` establish the custody and temperature audit trail for Increment 4 compliance dispute arbitration and Increment 5 consumer provenance.
- `buyers.warehouse_gps_latitude` and `buyers.warehouse_gps_longitude` (populated via the map picker) pair with farmer listing GPS to provide route endpoints for future logistics increments.
- `escrow_holdings.auto_release_at` remains populated on delivery (`delivered_at + 72 hours`) and dormant until a future increment activates automated settlement.

---

## 3. Module 1: Logistics & Delivery Tracking Requirements (`FR-LOG`)

| Req ID | Requirement Statement | Priority | Plan Trace | Feature Trace | Test-Case Trace | Verification Method |
|---|---|:---:|---|---|---|---|
| **FR-LOG-001** | When an authenticated user with role `'transporter'` logs in, the system SHALL route the session to `transporter_dashboard.html`, and `GET /dashboard/transporter` SHALL return HTTP 200 with the active transporter summary rather than the under-construction placeholder, while non-transporter roles SHALL receive HTTP 403 and unauthenticated callers SHALL receive HTTP 401. | SHALL | Plan §2.3, §6.3, §7.1, §8 | `FEAT-INC3-01` | `backend/test_auth.py::TC-17` | Execute `GET /dashboard/transporter` with a valid transporter token and assert HTTP 200 with a real transporter summary instead of the placeholder response; verify 403 for non-transporter roles. |
| **FR-LOG-002** | The system SHALL expose an authenticated open-jobs listing endpoint (`GET /api/logistics/jobs`) accessible exclusively to users holding role `'transporter'`, returning all orders with `order_status = 'Escrow_Funded'` that have no associated `deliveries` row, ordered newest first and paginated using the standard Increment 1 list envelope. | SHALL | Plan §2.3, §6.1, §8 | `FEAT-INC3-01` | `backend/test_logistics.py::TC-LOG-01` | Query `GET /api/logistics/jobs` as transporter; assert only unassigned `'Escrow_Funded'` orders appear newest first, `'Completed'`/`'Cancelled'` orders are excluded, and non-transporters receive 403 / unauthenticated callers 401. |
| **FR-LOG-003** | The system SHALL allow an authenticated `'transporter'` to claim an unassigned `'Escrow_Funded'` order via `POST /api/logistics/orders/<id>/claim` inside an atomic `BEGIN IMMEDIATE` transaction, creating exactly one `deliveries` row with `status = 'Assigned'` while leaving `orders.order_status` unchanged as `'Escrow_Funded'`; any second claim targeting the same order SHALL fail with HTTP 409 Conflict (`"Order is already assigned."`), enforced by both transaction locking and the unique `deliveries.order_id` constraint. | SHALL | Plan §2.3, §4.2, §5.2, §6.1, §6.5 | `FEAT-INC3-02` | `backend/test_logistics.py::TC-LOG-02` | Assert first claim creates a single `'Assigned'` delivery row while order stays `'Escrow_Funded'`; verify duplicate/concurrent claim rejection (HTTP 409) and single-row database invariant via companion case `TC-LOG-03`. |
| **FR-LOG-004** | The system SHALL allow the assigned `'transporter'` to confirm pickup via `POST /api/logistics/orders/<id>/pickup` inside an atomic `BEGIN IMMEDIATE` transaction when the order status is `'Escrow_Funded'` and delivery status is `'Assigned'`, transitioning `orders.order_status` from `'Escrow_Funded'` to `'In_Transit'`, mirroring `listings.status` from `'Sold'` to `'In Transit'`, updating `deliveries.status` to `'Picked_Up'`, and recording `deliveries.picked_up_at`. | SHALL | Plan §2.3, §4.3, §6.1 | `FEAT-INC3-03` | `backend/test_logistics.py::TC-LOG-04` | Call pickup as the assigned transporter and verify `orders.order_status == 'In_Transit'`, `listings.status == 'In Transit'`, `deliveries.status == 'Picked_Up'`, and `picked_up_at` is populated. |
| **FR-LOG-005** | The system SHALL allow the assigned `'transporter'` to confirm delivery via `POST /api/logistics/orders/<id>/deliver` inside an atomic `BEGIN IMMEDIATE` transaction when the order status is `'In_Transit'` and delivery status is `'Picked_Up'`, transitioning `orders.order_status` from `'In_Transit'` to `'Delivered'`, mirroring `listings.status` from `'In Transit'` to `'Delivered'`, updating `deliveries.status` to `'Delivered'`, setting `orders.delivered_at` and `deliveries.delivered_at` to the transporter's delivery timestamp, and computing `escrow_holdings.auto_release_at` as `delivered_at + 72 hours`, which SHALL remain dormant and unacted upon per Decision D-INC3-01. | SHALL | Plan §2.3, §4.3, §6.1, §13.1 (D-INC3-01) | `FEAT-INC3-04` | `backend/test_logistics.py::TC-LOG-06` | Call deliver as the assigned transporter and verify `orders.order_status == 'Delivered'`, `listings.status == 'Delivered'`, matching `delivered_at` timestamps on order and delivery, and `auto_release_at == delivered_at + 72h` stored dormant. |
| **FR-LOG-006** | The system SHALL display delivery status, transporter identity (username), and pickup and delivery timestamps on the delivery and order detail views (`GET /api/logistics/orders/<id>`, and additively via `GET /api/orders/buyer`, `GET /api/orders/farmer`, and `GET /api/logistics/assigned`) exclusively to the assigned `'transporter'`, the party `'buyer'`, and the party `'farmer'`, returning unified HTTP 404 Not Found (`"Order not found."`) to any non-party caller. | SHALL | Plan §2.3, §6.1, §6.3, §6.5, §7.1, §7.2, §8, §13.2 (Q5) | `FEAT-INC3-01` | `backend/test_logistics.py::TC-LOG-11` | Verify assigned transporter, party buyer, and party farmer retrieve delivery detail containing status, identity, and timestamps while non-party callers receive 404, and assert zero `auto_timeout` trigger strings exist in `backend/`. |
| **FR-LOG-007** | Only the `'transporter'` assigned to an order's `deliveries` row SHALL be permitted to execute pickup or delivery transitions on that order; any non-assigned transporter SHALL be rejected with unified HTTP 404 Not Found (`"Order not found."`), any non-transporter role SHALL be rejected with HTTP 403 Forbidden, and any invalid status transition SHALL be rejected with HTTP 409 Conflict and a full-sentence error (`"Order cannot be picked up in current status."` or `"Order cannot be delivered in current status."`) with zero state change. | SHALL | Plan §2.3, §4.3, §6.1, §6.5, §8 | `FEAT-INC3-03` | `backend/test_logistics.py::TC-LOG-05` | Attempt pickup by a non-assigned transporter (assert 404) and from invalid statuses such as `'In_Transit'` or unclaimed `'Escrow_Funded'` (assert 409 with no state change); delivery guard equivalents verified by `TC-LOG-07`. |

---

## 4. Module 2: Order Lifecycle Precondition Changes (`FR-ORD`)

| Req ID | Requirement Statement | Priority | Plan Trace | Feature Trace | Test-Case Trace | Verification Method |
|---|---|:---:|---|---|---|---|
| **FR-ORD-010** | The buyer delivery confirmation endpoint (`POST /api/orders/<id>/confirm-delivery`) SHALL require `orders.order_status = 'Delivered'` (superseding the Increment 2 `'Escrow_Funded'` precondition), SHALL reject orders in any other status (including `'Escrow_Funded'` and `'In_Transit'`) with HTTP 409 Conflict (`"Order cannot be confirmed in current status."`), SHALL NOT overwrite the transporter-recorded `orders.delivered_at` timestamp, and SHALL execute escrow settlement exclusively via `release_escrow(order_id, 'buyer_confirmation')`. | SHALL | Plan §2.3, §4.3, §6.3, §6.5, §13.1 (D-INC3-01) | `FEAT-INC3-05` | `backend/test_logistics.py::TC-LOG-08` | Confirm a `'Delivered'` order and verify escrow release, farmer wallet credit, `'TRIGGER:buyer_confirmation;...'` reference, and byte-identical preservation of `delivered_at`; rejection from `'Escrow_Funded'` verified via `TC-LOG-09`. |
| **FR-ORD-011** | Order cancellation (`POST /api/orders/<id>/cancel`) SHALL remain permitted exclusively when `orders.order_status = 'Escrow_Funded'`; any cancellation request targeting an order in `'In_Transit'` or `'Delivered'` status SHALL be rejected with HTTP 409 Conflict without mutating order status, listing status, or wallet balances. | SHALL | Plan §2.3, §4.3, §6.3 | `FEAT-INC3-05` | `backend/test_logistics.py::TC-LOG-10` | Attempt to cancel an `'In_Transit'` order and assert HTTP 409 rejection with intact order and escrow state, while existing `'Escrow_Funded'` cancellation flows continue to succeed. |
| **FR-ORD-012** | Order dispute flagging (`POST /api/orders/<id>/dispute`) by the party `'buyer'` or `'farmer'` SHALL be permitted when `orders.order_status` is either `'Escrow_Funded'` or `'Delivered'` (prior to buyer confirmation), updating `orders.order_status` to `'Disputed'` and freezing `escrow_holdings.escrow_status` as `'DISPUTED'` while preserving the record-only dispute boundary. | SHALL | Plan §2.2, §2.3, §4.3, §6.3, §8 | `FEAT-INC3-05` | `backend/test_logistics.py::TC-LOG-10` | Flag a dispute on a `'Delivered'` order as party buyer/farmer and assert HTTP 200, `order_status == 'Disputed'`, and frozen `'DISPUTED'` escrow holding. |

---

## 5. Module 3: Cold-Chain Temperature Monitoring Requirements (`FR-CCL`)

| Req ID | Requirement Statement | Priority | Plan Trace | Feature Trace | Test-Case Trace | Verification Method |
|---|---|:---:|---|---|---|---|
| **FR-CCL-001** | The system SHALL allow the assigned `'transporter'` to log append-only temperature readings in degrees Celsius via `POST /api/logistics/orders/<id>/temperature` at `'pickup'`, optional `'mid_route'`, and `'delivery'` checkpoints; submitted `temperature_c` values SHALL validate as numbers between `-25.0` and `30.0` °C inclusive (else HTTP 400 `"Temperature must be between -25 and 30 degrees Celsius."`) and `checkpoint` SHALL validate against `{'pickup', 'mid_route', 'delivery'}` (else HTTP 400 `"Checkpoint must be pickup, mid_route, or delivery."`), while non-assigned callers and orders without a delivery SHALL be rejected with unified HTTP 404 Not Found. A `delivery`-checkpoint reading SHALL only be accepted once the order is `Delivered`. | SHALL | Plan §2.3, §5.2, §6.2, §6.5, §13.2 (Q4) | `FEAT-INC3-06` | `backend/test_coldchain.py::TC-CCL-01, TC-CCL-07` | Log a valid `'pickup'` reading and assert HTTP 201 persistence with checkpoint and timestamp; range/type/checkpoint rejections verified by `TC-CCL-02`, non-assigned/no-delivery 404s by `TC-CCL-03`, and `delivery`-checkpoint `Delivered`-order enforcement by `TC-CCL-07`. |
| **FR-CCL-002** | Any logged temperature reading strictly above the order's `max_temperature_celsius` threshold SHALL flag the delivery as breached (`breach = true`, derived on read from `temperature_readings` without blocking buyer settlement per Q2); the breach flag SHALL be prominently visible to the `'buyer'` on the order confirmation view before settlement, as well as on farmer and transporter views. | SHALL | Plan §2.3, §4.2, §6.2, §7.2, §13.2 (Q2) | `FEAT-INC3-07` | `backend/test_coldchain.py::TC-CCL-04` | Log a reading exceeding `max_temperature_celsius` and assert `breach == true` on both the reading response and delivery summary (and `breach == false` at or below threshold in `TC-CCL-05`), plus UI breach badge verification. |
| **FR-CCL-003** | The order and delivery detail endpoints (`GET /api/logistics/orders/<id>` and `GET /api/logistics/orders/<id>/temperature`) and corresponding UI detail views SHALL display a cold-chain temperature summary containing reading count (`reading_count`), minimum (`min_c`), maximum (`max_c`), last reading (`last_c` and `last_recorded_at`), and `breach` flag to the assigned `'transporter'`, party `'buyer'`, and party `'farmer'`. | SHALL | Plan §2.3, §6.2, §6.3, §7.1, §7.2 | `FEAT-INC3-07` | `backend/test_coldchain.py::TC-CCL-06` | Log three readings on a delivery and assert accurate `reading_count`, `min_c`, `max_c`, `last_c`, `last_recorded_at`, and `breach` aggregation in the temperature summary response. |

---

## 6. Module 4: Telemetry Context & Buyer Onboarding Map Requirements (`FR-TEL`, `FR-BYR`)

| Req ID | Requirement Statement | Priority | Plan Trace | Feature Trace | Test-Case Trace | Verification Method |
|---|---|:---:|---|---|---|---|
| **FR-TEL-006** | The yield prediction endpoint (`POST /api/yield/predict`) SHALL return additive environmental context fields (`weather_source`, `soil_source`, `temperature_c`, `relative_humidity_pct`, `topsoil_moisture_vol_pct`, `soil_ph`) representing the exact telemetry payload and provenance used during calculation without altering the yield formula or confidence score, and the farmer forecast modal Telemetry Context panel SHALL render those values and source labels directly from the `POST /api/yield/predict` response without issuing a second telemetry fetch. | SHALL | Plan §2.3, §4.4, §6.3, §7.3; Telemetry Decision Note | `FEAT-INC3-08` | `backend/test_yield_telemetry.py::TC-TEL-05` | Assert `POST /api/yield/predict` returns `weather_source`, `soil_source`, and all four telemetry fields matching the calculation inputs while `TC-YLD-01` yield and confidence benchmarks remain unchanged. |
| **FR-BYR-007** | The buyer registration form (`frontend/index.html` and `frontend/js/auth.js`) SHALL provide an interactive Leaflet pin-drop map that prefills `warehouse_gps_latitude` and `warehouse_gps_longitude` when a location is selected, while keeping manual typed numeric entry available and preserving existing coordinate validation (`-90.0` to `90.0` latitude and `-180.0` to `180.0` longitude) and registration payload behavior. | SHALL | Plan §2.3, §4.5, §6.4, §7.4 | `FEAT-INC3-09` | `backend/test_frontend_contract.py::TC-F4` | Verify map picker DOM IDs and stylesheet classes pass `TC-F3`/`TC-F4` contract checks and verify end-to-end registration persists map-picked or manually typed coordinates. |

---

## 7. Module 5: Transporter Onboarding & Verification Requirements (`FR-TRN`)

| Req ID | Requirement Statement | Priority | Plan Trace | Feature Trace | Test-Case Trace | Verification Method |
|---|---|:---:|---|---|---|---|
| **FR-TRN-001** | The system SHALL offer Transporter as a registration role, requiring full name, phone, CNIC, vehicle type, and plate number, all-or-nothing. | SHALL | Plan Amendment A1 §§1, 5, 9, 10 (`D-INC3-02`) | `FEAT: Transporter Onboarding & Verification` | `backend/test_transporter_verification.py::TC-TRN-01, TC-TRN-02` | Register with all 5 required fields and assert HTTP 201 (`TC-TRN-01`), and assert missing or empty transporter fields return HTTP 400 with the pinned required-fields string (`TC-TRN-02`). |
| **FR-TRN-002** | The system SHALL validate transporter field formats and SHALL reject a registration whose CNIC or phone is already registered. | SHALL | Plan Amendment A1 §§4, 5, 10 (`D-INC3-02`) | `FEAT: Transporter Onboarding & Verification` | `backend/test_transporter_verification.py::TC-TRN-02, TC-TRN-03` | Submit malformed CNIC, phone, or unknown `vehicle_type` and assert HTTP 400 `"Invalid transporter details."` (`TC-TRN-02`), and submit duplicate normalized CNIC (dashed vs. undashed) or phone and assert HTTP 409 (`TC-TRN-03`). |
| **FR-TRN-003** | A newly registered transporter SHALL hold `pending` verification status with the submitted profile stored, until a verification decision is recorded. | SHALL | Plan Amendment A1 §§4, 5, 10 (`D-INC3-02`) | `FEAT: Transporter Onboarding & Verification` | `backend/test_transporter_verification.py::TC-TRN-01, TC-TRN-04` | Assert `POST /api/auth/register` persists `verification_status = 'pending'` and submitted profile columns in `transporters`, and login succeeds (`TC-TRN-01`, `TC-TRN-04`). |
| **FR-TRN-004** | A compliance officer SHALL be able to list transporter profiles, filterable by verification status. | SHALL | Plan Amendment A1 §§6, 9, 10 (`D-INC3-02`) | `FEAT: Transporter Onboarding & Verification` | `backend/test_transporter_verification.py::TC-TRN-05, TC-TRN-09` | Assert `GET /api/compliance/verifications` (and `?status=pending\|verified\|rejected`) returns 200 with ordered profiles for `compliance_officer`, 403 for other roles, and 401 anonymously (`TC-TRN-05`); verify `GET /dashboard/compliance` counts (`TC-TRN-09`). |
| **FR-TRN-005** | A compliance officer SHALL be able to approve a pending transporter, or reject one with a recorded reason; each decision SHALL record the method, the decider, and the time. | SHALL | Plan Amendment A1 §§3, 6, 9, 10 (`D-INC3-02`) | `FEAT: Transporter Onboarding & Verification` | `backend/test_transporter_verification.py::TC-TRN-06, TC-TRN-07` | Approve a pending transporter and assert `verified`, `verification_method = 'officer_review'`, `verified_by`, and `verified_at` (`TC-TRN-06`); test empty-reason 400, valid rejection persisting `rejected` and `rejection_reason`, and non-pending 409 guards (`TC-TRN-07`). |
| **FR-TRN-006** | Only a verified transporter SHALL be able to claim a delivery job; a pending or rejected transporter SHALL receive a clear refusal stating their status. | SHALL | Plan Amendment A1 §§3, 7, 8, 10 (`D-INC3-02`) | `FEAT: Transporter Onboarding & Verification` | `backend/test_transporter_verification.py::TC-TRN-04, TC-TRN-06, TC-TRN-07, TC-TRN-08` | Assert `pending` claim returns HTTP 403 `"Your transporter account is pending verification."` (`TC-TRN-04`), `rejected` claim returns HTTP 403 `"Your transporter verification was rejected."` (`TC-TRN-07`), and `verified` (approved or seeded `ali_transporter`) claim succeeds (`TC-TRN-06`, `TC-TRN-08`). |
| **FR-TRN-007** | The transporter console SHALL display the transporter's verification status, including the rejection reason when rejected. | SHALL | Plan Amendment A1 §§6, 7, 9, 10 (`D-INC3-02`) | `FEAT: Transporter Onboarding & Verification` | `backend/test_transporter_verification.py::TC-TRN-09` | Assert `GET /dashboard/transporter` returns `verification_status` and `rejection_reason` (`TC-TRN-09`) and verify `transporter_dashboard.html` / `transporter.js` renders the status banner from those keys. |

---

## 8. Non-Functional Requirements Status

Per Plan §2.3 and §10.1, **zero new Non-Functional Requirements (NFRs)** are introduced in Increment 3 (including Amendment A1). All **23** existing NFRs established in Increment 1 and Increment 2 remain active and binding without modification:
- **Zero-Trust & Anti-Enumeration (`NFR-SEC-001`, `NFR-SEC-002`)**: Transporter and compliance officer identities derive solely from verified JWT claims; cross-tenant and non-assigned delivery or temperature accesses return unified HTTP 404 Not Found.
- **ACID Transaction Integrity (`NFR-SEC-003`)**: Transporter onboarding inserts, verification decisions, delivery claims, pickups, deliveries, and temperature/order state transitions execute inside `BEGIN IMMEDIATE` transactions.
- **Migration & Regression Integrity (`NFR-REL-002`, `NFR-REL-003`)**: Migrations `005` and `006` execute under SHA-256 checksum and `foreign_key_check` guards, and the full V-Model gate executes exclusively via `python backend/run_gate.py` against an isolated database copy.
- **UI & Currency Standards (`NFR-USE-001`, `NFR-USE-002`, `NFR-USE-003`)**: All new interfaces (`transporter_dashboard.html`, `compliance_dashboard.html`, extended order views, registration forms, map picker) adhere to Terra × Terracotta design tokens, `Rs.` / `PKR` formatting, and synchronous anti-FOUC authentication guards.

---

## 9. Requirements Count Reconciliation & Feature Coverage Summary

| Increment / Category | Functional Requirements (FR) | Non-Functional Requirements (NFR) | Cumulative Total |
|---|---:|---:|---:|
| **Certified Baseline (Increments 1 & 2)** | 131 | 23 | 154 |
| **Increment 3 Phase 0 Delta (`FR-LOG`: 7, `FR-ORD`: 3, `FR-CCL`: 3, `FR-TEL`: 1, `FR-BYR`: 1)** | +15 | +0 | +15 |
| **Amendment A1 Delta (`FR-TRN`: 7)** | +7 | +0 | +7 |
| **Reconciled Project Total (After Increment 3 + Amendment A1)** | **153** | **23** | **176** |

- **Official Reconciled Count**: **176 total (153 functional + 23 non-functional)**.
- **Feature Coverage**: All nine §2.1 initial features (`FEAT-INC3-01` through `FEAT-INC3-09`) plus `FEAT: Transporter Onboarding & Verification` (`Amendment A1 / D-INC3-02`) are traced directly by one or more of the **22** functional requirements above (`15 + 7`), with zero unmapped features and zero unmapped requirements.

---

## 10. Revision History & V&V Sign-Off

### 10.1 Revision History

| Version | Date | Author | Description of Changes |
|---|---|---|---|
| **v1.0** | 2026-12-05 | Manahil Sohail (Lead Requirements Engineer) | Initial formal release of Increment 3 SRS Addendum (`AG-SRS-INC3-001`) specifying the 15 initial committed functional requirements (`FR-LOG` × 7, `FR-ORD` × 3, `FR-CCL` × 3, `FR-TEL` × 1, `FR-BYR` × 1), full feature and test-case traceability, and Phase 0 total of 169 requirements (146 functional + 23 non-functional). |
| **v1.1** | 2026-12-05 | Manahil Sohail (Lead Requirements Engineer) | Applied **Amendment A1 (Decision D-INC3-02)**: added Section 7 (`FR-TRN` × 7, `FR-TRN-001`–`007`) traced to `FEAT: Transporter Onboarding & Verification` and `TC-TRN-01`–`09`; updated §2.1/§2.2 for Compliance Officer transporter-verification activation; reconciled total to **176 requirements (153 functional + 23 non-functional)**; fixed pre-existing `FR-CCL-001` omission by adding `TC-CCL-07` to its test-case trace. |

### 10.2 Verification & Validation Sign-Off

| Role | Name | Status | Signature / Date |
|---|---|---|---|
| **Requirements Engineer** | Manahil Sohail | COMPLETE — SUBMITTED FOR REVIEW | M. Sohail (2026-12-05) |
| **Scrum Master & Core Backend Engineer** | Ameer Muawiyah | PENDING REVIEW & APPROVAL | __________________________________ |

*End of Increment 3 SRS Addendum — Document ID: AG-SRS-INC3-001 v1.1*
