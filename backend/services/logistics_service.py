"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    services/logistics_service.py
Module:  Logistics Dispatch & Delivery Lifecycle Service (Domain & Persistence Layer)
Version: 1.0  (Increment 3 — Phase 1)
Source:  AG-PLAN-INC3-001 v1.0 APPROVED (§4.1, §4.2, §5.2, §6.1, §6.5)
         Increment 3 API Contracts Delta (§2.3–§2.5, §3.1–§3.6)

Responsibilities
----------------
  - Owns ALL `deliveries` SQL reads and writes.
  - Owns ALL `orders` status transitions into `In_Transit` and `Delivered`
    (along with synchronized `listings` status updates `'In Transit'` / `'Delivered'`).
  - Protects claim concurrency with `BEGIN IMMEDIATE` serialization AND the
    `deliveries.order_id` UNIQUE constraint.
  - Computes dormant `escrow_holdings.auto_release_at = delivered_at + 72 hours`
    on delivery per Decision D-INC3-01 (zero automated payout/scheduler logic).
"""

from __future__ import annotations

import math
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from services.coldchain_service import build_temperature_summary
from services.verification_service import get_transporter_verification

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
VALID_DELIVERY_STATUSES: frozenset[str] = frozenset(
    {"Assigned", "Picked_Up", "Delivered", "Cancelled"}
)
AUTO_RELEASE_HOURS: int = 72
MAX_DELIVERY_NOTE_LENGTH: int = 500


# ---------------------------------------------------------------------------
# Domain Exceptions
# ---------------------------------------------------------------------------
class LogisticsError(Exception):
    """Base domain exception for logistics operations."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class LogisticsOrderNotFoundError(LogisticsError):
    """Unified 404 anti-enumeration error (missing / non-assigned / non-party order)."""

    def __init__(self) -> None:
        super().__init__("Order not found.", 404)


class OrderAlreadyAssignedError(LogisticsError):
    """409 Conflict when claiming an order that already has a delivery record."""

    def __init__(self) -> None:
        super().__init__("Order is already assigned.", 409)


class InvalidPickupStateError(LogisticsError):
    """409 Conflict when pickup is attempted in an invalid or unclaimed state."""

    def __init__(self) -> None:
        super().__init__("Order cannot be picked up in current status.", 409)


class InvalidDeliveryStateError(LogisticsError):
    """409 Conflict when delivery confirmation is attempted in an invalid state."""

    def __init__(self) -> None:
        super().__init__("Order cannot be delivered in current status.", 409)


class InvalidDeliveryNoteError(LogisticsError):
    """400 Bad Request when delivery_note is not a string or exceeds 500 chars."""

    def __init__(self) -> None:
        super().__init__("Delivery note must be 500 characters or fewer.", 400)


class InvalidFilterParametersError(LogisticsError):
    """400 Bad Request when list query filters/pagination fail validation."""

    def __init__(self) -> None:
        super().__init__("Invalid filter parameters.", 400)


class TransporterNotVerifiedError(LogisticsError):
    """403 Forbidden when a pending or rejected transporter attempts to claim a job."""

    def __init__(self, message: str) -> None:
        super().__init__(message, 403)


class InvalidLoadedQuantityError(LogisticsError):
    """400 Bad Request when loaded_quantity_kg is present and invalid."""

    def __init__(self) -> None:
        super().__init__("Loaded quantity must be a valid amount.", 400)


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------
def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _format_iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _get_or_create_transporter_id(conn: sqlite3.Connection, user_id: int) -> int:
    """
    Return the caller's `transporters.id`, lazily creating the profile row if
    the transporter user registered after migration without a profile row.
    Must be called inside an active write transaction.
    """
    row = conn.execute(
        "SELECT id FROM transporters WHERE user_id = ?",
        (int(user_id),),
    ).fetchone()
    if row:
        return int(row["id"])

    cur = conn.execute(
        "INSERT INTO transporters (user_id) VALUES (?)",
        (int(user_id),),
    )
    return int(cur.lastrowid)


