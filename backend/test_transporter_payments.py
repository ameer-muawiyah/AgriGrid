"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    test_transporter_payments.py
Module:  Transporter Payments, Fee Escrow & Split Settlement V&V Suite (Increment 4)
Version: 1.0  (Increment 4 — Phase 2)
Source:  AG-PLAN-PAY-001 v1.0 APPROVED (§4.2–§4.4, §6, §8, §10.2)
         Documentation/Increment_4_API_Contracts_Delta.md (v1.0)

Test Coverage (10 Tests)
------------------------
  TC-PAY-01  POST /api/orders/delivery-fee-quote — Equator 1 deg (111.195 km, floor 6672) & real coords + RBAC
  TC-PAY-02  POST /api/orders/delivery-fee-quote & checkout — NULL warehouse GPS -> flat_minimum 2500
  TC-PAY-03  POST /api/orders — Below-floor (floor - 1) & non-numeric fee rejected (400), zero DB mutations
  TC-PAY-04  POST /api/orders — Certified Wheat 225k + fee 5k -> remaining 270k, separate HELD holdings
  TC-PAY-05  POST /api/orders/<id>/delivery-fee — Raise, equal/decrease/below-floor/balance/claimed/first-post/non-owner guards
  TC-PAY-06  POST /api/orders/<id>/confirm-delivery — Split settlement (crop -> farmer, fee -> transporter), dual refs
  TC-PAY-07  Legacy path (fee omitted) — Confirm & cancel execute unchanged, zero fee holdings created
  TC-PAY-08  POST /api/orders/<id>/cancel — Buyer & farmer cancel refund crop + fee with distinct refs & NULL released_at
  TC-PAY-09  POST /api/orders/<id>/dispute — Dispute freezes crop + fee in DISPUTED, zero wallet movement
  TC-PAY-10  GET /api/transporter/wallet & list serializers — Wallet balances/RBAC + identical fee keys across 4 lists

Usage
-----
  python backend/test_transporter_payments.py       (from project root)
  python test_transporter_payments.py               (from backend/ directory)
"""

from __future__ import annotations

import math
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
_buyer2_token: str = ""
_buyer2_id: int = 0
_null_buyer_token: str = ""
_null_buyer_id: int = 0
_officer_token: str = ""

_tr1_token: str = ""
_tr1_id: int = 0
_tr2_token: str = ""
_tr2_id: int = 0

_pay04_order_id: int = 0
_pay06_tr1_expected_balance: float = 0.0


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
    if condition:
        _pass(tc, desc, detail)
    else:
        _fail(tc, desc, detail)


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _get_db_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, detect_types=sqlite3.PARSE_DECLTYPES)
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

    print(f"[BOOT] Starting dedicated payments test server on http://{TEST_HOST}:{TEST_PORT} ...")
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


def _independent_haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Reference spherical haversine computation for cross-checking quote outputs."""
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return r * 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def _create_priced_listing(
    crop_name: str = "Wheat",
    quantity_kg: float = 1000.0,
    price_per_kg: float = 40.0,
    lat: float = 31.5500,
    lon: float = 74.3500,
) -> int:
    r_crop = requests.post(
        f"{API_BASE_URL}/crops",
        headers=_auth(_tahir_token),
        json={
            "crop_name": crop_name,
            "planting_date": PLANT_DATE,
            "estimated_harvest_date": HARVEST_DATE,
            "acreage": 5.0,
            "gps_latitude": lat,
            "gps_longitude": lon,
            "quantity_kg": quantity_kg,
        },
    )
    if r_crop.status_code != 201:
        raise RuntimeError(f"Failed creating listing: {r_crop.status_code} {r_crop.text}")
    listing_id = int(r_crop.json()["data"]["listing_id"])
    r_price = requests.put(
        f"{API_BASE_URL}/crops/{listing_id}",
        headers=_auth(_tahir_token),
        json={"asking_price_per_kg": price_per_kg},
    )
    if r_price.status_code != 200:
        raise RuntimeError(f"Failed pricing listing {listing_id}: {r_price.status_code} {r_price.text}")
    return listing_id


def _register_buyer(username: str, lat: float | None, lon: float | None) -> tuple[str, int]:
    payload: dict = {
        "username": username,
        "password": "BuyerPass1!",
        "role": "buyer",
        "company_name": f"{username} Co",
        "contact_phone": "03001112233",
        "warehouse_address": "123 Market Road, Lahore",
    }
    if lat is not None and lon is not None:
        payload["warehouse_gps_latitude"] = lat
        payload["warehouse_gps_longitude"] = lon
    r_reg = requests.post(f"{API_BASE_URL}/auth/register", json=payload)
    if r_reg.status_code != 201:
        raise RuntimeError(f"Buyer register failed: {r_reg.status_code} {r_reg.text}")
    r_log = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": username, "password": "BuyerPass1!"},
    )
    data = r_log.json()
    return data["token"], int(data["user"]["buyer_id"])


def _register_transporter(
    username: str,
    phone: str,
    cnic: str,
    plate: str,
    approve: bool = True,
) -> tuple[str, int]:
    r_reg = requests.post(
        f"{API_BASE_URL}/auth/register",
        json={
            "username": username,
            "password": "TransPass1!",
            "role": "transporter",
            "full_name": f"Driver {username}",
            "phone": phone,
            "cnic": cnic,
            "vehicle_type": "Truck",
            "vehicle_plate": plate,
        },
    )
    if r_reg.status_code != 201:
        raise RuntimeError(f"Transporter register failed: {r_reg.status_code} {r_reg.text}")
    transporter_id = int(r_reg.json()["user"]["transporter_id"])
    if approve:
        r_app = requests.post(
            f"{API_BASE_URL}/compliance/verifications/{transporter_id}/approve",
            headers=_auth(_officer_token),
        )
        if r_app.status_code != 200:
            raise RuntimeError(f"Approve transporter failed: {r_app.status_code} {r_app.text}")
    r_log = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": username, "password": "TransPass1!"},
    )
    return r_log.json()["token"], transporter_id


