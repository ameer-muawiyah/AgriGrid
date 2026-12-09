# API & JSON Payload Contracts Delta
## Increment 4: Transporter Payments (Buyer-Paid Delivery Fees, Separate Fee Escrow & Transporter Wallets)

| Field | Value |
|---|---|
| **Project Name** | Agri-Grid: Smart Agriculture & Food Security Ecosystem |
| **Document ID** | `AG-API-INC4-001` |
| **Version** | 1.0 (Increment 4 API Contracts Delta — Phase 0 Deliverable) |
| **Prepared By** | Iqra Fayaz (Software Architect & API Designer) & Manahil Sohail (Requirements Engineering Track Lead) |
| **Reviewed By** | Ameer Muawiyah (Scrum Master + Core Backend Engineer) |
| **Date** | 2026-12-06 |
| **Baseline Source** | `AG-SRS-INC4-001 v1.0`, `AG-PLAN-PAY-001 v1.0`, `4_Increment_4_Payments_Decision_Note.md` |
| **Prior Baseline Reference** | `AG-API-INC1-003 v1.0`, `AG-API-INC2-003 v1.2`, `AG-API-INC3-003 v1.1` (`Documentation/Increment_3_API_Contracts_Delta.md`) |
| **Primary Location** | `./Documentation/Increment_4_API_Contracts_Delta.md` |

---

## Table of Contents

