# Software Requirements Specification (SRS) Addendum
## Increment 4: Transporter Payments (Buyer-Paid Delivery Fees, Separate Fee Escrow & Transporter Wallets)

| Field | Value |
|---|---|
| **Project Name** | Agri-Grid: Smart Agriculture & Food Security Ecosystem |
| **Document ID** | `AG-SRS-INC4-001` |
| **Version** | 1.0 (Increment 4 SRS Addendum — Phase 0 Deliverable) |
| **Prepared By** | Manahil Sohail (Requirements Engineer — RE Track Lead) |
| **Reviewed By** | Ameer Muawiyah (Scrum Master + Core Backend Engineer) |
| **Date** | 2026-12-06 |
| **Governing Document** | Increment 4 Master Plan (`AG-PLAN-PAY-001 v1.0`, approved 2026-12-06) |
| **Baseline Reference** | Increment 1 SRS (`AG-SRS-INC1-001 v1.1`), Increment 2 SRS Addendum (`AG-SRS-INC2-001 v1.3`), Increment 3 SRS Addendum (`AG-SRS-INC3-001 v1.1`), Transporter Payments Decision Note (`2026-12-05`) |
| **Location** | `./Documentation/Increment_4_SRS_Addendum.md` |

---

## Table of Contents

1. [Introduction & Governing Context](#1-introduction--governing-context)
   - 1.1 Purpose & Scope Boundary
   - 1.2 Document Conventions & Requirement Prefixes
   - 1.3 References & Source Document Hierarchy
   - 1.4 Settled Governing Decisions & Policy Constants
   - 1.5 Baseline Confirmation & Invariant Rules
2. [Overall System Evolution & Explicit Scope Boundaries](#2-overall-system-evolution--explicit-scope-boundaries)
   - 2.1 System Actors Status in Increment 4
   - 2.2 Explicit Out-of-Scope Specifications
   - 2.3 Architectural Seams Preserved
3. [Module 1: Transporter Payments Requirements (`FR-PAY`)](#3-module-1-transporter-payments-requirements-fr-pay)
4. [Non-Functional Requirements Status](#4-non-functional-requirements-status)
5. [Requirements Count Reconciliation & Feature Coverage Summary](#5-requirements-count-reconciliation--feature-coverage-summary)
6. [Revision History & V&V Sign-Off](#6-revision-history--vv-sign-off)

---

## 1. Introduction & Governing Context

### 1.1 Purpose & Scope Boundary
This document is the formal **Software Requirements Specification (SRS) Addendum** for **Increment 4 (Transporter Payments: Buyer-Paid Delivery Fees, Separate Fee Escrow & Transporter Wallets)** of the Agri-Grid Smart Agriculture & Food Security Ecosystem. Extending the certified Increment 1 SRS (`AG-SRS-INC1-001 v1.1`), Increment 2 SRS Addendum (`AG-SRS-INC2-001 v1.3`), and Increment 3 SRS Addendum (`AG-SRS-INC3-001 v1.1`) without restating unchanged baseline specifications, it defines all **8** new functional requirements introduced in Increment 4.

Increment 4 closes the payment loop around the verified delivery lifecycle established in Increment 3: the buyer posts a delivery fee at checkout at or above a server-computed minimum floor, the system holds the fee in a dedicated escrow table (`delivery_fee_holdings`) separate from crop money, allows raise-only repricing while the job remains unclaimed, displays the fee across transporter and party order lists, and on buyer confirmation atomically credits the crop amount to the farmer and the delivery fee to the transporter's wallet (`transporter_wallets`). Pre-pickup cancellation refunds both crop and fee; dispute freezes both.

### 1.2 Document Conventions & Requirement Prefixes
Requirements in this addendum utilize standard RFC 2119 keyword semantics:
- **SHALL**: Absolute, mandatory system requirement.
- **SHOULD**: Strongly recommended engineering standard / target; deviation requires written Scrum Master approval.
- **MAY**: Permissible architectural extension.

New requirement family defined in this addendum:
- `FR-PAY`: Transporter Payments (`FEAT-PAY-01` through `FEAT-PAY-07`)

### 1.3 References & Source Document Hierarchy
In case of ambiguity, precedence is resolved strictly in the following order:
1. `Architecture Blueprints/Increment_4/0_Increment_4_Master_Plan.md` (`AG-PLAN-PAY-001 v1.0`, approved 2026-12-06) — Governing Execution Plan.
2. `Architecture Blueprints/Increment_4/4_Increment_4_Payments_Decision_Note.md` (approved 2026-12-05) — Settled Design Decisions.
3. `This Document` (`AG-SRS-INC4-001 v1.0`) — Increment 4 Detailed Requirements Specification.
4. `Documentation/Increment_3_SRS_Addendum.md` (`AG-SRS-INC3-001 v1.1`), `Documentation/Increment_2_SRS_Addendum.md` (`AG-SRS-INC2-001 v1.3`), and `Architecture Blueprints/Increment_1/1_Farmer_Dashboard_SRS.md` (`AG-SRS-INC1-001 v1.1`) — Prior Baseline Specifications.

### 1.4 Settled Governing Decisions & Policy Constants
The functional requirements in Section 3 rest directly on the settled design decisions (`Plan §13.1`) and owner rulings (`Plan §13.2`, ratified 2026-12-06):

1. **Increment Numbering (Q1 Ruling)**: Transporter Payments is designated **Increment 4**; the Agronomist / full Compliance roadmap shifts to **Increment 5**.
2. **Buyer Pays — Load-Board Model (§13.1)**: The buyer posts and funds the full delivery fee alongside crop checkout. The farmer's agreed crop price (`orders.total_amount_pkr` and `escrow_holdings.held_amount_pkr`) is never reduced by transport costs. Claiming a job accepts the posted fee.
3. **Separate Fee Holding & Raise-Only Repricing (§13.1)**: The fee is held in `delivery_fee_holdings` (`1:1` with `orders`, separate from `escrow_holdings`). While an order is `'Escrow_Funded'` and unclaimed, the buyer may first-post or strictly increase the fee, immediately escrowing the difference from the buyer's wallet; the fee may never decrease.
4. **Rate-Card Policy Constants (Q2 Ruling — Owner-Pinned 2026-12-06)**:
   - `RATE_PKR_PER_TONNE_KM = 30` (PKR per tonne-kilometre)
   - `MIN_FEE_PKR = 2500` (flat minimum fee in PKR, and sole floor when buyer warehouse coordinates are NULL)
   - **Floor Formula**: `distance_km` is the unrounded haversine distance (Earth radius `6371.0 km`) between `listings` GPS and `buyers` warehouse GPS (reported rounded to 3 decimal places in quote responses, or `null` when either warehouse coordinate is NULL); `tonnes = quantity_kg / 1000`; `floor_fee_pkr = max(MIN_FEE_PKR, ceil(distance_km × tonnes × RATE_PKR_PER_TONNE_KM))`.
   - These policy constants live exclusively in `backend/services/payments_service.py` (never duplicated in the frontend) and are recomputed server-side inside checkout and raise transactions.
5. **Fee-Optional API Seam vs. Checkout Form Requirement (Q3 Ruling & Resolution 1)**: `delivery_fee_pkr` is **optional at the API level** (`POST /api/orders`) so fee-less API callers and existing certified tests follow the unchanged legacy path (`FR-PAY-008`) without re-sequencing, while the **marketplace checkout form** (`frontend/buyer_dashboard.html` / `frontend/js/buyer.js`) requires a fee at or above the floor before submission. First-posting via `POST /api/orders/<id>/delivery-fee` (`FR-PAY-003`) closes the gap for any unclaimed fee-less order.
6. **Farmer Visibility of Delivery Fee (Q4 Ruling)**: Both `delivery_fee_pkr` and `fee_status` are exposed on `GET /api/orders/farmer` symmetrically with `GET /api/orders/buyer`, `GET /api/logistics/jobs`, and `GET /api/logistics/assigned`.
7. **Dedicated Quote Endpoint (Q5 Ruling)**: `POST /api/orders/delivery-fee-quote` computes the per-buyer floor separately from the public marketplace catalog endpoints.
8. **D-INC3-01 Unchanged**: Buyer confirmation (`POST /api/orders/<id>/confirm-delivery`) remains the **only** trigger that releases money, settling crop escrow to the farmer wallet and fee holding to the transporter wallet in one atomic transaction. No timed auto-release exists for either holding, and `backend/services/escrow_service.py` remains untouched.
9. **Symmetric Cancel & Dispute (§13.1)**: Cancelling an `'Escrow_Funded'` order refunds both crop escrow and fee holding to the buyer under the same trigger; disputing an `'Escrow_Funded'` or `'Delivered'` order freezes both holdings in `'DISPUTED'` status with no money movement.

### 1.5 Baseline Confirmation & Invariant Rules
1. **Sacrosanct Automated Gate**: All **148** certified checks through Increment 3 (`backend/run_gate.py`) remain 100% green at every phase boundary, executed strictly via `python backend/run_gate.py` against an isolated DB copy. **Zero existing test files are modified** in Increment 4 (`Plan §10.1`).
2. **Untouched Money Core (`escrow_service.py`)**: `backend/services/escrow_service.py` maintains an empty diff throughout Increment 4; all fee primitives live in `backend/services/payments_service.py` and integrate via surgical hooks in `order_service.py` and list serializers.
3. **Zero-Trust Identity**: Buyer, farmer, and transporter identities derive exclusively from verified JWT claims; wallet balances and order/delivery ownership checks never trust request-supplied tenant IDs.
4. **Canonical Database Anchor**: Migration `007_transporter_payments.sql` expands `backend/database/agrigrid.db` from **14** tables (schema version **6**) to **16** tables (schema version **7**) by adding `transporter_wallets` and `delivery_fee_holdings` under SHA-256 checksum and `foreign_key_check` guards, altering zero existing tables or rows.

---

## 2. Overall System Evolution & Explicit Scope Boundaries

### 2.1 System Actors Status in Increment 4

| # | Actor | Increment 3 Status | Increment 4 Status | Permitted Operational Capabilities in Increment 4 |
|---|---|---|---|---|
| 1 | **Farmer** | Active | Active (Extended) | Existing crop CRUD, pricing, yield forecast, and order tracking, now also viewing `delivery_fee_pkr` and `fee_status` on incoming orders (Q4). |
| 2 | **B2B Buyer** | Active | Active (Extended) | Requesting delivery-fee quotes (`POST /api/orders/delivery-fee-quote`), posting required fees via checkout UI (optional at API), raising/first-posting fees on unclaimed `'Escrow_Funded'` orders (`POST /api/orders/<id>/delivery-fee`), confirming `'Delivered'` orders (triggering split settlement), cancelling `'Escrow_Funded'` orders (dual refund), and disputing (dual freeze). |
| 3 | **Transporter** | Active (Verified) | Active (Extended) | Existing verified job claim, pickup, delivery, and cold-chain logging, now seeing posted `delivery_fee_pkr` and `fee_status` on the job board and assigned list, and reading their own internal wallet balance (`GET /api/transporter/wallet` and UI wallet pill). |
| 4 | **Compliance Officer** | Active (Verification Only) | Active (Verification Only) | Existing transporter verification queue and approve/reject actions unchanged. |
| 5 | **Agronomist** | Placeholder (Inc 4 roadmap) | Placeholder (Inc 5) | Shifted to Increment 5 per Q1 ruling; HTTP 403 Forbidden on all operational routes and placeholder experience untouched. |
| 6 | **Public Consumer** | Not Implemented | Not Implemented | Public provenance storyboard deferred. |

### 2.2 Explicit Out-of-Scope Specifications
Per `Plan §3` and the Decision Note, the following capabilities SHALL NOT be implemented in Increment 4:
1. **Bidding / Negotiation**: No transporter counter-offers and no buyer bid solicitation; claiming a job accepts its posted fee.
2. **Farmer-Paid or Split Delivery Fees**: The buyer pays the full fee; farmer crop proceeds are never reduced by delivery costs.
3. **Withdrawal / Payout Rails**: `transporter_wallets` is an internal ledger balance mirroring `farmer_wallets` and `buyer_wallets`, with zero bank/mobile-money cash-out endpoints or columns.
4. **Release Trigger Changes**: Buyer confirmation remains the sole release trigger (`D-INC3-01`); zero schedulers, timers, or `auto_timeout` strings are permitted.
5. **Dispute Adjudication Workflow**: Dispute remains freeze-only; post-dispute arbitration and settlement remain deferred to Increment 5.
6. **Backfill of Pre-Existing Orders**: Existing unclaimed `'Escrow_Funded'` orders gain a fee only via buyer first-posting (`FR-PAY-003`); no automatic fee backfill is performed at migration time.
7. **Route Optimization, ETA, or Dynamic / Per-Transporter Rate Cards**: Haversine distance computes the fee floor only; no ETA, multi-stop routing, surge pricing, ratings-based rates, or per-transporter rate cards exist.

### 2.3 Architectural Seams Preserved
- **Dispute Adjudication Seam (`Plan §12`)**: `delivery_fee_holdings.fee_status = 'DISPUTED'` mirrors `escrow_holdings.escrow_status = 'DISPUTED'`, and `release_delivery_fee` / `refund_delivery_fee` accept explicit `trigger` parameters for future adjudication resolution.
- **Ledger Audit Seam**: Paired transaction references (`TRIGGER:buyer_confirmation;REF:TX-<order_id>-SETTLE` vs. `TRIGGER:buyer_confirmation;REF:TX-<order_id>-FEE`, and symmetric `…-FEE-REFUND`) plus `released_at` allow future earnings-history read models without schema changes.
- **Policy Isolation Seam**: Centralizing `RATE_PKR_PER_TONNE_KM = 30` and `MIN_FEE_PKR = 2500` in `payments_service.py` supports future distance bands or vehicle-type tariffs without modifying API endpoints or tables.

---

## 3. Module 1: Transporter Payments Requirements (`FR-PAY`)

| Req ID | Requirement Statement | Priority | Plan Trace | Feature Trace | Test-Case Trace | Verification Method |
|---|---|:---:|---|---|---|---|
| **FR-PAY-001** | The checkout endpoint SHALL accept an optional `delivery_fee_pkr`; when present, the fee SHALL be a positive number at or above the computed floor (§4.4), and the system SHALL escrow it in a dedicated fee holding, separate from the crop escrow, inside the checkout transaction. When absent, the order SHALL carry no fee holding and SHALL behave exactly as an Increment 2/3 order. | SHALL | Plan §2.2, §4.1, §4.3, §5.2, §6.2, §13.2 (Q3) | `FEAT-PAY-02` | `backend/test_transporter_payments.py::TC-PAY-03, TC-PAY-04, TC-PAY-07` | Reject non-numeric or below-floor fees with HTTP 400 and zero state mutation (`TC-PAY-03`); verify valid fee debits crop + fee separately while keeping `total_amount_pkr` and `escrow_holdings` crop-only (`TC-PAY-04`); verify omitted fee creates no fee holding (`TC-PAY-07`). |
| **FR-PAY-002** | The system SHALL compute a delivery-fee quote for a listing: the haversine distance between the listing GPS and the calling buyer's warehouse GPS, and `floor_fee_pkr = max(MIN_FEE_PKR, ceil(distance_km × (quantity_kg / 1000) × RATE_PKR_PER_TONNE_KM))`. When either warehouse coordinate is NULL, the floor SHALL be `MIN_FEE_PKR` and the quote SHALL report `floor_basis: "flat_minimum"` (otherwise `"distance"`). | SHALL | Plan §2.2, §4.4, §6.1, §13.2 (Q2, Q5) | `FEAT-PAY-01` | `backend/test_transporter_payments.py::TC-PAY-01, TC-PAY-02` | Assert `POST /api/orders/delivery-fee-quote` matches exact worked equator and real-coordinate haversine distance + floor arithmetic with `floor_basis: "distance"` (`TC-PAY-01`), and returns `distance_km: null`, `floor_fee_pkr: 2500`, `floor_basis: "flat_minimum"` when warehouse GPS is NULL (`TC-PAY-02`). |
| **FR-PAY-003** | While an order is `Escrow_Funded` and has no `deliveries` row, the owning buyer SHALL be able to set the fee (first-posting on a fee-less order) or increase it; the new fee SHALL be at or above the floor and strictly greater than the currently held fee; the increase SHALL be debited from the buyer's wallet and added to the fee holding in the same transaction. A decrease, an equal amount, a claim, or any other order status SHALL make the operation fail with no state change. | SHALL | Plan §2.2, §4.2, §6.1, §7.3 | `FEAT-PAY-03` | `backend/test_transporter_payments.py::TC-PAY-05` | Assert `POST /api/orders/<id>/delivery-fee` debits only the delta on raise, creates holding on legacy first-post, and returns HTTP 400/404 with unchanged DB state on equal, decrease, below-floor, insufficient balance, post-claim, or non-owner calls (`TC-PAY-05`). |
| **FR-PAY-004** | The job board, the assigned-deliveries list, and the buyer and farmer order lists SHALL expose `delivery_fee_pkr` and `fee_status` for each order (both `null` when no fee holding exists), so the posted rate is visible to a transporter before claiming. | SHALL | Plan §2.2, §4.5, §6.2, §6.3, §7.2, §7.3, §13.2 (Q4) | `FEAT-PAY-07` | `backend/test_transporter_payments.py::TC-PAY-10` | Verify `GET /api/logistics/jobs`, `GET /api/logistics/assigned`, `GET /api/orders/buyer`, and `GET /api/orders/farmer` return matching `delivery_fee_pkr` and `fee_status` for fee-backed orders and `null` / `null` for legacy orders (`TC-PAY-10`). |
| **FR-PAY-005** | On buyer confirmation of a `Delivered` order, the system SHALL release the crop escrow to the farmer exactly as today and SHALL release the fee holding to the assigned transporter's wallet in the same transaction, recording the fee reference `TRIGGER:buyer_confirmation;REF:TX-<order_id>-FEE`. An order without a fee holding SHALL settle exactly as today. | SHALL | Plan §2.2, §4.2, §4.3, §6.2, §8, §13.1 (D-INC3-01) | `FEAT-PAY-05` | `backend/test_transporter_payments.py::TC-PAY-06, TC-PAY-07` | Confirm a `'Delivered'` fee order and verify farmer receives exact crop total, transporter receives exact fee, both holdings move to `'RELEASED'`, and distinct `…-SETTLE` and `…-FEE` refs persist (`TC-PAY-06`); confirm fee-less order settles identically to Increment 3 (`TC-PAY-07`). |
| **FR-PAY-006** | Cancelling an `Escrow_Funded` order SHALL refund the fee holding to the buyer in the same transaction as the crop refund, recording `TRIGGER:<trigger>;REF:TX-<order_id>-FEE-REFUND`, where `<trigger>` is the crop refund's trigger. Disputing an order SHALL mark the fee holding `DISPUTED` in the same transaction, moving no money. | SHALL | Plan §2.2, §4.3, §5.2, §6.2, §8 | `FEAT-PAY-06` | `backend/test_transporter_payments.py::TC-PAY-08, TC-PAY-09` | Verify buyer and farmer pre-pickup cancellations refund crop + fee to buyer wallet with matching triggers and `…-FEE-REFUND` ref (`TC-PAY-08`), and dispute marks both holdings `'DISPUTED'` with zero balance movement and NULL fee `released_at`/`release_tx_ref` (`TC-PAY-09`). |
| **FR-PAY-007** | The system SHALL maintain one wallet per transporter (`transporter_wallets`), created on first credit or first balance read with balance `0.00`; a transporter SHALL be able to read only their own balance via `GET /api/transporter/wallet`. | SHALL | Plan §2.2, §4.2, §5.2, §6.1, §6.5 | `FEAT-PAY-04` | `backend/test_transporter_payments.py::TC-PAY-06, TC-PAY-10` | Verify wallet credit on settlement (`TC-PAY-06`), `GET /api/transporter/wallet` returning credited balance or get-or-created `0.0` for an unpaid transporter, HTTP 403 for non-transporter roles, and HTTP 401 anonymously (`TC-PAY-10`). |
| **FR-PAY-008** | Orders created without a fee SHALL pass through checkout, claim, delivery, confirmation, cancellation, and dispute with no fee holding created, no fee amount credited or refunded, and no change to any existing response field, status, or error. | SHALL | Plan §2.2, §4.1, §4.2, §8, §10.1, §13.2 (Q3) | `FEAT-PAY-02`, `FEAT-PAY-05`, `FEAT-PAY-06` | `backend/test_transporter_payments.py::TC-PAY-07` | Execute fee-less checkout, confirm, and cancel end-to-end and assert zero rows in `delivery_fee_holdings`, zero transporter credits/refunds, and byte-identical legacy behaviour alongside all 148 existing gate checks (`TC-PAY-07`). |

---

## 4. Non-Functional Requirements Status

Per `Plan §2.2` and `§10.1`, **NO new Non-Functional Requirements (NFRs)** are added in Increment 4 (`+0` NFRs). All **23** existing NFRs established in Increment 1 and Increment 2 remain active and binding without modification:
- **Zero-Trust & Role Boundaries (`NFR-SEC-001`, `NFR-SEC-002`)**: Buyer, farmer, and transporter IDs derive solely from verified JWT claims; cross-buyer fee quotes/raises and non-transporter wallet requests respect strict 403/404 ownership boundaries.
- **ACID Transaction & Money-Flow Integrity (`NFR-SEC-003`)**: Checkout dual debits, raise-only fee increases, split confirmation settlements, dual cancel refunds, and dual dispute freezes execute inside single `BEGIN IMMEDIATE` transactions, enforced at DB level by `delivery_fee_holdings.order_id UNIQUE`, `CHECK(held_amount_pkr > 0)`, and `CHECK(balance_pkr >= 0)` on `transporter_wallets`.
- **Migration & Regression Integrity (`NFR-REL-002`, `NFR-REL-003`)**: Migration `007` executes under SHA-256 checksum and `foreign_key_check` guards, `backend/services/escrow_service.py` stays unmodified, and the full V-Model gate (`158 / 158`) runs exclusively via `python backend/run_gate.py` against an isolated DB copy.
- **UI & Currency Standards (`NFR-USE-001`, `NFR-USE-002`, `NFR-USE-003`)**: Checkout breakdown, fee raise modal, wallet pill, and fee columns follow Terra × Terracotta tokens, `Rs` formatting, API-supplied values (zero client-side rate-card constants), and synchronous anti-FOUC authentication guards.

---

## 5. Requirements Count Reconciliation & Feature Coverage Summary

| Increment / Category | Functional Requirements (FR) | Non-Functional Requirements (NFR) | Cumulative Total |
|---|---:|---:|---:|
| **Certified Baseline (Increments 1, 2 & 3 incl. Amendment A1)** | 153 | 23 | 176 |
| **Increment 4 Delta (`FR-PAY`: 8)** | +8 | +0 | +8 |
| **Reconciled Project Total (After Increment 4)** | **161** | **23** | **184** |

- **Official Reconciled Count**: **184 total (161 functional + 23 non-functional)**.
- **NFR Delta Confirmation**: Increment 4 adds **0** new non-functional requirements (`23` retained unchanged).
- **Feature & Test Coverage**: All seven §2.1 features (`FEAT-PAY-01` through `FEAT-PAY-07`) and all ten planned test cases (`TC-PAY-01` through `TC-PAY-10`) are traced directly by `FR-PAY-001` through `FR-PAY-008`, with zero unmapped features, zero unmapped requirements, and zero unmapped test cases.

---

## 6. Revision History & V&V Sign-Off

### 6.1 Revision History

| Version | Date | Author | Description of Changes |
|---|---|---|---|
| **v1.0** | 2026-12-06 | Manahil Sohail (Lead Requirements Engineer) | Initial formal release of Increment 4 SRS Addendum (`AG-SRS-INC4-001`) specifying all 8 Transporter Payments functional requirements (`FR-PAY-001`–`FR-PAY-008`), pinned rate-card policy constants (`RATE_PKR_PER_TONNE_KM = 30`, `MIN_FEE_PKR = 2500`), settled §13.1/§13.2 rulings (Q1–Q5, `D-INC3-01` preserved), full feature (`FEAT-PAY-01`–`07`) and test-case (`TC-PAY-01`–`10`) traceability, `+0` NFR confirmation, and reconciled total of 184 requirements (161 functional + 23 non-functional). |

### 6.2 Verification & Validation Sign-Off

| Role | Name | Status | Signature / Date |
|---|---|---|---|
| **Requirements Engineer** | Manahil Sohail | COMPLETE — SUBMITTED FOR REVIEW | M. Sohail (2026-12-06) |
| **Scrum Master & Core Backend Engineer** | Ameer Muawiyah | PENDING REVIEW & APPROVAL | __________________________________ |

*End of Increment 4 SRS Addendum — Document ID: AG-SRS-INC4-001 v1.0*
