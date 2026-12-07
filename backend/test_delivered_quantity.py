"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    test_delivered_quantity.py
Module:  Delivered-Quantity Settlement V&V Suite (Increment 5 Part B)
Version: 1.0  (Increment 5 — Phase 3)
Source:  AG-PLAN-INC5-001 v1.0 APPROVED (§6–§9)
         Documentation/Increment_5_API_Contracts_Delta.md (§2.2, §3.2, §4.1–§4.3)
         Documentation/Increment_5_SRS_Addendum.md (FR-QTY-001..007)

Test Coverage (10 Tests)
------------------------
  TC-QTY-01  Legacy seam — omitted loaded/received quantities settle unchanged, NULL quantities
  TC-QTY-02  Pickup loaded quantity & evidence ref stored; invalid loaded_quantity_kg -> 400
  TC-QTY-03  Within-tolerance confirmation — exact farmer release + buyer refund == held, SETTLED
  TC-QTY-04  Tolerance boundary (exactly 0.03) settles cleanly (inclusive <= 0.03)
  TC-QTY-05  Beyond tolerance (> 0.03) — 200 Disputed, pinned message, zero money movement, both DISPUTED
  TC-QTY-06  Officer settle_at_quantity on auto-disputed order — pro-rata under officer_adjudication, Completed
  TC-QTY-07  Cap at ordered quantity — loaded > ordered & received within 3% settles at ordered (0 refund)
  TC-QTY-08  Invalid received_quantity_kg (non-numeric/bool/zero/negative) -> 400, zero state change
  TC-QTY-09  Delivery fee releases whole to transporter on within-tolerance confirmation
  TC-QTY-10  Delivery fee releases whole to transporter on officer-ruled settle_at_quantity

Usage
-----
  python backend/run_gate.py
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
_officer_token: str = ""
_tr_token: str = ""
_tr_id: int = 0

_auto_disputed_order_id: int = 0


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

    print(f"[BOOT] Starting dedicated delivered-quantity test server on http://{TEST_HOST}:{TEST_PORT} ...")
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


def _create_delivered_order(
    crop_name: str = "Wheat",
    quantity_kg: float = 1000.0,
    price_per_kg: float = 40.0,
    delivery_fee_pkr: float | None = 5000.0,
    loaded_quantity_kg: float | None = None,
    loaded_evidence_ref: str | None = None,
) -> int:
    conn = _get_db_conn()
    try:
        conn.execute("UPDATE buyer_wallets SET balance_pkr = 500000.00 WHERE buyer_id = 1")
        conn.commit()
    finally:
        conn.close()

    r_crop = requests.post(
        f"{API_BASE_URL}/crops",
        headers=_auth(_tahir_token),
        json={
            "crop_name": crop_name,
            "planting_date": PLANT_DATE,
            "estimated_harvest_date": HARVEST_DATE,
            "acreage": 5.0,
            "gps_latitude": 31.55,
            "gps_longitude": 74.35,
            "quantity_kg": quantity_kg,
        },
    )
    listing_id = int(r_crop.json()["data"]["listing_id"])
    requests.put(
        f"{API_BASE_URL}/crops/{listing_id}",
        headers=_auth(_tahir_token),
        json={"asking_price_per_kg": price_per_kg},
    )
    body: dict = {
        "listing_id": listing_id,
        "ordered_quantity_kg": quantity_kg,
        "destination_warehouse": "Metro Central Hub, Lahore",
        "max_temperature_celsius": 8.0,
    }
    if delivery_fee_pkr is not None:
        body["delivery_fee_pkr"] = delivery_fee_pkr

    r_ord = requests.post(f"{API_BASE_URL}/orders", headers=_auth(_sara_token), json=body)
    order_id = int(r_ord.json()["data"]["order_id"])

    requests.post(f"{API_BASE_URL}/logistics/orders/{order_id}/claim", headers=_auth(_tr_token))
    pickup_body: dict = {}
    if loaded_quantity_kg is not None:
        pickup_body["loaded_quantity_kg"] = loaded_quantity_kg
    if loaded_evidence_ref is not None:
        pickup_body["loaded_evidence_ref"] = loaded_evidence_ref
    if pickup_body:
        requests.post(
            f"{API_BASE_URL}/logistics/orders/{order_id}/pickup",
            headers=_auth(_tr_token),
            json=pickup_body,
        )
    else:
        requests.post(
            f"{API_BASE_URL}/logistics/orders/{order_id}/pickup",
            headers=_auth(_tr_token),
        )
    requests.post(f"{API_BASE_URL}/logistics/orders/{order_id}/deliver", headers=_auth(_tr_token))
    return order_id