def _bootstrap_accounts() -> None:
    global _sara_token, _tahir_token, _buyer2_token, _buyer2_id
    global _null_buyer_token, _null_buyer_id, _officer_token
    global _tr1_token, _tr1_id, _tr2_token, _tr2_id

    _sara_token = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": "sara_buyer", "password": "BuyerPass1"},
    ).json()["token"]
    _tahir_token = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": "tahir_farmer", "password": "FarmSecure1"},
    ).json()["token"]

    off_user = f"pay_officer_{RUN_TS}"
    conn = _get_db_conn()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO users (username, password_hash, role) VALUES (?, ?, 'compliance_officer')",
            (off_user, hash_password("OfficerPass1!")),
        )
        conn.execute("UPDATE buyer_wallets SET balance_pkr = 500000.00 WHERE buyer_id = 1")
        conn.execute("UPDATE farmer_wallets SET balance_pkr = 0.00 WHERE farmer_id = 1")
        conn.commit()
    finally:
        conn.close()

    _officer_token = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": off_user, "password": "OfficerPass1!"},
    ).json()["token"]

    _buyer2_token, _buyer2_id = _register_buyer(f"pay_buyer_eq_{RUN_TS}", 0.0, 1.0)
    _null_buyer_token, _null_buyer_id = _register_buyer(f"pay_buyer_null_{RUN_TS}", None, None)
    _tr1_token, _tr1_id = _register_transporter(
        f"pay_tr1_{RUN_TS}", "03005551101", "35202-5551101-1", "LHR-4101", approve=True
    )
    _tr2_token, _tr2_id = _register_transporter(
        f"pay_tr2_{RUN_TS}", "03005551102", "35202-5551102-3", "LHR-4102", approve=True
    )


# ---------------------------------------------------------------------------
# TC-PAY-01 .. TC-PAY-10
# ---------------------------------------------------------------------------
def tc_pay_01_floor_math_known_distance() -> None:
    """Equator 1-deg longitude -> distance_km ~ 111.195, 2000 kg -> floor 6672; plus real coords & RBAC."""
    # Case A: Equator (0,0) -> (0,1) at 2,000 kg
    eq_listing_id = _create_priced_listing(
        crop_name="Rice", quantity_kg=2000.0, price_per_kg=50.0, lat=0.0, lon=0.0
    )
    r_eq = requests.post(
        f"{API_BASE_URL}/orders/delivery-fee-quote",
        headers=_auth(_buyer2_token),
        json={"listing_id": eq_listing_id},
    )
    eq_data = r_eq.json().get("data", {})
    eq_ok = (
        r_eq.status_code == 200
        and abs(eq_data.get("distance_km", 0.0) - 111.195) <= 0.005
        and eq_data.get("floor_fee_pkr") == 6672
        and eq_data.get("floor_basis") == "distance"
    )

    # Case B: Real Pakistan route Peshawar (34.0151, 71.5249) -> Sara's Lahore warehouse (31.5204, 74.3587), 5000 kg
    pew_listing_id = _create_priced_listing(
        crop_name="Wheat", quantity_kg=5000.0, price_per_kg=45.0, lat=34.0151, lon=71.5249
    )
    r_pew = requests.post(
        f"{API_BASE_URL}/orders/delivery-fee-quote",
        headers=_auth(_sara_token),
        json={"listing_id": pew_listing_id},
    )
    pew_data = r_pew.json().get("data", {})
    ref_dist = _independent_haversine_km(34.0151, 71.5249, 31.5204, 74.3587)
    ref_floor = max(2500, math.ceil(ref_dist * (5000.0 / 1000.0) * 30))
    pew_ok = (
        r_pew.status_code == 200
        and pew_data.get("distance_km") == round(ref_dist, 3)
        and pew_data.get("floor_fee_pkr") == ref_floor
        and pew_data.get("floor_basis") == "distance"
    )

    # Guards: missing listing -> 404; non-buyer -> 403; anon -> 401
    r_miss = requests.post(
        f"{API_BASE_URL}/orders/delivery-fee-quote",
        headers=_auth(_sara_token),
        json={"listing_id": 999999},
    )
    r_farm = requests.post(
        f"{API_BASE_URL}/orders/delivery-fee-quote",
        headers=_auth(_tahir_token),
        json={"listing_id": eq_listing_id},
    )
    r_anon = requests.post(
        f"{API_BASE_URL}/orders/delivery-fee-quote",
        json={"listing_id": eq_listing_id},
    )
    guards_ok = (
        r_miss.status_code == 404
        and r_miss.json().get("error") == "Listing not found."
        and r_farm.status_code == 403
        and r_farm.json().get("error") == "Access denied."
        and r_anon.status_code == 401
    )

    _check(
        "TC-PAY-01",
        "Floor math: equator 1 deg -> 111.195 km / floor 6672; Peshawar->Lahore cross-checked; RBAC 403/401/404",
        eq_ok and pew_ok and guards_ok,
        f"eq={eq_data} pew={pew_data} ref_floor={ref_floor} guards={guards_ok}",
    )


