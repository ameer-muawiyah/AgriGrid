"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    ai.py
Module:  AI Forecast Explainer Controller
Version: 2.0  (Experimental Branch — AI Forecast Explainer)
Author:  Ameer Muawiyah (Core Backend Engineer)
Date:    2026-12-05
Source:  AgriGrid AI Forecast Explainer Spec (§4.5, §4.6)

Purpose
-------
REST API controller exposing POST /api/ai/explain-forecast.
Reads a persisted yield_forecasts row (never re-runs prediction), checks the
ai_explanations cache keyed by forecast_id, and delegates cache misses to
services.ai_service.explain_forecast() using cached/fixture telemetry.
"""

import json
import sqlite3
from flask import Blueprint, Response, current_app, g, jsonify, request, stream_with_context

from auth import token_required
from services.ai_service import stream_explanation
from services.telemetry_service import (
    fetch_soil,
    fetch_weather,
    _load_soil_fixture,
    _load_weather_fixture,
)

ai_bp = Blueprint("ai", __name__, url_prefix="/api/ai")

_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",
}


def _format_sse(event: dict) -> str:
    """Format a single Server-Sent Event frame."""
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@ai_bp.route("/explain-forecast", methods=["POST"])
@token_required
def explain_yield_forecast():
    """
    Generate or retrieve a plain-English explanation for an existing yield forecast.
    Role: farmer only (must own the listing associated with forecast_id).
    """
    if g.role != "farmer":
        return jsonify({"success": False, "error": "Access denied."}), 403

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"success": False, "error": "Forecast ID is required."}), 400

    forecast_id = payload.get("forecast_id")
    if forecast_id is None or isinstance(forecast_id, bool) or not isinstance(forecast_id, int):
        return jsonify({"success": False, "error": "Forecast ID is required."}), 400

    db = current_app.get_db()
    row = db.execute(
        """
        SELECT yf.id AS forecast_id,
               yf.listing_id,
               yf.crop_name,
               yf.predicted_harvest_date,
               yf.predicted_yield_kg,
               yf.confidence_score_pct,
               yf.environmental_index,
               yf.irrigation_advice,
               yf.generated_at,
               l.farmer_id,
               l.acreage,
               l.gps_latitude,
               l.gps_longitude,
               l.is_deleted
          FROM yield_forecasts yf
          JOIN listings l ON yf.listing_id = l.id
         WHERE yf.id = ?
        """,
        (forecast_id,),
    ).fetchone()

    # Anti-enumeration doctrine: missing, deleted listing, or non-owner -> 404 "Listing not found."
    if not row or row["is_deleted"] != 0 or row["farmer_id"] != g.farmer_id:
        return jsonify({"success": False, "error": "Listing not found."}), 404

    # Check forecast_id cache in ai_explanations
    cached = db.execute(
        "SELECT explanation_text FROM ai_explanations WHERE forecast_id = ?",
        (forecast_id,),
    ).fetchone()
    if cached:
        event_frame = _format_sse({
            "type": "done",
            "source": "cached",
            "explanation": cached["explanation_text"],
        })
        return Response(
            event_frame,
            status=200,
            mimetype="text/event-stream",
            headers=_SSE_HEADERS,
        )

    # Resolve telemetry at listing's GPS (cache hit in telemetry_cache, or offline fixture)
    has_gps = row["gps_latitude"] is not None and row["gps_longitude"] is not None
    if has_gps:
        weather_data, _ = fetch_weather(float(row["gps_latitude"]), float(row["gps_longitude"]), conn=db)
        soil_data, _ = fetch_soil(float(row["gps_latitude"]), float(row["gps_longitude"]), conn=db)
    else:
        weather_data = _load_weather_fixture()
        soil_data = _load_soil_fixture()

    forecast_dict = {
        "forecast_id": row["forecast_id"],
        "listing_id": row["listing_id"],
        "crop_name": row["crop_name"],
        "acreage": float(row["acreage"]),
        "predicted_harvest_date": row["predicted_harvest_date"],
        "predicted_yield_kg": float(row["predicted_yield_kg"]),
        "confidence_score_pct": int(row["confidence_score_pct"]),
        "environmental_index": (
            float(row["environmental_index"]) if row["environmental_index"] is not None else None
        ),
        "irrigation_advice": row["irrigation_advice"],
        "generated_at": row["generated_at"],
    }

    db_path = current_app.config["DB_PATH"]

    @stream_with_context
    def _generate_sse():
        stream_gen = stream_explanation(forecast_dict, weather_data, soil_data)
        try:
            for ev in stream_gen:
                if ev["type"] == "done":
                    # Persist final verified explanation (llm or template) BEFORE sending 'done'
                    # using a fresh connection (request-scoped g.db may be closed by teardown).
                    persist_conn = sqlite3.connect(
                        db_path,
                        detect_types=sqlite3.PARSE_DECLTYPES,
                    )
                    try:
                        persist_conn.row_factory = sqlite3.Row
                        persist_conn.execute("PRAGMA foreign_keys = ON;")
                        persist_conn.execute("PRAGMA journal_mode = WAL;")
                        persist_conn.execute(
                            """
                            INSERT OR IGNORE INTO ai_explanations (forecast_id, explanation_text, source)
                            VALUES (?, ?, ?)
                            """,
                            (forecast_id, ev["explanation"], ev["source"]),
                        )
                        persist_conn.commit()
                    finally:
                        persist_conn.close()
                yield _format_sse(ev)
        finally:
            stream_gen.close()

    return Response(
        _generate_sse(),
        status=200,
        mimetype="text/event-stream",
        headers=_SSE_HEADERS,
    )
