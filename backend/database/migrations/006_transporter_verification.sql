-- =============================================================================
-- Agri-Grid: Smart Agriculture & Food Security Ecosystem
-- Migration:  006_transporter_verification.sql
-- Module:     Increment 3 Amendment A1 — Transporter Onboarding & Verification
-- Author:     Hasnain Hamza (Backend Engineer)
-- Date:       2026-12-05
-- Source:     AG-PLAN-INC3-001 Amendment A1 / Decision D-INC3-02
-- =============================================================================

ALTER TABLE transporters ADD COLUMN full_name TEXT;
ALTER TABLE transporters ADD COLUMN phone TEXT;
ALTER TABLE transporters ADD COLUMN cnic TEXT;
ALTER TABLE transporters ADD COLUMN vehicle_type TEXT;
ALTER TABLE transporters ADD COLUMN vehicle_plate TEXT;
ALTER TABLE transporters ADD COLUMN verification_status TEXT NOT NULL DEFAULT 'pending'
    CHECK (verification_status IN ('pending', 'verified', 'rejected'));
ALTER TABLE transporters ADD COLUMN verification_method TEXT;
ALTER TABLE transporters ADD COLUMN verified_at TEXT;
ALTER TABLE transporters ADD COLUMN verified_by INTEGER REFERENCES users(id) ON DELETE RESTRICT;
ALTER TABLE transporters ADD COLUMN rejection_reason TEXT;
CREATE UNIQUE INDEX idx_transporters_cnic ON transporters(cnic);
CREATE UNIQUE INDEX idx_transporters_phone ON transporters(phone);
