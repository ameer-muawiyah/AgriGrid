# Master Document: Transporter Payments Increment Master Plan
## Buyer-Paid Delivery Fees, Separate Fee Escrow & Transporter Wallets

| Field | Value |
|---|---|
| **Project Name** | AgriGrid: Smart Agriculture & Food Security Ecosystem |
| **Document ID** | `AG-PLAN-PAY-001` |
| **Version** | 1.0 (APPROVED — owner rulings recorded in §13.2) |
| **Prepared By** | Muse (draft for Ameer Muawiyah, Scrum Master + Core Backend Engineer) |
| **Reviewed By** | Ameer Muawiyah (Scrum Master) — APPROVED 2026-12-06, with the recommended rulings on Q1–Q5 |
| **Date** | 2026-12-06 |
| **Target Stage** | Increment 4 — Transporter Payments (per the Q1 ruling, §13.2) |
| **Methodology** | Agile-Incremental Hybrid with V-Model Continuous Verification & Validation |
| **Source Documents** | `agrigrid-transporter-payments-decision-note.md` (APPROVED design, 2026-12-05), `AG-PLAN-INC3-001` (v1.0 + Amendment A1), `INCREMENT_3_INTEGRATION_REPORT.md`, `Documentation/Increment_3_API_Contracts_Delta.md` |

> **Status: APPROVED v1.0 (2026-12-06).** This plan converts the approved transporter-payments decision note into an executable increment design. The settled decisions in §13.1 are not open for re-litigation. The owner ruled on §13.2 on 2026-12-06, approving the plan's recommendations on all five questions (recorded at the end of §13.2). Phase 0 may start; no code is written before Phase 0 completes.

---

