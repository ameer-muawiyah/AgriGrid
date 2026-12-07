"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    test_logistics.py
Module:  Logistics Dispatch & Delivery Lifecycle Verification Suite (Inc-3 Phase 2 V&V)
Version: 1.0  (Increment 3 — Phase 2)
Source:  AG-PLAN-INC3-001 v1.0 APPROVED (§4.3, §6.1, §6.3, §6.5, §10.2)
         Increment 3 API Contracts Delta (§2.5, §3.1–§3.6, §5.1–§5.2)

Test Coverage (11 Tests)
------------------------
  TC-LOG-01  GET /api/logistics/jobs — Open Escrow_Funded jobs only; Completed/Cancelled excluded; RBAC
  TC-LOG-02  POST /api/logistics/orders/<id>/claim — Claim assigns delivery row; order stays Escrow_Funded
  TC-LOG-03  POST /api/logistics/orders/<id>/claim — Claim race (concurrent & repeat) -> 409, single row
  TC-LOG-04  POST /api/logistics/orders/<id>/pickup — Order -> In_Transit, Listing -> In Transit, picked_up_at
  TC-LOG-05  POST /api/logistics/orders/<id>/pickup — Non-assigned (404), In_Transit (409), unclaimed (409)
  TC-LOG-06  POST /api/logistics/orders/<id>/deliver — Order/Listing -> Delivered, delivered_at, +72h auto_release
  TC-LOG-07  POST /api/logistics/orders/<id>/deliver — Non-assigned (404), Escrow_Funded (409), note >500 (400)
  TC-LOG-08  POST /api/orders/<id>/confirm-delivery — Confirm from Delivered releases escrow & preserves delivered_at
  TC-LOG-09  POST /api/orders/<id>/confirm-delivery — Confirm from Escrow_Funded / In_Transit rejected (400)
  TC-LOG-10  POST /api/orders/<id>/cancel & /dispute — Cancel In_Transit rejected (400); Dispute Delivered (200)
  TC-LOG-11  GET /assigned & /orders/<id> + D-INC3-01 guard — Detail visibility, 404 isolation, no auto_timeout

Usage
-----
  python backend/test_logistics.py
