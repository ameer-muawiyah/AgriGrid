"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    services/payments_service.py
Module:  Transporter Payments, Fee Floor & Fee Escrow Service Layer
Version: 1.0  (Increment 4 — Phase 1)
Source:  AG-PLAN-PAY-001 v1.0 APPROVED (§4.2, §4.4, §5.2, §6.1)
         Documentation/Increment_4_API_Contracts_Delta.md (§2–§4)

Responsibilities
----------------
  - Owns pinned rate-card constants (`RATE_PKR_PER_TONNE_KM`, `MIN_FEE_PKR`) and
    pure haversine route distance + delivery fee floor computation.
  - Owns transaction-participating `delivery_fee_holdings` primitives
    (`create_fee_holding`, `release_delivery_fee`, `refund_delivery_fee`,
    `freeze_delivery_fee`), executing inside the caller's active transaction.
  - Owns `transporters` lazy-profile resolution and `transporter_wallets`
    management (`get_or_create_transporter_id`,
    `get_or_create_transporter_wallet`, `get_transporter_wallet_balance`).
  - Owns `raise_delivery_fee` top-level `BEGIN IMMEDIATE` orchestrator.
"""

from __future__ import annotations

import math
import sqlite3
from datetime import datetime, timezone
from typing import Any

# ---------------------------------------------------------------------------
# Pinned Policy Constants (Plan §4.4, Contracts §2.1)
# ---------------------------------------------------------------------------
RATE_PKR_PER_TONNE_KM: int = 30
MIN_FEE_PKR: int = 2500
EARTH_RADIUS_KM: float = 6371.0

# ---------------------------------------------------------------------------
# Pinned Error Strings (Contracts §2.4)
# ---------------------------------------------------------------------------
ERR_INVALID_FEE_AMOUNT = "Delivery fee must be a valid amount."
ERR_FEE_BELOW_MINIMUM = "Delivery fee is below the minimum for this delivery."
ERR_FEE_ORDER_LOCKED = "Delivery fee can only be changed before a transporter claims the order."
ERR_FEE_NOT_INCREASED = "Delivery fee must be greater than the current posted fee."
ERR_INSUFFICIENT_BALANCE = "Insufficient wallet balance."
ERR_ORDER_NOT_FOUND = "Order not found."
ERR_LISTING_NOT_FOUND = "Listing not found."


# ---------------------------------------------------------------------------
# Typed Domain Exceptions
# ---------------------------------------------------------------------------
class PaymentsError(Exception):
    """Base domain exception for transporter payments operations."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class PaymentOrderNotFoundError(PaymentsError):
    """404 Not Found when an order does not exist or is not owned by the buyer."""

    def __init__(self) -> None:
        super().__init__(ERR_ORDER_NOT_FOUND, 404)


class PaymentListingNotFoundError(PaymentsError):
    """404 Not Found when a listing is missing or soft-deleted."""

    def __init__(self) -> None:
        super().__init__(ERR_LISTING_NOT_FOUND, 404)


class InvalidDeliveryFeeAmountError(PaymentsError):
    """400 Bad Request when delivery_fee_pkr is missing, bool/non-numeric, or <= 0."""

    def __init__(self) -> None:
        super().__init__(ERR_INVALID_FEE_AMOUNT, 400)


class DeliveryFeeBelowMinimumError(PaymentsError):
    """400 Bad Request when delivery_fee_pkr < computed floor_fee_pkr."""

    def __init__(self) -> None:
        super().__init__(ERR_FEE_BELOW_MINIMUM, 400)


class DeliveryFeeOrderLockedError(PaymentsError):
    """400 Bad Request when order is claimed or not Escrow_Funded."""

    def __init__(self) -> None:
        super().__init__(ERR_FEE_ORDER_LOCKED, 400)


class DeliveryFeeNotIncreasedError(PaymentsError):
    """400 Bad Request when raise fee is <= current held fee."""

    def __init__(self) -> None:
        super().__init__(ERR_FEE_NOT_INCREASED, 400)


