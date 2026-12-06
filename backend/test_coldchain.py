"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    test_coldchain.py
Module:  Cold-Chain Temperature Monitoring Verification Suite (Inc-3 Phase 3 V&V)
Version: 1.0  (Increment 3 — Phase 3)
Source:  AG-PLAN-INC3-001 v1.0 APPROVED (§4.2, §6.2, §6.5, §10.2)
         Increment 3 API Contracts Delta (§2.5, §4.1–§4.2)

Test Coverage (7 Tests)
-----------------------
  TC-CCL-01  POST/GET /temperature — Empty summary then log pickup reading (201, persisted)
  TC-CCL-02  POST /temperature     — Validation guards: out-of-range, non-numeric, bool, bad checkpoint (400)
  TC-CCL-03  POST/GET /temperature — Non-assigned transporter (404), unclaimed order (404), RBAC (403/401)
  TC-CCL-04  POST/GET /temperature — Breach detection above max_temperature_celsius propagates to summaries
  TC-CCL-05  POST/GET /temperature — At-or-below max boundary readings keep breach=false
  TC-CCL-06  GET /temperature      — Multi-reading summary aggregates count, min_c, max_c, last_c, last_recorded_at
  TC-CCL-07  POST /temperature     — FR-CCL-001 delivery-checkpoint guard (400 pre-deliver, 0 rows; 201 post-deliver)

Usage
-----
  python backend/test_coldchain.py
