# System Sequence Diagrams
## Increment 3: Physical Bridge (Logistics & Cold-Chain)

| Field | Value |
|---|---|
| **Project Name** | Agri-Grid: Smart Agriculture & Food Security Ecosystem |
| **Document ID** | `AG-SSD-INC3-002` |
| **Version** | 1.0 (Increment 3 Sequence Diagrams — Phase 0 Deliverable) |
| **Prepared By** | Iqra Fayaz (Software Architect & API Designer) |
| **Reviewed By** | Ameer Muawiyah (Scrum Master + Core Backend Engineer) |
| **Date** | 2026-12-05 |
| **Baseline Source** | `AG-PLAN-INC3-001 v1.0` (approved 2026-12-05), `AG-SRS-INC3-001 v1.0`, `AG-API-INC3-003 v1.0`, Phase 0 Telemetry Decision Note (`2026-12-05`) |
| **Prior Reference** | `AG-SSD-INC1-002 v1.1` (`2_Farmer_Sequence_Diagrams.md`), `AG-SSD-INC2-002 v1.1` (`Increment_2_Sequence_Diagrams.md`) |
| **Location** | `./Documentation/Increment_3_Sequence_Diagrams.md` |

---

## Table of Contents

1. [Architectural Modeling Rules & Increment 3 Invariants](#1-architectural-modeling-rules--increment-3-invariants)
2. [Diagram 12 — Delivery Tracking (Claim → Pickup → Deliver → Confirm)](#2-diagram-12--delivery-tracking-claim--pickup--deliver--confirm)
3. [Diagram 13 — Cold-Chain Logging & Breach](#3-diagram-13--cold-chain-logging--breach)
4. [Diagram 14 — Telemetry Label Fix](#4-diagram-14--telemetry-label-fix)
5. [Amendment Note to Increment 2 Diagram 1 — Buyer Onboarding Map Picker](#5-amendment-note-to-increment-2-diagram-1--buyer-onboarding-map-picker)
6. [Global Participant Legend (Increment 3 Extensions)](#6-global-participant-legend-increment-3-extensions)
7. [Traceability Matrix (Diagrams to FRs in Plan §2.3 & SRS `AG-SRS-INC3-001`)](#7-traceability-matrix-diagrams-to-frs-in-plan-23--srs-ag-srs-inc3-001)
8. [Revision History & Verification Sign-Off](#8-revision-history--verification-sign-off)

---

## 1. Architectural Modeling Rules & Increment 3 Invariants

1. **Mermaid Rendering Compliance Rule**: No literal semicolon (`;`) may appear inside Mermaid diagram text because Mermaid treats `;` as a statement terminator. All semicolons rendered inside diagram text are encoded as `&#59;`.
2. **UML 2.5 Strict Control Flow & Top-Level Declarations**: All participants (`actor`, `participant`) are declared at the head of each diagram. Every conditional branch uses `alt ... else ... end` so error branches visually terminate execution.
3. **Custody Transfer Without QR (Plan §1.2, §2.2 & Q6)**: Physical custody transitions (`claim`, `pickup`, `deliver`) are authenticated console actions executed by the assigned transporter (`role = 'transporter'`). No QR code or camera scanning step exists.
4. **Delivery State Machine Alignment (Plan §4.3)**:
   - **Order**: `Escrow_Funded` $\rightarrow$ `In_Transit` (on pickup) $\rightarrow$ `Delivered` (on delivery) $\rightarrow$ `Completed` (on buyer `confirm-delivery`).
   - **Listing (mirror)**: `Sold` $\rightarrow$ `In Transit` (on pickup) $\rightarrow$ `Delivered` (on delivery).
   - **Delivery**: `Assigned` (on claim) $\rightarrow$ `Picked_Up` (on pickup) $\rightarrow$ `Delivered` (on delivery).
5. **Dormant Auto-Release Invariant (Decision D-INC3-01)**: `confirm-delivery` preserves the transporter's `delivered_at` and invokes `release_escrow(order_id, 'buyer_confirmation')` exclusively. `escrow_holdings.auto_release_at = delivered_at + 72 hours` is computed and stored on `deliver`, returned for transparency, and acted upon by nothing.
6. **Telemetry Fix Scope (Phase 0 Telemetry Decision Note)**: Fix `(a)` alone (`FR-TEL-006`) is implemented — `POST /api/yield/predict` returns additive telemetry provenance and metric fields, and the forecast modal renders them without a second fetch. Caching behavior for `GET /api/telemetry/weather` and `/soil` remains unchanged.

---

## 2. Diagram 12 — Delivery Tracking (Claim → Pickup → Deliver → Confirm)

> **Plan & FR Trace:** `FR-LOG-001`, `FR-LOG-002`, `FR-LOG-003`, `FR-LOG-004`, `FR-LOG-005`, `FR-LOG-006`, `FR-LOG-007`, `FR-ORD-010`, `FR-ORD-011`, `FR-ORD-012`, `D-INC3-01`, `NFR-SEC-002`, `NFR-SEC-003`  
> **Key Flows:** Transporter console summary & open jobs (`GET /api/logistics/jobs`), atomic job claim (`POST /api/logistics/orders/<id>/claim` with `deliveries.order_id UNIQUE` race guard), pickup handshake (`POST /api/logistics/orders/<id>/pickup`), proof of delivery (`POST /api/logistics/orders/<id>/deliver`), and buyer settlement (`POST /api/orders/<id>/confirm-delivery`) preserving transporter `delivered_at`.

```mermaid
sequenceDiagram
    actor Transporter as 🚚 Transporter (Browser)
    actor Buyer as 🛒 B2B Buyer (Browser)
    participant FE as Frontend<br/>(transporter.js / buyer_orders.js)
    participant BE as Controllers<br/>(logistics.py / orders.py)
    participant LOG as Logistics Service<br/>(services/logistics_service.py)
    participant ORD as Order & Escrow Services<br/>(order_service.py / escrow_service.py)
    participant DB as SQL Database<br/>(agrigrid.db)

    Note over Transporter,DB: DIAGRAM 12 — Delivery Tracking (Claim, Pickup, Deliver & Buyer Confirm)

    %% PHASE A: Open Jobs & Claim
    rect rgb(245, 248, 255)
        Note over Transporter,DB: PHASE A: Open Jobs & Atomic Claim (FR-LOG-001, FR-LOG-002, FR-LOG-003)
        Transporter->>FE: Logs in and opens Transporter Console
        FE->>BE: GET /api/logistics/jobs?page=1&limit=20<br/>[Header: Authorization: Bearer <transporter_jwt>]
        BE->>LOG: list_open_jobs(page=1, limit=20)
        LOG->>DB: SELECT Escrow_Funded orders with NO deliveries row (newest first)
        DB-->>LOG: Open jobs list [Order #8941]
        LOG-->>BE: {"data": [...], "total": 1, "page": 1, "limit": 20}
        BE-->>FE: HTTP 200 OK (Open Jobs Envelope)
        FE-->>Transporter: Renders open job #8941 (Wheat, destination, max_temp)

        Transporter->>FE: Clicks "Claim Job" on Order #8941
        FE->>BE: POST /api/logistics/orders/8941/claim<br/>[Header: Authorization: Bearer <transporter_jwt>]
        BE->>LOG: claim_job(order_id=8941, caller_user_id=jwt.user_id)
        LOG->>DB: BEGIN IMMEDIATE
        LOG->>DB: SELECT o.id, o.order_number, o.order_status, d.id AS delivery_id<br/>FROM orders o LEFT JOIN deliveries d ON o.id = d.order_id WHERE o.id = 8941

        alt Order already has a deliveries row (concurrent or duplicate claim)
            DB-->>LOG: Row with existing delivery_id
            LOG->>DB: ROLLBACK
            LOG-->>BE: Error: ALREADY_ASSIGNED
            BE-->>FE: HTTP 409 Conflict<br/>{"success": false, "error": "Order is already assigned."}
            FE-->>Transporter: ⚠️ Job already claimed alert
        else Order missing OR unclaimed non-Escrow_Funded
            DB-->>LOG: Empty row OR order_status != 'Escrow_Funded'
            LOG->>DB: ROLLBACK
            LOG-->>BE: Error: ORDER_NOT_FOUND
            BE-->>FE: HTTP 404 Not Found<br/>{"success": false, "error": "Order not found."}
            FE-->>Transporter: ❌ Unified 404 alert
        else Unassigned Escrow_Funded order
            DB-->>LOG: Row (order_status='Escrow_Funded', delivery_id=NULL)
            LOG->>DB: INSERT OR IGNORE INTO transporters (user_id) VALUES (jwt.user_id)
            LOG->>DB: INSERT INTO deliveries (order_id, transporter_id, status)<br/>VALUES (8941, tid, 'Assigned')
            Note over DB: deliveries.order_id UNIQUE enforces single-delivery invariant
            LOG->>DB: COMMIT
            LOG-->>BE: Claim confirmation (order stays Escrow_Funded)
            BE-->>FE: HTTP 201 Created<br/>{"success": true, "data": {"delivery_id": 12, "order_id": 8941, "order_number": "ORD-2026-8941", "status": "Assigned", "assigned_at": "..."}}
            FE-->>Transporter: ✅ Job moved to My Deliveries (Assigned)
        end
    end

    %% PHASE B: Pickup Handshake
    rect rgb(255, 250, 240)
        Note over Transporter,DB: PHASE B: Pickup Handshake (FR-LOG-004, FR-LOG-007)
        Transporter->>FE: Clicks "Confirm Pickup" on Order #8941
        FE->>BE: POST /api/logistics/orders/8941/pickup<br/>[Header: Authorization: Bearer <transporter_jwt>]
        BE->>LOG: confirm_pickup(order_id=8941, caller_user_id=jwt.user_id)
        LOG->>DB: BEGIN IMMEDIATE
        LOG->>DB: SELECT o.order_status, o.listing_id, d.status AS d_status, t.user_id<br/>FROM orders o LEFT JOIN deliveries d ON o.id = d.order_id<br/>LEFT JOIN transporters t ON d.transporter_id = t.id WHERE o.id = 8941

        alt Order missing OR claimed by a different transporter
            DB-->>LOG: Empty OR t.user_id != jwt.user_id
            LOG->>DB: ROLLBACK
            LOG-->>BE: Error: ORDER_NOT_FOUND
            BE-->>FE: HTTP 404 Not Found<br/>{"success": false, "error": "Order not found."}
            FE-->>Transporter: ❌ Unified 404 alert
        else Unclaimed order OR invalid status (not Escrow_Funded / Assigned)
            DB-->>LOG: d.id IS NULL OR o.order_status != 'Escrow_Funded'
            LOG->>DB: ROLLBACK
            LOG-->>BE: Error: INVALID_PICKUP_STATUS
            BE-->>FE: HTTP 409 Conflict<br/>{"success": false, "error": "Order cannot be picked up in current status."}
            FE-->>Transporter: ⚠️ Pickup rejected — state unchanged
        else Assigned transporter AND Escrow_Funded / Assigned
            LOG->>DB: UPDATE orders SET order_status = 'In_Transit', updated_at = CURRENT_TIMESTAMP WHERE id = 8941
            LOG->>DB: UPDATE listings SET status = 'In Transit', updated_at = CURRENT_TIMESTAMP WHERE id = o.listing_id
            LOG->>DB: UPDATE deliveries SET status = 'Picked_Up', picked_up_at = CURRENT_TIMESTAMP WHERE order_id = 8941
            LOG->>DB: COMMIT
            LOG-->>BE: Pickup confirmation dict
            BE-->>FE: HTTP 200 OK<br/>{"success": true, "data": {"order_id": 8941, "order_status": "In_Transit", "picked_up_at": "..."}}
            FE-->>Transporter: 🚛 Status badge updated to In_Transit
        end
    end

    %% PHASE C: Proof of Delivery
    rect rgb(245, 255, 245)
        Note over Transporter,DB: PHASE C: Proof of Delivery (FR-LOG-005, FR-LOG-007, D-INC3-01)
        Transporter->>FE: Clicks "Confirm Delivery" (optional delivery_note)
        FE->>BE: POST /api/logistics/orders/8941/deliver {"delivery_note": "..."}<br/>[Header: Authorization: Bearer <transporter_jwt>]

        alt Invalid delivery_note (non-string or length > 500 characters)
            BE-->>FE: HTTP 400 Bad Request<br/>{"success": false, "error": "Delivery note must be 500 characters or fewer."}
            FE-->>Transporter: ❌ Delivery note length validation error
        else Valid delivery_note or omitted
            BE->>LOG: confirm_deliver(order_id=8941, caller_user_id=jwt.user_id, delivery_note=...)
            LOG->>DB: BEGIN IMMEDIATE

            alt Order missing OR assigned to a different transporter
                LOG->>DB: ROLLBACK
                LOG-->>BE: Error: ORDER_NOT_FOUND
                BE-->>FE: HTTP 404 Not Found<br/>{"success": false, "error": "Order not found."}
                FE-->>Transporter: ❌ Unified 404 alert
            else Unclaimed OR order_status != 'In_Transit'
                LOG->>DB: ROLLBACK
                LOG-->>BE: Error: INVALID_DELIVER_STATUS
                BE-->>FE: HTTP 409 Conflict<br/>{"success": false, "error": "Order cannot be delivered in current status."}
                FE-->>Transporter: ⚠️ Delivery rejected — state unchanged
            else Assigned transporter AND In_Transit / Picked_Up
                LOG->>DB: UPDATE orders SET order_status = 'Delivered', delivered_at = ts, updated_at = ts WHERE id = 8941
                LOG->>DB: UPDATE listings SET status = 'Delivered', updated_at = ts WHERE id = o.listing_id
                LOG->>DB: UPDATE deliveries SET status = 'Delivered', delivered_at = ts, delivery_note = ? WHERE order_id = 8941
                Note over LOG,DB: D-INC3-01: auto_release_at = ts + 72h stored dormant (never executed)
                LOG->>DB: UPDATE escrow_holdings SET delivered_at = ts, auto_release_at = datetime(ts, '+72 hours') WHERE order_id = 8941
                LOG->>DB: COMMIT
                LOG-->>BE: Delivery confirmation dict
                BE-->>FE: HTTP 200 OK<br/>{"success": true, "data": {"order_id": 8941, "order_status": "Delivered", "delivered_at": ts, "auto_release_at": "..."}}
                FE-->>Transporter: ✅ Proof of delivery recorded
            end
        end
    end

    %% PHASE D: Buyer Settlement Confirmation
    rect rgb(252, 245, 255)
        Note over Buyer,DB: PHASE D: Buyer Settlement Confirmation (FR-ORD-010, FR-LOG-006)
        Buyer->>FE: Views Delivered order & temperature summary, clicks "Confirm Delivery"
        FE->>BE: POST /api/orders/8941/confirm-delivery<br/>[Header: Authorization: Bearer <buyer_jwt>]
        BE->>ORD: confirm_delivery(order_id=8941, caller_buyer_id=jwt.buyer_id)
        ORD->>DB: BEGIN IMMEDIATE

        alt Order missing OR owned by another buyer
            ORD->>DB: ROLLBACK
            BE-->>FE: HTTP 404 Not Found<br/>{"success": false, "error": "Order not found."}
            FE-->>Buyer: ❌ Unified 404 alert
        else Order status != 'Delivered' (e.g. Escrow_Funded or In_Transit)
            ORD->>DB: ROLLBACK
            BE-->>FE: HTTP 400 Bad Request<br/>{"success": false, "error": "Order cannot be confirmed in current status."}
            FE-->>Buyer: ⚠️ Must wait until transporter delivers
        else Order status == 'Delivered' and caller is buyer owner
            Note over ORD,DB: Preserves transporter delivered_at — only updates order_status and updated_at
            ORD->>DB: UPDATE orders SET order_status = 'Completed', updated_at = CURRENT_TIMESTAMP WHERE id = 8941
            Note over ORD,DB: Exclusive settlement trigger: release_escrow(conn, 8941, 'buyer_confirmation')
            ORD->>DB: UPDATE farmer_wallets SET balance_pkr = balance_pkr + held_amount_pkr WHERE farmer_id = o.farmer_id
            ORD->>DB: UPDATE escrow_holdings SET escrow_status = 'RELEASED', released_at = CURRENT_TIMESTAMP,<br/>release_tx_ref = 'TRIGGER:buyer_confirmation&#59;REF:TX-8941-SETTLE' WHERE order_id = 8941
            ORD->>DB: COMMIT
            ORD-->>BE: Settlement confirmation (delivered_at preserved)
            BE-->>FE: HTTP 200 OK<br/>{"success": true, "message": "Delivery confirmed and escrow funds released to farmer.", "data": {...}}
            FE-->>Buyer: ✅ Order Completed and farmer paid
        end
    end

    %% PHASE E: Order Dispute from Delivered & Cancel Rule
    rect rgb(255, 244, 244)
        Note over Buyer,DB: PHASE E: Order Dispute from Delivered & Cancellation Boundary (FR-ORD-011, FR-ORD-012)
        Note over Buyer,DB: FR-ORD-011 Cancel Rule: POST /api/orders/8941/cancel remains Escrow_Funded-only.<br/>Cancelling from In_Transit or Delivered is NOT permitted (rejected with HTTP 400).
        Buyer->>FE: Flags dispute on Delivered Order #8941 (e.g. cold-chain breach)
        FE->>BE: POST /api/orders/8941/dispute<br/>[Header: Authorization: Bearer <buyer_jwt>]
        BE->>ORD: dispute_order(order_id=8941, caller_role='buyer', caller_tenant_id=jwt.buyer_id)
        ORD->>DB: BEGIN IMMEDIATE

        alt Order missing OR caller is not party to order
            ORD->>DB: ROLLBACK
            BE-->>FE: HTTP 404 Not Found<br/>{"success": false, "error": "Order not found."}
            FE-->>Buyer: ❌ Unified 404 alert
        else order_status not in ('Escrow_Funded', 'Delivered') (e.g. In_Transit, Completed, Cancelled, Disputed)
            ORD->>DB: ROLLBACK
            BE-->>FE: HTTP 400 Bad Request<br/>{"success": false, "error": "Only Escrow_Funded or Delivered orders can be disputed."}
            FE-->>Buyer: ⚠️ Order cannot be disputed in current status
        else order_status in ('Escrow_Funded', 'Delivered') and caller is verified party
            ORD->>DB: UPDATE orders SET order_status = 'Disputed', updated_at = CURRENT_TIMESTAMP WHERE id = 8941
            ORD->>DB: UPDATE escrow_holdings SET escrow_status = 'DISPUTED' WHERE order_id = 8941
            ORD->>DB: COMMIT
            ORD-->>BE: Dispute confirmation dict
            BE-->>FE: HTTP 200 OK<br/>{"success": true, "message": "Dispute registered. Escrow funds have been frozen.",<br/>"data": {"order_id": 8941, "order_status": "Disputed", "escrow_status": "DISPUTED"}}
            FE-->>Buyer: 🚨 Order marked Disputed and escrow frozen
        end
    end
```

---

## 3. Diagram 13 — Cold-Chain Logging & Breach

> **Plan & FR Trace:** `FR-CCL-001`, `FR-CCL-002`, `FR-CCL-003`, `FR-LOG-006`, `NFR-SEC-002`, `Q2`, `Q4`  
> **Key Flows:** Append-only temperature logging (`POST /api/logistics/orders/<id>/temperature`) validated to `-25.0..30.0` °C and `pickup | mid_route | delivery` checkpoints; pure read-time breach calculation (`temperature_c > max_temperature_celsius`); summary and breach warning retrieval (`GET /api/logistics/orders/<id>/temperature`) surfaced to the buyer before settlement (flag-only, non-blocking per Q2).

```mermaid
sequenceDiagram
    actor Transporter as 🚚 Transporter (Browser)
    actor Buyer as 🛒 B2B Buyer (Browser)
    participant FE as Frontend<br/>(transporter.js / buyer_orders.js)
    participant BE as Logistics Controller<br/>(backend/logistics.py)
    participant CC as Cold-Chain Service<br/>(services/coldchain_service.py)
    participant DB as SQL Database<br/>(agrigrid.db)

    Note over Transporter,DB: DIAGRAM 13 — Cold-Chain Temperature Logging & Breach Visibility

    %% PART A: Transporter Logs Reading
    rect rgb(245, 248, 255)
        Note over Transporter,DB: PART A: Append-Only Temperature Logging (FR-CCL-001, FR-CCL-002)
        Transporter->>FE: Enters temperature_c = 9.5 and checkpoint = 'mid_route'<br/>Clicks "Log Temperature" on Order #8941 (max_temperature_celsius = 6.0)
        FE->>BE: POST /api/logistics/orders/8941/temperature<br/>{"temperature_c": 9.5, "checkpoint": "mid_route"} [Bearer <transporter_jwt>]

        alt Caller role is not 'transporter' (e.g. Buyer or Farmer)
            BE-->>FE: HTTP 403 Forbidden {"success": false, "error": "Access denied."}
            FE-->>Transporter: ⛔ Action prohibited
        else Authenticated Transporter
            BE->>CC: log_temperature(order_id=8941, caller_user_id=jwt.user_id, temperature_c=9.5, checkpoint='mid_route')
            CC->>DB: SELECT o.order_status, o.max_temperature_celsius, d.id AS delivery_id, t.user_id<br/>FROM orders o LEFT JOIN deliveries d ON o.id = d.order_id<br/>LEFT JOIN transporters t ON d.transporter_id = t.id WHERE o.id = 8941

            alt Order missing OR no delivery row OR caller is not assigned transporter
                DB-->>CC: Empty OR d.id IS NULL OR t.user_id != jwt.user_id
                CC-->>BE: Error: ORDER_NOT_FOUND
                BE-->>FE: HTTP 404 Not Found<br/>{"success": false, "error": "Order not found."}
                FE-->>Transporter: ❌ Unified 404 alert
            else Assigned transporter verified
                DB-->>CC: Row (order_status='In_Transit', max_temperature_celsius=6.0, delivery_id=12, t.user_id=jwt.user_id)

                alt temperature_c missing, non-numeric, or outside -25..30 C
                    CC-->>BE: Error: INVALID_TEMPERATURE
                    BE-->>FE: HTTP 400 Bad Request<br/>{"success": false, "error": "Temperature must be between -25 and 30 degrees Celsius."}
                    FE-->>Transporter: ❌ Temperature range error displayed
                else checkpoint not in ('pickup', 'mid_route', 'delivery')
                    CC-->>BE: Error: INVALID_CHECKPOINT
                    BE-->>FE: HTTP 400 Bad Request<br/>{"success": false, "error": "Checkpoint must be pickup, mid_route, or delivery."}
                    FE-->>Transporter: ❌ Invalid checkpoint error displayed
                else checkpoint == 'delivery' AND order_status != 'Delivered'
                    CC-->>BE: Error: PREMATURE_DELIVERY_CHECKPOINT
                    BE-->>FE: HTTP 400 Bad Request<br/>{"success": false, "error": "A delivery temperature reading is only accepted once the order is Delivered."}
                    FE-->>Transporter: ⚠️ Delivery checkpoint rejected until order is Delivered
                else Valid reading and checkpoint timing
                    CC->>DB: INSERT INTO temperature_readings (delivery_id, temperature_c, checkpoint, recorded_by)<br/>VALUES (12, 9.5, 'mid_route', jwt.user_id)
                    DB-->>CC: reading_id = 102, recorded_at = '2026-12-05T12:15:00Z'
                    Note over CC: Derived check (never stored): breach = (9.5 > 6.0) -> true
                    CC-->>BE: {"reading_id": 102, "temperature_c": 9.5, "checkpoint": "mid_route", "recorded_at": "...", "breach": true}
                    BE-->>FE: HTTP 201 Created<br/>{"success": true, "data": {"reading_id": 102, "temperature_c": 9.5, "checkpoint": "mid_route", "recorded_at": "...", "breach": true}}
                    FE-->>Transporter: ⚠️ Reading logged with Breach Flag badge
                end
            end
        end
    end

    %% PART B: Party Views Temperature Summary & Breach Warning
    rect rgb(255, 245, 245)
        Note over Buyer,DB: PART B: Temperature Summary & Pre-Settlement Breach Warning (FR-CCL-002, FR-CCL-003)
        Buyer->>FE: Opens Order #8941 detail / confirmation modal before settlement
        FE->>BE: GET /api/logistics/orders/8941/temperature<br/>[Header: Authorization: Bearer <buyer_jwt>]
        BE->>CC: get_temperature_summary(order_id=8941, caller_role='buyer', caller_user_id=jwt.user_id)
        CC->>DB: Verify order + delivery exist AND caller is party buyer, party farmer, or assigned transporter

        alt Caller not party/assigned OR order/delivery missing
            DB-->>CC: Unauthorized tenant or missing delivery
            CC-->>BE: Error: ORDER_NOT_FOUND
            BE-->>FE: HTTP 404 Not Found<br/>{"success": false, "error": "Order not found."}
            FE-->>Buyer: ❌ Unified 404 alert
        else Authorized party or assigned transporter
            CC->>DB: SELECT id AS reading_id, temperature_c, checkpoint, recorded_at<br/>FROM temperature_readings WHERE delivery_id = 12 ORDER BY recorded_at ASC
            DB-->>CC: Readings [(4.5, pickup), (9.5, mid_route), (5.4, delivery)]
            Note over CC: Compute aggregate summary on read:<br/>reading_count=3, min_c=4.5, max_c=9.5, last_c=5.4, breach=(9.5 > 6.0)=true
            CC-->>BE: Summary + readings list
            BE-->>FE: HTTP 200 OK<br/>{"success": true, "data": {"order_id": 8941, "max_temperature_celsius": 6.0,<br/>"reading_count": 3, "min_c": 4.5, "max_c": 9.5, "last_c": 5.4, "last_recorded_at": "2026-12-05T14:32:00Z", "breach": true, "readings": [...]}}
            Note over FE,Buyer: Q2 Flag-Only Policy: Breach badge warns buyer prior to settlement<br/>Buyer retains choice to Confirm Delivery or Flag Dispute (Delivered state)
            FE-->>Buyer: 🚨 Renders Temperature Summary (min 4.5 C, max 9.5 C, BREACH)
        end
    end
```

---

## 4. Diagram 14 — Telemetry Label Fix

> **Plan & FR Trace:** `FR-TEL-006`, `FEAT-INC3-08`, Phase 0 Telemetry Decision Note (`fix (a)` alone)  
> **Key Flows:** `POST /api/yield/predict` returns additive telemetry provenance (`weather_source`, `soil_source`) and the 4 displayed environmental values (`temperature_c`, `relative_humidity_pct`, `topsoil_moisture_vol_pct`, `soil_ph`) without modifying the yield formula or confidence score; `openForecastModal()` renders the Telemetry Context panel directly from that response without firing a second `GET /api/telemetry/*` request.

```mermaid
sequenceDiagram
    actor Farmer as 👨‍🌾 Farmer (Browser)
    participant FE as Frontend<br/>(dashboard.js / forecast modal)
    participant BE as Yield Controller<br/>(backend/yield.py)
    participant YLD as Yield Service<br/>(services/yield_service.py)
    participant TEL as Telemetry Service<br/>(services/telemetry_service.py)
    participant DB as SQL Database<br/>(agrigrid.db)

    Note over Farmer,DB: DIAGRAM 14 — Telemetry Source-Label Fix (Fix a Only — Single Fetch Path)

    Farmer->>FE: Clicks "⚡ Forecast Yield" on Wheat listing #101
    FE->>BE: POST /api/yield/predict<br/>{"listing_id": 101} [Header: Authorization: Bearer <farmer_jwt>]

    alt Caller is not a Farmer
        BE-->>FE: HTTP 403 Forbidden {"success": false, "error": "Access denied."}
        FE-->>Farmer: ⛔ Action prohibited
    else Authenticated Farmer
        BE->>YLD: generate_yield_forecast(listing_id=101, caller_farmer_id=jwt.farmer_id)
        YLD->>DB: SELECT listing #101 WHERE id = 101 AND is_deleted = 0

        alt Listing missing OR non-owner farmer
            DB-->>YLD: Empty OR farmer_id != jwt.farmer_id
            YLD-->>BE: Error: LISTING_NOT_FOUND
            BE-->>FE: HTTP 404 Not Found<br/>{"success": false, "error": "Listing not found."}
            FE-->>Farmer: ❌ Unified 404 alert
        else Owned listing found
            DB-->>YLD: Listing (lat=30.3753, lon=69.3451, crop_name='Wheat', acreage=12.5)
            YLD->>TEL: fetch_weather(30.3753, 69.3451)
            TEL-->>YLD: Weather payload + weather_source ('live_api' / 'cache' / 'offline_fixture')
            YLD->>TEL: fetch_soil(30.3753, 69.3451)
            TEL-->>YLD: Soil payload + soil_source ('live_api' / 'cache' / 'offline_fixture')

            Note over YLD: Yield formula & confidence score unchanged (e.g. 18,367.65 kg, 100% when both sources are live_api)<br/>Retains weather_source, soil_source, and the 4 Telemetry Context values
            YLD->>DB: INSERT INTO yield_forecasts (...)
            DB-->>YLD: forecast_id = 55

            YLD-->>BE: Forecast dict + additive context fields
            BE-->>FE: HTTP 200 OK<br/>{"success": true, "data": {"forecast_id": 55, "predicted_yield_kg": 18367.65, "confidence_score_pct": 100,<br/>"weather_source": "live_api", "soil_source": "live_api", "temperature_c": 28.5,<br/>"relative_humidity_pct": 55.0, "topsoil_moisture_vol_pct": 24.5, "soil_ph": 7.4}}

            Note over FE: FR-TEL-006: openForecastModal() renders Telemetry Context from POST /api/yield/predict response.<br/>Zero second GET /api/telemetry/weather or GET /api/telemetry/soil calls issued.
            FE-->>Farmer: 📊 Forecast Modal & Telemetry Context show exact matching source ('live_api') and values
        end
    end
```

---

## 5. Amendment Note to Increment 2 Diagram 1 — Buyer Onboarding Map Picker

> **Target Baseline Diagram:** `Documentation/Increment_2_Sequence_Diagrams.md` — **Diagram 1: Buyer Onboarding & Atomic Wallet Initialization**  
> **Plan & FR Trace:** `FR-BYR-007`, `FEAT-INC3-09`, `Plan §4.5, §6.4, §7.4`

### Architectural Amendment Description
In Increment 2 Diagram 1 (`AG-SSD-INC2-002`), the buyer typed GPS coordinates directly before `POST /api/auth/register`. In Increment 3 (`FR-BYR-007`), **only the frontend input step prior to `POST /api/auth/register` is extended**:
1. When the buyer selects **Register** (`role = 'buyer'`) on `frontend/index.html`, `frontend/js/auth.js` initializes an interactive **Leaflet 1.9.4** pin-drop map above the warehouse GPS inputs (Esri satellite default + OSM street layer, default center Peshawar `34.0151, 71.5249`, matching the crop modal picker pattern).
2. Clicking or dragging the pin writes rounded coordinates into the existing `warehouse_gps_latitude` and `warehouse_gps_longitude` number inputs.
3. Manual numeric typing remains fully functional and overrides the pin position; coordinate bounds (`-90.0` to `90.0` latitude, `-180.0` to `180.0` longitude) remain validated identically.
4. Once submitted, `POST /api/auth/register`, the **D-INC2-11** all-or-nothing company fields check, duplicate username guard (`409`), and atomic `BEGIN IMMEDIATE` creation of `users` + `buyers` + `buyer_wallets` (`500,000.00 PKR`) proceed **100% unchanged** from Increment 2 Diagram 1.

```mermaid
sequenceDiagram
    actor Buyer as 🛒 B2B Buyer (Browser)
    participant MAP as Leaflet 1.9.4 Map<br/>(index.html CDN)
    participant FE as Frontend Form<br/>(auth.js)
    participant BE as Auth Controller<br/>(backend/auth.py)
    participant DB as SQL Database<br/>(agrigrid.db)

    Note over Buyer,DB: DIAGRAM 1 AMENDMENT — Buyer Onboarding Gains Map Picker Step (FR-BYR-007)

    Buyer->>FE: Selects Registration Tab (role = 'buyer')
    FE->>MAP: Initialize Leaflet map picker (default 34.0151, 71.5249)
    MAP-->>Buyer: Renders interactive pin-drop map above GPS inputs

    alt Buyer picks warehouse location on map
        Buyer->>MAP: Clicks / drops pin on warehouse location (e.g. 31.5204, 74.3587)
        MAP->>FE: Populate warehouse_gps_latitude = 31.5204, warehouse_gps_longitude = 74.3587
    else Buyer types GPS coordinates manually (or leaves optional GPS blank)
        Buyer->>FE: Enters coordinates directly into numeric inputs (-90..90, -180..180)
    end

    Buyer->>FE: Submits registration form (username, password, role='buyer', company fields, GPS)
    FE->>BE: POST /api/auth/register {..., warehouse_gps_latitude, warehouse_gps_longitude}
    Note over BE,DB: Remainder of Diagram 1 (D-INC2-11 validation, 409 check, atomic users+buyers+buyer_wallets commit) is UNCHANGED
    BE->>DB: BEGIN IMMEDIATE -> INSERT users -> INSERT buyers -> INSERT buyer_wallets (500000.00) -> COMMIT
    BE-->>FE: HTTP 201 Created {"success": true, "message": "Buyer registration successful. Please log in."}
    FE-->>Buyer: ✅ Registration successful with picked/typed warehouse coordinates saved
```

---

## 6. Global Participant Legend (Increment 3 Extensions)

| Participant ID | Display Label | Architectural Role & Implementation File |
|---|---|---|
| `Transporter` | 🚚 Transporter | Authenticated logistics user running in browser (`role = 'transporter'`). |
| `Buyer` | 🛒 B2B Buyer | Authenticated wholesale buyer (`role = 'buyer'`). |
| `Farmer` | 👨‍🌾 Farmer | Authenticated agricultural producer (`role = 'farmer'`). |
| `MAP` | Leaflet 1.9.4 Map | Pin-drop coordinate selector embedded in `frontend/index.html` (`FR-BYR-007`). |
| `FE` | Frontend Presentation | `transporter.js`, `buyer_orders.js`, `farmer_orders.js`, `dashboard.js`, `auth.js`. |
| `BE` | Flask HTTP Controllers | `backend/logistics.py` (new), `backend/orders.py`, `backend/yield.py`, `backend/auth.py`. |
| `LOG` | Logistics Service | Pure domain/SQL module handling claim, pickup, delivery, jobs (`backend/services/logistics_service.py`). |
| `CC` | Cold-Chain Service | Pure domain/SQL module handling readings, bounds, breach derivation (`backend/services/coldchain_service.py`). |
| `ORD` | Order & Escrow Services | Updated `confirm_delivery` / `dispute_order` (`backend/services/order_service.py`, `escrow_service.py` untouched). |
| `YLD` | Yield Prediction Service | `backend/services/yield_service.py` returning additive telemetry provenance & metrics. |
| `TEL` | Telemetry Client Service | `backend/services/telemetry_service.py` (6-hour caching untouched). |
| `DB` | SQLite Relational Database | `backend/database/agrigrid.db` (schema v5 with `transporters`, `deliveries`, `temperature_readings`). |

---

## 7. Traceability Matrix (Diagrams to FRs in Plan §2.3 & SRS `AG-SRS-INC3-001`)

| Diagram # | Diagram Title | Scope Summary | Traced Requirement IDs (Plan §2.3 & SRS `AG-SRS-INC3-001`) |
|:---:|---|---|---|
| **12** | Delivery Tracking (Claim → Pickup → Deliver → Confirm → Dispute) | Transporter open jobs, atomic claim with `UNIQUE` lock, pickup (`In_Transit` / `In Transit`), proof of delivery (`Delivered`, `auto_release_at` dormant), buyer settlement preserving `delivered_at`, `Delivered → Disputed` flow (Phase E), and `Escrow_Funded`-only cancel boundary note (Phase E) | `FR-LOG-001`, `FR-LOG-002`, `FR-LOG-003`, `FR-LOG-004`, `FR-LOG-005`, `FR-LOG-006`, `FR-LOG-007`, `FR-ORD-010`, `FR-ORD-011` *(Phase E note)*, `FR-ORD-012` *(Phase E)* |
| **13** | Cold-Chain Logging & Breach | Append-only temperature readings (`-25..30` °C, `pickup`/`mid_route`/`delivery`), assigned-transporter 404 guard before 400 validation checks, delivery-checkpoint timing guard, derived breach detection, pre-settlement buyer visibility & summary | `FR-CCL-001`, `FR-CCL-002`, `FR-CCL-003`, `FR-LOG-006` |
| **14** | Telemetry Label Fix | `POST /api/yield/predict` returns additive `weather_source`, `soil_source`, and 4 displayed telemetry metrics; forecast modal renders directly with zero second telemetry fetch | `FR-TEL-006` |
| **1 (Amendment)** | Buyer Onboarding Map Picker | Leaflet 1.9.4 pin-drop map on registration prefills `warehouse_gps_latitude`/`warehouse_gps_longitude` with manual entry fallback preserved | `FR-BYR-007` |

*(All 15 committed functional requirements in Plan §2.3 and `AG-SRS-INC3-001 v1.0` — `FR-LOG-001`–`007`, `FR-ORD-010`–`012`, `FR-CCL-001`–`003`, `FR-TEL-006`, and `FR-BYR-007` — are mapped above.)*

---

## 8. Revision History & Verification Sign-Off

### 8.1 Revision History

| Version | Date | Author | Description of Changes |
|---|---|---|---|
| **v1.0** | 2026-12-05 | Iqra Fayaz (Software Architect) | Initial formal release of Increment 3 System Sequence Diagrams (`AG-SSD-INC3-002`) covering Diagram 12 (Delivery Tracking), Diagram 13 (Cold-Chain Logging & Breach), Diagram 14 (Telemetry Label Fix), Amendment Note to Increment 2 Diagram 1 (Buyer Map Picker), and FR traceability matrix grounded in `AG-PLAN-INC3-001 v1.0`. All Mermaid text uses `&#59;` for semicolons. |
| **v1.0 Fix-Up** | 2026-12-05 | Iqra Fayaz (Software Architect) | Applied Phase 0 fix-up rulings: set Diagram 12 `confirm-delivery` status rejection to `400`; added Diagram 12 Phase C `delivery_note` (>500 chars) `400` branch and Phase E `Delivered → Disputed` flow + `FR-ORD-011` cancel rule note; added `order_number` and `assigned_at` to claim `201` response; reordered Diagram 13 Part A guards (existence/assignment `404` before validation `400`s) and added `delivery`-checkpoint timing `400` branch; added `last_recorded_at` to Diagram 13 summary `200`; corrected Diagram 14 `both-live` `confidence_score_pct` from `88` to `100`; aligned traceability matrix for `FR-ORD-011`/`012`. |

### 8.2 Verification & Validation Sign-Off

```
================================================================================
AGRI-GRID SOFTWARE ENGINEERING V&V ACCEPTANCE GATE
Stage: Increment 3 Phase 0 Sequence Diagrams Deliverable
Document ID: AG-SSD-INC3-002 v1.0
================================================================================

[X] Software Architect & Sequence Blueprint Lead:
    Name:      Iqra Fayaz
    Role:      System Architect & API Designer
    Signature: I. Fayaz
    Date:      2026-12-05
    Status:    DIAGRAMS COMPLETE — SUBMITTED FOR REVIEW

[ ] Scrum Master & Core Backend Engineer:
    Name:      Ameer Muawiyah
    Role:      Project Manager, Scrum Master & Core Backend Engineer
    Signature: __________________________________
    Date:      __________________________________
    Status:    PENDING REVIEW & APPROVAL
================================================================================
```

*End of Increment 3 System Sequence Diagrams — Document ID: AG-SSD-INC3-002 v1.0*
