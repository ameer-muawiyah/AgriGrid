"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    services/admin_service.py
Module:  Platform Admin Operations & Decision Ledger Service (Increment 5 Part A)
Version: 1.0  (Increment 5 — Phase 1)
Source:  AG-PLAN-INC5-001 v1.0 APPROVED (§3–§4)
         Documentation/Increment_5_API_Contracts_Delta.md (§2–§3)

Responsibilities
----------------
  - Dispute listing & atomic adjudication (`release` / `refund` under trigger
    `officer_adjudication`, writing append-only `officer_decisions` rows).
  - Account listing, suspension for cause (`is_active = 0`), reinstatement, and
    `compliance_officer`-only provisioning reusing registration validation.
  - Read-only master audit queries for orders, holdings, and decisions.
"""

from __future__ import annotations

import math
import sqlite3
from datetime import datetime, timezone
from typing import Any

from auth import VALID_ROLES, hash_password, validate_password_complexity
from services.escrow_service import refund_escrow, release_escrow, settle_escrow_partial
from services.order_service import VALID_ORDER_STATUSES
from services.payments_service import refund_delivery_fee, release_delivery_fee

# ---------------------------------------------------------------------------
# Constants & Pinned Strings (Contracts §2.4, §3)
# ---------------------------------------------------------------------------
VALID_ADJUDICATION_OUTCOMES: frozenset[str] = frozenset({"release", "refund", "settle_at_quantity"})
VALID_DECISION_TYPES: frozenset[str] = frozenset(
    {"adjudication", "suspension", "reinstatement", "provisioning"}
)
VALID_HOLDING_STATUSES: frozenset[str] = frozenset(
    {"HELD", "RELEASED", "REFUNDED", "DISPUTED", "SETTLED"}
)

ERR_ORDER_NOT_FOUND = "Order not found."
ERR_USER_NOT_FOUND = "User not found."
ERR_INVALID_FILTERS = "Invalid filter parameters."
ERR_NOT_DISPUTED = "Only disputed orders can be adjudicated."
ERR_INVALID_OUTCOME = "Invalid adjudication outcome."
ERR_REASON_REQUIRED = "A reason is required for every platform decision."
ERR_SELF_SUSPEND = "You cannot suspend your own account."
ERR_OFFICER_SUSPEND = "Platform operator accounts cannot be suspended through the console."
ERR_INVALID_REQUEST_FORMAT = "Invalid request format."
ERR_REQUIRED_PROVISION_FIELDS = "All fields are required: username, password, role."
ERR_USERNAME_LENGTH = "Username must be between 3 and 50 characters."
ERR_INVALID_ROLE = (
    "Invalid role. Must be one of: farmer, buyer, transporter, agronomist, compliance_officer."
)
ERR_DUPLICATE_USERNAME = "Username already exists."
ERR_INVALID_RECEIVED_QUANTITY = "Received quantity must be a valid amount."

DEFAULT_REINSTATE_REASON = "Account reinstated by platform administrator."
DEFAULT_PROVISION_REASON = "Provisioned named compliance_officer account."


# ---------------------------------------------------------------------------
# Domain Exception
# ---------------------------------------------------------------------------
class AdminError(Exception):
    """Typed domain error for Platform Admin operations."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------
