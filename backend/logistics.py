"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    logistics.py
Module:  Logistics Dispatch & Cold-Chain Blueprint
Version: 3.0  (Increment 3 — Phase 3 Logistics & Cold-Chain Monitoring)
Source:  AG-PLAN-INC3-001 v1.0 APPROVED (§6, §9 Tasks 2.1 & 3.1)
         Increment 3 API Contracts Delta (§2.5, §3–§4)

Purpose
-------
HTTP controller for /api/logistics/* delivery dispatch and cold-chain
monitoring endpoints.
"""

from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from auth import token_required
import services.coldchain_service as coldchain_service
from services.coldchain_service import ColdChainError
import services.logistics_service as logistics_service
from services.logistics_service import (
    InvalidFilterParametersError,
    LogisticsError,
)

logistics_bp = Blueprint("logistics", __name__, url_prefix="/api/logistics")


# ---------------------------------------------------------------------------
# Request Helpers
# ---------------------------------------------------------------------------
def _deny_role():
    """Return pinned 403 Access denied envelope for unauthorized roles."""
    return jsonify({"success": False, "error": "Access denied."}), 403


def _parse_pagination() -> tuple[int, int]:
    """Parse and validate `page` (>= 1) and `limit` (>= 1) query parameters."""
    raw_page = request.args.get("page", "1")
    raw_limit = request.args.get("limit", "20")
    try:
        page = int(raw_page)
        limit = int(raw_limit)
    except (TypeError, ValueError) as exc:
        raise InvalidFilterParametersError() from exc

    if page < 1 or limit < 1:
        raise InvalidFilterParametersError()
    return page, limit


# ---------------------------------------------------------------------------
# §6 Logistics & Cold-Chain Routes (Phase 1 Blueprint Shell)
# ---------------------------------------------------------------------------
@logistics_bp.route("/jobs", methods=["GET"])
@token_required
def list_open_jobs():
    """Return paginated unassigned 'Escrow_Funded' orders for transporters."""
    if g.role != "transporter":
        return _deny_role()

    allowed_params = {"page", "limit"}
    if not set(request.args.keys()).issubset(allowed_params):
        return jsonify({"success": False, "error": "Invalid filter parameters."}), 400

    try:
        page, limit = _parse_pagination()
        result = logistics_service.get_open_jobs(
            current_app.get_db(),
            page=page,
            limit=limit,
        )
    except InvalidFilterParametersError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return (
        jsonify(
            {
                "success": True,
                "data": result["items"],
                "page": result["page"],
                "limit": result["limit"],
                "total": result["total"],
            }
        ),
        200,
    )


@logistics_bp.route("/assigned", methods=["GET"])
@token_required
def list_assigned_deliveries():
    """Return paginated deliveries claimed by the authenticated transporter."""
    if g.role != "transporter":
        return _deny_role()

    allowed_params = {"status", "page", "limit"}
    if not set(request.args.keys()).issubset(allowed_params):
        return jsonify({"success": False, "error": "Invalid filter parameters."}), 400

    status_filter = request.args.get("status")
    if status_filter is not None and status_filter.strip() != "":
        status_filter = status_filter.strip()
    else:
        status_filter = None

    try:
        page, limit = _parse_pagination()
        result = logistics_service.get_assigned_deliveries(
            current_app.get_db(),
            user_id=g.user_id,
            status=status_filter,
            page=page,
            limit=limit,
        )
    except LogisticsError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return (
        jsonify(
            {
                "success": True,
                "data": result["items"],
                "page": result["page"],
                "limit": result["limit"],
                "total": result["total"],
            }
        ),
        200,
    )


@logistics_bp.route("/orders/<int:order_id>/claim", methods=["POST"])
@token_required
def claim_delivery_job(order_id: int):
    """Atomically claim an unassigned Escrow_Funded order."""
    if g.role != "transporter":
        return _deny_role()

    try:
        result = logistics_service.claim_job(
            current_app.get_db(),
            order_id=order_id,
            user_id=g.user_id,
        )
    except LogisticsError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return jsonify({"success": True, "data": result}), 201


@logistics_bp.route("/orders/<int:order_id>/pickup", methods=["POST"])
@token_required
def confirm_pickup(order_id: int):
    """Confirm pickup handshake by the assigned transporter."""
    if g.role != "transporter":
        return _deny_role()

    payload = request.get_json(silent=True)
    loaded_quantity_kg = payload.get("loaded_quantity_kg") if isinstance(payload, dict) else None
    loaded_evidence_ref = payload.get("loaded_evidence_ref") if isinstance(payload, dict) else None

    try:
        result = logistics_service.confirm_pickup(
            current_app.get_db(),
            order_id=order_id,
            user_id=g.user_id,
            loaded_quantity_kg=loaded_quantity_kg,
            loaded_evidence_ref=loaded_evidence_ref,
        )
    except LogisticsError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return jsonify({"success": True, "data": result}), 200


@logistics_bp.route("/orders/<int:order_id>/deliver", methods=["POST"])
@token_required
def confirm_delivery(order_id: int):
    """Confirm physical delivery at destination warehouse by assigned transporter."""
    if g.role != "transporter":
        return _deny_role()

    payload = request.get_json(silent=True)
    if payload is not None and not isinstance(payload, dict):
        return (
            jsonify(
                {
                    "success": False,
                    "error": "Delivery note must be 500 characters or fewer.",
                }
            ),
            400,
        )
    delivery_note = payload.get("delivery_note") if isinstance(payload, dict) else None

    try:
        result = logistics_service.confirm_delivery(
            current_app.get_db(),
            order_id=order_id,
            user_id=g.user_id,
            delivery_note=delivery_note,
        )
    except LogisticsError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return jsonify({"success": True, "data": result}), 200


@logistics_bp.route("/orders/<int:order_id>", methods=["GET"])
@token_required
def get_order_delivery_detail(order_id: int):
    """Return delivery manifest and temperature summary for assigned transporter or party."""
    if g.role not in {"transporter", "buyer", "farmer"}:
        return _deny_role()

    try:
        result = logistics_service.get_delivery_detail(
            current_app.get_db(),
            order_id=order_id,
            role=g.role,
            user_id=g.user_id,
            buyer_id=g.buyer_id,
            farmer_id=g.farmer_id,
        )
    except LogisticsError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return jsonify({"success": True, "data": result}), 200


@logistics_bp.route("/orders/<int:order_id>/temperature", methods=["POST"])
@token_required
def log_order_temperature(order_id: int):
    """Append a cold-chain temperature reading for an assigned delivery."""
    if g.role != "transporter":
        return _deny_role()

    payload = request.get_json(silent=True)
    temperature_c = payload.get("temperature_c") if isinstance(payload, dict) else None
    checkpoint = payload.get("checkpoint") if isinstance(payload, dict) else None

    try:
        result = coldchain_service.log_temperature_reading(
            current_app.get_db(),
            order_id=order_id,
            user_id=g.user_id,
            temperature_c=temperature_c,
            checkpoint=checkpoint,
        )
    except ColdChainError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return jsonify({"success": True, "data": result}), 201


@logistics_bp.route("/orders/<int:order_id>/temperature", methods=["GET"])
@token_required
def get_order_temperature(order_id: int):
    """Return cold-chain temperature summary and chronological readings."""
    if g.role not in {"transporter", "buyer", "farmer"}:
        return _deny_role()

    try:
        result = coldchain_service.get_temperature_summary(
            current_app.get_db(),
            order_id=order_id,
            role=g.role,
            user_id=g.user_id,
            buyer_id=g.buyer_id,
            farmer_id=g.farmer_id,
        )
    except ColdChainError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return jsonify({"success": True, "data": result}), 200
