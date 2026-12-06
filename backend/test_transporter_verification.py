"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    test_transporter_verification.py
Module:  Transporter Onboarding & Verification Suite (Inc-3 Amendment A1 V&V)
Version: 1.0  (Increment 3 — Phase 5)
Source:  AG-PLAN-INC3-001 Amendment A1 (§4–§11) / Decision D-INC3-02

Test Coverage (9 Tests)
-----------------------
  TC-TRN-01  POST /api/auth/register — Valid transporter registration (201, pending, normalized CNIC/phone/plate)
  TC-TRN-02  POST /api/auth/register — Missing fields, malformed CNIC/phone, invalid vehicle_type -> 400
  TC-TRN-03  POST /api/auth/register — Duplicate normalized CNIC / phone -> 409
  TC-TRN-04  POST /api/logistics/orders/<id>/claim — Pending transporter blocked (403)
  TC-TRN-05  GET /api/compliance/verifications — Officer (200), farmer/buyer/transporter (403), anon (401)
  TC-TRN-06  POST /api/compliance/verifications/<id>/approve — Verified, method=officer_review; claim succeeds (201)
  TC-TRN-07  POST /api/compliance/verifications/<id>/reject — Empty reason (400), reject + claim 403, non-pending approve 409
  TC-TRN-08  Seed regression — ali_transporter verified & claims (201); compliance_officer logs in
  TC-TRN-09  GET /dashboard/transporter & /dashboard/compliance — verification_status/reason & summary counts

Usage
-----
  python backend/test_transporter_verification.py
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
from database import init_db  # noqa: E402

# ---------------------------------------------------------------------------
# Server configuration (isolated port 5006 — never attaches to port 5000)
# ---------------------------------------------------------------------------
TEST_HOST = os.environ.get("AGRIGRID_TEST_HOST", "127.0.0.1")
TEST_PORT = int(os.environ.get("AGRIGRID_TEST_PORT", "5006"))
API_BASE_URL = os.environ.get("API_BASE_URL", f"http://{TEST_HOST}:{TEST_PORT}/api")
ROOT_BASE_URL = f"http://{TEST_HOST}:{TEST_PORT}"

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

_tr1_username: str = f"trn_one_{RUN_TS}"
_tr1_token: str = ""
_tr1_id: int = 0

_tr2_username: str = f"trn_two_{RUN_TS}"
_tr2_token: str = ""
_tr2_id: int = 0

_order_claim_id: int = 0
_order_reject_id: int = 0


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
    global API_BASE_URL, ROOT_BASE_URL
    if _probe_server(API_BASE_URL, timeout=1.0):
        print(f"[BOOT] Target server already active on {API_BASE_URL}")
        return

    print(f"[BOOT] Starting dedicated verification server on http://{TEST_HOST}:{TEST_PORT} ...")
    app = create_app()
    server_thread = threading.Thread(
        target=lambda: app.run(host=TEST_HOST, port=TEST_PORT, debug=False, use_reloader=False),
        daemon=True,
    )
    server_thread.start()

    ROOT_BASE_URL = f"http://{TEST_HOST}:{TEST_PORT}"
    API_BASE_URL = f"{ROOT_BASE_URL}/api"
    if not _probe_server(API_BASE_URL, timeout=15.0):
        print(f"[FATAL] Could not connect to test server on {API_BASE_URL}")
        sys.exit(1)
    print(f"[BOOT] Server ready at {API_BASE_URL}\n")


def _create_funded_order(crop_name: str = "Wheat") -> int:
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
            "quantity_kg": 100.0,
        },
    )
    listing_id = int(r_crop.json()["data"]["listing_id"])
    requests.put(
        f"{API_BASE_URL}/crops/{listing_id}",
        headers=_auth(_tahir_token),
        json={"asking_price_per_kg": 20.0},
    )
    r_ord = requests.post(
        f"{API_BASE_URL}/orders",
        headers=_auth(_sara_token),
        json={
            "listing_id": listing_id,
            "ordered_quantity_kg": 100.0,
            "destination_warehouse": "Metro Central Hub, Lahore",
            "max_temperature_celsius": 8.0,
        },
    )
    return int(r_ord.json()["data"]["order_id"])