"""

from __future__ import annotations

import os
import re
import sqlite3
import sys
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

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
_trans_a_uid: int = 0
_trans_b_token: str = ""
_trans_b_uid: int = 0
_other_buyer_token: str = ""
_other_farmer_token: str = ""

_open_order_id: int = 0
_open_listing_id: int = 0
_delivered_timestamp: str = ""
_auto_release_timestamp: str = ""
_race_winner_token: str = ""
_race_loser_token: str = ""
_race_order_id: int = 0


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

    print(f"[BOOT] Starting dedicated logistics test server on http://{TEST_HOST}:{TEST_PORT} ...")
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


def _register_and_login(username: str, role: str, **extra) -> tuple[str, int]:
    global _tr_seq
    payload = {"username": username, "password": "TestPass1!", "role": role, **extra}
    if role == "transporter":
        _tr_seq += 1
        payload.setdefault("full_name", f"Logistics Driver {_tr_seq}")
        payload.setdefault("phone", f"031{_tr_seq}{RUN_TS % 10000000:07d}")
        payload.setdefault("cnic", f"3530{_tr_seq}{RUN_TS % 100000000:08d}")
        payload.setdefault("vehicle_type", "Truck")
        payload.setdefault("vehicle_plate", f"LOG-{100 + _tr_seq}")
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
    data = r_login.json()
    return data["token"], int(data["user"]["user_id"])


def _create_funded_order(
    crop_name: str = "Wheat",
    quantity_kg: float = 200.0,
    price_per_kg: float = 20.0,
    max_temp: float = 6.0,
) -> tuple[int, int]:
    """Create and price a crop as tahir_farmer, then check out as sara_buyer."""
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
            "quantity_kg": quantity_kg,
        },
    )
    if r_crop.status_code != 201:
        raise RuntimeError(f"Crop creation failed: {r_crop.text}")
    listing_id = int(r_crop.json()["data"]["listing_id"])

    r_put = requests.put(
        f"{API_BASE_URL}/crops/{listing_id}",
        headers=_auth(_tahir_token),
        json={"asking_price_per_kg": price_per_kg},
    )
    if r_put.status_code != 200:
        raise RuntimeError(f"Crop pricing failed: {r_put.text}")

    r_ord = requests.post(
        f"{API_BASE_URL}/orders",
        headers=_auth(_sara_token),
        json={
            "listing_id": listing_id,
            "ordered_quantity_kg": quantity_kg,
            "destination_warehouse": "Metro Central Hub, Lahore",
            "max_temperature_celsius": max_temp,
        },
    )
    if r_ord.status_code != 201:
        raise RuntimeError(f"Order creation failed: {r_ord.text}")
    return int(r_ord.json()["data"]["order_id"]), listing_id


def _bootstrap_accounts() -> None:
    global _sara_token, _tahir_token, _trans_a_token, _trans_a_uid
    global _trans_b_token, _trans_b_uid, _other_buyer_token, _other_farmer_token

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
    comp_user = f"log_comp_{RUN_TS}"
    conn = _get_db_conn()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO users (username, password_hash, role) VALUES (?, ?, 'compliance_officer')",
            (comp_user, hash_password("TestPass1!")),
        )
        conn.commit()
    finally:
        conn.close()
    _comp_token = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": comp_user, "password": "TestPass1!"},
    ).json()["token"]
    _trans_a_token, _trans_a_uid = _register_and_login(f"log_trans_a_{RUN_TS}", "transporter")
    _trans_b_token, _trans_b_uid = _register_and_login(f"log_trans_b_{RUN_TS}", "transporter")
    _other_buyer_token, _ = _register_and_login(
        f"log_other_b_{RUN_TS}",
        "buyer",
        company_name="Other Buyer Co",
        contact_phone="+92-300-1112233",
        warehouse_address="Other Warehouse, Multan",
    )
    _other_farmer_token, _ = _register_and_login(
        f"log_other_f_{RUN_TS}",
        "farmer",
        farm_name="Other Farm",
    )


# ---------------------------------------------------------------------------
# TC-LOG-01 .. TC-LOG-11 (AG-PLAN-INC3-001 §10.2)
# ---------------------------------------------------------------------------
def tc_log_01_open_jobs_and_rbac() -> None:
    """Open jobs list: Escrow_Funded unclaimed listed; Completed/Cancelled excluded; RBAC."""
    global _open_order_id, _open_listing_id

    _open_order_id, _open_listing_id = _create_funded_order("Wheat", 250.0, 40.0, 6.0)
    cancelled_order_id, _ = _create_funded_order("Rice", 100.0, 30.0, 8.0)
    completed_order_id, _ = _create_funded_order("Tomato", 100.0, 25.0, 5.0)

    # Cancel cancelled_order_id -> Cancelled
    requests.post(f"{API_BASE_URL}/orders/{cancelled_order_id}/cancel", headers=_auth(_sara_token))

    # Deliver and confirm completed_order_id -> Completed (using transporter B temporarily, then check)
    # Wait: use a throwaway transporter so transporter A still has zero profile rows for TC-LOG-02 lazy test!
    tmp_tok, _ = _register_and_login(f"log_tmp_{RUN_TS}", "transporter")
    for step in ("claim", "pickup", "deliver"):
        requests.post(f"{API_BASE_URL}/logistics/orders/{completed_order_id}/{step}", headers=_auth(tmp_tok))
    requests.post(f"{API_BASE_URL}/orders/{completed_order_id}/confirm-delivery", headers=_auth(_sara_token))

    r_jobs = requests.get(f"{API_BASE_URL}/logistics/jobs?limit=100", headers=_auth(_trans_a_token))
    body = r_jobs.json()
    items = body.get("data", [])
    returned_ids = {item["order_id"] for item in items}

    required_keys = {
        "order_id",
        "order_number",
        "crop_name",
        "ordered_quantity_kg",
        "destination_warehouse",
        "warehouse_gps_latitude",
        "warehouse_gps_longitude",
        "max_temperature_celsius",
        "farmer_name",
        "created_at",
    }
    sample = next((it for it in items if it["order_id"] == _open_order_id), None)
    shape_ok = sample is not None and required_keys.issubset(sample.keys())
    excluded_ok = (
        cancelled_order_id not in returned_ids
        and completed_order_id not in returned_ids
    )

    r_farmer = requests.get(f"{API_BASE_URL}/logistics/jobs", headers=_auth(_tahir_token))
    r_buyer = requests.get(f"{API_BASE_URL}/logistics/jobs", headers=_auth(_sara_token))
    r_anon = requests.get(f"{API_BASE_URL}/logistics/jobs")
    rbac_ok = (
        r_farmer.status_code == 403
        and r_farmer.json().get("error") == "Access denied."
        and r_buyer.status_code == 403
        and r_buyer.json().get("error") == "Access denied."
        and r_anon.status_code == 401
    )

    ok = (
        r_jobs.status_code == 200
        and body.get("success") is True
        and shape_ok
        and excluded_ok
        and rbac_ok
    )
    _check(
        "TC-LOG-01",
        "Open jobs lists unclaimed Escrow_Funded orders, excludes Completed/Cancelled, enforces RBAC",
        ok,
        f"open_in={_open_order_id in returned_ids} excluded={excluded_ok} rbac={rbac_ok}",
    )


def tc_log_02_claim_happy_path() -> None:
    """Claim creates one Assigned delivery row for verified transporter; order stays Escrow_Funded."""
    conn = _get_db_conn()
    pre_deliv = conn.execute(
        "SELECT id FROM deliveries WHERE order_id = ?", (_open_order_id,)
    ).fetchone()
    conn.close()

    r = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_open_order_id}/claim",
        headers=_auth(_trans_a_token),
    )
    body = r.json()
    data = body.get("data", {})

    conn = _get_db_conn()
    try:
        post_profile = conn.execute(
            "SELECT id, verification_status FROM transporters WHERE user_id = ?", (_trans_a_uid,)
        ).fetchone()
        deliv = conn.execute(
            "SELECT id, status, assigned_at FROM deliveries WHERE order_id = ?",
            (_open_order_id,),
        ).fetchone()
        ord_row = conn.execute(
            "SELECT order_status FROM orders WHERE id = ?", (_open_order_id,)
        ).fetchone()
    finally:
        conn.close()

    ok = (
        r.status_code == 201
        and body.get("success") is True
        and data.get("status") == "Assigned"
        and data.get("order_id") == _open_order_id
        and pre_deliv is None
        and post_profile is not None
        and post_profile["verification_status"] == "verified"
        and deliv is not None
        and deliv["status"] == "Assigned"
        and ord_row is not None
        and ord_row["order_status"] == "Escrow_Funded"
    )
    _check(
        "TC-LOG-02",
        "Claim creates Assigned delivery row for verified transporter; order remains Escrow_Funded",
        ok,
        f"status={r.status_code} deliv_status={deliv['status'] if deliv else None} ord_status={ord_row['order_status'] if ord_row else None}",
    )


def tc_log_03_claim_race_conflict() -> None:
    """Concurrent and sequential second claims fail with 409 'Order is already assigned.'; 1 delivery row."""
    global _race_order_id, _race_winner_token, _race_loser_token

    # 1. Sequential second claim on _open_order_id
    r_seq = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_open_order_id}/claim",
        headers=_auth(_trans_b_token),
    )
    seq_ok = (
        r_seq.status_code == 409
        and r_seq.json().get("error") == "Order is already assigned."
    )

    # 2. Simultaneous two-thread barrier claim race on a fresh order
    _race_order_id, _ = _create_funded_order("Cotton", 150.0, 50.0, 10.0)
    barrier = threading.Barrier(2)
    outcomes: list[tuple[str, int, str | None]] = []
    lock = threading.Lock()

    def _claim_worker(tok: str) -> None:
        barrier.wait(timeout=5.0)
        resp = requests.post(
            f"{API_BASE_URL}/logistics/orders/{_race_order_id}/claim",
            headers=_auth(tok),
        )
        with lock:
            outcomes.append((tok, resp.status_code, resp.json().get("error")))

    th1 = threading.Thread(target=_claim_worker, args=(_trans_a_token,))
    th2 = threading.Thread(target=_claim_worker, args=(_trans_b_token,))
    th1.start()
    th2.start()
    th1.join()
    th2.join()

    winners = [o for o in outcomes if o[1] == 201]
    losers = [o for o in outcomes if o[1] == 409 and o[2] == "Order is already assigned."]
    if winners and losers:
        _race_winner_token = winners[0][0]
        _race_loser_token = losers[0][0]

    conn = _get_db_conn()
    try:
        cnt = conn.execute(
            "SELECT COUNT(*) FROM deliveries WHERE order_id = ?", (_race_order_id,)
        ).fetchone()[0]
    finally:
        conn.close()

    ok = seq_ok and len(winners) == 1 and len(losers) == 1 and cnt == 1
    _check(
        "TC-LOG-03",
        "Claim race blocked with 409 'Order is already assigned.' and exactly one delivery row",
        ok,
        f"seq_409={seq_ok} winners={len(winners)} losers={len(losers)} db_rows={cnt}",
    )


def tc_log_04_pickup_happy_path() -> None:
    """Pickup sets order In_Transit, listing In Transit, delivery Picked_Up, and picked_up_at."""
    r = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_open_order_id}/pickup",
        headers=_auth(_trans_a_token),
    )
    data = r.json().get("data", {})

    conn = _get_db_conn()
    try:
        ord_row = conn.execute(
            "SELECT order_status FROM orders WHERE id = ?", (_open_order_id,)
        ).fetchone()
        lst_row = conn.execute(
            "SELECT status FROM listings WHERE id = ?", (_open_listing_id,)
        ).fetchone()
        del_row = conn.execute(
            "SELECT status, picked_up_at FROM deliveries WHERE order_id = ?",
            (_open_order_id,),
        ).fetchone()
    finally:
        conn.close()

    ok = (
        r.status_code == 200
        and data.get("order_status") == "In_Transit"
        and bool(data.get("picked_up_at"))
        and ord_row["order_status"] == "In_Transit"
        and lst_row["status"] == "In Transit"
        and del_row["status"] == "Picked_Up"
        and del_row["picked_up_at"] == data.get("picked_up_at")
    )
    _check(
        "TC-LOG-04",
        "Pickup advances order -> In_Transit, listing -> In Transit, delivery -> Picked_Up",
        ok,
        f"status={r.status_code} ord={ord_row['order_status']} lst={lst_row['status']} del={del_row['status']}",
    )


def tc_log_05_pickup_guards() -> None:
    """Pickup guards: non-assigned transporter 404; In_Transit 409; unclaimed order 409."""
    # Non-assigned transporter (_trans_b_token on _open_order_id owned by _trans_a_token) -> 404
    r_other = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_open_order_id}/pickup",
        headers=_auth(_trans_b_token),
    )
    other_404 = r_other.status_code == 404 and r_other.json().get("error") == "Order not found."

    # Already In_Transit -> 409
    r_repeat = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_open_order_id}/pickup",
        headers=_auth(_trans_a_token),
    )
    repeat_409 = (
        r_repeat.status_code == 409
        and r_repeat.json().get("error") == "Order cannot be picked up in current status."
    )

    # Unclaimed existing order -> 409
    unclaimed_order_id, _ = _create_funded_order("Maize", 100.0, 30.0, 9.0)
    r_unclaimed = requests.post(
        f"{API_BASE_URL}/logistics/orders/{unclaimed_order_id}/pickup",
        headers=_auth(_trans_a_token),
    )
    unclaimed_409 = (
        r_unclaimed.status_code == 409
        and r_unclaimed.json().get("error") == "Order cannot be picked up in current status."
    )

    _check(
        "TC-LOG-05",
        "Pickup guards: non-assigned (404), In_Transit (409), unclaimed order (409)",
        other_404 and repeat_409 and unclaimed_409,
        f"other={r_other.status_code} repeat={r_repeat.status_code} unclaimed={r_unclaimed.status_code}",
    )


def tc_log_06_deliver_happy_path() -> None:
    """Deliver sets order & listing Delivered, timestamps on order/delivery, and dormant +72h auto_release_at."""
    global _delivered_timestamp, _auto_release_timestamp

    note = "Delivered intact to Bay 3; cold seal unbroken."
    r = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_open_order_id}/deliver",
        headers=_auth(_trans_a_token),
        json={"delivery_note": note},
    )
    data = r.json().get("data", {})
    _delivered_timestamp = data.get("delivered_at", "")
    _auto_release_timestamp = data.get("auto_release_at", "")

    conn = _get_db_conn()
    try:
        ord_row = conn.execute(
            "SELECT order_status, delivered_at FROM orders WHERE id = ?", (_open_order_id,)
        ).fetchone()
        lst_row = conn.execute(
            "SELECT status FROM listings WHERE id = ?", (_open_listing_id,)
        ).fetchone()
        del_row = conn.execute(
            "SELECT status, delivered_at, delivery_note FROM deliveries WHERE order_id = ?",
            (_open_order_id,),
        ).fetchone()
        esc_row = conn.execute(
            "SELECT escrow_status, delivered_at, auto_release_at FROM escrow_holdings WHERE order_id = ?",
            (_open_order_id,),
        ).fetchone()
    finally:
        conn.close()

    del_dt = datetime.fromisoformat(_delivered_timestamp.replace("Z", "+00:00"))
    auto_dt = datetime.fromisoformat(_auto_release_timestamp.replace("Z", "+00:00"))
    diff_hours = (auto_dt - del_dt).total_seconds() / 3600.0

    ok = (
        r.status_code == 200
        and data.get("order_status") == "Delivered"
        and ord_row["order_status"] == "Delivered"
        and lst_row["status"] == "Delivered"
        and del_row["status"] == "Delivered"
        and del_row["delivery_note"] == note
        and ord_row["delivered_at"] == _delivered_timestamp
        and del_row["delivered_at"] == _delivered_timestamp
        and esc_row["delivered_at"] == _delivered_timestamp
        and esc_row["auto_release_at"] == _auto_release_timestamp
        and esc_row["escrow_status"] == "HELD"
        and abs(diff_hours - 72.0) < 0.001
    )
    _check(
        "TC-LOG-06",
        "Deliver transitions order/listing/delivery to Delivered with +72h auto_release_at",
        ok,
        f"status={r.status_code} 72h_diff={diff_hours:.2f}h escrow={esc_row['escrow_status']}",
    )


def tc_log_07_deliver_guards() -> None:
    """Deliver guards: non-assigned (404), deliver from Escrow_Funded (409), note >500 (400)."""
    # 1. Non-assigned transporter (_trans_b_token on _open_order_id owned by _trans_a_token) -> 404
    r_other = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_open_order_id}/deliver",
        headers=_auth(_trans_b_token),
        json={},
    )
    other_404 = r_other.status_code == 404 and r_other.json().get("error") == "Order not found."

    # 2. Deliver on _race_order_id which is still Assigned / Escrow_Funded -> 409
    r_early = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_race_order_id}/deliver",
        headers=_auth(_race_winner_token),
        json={},
    )
    early_409 = (
        r_early.status_code == 409
        and r_early.json().get("error") == "Order cannot be delivered in current status."
    )

    # 3. Over-long delivery_note (> 500 chars) -> 400
    r_note = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_race_order_id}/deliver",
        headers=_auth(_race_winner_token),
        json={"delivery_note": "x" * 501},
    )
    note_400 = (
        r_note.status_code == 400
        and r_note.json().get("error") == "Delivery note must be 500 characters or fewer."
    )

    _check(
        "TC-LOG-07",
        "Deliver guards: non-assigned (404), Escrow_Funded (409), note >500 chars (400)",
        other_404 and early_409 and note_400,
        f"other={r_other.status_code} early={r_early.status_code} note={r_note.status_code}",
    )


def tc_log_08_confirm_from_delivered() -> None:
    """Confirm from Delivered releases escrow, credits farmer wallet, and preserves delivered_at byte-identical."""
    conn = _get_db_conn()
    fw_before = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()["balance_pkr"])
    ord_amt = float(conn.execute("SELECT total_amount_pkr FROM orders WHERE id = ?", (_open_order_id,)).fetchone()["total_amount_pkr"])
    conn.close()

    r = requests.post(
        f"{API_BASE_URL}/orders/{_open_order_id}/confirm-delivery",
        headers=_auth(_sara_token),
    )
    data = r.json().get("data", {})

    conn = _get_db_conn()
    try:
        fw_after = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()["balance_pkr"])
        ord_row = conn.execute(
            "SELECT order_status, delivered_at FROM orders WHERE id = ?", (_open_order_id,)
        ).fetchone()
        esc_row = conn.execute(
            "SELECT escrow_status, delivered_at, release_tx_ref FROM escrow_holdings WHERE order_id = ?",
            (_open_order_id,),
        ).fetchone()
    finally:
        conn.close()

    ok = (
        r.status_code == 200
        and data.get("order_status") == "Completed"
        and data.get("escrow_status") == "RELEASED"
        and str(data.get("release_tx_ref", "")).startswith("TRIGGER:buyer_confirmation;")
        and data.get("delivered_at") == _delivered_timestamp
        and ord_row["order_status"] == "Completed"
        and ord_row["delivered_at"] == _delivered_timestamp
        and esc_row["escrow_status"] == "RELEASED"
        and esc_row["delivered_at"] == _delivered_timestamp
        and abs((fw_after - fw_before) - ord_amt) < 0.01
    )
    _check(
        "TC-LOG-08",
        "Confirm from Delivered releases escrow, credits farmer, preserves delivered_at byte-identical",
        ok,
        f"status={r.status_code} preserved={ord_row['delivered_at'] == _delivered_timestamp} credited={fw_after - fw_before}",
    )


def tc_log_09_confirm_from_escrow_funded_rejected() -> None:
    """Confirm straight from Escrow_Funded and In_Transit rejected with 400."""
    funded_order_id, _ = _create_funded_order("Potato", 100.0, 20.0, 12.0)
    r_conf_funded = requests.post(
        f"{API_BASE_URL}/orders/{funded_order_id}/confirm-delivery",
        headers=_auth(_sara_token),
    )
    funded_ok = (
        r_conf_funded.status_code == 400
        and r_conf_funded.json().get("error") == "Order cannot be confirmed in current status."
    )

    requests.post(f"{API_BASE_URL}/logistics/orders/{funded_order_id}/claim", headers=_auth(_trans_a_token))
    requests.post(f"{API_BASE_URL}/logistics/orders/{funded_order_id}/pickup", headers=_auth(_trans_a_token))
    r_conf_transit = requests.post(
        f"{API_BASE_URL}/orders/{funded_order_id}/confirm-delivery",
        headers=_auth(_sara_token),
    )
    transit_ok = (
        r_conf_transit.status_code == 400
        and r_conf_transit.json().get("error") == "Order cannot be confirmed in current status."
    )

    _check(
        "TC-LOG-09",
        "Confirm from Escrow_Funded / In_Transit rejected with 400 'Order cannot be confirmed in current status.'",
        funded_ok and transit_ok,
        f"funded={r_conf_funded.status_code} in_transit={r_conf_transit.status_code}",
    )


def tc_log_10_cancel_in_transit_rejected_and_dispute_delivered() -> None:
    """Cancel from In_Transit rejected (400); dispute from Delivered accepted and freezes escrow."""
    ord_id, _ = _create_funded_order("Sugarcane", 100.0, 25.0, 15.0)
    requests.post(f"{API_BASE_URL}/logistics/orders/{ord_id}/claim", headers=_auth(_trans_a_token))
    requests.post(f"{API_BASE_URL}/logistics/orders/{ord_id}/pickup", headers=_auth(_trans_a_token))

    # Cancel while In_Transit -> 400
    r_cancel = requests.post(f"{API_BASE_URL}/orders/{ord_id}/cancel", headers=_auth(_sara_token))
    cancel_ok = (
        r_cancel.status_code == 400
        and r_cancel.json().get("error") == "Only Escrow_Funded orders can be cancelled."
    )

    # Deliver -> Delivered, then dispute -> 200 Disputed + DISPUTED frozen
    requests.post(f"{API_BASE_URL}/logistics/orders/{ord_id}/deliver", headers=_auth(_trans_a_token), json={})

    conn = _get_db_conn()
    bw_pre = float(conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = 1").fetchone()["balance_pkr"])
    fw_pre = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()["balance_pkr"])
    conn.close()

    r_disp = requests.post(f"{API_BASE_URL}/orders/{ord_id}/dispute", headers=_auth(_sara_token))

    conn = _get_db_conn()
    bw_post = float(conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = 1").fetchone()["balance_pkr"])
    fw_post = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()["balance_pkr"])
    esc_row = conn.execute("SELECT escrow_status FROM escrow_holdings WHERE order_id = ?", (ord_id,)).fetchone()
    conn.close()

    disp_ok = (
        r_disp.status_code == 200
        and r_disp.json().get("data", {}).get("order_status") == "Disputed"
        and r_disp.json().get("data", {}).get("escrow_status") == "DISPUTED"
        and esc_row["escrow_status"] == "DISPUTED"
        and bw_pre == bw_post
        and fw_pre == fw_post
    )

    _check(
        "TC-LOG-10",
        "Cancel from In_Transit rejected (400); dispute from Delivered freezes escrow (200)",
        cancel_ok and disp_ok,
        f"cancel_400={cancel_ok} disp_200={disp_ok}",
    )


def tc_log_11_detail_visibility_and_no_auto_timeout() -> None:
    """Delivery detail visibility (assigned/parties 200, others 404); dormant auto_release_at; no auto_timeout in backend."""
    # Assigned list includes _open_order_id
    r_assigned = requests.get(f"{API_BASE_URL}/logistics/assigned", headers=_auth(_trans_a_token))
    assigned_ids = {it["order_id"] for it in r_assigned.json().get("data", [])}
    assigned_ok = r_assigned.status_code == 200 and _open_order_id in assigned_ids

    # Party + assigned detail visibility
    r_tr = requests.get(f"{API_BASE_URL}/logistics/orders/{_open_order_id}", headers=_auth(_trans_a_token))
    r_buy = requests.get(f"{API_BASE_URL}/logistics/orders/{_open_order_id}", headers=_auth(_sara_token))
    r_frm = requests.get(f"{API_BASE_URL}/logistics/orders/{_open_order_id}", headers=_auth(_tahir_token))

    detail_tr = r_tr.json().get("data", {})
    parties_ok = (
        r_tr.status_code == 200
        and r_buy.status_code == 200
        and r_frm.status_code == 200
        and detail_tr.get("transporter_name", "").startswith(f"log_trans_a_{RUN_TS}")
        and "temperature_summary" in detail_tr
    )

    # Non-assigned transporter, non-party buyer, non-party farmer -> unified 404
    r_other_tr = requests.get(f"{API_BASE_URL}/logistics/orders/{_open_order_id}", headers=_auth(_trans_b_token))
    r_other_b = requests.get(f"{API_BASE_URL}/logistics/orders/{_open_order_id}", headers=_auth(_other_buyer_token))
    r_other_f = requests.get(f"{API_BASE_URL}/logistics/orders/{_open_order_id}", headers=_auth(_other_farmer_token))
    isolation_ok = (
        r_other_tr.status_code == 404
        and r_other_tr.json().get("error") == "Order not found."
        and r_other_b.status_code == 404
        and r_other_b.json().get("error") == "Order not found."
        and r_other_f.status_code == 404
        and r_other_f.json().get("error") == "Order not found."
    )

    # Dormant auto_release_at & allowlist enforcement: no 'auto_timeout' in backend/;
    # allowlisted release_escrow() call sites only:
    #   1. order_service.py with "buyer_confirmation"
    #   2. admin_service.py with "officer_adjudication"
    auto_present = bool(_auto_release_timestamp)
    auto_timeout_hits = []
    release_calls = []
    for py_file in Path(SCRIPT_DIR).rglob("*.py"):
        # Skip test files themselves when scanning for auto_timeout strings
        if py_file.name.startswith("test_"):
            continue
        text = py_file.read_text(encoding="utf-8", errors="ignore")
        if "auto_timeout" in text:
            auto_timeout_hits.append(str(py_file))
        for m in re.finditer(r"release_escrow\(([^)]*)\)", text):
            snippet = m.group(1)
            # Ignore function def signature
            if "trigger:" not in snippet:
                release_calls.append((py_file.name, snippet))

    expected_allowlist = {
        ("order_service.py", '"buyer_confirmation"'),
        ("admin_service.py", '"officer_adjudication"'),
    }
    observed_allowlist = {
        (
            fname,
            '"buyer_confirmation"'
            if '"buyer_confirmation"' in snippet
            else ('"officer_adjudication"' if '"officer_adjudication"' in snippet else snippet),
        )
        for fname, snippet in release_calls
    }
    grep_ok = (
        len(auto_timeout_hits) == 0
        and len(release_calls) == 2
        and observed_allowlist == expected_allowlist
    )

    _check(
        "TC-LOG-11",
        "Delivery detail RBAC/404 isolation, assigned list, dormant auto_release_at, and zero auto_timeout triggers",
        assigned_ok and parties_ok and isolation_ok and auto_present and grep_ok,
        f"assigned={assigned_ok} parties={parties_ok} iso={isolation_ok} auto={auto_present} grep={grep_ok}",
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
    print("  AGRI-GRID  Logistics Dispatch & Tracking API Test Suite")
    print("=" * 65)

    _ensure_server_running()
    _bootstrap_accounts()

    tests = [
        tc_log_01_open_jobs_and_rbac,
        tc_log_02_claim_happy_path,
        tc_log_03_claim_race_conflict,
        tc_log_04_pickup_happy_path,
        tc_log_05_pickup_guards,
        tc_log_06_deliver_happy_path,
        tc_log_07_deliver_guards,
        tc_log_08_confirm_from_delivered,
        tc_log_09_confirm_from_escrow_funded_rejected,
        tc_log_10_cancel_in_transit_rejected_and_dispute_delivered,
        tc_log_11_detail_visibility_and_no_auto_timeout,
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
        print("\n  All tests passed. Logistics Dispatch & Tracking API verified.")
        sys.exit(0)


if __name__ == "__main__":
    main()