def _fetch_readings_by_delivery(
    conn: sqlite3.Connection,
    delivery_ids: list[int],
) -> dict[int, list[sqlite3.Row]]:
    """Batch-load temperature_readings ordered chronologically per delivery_id."""
    grouped: dict[int, list[sqlite3.Row]] = {did: [] for did in delivery_ids}
    if not delivery_ids:
        return grouped

    placeholders = ",".join("?" for _ in delivery_ids)
    rows = conn.execute(
        f"""
        SELECT id, delivery_id, temperature_c, checkpoint, recorded_at
          FROM temperature_readings
         WHERE delivery_id IN ({placeholders})
         ORDER BY recorded_at ASC, id ASC
        """,
        delivery_ids,
    ).fetchall()
    for row in rows:
        grouped[int(row["delivery_id"])].append(row)
    return grouped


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


# ---------------------------------------------------------------------------
# Service Operations — Read Paths
# ---------------------------------------------------------------------------
def get_transporter_dashboard_summary(
    conn: sqlite3.Connection,
    user_id: int,
) -> dict[str, Any]:
    """
    Return active Transporter Console summary counts (FR-LOG-001 / §5.5):
      - open_jobs_count: unassigned Escrow_Funded orders
      - assigned_count / picked_up_count / delivered_count for this transporter
    """
    open_row = conn.execute(
        """
        SELECT COUNT(*) AS total
          FROM orders o
          LEFT JOIN deliveries d ON d.order_id = o.id
         WHERE o.order_status = 'Escrow_Funded' AND d.id IS NULL
        """
    ).fetchone()
    open_jobs_count = int(open_row["total"]) if open_row else 0

    counts = {"Assigned": 0, "Picked_Up": 0, "Delivered": 0}
    rows = conn.execute(
        """
        SELECT d.status, COUNT(*) AS cnt
          FROM deliveries d
          JOIN transporters t ON d.transporter_id = t.id
         WHERE t.user_id = ?
           AND d.status IN ('Assigned', 'Picked_Up', 'Delivered')
         GROUP BY d.status
        """,
        (int(user_id),),
    ).fetchall()
    for row in rows:
        counts[row["status"]] = int(row["cnt"])

    verification = get_transporter_verification(conn, user_id)
    verification_status = (
        verification["verification_status"] if verification is not None else "pending"
    )
    rejection_reason = (
        verification["rejection_reason"] if verification is not None else None
    )

    return {
        "role": "transporter",
        "open_jobs_count": open_jobs_count,
        "assigned_count": counts["Assigned"],
        "picked_up_count": counts["Picked_Up"],
        "delivered_count": counts["Delivered"],
        "verification_status": verification_status,
        "rejection_reason": rejection_reason,
    }


