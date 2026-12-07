"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    admin.py
Module:  Platform Admin Blueprint (/api/admin/*)
Version: 1.0  (Increment 5 — Part A)
Source:  AG-PLAN-INC5-001 v1.0 APPROVED (§4)
         Documentation/Increment_5_API_Contracts_Delta.md (§3.1–§3.7)

Purpose
-------
Thin HTTP controller for Platform Admin operations, restricted exclusively to
authenticated compliance_officer accounts. All persistence and business rules
live in backend/services/admin_service.py.
"""

from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from auth import token_required
import services.admin_service as admin_service
from services.admin_service import AdminError, ERR_INVALID_FILTERS, ERR_INVALID_REQUEST_FORMAT

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


# ---------------------------------------------------------------------------
# Request Helpers
# ---------------------------------------------------------------------------
def _deny_role():
    """Return pinned 403 Access denied envelope for non-officer roles."""
    return jsonify({"success": False, "error": "Access denied."}), 403


def _reject_unknown_params(allowed: set[str]):
    """Return 400 Invalid filter parameters if request.args has unknown keys."""
    if not set(request.args.keys()).issubset(allowed):
        return jsonify({"success": False, "error": ERR_INVALID_FILTERS}), 400
    return None


# ---------------------------------------------------------------------------
# Disputes & Adjudication Routes (Contracts §3.1, §3.2)
# ---------------------------------------------------------------------------
@admin_bp.route("/disputes", methods=["GET"])
@token_required
def list_disputes():
    """List all Disputed orders, optionally narrowed by ?order_id=."""
    if g.role != "compliance_officer":
        return _deny_role()

    bad = _reject_unknown_params({"order_id"})
    if bad is not None:
        return bad

    raw_order_id = request.args.get("order_id")
    order_id: int | None = None
    if raw_order_id is not None and raw_order_id.strip() != "":
        try:
            order_id = int(raw_order_id)
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": ERR_INVALID_FILTERS}), 400
        if order_id <= 0:
            return jsonify({"success": False, "error": ERR_INVALID_FILTERS}), 400

    items = admin_service.list_disputes(current_app.get_db(), order_id=order_id)
    return jsonify({"success": True, "data": items}), 200


@admin_bp.route("/disputes/<int:order_id>/adjudicate", methods=["POST"])
@token_required
def adjudicate_dispute(order_id: int):
    """Adjudicate a Disputed order with outcome ('release' or 'refund') and reason."""
    if g.role != "compliance_officer":
        return _deny_role()

    payload = request.get_json(silent=True)
    outcome = payload.get("outcome") if isinstance(payload, dict) else None
    reason = payload.get("reason") if isinstance(payload, dict) else None
    settled_quantity_kg = payload.get("settled_quantity_kg") if isinstance(payload, dict) else None

    try:
        result = admin_service.adjudicate_dispute(
            current_app.get_db(),
            order_id=order_id,
            outcome=outcome,
            reason=reason,
            officer_user_id=g.user_id,
            settled_quantity_kg=settled_quantity_kg,
        )
    except AdminError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return jsonify({"success": True, "data": result}), 200


# ---------------------------------------------------------------------------
# User Account Governance Routes (Contracts §3.3–§3.6)
# ---------------------------------------------------------------------------
@admin_bp.route("/users", methods=["GET"])
@token_required
def list_users():
    """List user accounts, optionally filtered by ?role= and ?is_active=."""
    if g.role != "compliance_officer":
        return _deny_role()

    bad = _reject_unknown_params({"role", "is_active"})
    if bad is not None:
        return bad

    try:
        items = admin_service.list_users(
            current_app.get_db(),
            role=request.args.get("role"),
            is_active=request.args.get("is_active"),
        )
    except AdminError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return jsonify({"success": True, "data": items}), 200


@admin_bp.route("/users", methods=["POST"])
@token_required
def provision_officer():
    """Provision a named compliance_officer account."""
    if g.role != "compliance_officer":
        return _deny_role()

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not payload:
        return jsonify({"success": False, "error": ERR_INVALID_REQUEST_FORMAT}), 400

    role = payload.get("role") if "role" in payload else "compliance_officer"
    try:
        created = admin_service.provision_officer(
            current_app.get_db(),
            username=payload.get("username"),
            password=payload.get("password"),
            email=payload.get("email"),
            officer_user_id=g.user_id,
            role=role,
            reason=payload.get("reason"),
        )
    except AdminError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return jsonify({"success": True, "data": created}), 201


@admin_bp.route("/users/<int:user_id>/suspend", methods=["POST"])
@token_required
def suspend_user(user_id: int):
    """Suspend a non-officer user account for a recorded cause."""
    if g.role != "compliance_officer":
        return _deny_role()

    payload = request.get_json(silent=True)
    reason = payload.get("reason") if isinstance(payload, dict) else None

    try:
        result = admin_service.suspend_user(
            current_app.get_db(),
            user_id=user_id,
            reason=reason,
            officer_user_id=g.user_id,
        )
    except AdminError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return jsonify({"success": True, "data": result}), 200


@admin_bp.route("/users/<int:user_id>/reinstate", methods=["POST"])
@token_required
def reinstate_user(user_id: int):
    """Reinstate a suspended user account and clear active suspension metadata."""
    if g.role != "compliance_officer":
        return _deny_role()

    payload = request.get_json(silent=True)
    reason = payload.get("reason") if isinstance(payload, dict) else None

    try:
        result = admin_service.reinstate_user(
            current_app.get_db(),
            user_id=user_id,
            officer_user_id=g.user_id,
            reason=reason,
        )
    except AdminError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return jsonify({"success": True, "data": result}), 200


# ---------------------------------------------------------------------------
# Read-Only Master Audit Routes (Contracts §3.7)
# ---------------------------------------------------------------------------
@admin_bp.route("/audit/orders", methods=["GET"])
@token_required
def audit_orders():
    """Read-only master view of orders."""
    if g.role != "compliance_officer":
        return _deny_role()

    bad = _reject_unknown_params({"status"})
    if bad is not None:
        return bad

    try:
        items = admin_service.audit_orders(
            current_app.get_db(),
            status=request.args.get("status"),
        )
    except AdminError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return jsonify({"success": True, "data": items}), 200


@admin_bp.route("/audit/holdings", methods=["GET"])
@token_required
def audit_holdings():
    """Read-only master view of escrow and fee holdings."""
    if g.role != "compliance_officer":
        return _deny_role()

    bad = _reject_unknown_params({"status"})
    if bad is not None:
        return bad

    try:
        items = admin_service.audit_holdings(
            current_app.get_db(),
            status=request.args.get("status"),
        )
    except AdminError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return jsonify({"success": True, "data": items}), 200


@admin_bp.route("/audit/decisions", methods=["GET"])
@token_required
def audit_decisions():
    """Read-only append-only ledger of officer decisions."""
    if g.role != "compliance_officer":
        return _deny_role()

    bad = _reject_unknown_params({"decision_type"})
    if bad is not None:
        return bad

    try:
        items = admin_service.audit_decisions(
            current_app.get_db(),
            decision_type=request.args.get("decision_type"),
        )
    except AdminError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return jsonify({"success": True, "data": items}), 200
