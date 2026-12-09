# System Sequence Diagrams
## Increment 4: Transporter Payments (Buyer-Paid Delivery Fees, Separate Fee Escrow & Transporter Wallets)

| Field | Value |
|---|---|
| **Project Name** | Agri-Grid: Smart Agriculture & Food Security Ecosystem |
| **Document ID** | `AG-SSD-INC4-002` |
| **Version** | 1.0 (Increment 4 Sequence Diagrams — Phase 0 Deliverable) |
| **Prepared By** | Iqra Fayaz (Software Architect & API Designer) |
| **Reviewed By** | Ameer Muawiyah (Scrum Master + Core Backend Engineer) |
| **Date** | 2026-12-06 |
| **Baseline Source** | `AG-PLAN-PAY-001 v1.0` (approved 2026-12-06), `AG-SRS-INC4-001 v1.0`, `AG-API-INC4-001 v1.0`, `4_Increment_4_Payments_Decision_Note.md` |
| **Prior Reference** | `AG-SSD-INC1-002 v1.1`, `AG-SSD-INC2-002 v1.1`, `AG-SSD-INC3-002 v1.0` (`Documentation/Increment_3_Sequence_Diagrams.md`) |
| **Location** | `./Documentation/Increment_4_Sequence_Diagrams.md` |

---

## Table of Contents