def _bootstrap_accounts() -> None:
    global _sara_token, _tahir_token, _officer_token, _tr_token, _tr_id

    _sara_token = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": "sara_buyer", "password": "BuyerPass1"},
    ).json()["token"]
    _tahir_token = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": "tahir_farmer", "password": "FarmSecure1"},
    ).json()["token"]

    off_user = f"qty_officer_{RUN_TS}"
    conn = _get_db_conn()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO users (username, password_hash, role, email) VALUES (?, ?, 'compliance_officer', ?)",
            (off_user, hash_password("OfficerPass1!"), "qty_off@agrigrid.pk"),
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

    r_tr_reg = requests.post(
        f"{API_BASE_URL}/auth/register",
        json={
            "username": f"qty_tr_{RUN_TS}",
            "password": "TransPass1!",
            "role": "transporter",
            "full_name": "Quantity Test Driver",
            "phone": "03003334455",
            "cnic": "35202-3334455-1",
            "vehicle_type": "Truck",
            "vehicle_plate": "LHR-8801",
        },
    )
    _tr_id = int(r_tr_reg.json()["user"]["transporter_id"])
    requests.post(
        f"{API_BASE_URL}/compliance/verifications/{_tr_id}/approve",
        headers=_auth(_officer_token),
    )
    _tr_token = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": f"qty_tr_{RUN_TS}", "password": "TransPass1!"},
    ).json()["token"]


# ---------------------------------------------------------------------------
# TC-QTY-01 .. TC-QTY-10
# ---------------------------------------------------------------------------
def tc_qty_01_legacy_seam_unchanged() -> None:
    """Legacy seam: pickup without loaded & confirm without received settles full crop & whole fee, quantities NULL."""
    conn = _get_db_conn()
    try:
        farmer_pre = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()[0])
    finally:
        conn.close()
    tr_pre = float(
        requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tr_token)).json()["data"]["balance_pkr"]
    )

    order_id = _create_delivered_order(
        crop_name="Wheat", quantity_kg=1000.0, price_per_kg=50.0, delivery_fee_pkr=5000.0
    )
    r_con = requests.post(
        f"{API_BASE_URL}/orders/{order_id}/confirm-delivery",
        headers=_auth(_sara_token),
    )
    d = r_con.json().get("data", {})

    conn = _get_db_conn()
    try:
        farmer_post = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()[0])
        o_row = conn.execute(
            "SELECT order_status, received_quantity_kg, settled_quantity_kg FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        d_row = conn.execute(
            "SELECT loaded_quantity_kg, loaded_evidence_ref FROM deliveries WHERE order_id = ?",
            (order_id,),
        ).fetchone()
    finally:
        conn.close()
    tr_post = float(
        requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tr_token)).json()["data"]["balance_pkr"]
    )

    ok = (
        r_con.status_code == 200
        and d.get("order_status") == "Completed"
        and d.get("escrow_status") == "RELEASED"
        and d.get("received_quantity_kg") is None
        and d.get("settled_quantity_kg") is None
        and farmer_post == farmer_pre + 50000.0
        and tr_post == tr_pre + 5000.0
        and o_row["order_status"] == "Completed"
        and o_row["received_quantity_kg"] is None
        and o_row["settled_quantity_kg"] is None
        and d_row["loaded_quantity_kg"] is None
        and d_row["loaded_evidence_ref"] is None
    )
    _check(
        "TC-QTY-01",
        "Legacy seam: omitted loaded & received settle full crop + whole fee cleanly; quantities stay NULL",
        ok,
        f"status={r_con.status_code} escrow={d.get('escrow_status')} farmer_delta={farmer_post - farmer_pre} tr_delta={tr_post - tr_pre}",
    )