def _utcnow_iso() -> str:
    """Return current UTC timestamp formatted in DB ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _run_in_immediate_tx(conn: sqlite3.Connection, fn):
    """Execute `fn()` inside an explicit BEGIN IMMEDIATE transaction."""
    prev_isolation = conn.isolation_level
    conn.isolation_level = None
    in_tx = False
    try:
        conn.execute("BEGIN IMMEDIATE;")
        in_tx = True
        result = fn()
        conn.execute("COMMIT;")
        in_tx = False
        return result
    except Exception:
        if in_tx:
            conn.execute("ROLLBACK;")
        raise
    finally:
        conn.isolation_level = prev_isolation


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    """Inspect existing columns on a table so Part A reads stay compatible pre/post Migration 009."""
    rows = conn.execute(f"PRAGMA table_info({table_name});").fetchall()
    return {row[1] for row in rows}


def _record_decision(
    conn: sqlite3.Connection,
    officer_user_id: int,
    decision_type: str,
    subject_type: str,
    subject_id: int,
    outcome: str,
    reason: str,
    created_at: str,
    settled_quantity_kg: float | None = None,
) -> dict[str, Any]:
    """Insert an append-only row into officer_decisions inside active transaction."""
    cur = conn.execute(
        """
        INSERT INTO officer_decisions (
            officer_user_id, decision_type, subject_type, subject_id,
            outcome, reason, settled_quantity_kg, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            int(officer_user_id),
            decision_type,
            subject_type,
            int(subject_id),
            outcome,
            reason,
            settled_quantity_kg,
            created_at,
        ),
    )
    decision_id = int(cur.lastrowid)
    return {
        "id": decision_id,
        "officer_user_id": int(officer_user_id),
        "decision_type": decision_type,
        "subject_type": subject_type,
        "subject_id": int(subject_id),
        "outcome": outcome,
        "reason": reason,
        "settled_quantity_kg": settled_quantity_kg,
        "created_at": created_at,
    }


def _require_non_empty_reason(reason: Any) -> str:
    """Validate required decision reason text."""
    if not isinstance(reason, str) or not reason.strip():
        raise AdminError(ERR_REASON_REQUIRED, 400)
    return reason.strip()


# ---------------------------------------------------------------------------
# 1. Disputes & Adjudication (Contracts §3.1, §3.2)
# ---------------------------------------------------------------------------
def list_disputes(
    conn: sqlite3.Connection,
    order_id: int | None = None,
) -> list[dict[str, Any]]:
    """
    List all orders in 'Disputed' status with party metadata, amounts,
    holding statuses, and recorded quantity fields when available.
    """
    order_cols = _table_columns(conn, "orders")
    deliv_cols = _table_columns(conn, "deliveries")

    loaded_qty_expr = (
        "d.loaded_quantity_kg" if "loaded_quantity_kg" in deliv_cols else "NULL"
    )
    loaded_ref_expr = (
        "d.loaded_evidence_ref" if "loaded_evidence_ref" in deliv_cols else "NULL"
    )
    recv_qty_expr = (
        "o.received_quantity_kg" if "received_quantity_kg" in order_cols else "NULL"
    )
    settled_qty_expr = (
        "o.settled_quantity_kg" if "settled_quantity_kg" in order_cols else "NULL"
    )

    where_clauses = ["o.order_status = 'Disputed'"]
    params: list[Any] = []
    if order_id is not None:
        where_clauses.append("o.id = ?")
        params.append(int(order_id))

    where_sql = " AND ".join(where_clauses)
    rows = conn.execute(
        f"""
        SELECT o.id AS order_id,
               o.order_number,
               l.crop_name,
               o.buyer_id,
               bu.username AS buyer_username,
               b.company_name AS buyer_company_name,
               o.farmer_id,
               fu.username AS farmer_username,
               f.farm_name,
               o.ordered_quantity_kg,
               {loaded_qty_expr} AS loaded_quantity_kg,
               {loaded_ref_expr} AS loaded_evidence_ref,
               {recv_qty_expr} AS received_quantity_kg,
               {settled_qty_expr} AS settled_quantity_kg,
               o.agreed_price_per_kg,
               o.total_amount_pkr,
               e.escrow_status,
               dfh.held_amount_pkr AS delivery_fee_pkr,
               dfh.fee_status,
               o.order_status,
               o.created_at,
               o.updated_at
          FROM orders o
          JOIN listings l ON o.listing_id = l.id
          JOIN buyers b ON o.buyer_id = b.id
          JOIN users bu ON b.user_id = bu.id
          JOIN farmers f ON o.farmer_id = f.id
          JOIN users fu ON f.user_id = fu.id
          JOIN escrow_holdings e ON e.order_id = o.id
          LEFT JOIN deliveries d ON d.order_id = o.id
          LEFT JOIN delivery_fee_holdings dfh ON dfh.order_id = o.id
         WHERE {where_sql}
         ORDER BY o.updated_at DESC, o.id DESC
        """,
        params,
    ).fetchall()

    items: list[dict[str, Any]] = []
    for r in rows:
        items.append(
            {
                "order_id": int(r[0]),
                "order_number": r[1],
                "crop_name": r[2],
                "buyer_id": int(r[3]),
                "buyer_username": r[4],
                "buyer_company_name": r[5],
                "farmer_id": int(r[6]),
                "farmer_username": r[7],
                "farm_name": r[8],
                "ordered_quantity_kg": float(r[9]),
                "loaded_quantity_kg": float(r[10]) if r[10] is not None else None,
                "loaded_evidence_ref": r[11],
                "received_quantity_kg": float(r[12]) if r[12] is not None else None,
                "settled_quantity_kg": float(r[13]) if r[13] is not None else None,
                "agreed_price_per_kg": float(r[14]),
                "total_amount_pkr": float(r[15]),
                "escrow_status": r[16],
                "delivery_fee_pkr": float(r[17]) if r[17] is not None else None,
                "fee_status": r[18],
                "order_status": r[19],
                "created_at": r[20],
                "updated_at": r[21],
            }
        )
    return items


