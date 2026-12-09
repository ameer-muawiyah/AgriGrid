# System Architecture & Sequence Diagrams
## Increment 5: Platform Admin & Delivered-Quantity Settlement

| Field | Value |
|---|---|
| **Project Name** | Agri-Grid: Smart Agriculture & Food Security Ecosystem |
| **Document ID** | `AG-SSD-INC5-002` |
| **Version** | 1.0 (Increment 5 Architecture & Sequence Diagrams — Phase 0 Deliverable) |
| **Prepared By** | Iqra Fayaz (Software Architect & API Designer) |
| **Reviewed By** | Ameer Muawiyah (Scrum Master + Core Backend Engineer) |
| **Date** | 2026-12-07 |
| **Baseline Source** | `AG-PLAN-INC5-001 v1.0` (approved 2026-12-07), `AG-SRS-INC5-001 v1.0`, `AG-API-INC5-001 v1.0`, `4_Increment_5_Platform_Admin_Decision_Note.md`, `5_Increment_5_Settlement_Decision_Note.md` |
| **Prior Reference** | `AG-SSD-INC1-002 v1.1`, `AG-SSD-INC2-002 v1.1`, `AG-SSD-INC3-002 v1.0`, `AG-SSD-INC4-002 v1.0` (`Documentation/Increment_4_Sequence_Diagrams.md`) |
| **Location** | `./Documentation/Increment_5_Sequence_Diagrams.md` |

---

## Table of Contents