def _bootstrap_accounts() -> None:
    global _sara_token, _tahir_token, _officer_token, _officer_uid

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

    off_user = f"trn_officer_{RUN_TS}"
    conn = _get_db_conn()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO users (username, password_hash, role) VALUES (?, ?, 'compliance_officer')",
            (off_user, hash_password("OfficerPass1!")),
        )
        conn.commit()
    finally:
        conn.close()
    r_login = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": off_user, "password": "OfficerPass1!"},
    )
    _officer_token = r_login.json()["token"]
    _officer_uid = int(r_login.json()["user"]["user_id"])


# ---------------------------------------------------------------------------
# TC-TRN-01 .. TC-TRN-09 (Amendment A1 §11)
# ---------------------------------------------------------------------------
def tc_trn_01_register_pending_and_login() -> None:
    """Register transporter with dashed CNIC / +92 phone -> 201 pending normalized profile; login works."""
    global _tr1_token, _tr1_id

    r_reg = requests.post(
        f"{API_BASE_URL}/auth/register",
        json={
            "username": _tr1_username,
            "password": "TransPass1!",
            "role": "transporter",
            "full_name": "  Imran Siddiqui  ",
            "phone": "+92 301-9876543",
            "cnic": "35202-7654321-1",
            "vehicle_type": "Truck",
            "vehicle_plate": "lea-9001",
        },
    )
    body = r_reg.json()
    user = body.get("user", {})
    _tr1_id = int(user.get("transporter_id", 0))

    r_login = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": _tr1_username, "password": "TransPass1!"},
    )
    _tr1_token = r_login.json().get("token", "")

    conn = _get_db_conn()
    try:
        prof = conn.execute(
            """
            SELECT full_name, phone, cnic, vehicle_type, vehicle_plate, verification_status
              FROM transporters
             WHERE id = ?
            """,
            (_tr1_id,),
        ).fetchone()
    finally:
        conn.close()

    ok = (
        r_reg.status_code == 201
        and body.get("success") is True
        and body.get("message") == "Transporter registration successful. Your account is pending verification."
        and user.get("role") == "transporter"
        and user.get("farmer_id") is None
        and user.get("buyer_id") is None
        and user.get("verification_status") == "pending"
        and r_login.status_code == 200
        and bool(_tr1_token)
        and prof is not None
        and prof["full_name"] == "Imran Siddiqui"
        and prof["phone"] == "03019876543"
        and prof["cnic"] == "3520276543211"
        and prof["vehicle_type"] == "Truck"
        and prof["vehicle_plate"] == "LEA-9001"
        and prof["verification_status"] == "pending"
    )
    _check(
        "TC-TRN-01",
        "Register transporter -> 201 pending, CNIC/phone/plate normalized, login succeeds",
        ok,
        f"status={r_reg.status_code} cnic={prof['cnic'] if prof else None} phone={prof['phone'] if prof else None}",
    )


def tc_trn_02_validation_failures() -> None:
    """Missing/partial fields -> 400 pinned string; malformed CNIC/phone or unknown vehicle_type -> 400."""
    req_err = "Transporter name, phone, CNIC, vehicle type, and plate number are required."
    fmt_err = "Invalid transporter details."

    base = {
        "username": f"trn_bad_{RUN_TS}",
        "password": "TransPass1!",
        "role": "transporter",
        "full_name": "Bilal Raza",
        "phone": "03011112233",
        "cnic": "3520211112233",
        "vehicle_type": "Van",
        "vehicle_plate": "KHI-4411",
    }

    missing_payload = dict(base)
    missing_payload.pop("vehicle_plate")
    r_missing = requests.post(f"{API_BASE_URL}/auth/register", json=missing_payload)
    missing_ok = r_missing.status_code == 400 and r_missing.json().get("error") == req_err

    bad_variants = [
        {**base, "cnic": "12345"},
        {**base, "phone": "04001234567"},
        {**base, "vehicle_type": "Helicopter"},
        {**base, "full_name": "Ab"},
        {**base, "vehicle_plate": "X*1"},
    ]
    fmt_ok = all(
        (lambda r: r.status_code == 400 and r.json().get("error") == fmt_err)(
            requests.post(f"{API_BASE_URL}/auth/register", json=p)
        )
        for p in bad_variants
    )

    op_err = "This role is provisioned by the platform operator and cannot be self-registered."
    r_op_comp = requests.post(
        f"{API_BASE_URL}/auth/register",
        json={"username": f"trn_op_c_{RUN_TS}", "password": "OfficerPass1!", "role": "compliance_officer"},
    )
    r_op_agro = requests.post(
        f"{API_BASE_URL}/auth/register",
        json={"username": f"trn_op_a_{RUN_TS}", "password": "AgroPass1!", "role": "agronomist"},
    )
    op_ok = (
        r_op_comp.status_code == 400
        and r_op_comp.json().get("error") == op_err
        and r_op_agro.status_code == 400
        and r_op_agro.json().get("error") == op_err
    )

    _check(
        "TC-TRN-02",
        "Partial fields, malformed CNIC/phone/vehicle_type, and operator roles rejected with exact 400 strings",
        missing_ok and fmt_ok and op_ok,
        f"missing={r_missing.status_code} fmt_ok={fmt_ok} op_ok={op_ok}",
    )