class InsufficientWalletBalanceError(PaymentsError):
    """400 Bad Request when buyer wallet cannot cover the required amount/delta."""

    def __init__(self) -> None:
        super().__init__(ERR_INSUFFICIENT_BALANCE, 400)


class DeliveryFeeIntegrityError(PaymentsError):
    """Domain integrity failure (e.g. missing delivery row or illegal holding state)."""

    def __init__(self, message: str, status_code: int = 500) -> None:
        super().__init__(message, status_code)


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------
def _utcnow_iso() -> str:
    """Return current UTC timestamp formatted in DB ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def validate_delivery_fee_amount(raw_amount: Any) -> float:
    """
    Validate a submitted delivery_fee_pkr value.
    Rejects None, booleans, strings, non-finite numbers, and <= 0 values.
    """
    if isinstance(raw_amount, bool) or not isinstance(raw_amount, (int, float)):
        raise InvalidDeliveryFeeAmountError()

    amount = float(raw_amount)
    if not math.isfinite(amount) or amount <= 0.0:
        raise InvalidDeliveryFeeAmountError()
    return amount


# ---------------------------------------------------------------------------
# Pure Floor Math & Quote Resolution (Plan §4.4, Contracts §2.1 & §3.1)
# ---------------------------------------------------------------------------
def compute_route_distance_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """Compute great-circle haversine distance in kilometres (Earth radius 6371.0 km)."""
    phi1 = math.radians(float(lat1))
    phi2 = math.radians(float(lat2))
    d_phi = math.radians(float(lat2) - float(lat1))
    d_lambda = math.radians(float(lon2) - float(lon1))

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * (math.sin(d_lambda / 2.0) ** 2)
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_KM * c


def compute_delivery_fee_floor(
    listing_lat: float | None,
    listing_lon: float | None,
    warehouse_lat: float | None,
    warehouse_lon: float | None,
    quantity_kg: float,
) -> tuple[int, str, float | None]:
    """
    Compute the minimum delivery fee floor for a listing-to-warehouse route.
    Returns (floor_fee_pkr, floor_basis, distance_km).
    """
    if (
        listing_lat is None
        or listing_lon is None
        or warehouse_lat is None
        or warehouse_lon is None
    ):
        return MIN_FEE_PKR, "flat_minimum", None

    distance_km = compute_route_distance_km(
        float(listing_lat),
        float(listing_lon),
        float(warehouse_lat),
        float(warehouse_lon),
    )
    tonnes = float(quantity_kg) / 1000.0
    computed_floor = math.ceil(distance_km * tonnes * RATE_PKR_PER_TONNE_KM)
    floor_fee_pkr = max(MIN_FEE_PKR, int(computed_floor))
    return floor_fee_pkr, "distance", distance_km


def get_delivery_fee_quote(
    conn: sqlite3.Connection,
    listing_id: int,
    buyer_id: int,
) -> dict[str, Any]:
    """
    Compute advisory delivery-fee quote from persisted listing and buyer warehouse data.
    Creates nothing and reserves nothing.
    """
    listing_row = conn.execute(
        """
        SELECT gps_latitude, gps_longitude, quantity_kg
          FROM listings
         WHERE id = ? AND is_deleted = 0
        """,
        (int(listing_id),),
    ).fetchone()
    if not listing_row:
        raise PaymentListingNotFoundError()

    buyer_row = conn.execute(
        """
        SELECT warehouse_gps_latitude, warehouse_gps_longitude
          FROM buyers
         WHERE id = ?
        """,
        (int(buyer_id),),
    ).fetchone()
    warehouse_lat = buyer_row[0] if buyer_row else None
    warehouse_lon = buyer_row[1] if buyer_row else None

    floor_fee_pkr, floor_basis, distance_km = compute_delivery_fee_floor(
        listing_row[0],
        listing_row[1],
        warehouse_lat,
        warehouse_lon,
        float(listing_row[2]),
    )
    return {
        "distance_km": round(distance_km, 3) if distance_km is not None else None,
        "floor_fee_pkr": floor_fee_pkr,
        "floor_basis": floor_basis,
    }


# ---------------------------------------------------------------------------
# Transaction-Participating Fee Primitives (Plan §4.2 Rules 3–4)
# Must execute inside caller's active transaction (no BEGIN/COMMIT/ROLLBACK).
# ---------------------------------------------------------------------------
def create_fee_holding(
    conn: sqlite3.Connection,
    order_id: int,
    amount_pkr: float,
    now: str | None = None,
) -> dict[str, Any]:
    """Insert a new HELD delivery_fee_holdings row inside caller's transaction."""
    amount = validate_delivery_fee_amount(amount_pkr)
    held_at = now or _utcnow_iso()
    conn.execute(
        """
        INSERT INTO delivery_fee_holdings (
            order_id, held_amount_pkr, fee_status, held_at
        ) VALUES (?, ?, 'HELD', ?)
        """,
        (int(order_id), amount, held_at),
    )
    return {
        "order_id": int(order_id),
        "held_amount_pkr": float(amount),
        "fee_status": "HELD",
        "held_at": held_at,
    }