1. [Architectural Modeling Rules & Increment 5 Invariants](#1-architectural-modeling-rules--increment-5-invariants)
2. [Diagram 18 — Platform Admin Console Architecture & Data Flow](#2-diagram-18--platform-admin-console-architecture--data-flow)
3. [Diagram 19 — Dispute Adjudication Sequence (`POST /api/admin/disputes/<order_id>/adjudicate`)](#3-diagram-19--dispute-adjudication-sequence-post-apiadmindisputesorder_idadjudicate)
4. [Diagram 20 — Delivered-Quantity Settlement Sequence (Pickup → Confirm / Tolerance → Adjudication)](#4-diagram-20--delivered-quantity-settlement-sequence-pickup--confirm--tolerance--adjudication)
5. [Global Participant & Component Legend (Increment 5 Extensions)](#5-global-participant--component-legend-increment-5-extensions)
6. [Traceability Matrix (Diagrams to FRs in `AG-SRS-INC5-001` & Contracts `AG-API-INC5-001`)](#6-traceability-matrix-diagrams-to-frs-in-ag-srs-inc5-001--contracts-ag-api-inc5-001)
7. [Revision History & Verification Sign-Off](#7-revision-history--verification-sign-off)

---

## 1. Architectural Modeling Rules & Increment 5 Invariants

1. **Mermaid Zero-Semicolon Rule**: Mermaid diagram blocks in this document contain **zero literal semicolons (`;`)**. Runtime transaction references that carry `;` in SQLite and JSON payloads (such as `TRIGGER:officer_adjudication;REF:TX-<order_id>-SETTLE` per `AG-API-INC5-001 §2.3`) are rendered inside Mermaid blocks using the safe diagram notation `TRIGGER-officer_adjudication / REF TX-<order_id>-SETTLE` (or `TRIGGER-buyer_confirmation / REF TX-<order_id>-SETTLE`).
2. **Operations Admin, Not Superuser (`D1`, `D5`, `D6`)**: The `compliance_officer` account (portrayed as **Platform Admin**) triggers existing `escrow_service` and `payments_service` primitives rather than adjusting wallet balances directly. Every adjudication, suspension, reinstatement, and provisioning action writes an immutable row in `officer_decisions` (append-only, zero update/delete paths), and `/api/admin/audit/*` exposes `GET`-only read views.
3. **One Page Per Job (`D2`)**: Four dedicated frontend pages (`compliance_dashboard.html`, `compliance_disputes.html`, `compliance_users.html`, `compliance_audit.html`) share navigation pills, each backed by one per-page JavaScript file and `@role_required("compliance_officer")` dashboard route.
4. **Delivered-Quantity Dual Attestation & ±3% Tolerance (`D3`, `D4`)**: Loaded quantity at pickup and received quantity at confirmation are optional at the API (`FR-QTY-007` compatibility seam). Within `QUANTITY_TOLERANCE_PCT = 0.03`, `settle_escrow_partial` splits crop escrow (`release + refund == held`, holding → `'SETTLED'`) and releases the delivery fee whole; beyond `0.03`, zero money moves, both holdings freeze as `'DISPUTED'`, and the order enters `'Disputed'` for `officer_adjudication` (`settle_at_quantity`, `release`, or `refund`).

---

## 2. Diagram 18 — Platform Admin Console Architecture & Data Flow

> **Plan, SRS & Contracts Trace:** `Plan §2 (D1, D2, D5)`, `§§3–5`; `FR-ADM-001`–`FR-ADM-010`; `AG-API-INC5-001 §§2.1, 3.1–3.7, 5`  
> **Key Architecture:** Shows all four Platform Admin pages connected by shared navigation pills (`Verification`, `Disputes`, `Users`, `Audit [READ-ONLY]`), routing exclusively through `@token_required` + `compliance_officer` RBAC guards (`compliance.py` untouched; new `admin.py` `/api/admin/*` blueprint) to `verification_service` and `admin_service`, plus strict read-only audit paths and append-only `officer_decisions` writes.

```mermaid
flowchart LR
    subgraph UI["Platform Admin Console - Shared Nav Pills (1 Page + 1 Script Per Job)"]
        P1["Verification Page<br/>compliance_dashboard.html<br/>js/compliance.js"]
        P2["Disputes Page<br/>compliance_disputes.html<br/>js/compliance_disputes.js"]
        P3["Users Page<br/>compliance_users.html<br/>js/compliance_users.js"]
        P4["Audit Page [READ-ONLY]<br/>compliance_audit.html<br/>js/compliance_audit.js"]
    end

    subgraph API["Flask API Blueprints (compliance_officer Only - 403 Access denied.)"]
        E1["GET/POST /api/compliance/verifications*<br/>backend/compliance.py [UNTOUCHED]"]
        E2["GET /api/admin/disputes<br/>POST /api/admin/disputes/order_id/adjudicate<br/>backend/admin.py"]
        E3["GET /api/admin/users<br/>POST /api/admin/users<br/>POST /api/admin/users/user_id/suspend or reinstate<br/>backend/admin.py"]
        E4["GET /api/admin/audit/orders<br/>GET /api/admin/audit/holdings<br/>GET /api/admin/audit/decisions<br/>[GET ONLY - NO MUTATIONS]"]
    end

    subgraph SVC["Domain Service Layer"]
        VS["verification_service.py<br/>(Verification Queue)"]
        AS["admin_service.py [NEW]<br/>(Adjudication, Users, Audit, Decisions)"]
        ES["escrow_service.py<br/>(release_escrow / refund_escrow /<br/>settle_escrow_partial)"]
        PS["payments_service.py<br/>(release_delivery_fee / refund_delivery_fee<br/>with officer_adjudication trigger)"]
    end

    subgraph DB["SQLite Persistence Layer (agrigrid.db - Schema v9)"]
        T_TRN[("transporters<br/>(R/W status)")]
        T_DEC[("officer_decisions<br/>[APPEND-ONLY: INSERT + SELECT ONLY]")]
        T_USR[("users<br/>(is_active, suspended_*)")]
        T_ORD[("orders<br/>(order_status, settled_quantity_kg)")]
        T_ESC[("escrow_holdings<br/>(escrow_status, release_tx_ref)<br/>+ farmer/buyer wallets")]
        T_FEE[("delivery_fee_holdings<br/>(fee_status, release_tx_ref)<br/>+ transporter/buyer wallets")]
    end

    P1 --> E1 --> VS
    VS -->|"R/W verification_status"| T_TRN
    VS -->|"Read username"| T_USR

    P2 --> E2 --> AS
    P3 --> E3 --> AS
    P4 --> E4 --> AS

    AS -->|"INSERT ONLY (every ruling, suspend, reinstate, provision)"| T_DEC
    AS -->|"Suspend / Reinstate / Provision compliance_officer"| T_USR
    AS -->|"Read Disputed & update Completed / Cancelled"| T_ORD
    AS -->|"Trigger crop settlement / refund"| ES
    AS -->|"Trigger fee settlement / refund"| PS

    ES -->|"Atomic wallet & holding updates"| T_ESC
    PS -->|"Atomic wallet & fee holding updates"| T_FEE

    AS -.->|"READ-ONLY SELECT"| T_ORD
    AS -.->|"READ-ONLY SELECT"| T_ESC
    AS -.->|"READ-ONLY SELECT"| T_FEE
    AS -.->|"READ-ONLY SELECT"| T_DEC
```

---

## 3. Diagram 19 — Dispute Adjudication Sequence (`POST /api/admin/disputes/<order_id>/adjudicate`)

> **Plan, SRS & Contracts Trace:** `Plan §2 (D1, D5, D6)`, `§§3–5`; `FR-ADM-001`–`FR-ADM-005`, `FR-ADM-010`; `AG-API-INC5-001 §§2.3, 2.4, 3.1, 3.2`  
> **Key Flows:** Officer opens the Disputes page, lists `Disputed` orders (`GET /api/admin/disputes`), submits a `release` or `refund` ruling with a mandatory `reason`, evaluates the pinned guard order (including the non-disputed order `400` branch and missing-reason `400` branch), invokes existing `escrow_service` and `payments_service` primitives under `officer_adjudication`, updates the order to `Completed` or `Cancelled`, and persists the append-only `officer_decisions` record inside the same `BEGIN IMMEDIATE` transaction.

```mermaid
sequenceDiagram
    actor Officer as Platform Admin (Browser)
    participant FE as Disputes Console<br/>(compliance_disputes.html / js)
    participant BE as Admin Controller<br/>(backend/admin.py)
    participant ADM as Admin Service<br/>(services/admin_service.py)
    participant ESC as Escrow Service<br/>(services/escrow_service.py)
    participant PAY as Payments Service<br/>(services/payments_service.py)
    participant DB as SQL Database<br/>(agrigrid.db)

    Note over Officer,DB: DIAGRAM 19 — Dispute Adjudication Sequence (Part A: release / refund + Append-Only Decision)

    %% PHASE A: List Disputed Orders
    rect rgb(245, 248, 255)
        Note over Officer,DB: PHASE A: Open Disputes Queue (FR-ADM-002)
        Officer->>FE: Opens Disputes Page (compliance_disputes.html)
        FE->>BE: GET /api/admin/disputes<br/>[Header: Authorization Bearer compliance_officer_jwt]
        BE->>ADM: list_disputed_orders(conn)
        ADM->>DB: SELECT Disputed orders joined with buyers, farmers, escrow_holdings, delivery_fee_holdings
        DB-->>ADM: Disputed order rows [Order #8941]
        ADM-->>BE: Disputed orders list
        BE-->>FE: HTTP 200 OK {"success": true, "data": [...]}
        FE-->>Officer: Renders disputed orders table with parties, amounts, escrow & fee statuses
    end

    %% PHASE B: Adjudicate Dispute
    rect rgb(255, 250, 240)
        Note over Officer,DB: PHASE B: Submit Adjudication Ruling (FR-ADM-001, FR-ADM-003, FR-ADM-004, FR-ADM-005)
        Officer->>FE: Selects ruling outcome ("release" or "refund"), enters reason, submits
        FE->>BE: POST /api/admin/disputes/8941/adjudicate {"outcome": ..., "reason": ...}

        alt Guard 1-2: Unauthenticated OR g.role != "compliance_officer"
            BE-->>FE: HTTP 401 ("Authentication required. Please log in.")<br/>or HTTP 403 ("Access denied.")
            FE-->>Officer: Auth / RBAC rejection
        else Authenticated compliance_officer
            BE->>ADM: adjudicate_dispute(conn, order_id=8941, officer_user_id=g.user_id, outcome, reason)
            ADM->>DB: BEGIN IMMEDIATE
            ADM->>DB: SELECT id, order_number, order_status, buyer_id, farmer_id FROM orders WHERE id = 8941

            alt Guard 3: Order missing
                DB-->>ADM: None
                ADM->>DB: ROLLBACK
                ADM-->>BE: OrderNotFound (404)
                BE-->>FE: HTTP 404 Not Found {"success": false, "error": "Order not found."}
            else Guard 4: order_status != "Disputed" (e.g. Escrow_Funded, Delivered, Completed)
                DB-->>ADM: Non-disputed order row
                ADM->>DB: ROLLBACK
                ADM-->>BE: InvalidOrderState (400)
                BE-->>FE: HTTP 400 Bad Request {"success": false, "error": "Only disputed orders can be adjudicated."}
                FE-->>Officer: Guard rejection — zero funds moved
            else Guard 5: outcome not valid
                ADM->>DB: ROLLBACK
                BE-->>FE: HTTP 400 Bad Request {"success": false, "error": "Invalid adjudication outcome."}
            else Guard 6: reason missing or empty/whitespace
                ADM->>DB: ROLLBACK
                BE-->>FE: HTTP 400 Bad Request {"success": false, "error": "A reason is required for every platform decision."}
            else Disputed order + valid outcome + reason present
                alt outcome == "release" (FR-ADM-003)
                    ADM->>ESC: release_escrow(conn, 8941, "officer_adjudication")
                    ESC->>DB: UPSERT farmer_wallets + UPDATE escrow_holdings SET escrow_status='RELEASED',<br/>release_tx_ref='TRIGGER-officer_adjudication / REF TX-8941-SETTLE'
                    ADM->>PAY: release_delivery_fee(conn, 8941, trigger="officer_adjudication")
                    PAY->>DB: Credit transporter_wallets + UPDATE delivery_fee_holdings SET fee_status='RELEASED',<br/>release_tx_ref='TRIGGER-officer_adjudication / REF TX-8941-FEE' (no-op if no fee)
                    ADM->>DB: UPDATE orders SET order_status = 'Completed', updated_at = now_iso WHERE id = 8941
                    ADM->>DB: INSERT INTO officer_decisions (officer_user_id, 'adjudication', 'order', 8941, 'release', reason)
                    ADM->>DB: COMMIT
                    BE-->>FE: HTTP 200 OK {"success": true, "data": {"order_status": "Completed", "escrow_status": "RELEASED", ...}}
                    FE-->>Officer: Dispute closed (Completed) — decision recorded permanently

                else outcome == "refund" (FR-ADM-004)
                    ADM->>ESC: refund_escrow(conn, 8941, "officer_adjudication")
                    ESC->>DB: Credit buyer_wallets + UPDATE escrow_holdings SET escrow_status='REFUNDED',<br/>release_tx_ref='TRIGGER-officer_adjudication / REF TX-8941-REFUND'
                    ADM->>PAY: refund_delivery_fee(conn, 8941, trigger="officer_adjudication")
                    PAY->>DB: Credit buyer_wallets + UPDATE delivery_fee_holdings SET fee_status='REFUNDED',<br/>release_tx_ref='TRIGGER-officer_adjudication / REF TX-8941-FEE-REFUND' (no-op if no fee)
                    ADM->>DB: UPDATE orders SET order_status = 'Cancelled', updated_at = now_iso WHERE id = 8941
                    ADM->>DB: INSERT INTO officer_decisions (officer_user_id, 'adjudication', 'order', 8941, 'refund', reason)
                    ADM->>DB: COMMIT
                    BE-->>FE: HTTP 200 OK {"success": true, "data": {"order_status": "Cancelled", "escrow_status": "REFUNDED", ...}}
                    FE-->>Officer: Dispute closed (Cancelled / Refunded) — decision recorded permanently
                end
            end
        end
    end
```

---

## 4. Diagram 20 — Delivered-Quantity Settlement Sequence (Pickup → Confirm / Tolerance → Adjudication)

> **Plan, SRS & Contracts Trace:** `Plan §2 (D3, D4, D6)`, `§§6–9`; `FR-QTY-001`–`FR-QTY-007`; `AG-API-INC5-001 §§2.1, 2.2, 3.2, 4.1, 4.2`  
> **Key Flows:** Transporter records optional `loaded_quantity_kg` + `loaded_evidence_ref` at pickup (`POST /api/logistics/orders/<id>/pickup`) and completes delivery; Buyer calls `POST /api/orders/<id>/confirm-delivery` covering all three paths: (1) Legacy omitted `received_quantity_kg` → full settlement (`FR-QTY-007`); (2) Within `±3%` tolerance → atomic `settle_escrow_partial` pro-rata split (`escrow_status = 'SETTLED'`, `release + refund == held`) + full fee release → `Completed`; (3) Beyond `3%` tolerance → zero money moved, both holdings frozen as `'DISPUTED'`, order → `Disputed` (HTTP 200 pinned message), followed by Platform Admin `settle_at_quantity` adjudication settling pro-rata under `officer_adjudication`.

```mermaid
sequenceDiagram
    actor Transporter as Transporter (Browser)
    actor Buyer as B2B Buyer (Browser)
    actor Officer as Platform Admin (Browser)
    participant BE as Controllers<br/>(logistics.py / orders.py / admin.py)
    participant SVC as Domain Services<br/>(logistics / order / admin)
    participant ESC as Escrow Service<br/>(services/escrow_service.py)
    participant PAY as Payments Service<br/>(services/payments_service.py)
    participant DB as SQL Database<br/>(agrigrid.db)

    Note over Transporter,DB: DIAGRAM 20 — Delivered-Quantity Settlement Sequence (FR-QTY-001 through FR-QTY-007)

    %% PHASE A: Pickup Attestation & Delivery Arrival
    rect rgb(245, 248, 255)
        Note over Transporter,DB: PHASE A: Transporter Records Loaded Quantity at Pickup (FR-QTY-001, FR-QTY-007)
        Transporter->>BE: POST /api/logistics/orders/8941/pickup<br/>{"loaded_quantity_kg": 3300.0, "loaded_evidence_ref": "WB-2026-441"}
        alt loaded_quantity_kg supplied and invalid (<= 0, bool, non-numeric)
            BE-->>Transporter: HTTP 400 Bad Request {"success": false, "error": "Loaded quantity must be a valid amount."}
        else Valid optional loaded_quantity_kg (or omitted -> NULL)
            BE->>SVC: logistics_service.confirm_pickup(..., loaded_quantity_kg, loaded_evidence_ref)
            SVC->>DB: BEGIN IMMEDIATE -> UPDATE deliveries SET status='Picked_Up',<br/>loaded_quantity_kg=3300.0, loaded_evidence_ref='WB-2026-441' -> UPDATE orders='In_Transit' -> COMMIT
            BE-->>Transporter: HTTP 200 OK (order_status: "In_Transit", loaded_quantity_kg: 3300.0, loaded_evidence_ref)
        end
        Transporter->>BE: POST /api/logistics/orders/8941/deliver -> HTTP 200 (order_status: "Delivered")
    end

    %% PHASE B: Buyer Confirmation & +-3% Tolerance Check
    rect rgb(255, 250, 240)
        Note over Buyer,DB: PHASE B: Buyer Confirmation & +/- 3% Tolerance Gate (FR-QTY-002, FR-QTY-003, FR-QTY-004, FR-QTY-006, FR-QTY-007)
        Buyer->>BE: POST /api/orders/8941/confirm-delivery {"received_quantity_kg": ...}
        BE->>SVC: order_service.confirm_delivery(conn, 8941, buyer_id, received_quantity_kg)
        SVC->>DB: BEGIN IMMEDIATE -> SELECT order, listing qty/price, escrow_holding, deliveries.loaded_quantity_kg

        alt Order missing / non-owner (404) OR order_status != 'Delivered' (400)
            SVC->>DB: ROLLBACK
            BE-->>Buyer: HTTP 404 ("Order not found.") or HTTP 400 ("Order cannot be confirmed in current status.")
        else received_quantity_kg supplied and invalid (<= 0, bool, non-numeric)
            SVC->>DB: ROLLBACK
            BE-->>Buyer: HTTP 400 Bad Request {"success": false, "error": "Received quantity must be a valid amount."}
        else 1. Legacy Compatibility Path (received_quantity_kg omitted or null - FR-QTY-007)
            SVC->>ESC: release_escrow(conn, 8941, "buyer_confirmation") -> full crop to farmer (escrow_status='RELEASED')
            SVC->>PAY: release_delivery_fee(conn, 8941, trigger="buyer_confirmation") -> full fee to transporter
            SVC->>DB: UPDATE orders SET order_status='Completed' -> COMMIT
            BE-->>Buyer: HTTP 200 OK (unchanged Increment 4 settlement)

        else received_quantity_kg present -> loaded = loaded_quantity_kg or listed_quantity_kg
            Note over SVC: Compute deviation = abs(received - loaded) / loaded vs QUANTITY_TOLERANCE_PCT (0.03)

            alt 2. Within Tolerance (deviation <= 0.03 - FR-QTY-003, FR-QTY-006)
                Note over SVC: settled = min(received, listed)<br/>release_amt = round(settled * agreed_price, 2), refund_amt = round(held - release_amt, 2)
                SVC->>ESC: settle_escrow_partial(conn, 8941, release_amt, "buyer_confirmation")
                Note over ESC,DB: Assert release_amt + refund_amt == held_amount_pkr
                ESC->>DB: UPSERT farmer_wallets (+release_amt, TRIGGER-buyer_confirmation / REF TX-8941-SETTLE)
                ESC->>DB: UPDATE buyer_wallets (+refund_amt, TRIGGER-buyer_confirmation / REF TX-8941-REFUND)
                ESC->>DB: UPDATE escrow_holdings SET escrow_status='SETTLED', released_at=now, release_tx_ref=...
                SVC->>PAY: release_delivery_fee(conn, 8941, trigger="buyer_confirmation")
                PAY->>DB: Credit transporter_wallets whole fee (TRIGGER-buyer_confirmation / REF TX-8941-FEE)
                SVC->>DB: UPDATE orders SET order_status='Completed', received_quantity_kg=..., settled_quantity_kg=... -> COMMIT
                BE-->>Buyer: HTTP 200 OK {"order_status": "Completed", "escrow_status": "SETTLED", "fee_status": "RELEASED", ...}

            else 3. Beyond Tolerance (deviation > 0.03 - FR-QTY-004 auto-dispute)
                Note over SVC,DB: ZERO money moves - freeze both holdings
                SVC->>DB: UPDATE orders SET order_status='Disputed', received_quantity_kg=... WHERE id = 8941
                SVC->>DB: UPDATE escrow_holdings SET escrow_status='DISPUTED' WHERE order_id = 8941
                SVC->>PAY: freeze_delivery_fee(conn, 8941) -> delivery_fee_holdings.fee_status='DISPUTED'
                SVC->>DB: COMMIT
                BE-->>Buyer: HTTP 200 OK {"success": true,<br/>"message": "Received quantity differs from the loaded quantity by more than the allowed tolerance. The order has been placed in dispute for platform review.",<br/>"data": {"order_status": "Disputed", "escrow_status": "DISPUTED", "fee_status": "DISPUTED", ...}}
            end
        end
    end

    %% PHASE C: Officer settle_at_quantity Adjudication
    rect rgb(245, 255, 245)
        Note over Officer,DB: PHASE C: Platform Admin Closes Quantity Dispute via settle_at_quantity (FR-QTY-005, FR-QTY-006)
        Officer->>BE: POST /api/admin/disputes/8941/adjudicate<br/>{"outcome": "settle_at_quantity", "settled_quantity_kg": 2500.0, "reason": "Weighbridge slip WB-2026-441 verified"}
        BE->>SVC: admin_service.adjudicate_dispute(...)
        SVC->>DB: BEGIN IMMEDIATE -> assert Disputed & valid settled_quantity_kg (0 < qty <= listed)
        SVC->>ESC: settle_escrow_partial(conn, 8941, 2500.0 * agreed_price, "officer_adjudication")
        Note over ESC,DB: Farmer credited release_amt (TRIGGER-officer_adjudication / REF TX-8941-SETTLE)<br/>Buyer refunded remainder (TRIGGER-officer_adjudication / REF TX-8941-REFUND), escrow_status='SETTLED'
        SVC->>PAY: release_delivery_fee(conn, 8941, trigger="officer_adjudication")
        PAY->>DB: Transporter credited whole fee (TRIGGER-officer_adjudication / REF TX-8941-FEE)
        SVC->>DB: UPDATE orders SET order_status='Completed', settled_quantity_kg=2500.0 WHERE id = 8941
        SVC->>DB: INSERT INTO officer_decisions (..., 'adjudication', 'order', 8941, 'settle_at_quantity', reason, settled_quantity_kg=2500.0)
        SVC->>DB: COMMIT
        BE-->>Officer: HTTP 200 OK {"order_status": "Completed", "escrow_status": "SETTLED", "settled_quantity_kg": 2500.0, "fee_status": "RELEASED", ...}
    end
```

---

## 5. Global Participant & Component Legend (Increment 5 Extensions)

| Participant / Node | Display Label | Architectural Role & Implementation File |
|---|---|---|
| `Officer` | Platform Admin | Authenticated `compliance_officer` user running disputes, user lifecycle, verification, and audit consoles. |
| `Transporter` | Transporter | Authenticated `transporter` optionally attesting `loaded_quantity_kg` and `loaded_evidence_ref` at pickup. |
| `Buyer` | B2B Buyer | Authenticated `buyer` optionally attesting `received_quantity_kg` at `confirm-delivery`. |
| `FE` | Operations Console UI | `compliance_dashboard.html`, `compliance_disputes.html`, `compliance_users.html`, `compliance_audit.html` + 1 script per page. |
| `BE` | Flask Blueprints | `backend/admin.py` (new `/api/admin/*`), `backend/compliance.py` (untouched), `backend/logistics.py`, `backend/orders.py`. |
| `ADM` | Admin Service `[NEW]` | `backend/services/admin_service.py` (adjudication, user suspension/reinstatement, officer provisioning, read-only audit, `officer_decisions`). |
| `ESC` | Escrow Service | `backend/services/escrow_service.py` (`release_escrow`, `refund_escrow`, and additive `settle_escrow_partial`). |
| `PAY` | Payments Service | `backend/services/payments_service.py` (fee release/refund parameterized with optional `trigger` + `freeze_delivery_fee`). |
| `DB` | SQLite Database | `backend/database/agrigrid.db` (schema v9 via migrations `008` + `009`, including append-only `officer_decisions` & `SETTLED` status). |

---

## 6. Traceability Matrix (Diagrams to FRs in `AG-SRS-INC5-001` & Contracts `AG-API-INC5-001`)

| Diagram # | Diagram Title | Contracts Delta (`AG-API-INC5-001`) Trace | Traced SRS Requirements (`AG-SRS-INC5-001`) | V-Model Test Cases (`Plan §9`) |
|:---:|---|---|---|---|
| **18** | Platform Admin Console Architecture & Data Flow | `§2.1`, `§§3.1–3.7`, `§5` | `FR-ADM-001`–`FR-ADM-010` | `TC-ADM-01`–`TC-ADM-12` |
| **19** | Dispute Adjudication Sequence | `§2.3`, `§2.4`, `§3.1`, `§3.2` | `FR-ADM-001`, `FR-ADM-002`, `FR-ADM-003`, `FR-ADM-004`, `FR-ADM-005` | `TC-ADM-02`–`TC-ADM-06`, `TC-ADM-12` |
| **20** | Delivered-Quantity Settlement Sequence | `§2.1`, `§2.2`, `§2.3`, `§3.2`, `§4.1`, `§4.2` | `FR-QTY-001`–`FR-QTY-007` | `TC-QTY-01`–`TC-QTY-10` |

---

## 7. Revision History & Verification Sign-Off

### 7.1 Revision History

| Version | Date | Author | Description of Changes |
|---|---|---|---|
| **v1.0** | 2026-12-07 | Iqra Fayaz (Software Architect) | Initial formal release of Increment 5 System Architecture & Sequence Diagrams (`AG-SSD-INC5-002`) covering Diagram 18 (Platform Admin 4-page console -> `/api/compliance/*` + `/api/admin/*` -> services -> DB tables with read-only audit and append-only `officer_decisions` markers), Diagram 19 (Dispute Adjudication Sequence with guard-failure branches and `officer_adjudication` triggers), and Diagram 20 (Delivered-Quantity Settlement Sequence covering pickup loaded qty, confirm legacy/±3%-tolerance/auto-dispute paths, and officer `settle_at_quantity` adjudication). All Mermaid blocks verified free of literal `;`. |

### 7.2 Verification & Validation Sign-Off

```
================================================================================
AGRI-GRID SOFTWARE ENGINEERING V&V ACCEPTANCE GATE
Stage: Increment 5 Phase 0 Architecture & Sequence Diagrams Deliverable
Document ID: AG-SSD-INC5-002 v1.0
================================================================================

[X] Software Architect & Sequence Blueprint Lead:
    Name:      Iqra Fayaz
    Role:      System Architect & API Designer
    Signature: I. Fayaz
    Date:      2026-12-07
    Status:    DIAGRAMS COMPLETE — SUBMITTED FOR REVIEW

[ ] Scrum Master & Core Backend Engineer:
    Name:      Ameer Muawiyah
    Role:      Project Manager, Scrum Master & Core Backend Engineer
    Signature: __________________________________
    Date:      __________________________________
    Status:    PENDING REVIEW & APPROVAL
================================================================================
```

*End of Increment 5 Architecture & Sequence Diagrams — Document ID: AG-SSD-INC5-002 v1.0*
