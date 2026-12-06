"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    services/verification_service.py
Module:  Transporter Onboarding & Verification Service (Domain & Persistence Layer)
Version: 1.0  (Increment 3 — Amendment A1 / Phase 5)
Source:  AG-PLAN-INC3-001 Amendment A1 (§3, §4–§7) / Decision D-INC3-02

Responsibilities
----------------
  - Owns the transporter registration persistence (user + pending profile) and
    compliance-officer verification lifecycle (list, approve, reject, summary).
  - Enforces uniqueness of username, normalized CNIC, and normalized phone.
  - Preserves the OTP-ready verification seam: verification outcomes record
    status, method ('officer_review'), timestamp, and decider; nothing branches
    on verification_method.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
VALID_VERIFICATION_STATUSES: frozenset[str] = frozenset(
    {"pending", "verified", "rejected"}
)
VALID_VEHICLE_TYPES: frozenset[str] = frozenset(
    {"Truck", "Pickup", "Van", "Tractor Trolley", "Other"}
)


# ---------------------------------------------------------------------------
# Domain Exceptions
# ---------------------------------------------------------------------------
class TransporterRegistrationError(Exception):
    """Typed domain error raised during transporter account creation."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class VerificationError(Exception):
    """Typed domain error raised during compliance verification queries/decisions."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------
def _utcnow_iso() -> str:
    """Return current UTC timestamp formatted as YYYY-MM-DDTHH:MM:SSZ."""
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


_PROFILE_SELECT_SQL = """
    SELECT t.id AS transporter_id,
           t.user_id,
           u.username,
           t.full_name,
           t.phone,
           t.cnic,
           t.vehicle_type,
           t.vehicle_plate,
           t.verification_status,
           t.verification_method,
           t.verified_at,
           t.verified_by,
           t.rejection_reason,
           t.created_at
      FROM transporters t
      JOIN users u ON t.user_id = u.id
"""


