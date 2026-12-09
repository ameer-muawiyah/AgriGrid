"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    test_ai_explainer.py
Module:  AI Forecast Explainer Verification Suite (Branch: feature/ai-forecast-explainer)
Version: 3.0  (Experimental AI Explanation Layer + Live SSE Streaming)
Author:  Ameer Muawiyah (Core Backend Engineer)
Date:    2026-12-05
Source:  AgriGrid AI Forecast Explainer Spec (Part 1 §4–§5 & Part 3a §4–§5)

Test Coverage (14 Tests)
------------------------
  Part 1 (Non-streaming + SSE Endpoint Regression)
    TC-AI-01  AI_ENABLED=0 returns template without HTTP call (explain_forecast & SSE endpoint)
    TC-AI-02  Mocked Ollama reply -> source='llm', persisted in ai_explanations; 2nd call -> source='cached'
    TC-AI-03  Mocked Ollama ConnectionError & Timeout -> template fallback cleanly (200)
    TC-AI-04  Mocked reply with invented yield (99999 kg) -> rejected by number guard -> template returned
    TC-AI-05  RBAC & input guards: buyer 403, missing/invalid forecast_id 400, nonexistent 404, non-owner 404, anon 401
    TC-AI-06  Yield forecast row in yield_forecasts is byte-identical before/after; no new forecast row created
    TC-AI-07  Repeat prediction (88% -> 94%) gets fresh explanation keyed by forecast_id
    TC-AI-08  Prompt pinning: request sent to Ollama /api/chat includes system instruction & forecast numbers

  Part 3a (14-Day Prompt Window + Live SSE Streaming)
    TC-AI-09  Reply containing "14 days" passes the number guard (14-day prompt window whitelist)
    TC-AI-10  Mocked NDJSON stream -> SSE chunks assemble in order; final done has source='llm' & persisted
    TC-AI-11  Mocked stream with invented number (100% vs 94%) -> done has source='template'; template persisted
    TC-AI-12  Mocked stream raising mid-way after chunks -> final done has source='template'
    TC-AI-13  Cache hit -> single SSE done event with source='cached', zero chunks, no Ollama HTTP call
    TC-AI-14  AI_ENABLED=0 -> single SSE done event with source='template', zero chunks, no HTTP call attempted

Usage
-----
  Run via isolated gate runner: python backend/run_gate.py