def adjudicate_dispute(
    conn: sqlite3.Connection,
    order_id: int,
    outcome: Any,
    reason: Any,
    officer_user_id: int,
    settled_quantity_kg: Any = None,
) -> dict[str, Any]:
    """
    Adjudicate a 'Disputed' order ('release', 'refund', or 'settle_at_quantity')
    in one atomic transaction alongside an append-only officer_decisions record.
    Guard order: exists -> Disputed -> outcome valid -> reason present -> settled_quantity_kg valid.
    """
    def _tx() -> dict[str, Any]:
        row = conn.execute(
            """
            SELECT o.id, o.order_number, o.order_status, o.ordered_quantity_kg, o.agreed_price_per_kg
              FROM orders o
             WHERE o.id = ?
            """,
            (int(order_id),),
        ).fetchone()
        if not row:
            raise AdminError(ERR_ORDER_NOT_FOUND, 404)

        found_order_id, order_number, order_status = int(row[0]), row[1], row[2]
        ordered_qty, agreed_price = float(row[3]), float(row[4])
        if order_status != "Disputed":
            raise AdminError(ERR_NOT_DISPUTED, 400)

        if not isinstance(outcome, str) or outcome not in VALID_ADJUDICATION_OUTCOMES:
            raise AdminError(ERR_INVALID_OUTCOME, 400)

        clean_reason = _require_non_empty_reason(reason)

        dec_settled_qty: float | None = None
        if outcome == "settle_at_quantity":
            if (
                settled_quantity_kg is None
                or isinstance(settled_quantity_kg, bool)
                or not isinstance(settled_quantity_kg, (int, float))
                or not math.isfinite(float(settled_quantity_kg))
                or float(settled_quantity_kg) <= 0.0
                or float(settled_quantity_kg) > ordered_qty
            ):
                raise AdminError(ERR_INVALID_RECEIVED_QUANTITY, 400)
            dec_settled_qty = float(settled_quantity_kg)

        now_ts = _utcnow_iso()

        if outcome == "release":
            escrow_res = release_escrow(conn, found_order_id, "officer_adjudication")
            fee_res = release_delivery_fee(
                conn, found_order_id, trigger="officer_adjudication"
            )
            new_order_status = "Completed"
            escrow_status_out = "RELEASED"
            released_amount_pkr = float(escrow_res["released_amount_pkr"])
            refunded_amount_pkr = 0.0
            release_tx_ref = escrow_res["release_tx_ref"]
            refund_tx_ref = None
            fee_release_tx_ref = fee_res["fee_release_tx_ref"]
            fee_refund_tx_ref = None
        elif outcome == "refund":
            escrow_res = refund_escrow(conn, found_order_id, "officer_adjudication")
            fee_res = refund_delivery_fee(
                conn, found_order_id, trigger="officer_adjudication"
            )
            new_order_status = "Cancelled"
            escrow_status_out = "REFUNDED"
            released_amount_pkr = 0.0
            refunded_amount_pkr = float(escrow_res["refunded_amount_pkr"])
            release_tx_ref = None
            refund_tx_ref = escrow_res["release_tx_ref"]
            fee_release_tx_ref = None
            fee_refund_tx_ref = fee_res["fee_release_tx_ref"]
        else:  # outcome == "settle_at_quantity"
            release_amount_pkr = round(float(dec_settled_qty) * agreed_price, 2)
            escrow_res = settle_escrow_partial(
                conn, found_order_id, release_amount_pkr, "officer_adjudication"
            )
            fee_res = release_delivery_fee(
                conn, found_order_id, trigger="officer_adjudication"
            )
            new_order_status = "Completed"
            escrow_status_out = "SETTLED"
            released_amount_pkr = float(escrow_res["released_amount_pkr"])
            refunded_amount_pkr = float(escrow_res["refunded_amount_pkr"])
            release_tx_ref = escrow_res["release_tx_ref"]
            refund_tx_ref = escrow_res["refund_tx_ref"]
            fee_release_tx_ref = fee_res["fee_release_tx_ref"]
            fee_refund_tx_ref = None

        if outcome == "settle_at_quantity":
            conn.execute(
                """
                UPDATE orders
                   SET order_status = ?,
                       settled_quantity_kg = ?,
                       updated_at = ?
                 WHERE id = ?
                """,
                (new_order_status, dec_settled_qty, now_ts, found_order_id),
            )
        else:
            conn.execute(
                """
                UPDATE orders
                   SET order_status = ?,
                       updated_at = ?
                 WHERE id = ?
                """,
                (new_order_status, now_ts, found_order_id),
            )

        decision = _record_decision(
            conn=conn,
            officer_user_id=officer_user_id,
            decision_type="adjudication",
            subject_type="order",
            subject_id=found_order_id,
            outcome=outcome,
            reason=clean_reason,
            created_at=now_ts,
            settled_quantity_kg=dec_settled_qty,
        )

        return {
            "order_id": found_order_id,
            "order_number": order_number,
            "order_status": new_order_status,
            "escrow_status": escrow_status_out,
            "settled_quantity_kg": dec_settled_qty,
            "released_amount_pkr": released_amount_pkr,
            "refunded_amount_pkr": refunded_amount_pkr,
            "release_tx_ref": release_tx_ref,
            "refund_tx_ref": refund_tx_ref,
            "delivery_fee_pkr": fee_res["delivery_fee_pkr"],
            "fee_status": fee_res["fee_status"],
            "fee_release_tx_ref": fee_release_tx_ref,
            "fee_refund_tx_ref": fee_refund_tx_ref,
            "decision": decision,
        }

    return _run_in_immediate_tx(conn, _tx)


