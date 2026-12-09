# API & JSON Payload Contracts Delta
## Increment 3: Physical Bridge (Logistics & Cold-Chain)

| Field | Value |
|---|---|
| **Project Name** | Agri-Grid: Smart Agriculture & Food Security Ecosystem |
| **Document ID** | `AG-API-INC3-003` |
| **Version** | 1.1 (Increment 3 API Contracts Delta — Updated for Amendment A1 / D-INC3-02) |
| **Prepared By** | Iqra Fayaz (Software Architect & API Designer — author of Increment 1 & 2 API Contracts) & Manahil Sohail (RE Track Lead) |
| **Reviewed By** | Ameer Muawiyah (Scrum Master + Core Backend Engineer) |
| **Date** | 2026-12-05 |
| **Baseline Source** | `AG-SRS-INC3-001 v1.1`, `0_Increment_3_Master_Plan.md v1.0` + `Amendment A1 (D-INC3-02)`, Phase 0 Telemetry Decision Note (`2026-12-05`) |
| **Prior Baseline Reference** | `AG-API-INC1-003 v1.0` (`3_Farmer_API_Contracts.md`), `AG-API-INC2-003 v1.2` (`Increment_2_API_Contracts_Delta.md`) |
| **Primary Location** | `./Documentation/Increment_3_API_Contracts_Delta.md` |

---

## Table of Contents