"""

import os
import sys

# Force offline telemetry fixtures for determinism across the suite
os.environ["AGRIGRID_OFFLINE_MODE"] = "1"

import json
import sqlite3
import threading
import time
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import requests

# ---------------------------------------------------------------------------
# Path resolution — runnable from project root OR backend/ directory
# ---------------------------------------------------------------------------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app import create_app  # noqa: E402
import services.ai_service as ai_service  # noqa: E402

# ---------------------------------------------------------------------------
# Server configuration
# ---------------------------------------------------------------------------
TEST_HOST = os.environ.get("AGRIGRID_TEST_HOST", "127.0.0.1")
TEST_PORT = int(os.environ.get("AGRIGRID_TEST_PORT", "5005"))
API_BASE_URL = os.environ.get("API_BASE_URL", f"http://{TEST_HOST}:{TEST_PORT}/api")

DB_PATH = os.environ.get(
    "AGRIGRID_DB_PATH",
    os.path.join(SCRIPT_DIR, "database", "agrigrid.db"),
)

RESULTS: list[dict] = []
RUN_TIMESTAMP = int(time.time())
_http = requests.Session()

_tahir_token: str = ""
_sara_token: str = ""
_farmer_b_token: str = ""
_farmer_b_username: str = ""

TODAY = date.today()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _pass(tc: str, desc: str, detail: str = "") -> None:
    msg = f"[PASS] {tc}: {desc}"
    if detail:
        msg += f"\n       {detail}"
    print(msg)
    RESULTS.append({"tc": tc, "status": "PASS", "desc": desc})


def _fail(tc: str, desc: str, detail: str = "") -> None:
    msg = f"[FAIL] {tc}: {desc}"
    if detail:
        msg += f"\n       {detail}"
    print(msg)
    RESULTS.append({"tc": tc, "status": "FAIL", "desc": desc})


def _check(tc: str, desc: str, condition: bool, detail: str = "") -> None:
    (_pass if condition else _fail)(tc, desc, detail)


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _get_db_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _probe_server(url: str, timeout: float = 12.0) -> bool:
    start = time.time()
    while time.time() - start < timeout:
        try:
            r = _http.get(f"{url}/auth/me", timeout=1.0)
            if r.status_code == 401:
                return True
        except Exception:
            time.sleep(0.2)
    return False


def _ensure_server_running() -> None:
    global API_BASE_URL
    if _probe_server(f"http://{TEST_HOST}:{TEST_PORT}/api", timeout=1.0):
        API_BASE_URL = f"http://{TEST_HOST}:{TEST_PORT}/api"
        print(f"[BOOT] Target server already active on {API_BASE_URL}")
        return

    print(f"[BOOT] Starting dedicated offline test server on http://{TEST_HOST}:{TEST_PORT} ...")
    flask_app = create_app()
    server_thread = threading.Thread(
        target=lambda: flask_app.run(host=TEST_HOST, port=TEST_PORT, debug=False, use_reloader=False),
        daemon=True,
    )
    server_thread.start()

    API_BASE_URL = f"http://{TEST_HOST}:{TEST_PORT}/api"
    if not _probe_server(API_BASE_URL, timeout=15.0):
        print(f"[FATAL] Could not connect to test server on {API_BASE_URL}")
        sys.exit(1)
    print(f"[BOOT] Server ready at {API_BASE_URL}\n")


def _init_tokens() -> None:
    global _tahir_token, _sara_token, _farmer_b_token, _farmer_b_username

    r_tahir = _http.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": "tahir_farmer", "password": "FarmSecure1"},
    )
    assert r_tahir.status_code == 200, f"Tahir login failed: {r_tahir.text}"
    _tahir_token = r_tahir.json()["token"]

    r_sara = _http.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": "sara_buyer", "password": "BuyerPass1"},
    )
    assert r_sara.status_code == 200, f"Sara login failed: {r_sara.text}"
    _sara_token = r_sara.json()["token"]

    _farmer_b_username = f"farmer_ai_b_{RUN_TIMESTAMP}"
    r_reg = _http.post(
        f"{API_BASE_URL}/auth/register",
        json={
            "username": _farmer_b_username,
            "password": "FarmerSecurePass1!",
            "role": "farmer",
            "farm_name": "Indus AI Test Farm",
        },
    )
    assert r_reg.status_code == 201, f"Farmer B register failed: {r_reg.text}"

    r_b = _http.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": _farmer_b_username, "password": "FarmerSecurePass1!"},
    )
    assert r_b.status_code == 200, f"Farmer B login failed: {r_b.text}"
    _farmer_b_token = r_b.json()["token"]


def _create_crop_and_forecast(
    token: str,
    crop_name: str = "Wheat",
    acreage: float = 12.5,
    lat: float = 31.1111,
    lon: float = 71.1111,
) -> tuple[int, dict]:
    planting_date = (TODAY - timedelta(days=90)).isoformat()
    harvest_date = (TODAY + timedelta(days=60)).isoformat()
    r_crop = _http.post(
        f"{API_BASE_URL}/crops",
        headers=_auth(token),
        json={
            "crop_name": crop_name,
            "planting_date": planting_date,
            "estimated_harvest_date": harvest_date,
            "acreage": acreage,
            "gps_latitude": lat,
            "gps_longitude": lon,
            "quantity_kg": 4000.0,
        },
    )
    assert r_crop.status_code == 201, f"Create crop failed: {r_crop.text}"
    listing_id = r_crop.json()["data"]["listing_id"]

    r_pred = _http.post(
        f"{API_BASE_URL}/yield/predict",
        headers=_auth(token),
        json={"listing_id": listing_id},
    )
    assert r_pred.status_code == 200, f"Predict failed: {r_pred.text}"
    return listing_id, r_pred.json()["data"]


def _mock_ollama_ok(reply_text: str) -> MagicMock:
    """Mock supporting both non-streaming .json() and streaming .iter_lines()."""
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"message": {"role": "assistant", "content": reply_text}}
    mid = max(1, len(reply_text) // 2)
    pieces = [reply_text[:mid], reply_text[mid:]] if len(reply_text) > 1 else [reply_text]
    lines = [
        json.dumps({"message": {"content": piece}, "done": False}).encode("utf-8")
        for piece in pieces if piece
    ]
    lines.append(json.dumps({"message": {"content": ""}, "done": True}).encode("utf-8"))
    resp.iter_lines.return_value = iter(lines)
    return resp


def _mock_ollama_stream(pieces: list[str], fail_after: int | None = None) -> MagicMock:
    """Mock Ollama NDJSON stream yielding pieces in order, optionally raising mid-way."""
    resp = MagicMock()
    resp.status_code = 200

    def _gen():
        for idx, piece in enumerate(pieces):
            if fail_after is not None and idx >= fail_after:
                raise requests.exceptions.ConnectionError("Ollama stream aborted mid-way")
            yield json.dumps({"message": {"content": piece}, "done": False}).encode("utf-8")
        yield json.dumps({"message": {"content": ""}, "done": True}).encode("utf-8")

    resp.iter_lines.return_value = _gen()
    return resp


def _parse_sse_events(resp: requests.Response) -> list[dict]:
    """Validate SSE headers and parse all `data: <json>\\n\\n` events."""
    assert resp.status_code == 200, f"Expected HTTP 200, got {resp.status_code}: {resp.text}"
    ctype = resp.headers.get("Content-Type", "")
    assert "text/event-stream" in ctype, f"Expected text/event-stream Content-Type, got {ctype}"
    assert resp.headers.get("Cache-Control") == "no-cache"
    assert resp.headers.get("X-Accel-Buffering") == "no"

    raw = resp.content.decode("utf-8")
    events: list[dict] = []
    for block in raw.split("\n\n"):
        block = block.strip()
        if not block:
            continue
        assert block.startswith("data: "), f"Unexpected SSE line: {block!r}"
        events.append(json.loads(block[len("data: "):]))
    return events


# ===========================================================================
# TEST CASES (TC-AI-01 .. TC-AI-14)
# ===========================================================================

def tc_ai_01_flag_off_returns_template_no_http():
    """TC-AI-01: AI_ENABLED=0 -> template text, source='template', no HTTP call attempted."""
    _, fc = _create_crop_and_forecast(_tahir_token, crop_name="Wheat", acreage=10.0, lat=31.01, lon=71.01)
    forecast_id = fc["forecast_id"]
    weather = {"temperature_c": 28.5, "relative_humidity_pct": 55.0, "cumulative_precipitation_14d_mm": 12.4}
    soil = {"topsoil_moisture_vol_pct": 24.5, "soil_ph": 7.4}

    prev_flag = os.environ.get("AI_ENABLED")
    os.environ["AI_ENABLED"] = "0"
    try:
        with patch.object(ai_service.requests, "post") as mock_post:
            direct = ai_service.explain_forecast(fc, weather, soil)
            r = _http.post(
                f"{API_BASE_URL}/ai/explain-forecast",
                headers=_auth(_tahir_token),
                json={"forecast_id": forecast_id},
            )
            no_http = mock_post.call_count == 0
    finally:
        if prev_flag is None:
            os.environ.pop("AI_ENABLED", None)
        else:
            os.environ["AI_ENABLED"] = prev_flag

    events = _parse_sse_events(r)
    done = events[-1] if events else {}
    ok = (
        direct.get("source") == "template"
        and len(events) == 1
        and done.get("type") == "done"
        and done.get("source") == "template"
        and "standard summary" in (done.get("explanation") or "")
        and no_http
    )
    _check("TC-AI-01", "AI_ENABLED=0 returns template without HTTP call", ok, f"direct={direct.get('source')} sse_source={done.get('source')} http_calls={0 if no_http else 'NONZERO'}")


def tc_ai_02_mocked_llm_then_cached():
    """TC-AI-02: Mocked Ollama reply -> source='llm', persisted; 2nd call -> source='cached', identical text, no 2nd HTTP call."""
    _, fc = _create_crop_and_forecast(_tahir_token, crop_name="Wheat", acreage=12.5, lat=31.02, lon=71.02)
    forecast_id = fc["forecast_id"]
    canned = (
        f"Your Wheat crop across {fc['acreage']} acres is projected to yield {fc['predicted_yield_kg']} kg "
        f"around {fc['predicted_harvest_date']} with {fc['confidence_score_pct']}% confidence. "
        f"Changes in rainfall or soil moisture could shift this harvest outcome."
    )

    prev_flag = os.environ.get("AI_ENABLED")
    os.environ["AI_ENABLED"] = "1"
    try:
        with patch.object(ai_service.requests, "post", return_value=_mock_ollama_ok(canned)) as mock_post:
            r1 = _http.post(
                f"{API_BASE_URL}/ai/explain-forecast",
                headers=_auth(_tahir_token),
                json={"forecast_id": forecast_id},
            )
            r2 = _http.post(
                f"{API_BASE_URL}/ai/explain-forecast",
                headers=_auth(_tahir_token),
                json={"forecast_id": forecast_id},
            )
            call_count = mock_post.call_count
    finally:
        if prev_flag is None:
            os.environ.pop("AI_ENABLED", None)
        else:
            os.environ["AI_ENABLED"] = prev_flag

    ev1 = _parse_sse_events(r1)
    ev2 = _parse_sse_events(r2)
    d1 = ev1[-1] if ev1 else {}
    d2 = ev2[-1] if ev2 else {}

    conn = _get_db_conn()
    db_row = conn.execute(
        "SELECT explanation_text, source FROM ai_explanations WHERE forecast_id = ?",
        (forecast_id,),
    ).fetchone()
    conn.close()

    ok = (
        d1.get("type") == "done" and d1.get("source") == "llm" and d1.get("explanation") == canned
        and d2.get("type") == "done" and d2.get("source") == "cached" and d2.get("explanation") == canned
        and call_count == 1
        and db_row is not None
        and db_row["source"] == "llm"
        and db_row["explanation_text"] == canned
    )
    _check("TC-AI-02", "Mocked LLM persisted & served from cache on 2nd call", ok, f"src1={d1.get('source')} src2={d2.get('source')} http_calls={call_count}")


def tc_ai_03_ollama_down_and_timeout_fallback():
    """TC-AI-03: Mocked ConnectionError and Timeout -> 200, template text, source='template'."""
    _, fc_conn = _create_crop_and_forecast(_tahir_token, crop_name="Rice", acreage=8.0, lat=31.03, lon=71.03)
    _, fc_tout = _create_crop_and_forecast(_tahir_token, crop_name="Maize", acreage=9.0, lat=31.04, lon=71.04)

    prev_flag = os.environ.get("AI_ENABLED")
    os.environ["AI_ENABLED"] = "1"
    try:
        with patch.object(ai_service.requests, "post", side_effect=requests.exceptions.ConnectionError("Connection refused")):
            r_conn = _http.post(
                f"{API_BASE_URL}/ai/explain-forecast",
                headers=_auth(_tahir_token),
                json={"forecast_id": fc_conn["forecast_id"]},
            )
        with patch.object(ai_service.requests, "post", side_effect=requests.exceptions.Timeout("Read timed out")):
            r_tout = _http.post(
                f"{API_BASE_URL}/ai/explain-forecast",
                headers=_auth(_tahir_token),
                json={"forecast_id": fc_tout["forecast_id"]},
            )
    finally:
        if prev_flag is None:
            os.environ.pop("AI_ENABLED", None)
        else:
            os.environ["AI_ENABLED"] = prev_flag

    ev_conn = _parse_sse_events(r_conn)
    ev_tout = _parse_sse_events(r_tout)
    d_conn = ev_conn[-1] if ev_conn else {}
    d_tout = ev_tout[-1] if ev_tout else {}
    ok = (
        d_conn.get("source") == "template"
        and "standard summary" in (d_conn.get("explanation") or "")
        and d_tout.get("source") == "template"
        and "standard summary" in (d_tout.get("explanation") or "")
    )
    _check("TC-AI-03", "ConnectionError & Timeout both degrade cleanly to HTTP 200 template", ok, f"conn=({r_conn.status_code},{d_conn.get('source')}) tout=({r_tout.status_code},{d_tout.get('source')})")


def tc_ai_04_invented_number_rejected():
    """TC-AI-04: Mocked reply with invented number -> rejected by number guard, template returned."""
    _, fc = _create_crop_and_forecast(_tahir_token, crop_name="Tomato", acreage=5.0, lat=31.05, lon=71.05)
    hallucinated = (
        f"Your Tomato crop on {fc['acreage']} acres will easily yield 99999 kg "
        f"if temperatures stay near 28.5 °C."
    )

    prev_flag = os.environ.get("AI_ENABLED")
    os.environ["AI_ENABLED"] = "1"
    try:
        with patch.object(ai_service.requests, "post", return_value=_mock_ollama_ok(hallucinated)):
            r = _http.post(
                f"{API_BASE_URL}/ai/explain-forecast",
                headers=_auth(_tahir_token),
                json={"forecast_id": fc["forecast_id"]},
            )
    finally:
        if prev_flag is None:
            os.environ.pop("AI_ENABLED", None)
        else:
            os.environ["AI_ENABLED"] = prev_flag

    events = _parse_sse_events(r)
    d = events[-1] if events else {}
    ok = (
        d.get("source") == "template"
        and "99999" not in (d.get("explanation") or "")
        and "standard summary" in (d.get("explanation") or "")
    )
    _check("TC-AI-04", "Invented number rejected by output guard -> template returned", ok, f"status={r.status_code} source={d.get('source')}")


def tc_ai_05_guards():
    """TC-AI-05: Buyer -> 403, missing/non-int forecast_id -> 400, nonexistent -> 404, non-owner -> 404, unauth -> 401."""
    _, fc_b = _create_crop_and_forecast(_farmer_b_token, crop_name="Potato", acreage=6.0, lat=31.06, lon=71.06)

    r_buyer = _http.post(
        f"{API_BASE_URL}/ai/explain-forecast",
        headers=_auth(_sara_token),
        json={"forecast_id": fc_b["forecast_id"]},
    )
    r_missing = _http.post(
        f"{API_BASE_URL}/ai/explain-forecast",
        headers=_auth(_tahir_token),
        json={},
    )
    r_bad_type = _http.post(
        f"{API_BASE_URL}/ai/explain-forecast",
        headers=_auth(_tahir_token),
        json={"forecast_id": "abc"},
    )
    r_nonexist = _http.post(
        f"{API_BASE_URL}/ai/explain-forecast",
        headers=_auth(_tahir_token),
        json={"forecast_id": 999999},
    )
    r_other = _http.post(
        f"{API_BASE_URL}/ai/explain-forecast",
        headers=_auth(_tahir_token),
        json={"forecast_id": fc_b["forecast_id"]},
    )
    r_anon = _http.post(
        f"{API_BASE_URL}/ai/explain-forecast",
        json={"forecast_id": fc_b["forecast_id"]},
    )

    ok = (
        r_buyer.status_code == 403 and r_buyer.json().get("error") == "Access denied."
        and r_missing.status_code == 400 and r_missing.json().get("error") == "Forecast ID is required."
        and r_bad_type.status_code == 400 and r_bad_type.json().get("error") == "Forecast ID is required."
        and r_nonexist.status_code == 404 and r_nonexist.json().get("error") == "Listing not found."
        and r_other.status_code == 404 and r_other.json().get("error") == "Listing not found."
        and r_anon.status_code == 401
    )
    _check(
        "TC-AI-05",
        "RBAC, validation, and anti-enumeration guards",
        ok,
        f"buyer={r_buyer.status_code} missing={r_missing.status_code} bad={r_bad_type.status_code} "
        f"nonexist={r_nonexist.status_code} other={r_other.status_code} anon={r_anon.status_code}",
    )


def tc_ai_06_forecast_numbers_unchanged():
    """TC-AI-06: yield_forecasts row is byte-identical before/after explanation; no new forecast row created."""
    _, fc = _create_crop_and_forecast(_tahir_token, crop_name="Cotton", acreage=7.5, lat=31.07, lon=71.07)
    forecast_id = fc["forecast_id"]
    listing_id = fc["listing_id"]

    conn = _get_db_conn()
    before_row = dict(conn.execute("SELECT * FROM yield_forecasts WHERE id = ?", (forecast_id,)).fetchone())
    before_count = conn.execute("SELECT COUNT(*) FROM yield_forecasts WHERE listing_id = ?", (listing_id,)).fetchone()[0]
    conn.close()

    canned = f"Your Cotton on {fc['acreage']} acres is forecast at {fc['predicted_yield_kg']} kg with {fc['confidence_score_pct']}% confidence."
    prev_flag = os.environ.get("AI_ENABLED")
    os.environ["AI_ENABLED"] = "1"
    try:
        with patch.object(ai_service.requests, "post", return_value=_mock_ollama_ok(canned)):
            r = _http.post(
                f"{API_BASE_URL}/ai/explain-forecast",
                headers=_auth(_tahir_token),
                json={"forecast_id": forecast_id},
            )
    finally:
        if prev_flag is None:
            os.environ.pop("AI_ENABLED", None)
        else:
            os.environ["AI_ENABLED"] = prev_flag

    conn = _get_db_conn()
    after_row = dict(conn.execute("SELECT * FROM yield_forecasts WHERE id = ?", (forecast_id,)).fetchone())
    after_count = conn.execute("SELECT COUNT(*) FROM yield_forecasts WHERE listing_id = ?", (listing_id,)).fetchone()[0]
    conn.close()

    ok = r.status_code == 200 and before_row == after_row and before_count == 1 and after_count == 1
    _check("TC-AI-06", "Forecast numbers byte-identical and no new yield_forecasts row created", ok, f"row_identical={before_row == after_row} count_before={before_count} count_after={after_count}")


def tc_ai_07_repeat_predict_gets_fresh_explanation():
    """TC-AI-07: Repeat prediction for same listing (88% -> 94%) gets a fresh explanation, not cached 88% one."""
    listing_id, fc1 = _create_crop_and_forecast(_tahir_token, crop_name="Sugarcane", acreage=4.0, lat=31.08, lon=71.08)
    assert fc1["confidence_score_pct"] == 88

    r_pred2 = _http.post(
        f"{API_BASE_URL}/yield/predict",
        headers=_auth(_tahir_token),
        json={"listing_id": listing_id},
    )
    assert r_pred2.status_code == 200
    fc2 = r_pred2.json()["data"]
    assert fc2["confidence_score_pct"] == 94 and fc2["forecast_id"] != fc1["forecast_id"]

    exp1 = f"First forecast for Sugarcane on {fc1['acreage']} acres: {fc1['predicted_yield_kg']} kg at 88% confidence."
    exp2 = f"Updated forecast for Sugarcane on {fc2['acreage']} acres: {fc2['predicted_yield_kg']} kg at 94% confidence."

    prev_flag = os.environ.get("AI_ENABLED")
    os.environ["AI_ENABLED"] = "1"
    try:
        with patch.object(ai_service.requests, "post", side_effect=[_mock_ollama_ok(exp1), _mock_ollama_ok(exp2)]) as mock_post:
            r1 = _http.post(
                f"{API_BASE_URL}/ai/explain-forecast",
                headers=_auth(_tahir_token),
                json={"forecast_id": fc1["forecast_id"]},
            )
            r2 = _http.post(
                f"{API_BASE_URL}/ai/explain-forecast",
                headers=_auth(_tahir_token),
                json={"forecast_id": fc2["forecast_id"]},
            )
            calls = mock_post.call_count
    finally:
        if prev_flag is None:
            os.environ.pop("AI_ENABLED", None)
        else:
            os.environ["AI_ENABLED"] = prev_flag

    d1 = _parse_sse_events(r1)[-1]
    d2 = _parse_sse_events(r2)[-1]
    ok = (
        d1.get("source") == "llm" and d2.get("source") == "llm"
        and "88%" in (d1.get("explanation") or "")
        and "94%" in (d2.get("explanation") or "")
        and d1.get("explanation") != d2.get("explanation")
        and calls == 2
    )
    _check("TC-AI-07", "Repeat forecast (88% -> 94%) receives distinct fresh explanation", ok, f"fc1={fc1['forecast_id']}(88%) fc2={fc2['forecast_id']}(94%) http_calls={calls}")


def tc_ai_08_prompt_pinning():
    """TC-AI-08: Exact prompt sent to Ollama /api/chat contains forecast numbers & pinned system instruction."""
    _, fc = _create_crop_and_forecast(_tahir_token, crop_name="Wheat", acreage=11.0, lat=31.09, lon=71.09)
    canned = f"Your Wheat on {fc['acreage']} acres is forecast at {fc['predicted_yield_kg']} kg."
    weather = {"temperature_c": 28.5, "relative_humidity_pct": 55.0, "cumulative_precipitation_14d_mm": 12.4}
    soil = {"topsoil_moisture_vol_pct": 24.5, "soil_ph": 7.4}

    prev_flag = os.environ.get("AI_ENABLED")
    os.environ["AI_ENABLED"] = "1"
    captured_sync: dict = {}
    captured_stream: dict = {}
    try:
        def _cap_sync(url, json=None, timeout=None, **kwargs):
            captured_sync["url"] = url
            captured_sync["json"] = json
            return _mock_ollama_ok(canned)

        def _cap_stream(url, json=None, timeout=None, **kwargs):
            captured_stream["url"] = url
            captured_stream["json"] = json
            return _mock_ollama_ok(canned)

        with patch.object(ai_service.requests, "post", side_effect=_cap_sync):
            sync_res = ai_service.explain_forecast(fc, weather, soil)

        with patch.object(ai_service.requests, "post", side_effect=_cap_stream):
            r = _http.post(
                f"{API_BASE_URL}/ai/explain-forecast",
                headers=_auth(_tahir_token),
                json={"forecast_id": fc["forecast_id"]},
            )
    finally:
        if prev_flag is None:
            os.environ.pop("AI_ENABLED", None)
        else:
            os.environ["AI_ENABLED"] = prev_flag

    def _valid_req(cap: dict, expect_stream: bool) -> bool:
        req_json = cap.get("json") or {}
        msgs = req_json.get("messages") or []
        sys_msg = msgs[0].get("content", "") if len(msgs) > 0 else ""
        usr_msg = msgs[1].get("content", "") if len(msgs) > 1 else ""
        opts = req_json.get("options") or {}
        return (
            str(cap.get("url", "")).endswith("/api/chat")
            and "Use ONLY the numbers given" in sys_msg
            and str(fc["crop_name"]) in usr_msg
            and str(fc["acreage"]) in usr_msg
            and str(fc["predicted_yield_kg"]) in usr_msg
            and str(fc["confidence_score_pct"]) in usr_msg
            and str(fc["predicted_harvest_date"]) in usr_msg
            and str(fc["environmental_index"]) in usr_msg
            and "28.5" in usr_msg
            and "24.5" in usr_msg
            and "7.4" in usr_msg
            and opts == {"temperature": 0.3, "num_predict": 150}
            and req_json.get("stream") is expect_stream
        )

    ok = (
        sync_res.get("source") == "llm"
        and r.status_code == 200
        and _valid_req(captured_sync, expect_stream=False)
        and _valid_req(captured_stream, expect_stream=True)
    )
    _check("TC-AI-08", "Pinned system instruction, telemetry/forecast numbers & options verified (sync & stream)", ok, f"url={captured_stream.get('url')}")


def tc_ai_09_14_day_window_passes_guard():
    """TC-AI-09: A reply containing '14 days' passes the number guard (14-day prompt window whitelist)."""
    _, fc = _create_crop_and_forecast(_tahir_token, crop_name="Tomato", acreage=5.0, lat=31.10, lon=71.10)
    reply_14d = (
        f"Your Tomato crop on {fc['acreage']} acres is forecast at {fc['predicted_yield_kg']} kg "
        f"with {fc['confidence_score_pct']}% confidence. Rainfall over the past 14 days was 12.4 mm."
    )
    weather = {"temperature_c": 28.5, "relative_humidity_pct": 55.0, "cumulative_precipitation_14d_mm": 12.4}
    soil = {"topsoil_moisture_vol_pct": 24.5, "soil_ph": 7.4}

    prev_flag = os.environ.get("AI_ENABLED")
    os.environ["AI_ENABLED"] = "1"
    try:
        with patch.object(ai_service.requests, "post", return_value=_mock_ollama_ok(reply_14d)):
            direct = ai_service.explain_forecast(fc, weather, soil)
        with patch.object(ai_service.requests, "post", return_value=_mock_ollama_ok(reply_14d)):
            r = _http.post(
                f"{API_BASE_URL}/ai/explain-forecast",
                headers=_auth(_tahir_token),
                json={"forecast_id": fc["forecast_id"]},
            )
    finally:
        if prev_flag is None:
            os.environ.pop("AI_ENABLED", None)
        else:
            os.environ["AI_ENABLED"] = prev_flag

    done = _parse_sse_events(r)[-1]
    ok = (
        direct.get("source") == "llm"
        and done.get("source") == "llm"
        and "14 days" in (done.get("explanation") or "")
    )
    _check("TC-AI-09", "Reply containing '14 days' passes number guard", ok, f"direct={direct.get('source')} sse_source={done.get('source')}")


def tc_ai_10_sse_stream_assembles_chunks_and_persists():
    """TC-AI-10: Mocked NDJSON stream -> SSE chunk events assemble in order; final done has source='llm' & persisted."""
    _, fc = _create_crop_and_forecast(_tahir_token, crop_name="Wheat", acreage=10.0, lat=31.12, lon=71.12)
    forecast_id = fc["forecast_id"]
    pieces = [
        f"Your Wheat crop on {fc['acreage']} acres ",
        f"is forecast to yield {fc['predicted_yield_kg']} kg ",
        f"with {fc['confidence_score_pct']}% confidence. ",
        "Conditions look favorable for steady growth.",
    ]
    expected_full = "".join(pieces)

    prev_flag = os.environ.get("AI_ENABLED")
    os.environ["AI_ENABLED"] = "1"
    try:
        with patch.object(ai_service.requests, "post", return_value=_mock_ollama_stream(pieces)):
            r = _http.post(
                f"{API_BASE_URL}/ai/explain-forecast",
                headers=_auth(_tahir_token),
                json={"forecast_id": forecast_id},
            )
    finally:
        if prev_flag is None:
            os.environ.pop("AI_ENABLED", None)
        else:
            os.environ["AI_ENABLED"] = prev_flag

    events = _parse_sse_events(r)
    chunk_texts = [ev["text"] for ev in events if ev.get("type") == "chunk"]
    done_events = [ev for ev in events if ev.get("type") == "done"]

    conn = _get_db_conn()
    db_row = conn.execute(
        "SELECT explanation_text, source FROM ai_explanations WHERE forecast_id = ?",
        (forecast_id,),
    ).fetchone()
    conn.close()

    ok = (
        len(chunk_texts) == len(pieces)
        and "".join(chunk_texts) == expected_full
        and len(done_events) == 1
        and events[-1].get("type") == "done"
        and done_events[0].get("source") == "llm"
        and done_events[0].get("explanation") == expected_full
        and db_row is not None
        and db_row["source"] == "llm"
        and db_row["explanation_text"] == expected_full
    )
    _check("TC-AI-10", "NDJSON stream yields ordered SSE chunks, done='llm', and persists full text", ok, f"chunks={len(chunk_texts)} done_src={done_events[0].get('source') if done_events else None}")


def tc_ai_11_stream_invented_number_rejected_template_persisted():
    """TC-AI-11: Stream containing invented number (100% vs 94%) -> done has source='template'; template (not draft) persisted."""
    listing_id, fc_88 = _create_crop_and_forecast(_tahir_token, crop_name="Tomato", acreage=5.0, lat=31.13, lon=71.13)
    assert fc_88["confidence_score_pct"] == 88
    r_94 = _http.post(
        f"{API_BASE_URL}/yield/predict",
        headers=_auth(_tahir_token),
        json={"listing_id": listing_id},
    )
    assert r_94.status_code == 200
    fc_94 = r_94.json()["data"]
    assert fc_94["confidence_score_pct"] == 94

    bad_pieces = [
        f"Your Tomato crop on {fc_94['acreage']} acres is forecast at {fc_94['predicted_yield_kg']} kg ",
        "with 100% confidence.",
    ]

    prev_flag = os.environ.get("AI_ENABLED")
    os.environ["AI_ENABLED"] = "1"
    try:
        with patch.object(ai_service.requests, "post", return_value=_mock_ollama_stream(bad_pieces)):
            r = _http.post(
                f"{API_BASE_URL}/ai/explain-forecast",
                headers=_auth(_tahir_token),
                json={"forecast_id": fc_94["forecast_id"]},
            )
    finally:
        if prev_flag is None:
            os.environ.pop("AI_ENABLED", None)
        else:
            os.environ["AI_ENABLED"] = prev_flag

    events = _parse_sse_events(r)
    done = events[-1]

    conn = _get_db_conn()
    db_row = conn.execute(
        "SELECT explanation_text, source FROM ai_explanations WHERE forecast_id = ?",
        (fc_94["forecast_id"],),
    ).fetchone()
    conn.close()

    ok = (
        done.get("type") == "done"
        and done.get("source") == "template"
        and "100%" not in (done.get("explanation") or "")
        and "standard summary" in (done.get("explanation") or "")
        and db_row is not None
        and db_row["source"] == "template"
        and db_row["explanation_text"] == done.get("explanation")
    )
    _check("TC-AI-11", "Streamed hallucination (100% vs 94%) rejected; template sent & persisted", ok, f"done_src={done.get('source')} db_src={db_row['source'] if db_row else None}")


def tc_ai_12_stream_midway_error_falls_back_to_template():
    """TC-AI-12: Mocked stream raising mid-way after chunks -> final done has source='template'."""
    _, fc = _create_crop_and_forecast(_tahir_token, crop_name="Rice", acreage=6.0, lat=31.14, lon=71.14)
    pieces = [
        f"Your Rice crop on {fc['acreage']} acres ",
        "started well, and ",
        "never reaches this third piece",
    ]

    prev_flag = os.environ.get("AI_ENABLED")
    os.environ["AI_ENABLED"] = "1"
    try:
        with patch.object(ai_service.requests, "post", return_value=_mock_ollama_stream(pieces, fail_after=2)):
            r = _http.post(
                f"{API_BASE_URL}/ai/explain-forecast",
                headers=_auth(_tahir_token),
                json={"forecast_id": fc["forecast_id"]},
            )
    finally:
        if prev_flag is None:
            os.environ.pop("AI_ENABLED", None)
        else:
            os.environ["AI_ENABLED"] = prev_flag

    events = _parse_sse_events(r)
    chunks = [ev for ev in events if ev.get("type") == "chunk"]
    done = events[-1]
    ok = (
        len(chunks) == 2
        and done.get("type") == "done"
        and done.get("source") == "template"
        and "standard summary" in (done.get("explanation") or "")
    )
    _check("TC-AI-12", "Mid-stream Ollama drop after chunks recovers with done source='template'", ok, f"chunks_before_drop={len(chunks)} done_src={done.get('source')}")


def tc_ai_13_cache_hit_single_done_event_no_ollama():
    """TC-AI-13: Cache hit -> single done event with source='cached', zero chunks, no Ollama call."""
    _, fc = _create_crop_and_forecast(_tahir_token, crop_name="Maize", acreage=7.0, lat=31.16, lon=71.16)
    stored_text = f"Saved Maize summary for {fc['acreage']} acres at {fc['predicted_yield_kg']} kg."
    conn = _get_db_conn()
    conn.execute(
        "INSERT INTO ai_explanations (forecast_id, explanation_text, source) VALUES (?, ?, 'llm')",
        (fc["forecast_id"], stored_text),
    )
    conn.commit()
    conn.close()

    prev_flag = os.environ.get("AI_ENABLED")
    os.environ["AI_ENABLED"] = "1"
    try:
        with patch.object(ai_service.requests, "post") as mock_post:
            r = _http.post(
                f"{API_BASE_URL}/ai/explain-forecast",
                headers=_auth(_tahir_token),
                json={"forecast_id": fc["forecast_id"]},
            )
            calls = mock_post.call_count
    finally:
        if prev_flag is None:
            os.environ.pop("AI_ENABLED", None)
        else:
            os.environ["AI_ENABLED"] = prev_flag

    events = _parse_sse_events(r)
    ok = (
        len(events) == 1
        and events[0].get("type") == "done"
        and events[0].get("source") == "cached"
        and events[0].get("explanation") == stored_text
        and calls == 0
    )
    _check("TC-AI-13", "Cache hit emits single SSE done='cached' event with 0 HTTP calls", ok, f"events={len(events)} src={events[0].get('source')} calls={calls}")


def tc_ai_14_flag_off_single_done_event_no_http():
    """TC-AI-14: AI_ENABLED=0 -> single done SSE event with source='template', zero chunks, no HTTP call."""
    _, fc = _create_crop_and_forecast(_tahir_token, crop_name="Potato", acreage=4.5, lat=31.17, lon=71.17)

    prev_flag = os.environ.get("AI_ENABLED")
    os.environ["AI_ENABLED"] = "0"
    try:
        with patch.object(ai_service.requests, "post") as mock_post:
            r = _http.post(
                f"{API_BASE_URL}/ai/explain-forecast",
                headers=_auth(_tahir_token),
                json={"forecast_id": fc["forecast_id"]},
            )
            calls = mock_post.call_count
    finally:
        if prev_flag is None:
            os.environ.pop("AI_ENABLED", None)
        else:
            os.environ["AI_ENABLED"] = prev_flag

    events = _parse_sse_events(r)
    ok = (
        len(events) == 1
        and events[0].get("type") == "done"
        and events[0].get("source") == "template"
        and "standard summary" in (events[0].get("explanation") or "")
        and calls == 0
    )
    _check("TC-AI-14", "AI_ENABLED=0 emits single SSE done='template' event with 0 HTTP calls", ok, f"events={len(events)} src={events[0].get('source')} calls={calls}")


# ===========================================================================
# TEARDOWN & BASELINE RESTORATION
# ===========================================================================

def _teardown_baseline() -> None:
    """Restore database state cleanly (deleting ai_explanations before yield_forecasts)."""
    conn = _get_db_conn()
    cursor = conn.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys = OFF;")
        cursor.execute("DELETE FROM ai_explanations;")
        cursor.execute("DELETE FROM yield_forecasts;")
        cursor.execute("DELETE FROM telemetry_cache;")
        cursor.execute("DELETE FROM listings WHERE id > 4;")
        if _farmer_b_username:
            cursor.execute(
                "DELETE FROM farmers WHERE user_id IN (SELECT id FROM users WHERE username = ?);",
                (_farmer_b_username,),
            )
            cursor.execute("DELETE FROM users WHERE username = ?;", (_farmer_b_username,))
        cursor.execute("PRAGMA foreign_keys = ON;")
        conn.commit()
    except Exception as exc:
        print(f"[WARN] Teardown baseline exception: {exc}")
    finally:
        conn.close()


def main() -> None:
    print("=" * 65)
    print("  AGRI-GRID  AI Forecast Explainer Verification Suite")
    print("=" * 65)

    _ensure_server_running()
    _init_tokens()

    tests = [
        tc_ai_01_flag_off_returns_template_no_http,
        tc_ai_02_mocked_llm_then_cached,
        tc_ai_03_ollama_down_and_timeout_fallback,
        tc_ai_04_invented_number_rejected,
        tc_ai_05_guards,
        tc_ai_06_forecast_numbers_unchanged,
        tc_ai_07_repeat_predict_gets_fresh_explanation,
        tc_ai_08_prompt_pinning,
        tc_ai_09_14_day_window_passes_guard,
        tc_ai_10_sse_stream_assembles_chunks_and_persists,
        tc_ai_11_stream_invented_number_rejected_template_persisted,
        tc_ai_12_stream_midway_error_falls_back_to_template,
        tc_ai_13_cache_hit_single_done_event_no_ollama,
        tc_ai_14_flag_off_single_done_event_no_http,
    ]

    try:
        for fn in tests:
            try:
                fn()
            except Exception as exc:
                _fail(fn.__name__, f"Unexpected exception: {exc}")
    finally:
        _teardown_baseline()

    passed = sum(1 for r in RESULTS if r["status"] == "PASS")
    failed = sum(1 for r in RESULTS if r["status"] == "FAIL")
    total = len(RESULTS)

    print()
    print("=" * 65)
    print(f"  RESULTS: {passed}/{total} passed  |  {failed} failed")
    print("=" * 65)

    if failed:
        sys.exit(1)
    print("\n  All tests passed. AI Forecast Explainer verified.")
    sys.exit(0)


if __name__ == "__main__":
    main()
