# Software Requirements Specification (SRS) Addendum
## Increment 5: Platform Admin & Delivered-Quantity Settlement

| Field | Value |
|---|---|
| **Project Name** | Agri-Grid: Smart Agriculture & Food Security Ecosystem |
| **Document ID** | `AG-SRS-INC5-001` |
| **Version** | 1.0 (Increment 5 SRS Addendum — Phase 0 Deliverable) |
| **Prepared By** | Manahil Sohail (Requirements Engineer — RE Track Lead) |
| **Reviewed By** | Ameer Muawiyah (Scrum Master + Core Backend Engineer) |
| **Date** | 2026-12-07 |
| **Governing Document** | Increment 5 Master Plan (`AG-PLAN-INC5-001 v1.0`, approved 2026-12-07) |
| **Baseline Reference** | Increment 1 SRS (`AG-SRS-INC1-001 v1.1`), Increment 2–4 SRS Addenda (`AG-SRS-INC2-001 v1.3`, `AG-SRS-INC3-001 v1.1`, `AG-SRS-INC4-001 v1.0`), Platform Admin Reframing Decision Note (`2026-12-06`), Delivered-Quantity Settlement Decision Note (`2026-12-07`) |
| **Location** | `./Documentation/Increment_5_SRS_Addendum.md` |

---

## Table of Contents

