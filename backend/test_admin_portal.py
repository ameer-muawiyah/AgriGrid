"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    test_admin_portal.py
Module:  Platform Admin Operations & Decision Ledger V&V Suite (Increment 5 Part A)
Version: 1.0  (Increment 5 — Phase 1)
Source:  AG-PLAN-INC5-001 v1.0 APPROVED (§3–§4, §9)
         Documentation/Increment_5_API_Contracts_Delta.md (§2–§3)

Test Coverage (12 Tests)
------------------------
  TC-ADM-01  RBAC guards — all /api/admin/* endpoints return 403 "Access denied." for non-officers, 401 anon
  TC-ADM-02  GET /api/admin/disputes — lists Disputed orders with parties/amounts/statuses, ?order_id=, 400 unknown param
  TC-ADM-03  POST /api/admin/disputes/<id>/adjudicate (release) — farmer + transporter paid, officer_adjudication refs, Completed
  TC-ADM-04  POST /api/admin/disputes/<id>/adjudicate (refund) — buyer refunded crop + fee, officer_adjudication refs, Cancelled
  TC-ADM-05  POST /api/admin/disputes/<id>/adjudicate — non-disputed order rejected with 400 pinned error
  TC-ADM-06  POST /api/admin/disputes/<id>/adjudicate — invalid outcome (incl settle_at_quantity) & empty reason 400s
  TC-ADM-07  POST /api/admin/users/<id>/suspend — blocks login (401), populates suspension columns, writes decision
  TC-ADM-08  POST /api/admin/users/<id>/suspend — self-suspend & officer-target blocked with 400 pinned errors
  TC-ADM-09  POST /api/admin/users/<id>/reinstate — restores login (200), clears suspension columns, writes decision
  TC-ADM-10  POST /api/admin/users — provisions compliance_officer only, new login works, non-officer rejected
  TC-ADM-11  GET /api/admin/audit/* — officer reads + filters succeed, non-officers 403, POST/PUT/DELETE -> 405
  TC-ADM-12  officer_decisions ledger — contains adjudication, suspension, reinstatement, provisioning rows for acting officer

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
_officer_uid: int = 0
_officer2_uid: int = 0
_tr_token: str = ""
_tr_id: int = 0

_disp_release_id: int = 0
_disp_refund_id: int = 0
_non_disputed_id: int = 0

_target_username: str = f"adm_target_{RUN_TS}"
_target_password: str = "TargetPass1!"
_target_uid: int = 0
_target_order_id: int = 0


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

    print(f"[BOOT] Starting dedicated admin portal test server on http://{TEST_HOST}:{TEST_PORT} ...")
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


def _create_order(
    crop_name: str = "Wheat",
    quantity_kg: float = 1000.0,
    price_per_kg: float = 40.0,
    delivery_fee_pkr: float | None = 5000.0,
    deliver: bool = False,
    dispute: bool = False,
) -> int:
    r_crop = requests.post(
        f"{API_BASE_URL}/crops",
        headers=_auth(_tahir_token),
        json={
            "crop_name": crop_name,
            "planting_date": PLANT_DATE,
            "estimated_harvest_date": HARVEST_DATE,
            "acreage": 4.0,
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

    if deliver:
        requests.post(f"{API_BASE_URL}/logistics/orders/{order_id}/claim", headers=_auth(_tr_token))
        requests.post(f"{API_BASE_URL}/logistics/orders/{order_id}/pickup", headers=_auth(_tr_token))
        requests.post(f"{API_BASE_URL}/logistics/orders/{order_id}/deliver", headers=_auth(_tr_token))

    if dispute:
        requests.post(f"{API_BASE_URL}/orders/{order_id}/dispute", headers=_auth(_sara_token))

    return order_id


def _bootstrap_accounts() -> None:
    global _sara_token, _tahir_token, _officer_token, _officer_uid, _officer2_uid
    global _tr_token, _tr_id, _target_uid
    global _disp_release_id, _disp_refund_id, _non_disputed_id, _target_order_id

    _sara_token = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": "sara_buyer", "password": "BuyerPass1"},
    ).json()["token"]
    _tahir_token = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": "tahir_farmer", "password": "FarmSecure1"},
    ).json()["token"]

    off1_user = f"adm_officer_{RUN_TS}"
    off2_user = f"adm_officer2_{RUN_TS}"
    conn = _get_db_conn()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO users (username, password_hash, role, email) VALUES (?, ?, 'compliance_officer', ?)",
            (off1_user, hash_password("OfficerPass1!"), "off1@agrigrid.pk"),
        )
        conn.execute(
            "INSERT OR IGNORE INTO users (username, password_hash, role, email) VALUES (?, ?, 'compliance_officer', ?)",
            (off2_user, hash_password("OfficerPass1!"), "off2@agrigrid.pk"),
        )
        _officer2_uid = int(
            conn.execute("SELECT id FROM users WHERE username = ?", (off2_user,)).fetchone()[0]
        )
        conn.execute("UPDATE buyer_wallets SET balance_pkr = 500000.00 WHERE buyer_id = 1")
        conn.execute("UPDATE farmer_wallets SET balance_pkr = 0.00 WHERE farmer_id = 1")
        conn.commit()
    finally:
        conn.close()

    r_off = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": off1_user, "password": "OfficerPass1!"},
    ).json()
    _officer_token = r_off["token"]
    _officer_uid = int(r_off["user"]["user_id"])

    r_tr_reg = requests.post(
        f"{API_BASE_URL}/auth/register",
        json={
            "username": f"adm_tr_{RUN_TS}",
            "password": "TransPass1!",
            "role": "transporter",
            "full_name": "Admin Test Driver",
            "phone": "03004445566",
            "cnic": "35202-4445566-1",
            "vehicle_type": "Truck",
            "vehicle_plate": "LHR-5501",
        },
    )
    _tr_id = int(r_tr_reg.json()["user"]["transporter_id"])
    requests.post(
        f"{API_BASE_URL}/compliance/verifications/{_tr_id}/approve",
        headers=_auth(_officer_token),
    )
    _tr_token = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": f"adm_tr_{RUN_TS}", "password": "TransPass1!"},
    ).json()["token"]

    r_t_reg = requests.post(
        f"{API_BASE_URL}/auth/register",
        json={
            "username": _target_username,
            "password": _target_password,
            "role": "buyer",
            "company_name": "Target Suspend Co",
            "contact_phone": "03004447788",
            "warehouse_address": "456 Audit Street, Lahore",
        },
    )
    _target_uid = int(r_t_reg.json()["user"]["user_id"])
    _target_order_id = _create_order(crop_name="Rice", quantity_kg=500.0, price_per_kg=30.0, delivery_fee_pkr=3000.0)

    _disp_release_id = _create_order(
        crop_name="Wheat", quantity_kg=1000.0, price_per_kg=50.0, delivery_fee_pkr=5000.0, deliver=True, dispute=True
    )
    _disp_refund_id = _create_order(
        crop_name="Maize", quantity_kg=1000.0, price_per_kg=35.0, delivery_fee_pkr=4000.0, deliver=False, dispute=True
    )
    _non_disputed_id = _create_order(
        crop_name="Tomato", quantity_kg=1000.0, price_per_kg=25.0, delivery_fee_pkr=3000.0, deliver=False, dispute=False
    )


# ---------------------------------------------------------------------------
# TC-ADM-01 .. TC-ADM-12
# ---------------------------------------------------------------------------
def tc_adm_01_rbac_and_auth_guards() -> None:
    """Every admin endpoint rejects farmer/buyer/transporter with 403 'Access denied.' and anon with 401."""
    routes = [
        ("GET", "/admin/disputes"),
        ("POST", f"/admin/disputes/{_disp_release_id}/adjudicate"),
        ("GET", "/admin/users"),
        ("POST", f"/admin/users/{_target_uid}/suspend"),
        ("POST", f"/admin/users/{_target_uid}/reinstate"),
        ("POST", "/admin/users"),
        ("GET", "/admin/audit/orders"),
        ("GET", "/admin/audit/holdings"),
        ("GET", "/admin/audit/decisions"),
    ]
    all_ok = True
    failures: list[str] = []

    for method, path in routes:
        url = f"{API_BASE_URL}{path}"
        r_anon = requests.request(method, url, json={})
        if r_anon.status_code != 401:
            all_ok = False
            failures.append(f"{method} {path} anon={r_anon.status_code}")

        for role_name, tok in (("farmer", _tahir_token), ("buyer", _sara_token), ("transporter", _tr_token)):
            r_role = requests.request(method, url, headers=_auth(tok), json={})
            if r_role.status_code != 403 or r_role.json().get("error") != "Access denied.":
                all_ok = False
                failures.append(f"{method} {path} {role_name}={r_role.status_code}/{r_role.json().get('error')}")

    _check(
        "TC-ADM-01",
        "All /api/admin/* endpoints reject non-officer roles with 403 'Access denied.' and unauthenticated with 401",
        all_ok,
        f"failures={failures}",
    )


def tc_adm_02_list_disputes() -> None:
    """Dispute listing returns disputed orders with parties/amounts/statuses, excludes non-disputed, narrows ?order_id=, rejects unknown params."""
    r_all = requests.get(f"{API_BASE_URL}/admin/disputes", headers=_auth(_officer_token))
    items = r_all.json().get("data", [])
    by_id = {it["order_id"]: it for it in items}

    rel_row = by_id.get(_disp_release_id)
    has_disputes = (
        r_all.status_code == 200
        and _disp_release_id in by_id
        and _disp_refund_id in by_id
        and _non_disputed_id not in by_id
        and rel_row is not None
        and rel_row.get("buyer_username") == "sara_buyer"
        and rel_row.get("farmer_username") == "tahir_farmer"
        and rel_row.get("total_amount_pkr") == 50000.0
        and rel_row.get("escrow_status") == "DISPUTED"
        and rel_row.get("fee_status") == "DISPUTED"
        and "received_quantity_kg" in rel_row
    )

    r_narrow = requests.get(
        f"{API_BASE_URL}/admin/disputes?order_id={_disp_release_id}",
        headers=_auth(_officer_token),
    )
    narrow_items = r_narrow.json().get("data", [])
    narrow_ok = (
        r_narrow.status_code == 200
        and len(narrow_items) == 1
        and narrow_items[0]["order_id"] == _disp_release_id
    )

    r_bad = requests.get(
        f"{API_BASE_URL}/admin/disputes?unknown=1",
        headers=_auth(_officer_token),
    )
    bad_ok = (
        r_bad.status_code == 400
        and r_bad.json().get("error") == "Invalid filter parameters."
    )

    _check(
        "TC-ADM-02",
        "GET /api/admin/disputes lists Disputed orders, excludes non-disputed, supports ?order_id=, rejects unknown params (400)",
        has_disputes and narrow_ok and bad_ok,
        f"count={len(items)} narrow={len(narrow_items)} bad={r_bad.status_code}",
    )


def tc_adm_03_adjudicate_release() -> None:
    """Adjudicate release -> farmer +crop, transporter +fee, officer_adjudication refs, order Completed, decision row written."""
    conn = _get_db_conn()
    try:
        farmer_pre = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()[0])
    finally:
        conn.close()
    tr_pre = float(
        requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tr_token)).json()["data"]["balance_pkr"]
    )

    reason_text = "Cold-chain logs confirmed intact; full delivery completed."
    r_adj = requests.post(
        f"{API_BASE_URL}/admin/disputes/{_disp_release_id}/adjudicate",
        headers=_auth(_officer_token),
        json={"outcome": "release", "reason": reason_text},
    )
    d = r_adj.json().get("data", {})

    conn = _get_db_conn()
    try:
        farmer_post = float(conn.execute("SELECT balance_pkr FROM farmer_wallets WHERE farmer_id = 1").fetchone()[0])
        ord_row = conn.execute("SELECT order_status FROM orders WHERE id = ?", (_disp_release_id,)).fetchone()
        esc_row = conn.execute("SELECT escrow_status, release_tx_ref FROM escrow_holdings WHERE order_id = ?", (_disp_release_id,)).fetchone()
        fee_row = conn.execute("SELECT fee_status, release_tx_ref FROM delivery_fee_holdings WHERE order_id = ?", (_disp_release_id,)).fetchone()
        dec_row = conn.execute(
            "SELECT * FROM officer_decisions WHERE decision_type = 'adjudication' AND subject_id = ?",
            (_disp_release_id,),
        ).fetchone()
    finally:
        conn.close()
    tr_post = float(
        requests.get(f"{API_BASE_URL}/transporter/wallet", headers=_auth(_tr_token)).json()["data"]["balance_pkr"]
    )

    expected_crop_ref = f"TRIGGER:officer_adjudication;REF:TX-{_disp_release_id}-SETTLE"
    expected_fee_ref = f"TRIGGER:officer_adjudication;REF:TX-{_disp_release_id}-FEE"

    ok = (
        r_adj.status_code == 200
        and d.get("order_status") == "Completed"
        and d.get("escrow_status") == "RELEASED"
        and d.get("fee_status") == "RELEASED"
        and d.get("release_tx_ref") == expected_crop_ref
        and d.get("fee_release_tx_ref") == expected_fee_ref
        and farmer_post == farmer_pre + 50000.0
        and tr_post == tr_pre + 5000.0
        and ord_row["order_status"] == "Completed"
        and esc_row["escrow_status"] == "RELEASED"
        and esc_row["release_tx_ref"] == expected_crop_ref
        and fee_row["fee_status"] == "RELEASED"
        and fee_row["release_tx_ref"] == expected_fee_ref
        and dec_row is not None
        and dec_row["outcome"] == "release"
        and dec_row["reason"] == reason_text
        and dec_row["officer_user_id"] == _officer_uid
    )

    _check(
        "TC-ADM-03",
        "Adjudicate release: farmer +50k, transporter +5k, officer_adjudication refs, Completed, decision written",
        ok,
        f"status={r_adj.status_code} farmer_delta={farmer_post - farmer_pre} tr_delta={tr_post - tr_pre}",
    )


def tc_adm_04_adjudicate_refund() -> None:
    """Adjudicate refund -> buyer refunded crop + fee with officer_adjudication refs, order Cancelled, decision row written."""
    conn = _get_db_conn()
    try:
        buyer_pre = float(conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = 1").fetchone()[0])
    finally:
        conn.close()

    reason_text = "Seller failed dispatch before deadline; refund buyer in full."
    r_adj = requests.post(
        f"{API_BASE_URL}/admin/disputes/{_disp_refund_id}/adjudicate",
        headers=_auth(_officer_token),
        json={"outcome": "refund", "reason": reason_text},
    )
    d = r_adj.json().get("data", {})

    conn = _get_db_conn()
    try:
        buyer_post = float(conn.execute("SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = 1").fetchone()[0])
        ord_row = conn.execute("SELECT order_status FROM orders WHERE id = ?", (_disp_refund_id,)).fetchone()
        esc_row = conn.execute("SELECT escrow_status, release_tx_ref FROM escrow_holdings WHERE order_id = ?", (_disp_refund_id,)).fetchone()
        fee_row = conn.execute("SELECT fee_status, released_at, release_tx_ref FROM delivery_fee_holdings WHERE order_id = ?", (_disp_refund_id,)).fetchone()
        dec_row = conn.execute(
            "SELECT * FROM officer_decisions WHERE decision_type = 'adjudication' AND subject_id = ?",
            (_disp_refund_id,),
        ).fetchone()
    finally:
        conn.close()

    expected_crop_ref = f"TRIGGER:officer_adjudication;REF:TX-{_disp_refund_id}-REFUND"
    expected_fee_ref = f"TRIGGER:officer_adjudication;REF:TX-{_disp_refund_id}-FEE-REFUND"

    ok = (
        r_adj.status_code == 200
        and d.get("order_status") == "Cancelled"
        and d.get("escrow_status") == "REFUNDED"
        and d.get("fee_status") == "REFUNDED"
        and d.get("refund_tx_ref") == expected_crop_ref
        and d.get("fee_refund_tx_ref") == expected_fee_ref
        and buyer_post == buyer_pre + 35000.0 + 4000.0
        and ord_row["order_status"] == "Cancelled"
        and esc_row["escrow_status"] == "REFUNDED"
        and esc_row["release_tx_ref"] == expected_crop_ref
        and fee_row["fee_status"] == "REFUNDED"
        and fee_row["released_at"] is None
        and fee_row["release_tx_ref"] == expected_fee_ref
        and dec_row is not None
        and dec_row["outcome"] == "refund"
        and dec_row["reason"] == reason_text
        and dec_row["officer_user_id"] == _officer_uid
    )

    _check(
        "TC-ADM-04",
        "Adjudicate refund: buyer +39k (35k crop + 4k fee), officer_adjudication refs, Cancelled, decision written",
        ok,
        f"status={r_adj.status_code} buyer_delta={buyer_post - buyer_pre}",
    )


def tc_adm_05_adjudicate_non_disputed_rejected() -> None:
    """Adjudicating a non-disputed order -> 400 'Only disputed orders can be adjudicated.' (and missing -> 404)."""
    r_non = requests.post(
        f"{API_BASE_URL}/admin/disputes/{_non_disputed_id}/adjudicate",
        headers=_auth(_officer_token),
        json={"outcome": "release", "reason": "Attempt on active order"},
    )
    r_miss = requests.post(
        f"{API_BASE_URL}/admin/disputes/999999/adjudicate",
        headers=_auth(_officer_token),
        json={"outcome": "release", "reason": "Missing order"},
    )
    ok = (
        r_non.status_code == 400
        and r_non.json().get("error") == "Only disputed orders can be adjudicated."
        and r_miss.status_code == 404
        and r_miss.json().get("error") == "Order not found."
    )
    _check(
        "TC-ADM-05",
        "Non-disputed order returns 400 'Only disputed orders can be adjudicated.'; missing order returns 404",
        ok,
        f"non_disp={r_non.status_code}/{r_non.json().get('error')} miss={r_miss.status_code}",
    )


def tc_adm_06_invalid_outcome_and_missing_reason() -> None:
    """Unknown outcome -> 400; settle_at_quantity without settled_quantity_kg -> 400; empty reason -> 400."""
    disp_guard_id = _create_order(
        crop_name="Potato", quantity_kg=500.0, price_per_kg=30.0, delivery_fee_pkr=3000.0, deliver=False, dispute=True
    )

    r_bad_out = requests.post(
        f"{API_BASE_URL}/admin/disputes/{disp_guard_id}/adjudicate",
        headers=_auth(_officer_token),
        json={"outcome": "settle_at_quantity", "reason": "Missing settled_quantity_kg"},
    )
    r_unk_out = requests.post(
        f"{API_BASE_URL}/admin/disputes/{disp_guard_id}/adjudicate",
        headers=_auth(_officer_token),
        json={"outcome": "split", "reason": "Unknown outcome"},
    )
    r_empty_adj = requests.post(
        f"{API_BASE_URL}/admin/disputes/{disp_guard_id}/adjudicate",
        headers=_auth(_officer_token),
        json={"outcome": "release", "reason": "   "},
    )
    r_empty_susp = requests.post(
        f"{API_BASE_URL}/admin/users/{_target_uid}/suspend",
        headers=_auth(_officer_token),
        json={"reason": ""},
    )

    ok = (
        r_bad_out.status_code == 400
        and r_bad_out.json().get("error") == "Received quantity must be a valid amount."
        and r_unk_out.status_code == 400
        and r_unk_out.json().get("error") == "Invalid adjudication outcome."
        and r_empty_adj.status_code == 400
        and r_empty_adj.json().get("error") == "A reason is required for every platform decision."
        and r_empty_susp.status_code == 400
        and r_empty_susp.json().get("error") == "A reason is required for every platform decision."
    )
    _check(
        "TC-ADM-06",
        "Unknown outcome -> 400; settle_at_quantity without qty -> 400 'Received quantity...'; blank reason -> 400",
        ok,
        f"settle_at_qty={r_bad_out.status_code} unk={r_unk_out.status_code} adj_blank={r_empty_adj.status_code} susp_blank={r_empty_susp.status_code}",
    )


def tc_adm_07_suspend_blocks_login() -> None:
    """Suspension blocks target login (401), populates suspension metadata, leaves orders untouched, writes decision."""
    reason_text = "Repeated dispatch cancellations without cause."
    r_susp = requests.post(
        f"{API_BASE_URL}/admin/users/{_target_uid}/suspend",
        headers=_auth(_officer_token),
        json={"reason": reason_text},
    )
    d = r_susp.json().get("data", {})

    r_login = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": _target_username, "password": _target_password},
    )

    conn = _get_db_conn()
    try:
        u_row = conn.execute(
            "SELECT is_active, suspended_reason, suspended_by, suspended_at FROM users WHERE id = ?",
            (_target_uid,),
        ).fetchone()
        ord_row = conn.execute(
            "SELECT order_status FROM orders WHERE id = ?",
            (_target_order_id,),
        ).fetchone()
        dec_row = conn.execute(
            "SELECT * FROM officer_decisions WHERE decision_type = 'suspension' AND subject_id = ?",
            (_target_uid,),
        ).fetchone()
    finally:
        conn.close()

    ok = (
        r_susp.status_code == 200
        and d.get("is_active") == 0
        and d.get("suspended_reason") == reason_text
        and d.get("suspended_by") == _officer_uid
        and bool(d.get("suspended_at"))
        and r_login.status_code == 401
        and r_login.json().get("error") == "Invalid credentials."
        and u_row["is_active"] == 0
        and u_row["suspended_reason"] == reason_text
        and u_row["suspended_by"] == _officer_uid
        and bool(u_row["suspended_at"])
        and ord_row["order_status"] == "Escrow_Funded"
        and dec_row is not None
        and dec_row["officer_user_id"] == _officer_uid
    )
    _check(
        "TC-ADM-07",
        "Suspension disables login (401), populates suspension fields, leaves orders untouched, writes decision",
        ok,
        f"susp={r_susp.status_code} login={r_login.status_code} order_status={ord_row['order_status']}",
    )


def tc_adm_08_suspend_self_and_officer_guards() -> None:
    """Self-suspension & officer-target suspension rejected with pinned 400 error strings."""
    r_self = requests.post(
        f"{API_BASE_URL}/admin/users/{_officer_uid}/suspend",
        headers=_auth(_officer_token),
        json={"reason": "Self-suspend attempt"},
    )
    r_off = requests.post(
        f"{API_BASE_URL}/admin/users/{_officer2_uid}/suspend",
        headers=_auth(_officer_token),
        json={"reason": "Suspend peer officer attempt"},
    )
    ok = (
        r_self.status_code == 400
        and r_self.json().get("error") == "You cannot suspend your own account."
        and r_off.status_code == 400
        and r_off.json().get("error") == "Platform operator accounts cannot be suspended through the console."
    )
    _check(
        "TC-ADM-08",
        "Suspend guards: self -> 400 pinned error; compliance_officer target -> 400 pinned error",
        ok,
        f"self={r_self.status_code}/{r_self.json().get('error')} off={r_off.status_code}/{r_off.json().get('error')}",
    )


def tc_adm_09_reinstate_restores_login() -> None:
    """Reinstatement restores login, clears suspension columns to NULL, and records decision row."""
    r_rein = requests.post(
        f"{API_BASE_URL}/admin/users/{_target_uid}/reinstate",
        headers=_auth(_officer_token),
        json={"reason": "Compliance appeal reviewed and approved."},
    )
    d = r_rein.json().get("data", {})

    r_login = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": _target_username, "password": _target_password},
    )

    conn = _get_db_conn()
    try:
        u_row = conn.execute(
            "SELECT is_active, suspended_reason, suspended_by, suspended_at FROM users WHERE id = ?",
            (_target_uid,),
        ).fetchone()
        dec_row = conn.execute(
            "SELECT * FROM officer_decisions WHERE decision_type = 'reinstatement' AND subject_id = ?",
            (_target_uid,),
        ).fetchone()
    finally:
        conn.close()

    ok = (
        r_rein.status_code == 200
        and d.get("is_active") == 1
        and d.get("suspended_reason") is None
        and d.get("suspended_by") is None
        and d.get("suspended_at") is None
        and r_login.status_code == 200
        and bool(r_login.json().get("token"))
        and u_row["is_active"] == 1
        and u_row["suspended_reason"] is None
        and u_row["suspended_by"] is None
        and u_row["suspended_at"] is None
        and dec_row is not None
        and dec_row["officer_user_id"] == _officer_uid
    )
    _check(
        "TC-ADM-09",
        "Reinstatement sets is_active=1, clears suspension columns, restores login, writes decision",
        ok,
        f"rein={r_rein.status_code} login={r_login.status_code}",
    )


def tc_adm_10_provision_officer() -> None:
    """Provisioning creates compliance_officer only (logs in + accesses admin), rejects non-officer roles, writes decision."""
    new_off_user = f"adm_prov_{RUN_TS}"
    new_off_pass = "OpsOfficer1!"

    r_prov = requests.post(
        f"{API_BASE_URL}/admin/users",
        headers=_auth(_officer_token),
        json={
            "username": new_off_user,
            "password": new_off_pass,
            "email": "prov@agrigrid.pk",
            "role": "compliance_officer",
            "reason": "Provision second platform administrator.",
        },
    )
    prov_data = r_prov.json().get("data", {})

    r_login = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": new_off_user, "password": new_off_pass},
    )
    new_tok = r_login.json().get("token", "")
    r_adm = requests.get(f"{API_BASE_URL}/admin/users", headers=_auth(new_tok))

    # Reject non-officer role
    r_bad_role = requests.post(
        f"{API_BASE_URL}/admin/users",
        headers=_auth(_officer_token),
        json={
            "username": f"bad_role_{RUN_TS}",
            "password": "OpsOfficer1!",
            "role": "farmer",
        },
    )
    # Reject weak password & duplicate username
    r_weak = requests.post(
        f"{API_BASE_URL}/admin/users",
        headers=_auth(_officer_token),
        json={
            "username": f"weak_off_{RUN_TS}",
            "password": "weak",
            "role": "compliance_officer",
        },
    )
    r_dup = requests.post(
        f"{API_BASE_URL}/admin/users",
        headers=_auth(_officer_token),
        json={
            "username": new_off_user,
            "password": new_off_pass,
            "role": "compliance_officer",
        },
    )

    conn = _get_db_conn()
    try:
        dec_row = conn.execute(
            "SELECT * FROM officer_decisions WHERE decision_type = 'provisioning' AND subject_id = ?",
            (prov_data.get("id", -1),),
        ).fetchone()
    finally:
        conn.close()

    ok = (
        r_prov.status_code == 201
        and prov_data.get("role") == "compliance_officer"
        and r_login.status_code == 200
        and r_adm.status_code == 200
        and r_bad_role.status_code == 400
        and r_weak.status_code == 400
        and r_dup.status_code == 409
        and r_dup.json().get("error") == "Username already exists."
        and dec_row is not None
        and dec_row["officer_user_id"] == _officer_uid
    )
    _check(
        "TC-ADM-10",
        "Provisioning creates working compliance_officer, rejects other roles/weak pw/duplicates, writes decision",
        ok,
        f"prov={r_prov.status_code} login={r_login.status_code} adm={r_adm.status_code} bad_role={r_bad_role.status_code}",
    )


def tc_adm_11_audit_readonly_endpoints() -> None:
    """Audit endpoints return filtered data for officer, reject non-officers (403), reject writes (405)."""
    r_ord = requests.get(f"{API_BASE_URL}/admin/audit/orders", headers=_auth(_officer_token))
    r_ord_f = requests.get(f"{API_BASE_URL}/admin/audit/orders?status=Completed", headers=_auth(_officer_token))
    r_hld = requests.get(f"{API_BASE_URL}/admin/audit/holdings", headers=_auth(_officer_token))
    r_dec = requests.get(f"{API_BASE_URL}/admin/audit/decisions", headers=_auth(_officer_token))

    reads_ok = (
        r_ord.status_code == 200
        and isinstance(r_ord.json().get("data"), list)
        and r_ord_f.status_code == 200
        and all(it["order_status"] == "Completed" for it in r_ord_f.json().get("data", []))
        and r_hld.status_code == 200
        and len(r_hld.json().get("data", [])) >= 1
        and r_dec.status_code == 200
        and len(r_dec.json().get("data", [])) >= 4
    )

    rbac_ok = True
    writes_ok = True
    for ep in ("/admin/audit/orders", "/admin/audit/holdings", "/admin/audit/decisions"):
        if requests.get(f"{API_BASE_URL}{ep}", headers=_auth(_sara_token)).status_code != 403:
            rbac_ok = False
        if requests.post(f"{API_BASE_URL}{ep}", headers=_auth(_officer_token), json={}).status_code != 405:
            writes_ok = False

    _check(
        "TC-ADM-11",
        "Audit endpoints return data + support filters for officer, reject non-officers (403), block POST (405)",
        reads_ok and rbac_ok and writes_ok,
        f"reads_ok={reads_ok} rbac_ok={rbac_ok} writes_ok={writes_ok}",
    )


def tc_adm_12_decision_ledger_completeness() -> None:
    """officer_decisions records adjudication, suspension, reinstatement, and provisioning rows naming acting officer."""
    r_dec = requests.get(f"{API_BASE_URL}/admin/audit/decisions", headers=_auth(_officer_token))
    items = r_dec.json().get("data", [])

    types_seen = {it["decision_type"] for it in items}
    expected_types = {"adjudication", "suspension", "reinstatement", "provisioning"}
    all_named = all(
        it["officer_user_id"] == _officer_uid and bool(it["officer_username"]) and bool(it["reason"])
        for it in items
    )

    conn = _get_db_conn()
    try:
        db_types = {
            r[0]
            for r in conn.execute("SELECT DISTINCT decision_type FROM officer_decisions").fetchall()
        }
    finally:
        conn.close()

    ok = (
        r_dec.status_code == 200
        and expected_types.issubset(types_seen)
        and expected_types.issubset(db_types)
        and all_named
    )
    _check(
        "TC-ADM-12",
        "officer_decisions holds adjudication, suspension, reinstatement, and provisioning rows naming acting officer",
        ok,
        f"types={sorted(types_seen)} total={len(items)} all_named={all_named}",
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
    print("  AGRI-GRID  Platform Admin Portal Verification Suite (Inc 5)")
    print("=" * 65)

    _ensure_server_running()
    _bootstrap_accounts()

    tests = [
        tc_adm_01_rbac_and_auth_guards,
        tc_adm_02_list_disputes,
        tc_adm_03_adjudicate_release,
        tc_adm_04_adjudicate_refund,
        tc_adm_05_adjudicate_non_disputed_rejected,
        tc_adm_06_invalid_outcome_and_missing_reason,
        tc_adm_07_suspend_blocks_login,
        tc_adm_08_suspend_self_and_officer_guards,
        tc_adm_09_reinstate_restores_login,
        tc_adm_10_provision_officer,
        tc_adm_11_audit_readonly_endpoints,
        tc_adm_12_decision_ledger_completeness,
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
        print("\n  All tests passed. Platform Admin Portal API verified.")
        sys.exit(0)


if __name__ == "__main__":
    main()