1. [Overview & Delta Specification Scope](#1-overview--delta-specification-scope)
2. [Global Architectural Standards, Policy Constants & Pinned Error Strings](#2-global-architectural-standards-policy-constants--pinned-error-strings)
   - 2.1 [Pinned Rate-Card Policy Constants & Floor Formula](#21-pinned-rate-card-policy-constants--floor-formula)
   - 2.2 [Transaction Reference Format & Settlement Invariants](#22-transaction-reference-format--settlement-invariants)
   - 2.3 [Zero-Trust Identity & Ownership Boundaries](#23-zero-trust-identity--ownership-boundaries)
   - 2.4 [Pinned Error String Catalogue](#24-pinned-error-string-catalogue)
3. [Module 1: New Transporter Payments Endpoints](#3-module-1-new-transporter-payments-endpoints)
   - 3.1 [Endpoint 1: Delivery-Fee Quote (`POST /api/orders/delivery-fee-quote`)](#31-endpoint-1-delivery-fee-quote-post-apiordersdelivery-fee-quote)
   - 3.2 [Endpoint 2: Raise / First-Post Delivery Fee (`POST /api/orders/<id>/delivery-fee`)](#32-endpoint-2-raise--first-post-delivery-fee-post-apiordersiddelivery-fee)
   - 3.3 [Endpoint 3: Transporter Wallet Balance (`GET /api/transporter/wallet`)](#33-endpoint-3-transporter-wallet-balance-get-apitransporterwallet)
4. [Module 2: Additive Baseline Endpoint & Serializer Extensions](#4-module-2-additive-baseline-endpoint--serializer-extensions)
   - 4.1 [Endpoint 4: B2B Procurement Checkout (`POST /api/orders`)](#41-endpoint-4-b2b-procurement-checkout-post-apiorders)
   - 4.2 [Endpoint 5: Delivery Confirmation & Split Settlement (`POST /api/orders/<id>/confirm-delivery`)](#42-endpoint-5-delivery-confirmation--split-settlement-post-apiordersidconfirm-delivery)
   - 4.3 [Endpoint 6: Order Cancellation & Dual Refund (`POST /api/orders/<id>/cancel`)](#43-endpoint-6-order-cancellation--dual-refund-post-apiordersidcancel)
   - 4.4 [Endpoint 7: Order Dispute Flagging & Dual Freeze (`POST /api/orders/<id>/dispute`)](#44-endpoint-7-order-dispute-flagging--dual-freeze-post-apiordersiddispute)
   - 4.5 [Endpoints 8–11: List Serializers (`GET /api/logistics/jobs`, `GET /api/logistics/assigned`, `GET /api/orders/buyer`, `GET /api/orders/farmer`)](#45-endpoints-811-list-serializers-get-apilogisticsjobs-get-apilogisticsassigned-get-apiordersbuyer-get-apiordersfarmer)
   - 4.6 [Unchanged Endpoints Confirmed Intact](#46-unchanged-endpoints-confirmed-intact)
5. [Master Role × Permission Matrix](#5-master-role--permission-matrix)
6. [Traceability Matrix (Contracts to SRS & Test Suite)](#6-traceability-matrix-contracts-to-srs--test-suite)
7. [Settled Design Resolutions & Policy Notes](#7-settled-design-resolutions--policy-notes)
8. [Revision History & Verification Sign-Off Block](#8-revision-history--verification-sign-off-block)

---

## 1. Overview & Delta Specification Scope

This document defines the formal **Increment 4 API Contracts Delta (`AG-API-INC4-001 v1.0`)**, pinning the exact HTTP routes, role-based access rules, guard ordering, JSON request/response envelopes, additive serializer fields, transaction references, policy constants, and error strings between the **Frontend Presentation Layer** and the **Flask/SQLite Backend Engine** (`backend/orders.py`, `backend/wallet.py`, `backend/services/payments_service.py`, `backend/services/order_service.py`, `backend/services/logistics_service.py`, `backend/app.py`).

### Relationship to Baseline Contracts (`AG-API-INC1-003 v1.0`, `AG-API-INC2-003 v1.2` & `AG-API-INC3-003 v1.1`)
* **New Endpoints**: `POST /api/orders/delivery-fee-quote`, `POST /api/orders/<id>/delivery-fee`, and `GET /api/transporter/wallet`.
* **Additive Baseline Extensions Only**: `POST /api/orders`, `POST /api/orders/<id>/confirm-delivery`, `POST /api/orders/<id>/cancel`, `POST /api/orders/<id>/dispute`, `GET /api/logistics/jobs`, `GET /api/logistics/assigned`, `GET /api/orders/buyer`, and `GET /api/orders/farmer` gain strictly additive fee keys (`delivery_fee_pkr`, `fee_status`, `delivery_fee_floor_pkr`, `fee_release_tx_ref` as scoped per endpoint) without modifying existing crop-money field names, types, statuses, or error strings.
* **Legacy Path Preservation (`FR-PAY-008`, Q3 Ruling)**: `delivery_fee_pkr` is **optional at the API** on `POST /api/orders`. Omitting `delivery_fee_pkr` (or passing `null`) executes the unchanged Increment 2/3 path: zero rows are created in `delivery_fee_holdings`, no fee is debited, credited, or refunded, and downstream fee keys remain `null`.
* **Untouched Money Core**: `backend/services/escrow_service.py` receives zero changes; `orders.total_amount_pkr` and `escrow_holdings.held_amount_pkr` continue to represent crop proceeds exclusively.

---

## 2. Global Architectural Standards, Policy Constants & Pinned Error Strings

### 2.1 Pinned Rate-Card Policy Constants & Floor Formula
All delivery-fee floor policy constants live exclusively in `backend/services/payments_service.py` (never in the frontend):

| Constant | Value | Meaning |
|---|---:|---|
| `RATE_PKR_PER_TONNE_KM` | `30` | PKR per tonne-kilometre |
| `MIN_FEE_PKR` | `2500` | Flat minimum fee (PKR); sole floor when buyer warehouse GPS is missing |

**Floor Formula (`Plan §4.4`, owner-pinned 2026-12-06):**
```text
distance_km   = haversine(listing GPS, calling buyer warehouse GPS), Earth radius = 6371.0 km
                (computed unrounded; quote responses report distance_km rounded to 3 decimal places)
tonnes        = quantity_kg / 1000
floor_fee_pkr = max(MIN_FEE_PKR, ceil(distance_km × (quantity_kg / 1000) × RATE_PKR_PER_TONNE_KM))
```
* **Distance Basis (`floor_basis: "distance"`)**: When both `buyers.warehouse_gps_latitude` and `buyers.warehouse_gps_longitude` are non-NULL (note `listings.gps_latitude` and `listings.gps_longitude` are `NOT NULL` by schema).
* **Flat Minimum Basis (`floor_basis: "flat_minimum"`)**: When either warehouse coordinate (`warehouse_gps_latitude` or `warehouse_gps_longitude`) is `NULL`, `distance_km` is `null` and `floor_fee_pkr` evaluates to `MIN_FEE_PKR` (`2500`).
* **Advisory Quote vs. Enforced Checkout/Raise**: The quote endpoint is advisory only; `POST /api/orders` and `POST /api/orders/<id>/delivery-fee` always recompute the floor from persisted coordinates and quantity inside their `BEGIN IMMEDIATE` transactions.

### 2.2 Transaction Reference Format & Settlement Invariants
* **Atomic Settlement Split**: All fee holds (`create_fee_holding`), releases (`release_delivery_fee`), refunds (`refund_delivery_fee`), and freezes (`freeze_delivery_fee`) execute inside the caller's `BEGIN IMMEDIATE` transaction in `order_service.py`.
* **Single Release Trigger (`D-INC3-01` Unchanged)**: Buyer confirmation (`POST /api/orders/<id>/confirm-delivery`) is the sole trigger that releases crop escrow and delivery fee holdings. No scheduler, timer, or `auto_timeout` path exists.
* **Pinned Transaction References**:
  * **Crop Release (unchanged)**: `TRIGGER:buyer_confirmation;REF:TX-<order_id>-SETTLE`
  * **Fee Release (pinned)**: `TRIGGER:buyer_confirmation;REF:TX-<order_id>-FEE`
  * **Fee Refund (pinned)**: `TRIGGER:<trigger>;REF:TX-<order_id>-FEE-REFUND` where `<trigger>` is the crop refund's trigger (`buyer_cancellation` or `farmer_cancellation`).
  * **Dispute Freeze**: `delivery_fee_holdings.fee_status` transitions to `'DISPUTED'` in place; `released_at` and `release_tx_ref` remain `NULL`, and zero money moves.

### 2.3 Zero-Trust Identity & Ownership Boundaries
* Buyer (`g.buyer_id`) and transporter (`g.user_id` resolved to `transporter_id` via `logistics_service._get_or_create_transporter_id` / `payments_service`) identities derive strictly from verified JWT claims (`@token_required`).
* Non-owner buyers attempting to raise/first-post a delivery fee receive unified `404 Not Found` (`"Order not found."`).
* Role mismatches on `/api/orders/delivery-fee-quote`, `/api/orders/<id>/delivery-fee`, and `/api/transporter/wallet` return `403 Forbidden` (`"Access denied."`).

### 2.4 Pinned Error String Catalogue
The following exact JSON error strings are pinned and must be returned verbatim:

| HTTP Status | Trigger Condition | Exact JSON Error String |
|:---:|---|---|
| `400 Bad Request` | `delivery_fee_pkr` is present (checkout or raise) but not a valid positive finite number (or bool/string) | `"Delivery fee must be a valid amount."` |
| `400 Bad Request` | `delivery_fee_pkr` < recomputed `floor_fee_pkr` (at checkout or raise) | `"Delivery fee is below the minimum for this delivery."` |
| `400 Bad Request` | Raise/first-post attempted when order is not `'Escrow_Funded'` or already has a `deliveries` row | `"Delivery fee can only be changed before a transporter claims the order."` |
| `400 Bad Request` | Raise attempted where `new_fee_pkr <= current_held_fee_pkr` (not a strict increase) | `"Delivery fee must be greater than the current posted fee."` |
| `400 Bad Request` | Reused unchanged: buyer wallet cannot cover `crop_total + delivery_fee_pkr` at checkout, or delta at raise | `"Insufficient wallet balance."` |
| `404 Not Found` | Reused unchanged: missing or deleted listing on `/api/orders/delivery-fee-quote` or checkout | `"Listing not found."` |
| `404 Not Found` | Reused unchanged: missing order or order not owned by calling buyer | `"Order not found."` |
| `403 Forbidden` | Reused unchanged: authenticated caller lacks required role | `"Access denied."` |
| `401 Unauthorized` | Reused unchanged: missing, invalid, or expired Bearer token | `"Authentication required. Please log in."` |

---

## 3. Module 1: New Transporter Payments Endpoints

### 3.1 Endpoint 1: Delivery-Fee Quote (`POST /api/orders/delivery-fee-quote`)
Computes an advisory route distance and minimum delivery fee floor for a listing using the listing's persisted GPS/quantity and the authenticated buyer's persisted warehouse GPS. Creates nothing and reserves nothing.

* **HTTP Method & Path**: `POST /api/orders/delivery-fee-quote`
* **Authentication**: Required (`Authorization: Bearer <buyer_jwt>`). Role must be `buyer`.
* **Traced Requirements**: `FR-PAY-002`, `NFR-SEC-001`.

#### Role × Outcome Matrix
| Caller Role | Target Listing State | Expected Status | Outcome Description |
|---|---|---|:---|
| B2B Buyer (`buyer`) | Listing exists & not deleted; buyer has warehouse GPS | `200 OK` | Returns `distance_km` (3 decimal places), `floor_fee_pkr` (int), `floor_basis: "distance"`. |
| B2B Buyer (`buyer`) | Listing exists & not deleted; buyer warehouse GPS has a `NULL` coordinate | `200 OK` | Returns `distance_km: null`, `floor_fee_pkr: 2500`, `floor_basis: "flat_minimum"`. |
| B2B Buyer (`buyer`) | Missing or deleted listing | `404 Not Found` | `"Listing not found."` |
| Farmer / Transporter / Other | Any | `403 Forbidden` | `"Access denied."` |
| Unauthenticated | Any | `401 Unauthorized` | `"Authentication required. Please log in."` |

#### Request Specification
* **Headers**: `Authorization: Bearer <buyer_jwt>`, `Content-Type: application/json`
* **Body Schema**:
  ```json
  {
    "listing_id": 1
  }
  ```

#### Response Payloads
##### Success (`200 OK`) — Distance Basis
```json
{
  "success": true,
  "data": {
    "distance_km": 38.42,
    "floor_fee_pkr": 5763,
    "floor_basis": "distance"
  }
}
```
##### Success (`200 OK`) — Flat Minimum Basis (`NULL` Buyer Warehouse GPS)
```json
{
  "success": true,
  "data": {
    "distance_km": null,
    "floor_fee_pkr": 2500,
    "floor_basis": "flat_minimum"
  }
}
```

##### Error Catalogue
* **`401 Unauthorized`**: `{ "success": false, "error": "Authentication required. Please log in." }`
* **`403 Forbidden`**: `{ "success": false, "error": "Access denied." }`
* **`404 Not Found` — Missing / Deleted Listing**:
  ```json
  { "success": false, "error": "Listing not found." }
  ```

---

### 3.2 Endpoint 2: Raise / First-Post Delivery Fee (`POST /api/orders/<id>/delivery-fee`)
Sets a delivery fee on an existing fee-less unclaimed `'Escrow_Funded'` order (first-posting) or strictly increases the existing held fee (`raise-only`), debiting only the difference (`new_fee_pkr - current_held_fee_pkr`) from the buyer's wallet and updating/inserting `delivery_fee_holdings` inside a single `BEGIN IMMEDIATE` transaction.

* **HTTP Method & Path**: `POST /api/orders/<id>/delivery-fee`
* **Authentication**: Required (`Authorization: Bearer <buyer_jwt>`). Role must be `buyer` and caller must own the order.
* **Traced Requirements**: `FR-PAY-003`, `NFR-SEC-001`, `NFR-SEC-003`.

#### Pinned Guard Evaluation Order
The controller and `payments_service.raise_delivery_fee` MUST evaluate guards in this exact order:
1. **Authentication** → `401 Unauthorized` (`"Authentication required. Please log in."`)
2. **Role** → `403 Forbidden` (`"Access denied."`)
3. **Order exists & caller's** → `404 Not Found` (`"Order not found."`)
4. **State / unclaimed** (`order_status == 'Escrow_Funded'` and no `deliveries` row) → `400 Bad Request` (`"Delivery fee can only be changed before a transporter claims the order."`)
5. **Fee validity** (present positive finite number, non-bool) → `400 Bad Request` (`"Delivery fee must be a valid amount."`)
6. **Floor** (`delivery_fee_pkr >= recomputed floor_fee_pkr`) → `400 Bad Request` (`"Delivery fee is below the minimum for this delivery."`)
7. **Increase** (when an existing fee holding exists, `delivery_fee_pkr > current_held_fee_pkr`) → `400 Bad Request` (`"Delivery fee must be greater than the current posted fee."`)
8. **Balance** (buyer wallet covers delta `delivery_fee_pkr - current_held_fee_pkr`) → `400 Bad Request` (`"Insufficient wallet balance."`)

#### Role × Outcome Matrix
| Caller Role & Identity | Order / Request Condition | Expected Status | Outcome Description |
|---|---|---:|---|
| Owner B2B Buyer (`buyer`) | `'Escrow_Funded'`, unclaimed, valid fee `>= floor` and `> current_held` (or first-post), wallet covers delta | `200 OK` | Delta debited from `buyer_wallets`; holding created or updated to `delivery_fee_pkr` (`fee_status = 'HELD'`). |
| Non-Owner Buyer / Missing Order | Any | `404 Not Found` | `"Order not found."` |
| Owner Buyer | Claimed (`deliveries` row exists) or status != `'Escrow_Funded'` | `400 Bad Request` | `"Delivery fee can only be changed before a transporter claims the order."` |
| Owner Buyer | Missing, boolean, string, NaN/Inf, `<= 0` `delivery_fee_pkr` | `400 Bad Request` | `"Delivery fee must be a valid amount."` |
| Owner Buyer | `delivery_fee_pkr < floor_fee_pkr` | `400 Bad Request` | `"Delivery fee is below the minimum for this delivery."` |
| Owner Buyer | `delivery_fee_pkr <= current_held_fee_pkr` | `400 Bad Request` | `"Delivery fee must be greater than the current posted fee."` |
| Owner Buyer | Wallet balance `< (delivery_fee_pkr - current_held_fee_pkr)` | `400 Bad Request` | `"Insufficient wallet balance."` |
| Farmer / Transporter / Other | Any | `403 Forbidden` | `"Access denied."` |
| Unauthenticated | Any | `401 Unauthorized` | `"Authentication required. Please log in."` |

#### Request Specification
* **Headers**: `Authorization: Bearer <buyer_jwt>`, `Content-Type: application/json`
* **URL Parameter**: `id` (integer, required): Target order primary key.
* **Body Schema**:
  ```json
  {
    "delivery_fee_pkr": 8000
  }
  ```

#### Response Payloads
##### Success (`200 OK`)
```json
{
  "success": true,
  "data": {
    "order_id": 8941,
    "order_number": "ORD-2026-8941",
    "delivery_fee_pkr": 8000.0,
    "delivery_fee_floor_pkr": 5763,
    "fee_status": "HELD",
    "remaining_wallet_balance_pkr": 267000.0
  }
}
```

##### Error Catalogue
* **`401 Unauthorized`**: `{ "success": false, "error": "Authentication required. Please log in." }`
* **`403 Forbidden`**: `{ "success": false, "error": "Access denied." }`
* **`404 Not Found`**: `{ "success": false, "error": "Order not found." }`
* **`400 Bad Request` — Claimed or Non-`Escrow_Funded` Order**:
  ```json
  { "success": false, "error": "Delivery fee can only be changed before a transporter claims the order." }
  ```
* **`400 Bad Request` — Invalid Amount**:
  ```json
  { "success": false, "error": "Delivery fee must be a valid amount." }
  ```
* **`400 Bad Request` — Below Computed Floor**:
  ```json
  { "success": false, "error": "Delivery fee is below the minimum for this delivery." }
  ```
* **`400 Bad Request` — Not a Strict Increase**:
  ```json
  { "success": false, "error": "Delivery fee must be greater than the current posted fee." }
  ```
* **`400 Bad Request` — Insufficient Balance**:
  ```json
  { "success": false, "error": "Insufficient wallet balance." }
  ```

---

### 3.3 Endpoint 3: Transporter Wallet Balance (`GET /api/transporter/wallet`)
Retrieves the current internal wallet balance for the authenticated transporter, mirroring `GET /api/farmer/wallet` (`backend/wallet.py`, registered in `backend/app.py`). If no wallet row exists yet for the resolved `transporter_id`, a `transporter_wallets` row is get-or-created at `0.00`.

* **HTTP Method & Path**: `GET /api/transporter/wallet`
* **Authentication**: Required (`Authorization: Bearer <transporter_jwt>`). Role must be `transporter`.
* **Traced Requirements**: `FR-PAY-007`, `NFR-SEC-001`.

#### Role × Outcome Matrix
| Caller Role | Expected Status | Outcome Description |
|---|:---:|---|
| Transporter (`transporter`) | `200 OK` | Returns `{ "balance_pkr": <float> }` (creating row at `0.00` on first read if absent). |
| Farmer / Buyer / Agronomist / Compliance | `403 Forbidden` | `"Access denied."` |
| Unauthenticated | `401 Unauthorized` | `"Authentication required. Please log in."` |

#### Response Payloads
##### Success (`200 OK`)
```json
{
  "success": true,
  "data": {
    "balance_pkr": 5000.0
  }
}
```
*(For a transporter who has not yet received a settlement credit, `balance_pkr` is `0.0`.)*

##### Error Catalogue
* **`401 Unauthorized`**: `{ "success": false, "error": "Authentication required. Please log in." }`
* **`403 Forbidden`**: `{ "success": false, "error": "Access denied." }`

---

## 4. Module 2: Additive Baseline Endpoint & Serializer Extensions

### 4.1 Endpoint 4: B2B Procurement Checkout (`POST /api/orders`)
**Additive Fee Extension (Extending `AG-API-INC2-003 §6.1`, `FR-PAY-001`, `FR-PAY-008`)**:
* **Optional Input Field**: `delivery_fee_pkr` (`number | null`, optional).
  * When omitted or `null` (**legacy path**): executes identically to Increment 2/3; zero rows inserted in `delivery_fee_holdings`; `remaining_wallet_balance_pkr` reflects crop total debit only; response `delivery_fee_pkr` is `null`.
  * When provided: validated as a positive finite number (else `400` `"Delivery fee must be a valid amount."`), checked `>= floor_fee_pkr` recomputed inside the `BEGIN IMMEDIATE` transaction (else `400` `"Delivery fee is below the minimum for this delivery."`), and checked against `buyer_wallets.balance_pkr >= total_amount_pkr + delivery_fee_pkr` (else `400` `"Insufficient wallet balance."`). Both crop total and fee are debited from `buyer_wallets`, and `delivery_fee_holdings` (`fee_status = 'HELD'`) is created alongside `escrow_holdings`.
* **Crop Total Insulation (`Plan §8` Invariant 2)**: `total_amount_pkr` remains the **crop total only**; `remaining_wallet_balance_pkr` reflects **both** debits (`crop total + delivery_fee_pkr`) when a fee is posted.
* **Additive Response Fields (`data`)**:
  * `delivery_fee_pkr`: posted fee (`float`) or `null` when omitted.
  * `delivery_fee_floor_pkr`: computed floor (`int`), **always present** on both fee and legacy checkouts.

#### Request Example (With Delivery Fee)
```json
{
  "listing_id": 1,
  "ordered_quantity_kg": 5000,
  "destination_warehouse": "Metro Central Hub, Industrial Area, Lahore",
  "max_temperature_celsius": 6.0,
  "delivery_fee_pkr": 5000.0
}
```

#### Success (`201 Created`) — With Delivery Fee
```json
{
  "success": true,
  "message": "Order created successfully. Escrow funds locked.",
  "data": {
    "order_id": 8941,
    "order_number": "ORD-2026-8941",
    "listing_id": 1,
    "ordered_quantity_kg": 5000.0,
    "total_amount_pkr": 225000.0,
    "order_status": "Escrow_Funded",
    "escrow_status": "HELD",
    "destination_warehouse": "Metro Central Hub, Industrial Area, Lahore",
    "max_temperature_celsius": 6.0,
    "remaining_wallet_balance_pkr": 270000.0,
    "created_at": "2026-12-06T09:00:00Z",
    "delivery_fee_pkr": 5000.0,
    "delivery_fee_floor_pkr": 2500
  }
}
```
*(When `delivery_fee_pkr` is omitted, `"delivery_fee_pkr": null`, `"delivery_fee_floor_pkr": <int>`, and `"remaining_wallet_balance_pkr": 275000.0`.)*

#### Additive Error Payloads (`400 Bad Request`)
* `{ "success": false, "error": "Delivery fee must be a valid amount." }`
* `{ "success": false, "error": "Delivery fee is below the minimum for this delivery." }`
* `{ "success": false, "error": "Insufficient wallet balance." }`

---

### 4.2 Endpoint 5: Delivery Confirmation & Split Settlement (`POST /api/orders/<id>/confirm-delivery`)
**Additive Split-Release Extension (Extending `AG-API-INC3-003 §5.1`, `FR-PAY-005`, `FR-PAY-008`)**:
* Precondition (`orders.order_status == 'Delivered'`), `delivered_at` preservation, and `release_escrow(conn, order_id, "buyer_confirmation")` to `farmer_wallets` remain identical.
* Immediately after crop release inside the same `BEGIN IMMEDIATE` transaction, `payments_service.release_delivery_fee(conn, order_id, "buyer_confirmation")` transitions `delivery_fee_holdings` from `'HELD'` to `'RELEASED'`, credits `transporter_wallets` for the `deliveries.transporter_id` assigned to the order, and stores `release_tx_ref = "TRIGGER:buyer_confirmation;REF:TX-<order_id>-FEE"`.
* **Legacy Path**: When no `delivery_fee_holdings` row exists for the order, `release_delivery_fee` is a safe no-op; the three additive fee keys return `null`.

#### Success (`200 OK`) — Fee Order
```json
{
  "success": true,
  "message": "Delivery confirmed and escrow funds released to farmer.",
  "data": {
    "order_id": 8941,
    "order_number": "ORD-2026-8941",
    "order_status": "Completed",
    "escrow_status": "RELEASED",
    "delivered_at": "2026-12-06T14:30:00Z",
    "release_tx_ref": "TRIGGER:buyer_confirmation;REF:TX-8941-SETTLE",
    "delivery_fee_pkr": 5000.0,
    "fee_status": "RELEASED",
    "fee_release_tx_ref": "TRIGGER:buyer_confirmation;REF:TX-8941-FEE"
  }
}
```
*(Legacy order without fee holding: `"delivery_fee_pkr": null`, `"fee_status": null`, `"fee_release_tx_ref": null`.)*

---

### 4.3 Endpoint 6: Order Cancellation & Dual Refund (`POST /api/orders/<id>/cancel`)
**Additive Dual-Refund Extension (Extending `AG-API-INC2-003 §6.3`, `FR-PAY-006`, `FR-PAY-008`)**:
* Precondition remains strictly `orders.order_status == 'Escrow_Funded'`.
* Immediately after `refund_escrow(conn, order_id, trigger)` inside the same `BEGIN IMMEDIATE` transaction, `payments_service.refund_delivery_fee(conn, order_id, trigger)` transitions any `'HELD'` fee holding to `'REFUNDED'`, refunds `held_amount_pkr` to `buyer_wallets`, and records `delivery_fee_holdings.release_tx_ref = "TRIGGER:<trigger>;REF:TX-<order_id>-FEE-REFUND"` (with `released_at` left `NULL`), where `<trigger>` matches the crop refund's trigger (`buyer_cancellation` or `farmer_cancellation`).

#### Success (`200 OK`) — Fee Order
```json
{
  "success": true,
  "message": "Order cancelled and escrow funds refunded to buyer.",
  "data": {
    "order_id": 8941,
    "order_number": "ORD-2026-8941",
    "order_status": "Cancelled",
    "escrow_status": "REFUNDED",
    "refunded_amount_pkr": 225000.0,
    "listing_id": 1,
    "listing_status": "Active",
    "delivery_fee_pkr": 5000.0,
    "fee_status": "REFUNDED"
  }
}
```
*(Legacy order without fee holding: `"delivery_fee_pkr": null`, `"fee_status": null`.)*

---

### 4.4 Endpoint 7: Order Dispute Flagging & Dual Freeze (`POST /api/orders/<id>/dispute`)
**Additive Dual-Freeze Extension (Extending `AG-API-INC3-003 §5.2`, `FR-PAY-006`, `FR-PAY-008`)**:
* Precondition (`orders.order_status IN ('Escrow_Funded', 'Delivered')`) and party boundary remain unchanged.
* Inside the same `BEGIN IMMEDIATE` transaction, `payments_service.freeze_delivery_fee(conn, order_id)` updates any fee holding to `fee_status = 'DISPUTED'`, keeping `released_at` and `release_tx_ref` `NULL` and moving zero funds.

#### Success (`200 OK`) — Fee Order
```json
{
  "success": true,
  "message": "Order flagged as disputed. Escrow funds frozen pending resolution.",
  "data": {
    "order_id": 8941,
    "order_number": "ORD-2026-8941",
    "order_status": "Disputed",
    "escrow_status": "DISPUTED",
    "fee_status": "DISPUTED"
  }
}
```
*(Legacy order without fee holding: `"fee_status": null`.)*

---

### 4.5 Endpoints 8–11: List Serializers (`GET /api/logistics/jobs`, `GET /api/logistics/assigned`, `GET /api/orders/buyer`, `GET /api/orders/farmer`)
**Additive Serializer Keys (`Plan §6.3`, `FR-PAY-004`, Q4 Ruling)**:
All four list endpoints perform a `LEFT JOIN delivery_fee_holdings dfh ON dfh.order_id = o.id` and project the exact two additive keys onto every list item (preserving all existing keys, ordering, and pagination envelopes):

| Additive Key | Type | Nullable | Value Semantics |
|---|---|:---:|---|
| `delivery_fee_pkr` | number | Yes | `float(dfh.held_amount_pkr)` when a `delivery_fee_holdings` row exists, else `null`. |
| `fee_status` | string | Yes | One of `'HELD'`, `'RELEASED'`, `'REFUNDED'`, `'DISPUTED'`, or `null` when no fee holding exists. |

#### Example Open Job Item (`GET /api/logistics/jobs`)
```json
{
  "order_id": 8941,
  "order_number": "ORD-2026-8941",
  "crop_name": "Wheat",
  "ordered_quantity_kg": 5000.0,
  "destination_warehouse": "Metro Central Hub, Industrial Area, Lahore",
  "warehouse_gps_latitude": 31.5204,
  "warehouse_gps_longitude": 74.3587,
  "max_temperature_celsius": 6.0,
  "farmer_name": "tahir_farmer",
  "created_at": "2026-12-06T09:00:00Z",
  "delivery_fee_pkr": 5000.0,
  "fee_status": "HELD"
}
```

*(The same two keys — `"delivery_fee_pkr"` and `"fee_status"`, both `null` for legacy orders without a fee holding — are appended to each item in `GET /api/logistics/assigned`, `GET /api/orders/buyer`, and `GET /api/orders/farmer`.)*

---

### 4.6 Unchanged Endpoints Confirmed Intact (`Plan §1.2, §3, §13.2`)
| Endpoint / Service | Status | Notes |
|---|---|---|
| `GET /api/marketplace` & catalog endpoints | **Unchanged** | Public catalog stays buyer-agnostic (Q5 ruling). |
| `POST /api/logistics/orders/<id>/claim`, `/pickup`, `/deliver`, `/temperature` | **Unchanged** | Delivery lifecycle, verification gate, and cold-chain endpoints untouched. |
| `GET /api/farmer/wallet` | **Unchanged** | Remains farmer-only; `payments_service` credits `transporter_wallets` without modifying `escrow_service.py`. |
| `escrow_service.py` | **Unchanged** | Empty diff verified across every phase boundary. |

---

## 5. Master Role × Permission Matrix

Authoritative HTTP status matrix aligned with `AG-PLAN-PAY-001 §6.5` (new and changed operations only; all unmodified rows remain per `AG-API-INC3-003 §7`):

| Endpoint / Operation | Farmer | B2B Buyer | Transporter | Agronomist | Compliance | Public / Anon |
|---|---|---|---|---|---|---|
| `POST /api/orders/delivery-fee-quote` | `403` | `200` / `404` | `403` | `403` | `403` | `401` |
| `POST /api/orders` *(optional `delivery_fee_pkr`)* | `403` | `201` / `400` / `404` | `403` | `403` | `403` | `401` |
| `POST /api/orders/<id>/delivery-fee` | `403` | `200` *(owner, unclaimed)* / `400` / `404` | `403` | `403` | `403` | `401` |
| `GET /api/transporter/wallet` | `403` | `403` | `200` *(own balance)* | `403` | `403` | `401` |
| `POST /api/orders/<id>/confirm-delivery` *(+ fee keys)* | `403` | `200` *(Delivered only)* / `400` / `404` | `403` | `403` | `403` | `401` |
| `POST /api/orders/<id>/cancel` *(+ fee keys)* | `200` *(party, Escrow_Funded)* / `400` / `404` | `200` *(owner, Escrow_Funded)* / `400` / `404` | `403` | `403` | `403` | `401` |
| `POST /api/orders/<id>/dispute` *(+ `fee_status`)* | `200` *(party, Escrow_Funded/Delivered)* / `400` / `404` | `200` *(owner, Escrow_Funded/Delivered)* / `400` / `404` | `403` | `403` | `403` | `401` |
| `GET /api/logistics/jobs` & `/assigned` *(+ fee keys)* | `403` | `403` | `200` | `403` | `403` | `401` |
| `GET /api/orders/buyer` *(+ fee keys)* | `403` | `200` *(own orders)* | `403` | `403` | `403` | `401` |
| `GET /api/orders/farmer` *(+ fee keys)* | `200` *(own orders)* | `403` | `403` | `403` | `403` | `401` |

---

## 6. Traceability Matrix (Contracts to SRS & Test Suite)

| Endpoint / Route | HTTP Method | Governing SRS (`AG-SRS-INC4-001`) | V-Model Test Binding (`Plan §10.2`) |
|---|---|---|---|
| `/api/orders/delivery-fee-quote` | `POST` | `FR-PAY-002` | `backend/test_transporter_payments.py::TC-PAY-01, TC-PAY-02` |
| `/api/orders` *(with / without fee)* | `POST` | `FR-PAY-001`, `FR-PAY-008` | `backend/test_transporter_payments.py::TC-PAY-03, TC-PAY-04, TC-PAY-07` |
| `/api/orders/<id>/delivery-fee` | `POST` | `FR-PAY-003` | `backend/test_transporter_payments.py::TC-PAY-05` |
| `/api/transporter/wallet` | `GET` | `FR-PAY-007` | `backend/test_transporter_payments.py::TC-PAY-06, TC-PAY-10` |
| `/api/orders/<id>/confirm-delivery` | `POST` | `FR-PAY-005`, `FR-PAY-007`, `FR-PAY-008` | `backend/test_transporter_payments.py::TC-PAY-06, TC-PAY-07` |
| `/api/orders/<id>/cancel` | `POST` | `FR-PAY-006`, `FR-PAY-008` | `backend/test_transporter_payments.py::TC-PAY-07, TC-PAY-08` |
| `/api/orders/<id>/dispute` | `POST` | `FR-PAY-006`, `FR-PAY-008` | `backend/test_transporter_payments.py::TC-PAY-09` |
| `/api/logistics/jobs`, `/api/logistics/assigned`, `/api/orders/buyer`, `/api/orders/farmer` | `GET` | `FR-PAY-004` | `backend/test_transporter_payments.py::TC-PAY-10` |

---

## 7. Settled Design Resolutions & Policy Notes

1. **Fee-Optional Checkout Contract (`Plan §4.1, §13.2 Q3`)**: `delivery_fee_pkr` is optional on `POST /api/orders` so existing Increment 2/3 test suites remain unmodified (`148 / 148` baseline intact); the marketplace checkout form enforces fee entry at the UI layer, and `POST /api/orders/<id>/delivery-fee` supports first-posting on unclaimed fee-less orders.
2. **Farmer Visibility (`Plan §13.2 Q4`)**: `delivery_fee_pkr` and `fee_status` are returned symmetrically on `GET /api/orders/farmer` and `GET /api/orders/buyer`.
3. **Separate Quote Endpoint (`Plan §13.2 Q5`)**: `POST /api/orders/delivery-fee-quote` stays decoupled from marketplace catalog routes because the floor depends on the authenticated buyer's warehouse GPS.
4. **Prompt Pinning Precedence (Task P0.3)**: Exact error strings, 8-step raise guard sequence, policy constants (`RATE_PKR_PER_TONNE_KM = 30`, `MIN_FEE_PKR = 2500`), and transaction references (`TRIGGER:buyer_confirmation;REF:TX-<order_id>-FEE`, `TRIGGER:<trigger>;REF:TX-<order_id>-FEE-REFUND`) pinned in this document govern Phase 1–4 implementation verbatim.

---

## 8. Revision History & Verification Sign-Off Block

### 8.1 Revision History

| Version | Date | Author | Description of Changes |
|---|---|---|---|
| **v1.0** | 2026-12-06 | Iqra Fayaz (Architect) & Manahil Sohail (RE Track Lead) | Initial formal release of Increment 4 API Contracts Delta (`AG-API-INC4-001`) pinning rate-card constants (`RATE_PKR_PER_TONNE_KM = 30`, `MIN_FEE_PKR = 2500`), floor formula, transaction reference strings, all 8 pinned error strings, 8-step raise guard order, 3 new endpoints (`/api/orders/delivery-fee-quote`, `/api/orders/<id>/delivery-fee`, `/api/transporter/wallet`), additive extensions on checkout/confirm/cancel/dispute and all four list serializers, permission matrix, and `FR-PAY-001`–`008` / `TC-PAY-01`–`10` traceability. |

### 8.2 Verification & Validation Sign-Off Block

```
================================================================================
AGRI-GRID SOFTWARE ENGINEERING V&V ACCEPTANCE GATE
Stage: Increment 4 Phase 0 Contracts Deliverable
Document ID: AG-API-INC4-001 v1.0
================================================================================

[X] Software Architect & API Designer:
    Name:      Iqra Fayaz
    Role:      System Architect & API Contracts Author
    Signature: I. Fayaz
    Date:      2026-12-06
    Status:    CONTRACTS COMPLETE — SUBMITTED FOR REVIEW

[X] Lead Requirements Engineer:
    Name:      Manahil Sohail
    Role:      Requirements Engineering Track Lead
    Signature: M. Sohail
    Date:      2026-12-06
    Status:    TRACEABILITY VERIFIED AGAINST AG-SRS-INC4-001 v1.0

[ ] Scrum Master & Core Backend Engineer:
    Name:      Ameer Muawiyah
    Role:      Project Manager, Scrum Master & Core Backend Engineer
    Signature: __________________________________
    Date:      __________________________________
    Status:    PENDING REVIEW & APPROVAL
================================================================================
```

*End of Increment 4 API Contracts Delta — Document ID: AG-API-INC4-001 v1.0*