1. [Architectural Modeling Rules & Increment 4 Invariants](#1-architectural-modeling-rules--increment-4-invariants)
2. [Diagram 15 — Checkout With a Delivery Fee](#2-diagram-15--checkout-with-a-delivery-fee)
3. [Diagram 16 — Split Release on Buyer Confirmation](#3-diagram-16--split-release-on-buyer-confirmation)
4. [Diagram 17 — Raise / First-Post the Delivery Fee](#4-diagram-17--raise--first-post-the-delivery-fee)
5. [Amendment Note to Cancel & Dispute Flows (`FR-PAY-006`)](#5-amendment-note-to-cancel--dispute-flows-fr-pay-006)
6. [Global Participant Legend (Increment 4 Extensions)](#6-global-participant-legend-increment-4-extensions)
7. [Traceability Matrix (Diagrams to FRs in `AG-SRS-INC4-001` & Contracts `AG-API-INC4-001`)](#7-traceability-matrix-diagrams-to-frs-in-ag-srs-inc4-001--contracts-ag-api-inc4-001)
8. [Revision History & Verification Sign-Off](#8-revision-history--verification-sign-off)

---

## 1. Architectural Modeling Rules & Increment 4 Invariants

1. **Mermaid Rendering Compliance Rule**: No literal semicolon (`;`) may appear inside Mermaid diagram text because Mermaid treats `;` as a statement terminator. All semicolons rendered inside diagram text (such as `TRIGGER:...;REF:...` references) are encoded as `&#59;`.
2. **UML 2.5 Strict Control Flow & Top-Level Declarations**: All participants (`actor`, `participant`) are declared at the head of each diagram. Every conditional branch uses `alt ... else ... end` and returns the exact HTTP status code and JSON error string pinned in `Documentation/Increment_4_API_Contracts_Delta.md` (`AG-API-INC4-001 v1.0`).
3. **Policy Constants & Computed Floor (`AG-API-INC4-001 §2.1`)**: `RATE_PKR_PER_TONNE_KM = 30`, `MIN_FEE_PKR = 2500`, `floor_fee_pkr = max(MIN_FEE_PKR, ceil(distance_km × (quantity_kg / 1000) × RATE_PKR_PER_TONNE_KM))`. Quote responses are advisory only; `POST /api/orders` and `POST /api/orders/<id>/delivery-fee` always recompute the floor inside their `BEGIN IMMEDIATE` transactions.
4. **Separate Fee Escrow & Untouched Money Core (`AG-API-INC4-001 §1, §2.2`)**: `delivery_fee_holdings` (`1:1` with `orders`) holds delivery fees separately from `escrow_holdings`; `orders.total_amount_pkr` remains the crop total only; `backend/services/escrow_service.py` is unmodified.
5. **Single Release Trigger (`D-INC3-01` Unchanged)**: Buyer confirmation (`POST /api/orders/<id>/confirm-delivery`) remains the sole trigger that releases crop proceeds (`farmer_wallets`) and delivery fee holdings (`transporter_wallets`), atomically.
6. **Legacy Safety (`FR-PAY-008`)**: Omitting `delivery_fee_pkr` (or passing `null`) on checkout executes the unchanged Increment 2/3 path with zero fee holding created, zero wallet fee movement, and `null` fee keys on downstream responses.

---

## 2. Diagram 15 — Checkout With a Delivery Fee

> **Contracts & FR Trace:** `AG-API-INC4-001 §2.1, §2.4, §3.1, §4.1`; `FR-PAY-001`, `FR-PAY-002`, `FR-PAY-008`, `NFR-SEC-001`, `NFR-SEC-003`  
> **Key Flows:** Buyer requests advisory delivery-fee quote (`POST /api/orders/delivery-fee-quote`, including NULL-GPS `flat_minimum` branch and missing/deleted listing `404`), then executes atomic checkout (`POST /api/orders`) with `delivery_fee_pkr` (floor recomputed in transaction, below-floor `400`, combined crop + fee balance check, dual escrow commit) or via the legacy fee-less path (`delivery_fee_pkr` omitted -> no fee holding).

```mermaid
sequenceDiagram
    actor Buyer as B2B Buyer (Browser)
    participant FE as Frontend<br/>(buyer.js / buyer_dashboard.html)
    participant BE as Orders Controller<br/>(backend/orders.py)
    participant ORD as Order Service<br/>(services/order_service.py)
    participant PAY as Payments Service<br/>(services/payments_service.py)
    participant DB as SQL Database<br/>(agrigrid.db)

    Note over Buyer,DB: DIAGRAM 15 — Checkout With a Delivery Fee (Quote, Floor Check & Dual Escrow)

    %% PHASE A: Advisory Delivery-Fee Quote
    rect rgb(245, 248, 255)
        Note over Buyer,DB: PHASE A: Advisory Delivery-Fee Quote (FR-PAY-002, POST /api/orders/delivery-fee-quote)
        Buyer->>FE: Selects active listing #1 in checkout modal
        FE->>BE: POST /api/orders/delivery-fee-quote {"listing_id": 1}<br/>[Header: Authorization: Bearer <buyer_jwt>]

        alt Caller unauthenticated OR role != buyer
            BE-->>FE: HTTP 401 ("Authentication required. Please log in.")<br/>or HTTP 403 ("Access denied.")
            FE-->>Buyer: Auth / Role rejection
        else Authenticated buyer
            BE->>PAY: compute_listing_fee_quote(conn, listing_id=1, buyer_id=jwt.buyer_id)
            PAY->>DB: SELECT l.gps_latitude, l.gps_longitude, l.quantity_kg, l.status,<br/>b.warehouse_gps_latitude, b.warehouse_gps_longitude FROM listings l, buyers b

            alt Listing missing or deleted
                DB-->>PAY: Empty row or status = 'Deleted'
                PAY-->>BE: ListingNotFoundError
                BE-->>FE: HTTP 404 Not Found<br/>{"success": false, "error": "Listing not found."}
                FE-->>Buyer: Missing listing alert
            else Buyer warehouse_gps_latitude OR warehouse_gps_longitude IS NULL
                DB-->>PAY: Listing coords + NULL buyer warehouse GPS
                PAY-->>BE: {"distance_km": null, "floor_fee_pkr": 2500, "floor_basis": "flat_minimum"}
                BE-->>FE: HTTP 200 OK<br/>{"success": true, "data": {"distance_km": null, "floor_fee_pkr": 2500, "floor_basis": "flat_minimum"}}
                FE-->>Buyer: Displays minimum Rs 2,500 (flat minimum) & prefills fee input
            else Buyer warehouse GPS present
                DB-->>PAY: Listing coords + Buyer warehouse coords + quantity_kg
                PAY->>PAY: distance_km = haversine(listing_gps, warehouse_gps, R=6371.0)<br/>floor_fee_pkr = max(2500, ceil(distance_km * (quantity_kg/1000) * 30))
                PAY-->>BE: {"distance_km": 38.42, "floor_fee_pkr": 5763, "floor_basis": "distance"}
                BE-->>FE: HTTP 200 OK<br/>{"success": true, "data": {"distance_km": 38.42, "floor_fee_pkr": 5763, "floor_basis": "distance"}}
                FE-->>Buyer: Displays minimum Rs 5,763 (38.42 km) + commitment breakdown
            end
        end
    end

    %% PHASE B: Atomic Checkout With / Without Delivery Fee
    rect rgb(255, 250, 240)
        Note over Buyer,DB: PHASE B: Atomic Checkout With Fee vs. Legacy Fee-Less Path (FR-PAY-001, FR-PAY-008)
        alt Checkout WITH delivery_fee_pkr (Standard UI / Fee-Backed Order)
            Buyer->>FE: Submits checkout form (delivery_fee_pkr = 5763.0)
            FE->>BE: POST /api/orders {..., "delivery_fee_pkr": 5763.0}

            alt delivery_fee_pkr is not a positive finite number (or bool/string)
                BE-->>FE: HTTP 400 Bad Request<br/>{"success": false, "error": "Delivery fee must be a valid amount."}
                FE-->>Buyer: Invalid fee amount error
            else Valid numeric delivery_fee_pkr
                BE->>ORD: create_order(conn, buyer_id, ..., delivery_fee_pkr=5763.0)
                ORD->>DB: BEGIN IMMEDIATE
                ORD->>DB: SELECT listing (+ gps_latitude, gps_longitude), buyers warehouse GPS, buyer_wallets balance
                ORD->>PAY: compute_delivery_fee_floor(...) inside transaction

                alt delivery_fee_pkr < recomputed floor_fee_pkr
                    PAY-->>ORD: Fee below minimum (floor = 5763)
                    ORD->>DB: ROLLBACK
                    ORD-->>BE: OrderError (400)
                    BE-->>FE: HTTP 400 Bad Request<br/>{"success": false, "error": "Delivery fee is below the minimum for this delivery."}
                    FE-->>Buyer: Below-floor error — zero order or wallet mutation
                else buyer_wallets.balance_pkr < (total_amount_pkr + delivery_fee_pkr)
                    ORD->>DB: ROLLBACK
                    ORD-->>BE: InsufficientBalanceError (400)
                    BE-->>FE: HTTP 400 Bad Request<br/>{"success": false, "error": "Insufficient wallet balance."}
                    FE-->>Buyer: Insufficient combined balance error
                else Combined wallet balance covers total_amount_pkr + delivery_fee_pkr
                    ORD->>DB: UPDATE buyer_wallets SET balance_pkr = balance_pkr - (total_amount_pkr + delivery_fee_pkr)
                    ORD->>DB: INSERT INTO orders (total_amount_pkr = crop total only)
                    ORD->>DB: INSERT INTO escrow_holdings (order_id, held_amount_pkr = total_amount_pkr, 'HELD')
                    ORD->>PAY: create_fee_holding(conn, order_id, 5763.0, now_str)
                    PAY->>DB: INSERT INTO delivery_fee_holdings (order_id, held_amount_pkr = 5763.0, fee_status = 'HELD')
                    ORD->>DB: UPDATE listings SET status = 'Sold' -> COMMIT
                    ORD-->>BE: Order summary + delivery_fee_pkr=5763.0 + delivery_fee_floor_pkr=5763
                    BE-->>FE: HTTP 201 Created<br/>{"success": true, "message": "Order created successfully. Escrow funds locked.",<br/>"data": {"order_id": 8941, "total_amount_pkr": 225000.0, "delivery_fee_pkr": 5763.0, "delivery_fee_floor_pkr": 5763, "remaining_wallet_balance_pkr": ...}}
                    FE-->>Buyer: Checkout confirmed with separate crop total and delivery fee
                end
            end

        else Legacy / Fee-Less API Path (delivery_fee_pkr omitted or null — FR-PAY-008)
            FE->>BE: POST /api/orders {"listing_id": 1, "ordered_quantity_kg": 5000, ...} (no delivery_fee_pkr)
            BE->>ORD: create_order(conn, buyer_id, ..., delivery_fee_pkr=None)
            ORD->>DB: BEGIN IMMEDIATE -> compute floor -> debit total_amount_pkr only -> INSERT orders + escrow_holdings -> COMMIT
            Note over DB: Zero rows inserted into delivery_fee_holdings
            ORD-->>BE: Legacy order summary + delivery_fee_pkr=null + delivery_fee_floor_pkr=5763
            BE-->>FE: HTTP 201 Created<br/>{"success": true, "message": "Order created successfully. Escrow funds locked.",<br/>"data": {"order_id": 8941, "total_amount_pkr": 225000.0, "delivery_fee_pkr": null, "delivery_fee_floor_pkr": 5763, "remaining_wallet_balance_pkr": 275000.0}}
        end
    end
```

---

## 3. Diagram 16 — Split Release on Buyer Confirmation

> **Contracts & FR Trace:** `AG-API-INC4-001 §2.2, §2.4, §4.2`; `FR-PAY-005`, `FR-PAY-007`, `FR-PAY-008`, `D-INC3-01`, `NFR-SEC-003`  
> **Key Flows:** Buyer confirms a `'Delivered'` order (`POST /api/orders/<id>/confirm-delivery`); inside one `BEGIN IMMEDIATE` transaction, `escrow_service.release_escrow` (untouched) credits `farmer_wallets` with `TRIGGER:buyer_confirmation;REF:TX-<order_id>-SETTLE` AND `payments_service.release_delivery_fee` atomically transitions `delivery_fee_holdings` to `'RELEASED'` and credits `transporter_wallets` with `TRIGGER:buyer_confirmation;REF:TX-<order_id>-FEE`. Includes the legacy no-holding alternative (`FR-PAY-008`).

```mermaid
sequenceDiagram
    actor Buyer as B2B Buyer (Browser)
    participant FE as Frontend<br/>(buyer_orders.js)
    participant BE as Orders Controller<br/>(backend/orders.py)
    participant ORD as Order Service<br/>(services/order_service.py)
    participant ESC as Escrow Service [UNTOUCHED]<br/>(services/escrow_service.py)
    participant PAY as Payments Service<br/>(services/payments_service.py)
    participant DB as SQL Database<br/>(agrigrid.db)

    Note over Buyer,DB: DIAGRAM 16 — Split Release on Buyer Confirmation (FR-PAY-005, FR-PAY-007, FR-PAY-008, D-INC3-01)

    Buyer->>FE: Clicks "Confirm Delivery" on Delivered Order #8941
    FE->>BE: POST /api/orders/8941/confirm-delivery<br/>[Header: Authorization: Bearer <buyer_jwt>]

    alt Caller unauthenticated OR role != buyer
        BE-->>FE: HTTP 401 ("Authentication required. Please log in.")<br/>or HTTP 403 ("Access denied.")
        FE-->>Buyer: Auth / Role rejection
    else Authenticated buyer
        BE->>ORD: confirm_delivery(conn, order_id=8941, caller_buyer_id=jwt.buyer_id)
        ORD->>DB: BEGIN IMMEDIATE
        ORD->>DB: SELECT o.id, o.order_number, o.buyer_id, o.farmer_id, o.order_status, o.delivered_at,<br/>e.held_amount_pkr, e.escrow_status FROM orders o JOIN escrow_holdings e ON o.id = e.order_id WHERE o.id = 8941

        alt Order missing OR caller_buyer_id != o.buyer_id
            DB-->>ORD: Empty or buyer mismatch
            ORD->>DB: ROLLBACK
            ORD-->>BE: OrderNotFound (404)
            BE-->>FE: HTTP 404 Not Found<br/>{"success": false, "error": "Order not found."}
            FE-->>Buyer: Unified 404 alert
        else o.order_status != 'Delivered'
            DB-->>ORD: Invalid status (e.g. Escrow_Funded or In_Transit)
            ORD->>DB: ROLLBACK
            ORD-->>BE: InvalidOrderStatus (400)
            BE-->>FE: HTTP 400 Bad Request<br/>{"success": false, "error": "Order cannot be confirmed in current status."}
            FE-->>Buyer: Invalid status error — no funds moved
        else o.order_status == 'Delivered'
            ORD->>DB: UPDATE orders SET order_status = 'Completed', updated_at = now_str WHERE id = 8941<br/>(preserves transporter delivered_at)
            ORD->>ESC: release_escrow(conn, order_id=8941, "buyer_confirmation")
            ESC->>DB: UPDATE escrow_holdings SET escrow_status = 'RELEASED', released_at = now_str,<br/>release_tx_ref = 'TRIGGER:buyer_confirmation&#59;REF:TX-8941-SETTLE' WHERE order_id = 8941
            ESC->>DB: UPSERT farmer_wallets (+225000.0)
            ESC-->>ORD: {"release_tx_ref": "TRIGGER:buyer_confirmation&#59;REF:TX-8941-SETTLE"}

            ORD->>PAY: release_delivery_fee(conn, order_id=8941, "buyer_confirmation")
            PAY->>DB: SELECT id, held_amount_pkr, fee_status, release_tx_ref FROM delivery_fee_holdings WHERE order_id = 8941

            alt Fee holding exists for Order #8941
                DB-->>PAY: Row (held_amount_pkr = 5000.0, fee_status = 'HELD')
                PAY->>DB: SELECT transporter_id FROM deliveries WHERE order_id = 8941
                Note over PAY,DB: Missing delivery row rolls back entire transaction (crop + fee)
                PAY->>DB: UPDATE delivery_fee_holdings SET fee_status = 'RELEASED', released_at = now_str,<br/>release_tx_ref = 'TRIGGER:buyer_confirmation&#59;REF:TX-8941-FEE' WHERE order_id = 8941 AND fee_status = 'HELD'
                Note over PAY,DB: Wallet credited only when UPDATE rowcount == 1 (idempotent guard)
                PAY->>DB: INSERT INTO transporter_wallets (transporter_id, balance_pkr) VALUES (tid, 5000.0)<br/>ON CONFLICT(transporter_id) DO UPDATE SET balance_pkr = balance_pkr + 5000.0
                PAY-->>ORD: {"delivery_fee_pkr": 5000.0, "fee_status": "RELEASED", "fee_release_tx_ref": "TRIGGER:buyer_confirmation&#59;REF:TX-8941-FEE"}
                ORD->>DB: COMMIT
                BE-->>FE: HTTP 200 OK<br/>{"success": true, "message": "Delivery confirmed and escrow funds released to farmer.",<br/>"data": {"order_id": 8941, "order_status": "Completed", "escrow_status": "RELEASED",<br/>"release_tx_ref": "TRIGGER:buyer_confirmation&#59;REF:TX-8941-SETTLE",<br/>"delivery_fee_pkr": 5000.0, "fee_status": "RELEASED", "fee_release_tx_ref": "TRIGGER:buyer_confirmation&#59;REF:TX-8941-FEE"}}
                FE-->>Buyer: Atomic split settlement complete (Farmer + Transporter credited)

            else Legacy order — No delivery_fee_holdings row exists (FR-PAY-008)
                DB-->>PAY: No fee holding row
                PAY-->>ORD: {"delivery_fee_pkr": null, "fee_status": null, "fee_release_tx_ref": null}
                ORD->>DB: COMMIT
                BE-->>FE: HTTP 200 OK<br/>{"success": true, "message": "Delivery confirmed and escrow funds released to farmer.",<br/>"data": {"order_id": 8941, "order_status": "Completed", "escrow_status": "RELEASED",<br/>"release_tx_ref": "TRIGGER:buyer_confirmation&#59;REF:TX-8941-SETTLE",<br/>"delivery_fee_pkr": null, "fee_status": null, "fee_release_tx_ref": null}}
                FE-->>Buyer: Legacy settlement complete (crop released, zero fee mutation)
            end
        end
    end
```

---

## 4. Diagram 17 — Raise / First-Post the Delivery Fee

> **Contracts & FR Trace:** `AG-API-INC4-001 §2.4, §3.2`; `FR-PAY-003`, `NFR-SEC-001`, `NFR-SEC-003`  
> **Key Flows:** Buyer invokes `POST /api/orders/<id>/delivery-fee` following the exact 8-step guard sequence pinned in `AG-API-INC4-001 §3.2` (`401` -> `403` -> `404` -> `400` claimed/status -> `400` valid amount -> `400` floor -> `400` strict increase -> `400` balance), then atomically debits only the delta (`new_fee - current_held_fee`) on a raise OR debits the full fee and inserts a new holding in the first-posting variant on a legacy fee-less order.

```mermaid
sequenceDiagram
    actor Buyer as B2B Buyer (Browser)
    participant FE as Frontend<br/>(buyer_orders.js)
    participant BE as Orders Controller<br/>(backend/orders.py)
    participant PAY as Payments Service<br/>(services/payments_service.py)
    participant DB as SQL Database<br/>(agrigrid.db)

    Note over Buyer,DB: DIAGRAM 17 — Raise / First-Post Delivery Fee (Pinned 8-Step Guard Chain, FR-PAY-003)

    Buyer->>FE: Opens fee modal on unclaimed Escrow_Funded Order #8941 and submits delivery_fee_pkr
    FE->>BE: POST /api/orders/8941/delivery-fee {"delivery_fee_pkr": 8000}<br/>[Header: Authorization: Bearer <buyer_jwt>]

    %% Guards 1 & 2: Authentication and Role
    alt 1. Missing / Invalid Bearer token
        BE-->>FE: HTTP 401 Unauthorized<br/>{"success": false, "error": "Authentication required. Please log in."}
    else 2. Caller role != buyer
        BE-->>FE: HTTP 403 Forbidden<br/>{"success": false, "error": "Access denied."}
    else Caller authenticated as buyer
        BE->>PAY: raise_delivery_fee(conn, order_id=8941, buyer_id=jwt.buyer_id, raw_fee=payload.get("delivery_fee_pkr"))
        PAY->>DB: BEGIN IMMEDIATE
        PAY->>DB: SELECT order, listing GPS/qty, buyer warehouse GPS, deliveries.id, delivery_fee_holdings.held_amount_pkr

        %% Guard 3: Order exists & caller's
        alt 3. Order missing OR order.buyer_id != jwt.buyer_id
            PAY->>DB: ROLLBACK
            BE-->>FE: HTTP 404 Not Found<br/>{"success": false, "error": "Order not found."}

        %% Guard 4: State / unclaimed
        else 4. order_status != 'Escrow_Funded' OR deliveries row exists (claimed)
            PAY->>DB: ROLLBACK
            BE-->>FE: HTTP 400 Bad Request<br/>{"success": false, "error": "Delivery fee can only be changed before a transporter claims the order."}

        %% Guard 5: Fee validity
        else 5. raw_fee missing, bool, non-numeric, NaN/Inf, or <= 0
            PAY->>DB: ROLLBACK
            BE-->>FE: HTTP 400 Bad Request<br/>{"success": false, "error": "Delivery fee must be a valid amount."}

        else Guards 1-5 passed — compute floor inside transaction
            PAY->>PAY: floor_fee_pkr = compute_delivery_fee_floor(listing_gps, warehouse_gps, quantity_kg)

            %% Guard 6: Floor
            alt 6. new_fee_pkr < floor_fee_pkr
                PAY->>DB: ROLLBACK
                BE-->>FE: HTTP 400 Bad Request<br/>{"success": false, "error": "Delivery fee is below the minimum for this delivery."}

            %% Guard 7: Strict increase (when holding already exists)
            else 7. Existing fee holding AND new_fee_pkr <= current_held_fee_pkr
                PAY->>DB: ROLLBACK
                BE-->>FE: HTTP 400 Bad Request<br/>{"success": false, "error": "Delivery fee must be greater than the current posted fee."}

            else Compute delta = new_fee_pkr - (current_held_fee_pkr or 0.0) & check buyer wallet
                PAY->>DB: SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = jwt.buyer_id

                %% Guard 8: Balance
                alt 8. balance_pkr < delta
                    PAY->>DB: ROLLBACK
                    BE-->>FE: HTTP 400 Bad Request<br/>{"success": false, "error": "Insufficient wallet balance."}

                else Raise on existing fee holding (delta = new_fee - current_held_fee)
                    PAY->>DB: UPDATE buyer_wallets SET balance_pkr = balance_pkr - delta
                    PAY->>DB: UPDATE delivery_fee_holdings SET held_amount_pkr = new_fee_pkr WHERE order_id = 8941 AND fee_status = 'HELD'
                    PAY->>DB: COMMIT
                    BE-->>FE: HTTP 200 OK<br/>{"success": true, "data": {"order_id": 8941, "order_number": "ORD-2026-8941",<br/>"delivery_fee_pkr": 8000.0, "delivery_fee_floor_pkr": 5763, "fee_status": "HELD", "remaining_wallet_balance_pkr": 267000.0}}
                    FE-->>Buyer: Updated fee (Rs 8,000) visible on orders & logistics job board

                else First-posting variant on legacy fee-less order (delta = full new_fee_pkr)
                    PAY->>DB: UPDATE buyer_wallets SET balance_pkr = balance_pkr - new_fee_pkr
                    PAY->>DB: INSERT INTO delivery_fee_holdings (order_id, held_amount_pkr, fee_status) VALUES (8941, new_fee_pkr, 'HELD')
                    PAY->>DB: COMMIT
                    BE-->>FE: HTTP 200 OK<br/>{"success": true, "data": {"order_id": 8941, "order_number": "ORD-2026-8941",<br/>"delivery_fee_pkr": 8000.0, "delivery_fee_floor_pkr": 5763, "fee_status": "HELD", "remaining_wallet_balance_pkr": ...}}
                    FE-->>Buyer: First-posted fee holding created — job board now shows Rs 8,000
                end
            end
        end
    end
```

---

## 5. Amendment Note to Cancel & Dispute Flows (`FR-PAY-006`)

> **Target Baseline Flows:** `Documentation/Increment_2_Sequence_Diagrams.md` — Cancel & Dispute Flows; `Documentation/Increment_3_Sequence_Diagrams.md` — Diagram 12 Phase E (`Delivered -> Disputed` & `Escrow_Funded`-only Cancel); `Documentation/Increment_4_API_Contracts_Delta.md` §§2.2, 4.3, 4.4  
> **Plan & FR Trace:** `FR-PAY-006`, `FR-PAY-008`, `FEAT-PAY-06`

No standalone sequence diagram is added for cancellation or dispute; both extend their existing `BEGIN IMMEDIATE` transactions in `backend/services/order_service.py` symmetrically (`escrow_service.py` remains untouched):

1. **Order Cancellation & Dual Refund (`POST /api/orders/<id>/cancel`, `Escrow_Funded` only)**:
   - Immediately after `refund_escrow(conn, order_id, trigger)` refunds the crop escrow, `order_service.cancel_order` invokes `payments_service.refund_delivery_fee(conn, order_id, trigger)` inside the **same transaction** using the exact same `trigger` (`"buyer_cancellation"` or `"farmer_cancellation"`).
   - If a `'HELD'` row exists in `delivery_fee_holdings`, `refund_delivery_fee` atomically transitions `fee_status` to `'REFUNDED'`, credits `held_amount_pkr` back to `buyer_wallets`, leaves `released_at` as `NULL`, and records `release_tx_ref = "TRIGGER:<trigger>;REF:TX-<order_id>-FEE-REFUND"`.
   - The `200 OK` response adds `delivery_fee_pkr` and `fee_status: "REFUNDED"`. On a legacy fee-less order (`FR-PAY-008`), `refund_delivery_fee` is a no-op and both fee response keys return `null`.

2. **Order Dispute Flagging & Dual Freeze (`POST /api/orders/<id>/dispute`, `Escrow_Funded` or `Delivered`)**:
   - Inside the same `BEGIN IMMEDIATE` transaction that sets `orders.order_status = 'Disputed'` and freezes `escrow_holdings.escrow_status = 'DISPUTED'`, `order_service.dispute_order` invokes `payments_service.freeze_delivery_fee(conn, order_id)`.
   - If a row exists in `delivery_fee_holdings`, `freeze_delivery_fee` updates `fee_status = 'DISPUTED'` in place, keeping `released_at` and `release_tx_ref` `NULL` and moving zero wallet funds.
   - The `200 OK` response adds `fee_status: "DISPUTED"` (or `fee_status: null` on a legacy fee-less order).

---

## 6. Global Participant Legend (Increment 4 Extensions)

| Participant ID | Display Label | Architectural Role & Implementation File |
|---|---|---|
| `Buyer` | B2B Buyer (Browser) | Authenticated wholesale buyer (`role = 'buyer'`) posting/raising fees and confirming deliveries. |
| `FE` | Frontend Presentation | `frontend/buyer_dashboard.html`, `frontend/js/buyer.js`, `frontend/js/buyer_orders.js`. |
| `BE` | Orders HTTP Controller | `backend/orders.py` (quote, checkout with optional fee, raise/first-post, confirm-delivery, cancel, dispute). |
| `ORD` | Order Service | `backend/services/order_service.py` (surgical hooks in `create_order`, `confirm_delivery`, `cancel_order`, `dispute_order`). |
| `ESC` | Escrow Service `[UNTOUCHED]` | `backend/services/escrow_service.py` (empty diff; handles crop escrow only). |
| `PAY` | Payments Service `[NEW]` | `backend/services/payments_service.py` (rate-card constants, haversine floor, quote, raise orchestrator, fee escrow primitives, transporter wallets). |
| `DB` | SQLite Relational Database | `backend/database/agrigrid.db` (schema v7 adding `transporter_wallets` and `delivery_fee_holdings`). |

---

## 7. Traceability Matrix (Diagrams to FRs in `AG-SRS-INC4-001` & Contracts `AG-API-INC4-001`)

| Diagram # / Section | Title | Contracts Delta (`AG-API-INC4-001`) Trace | Traced SRS Requirements (`AG-SRS-INC4-001`) | V-Model Test Cases (`Plan §10.2`) |
|:---:|---|---|---|---|
| **15** | Checkout With a Delivery Fee | `§2.1`, `§2.4`, `§3.1`, `§4.1` | `FR-PAY-001`, `FR-PAY-002`, `FR-PAY-008` | `TC-PAY-01`, `TC-PAY-02`, `TC-PAY-03`, `TC-PAY-04`, `TC-PAY-07` |
| **16** | Split Release on Buyer Confirmation | `§2.2`, `§2.4`, `§4.2` | `FR-PAY-005`, `FR-PAY-007`, `FR-PAY-008` | `TC-PAY-06`, `TC-PAY-07` |
| **17** | Raise / First-Post the Delivery Fee | `§2.4`, `§3.2` | `FR-PAY-003` | `TC-PAY-05` |
| **§5 Note** | Amendment Note — Cancel & Dispute (`FR-PAY-006`) | `§2.2`, `§4.3`, `§4.4` | `FR-PAY-006`, `FR-PAY-008` | `TC-PAY-08`, `TC-PAY-09` |

*(Companion endpoints `GET /api/transporter/wallet` (`§3.3`, `FR-PAY-007`) and fee keys on `GET /api/logistics/jobs`, `GET /api/logistics/assigned`, `GET /api/orders/buyer`, `GET /api/orders/farmer` (`§4.5`, `FR-PAY-004`) are single-hop request/response reads specified directly in `AG-API-INC4-001` and verified by `TC-PAY-10`.)*

---

## 8. Revision History & Verification Sign-Off

### 8.1 Revision History

| Version | Date | Author | Description of Changes |
|---|---|---|---|
| **v1.0** | 2026-12-06 | Iqra Fayaz (Software Architect) | Initial formal release of Increment 4 System Sequence Diagrams (`AG-SSD-INC4-002`) covering Diagram 15 (Checkout With Delivery Fee + Quote & Legacy Alternative), Diagram 16 (Split Release on Buyer Confirmation + Legacy Alternative), Diagram 17 (Raise / First-Post Delivery Fee with Pinned 8-Step Guard Chain), §5 Cancel/Dispute Amendment Note, Participant Legend, and FR/Contracts/Test traceability matrix grounded in `AG-API-INC4-001 v1.0`. All Mermaid text encodes semicolons as `&#59;`. |

### 8.2 Verification & Validation Sign-Off

```
================================================================================
AGRI-GRID SOFTWARE ENGINEERING V&V ACCEPTANCE GATE
Stage: Increment 4 Phase 0 Sequence Diagrams Deliverable
Document ID: AG-SSD-INC4-002 v1.0
================================================================================

[X] Software Architect & Sequence Blueprint Lead:
    Name:      Iqra Fayaz
    Role:      System Architect & API Designer
    Signature: I. Fayaz
    Date:      2026-12-06
    Status:    DIAGRAMS COMPLETE — SUBMITTED FOR REVIEW

[ ] Scrum Master & Core Backend Engineer:
    Name:      Ameer Muawiyah
    Role:      Project Manager, Scrum Master & Core Backend Engineer
    Signature: __________________________________
    Date:      __________________________________
    Status:    PENDING REVIEW & APPROVAL
================================================================================
```

*End of Increment 4 System Sequence Diagrams — Document ID: AG-SSD-INC4-002 v1.0*
