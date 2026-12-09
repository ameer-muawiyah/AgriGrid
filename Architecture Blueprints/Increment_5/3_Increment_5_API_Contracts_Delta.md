# API & JSON Payload Contracts Delta
## Increment 5: Platform Admin & Delivered-Quantity Settlement

| Field | Value |
|---|---|
| **Project Name** | Agri-Grid: Smart Agriculture & Food Security Ecosystem |
| **Document ID** | `AG-API-INC5-001` |
| **Version** | 1.0 (Increment 5 API Contracts Delta — Phase 0 Deliverable) |
| **Prepared By** | Iqra Fayaz (Software Architect & API Designer) & Manahil Sohail (Requirements Engineering Track Lead) |
| **Reviewed By** | Ameer Muawiyah (Scrum Master + Core Backend Engineer) |
| **Date** | 2026-12-07 |
| **Baseline Source** | `AG-SRS-INC5-001 v1.0`, `AG-PLAN-INC5-001 v1.0`, `4_Increment_5_Platform_Admin_Decision_Note.md`, `5_Increment_5_Settlement_Decision_Note.md` |
| **Prior Baseline Reference** | `AG-API-INC1-003 v1.0`, `AG-API-INC2-003 v1.2`, `AG-API-INC3-003 v1.1`, `AG-API-INC4-001 v1.0` |
| **Primary Location** | `./Documentation/Increment_5_API_Contracts_Delta.md` |

---

## Table of Contents