# ---------------------------------------------------------------------------
# 2. User Account Governance (Contracts §3.3–§3.6)
# ---------------------------------------------------------------------------
def list_users(
    conn: sqlite3.Connection,
    role: str | None = None,
    is_active: Any = None,
) -> list[dict[str, Any]]:
    """List platform user accounts with active flag and suspension metadata."""
    where_clauses: list[str] = []
    params: list[Any] = []

    if role is not None:
        norm_role = role.strip()
        if norm_role:
            if norm_role not in VALID_ROLES:
                raise AdminError(ERR_INVALID_FILTERS, 400)
            where_clauses.append("role = ?")
            params.append(norm_role)

    if is_active is not None:
        if isinstance(is_active, bool):
            raise AdminError(ERR_INVALID_FILTERS, 400)
        raw_active = str(is_active).strip()
        if raw_active != "":
            if raw_active not in ("0", "1"):
                raise AdminError(ERR_INVALID_FILTERS, 400)
            where_clauses.append("is_active = ?")
            params.append(int(raw_active))

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    rows = conn.execute(
        f"""
        SELECT id, username, role, email, is_active,
               suspended_reason, suspended_by, suspended_at, created_at
          FROM users
          {where_sql}
         ORDER BY id ASC
        """,
        params,
    ).fetchall()

    return [
        {
            "id": int(r[0]),
            "username": r[1],
            "role": r[2],
            "email": r[3],
            "is_active": int(r[4]),
            "suspended_reason": r[5],
            "suspended_by": int(r[6]) if r[6] is not None else None,
            "suspended_at": r[7],
            "created_at": r[8],
        }
        for r in rows
    ]


