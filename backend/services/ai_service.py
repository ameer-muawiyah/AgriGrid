"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    ai_service.py
Module:  Forecast Explanation AI Adapter Service
Version: 2.0  (Experimental Branch — AI Forecast Explainer)
Author:  Hasnain Hamza (Core Backend Engineer)
Date:    2026-12-05
Source:  AgriGrid AI Forecast Explainer Spec (§4.1–§4.4)

Purpose
-------
Adapter layer around a local loopback Ollama server (qwen3:4b-instruct-2507-q4_K_M)
that translates deterministic Predictive Yield Engine outputs into 3-4 plain-English
sentences for farmers. Never calculates or modifies forecast figures, never calls
remote hosts, never raises unhandled exceptions, and degrades cleanly to a
deterministic template summary when AI is disabled, unreachable, or hallucinates
numbers.
"""

from __future__ import annotations

import logging
import math
import os
import re
from typing import Any
from urllib.parse import urlparse

import requests

logger = logging.getLogger(__name__)

DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL = "qwen3:4b-instruct-2507-q4_K_M"
DEFAULT_TIMEOUT_S = 60.0
CONNECT_TIMEOUT_S = 2.0
MAX_REPLY_CHARS = 1200

SYSTEM_PROMPT = (
    "You explain AgriGrid yield forecasts to a farmer in plain English. "
    "Use ONLY the numbers given below. Do not invent numbers, dates, or advice. "
    "Answer in 3–4 short sentences."
)

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
_NUMBER_RE = re.compile(r"(?<![\d.])(?:(?<![\w\d])-)?\d+(?:\.\d+)?")
_COMMA_THOUSANDS_RE = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")


def _is_ai_enabled() -> bool:
    """Read AI_ENABLED dynamically (default '0' = off)."""
    raw = os.environ.get("AI_ENABLED", "0").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def _get_ollama_base_url() -> str | None:
    """Return validated loopback Ollama base URL, or None if non-loopback/invalid."""
    raw = os.environ.get("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL).strip().rstrip("/")
    if not raw:
        return DEFAULT_OLLAMA_BASE_URL
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"} or (parsed.hostname or "").lower() not in _LOOPBACK_HOSTS:
        logger.warning("Rejected non-loopback OLLAMA_BASE_URL: %s", raw)
        return None
    return raw


def _get_ollama_model() -> str:
    """Return configured Ollama model tag."""
    return os.environ.get("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL).strip() or DEFAULT_OLLAMA_MODEL


def _get_read_timeout_s() -> float:
    """Return configured HTTP read timeout in seconds (connect timeout is fixed at 2s)."""
    raw = os.environ.get("AI_EXPLAIN_TIMEOUT_S", str(DEFAULT_TIMEOUT_S)).strip()
    try:
        val = float(raw)
        return val if val > 0 else DEFAULT_TIMEOUT_S
    except (TypeError, ValueError):
        return DEFAULT_TIMEOUT_S


def build_template_fallback(forecast: dict[str, Any]) -> str:
    """Build deterministic template summary from forecast inputs when AI is unavailable."""
    crop_name = forecast.get("crop_name", "crop")
    acreage = forecast.get("acreage", 0)
    predicted_yield_kg = forecast.get("predicted_yield_kg", 0)
    predicted_harvest_date = forecast.get("predicted_harvest_date", "")
    confidence_score_pct = forecast.get("confidence_score_pct", 0)
    irrigation_advice = (forecast.get("irrigation_advice") or "").strip()

    prefix = (
        f"Your {crop_name} on {acreage} acres is forecast at {predicted_yield_kg} kg, "
        f"to be harvested around {predicted_harvest_date}, with {confidence_score_pct}% confidence."
    )
    suffix = "This is a standard summary — the AI explanation is unavailable right now."
    if irrigation_advice:
        return f"{prefix} {irrigation_advice} {suffix}"
    return f"{prefix} {suffix}"


def _build_user_message(
    forecast: dict[str, Any],
    weather: dict[str, Any],
    soil: dict[str, Any],
) -> str:
    """Format the pinned user prompt from forecast + telemetry dicts (§4.3)."""
    return (
        f"Crop: {forecast.get('crop_name')}. "
        f"Area: {forecast.get('acreage')} acres. "
        f"Predicted yield: {forecast.get('predicted_yield_kg')} kg. "
        f"Confidence: {forecast.get('confidence_score_pct')}%. "
        f"Predicted harvest date: {forecast.get('predicted_harvest_date')}. "
        f"Environmental index: {forecast.get('environmental_index')}. "
        f"Temperature: {weather.get('temperature_c')} °C. "
        f"Relative humidity: {weather.get('relative_humidity_pct')}%. "
        f"Rainfall (14 days): {weather.get('cumulative_precipitation_14d_mm')} mm. "
        f"Topsoil moisture: {soil.get('topsoil_moisture_vol_pct')} vol %. "
        f"Soil pH: {soil.get('soil_ph')}. "
        f'Irrigation advice from the system: "{forecast.get("irrigation_advice") or ""}". '
        "Explain what this forecast means for this crop, in plain language, and say what could change it."
    )


def _strip_markdown(text: str) -> str:
    """Strip markdown headings, bold markers (**), and backticks, then trim whitespace."""
    cleaned = re.sub(r"```[a-zA-Z]*", "", text)
    cleaned = re.sub(r"(?m)^\s*#+\s*", "", cleaned)
    cleaned = cleaned.replace("**", "").replace("`", "").replace("#", "")
    return cleaned.strip()


def _extract_numbers(text: str) -> list[float]:
    """Extract all numeric literals from text (tolerating thousands commas and ISO dates)."""
    normalized = _COMMA_THOUSANDS_RE.sub("", text)
    values: list[float] = []
    for match in _NUMBER_RE.finditer(normalized):
        try:
            values.append(float(match.group(0)))
        except ValueError:
            continue
    return values


def _extract_allowed_numbers(
    forecast: dict[str, Any],
    weather: dict[str, Any],
    soil: dict[str, Any],
) -> list[float]:
    """Collect allowed numeric values from forecast + weather + soil inputs (§4.4)."""
    candidates = [
        forecast.get("predicted_yield_kg"),
        forecast.get("confidence_score_pct"),
        forecast.get("acreage"),
        forecast.get("environmental_index"),
        weather.get("temperature_c"),
        weather.get("relative_humidity_pct"),
        weather.get("cumulative_precipitation_14d_mm"),
        soil.get("topsoil_moisture_vol_pct"),
        soil.get("soil_ph"),
    ]
    allowed: list[float] = []
    for val in candidates:
        if val is None or isinstance(val, bool):
            continue
        try:
            allowed.append(float(val))
        except (TypeError, ValueError):
            continue

    harvest_date = str(forecast.get("predicted_harvest_date") or "")
    for part in re.findall(r"\d+", harvest_date):
        allowed.append(float(part))

    return allowed


def _passes_number_guard(
    reply_text: str,
    forecast: dict[str, Any],
    weather: dict[str, Any],
    soil: dict[str, Any],
) -> bool:
    """Return True iff every number in reply_text matches a number from the inputs."""
    allowed = _extract_allowed_numbers(forecast, weather, soil)
    found = _extract_numbers(reply_text)
    for num in found:
        if not any(math.isclose(num, ref, rel_tol=0.0, abs_tol=1e-6) for ref in allowed):
            return False
    return True


def explain_forecast(
    forecast: dict[str, Any],
    weather: dict[str, Any],
    soil: dict[str, Any],
) -> dict[str, str]:
    """
    Generate a plain-English explanation of a deterministic yield forecast.

    Returns:
      {"explanation": <str>, "source": "llm" | "template"}

    Never raises an unhandled exception; falls back to the deterministic template
    whenever AI_ENABLED != 1, Ollama is unreachable/times out, the payload is
    malformed, or the output guard rejects the reply.
    """
    fallback_text = build_template_fallback(forecast)

    if not _is_ai_enabled():
        return {"explanation": fallback_text, "source": "template"}

    base_url = _get_ollama_base_url()
    if not base_url:
        return {"explanation": fallback_text, "source": "template"}

    model = _get_ollama_model()
    read_timeout = _get_read_timeout_s()
    user_message = _build_user_message(forecast, weather, soil)

    request_body = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ],
        "stream": False,
        "options": {
            "temperature": 0.3,
            "num_predict": 150,
        },
    }

    try:
        resp = requests.post(
            f"{base_url}/api/chat",
            json=request_body,
            timeout=(CONNECT_TIMEOUT_S, read_timeout),
        )
        if resp.status_code != 200:
            logger.warning("Ollama returned HTTP %s", resp.status_code)
            return {"explanation": fallback_text, "source": "template"}

        body = resp.json()
        raw_content = (body.get("message") or {}).get("content")
        if not isinstance(raw_content, str):
            logger.warning("Ollama response missing string message.content")
            return {"explanation": fallback_text, "source": "template"}

        cleaned = _strip_markdown(raw_content)
        if not cleaned or len(cleaned) > MAX_REPLY_CHARS:
            logger.warning("Ollama reply rejected by length/empty check (len=%d)", len(cleaned))
            return {"explanation": fallback_text, "source": "template"}

        if not _passes_number_guard(cleaned, forecast, weather, soil):
            logger.warning("Ollama reply rejected by number guard: %s", cleaned)
            return {"explanation": fallback_text, "source": "template"}

        return {"explanation": cleaned, "source": "llm"}
    except Exception as exc:
        logger.warning("Ollama explanation fallback triggered: %s", exc)
        return {"explanation": fallback_text, "source": "template"}