def release_delivery_fee(
    conn: sqlite3.Connection,
    order_id: int,
    trigger: str = "buyer_confirmation",
) -> dict[str, Any]:
    """
    Release held delivery fee to the claiming transporter's wallet.
    Safe no-op returning null fields when no holding exists; idempotent if already RELEASED.
    Must be called inside the caller's active transaction.
    """
    cursor = conn.cursor()
    holding = cursor.execute(
        """
        SELECT held_amount_pkr, fee_status, release_tx_ref
          FROM delivery_fee_holdings
         WHERE order_id = ?
        """,
        (int(order_id),),
    ).fetchone()
    if not holding:
        return {
            "delivery_fee_pkr": None,
            "fee_status": None,
            "fee_release_tx_ref": None,
            "released_amount_pkr": None,
            "transporter_id": None,
            "transporter_new_balance_pkr": None,
        }

    held_amount_pkr = float(holding[0])
    fee_status = holding[1]
    recorded_ref = holding[2]

    if fee_status == "RELEASED":
        return {
            "delivery_fee_pkr": round(held_amount_pkr, 2),
            "fee_status": "RELEASED",
            "fee_release_tx_ref": recorded_ref,
            "released_amount_pkr": 0.0,
            "transporter_id": None,
            "transporter_new_balance_pkr": None,
        }

    if fee_status not in ("HELD", "DISPUTED"):
        raise DeliveryFeeIntegrityError(
            f"Delivery fee holding for order_id {order_id} cannot be released from status '{fee_status}'.",
            status_code=400,
        )

    deliv = cursor.execute(
        "SELECT transporter_id FROM deliveries WHERE order_id = ?",
        (int(order_id),),
    ).fetchone()
    if not deliv:
        raise DeliveryFeeIntegrityError(
            f"Delivery record missing for order_id: {order_id}",
            status_code=500,
        )
    transporter_id = int(deliv[0])

    now_ts = _utcnow_iso()
    fee_release_tx_ref = f"TRIGGER:{trigger};REF:TX-{int(order_id)}-FEE"

    cursor.execute(
        """
        UPDATE delivery_fee_holdings
           SET fee_status = 'RELEASED',
               released_at = ?,
               release_tx_ref = ?
         WHERE order_id = ? AND fee_status IN ('HELD', 'DISPUTED')
        """,
        (now_ts, fee_release_tx_ref, int(order_id)),
    )

    transporter_new_balance_pkr = None
    if cursor.rowcount == 1:
        cursor.execute(
            """
            INSERT INTO transporter_wallets (transporter_id, balance_pkr, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(transporter_id) DO UPDATE SET
                balance_pkr = round(balance_pkr + excluded.balance_pkr, 2),
                updated_at = excluded.updated_at
            """,
            (transporter_id, held_amount_pkr, now_ts),
        )
        bal_row = cursor.execute(
            "SELECT balance_pkr FROM transporter_wallets WHERE transporter_id = ?",
            (transporter_id,),
        ).fetchone()
        transporter_new_balance_pkr = (
            round(float(bal_row[0]), 2) if bal_row else round(held_amount_pkr, 2)
        )

    return {
        "delivery_fee_pkr": round(held_amount_pkr, 2),
        "fee_status": "RELEASED",
        "fee_release_tx_ref": fee_release_tx_ref,
        "released_amount_pkr": round(held_amount_pkr, 2),
        "transporter_id": transporter_id,
        "transporter_new_balance_pkr": transporter_new_balance_pkr,
    }