def _serialize_profile(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a joined transporters/users row to the public verification dict."""
    return {
        "transporter_id": int(row["transporter_id"]),
        "user_id": int(row["user_id"]),
        "username": row["username"],
        "full_name": row["full_name"],
        "phone": row["phone"],
        "cnic": row["cnic"],
        "vehicle_type": row["vehicle_type"],
        "vehicle_plate": row["vehicle_plate"],
        "verification_status": row["verification_status"],
        "verification_method": row["verification_method"],
        "verified_at": row["verified_at"],
        "verified_by": (
            int(row["verified_by"]) if row["verified_by"] is not None else None
        ),
        "rejection_reason": row["rejection_reason"],
        "created_at": row["created_at"],
    }


def _fetch_profile_by_id(
    conn: sqlite3.Connection,
    transporter_id: int,
) -> dict[str, Any]:
    """Fetch a single verification profile dict or raise 404 VerificationError."""
    row = conn.execute(
        f"{_PROFILE_SELECT_SQL} WHERE t.id = ?",
        (int(transporter_id),),
    ).fetchone()
    if row is None:
        raise VerificationError("Transporter not found.", 404)
    return _serialize_profile(row)


def _record_decision(
    conn: sqlite3.Connection,
    transporter_id: int,
    officer_user_id: int,
    target_status: str,
    rejection_reason: str | None,
) -> dict[str, Any]:
    """Atomically apply an approve ('verified') or reject ('rejected') transition."""
    def _tx() -> dict[str, Any]:
        existing = conn.execute(
            "SELECT id, verification_status FROM transporters WHERE id = ?",
            (int(transporter_id),),
        ).fetchone()
        if existing is None:
            raise VerificationError("Transporter not found.", 404)
        if existing["verification_status"] != "pending":
            raise VerificationError("Transporter is not pending verification.", 409)

        now_iso = _utcnow_iso()
        conn.execute(
            """
            UPDATE transporters
               SET verification_status = ?,
                   verification_method = 'officer_review',
                   verified_at = ?,
                   verified_by = ?,
                   rejection_reason = ?
             WHERE id = ?
            """,
            (
                target_status,
                now_iso,
                int(officer_user_id),
                rejection_reason,
                int(transporter_id),
            ),
        )
        return _fetch_profile_by_id(conn, transporter_id)

    return _run_in_immediate_tx(conn, _tx)


# ---------------------------------------------------------------------------
# Service Operations
# ---------------------------------------------------------------------------
def create_transporter_account(
    conn: sqlite3.Connection,
    username: str,
    password_hash: str,
    email: str | None,
    full_name: str,
    phone: str,
    cnic: str,
    vehicle_type: str,
    vehicle_plate: str,
) -> dict[str, Any]:
    """
    Atomically create a transporter user and pending verification profile inside
    BEGIN IMMEDIATE, pre-checking username, normalized CNIC, and normalized phone.
    """
    conn.execute("PRAGMA foreign_keys = ON;")

    def _tx() -> dict[str, Any]:
        if conn.execute(
            "SELECT 1 FROM users WHERE username = ?", (username,)
        ).fetchone():
            raise TransporterRegistrationError("Username already exists.", 409)

        if conn.execute(
            "SELECT 1 FROM transporters WHERE cnic = ?", (cnic,)
        ).fetchone():
            raise TransporterRegistrationError("CNIC is already registered.", 409)

        if conn.execute(
            "SELECT 1 FROM transporters WHERE phone = ?", (phone,)
        ).fetchone():
            raise TransporterRegistrationError("Phone number is already registered.", 409)

        cur_user = conn.execute(
            """
            INSERT INTO users (username, password_hash, role, email)
            VALUES (?, ?, 'transporter', ?)
            """,
            (username, password_hash, email),
        )
        user_id = int(cur_user.lastrowid)

        cur_prof = conn.execute(
            """
            INSERT INTO transporters (
                user_id,
                full_name,
                phone,
                cnic,
                vehicle_type,
                vehicle_plate,
                verification_status
            )
            VALUES (?, ?, ?, ?, ?, ?, 'pending')
            """,
            (user_id, full_name, phone, cnic, vehicle_type, vehicle_plate),
        )
        transporter_id = int(cur_prof.lastrowid)

        return {
            "user_id": user_id,
            "transporter_id": transporter_id,
            "username": username,
        }

    return _run_in_immediate_tx(conn, _tx)


def list_verifications(
    conn: sqlite3.Connection,
    status: str | None = None,
) -> list[dict[str, Any]]:
    """
    Return transporter profiles joined with users, ordered pending first then
    newest first. Raises VerificationError(400) for invalid status filters.
    """
    params: list[Any] = []
    where_clause = ""
    if status is not None:
        cleaned = status.strip() if isinstance(status, str) else ""
        if cleaned not in VALID_VERIFICATION_STATUSES:
            raise VerificationError("Invalid filter parameters.", 400)
        where_clause = " WHERE t.verification_status = ?"
        params.append(cleaned)

    rows = conn.execute(
        f"""
        {_PROFILE_SELECT_SQL}
        {where_clause}
         ORDER BY CASE
                    WHEN t.verification_status = 'pending' THEN 0
                    WHEN t.verification_status = 'verified' THEN 1
                    ELSE 2
                  END ASC,
                  t.created_at DESC,
                  t.id DESC
        """,
        params,
    ).fetchall()
    return [_serialize_profile(r) for r in rows]


def approve_transporter(
    conn: sqlite3.Connection,
    transporter_id: int,
    officer_user_id: int,
) -> dict[str, Any]:
    """Approve a pending transporter profile under officer_review."""
    return _record_decision(
        conn,
        transporter_id=transporter_id,
        officer_user_id=officer_user_id,
        target_status="verified",
        rejection_reason=None,
    )


def reject_transporter(
    conn: sqlite3.Connection,
    transporter_id: int,
    officer_user_id: int,
    reason: Any,
) -> dict[str, Any]:
    """Reject a pending transporter profile with a mandatory reason."""
    if not isinstance(reason, str) or not reason.strip():
        raise VerificationError("A rejection reason is required.", 400)

    return _record_decision(
        conn,
        transporter_id=transporter_id,
        officer_user_id=officer_user_id,
        target_status="rejected",
        rejection_reason=reason.strip(),
    )


def get_compliance_summary(conn: sqlite3.Connection) -> dict[str, int]:
    """Return integer counts of pending, verified, and rejected transporter profiles."""
    counts = {"pending": 0, "verified": 0, "rejected": 0}
    rows = conn.execute(
        """
        SELECT verification_status, COUNT(*) AS cnt
          FROM transporters
         GROUP BY verification_status
        """
    ).fetchall()
    for row in rows:
        status_key = row["verification_status"]
        if status_key in counts:
            counts[status_key] = int(row["cnt"])
    return {
        "pending_count": counts["pending"],
        "verified_count": counts["verified"],
        "rejected_count": counts["rejected"],
    }


def get_transporter_verification(
    conn: sqlite3.Connection,
    user_id: int,
) -> dict[str, Any] | None:
    """Return verification_status and rejection_reason for a user_id, or None."""
    row = conn.execute(
        """
        SELECT verification_status, rejection_reason
          FROM transporters
         WHERE user_id = ?
        """,
        (int(user_id),),
    ).fetchone()
    if row is None:
        return None
    return {
        "verification_status": row["verification_status"],
        "rejection_reason": row["rejection_reason"],
    }