def tc_qty_02_pickup_loaded_quantity_and_validation() -> None:
    """Pickup records loaded_quantity_kg & loaded_evidence_ref; invalid loaded_quantity_kg -> 400 pinned error."""
    r_crop = requests.post(
        f"{API_BASE_URL}/crops",
        headers=_auth(_tahir_token),
        json={
            "crop_name": "Rice",
            "planting_date": PLANT_DATE,
            "estimated_harvest_date": HARVEST_DATE,
            "acreage": 5.0,
            "gps_latitude": 31.55,
            "gps_longitude": 74.35,
            "quantity_kg": 3336.61,
        },
    )
    l_id = int(r_crop.json()["data"]["listing_id"])
    requests.put(f"{API_BASE_URL}/crops/{l_id}", headers=_auth(_tahir_token), json={"asking_price_per_kg": 55.0})
    r_ord = requests.post(
        f"{API_BASE_URL}/orders",
        headers=_auth(_sara_token),
        json={
            "listing_id": l_id,
            "ordered_quantity_kg": 3336.61,
            "destination_warehouse": "Metro Central Hub, Lahore",
            "max_temperature_celsius": 6.0,
            "delivery_fee_pkr": 5000.0,
        },
    )
    order_id = int(r_ord.json()["data"]["order_id"])
    requests.post(f"{API_BASE_URL}/logistics/orders/{order_id}/claim", headers=_auth(_tr_token))

    bad_ok = True
    for bad_val in ("abc", True, 0, -5.0):
        r_bad = requests.post(
            f"{API_BASE_URL}/logistics/orders/{order_id}/pickup",
            headers=_auth(_tr_token),
            json={"loaded_quantity_kg": bad_val},
        )
        if r_bad.status_code != 400 or r_bad.json().get("error") != "Loaded quantity must be a valid amount.":
            bad_ok = False

    r_good = requests.post(
        f"{API_BASE_URL}/logistics/orders/{order_id}/pickup",
        headers=_auth(_tr_token),
        json={"loaded_quantity_kg": 3300.0, "loaded_evidence_ref": "WB-2026-441"},
    )
    gd = r_good.json().get("data", {})

    conn = _get_db_conn()
    try:
        d_row = conn.execute(
            "SELECT status, loaded_quantity_kg, loaded_evidence_ref FROM deliveries WHERE order_id = ?",
            (order_id,),
        ).fetchone()
    finally:
        conn.close()

    ok = (
        bad_ok
        and r_good.status_code == 200
        and gd.get("loaded_quantity_kg") == 3300.0
        and gd.get("loaded_evidence_ref") == "WB-2026-441"
        and d_row["status"] == "Picked_Up"
        and float(d_row["loaded_quantity_kg"]) == 3300.0
        and d_row["loaded_evidence_ref"] == "WB-2026-441"
    )
    _check(
        "TC-QTY-02",
        "Pickup stores loaded_quantity_kg + evidence ref; invalid values return 400 'Loaded quantity must be a valid amount.'",
        ok,
        f"bad_ok={bad_ok} status={r_good.status_code} loaded={gd.get('loaded_quantity_kg')} ref={gd.get('loaded_evidence_ref')}",
    )


