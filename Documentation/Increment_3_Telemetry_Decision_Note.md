# Phase 0 Decision Note — Telemetry Source-Label Fix (Task 0.1)
## Increment 3 Master Plan AG-PLAN-INC3-001

| Field | Value |
|---|---|
| **Date** | 2026-12-05 |
| **Prepared by** | Muse |
| **Ratified by** | Ameer Muawiyah, Scrum Master — 2026-12-05 |
| **Plan reference** | AG-PLAN-INC3-001 §1.2 finding 3, §4.4, §13.2 Q7 |

## The wart (verified in code)
The forecast modal's Telemetry Context panel shows the wrong source label. Two causes, both verified first-hand on `main` @ `a45a706`:
1. The panel re-fetches weather/soil separately (`frontend/js/dashboard.js:1218`, `loadTelemetryContext`) instead of showing the payload the forecast used — so a forecast computed from live data (confidence 100) displays "cache" from the panel's own second fetch, which hits the cache the forecast call just populated.
2. Fixture payloads are cached too: `fetch_weather` / `fetch_soil` (`backend/services/telemetry_service.py:273`, `:312`) `INSERT OR REPLACE` every fresh payload into `telemetry_cache` with +6h expiry regardless of source, so fixture-born data is later served under the `"cache"` label.

## The two candidate fixes
- **Fix (a) — render the panel from the forecast response (FR-TEL-006).** `POST /api/yield/predict` gains additive fields (`weather_source`, `soil_source`, and the four displayed telemetry values); the panel renders those. The yield response currently discards the sources it computes (`backend/services/yield_service.py:245-258` has no source fields), so this needs additive response fields. Backward-compatible; touches no pinned behaviour.
- **Fix (b) — cache only `live_api` results (FR-CCH-006).** Skip the cache insert when the fresh source is `offline_fixture`. This contradicts two pinned artefacts: Contracts Delta §7.1 row 3 ("Offline fixture (`source: "offline_fixture"`), cached for 6h") and TC-CCH-01 ("1st call offline_fixture, 2nd call cache; 6h TTL").

## Decision: adopt fix (a) alone; REJECT fix (b) for Increment 3
**FR-CCH-006 is formally rejected for this increment.** Fix (b) is not built, and the contract row and test stay as they are. Reasons, in order of weight:
1. **Fix (a) alone fully closes the user-visible wart.** Once the panel renders the forecast's own payload, the label the user sees is the source the forecast actually used — because it is the same fetch. There is no remaining wrong label for fix (b) to correct.
2. **Fix (b) would change certified forecast numbers, not just a label.** The confidence formula scores provenance (`100 − 6×fixtures − 3×caches`, `yield_service.py:197`). Today a repeat forecast at the same coordinates scores 94 (second call hits cache); with fix (b) the fixture would never be cached, so the repeat forecast would score 88 instead. That changes the yield outputs the Increment 2 gate certifies, for a label that fix (a) already corrects.
3. **Fix (b) costs a contract amendment and a test amendment for zero user-visible gain.** It would require amending Contracts Delta §7.1 row 3 and TC-CCH-01, plus re-running the confidence benchmarks — all to change a label that is already right once fix (a) lands.

Fix (b) may be revisited in a future increment if the caching contract is ever revised for its own reasons. It is not part of Increment 3.

## Consequences for the plan
- Requirements total stays **169** (146 functional + 23 NFR); no FR-CCH-006.
- Gate target stays **138** (120 + 18).
- Phase 0 Task 0.2 (SRS addendum) writes FR-TEL-006 only; Task 0.3 (contracts) leaves §7.1 row 3 and TC-CCH-01 untouched; Task 4.1 builds fix (a) only.

## Ratification
Scrum Master (Ameer Muawiyah): ratified in chat, 2026-12-05.