def tc_trn_03_duplicate_cnic_and_phone() -> None:
    """Duplicate normalized CNIC and duplicate phone return 409 with pinned strings."""
    r_cnic = requests.post(
        f"{API_BASE_URL}/auth/register",
        json={
            "username": f"trn_dupcnic_{RUN_TS}",
            "password": "TransPass1!",
            "role": "transporter",
            "full_name": "Another Driver",
            "phone": "03331234560",
            "cnic": "3520276543211",  # undashed duplicate of TC-TRN-01's dashed CNIC
            "vehicle_type": "Pickup",
            "vehicle_plate": "LHR-8822",
        },
    )
    cnic_ok = r_cnic.status_code == 409 and r_cnic.json().get("error") == "CNIC is already registered."

    r_phone = requests.post(
        f"{API_BASE_URL}/auth/register",
        json={
            "username": f"trn_dupphone_{RUN_TS}",
            "password": "TransPass1!",
            "role": "transporter",
            "full_name": "Another Driver",
            "phone": "03019876543",  # duplicate of TC-TRN-01's +92 normalized phone
            "cnic": "3520276543299",
            "vehicle_type": "Pickup",
            "vehicle_plate": "LHR-8823",
        },
    )
    phone_ok = (
        r_phone.status_code == 409
        and r_phone.json().get("error") == "Phone number is already registered."
    )

    _check(
        "TC-TRN-03",
        "Duplicate normalized CNIC (409) and duplicate phone (409) rejected",
        cnic_ok and phone_ok,
        f"cnic={r_cnic.status_code} phone={r_phone.status_code}",
    )


def tc_trn_04_pending_claim_blocked() -> None:
    """Pending transporter attempting to claim a funded order receives 403 pending string."""
    global _order_claim_id
    _order_claim_id = _create_funded_order("Wheat")

    r_claim = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_order_claim_id}/claim",
        headers=_auth(_tr1_token),
    )
    ok = (
        r_claim.status_code == 403
        and r_claim.json().get("error") == "Your transporter account is pending verification."
    )
    _check(
        "TC-TRN-04",
        "Pending transporter claim refused with 403 pending message",
        ok,
        f"status={r_claim.status_code} error='{r_claim.json().get('error')}'",
    )


def tc_trn_05_verifications_list_rbac() -> None:
    """GET /api/compliance/verifications: officer 200; farmer/buyer/transporter 403; anon 401."""
    r_off = requests.get(
        f"{API_BASE_URL}/compliance/verifications?status=pending",
        headers=_auth(_officer_token),
    )
    off_items = r_off.json().get("data", [])
    required_keys = {
        "transporter_id",
        "user_id",
        "username",
        "full_name",
        "phone",
        "cnic",
        "vehicle_type",
        "vehicle_plate",
        "verification_status",
        "verification_method",
        "verified_at",
        "rejection_reason",
        "created_at",
    }
    tr1_row = next((it for it in off_items if it["transporter_id"] == _tr1_id), None)
    off_ok = (
        r_off.status_code == 200
        and tr1_row is not None
        and required_keys.issubset(tr1_row.keys())
    )

    r_bad_filter = requests.get(
        f"{API_BASE_URL}/compliance/verifications?status=unknown",
        headers=_auth(_officer_token),
    )
    bad_filter_ok = r_bad_filter.status_code == 400

    r_f = requests.get(f"{API_BASE_URL}/compliance/verifications", headers=_auth(_tahir_token))
    r_b = requests.get(f"{API_BASE_URL}/compliance/verifications", headers=_auth(_sara_token))
    r_t = requests.get(f"{API_BASE_URL}/compliance/verifications", headers=_auth(_tr1_token))
    r_a = requests.get(f"{API_BASE_URL}/compliance/verifications")

    rbac_ok = (
        r_f.status_code == 403
        and r_b.status_code == 403
        and r_t.status_code == 403
        and r_a.status_code == 401
    )

    _check(
        "TC-TRN-05",
        "Verifications list: officer 200 (all keys), invalid filter 400, other roles 403, anon 401",
        off_ok and bad_filter_ok and rbac_ok,
        f"off_ok={off_ok} bad_filter={r_bad_filter.status_code} rbac={rbac_ok}",
    )