1. [Overview & Delta Specification Scope](#1-overview--delta-specification-scope)
2. [Data Model Migrations, Tolerance Policy, Transaction References & Pinned Error Strings](#2-data-model-migrations-tolerance-policy-transaction-references--pinned-error-strings)
   - 2.1 [Verbatim SQLite Migrations (`008` and `009`) — Audit-Executed DDL](#21-verbatim-sqlite-migrations-008-and-009--audit-executed-ddl)
   - 2.2 [Delivered-Quantity Tolerance Constant & Pro-Rata Conservation Rules](#22-delivered-quantity-tolerance-constant--pro-rata-conservation-rules)
   - 2.3 [Pinned Transaction References & Fee-Trigger Parameterization](#23-pinned-transaction-references--fee-trigger-parameterization)
   - 2.4 [Pinned Error & Transition String Catalogue (With Code-of-Record Citations)](#24-pinned-error--transition-string-catalogue-with-code-of-record-citations)
3. [Module 1: Platform Admin API Endpoints (`/api/admin/*`)](#3-module-1-platform-admin-api-endpoints-apiadmin)
   - 3.1 [Endpoint 1: List Disputed Orders (`GET /api/admin/disputes`)](#31-endpoint-1-list-disputed-orders-get-apiadmindisputes)
   - 3.2 [Endpoint 2: Adjudicate Disputed Order (`POST /api/admin/disputes/<order_id>/adjudicate`)](#32-endpoint-2-adjudicate-disputed-order-post-apiadmindisputesorder_idadjudicate)
   - 3.3 [Endpoint 3: List User Accounts (`GET /api/admin/users`)](#33-endpoint-3-list-user-accounts-get-apiadminusers)
   - 3.4 [Endpoint 4: Suspend User Account (`POST /api/admin/users/<user_id>/suspend`)](#34-endpoint-4-suspend-user-account-post-apiadminusersuser_idsuspend)
   - 3.5 [Endpoint 5: Reinstate User Account (`POST /api/admin/users/<user_id>/reinstate`)](#35-endpoint-5-reinstate-user-account-post-apiadminusersuser_idreinstate)
   - 3.6 [Endpoint 6: Provision Compliance Officer Account (`POST /api/admin/users`)](#36-endpoint-6-provision-compliance-officer-account-post-apiadminusers)
   - 3.7 [Endpoints 7–9: Read-Only Master Audit (`GET /api/admin/audit/orders`, `/holdings`, `/decisions`)](#37-endpoints-79-read-only-master-audit-get-apiadminauditorders-holdings-decisions)
4. [Module 2: Changed Baseline Endpoints (Part B — Delivered-Quantity Settlement)](#4-module-2-changed-baseline-endpoints-part-b--delivered-quantity-settlement)
   - 4.1 [Endpoint 10: Confirm Pickup With Optional Loaded Quantity (`POST /api/logistics/orders/<id>/pickup`)](#41-endpoint-10-confirm-pickup-with-optional-loaded-quantity-post-apilogisticsordersidpickup)
   - 4.2 [Endpoint 11: Confirm Delivery With Optional Received Quantity (`POST /api/orders/<id>/confirm-delivery`)](#42-endpoint-11-confirm-delivery-with-optional-received-quantity-post-apiordersidconfirm-delivery)
   - 4.3 [Additive Quantity Visibility on Existing Order / Delivery Lists & Preserved Seams](#43-additive-quantity-visibility-on-existing-order--delivery-lists--preserved-seams)
5. [Master Role × Permission Matrix](#5-master-role--permission-matrix)
6. [Traceability Matrix (Contracts to SRS & Test Suite)](#6-traceability-matrix-contracts-to-srs--test-suite)
7. [Open Reconciliations & Owner Rulings Recorded](#7-open-reconciliations--owner-rulings-recorded)
8. [Revision History & Verification Sign-Off Block](#8-revision-history--verification-sign-off-block)

---

## 1. Overview & Delta Specification Scope

This document defines the formal **Increment 5 API Contracts Delta (`AG-API-INC5-001 v1.0`)**, pinning the HTTP routes, RBAC gates, guard sequences, request/response envelopes, state transitions, verbatim SQLite migrations (`008` and `009`), money references, and exact error/transition strings for **Part A (Platform Admin Portal)** and **Part B (Delivered-Quantity Settlement)**.

### Scope Boundaries & Preserved Baselines
* **Part A Blueprint (`backend/admin.py`, prefix `/api/admin`)**: Delegates business rules and SQL strictly to `backend/services/admin_service.py`, restricted exclusively to authenticated `compliance_officer` accounts (portrayed in UI and documentation as Platform Admin). Existing `backend/compliance.py` verification endpoints and `backend/test_transporter_verification.py` remain untouched.
* **Part B Compatibility Seam (`FR-QTY-007`, D4)**: `loaded_quantity_kg` / `loaded_evidence_ref` on pickup and `received_quantity_kg` on confirm-delivery are optional at the API level. Omitting them executes the unchanged Increment 2–4 path (`158 / 158` baseline gate intact; zero existing test files modified).
* **Service Separation (`D5`)**: `escrow_service.release_escrow` and `escrow_service.refund_escrow` are called unmodified; `escrow_service.py` gains **one** new primitive `settle_escrow_partial`; `payments_service` fee release/refund primitives gain an optional `trigger` parameter defaulting to current values so Increment 4 callers stay byte-identical while officer adjudication propagates `TRIGGER:officer_adjudication`.
* **Agronomist Role**: Deferred to Increment 6 (`Plan §1`); unchanged `403` and registration exclusion remain intact.

---

## 2. Data Model Migrations, Tolerance Policy, Transaction References & Pinned Error Strings

### 2.1 Verbatim SQLite Migrations (`008` and `009`) — Audit-Executed DDL
Both migration scripts follow `backend/database/migrations/007_transporter_payments.sql` conventions and execute cleanly under `backend/database/migrate.py` (`split_sql_statements`, `BEGIN IMMEDIATE`, `PRAGMA foreign_keys = ON`, `PRAGMA foreign_key_check` clean).

#### Migration `008_admin_operations.sql` (Part A: `officer_decisions` + `users` Suspension Columns)
```sql
-- =============================================================================
-- Agri-Grid: Smart Agriculture & Food Security Ecosystem
-- Migration:  008_admin_operations.sql
-- Module:     Increment 5 Part A — Platform Admin Operations & Decision Ledger
-- Author:     Bareera Noor (Database Administrator)
-- Date:       2026-12-07
-- Source:     AG-PLAN-INC5-001 v1.0 APPROVED (§3)
--
-- Scope:      CREATE TABLE officer_decisions (append-only); ALTER TABLE users
--             for suspension metadata (uses existing users.is_active for gating).
-- =============================================================================

CREATE TABLE IF NOT EXISTS officer_decisions (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    officer_user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    decision_type       TEXT NOT NULL
                        CHECK(decision_type IN ('adjudication', 'suspension', 'reinstatement', 'provisioning')),
    subject_type        TEXT NOT NULL
                        CHECK(subject_type IN ('order', 'user')),
    subject_id          INTEGER NOT NULL,
    outcome             TEXT NOT NULL CHECK(LENGTH(TRIM(outcome)) > 0),
    reason              TEXT NOT NULL CHECK(LENGTH(TRIM(reason)) > 0),
    settled_quantity_kg REAL CHECK(settled_quantity_kg IS NULL OR settled_quantity_kg > 0),
    created_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_officer_decisions_subject
    ON officer_decisions(subject_type, subject_id, created_at);
CREATE INDEX IF NOT EXISTS idx_officer_decisions_officer
    ON officer_decisions(officer_user_id, created_at);

ALTER TABLE users ADD COLUMN suspended_reason TEXT;
ALTER TABLE users ADD COLUMN suspended_by INTEGER REFERENCES users(id) ON DELETE RESTRICT;
ALTER TABLE users ADD COLUMN suspended_at TEXT;
```

#### Migration `009_delivered_quantity_settlement.sql` (Part B: Quantity Columns + `escrow_status` `'SETTLED'` Expansion)
> **Note on `escrow_holdings` Table Recreation (Identified in Phase 0 Drafting; Ratified at Phase 0 Audit, 2026-12-07):** The `CHECK` constraint conflict (`002_increment_2_marketplace_escrow_telemetry.sql:93` enforces `CHECK(escrow_status IN ('HELD', 'RELEASED', 'REFUNDED', 'DISPUTED'))`, whereas Plan §7 specifies that `settle_escrow_partial` transitions the holding to `'SETTLED'`) was identified by the contracts author during Phase 0 drafting; the SQLite 12-step table-recreation approach expanding that `CHECK` constraint (while keeping column names, types, defaults, and foreign keys identical) was ratified by the owner at the Phase 0 audit (2026-12-07); and the DDL was executed clean by the auditor against a schema-v7 database, with pre-existing holding rows preserved and `PRAGMA foreign_key_check` clean.

```sql
-- =============================================================================
-- Agri-Grid: Smart Agriculture & Food Security Ecosystem
-- Migration:  009_delivered_quantity_settlement.sql
-- Module:     Increment 5 Part B — Delivered-Quantity Settlement
-- Author:     Bareera Noor (Database Administrator)
-- Date:       2026-12-07
-- Source:     AG-PLAN-INC5-001 v1.0 APPROVED (§6, §7) & owner ratification at Phase 0 audit (2026-12-07)
--
-- Scope:      Add optional quantity/evidence columns on deliveries and orders,
--             and expand escrow_holdings.escrow_status CHECK to include 'SETTLED'.
-- =============================================================================

ALTER TABLE deliveries ADD COLUMN loaded_quantity_kg REAL CHECK(loaded_quantity_kg IS NULL OR loaded_quantity_kg > 0);
ALTER TABLE deliveries ADD COLUMN loaded_evidence_ref TEXT;

ALTER TABLE orders ADD COLUMN received_quantity_kg REAL CHECK(received_quantity_kg IS NULL OR received_quantity_kg > 0);
ALTER TABLE orders ADD COLUMN settled_quantity_kg REAL CHECK(settled_quantity_kg IS NULL OR settled_quantity_kg > 0);

CREATE TABLE escrow_holdings_new (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id            INTEGER NOT NULL UNIQUE REFERENCES orders(id) ON DELETE RESTRICT,
    held_amount_pkr     REAL NOT NULL CHECK(held_amount_pkr > 0),
    escrow_status       TEXT NOT NULL DEFAULT 'HELD'
                        CHECK(escrow_status IN ('HELD', 'RELEASED', 'REFUNDED', 'DISPUTED', 'SETTLED')),
    held_at             TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    delivered_at        TEXT,
    auto_release_at     TEXT,
    released_at         TEXT,
    release_tx_ref      TEXT
);

INSERT INTO escrow_holdings_new (
    id, order_id, held_amount_pkr, escrow_status,
    held_at, delivered_at, auto_release_at, released_at, release_tx_ref
)
SELECT
    id, order_id, held_amount_pkr, escrow_status,
    held_at, delivered_at, auto_release_at, released_at, release_tx_ref
FROM escrow_holdings;

DROP TABLE escrow_holdings;

ALTER TABLE escrow_holdings_new RENAME TO escrow_holdings;
```

### 2.2 Delivered-Quantity Tolerance Constant & Pro-Rata Conservation Rules
* **Tolerance Band Constant**: `QUANTITY_TOLERANCE_PCT = 0.03` (**±3%**).
* **Loaded Baseline**: `loaded_qty = deliveries.loaded_quantity_kg` if recorded (non-`NULL`), else `listed_qty` (`orders.ordered_quantity_kg`).
* **Deviation Formula**: `deviation = abs(received_quantity_kg - loaded_qty) / loaded_qty`.
* **Within Tolerance (`deviation <= 0.03`)**:
  * `settled_quantity_kg = min(received_quantity_kg, listed_qty)` (prevents overpayment when `loaded_qty > listed_qty`, `TC-QTY-07`).
  * `release_amount_pkr = round(settled_quantity_kg * agreed_price_per_kg, 2)`
  * `refund_amount_pkr = round(held_amount_pkr - release_amount_pkr, 2)`
  * **Conservation Assertion**: `settle_escrow_partial(conn, order_id, release_amount_pkr, trigger)` asserts `0.0 <= release_amount_pkr <= held_amount_pkr` and `round(release_amount_pkr + refund_amount_pkr, 2) == round(held_amount_pkr, 2)` inside `BEGIN IMMEDIATE`, else raises and rolls back. Credits `farmer_wallets` by `release_amount_pkr`, refunds `buyer_wallets` by `refund_amount_pkr`, sets `escrow_holdings.escrow_status = 'SETTLED'`, `released_at = now_iso`, and `release_tx_ref = "TRIGGER:<trigger>;REF:TX-<order_id>-SETTLE"`.
  * **Delivery Fee Leg**: Calls `release_delivery_fee(conn, order_id, trigger=trigger)` so the transporter receives the **full** fee holding (the trip was genuinely completed).
* **Outside Tolerance (`deviation > 0.03`)**:
  * Zero funds move; `orders.received_quantity_kg` is recorded (`settled_quantity_kg` remains `NULL`); `orders.order_status -> 'Disputed'`; `escrow_holdings.escrow_status -> 'DISPUTED'`; `delivery_fee_holdings.fee_status -> 'DISPUTED'` (if fee holding exists).
  * Endpoint returns **HTTP 200 OK** with the pinned dispute message and order payload.

### 2.3 Pinned Transaction References & Fee-Trigger Parameterization
All monetary transaction references keep the Increment 2/4 format with `<trigger>` ∈ `{`buyer_confirmation`, `officer_adjudication`, `buyer_cancellation`, `farmer_cancellation`}`:

| Leg / Operation | Pinned Format |
|---|---|
| Crop Escrow Release / Partial Split Farmer Credit | `TRIGGER:<trigger>;REF:TX-<order_id>-SETTLE` |
| Crop Escrow Full Refund / Partial Split Buyer Shortfall Refund | `TRIGGER:<trigger>;REF:TX-<order_id>-REFUND` |
| Delivery Fee Release | `TRIGGER:<trigger>;REF:TX-<order_id>-FEE` |
| Delivery Fee Refund | `TRIGGER:<trigger>;REF:TX-<order_id>-FEE-REFUND` |

* **`payments_service` Trigger Parameterization**: `release_delivery_fee(conn, order_id, trigger="buyer_confirmation")` and `refund_delivery_fee(conn, order_id, trigger="buyer_cancellation")` default cleanly to Increment 4 behaviour when called without a new trigger, while `admin_service.adjudicate_dispute` supplies `"officer_adjudication"`.

### 2.4 Pinned Error & Transition String Catalogue (With Code-of-Record Citations)

#### Reused Existing Strings (Verbatim from Code of Record)
| HTTP Status | Trigger Condition | Exact JSON String | Code-of-Record Source |
|:---:|---|---|---|
| `403 Forbidden` | Non-`compliance_officer` caller on any `/api/admin/*` route | `"Access denied."` | `backend/compliance.py:30` (`backend/logistics.py:36`, `backend/orders.py:57`) |
| `403 Forbidden` | Non-`compliance_officer` caller on `/dashboard/compliance*` (`@role_required`) | `"Access denied. You do not have permission to access this resource."` | `backend/auth.py:282`, `backend/app.py:751-752` |
| `401 Unauthorized` | Missing, tampered, or expired Bearer token | `"Authentication required. Please log in."` | `backend/auth.py:239` |
| `401 Unauthorized` | Suspended (`is_active = 0`) or unknown credentials on `POST /api/auth/login` | `"Invalid credentials."` | `backend/app.py:640-646` (`if not row["is_active"]: return jsonify({"success": False, "error": "Invalid credentials."}), 401`) |
| `400 Bad Request` | Unknown or invalid query params on list / audit endpoints | `"Invalid filter parameters."` | `backend/compliance.py:44`, `backend/logistics.py:66, 101`, `backend/orders.py:290` |
| `404 Not Found` | Missing order or non-party order lookup | `"Order not found."` | `backend/services/order_service.py:84`, `backend/services/logistics_service.py:55`, `backend/services/payments_service.py:44` |
| `404 Not Found` | Missing `user_id` on user suspension / reinstatement | `"User not found."` | Follows entity-not-found pattern (`backend/services/order_service.py:84`, `backend/services/payments_service.py:45`, `"Transporter not found."`) |
| `400 Bad Request` | Non-JSON / empty request body on `POST /api/admin/users` provisioning | `"Invalid request format."` | `backend/app.py:332, 605` |
| `400 Bad Request` | Missing required provisioning fields | `"All fields are required: username, password, role."` | `backend/app.py:345` |
| `400 Bad Request` | Invalid provisioning username length (`< 3` or `> 50` chars) | `"Username must be between 3 and 50 characters."` | `backend/app.py:352` |
| `400 Bad Request` | Invalid provisioning password complexity | `"Password must be at least 8 characters long and contain at least one uppercase letter, one lowercase letter, and one number."` | `backend/auth.py:129-145` |
| `409 Conflict` | Provisioning with existing username | `"Username already exists."` | `backend/app.py:453`, `backend/services/verification_service.py:206` |
| `400 Bad Request` | Buyer `confirm-delivery` on order not in `'Delivered'` state | `"Order cannot be confirmed in current status."` | `backend/services/order_service.py:241` |
| `409 Conflict` | Transporter `pickup` on unclaimed order or invalid status | `"Order cannot be picked up in current status."` | `backend/services/logistics_service.py:62-63, 664` |

#### New Increment 5 Pinned Strings (Verbatim)
| HTTP Status | Trigger Condition | Exact JSON String |
|:---:|---|---|
| `400 Bad Request` | Adjudicating an order not in `'Disputed'` status | `"Only disputed orders can be adjudicated."` |
| `400 Bad Request` | Adjudication `outcome` not in valid outcomes (`release` \| `refund` \| `settle_at_quantity`) | `"Invalid adjudication outcome."` |
| `400 Bad Request` | Missing / empty `reason` on any admin decision (adjudicate / suspend / etc.) | `"A reason is required for every platform decision."` |
| `400 Bad Request` | Officer attempts to suspend their own account (`target_user_id == g.user_id`) | `"You cannot suspend your own account."` |
| `400 Bad Request` | Officer attempts to suspend any `compliance_officer` account | `"Platform operator accounts cannot be suspended through the console."` |
| `400 Bad Request` | Pickup `loaded_quantity_kg` present and not a positive finite number | `"Loaded quantity must be a valid amount."` |
| `400 Bad Request` | Confirm-delivery `received_quantity_kg` (or `settle_at_quantity` `settled_quantity_kg`) present and not a positive finite number | `"Received quantity must be a valid amount."` |
| `200 OK` *(message)* | Confirm-delivery received quantity deviation > 3% triggers auto-dispute | `"Received quantity differs from the loaded quantity by more than the allowed tolerance. The order has been placed in dispute for platform review."` |

---

## 3. Module 1: Platform Admin API Endpoints (`/api/admin/*`)

Every endpoint in Module 1 is served by `backend/admin.py` (`Blueprint("admin", __name__, url_prefix="/api/admin")`) using `@token_required` and `if g.role != "compliance_officer": return jsonify({"success": False, "error": "Access denied."}), 403` (`backend/compliance.py:30`).

### 3.1 Endpoint 1: List Disputed Orders (`GET /api/admin/disputes`)
Lists all orders with `orders.order_status = 'Disputed'`, ordered newest updated first, including buyer/farmer party details, quantities, crop & fee amounts, and holding statuses.

* **HTTP Method & Path**: `GET /api/admin/disputes`
* **Authentication**: Required (`compliance_officer` only).
* **Query Parameters**: `?order_id=<int>` (optional; positive integer narrowing to one disputed order). Unknown query parameters or non-positive-int `order_id` return `400` `"Invalid filter parameters."`.
* **Traced Requirements**: `FR-ADM-002`, `FR-ADM-010`, `NFR-SEC-001`.

#### Role × Outcome Matrix
| Caller Role | Query State | Expected Status | Outcome Description |
|---|---|:---:|---|
| Platform Admin (`compliance_officer`) | Valid (none or valid `order_id`) | `200 OK` | Returns list of `Disputed` orders with parties, amounts, quantities, and escrow/fee statuses. |
| Platform Admin | Unknown query param or invalid `order_id` | `400 Bad Request` | `"Invalid filter parameters."` |
| Farmer / Buyer / Transporter / Agronomist | Any | `403 Forbidden` | `"Access denied."` |
| Unauthenticated | Any | `401 Unauthorized` | `"Authentication required. Please log in."` |

#### Response Payload (`200 OK`)
```json
{
  "success": true,
  "data": [
    {
      "order_id": 8941,
      "order_number": "ORD-2026-8941",
      "crop_name": "Rice",
      "buyer_id": 3,
      "buyer_username": "sara_buyer",
      "buyer_company_name": "Metro Wholesale Foods",
      "farmer_id": 7,
      "farmer_username": "tahir_farmer",
      "farm_name": "Green Acres",
      "ordered_quantity_kg": 3336.61,
      "loaded_quantity_kg": 3300.0,
      "loaded_evidence_ref": "WB-2026-441",
      "received_quantity_kg": 2000.0,
      "settled_quantity_kg": null,
      "agreed_price_per_kg": 55.0,
      "total_amount_pkr": 183513.55,
      "escrow_status": "DISPUTED",
      "delivery_fee_pkr": 5000.0,
      "fee_status": "DISPUTED",
      "order_status": "Disputed",
      "created_at": "2026-12-07T09:00:00Z",
      "updated_at": "2026-12-07T14:35:00Z"
    }
  ]
}
```

---

### 3.2 Endpoint 2: Adjudicate Disputed Order (`POST /api/admin/disputes/<order_id>/adjudicate`)
Resolves a `'Disputed'` order under the `officer_adjudication` trigger (`D1`, `D5`, `D6`), atomically settling/refunding both crop and fee holdings and appending a permanent row to `officer_decisions` inside a single `BEGIN IMMEDIATE` transaction. Supports Part A outcomes (`"release"`, `"refund"`) and Part B quantity ruling (`"settle_at_quantity"` with `settled_quantity_kg`).

* **HTTP Method & Path**: `POST /api/admin/disputes/<int:order_id>/adjudicate`
* **Authentication**: Required (`compliance_officer` only).
* **Traced Requirements**: `FR-ADM-001`, `FR-ADM-003`, `FR-ADM-004`, `FR-ADM-005`, `FR-QTY-005`, `FR-QTY-006`, `NFR-SEC-003`.

#### Pinned Guard Order
1. **Authentication** → `401 Unauthorized` (`"Authentication required. Please log in."`)
2. **Role** (`g.role == "compliance_officer"`) → `403 Forbidden` (`"Access denied."`)
3. **Order exists** (`orders.id = order_id`) → `404 Not Found` (`"Order not found."`)
4. **Disputed state** (`orders.order_status == 'Disputed'`) → `400 Bad Request` (`"Only disputed orders can be adjudicated."`)
5. **Outcome validity** (`outcome in {'release', 'refund', 'settle_at_quantity'}`) → `400 Bad Request` (`"Invalid adjudication outcome."`)
6. **Reason presence** (`reason` is non-empty trimmed string) → `400 Bad Request` (`"A reason is required for every platform decision."`)
7. **Quantity validity *(only when `outcome == 'settle_at_quantity'`)*** (`settled_quantity_kg` present, positive finite number `<= listed_quantity_kg`) → `400 Bad Request` (`"Received quantity must be a valid amount."` if non-positive/non-numeric or exceeding listed quantity)

#### Request Schema
```json
{
  "outcome": "release",
  "reason": "Cold-chain logs verified within range; buyer warehouse receipt signed."
}
```
*(For Part B quantity adjudication: `{ "outcome": "settle_at_quantity", "settled_quantity_kg": 2500.0, "reason": "Weighbridge slip WB-441 verified 2,500 kg deliverable." }`.)*

#### Outcome Behaviour Matrix
| `outcome` | Crop Escrow Action | Delivery Fee Action | Order State Transition | `officer_decisions` Record |
|---|---|---|---|---|
| `"release"` | `release_escrow(conn, order_id, "officer_adjudication")` (`TRIGGER:officer_adjudication;REF:TX-<id>-SETTLE`) | `release_delivery_fee(conn, order_id, trigger="officer_adjudication")` (`…-FEE`, no-op if absent) | `'Disputed'` → `'Completed'` | `decision_type='adjudication'`, `outcome='release'`, `settled_quantity_kg=NULL` |
| `"refund"` | `refund_escrow(conn, order_id, "officer_adjudication")` (`TRIGGER:officer_adjudication;REF:TX-<id>-REFUND`) | `refund_delivery_fee(conn, order_id, trigger="officer_adjudication")` (`…-FEE-REFUND`, no-op if absent) | `'Disputed'` → `'Cancelled'` | `decision_type='adjudication'`, `outcome='refund'`, `settled_quantity_kg=NULL` |
| `"settle_at_quantity"` *(Part B)* | `settle_escrow_partial(conn, order_id, settled_qty * price, "officer_adjudication")` (farmer release + buyer remainder refund; holding → `'SETTLED'`) | `release_delivery_fee(conn, order_id, trigger="officer_adjudication")` (paid whole, no-op if absent) | `'Disputed'` → `'Completed'` (`orders.settled_quantity_kg` stored) | `decision_type='adjudication'`, `outcome='settle_at_quantity'`, `settled_quantity_kg` stored |

#### Response Payload (`200 OK`) — Example `settle_at_quantity`
```json
{
  "success": true,
  "data": {
    "order_id": 8941,
    "order_number": "ORD-2026-8941",
    "order_status": "Completed",
    "escrow_status": "SETTLED",
    "settled_quantity_kg": 2500.0,
    "released_amount_pkr": 137500.0,
    "refunded_amount_pkr": 46013.55,
    "release_tx_ref": "TRIGGER:officer_adjudication;REF:TX-8941-SETTLE",
    "refund_tx_ref": "TRIGGER:officer_adjudication;REF:TX-8941-REFUND",
    "delivery_fee_pkr": 5000.0,
    "fee_status": "RELEASED",
    "fee_release_tx_ref": "TRIGGER:officer_adjudication;REF:TX-8941-FEE",
    "decision": {
      "id": 14,
      "officer_user_id": 5,
      "decision_type": "adjudication",
      "subject_type": "order",
      "subject_id": 8941,
      "outcome": "settle_at_quantity",
      "reason": "Weighbridge slip WB-441 verified 2,500 kg deliverable.",
      "settled_quantity_kg": 2500.0,
      "created_at": "2026-12-07T15:00:00Z"
    }
  }
}
```
*(For `"release"`, `escrow_status` is `"RELEASED"`, `released_amount_pkr` equals full `held_amount_pkr`, `refunded_amount_pkr` is `0.0`, `settled_quantity_kg` is `null`. For `"refund"`, `order_status` is `"Cancelled"`, `escrow_status` is `"REFUNDED"`, `fee_status` is `"REFUNDED"` or `null`, `fee_refund_tx_ref` carries `"TRIGGER:officer_adjudication;REF:TX-<id>-FEE-REFUND"` when fee exists.)*

##### Error Catalogue
* **`401 Unauthorized`**: `{ "success": false, "error": "Authentication required. Please log in." }`
* **`403 Forbidden`**: `{ "success": false, "error": "Access denied." }`
* **`404 Not Found`**: `{ "success": false, "error": "Order not found." }`
* **`400 Bad Request`**: `"Only disputed orders can be adjudicated."` | `"Invalid adjudication outcome."` | `"A reason is required for every platform decision."` | `"Received quantity must be a valid amount."`

---

### 3.3 Endpoint 3: List User Accounts (`GET /api/admin/users`)
Returns all user accounts across roles with active status and suspension metadata (`Plan §4`, Q4 audit-via-Users ruling).

* **HTTP Method & Path**: `GET /api/admin/users`
* **Authentication**: Required (`compliance_officer` only).
* **Query Parameters**: Optional `?role=<role>` and `?is_active=<0|1>`. Unknown query params or invalid values return `400` `"Invalid filter parameters."`.
* **Traced Requirements**: `FR-ADM-006`, `FR-ADM-010`.

#### Response Payload (`200 OK`)
```json
{
  "success": true,
  "data": [
    {
      "id": 4,
      "username": "ali_transporter",
      "role": "transporter",
      "email": "ali@agrigrid.pk",
      "is_active": 1,
      "suspended_reason": null,
      "suspended_by": null,
      "suspended_at": null,
      "created_at": "2026-12-05T08:00:00Z"
    }
  ]
}
```
*(Errors: `401` `"Authentication required. Please log in."`, `403` `"Access denied."`, `400` `"Invalid filter parameters."`.)*

---

### 3.4 Endpoint 4: Suspend User Account (`POST /api/admin/users/<user_id>/suspend`)
Suspends a non-officer user account (`users.is_active = 0`) with mandatory cause (`Q2`, `Q3` rulings) and writes an append-only `'suspension'` row to `officer_decisions` in the same transaction. In-flight orders remain untouched; subsequent `POST /api/auth/login` calls for the suspended user are rejected via `backend/app.py:642-643` with `401` `"Invalid credentials."`.

* **HTTP Method & Path**: `POST /api/admin/users/<int:user_id>/suspend`
* **Authentication**: Required (`compliance_officer` only).
* **Traced Requirements**: `FR-ADM-001`, `FR-ADM-006`.

#### Pinned Guard Order
1. **Authentication** → `401 Unauthorized` (`"Authentication required. Please log in."`)
2. **Role** → `403 Forbidden` (`"Access denied."`)
3. **Target user exists** → `404 Not Found` (`"User not found."`)
4. **Not self** (`user_id != g.user_id`) → `400 Bad Request` (`"You cannot suspend your own account."`)
5. **Target not an officer** (`target.role != 'compliance_officer'`) → `400 Bad Request` (`"Platform operator accounts cannot be suspended through the console."`)
6. **Reason presence** (non-empty trimmed string) → `400 Bad Request` (`"A reason is required for every platform decision."`)

#### Request Schema & Response Payload (`200 OK`)
Request: `{ "reason": "Repeated unverified temperature log discrepancies." }`
```json
{
  "success": true,
  "data": {
    "id": 4,
    "username": "ali_transporter",
    "role": "transporter",
    "is_active": 0,
    "suspended_reason": "Repeated unverified temperature log discrepancies.",
    "suspended_by": 5,
    "suspended_at": "2026-12-07T15:10:00Z",
    "decision_id": 15
  }
}
```
*(Errors: `401`, `403` `"Access denied."`, `404` `"User not found."`, `400` `"You cannot suspend your own account."` | `"Platform operator accounts cannot be suspended through the console."` | `"A reason is required for every platform decision."`.)*

---

### 3.5 Endpoint 5: Reinstate User Account (`POST /api/admin/users/<user_id>/reinstate`)
Restores a suspended user account (`users.is_active = 1`), clears `suspended_reason`, `suspended_by`, and `suspended_at`, and records a `'reinstatement'` row in `officer_decisions` inside one transaction.

* **HTTP Method & Path**: `POST /api/admin/users/<int:user_id>/reinstate`
* **Authentication**: Required (`compliance_officer` only).
* **Guard Order**: Authentication (`401`) → Role (`403` `"Access denied."`) → Target user exists (`404` `"User not found."`).
* **Request Schema**: Optional `{ "reason": "..." }` (when omitted or blank, records default `"Account reinstated by platform administrator."` so `officer_decisions.reason` remains `NOT NULL`; if a non-empty string is supplied, uses it trimmed).
* **Traced Requirements**: `FR-ADM-001`, `FR-ADM-007`.

#### Response Payload (`200 OK`)
```json
{
  "success": true,
  "data": {
    "id": 4,
    "username": "ali_transporter",
    "role": "transporter",
    "is_active": 1,
    "suspended_reason": null,
    "suspended_by": null,
    "suspended_at": null,
    "decision_id": 16
  }
}
```

---

### 3.6 Endpoint 6: Provision Compliance Officer Account (`POST /api/admin/users`)
Creates a personal named `compliance_officer` operator account (`D1`, `Q5` ruling), reusing the exact registration validation rules from `backend/app.py:329-378, 447-454` and `backend/auth.py:117-147`, and records a `'provisioning'` decision in `officer_decisions` inside the same transaction. No other role can be provisioned here.

* **HTTP Method & Path**: `POST /api/admin/users`
* **Authentication**: Required (`compliance_officer` only).
* **Traced Requirements**: `FR-ADM-001`, `FR-ADM-008`.

#### Pinned Guard Order & Validation Rules
1. **Authentication** → `401 Unauthorized` (`"Authentication required. Please log in."`)
2. **Role** (`g.role == "compliance_officer"`) → `403 Forbidden` (`"Access denied."`)
3. **JSON body** → `400 Bad Request` (`"Invalid request format."`, `backend/app.py:332`)
4. **Required fields & role scope**: `username`, `password` non-empty, and `role` (defaults to `"compliance_officer"` if omitted; if supplied and `!= "compliance_officer"` → rejected `400` `"Invalid role. Must be one of: farmer, buyer, transporter, agronomist, compliance_officer."` or if missing username/password → `400` `"All fields are required: username, password, role."`, `backend/app.py:345`)
5. **Username length** (`3..50`) → `400 Bad Request` (`"Username must be between 3 and 50 characters."`, `backend/app.py:352`)
6. **Password complexity** → `400 Bad Request` (`"Password must be at least 8 characters long and contain at least one uppercase letter, one lowercase letter, and one number."`, `backend/auth.py:129-145`)
7. **Duplicate username** → `409 Conflict` (`"Username already exists."`, `backend/app.py:453`)

#### Request & Response Payloads (`201 Created`)
Request: `{ "username": "ops_ameer", "password": "OpsPassword1", "email": "ops@agrigrid.pk", "role": "compliance_officer", "reason": "Named platform admin onboarding." }`
```json
{
  "success": true,
  "data": {
    "id": 22,
    "username": "ops_ameer",
    "role": "compliance_officer",
    "email": "ops@agrigrid.pk",
    "is_active": 1,
    "decision_id": 17
  }
}
```
*(When `reason` is omitted, `officer_decisions.reason` records `"Provisioned named compliance_officer account."` so `reason NOT NULL` holds.)*

---

### 3.7 Endpoints 7–9: Read-Only Master Audit (`GET /api/admin/audit/orders`, `/holdings`, `/decisions`)
Read-only audit views (`Q4` ruling). All three endpoints accept **HTTP `GET` only** (any `POST`/`PUT`/`PATCH`/`DELETE` returns `405 Method Not Allowed`), require `compliance_officer` role (`403` `"Access denied."`, `401` `"Authentication required. Please log in."`), and reject unknown query parameters or invalid filter values with `400` `"Invalid filter parameters."` (`backend/compliance.py:44`).

| Endpoint | Optional Filters | Returned `data` Item Fields |
|---|---|---|
| `GET /api/admin/audit/orders` | `?status=<order_status>` | `order_id`, `order_number`, `order_status`, `buyer_username`, `farmer_username`, `crop_name`, `ordered_quantity_kg`, `loaded_quantity_kg`, `received_quantity_kg`, `settled_quantity_kg`, `total_amount_pkr`, `escrow_status`, `delivery_fee_pkr`, `fee_status`, `created_at`, `updated_at` |
| `GET /api/admin/audit/holdings` | `?status=<holding_status>` *(matches `escrow_status` or `fee_status`)* | `order_id`, `order_number`, `held_amount_pkr`, `escrow_status`, `escrow_release_tx_ref`, `escrow_released_at`, `fee_held_amount_pkr`, `fee_status`, `fee_release_tx_ref`, `fee_released_at` |
| `GET /api/admin/audit/decisions` | `?decision_type=<type>` | `id`, `officer_user_id`, `officer_username`, `decision_type`, `subject_type`, `subject_id`, `outcome`, `reason`, `settled_quantity_kg`, `created_at` |

---

## 4. Module 2: Changed Baseline Endpoints (Part B — Delivered-Quantity Settlement)

### 4.1 Endpoint 10: Confirm Pickup With Optional Loaded Quantity (`POST /api/logistics/orders/<id>/pickup`)
Extends `AG-API-INC3-003 §3.3` additively (`FR-QTY-001`, `FR-QTY-007`).

* **HTTP Method & Path**: `POST /api/logistics/orders/<int:order_id>/pickup`
* **Optional JSON Body Fields**:
  * `loaded_quantity_kg` (number, optional): When provided (non-`None`), validated as a finite positive number (`not isinstance(val, bool) and isinstance(val, (int, float)) and math.isfinite(val) and val > 0`); otherwise returns `400 Bad Request` `"Loaded quantity must be a valid amount."`. When omitted or `null`, `deliveries.loaded_quantity_kg` remains `NULL` (settlement defaults to listed quantity per D4).
  * `loaded_evidence_ref` (string, optional): Free-text reference (e.g., weighbridge slip number / note), stored trimmed on `deliveries.loaded_evidence_ref` (`NULL` if omitted/blank).
* **Guard Order**: Auth (`401`) → Role `transporter` (`403` `"Access denied."`) → Assignment/order lookup (`404` `"Order not found."` missing/other transporter; `409` `"Order cannot be picked up in current status."` unclaimed/non-`Escrow_Funded`) → `loaded_quantity_kg` validity (`400` `"Loaded quantity must be a valid amount."`).
* **Success (`200 OK`) — Additive Keys**:
  ```json
  {
    "success": true,
    "data": {
      "order_id": 8941,
      "order_status": "In_Transit",
      "picked_up_at": "2026-12-07T10:00:00Z",
      "loaded_quantity_kg": 3300.0,
      "loaded_evidence_ref": "WB-2026-441"
    }
  }
  ```
  *(Legacy pickup without body returns `"loaded_quantity_kg": null`, `"loaded_evidence_ref": null`.)*

---

### 4.2 Endpoint 11: Confirm Delivery With Optional Received Quantity (`POST /api/orders/<id>/confirm-delivery`)
Extends `AG-API-INC4-001 §4.2` (`FR-QTY-002`–`007`).

* **HTTP Method & Path**: `POST /api/orders/<int:order_id>/confirm-delivery`
* **Optional JSON Body Field**: `{ "received_quantity_kg": <number> }` (`null` or omitted executes the legacy full-settlement path).

#### Pinned Guard Order
1. **Authentication** → `401 Unauthorized` (`"Authentication required. Please log in."`)
2. **Role** (`g.role == "buyer"`) → `403 Forbidden` (`"Access denied."`)
3. **Order exists & owned by caller** (`buyer_id == g.buyer_id`) → `404 Not Found` (`"Order not found."`)
4. **State == `'Delivered'`** → `400 Bad Request` (`"Order cannot be confirmed in current status."`, `backend/services/order_service.py:241`)
5. **Received quantity validity** *(when `received_quantity_kg` is present and not `None`)* → non-bool positive finite number, else `400 Bad Request` (`"Received quantity must be a valid amount."`)

#### Three Execution Paths (Inside One `BEGIN IMMEDIATE` Transaction)
1. **Legacy Path (`received_quantity_kg` omitted or `null`, `FR-QTY-007`)**: Identical to Increment 4 (`release_escrow` + `release_delivery_fee`, `order_status: "Completed"`, `escrow_status: "RELEASED"`, `received_quantity_kg: null`, `settled_quantity_kg: null`).
2. **Within Tolerance (`|received - loaded| / loaded <= 0.03`, `FR-QTY-003`, `FR-QTY-006`)**:
   * `settled_quantity_kg = min(received_quantity_kg, listed_quantity_kg)`
   * `settle_escrow_partial(conn, order_id, release_amount_pkr, "buyer_confirmation")` (`escrow_status -> "SETTLED"`, farmer credited `settled × price`, buyer refunded `held - release`)
   * `release_delivery_fee(conn, order_id, trigger="buyer_confirmation")` (fee released whole)
   * `order_status -> "Completed"`, preserving transporter `delivered_at`
   * **Response (`200 OK`)**:
     ```json
     {
       "success": true,
       "message": "Delivery confirmed and escrow funds released to farmer.",
       "data": {
         "order_id": 8941,
         "order_number": "ORD-2026-8941",
         "order_status": "Completed",
         "escrow_status": "SETTLED",
         "delivered_at": "2026-12-07T14:30:00Z",
         "received_quantity_kg": 3250.0,
         "settled_quantity_kg": 3250.0,
         "released_amount_pkr": 178750.0,
         "refunded_amount_pkr": 4763.55,
         "release_tx_ref": "TRIGGER:buyer_confirmation;REF:TX-8941-SETTLE",
         "refund_tx_ref": "TRIGGER:buyer_confirmation;REF:TX-8941-REFUND",
         "delivery_fee_pkr": 5000.0,
         "fee_status": "RELEASED",
         "fee_release_tx_ref": "TRIGGER:buyer_confirmation;REF:TX-8941-FEE"
       }
     }
     ```
3. **Out of Tolerance (`|received - loaded| / loaded > 0.03`, `FR-QTY-004`)**:
   * Zero wallet movement; `orders.received_quantity_kg` stored (`settled_quantity_kg` stays `NULL`); `orders.order_status -> "Disputed"`; `escrow_holdings.escrow_status -> "DISPUTED"`; `delivery_fee_holdings.fee_status -> "DISPUTED"` (when fee holding exists).
   * **Response (`200 OK` — Pinned Auto-Dispute Transition)**:
     ```json
     {
       "success": true,
       "message": "Received quantity differs from the loaded quantity by more than the allowed tolerance. The order has been placed in dispute for platform review.",
       "data": {
         "order_id": 8941,
         "order_number": "ORD-2026-8941",
         "order_status": "Disputed",
         "escrow_status": "DISPUTED",
         "fee_status": "DISPUTED",
         "delivered_at": "2026-12-07T14:30:00Z",
         "received_quantity_kg": 2000.0,
         "settled_quantity_kg": null
       }
     }
     ```

---

### 4.3 Additive Quantity Visibility on Existing Order / Delivery Lists & Preserved Seams
* **Order & Delivery Serializers**: `GET /api/orders/buyer`, `GET /api/orders/farmer`, `GET /api/logistics/assigned`, and `GET /api/logistics/orders/<id>` additively expose `loaded_quantity_kg`, `loaded_evidence_ref`, `received_quantity_kg`, and `settled_quantity_kg` (`null` when unrecorded) so buyers/farmers/admins see attested and settled quantities (`Plan §8`).
* **Preserved Endpoints**: `GET /api/compliance/verifications`, `POST /api/compliance/verifications/<id>/approve|reject`, `GET /dashboard/compliance`, `POST /api/orders`, `POST /api/orders/<id>/delivery-fee`, `POST /api/orders/<id>/cancel`, `POST /api/orders/<id>/dispute`, `GET /api/transporter/wallet`, and `POST /api/auth/register` remain unchanged in behaviour.

---

## 5. Master Role × Permission Matrix

| Endpoint / Dashboard Route | Farmer | B2B Buyer | Transporter | Agronomist | Platform Admin (`compliance_officer`) | Public / Anon |
|---|---|---|---|---|---|---|
| `GET /api/admin/disputes` | `403` | `403` | `403` | `403` | `200` / `400` | `401` |
| `POST /api/admin/disputes/<id>/adjudicate` | `403` | `403` | `403` | `403` | `200` / `400` / `404` | `401` |
| `GET /api/admin/users` | `403` | `403` | `403` | `403` | `200` / `400` | `401` |
| `POST /api/admin/users/<id>/suspend` | `403` | `403` | `403` | `403` | `200` / `400` / `404` | `401` |
| `POST /api/admin/users/<id>/reinstate` | `403` | `403` | `403` | `403` | `200` / `404` | `401` |
| `POST /api/admin/users` | `403` | `403` | `403` | `403` | `201` / `400` / `409` | `401` |
| `GET /api/admin/audit/orders\|holdings\|decisions` | `403` | `403` | `403` | `403` | `200` / `400` *(GET only; `405` mutations)* | `401` |
| `GET /dashboard/compliance/*` *(disputes / users / audit)* | `403` | `403` | `403` | `403` | `200` | `401` |
| `POST /api/logistics/orders/<id>/pickup` *(+ `loaded_quantity_kg`)* | `403` | `403` | `200` / `400` / `404` / `409` | `403` | `403` | `401` |
| `POST /api/orders/<id>/confirm-delivery` *(+ `received_quantity_kg`)* | `403` | `200` *(Completed or Disputed)* / `400` / `404` | `403` | `403` | `403` | `401` |

---

## 6. Traceability Matrix (Contracts to SRS & Test Suite)

| Endpoint / Route | Method | Governing SRS (`AG-SRS-INC5-001`) | V-Model Test Binding (`Plan §9`) |
|---|---|---|---|
| `/api/admin/*` *(RBAC & guard suite)* | `GET`/`POST` | `FR-ADM-010` | `backend/test_admin_portal.py::TC-ADM-01` |
| `/api/admin/disputes` | `GET` | `FR-ADM-002`, `FR-ADM-010` | `backend/test_admin_portal.py::TC-ADM-02` |
| `/api/admin/disputes/<order_id>/adjudicate` | `POST` | `FR-ADM-001`, `FR-ADM-003`, `FR-ADM-004`, `FR-ADM-005`, `FR-QTY-005`, `FR-QTY-006` | `backend/test_admin_portal.py::TC-ADM-03..06, TC-ADM-12`; `backend/test_delivered_quantity.py::TC-QTY-06, TC-QTY-10` |
| `/api/admin/users` & `/suspend` & `/reinstate` | `GET`/`POST` | `FR-ADM-001`, `FR-ADM-006`, `FR-ADM-007`, `FR-ADM-008` | `backend/test_admin_portal.py::TC-ADM-07..09, TC-ADM-12` |
| `/api/admin/audit/orders\|holdings\|decisions` | `GET` | `FR-ADM-009`, `FR-ADM-010` | `backend/test_admin_portal.py::TC-ADM-10, TC-ADM-11` |
| `/api/logistics/orders/<id>/pickup` | `POST` | `FR-QTY-001`, `FR-QTY-007` | `backend/test_delivered_quantity.py::TC-QTY-01, TC-QTY-02, TC-QTY-08` |
| `/api/orders/<id>/confirm-delivery` | `POST` | `FR-QTY-002`, `FR-QTY-003`, `FR-QTY-004`, `FR-QTY-006`, `FR-QTY-007` | `backend/test_delivered_quantity.py::TC-QTY-01, TC-QTY-03..05, TC-QTY-07..09` |

---

## 7. Open Reconciliations & Owner Rulings Recorded

| # | Topic | Status | Resolution Applied in This Contract |
|---|---|---|---|
| **1** | **`escrow_holdings.escrow_status` `'SETTLED'` vs. Migration `002` `CHECK` Constraint** | **RESOLVED (identified in Phase 0 drafting; ratified by owner at Phase 0 audit, 2026-12-07)** | The conflict (`002_increment_2_marketplace_escrow_telemetry.sql:93` checks `('HELD', 'RELEASED', 'REFUNDED', 'DISPUTED')` while Plan §7 specifies `holding -> SETTLED`) was identified by the contracts author during Phase 0 drafting; the Migration `009` table-recreation approach expanding that `CHECK` constraint without altering any column definitions (`Plan §6`) was ratified by the owner at the Phase 0 audit (2026-12-07); and the DDL was executed clean by the auditor against a schema-v7 database, with pre-existing holding rows preserved and `PRAGMA foreign_key_check` clean. |

---

## 8. Revision History & Verification Sign-Off Block

### 8.1 Revision History

| Version | Date | Author | Description of Changes |
|---|---|---|---|
| **v1.0** | 2026-12-07 | Iqra Fayaz (Architect) & Manahil Sohail (RE) | Initial formal release of Increment 5 API Contracts Delta (`AG-API-INC5-001`) pinning all 9 Part A `/api/admin/*` routes, Part B pickup/confirm-delivery quantity & tolerance extensions, `settle_at_quantity` adjudication ruling, guard orders, verbatim pinned + code-grepped error strings, and scratch-tested Migrations `008` and `009` DDL (including `escrow_status` `'SETTLED'` table rebuild). |

### 8.2 Verification & Validation Sign-Off Block

```
================================================================================
AGRI-GRID SOFTWARE ENGINEERING V&V ACCEPTANCE GATE
Stage: Increment 5 Phase 0 Contracts Deliverable
Document ID: AG-API-INC5-001 v1.0
================================================================================

[X] Software Architect & API Designer:
    Name:      Iqra Fayaz
    Role:      System Architect & API Contracts Author
    Signature: I. Fayaz
    Date:      2026-12-07
    Status:    CONTRACTS COMPLETE — SUBMITTED FOR REVIEW

[X] Lead Requirements Engineer:
    Name:      Manahil Sohail
    Role:      Requirements Engineering Track Lead
    Signature: M. Sohail
    Date:      2026-12-07
    Status:    TRACEABILITY VERIFIED AGAINST AG-SRS-INC5-001 v1.0

[ ] Scrum Master & Core Backend Engineer:
    Name:      Ameer Muawiyah
    Role:      Project Manager, Scrum Master & Core Backend Engineer
    Signature: __________________________________
    Date:      __________________________________
    Status:    PENDING REVIEW & APPROVAL
================================================================================
```

*End of Increment 5 API Contracts Delta — Document ID: AG-API-INC5-001 v1.0*
