-- =============================================================================
-- Agri-Grid: Smart Agriculture & Food Security Ecosystem
-- Migration:  008_admin_operations.sql
-- Module:     Increment 5 Part A — Platform Admin Operations & Decision Ledger
-- Author:     Bareera Noor (Database Administrator)
-- Date:       2026-12-07
-- Source:     AG-PLAN-INC5-001 v1.0 APPROVED (§3)
--
-- Scope:      CREATE TABLE officer_decisions (append-only); ALTER TABLE users
--             for suspension metadata (uses existing users.is_active for gating).
-- =============================================================================

CREATE TABLE IF NOT EXISTS officer_decisions (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    officer_user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    decision_type       TEXT NOT NULL
                        CHECK(decision_type IN ('adjudication', 'suspension', 'reinstatement', 'provisioning')),
    subject_type        TEXT NOT NULL
                        CHECK(subject_type IN ('order', 'user')),
    subject_id          INTEGER NOT NULL,
    outcome             TEXT NOT NULL CHECK(LENGTH(TRIM(outcome)) > 0),
    reason              TEXT NOT NULL CHECK(LENGTH(TRIM(reason)) > 0),
    settled_quantity_kg REAL CHECK(settled_quantity_kg IS NULL OR settled_quantity_kg > 0),
    created_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_officer_decisions_subject
    ON officer_decisions(subject_type, subject_id, created_at);
CREATE INDEX IF NOT EXISTS idx_officer_decisions_officer
    ON officer_decisions(officer_user_id, created_at);

ALTER TABLE users ADD COLUMN suspended_reason TEXT;
ALTER TABLE users ADD COLUMN suspended_by INTEGER REFERENCES users(id) ON DELETE RESTRICT;
ALTER TABLE users ADD COLUMN suspended_at TEXT;