def tc_trn_06_approve_unlocks_claim() -> None:
    """Approve sets verified + officer_review + verified_by; transporter then claims (201)."""
    r_app = requests.post(
        f"{API_BASE_URL}/compliance/verifications/{_tr1_id}/approve",
        headers=_auth(_officer_token),
    )
    app_data = r_app.json().get("data", {})

    conn = _get_db_conn()
    try:
        db_row = conn.execute(
            "SELECT verification_status, verification_method, verified_by, verified_at FROM transporters WHERE id = ?",
            (_tr1_id,),
        ).fetchone()
    finally:
        conn.close()

    r_claim = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_order_claim_id}/claim",
        headers=_auth(_tr1_token),
    )

    ok = (
        r_app.status_code == 200
        and app_data.get("verification_status") == "verified"
        and app_data.get("verification_method") == "officer_review"
        and bool(app_data.get("verified_at"))
        and db_row["verification_status"] == "verified"
        and db_row["verification_method"] == "officer_review"
        and db_row["verified_by"] == _officer_uid
        and r_claim.status_code == 201
    )
    _check(
        "TC-TRN-06",
        "Approve sets verified/officer_review/verified_by and unlocks claiming (201)",
        ok,
        f"app={r_app.status_code} verified_by={db_row['verified_by']} claim={r_claim.status_code}",
    )


def tc_trn_07_reject_flow_and_non_pending_409() -> None:
    """Empty reason -> 400; reject -> 200 & claim -> 403 rejected; approve non-pending -> 409."""
    global _tr2_token, _tr2_id, _order_reject_id

    r_reg2 = requests.post(
        f"{API_BASE_URL}/auth/register",
        json={
            "username": _tr2_username,
            "password": "TransPass1!",
            "role": "transporter",
            "full_name": "Usman Tariq",
            "phone": "03025556677",
            "cnic": "35202-8889991-3",
            "vehicle_type": "Tractor Trolley",
            "vehicle_plate": "MUL-7721",
        },
    )
    _tr2_id = int(r_reg2.json()["user"]["transporter_id"])
    _tr2_token = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": _tr2_username, "password": "TransPass1!"},
    ).json()["token"]

    # 1. Missing/empty reason -> 400
    r_empty = requests.post(
        f"{API_BASE_URL}/compliance/verifications/{_tr2_id}/reject",
        headers=_auth(_officer_token),
        json={"reason": "   "},
    )
    empty_ok = (
        r_empty.status_code == 400
        and r_empty.json().get("error") == "A rejection reason is required."
    )

    # 2. Valid reject -> 200 rejected
    reason_text = "CNIC digits do not match vehicle registration."
    r_rej = requests.post(
        f"{API_BASE_URL}/compliance/verifications/{_tr2_id}/reject",
        headers=_auth(_officer_token),
        json={"reason": reason_text},
    )
    rej_data = r_rej.json().get("data", {})
    rej_ok = (
        r_rej.status_code == 200
        and rej_data.get("verification_status") == "rejected"
        and rej_data.get("verification_method") == "officer_review"
        and rej_data.get("rejection_reason") == reason_text
    )

    # 3. Rejected transporter claims funded order -> 403
    _order_reject_id = _create_funded_order("Rice")
    r_claim = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_order_reject_id}/claim",
        headers=_auth(_tr2_token),
    )
    claim_403 = (
        r_claim.status_code == 403
        and r_claim.json().get("error") == "Your transporter verification was rejected."
    )

    # 4. Approving non-pending profile (rejected _tr2_id & verified _tr1_id) -> 409; unknown id -> 404
    r_reapp = requests.post(
        f"{API_BASE_URL}/compliance/verifications/{_tr2_id}/approve",
        headers=_auth(_officer_token),
    )
    r_unk = requests.post(
        f"{API_BASE_URL}/compliance/verifications/999999/approve",
        headers=_auth(_officer_token),
    )
    non_pending_409 = (
        r_reapp.status_code == 409
        and r_reapp.json().get("error") == "Transporter is not pending verification."
        and r_unk.status_code == 404
        and r_unk.json().get("error") == "Transporter not found."
    )

    _check(
        "TC-TRN-07",
        "Reject flow (400 empty reason, 200 rejected, 403 claim) & non-pending approve 409",
        empty_ok and rej_ok and claim_403 and non_pending_409,
        f"empty={r_empty.status_code} rej={r_rej.status_code} claim={r_claim.status_code} reapp={r_reapp.status_code}",
    )