def suspend_user(
    conn: sqlite3.Connection,
    user_id: int,
    reason: Any,
    officer_user_id: int,
) -> dict[str, Any]:
    """
    Suspend a non-officer user account (`is_active = 0`) and record the decision.
    Guard order: exists -> not self -> not compliance_officer -> reason present.
    """
    def _tx() -> dict[str, Any]:
        row = conn.execute(
            "SELECT id, username, role, is_active FROM users WHERE id = ?",
            (int(user_id),),
        ).fetchone()
        if not row:
            raise AdminError(ERR_USER_NOT_FOUND, 404)

        target_id, username, target_role = int(row[0]), row[1], row[2]
        if target_id == int(officer_user_id):
            raise AdminError(ERR_SELF_SUSPEND, 400)

        if target_role == "compliance_officer":
            raise AdminError(ERR_OFFICER_SUSPEND, 400)

        clean_reason = _require_non_empty_reason(reason)
        now_ts = _utcnow_iso()

        conn.execute(
            """
            UPDATE users
               SET is_active = 0,
                   suspended_reason = ?,
                   suspended_by = ?,
                   suspended_at = ?
             WHERE id = ?
            """,
            (clean_reason, int(officer_user_id), now_ts, target_id),
        )

        decision = _record_decision(
            conn=conn,
            officer_user_id=officer_user_id,
            decision_type="suspension",
            subject_type="user",
            subject_id=target_id,
            outcome="suspended",
            reason=clean_reason,
            created_at=now_ts,
        )

        return {
            "id": target_id,
            "username": username,
            "role": target_role,
            "is_active": 0,
            "suspended_reason": clean_reason,
            "suspended_by": int(officer_user_id),
            "suspended_at": now_ts,
            "decision_id": decision["id"],
        }

    return _run_in_immediate_tx(conn, _tx)


def reinstate_user(
    conn: sqlite3.Connection,
    user_id: int,
    officer_user_id: int,
    reason: Any = None,
) -> dict[str, Any]:
    """
    Reinstate a user account (`is_active = 1`), clear suspension metadata,
    and record a 'reinstatement' row in officer_decisions.
    """
    def _tx() -> dict[str, Any]:
        row = conn.execute(
            "SELECT id, username, role FROM users WHERE id = ?",
            (int(user_id),),
        ).fetchone()
        if not row:
            raise AdminError(ERR_USER_NOT_FOUND, 404)

        target_id, username, target_role = int(row[0]), row[1], row[2]
        clean_reason = (
            reason.strip()
            if isinstance(reason, str) and reason.strip()
            else DEFAULT_REINSTATE_REASON
        )
        now_ts = _utcnow_iso()

        conn.execute(
            """
            UPDATE users
               SET is_active = 1,
                   suspended_reason = NULL,
                   suspended_by = NULL,
                   suspended_at = NULL
             WHERE id = ?
            """,
            (target_id,),
        )

        decision = _record_decision(
            conn=conn,
            officer_user_id=officer_user_id,
            decision_type="reinstatement",
            subject_type="user",
            subject_id=target_id,
            outcome="reinstated",
            reason=clean_reason,
            created_at=now_ts,
        )

        return {
            "id": target_id,
            "username": username,
            "role": target_role,
            "is_active": 1,
            "suspended_reason": None,
            "suspended_by": None,
            "suspended_at": None,
            "decision_id": decision["id"],
        }

    return _run_in_immediate_tx(conn, _tx)