def tc_qty_03_within_tolerance_exact_split() -> None:
    """Within-tolerance confirm: release + refund == held, SETTLED status, quantities persisted & serialized."""
    order_id = _create_delivered_order(
        crop_name="Wheat",
        quantity_kg=2000.0,
        price_per_kg=50.0,
        delivery_fee_pkr=5000.0,
        loaded_quantity_kg=2000.0,
        loaded_evidence_ref="WB-TOL-03",
    )

    conn = _get_db_conn()
    try:
        farmer_pre = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()[0])
        buyer_pre = float(conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = 1").fetchone()[0])
    finally:
        conn.close()

    # 1950 vs 2000 -> deviation = 50 / 2000 = 0.025 <= 0.03
    # release = 1950 * 50 = 97500.0; refund = 100000 - 97500 = 2500.0
    r_con = requests.post(
        f"{API_BASE_URL}/orders/{order_id}/confirm-delivery",
        headers=_auth(_sara_token),
        json={"received_quantity_kg": 1950.0},
    )
    d = r_con.json().get("data", {})

    conn = _get_db_conn()
    try:
        farmer_post = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()[0])
        buyer_post = float(conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = 1").fetchone()[0])
        o_row = conn.execute(
            "SELECT order_status, received_quantity_kg, settled_quantity_kg FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        e_row = conn.execute(
            "SELECT held_amount_pkr, escrow_status, release_tx_ref FROM escrow_holdings WHERE order_id = ?",
            (order_id,),
        ).fetchone()
    finally:
        conn.close()

    b_orders = {x["order_id"]: x for x in requests.get(f"{API_BASE_URL}/orders/buyer?limit=50", headers=_auth(_sara_token)).json()["data"]}
    f_orders = {x["order_id"]: x for x in requests.get(f"{API_BASE_URL}/orders/farmer?limit=50", headers=_auth(_tahir_token)).json()["data"]}

    ok = (
        r_con.status_code == 200
        and d.get("order_status") == "Completed"
        and d.get("escrow_status") == "SETTLED"
        and d.get("received_quantity_kg") == 1950.0
        and d.get("settled_quantity_kg") == 1950.0
        and d.get("released_amount_pkr") == 97500.0
        and d.get("refunded_amount_pkr") == 2500.0
        and round(d["released_amount_pkr"] + d["refunded_amount_pkr"], 2) == float(e_row["held_amount_pkr"])
        and farmer_post == farmer_pre + 97500.0
        and buyer_post == buyer_pre + 2500.0
        and o_row["order_status"] == "Completed"
        and float(o_row["received_quantity_kg"]) == 1950.0
        and float(o_row["settled_quantity_kg"]) == 1950.0
        and e_row["escrow_status"] == "SETTLED"
        and e_row["release_tx_ref"] == f"TRIGGER:buyer_confirmation;REF:TX-{order_id}-SETTLE"
        and b_orders.get(order_id, {}).get("received_quantity_kg") == 1950.0
        and b_orders.get(order_id, {}).get("settled_quantity_kg") == 1950.0
        and f_orders.get(order_id, {}).get("received_quantity_kg") == 1950.0
        and f_orders.get(order_id, {}).get("settled_quantity_kg") == 1950.0
    )
    _check(
        "TC-QTY-03",
        "Within tolerance (2.5%): release 97,500 + refund 2,500 == 100,000 held, SETTLED, lists updated",
        ok,
        f"rel={d.get('released_amount_pkr')} ref={d.get('refunded_amount_pkr')} escrow={e_row['escrow_status']}",
    )


def tc_qty_04_exact_three_percent_boundary() -> None:
    """Deviation of exactly 0.03 (3.00%) settles inclusively without triggering dispute."""
    order_id = _create_delivered_order(
        crop_name="Maize",
        quantity_kg=1000.0,
        price_per_kg=40.0,
        delivery_fee_pkr=3000.0,
        loaded_quantity_kg=1000.0,
        loaded_evidence_ref="WB-BND-04",
    )
    # 970 vs 1000 -> exact deviation 30 / 1000 = 0.03
    r_con = requests.post(
        f"{API_BASE_URL}/orders/{order_id}/confirm-delivery",
        headers=_auth(_sara_token),
        json={"received_quantity_kg": 970.0},
    )
    d = r_con.json().get("data", {})

    # Decimal 10.3 vs 10.0 (+3.00%) boundary check where float division is 0.030000000000000027
    order_id_2 = _create_delivered_order(
        crop_name="Wheat",
        quantity_kg=10.0,
        price_per_kg=100.0,
        delivery_fee_pkr=2500.0,
        loaded_quantity_kg=10.0,
        loaded_evidence_ref="WB-BND-04B",
    )
    r_con_2 = requests.post(
        f"{API_BASE_URL}/orders/{order_id_2}/confirm-delivery",
        headers=_auth(_sara_token),
        json={"received_quantity_kg": 10.3},
    )
    d2 = r_con_2.json().get("data", {})

    ok = (
        r_con.status_code == 200
        and d.get("order_status") == "Completed"
        and d.get("escrow_status") == "SETTLED"
        and d.get("settled_quantity_kg") == 970.0
        and d.get("released_amount_pkr") == 38800.0
        and d.get("refunded_amount_pkr") == 1200.0
        and r_con_2.status_code == 200
        and d2.get("order_status") == "Completed"
        and d2.get("settled_quantity_kg") == 10.0
    )
    _check(
        "TC-QTY-04",
        "Exact 0.03 deviation boundary (-3% and +3%) settles inclusively with SETTLED",
        ok,
        f"neg3={d.get('order_status')}/{d.get('settled_quantity_kg')} pos3={d2.get('order_status')}/{d2.get('settled_quantity_kg')}",
    )


def tc_qty_05_beyond_tolerance_auto_disputes() -> None:
    """Deviation > 0.03 returns 200 Disputed with pinned message, zero money movement, both holdings DISPUTED."""
    global _auto_disputed_order_id

    _auto_disputed_order_id = _create_delivered_order(
        crop_name="Rice",
        quantity_kg=3000.0,
        price_per_kg=55.0,
        delivery_fee_pkr=4500.0,
        loaded_quantity_kg=2950.0,
        loaded_evidence_ref="WB-DISP-05",
    )

    conn = _get_db_conn()
    try:
        farmer_pre = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()[0])
        buyer_pre = float(conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = 1").fetchone()[0])
    finally:
        conn.close()
    tr_pre = float(
        requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tr_token)).json()["data"]["balance_pkr"]
    )

    # 2000 vs 2950 -> ~32.2% deviation > 3%
    r_con = requests.post(
        f"{API_BASE_URL}/orders/{_auto_disputed_order_id}/confirm-delivery",
        headers=_auth(_sara_token),
        json={"received_quantity_kg": 2000.0},
    )
    body = r_con.json()
    d = body.get("data", {})

    conn = _get_db_conn()
    try:
        farmer_post = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()[0])
        buyer_post = float(conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = 1").fetchone()[0])
        o_row = conn.execute(
            "SELECT order_status, received_quantity_kg, settled_quantity_kg FROM orders WHERE id = ?",
            (_auto_disputed_order_id,),
        ).fetchone()
        e_row = conn.execute(
            "SELECT escrow_status FROM escrow_holdings WHERE order_id = ?",
            (_auto_disputed_order_id,),
        ).fetchone()
        f_row = conn.execute(
            "SELECT fee_status FROM delivery_fee_holdings WHERE order_id = ?",
            (_auto_disputed_order_id,),
        ).fetchone()
    finally:
        conn.close()
    tr_post = float(
        requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tr_token)).json()["data"]["balance_pkr"]
    )

    expected_msg = (
        "Received quantity differs from the loaded quantity by more than the allowed tolerance. "
        "The order has been placed in dispute for platform review."
    )
    ok = (
        r_con.status_code == 200
        and body.get("message") == expected_msg
        and d.get("order_status") == "Disputed"
        and d.get("escrow_status") == "DISPUTED"
        and d.get("fee_status") == "DISPUTED"
        and d.get("received_quantity_kg") == 2000.0
        and d.get("settled_quantity_kg") is None
        and farmer_post == farmer_pre
        and buyer_post == buyer_pre
        and tr_post == tr_pre
        and o_row["order_status"] == "Disputed"
        and float(o_row["received_quantity_kg"]) == 2000.0
        and o_row["settled_quantity_kg"] is None
        and e_row["escrow_status"] == "DISPUTED"
        and f_row["fee_status"] == "DISPUTED"
    )
    _check(
        "TC-QTY-05",
        "Beyond tolerance (>3%): HTTP 200 Disputed, pinned message, zero wallet change, both holdings DISPUTED",
        ok,
        f"status={r_con.status_code} ord={d.get('order_status')} recv={o_row['received_quantity_kg']}",
    )