1. [Introduction & Governing Context](#1-introduction--governing-context)
   - 1.1 Purpose & Scope Boundary
   - 1.2 Document Conventions & Requirement Prefixes
   - 1.3 References & Source Document Hierarchy
   - 1.4 Settled Governing Decisions & Policy Constants
   - 1.5 Baseline Confirmation & Invariant Rules
2. [Overall System Evolution & Explicit Scope Boundaries](#2-overall-system-evolution--explicit-scope-boundaries)
   - 2.1 System Actors Status in Increment 5
   - 2.2 Explicit Out-of-Scope Specifications
   - 2.3 Architectural Seams Preserved
3. [Module 1: Platform Admin Operations Requirements (`FR-ADM`)](#3-module-1-platform-admin-operations-requirements-fr-adm)
4. [Module 2: Delivered-Quantity Settlement Requirements (`FR-QTY`)](#4-module-2-delivered-quantity-settlement-requirements-fr-qty)
5. [Non-Functional Requirements Status](#5-non-functional-requirements-status)
6. [Requirements Count Reconciliation & Feature Coverage Summary](#6-requirements-count-reconciliation--feature-coverage-summary)
7. [Revision History & V&V Sign-Off](#7-revision-history--vv-sign-off)

---

## 1. Introduction & Governing Context

### 1.1 Purpose & Scope Boundary
This document is the formal **Software Requirements Specification (SRS) Addendum** for **Increment 5 (Platform Admin & Delivered-Quantity Settlement)** of the Agri-Grid Smart Agriculture & Food Security Ecosystem. Extending the certified Increment 1 SRS (`AG-SRS-INC1-001 v1.1`) and Increment 2–4 SRS Addenda (`AG-SRS-INC2-001 v1.3`, `AG-SRS-INC3-001 v1.1`, `AG-SRS-INC4-001 v1.0`) without restating unchanged baseline specifications, it defines all **17** new functional requirements introduced in Increment 5 across two sequential parts:

- **Part A — Platform Admin Portal (`FR-ADM-001`–`FR-ADM-010`)**: Expands `compliance_officer` (portrayed as Platform Admin per the 2026-12-06 reframing decision) from a single transporter-verification desk into the full platform operations console: dispute adjudication (`release` / `refund` triggering existing escrow and fee primitives under `officer_adjudication`), account suspension/reinstatement for cause, personal `compliance_officer` account provisioning, and read-only audit views, with every decision persisted in an append-only `officer_decisions` ledger.
- **Part B — Delivered-Quantity Settlement (`FR-QTY-001`–`FR-QTY-007`)**: Builds on Part A's adjudication path to close the gap between listed quantity and physically delivered quantity via dual attestation: optional transporter-recorded loaded quantity + evidence reference at pickup, optional buyer-entered received quantity at confirmation, **±3%** tolerance check (`0.03`), atomic pro-rata release + shortfall refund inside tolerance (with full fee payout), automatic dispute + dual holding freeze outside tolerance, and officer `settle_at_quantity` adjudication.

### 1.2 Document Conventions & Requirement Prefixes
Requirements in this addendum utilize standard RFC 2119 keyword semantics:
- **SHALL**: Absolute, mandatory system requirement.
- **SHOULD**: Strongly recommended engineering standard / target; deviation requires written Scrum Master approval.
- **MAY**: Permissible architectural extension.

New requirement families defined in this addendum:
- `FR-ADM`: Platform Admin Operations, Adjudication, User Lifecycle & Read-Only Audit (`FEAT-ADM-01` through `FEAT-ADM-06`)
- `FR-QTY`: Delivered-Quantity Attestation & Pro-Rata Settlement (`FEAT-QTY-01` through `FEAT-QTY-06`)

### 1.3 References & Source Document Hierarchy
In case of ambiguity, precedence is resolved strictly in the following order:
1. `Architecture Blueprints/Increment_5/0_Increment_5_Master_Plan.md` (`AG-PLAN-INC5-001 v1.0`, approved 2026-12-07) — Governing Execution Plan.
2. `Architecture Blueprints/Increment_5/4_Increment_5_Platform_Admin_Decision_Note.md` (ratified 2026-12-06) & `Architecture Blueprints/Increment_5/5_Increment_5_Settlement_Decision_Note.md` (ratified 2026-12-07) — Settled Design Decisions.
3. `This Document` (`AG-SRS-INC5-001 v1.0`) — Increment 5 Detailed Requirements Specification.
4. `Documentation/Increment_4_SRS_Addendum.md` (`AG-SRS-INC4-001 v1.0`), `Documentation/Increment_3_SRS_Addendum.md` (`AG-SRS-INC3-001 v1.1`), `Documentation/Increment_2_SRS_Addendum.md` (`AG-SRS-INC2-001 v1.3`), and `Architecture Blueprints/Increment_1/1_Farmer_Dashboard_SRS.md` (`AG-SRS-INC1-001 v1.1`) — Prior Baseline Specifications.

### 1.4 Settled Governing Decisions & Policy Constants
The requirements in Sections 3 and 4 rest on the settled decisions in `Plan §2` (**D1–D6**) and the owner rulings in `Plan §11` (**Q1–Q5**, recorded 2026-12-07):

1. **Operations Admin, Not Superuser (D1 & Reframing Note)**: The role key `compliance_officer` stays unchanged in schema, JWT claims, routes, and existing tests, while the UI and documentation portray it as **Platform Admin**. The admin has no direct money button (adjudication triggers existing service-layer release/refund primitives), no record editing, and every decision writes a permanent append-only `officer_decisions` record naming the personal deciding officer.
2. **Multi-Page Console Structure (D2)**: One HTML page per job (`compliance_dashboard.html` Verification, `compliance_disputes.html` Disputes, `compliance_users.html` Users, `compliance_audit.html` Audit), shared navigation pills, humanised UI labels (no raw enum strings), and one script per page.
3. **Delivered-Quantity Dual Attestation & ±3% Tolerance Constant (D3 & Settlement Note)**:
   - **Tolerance Band Constant**: `QUANTITY_TOLERANCE_PCT = 0.03` (**±3%**, where `deviation = |received_quantity_kg - loaded_quantity_kg| / loaded_quantity_kg`, with `loaded_quantity_kg` defaulting to the listed quantity when unrecorded at pickup).
   - **Within Tolerance (`deviation <= 0.03`)**: `settled_quantity_kg = min(received_quantity_kg, listed_quantity_kg)`. Crop escrow settles pro-rata via `settle_escrow_partial` (releasing `settled × price` to the farmer and refunding the remainder of `held_amount_pkr` to the buyer atomically), delivery fee releases whole (`release_delivery_fee`), and order transitions to `Completed`.
   - **Outside Tolerance (`deviation > 0.03`)**: Zero funds move; `received_quantity_kg` is recorded; both crop and fee holdings freeze (`DISPUTED`); and the order transitions automatically to `Disputed` with HTTP 200 and pinned message `"Received quantity differs from the loaded quantity by more than the allowed tolerance. The order has been placed in dispute for platform review."`.
4. **Compatibility Seam (D4)**: All new quantity fields (`loaded_quantity_kg`, `loaded_evidence_ref`, `received_quantity_kg`) are **optional at the API level**. Pickup without loaded quantity leaves `loaded_quantity_kg = NULL` (defaulting to listed quantity); confirmation without received quantity executes the exact pre-Increment-5 flow. Zero existing test files are modified.
5. **Service Isolation & Money References (D5, D6)**: New Part A business logic lives in `backend/services/admin_service.py` (blueprint `backend/admin.py`, prefix `/api/admin`); `escrow_service.release_escrow` and `refund_escrow` are called unmodified, with one new atomic primitive `settle_escrow_partial` added for pro-rata splits; `payments_service` fee primitives gain an optional `trigger` parameter defaulting to current values so `officer_adjudication` propagates across both crop and fee references (`TRIGGER:<trigger>;REF:TX-<order_id>-SETTLE`, `…-REFUND`, `…-FEE`, `…-FEE-REFUND`).
6. **Agronomist Deferral (Plan §1)**: The **Agronomist** role is explicitly deferred to post-presentation **Increment 6** by owner decision (2026-12-07); the Increment 3 registration block remains untouched as a designed seam.
7. **Owner Rulings on Part A & Part B Scope (Plan §11, Q1–Q5)**:
   - **Q1 (Loaded-Quantity Evidence)**: Recorded text evidence reference (`loaded_evidence_ref`, e.g., weighbridge slip number or note) paired with optional `loaded_quantity_kg` — zero binary upload infrastructure is built in Increment 5.
   - **Q2 (Suspending Officers & Self)**: Suspending another `compliance_officer` (`400` `"Platform operator accounts cannot be suspended through the console."`) and self-suspension (`400` `"You cannot suspend your own account."`) are blocked.
   - **Q3 (Suspended Account In-Flight Orders)**: Suspension sets `is_active = 0`, immediately blocking login and preventing new claims/actions while leaving in-flight orders untouched so active road deliveries complete normally and disputes are adjudicated case-by-case.
   - **Q4 (Audit Surface Scope)**: Read-only list views for orders, holdings (escrow + fee), and decisions with status filters (users are managed/inspected on the Users page); no file exports in Increment 5.
   - **Q5 (Provisioning Scope)**: `POST /api/admin/users` provisions `compliance_officer` accounts only; agronomist provisioning moves to Increment 6.

### 1.5 Baseline Confirmation & Invariant Rules
1. **Sacrosanct Automated Gate**: All **158** certified checks through Increment 4 (`13` suites via `python backend/run_gate.py`) remain 100% green at every phase boundary, executed on an isolated DB copy only. Zero existing test files are modified (`D4`).
2. **Database Schema Integrity**: Migration `008` (Part A: `officer_decisions` table + `users.suspended_reason`, `suspended_by`, `suspended_at`) and migration `009` (Part B: `deliveries.loaded_quantity_kg`, `deliveries.loaded_evidence_ref`, `orders.received_quantity_kg`, `orders.settled_quantity_kg`) execute via `backend/database/migrate.py` under SHA-256 checksum and `PRAGMA foreign_key_check` guards, expanding `agrigrid.db` from **16** tables (schema v7) to **17** tables (schema v9).
3. **Zero-Trust Identity**: `officer_user_id` and role checks derive exclusively from verified JWT claims (`@token_required`, `compliance_officer` only); existing `is_active` login enforcement blocks suspended users immediately.

---

## 2. Overall System Evolution & Explicit Scope Boundaries

### 2.1 System Actors Status in Increment 5

| # | Actor | Increment 4 Status | Increment 5 Status | Permitted Operational Capabilities in Increment 5 |
|---|---|---|---|---|
| 1 | **Platform Admin (`compliance_officer`)** | Active (Verification Only) | **Active (Full Operations Console)** | Transporter verification (unchanged), listing & adjudicating `Disputed` orders (`release`, `refund`, and Part B `settle_at_quantity`), suspending/reinstating non-officer accounts with recorded reasons, provisioning named `compliance_officer` accounts, and inspecting read-only audit views (orders, holdings, decisions). |
| 2 | **B2B Buyer** | Active (Extended) | **Active (Extended)** | Existing checkout, fee raise, cancel, dispute, plus optional `received_quantity_kg` attestation at `confirm-delivery` (triggering within-tolerance pro-rata settlement or >3% auto-dispute). |
| 3 | **Transporter** | Active (Extended) | **Active (Extended)** | Existing verified claim, pickup, delivery, cold-chain, wallet, plus optional `loaded_quantity_kg` and `loaded_evidence_ref` recording at pickup. |
| 4 | **Farmer** | Active (Extended) | Active (Extended) | Existing crop, telemetry, forecast, and order tracking, viewing `received_quantity_kg` / `settled_quantity_kg` on order rows and receiving pro-rata settled amounts (`settled × price`) on tolerance/adjudicated settlements. |
| 5 | **Agronomist** | Placeholder (Inc 5 target) | **Placeholder (Deferred to Inc 6)** | Deferred to Increment 6 by owner decision (2026-12-07); self-registration as agronomist remains rejected with HTTP 400 and the pinned message `"This role is provisioned by the platform operator and cannot be self-registered."`, and no agronomist surface exists until Increment 6. |
| 6 | **Public Consumer** | Not Implemented | Not Implemented | Public provenance storyboard deferred. |

### 2.2 Explicit Out-of-Scope Specifications
Per `Plan §1`, `§3`, and `§11`, the following capabilities SHALL NOT be implemented in Increment 5:
1. **Agronomist Role Activation & Provisioning**: Deferred to Increment 6.
2. **Binary Photo / File Upload Infrastructure**: Loaded-quantity evidence uses `loaded_evidence_ref` text references (`Q1`), not binary uploads.
3. **Self-Service Password Recovery & OTP Verification**: Deferred / parked as already structured.
4. **Admin Direct Money Transfers or Record Mutation**: No manual balance adjustment and no `UPDATE`/`DELETE` paths on `officer_decisions` or `/api/admin/audit/*`.
5. **Audit Data Exports**: Audit UI/API provides filtered read-only JSON/table views only (`Q4`).
6. **Non-Officer Provisioning or Officer/Self Suspension**: Blocked explicitly (`Q2`, `Q5`).

### 2.3 Architectural Seams Preserved
- **Existing `compliance.py` & Verification Seam**: Existing transporter verification routes and `test_transporter_verification.py` remain untouched behind `compliance_dashboard.html`.
- **Single Release/Settlement Primitives Seam (`D5`, `D6`)**: `escrow_service.release_escrow` / `refund_escrow` remain untouched alongside the additive `settle_escrow_partial`, while optional `trigger` defaults preserve `Increment 4` byte-for-byte.
- **Agronomist Registration Exclusion & Increment 6 Seam**: Untouched placeholder boundaries keep Increment 6 onboarding clean.

---

## 3. Module 1: Platform Admin Operations Requirements (`FR-ADM`)

| Req ID | Requirement Statement | Priority | Plan Trace | Feature Trace | Test-Case Trace | Verification Method |
|---|---|:---:|---|---|---|---|
| **FR-ADM-001** | Every platform-admin decision SHALL be recorded in an append-only `officer_decisions` record naming the deciding officer (`officer_user_id`), decision type (`adjudication` \| `suspension` \| `reinstatement` \| `provisioning`), subject (`subject_type`, `subject_id`), outcome, reason (required non-empty text), optional `settled_quantity_kg`, and UTC ISO timestamp (`created_at`); no update or delete path SHALL exist. | SHALL | Plan §2 (D1), §3, §4, §9 | `FEAT-ADM-01` | `backend/test_admin_portal.py::TC-ADM-06, TC-ADM-12` | Verify missing/empty reason returns HTTP 400 `"A reason is required for every platform decision."` (`TC-ADM-06`) and every adjudication, suspension, reinstatement, and provisioning writes an immutable row in `officer_decisions` naming the acting officer (`TC-ADM-12`). |
| **FR-ADM-002** | The officer SHALL be able to list all orders in `Disputed` status via `GET /api/admin/disputes` (with optional `?order_id=` narrowing, rejecting unknown query parameters with HTTP 400 `"Invalid filter parameters."`) including their parties, amounts, and escrow/fee holding statuses. | SHALL | Plan §4, §9 | `FEAT-ADM-02` | `backend/test_admin_portal.py::TC-ADM-02` | Query `GET /api/admin/disputes` as `compliance_officer` and assert all `Disputed` orders appear with buyer/farmer details, amounts, and escrow/fee statuses, non-disputed orders are excluded, `?order_id=` narrows cleanly, and unknown params return 400 (`TC-ADM-02`). |
| **FR-ADM-003** | An adjudication ruling of `release` via `POST /api/admin/disputes/<order_id>/adjudicate` SHALL settle a `Disputed` order through the existing `release_escrow` and fee release primitives under the `officer_adjudication` trigger (`TRIGGER:officer_adjudication;REF:TX-<order_id>-SETTLE` and `…-FEE`), transition the order to `Completed`, and write the decision record in the same transaction. | SHALL | Plan §2 (D1, D5, D6), §4, §9 | `FEAT-ADM-02` | `backend/test_admin_portal.py::TC-ADM-03, TC-ADM-12` | Adjudicate a `Disputed` order with `outcome="release"` and non-empty `reason`; assert farmer wallet credited, transporter wallet credited (when fee holding exists), refs carry `officer_adjudication`, order becomes `Completed`, and `officer_decisions` row commits atomically (`TC-ADM-03`, `TC-ADM-12`). |
| **FR-ADM-004** | An adjudication ruling of `refund` via `POST /api/admin/disputes/<order_id>/adjudicate` SHALL return both holdings to the buyer through the existing `refund_escrow` and fee refund primitives under the `officer_adjudication` trigger (`TRIGGER:officer_adjudication;REF:TX-<order_id>-REFUND` and `…-FEE-REFUND`), transition the order to `Cancelled`, and write the decision record in the same transaction. | SHALL | Plan §2 (D1, D5, D6), §4, §9 | `FEAT-ADM-02` | `backend/test_admin_portal.py::TC-ADM-04, TC-ADM-12` | Adjudicate a `Disputed` order with `outcome="refund"` and non-empty `reason`; assert buyer wallet receives both crop and fee refunds, refs carry `officer_adjudication`, order becomes `Cancelled` (listing restored if applicable), and `officer_decisions` row commits atomically (`TC-ADM-04`, `TC-ADM-12`). |
| **FR-ADM-005** | Adjudication via `POST /api/admin/disputes/<order_id>/adjudicate` SHALL be rejected for missing orders (HTTP 404), non-`Disputed` orders (HTTP 400 `"Only disputed orders can be adjudicated."`), invalid outcomes (HTTP 400 `"Invalid adjudication outcome."`), or a missing reason (HTTP 400 `"A reason is required for every platform decision."`), using the plan's pinned error strings with zero state change. | SHALL | Plan §4, §9 | `FEAT-ADM-02` | `backend/test_admin_portal.py::TC-ADM-05, TC-ADM-06` | Attempt adjudication on non-`Disputed` orders and invalid outcomes (`TC-ADM-05`) and missing/whitespace reasons (`TC-ADM-06`); verify exact HTTP 400 pinned error strings and intact holdings/wallets/orders. |
| **FR-ADM-006** | The officer SHALL be able to list accounts (`GET /api/admin/users`) and suspend any non-officer account (`POST /api/admin/users/<user_id>/suspend`) for a recorded cause (`reason` required); a suspended account (`is_active = 0`) SHALL be unable to log in; suspending one's own account (`400` `"You cannot suspend your own account."`) or another `compliance_officer` account (`400` `"Platform operator accounts cannot be suspended through the console."`) SHALL be rejected with the pinned strings; suspension SHALL NOT alter the account's in-flight orders. | SHALL | Plan §3, §4, §9, §11 (Q2, Q3) | `FEAT-ADM-03` | `backend/test_admin_portal.py::TC-ADM-07, TC-ADM-12` | Suspend a non-officer user and verify `is_active == 0`, login rejection, intact in-flight orders, decision record written (`TC-ADM-12`), and 400 pinned rejections on self-suspension and target `compliance_officer` (`TC-ADM-07`). |
| **FR-ADM-007** | The officer SHALL be able to reinstate a suspended account via `POST /api/admin/users/<user_id>/reinstate`, restoring `is_active = 1` and login capability, clearing active suspension fields, and recording the reinstatement in `officer_decisions`. | SHALL | Plan §3, §4, §9 | `FEAT-ADM-03` | `backend/test_admin_portal.py::TC-ADM-08, TC-ADM-12` | Reinstate a previously suspended account and assert `is_active == 1`, cleared suspension markers, subsequent login succeeds (`TC-ADM-08`), and reinstatement decision record persisted (`TC-ADM-12`). |
| **FR-ADM-008** | The officer SHALL be able to provision new `compliance_officer` accounts via `POST /api/admin/users`, validated by the same rules as public registration (username, password, email, duplicate checks), with the provisioning recorded in `officer_decisions`; no other role SHALL be provisionable. | SHALL | Plan §4, §9, §11 (Q5) | `FEAT-ADM-04` | `backend/test_admin_portal.py::TC-ADM-09, TC-ADM-12` | Provision a new named `compliance_officer` account, verify created user logs in successfully and writes a provisioning `officer_decisions` record (`TC-ADM-12`), and assert non-`compliance_officer` role requests and invalid registration inputs fail (`TC-ADM-09`). |
| **FR-ADM-009** | The officer SHALL have read-only audit views of orders (`GET /api/admin/audit/orders`), escrow/fee holdings (`GET /api/admin/audit/holdings`), and officer decisions (`GET /api/admin/audit/decisions`), with status filters; no mutation operation SHALL exist in the audit surface. | SHALL | Plan §4, §9, §11 (Q4) | `FEAT-ADM-05` | `backend/test_admin_portal.py::TC-ADM-10, TC-ADM-11` | Verify officer access and status filtering across `/audit/orders`, `/audit/holdings`, and `/audit/decisions` (`TC-ADM-10`), and assert `POST`/`PUT`/`PATCH`/`DELETE` on audit routes are rejected with 405/not-found (`TC-ADM-11`). |
| **FR-ADM-010** | The admin console SHALL present one page per job (`compliance_dashboard.html` Verification, `compliance_disputes.html` Disputes, `compliance_users.html` Users, `compliance_audit.html` Audit) with shared navigation pills and one script per page; every `/api/admin/*` endpoint and admin dashboard route SHALL be restricted to `compliance_officer` accounts (`403` `"Access denied."` on `/api/admin/*`, `401` anonymously). | SHALL | Plan §2 (D2), §4, §5, §9 | `FEAT-ADM-06` | `backend/test_admin_portal.py::TC-ADM-01, TC-ADM-10` | Verify non-officer roles receive HTTP 403 `"Access denied."` and anonymous callers receive 401 across all `/api/admin/*` routes (`TC-ADM-01`, `TC-ADM-10`), and verify the four separate admin console pages + per-page JS/nav-pill contracts. |

---

## 4. Module 2: Delivered-Quantity Settlement Requirements (`FR-QTY`)

| Req ID | Requirement Statement | Priority | Plan Trace | Feature Trace | Test-Case Trace | Verification Method |
|---|---|:---:|---|---|---|---|
| **FR-QTY-001** | At pickup (`POST /api/logistics/orders/<id>/pickup`) the transporter MAY record the loaded quantity (`loaded_quantity_kg`) and an evidence reference (`loaded_evidence_ref`, weighbridge slip number / note); a supplied quantity SHALL be validated as a positive number (else HTTP 400 `"Loaded quantity must be a valid amount."`) and stored alongside `loaded_evidence_ref` on `deliveries`. | SHALL | Plan §6, §7, §8, §9, §11 (Q1) | `FEAT-QTY-01` | `backend/test_delivered_quantity.py::TC-QTY-02, TC-QTY-08` | Call pickup with valid `loaded_quantity_kg` and `loaded_evidence_ref` and verify persistence on `deliveries` (`TC-QTY-02`); assert non-positive or non-numeric `loaded_quantity_kg` returns HTTP 400 `"Loaded quantity must be a valid amount."` (`TC-QTY-08`). |
| **FR-QTY-002** | At delivery confirmation (`POST /api/orders/<id>/confirm-delivery`) the buyer MAY enter the received quantity (`received_quantity_kg`); a supplied quantity SHALL be validated as a positive number (else HTTP 400 `"Received quantity must be a valid amount."`) and stored on `orders.received_quantity_kg`. | SHALL | Plan §6, §7, §8, §9 | `FEAT-QTY-02` | `backend/test_delivered_quantity.py::TC-QTY-03, TC-QTY-05, TC-QTY-08` | Confirm delivery with valid `received_quantity_kg` and verify persistence on `orders` (`TC-QTY-03`, `TC-QTY-05`); assert non-positive or non-numeric `received_quantity_kg` returns HTTP 400 `"Received quantity must be a valid amount."` (`TC-QTY-08`). |
| **FR-QTY-003** | When the received quantity deviates from the loaded quantity (`deliveries.loaded_quantity_kg`, defaulting to the listed quantity when unrecorded) by at most **3%** (`\|received - loaded\| / loaded <= 0.03`), the system SHALL settle pro-rata via `settle_escrow_partial`: settled quantity = `min(received_quantity_kg, listed_quantity_kg)`; the farmer is released `settled × price`; the buyer is refunded the remainder of the holding; the delivery fee is released whole; and the order transitions to `Completed`. | SHALL | Plan §2 (D3), §7, §9; Settlement Note §3 | `FEAT-QTY-03` | `backend/test_delivered_quantity.py::TC-QTY-03, TC-QTY-04, TC-QTY-07, TC-QTY-09` | Verify pro-rata crop release + shortfall refund inside tolerance (`TC-QTY-03`), exact `0.03` boundary acceptance (`TC-QTY-04`), capping at listed quantity when `loaded > listed` (`TC-QTY-07`), and full delivery fee release to transporter (`TC-QTY-09`). |
| **FR-QTY-004** | When the deviation between `received_quantity_kg` and the loaded quantity exceeds **3%** (`\|received - loaded\| / loaded > 0.03`), the system SHALL move no money, record `orders.received_quantity_kg`, freeze both holdings (`escrow_status = 'DISPUTED'`, `fee_status = 'DISPUTED'`), and transition the order to `Disputed` returning HTTP 200 with the pinned message `"Received quantity differs from the loaded quantity by more than the allowed tolerance. The order has been placed in dispute for platform review."`. | SHALL | Plan §2 (D3), §7, §9; Settlement Note §3 | `FEAT-QTY-04` | `backend/test_delivered_quantity.py::TC-QTY-05` | Confirm delivery with deviation > 3% and assert HTTP 200 `order_status == "Disputed"`, pinned message, `orders.received_quantity_kg` persisted, both holdings frozen as `'DISPUTED'`, and zero wallet changes (`TC-QTY-05`). |
| **FR-QTY-005** | The officer SHALL be able to close a quantity dispute via `POST /api/admin/disputes/<order_id>/adjudicate` with a `settle_at_quantity` ruling and an officer-determined `settled_quantity_kg`, settling the crop holding pro-rata via `settle_escrow_partial` under the `officer_adjudication` trigger with the delivery fee released whole, transitioning the order to `Completed`, and carrying `settled_quantity_kg` on the `officer_decisions` record. | SHALL | Plan §3, §7, §9 | `FEAT-QTY-05` | `backend/test_delivered_quantity.py::TC-QTY-06, TC-QTY-10` | Adjudicate an auto-disputed order using `outcome="settle_at_quantity"` and `settled_quantity_kg`; assert pro-rata crop settlement with `officer_adjudication` trigger (`TC-QTY-06`), whole fee release to transporter (`TC-QTY-10`), `Completed` status, and quantity recorded on `officer_decisions`. |
| **FR-QTY-006** | Every pro-rata settlement via `settle_escrow_partial` SHALL conserve the holding exactly: `release_amount_pkr + refund_amount_pkr == held_amount_pkr`, atomically inside a single `BEGIN IMMEDIATE` transaction, rolling back on any mismatch. | SHALL | Plan §7, §9 | `FEAT-QTY-03`, `FEAT-QTY-05` | `backend/test_delivered_quantity.py::TC-QTY-03, TC-QTY-06` | Assert `released_amount + refunded_amount == held_amount_pkr` and matching `farmer_wallets` + `buyer_wallets` deltas after both buyer tolerance settlements (`TC-QTY-03`) and officer `settle_at_quantity` rulings (`TC-QTY-06`). |
| **FR-QTY-007** | Confirmation without a `received_quantity_kg` (omitted or `null`), and pickup without a `loaded_quantity_kg`, SHALL behave identically to pre-Increment-5 behaviour (the D4 compatibility seam), keeping all 158 existing gate tests green without modifying any existing test file. | SHALL | Plan §2 (D4), §7, §9, §12; Settlement Note | `FEAT-QTY-06` | `backend/test_delivered_quantity.py::TC-QTY-01` | Execute pickup and confirmation with omitted quantity fields and assert byte-identical full settlement and untouched baseline behaviour (`TC-QTY-01`), verified alongside unchanged 158 baseline gate checks. |

---

## 5. Non-Functional Requirements Status

Per `Plan §1` and `§9`, **NO new Non-Functional Requirements (NFRs)** are introduced in Increment 5 (`+0` NFRs). All **23** existing NFRs established in Increment 1 and Increment 2 remain active and binding without modification:
- **Zero-Trust & Operations RBAC (`NFR-SEC-001`, `NFR-SEC-002`)**: All `/api/admin/*` endpoints and admin dashboard routes extract officer identity strictly from verified JWT claims (`compliance_officer` only) and return pinned HTTP 403 (`"Access denied."`) / HTTP 401 responses to unauthorized callers.
- **ACID Money Conservation & Audit Immutability (`NFR-SEC-003`)**: Officer adjudications, pro-rata splits (`settle_escrow_partial` conservation assertion: release + refund == held), auto-dispute freezes, and suspension/reinstatement/provisioning decision logging execute atomically inside `BEGIN IMMEDIATE` transactions; `officer_decisions` is append-only and `/api/admin/audit/*` exposes zero mutation routes.
- **Migration & Regression Integrity (`NFR-REL-002`, `NFR-REL-003`)**: Migrations `008` and `009` execute via `migrate.py` under SHA-256 checksum and `foreign_key_check` guards, and the full V-Model gate (`15` suites via `python backend/run_gate.py`) passes without modifying any existing test file.
- **UI & Humanised Presentation Standards (`NFR-USE-001`, `NFR-USE-002`, `NFR-USE-003`)**: The four-page Platform Admin console (`compliance_dashboard.html`, `compliance_disputes.html`, `compliance_users.html`, `compliance_audit.html`) and updated pickup/confirm modals follow Terra × Terracotta tokens, shared nav pills, humanised status/quantity labels, `Rs` formatting, and synchronous anti-FOUC authentication guards.

---

## 6. Requirements Count Reconciliation & Feature Coverage Summary

| Increment / Category | Functional Requirements (FR) | Non-Functional Requirements (NFR) | Cumulative Total |
|---|---:|---:|---:|
| **Certified Baseline (Increments 1–4)** | 161 | 23 | 184 |
| **Increment 5 Part A Delta (`FR-ADM`: 10)** | +10 | +0 | +10 |
| **Increment 5 Part B Delta (`FR-QTY`: 7)** | +7 | +0 | +7 |
| **Reconciled Project Total (After Increment 5)** | **178** | **23** | **201** |

- **Official Reconciled Count**: **201 total (178 functional + 23 non-functional)**.
- **NFR Delta Confirmation**: Increment 5 adds **0** new non-functional requirements (`23` retained unchanged).
- **Feature & Test Coverage**: All 17 functional requirements (`FR-ADM-001`–`FR-ADM-010` across `FEAT-ADM-01`–`06`, and `FR-QTY-001`–`FR-QTY-007` across `FEAT-QTY-01`–`06`) trace directly to all 22 planned test cases (`TC-ADM-01`–`TC-ADM-12` in `backend/test_admin_portal.py` and `TC-QTY-01`–`TC-QTY-10` in `backend/test_delivered_quantity.py`), with zero unmapped features, zero unmapped requirements, and zero unmapped test cases.

---

## 7. Revision History & V&V Sign-Off

### 7.1 Revision History

| Version | Date | Author | Description of Changes |
|---|---|---|---|
| **v1.0** | 2026-12-07 | Manahil Sohail (Lead Requirements Engineer) | Initial formal release of Increment 5 SRS Addendum (`AG-SRS-INC5-001`) specifying all 10 Platform Admin requirements (`FR-ADM-001`–`FR-ADM-010`) and 7 Delivered-Quantity Settlement requirements (`FR-QTY-001`–`FR-QTY-007`), ±3% tolerance policy constant, D1–D6 settled decisions, Q1–Q5 owner rulings, Agronomist deferral to Increment 6, `TC-ADM-01`–`12` and `TC-QTY-01`–`10` test traces, `+0` NFR confirmation, and reconciled project total of 201 requirements (178 functional + 23 non-functional). |

### 7.2 Verification & Validation Sign-Off

| Role | Name | Status | Signature / Date |
|---|---|---|---|
| **Requirements Engineer** | Manahil Sohail | COMPLETE — SUBMITTED FOR REVIEW | M. Sohail (2026-12-07) |
| **Scrum Master & Core Backend Engineer** | Ameer Muawiyah | PENDING REVIEW & APPROVAL | __________________________________ |

*End of Increment 5 SRS Addendum — Document ID: AG-SRS-INC5-001 v1.0*
