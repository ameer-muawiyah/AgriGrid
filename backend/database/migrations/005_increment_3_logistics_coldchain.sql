-- =============================================================================
-- Agri-Grid: Smart Agriculture & Food Security Ecosystem
-- Migration:  005_increment_3_logistics_coldchain.sql
-- Module:     Increment 3 — Logistics Dispatch & Cold-Chain Monitoring
-- Author:     Hasnain Hamza (Backend Engineer)
-- Date:       2026-12-05
-- Source:     AG-PLAN-INC3-001 v1.0 APPROVED §5.2
--
-- Scope:      CREATE TABLE / CREATE INDEX only. No ALTER TABLE.
-- =============================================================================

-- ---------------------------------------------------------------------------
-- 1. TABLE: transporters
--    Transporter profile (1:1 with users where role = 'transporter').
--    No wallet table — D-INC3-01 defers escrow settlement / payouts.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS transporters (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE RESTRICT,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- ---------------------------------------------------------------------------
-- 2. TABLE: deliveries
--    Logistics dispatch record (1:1 with orders via order_id UNIQUE).
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS deliveries (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id        INTEGER NOT NULL UNIQUE REFERENCES orders(id) ON DELETE RESTRICT,
    transporter_id  INTEGER NOT NULL REFERENCES transporters(id) ON DELETE RESTRICT,
    status          TEXT NOT NULL DEFAULT 'Assigned'
                    CHECK(status IN ('Assigned', 'Picked_Up', 'Delivered', 'Cancelled')),
    assigned_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    picked_up_at    TEXT,
    delivered_at    TEXT,
    delivery_note   TEXT,
    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_deliveries_transporter
    ON deliveries(transporter_id, status);
CREATE INDEX IF NOT EXISTS idx_deliveries_order
    ON deliveries(order_id);

-- ---------------------------------------------------------------------------
-- 3. TABLE: temperature_readings
--    Append-only cold-chain temperature log entries per delivery.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS temperature_readings (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    delivery_id     INTEGER NOT NULL REFERENCES deliveries(id) ON DELETE RESTRICT,
    temperature_c   REAL NOT NULL CHECK(temperature_c >= -25.0 AND temperature_c <= 30.0),
    checkpoint      TEXT NOT NULL CHECK(checkpoint IN ('pickup', 'mid_route', 'delivery')),
    recorded_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    recorded_by     INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_temp_readings_delivery
    ON temperature_readings(delivery_id, recorded_at);