def tc_qty_06_officer_settle_at_quantity() -> None:
    """Officer settle_at_quantity on auto-disputed order settles pro-rata under officer_adjudication and writes decision."""
    conn = _get_db_conn()
    try:
        farmer_pre = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()[0])
        buyer_pre = float(conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = 1").fetchone()[0])
    finally:
        conn.close()

    # Order 3000 kg @ 55 = 165,000 PKR; adjudicate at 2500 kg -> farmer 137,500, buyer refund 27,500
    reason_text = "Verified weighbridge receipt confirms 2,500 kg intact."
    r_adj = requests.post(
        f"{API_BASE_URL}/admin/disputes/{_auto_disputed_order_id}/adjudicate",
        headers=_auth(_officer_token),
        json={
            "outcome": "settle_at_quantity",
            "settled_quantity_kg": 2500.0,
            "reason": reason_text,
        },
    )
    d = r_adj.json().get("data", {})

    conn = _get_db_conn()
    try:
        farmer_post = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()[0])
        buyer_post = float(conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = 1").fetchone()[0])
        o_row = conn.execute(
            "SELECT order_status, settled_quantity_kg FROM orders WHERE id = ?",
            (_auto_disputed_order_id,),
        ).fetchone()
        e_row = conn.execute(
            "SELECT escrow_status, release_tx_ref FROM escrow_holdings WHERE order_id = ?",
            (_auto_disputed_order_id,),
        ).fetchone()
        dec_row = conn.execute(
            "SELECT decision_type, outcome, reason, settled_quantity_kg FROM officer_decisions WHERE subject_type = 'order' AND subject_id = ?",
            (_auto_disputed_order_id,),
        ).fetchone()
    finally:
        conn.close()

    ok = (
        r_adj.status_code == 200
        and d.get("order_status") == "Completed"
        and d.get("escrow_status") == "SETTLED"
        and d.get("settled_quantity_kg") == 2500.0
        and d.get("released_amount_pkr") == 137500.0
        and d.get("refunded_amount_pkr") == 27500.0
        and d.get("release_tx_ref") == f"TRIGGER:officer_adjudication;REF:TX-{_auto_disputed_order_id}-SETTLE"
        and d.get("refund_tx_ref") == f"TRIGGER:officer_adjudication;REF:TX-{_auto_disputed_order_id}-REFUND"
        and farmer_post == farmer_pre + 137500.0
        and buyer_post == buyer_pre + 27500.0
        and o_row["order_status"] == "Completed"
        and float(o_row["settled_quantity_kg"]) == 2500.0
        and e_row["escrow_status"] == "SETTLED"
        and dec_row is not None
        and dec_row["decision_type"] == "adjudication"
        and dec_row["outcome"] == "settle_at_quantity"
        and float(dec_row["settled_quantity_kg"]) == 2500.0
    )
    _check(
        "TC-QTY-06",
        "Officer settle_at_quantity settles pro-rata (137.5k/27.5k) under officer_adjudication & records qty",
        ok,
        f"status={r_adj.status_code} rel={d.get('released_amount_pkr')} ref={d.get('refunded_amount_pkr')}",
    )


def tc_qty_07_loaded_above_ordered_caps_at_ordered() -> None:
    """When loaded > ordered and received is within 3% of loaded (and > ordered), settled caps at ordered with 0 refund."""
    order_id = _create_delivered_order(
        crop_name="Potato",
        quantity_kg=1000.0,
        price_per_kg=30.0,
        delivery_fee_pkr=3000.0,
        loaded_quantity_kg=1040.0,
        loaded_evidence_ref="WB-CAP-07",
    )

    conn = _get_db_conn()
    try:
        farmer_pre = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()[0])
        buyer_pre = float(conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = 1").fetchone()[0])
    finally:
        conn.close()

    # 1020 vs 1040 -> deviation = 20/1040 = 0.0192 <= 0.03; capped at ordered = 1000.0
    r_con = requests.post(
        f"{API_BASE_URL}/orders/{order_id}/confirm-delivery",
        headers=_auth(_sara_token),
        json={"received_quantity_kg": 1020.0},
    )
    d = r_con.json().get("data", {})

    conn = _get_db_conn()
    try:
        farmer_post = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()[0])
        buyer_post = float(conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = 1").fetchone()[0])
    finally:
        conn.close()

    ok = (
        r_con.status_code == 200
        and d.get("order_status") == "Completed"
        and d.get("received_quantity_kg") == 1020.0
        and d.get("settled_quantity_kg") == 1000.0
        and d.get("released_amount_pkr") == 30000.0
        and d.get("refunded_amount_pkr") == 0.0
        and farmer_post == farmer_pre + 30000.0
        and buyer_post == buyer_pre
    )
    _check(
        "TC-QTY-07",
        "Cap: received > ordered (within 3% of loaded > ordered) settles at ordered_quantity_kg (full release, 0 refund)",
        ok,
        f"settled={d.get('settled_quantity_kg')} rel={d.get('released_amount_pkr')} ref={d.get('refunded_amount_pkr')}",
    )


def tc_qty_08_invalid_received_quantity_rejected() -> None:
    """Invalid received_quantity_kg (non-numeric/bool/zero/negative) -> 400 pinned error, zero DB mutation."""
    order_id = _create_delivered_order(
        crop_name="Tomato",
        quantity_kg=500.0,
        price_per_kg=25.0,
        delivery_fee_pkr=3000.0,
        loaded_quantity_kg=500.0,
    )

    all_400 = True
    for bad_val in ("invalid", True, 0, -50.0):
        r_bad = requests.post(
            f"{API_BASE_URL}/orders/{order_id}/confirm-delivery",
            headers=_auth(_sara_token),
            json={"received_quantity_kg": bad_val},
        )
        if r_bad.status_code != 400 or r_bad.json().get("error") != "Received quantity must be a valid amount.":
            all_400 = False

    conn = _get_db_conn()
    try:
        o_row = conn.execute(
            "SELECT order_status, received_quantity_kg, settled_quantity_kg FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        e_row = conn.execute(
            "SELECT escrow_status FROM escrow_holdings WHERE order_id = ?",
            (order_id,),
        ).fetchone()
    finally:
        conn.close()

    ok = (
        all_400
        and o_row["order_status"] == "Delivered"
        and o_row["received_quantity_kg"] is None
        and o_row["settled_quantity_kg"] is None
        and e_row["escrow_status"] == "HELD"
    )
    _check(
        "TC-QTY-08",
        "Invalid received_quantity_kg returns 400 'Received quantity must be a valid amount.' with zero state change",
        ok,
        f"all_400={all_400} status={o_row['order_status']} escrow={e_row['escrow_status']}",
    )


def tc_qty_09_delivery_fee_whole_on_tolerance_settle() -> None:
    """Delivery fee releases whole to transporter on a within-tolerance pro-rata settlement."""
    tr_pre = float(
        requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tr_token)).json()["data"]["balance_pkr"]
    )
    order_id = _create_delivered_order(
        crop_name="Wheat",
        quantity_kg=1000.0,
        price_per_kg=50.0,
        delivery_fee_pkr=5000.0,
        loaded_quantity_kg=1000.0,
    )
    r_con = requests.post(
        f"{API_BASE_URL}/orders/{order_id}/confirm-delivery",
        headers=_auth(_sara_token),
        json={"received_quantity_kg": 980.0},
    )
    d = r_con.json().get("data", {})
    tr_post = float(
        requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tr_token)).json()["data"]["balance_pkr"]
    )

    ok = (
        r_con.status_code == 200
        and d.get("escrow_status") == "SETTLED"
        and d.get("delivery_fee_pkr") == 5000.0
        and d.get("fee_status") == "RELEASED"
        and d.get("fee_release_tx_ref") == f"TRIGGER:buyer_confirmation;REF:TX-{order_id}-FEE"
        and tr_post == tr_pre + 5000.0
    )
    _check(
        "TC-QTY-09",
        "Delivery fee releases whole (5,000 PKR) to transporter on within-tolerance settlement",
        ok,
        f"tr_delta={tr_post - tr_pre} fee_status={d.get('fee_status')}",
    )