def tc_pay_02_null_gps_flat_minimum() -> None:
    """Buyer with NULL warehouse GPS -> distance_km=null, floor=2500, flat_minimum; checkout at 2500 succeeds."""
    listing_id = _create_priced_listing(
        crop_name="Potato", quantity_kg=5000.0, price_per_kg=20.0, lat=34.0151, lon=71.5249
    )
    r_quote = requests.post(
        f"{API_BASE_URL}/orders/delivery-fee-quote",
        headers=_auth(_null_buyer_token),
        json={"listing_id": listing_id},
    )
    q_data = r_quote.json().get("data", {})
    quote_ok = (
        r_quote.status_code == 200
        and q_data.get("distance_km") is None
        and q_data.get("floor_fee_pkr") == 2500
        and q_data.get("floor_basis") == "flat_minimum"
    )

    r_ord = requests.post(
        f"{API_BASE_URL}/orders",
        headers=_auth(_null_buyer_token),
        json={
            "listing_id": listing_id,
            "ordered_quantity_kg": 5000.0,
            "destination_warehouse": "Flat Minimum Hub, Peshawar",
            "max_temperature_celsius": 8.0,
            "delivery_fee_pkr": 2500,
        },
    )
    ord_data = r_ord.json().get("data", {})
    ord_ok = (
        r_ord.status_code == 201
        and ord_data.get("delivery_fee_pkr") == 2500.0
        and ord_data.get("delivery_fee_floor_pkr") == 2500
    )

    _check(
        "TC-PAY-02",
        "NULL-GPS flat minimum: quote returns null distance & floor 2500; checkout at 2500 succeeds",
        quote_ok and ord_ok,
        f"quote={q_data} checkout_status={r_ord.status_code} floor={ord_data.get('delivery_fee_floor_pkr')}",
    )


def tc_pay_03_below_floor_and_invalid_fee_rejected() -> None:
    """Checkout with floor - 1 rejected (400) with zero DB mutations; invalid fee rejected (400)."""
    listing_id = _create_priced_listing(
        crop_name="Maize", quantity_kg=2000.0, price_per_kg=40.0, lat=0.0, lon=0.0
    )
    # Equator buyer2 floor for 2000 kg is 6672; attempt 6671
    conn = _get_db_conn()
    try:
        bal_before = float(
            conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = ?", (_buyer2_id,)).fetchone()[0]
        )
    finally:
        conn.close()

    r_below = requests.post(
        f"{API_BASE_URL}/orders",
        headers=_auth(_buyer2_token),
        json={
            "listing_id": listing_id,
            "ordered_quantity_kg": 2000.0,
            "destination_warehouse": "Equator Hub, Sector 1",
            "max_temperature_celsius": 6.0,
            "delivery_fee_pkr": 6671,
        },
    )
    below_ok = (
        r_below.status_code == 400
        and r_below.json().get("error") == "Delivery fee is below the minimum for this delivery."
    )

    r_bad = requests.post(
        f"{API_BASE_URL}/orders",
        headers=_auth(_buyer2_token),
        json={
            "listing_id": listing_id,
            "ordered_quantity_kg": 2000.0,
            "destination_warehouse": "Equator Hub, Sector 1",
            "max_temperature_celsius": 6.0,
            "delivery_fee_pkr": "not-a-number",
        },
    )
    bad_ok = (
        r_bad.status_code == 400
        and r_bad.json().get("error") == "Delivery fee must be a valid amount."
    )

    r_bool = requests.post(
        f"{API_BASE_URL}/orders",
        headers=_auth(_buyer2_token),
        json={
            "listing_id": listing_id,
            "ordered_quantity_kg": 2000.0,
            "destination_warehouse": "Equator Hub, Sector 1",
            "max_temperature_celsius": 6.0,
            "delivery_fee_pkr": True,
        },
    )
    bool_ok = (
        r_bool.status_code == 400
        and r_bool.json().get("error") == "Delivery fee must be a valid amount."
    )

    conn = _get_db_conn()
    try:
        ord_cnt = conn.execute("SELECT COUNT(*) FROM orders WHERE listing_id = ?", (listing_id,)).fetchone()[0]
        list_status = conn.execute("SELECT status FROM listings WHERE id = ?", (listing_id,)).fetchone()[0]
        bal_after = float(
            conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = ?", (_buyer2_id,)).fetchone()[0]
        )
    finally:
        conn.close()

    clean_ok = ord_cnt == 0 and list_status == "Active" and bal_after == bal_before
    _check(
        "TC-PAY-03",
        "Below-floor (floor-1) & invalid fees return pinned 400 errors with zero order/holding/wallet mutations",
        below_ok and bad_ok and bool_ok and clean_ok,
        f"below={r_below.status_code} bad={r_bad.status_code} bool={r_bool.status_code} clean={clean_ok}",
    )


