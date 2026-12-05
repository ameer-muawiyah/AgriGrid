-- =============================================================================
-- Agri-Grid: Smart Agriculture & Food Security Ecosystem
-- Migration:  004_ai_explanations.sql
-- Module:     AI Forecast Explainer Cache Table
-- Author:     Hasnain Hamza (Core Backend Engineer)
-- Date:       2026-12-05
-- Source:     AgriGrid AI Forecast Explainer Spec (§4.5)
--
-- Target DBMS : SQLite 3 (zero-config local prototype)
-- Normalization: 3rd Normal Form (3NF)
-- Transactions:  ACID-compliant
-- =============================================================================

-- ---------------------------------------------------------------------------
-- 1. TABLE: ai_explanations
--    Stores generated plain-English forecast explanations keyed by forecast_id.
--    Cache key is forecast_id (not listing_id) so repeat forecasts receive fresh
--    explanations matching their updated confidence/telemetry.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ai_explanations (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    forecast_id      INTEGER NOT NULL UNIQUE REFERENCES yield_forecasts(id) ON DELETE RESTRICT,
    explanation_text TEXT    NOT NULL,
    source           TEXT    NOT NULL CHECK(source IN ('llm', 'template')),
    created_at       TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