def refund_delivery_fee(
    conn: sqlite3.Connection,
    order_id: int,
    trigger: str,
) -> dict[str, Any]:
    """
    Refund held delivery fee back to the purchasing buyer, leaving released_at NULL.
    Safe no-op returning null fields when no holding exists; idempotent if already REFUNDED.
    Must be called inside the caller's active transaction.
    """
    cursor = conn.cursor()
    holding = cursor.execute(
        """
        SELECT held_amount_pkr, fee_status, release_tx_ref
          FROM delivery_fee_holdings
         WHERE order_id = ?
        """,
        (int(order_id),),
    ).fetchone()
    if not holding:
        return {
            "delivery_fee_pkr": None,
            "fee_status": None,
            "fee_release_tx_ref": None,
            "refunded_amount_pkr": None,
            "buyer_new_balance_pkr": None,
        }

    held_amount_pkr = float(holding[0])
    fee_status = holding[1]
    recorded_ref = holding[2]

    if fee_status == "REFUNDED":
        return {
            "delivery_fee_pkr": round(held_amount_pkr, 2),
            "fee_status": "REFUNDED",
            "fee_release_tx_ref": recorded_ref,
            "refunded_amount_pkr": 0.0,
            "buyer_new_balance_pkr": None,
        }

    if fee_status not in ("HELD", "DISPUTED"):
        raise DeliveryFeeIntegrityError(
            f"Delivery fee holding for order_id {order_id} cannot be refunded from status '{fee_status}'.",
            status_code=400,
        )

    order_row = cursor.execute(
        "SELECT buyer_id FROM orders WHERE id = ?",
        (int(order_id),),
    ).fetchone()
    if not order_row:
        raise PaymentOrderNotFoundError()
    buyer_id = int(order_row[0])

    now_ts = _utcnow_iso()
    fee_refund_tx_ref = f"TRIGGER:{trigger};REF:TX-{int(order_id)}-FEE-REFUND"

    cursor.execute(
        """
        UPDATE delivery_fee_holdings
           SET fee_status = 'REFUNDED',
               release_tx_ref = ?
         WHERE order_id = ? AND fee_status IN ('HELD', 'DISPUTED')
        """,
        (fee_refund_tx_ref, int(order_id)),
    )

    buyer_new_balance_pkr = None
    if cursor.rowcount == 1:
        cursor.execute(
            """
            UPDATE buyer_wallets
               SET balance_pkr = round(balance_pkr + ?, 2),
                   updated_at = ?
             WHERE buyer_id = ?
            """,
            (held_amount_pkr, now_ts, buyer_id),
        )
        bal_row = cursor.execute(
            "SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = ?",
            (buyer_id,),
        ).fetchone()
        buyer_new_balance_pkr = round(float(bal_row[0]), 2) if bal_row else 0.0

    return {
        "delivery_fee_pkr": round(held_amount_pkr, 2),
        "fee_status": "REFUNDED",
        "fee_release_tx_ref": fee_refund_tx_ref,
        "refunded_amount_pkr": round(held_amount_pkr, 2),
        "buyer_new_balance_pkr": buyer_new_balance_pkr,
    }