def tc_trn_08_seed_regression() -> None:
    """Seeded ali_transporter is verified and claims (201); seeded compliance_officer logs in."""
    conn = _get_db_conn()
    try:
        init_db.seed_data(conn)
    finally:
        conn.close()

    r_ali = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": "ali_transporter", "password": "TransPass1"},
    )
    ali_tok = r_ali.json().get("token", "")
    r_ali_claim = requests.post(
        f"{API_BASE_URL}/logistics/orders/{_order_reject_id}/claim",
        headers=_auth(ali_tok),
    )

    r_comp = requests.post(
        f"{API_BASE_URL}/auth/login",
        json={"username": "compliance_officer", "password": "CompliancePass1"},
    )
    comp_role = r_comp.json().get("role")

    ok = (
        r_ali.status_code == 200
        and r_ali_claim.status_code == 201
        and r_comp.status_code == 200
        and comp_role == "compliance_officer"
    )
    _check(
        "TC-TRN-08",
        "Seeded ali_transporter claims (201) and compliance_officer logs in",
        ok,
        f"ali={r_ali.status_code} claim={r_ali_claim.status_code} comp={r_comp.status_code}/{comp_role}",
    )


def tc_trn_09_dashboard_summaries() -> None:
    """GET /dashboard/transporter includes verification_status/reason; GET /dashboard/compliance returns counts."""
    r_tr1 = requests.get(f"{ROOT_BASE_URL}/dashboard/transporter", headers=_auth(_tr1_token))
    d1 = r_tr1.json().get("data", {})

    r_tr2 = requests.get(f"{ROOT_BASE_URL}/dashboard/transporter", headers=_auth(_tr2_token))
    d2 = r_tr2.json().get("data", {})

    r_comp = requests.get(f"{ROOT_BASE_URL}/dashboard/compliance", headers=_auth(_officer_token))
    dc = r_comp.json().get("data", {})

    r_comp_f = requests.get(f"{ROOT_BASE_URL}/dashboard/compliance", headers=_auth(_tahir_token))
    r_comp_a = requests.get(f"{ROOT_BASE_URL}/dashboard/compliance")

    ok = (
        r_tr1.status_code == 200
        and d1.get("verification_status") == "verified"
        and d1.get("rejection_reason") is None
        and r_tr2.status_code == 200
        and d2.get("verification_status") == "rejected"
        and d2.get("rejection_reason") == "CNIC digits do not match vehicle registration."
        and r_comp.status_code == 200
        and all(isinstance(dc.get(k), int) for k in ("pending_count", "verified_count", "rejected_count"))
        and dc["verified_count"] >= 2
        and dc["rejected_count"] >= 1
        and r_comp_f.status_code == 403
        and r_comp_a.status_code == 401
    )
    _check(
        "TC-TRN-09",
        "Dashboard /transporter carries verification_status/reason; /compliance returns counts + RBAC",
        ok,
        f"tr1={d1.get('verification_status')} tr2={d2.get('verification_status')} comp={dc}",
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
    print("  AGRI-GRID  Transporter Onboarding & Verification Test Suite")
    print("=" * 65)

    _ensure_server_running()
    _bootstrap_accounts()

    tests = [
        tc_trn_01_register_pending_and_login,
        tc_trn_02_validation_failures,
        tc_trn_03_duplicate_cnic_and_phone,
        tc_trn_04_pending_claim_blocked,
        tc_trn_05_verifications_list_rbac,
        tc_trn_06_approve_unlocks_claim,
        tc_trn_07_reject_flow_and_non_pending_409,
        tc_trn_08_seed_regression,
        tc_trn_09_dashboard_summaries,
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
        print("\n  All tests passed. Transporter Onboarding & Verification API verified.")
        sys.exit(0)


if __name__ == "__main__":
    main()