def provision_officer(
    conn: sqlite3.Connection,
    username: Any,
    password: Any,
    email: Any,
    officer_user_id: int,
    role: Any = "compliance_officer",
    reason: Any = None,
) -> dict[str, Any]:
    """
    Provision a named compliance_officer account reusing public registration
    validation rules verbatim and recording a 'provisioning' decision.
    """
    norm_username = username.strip() if isinstance(username, str) else ""
    raw_password = password if isinstance(password, str) else ""
    norm_email = email.strip() if isinstance(email, str) and email.strip() else None

    if role is None:
        norm_role = "compliance_officer"
    elif isinstance(role, str):
        norm_role = role.strip().lower()
    else:
        raise AdminError(ERR_INVALID_ROLE, 400)

    if not norm_username or not raw_password or not norm_role:
        raise AdminError(ERR_REQUIRED_PROVISION_FIELDS, 400)

    if norm_role != "compliance_officer":
        raise AdminError(ERR_INVALID_ROLE, 400)

    if len(norm_username) < 3 or len(norm_username) > 50:
        raise AdminError(ERR_USERNAME_LENGTH, 400)

    is_valid, complexity_error = validate_password_complexity(raw_password)
    if not is_valid:
        raise AdminError(complexity_error, 400)

    clean_reason = (
        reason.strip()
        if isinstance(reason, str) and reason.strip()
        else DEFAULT_PROVISION_REASON
    )
    pw_hash = hash_password(raw_password)

    def _tx() -> dict[str, Any]:
        existing = conn.execute(
            "SELECT id FROM users WHERE username = ?",
            (norm_username,),
        ).fetchone()
        if existing:
            raise AdminError(ERR_DUPLICATE_USERNAME, 409)

        now_ts = _utcnow_iso()
        cur = conn.execute(
            """
            INSERT INTO users (username, password_hash, role, email, created_at)
            VALUES (?, ?, 'compliance_officer', ?, ?)
            """,
            (norm_username, pw_hash, norm_email, now_ts),
        )
        new_user_id = int(cur.lastrowid)

        decision = _record_decision(
            conn=conn,
            officer_user_id=officer_user_id,
            decision_type="provisioning",
            subject_type="user",
            subject_id=new_user_id,
            outcome="created",
            reason=clean_reason,
            created_at=now_ts,
        )

        return {
            "id": new_user_id,
            "username": norm_username,
            "role": "compliance_officer",
            "email": norm_email,
            "is_active": 1,
            "decision_id": decision["id"],
        }

    return _run_in_immediate_tx(conn, _tx)


# ---------------------------------------------------------------------------
# 3. Read-Only Master Audit Queries (Contracts §3.7)
# ---------------------------------------------------------------------------
def audit_orders(
    conn: sqlite3.Connection,
    status: str | None = None,
) -> list[dict[str, Any]]:
    """Read-only master view of orders, optionally filtered by order_status."""
    where_sql = ""
    params: list[Any] = []
    if status is not None and status.strip() != "":
        norm_status = status.strip()
        if norm_status not in VALID_ORDER_STATUSES:
            raise AdminError(ERR_INVALID_FILTERS, 400)
        where_sql = "WHERE o.order_status = ?"
        params.append(norm_status)

    order_cols = _table_columns(conn, "orders")
    deliv_cols = _table_columns(conn, "deliveries")
    loaded_expr = "d.loaded_quantity_kg" if "loaded_quantity_kg" in deliv_cols else "NULL"
    recv_expr = "o.received_quantity_kg" if "received_quantity_kg" in order_cols else "NULL"
    settled_expr = "o.settled_quantity_kg" if "settled_quantity_kg" in order_cols else "NULL"

    rows = conn.execute(
        f"""
        SELECT o.id AS order_id,
               o.order_number,
               o.order_status,
               bu.username AS buyer_username,
               fu.username AS farmer_username,
               l.crop_name,
               o.ordered_quantity_kg,
               {loaded_expr} AS loaded_quantity_kg,
               {recv_expr} AS received_quantity_kg,
               {settled_expr} AS settled_quantity_kg,
               o.total_amount_pkr,
               e.escrow_status,
               dfh.held_amount_pkr AS delivery_fee_pkr,
               dfh.fee_status,
               o.created_at,
               o.updated_at
          FROM orders o
          JOIN listings l ON o.listing_id = l.id
          JOIN buyers b ON o.buyer_id = b.id
          JOIN users bu ON b.user_id = bu.id
          JOIN farmers f ON o.farmer_id = f.id
          JOIN users fu ON f.user_id = fu.id
          JOIN escrow_holdings e ON e.order_id = o.id
          LEFT JOIN deliveries d ON d.order_id = o.id
          LEFT JOIN delivery_fee_holdings dfh ON dfh.order_id = o.id
          {where_sql}
         ORDER BY o.created_at DESC, o.id DESC
        """,
        params,
    ).fetchall()

    return [
        {
            "order_id": int(r[0]),
            "order_number": r[1],
            "order_status": r[2],
            "buyer_username": r[3],
            "farmer_username": r[4],
            "crop_name": r[5],
            "ordered_quantity_kg": float(r[6]),
            "loaded_quantity_kg": float(r[7]) if r[7] is not None else None,
            "received_quantity_kg": float(r[8]) if r[8] is not None else None,
            "settled_quantity_kg": float(r[9]) if r[9] is not None else None,
            "total_amount_pkr": float(r[10]),
            "escrow_status": r[11],
            "delivery_fee_pkr": float(r[12]) if r[12] is not None else None,
            "fee_status": r[13],
            "created_at": r[14],
            "updated_at": r[15],
        }
        for r in rows
    ]