def freeze_delivery_fee(
    conn: sqlite3.Connection,
    order_id: int,
) -> dict[str, Any]:
    """
    Freeze held delivery fee in DISPUTED state with zero money movement or timestamps.
    Safe no-op returning null fields when no holding exists; idempotent if already DISPUTED.
    Must be called inside the caller's active transaction.
    """
    cursor = conn.cursor()
    holding = cursor.execute(
        """
        SELECT held_amount_pkr, fee_status
          FROM delivery_fee_holdings
         WHERE order_id = ?
        """,
        (int(order_id),),
    ).fetchone()
    if not holding:
        return {
            "delivery_fee_pkr": None,
            "fee_status": None,
        }

    held_amount_pkr = float(holding[0])
    fee_status = holding[1]

    if fee_status == "DISPUTED":
        return {
            "delivery_fee_pkr": round(held_amount_pkr, 2),
            "fee_status": "DISPUTED",
        }

    if fee_status != "HELD":
        raise DeliveryFeeIntegrityError(
            f"Delivery fee holding for order_id {order_id} cannot be frozen from status '{fee_status}'.",
            status_code=400,
        )

    cursor.execute(
        """
        UPDATE delivery_fee_holdings
           SET fee_status = 'DISPUTED'
         WHERE order_id = ? AND fee_status = 'HELD'
        """,
        (int(order_id),),
    )

    return {
        "delivery_fee_pkr": round(held_amount_pkr, 2),
        "fee_status": "DISPUTED",
    }


# ---------------------------------------------------------------------------
# Transporter Identity & Wallet Operations (Plan §4.2 Rule 5, Contracts §3.3)
# ---------------------------------------------------------------------------
def get_or_create_transporter_id(conn: sqlite3.Connection, user_id: int) -> int:
    """
    Return `transporters.id` for `user_id`, lazily creating the profile row
    if the user has not yet had one created.
    """
    row = conn.execute(
        "SELECT id FROM transporters WHERE user_id = ?",
        (int(user_id),),
    ).fetchone()
    if row:
        return int(row[0])

    conn.execute(
        "INSERT INTO transporters (user_id) VALUES (?) ON CONFLICT(user_id) DO NOTHING",
        (int(user_id),),
    )
    row = conn.execute(
        "SELECT id FROM transporters WHERE user_id = ?",
        (int(user_id),),
    ).fetchone()
    return int(row[0])


def get_or_create_transporter_wallet(
    conn: sqlite3.Connection,
    transporter_id: int,
) -> dict[str, Any]:
    """
    Return the `transporter_wallets` row as a dict, creating it at balance 0.00
    if missing.
    """
    now_ts = _utcnow_iso()
    conn.execute(
        """
        INSERT INTO transporter_wallets (transporter_id, balance_pkr, updated_at)
        VALUES (?, 0.00, ?)
        ON CONFLICT(transporter_id) DO NOTHING
        """,
        (int(transporter_id), now_ts),
    )
    row = conn.execute(
        """
        SELECT id, transporter_id, balance_pkr, updated_at
          FROM transporter_wallets
         WHERE transporter_id = ?
        """,
        (int(transporter_id),),
    ).fetchone()
    return {
        "id": int(row[0]),
        "transporter_id": int(row[1]),
        "balance_pkr": float(row[2]),
        "updated_at": row[3],
    }


def get_transporter_wallet_balance(
    conn: sqlite3.Connection,
    transporter_id: int,
) -> float:
    """
    Return the transporter's wallet balance in PKR, creating the wallet row
    at 0.00 on first read if absent.
    """
    wallet = get_or_create_transporter_wallet(conn, transporter_id)
    return float(wallet["balance_pkr"])


