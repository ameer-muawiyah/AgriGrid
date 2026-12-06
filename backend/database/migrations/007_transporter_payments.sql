-- =============================================================================
-- Agri-Grid: Smart Agriculture & Food Security Ecosystem
-- Migration:  007_transporter_payments.sql
-- Module:     Increment 4 — Transporter Payments & Fee Escrow
-- Author:     Bareera Noor (Database Administrator) & Hasnain Hamza (Backend Engineer)
-- Date:       2026-12-06
-- Source:     AG-PLAN-PAY-001 v1.0 APPROVED §5.2
--
-- Scope:      CREATE TABLE only. Zero ALTER statements; zero data backfill.
-- =============================================================================

-- ---------------------------------------------------------------------------
-- 1. TABLE: transporter_wallets
--    Mirrors farmer_wallets (migration 002): one wallet per transporter,
--    internal balance only, never negative. Rows are created lazily by
--    payments_service (first credit or first balance read).
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS transporter_wallets (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    transporter_id  INTEGER NOT NULL UNIQUE REFERENCES transporters(id) ON DELETE RESTRICT,
    balance_pkr     REAL NOT NULL DEFAULT 0.00 CHECK(balance_pkr >= 0),
    updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- ---------------------------------------------------------------------------
-- 2. TABLE: delivery_fee_holdings
--    Mirrors escrow_holdings (migration 002) minus auto-release columns:
--    buyer confirmation is the sole release trigger (D-INC3-01).
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS delivery_fee_holdings (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id        INTEGER NOT NULL UNIQUE REFERENCES orders(id) ON DELETE RESTRICT,
    held_amount_pkr REAL NOT NULL CHECK(held_amount_pkr > 0),
    fee_status      TEXT NOT NULL DEFAULT 'HELD'
                    CHECK(fee_status IN ('HELD', 'RELEASED', 'REFUNDED', 'DISPUTED')),
    held_at         TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    released_at     TEXT,
    release_tx_ref  TEXT
);