1. [Overview & Delta Specification Scope](#1-overview--delta-specification-scope)
2. [Global Architectural Standards & Pinned Error Strings](#2-global-architectural-standards--pinned-error-strings)
   - 2.1 [Zero-Trust Identity & Unchanged JWT Claims](#21-zero-trust-identity--unchanged-jwt-claims)
   - 2.2 [Universal List Envelope Standard](#22-universal-list-envelope-standard)
   - 2.3 [403 vs Unified 404 Anti-Enumeration Doctrine](#23-403-vs-unified-404-anti-enumeration-doctrine)
   - 2.4 [Atomic Custody Transitions & Dormant Auto-Release Seam](#24-atomic-custody-transitions--dormant-auto-release-seam)
   - 2.5 [Pinned Error String Catalogue](#25-pinned-error-string-catalogue)
3. [Module 1: Logistics & Delivery Tracking Endpoints (`/api/logistics/*`)](#3-module-1-logistics--delivery-tracking-endpoints-apilogistics)
   - 3.1 [Endpoint 1: Open Delivery Jobs (`GET /api/logistics/jobs`)](#31-endpoint-1-open-delivery-jobs-get-apilogisticsjobs)
   - 3.2 [Endpoint 2: Claim Open Job (`POST /api/logistics/orders/<id>/claim`)](#32-endpoint-2-claim-open-job-post-apilogisticsordersidclaim)
   - 3.3 [Endpoint 3: Confirm Pickup (`POST /api/logistics/orders/<id>/pickup`)](#33-endpoint-3-confirm-pickup-post-apilogisticsordersidpickup)
   - 3.4 [Endpoint 4: Confirm Proof of Delivery (`POST /api/logistics/orders/<id>/deliver`)](#34-endpoint-4-confirm-proof-of-delivery-post-apilogisticsordersiddeliver)
   - 3.5 [Endpoint 5: Transporter Assigned Deliveries (`GET /api/logistics/assigned`)](#35-endpoint-5-transporter-assigned-deliveries-get-apilogisticsassigned)
   - 3.6 [Endpoint 6: Order Delivery Detail (`GET /api/logistics/orders/<id>`)](#36-endpoint-6-order-delivery-detail-get-apilogisticsordersid)
4. [Module 2: Cold-Chain Temperature Monitoring Endpoints](#4-module-2-cold-chain-temperature-monitoring-endpoints)
   - 4.1 [Endpoint 7: Log Temperature Reading (`POST /api/logistics/orders/<id>/temperature`)](#41-endpoint-7-log-temperature-reading-post-apilogisticsordersidtemperature)
   - 4.2 [Endpoint 8: Temperature Summary & Readings (`GET /api/logistics/orders/<id>/temperature`)](#42-endpoint-8-temperature-summary--readings-get-apilogisticsordersidtemperature)
5. [Module 3: Changed, Extended & Retired Baseline Endpoints](#5-module-3-changed-extended--retired-baseline-endpoints)
   - 5.1 [Endpoint 9: Delivery Confirmation & Escrow Release (`POST /api/orders/<id>/confirm-delivery`)](#51-endpoint-9-delivery-confirmation--escrow-release-post-apiordersidconfirm-delivery)
   - 5.2 [Endpoint 10: Order Dispute Flagging (`POST /api/orders/<id>/dispute`)](#52-endpoint-10-order-dispute-flagging-post-apiordersiddispute)
   - 5.3 [Endpoint 11: Buyer & Farmer Order History Serializers (`GET /api/orders/buyer` & `GET /api/orders/farmer`)](#53-endpoint-11-buyer--farmer-order-history-serializers-get-apiordersbuyer--get-apiordersfarmer)
   - 5.4 [Endpoint 12: Predictive Yield Forecast Context (`POST /api/yield/predict`)](#54-endpoint-12-predictive-yield-forecast-context-post-apiyieldpredict)
   - 5.5 [Endpoint 13: Transporter Console Summary (`GET /dashboard/transporter`)](#55-endpoint-13-transporter-console-summary-get-dashboardtransporter)
   - 5.6 [Unchanged Endpoints Confirmed Intact](#56-unchanged-endpoints-confirmed-intact)
6. [Module 4: Transporter Onboarding & Compliance Verification Endpoints (`Amendment A1 / D-INC3-02`)](#6-module-4-transporter-onboarding--compliance-verification-endpoints-amendment-a1--d-inc3-02)
   - 6.1 [Endpoint 14: Transporter Registration Branch (`POST /api/auth/register`)](#61-endpoint-14-transporter-registration-branch-post-apiauthregister)
   - 6.2 [Endpoint 15: List Transporter Verifications (`GET /api/compliance/verifications`)](#62-endpoint-15-list-transporter-verifications-get-apicomplianceverifications)
   - 6.3 [Endpoint 16: Approve Transporter Verification (`POST /api/compliance/verifications/<transporter_id>/approve`)](#63-endpoint-16-approve-transporter-verification-post-apicomplianceverificationstransporter_idapprove)
   - 6.4 [Endpoint 17: Reject Transporter Verification (`POST /api/compliance/verifications/<transporter_id>/reject`)](#64-endpoint-17-reject-transporter-verification-post-apicomplianceverificationstransporter_idreject)
   - 6.5 [Endpoint 18: Compliance Console Summary (`GET /dashboard/compliance`)](#65-endpoint-18-compliance-console-summary-get-dashboardcompliance)
7. [Master Role × Permission Matrix](#7-master-role--permission-matrix)
8. [Traceability Matrix (Contracts to SRS & Test Suite)](#8-traceability-matrix-contracts-to-srs--test-suite)
9. [Open Questions & Reconciliations for the Scrum Master](#9-open-questions--reconciliations-for-the-scrum-master)
10. [Revision History & Verification Sign-Off Block](#10-revision-history--verification-sign-off-block)

---

## 1. Overview & Delta Specification Scope

This document defines the formal **Increment 3 API Contracts Delta (`AG-API-INC3-003 v1.1`)**, establishing the exact HTTP routes, role-based access rules, JSON request/response envelopes, additive serializer fields, and error strings between the **Frontend Presentation Layer** and the **Flask/SQLite Backend Engine** (`backend/logistics.py`, `backend/compliance.py`, `backend/auth.py`, `backend/orders.py`, `backend/yield_routes.py`, `backend/app.py`).

### Relationship to Baseline Contracts (`AG-API-INC1-003 v1.0` & `AG-API-INC2-003 v1.2`)
* **Strict Delta Scope**: This document specifies the **8 new logistics and cold-chain endpoints** (`/api/logistics/*`), the **5 mutated/extended/retired baseline endpoints** defined in `AG-PLAN-INC3-001 §6`, and the **5 new/changed transporter onboarding and compliance verification endpoints** added under **Amendment A1 (Decision D-INC3-02)** (§6.1–§6.5, plus claim gate §3.2 and transporter summary extension §5.5).
* **Unchanged Endpoints Retained Verbatim**:
  * `POST /api/orders/<id>/cancel` remains `Escrow_Funded`-only.
  * `POST /api/orders` (checkout) remains whole-listing and unchanged.
  * `GET /api/telemetry/weather` and `GET /api/telemetry/soil` remain unchanged; `Increment_2_API_Contracts_Delta.md §7.1` row 3 (6-hour caching for both `live_api` and `offline_fixture`) and `TC-CCH-01` remain completely untouched per the Phase 0 Telemetry Decision Note.
  * `POST /api/auth/register` (buyer & farmer) retains the exact payload and D-INC2-11 all-or-nothing company fields rules; the map picker is frontend-only and populates the existing `warehouse_gps_latitude` / `warehouse_gps_longitude` fields. Only the `role = "transporter"` onboarding branch is added (`§6.1`).
* **Inactive Role Policy**: `agronomist` remains unactivated in Increment 3 and continues to receive `HTTP 403 Forbidden` (`{"success": false, "error": "Access denied."}`) across all operational endpoints and its placeholder response on `/dashboard/agronomist`. Per Amendment A1 (Decision D-INC3-02), `compliance_officer` is activated **exclusively for transporter verification** (`GET /api/compliance/verifications`, `POST /api/compliance/verifications/<id>/approve`, `POST /api/compliance/verifications/<id>/reject`, and `GET /dashboard/compliance`) and continues to receive `HTTP 403 Forbidden` across all other operational endpoints.

---

## 2. Global Architectural Standards & Pinned Error Strings

### 2.1 Zero-Trust Identity & Unchanged JWT Claims (`NFR-SEC-001`)
* No new JWT claim is added in Increment 3. The transporter is identified exclusively from the verified `user_id` and `role` claims already issued by `POST /api/auth/login` (`backend/auth.py`).
* Client requests must **never** pass `transporter_id`, `buyer_id`, or `farmer_id` in request bodies or query strings; any supplied tenant ID is ignored or bound strictly to the authenticated JWT identity.
* `@token_required` and `@role_required("transporter")` (or explicit role verification) guard all logistics routes.

### 2.2 Universal List Envelope Standard
All new collection endpoints (`GET /api/logistics/jobs`, `GET /api/logistics/assigned`) adhere to the established Increment 1 / Increment 2 flat list envelope:
```json
{
  "success": true,
  "data": [ ... ],
  "page": 1,
  "limit": 20,
  "total": 1
}
```
* `page`: 1-indexed integer, default `1`, minimum `1`.
* `limit`: integer, default `20`, minimum `1` (unconstrained upper limit per Increment 1/2 semantics).
* `total`: companion `SELECT COUNT(*)` total matching rows.

### 2.3 403 vs Unified 404 Anti-Enumeration Doctrine (`NFR-SEC-002`)
1. **Wrong Role $\rightarrow$ `HTTP 403 Forbidden`**: Calling any endpoint with an authenticated token whose `role` lacks access returns `HTTP 403 Forbidden` with `{"success": false, "error": "Access denied."}`.
2. **Unauthenticated / Expired / Invalid Token $\rightarrow$ `HTTP 401 Unauthorized`**: Missing, tampered, or expired tokens return `HTTP 401 Unauthorized` (`"Authentication required. Please log in."`, `"Invalid session. Please log in again."`, or `"Session expired. Please log in again."`).
3. **Missing Resource or Non-Assigned / Non-Party Access $\rightarrow$ Unified `HTTP 404 Not Found`**: Any delivery, order-detail, pickup, deliver, or temperature call targeting a missing `order_id`, an order with no delivery row (for pickup/deliver/temperature/detail), a delivery assigned to another transporter, or an order to which the calling buyer/farmer is not a party returns `HTTP 404 Not Found` with `{"success": false, "error": "Order not found."}`.

### 2.4 Atomic Custody Transitions & Dormant Auto-Release Seam
* All state transitions in `logistics_service.py` (`claim`, `pickup`, `deliver`) execute inside explicit `BEGIN IMMEDIATE` transactions, atomically updating `orders`, `listings`, and `deliveries`.
* Claim concurrency is protected at two layers: transaction serialization and `deliveries.order_id UNIQUE`.
* `confirm_delivery` (`POST /api/orders/<id>/confirm-delivery`) preserves `orders.delivered_at` recorded by the transporter and invokes `release_escrow(conn, order_id, "buyer_confirmation")` exclusively (Decision D-INC3-01). `escrow_holdings.auto_release_at` is computed as `delivered_at + 72 hours` on delivery and remains dormant with zero schedulers or `auto_timeout` triggers.

### 2.5 Pinned Error String Catalogue
The following exact error strings are pinned by `AG-PLAN-INC3-001 §6.5` and `AG-SRS-INC3-001` and must be returned verbatim:

| HTTP Status | Trigger Condition | Exact JSON Error String |
|:---:|---|---|
| `409 Conflict` | Claiming an order that already has a `deliveries` row | `"Order is already assigned."` |
| `409 Conflict` | Pickup on an unclaimed order or non-`Escrow_Funded` / non-`Assigned` state | `"Order cannot be picked up in current status."` |
| `409 Conflict` | Delivery on a non-`In_Transit` / non-`Picked_Up` order | `"Order cannot be delivered in current status."` |
| `400 Bad Request` | Buyer `confirm-delivery` when order status is not `'Delivered'` (`InvalidOrderStatus`) | `"Order cannot be confirmed in current status."` |
| `400 Bad Request` | `cancel` when order status is not `'Escrow_Funded'` (`InvalidOrderStatus`) | `"Only Escrow_Funded orders can be cancelled."` |
| `400 Bad Request` | `dispute` when order status is neither `'Escrow_Funded'` nor `'Delivered'` (`InvalidOrderStatus`) | `"Only Escrow_Funded or Delivered orders can be disputed."` |
| `400 Bad Request` | `temperature_c` missing, non-numeric, or outside `[-25.0, 30.0]` | `"Temperature must be between -25 and 30 degrees Celsius."` |
| `400 Bad Request` | `checkpoint` not in `('pickup', 'mid_route', 'delivery')` | `"Checkpoint must be pickup, mid_route, or delivery."` |
| `400 Bad Request` | Logging a `'delivery'`-checkpoint temperature reading before `order_status == 'Delivered'` | `"A delivery temperature reading is only accepted once the order is Delivered."` |
| `404 Not Found` | Unified anti-enumeration for missing / non-assigned / non-party order access | `"Order not found."` |
| `404 Not Found` | Unknown `transporter_id` on `/api/compliance/verifications/<transporter_id>/approve` or `/reject` (Amendment A1 §6) | `"Transporter not found."` |
| `403 Forbidden` | Claiming a delivery job when transporter status is `pending` (Amendment A1 §7) | `"Your transporter account is pending verification."` |
| `403 Forbidden` | Claiming a delivery job when transporter status is `rejected` (Amendment A1 §7) | `"Your transporter verification was rejected."` |
| `403 Forbidden` | Inline controller role checks (`/api/orders/*`, `/api/marketplace/*`, `/api/telemetry/*`, `/api/yield/*`, `/api/farmer/wallet`, `/api/ai/*`, `/api/logistics/*`, and `/api/compliance/*` controller guards) | `"Access denied."` |
| `403 Forbidden` | `@role_required(...)` decorator (`backend/auth.py:282`) used on `/dashboard/*` (`transporter`, `compliance`, `farmer`, `buyer`, `agronomist`) and `/api/crops/*` (`backend/crops.py`), plus any `@role_required`-guarded route | `"Access denied. You do not have permission to access this resource."` |
| `401 Unauthorized` | Missing Bearer token | `"Authentication required. Please log in."` |
| `409 Conflict` | Transporter registration with an already-registered normalized CNIC (Amendment A1 §5) | `"CNIC is already registered."` |
| `409 Conflict` | Transporter registration with an already-registered normalized phone (Amendment A1 §5) | `"Phone number is already registered."` |
| `409 Conflict` | Registration with an already-existing username (Amendment A1 §5) | `"Username already exists."` |
| `409 Conflict` | Compliance approve or reject on a transporter profile not in `'pending'` status (Amendment A1 §6) | `"Transporter is not pending verification."` |
| `400 Bad Request` | Transporter registration missing any of the 5 required fields (Amendment A1 §5) | `"Transporter name, phone, CNIC, vehicle type, and plate number are required."` |
| `400 Bad Request` | Transporter registration with invalid format for name, phone, CNIC, vehicle type, or plate (Amendment A1 §5) | `"Invalid transporter details."` |
| `400 Bad Request` | Compliance rejection with empty/missing `reason` (Amendment A1 §6) | `"A rejection reason is required."` |

---

## 3. Module 1: Logistics & Delivery Tracking Endpoints (`/api/logistics/*`)

### 3.1 Endpoint 1: Open Delivery Jobs (`GET /api/logistics/jobs`)
Returns unassigned `'Escrow_Funded'` orders available for transporters to claim, ordered newest first.

* **HTTP Method & Path**: `GET /api/logistics/jobs`
* **Authentication**: Required (`Authorization: Bearer <transporter_jwt>`). Role must be `transporter`.
* **Traced Requirements**: `FR-LOG-002`, `NFR-SEC-001`.

#### Role × Outcome Matrix
| Caller Role | Expected Status | Outcome Description |
|---|:---:|---|
| Transporter (`transporter`) | `200 OK` | Returns paginated open jobs (`order_status = 'Escrow_Funded'` with no `deliveries` row), newest first. |
| Transporter (Invalid `page`/`limit`) | `400 Bad Request` | Pagination parameter validation failure. |
| Farmer / Buyer / Agronomist / Compliance | `403 Forbidden` | Role rejected (`"Access denied."`). |
| Unauthenticated | `401 Unauthorized` | Authentication required. |

#### Request Specification
* **Headers**: `Authorization: Bearer <transporter_jwt>`
* **Query Parameters**:

| Parameter | Type | Required | Default | Validation Rules |
|---|---|:---:|:---:|---|
| `page` | integer | No | `1` | Integer, minimum value `1`. |
| `limit` | integer | No | `20` | Integer, minimum value `1` (unconstrained upper limit per Inc 1 semantics). |

#### Response Payloads
##### Success (`200 OK`) — Flat List Envelope
```json
{
  "success": true,
  "data": [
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
      "created_at": "2026-12-05T09:00:00Z"
    }
  ],
  "page": 1,
  "limit": 20,
  "total": 1
}
```
*(Note: `warehouse_gps_latitude` and `warehouse_gps_longitude` are `null` when the buyer registered without GPS coordinates per D-INC2-11.)*

##### Error Catalogue
* **`400 Bad Request` — Invalid Query Parameters**:
  ```json
  { "success": false, "error": "Invalid filter parameters." }
  ```
* **`401 Unauthorized` — Missing / Invalid Token**:
  ```json
  { "success": false, "error": "Authentication required. Please log in." }
  ```
* **`403 Forbidden` — Non-Transporter Role**:
  ```json
  { "success": false, "error": "Access denied." }
  ```

---

### 3.2 Endpoint 2: Claim Open Job (`POST /api/logistics/orders/<id>/claim`)
Atomically claims an unassigned `'Escrow_Funded'` order, lazily creating the caller's `transporters` row if missing and inserting one `deliveries` row (`status = 'Assigned'`). Order status remains `'Escrow_Funded'`.

* **HTTP Method & Path**: `POST /api/logistics/orders/<id>/claim`
* **Authentication**: Required (`Authorization: Bearer <transporter_jwt>`). Role must be `transporter`.
* **Traced Requirements**: `FR-LOG-003`, `NFR-SEC-001`, `NFR-SEC-002`, `NFR-SEC-003`.

#### Role × Outcome Matrix
| Caller Role | Target Order / Delivery State | Expected Status | Outcome Description |
|---|---|---|---|
| Transporter (`verified`) | Exists, `order_status = 'Escrow_Funded'`, no `deliveries` row | `201 Created` | Delivery row created (`status = 'Assigned'`); order remains `'Escrow_Funded'`. |
| Transporter (`pending`) | Any (checked **first**, before order lookups) | `403 Forbidden` | Refused (`"Your transporter account is pending verification."`). |
| Transporter (`rejected`) | Any (checked **first**, before order lookups) | `403 Forbidden` | Refused (`"Your transporter verification was rejected."`). |
| Transporter (`verified`) | Order already has a `deliveries` row (same or different transporter) | `409 Conflict` | Claim race blocked (`"Order is already assigned."`). |
| Transporter (`verified`) | Non-existent order ID OR unclaimed non-`'Escrow_Funded'` order (`Completed`/`Cancelled`/`Disputed`) | `404 Not Found` | Unified anti-enumeration / ineligible unclaimed order (`"Order not found."`). |
| Farmer / Buyer / Other | Any | `403 Forbidden` | Access denied. |
| Unauthenticated | Any | `401 Unauthorized` | Authentication required. |

#### Request Specification
* **Headers**: `Authorization: Bearer <transporter_jwt>`
* **URL Parameter**: `id` (integer, required): Target order primary key.
* **Request Body**: `{}` (Empty JSON object or omitted).

#### Response Payloads
##### Success (`201 Created`)
```json
{
  "success": true,
  "data": {
    "delivery_id": 12,
    "order_id": 8941,
    "order_number": "ORD-2026-8941",
    "status": "Assigned",
    "assigned_at": "2026-12-05T09:15:00Z"
  }
}
```

##### Error Catalogue
* **`401 Unauthorized` — Missing / Invalid Token**:
  ```json
  { "success": false, "error": "Authentication required. Please log in." }
  ```
* **`403 Forbidden` — Non-Transporter Role**:
  ```json
  { "success": false, "error": "Access denied." }
  ```
* **`403 Forbidden` — Pending Transporter Verification (`Amendment A1 §7`)**:
  ```json
  { "success": false, "error": "Your transporter account is pending verification." }
  ```
* **`403 Forbidden` — Rejected Transporter Verification (`Amendment A1 §7`)**:
  ```json
  { "success": false, "error": "Your transporter verification was rejected." }
  ```
* **`404 Not Found` — Missing Order or Unclaimed Non-`Escrow_Funded` Order (`§2.5`)**:
  ```json
  { "success": false, "error": "Order not found." }
  ```
* **`409 Conflict` — Already Assigned (`§2.5`)**:
  ```json
  { "success": false, "error": "Order is already assigned." }
  ```

---

### 3.3 Endpoint 3: Confirm Pickup (`POST /api/logistics/orders/<id>/pickup`)
Executes the pickup handshake by the assigned transporter, atomically advancing order, listing, and delivery statuses inside `BEGIN IMMEDIATE`.

* **HTTP Method & Path**: `POST /api/logistics/orders/<id>/pickup`
* **Authentication**: Required (`Authorization: Bearer <transporter_jwt>`). Caller must be the assigned transporter.
* **Preconditions**: `orders.order_status == 'Escrow_Funded'` AND `deliveries.status == 'Assigned'` for the calling transporter.
* **Traced Requirements**: `FR-LOG-004`, `FR-LOG-007`, `NFR-SEC-002`, `NFR-SEC-003`.

#### Role × Outcome Matrix
| Caller Role | Assignment & State | Expected Status | Outcome Description |
|---|---|---|
| Transporter | Assigned to order; `order_status = 'Escrow_Funded'`, `deliveries.status = 'Assigned'` | `200 OK` | Order $\rightarrow$ `'In_Transit'`, listing $\rightarrow$ `'In Transit'`, delivery $\rightarrow$ `'Picked_Up'`, `picked_up_at` set. |
| Transporter | Assigned to order; order already `'In_Transit'`, `'Delivered'`, `'Completed'`, etc. | `409 Conflict` | Invalid transition (`"Order cannot be picked up in current status."`). |
| Transporter | Unclaimed existing order (no `deliveries` row) | `409 Conflict` | Per `TC-LOG-05` (`Plan §10.2`): pickup of an unclaimed existing order returns `409` (`"Order cannot be picked up in current status."`); missing order ID returns `404` (`"Order not found."`). |
| Transporter | Order claimed by a **different** transporter | `404 Not Found` | Unified anti-enumeration (`"Order not found."`). |
| Farmer / Buyer / Other | Any | `403 Forbidden` | Access denied. |
| Unauthenticated | Any | `401 Unauthorized` | Authentication required. |

#### Request Specification
* **Headers**: `Authorization: Bearer <transporter_jwt>`
* **URL Parameter**: `id` (integer, required): Target order primary key.
* **Request Body**: `{}` (Empty JSON object or omitted).

#### Response Payloads
##### Success (`200 OK`)
```json
{
  "success": true,
  "data": {
    "order_id": 8941,
    "order_status": "In_Transit",
    "picked_up_at": "2026-12-05T10:00:00Z"
  }
}
```

##### Error Catalogue
* **`401 Unauthorized` — Missing / Invalid Token**:
  ```json
  { "success": false, "error": "Authentication required. Please log in." }
  ```
* **`403 Forbidden` — Non-Transporter Role**:
  ```json
  { "success": false, "error": "Access denied." }
  ```
* **`404 Not Found` — Missing Order or Non-Assigned Transporter (`§2.5`)**:
  ```json
  { "success": false, "error": "Order not found." }
  ```
* **`409 Conflict` — Invalid Pickup Status / Unclaimed Order (`§2.5`)**:
  ```json
  { "success": false, "error": "Order cannot be picked up in current status." }
  ```

---

### 3.4 Endpoint 4: Confirm Proof of Delivery (`POST /api/logistics/orders/<id>/deliver`)
Records physical arrival at the buyer's warehouse by the assigned transporter, sets `delivered_at` on `orders` and `deliveries`, advances listing status to `'Delivered'`, and stores dormant `escrow_holdings.auto_release_at = delivered_at + 72h` (D-INC3-01).

* **HTTP Method & Path**: `POST /api/logistics/orders/<id>/deliver`
* **Authentication**: Required (`Authorization: Bearer <transporter_jwt>`). Caller must be the assigned transporter.
* **Preconditions**: `orders.order_status == 'In_Transit'` AND `deliveries.status == 'Picked_Up'` for the calling transporter.
* **Traced Requirements**: `FR-LOG-005`, `FR-LOG-007`, `NFR-SEC-002`, `NFR-SEC-003`, `D-INC3-01`.

#### Role × Outcome Matrix
| Caller Role | Assignment & State | Expected Status | Outcome Description |
|---|---|---|
| Transporter | Assigned to order; `order_status = 'In_Transit'`, `deliveries.status = 'Picked_Up'` | `200 OK` | Order $\rightarrow$ `'Delivered'`, listing $\rightarrow$ `'Delivered'`, delivery $\rightarrow$ `'Delivered'`, `delivered_at` set, `auto_release_at` computed (`+72h`, dormant). |
| Transporter | Assigned to order; `order_status != 'In_Transit'` (e.g. `'Escrow_Funded'`, `'Delivered'`, `'Completed'`) | `409 Conflict` | Invalid transition (`"Order cannot be delivered in current status."`). |
| Transporter | Invalid `delivery_note` (non-string or length > 500 chars) | `400 Bad Request` | Delivery note validation rejection. |
| Transporter | Non-existent order OR assigned to a different transporter | `404 Not Found` | Unified anti-enumeration (`"Order not found."`). |
| Transporter | Unclaimed existing order (no `deliveries` row) | `409 Conflict` | Cannot deliver unclaimed order (`"Order cannot be delivered in current status."`). |
| Farmer / Buyer / Other | Any | `403 Forbidden` | Access denied. |
| Unauthenticated | Any | `401 Unauthorized` | Authentication required. |

#### Request Specification
* **Headers**: `Content-Type: application/json`, `Authorization: Bearer <transporter_jwt>`
* **URL Parameter**: `id` (integer, required): Target order primary key.
* **JSON Body Fields**:

| Field Name | Type | Required | Validation Rules |
|---|---|:---:|---|
| `delivery_note` | string | No | Optional free text, maximum 500 characters. |

#### Example Request
```json
{
  "delivery_note": "Delivered intact to Bay 3; cold-storage seal verified."
}
```

#### Response Payloads
##### Success (`200 OK`)
```json
{
  "success": true,
  "data": {
    "order_id": 8941,
    "order_status": "Delivered",
    "delivered_at": "2026-12-05T14:30:00Z",
    "auto_release_at": "2026-12-08T14:30:00Z"
  }
}
```
*(Note: `auto_release_at` is returned for transparency only; zero schedulers or background jobs act upon it per Decision D-INC3-01.)*

##### Error Catalogue
* **`400 Bad Request` — Invalid Delivery Note**:
  ```json
  { "success": false, "error": "Delivery note must be 500 characters or fewer." }
  ```
* **`401 Unauthorized` — Missing / Invalid Token**:
  ```json
  { "success": false, "error": "Authentication required. Please log in." }
  ```
* **`403 Forbidden` — Non-Transporter Role**:
  ```json
  { "success": false, "error": "Access denied." }
  ```
* **`404 Not Found` — Missing Order or Non-Assigned Transporter (`§2.5`)**:
  ```json
  { "success": false, "error": "Order not found." }
  ```
* **`409 Conflict` — Invalid Delivery Status (`§2.5`)**:
  ```json
  { "success": false, "error": "Order cannot be delivered in current status." }
  ```

---

### 3.5 Endpoint 5: Transporter Assigned Deliveries (`GET /api/logistics/assigned`)
Paginated list of deliveries claimed by the authenticated transporter, newest first, including status, timestamps, warehouse coordinates, and temperature summary.

* **HTTP Method & Path**: `GET /api/logistics/assigned`
* **Authentication**: Required (`Authorization: Bearer <transporter_jwt>`). Role must be `transporter`.
* **Traced Requirements**: `FR-LOG-006`, `FR-CCL-003`, `NFR-SEC-001`.

#### Role × Outcome Matrix
| Caller Role | Expected Status | Outcome Description |
|---|:---:|---|
| Transporter (`transporter`) | `200 OK` | Returns paginated list of the caller's deliveries, newest first. |
| Transporter (Invalid query params) | `400 Bad Request` | Invalid pagination or `status` filter parameter. |
| Farmer / Buyer / Other | `403 Forbidden` | Access denied. |
| Unauthenticated | `401 Unauthorized` | Authentication required. |

#### Request Specification
* **Headers**: `Authorization: Bearer <transporter_jwt>`
* **Query Parameters**:

| Parameter | Type | Required | Default | Validation Rules |
|---|---|:---:|:---:|---|
| `status` | string | No | `null` | Optional delivery status filter: `['Assigned', 'Picked_Up', 'Delivered', 'Cancelled']`. |
| `page` | integer | No | `1` | Integer, minimum value `1`. |
| `limit` | integer | No | `20` | Integer, minimum value `1`. |

#### Response Payloads
##### Success (`200 OK`) — Flat List Envelope
```json
{
  "success": true,
  "data": [
    {
      "delivery_id": 12,
      "order_id": 8941,
      "order_number": "ORD-2026-8941",
      "crop_name": "Wheat",
      "ordered_quantity_kg": 5000.0,
      "destination_warehouse": "Metro Central Hub, Industrial Area, Lahore",
      "warehouse_gps_latitude": 31.5204,
      "warehouse_gps_longitude": 74.3587,
      "max_temperature_celsius": 6.0,
      "farmer_name": "tahir_farmer",
      "order_status": "In_Transit",
      "delivery_status": "Picked_Up",
      "assigned_at": "2026-12-05T09:15:00Z",
      "picked_up_at": "2026-12-05T10:00:00Z",
      "delivered_at": null,
      "delivery_note": null,
      "temperature_summary": {
        "reading_count": 1,
        "min_c": 4.5,
        "max_c": 4.5,
        "last_c": 4.5,
        "last_recorded_at": "2026-12-05T10:05:00Z",
        "breach": false
      }
    }
  ],
  "page": 1,
  "limit": 20,
  "total": 1
}
```

##### Error Catalogue
* **`400 Bad Request` — Invalid Query Parameters**:
  ```json
  { "success": false, "error": "Invalid filter parameters." }
  ```
* **`401 Unauthorized` — Missing / Invalid Token**:
  ```json
  { "success": false, "error": "Authentication required. Please log in." }
  ```
* **`403 Forbidden` — Non-Transporter Role**:
  ```json
  { "success": false, "error": "Access denied." }
  ```

---

### 3.6 Endpoint 6: Order Delivery Detail (`GET /api/logistics/orders/<id>`)
Retrieves full delivery manifest details, transporter identity (username only), warehouse GPS, timestamps, and cold-chain temperature summary for the assigned transporter, party buyer, or party farmer.

* **HTTP Method & Path**: `GET /api/logistics/orders/<id>`
* **Authentication**: Required (`Authorization: Bearer <jwt_token>`). Permitted roles: `transporter` (assigned), `buyer` (order party), `farmer` (order party).
* **Traced Requirements**: `FR-LOG-006`, `FR-CCL-003`, `NFR-SEC-002`, `Q5`.

#### Role × Outcome Matrix
| Caller Role | Party / Assignment Relation | Expected Status | Outcome Description |
|---|---|---|
| Transporter / Buyer / Farmer | Assigned transporter, party buyer, or party farmer (order has delivery) | `200 OK` | Returns delivery, timestamps, transporter identity, warehouse GPS, and temperature summary. |
| Transporter / Buyer / Farmer | Non-assigned transporter, non-party buyer/farmer, missing order, or no delivery row | `404 Not Found` | Unified anti-enumeration (`"Order not found."`). |
| Agronomist / Compliance | Any | `403 Forbidden` | Access denied. |
| Unauthenticated | Any | `401 Unauthorized` | Authentication required. |

#### Request Specification
* **Headers**: `Authorization: Bearer <jwt_token>`
* **URL Parameter**: `id` (integer, required): Order primary key.

#### Response Payloads
##### Success (`200 OK`)
```json
{
  "success": true,
  "data": {
    "delivery_id": 12,
    "order_id": 8941,
    "order_number": "ORD-2026-8941",
    "crop_name": "Wheat",
    "ordered_quantity_kg": 5000.0,
    "order_status": "Delivered",
    "delivery_status": "Delivered",
    "transporter_name": "ali_transporter",
    "farmer_name": "tahir_farmer",
    "buyer_company_name": "Metro Wholesale Foods",
    "destination_warehouse": "Metro Central Hub, Industrial Area, Lahore",
    "warehouse_gps_latitude": 31.5204,
    "warehouse_gps_longitude": 74.3587,
    "max_temperature_celsius": 6.0,
    "assigned_at": "2026-12-05T09:15:00Z",
    "picked_up_at": "2026-12-05T10:00:00Z",
    "delivered_at": "2026-12-05T14:30:00Z",
    "delivery_note": "Delivered intact to Bay 3; cold-storage seal verified.",
    "temperature_summary": {
      "reading_count": 2,
      "min_c": 4.5,
      "max_c": 5.2,
      "last_c": 5.2,
      "last_recorded_at": "2026-12-05T14:32:00Z",
      "breach": false
    }
  }
}
```

##### Error Catalogue
* **`401 Unauthorized` — Missing / Invalid Token**:
  ```json
  { "success": false, "error": "Authentication required. Please log in." }
  ```
* **`403 Forbidden` — Unauthorized Role (`agronomist` / `compliance_officer`)**:
  ```json
  { "success": false, "error": "Access denied." }
  ```
* **`404 Not Found` — Missing / Unassigned / Non-Party Order (`§2.5`)**:
  ```json
  { "success": false, "error": "Order not found." }
  ```

---

## 4. Module 2: Cold-Chain Temperature Monitoring Endpoints

### 4.1 Endpoint 7: Log Temperature Reading (`POST /api/logistics/orders/<id>/temperature`)
Appends an immutable cold-chain temperature reading (`temperature_readings`) for an assigned delivery and computes whether the reading breaches the order's `max_temperature_celsius` threshold.

* **HTTP Method & Path**: `POST /api/logistics/orders/<id>/temperature`
* **Authentication**: Required (`Authorization: Bearer <transporter_jwt>`). Must be the assigned transporter.
* **Traced Requirements**: `FR-CCL-001`, `FR-CCL-002`, `NFR-SEC-002`, `Plan §6.2`.

#### Role × Outcome Matrix
| Caller Role | Assignment & Payload Validity | Expected Status | Outcome Description |
|---|---|---|
| Transporter | Assigned to delivery; valid `temperature_c` (`-25.0` to `30.0`) and `checkpoint` | `201 Created` | Reading persisted append-only; returns `reading_id`, `recorded_at`, and `breach` boolean. |
| Transporter | `temperature_c` missing, non-numeric, boolean, `< -25.0`, or `> 30.0` | `400 Bad Request` | `"Temperature must be between -25 and 30 degrees Celsius."` |
| Transporter | `checkpoint` invalid or missing (`not in ('pickup', 'mid_route', 'delivery')`) | `400 Bad Request` | `"Checkpoint must be pickup, mid_route, or delivery."` |
| Transporter | `checkpoint == 'delivery'` while `order_status != 'Delivered'` | `400 Bad Request` | `"A delivery temperature reading is only accepted once the order is Delivered."` |
| Transporter | Missing order, no delivery row, or non-assigned transporter | `404 Not Found` | Unified anti-enumeration (`"Order not found."`). |
| Farmer / Buyer / Other | Any | `403 Forbidden` | Access denied. |
| Unauthenticated | Any | `401 Unauthorized` | Authentication required. |

#### Request Specification
* **Headers**: `Content-Type: application/json`, `Authorization: Bearer <transporter_jwt>`
* **URL Parameter**: `id` (integer, required): Target order primary key.
* **JSON Body Fields**:

| Field Name | Type | Required | Validation Rules |
|---|---|:---:|---|
| `temperature_c` | number | Yes | Numeric (float/int, not boolean), inclusive range `-25.0` to `30.0`. |
| `checkpoint` | string | Yes | Enum: `['pickup', 'mid_route', 'delivery']`. A `'delivery'` checkpoint reading is only accepted once the order is `'Delivered'` (else `400 Bad Request`: `"A delivery temperature reading is only accepted once the order is Delivered."`); readings are append-only and cannot be edited or deleted. |

#### Example Request
```json
{
  "temperature_c": 4.8,
  "checkpoint": "pickup"
}
```

#### Response Payloads
##### Success (`201 Created`)
```json
{
  "success": true,
  "data": {
    "reading_id": 101,
    "temperature_c": 4.8,
    "checkpoint": "pickup",
    "recorded_at": "2026-12-05T10:05:00Z",
    "breach": false
  }
}
```
*(When `temperature_c > orders.max_temperature_celsius`, `"breach": true` is returned immediately. When `temperature_c <= orders.max_temperature_celsius`, `"breach": false` is returned.)*

##### Error Catalogue
* **`400 Bad Request` — Out-of-Range / Non-Numeric Temperature (`§2.5`)**:
  ```json
  { "success": false, "error": "Temperature must be between -25 and 30 degrees Celsius." }
  ```
* **`400 Bad Request` — Invalid Checkpoint (`§2.5`)**:
  ```json
  { "success": false, "error": "Checkpoint must be pickup, mid_route, or delivery." }
  ```
* **`400 Bad Request` — Premature Delivery Checkpoint (`FR-CCL-001`, `TC-CCL-07`, `§2.5`)**:
  ```json
  { "success": false, "error": "A delivery temperature reading is only accepted once the order is Delivered." }
  ```
* **`401 Unauthorized` — Missing / Invalid Token**:
  ```json
  { "success": false, "error": "Authentication required. Please log in." }
  ```
* **`403 Forbidden` — Non-Transporter Role**:
  ```json
  { "success": false, "error": "Access denied." }
  ```
* **`404 Not Found` — Missing Order, No Delivery, or Non-Assigned Transporter (`§2.5`)**:
  ```json
  { "success": false, "error": "Order not found." }
  ```

---

### 4.2 Endpoint 8: Temperature Summary & Readings (`GET /api/logistics/orders/<id>/temperature`)
Returns aggregated cold-chain temperature metrics (`reading_count`, `min_c`, `max_c`, `last_c`, `last_recorded_at`, derived `breach` flag) and the chronological list of readings.

* **HTTP Method & Path**: `GET /api/logistics/orders/<id>/temperature`
* **Authentication**: Required (`Authorization: Bearer <jwt_token>`). Permitted roles: `transporter` (assigned), `buyer` (order party), `farmer` (order party).
* **Traced Requirements**: `FR-CCL-002`, `FR-CCL-003`, `NFR-SEC-002`.

#### Role × Outcome Matrix
| Caller Role | Party / Assignment Relation | Expected Status | Outcome Description |
|---|---|---|
| Transporter / Buyer / Farmer | Assigned transporter, party buyer, or party farmer | `200 OK` | Returns temperature summary (`reading_count`, `min_c`, `max_c`, `last_c`, `last_recorded_at`, `breach`) and `readings` array. |
| Transporter / Buyer / Farmer | Non-assigned transporter, non-party buyer/farmer, or missing order/delivery | `404 Not Found` | Unified anti-enumeration (`"Order not found."`). |
| Agronomist / Compliance | Any | `403 Forbidden` | Access denied. |
| Unauthenticated | Any | `401 Unauthorized` | Authentication required. |

#### Request Specification
* **Headers**: `Authorization: Bearer <jwt_token>`
* **URL Parameter**: `id` (integer, required): Target order primary key.

#### Response Payloads
##### Success (`200 OK`) — With Readings
```json
{
  "success": true,
  "data": {
    "order_id": 8941,
    "max_temperature_celsius": 6.0,
    "reading_count": 3,
    "min_c": 4.5,
    "max_c": 7.8,
    "last_c": 5.4,
    "last_recorded_at": "2026-12-05T14:32:00Z",
    "breach": true,
    "readings": [
      {
        "reading_id": 101,
        "temperature_c": 4.5,
        "checkpoint": "pickup",
        "recorded_at": "2026-12-05T10:05:00Z"
      },
      {
        "reading_id": 102,
        "temperature_c": 7.8,
        "checkpoint": "mid_route",
        "recorded_at": "2026-12-05T12:15:00Z"
      },
      {
        "reading_id": 103,
        "temperature_c": 5.4,
        "checkpoint": "delivery",
        "recorded_at": "2026-12-05T14:32:00Z"
      }
    ]
  }
}
```
*(When zero readings exist: `reading_count: 0`, `min_c: null`, `max_c: null`, `last_c: null`, `last_recorded_at: null`, `breach: false`, `readings: []`. `breach` is derived dynamically on read: `true` if any reading strictly exceeds `max_temperature_celsius`.)*

##### Error Catalogue
* **`401 Unauthorized` — Missing / Invalid Token**:
  ```json
  { "success": false, "error": "Authentication required. Please log in." }
  ```
* **`403 Forbidden` — Unauthorized Role**:
  ```json
  { "success": false, "error": "Access denied." }
  ```
* **`404 Not Found` — Missing / Unassigned / Non-Party Order (`§2.5`)**:
  ```json
  { "success": false, "error": "Order not found." }
  ```

---

## 5. Module 3: Changed, Extended & Retired Baseline Endpoints

### 5.1 Endpoint 9: Delivery Confirmation & Escrow Release (`POST /api/orders/<id>/confirm-delivery`)
**Increment 3 Precondition Mutation (Breaking Change from Inc-2 `AG-API-INC2-003 §6.2`)**:
* **Previous Precondition (Inc-2)**: Required `orders.order_status == 'Escrow_Funded'` and stamped `orders.delivered_at = CURRENT_TIMESTAMP`.
* **New Precondition (Inc-3, `FR-ORD-010`)**: Requires `orders.order_status == 'Delivered'`. Confirming from `'Escrow_Funded'`, `'In_Transit'`, `'Completed'`, `'Cancelled'`, or `'Disputed'` is rejected with `"Order cannot be confirmed in current status."`.
* **Preserved Fields & Settlement**: Does **not** overwrite `orders.delivered_at` (preserves the transporter's delivery timestamp byte-identically) or `escrow_holdings.delivered_at` / `auto_release_at`. Releases escrow strictly via `release_escrow(conn, order_id, "buyer_confirmation")`. Cold-chain breaches are advisory only and do **not** block confirmation (Q2).
* **Traced Requirements**: `FR-ORD-010`, `D-INC3-01`.

#### Role × Outcome Matrix (Delta)
| Caller Role | Caller Identity | Order Status | Expected Status | Outcome Description |
|---|---|---|---|:---:|
| B2B Buyer (`buyer`) | Owner (`buyer_id == o.buyer_id`) | `'Delivered'` | `200 OK` | Order $\rightarrow$ `'Completed'`, escrow `'RELEASED'`, farmer wallet credited, `delivered_at` preserved. |
| B2B Buyer (`buyer`) | Owner | `'Escrow_Funded'`, `'In_Transit'`, or other non-`'Delivered'` | `400 Bad Request` | Rejected (`"Order cannot be confirmed in current status."` via `InvalidOrderStatus`). |
| B2B Buyer (`buyer`) | Non-Owner (`buyer_id != o.buyer_id`) / Missing | Any | `404 Not Found` | Unified anti-enumeration (`"Order not found."`). |
| Farmer / Transporter / Other | Any | Any | `403 Forbidden` | Access denied. |
| Unauthenticated | Any | Any | `401 Unauthorized` | Authentication required. |

#### Success Response (`200 OK`) — Unchanged Envelope
```json
{
  "success": true,
  "message": "Delivery confirmed and escrow funds released to farmer.",
  "data": {
    "order_id": 8941,
    "order_number": "ORD-2026-8941",
    "order_status": "Completed",
    "escrow_status": "RELEASED",
    "delivered_at": "2026-12-05T14:30:00Z",
    "release_tx_ref": "TRIGGER:buyer_confirmation;REF:TX-8941-SETTLE"
  }
}
```
#### Error Catalogue (Precondition Rejection)
```json
{ "success": false, "error": "Order cannot be confirmed in current status." }
```

---

### 5.2 Endpoint 10: Order Dispute Flagging (`POST /api/orders/<id>/dispute`)
**Increment 3 Precondition Extension (Extending `AG-API-INC2-003 §6.4`)**:
* **Previous Precondition (Inc-2)**: Accepted `orders.order_status == 'Escrow_Funded'` only.
* **New Precondition (Inc-3, `FR-ORD-012`)**: Accepts `orders.order_status IN ('Escrow_Funded', 'Delivered')` prior to buyer confirmation. Orders in `'In_Transit'`, `'Completed'`, `'Cancelled'`, or `'Disputed'` are rejected.
* **Escrow & Boundary**: Updates `orders.order_status = 'Disputed'` and `escrow_holdings.escrow_status = 'DISPUTED'`, freezing funds. Record-only dispute boundary remains intact (no arbitration endpoint in Increment 3).
* **Traced Requirements**: `FR-ORD-012`.

#### Role × Outcome Matrix (Delta)
| Caller Role | Caller Identity | Order Status | Expected Status | Outcome Description |
|---|---|---|---|:---:|
| Buyer / Farmer | Party to Order | `'Escrow_Funded'` or `'Delivered'` | `200 OK` | Order $\rightarrow$ `'Disputed'`, escrow $\rightarrow$ `'DISPUTED'` (frozen). |
| Buyer / Farmer | Party to Order | `'In_Transit'`, `'Completed'`, `'Cancelled'`, `'Disputed'` | `400 Bad Request` | Rejected (`"Only Escrow_Funded or Delivered orders can be disputed."` via `InvalidOrderStatus`). |
| Buyer / Farmer | Non-Party / Missing | Any | `404 Not Found` | Unified anti-enumeration (`"Order not found."`). |
| Transporter / Other | Any | Any | `403 Forbidden` | Access denied. |
| Unauthenticated | Any | Any | `401 Unauthorized` | Authentication required. |

*(Request body `{}` and `200 OK` response schema remain identical to `AG-API-INC2-003 §6.4`.)*

#### Error Catalogue (Invalid Status Rejection)
```json
{ "success": false, "error": "Only Escrow_Funded or Delivered orders can be disputed." }
```

---

### 5.3 Endpoint 11: Buyer & Farmer Order History Serializers (`GET /api/orders/buyer` & `GET /api/orders/farmer`)
**Increment 3 Additive Serializer Extension (Extending `AG-API-INC2-003 §6.5 & §6.6`)**:
* **Routes, Auth, Query Params & Pagination Envelope**: Completely unchanged (`status`, `page`, `limit`, flat list envelope).
* **Additive Keys on Every Order Item in `data[]` (`Plan §6.3`)**:

| Additive Field Name | Type | Nullable | Description & Sourcing |
|---|---|:---:|---|
| `delivery_status` | string | Yes | From `deliveries.status` (`'Assigned'`, `'Picked_Up'`, `'Delivered'`, `'Cancelled'`), or `null` if unclaimed. |
| `transporter_name` | string | Yes | From `users.username` of assigned transporter (Q5: username only), or `null` if unclaimed. |
| `picked_up_at` | string | Yes | ISO-8601 UTC timestamp from `deliveries.picked_up_at`, or `null`. |
| `delivered_at` | string | Yes | ISO-8601 UTC timestamp from `orders.delivered_at` / `deliveries.delivered_at`, or `null`. |
| `temperature_breach` | boolean | No | Derived boolean (`true` if any `temperature_readings.temperature_c > orders.max_temperature_celsius`, else `false`). |

#### Example Order Item (`GET /api/orders/buyer` Delta)
```json
{
  "order_id": 8941,
  "order_number": "ORD-2026-8941",
  "listing_id": 1,
  "crop_name": "Wheat",
  "batch_id": "BATCH-2026-WHT-0001",
  "farmer_id": 7,
  "farm_name": "Green Acres",
  "ordered_quantity_kg": 5000.0,
  "agreed_price_per_kg": 45.00,
  "total_amount_pkr": 225000.00,
  "destination_warehouse": "Metro Central Hub, Industrial Area, Lahore",
  "max_temperature_celsius": 6.0,
  "order_status": "Delivered",
  "escrow_status": "HELD",
  "created_at": "2026-12-05T09:00:00Z",
  "delivery_status": "Delivered",
  "transporter_name": "ali_transporter",
  "picked_up_at": "2026-12-05T10:00:00Z",
  "delivered_at": "2026-12-05T14:30:00Z",
  "temperature_breach": false
}
```
*(All existing keys in `GET /api/orders/buyer` and `GET /api/orders/farmer` remain identical in type and position.)*

---

### 5.4 Endpoint 12: Predictive Yield Forecast Context (`POST /api/yield/predict`)
**Increment 3 Additive Response Extension (Extending `AG-API-INC2-003 §7.2`, `FR-TEL-006`)**:
* **Auth, Request Payload, Yield Formula & Confidence Score**: Completely unchanged.
* **Additive Keys on `data` (`Plan §6.3`, Fix (a))**:

| Additive Field Name | Type | Source / Description |
|---|---|---|
| `weather_source` | string | Provenance used during forecast calculation: `'live_api'`, `'cache'`, or `'offline_fixture'`. |
| `soil_source` | string | Provenance used during forecast calculation: `'live_api'`, `'cache'`, or `'offline_fixture'`. |
| `temperature_c` | number | Ambient temperature (°C) from the weather payload used in the forecast calculation. |
| `relative_humidity_pct` | number | Relative humidity (%) from the weather payload used in the forecast calculation. |
| `topsoil_moisture_vol_pct` | number | Topsoil moisture content (% vol) from the soil payload used in the forecast calculation. |
| `soil_ph` | number | Soil pH from the soil payload used in the forecast calculation. |

#### Success (`200 OK`) — Extended Payload
```json
{
  "success": true,
  "message": "Yield forecast generated successfully.",
  "data": {
    "forecast_id": 55,
    "listing_id": 101,
    "crop_name": "Wheat",
    "acreage": 12.5,
    "predicted_harvest_date": "2027-01-20",
    "predicted_yield_kg": 18367.65,
    "confidence_score_pct": 88,
    "environmental_index": 0.82,
    "irrigation_advice": "Optimal soil moisture. Maintain standard irrigation schedule.",
    "generated_at": "2026-12-05T11:00:00Z",
    "weather_source": "offline_fixture",
    "soil_source": "offline_fixture",
    "temperature_c": 28.5,
    "relative_humidity_pct": 55.0,
    "topsoil_moisture_vol_pct": 24.5,
    "soil_ph": 7.4
  }
}
```
*(The forecast modal Telemetry Context panel renders these values and provenance labels directly without making a second `GET /api/telemetry/weather` or `/soil` request.)*

---

### 5.5 Endpoint 13: Transporter Console Summary (`GET /dashboard/transporter`)
**Increment 3 Placeholder Retirement (`Plan §1.2 Finding 4, §6.3, §10.3`) & Amendment A1 Extension (`§7`)**:
* **Previous Behavior (Inc-1/Inc-2)**: Returned `200` with `"Dashboard under construction — available in a future increment."`.
* **New Behavior (Inc-3, `FR-LOG-001`, `FR-TRN-007`)**: Returns `200 OK` with the active transporter summary object (no `"under construction"` string), extended by Amendment A1 with two additive verification status keys (`verification_status` and `rejection_reason`) while preserving all existing keys and types (`TC-17` stays green). `GET /dashboard/buyer` and `GET /dashboard/agronomist` remain unchanged; `GET /dashboard/compliance` is replaced by Endpoint 18 (`§6.5`).

#### Role × Outcome Matrix
| Caller Role | Expected Status | Outcome Description |
|---|:---:|---|
| Transporter (`transporter`) | `200 OK` | Returns active transporter summary (`open_jobs_count`, `assigned_count`, `picked_up_count`, `delivered_count`) plus `verification_status` and `rejection_reason`. |
| Farmer / Buyer / Agronomist / Compliance | `403 Forbidden` | `"Access denied. You do not have permission to access this resource."` |
| Unauthenticated | `401 Unauthorized` | `"Authentication required. Please log in."` |

#### Response Payloads
##### Success (`200 OK`)
```json
{
  "success": true,
  "message": "Transporter Console — active in Increment 3.",
  "data": {
    "role": "transporter",
    "open_jobs_count": 2,
    "assigned_count": 1,
    "picked_up_count": 1,
    "delivered_count": 3,
    "verification_status": "verified",
    "rejection_reason": null
  }
}
```
*(When `verification_status` is `"pending"`, `rejection_reason` is `null`; when `"rejected"`, `rejection_reason` holds the compliance officer's recorded reason string.)*

---

### 5.6 Unchanged Endpoints Confirmed Intact (`Plan §6.3, §6.4`)
| Endpoint | Status | Notes |
|---|---|---|
| `POST /api/orders/<id>/cancel` | **Unchanged** | Permitted strictly from `'Escrow_Funded'`; attempts from `'In_Transit'` or `'Delivered'` rejected. |
| `POST /api/orders` | **Unchanged** | Whole-listing rule and `max_temperature_celsius` (`-25.0` to `30.0` °C) untouched. |
| `GET /api/telemetry/weather` & `/soil` | **Unchanged** | Contracts Delta v1.2 §7.1 row 3 and 6-hour caching for all sources remain unchanged. |
| `POST /api/auth/register` (buyer & farmer) | **Unchanged** | Farmer registration untouched; buyer payload, D-INC2-11 all-or-nothing company fields, and `warehouse_gps_latitude`/`warehouse_gps_longitude` (`-90…90`, `-180…180`) untouched; Leaflet map picker only prefills the UI fields. Only `role = "transporter"` branch is added (`§6.1`). |

---

## 6. Module 4: Transporter Onboarding & Compliance Verification Endpoints (`Amendment A1 / D-INC3-02`)

### 6.1 Endpoint 14: Transporter Registration Branch (`POST /api/auth/register`)
Adds the `role = "transporter"` onboarding branch to `POST /api/auth/register`, mirroring the buyer atomic registration pattern (route validates inputs, `verification_service.create_transporter_account` persists `users` and `transporters` atomically with `verification_status = 'pending'`). Buyer and farmer registration paths remain unchanged.

#### Role × Outcome Matrix
| Caller | Input Condition | Expected Status | Outcome Description |
|---|---|---|---|
| Public / Anonymous | Valid account fields + all 5 valid transporter fields, unique username/CNIC/phone | `201 Created` | User + transporter profile created atomically with `verification_status = 'pending'`. |
| Public / Anonymous | Any of the 5 transporter fields missing or empty (all-or-nothing) | `400 Bad Request` | `"Transporter name, phone, CNIC, vehicle type, and plate number are required."` |
| Public / Anonymous | Format failure on any transporter field | `400 Bad Request` | `"Invalid transporter details."` |
| Public / Anonymous | Normalized CNIC already registered | `409 Conflict` | `"CNIC is already registered."` |
| Public / Anonymous | Normalized phone already registered | `409 Conflict` | `"Phone number is already registered."` |
| Public / Anonymous | Username already exists | `409 Conflict` | `"Username already exists."` |

#### Request Specification (`role = "transporter"`)
* **Content-Type**: `application/json`
* **Required Fields (all-or-nothing, alongside base `username`, `password`, `email`, `role = "transporter"`)**:

| Field | Validation Rule | Stored / Normalized As |
|---|---|---|
| `full_name` | 3–100 chars | trimmed |
| `phone` | spaces/dashes stripped; `03XXXXXXXXX` (11 digits) or `+923XXXXXXXXX` | normalized 11-digit `03…` form |
| `cnic` | 13 digits, or dashed `XXXXX-XXXXXXX-X` | normalized 13 digits |
| `vehicle_type` | one of `Truck`, `Pickup`, `Van`, `Tractor Trolley`, `Other` | as given |
| `vehicle_plate` | 3–12 chars: letters, digits, dash, space | trimmed, uppercased |

```json
{
  "username": "new_driver",
  "password": "DriverPass1",
  "email": "driver@agrigrid.pk",
  "role": "transporter",
  "full_name": "Bilal Ahmed",
  "phone": "+92 300-1234568",
  "cnic": "35202-7654321-9",
  "vehicle_type": "Truck",
  "vehicle_plate": "lea-9988"
}
```

#### Response Payloads
##### Success (`201 Created`)
```json
{
  "success": true,
  "message": "Transporter registration successful. Your account is pending verification.",
  "user": {
    "user_id": 18,
    "username": "new_driver",
    "role": "transporter",
    "farmer_id": null,
    "buyer_id": null,
    "transporter_id": 4,
    "verification_status": "pending"
  }
}
```

##### Error Catalogue
* **`400 Bad Request` — Missing / Empty Transporter Fields**:
  ```json
  { "success": false, "error": "Transporter name, phone, CNIC, vehicle type, and plate number are required." }
  ```
* **`400 Bad Request` — Format Validation Failure**:
  ```json
  { "success": false, "error": "Invalid transporter details." }
  ```
* **`409 Conflict` — Duplicate Normalized CNIC**:
  ```json
  { "success": false, "error": "CNIC is already registered." }
  ```
* **`409 Conflict` — Duplicate Normalized Phone**:
  ```json
  { "success": false, "error": "Phone number is already registered." }
  ```
* **`409 Conflict` — Duplicate Username**:
  ```json
  { "success": false, "error": "Username already exists." }
  ```

---

### 6.2 Endpoint 15: List Transporter Verifications (`GET /api/compliance/verifications`)
Lists transporter verification profiles joined to `users.username`, ordered `pending` first, then newest. Served by `backend/compliance.py` (`url_prefix='/api/compliance'`).

#### Role × Outcome Matrix
| Caller Role | Query Parameter | Expected Status | Outcome Description |
|---|---|---|---|
| Compliance Officer (`compliance_officer`) | None or `?status=pending\|verified\|rejected` | `200 OK` | Returns matching transporter verification profiles (`pending` first, then newest). |
| Farmer / Buyer / Transporter / Agronomist | Any | `403 Forbidden` | `"Access denied."` |
| Unauthenticated | Any | `401 Unauthorized` | `"Authentication required. Please log in."` |

#### Request Specification
* **Headers**: `Authorization: Bearer <compliance_officer_jwt>`
* **Query Parameters**:
  * `status` (optional): one of `pending`, `verified`, or `rejected` (when omitted, returns all profiles).

#### Response Payloads
##### Success (`200 OK`)
```json
{
  "success": true,
  "data": [
    {
      "transporter_id": 4,
      "user_id": 18,
      "username": "new_driver",
      "full_name": "Bilal Ahmed",
      "phone": "03001234568",
      "cnic": "3520276543219",
      "vehicle_type": "Truck",
      "vehicle_plate": "LEA-9988",
      "verification_status": "pending",
      "verification_method": null,
      "verified_at": null,
      "verified_by": null,
      "rejection_reason": null,
      "created_at": "2026-12-05T15:00:00Z"
    }
  ]
}
```

##### Error Catalogue
* **`401 Unauthorized`**: `{ "success": false, "error": "Authentication required. Please log in." }`
* **`403 Forbidden`**: `{ "success": false, "error": "Access denied." }`

---

### 6.3 Endpoint 16: Approve Transporter Verification (`POST /api/compliance/verifications/<transporter_id>/approve`)
Transitions a `'pending'` transporter profile to `'verified'`, recording `verification_method = 'officer_review'`, `verified_by`, `verified_at`, and clearing `rejection_reason`.

#### Role × Outcome Matrix
| Caller Role | Target Transporter State | Expected Status | Outcome Description |
|---|---|---|---|
| Compliance Officer (`compliance_officer`) | Exists, `verification_status = 'pending'` | `200 OK` | Profile set to `'verified'`; returns updated profile object. |
| Compliance Officer (`compliance_officer`) | Exists, `verification_status` is `'verified'` or `'rejected'` | `409 Conflict` | `"Transporter is not pending verification."` |
| Compliance Officer (`compliance_officer`) | Unknown `transporter_id` | `404 Not Found` | `"Transporter not found."` |
| Farmer / Buyer / Transporter / Agronomist | Any | `403 Forbidden` | `"Access denied."` |
| Unauthenticated | Any | `401 Unauthorized` | `"Authentication required. Please log in."` |

#### Request Specification
* **Headers**: `Authorization: Bearer <compliance_officer_jwt>`
* **URL Parameter**: `transporter_id` (integer, required)
* **Request Body**: `{}` (Empty JSON object or omitted)

#### Response Payloads
##### Success (`200 OK`)
```json
{
  "success": true,
  "data": {
    "transporter_id": 4,
    "user_id": 18,
    "username": "new_driver",
    "full_name": "Bilal Ahmed",
    "phone": "03001234568",
    "cnic": "3520276543219",
    "vehicle_type": "Truck",
    "vehicle_plate": "LEA-9988",
    "verification_status": "verified",
    "verification_method": "officer_review",
    "verified_at": "2026-12-05T15:10:00Z",
    "verified_by": 9,
    "rejection_reason": null,
    "created_at": "2026-12-05T15:00:00Z"
  }
}
```

##### Error Catalogue
* **`401 Unauthorized`**: `{ "success": false, "error": "Authentication required. Please log in." }`
* **`403 Forbidden`**: `{ "success": false, "error": "Access denied." }`
* **`404 Not Found`**: `{ "success": false, "error": "Transporter not found." }`
* **`409 Conflict`**: `{ "success": false, "error": "Transporter is not pending verification." }`

---

### 6.4 Endpoint 17: Reject Transporter Verification (`POST /api/compliance/verifications/<transporter_id>/reject`)
Transitions a `'pending'` transporter profile to `'rejected'`, recording `verification_method = 'officer_review'`, `verified_by`, `verified_at`, and the required `rejection_reason`.

#### Role × Outcome Matrix
| Caller Role | Target Transporter State & Input | Expected Status | Outcome Description |
|---|---|---|---|
| Compliance Officer (`compliance_officer`) | Exists, `verification_status = 'pending'`, non-empty `reason` | `200 OK` | Profile set to `'rejected'` with recorded reason; returns updated profile object. |
| Compliance Officer (`compliance_officer`) | Missing or empty/whitespace-only `reason` | `400 Bad Request` | `"A rejection reason is required."` |
| Compliance Officer (`compliance_officer`) | Exists, `verification_status` is `'verified'` or `'rejected'` | `409 Conflict` | `"Transporter is not pending verification."` |
| Compliance Officer (`compliance_officer`) | Unknown `transporter_id` | `404 Not Found` | `"Transporter not found."` |
| Farmer / Buyer / Transporter / Agronomist | Any | `403 Forbidden` | `"Access denied."` |
| Unauthenticated | Any | `401 Unauthorized` | `"Authentication required. Please log in."` |

#### Request Specification
* **Headers**: `Authorization: Bearer <compliance_officer_jwt>`
* **URL Parameter**: `transporter_id` (integer, required)
* **Body Schema**:
  ```json
  {
    "reason": "CNIC and plate mismatch against vehicle registration."
  }
  ```

#### Response Payloads
##### Success (`200 OK`)
```json
{
  "success": true,
  "data": {
    "transporter_id": 4,
    "user_id": 18,
    "username": "new_driver",
    "full_name": "Bilal Ahmed",
    "phone": "03001234568",
    "cnic": "3520276543219",
    "vehicle_type": "Truck",
    "vehicle_plate": "LEA-9988",
    "verification_status": "rejected",
    "verification_method": "officer_review",
    "verified_at": "2026-12-05T15:12:00Z",
    "verified_by": 9,
    "rejection_reason": "CNIC and plate mismatch against vehicle registration.",
    "created_at": "2026-12-05T15:00:00Z"
  }
}
```

##### Error Catalogue
* **`400 Bad Request`**: `{ "success": false, "error": "A rejection reason is required." }`
* **`401 Unauthorized`**: `{ "success": false, "error": "Authentication required. Please log in." }`
* **`403 Forbidden`**: `{ "success": false, "error": "Access denied." }`
* **`404 Not Found`**: `{ "success": false, "error": "Transporter not found." }`
* **`409 Conflict`**: `{ "success": false, "error": "Transporter is not pending verification." }`

---

### 6.5 Endpoint 18: Compliance Console Summary (`GET /dashboard/compliance`)
**Amendment A1 Placeholder Retirement (`Amendment A1 §6`)**:
Replaces the Increment 1/2 `"compliance"` placeholder route in `backend/app.py` (removing `"compliance"` from the placeholder loop). Guarded for `compliance_officer` only.

#### Role × Outcome Matrix
| Caller Role | Expected Status | Outcome Description |
|---|:---:|---|
| Compliance Officer (`compliance_officer`) | `200 OK` | Returns the three transporter verification summary counts (`pending_count`, `verified_count`, `rejected_count`). |
| Farmer / Buyer / Transporter / Agronomist | `403 Forbidden` | `"Access denied. You do not have permission to access this resource."` |
| Unauthenticated | `401 Unauthorized` | `"Authentication required. Please log in."` |

#### Response Payloads
##### Success (`200 OK`)
```json
{
  "success": true,
  "message": "Compliance Console — active in Increment 3.",
  "data": {
    "pending_count": 2,
    "verified_count": 1,
    "rejected_count": 0
  }
}
```

##### Error Catalogue
* **`401 Unauthorized`**: `{ "success": false, "error": "Authentication required. Please log in." }`
* **`403 Forbidden`**: `{ "success": false, "error": "Access denied. You do not have permission to access this resource." }`

---

## 7. Master Role × Permission Matrix

Authoritative HTTP status matrix aligned with `AG-PLAN-INC3-001 §8` and `Amendment A1 (D-INC3-02)` (new and changed operations only; all unmodified rows remain per `AG-API-INC2-003 §9`):

| Endpoint / Operation | Farmer | B2B Buyer | Transporter | Agronomist | Compliance | Public / Anon |
|---|---|---|---|---|---|---|
| `GET /api/logistics/jobs` | `403` | `403` | `200` | `403` | `403` | `401` |
| `POST /api/logistics/orders/<id>/claim` | `403` | `403` | `201` *(verified)* / `403` *(pending/rejected)* / `404` / `409` | `403` | `403` | `401` |
| `POST /api/logistics/orders/<id>/pickup` | `403` | `403` | `200` *(assigned)* / `404` / `409` | `403` | `403` | `401` |
| `POST /api/logistics/orders/<id>/deliver` | `403` | `403` | `200` *(assigned)* / `400` / `404` / `409` | `403` | `403` | `401` |
| `POST /api/logistics/orders/<id>/temperature` | `403` | `403` | `201` *(assigned)* / `400` / `404` | `403` | `403` | `401` |
| `GET /api/logistics/orders/<id>` (+ `/temperature`) | `200` *(party)* / `404` | `200` *(party)* / `404` | `200` *(assigned)* / `404` | `403` | `403` | `401` |
| `GET /api/logistics/assigned` | `403` | `403` | `200` | `403` | `403` | `401` |
| `POST /api/orders/<id>/confirm-delivery` | `403` | `200` *(Delivered only)* / `400` / `404` | `403` | `403` | `403` | `401` |
| `POST /api/orders/<id>/dispute` | `200` *(Escrow_Funded / Delivered)* / `400` / `404` | `200` *(Escrow_Funded / Delivered)* / `400` / `404` | `403` | `403` | `403` | `401` |
| `GET /dashboard/transporter` | `403` | `403` | `200` *(real summary + status)* | `403` | `403` | `401` |
| `POST /api/auth/register` *(role=transporter)* | — | — | — | — | — | `201` / `400` / `409` |
| `GET /api/compliance/verifications` | `403` | `403` | `403` | `403` | `200` | `401` |
| `POST /api/compliance/verifications/<id>/approve` | `403` | `403` | `403` | `403` | `200` / `404` / `409` | `401` |
| `POST /api/compliance/verifications/<id>/reject` | `403` | `403` | `403` | `403` | `200` / `400` / `404` / `409` | `401` |
| `GET /dashboard/compliance` | `403` | `403` | `403` | `403` | `200` *(summary counts)* | `401` |
| `GET /api/telemetry/*` | `200` | `200` | `403` | `403` | `403` | `401` |
| `POST /api/yield/predict` | `200` / `404` | `403` | `403` | `403` | `403` | `401` |

---

## 8. Traceability Matrix (Contracts to SRS & Test Suite)

| Endpoint / Route | HTTP Method | Governing SRS (`AG-SRS-INC3-001`) | V-Model Test Binding (`Plan §10.2–10.3 & Amendment A1 §11`) |
|---|---|---|---|
| `/api/logistics/jobs` | `GET` | `FR-LOG-002`, `NFR-SEC-001` | `backend/test_logistics.py::TC-LOG-01` |
| `/api/logistics/orders/<id>/claim` | `POST` | `FR-LOG-003`, `FR-TRN-006`, `NFR-SEC-002`, `NFR-SEC-003` | `backend/test_logistics.py::TC-LOG-02, TC-LOG-03`; `backend/test_transporter_verification.py::TC-TRN-04, TC-TRN-06, TC-TRN-07, TC-TRN-08` |
| `/api/logistics/orders/<id>/pickup` | `POST` | `FR-LOG-004`, `FR-LOG-007`, `NFR-SEC-003` | `backend/test_logistics.py::TC-LOG-04, TC-LOG-05` |
| `/api/logistics/orders/<id>/deliver` | `POST` | `FR-LOG-005`, `FR-LOG-007`, `D-INC3-01` | `backend/test_logistics.py::TC-LOG-06, TC-LOG-07` |
| `/api/logistics/assigned` | `GET` | `FR-LOG-006`, `FR-CCL-003` | `backend/test_logistics.py::TC-LOG-11` |
| `/api/logistics/orders/<id>` | `GET` | `FR-LOG-006`, `FR-CCL-003`, `NFR-SEC-002` | `backend/test_logistics.py::TC-LOG-11` |
| `/api/logistics/orders/<id>/temperature` | `POST` | `FR-CCL-001`, `FR-CCL-002`, `NFR-SEC-002` | `backend/test_coldchain.py::TC-CCL-01..05, TC-CCL-07` |
| `/api/logistics/orders/<id>/temperature` | `GET` | `FR-CCL-002`, `FR-CCL-003`, `NFR-SEC-002` | `backend/test_coldchain.py::TC-CCL-04..06` |
| `/api/orders/<id>/confirm-delivery` | `POST` | `FR-ORD-010`, `D-INC3-01` | `backend/test_logistics.py::TC-LOG-08, TC-LOG-09` |
| `/api/orders/<id>/cancel` | `POST` | `FR-ORD-011` | `backend/test_logistics.py::TC-LOG-10` |
| `/api/orders/<id>/dispute` | `POST` | `FR-ORD-012` | `backend/test_logistics.py::TC-LOG-10` |
| `/api/orders/buyer` & `/api/orders/farmer` | `GET` | `FR-LOG-006`, `FR-CCL-002`, `FR-CCL-003` | `backend/test_escrow_orders.py`, `backend/test_logistics.py` |
| `/api/yield/predict` | `POST` | `FR-TEL-006` | `backend/test_yield_telemetry.py::TC-TEL-05` |
| `/api/auth/register` *(Buyer Map Picker)* | `POST` | `FR-BYR-007` | `backend/test_frontend_contract.py::TC-F3, TC-F4` *(E2E §10.4)* |
| `/api/auth/register` *(Transporter Branch)* | `POST` | `FR-TRN-001`, `FR-TRN-002`, `FR-TRN-003` | `backend/test_transporter_verification.py::TC-TRN-01..03` |
| `/api/compliance/verifications` | `GET` | `FR-TRN-004` | `backend/test_transporter_verification.py::TC-TRN-05` |
| `/api/compliance/verifications/<id>/approve` | `POST` | `FR-TRN-005`, `FR-TRN-006` | `backend/test_transporter_verification.py::TC-TRN-06, TC-TRN-07` |
| `/api/compliance/verifications/<id>/reject` | `POST` | `FR-TRN-005`, `FR-TRN-006` | `backend/test_transporter_verification.py::TC-TRN-07` |
| `/dashboard/compliance` | `GET` | `FR-TRN-004` | `backend/test_transporter_verification.py::TC-TRN-09` |
| `/dashboard/transporter` | `GET` | `FR-LOG-001`, `FR-TRN-007` | `backend/test_auth.py::TC-17`; `backend/test_transporter_verification.py::TC-TRN-09` |

---

## 9. Open Questions & Reconciliations for the Scrum Master

| # | Topic | Status | Architectural Finding & Phase 2 Alignment Note |
|---|---|---|---|
| **1** | **HTTP Status Code for `InvalidOrderStatus` (`400`) on Legacy Order Routes** | **RESOLVED (Owner Ruling, 2026-12-05)** | `backend/services/order_service.py:78-80` defines `InvalidOrderStatus(message, 400)`, verified by `TC-SET-02`, `TC-CAN-03`, and `TC-DSP-02` in `backend/test_escrow_orders.py`. Owner ruled to **keep 400** for `confirm-delivery`, `cancel`, and `dispute` and amend Plan §10.2 (`TC-LOG-09`, `TC-LOG-10`) accordingly. Claim, pickup, and deliver (`POST /api/logistics/orders/<id>/{claim,pickup,deliver}`) retain `409 Conflict`. |
| **2** | **Dispute Invalid-Status Error String (`FR-ORD-012`)** | **RESOLVED (Pinned, 2026-12-05)** | Pinned in Plan §6.5 and §2.5 / §5.2 of this document as `"Only Escrow_Funded or Delivered orders can be disputed."` (`400 Bad Request`). Code update deferred to Phase 2 Task 2.2 (`order_service.py:395` and `TC-DSP-02`). |

---

## 10. Revision History & Verification Sign-Off Block

### 10.1 Revision History

| Version | Date | Author | Description of Changes |
|---|---|---|---|
| **v1.0** | 2026-12-05 | Iqra Fayaz (Architect) & Manahil Sohail (RE) | Initial formal release of Increment 3 API Contracts Delta (`AG-API-INC3-003`) specifying all 8 new `/api/logistics/*` endpoints, updated `confirm-delivery` and `dispute` preconditions, additive order and yield serializer extensions, `/dashboard/transporter` summary payload, verbatim §6.5 error strings, and §8 permission matrix grounded in `AG-PLAN-INC3-001 v1.0` and `AG-SRS-INC3-001 v1.0`. |
| **v1.0 Fix-Up** | 2026-12-05 | Iqra Fayaz (Architect) & Manahil Sohail (RE) | Phase 0 fix-up per owner ruling: pinned `400` unambiguously on `confirm-delivery`/`cancel`/`dispute` (`InvalidOrderStatus`); pinned `"Only Escrow_Funded or Delivered orders can be disputed."` in §2.5 and §5.2; completed §2.5 with both `403` variants (`"Access denied."` vs `@role_required` long string); added `FR-BYR-007` traceability row in §8; pinned `400` `"A delivery temperature reading is only accepted once the order is Delivered."` in §2.5 and §4.1 (`TC-CCL-07`). |
| **v1.1** | 2026-12-05 | Manahil Sohail (RE Track Lead) | Applied **Amendment A1 (Decision D-INC3-02)**: added Module 4 (§6.1–§6.5) specifying `POST /api/auth/register` (`role = "transporter"`), `GET /api/compliance/verifications`, `POST /api/compliance/verifications/<transporter_id>/approve`, `.../reject`, and `GET /dashboard/compliance`; added `403` pending/rejected gate strings to §2.5 and §3.2 (`claim`); added `verification_status` and `rejection_reason` to §5.5 (`GET /dashboard/transporter`); updated §7 permission matrix and §8 traceability (`FR-TRN-001`–`007` -> `TC-TRN-01`–`09`). |

### 10.2 Verification & Validation Sign-Off Block

```
================================================================================
AGRI-GRID SOFTWARE ENGINEERING V&V ACCEPTANCE GATE
Stage: Increment 3 Phase 5 / Amendment A1 Contracts Deliverable
Document ID: AG-API-INC3-003 v1.1
================================================================================

[X] Software Architect & API Designer:
    Name:      Iqra Fayaz
    Role:      System Architect & API Contracts Author
    Signature: I. Fayaz
    Date:      2026-12-05
    Status:    CONTRACTS COMPLETE — SUBMITTED FOR REVIEW

[X] Lead Requirements Engineer:
    Name:      Manahil Sohail
    Role:      Requirements Engineering Track Lead
    Signature: M. Sohail
    Date:      2026-12-05
    Status:    TRACEABILITY VERIFIED AGAINST AG-SRS-INC3-001 v1.1

[ ] Scrum Master & Core Backend Engineer:
    Name:      Ameer Muawiyah
    Role:      Project Manager, Scrum Master & Core Backend Engineer
    Signature: __________________________________
    Date:      __________________________________
    Status:    PENDING REVIEW & APPROVAL
================================================================================
```

*End of Increment 3 API Contracts Delta — Document ID: AG-API-INC3-003 v1.1*
