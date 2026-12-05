"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    services/coldchain_service.py
Module:  Cold-Chain Temperature Monitoring Service (Domain & Persistence Layer)
Version: 1.0  (Increment 3 — Phase 1)
Source:  AG-PLAN-INC3-001 v1.0 APPROVED (§4.2, §5.2, §6.2, §6.5)
         Increment 3 API Contracts Delta (§2.5, §4.1–§4.2)

Responsibilities
----------------
  - Owns ALL `temperature_readings` SQL reads and append-only writes.
  - Validates checkpoint enum ('pickup', 'mid_route', 'delivery') and temperature
    bounds (-25.0 to 30.0 °C, numeric non-bool).
  - Enforces the FR-CCL-001 delivery-checkpoint timing rule: 'delivery' readings
    are accepted only when `orders.order_status == 'Delivered'`.
  - Computes breach state dynamically as a pure function of readings and
    `orders.max_temperature_celsius` (derived on read, never persisted).
"""

from __future__ import annotations

import math
import sqlite3
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
VALID_CHECKPOINTS: frozenset[str] = frozenset({"pickup", "mid_route", "delivery"})
MIN_TEMP_C: float = -25.0
MAX_TEMP_C: float = 30.0


# ---------------------------------------------------------------------------
# Domain Exceptions
# ---------------------------------------------------------------------------
class ColdChainError(Exception):
    """Base domain exception for cold-chain operations."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class InvalidTemperatureInputError(ColdChainError):
    """Raised when temperature_c is missing, non-numeric, boolean, or out of range."""

    def __init__(self) -> None:
        super().__init__(
            "Temperature must be between -25 and 30 degrees Celsius.",
            400,
        )


class InvalidCheckpointError(ColdChainError):
    """Raised when checkpoint is not in ('pickup', 'mid_route', 'delivery')."""

    def __init__(self) -> None:
        super().__init__(
            "Checkpoint must be pickup, mid_route, or delivery.",
            400,
        )


class DeliveryCheckpointPrematureError(ColdChainError):
    """Raised when logging a 'delivery' checkpoint before order_status is 'Delivered'."""

    def __init__(self) -> None:
        super().__init__(
            "A delivery temperature reading is only accepted once the order is Delivered.",
            400,
        )


class ColdChainOrderNotFoundError(ColdChainError):
    """Unified 404 anti-enumeration error for missing/unassigned/non-party orders."""

    def __init__(self) -> None:
        super().__init__("Order not found.", 404)