def tc_pay_04_checkout_escrow_and_combined_balances() -> None:
    """Sara (500k) buys Wheat 5000kg @ 45 (225k) + fee 5000 -> remaining 270k; crop 225k HELD, fee 5k HELD."""
    global _pay04_order_id

    conn = _get_db_conn()
    try:
        conn.execute("UPDATE buyer_wallets SET balance_pkr = 500000.00 WHERE buyer_id = 1")
        conn.commit()
    finally:
        conn.close()

    # Local Lahore listing (~3.3 km from Sara's 31.5204, 74.3587) -> floor = 2500, crop = 225,000
    listing_id = _create_priced_listing(
        crop_name="Wheat", quantity_kg=5000.0, price_per_kg=45.0, lat=31.5500, lon=74.3500
    )
    r_ord = requests.post(
        f"{API_BASE_URL}/orders",
        headers=_auth(_sara_token),
        json={
            "listing_id": listing_id,
            "ordered_quantity_kg": 5000.0,
            "destination_warehouse": "Metro Central Hub, Lahore",
            "max_temperature_celsius": 6.0,
            "delivery_fee_pkr": 5000.0,
        },
    )
    data = r_ord.json().get("data", {})
    _pay04_order_id = int(data.get("order_id", 0))

    resp_ok = (
        r_ord.status_code == 201
        and data.get("total_amount_pkr") == 225000.0
        and data.get("delivery_fee_pkr") == 5000.0
        and data.get("delivery_fee_floor_pkr") == 2500
        and data.get("remaining_wallet_balance_pkr") == 270000.0
    )

    conn = _get_db_conn()
    try:
        o_row = conn.execute("SELECT total_amount_pkr FROM orders WHERE id = ?", (_pay04_order_id,)).fetchone()
        e_row = conn.execute("SELECT held_amount_pkr, escrow_status FROM escrow_holdings WHERE order_id = ?", (_pay04_order_id,)).fetchone()
        f_row = conn.execute("SELECT held_amount_pkr, fee_status FROM delivery_fee_holdings WHERE order_id = ?", (_pay04_order_id,)).fetchone()
        w_bal = float(conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = 1").fetchone()[0])
    finally:
        conn.close()

    db_ok = (
        o_row is not None
        and float(o_row["total_amount_pkr"]) == 225000.0
        and e_row is not None
        and float(e_row["held_amount_pkr"]) == 225000.0
        and e_row["escrow_status"] == "HELD"
        and f_row is not None
        and float(f_row["held_amount_pkr"]) == 5000.0
        and f_row["fee_status"] == "HELD"
        and w_bal == 270000.0
    )

    _check(
        "TC-PAY-04",
        "Checkout with fee: crop 225k + fee 5k -> remaining 270k; crop total insulated & separate HELD holdings",
        resp_ok and db_ok,
        f"status={r_ord.status_code} rem={data.get('remaining_wallet_balance_pkr')} db_ok={db_ok}",
    )


def tc_pay_05_raise_rules_and_first_posting() -> None:
    """Raise 5k->8k (delta 3k); reject equal/decrease/below-floor/insufficient/claimed; first-post legacy; non-owner 404."""
    # 1. Raise 5000 -> 8000 on _pay04_order_id (Sara balance 270,000 -> 267,000)
    r_raise = requests.post(
        f"{API_BASE_URL}/orders/{_pay04_order_id}/delivery-fee",
        headers=_auth(_sara_token),
        json={"delivery_fee_pkr": 8000},
    )
    raise_data = r_raise.json().get("data", {})
    raise_ok = (
        r_raise.status_code == 200
        and raise_data.get("delivery_fee_pkr") == 8000.0
        and raise_data.get("delivery_fee_floor_pkr") == 2500
        and raise_data.get("fee_status") == "HELD"
        and raise_data.get("remaining_wallet_balance_pkr") == 267000.0
    )

    # 2. Equal (8000) -> 400
    r_eq = requests.post(
        f"{API_BASE_URL}/orders/{_pay04_order_id}/delivery-fee",
        headers=_auth(_sara_token),
        json={"delivery_fee_pkr": 8000},
    )
    eq_ok = (
        r_eq.status_code == 400
        and r_eq.json().get("error") == "Delivery fee must be greater than the current posted fee."
    )

    # 3. Decrease (7000) -> 400
    r_dec = requests.post(
        f"{API_BASE_URL}/orders/{_pay04_order_id}/delivery-fee",
        headers=_auth(_sara_token),
        json={"delivery_fee_pkr": 7000},
    )
    dec_ok = (
        r_dec.status_code == 400
        and r_dec.json().get("error") == "Delivery fee must be greater than the current posted fee."
    )

    # 4. Below floor (2400 < 2500) -> 400 floor error (Guard 6 precedes Guard 7)
    r_floor = requests.post(
        f"{API_BASE_URL}/orders/{_pay04_order_id}/delivery-fee",
        headers=_auth(_sara_token),
        json={"delivery_fee_pkr": 2400},
    )
    floor_ok = (
        r_floor.status_code == 400
        and r_floor.json().get("error") == "Delivery fee is below the minimum for this delivery."
    )

    # 5. Beyond wallet balance (267k + 8k = 275k max total -> try 300k) -> 400
    r_insuff = requests.post(
        f"{API_BASE_URL}/orders/{_pay04_order_id}/delivery-fee",
        headers=_auth(_sara_token),
        json={"delivery_fee_pkr": 300000},
    )
    insuff_ok = (
        r_insuff.status_code == 400
        and r_insuff.json().get("error") == "Insufficient wallet balance."
    )

    # 6. Non-owner buyer -> 404
    r_non_owner = requests.post(
        f"{API_BASE_URL}/orders/{_pay04_order_id}/delivery-fee",
        headers=_auth(_buyer2_token),
        json={"delivery_fee_pkr": 9000},
    )
    non_owner_ok = (
        r_non_owner.status_code == 404
        and r_non_owner.json().get("error") == "Order not found."
    )

    # 7. Claim by transporter, then attempt raise -> 400 claimed error
    r_claim = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_pay04_order_id}/claim",
        headers=_auth(_tr2_token),
    )
    r_claimed_raise = requests.post(
        f"{API_BASE_URL}/orders/{_pay04_order_id}/delivery-fee",
        headers=_auth(_sara_token),
        json={"delivery_fee_pkr": 12000},
    )
    claimed_ok = (
        r_claim.status_code == 201
        and r_claimed_raise.status_code == 400
        and r_claimed_raise.json().get("error") == "Delivery fee can only be changed before a transporter claims the order."
    )

    # 8. First-posting on a legacy unclaimed order
    leg_listing = _create_priced_listing(crop_name="Tomato", quantity_kg=1000.0, price_per_kg=20.0)
    r_leg = requests.post(
        f"{API_BASE_URL}/orders",
        headers=_auth(_sara_token),
        json={
            "listing_id": leg_listing,
            "ordered_quantity_kg": 1000.0,
            "destination_warehouse": "Metro Central Hub, Lahore",
            "max_temperature_celsius": 6.0,
        },
    )
    leg_order_id = int(r_leg.json()["data"]["order_id"])
    r_first_post = requests.post(
        f"{API_BASE_URL}/orders/{leg_order_id}/delivery-fee",
        headers=_auth(_sara_token),
        json={"delivery_fee_pkr": 3500},
    )
    fp_data = r_first_post.json().get("data", {})
    fp_ok = (
        r_leg.status_code == 201
        and r_first_post.status_code == 200
        and fp_data.get("delivery_fee_pkr") == 3500.0
        and fp_data.get("fee_status") == "HELD"
        and fp_data.get("remaining_wallet_balance_pkr") == 243500.0
    )

    _check(
        "TC-PAY-05",
        "Raise rules: 5k->8k (delta 3k); equal/dec/floor/balance/claimed/non-owner guards; legacy first-post succeeds",
        raise_ok and eq_ok and dec_ok and floor_ok and insuff_ok and non_owner_ok and claimed_ok and fp_ok,
        f"raise={raise_ok} eq={eq_ok} dec={dec_ok} floor={floor_ok} insuff={insuff_ok} non_owner={non_owner_ok} claimed={claimed_ok} fp={fp_ok}",
    )