def get_open_jobs(
    conn: sqlite3.Connection,
    page: int = 1,
    limit: int = 20,
) -> dict[str, Any]:
    """
    Return paginated unassigned 'Escrow_Funded' orders available to claim,
    ordered newest first.
    """
    if page < 1 or limit < 1:
        raise InvalidFilterParametersError()

    where_sql = "o.order_status = 'Escrow_Funded' AND d.id IS NULL"
    total_row = conn.execute(
        f"""
        SELECT COUNT(*) AS total
          FROM orders o
          LEFT JOIN deliveries d ON d.order_id = o.id
         WHERE {where_sql}
        """
    ).fetchone()
    total = int(total_row["total"]) if total_row else 0

    offset = (page - 1) * limit
    rows = conn.execute(
        f"""
        SELECT o.id AS order_id,
               o.order_number,
               l.crop_name,
               l.gps_latitude AS listing_gps_latitude,
               l.gps_longitude AS listing_gps_longitude,
               o.ordered_quantity_kg,
               o.destination_warehouse,
               b.warehouse_gps_latitude,
               b.warehouse_gps_longitude,
               o.max_temperature_celsius,
               fu.username AS farmer_name,
               o.created_at,
               dfh.held_amount_pkr AS delivery_fee_pkr,
               dfh.fee_status AS fee_status
          FROM orders o
          JOIN listings l ON o.listing_id = l.id
          JOIN farmers f ON o.farmer_id = f.id
          JOIN users fu ON f.user_id = fu.id
          JOIN buyers b ON o.buyer_id = b.id
          LEFT JOIN deliveries d ON d.order_id = o.id
          LEFT JOIN delivery_fee_holdings dfh ON dfh.order_id = o.id
         WHERE {where_sql}
         ORDER BY o.created_at DESC, o.id DESC
         LIMIT ? OFFSET ?
        """,
        (limit, offset),
    ).fetchall()

    items = [
        {
            "order_id": int(r["order_id"]),
            "order_number": r["order_number"],
            "crop_name": r["crop_name"],
            "ordered_quantity_kg": float(r["ordered_quantity_kg"]),
            "destination_warehouse": r["destination_warehouse"],
            "warehouse_gps_latitude": (
                float(r["warehouse_gps_latitude"])
                if r["warehouse_gps_latitude"] is not None
                else None
            ),
            "warehouse_gps_longitude": (
                float(r["warehouse_gps_longitude"])
                if r["warehouse_gps_longitude"] is not None
                else None
            ),
            "listing_gps_latitude": float(r["listing_gps_latitude"]),
            "listing_gps_longitude": float(r["listing_gps_longitude"]),
            "max_temperature_celsius": float(r["max_temperature_celsius"]),
            "farmer_name": r["farmer_name"],
            "created_at": r["created_at"],
            "delivery_fee_pkr": (
                float(r["delivery_fee_pkr"])
                if r["delivery_fee_pkr"] is not None
                else None
            ),
            "fee_status": r["fee_status"],
        }
        for r in rows
    ]
    return {"items": items, "page": page, "limit": limit, "total": total}