def audit_holdings(
    conn: sqlite3.Connection,
    status: str | None = None,
) -> list[dict[str, Any]]:
    """Read-only master view of escrow and fee holdings, optionally filtered by status."""
    where_sql = ""
    params: list[Any] = []
    if status is not None and status.strip() != "":
        norm_status = status.strip()
        if norm_status not in VALID_HOLDING_STATUSES:
            raise AdminError(ERR_INVALID_FILTERS, 400)
        where_sql = "WHERE (e.escrow_status = ? OR dfh.fee_status = ?)"
        params.extend([norm_status, norm_status])

    rows = conn.execute(
        f"""
        SELECT o.id AS order_id,
               o.order_number,
               e.held_amount_pkr,
               e.escrow_status,
               e.release_tx_ref AS escrow_release_tx_ref,
               e.released_at AS escrow_released_at,
               dfh.held_amount_pkr AS fee_held_amount_pkr,
               dfh.fee_status,
               dfh.release_tx_ref AS fee_release_tx_ref,
               dfh.released_at AS fee_released_at
          FROM orders o
          JOIN escrow_holdings e ON e.order_id = o.id
          LEFT JOIN delivery_fee_holdings dfh ON dfh.order_id = o.id
          {where_sql}
         ORDER BY o.id DESC
        """,
        params,
    ).fetchall()

    return [
        {
            "order_id": int(r[0]),
            "order_number": r[1],
            "held_amount_pkr": float(r[2]),
            "escrow_status": r[3],
            "escrow_release_tx_ref": r[4],
            "escrow_released_at": r[5],
            "fee_held_amount_pkr": float(r[6]) if r[6] is not None else None,
            "fee_status": r[7],
            "fee_release_tx_ref": r[8],
            "fee_released_at": r[9],
        }
        for r in rows
    ]


def audit_decisions(
    conn: sqlite3.Connection,
    decision_type: str | None = None,
) -> list[dict[str, Any]]:
    """Read-only ledger view of officer_decisions, optionally filtered by decision_type."""
    where_sql = ""
    params: list[Any] = []
    if decision_type is not None and decision_type.strip() != "":
        norm_type = decision_type.strip()
        if norm_type not in VALID_DECISION_TYPES:
            raise AdminError(ERR_INVALID_FILTERS, 400)
        where_sql = "WHERE od.decision_type = ?"
        params.append(norm_type)

    rows = conn.execute(
        f"""
        SELECT od.id,
               od.officer_user_id,
               u.username AS officer_username,
               od.decision_type,
               od.subject_type,
               od.subject_id,
               od.outcome,
               od.reason,
               od.settled_quantity_kg,
               od.created_at
          FROM officer_decisions od
          JOIN users u ON od.officer_user_id = u.id
          {where_sql}
         ORDER BY od.created_at DESC, od.id DESC
        """,
        params,
    ).fetchall()

    return [
        {
            "id": int(r[0]),
            "officer_user_id": int(r[1]),
            "officer_username": r[2],
            "decision_type": r[3],
            "subject_type": r[4],
            "subject_id": int(r[5]),
            "outcome": r[6],
            "reason": r[7],
            "settled_quantity_kg": float(r[8]) if r[8] is not None else None,
            "created_at": r[9],
        }
        for r in rows
    ]