def tc_pay_06_confirm_split_settlement() -> None:
    """Confirm Delivered fee order -> crop (225k) -> farmer, fee (5k) -> transporter, distinct refs."""
    global _pay06_tr1_expected_balance

    conn = _get_db_conn()
    try:
        conn.execute("UPDATE buyer_wallets SET balance_pkr = 500000.00 WHERE buyer_id = 1")
        conn.commit()
        farmer_before = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()[0])
    finally:
        conn.close()

    tr_before = float(
        requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tr1_token)).json()["data"]["balance_pkr"]
    )

    listing_id = _create_priced_listing(crop_name="Wheat", quantity_kg=5000.0, price_per_kg=45.0)
    r_ord = requests.post(
        f"{API_BASE_URL}/orders",
        headers=_auth(_sara_token),
        json={
            "listing_id": listing_id,
            "ordered_quantity_kg": 5000.0,
            "destination_warehouse": "Metro Central Hub, Lahore",
            "max_temperature_celsius": 6.0,
            "delivery_fee_pkr": 5000.0,
        },
    )
    order_id = int(r_ord.json()["data"]["order_id"])

    r_clm = requests.post(f"{API_BASE_URL}/logistics/orders/{order_id}/claim", headers=_auth(_tr1_token))
    r_pik = requests.post(f"{API_BASE_URL}/logistics/orders/{order_id}/pickup", headers=_auth(_tr1_token))
    r_del = requests.post(f"{API_BASE_URL}/logistics/orders/{order_id}/deliver", headers=_auth(_tr1_token))
    r_con = requests.post(f"{API_BASE_URL}/orders/{order_id}/confirm-delivery", headers=_auth(_sara_token))
    con_data = r_con.json().get("data", {})

    expected_crop_ref = f"TRIGGER:buyer_confirmation;REF:TX-{order_id}-SETTLE"
    expected_fee_ref = f"TRIGGER:buyer_confirmation;REF:TX-{order_id}-FEE"

    conn = _get_db_conn()
    try:
        farmer_after = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()[0])
        buyer_after = float(conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = 1").fetchone()[0])
        esc_row = conn.execute("SELECT escrow_status, release_tx_ref FROM escrow_holdings WHERE order_id = ?", (order_id,)).fetchone()
        fee_row = conn.execute("SELECT fee_status, release_tx_ref FROM delivery_fee_holdings WHERE order_id = ?", (order_id,)).fetchone()
    finally:
        conn.close()

    tr_after = float(
        requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tr1_token)).json()["data"]["balance_pkr"]
    )
    _pay06_tr1_expected_balance = tr_before + 5000.0

    ok = (
        r_clm.status_code == 201
        and r_pik.status_code == 200
        and r_del.status_code == 200
        and r_con.status_code == 200
        and con_data.get("order_status") == "Completed"
        and con_data.get("escrow_status") == "RELEASED"
        and con_data.get("release_tx_ref") == expected_crop_ref
        and con_data.get("delivery_fee_pkr") == 5000.0
        and con_data.get("fee_status") == "RELEASED"
        and con_data.get("fee_release_tx_ref") == expected_fee_ref
        and farmer_after == farmer_before + 225000.0
        and tr_after == tr_before + 5000.0
        and buyer_after == 270000.0
        and esc_row["escrow_status"] == "RELEASED"
        and esc_row["release_tx_ref"] == expected_crop_ref
        and fee_row["fee_status"] == "RELEASED"
        and fee_row["release_tx_ref"] == expected_fee_ref
    )

    _check(
        "TC-PAY-06",
        "Confirm split: farmer +225k (-SETTLE), transporter +5k (-FEE), buyer -230k, both holdings RELEASED",
        ok,
        f"farmer_delta={farmer_after - farmer_before} tr_delta={tr_after - tr_before} fee_ref={con_data.get('fee_release_tx_ref')}",
    )