def tc_qty_10_delivery_fee_whole_on_adjudicated_settle() -> None:
    """Delivery fee releases whole under officer_adjudication when officer rules settle_at_quantity."""
    order_id = _create_delivered_order(
        crop_name="Rice",
        quantity_kg=1000.0,
        price_per_kg=60.0,
        delivery_fee_pkr=4500.0,
        loaded_quantity_kg=1000.0,
    )
    # Trigger auto-dispute first (800 vs 1000 = 20% > 3%)
    r_disp = requests.post(
        f"{API_BASE_URL}/orders/{order_id}/confirm-delivery",
        headers=_auth(_sara_token),
        json={"received_quantity_kg": 800.0},
    )

    tr_pre = float(
        requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tr_token)).json()["data"]["balance_pkr"]
    )
    r_adj = requests.post(
        f"{API_BASE_URL}/admin/disputes/{order_id}/adjudicate",
        headers=_auth(_officer_token),
        json={
            "outcome": "settle_at_quantity",
            "settled_quantity_kg": 850.0,
            "reason": "Officer inspected delivery challan and ruled 850 kg delivered.",
        },
    )
    d = r_adj.json().get("data", {})
    tr_post = float(
        requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tr_token)).json()["data"]["balance_pkr"]
    )

    ok = (
        r_disp.status_code == 200
        and r_disp.json()["data"]["order_status"] == "Disputed"
        and r_adj.status_code == 200
        and d.get("escrow_status") == "SETTLED"
        and d.get("delivery_fee_pkr") == 4500.0
        and d.get("fee_status") == "RELEASED"
        and d.get("fee_release_tx_ref") == f"TRIGGER:officer_adjudication;REF:TX-{order_id}-FEE"
        and tr_post == tr_pre + 4500.0
    )
    _check(
        "TC-QTY-10",
        "Delivery fee releases whole (4,500 PKR) under officer_adjudication on settle_at_quantity ruling",
        ok,
        f"tr_delta={tr_post - tr_pre} fee_ref={d.get('fee_release_tx_ref')}",
    )