## Table of Contents
1. [Overview & Baseline Confirmation](#1-overview--baseline-confirmation)
2. [Scope Statement & New Requirements](#2-scope-statement--new-requirements)
3. [Explicitly Out of Scope](#3-explicitly-out-of-scope)
4. [Architecture & Design Resolutions](#4-architecture--design-resolutions)
5. [Data Model Delta & Persistence Schema](#5-data-model-delta--persistence-schema)
6. [API Contracts Sketch](#6-api-contracts-sketch)
7. [Frontend Plan](#7-frontend-plan)
8. [Money-Flow Invariants](#8-money-flow-invariants)
9. [Work Breakdown Structure & Sprint Phases](#9-work-breakdown-structure--sprint-phases)
10. [Verification & Validation Strategy](#10-verification--validation-strategy)
11. [Risk Analysis & Mitigation Engineering](#11-risk-analysis--mitigation-engineering)
12. [Future-Increment Readiness & Architectural Seams](#12-future-increment-readiness--architectural-seams)
13. [Decisions & Open Questions](#13-decisions--open-questions)

---

## 1. Overview & Baseline Confirmation

Increment 3 made the transporter a real, verified actor who claims, carries, and delivers the crop — but the transporter is still the only actor in AgriGrid who is never paid through the system. There is no transporter wallet; the transport payment happens entirely outside AgriGrid. By the production-ready standard adopted on 2026-12-05, that is the same class of hole the missing transporter registration was. This increment closes it: the buyer posts a delivery fee at checkout, the fee is escrowed separately from the crop money, and buyer confirmation — the existing, only release trigger — pays the crop amount to the farmer and the fee to the transporter in one atomic settlement.

### 1.1 Baseline Status Confirmation
A first-hand audit of the AgriGrid repository (`main`, after Increment 3) confirmed the baseline this plan builds on:

- **Automated V-Model Test Gate:** `backend/run_gate.py` (SUITES list, lines 42–53) runs 12 suites against an isolated temp-DB copy only: auth 17, crops 23, frontend contract 5, marketplace 20, escrow orders 18, yield/telemetry 12, farmer wallet 4, AI explainer 14, launcher 8, logistics 11, coldchain 7, transporter verification 9 — **148 / 148 passing**. Standing rule: the gate runs only via `python backend/run_gate.py` or on a scratch copy, never by running suites directly in the live workspace.
- **Schema:** version **6** (migrations 001–006 applied), **14 tables**. The migrator (`backend/database/migrate.py`) enforces SHA-256 checksums and a whole-schema `foreign_key_check` before committing any migration. `PRAGMA foreign_keys = ON`, WAL mode.
- **Money core (certified, Increment 2):** whole-listing checkout only; server-computed totals; `create_order` (`backend/services/order_service.py:92`) opens `BEGIN IMMEDIATE` before all precondition SELECTs (:107), checks the buyer wallet against the crop total, debits it, inserts the order and the `escrow_holdings` row, and returns `remaining_wallet_balance_pkr`. Escrow release/refund live in `backend/services/escrow_service.py` (`release_escrow` :27, `refund_escrow` :80) and execute **inside the caller's transaction** — neither function opens or commits its own.
- **Order lifecycle (as extended by Increment 3):** `confirm_delivery` (`order_service.py:219`) requires `Delivered`, preserves the transporter's `delivered_at`, and calls `release_escrow(conn, order_id, "buyer_confirmation")` (:254). `cancel_order` (:271) is `Escrow_Funded`-only and calls `refund_escrow` with trigger `buyer_cancellation` / `farmer_cancellation` (:311). `dispute_order` (:347) accepts `Escrow_Funded` or `Delivered` and sets `escrow_holdings.escrow_status = 'DISPUTED'` in place.
- **Coordinates already stored:** `listings.gps_latitude / gps_longitude` are `NOT NULL` (`backend/database/schema.sql:142-143`); `buyers.warehouse_gps_latitude / warehouse_gps_longitude` are nullable (migration `002`, lines 38–39). Both endpoints of every delivery route therefore already exist in the database; no code computes a distance today.
- **Delivery visibility:** `get_open_jobs` (`backend/services/logistics_service.py:231`) and `get_assigned_deliveries` (:306) already join orders, listings, and buyers (including warehouse GPS). Buyer/farmer order lists share one serializer pattern: `_ORDER_DELIVERY_SELECT_COLS` + `_ORDER_DELIVERY_LEFT_JOINS` (`order_service.py:416-431`) consumed by `get_buyer_orders` (:444) and `get_farmer_orders` (:500).
- **Wallet pattern:** `GET /api/farmer/wallet` (`backend/wallet.py`, blueprint prefix `/api/farmer`) is farmer-only (403 `"Access denied."` for other roles) and returns `{"balance_pkr": <float>}`; `get_farmer_wallet_balance` (`escrow_service.py:132`) returns `0.0` for a missing wallet row — the row is created by settlement, never by the read.
- **The gap, in code:** migration `005` created `transporters` with the explicit note "No wallet table". There is no `transporter_wallets` table, no fee field on any order payload, and no code path that credits a transporter. Every fee seam in this plan is new; every crop-money seam is reused.

### 1.2 Design Principles
1. **Additive, never invasive.** The certified crop-money flow keeps its exact amounts, statuses, and transaction references. The fee is a parallel holding, never folded into `orders.total_amount_pkr` or `escrow_holdings.held_amount_pkr`.
2. **`escrow_service.py` is not modified.** Fee escrow logic lives in a new service (§4.2). An empty diff on `escrow_service.py` is a phase-gate check, not a preference.
3. **One release trigger.** Buyer confirmation remains the only event that releases money (D-INC3-01 stands). No scheduler, no auto-release for the fee, no new trigger strings for crop escrow.
4. **The server computes the floor; the client only displays it.** The quote endpoint is advisory. Checkout and raise recompute the floor from persisted coordinates and quantity inside their transactions.

---

## 2. Scope Statement & New Requirements

The buyer, as shipper, posts a delivery fee when purchasing a crop. The system guarantees the fee is at least a computed floor (distance × tonnage against a pinned rate card), escrows the fee separately at checkout, lets the buyer raise — never lower — the fee while the job is unclaimed, shows the fee to transporters before they claim, and on buyer confirmation splits the settlement: crop escrow to the farmer, fee to the claiming transporter's wallet. Cancel before pickup refunds both amounts; dispute freezes both.

```
┌────────────────────────────────────────────────────────────────────────┐
│                    TRANSPORTER PAYMENTS CORE PILLARS                   │
├────────────────────────┬───────────────────────────────────────────────┤
│ Posted Fee (Load Board)│ Buyer posts the fee at checkout; the board    │
│                        │ shows it before claim — first to accept       │
│                        │ takes the job at that rate.                   │
├────────────────────────┼───────────────────────────────────────────────┤
│ Computed Floor         │ distance × tonnage vs a pinned rate card;     │
│                        │ below-floor fees are rejected at checkout     │
│                        │ and at raise time.                            │
├────────────────────────┼───────────────────────────────────────────────┤
│ Separate Fee Escrow    │ The fee is held in its own table, debited     │
│                        │ with — never inside — the crop escrow.        │
├────────────────────────┼───────────────────────────────────────────────┤
│ Raise-Only Repricing   │ While unclaimed, the buyer may increase the   │
│                        │ fee (difference escrowed immediately); the    │
│                        │ fee may never decrease.                       │
├────────────────────────┼───────────────────────────────────────────────┤
│ Split Settlement       │ Buyer confirmation releases crop → farmer     │
│                        │ and fee → transporter wallet, atomically,     │
│                        │ under two distinct transaction references.    │
└────────────────────────┴───────────────────────────────────────────────┘
```

### 2.1 In-Scope Features & Document Traceability Matrix

| Feature ID | Feature Name | Detailed Description | Primary Actor |
|---|---|---|---|
| **FEAT-PAY-01** | Delivery-Fee Quote | Server computes the route distance and the minimum fee for a listing from stored GPS coordinates and the listing quantity. | Buyer |
| **FEAT-PAY-02** | Fee Posting at Checkout | Buyer includes a delivery fee at checkout; it is validated against the floor and escrowed separately in the same transaction. | Buyer |
| **FEAT-PAY-03** | Raise-Only Repricing | Buyer increases (or first-posts) the fee on an unclaimed `Escrow_Funded` order; the difference is escrowed immediately. | Buyer |
| **FEAT-PAY-04** | Transporter Wallet | New wallet per transporter; credited only by fee release; balance readable by its owner. | Transporter |
| **FEAT-PAY-05** | Split Release | Buyer confirmation releases the crop escrow to the farmer and the fee holding to the assigned transporter, atomically. | Buyer (trigger) |
| **FEAT-PAY-06** | Symmetric Cancel / Dispute | Pre-pickup cancel refunds crop + fee; dispute freezes crop + fee. | Buyer / Farmer |
| **FEAT-PAY-07** | Fee Visibility | Job board, assigned deliveries, and buyer/farmer order lists carry the posted fee and its status. | Transporter / Buyer / Farmer |

### 2.2 New Requirements Summary
8 new functional requirements (no new non-functional requirements — existing NFR targets apply unchanged; see §10.1):

| Family | IDs | Count | Area |
|---|---|---|---|
| FR-PAY | FR-PAY-001 – FR-PAY-008 | 8 | Transporter payments |

**Requirements totals after this increment:** 176 + 8 = **184** (153 + 8 = 161 functional, 23 non-functional).

Full requirement texts are in the Transporter Payments SRS Addendum (Phase 0 deliverable, §9); the authoritative statements below are the plan-level summaries:

- **FR-PAY-001** — The checkout endpoint SHALL accept an optional `delivery_fee_pkr`; when present, the fee SHALL be a positive number at or above the computed floor (§4.4), and the system SHALL escrow it in a dedicated fee holding, separate from the crop escrow, inside the checkout transaction. When absent, the order SHALL carry no fee holding and SHALL behave exactly as an Increment 2/3 order.
- **FR-PAY-002** — The system SHALL compute a delivery-fee quote for a listing: the haversine distance between the listing GPS and the calling buyer's warehouse GPS, and `floor_fee_pkr = max(MIN_FEE_PKR, ceil(distance_km × (quantity_kg / 1000) × RATE_PKR_PER_TONNE_KM))`. When either warehouse coordinate is NULL, the floor SHALL be `MIN_FEE_PKR` and the quote SHALL report `floor_basis: "flat_minimum"` (otherwise `"distance"`).
- **FR-PAY-003** — While an order is `Escrow_Funded` and has no `deliveries` row, the owning buyer SHALL be able to set the fee (first-posting on a fee-less order) or increase it; the new fee SHALL be at or above the floor and strictly greater than the currently held fee; the increase SHALL be debited from the buyer's wallet and added to the fee holding in the same transaction. A decrease, an equal amount, a claim, or any other order status SHALL make the operation fail with no state change.
- **FR-PAY-004** — The job board, the assigned-deliveries list, and the buyer and farmer order lists SHALL expose `delivery_fee_pkr` and `fee_status` for each order (both `null` when no fee holding exists), so the posted rate is visible to a transporter before claiming.
- **FR-PAY-005** — On buyer confirmation of a `Delivered` order, the system SHALL release the crop escrow to the farmer exactly as today and SHALL release the fee holding to the assigned transporter's wallet in the same transaction, recording the fee reference `TRIGGER:buyer_confirmation;REF:TX-<order_id>-FEE`. An order without a fee holding SHALL settle exactly as today.
- **FR-PAY-006** — Cancelling an `Escrow_Funded` order SHALL refund the fee holding to the buyer in the same transaction as the crop refund, recording `TRIGGER:<trigger>;REF:TX-<order_id>-FEE-REFUND`, where `<trigger>` is the crop refund's trigger. Disputing an order SHALL mark the fee holding `DISPUTED` in the same transaction, moving no money.
- **FR-PAY-007** — The system SHALL maintain one wallet per transporter (`transporter_wallets`), created on first credit or first balance read with balance `0.00`; a transporter SHALL be able to read only their own balance via `GET /api/transporter/wallet`.
- **FR-PAY-008** — Orders created without a fee SHALL pass through checkout, claim, delivery, confirmation, cancellation, and dispute with no fee holding created, no fee amount credited or refunded, and no change to any existing response field, status, or error.

---

## 3. Explicitly Out of Scope
The following must not be built in this increment (per the approved decision note):

1. **Bidding / negotiation.** Transporters cannot counter-offer; buyers cannot solicit bids. Claiming a job is accepting its posted fee.
2. **Farmer-paid or split fees.** The buyer pays the whole fee. The farmer's agreed crop price is never reduced by transport costs.
3. **Withdrawal / payout rails.** The transporter wallet is an internal balance, exactly like the farmer and buyer wallets. No cash-out, no bank or mobile-money integration.
4. **Any change to the release trigger.** Buyer confirmation only (D-INC3-01 stands). No fee auto-release, no timer, no scheduler.
5. **Dispute adjudication.** Dispute still only freezes; resolving a dispute (release vs refund after adjudication) remains a later increment's workflow. This increment only makes the freeze symmetric.
6. **A fee on orders that already exist at migration time beyond first-posting.** Existing unclaimed `Escrow_Funded` orders gain a fee only through FR-PAY-003; no backfill, no data migration.
7. **Route optimisation, ETA, or multi-stop routing.** The haversine distance is used for the fee floor only; it is not a route and implies no travel-time claim.
8. **Per-transporter rate cards, ratings-based pricing, or surge pricing.** One pinned rate card for the whole platform (§4.4).

---

## 4. Architecture & Design Resolutions

### 4.1 Resolution 1 — The fee field is OPTIONAL at the API level (owner ruling: Q3)
**Design:** `delivery_fee_pkr` is an optional checkout input. When present it must satisfy the floor; when absent (or explicitly `null`) the order takes the **legacy path** — no fee holding, and every downstream fee operation is a safe no-op.

**Rationale:** the Increment 2 money flows are certified, and their suites check out without any fee field. Making the field API-optional means **zero existing tests are re-sequenced** — a stated invariant of this increment (§8, §10.3). Every pre-existing checkout, confirm, cancel, and dispute case continues to exercise the legacy path and must pass byte-for-byte.

**The trade-off, stated honestly:** API optionality means the API alone does not guarantee every order carries a fee; a client that omits the field creates a fee-less order. The **product** closes this gap at the form: the marketplace checkout form (§7.1) requires a fee at or above the floor before it will submit, and the raise endpoint (FR-PAY-003) doubles as first-posting, so a fee-less unclaimed order can gain a fee at any time before claim. The strict alternative — fee required at the API — would force re-sequencing the certified escrow/marketplace suites and is priced in §13 Q3 for the owner's ruling.

### 4.2 Resolution 2 — A new payments service owns everything fee-shaped
New pure-business-logic module `backend/services/payments_service.py`, following the Inc-2/3 service pattern (controllers stay thin; only services write SQL):

```text
backend/
├── orders.py                  # Extended: fee input validation, quote + raise routes
├── wallet.py                  # Extended: transporter wallet blueprint (/api/transporter)
├── app.py                     # Registers the transporter wallet blueprint
└── services/
    ├── payments_service.py    # NEW: floor math, fee escrow/release/refund/freeze, transporter wallet
    ├── order_service.py       # Surgical: fee hooks in create/confirm/cancel/dispute (§4.3)
    ├── logistics_service.py   # Surgical: fee keys on job board + assigned deliveries (§6.3)
    └── escrow_service.py      # UNTOUCHED — empty diff is a phase-gate check
```

`payments_service.py` responsibilities and rules:
1. **Constants (§4.4)** live here and nowhere else — no copy in the frontend, no copy in tests' production paths.
2. **Floor computation** — pure functions of (listing GPS, warehouse GPS, quantity): `compute_route_distance_km(...)` (haversine) and `compute_delivery_fee_floor(...)` returning `(floor_fee_pkr, floor_basis, distance_km | None)`.
3. **Transaction-participating primitives** — `create_fee_holding(conn, order_id, amount_pkr, now)`, `release_delivery_fee(conn, order_id, trigger)`, `refund_delivery_fee(conn, order_id, trigger)`, `freeze_delivery_fee(conn, order_id)`. Like `escrow_service`, these run **inside the caller's transaction**: no `BEGIN` / `COMMIT` / `ROLLBACK` inside them. Each returns a small result dict and is a **safe no-op when no fee holding exists** (FR-PAY-008).
4. **Idempotency by state transition** — release/refund transition the holding with a conditional `UPDATE … WHERE order_id = ? AND fee_status = 'HELD'` and credit the wallet **only when the transition rowcount is 1**. A holding already in the target state returns its recorded reference without moving money; a holding in any other terminal state raises a domain error and rolls the caller's transaction back.
5. **Wallet access** — `get_or_create_transporter_wallet_id` / `get_transporter_wallet_balance(conn, transporter_id)`: the credit path uses an `INSERT … ON CONFLICT(transporter_id) DO UPDATE` upsert (the same shape `release_escrow` uses for farmer wallets, `escrow_service.py:50-57`); the read path creates the row at `0.00` if missing, so a transporter who has never been paid reads `0.0`, mirroring the farmer wallet's missing-row behaviour.
6. **Raise orchestration** — `raise_delivery_fee(conn, order_id, buyer_id, new_fee_pkr)` is the one fee function that opens its own `BEGIN IMMEDIATE` (it is a top-level operation, called by no other transaction), following the `order_service.py` pattern.

### 4.3 Resolution 3 — Surgical hooks in `order_service.py`
Only four functions change; each change is an insertion alongside the existing crop-money step, inside the transaction that already exists:

| Function | Existing behaviour (verified) | Fee hook |
|---|---|---|
| `create_order` (:92) | Selects the listing, validates, checks wallet vs crop total, debits, inserts order + crop holding, marks listing `Sold`, returns `remaining_wallet_balance_pkr`. | Signature gains `delivery_fee_pkr: float \| None = None`. The listing SELECT gains `gps_latitude, gps_longitude`; the buyer's warehouse GPS is read from `buyers`. When a fee is present: validate ≥ recomputed floor, check wallet against **total + fee**, debit both amounts, insert the fee holding after the crop holding. Response gains `delivery_fee_pkr` and `delivery_fee_floor_pkr` (§6.2). |
| `confirm_delivery` (:219) | Requires `Delivered`; updates order to `Completed`; `release_escrow(..., "buyer_confirmation")` (:254). | Immediately after the crop release, call `release_delivery_fee(conn, order_id, "buyer_confirmation")`. Response gains `delivery_fee_pkr`, `fee_status`, `fee_release_tx_ref` (all `null` on the legacy path). |
| `cancel_order` (:271) | `Escrow_Funded`-only; `refund_escrow(conn, order_id, trigger)` (:311); order → `Cancelled`; listing restored. | Immediately after the crop refund, call `refund_delivery_fee(conn, order_id, trigger)` with the **same trigger**. Response gains the fee keys. |
| `dispute_order` (:347) | Accepts `Escrow_Funded` / `Delivered`; sets crop holding `DISPUTED` in place. | In the same transaction, `freeze_delivery_fee(conn, order_id)`. Response gains `fee_status`. |

Nothing else in the file changes: checkout's whole-listing rule, the temperature validation, the order-number generation, and every existing error string stay as they are. Diff review at Phase 2 (§9) must show changes only in these four functions and the serializer constants (§6.3).

**Payee resolution:** `release_delivery_fee` resolves the payee from the `deliveries` row for the order (`deliveries.transporter_id`). A fee holding with **no** delivery row at confirmation is a data-integrity error (a `Delivered` order cannot exist without one) and raises, rolling back the whole settlement — crop money included — rather than paying the fee nowhere. A missing fee holding is **not** an error: it is the legacy path and returns before any payee lookup.

### 4.4 Resolution 4 — The rate card and floor formula (owner ruling: Q2)
```text
distance_km  = haversine(listing GPS, buyer warehouse GPS), Earth radius 6371.0 km,
               computed unrounded; the quote response reports it rounded to 3 decimals
tonnes       = quantity_kg / 1000        (the listing's whole quantity — checkout is whole-listing only)
floor_fee    = max(MIN_FEE_PKR, ceil(distance_km × tonnes × RATE_PKR_PER_TONNE_KM))
```
| Constant | Value | Meaning |
|---|---|---|
| `RATE_PKR_PER_TONNE_KM` | **30** | PKR per tonne-kilometre |
| `MIN_FEE_PKR` | **2500** | Flat minimum fee; also the entire floor when warehouse GPS is missing |

These are **policy constants**, pinned the way the yield engine's crop benchmarks are pinned: they live in `payments_service.py` only, and changing them is a plan-amendment decision, not a code tweak. If either warehouse coordinate is NULL, no distance is computed: `distance_km` is `null`, the floor is `MIN_FEE_PKR`, and `floor_basis` is `"flat_minimum"`. Listing GPS is `NOT NULL` by schema, so the listing side can never trigger the fallback.

### 4.5 Resolution 5 — Visibility follows the money
A posted fee is a promise a transporter relies on, so it is visible at every point where a decision is made: on the job board **before** claim (with the floor's job already done — every posted fee is ≥ floor by construction), on the assigned list while carrying, and on both order lists at settlement time, together with `fee_status` so `HELD` / `RELEASED` / `REFUNDED` / `DISPUTED` is never a guess. Serializers implement this with the existing LEFT JOIN pattern (§6.3) — a missing holding yields `null` keys, never a missing row.

---

## 5. Data Model Delta & Persistence Schema

This increment applies migration `007_transporter_payments.sql`, expanding the schema from 14 tables to **16 tables** and the schema version from 6 to **7**. No existing table is altered; no existing row is touched.

### 5.1 SQLite-Legality Note (read before the build)
All DDL below is `CREATE TABLE` — legal in SQLite, with uniqueness declared inline exactly as migration `002` declares it for its new tables. The two `CREATE TABLE` statements in §5.2 were executed against a scratch SQLite database during the drafting of this plan: both tables created cleanly, `PRAGMA foreign_key_check` returned zero violations, a wallet insert against a nonexistent transporter was rejected on the foreign key, and a zero-amount fee holding was rejected on the `CHECK`. The build agent must still run the migration through `migrate.py` on a scratch database in Phase 1 and report the result — claims are executed, not just read.

### 5.2 New Tables DDL Specification

```sql
-- ---------------------------------------------------------------------------
-- 1. TABLE: transporter_wallets
--    Mirrors farmer_wallets (migration 002): one wallet per transporter,
--    internal balance only, never negative. Created by migration 007;
--    rows are created lazily by payments_service (first credit or read).
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS transporter_wallets (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    transporter_id  INTEGER NOT NULL UNIQUE REFERENCES transporters(id) ON DELETE RESTRICT,
    balance_pkr     REAL NOT NULL DEFAULT 0.00 CHECK(balance_pkr >= 0),
    updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- ---------------------------------------------------------------------------
-- 2. TABLE: delivery_fee_holdings
--    Mirrors escrow_holdings (migration 002) MINUS the auto-release seam:
--    there is deliberately no delivered_at / auto_release_at column —
--    the fee has no timed release path (D-INC3-01).
--    A separate table is required, not a second escrow row:
--    escrow_holdings.order_id is UNIQUE, so one order can hold exactly
--    one crop holding; the fee must live in its own 1:1 table.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS delivery_fee_holdings (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id        INTEGER NOT NULL UNIQUE REFERENCES orders(id) ON DELETE RESTRICT,
    held_amount_pkr REAL NOT NULL CHECK(held_amount_pkr > 0),
    fee_status      TEXT NOT NULL DEFAULT 'HELD'
                    CHECK(fee_status IN ('HELD', 'RELEASED', 'REFUNDED', 'DISPUTED')),
    held_at         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    released_at     TEXT,
    release_tx_ref  TEXT  -- Format: "TRIGGER:<trigger_type>;REF:<tx_identifier>"
);
```

**State semantics (mirroring `escrow_holdings`):** `released_at` is set only on release; on refund it stays `NULL` while `release_tx_ref` records the refund reference (the PD-4 convention `refund_escrow` already follows). On dispute, only `fee_status` changes — no timestamp, no reference, no money movement.

### 5.3 Unchanged Tables (explicitly)
`orders`, `escrow_holdings`, `buyer_wallets`, `farmer_wallets`, `deliveries`, `transporters`, and all other tables gain **no columns and no rows** from the migration. In particular there is **no fee column on `orders`**: the holding table is the single source of truth for the fee amount and status, exactly as `escrow_holdings` is for the crop amount.

---

## 6. API Contracts Sketch
Exact payloads and error strings are pinned in the Phase 0 contracts delta; the shapes and strings below are the plan-level drafts and must match the contracts verbatim at build time. All endpoints use the established envelopes (`{"success": true, "data": ...}` / `{"success": false, "error": "..."}`). Extending a contract is allowed; forking it is prohibited.

### 6.1 New Endpoints

#### `POST /api/orders/delivery-fee-quote`
- **Method / Auth:** `POST` | Authenticated (`buyer` only; other roles 403 `"Access denied."`, anon 401)
- **Description:** Advisory quote for the checkout form. Resolves the calling buyer's warehouse GPS and the listing's GPS + quantity server-side; the client sends no coordinates and no quantity.
- **Request:** `{ "listing_id": <int> }`
- **Response (200 OK):** `{ "success": true, "data": { "distance_km": <float, 3dp> | null, "floor_fee_pkr": <int>, "floor_basis": "distance" | "flat_minimum" } }`
- **Guards:** missing/deleted listing → 404 `"Listing not found."` (existing string). The quote creates nothing and reserves nothing; checkout recomputes the floor (the quote is never trusted).

#### `POST /api/orders/<id>/delivery-fee`
- **Method / Auth:** `POST` | Authenticated (`buyer` only, and the order's buyer)
- **Description:** Raise or first-post the fee (FR-PAY-003). Debits only the **difference** between the new fee and the currently held fee (the full amount on first-posting) and updates/creates the holding, atomically.
- **Request:** `{ "delivery_fee_pkr": <number> }`
- **Response (200 OK):** data carries `order_id`, `order_number`, `delivery_fee_pkr` (new held total), `delivery_fee_floor_pkr`, `fee_status: "HELD"`, `remaining_wallet_balance_pkr`.
- **Guards:** order missing or not the caller's → 404 `"Order not found."`; order not `Escrow_Funded` or already claimed → 400 `"Delivery fee can only be changed before a transporter claims the order."`; new fee below the floor → 400 `"Delivery fee is below the minimum for this delivery."`; new fee ≤ current fee → 400 `"Delivery fee must be greater than the current posted fee."`; wallet cannot cover the difference → 400 `"Insufficient wallet balance."` (existing string).

#### `GET /api/transporter/wallet`
- **Method / Auth:** `GET` | Authenticated (`transporter` only; other roles 403 `"Access denied."`, anon 401)
- **Description:** The caller's transporter wallet balance. Mirrors `GET /api/farmer/wallet` exactly, including the response shape; the wallet row is get-or-created at `0.00` on first read (FR-PAY-007).
- **Response (200 OK):** `{ "success": true, "data": { "balance_pkr": <float> } }`
- **Implementation note:** `backend/wallet.py` gains a second blueprint with prefix `/api/transporter`, registered in `backend/app.py` alongside the existing `wallet_bp` (the registration block at `app.py:214-229`). The transporter profile is resolved from the JWT `user_id` via the existing lazy-profile pattern (`logistics_service.py:111`, `_get_or_create_transporter_id`).

### 6.2 Changed Endpoints

| Existing Endpoint | Mutation | Compatibility |
|---|---|---|
| `POST /api/orders` (checkout) | Optional input `delivery_fee_pkr`; response gains `delivery_fee_pkr` (posted amount, or `null`) and `delivery_fee_floor_pkr` (always present). `total_amount_pkr` remains the **crop total only**; `remaining_wallet_balance_pkr` reflects **both** debits when a fee is posted. | **Extending (additive)** — absent fee = today's behaviour and amounts exactly. |
| `POST /api/orders/<id>/confirm-delivery` | Fee release alongside crop release (§4.3); response gains `delivery_fee_pkr`, `fee_status`, `fee_release_tx_ref`. | **Extending (additive)** |
| `POST /api/orders/<id>/cancel` | Fee refund alongside crop refund; response gains the fee keys (`fee_status: "REFUNDED"` or `null`). | **Extending (additive)** |
| `POST /api/orders/<id>/dispute` | Fee holding frozen alongside crop holding; response gains `fee_status`. | **Extending (additive)** |
| `GET /api/logistics/jobs` | Items gain `delivery_fee_pkr`, `fee_status`. | **Extending (additive)** |
| `GET /api/logistics/assigned` | Items gain `delivery_fee_pkr`, `fee_status`. | **Extending (additive)** |
| `GET /api/orders/buyer` & `/farmer` | Items gain `delivery_fee_pkr`, `fee_status`. | **Extending (additive)** |

### 6.3 Serializer Implementation (pinned pattern)
- **Order lists:** extend the shared constants in `order_service.py` — `_ORDER_DELIVERY_LEFT_JOINS` gains `LEFT JOIN delivery_fee_holdings dfh ON dfh.order_id = o.id`; `_ORDER_DELIVERY_SELECT_COLS` gains `dfh.held_amount_pkr AS delivery_fee_pkr, dfh.fee_status AS fee_status`. Both list functions pick the keys up through the shared constants; `_serialize_order_rows` passes them through (no boolean coercion needed — amount is numeric-or-null, status is text-or-null).
- **Logistics lists:** `get_open_jobs` and `get_assigned_deliveries` each gain the same `LEFT JOIN delivery_fee_holdings` and project the same two keys into their item dicts (`float(...)` when not `None`, else `None` — the warehouse-GPS null-handling already used in both functions).
- **Field-name discipline:** the keys are `delivery_fee_pkr` and `fee_status` everywhere — API, serializers, and frontend. No aliases.

### 6.4 Draft Error Strings (plan-level — Phase 0 contracts pin the finals)
- `"Delivery fee must be a valid amount."` (400 — fee present but not a positive number)
- `"Delivery fee is below the minimum for this delivery."` (400 — fee < floor, at checkout or raise)
- `"Delivery fee can only be changed before a transporter claims the order."` (400 — raise on a claimed or non-`Escrow_Funded` order)
- `"Delivery fee must be greater than the current posted fee."` (400 — raise that is not an increase)
- `"Insufficient wallet balance."` (400 — existing string; wallet cannot cover total + fee, or the raise difference)
- `"Listing not found."` / `"Order not found."` / `"Access denied."` (existing strings, unchanged)

### 6.5 Role & Permission Summary (new/changed rows only)
| Endpoint / Operation | Farmer | B2B Buyer | Transporter | Other roles | Anon |
|---|:---:|:---:|:---:|:---:|:---:|
| `POST /api/orders/delivery-fee-quote` | ❌ 403 | ✅ | ❌ 403 | ❌ 403 | ❌ 401 |
| `POST /api/orders` with fee | ❌ 403 | ✅ | ❌ 403 | ❌ 403 | ❌ 401 |
| `POST /api/orders/<id>/delivery-fee` | ❌ 403 | ✅ (own order) | ❌ 403 | ❌ 403 | ❌ 401 |
| `GET /api/transporter/wallet` | ❌ 403 | ❌ 403 | ✅ (own) | ❌ 403 | ❌ 401 |
| Fee keys on order/job lists | ✅ (own orders) | ✅ (own orders) | ✅ (board/assigned) | ❌ | ❌ |

No role gains any money-moving power it did not already have: the buyer posts and raises with their own wallet; the transporter can only read their own balance; fee release happens only inside the buyer's existing confirmation.

---

## 7. Frontend Plan
The frontend follows the established patterns (Terra × Terracotta tokens, vanilla ES6, existing modal/toast systems, no native `confirm()`/`prompt()`, `textContent` for rendered values, `Rs` formatting throughout). All fee values displayed come from API responses — the frontend never computes a floor.

### 7.1 Marketplace Checkout — fee input with live floor (`frontend/buyer_dashboard.html`, `frontend/js/buyer.js`)
The checkout form (`buyer.js` submit handler, :513) gains:
- A **Delivery Fee** field (`checkoutDeliveryFee`, number input) with a floor line beneath it (`checkoutFeeFloor`): on listing selection, the form calls `POST /api/orders/delivery-fee-quote` and renders e.g. "Minimum for this delivery: Rs 4,180 (38.42 km)" or, on `flat_minimum`, "Minimum for this delivery: Rs 2,500 (flat minimum — no warehouse location on file)". The fee input is prefilled with the floor; the buyer may type any amount ≥ floor.
- A **commitment breakdown** replacing the single total line: crop total (existing `checkoutTotalCommitment` value), delivery fee, and total commitment (their sum) — so the buyer sees exactly what the combined wallet debit will be before submitting. `total_amount_pkr` from the API remains the crop total; the combined figure is display-only arithmetic on the two API/form values.
- Submit includes `delivery_fee_pkr` in the existing payload. The form requires a fee (product behaviour, §4.1): if the quote has not loaded or the typed fee is below the displayed floor, submission is blocked with the checkout alert and the server's error is rendered verbatim when it fires. A successful 201 shows the posted fee in the success state alongside the order total and remaining balance.

### 7.2 Job Board & My Deliveries (`frontend/transporter_dashboard.html` + `transporter.js`; `frontend/transporter_deliveries.html` + `transporter_deliveries.js`)
- Both lists gain a **Delivery Fee** column reading `delivery_fee_pkr`: formatted `Rs …` when present; the literal text **"No fee posted"** for legacy/fee-less orders. The board row is where a transporter prices a job before claiming — the fee sits next to quantity and destination.
- **Wallet pill:** both transporter page headers gain the farmer-pattern wallet pill (`.wallet-pill` markup as in `dashboard.html:51-53`, transporter element IDs), populated from `GET /api/transporter/wallet` on page load and showing `Rs —` until the fetch resolves. After a settlement, the deliveries page pill reflects the credited fee on next load.

### 7.3 Buyer & Farmer Orders Pages (`frontend/js/buyer_orders.js`, `frontend/js/farmer_orders.js`)
- Each order row gains the fee: `Rs …` plus a small status label from `fee_status` (`Held` / `Released` / `Refunded` / `Disputed`); fee-less orders show "No fee posted".
- **Raise action (buyer page only):** shown when the order is `Escrow_Funded`, has no delivery (`delivery_status` is `null`), — i.e. exactly the FR-PAY-003 window. It opens the existing `#orderActionModal` system with a fee input (current fee and floor shown; on a fee-less order the floor comes from a fresh quote call), posts to `POST /api/orders/<id>/delivery-fee`, and refreshes the list on success. Server errors surface through the existing toast/modal error path, verbatim.
- The buyer confirmation modal's message gains one line when a fee exists: confirming releases the crop amount to the farmer **and** the fee to the transporter. No other confirmation behaviour changes.

### 7.4 Frontend Quality & Invariant Gates
- **Zero undefined classes/IDs:** new styles go in the existing page stylesheets; the frontend contract suite's cross-checks (TC-F3/TC-F4) cover the new markup automatically — no new contract cases.
- **No invented field names:** every field the frontend reads (`delivery_fee_pkr`, `delivery_fee_floor_pkr`, `fee_status`, `floor_basis`, `distance_km`, `balance_pkr`) exists in §6 verbatim; Phase 3's DoD includes the grep proof (§9).
- **No client-side floor math:** the rate-card constants never appear in frontend code (grep check in Phase 3).

---

## 8. Money-Flow Invariants
These invariants are testable, and §10 maps each to the gate. A phase that breaks one is not done, whatever its own tests say.

1. **Conservation at checkout.** When a fee is posted, the buyer's wallet debit equals crop total + fee, the crop holding equals the crop total, and the fee holding equals the fee. No amount appears or vanishes.
2. **Crop amounts are insulated.** `orders.total_amount_pkr` and `escrow_holdings.held_amount_pkr` never include the fee. The certified Increment 2 amounts (e.g. the 225,000 / 275,000 wallet case) are unchanged on both the fee and legacy paths.
3. **Atomicity.** Every multi-step money operation (checkout, raise, confirm, cancel, dispute) commits all of its mutations or none, inside one `BEGIN IMMEDIATE` transaction.
4. **Single release trigger.** Money is released only by buyer confirmation. `release_delivery_fee` is called from exactly one place (`confirm_delivery`), with trigger `"buyer_confirmation"`; no `auto_timeout` string or timed path exists for either holding (grep-verified, as TC-LOG-11 already does for crop escrow).
5. **Distinct audit references.** Crop release keeps `TRIGGER:buyer_confirmation;REF:TX-<order_id>-SETTLE`; fee release records `TRIGGER:buyer_confirmation;REF:TX-<order_id>-FEE`; crop refund keeps `…-REFUND`; fee refund records `TRIGGER:<trigger>;REF:TX-<order_id>-FEE-REFUND`. The two settlements on one order are independently traceable.
6. **No double movement.** Holding status transitions are conditional on `fee_status = 'HELD'` and the wallet credit happens only on a successful transition; a repeated confirmation is already impossible (order state gate) and a repeated fee operation moves nothing.
7. **Monotonic fee.** A fee holding's amount never decreases. Raises add exactly the debited difference; there is no code path that reduces, partially refunds, or edits a held fee outside cancel (full refund) and dispute (freeze).
8. **Symmetric exits.** Cancel refunds fee + crop or neither; dispute freezes fee + crop or neither. The fee never settles on an order whose crop money did not take the same exit.
9. **Legacy safety.** No fee holding ⇒ every fee primitive is a no-op, every fee response key is `null`, and the order's behaviour is byte-identical to the certified baseline (FR-PAY-008).
10. **`escrow_service.py` untouched.** Its diff is empty at every phase boundary. Fee logic lives only in `payments_service.py` and its four call sites.
11. **Non-negative balances.** Wallet debits are pre-checked inside the transaction (combined total at checkout; difference at raise), and every wallet table carries `CHECK(balance_pkr >= 0)` as the database backstop.
12. **One holding per order.** `delivery_fee_holdings.order_id UNIQUE` is the database-level guarantee, mirroring `escrow_holdings` and `deliveries`.

---

## 9. Work Breakdown Structure & Sprint Phases
Five phases over ~12 days, strictly sequential. Phase 0 produces paper only; no code is written before the owner approves this plan and rules §13.2.

```
┌─────────────┬──────────────────────────────────────────┬───────────────┐
│ Phase 0     │ Contracts, SRS Addendum & Diagrams       │ Days 1–2      │
│ Phase 1     │ Migration 007, Payments Service & Wallet │ Days 3–5      │
│ Phase 2     │ Endpoints, Serializers & TC-PAY Suite    │ Days 6–8      │
│ Phase 3     │ Frontend: Checkout, Board, Orders, Pill  │ Days 9–10     │
│ Phase 4     │ Final V&V & Integration Report           │ Days 11–12    │
└─────────────┴──────────────────────────────────────────┴───────────────┘
```

### Phase 0: Contracts, SRS Addendum & Sequence Diagrams (Days 1–2) — docs only, no code
- **Task 0.1: SRS Addendum (`Documentation/Transporter_Payments_SRS_Addendum.md`)**
  - *Owner:* Manahil Sohail (Requirements Engineer)
  - *Deliverable:* Full requirement texts for FR-PAY-001–008 in the Inc-2/3 addendum table format (ID, SHALL statement, source, verification method), traced to §2.1 features and §10 test cases.
  - *Definition of Done:* Requirement count reconciles to §2.2 (184 total); every FR traces to at least one TC-PAY case.
- **Task 0.2: API Contracts Delta (`Documentation/Transporter_Payments_API_Contracts_Delta.md`)**
  - *Owner:* Iqra Fayaz (Software Architect & API Designer)
  - *Deliverable:* §6 of this plan written as contracts: every endpoint, payload, response key, error string, and role row, verbatim — incorporating the owner's §13.2 rulings (rate card values, fee-optional vs strict).
  - *Definition of Done:* The contracts document and this plan agree word-for-word on every error string and field name (grepped, not eyeballed).
- **Task 0.3: Sequence Diagrams (`Documentation/Transporter_Payments_Sequence_Diagrams.md`)**
  - *Owner:* Iqra Fayaz (Software Architect)
  - *Deliverable:* Diagram 1 — Checkout with Fee (quote → checkout → dual debit → two holdings); Diagram 2 — Split Release (deliver → confirm → crop release + fee release), with the cancel-refund and dispute-freeze branches noted on Diagram 2. Mermaid rule: no literal `;` in text, always `&#59;` (transaction references are drawn without their literal text for this reason).
  - *Definition of Done:* Diagrams render with zero failures; traceability matrix maps each diagram to its FRs.
- **Task 0.4: Phase 0 Gate**
  - *Owner:* Ameer Muawiyah (Scrum Master)
  - *Definition of Done:* §13.2 rulings recorded in the contracts; docs mirrored into the increment's `Architecture Blueprints` folder under the numbering Q1 settles. No code exists yet.

### Phase 1: Foundation — Migration 007, Payments Service & Transporter Wallet (Days 3–5)
- **Task 1.1: Migration 007 (`backend/database/migrations/007_transporter_payments.sql`)**
  - *Owner:* Bareera Noor (Database Administrator)
  - *Deliverable:* The §5.2 DDL, applied via the existing migrator.
  - *Definition of Done:* `migrate.py` applies 001–007 on a clean database and on a schema-6 database; schema version 7; `foreign_key_check` returns 0 violations; both new tables match §5.2 column-for-column.
- **Task 1.2: Payments Service (`backend/services/payments_service.py`)**
  - *Owner:* Ameer Muawiyah (Core Backend Engineer)
  - *Deliverable:* §4.2 in full: rate-card constants, haversine + floor computation, quote resolution, the four transaction-participating primitives, wallet get-or-create/balance, and the raise orchestrator.
  - *Definition of Done:* Service functions callable in isolation against a scratch DB: floor math matches §4.4 on worked examples (including the NULL-GPS fallback); release/refund/freeze on a missing holding return as no-ops; a second release of the same holding moves no money.
- **Task 1.3: Transporter Wallet Endpoint (`backend/wallet.py`, registration in `backend/app.py`)**
  - *Owner:* Ameer Muawiyah (Core Backend Engineer)
  - *Deliverable:* `GET /api/transporter/wallet` per §6.1 (transporter-only; get-or-create at 0.00).
  - *Definition of Done:* Transporter token → 200 `{"balance_pkr": 0.0}` on a fresh DB; farmer/buyer tokens → 403 `"Access denied."`; anon → 401.
- **Task 1.4: Phase 1 Regression Certification**
  - *Owner:* Muhammad Hashir (QA & DevOps Engineer)
  - *Definition of Done:* Full gate via `python backend/run_gate.py` only: **148 / 148** (no new cases yet) — the foundation changes nothing observable; `escrow_service.py` diff is empty.

### Phase 2: Endpoints, Serializers & the TC-PAY Suite (Days 6–8)
- **Task 2.1: Checkout & Lifecycle Fee Hooks (`backend/orders.py`, `backend/services/order_service.py`)**
  - *Owner:* Ameer Muawiyah (Core Backend Engineer)
  - *Deliverable:* §6.1 quote + raise endpoints; §4.3 hooks in `create_order` / `confirm_delivery` / `cancel_order` / `dispute_order`; §6.4 error strings verbatim.
  - *Definition of Done:* Full fee lifecycle executable by API calls: quote → checkout with fee → claim → pickup → deliver → confirm, with both holdings, both wallet credits, and both transaction references verified in the database; below-floor checkout leaves no order, no holding, and no wallet change.
- **Task 2.2: Serializer Keys (`order_service.py` constants; `logistics_service.py` lists)**
  - *Owner:* Ameer Muawiyah (Core Backend Engineer)
  - *Deliverable:* §6.3 joins and projections on all four list payloads.
  - *Definition of Done:* A fee order shows identical `delivery_fee_pkr` / `fee_status` on the board, the assigned list, and both order lists; a legacy order shows `null` / `null` on all four.
- **Task 2.3: Payments Test Suite (`backend/test_transporter_payments.py`, TC-PAY-01–10) + `run_gate.py`**
  - *Owner:* Muhammad Hashir (QA & DevOps Engineer)
  - *Deliverable:* §10.2 cases; `run_gate.py` SUITES gains `("test_transporter_payments.py", 10)`.
  - *Definition of Done:* New suite passes 10/10; gate total **158 / 158** via `run_gate.py` only; `escrow_service.py` diff still empty; no existing test file modified (§10.3).

### Phase 3: Frontend — Checkout, Board, Orders Pages, Wallet Pill (Days 9–10)
- **Task 3.1: Checkout Fee UX (`frontend/buyer_dashboard.html`, `frontend/js/buyer.js`)**
  - *Owner:* Manahil Zardad (UI/UX Designer)
  - *Deliverable:* §7.1 — quote-driven floor display, fee input prefilled at the floor, commitment breakdown, fee in the submit payload and success state.
  - *Definition of Done:* A buyer can complete a fee checkout by clicking only; a below-floor typed fee is blocked in the form and, if forced, the server's error renders verbatim; the success state shows crop total, fee, and remaining balance as separate figures.
- **Task 3.2: Board, Deliveries & Wallet Pill (`frontend/transporter_dashboard.html`, `frontend/js/transporter.js`, `frontend/transporter_deliveries.html`, `frontend/js/transporter_deliveries.js`)**
  - *Owner:* Manahil Zardad (UI/UX)
  - *Deliverable:* §7.2 — fee column on both lists ("No fee posted" for legacy), wallet pill in both page headers.
  - *Definition of Done:* The pill shows the transporter's real balance after a settlement; a fee-less job reads "No fee posted"; no rate-card constant appears in frontend code (grep).
- **Task 3.3: Orders Pages Fee Display & Raise Action (`frontend/js/buyer_orders.js`, `frontend/js/farmer_orders.js`)**
  - *Owner:* Manahil Zardad (UI/UX)
  - *Deliverable:* §7.3 — fee + status on both pages; buyer raise/first-post via the existing modal system.
  - *Definition of Done:* Raise succeeds in the FR-PAY-003 window and is not offered outside it; every field read exists in the §6 serializers (grepped against the API, per the standing field-name lesson); gate stays **158 / 158**.

### Phase 4: Final V&V & Integration Report (Days 11–12)
- **Task 4.1: Master V-Model Integration Sign-Off**
  - *Owner:* Ameer Muawiyah (Scrum Master) & Muhammad Hashir (QA Lead)
  - *Deliverable:* `TRANSPORT_PAYMENTS_INTEGRATION_REPORT.md` in the increment's `Architecture Blueprints` folder, recording the phase gates, the invariant checks (§8), and the live demo (§10.3).
  - *Definition of Done:* Full gate **158 / 158**; live end-to-end demo (§10.3) executed; sign-off blocks completed by the owners (never pre-filled by a builder).

---

## 10. Verification & Validation Strategy

### 10.1 Standing Invariant Rules
1. The **148** automated checks established through Increment 3 are sacrosanct: 100% green at every phase boundary, via `python backend/run_gate.py` only.
2. **No existing test file is modified in this increment** (the direct consequence of Resolution 1, §4.1). If a phase believes an existing case must change, work stops and the Scrum Master rules — the change is never made silently.
3. **No new NFRs.** Existing targets apply unchanged; the floor computation is two coordinate reads and arithmetic inside transactions that already exist.
4. Money invariants (§8) are verified by the TC-PAY suite plus two standing greps at every phase boundary: `escrow_service.py` diff is empty; no `auto_timeout` string exists in `backend/`.

### 10.2 Automated Test Suite — `backend/test_transporter_payments.py` (NEW, TC-PAY-01–10)
- **TC-PAY-01 — Floor math (known distance).** Listing and warehouse placed 1° of longitude apart on the equator (0,0) → (0,1): quote returns `distance_km` ≈ 111.195 and, for a 2,000 kg listing, `floor_fee_pkr` = ceil(111.195 × 2 × 30) = **6,672**, `floor_basis: "distance"`. A second pair at real coordinates cross-checks the haversine against an independently computed value.
- **TC-PAY-02 — NULL-GPS flat minimum.** Buyer profile with NULL warehouse coordinates: quote returns `distance_km: null`, `floor_fee_pkr` = 2,500, `floor_basis: "flat_minimum"`; a checkout at exactly 2,500 succeeds.
- **TC-PAY-03 — Below-floor rejection.** Checkout with `delivery_fee_pkr` = floor − 1 → 400 `"Delivery fee is below the minimum for this delivery."`; no order row, no holdings, listing still `Active`, buyer wallet unchanged. A non-numeric fee → 400 `"Delivery fee must be a valid amount."`.
- **TC-PAY-04 — Checkout escrow & combined balances.** Seeded buyer (500,000) buys the certified wheat case (crop total 225,000) with a fee of 5,000: response carries `delivery_fee_pkr` 5,000, the floor, and `remaining_wallet_balance_pkr` 270,000; crop holding = 225,000 `HELD`; fee holding = 5,000 `HELD`; `total_amount_pkr` still 225,000.
- **TC-PAY-05 — Raise rules.** On an unclaimed fee order: raise 5,000 → 8,000 succeeds (wallet debited exactly 3,000 more; holding = 8,000). Equal (8,000) → 400 `"Delivery fee must be greater than the current posted fee."`; decrease (7,000) → 400 (same); below-floor → 400 (floor string); raise beyond wallet balance → 400 `"Insufficient wallet balance."` with holding unchanged. After a transporter claims: raise → 400 `"Delivery fee can only be changed before a transporter claims the order."`. First-posting on a legacy unclaimed order creates the holding. Non-owner buyer → 404.
- **TC-PAY-06 — Confirm split.** Full lifecycle with fee 5,000: confirm → farmer wallet credited exactly the crop amount (225,000; unchanged from the certified case), transporter wallet credited exactly 5,000; crop ref `TRIGGER:buyer_confirmation;REF:TX-<id>-SETTLE`, fee ref `TRIGGER:buyer_confirmation;REF:TX-<id>-FEE`; both holdings `RELEASED`; order `Completed`.
- **TC-PAY-07 — Legacy path.** Checkout **without** a fee: confirm after delivery settles the crop exactly as certified, creates no fee holding and no transporter wallet credit; a second legacy order cancelled from `Escrow_Funded` refunds the crop only. All pre-existing response fields unchanged (FR-PAY-008).
- **TC-PAY-08 — Cancel refunds both.** Fee order cancelled pre-pickup by the buyer: buyer wallet restored by crop + fee; crop holding `REFUNDED` with `…-REFUND` ref; fee holding `REFUNDED` with `TRIGGER:buyer_cancellation;REF:TX-<id>-FEE-REFUND`; listing back to `Active`. Farmer-cancellation leg asserts the `farmer_cancellation` trigger on both refs.
- **TC-PAY-09 — Dispute freezes both.** Fee order disputed from `Delivered`: order `Disputed`; both holdings `DISPUTED`; no wallet balance changes anywhere; fee `released_at` and `release_tx_ref` remain `NULL`.
- **TC-PAY-10 — Wallet endpoint & board visibility.** `GET /api/transporter/wallet`: transporter → 200 with the credited balance after TC-PAY-06's settlement; a never-paid transporter → 200 `0.0` (row get-or-created); farmer/buyer → 403 `"Access denied."`; anon → 401. Job board shows the posted fee on a fee order and `delivery_fee_pkr: null` on a legacy order; assigned list and both order lists agree (FR-PAY-004).

**Gate arithmetic:** `run_gate.py` SUITES gains `("test_transporter_payments.py", 10)`; the frontend contract suite covers new markup with zero new cases. Gate total: **148 + 10 = 158 / 158**.

### 10.3 Live End-to-End Demo (acceptance, by hand, on the demo laptop)
1. Buyer opens a listing: the checkout form shows the computed floor; buyer posts the floor amount and checks out — wallet drops by crop + fee; both holdings visible.
2. A second checkout attempt with a typed fee below the floor is rejected with the floor error.
3. Buyer raises the first order's fee from the orders page; the board's fee updates.
4. Verified transporter sees the fee on the job board, claims, picks up, delivers.
5. Buyer confirms: farmer wallet rises by the crop amount; transporter wallet pill rises by the fee; both transaction references visible in the database/report.
6. Legacy run: a checkout with the fee field omitted (API-level) settles exactly as an Increment 3 order.

---

## 11. Risk Analysis & Mitigation Engineering

| Risk ID | Risk Description | Severity | Probability | Technical Mitigation Strategy |
|---|---|:---:|:---:|---|
| **RSK-PAY-01** | **Money-core regression:** the fee hooks disturb the certified crop flow (wrong totals, broken settlement, re-sequenced tests). | High | Medium | Additive design (§4.1, §4.3): fee is a parallel holding; `total_amount_pkr` semantics unchanged; `escrow_service.py` untouched with an empty-diff gate; zero existing-test modifications (§10.1 rule 2); full gate at every phase boundary. |
| **RSK-PAY-02** | **Rate-card mispricing:** Rs 30/tonne-km or the Rs 2,500 minimum is too low (jobs still strand) or too high (buyers overpay / refuse checkout). | Medium | Medium | Constants are owner-pinned policy (§13 Q2), isolated in one service, and changeable by plan amendment without touching logic; the floor is a minimum, never a price — buyers may post more, and raise-only repricing corrects under-posting while unclaimed. |
| **RSK-PAY-03** | **NULL-GPS buyers:** legacy buyer profiles have no warehouse coordinates, so no distance exists. | Medium | High | Flat-minimum fallback (FR-PAY-002) with `floor_basis` disclosed in the quote and the form; registration map picker (Inc-3) means new buyers normally carry coordinates. |
| **RSK-PAY-04** | **Raise/claim race:** a transporter claims in the same moment the buyer raises — the raise must not land on a claimed job, nor the claim on a stale fee. | High | Low | The raise runs in `BEGIN IMMEDIATE` and re-checks "no `deliveries` row" inside the transaction; claim likewise transacts against the order. Whichever commits first wins; the other sees the committed state and fails cleanly (TC-PAY-05's after-claim leg). |
| **RSK-PAY-05** | **Double credit on confirm retry:** a repeated or retried confirmation credits the transporter (or farmer) twice. | High | Low | Order-state gate (`Delivered` only) already prevents a second confirm; fee release additionally transitions conditionally on `fee_status = 'HELD'` and credits only on a successful transition (§4.2 rule 4); TC-PAY-06 asserts exact balances. |
| **RSK-PAY-06** | **Fee-less orders strand:** a legacy-path order shows no fee and no transporter claims it. | Medium | Medium | The board labels it "No fee posted" (§7.2); the buyer can first-post a fee at any time while unclaimed (FR-PAY-003); the pre-pickup cancel exit (crop + fee refund rules) remains available, as the decision note records. The checkout form requiring a fee makes new fee-less orders a deliberate API-level act, not an accident. |
| **RSK-PAY-07** | **Frontend field-name drift** (repeat of the pre-Inc-3 orders-pages incident): pages read invented fee field names and render blanks. | Medium | Medium | §6.3 pins the two key names; Phase 3 DoDs require grepping every frontend fee read against the serializers; the frontend contract suite fails on undefined IDs/classes. |
| **RSK-PAY-08** | **Quote/checkout floor divergence:** the fee the form displayed differs from the floor checkout enforces (stale quote, edited listing). | Low | Low | Checkout and raise always recompute from persisted data inside the transaction (§1.2 principle 4); the quote is labelled advisory by design and TC-PAY-03 proves the server's floor is the enforced one. |

---

## 12. Future-Increment Readiness & Architectural Seams
This increment intentionally leaves hooks for future increments without building them:

1. **Dispute adjudication (next compliance/Admin increment):** `delivery_fee_holdings.fee_status = 'DISPUTED'` is the exact mirror of the crop freeze, so an adjudication workflow can release/refund both holdings through the same two primitives (`release_delivery_fee` / `refund_delivery_fee` already accept a `trigger` parameter — an adjudication trigger string is all a future increment must add).
2. **OTP / verification-method symmetry:** not applicable to money, but the fee ledger follows the same audit pattern as transporter verification — every movement records who triggered it and a reference — so a future audit view can join crop and fee references per order without schema change.
3. **Rate-card evolution:** because the constants live in one service and the floor is recomputed per transaction, a future increment can introduce distance bands, per-vehicle rates (the `transporters.vehicle_type` column already exists), or a configuration table without changing any endpoint or table.
4. **Transporter earnings history:** `transporter_wallets` is a balance, not a ledger; if a future increment needs per-payment history, `delivery_fee_holdings.release_tx_ref` + `released_at` already identify every credit — a history view is a read model over the holdings table, no migration required.
5. **Withdrawal rails (deliberately unseamed):** no column, endpoint, or status anticipates cash-out. If real payouts are ever adopted, they arrive as their own designed increment — consistent with §3 item 3.

---

## 13. Decisions & Open Questions

### 13.1 Status: SETTLED — from the approved decision note (2026-12-05), not open
- **Buyer pays** (load-board model); the farmer's crop price is never reduced by transport costs.
- **Fee posted at checkout**, escrowed alongside — never inside — the crop money, as a separately tracked amount.
- **Computed floor** under the fee (distance × tonnage vs a pinned rate card); below-floor fees are rejected.
- **Raise-only repricing** while unclaimed; the difference is escrowed at raise time.
- **Release splits on buyer confirmation**: crop → farmer, fee → transporter wallet. **D-INC3-01 stands** — buyer confirmation is the only release trigger; no auto-release is introduced for the fee.
- **Cancel pre-pickup refunds both; dispute freezes both.**
- **Out:** bidding/negotiation, farmer-paid or split fees, withdrawal rails.

### 13.2 Status: RULED — owner decisions recorded 2026-12-06

| # | Question | Plan's Recommendation | If the owner decides otherwise |
|---|---|---|---|
| **Q1** | **Increment numbering:** this increment was planned after the old roadmap had already assigned "Increment 4" to the agronomist/compliance work. | **This becomes Increment 4** (Transporter Payments); the agronomist/compliance roadmap shifts to **Increment 5**. Rationale: payments complete the Increment 3 logistics story (the transporter is paid for the delivery Inc-3 built), and numbering should follow execution order. Docs folders and the SRS addendum numbering follow this ruling. | Keeping the old roadmap numbering (payments as a side increment, agronomist/compliance stays "Increment 4") costs nothing technically — only document/folder naming in Phase 0 (Task 0.4) changes. |
| **Q2** ★ | **Rate card:** `RATE_PKR_PER_TONNE_KM = 30`, `MIN_FEE_PKR = 2500` (§4.4). | **Approve as pinned.** Sanity check: Peshawar → Lahore is ≈ 384 km straight-line; at 5 tonnes the floor is ceil(383.57 × 5 × 30) ≈ Rs 57,536 — the distance term dominates for real loads, and the flat minimum governs only short/local or GPS-less deliveries. The constants are policy: cheap to amend later, expensive to leave floating. | Any other values drop into §4.4 and TC-PAY-01/02 unchanged in shape (the test's worked numbers are recomputed from the pinned constants). A substantially higher minimum raises RSK-PAY-02's buyer-refusal side; a lower one weakens the anti-stranding guarantee the floor exists for. |
| **Q3** ★ | **Fee-optional API seam** (Resolution 1, §4.1): `delivery_fee_pkr` optional at the API; the checkout **form** requires it. | **Approve the seam.** It is what keeps the certified Increment 2 suites at zero re-sequencing (§10.1 rule 2) while the product behaviour — every form checkout posts a fee — is fully enforced where users actually are. First-posting via the raise endpoint closes the remaining gap. | **Strict-required** (fee mandatory at the API) is the cleaner contract long-term, but it re-opens the certified money core: every existing checkout case in the escrow/marketplace suites must be re-sequenced to compute and post a fee, §10.1 rule 2 falls, and Phase 2 grows. Choose it knowingly, not by default. |
| **Q4** | **Farmer visibility of the fee:** the farmer sees `delivery_fee_pkr` + `fee_status` on their order list (§6.3 includes the farmer serializer). | **Visible.** The farmer already sees the transporter’s name and delivery state on the same row (Inc-3); the fee is the buyer's money, not the farmer's, but its `HELD`/`RELEASED` status explains the delivery's progress, and symmetry with the buyer view prevents "why can they see it and I can't" confusion at presentation time. | Hiding it from the farmer removes the two keys from the farmer serializer's projection and the farmer page only — a Phase 2/3 deletion, no structural cost. The buyer, board, and assigned views are unaffected either way. |
| **Q5** | **Quote endpoint shape:** a dedicated `POST /api/orders/delivery-fee-quote`, vs computing the floor inside the marketplace listing response. | **Separate endpoint, as designed (§6.1).** The floor depends on the *calling buyer's* warehouse, so it cannot be a property of the public listing; a dedicated authenticated endpoint keeps the marketplace contract untouched and gives the raise flow the same quote source. | Folding a per-buyer floor into an authenticated listing-detail response is possible but couples the marketplace serializer to payments and still needs a second call shape for the raise flow — more surface, no gain. |

★ = the design resolutions flagged for explicit owner ruling (rate-card constants, §4.4; fee-optional seam, §4.1). Q1, Q4, and Q5 have safe defaults and can be ruled with the plan approval.

**RULINGS (Ameer Muawiyah, Scrum Master — 2026-12-06): the plan is APPROVED with the recommended ruling on every question.** Q1 — this increment is **Increment 4**; the agronomist/compliance roadmap shifts to Increment 5. Q2 — the rate card is pinned as recommended: `RATE_PKR_PER_TONNE_KM = 30`, `MIN_FEE_PKR = 2500`. Q3 — the fee-optional API seam is approved (form requires the fee; legacy fee-less orders remain valid). Q4 — the fee is visible to the farmer. Q5 — the separate quote endpoint stands as designed.

---

*End of Master Architecture & Execution Plan for the Transporter Payments Increment (v1.0).*
**Status:** APPROVED v1.0 — 2026-12-06. Phase 0 may start; no code is written before Phase 0 completes.