def tc_pay_07_legacy_path_unchanged() -> None:
    """Orders without fee: confirm & cancel settle crop only, zero fee holdings, zero transporter wallet change."""
    conn = _get_db_conn()
    try:
        conn.execute("UPDATE buyer_wallets SET balance_pkr = 500000.00 WHERE buyer_id = 1")
        conn.commit()
        farmer_before = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()[0])
    finally:
        conn.close()
    tr_before = float(
        requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tr1_token)).json()["data"]["balance_pkr"]
    )

    # 1. Legacy confirm flow
    l1 = _create_priced_listing(crop_name="Rice", quantity_kg=1000.0, price_per_kg=50.0)
    r_o1 = requests.post(
        f"{API_BASE_URL}/orders",
        headers=_auth(_sara_token),
        json={
            "listing_id": l1,
            "ordered_quantity_kg": 1000.0,
            "destination_warehouse": "Metro Central Hub, Lahore",
            "max_temperature_celsius": 6.0,
        },
    )
    o1_id = int(r_o1.json()["data"]["order_id"])
    requests.post(f"{API_BASE_URL}/logistics/orders/{o1_id}/claim", headers=_auth(_tr1_token))
    requests.post(f"{API_BASE_URL}/logistics/orders/{o1_id}/pickup", headers=_auth(_tr1_token))
    requests.post(f"{API_BASE_URL}/logistics/orders/{o1_id}/deliver", headers=_auth(_tr1_token))
    r_con = requests.post(f"{API_BASE_URL}/orders/{o1_id}/confirm-delivery", headers=_auth(_sara_token))
    c_data = r_con.json().get("data", {})

    # 2. Legacy cancel flow
    l2 = _create_priced_listing(crop_name="Cotton", quantity_kg=1000.0, price_per_kg=30.0)
    r_o2 = requests.post(
        f"{API_BASE_URL}/orders",
        headers=_auth(_sara_token),
        json={
            "listing_id": l2,
            "ordered_quantity_kg": 1000.0,
            "destination_warehouse": "Metro Central Hub, Lahore",
            "max_temperature_celsius": 6.0,
        },
    )
    o2_id = int(r_o2.json()["data"]["order_id"])
    r_can = requests.post(f"{API_BASE_URL}/orders/{o2_id}/cancel", headers=_auth(_sara_token))
    can_data = r_can.json().get("data", {})

    conn = _get_db_conn()
    try:
        farmer_after = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()[0])
        buyer_after = float(conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = 1").fetchone()[0])
        fee_rows = conn.execute(
            "SELECT COUNT(*) FROM delivery_fee_holdings WHERE order_id IN (?, ?)",
            (o1_id, o2_id),
        ).fetchone()[0]
    finally:
        conn.close()
    tr_after = float(
        requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tr1_token)).json()["data"]["balance_pkr"]
    )

    ok = (
        r_o1.status_code == 201
        and r_o1.json()["data"].get("delivery_fee_pkr") is None
        and r_o1.json()["data"].get("remaining_wallet_balance_pkr") == 450000.0
        and r_con.status_code == 200
        and c_data.get("delivery_fee_pkr") is None
        and c_data.get("fee_status") is None
        and c_data.get("fee_release_tx_ref") is None
        and r_can.status_code == 200
        and can_data.get("delivery_fee_pkr") is None
        and can_data.get("fee_status") is None
        and farmer_after == farmer_before + 50000.0
        and buyer_after == 450000.0
        and tr_after == tr_before
        and fee_rows == 0
    )

    _check(
        "TC-PAY-07",
        "Legacy path (fee omitted): confirm & cancel settle crop only, zero fee holdings, null fee keys",
        ok,
        f"fee_rows={fee_rows} farmer_delta={farmer_after - farmer_before} tr_delta={tr_after - tr_before}",
    )