"""

from __future__ import annotations

import os
import sqlite3
import sys
import threading
import time
from datetime import date, timedelta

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
from auth import hash_password  # noqa: E402

# ---------------------------------------------------------------------------
# Server configuration (isolated port 5006 — never attaches to port 5000)
# ---------------------------------------------------------------------------
TEST_HOST = os.environ.get("AGRIGRID_TEST_HOST", "127.0.0.1")
TEST_PORT = int(os.environ.get("AGRIGRID_TEST_PORT", "5006"))
API_BASE_URL = os.environ.get("API_BASE_URL", f"http://{TEST_HOST}:{TEST_PORT}/api")

DB_PATH = os.environ.get(
    "AGRIGRID_DB_PATH",
    os.path.join(SCRIPT_DIR, "database", "agrigrid.db"),
)

# ---------------------------------------------------------------------------
# Shared test state
# ---------------------------------------------------------------------------
RESULTS: list[dict] = []
RUN_TS = int(time.time())

TODAY = date.today()
PLANT_DATE = (TODAY - timedelta(days=30)).isoformat()
HARVEST_DATE = (TODAY + timedelta(days=90)).isoformat()

_sara_token: str = ""
_tahir_token: str = ""
_trans_a_token: str = ""
_trans_b_token: str = ""
_other_buyer_token: str = ""
_agro_token: str = ""

_primary_order_id: int = 0
_primary_delivery_id: int = 0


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
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _probe_server(url: str, timeout: float = 12.0) -> bool:
    start = time.time()
    while time.time() - start < timeout:
        try:
            r = requests.get(f"{url}/auth/me", timeout=1.0)
            if r.status_code == 401:
                return True
        except Exception:
            time.sleep(0.25)
    return False


def _ensure_server_running() -> None:
    global API_BASE_URL
    if _probe_server(API_BASE_URL, timeout=1.0):
        print(f"[BOOT] Target server already active on {API_BASE_URL}")
        return

    print(f"[BOOT] Starting dedicated cold-chain test server on http://{TEST_HOST}:{TEST_PORT} ...")
    app = create_app()
    server_thread = threading.Thread(
        target=lambda: app.run(host=TEST_HOST, port=TEST_PORT, debug=False, use_reloader=False),
        daemon=True,
    )
    server_thread.start()

    API_BASE_URL = f"http://{TEST_HOST}:{TEST_PORT}/api"
    if not _probe_server(API_BASE_URL, timeout=15.0):
        print(f"[FATAL] Could not connect to test server on {API_BASE_URL}")
        sys.exit(1)
    print(f"[BOOT] Server ready at {API_BASE_URL}\n")


_comp_token: str = ""
_tr_seq: int = 0


def _provision_and_login_operator(username: str, role: str, password: str = "TestPass1!") -> str:
    """Provision an operator-managed user directly in SQLite and log in via API."""
    conn = _get_db_conn()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            (username, hash_password(password), role),
        )
        conn.commit()
    finally:
        conn.close()
    r_login = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": username, "password": password},
    )
    return r_login.json()["token"]


def _register_and_login(username: str, role: str, **extra) -> str:
    global _tr_seq
    payload = {"username": username, "password": "TestPass1!", "role": role, **extra}
    if role == "transporter":
        _tr_seq += 1
        payload.setdefault("full_name", f"ColdChain Driver {_tr_seq}")
        payload.setdefault("phone", f"032{_tr_seq}{RUN_TS % 10000000:07d}")
        payload.setdefault("cnic", f"3540{_tr_seq}{RUN_TS % 100000000:08d}")
        payload.setdefault("vehicle_type", "Truck")
        payload.setdefault("vehicle_plate", f"CCL-{100 + _tr_seq}")
    r_reg = requests.post(f"{API_BASE_URL}/auth/register", json=payload)
    if role == "transporter" and _comp_token:
        tr_id = r_reg.json()["user"]["transporter_id"]
        requests.post(
            f"{API_BASE_URL}/compliance/verifications/{tr_id}/approve",
            headers=_auth(_comp_token),
        )
    r_login = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": username, "password": "TestPass1!"},
    )
    return r_login.json()["token"]


def _create_in_transit_order(
    transporter_token: str,
    crop_name: str = "Wheat",
    max_temp: float = 6.0,
) -> tuple[int, int]:
    """Create a funded order, claim it, and confirm pickup so it is In_Transit."""
    r_crop = requests.post(
        f"{API_BASE_URL}/crops",
        headers=_auth(_tahir_token),
        json={
            "crop_name": crop_name,
            "planting_date": PLANT_DATE,
            "estimated_harvest_date": HARVEST_DATE,
            "acreage": 2.0,
            "gps_latitude": 30.3753,
            "gps_longitude": 69.3451,
            "quantity_kg": 200.0,
        },
    )
    listing_id = int(r_crop.json()["data"]["listing_id"])
    requests.put(
        f"{API_BASE_URL}/crops/{listing_id}",
        headers=_auth(_tahir_token),
        json={"asking_price_per_kg": 25.0},
    )
    r_ord = requests.post(
        f"{API_BASE_URL}/orders",
        headers=_auth(_sara_token),
        json={
            "listing_id": listing_id,
            "ordered_quantity_kg": 200.0,
            "destination_warehouse": "Metro Central Hub, Lahore",
            "max_temperature_celsius": max_temp,
        },
    )
    order_id = int(r_ord.json()["data"]["order_id"])
    r_claim = requests.post(
        f"{API_BASE_URL}/logistics/orders/{order_id}/claim",
        headers=_auth(transporter_token),
    )
    delivery_id = int(r_claim.json()["data"]["delivery_id"])
    requests.post(
        f"{API_BASE_URL}/logistics/orders/{order_id}/pickup",
        headers=_auth(transporter_token),
    )
    return order_id, delivery_id


def _bootstrap_accounts() -> None:
    global _sara_token, _tahir_token, _trans_a_token, _trans_b_token
    global _other_buyer_token, _agro_token

    _sara_token = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": "sara_buyer", "password": "BuyerPass1"},
    ).json()["token"]
    _tahir_token = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": "tahir_farmer", "password": "FarmSecure1"},
    ).json()["token"]

    conn = _get_db_conn()
    try:
        conn.execute("UPDATE buyer_wallets SET balance_pkr = 500000.00 WHERE buyer_id = 1")
        conn.execute("UPDATE farmer_wallets SET balance_pkr = 0.00 WHERE farmer_id = 1")
        conn.commit()
    finally:
        conn.close()

    global _comp_token
    _comp_token = _provision_and_login_operator(f"ccl_comp_{RUN_TS}", "compliance_officer")
    _trans_a_token = _register_and_login(f"ccl_trans_a_{RUN_TS}", "transporter")
    _trans_b_token = _register_and_login(f"ccl_trans_b_{RUN_TS}", "transporter")
    _other_buyer_token = _register_and_login(
        f"ccl_other_b_{RUN_TS}",
        "buyer",
        company_name="Cold Buyer Co",
        contact_phone="+92-300-5554433",
        warehouse_address="Cold Storage Hub, Faisalabad",
    )
    _agro_token = _provision_and_login_operator(f"ccl_agro_{RUN_TS}", "agronomist")


# ---------------------------------------------------------------------------
# TC-CCL-01 .. TC-CCL-07 (AG-PLAN-INC3-001 §10.2)
# ---------------------------------------------------------------------------
def tc_ccl_01_log_pickup_reading() -> None:
    """Empty summary starts at count=0/breach=False; logging at pickup returns 201 and persists."""
    global _primary_order_id, _primary_delivery_id

    _primary_order_id, _primary_delivery_id = _create_in_transit_order(
        _trans_a_token, crop_name="Tomato", max_temp=6.0
    )

    r_empty = requests.get(
        f"{API_BASE_URL}/logistics/orders/{_primary_order_id}/temperature",
        headers=_auth(_trans_a_token),
    )
    empty_data = r_empty.json().get("data", {})
    empty_ok = (
        r_empty.status_code == 200
        and empty_data.get("reading_count") == 0
        and empty_data.get("min_c") is None
        and empty_data.get("max_c") is None
        and empty_data.get("last_c") is None
        and empty_data.get("last_recorded_at") is None
        and empty_data.get("breach") is False
        and empty_data.get("readings") == []
    )

    r_post = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_primary_order_id}/temperature",
        headers=_auth(_trans_a_token),
        json={"temperature_c": 4.8, "checkpoint": "pickup"},
    )
    post_body = r_post.json()
    post_data = post_body.get("data", {})

    conn = _get_db_conn()
    try:
        row = conn.execute(
            "SELECT id, temperature_c, checkpoint, recorded_at FROM temperature_readings WHERE delivery_id = ?",
            (_primary_delivery_id,),
        ).fetchone()
    finally:
        conn.close()

    post_ok = (
        r_post.status_code == 201
        and post_body.get("success") is True
        and post_data.get("temperature_c") == 4.8
        and post_data.get("checkpoint") == "pickup"
        and post_data.get("breach") is False
        and bool(post_data.get("recorded_at"))
        and row is not None
        and row["id"] == post_data.get("reading_id")
        and row["checkpoint"] == "pickup"
        and float(row["temperature_c"]) == 4.8
        and row["recorded_at"] == post_data.get("recorded_at")
    )
    _check(
        "TC-CCL-01",
        "Empty summary (0/false) and pickup temperature reading logged (201, persisted)",
        empty_ok and post_ok,
        f"empty_ok={empty_ok} status={r_post.status_code} reading_id={post_data.get('reading_id')}",
    )


def tc_ccl_02_validation_guards() -> None:
    """Out-of-range (<-25 or >30), non-numeric/bool temperature, and invalid checkpoint rejected 400."""
    temp_err = "Temperature must be between -25 and 30 degrees Celsius."
    chk_err = "Checkpoint must be pickup, mid_route, or delivery."

    bad_temp_payloads = [
        {"temperature_c": -25.1, "checkpoint": "mid_route"},
        {"temperature_c": 30.1, "checkpoint": "mid_route"},
        {"temperature_c": "warm", "checkpoint": "mid_route"},
        {"temperature_c": True, "checkpoint": "mid_route"},
        {"checkpoint": "mid_route"},
    ]
    bad_temps_ok = all(
        (lambda r: r.status_code == 400 and r.json().get("error") == temp_err)(
            requests.post(
                f"{API_BASE_URL}/logistics/orders/{_primary_order_id}/temperature",
                headers=_auth(_trans_a_token),
                json=payload,
            )
        )
        for payload in bad_temp_payloads
    )

    bad_chk_payloads = [
        {"temperature_c": 5.0, "checkpoint": "warehouse"},
        {"temperature_c": 5.0, "checkpoint": ""},
        {"temperature_c": 5.0},
    ]
    bad_chks_ok = all(
        (lambda r: r.status_code == 400 and r.json().get("error") == chk_err)(
            requests.post(
                f"{API_BASE_URL}/logistics/orders/{_primary_order_id}/temperature",
                headers=_auth(_trans_a_token),
                json=payload,
            )
        )
        for payload in bad_chk_payloads
    )

    conn = _get_db_conn()
    count = conn.execute(
        "SELECT COUNT(*) FROM temperature_readings WHERE delivery_id = ?",
        (_primary_delivery_id,),
    ).fetchone()[0]
    conn.close()

    _check(
        "TC-CCL-02",
        "Out-of-range (-25.1/30.1), non-numeric/bool, and bad checkpoint rejected with 400",
        bad_temps_ok and bad_chks_ok and count == 1,
        f"bad_temps_ok={bad_temps_ok} bad_chks_ok={bad_chks_ok} db_count={count}",
    )


def tc_ccl_03_ownership_and_rbac_guards() -> None:
    """Non-assigned transporter (404), unclaimed order (404), and role/anon RBAC (403/401)."""
    # 1. Non-assigned transporter POSTing on assigned order -> 404
    r_other_post = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_primary_order_id}/temperature",
        headers=_auth(_trans_b_token),
        json={"temperature_c": 5.0, "checkpoint": "mid_route"},
    )
    other_post_404 = (
        r_other_post.status_code == 404
        and r_other_post.json().get("error") == "Order not found."
    )

    # 2. Order with no delivery row -> 404 on both POST and GET
    r_crop = requests.post(
        f"{API_BASE_URL}/crops",
        headers=_auth(_tahir_token),
        json={
            "crop_name": "Potato",
            "planting_date": PLANT_DATE,
            "estimated_harvest_date": HARVEST_DATE,
            "acreage": 1.0,
            "gps_latitude": 30.3753,
            "gps_longitude": 69.3451,
            "quantity_kg": 100.0,
        },
    )
    lid = r_crop.json()["data"]["listing_id"]
    requests.put(
        f"{API_BASE_URL}/crops/{lid}",
        headers=_auth(_tahir_token),
        json={"asking_price_per_kg": 20.0},
    )
    unclaimed_id = requests.post(
        f"{API_BASE_URL}/orders",
        headers=_auth(_sara_token),
        json={
            "listing_id": lid,
            "ordered_quantity_kg": 100.0,
            "destination_warehouse": "Metro Central Hub, Lahore",
            "max_temperature_celsius": 8.0,
        },
    ).json()["data"]["order_id"]

    r_unclaimed_post = requests.post(
        f"{API_BASE_URL}/logistics/orders/{unclaimed_id}/temperature",
        headers=_auth(_trans_a_token),
        json={"temperature_c": 5.0, "checkpoint": "pickup"},
    )
    r_unclaimed_get = requests.get(
        f"{API_BASE_URL}/logistics/orders/{unclaimed_id}/temperature",
        headers=_auth(_trans_a_token),
    )
    unclaimed_404 = (
        r_unclaimed_post.status_code == 404
        and r_unclaimed_post.json().get("error") == "Order not found."
        and r_unclaimed_get.status_code == 404
        and r_unclaimed_get.json().get("error") == "Order not found."
    )

    # 3. Non-assigned transporter / non-party buyer GET -> 404; wrong role -> 403; anon -> 401
    r_other_get = requests.get(
        f"{API_BASE_URL}/logistics/orders/{_primary_order_id}/temperature",
        headers=_auth(_trans_b_token),
    )
    r_non_party_get = requests.get(
        f"{API_BASE_URL}/logistics/orders/{_primary_order_id}/temperature",
        headers=_auth(_other_buyer_token),
    )
    r_buyer_post = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_primary_order_id}/temperature",
        headers=_auth(_sara_token),
        json={"temperature_c": 5.0, "checkpoint": "mid_route"},
    )
    r_agro_get = requests.get(
        f"{API_BASE_URL}/logistics/orders/{_primary_order_id}/temperature",
        headers=_auth(_agro_token),
    )
    r_anon = requests.get(
        f"{API_BASE_URL}/logistics/orders/{_primary_order_id}/temperature"
    )

    guards_ok = (
        r_other_get.status_code == 404
        and r_non_party_get.status_code == 404
        and r_buyer_post.status_code == 403
        and r_buyer_post.json().get("error") == "Access denied."
        and r_agro_get.status_code == 403
        and r_agro_get.json().get("error") == "Access denied."
        and r_anon.status_code == 401
    )

    _check(
        "TC-CCL-03",
        "Non-assigned transporter & unclaimed order return 404; role/anon RBAC enforced",
        other_post_404 and unclaimed_404 and guards_ok,
        f"other_post={r_other_post.status_code} unclaimed=({r_unclaimed_post.status_code},{r_unclaimed_get.status_code}) guards={guards_ok}",
    )


def tc_ccl_04_breach_detection_above_max() -> None:
    """Reading above max_temperature_celsius returns breach=True and propagates to summaries."""
    r_breach = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_primary_order_id}/temperature",
        headers=_auth(_trans_a_token),
        json={"temperature_c": 7.8, "checkpoint": "mid_route"},
    )
    post_breach = r_breach.status_code == 201 and r_breach.json().get("data", {}).get("breach") is True

    # Verify temperature summary (transporter, party buyer, party farmer)
    r_sum_b = requests.get(
        f"{API_BASE_URL}/logistics/orders/{_primary_order_id}/temperature",
        headers=_auth(_sara_token),
    )
    r_sum_f = requests.get(
        f"{API_BASE_URL}/logistics/orders/{_primary_order_id}/temperature",
        headers=_auth(_tahir_token),
    )
    sum_ok = (
        r_sum_b.status_code == 200
        and r_sum_b.json().get("data", {}).get("breach") is True
        and r_sum_f.status_code == 200
        and r_sum_f.json().get("data", {}).get("breach") is True
    )

    # Verify delivery detail & assigned summary reflect breach=True
    r_det = requests.get(
        f"{API_BASE_URL}/logistics/orders/{_primary_order_id}",
        headers=_auth(_sara_token),
    )
    det_breach = r_det.json().get("data", {}).get("temperature_summary", {}).get("breach") is True

    _check(
        "TC-CCL-04",
        "Reading above max_temperature_celsius sets breach=True on reading & summaries",
        post_breach and sum_ok and det_breach,
        f"post_breach={post_breach} sum_ok={sum_ok} det_breach={det_breach}",
    )


def tc_ccl_05_no_breach_at_or_below_max() -> None:
    """Readings strictly at or below max_temperature_celsius maintain breach=False."""
    order_id, _ = _create_in_transit_order(_trans_a_token, crop_name="Rice", max_temp=6.0)

    r1 = requests.post(
        f"{API_BASE_URL}/logistics/orders/{order_id}/temperature",
        headers=_auth(_trans_a_token),
        json={"temperature_c": 4.5, "checkpoint": "pickup"},
    )
    # Exact boundary equality (6.0 <= 6.0) -> NOT a breach
    r2 = requests.post(
        f"{API_BASE_URL}/logistics/orders/{order_id}/temperature",
        headers=_auth(_trans_a_token),
        json={"temperature_c": 6.0, "checkpoint": "mid_route"},
    )
    r_sum = requests.get(
        f"{API_BASE_URL}/logistics/orders/{order_id}/temperature",
        headers=_auth(_sara_token),
    )
    sum_data = r_sum.json().get("data", {})

    ok = (
        r1.status_code == 201
        and r1.json()["data"]["breach"] is False
        and r2.status_code == 201
        and r2.json()["data"]["breach"] is False
        and r_sum.status_code == 200
        and sum_data.get("reading_count") == 2
        and sum_data.get("breach") is False
    )
    _check(
        "TC-CCL-05",
        "All readings at or below max_temperature_celsius keep breach=False",
        ok,
        f"r1_breach={r1.json()['data']['breach']} r2_breach={r2.json()['data']['breach']} sum_breach={sum_data.get('breach')}",
    )


def tc_ccl_06_summary_three_readings() -> None:
    """Summary across three readings accurately computes count, min_c, max_c, last_c, last_recorded_at."""
    # Deliver _primary_order_id and log third reading (delivery checkpoint: 5.4°C)
    requests.post(
        f"{API_BASE_URL}/logistics/orders/{_primary_order_id}/deliver",
        headers=_auth(_trans_a_token),
        json={},
    )
    r3 = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_primary_order_id}/temperature",
        headers=_auth(_trans_a_token),
        json={"temperature_c": 5.4, "checkpoint": "delivery"},
    )
    r3_ts = r3.json().get("data", {}).get("recorded_at")

    r_sum = requests.get(
        f"{API_BASE_URL}/logistics/orders/{_primary_order_id}/temperature",
        headers=_auth(_trans_a_token),
    )
    data = r_sum.json().get("data", {})
    readings = data.get("readings", [])

    ok = (
        r3.status_code == 201
        and r_sum.status_code == 200
        and data.get("order_id") == _primary_order_id
        and data.get("max_temperature_celsius") == 6.0
        and data.get("reading_count") == 3
        and data.get("min_c") == 4.8
        and data.get("max_c") == 7.8
        and data.get("last_c") == 5.4
        and data.get("last_recorded_at") == r3_ts
        and data.get("breach") is True
        and len(readings) == 3
        and [r["checkpoint"] for r in readings] == ["pickup", "mid_route", "delivery"]
    )
    _check(
        "TC-CCL-06",
        "Summary across 3 readings reports exact count=3, min=4.8, max=7.8, last=5.4, last_recorded_at",
        ok,
        f"count={data.get('reading_count')} min={data.get('min_c')} max={data.get('max_c')} last={data.get('last_c')}",
    )


def tc_ccl_07_delivery_checkpoint_timing_guard() -> None:
    """FR-CCL-001: 'delivery' checkpoint rejected (400, 0 stored rows) before Delivered; accepted (201) after."""
    ord_id, deliv_id = _create_in_transit_order(_trans_a_token, crop_name="Maize", max_temp=8.0)

    # Attempt 'delivery' checkpoint while In_Transit -> 400 pinned error + zero DB inserts
    r_pre = requests.post(
        f"{API_BASE_URL}/logistics/orders/{ord_id}/temperature",
        headers=_auth(_trans_a_token),
        json={"temperature_c": 5.2, "checkpoint": "delivery"},
    )
    conn = _get_db_conn()
    pre_count = conn.execute(
        "SELECT COUNT(*) FROM temperature_readings WHERE delivery_id = ?",
        (deliv_id,),
    ).fetchone()[0]
    conn.close()

    pre_ok = (
        r_pre.status_code == 400
        and r_pre.json().get("error")
        == "A delivery temperature reading is only accepted once the order is Delivered."
        and pre_count == 0
    )

    # Deliver order -> status becomes Delivered; retry 'delivery' checkpoint -> 201
    r_del = requests.post(
        f"{API_BASE_URL}/logistics/orders/{ord_id}/deliver",
        headers=_auth(_trans_a_token),
        json={},
    )
    r_post = requests.post(
        f"{API_BASE_URL}/logistics/orders/{ord_id}/temperature",
        headers=_auth(_trans_a_token),
        json={"temperature_c": 5.2, "checkpoint": "delivery"},
    )
    conn = _get_db_conn()
    post_count = conn.execute(
        "SELECT COUNT(*) FROM temperature_readings WHERE delivery_id = ?",
        (deliv_id,),
    ).fetchone()[0]
    conn.close()

    post_ok = (
        r_del.status_code == 200
        and r_post.status_code == 201
        and r_post.json().get("data", {}).get("checkpoint") == "delivery"
        and post_count == 1
    )

    _check(
        "TC-CCL-07",
        "Delivery-checkpoint rejected (400, 0 rows) pre-Delivered and accepted (201) post-Delivered",
        pre_ok and post_ok,
        f"pre_status={r_pre.status_code} pre_rows={pre_count} post_status={r_post.status_code} post_rows={post_count}",
    )


# ---------------------------------------------------------------------------
# Baseline Teardown
# ---------------------------------------------------------------------------
def _teardown_baseline() -> None:
    conn = _get_db_conn()
    cursor = conn.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys = OFF;")
        cursor.execute("DELETE FROM temperature_readings;")
        cursor.execute("DELETE FROM deliveries;")
        cursor.execute(
            "DELETE FROM transporters WHERE user_id IN (SELECT id FROM users WHERE username NOT IN ('tahir_farmer', 'sara_buyer', 'ali_transporter'));"
        )
        cursor.execute("DELETE FROM escrow_holdings;")
        cursor.execute("DELETE FROM orders;")
        cursor.execute("DELETE FROM yield_forecasts WHERE listing_id > 4;")
        cursor.execute("DELETE FROM listings WHERE id > 4;")
        cursor.execute(
            "DELETE FROM buyer_wallets WHERE buyer_id IN (SELECT id FROM buyers WHERE user_id IN (SELECT id FROM users WHERE username NOT IN ('sara_buyer', 'tahir_farmer')));"
        )
        cursor.execute(
            "DELETE FROM buyers WHERE user_id IN (SELECT id FROM users WHERE username NOT IN ('sara_buyer', 'tahir_farmer'));"
        )
        cursor.execute(
            "DELETE FROM farmer_wallets WHERE farmer_id IN (SELECT id FROM farmers WHERE user_id IN (SELECT id FROM users WHERE username NOT IN ('sara_buyer', 'tahir_farmer')));"
        )
        cursor.execute(
            "DELETE FROM farmers WHERE user_id IN (SELECT id FROM users WHERE username NOT IN ('sara_buyer', 'tahir_farmer'));"
        )
        cursor.execute("DELETE FROM users WHERE username NOT IN ('tahir_farmer', 'sara_buyer');")
        cursor.execute(
            "UPDATE listings SET status = 'Active', quantity_kg = 5000.0, asking_price_per_kg = 45.0, batch_id = 'BATCH-2026-WHT-0001', is_deleted = 0 WHERE id = 1;"
        )
        cursor.execute(
            "UPDATE listings SET status = 'Active', quantity_kg = 1800.0, asking_price_per_kg = NULL, batch_id = NULL, is_deleted = 0 WHERE id = 2;"
        )
        cursor.execute("UPDATE listings SET status = 'Active', is_deleted = 0 WHERE id = 3;")
        cursor.execute("UPDATE listings SET status = 'Withdrawn', is_deleted = 1 WHERE id = 4;")
        cursor.execute("UPDATE buyer_wallets SET balance_pkr = 500000.00 WHERE buyer_id = 1;")
        cursor.execute("UPDATE farmer_wallets SET balance_pkr = 0.00 WHERE farmer_id = 1;")
        cursor.execute("PRAGMA foreign_keys = ON;")
        conn.commit()
    except Exception as exc:
        print(f"[WARN] Teardown baseline exception: {exc}")
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Main Runner
# ---------------------------------------------------------------------------
def main() -> None:
    print("=" * 65)
    print("  AGRI-GRID  Cold-Chain Temperature Monitoring API Test Suite")
    print("=" * 65)

    _ensure_server_running()
    _bootstrap_accounts()

    tests = [
        tc_ccl_01_log_pickup_reading,
        tc_ccl_02_validation_guards,
        tc_ccl_03_ownership_and_rbac_guards,
        tc_ccl_04_breach_detection_above_max,
        tc_ccl_05_no_breach_at_or_below_max,
        tc_ccl_06_summary_three_readings,
        tc_ccl_07_delivery_checkpoint_timing_guard,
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
        print("\n  Failed tests:")
        for r in RESULTS:
            if r["status"] == "FAIL":
                print(f"    - {r['tc']}: {r['desc']}")
        sys.exit(1)
    else:
        print("\n  All tests passed. Cold-Chain Temperature Monitoring API verified.")
        sys.exit(0)


if __name__ == "__main__":
    main()
