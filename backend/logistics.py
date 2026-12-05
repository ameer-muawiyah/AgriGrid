"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    logistics.py
Module:  Logistics Dispatch & Cold-Chain Blueprint (Phase 1 Shell)
Version: 1.0  (Increment 3 — Phase 1)
Source:  AG-PLAN-INC3-001 v1.0 APPROVED (§6, §9 Task 1.3)
         Increment 3 API Contracts Delta (§2.5, §3–§4)

Purpose
-------
Registers all /api/logistics/* routes with @token_required and role guards.
In Phase 1, GET /api/logistics/jobs returns the paginated open-jobs envelope;
state-changing and detail endpoints (claim/pickup/deliver/temperature) remain
unwired shells pending Phase 2/3 controller wiring.
"""

from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from auth import token_required
import services.logistics_service as logistics_service
from services.logistics_service import InvalidFilterParametersError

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
    """Phase 1 shell for transporter assigned deliveries list."""
    if g.role != "transporter":
        return _deny_role()

    try:
        page, limit = _parse_pagination()
    except InvalidFilterParametersError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return (
        jsonify(
            {
                "success": True,
                "data": [],
                "page": page,
                "limit": limit,
                "total": 0,
            }
        ),
        200,
    )


@logistics_bp.route("/orders/<int:order_id>/claim", methods=["POST"])
@token_required
def claim_delivery_job(order_id: int):
    """Phase 1 auth/role guard shell (wiring deferred to Phase 2)."""
    if g.role != "transporter":
        return _deny_role()
    return jsonify({"success": False, "error": "Order not found."}), 404


@logistics_bp.route("/orders/<int:order_id>/pickup", methods=["POST"])
@token_required
def confirm_pickup(order_id: int):
    """Phase 1 auth/role guard shell (wiring deferred to Phase 2)."""
    if g.role != "transporter":
        return _deny_role()
    return jsonify({"success": False, "error": "Order not found."}), 404


@logistics_bp.route("/orders/<int:order_id>/deliver", methods=["POST"])
@token_required
def confirm_delivery(order_id: int):
    """Phase 1 auth/role guard shell (wiring deferred to Phase 2)."""
    if g.role != "transporter":
        return _deny_role()
    return jsonify({"success": False, "error": "Order not found."}), 404


@logistics_bp.route("/orders/<int:order_id>", methods=["GET"])
@token_required
def get_order_delivery_detail(order_id: int):
    """Phase 1 auth/role guard shell (wiring deferred to Phase 2)."""
    if g.role not in {"transporter", "buyer", "farmer"}:
        return _deny_role()
    return jsonify({"success": False, "error": "Order not found."}), 404


@logistics_bp.route("/orders/<int:order_id>/temperature", methods=["POST"])
@token_required
def log_order_temperature(order_id: int):
    """Phase 1 auth/role guard shell (wiring deferred to Phase 3)."""
    if g.role != "transporter":
        return _deny_role()
    return jsonify({"success": False, "error": "Order not found."}), 404


@logistics_bp.route("/orders/<int:order_id>/temperature", methods=["GET"])
@token_required
def get_order_temperature(order_id: int):
    """Phase 1 auth/role guard shell (wiring deferred to Phase 3)."""
    if g.role not in {"transporter", "buyer", "farmer"}:
        return _deny_role()
    return jsonify({"success": False, "error": "Order not found."}), 404