def tc_pay_08_cancel_refunds_both() -> None:
    """Buyer & farmer cancel of fee orders refund crop + fee, record distinct refs, NULL released_at, restore listing."""
    conn = _get_db_conn()
    try:
        conn.execute("UPDATE buyer_wallets SET balance_pkr = 500000.00 WHERE buyer_id = 1")
        conn.commit()
    finally:
        conn.close()

    # Leg 1: Buyer cancellation
    l1 = _create_priced_listing(crop_name="Wheat", quantity_kg=1000.0, price_per_kg=50.0)
    r_o1 = requests.post(
        f"{API_BASE_URL}/orders",
        headers=_auth(_sara_token),
        json={
            "listing_id": l1,
            "ordered_quantity_kg": 1000.0,
            "destination_warehouse": "Metro Central Hub, Lahore",
            "max_temperature_celsius": 6.0,
            "delivery_fee_pkr": 5000.0,
        },
    )
    o1_id = int(r_o1.json()["data"]["order_id"])
    r_c1 = requests.post(f"{API_BASE_URL}/orders/{o1_id}/cancel", headers=_auth(_sara_token))
    d1 = r_c1.json().get("data", {})

    # Leg 2: Farmer cancellation
    l2 = _create_priced_listing(crop_name="Maize", quantity_kg=1000.0, price_per_kg=40.0)
    r_o2 = requests.post(
        f"{API_BASE_URL}/orders",
        headers=_auth(_sara_token),
        json={
            "listing_id": l2,
            "ordered_quantity_kg": 1000.0,
            "destination_warehouse": "Metro Central Hub, Lahore",
            "max_temperature_celsius": 6.0,
            "delivery_fee_pkr": 4000.0,
        },
    )
    o2_id = int(r_o2.json()["data"]["order_id"])
    r_c2 = requests.post(f"{API_BASE_URL}/orders/{o2_id}/cancel", headers=_auth(_tahir_token))
    d2 = r_c2.json().get("data", {})

    conn = _get_db_conn()
    try:
        buyer_bal = float(conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = 1").fetchone()[0])
        l1_status = conn.execute("SELECT status FROM listings WHERE id = ?", (l1,)).fetchone()[0]
        l2_status = conn.execute("SELECT status FROM listings WHERE id = ?", (l2,)).fetchone()[0]
        e1 = conn.execute("SELECT escrow_status, release_tx_ref FROM escrow_holdings WHERE order_id = ?", (o1_id,)).fetchone()
        f1 = conn.execute("SELECT fee_status, released_at, release_tx_ref FROM delivery_fee_holdings WHERE order_id = ?", (o1_id,)).fetchone()
        e2 = conn.execute("SELECT escrow_status, release_tx_ref FROM escrow_holdings WHERE order_id = ?", (o2_id,)).fetchone()
        f2 = conn.execute("SELECT fee_status, released_at, release_tx_ref FROM delivery_fee_holdings WHERE order_id = ?", (o2_id,)).fetchone()
    finally:
        conn.close()

    ok = (
        r_c1.status_code == 200
        and d1.get("escrow_status") == "REFUNDED"
        and d1.get("delivery_fee_pkr") == 5000.0
        and d1.get("fee_status") == "REFUNDED"
        and r_c2.status_code == 200
        and d2.get("escrow_status") == "REFUNDED"
        and d2.get("delivery_fee_pkr") == 4000.0
        and d2.get("fee_status") == "REFUNDED"
        and buyer_bal == 500000.0
        and l1_status == "Active"
        and l2_status == "Active"
        and e1["escrow_status"] == "REFUNDED"
        and e1["release_tx_ref"] == f"TRIGGER:buyer_cancellation;REF:TX-{o1_id}-REFUND"
        and f1["fee_status"] == "REFUNDED"
        and f1["released_at"] is None
        and f1["release_tx_ref"] == f"TRIGGER:buyer_cancellation;REF:TX-{o1_id}-FEE-REFUND"
        and e2["escrow_status"] == "REFUNDED"
        and e2["release_tx_ref"] == f"TRIGGER:farmer_cancellation;REF:TX-{o2_id}-REFUND"
        and f2["fee_status"] == "REFUNDED"
        and f2["released_at"] is None
        and f2["release_tx_ref"] == f"TRIGGER:farmer_cancellation;REF:TX-{o2_id}-FEE-REFUND"
    )

    _check(
        "TC-PAY-08",
        "Cancel refunds both: buyer & farmer cancel refund crop + fee with distinct refs, NULL released_at, Active listing",
        ok,
        f"buyer_bal={buyer_bal} f1_ref={f1['release_tx_ref']} f2_ref={f2['release_tx_ref']}",
    )


def tc_pay_09_dispute_freezes_both() -> None:
    """Dispute from Delivered freezes both holdings in DISPUTED; zero wallet balance changes; NULL fee timestamps/refs."""
    conn = _get_db_conn()
    try:
        conn.execute("UPDATE buyer_wallets SET balance_pkr = 500000.00 WHERE buyer_id = 1")
        conn.commit()
    finally:
        conn.close()

    l_id = _create_priced_listing(crop_name="Potato", quantity_kg=1000.0, price_per_kg=50.0)
    r_ord = requests.post(
        f"{API_BASE_URL}/orders",
        headers=_auth(_sara_token),
        json={
            "listing_id": l_id,
            "ordered_quantity_kg": 1000.0,
            "destination_warehouse": "Metro Central Hub, Lahore",
            "max_temperature_celsius": 6.0,
            "delivery_fee_pkr": 4500.0,
        },
    )
    order_id = int(r_ord.json()["data"]["order_id"])
    requests.post(f"{API_BASE_URL}/logistics/orders/{order_id}/claim", headers=_auth(_tr1_token))
    requests.post(f"{API_BASE_URL}/logistics/orders/{order_id}/pickup", headers=_auth(_tr1_token))
    requests.post(f"{API_BASE_URL}/logistics/orders/{order_id}/deliver", headers=_auth(_tr1_token))

    conn = _get_db_conn()
    try:
        buyer_pre = float(conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = 1").fetchone()[0])
        farmer_pre = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()[0])
    finally:
        conn.close()
    tr_pre = float(
        requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tr1_token)).json()["data"]["balance_pkr"]
    )

    r_disp = requests.post(f"{API_BASE_URL}/orders/{order_id}/dispute", headers=_auth(_sara_token))
    d_data = r_disp.json().get("data", {})

    conn = _get_db_conn()
    try:
        buyer_post = float(conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = 1").fetchone()[0])
        farmer_post = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()[0])
        e_row = conn.execute("SELECT escrow_status FROM escrow_holdings WHERE order_id = ?", (order_id,)).fetchone()
        f_row = conn.execute(
            "SELECT fee_status, released_at, release_tx_ref FROM delivery_fee_holdings WHERE order_id = ?",
            (order_id,),
        ).fetchone()
    finally:
        conn.close()
    tr_post = float(
        requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tr1_token)).json()["data"]["balance_pkr"]
    )

    ok = (
        r_disp.status_code == 200
        and d_data.get("order_status") == "Disputed"
        and d_data.get("escrow_status") == "DISPUTED"
        and d_data.get("fee_status") == "DISPUTED"
        and e_row["escrow_status"] == "DISPUTED"
        and f_row["fee_status"] == "DISPUTED"
        and f_row["released_at"] is None
        and f_row["release_tx_ref"] is None
        and buyer_post == buyer_pre
        and farmer_post == farmer_pre
        and tr_post == tr_pre
    )

    _check(
        "TC-PAY-09",
        "Dispute freezes both: Delivered order -> Disputed, both holdings DISPUTED, zero wallet movement, NULL fee refs",
        ok,
        f"status={r_disp.status_code} fee_status={d_data.get('fee_status')} wallets_unchanged={buyer_post == buyer_pre and farmer_post == farmer_pre and tr_post == tr_pre}",
    )