# ---------------------------------------------------------------------------
# Raise / First-Post Delivery Fee Orchestrator (Plan §4.2 Rule 6, Contracts §3.2)
# ---------------------------------------------------------------------------
def raise_delivery_fee(
    conn: sqlite3.Connection,
    order_id: int,
    buyer_id: int,
    new_fee_pkr: Any,
) -> dict[str, Any]:
    """
    Set a delivery fee on an unclaimed fee-less Escrow_Funded order or strictly
    increase an existing held fee, debiting only the difference inside BEGIN IMMEDIATE.
    Guard evaluation order follows API Contracts Delta §3.2 verbatim.
    """
    prev_isolation = conn.isolation_level
    conn.isolation_level = None
    in_tx = False
    try:
        conn.execute("BEGIN IMMEDIATE;")
        in_tx = True
        cursor = conn.cursor()

        row = cursor.execute(
            """
            SELECT o.id, o.order_number, o.order_status, o.ordered_quantity_kg,
                   l.gps_latitude, l.gps_longitude,
                   b.warehouse_gps_latitude, b.warehouse_gps_longitude,
                   d.id,
                   dfh.id, dfh.held_amount_pkr, dfh.fee_status
              FROM orders o
              JOIN listings l ON l.id = o.listing_id
              JOIN buyers b ON b.id = o.buyer_id
              LEFT JOIN deliveries d ON d.order_id = o.id
              LEFT JOIN delivery_fee_holdings dfh ON dfh.order_id = o.id
             WHERE o.id = ? AND o.buyer_id = ?
            """,
            (int(order_id), int(buyer_id)),
        ).fetchone()

        # Guard 3: Order exists & belongs to calling buyer -> 404
        if not row:
            raise PaymentOrderNotFoundError()

        (
            found_order_id,
            order_number,
            order_status,
            ordered_quantity_kg,
            listing_lat,
            listing_lon,
            warehouse_lat,
            warehouse_lon,
            delivery_id,
            fee_holding_id,
            current_held_raw,
            current_fee_status,
        ) = row

        # Guard 4: Unclaimed and Escrow_Funded -> 400
        if order_status != "Escrow_Funded" or delivery_id is not None:
            raise DeliveryFeeOrderLockedError()

        # Guard 5: Fee validity -> 400
        fee = validate_delivery_fee_amount(new_fee_pkr)

        # Guard 6: Floor check -> 400
        floor_fee_pkr, _, _ = compute_delivery_fee_floor(
            listing_lat,
            listing_lon,
            warehouse_lat,
            warehouse_lon,
            float(ordered_quantity_kg),
        )
        if fee < floor_fee_pkr:
            raise DeliveryFeeBelowMinimumError()

        # Guard 7: Strict increase over current held fee (0 when absent) -> 400
        if fee_holding_id is not None and current_fee_status != "HELD":
            raise DeliveryFeeOrderLockedError()
        current_held = float(current_held_raw) if current_held_raw is not None else 0.0
        if fee <= current_held:
            raise DeliveryFeeNotIncreasedError()

        # Guard 8: Buyer wallet covers difference -> 400
        delta_pkr = fee - current_held
        wallet_row = cursor.execute(
            "SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = ?",
            (int(buyer_id),),
        ).fetchone()
        if not wallet_row or float(wallet_row[0]) < delta_pkr:
            raise InsufficientWalletBalanceError()

        now_ts = _utcnow_iso()
        cursor.execute(
            """
            UPDATE buyer_wallets
               SET balance_pkr = round(balance_pkr - ?, 2),
                   updated_at = ?
             WHERE buyer_id = ?
            """,
            (delta_pkr, now_ts, int(buyer_id)),
        )

        if fee_holding_id is None:
            create_fee_holding(conn, int(found_order_id), fee, now=now_ts)
        else:
            cursor.execute(
                """
                UPDATE delivery_fee_holdings
                   SET held_amount_pkr = ?,
                       held_at = ?
                 WHERE order_id = ? AND fee_status = 'HELD'
                """,
                (fee, now_ts, int(found_order_id)),
            )

        bal_row = cursor.execute(
            "SELECT balance_pkr FROM buyer_wallets WHERE buyer_id = ?",
            (int(buyer_id),),
        ).fetchone()
        remaining_balance = round(float(bal_row[0]), 2) if bal_row else 0.0

        conn.execute("COMMIT;")
        in_tx = False

        return {
            "order_id": int(found_order_id),
            "order_number": order_number,
            "delivery_fee_pkr": float(fee),
            "delivery_fee_floor_pkr": int(floor_fee_pkr),
            "fee_status": "HELD",
            "remaining_wallet_balance_pkr": remaining_balance,
        }
    except Exception:
        if in_tx:
            conn.execute("ROLLBACK;")
        raise
    finally:
        conn.isolation_level = prev_isolation