# ---------------------------------------------------------------------------
# Internal & Pure Helpers
# ---------------------------------------------------------------------------
def _utcnow_iso() -> str:
    """Return current UTC timestamp formatted as YYYY-MM-DDTHH:MM:SSZ."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _extract_temperature(item: Any) -> float:
    """Extract numeric temperature_c from a float, dict, or sqlite3.Row."""
    if isinstance(item, (sqlite3.Row, Mapping)):
        return float(item["temperature_c"])
    return float(item)


def validate_reading_inputs(temperature_c: Any, checkpoint: Any) -> tuple[float, str]:
    """
    Validate temperature_c and checkpoint inputs against FR-CCL-001 rules.
    Raises InvalidTemperatureInputError or InvalidCheckpointError (HTTP 400).
    """
    if (
        temperature_c is None
        or isinstance(temperature_c, bool)
        or not isinstance(temperature_c, (int, float))
        or not math.isfinite(float(temperature_c))
    ):
        raise InvalidTemperatureInputError()

    temp_val = float(temperature_c)
    if temp_val < MIN_TEMP_C or temp_val > MAX_TEMP_C:
        raise InvalidTemperatureInputError()

    if not isinstance(checkpoint, str) or checkpoint not in VALID_CHECKPOINTS:
        raise InvalidCheckpointError()

    return temp_val, checkpoint


def is_breach_reading(temperature_c: float, max_temperature_celsius: float) -> bool:
    """Pure predicate: True iff reading strictly exceeds order max_temperature_celsius."""
    return float(temperature_c) > float(max_temperature_celsius)


def compute_breach_flag(
    readings: Sequence[Any],
    max_temperature_celsius: float,
) -> bool:
    """
    Pure breach computation over a sequence of readings (dicts, sqlite3.Rows, or floats)
    against max_temperature_celsius. Derived only — never stored in the database.
    """
    threshold = float(max_temperature_celsius)
    return any(_extract_temperature(r) > threshold for r in readings)


def build_temperature_summary(
    readings: Sequence[sqlite3.Row | Mapping[str, Any]],
    max_temperature_celsius: float,
    include_readings: bool = False,
) -> dict[str, Any]:
    """
    Build the standard cold-chain temperature_summary dictionary (and optionally
    the chronological readings array for Endpoint 8).
    """
    if not readings:
        summary: dict[str, Any] = {
            "reading_count": 0,
            "min_c": None,
            "max_c": None,
            "last_c": None,
            "last_recorded_at": None,
            "breach": False,
        }
        if include_readings:
            summary["readings"] = []
        return summary

    temps = [float(r["temperature_c"]) for r in readings]
    last_row = readings[-1]
    summary = {
        "reading_count": len(readings),
        "min_c": min(temps),
        "max_c": max(temps),
        "last_c": float(last_row["temperature_c"]),
        "last_recorded_at": last_row["recorded_at"],
        "breach": compute_breach_flag(readings, max_temperature_celsius),
    }
    if include_readings:
        summary["readings"] = [
            {
                "reading_id": int(r["id"]),
                "temperature_c": float(r["temperature_c"]),
                "checkpoint": r["checkpoint"],
                "recorded_at": r["recorded_at"],
            }
            for r in readings
        ]
    return summary


# ---------------------------------------------------------------------------
# Service Operations
# ---------------------------------------------------------------------------
def _fetch_order_delivery_context(
    conn: sqlite3.Connection,
    order_id: int,
) -> sqlite3.Row | None:
    """Fetch order + assigned delivery + transporter user_id for authorization checks."""
    return conn.execute(
        """
        SELECT o.id AS order_id,
               o.order_status,
               o.buyer_id,
               o.farmer_id,
               o.max_temperature_celsius,
               d.id AS delivery_id,
               d.status AS delivery_status,
               t.user_id AS transporter_user_id
          FROM orders o
          JOIN deliveries d ON d.order_id = o.id
          JOIN transporters t ON d.transporter_id = t.id
         WHERE o.id = ?
        """,
        (order_id,),
    ).fetchone()


def log_temperature_reading(
    conn: sqlite3.Connection,
    order_id: int,
    user_id: int,
    temperature_c: Any,
    checkpoint: Any,
) -> dict[str, Any]:
    """
    Append an immutable cold-chain reading for an assigned delivery.

    Enforces:
      - Valid numeric temperature_c in [-25.0, 30.0] and checkpoint in VALID_CHECKPOINTS
      - Unified 404 anti-enumeration for missing order, unclaimed order, or wrong transporter
      - FR-CCL-001: 'delivery' checkpoint rejected with 400 until order_status == 'Delivered'
    """
    temp_val, checkpoint_val = validate_reading_inputs(temperature_c, checkpoint)

    prev_isolation = conn.isolation_level
    conn.isolation_level = None
    in_tx = False
    try:
        conn.execute("BEGIN IMMEDIATE;")
        in_tx = True

        ctx = _fetch_order_delivery_context(conn, order_id)
        if ctx is None or int(ctx["transporter_user_id"]) != int(user_id):
            raise ColdChainOrderNotFoundError()

        if checkpoint_val == "delivery" and ctx["order_status"] != "Delivered":
            raise DeliveryCheckpointPrematureError()

        now_iso = _utcnow_iso()
        cur = conn.execute(
            """
            INSERT INTO temperature_readings
                (delivery_id, temperature_c, checkpoint, recorded_at, recorded_by)
            VALUES (?, ?, ?, ?, ?)
            """,
            (int(ctx["delivery_id"]), temp_val, checkpoint_val, now_iso, int(user_id)),
        )
        reading_id = int(cur.lastrowid)

        conn.execute("COMMIT;")
        in_tx = False
    except Exception:
        if in_tx:
            conn.execute("ROLLBACK;")
        raise
    finally:
        conn.isolation_level = prev_isolation

    return {
        "reading_id": reading_id,
        "temperature_c": temp_val,
        "checkpoint": checkpoint_val,
        "recorded_at": now_iso,
        "breach": is_breach_reading(temp_val, float(ctx["max_temperature_celsius"])),
    }


def get_temperature_summary(
    conn: sqlite3.Connection,
    order_id: int,
    role: str,
    user_id: int,
    buyer_id: int | None = None,
    farmer_id: int | None = None,
) -> dict[str, Any]:
    """
    Retrieve aggregated temperature_summary and chronological readings for an order's
    delivery. Authorizes assigned transporter, party buyer, or party farmer; all other
    non-party or missing lookups raise unified 404 ColdChainOrderNotFoundError.
    """
    ctx = _fetch_order_delivery_context(conn, order_id)
    if ctx is None:
        raise ColdChainOrderNotFoundError()

    if role == "transporter":
        if int(ctx["transporter_user_id"]) != int(user_id):
            raise ColdChainOrderNotFoundError()
    elif role == "buyer":
        if buyer_id is None or int(ctx["buyer_id"]) != int(buyer_id):
            raise ColdChainOrderNotFoundError()
    elif role == "farmer":
        if farmer_id is None or int(ctx["farmer_id"]) != int(farmer_id):
            raise ColdChainOrderNotFoundError()
    else:
        raise ColdChainOrderNotFoundError()

    readings = conn.execute(
        """
        SELECT id, temperature_c, checkpoint, recorded_at
          FROM temperature_readings
         WHERE delivery_id = ?
         ORDER BY recorded_at ASC, id ASC
        """,
        (int(ctx["delivery_id"]),),
    ).fetchall()

    max_temp = float(ctx["max_temperature_celsius"])
    summary = build_temperature_summary(readings, max_temp, include_readings=True)
    return {
        "order_id": int(ctx["order_id"]),
        "max_temperature_celsius": max_temp,
        **summary,
    }
