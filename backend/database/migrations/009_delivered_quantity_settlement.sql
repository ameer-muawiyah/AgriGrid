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