def tc_pay_10_wallet_and_board_visibility() -> None:
    """Wallet balances/RBAC + delivery_fee_pkr / fee_status identical across jobs, assigned, buyer, farmer lists."""
    # 1. Wallet endpoint & RBAC
    r_tr1_w = requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tr1_token))
    r_tr2_w = requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tr2_token))
    # Never-paid fresh transporter -> 200 0.0 (creates row on first read)
    fresh_tr_token, fresh_tr_id = _register_transporter(
        f"pay_tr_fresh_{RUN_TS}", "03005551109", "35202-5551109-5", "LHR-4109", approve=True
    )
    r_fresh_w = requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(fresh_tr_token))
    r_farm_w = requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tahir_token))
    r_buy_w = requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_sara_token))
    r_anon_w = requests.get(f"{API_BASE_URL}/transporter/wallet")

    conn = _get_db_conn()
    try:
        fresh_row = conn.execute(
            "SELECT balance_pkr FROM transporter_wallets WHERE transporter_id = ?",
            (fresh_tr_id,),
        ).fetchone()
    finally:
        conn.close()

    wallet_ok = (
        r_tr1_w.status_code == 200
        and r_tr1_w.json()["data"]["balance_pkr"] == _pay06_tr1_expected_balance
        and r_tr2_w.status_code == 200
        and r_tr2_w.json()["data"]["balance_pkr"] == 0.0
        and r_fresh_w.status_code == 200
        and r_fresh_w.json()["data"]["balance_pkr"] == 0.0
        and fresh_row is not None
        and float(fresh_row["balance_pkr"]) == 0.0
        and r_farm_w.status_code == 403
        and r_farm_w.json().get("error") == "Access denied."
        and r_buy_w.status_code == 403
        and r_buy_w.json().get("error") == "Access denied."
        and r_anon_w.status_code == 401
    )

    # 2. Visibility across all 4 lists: create one open fee order and one open legacy order
    l_open_fee = _create_priced_listing(crop_name="Wheat", quantity_kg=1000.0, price_per_kg=30.0)
    open_fee_id = int(
        requests.post(
            f"{API_BASE_URL}/orders",
            headers=_auth(_sara_token),
            json={
                "listing_id": l_open_fee,
                "ordered_quantity_kg": 1000.0,
                "destination_warehouse": "Metro Central Hub, Lahore",
                "max_temperature_celsius": 6.0,
                "delivery_fee_pkr": 5500.0,
            },
        ).json()["data"]["order_id"]
    )
    l_open_leg = _create_priced_listing(crop_name="Tomato", quantity_kg=1000.0, price_per_kg=25.0)
    open_leg_id = int(
        requests.post(
            f"{API_BASE_URL}/orders",
            headers=_auth(_sara_token),
            json={
                "listing_id": l_open_leg,
                "ordered_quantity_kg": 1000.0,
                "destination_warehouse": "Metro Central Hub, Lahore",
                "max_temperature_celsius": 6.0,
            },
        ).json()["data"]["order_id"]
    )

    # Also create one claimed fee order & one claimed legacy order assigned to fresh_tr_id
    l_asg_fee = _create_priced_listing(crop_name="Rice", quantity_kg=1000.0, price_per_kg=35.0)
    asg_fee_id = int(
        requests.post(
            f"{API_BASE_URL}/orders",
            headers=_auth(_sara_token),
            json={
                "listing_id": l_asg_fee,
                "ordered_quantity_kg": 1000.0,
                "destination_warehouse": "Metro Central Hub, Lahore",
                "max_temperature_celsius": 6.0,
                "delivery_fee_pkr": 4200.0,
            },
        ).json()["data"]["order_id"]
    )
    l_asg_leg = _create_priced_listing(crop_name="Maize", quantity_kg=1000.0, price_per_kg=25.0)
    asg_leg_id = int(
        requests.post(
            f"{API_BASE_URL}/orders",
            headers=_auth(_sara_token),
            json={
                "listing_id": l_asg_leg,
                "ordered_quantity_kg": 1000.0,
                "destination_warehouse": "Metro Central Hub, Lahore",
                "max_temperature_celsius": 6.0,
            },
        ).json()["data"]["order_id"]
    )
    requests.post(f"{API_BASE_URL}/logistics/orders/{asg_fee_id}/claim", headers=_auth(fresh_tr_token))
    requests.post(f"{API_BASE_URL}/logistics/orders/{asg_leg_id}/claim", headers=_auth(fresh_tr_token))

    jobs_items = {it["order_id"]: it for it in requests.get(f"{API_BASE_URL}/logistics/jobs?limit=50", headers=_auth(fresh_tr_token)).json()["data"]}
    assigned_items = {it["order_id"]: it for it in requests.get(f"{API_BASE_URL}/logistics/assigned?limit=50", headers=_auth(fresh_tr_token)).json()["data"]}
    buyer_items = {it["order_id"]: it for it in requests.get(f"{API_BASE_URL}/orders/buyer?limit=50", headers=_auth(_sara_token)).json()["data"]}
    farmer_items = {it["order_id"]: it for it in requests.get(f"{API_BASE_URL}/orders/farmer?limit=50", headers=_auth(_tahir_token)).json()["data"]}

    open_fee_pair = (5500.0, "HELD")
    open_leg_pair = (None, None)
    asg_fee_pair = (4200.0, "HELD")
    asg_leg_pair = (None, None)

    def _pair(mapping: dict, oid: int) -> tuple:
        row = mapping.get(oid, {})
        return (row.get("delivery_fee_pkr"), row.get("fee_status"))

    lists_ok = (
        open_fee_id in jobs_items
        and open_leg_id in jobs_items
        and asg_fee_id in assigned_items
        and asg_leg_id in assigned_items
        and _pair(jobs_items, open_fee_id) == open_fee_pair
        and _pair(buyer_items, open_fee_id) == open_fee_pair
        and _pair(farmer_items, open_fee_id) == open_fee_pair
        and _pair(jobs_items, open_leg_id) == open_leg_pair
        and _pair(buyer_items, open_leg_id) == open_leg_pair
        and _pair(farmer_items, open_leg_id) == open_leg_pair
        and _pair(assigned_items, asg_fee_id) == asg_fee_pair
        and _pair(buyer_items, asg_fee_id) == asg_fee_pair
        and _pair(farmer_items, asg_fee_id) == asg_fee_pair
        and _pair(assigned_items, asg_leg_id) == asg_leg_pair
        and _pair(buyer_items, asg_leg_id) == asg_leg_pair
        and _pair(farmer_items, asg_leg_id) == asg_leg_pair
    )

    _check(
        "TC-PAY-10",
        "Wallet endpoint (settled/0.0/RBAC) & fee visibility identical across job board, assigned, buyer, farmer lists",
        wallet_ok and lists_ok,
        f"wallet_ok={wallet_ok} lists_ok={lists_ok}",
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
        cursor.execute("DELETE FROM delivery_fee_holdings;")
        cursor.execute("DELETE FROM transporter_wallets;")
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
    print("  AGRI-GRID  Transporter Payments Verification Suite (Inc 4)")
    print("=" * 65)

    _ensure_server_running()
    _bootstrap_accounts()

    tests = [
        tc_pay_01_floor_math_known_distance,
        tc_pay_02_null_gps_flat_minimum,
        tc_pay_03_below_floor_and_invalid_fee_rejected,
        tc_pay_04_checkout_escrow_and_combined_balances,
        tc_pay_05_raise_rules_and_first_posting,
        tc_pay_06_confirm_split_settlement,
        tc_pay_07_legacy_path_unchanged,
        tc_pay_08_cancel_refunds_both,
        tc_pay_09_dispute_freezes_both,
        tc_pay_10_wallet_and_board_visibility,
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
        print("\n  All tests passed. Transporter Payments API verified.")
        sys.exit(0)


if __name__ == "__main__":
    main()