# ---------------------------------------------------------------------------
# Baseline Teardown
# ---------------------------------------------------------------------------
def _teardown_baseline() -> None:
    conn = _get_db_conn()
    cursor = conn.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys = OFF;")
        cursor.execute("DELETE FROM officer_decisions;")
        cursor.execute("DELETE FROM delivery_fee_holdings;")
        cursor.execute("DELETE FROM transporter_wallets;")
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
        cursor.execute(
            "UPDATE users SET is_active = 1, suspended_reason = NULL, suspended_by = NULL, suspended_at = NULL WHERE username IN ('tahir_farmer', 'sara_buyer');"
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
    print("  AGRI-GRID  Delivered-Quantity Settlement Suite (Inc 5 Part B)")
    print("=" * 65)

    _ensure_server_running()
    _bootstrap_accounts()

    tests = [
        tc_qty_01_legacy_seam_unchanged,
        tc_qty_02_pickup_loaded_quantity_and_validation,
        tc_qty_03_within_tolerance_exact_split,
        tc_qty_04_exact_three_percent_boundary,
        tc_qty_05_beyond_tolerance_auto_disputes,
        tc_qty_06_officer_settle_at_quantity,
        tc_qty_07_loaded_above_ordered_caps_at_ordered,
        tc_qty_08_invalid_received_quantity_rejected,
        tc_qty_09_delivery_fee_whole_on_tolerance_settle,
        tc_qty_10_delivery_fee_whole_on_adjudicated_settle,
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
        print("\n  All tests passed. Delivered-Quantity Settlement API verified.")
        sys.exit(0)


if __name__ == "__main__":
    main()