def get_assigned_deliveries(
    conn: sqlite3.Connection,
    user_id: int,
    status: str | None = None,
    page: int = 1,
    limit: int = 20,
) -> dict[str, Any]:
    """
    Return paginated deliveries claimed by the authenticated transporter,
    newest first, each enriched with derived cold-chain temperature_summary.
    """
    if page < 1 or limit < 1:
        raise InvalidFilterParametersError()
    if status is not None and status not in VALID_DELIVERY_STATUSES:
        raise InvalidFilterParametersError()

    conditions = ["t.user_id = ?"]
    params: list[Any] = [int(user_id)]
    if status is not None:
        conditions.append("d.status = ?")
        params.append(status)

    where_sql = " AND ".join(conditions)
    total_row = conn.execute(
        f"""
        SELECT COUNT(*) AS total
          FROM deliveries d
          JOIN transporters t ON d.transporter_id = t.id
         WHERE {where_sql}
        """,
        params,
    ).fetchone()
    total = int(total_row["total"]) if total_row else 0

    offset = (page - 1) * limit
    rows = conn.execute(
        f"""
        SELECT d.id AS delivery_id,
               o.id AS order_id,
               o.order_number,
               l.crop_name,
               l.gps_latitude AS listing_gps_latitude,
               l.gps_longitude AS listing_gps_longitude,
               o.ordered_quantity_kg,
               o.destination_warehouse,
               b.warehouse_gps_latitude,
               b.warehouse_gps_longitude,
               o.max_temperature_celsius,
               fu.username AS farmer_name,
               o.order_status,
               d.status AS delivery_status,
               d.assigned_at,
               d.picked_up_at,
               d.delivered_at,
               d.delivery_note,
               d.loaded_quantity_kg,
               d.loaded_evidence_ref,
               o.received_quantity_kg,
               o.settled_quantity_kg,
               dfh.held_amount_pkr AS delivery_fee_pkr,
               dfh.fee_status AS fee_status
          FROM deliveries d
          JOIN transporters t ON d.transporter_id = t.id
          JOIN orders o ON d.order_id = o.id
          JOIN listings l ON o.listing_id = l.id
          JOIN farmers f ON o.farmer_id = f.id
          JOIN users fu ON f.user_id = fu.id
          JOIN buyers b ON o.buyer_id = b.id
          LEFT JOIN delivery_fee_holdings dfh ON dfh.order_id = o.id
         WHERE {where_sql}
         ORDER BY d.assigned_at DESC, d.id DESC
         LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    ).fetchall()

    delivery_ids = [int(r["delivery_id"]) for r in rows]
    readings_map = _fetch_readings_by_delivery(conn, delivery_ids)

    items = []
    for r in rows:
        did = int(r["delivery_id"])
        max_temp = float(r["max_temperature_celsius"])
        temp_summary = build_temperature_summary(
            readings_map.get(did, []),
            max_temp,
            include_readings=False,
        )
        items.append(
            {
                "delivery_id": did,
                "order_id": int(r["order_id"]),
                "order_number": r["order_number"],
                "crop_name": r["crop_name"],
                "ordered_quantity_kg": float(r["ordered_quantity_kg"]),
                "destination_warehouse": r["destination_warehouse"],
                "warehouse_gps_latitude": (
                    float(r["warehouse_gps_latitude"])
                    if r["warehouse_gps_latitude"] is not None
                    else None
                ),
                "warehouse_gps_longitude": (
                    float(r["warehouse_gps_longitude"])
                    if r["warehouse_gps_longitude"] is not None
                    else None
                ),
                "listing_gps_latitude": float(r["listing_gps_latitude"]),
                "listing_gps_longitude": float(r["listing_gps_longitude"]),
                "max_temperature_celsius": max_temp,
                "farmer_name": r["farmer_name"],
                "order_status": r["order_status"],
                "delivery_status": r["delivery_status"],
                "assigned_at": r["assigned_at"],
                "picked_up_at": r["picked_up_at"],
                "delivered_at": r["delivered_at"],
                "delivery_note": r["delivery_note"],
                "loaded_quantity_kg": (
                    float(r["loaded_quantity_kg"])
                    if r["loaded_quantity_kg"] is not None
                    else None
                ),
                "loaded_evidence_ref": r["loaded_evidence_ref"],
                "received_quantity_kg": (
                    float(r["received_quantity_kg"])
                    if r["received_quantity_kg"] is not None
                    else None
                ),
                "settled_quantity_kg": (
                    float(r["settled_quantity_kg"])
                    if r["settled_quantity_kg"] is not None
                    else None
                ),
                "temperature_summary": temp_summary,
                "delivery_fee_pkr": (
                    float(r["delivery_fee_pkr"])
                    if r["delivery_fee_pkr"] is not None
                    else None
                ),
                "fee_status": r["fee_status"],
            }
        )
    return {"items": items, "page": page, "limit": limit, "total": total}


def get_delivery_detail(
    conn: sqlite3.Connection,
    order_id: int,
    role: str,
    user_id: int,
    buyer_id: int | None = None,
    farmer_id: int | None = None,
) -> dict[str, Any]:
    """
    Fetch full delivery manifest and cold-chain temperature_summary for an order.
    Authorizes assigned transporter, party buyer, or party farmer; non-party,
    unclaimed, or missing lookups raise unified 404 LogisticsOrderNotFoundError.
    """
    row = conn.execute(
        """
        SELECT d.id AS delivery_id,
               o.id AS order_id,
               o.order_number,
               l.crop_name,
               o.ordered_quantity_kg,
               o.order_status,
               o.buyer_id,
               o.farmer_id,
               d.status AS delivery_status,
               tu.username AS transporter_name,
               t.user_id AS transporter_user_id,
               fu.username AS farmer_name,
               b.company_name AS buyer_company_name,
               l.gps_latitude AS listing_gps_latitude,
               l.gps_longitude AS listing_gps_longitude,
               o.destination_warehouse,
               b.warehouse_gps_latitude,
               b.warehouse_gps_longitude,
               o.max_temperature_celsius,
               d.assigned_at,
               d.picked_up_at,
               d.delivered_at,
               d.delivery_note,
               d.loaded_quantity_kg,
               d.loaded_evidence_ref,
               o.received_quantity_kg,
               o.settled_quantity_kg
          FROM orders o
          JOIN deliveries d ON d.order_id = o.id
          JOIN transporters t ON d.transporter_id = t.id
          JOIN users tu ON t.user_id = tu.id
          JOIN listings l ON o.listing_id = l.id
          JOIN farmers f ON o.farmer_id = f.id
          JOIN users fu ON f.user_id = fu.id
          JOIN buyers b ON o.buyer_id = b.id
         WHERE o.id = ?
        """,
        (order_id,),
    ).fetchone()

    if row is None:
        raise LogisticsOrderNotFoundError()

    if role == "transporter":
        if int(row["transporter_user_id"]) != int(user_id):
            raise LogisticsOrderNotFoundError()
    elif role == "buyer":
        if buyer_id is None or int(row["buyer_id"]) != int(buyer_id):
            raise LogisticsOrderNotFoundError()
    elif role == "farmer":
        if farmer_id is None or int(row["farmer_id"]) != int(farmer_id):
            raise LogisticsOrderNotFoundError()
    else:
        raise LogisticsOrderNotFoundError()

    did = int(row["delivery_id"])
    readings_map = _fetch_readings_by_delivery(conn, [did])
    max_temp = float(row["max_temperature_celsius"])
    temp_summary = build_temperature_summary(
        readings_map.get(did, []),
        max_temp,
        include_readings=False,
    )

    return {
        "delivery_id": did,
        "order_id": int(row["order_id"]),
        "order_number": row["order_number"],
        "crop_name": row["crop_name"],
        "ordered_quantity_kg": float(row["ordered_quantity_kg"]),
        "order_status": row["order_status"],
        "delivery_status": row["delivery_status"],
        "transporter_name": row["transporter_name"],
        "farmer_name": row["farmer_name"],
        "buyer_company_name": row["buyer_company_name"],
        "destination_warehouse": row["destination_warehouse"],
        "warehouse_gps_latitude": (
            float(row["warehouse_gps_latitude"])
            if row["warehouse_gps_latitude"] is not None
            else None
        ),
        "warehouse_gps_longitude": (
            float(row["warehouse_gps_longitude"])
            if row["warehouse_gps_longitude"] is not None
            else None
        ),
        "listing_gps_latitude": float(row["listing_gps_latitude"]),
        "listing_gps_longitude": float(row["listing_gps_longitude"]),
        "max_temperature_celsius": max_temp,
        "assigned_at": row["assigned_at"],
        "picked_up_at": row["picked_up_at"],
        "delivered_at": row["delivered_at"],
        "delivery_note": row["delivery_note"],
        "loaded_quantity_kg": (
            float(row["loaded_quantity_kg"])
            if row["loaded_quantity_kg"] is not None
            else None
        ),
        "loaded_evidence_ref": row["loaded_evidence_ref"],
        "received_quantity_kg": (
            float(row["received_quantity_kg"])
            if row["received_quantity_kg"] is not None
            else None
        ),
        "settled_quantity_kg": (
            float(row["settled_quantity_kg"])
            if row["settled_quantity_kg"] is not None
            else None
        ),
        "temperature_summary": temp_summary,
    }


# ---------------------------------------------------------------------------
# Service Operations — Atomic State-Changing Write Paths
# ---------------------------------------------------------------------------
def claim_job(
    conn: sqlite3.Connection,
    order_id: int,
    user_id: int,
) -> dict[str, Any]:
    """
    Atomically claim an unassigned 'Escrow_Funded' order inside BEGIN IMMEDIATE.
    Lazily creates the transporter profile if absent. Concurrent claims are
    blocked both by transaction locking and deliveries.order_id UNIQUE.
    """
    def _tx() -> dict[str, Any]:
        transporter_id = _get_or_create_transporter_id(conn, user_id)
        prof_row = conn.execute(
            "SELECT verification_status FROM transporters WHERE id = ?",
            (transporter_id,),
        ).fetchone()
        ver_status = prof_row["verification_status"] if prof_row else "pending"
        if ver_status == "pending":
            raise TransporterNotVerifiedError(
                "Your transporter account is pending verification."
            )
        if ver_status == "rejected":
            raise TransporterNotVerifiedError(
                "Your transporter verification was rejected."
            )

        order_row = conn.execute(
            "SELECT id, order_number, order_status FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        if order_row is None:
            raise LogisticsOrderNotFoundError()

        existing_delivery = conn.execute(
            "SELECT id FROM deliveries WHERE order_id = ?",
            (order_id,),
        ).fetchone()
        if existing_delivery is not None:
            raise OrderAlreadyAssignedError()

        if order_row["order_status"] != "Escrow_Funded":
            raise LogisticsOrderNotFoundError()

        now_iso = _format_iso(_utcnow())

        try:
            cur = conn.execute(
                """
                INSERT INTO deliveries
                    (order_id, transporter_id, status, assigned_at, created_at, updated_at)
                VALUES (?, ?, 'Assigned', ?, ?, ?)
                """,
                (order_id, transporter_id, now_iso, now_iso, now_iso),
            )
        except sqlite3.IntegrityError as exc:
            # Backstop if UNIQUE(order_id) fires under contention
            raise OrderAlreadyAssignedError() from exc

        return {
            "delivery_id": int(cur.lastrowid),
            "order_id": int(order_row["id"]),
            "order_number": order_row["order_number"],
            "status": "Assigned",
            "assigned_at": now_iso,
        }

    return _run_in_immediate_tx(conn, _tx)


def _fetch_owned_order_and_delivery(
    conn: sqlite3.Connection,
    order_id: int,
    user_id: int,
    unclaimed_exc_cls: type[LogisticsError],
) -> tuple[sqlite3.Row, sqlite3.Row]:
    """
    Shared lookup for pickup/delivery state transitions:
      - missing order -> 404 LogisticsOrderNotFoundError
      - existing unclaimed order -> 409 (`unclaimed_exc_cls`)
      - claimed by a different transporter -> 404 anti-enumeration
    """
    order_row = conn.execute(
        "SELECT id, listing_id, order_status FROM orders WHERE id = ?",
        (order_id,),
    ).fetchone()
    if order_row is None:
        raise LogisticsOrderNotFoundError()

    delivery_row = conn.execute(
        """
        SELECT d.id, d.status, t.user_id AS transporter_user_id
          FROM deliveries d
          JOIN transporters t ON d.transporter_id = t.id
         WHERE d.order_id = ?
        """,
        (order_id,),
    ).fetchone()
    if delivery_row is None:
        raise unclaimed_exc_cls()

    if int(delivery_row["transporter_user_id"]) != int(user_id):
        raise LogisticsOrderNotFoundError()

    return order_row, delivery_row


def confirm_pickup(
    conn: sqlite3.Connection,
    order_id: int,
    user_id: int,
    loaded_quantity_kg: Any = None,
    loaded_evidence_ref: Any = None,
) -> dict[str, Any]:
    """
    Atomically transition claimed order + listing + delivery upon pickup:
      orders.order_status: Escrow_Funded -> In_Transit
      listings.status:     Sold          -> In Transit
      deliveries.status:   Assigned      -> Picked_Up (picked_up_at + optional loaded quantity recorded)
    """
    def _tx() -> dict[str, Any]:
        order_row, delivery_row = _fetch_owned_order_and_delivery(
            conn, order_id, user_id, InvalidPickupStateError
        )
        if order_row["order_status"] != "Escrow_Funded" or delivery_row["status"] != "Assigned":
            raise InvalidPickupStateError()

        cleaned_qty: float | None = None
        if loaded_quantity_kg is not None:
            if (
                isinstance(loaded_quantity_kg, bool)
                or not isinstance(loaded_quantity_kg, (int, float))
                or not math.isfinite(float(loaded_quantity_kg))
                or float(loaded_quantity_kg) <= 0.0
            ):
                raise InvalidLoadedQuantityError()
            cleaned_qty = float(loaded_quantity_kg)

        cleaned_ref: str | None = (
            loaded_evidence_ref.strip() or None
            if isinstance(loaded_evidence_ref, str)
            else None
        )

        now_iso = _format_iso(_utcnow())
        conn.execute(
            "UPDATE orders SET order_status = 'In_Transit', updated_at = ? WHERE id = ?",
            (now_iso, order_id),
        )
        conn.execute(
            "UPDATE listings SET status = 'In Transit' WHERE id = ?",
            (int(order_row["listing_id"]),),
        )
        conn.execute(
            """
            UPDATE deliveries
               SET status = 'Picked_Up',
                   picked_up_at = ?,
                   loaded_quantity_kg = ?,
                   loaded_evidence_ref = ?,
                   updated_at = ?
             WHERE id = ?
            """,
            (now_iso, cleaned_qty, cleaned_ref, now_iso, int(delivery_row["id"])),
        )

        return {
            "order_id": int(order_row["id"]),
            "order_status": "In_Transit",
            "picked_up_at": now_iso,
            "loaded_quantity_kg": cleaned_qty,
            "loaded_evidence_ref": cleaned_ref,
        }

    return _run_in_immediate_tx(conn, _tx)


def confirm_delivery(
    conn: sqlite3.Connection,
    order_id: int,
    user_id: int,
    delivery_note: Any = None,
) -> dict[str, Any]:
    """
    Atomically transition in-transit order + listing + delivery on physical arrival:
      orders.order_status:            In_Transit -> Delivered (delivered_at set)
      listings.status:                In Transit -> Delivered
      deliveries.status:              Picked_Up  -> Delivered (delivered_at, delivery_note)
      escrow_holdings.auto_release_at: delivered_at + 72 hours (dormant per D-INC3-01)
    """
    cleaned_note: str | None = None
    if delivery_note is not None:
        if not isinstance(delivery_note, str) or len(delivery_note) > MAX_DELIVERY_NOTE_LENGTH:
            raise InvalidDeliveryNoteError()
        cleaned_note = delivery_note.strip() or None

    def _tx() -> dict[str, Any]:
        order_row, delivery_row = _fetch_owned_order_and_delivery(
            conn, order_id, user_id, InvalidDeliveryStateError
        )
        if order_row["order_status"] != "In_Transit" or delivery_row["status"] != "Picked_Up":
            raise InvalidDeliveryStateError()

        now_dt = _utcnow()
        delivered_iso = _format_iso(now_dt)
        auto_release_iso = _format_iso(now_dt + timedelta(hours=AUTO_RELEASE_HOURS))

        conn.execute(
            """
            UPDATE orders
               SET order_status = 'Delivered',
                   delivered_at = ?,
                   updated_at = ?
             WHERE id = ?
            """,
            (delivered_iso, delivered_iso, order_id),
        )
        conn.execute(
            "UPDATE listings SET status = 'Delivered' WHERE id = ?",
            (int(order_row["listing_id"]),),
        )
        conn.execute(
            """
            UPDATE deliveries
               SET status = 'Delivered',
                   delivered_at = ?,
                   delivery_note = ?,
                   updated_at = ?
             WHERE id = ?
            """,
            (delivered_iso, cleaned_note, delivered_iso, int(delivery_row["id"])),
        )
        conn.execute(
            """
            UPDATE escrow_holdings
               SET delivered_at = ?,
                   auto_release_at = ?
             WHERE order_id = ?
            """,
            (delivered_iso, auto_release_iso, order_id),
        )

        return {
            "order_id": int(order_row["id"]),
            "order_status": "Delivered",
            "delivered_at": delivered_iso,
            "auto_release_at": auto_release_iso,
        }

    return _run_in_immediate_tx(conn, _tx)
