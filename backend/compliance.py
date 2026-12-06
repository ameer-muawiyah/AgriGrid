"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    compliance.py
Module:  Compliance Officer Transporter Verification Blueprint
Version: 1.0  (Increment 3 — Amendment A1 / Phase 5)
Source:  AG-PLAN-INC3-001 Amendment A1 (§6) / Decision D-INC3-02

Purpose
-------
HTTP controller for /api/compliance/* verification endpoints.
Restricted exclusively to authenticated compliance_officer accounts.
"""

from __future__ import annotations

from flask import Blueprint, current_app, g, jsonify, request

from auth import token_required
import services.verification_service as verification_service
from services.verification_service import VerificationError

compliance_bp = Blueprint("compliance", __name__, url_prefix="/api/compliance")


# ---------------------------------------------------------------------------
# Request Helpers
# ---------------------------------------------------------------------------
def _deny_role():
    """Return pinned 403 Access denied envelope for non-officer roles."""
    return jsonify({"success": False, "error": "Access denied."}), 403


# ---------------------------------------------------------------------------
# Compliance Verification Routes
# ---------------------------------------------------------------------------
@compliance_bp.route("/verifications", methods=["GET"])
@token_required
def list_transporter_verifications():
    """List transporter verification profiles, optionally filtered by status."""
    if g.role != "compliance_officer":
        return _deny_role()

    if not set(request.args.keys()).issubset({"status"}):
        return jsonify({"success": False, "error": "Invalid filter parameters."}), 400

    status_filter = request.args.get("status")
    if status_filter is not None and status_filter == "":
        status_filter = None

    try:
        items = verification_service.list_verifications(
            current_app.get_db(),
            status=status_filter,
        )
    except VerificationError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return jsonify({"success": True, "data": items}), 200


@compliance_bp.route("/verifications/<int:transporter_id>/approve", methods=["POST"])
@token_required
def approve_transporter_verification(transporter_id: int):
    """Approve a pending transporter verification profile."""
    if g.role != "compliance_officer":
        return _deny_role()

    try:
        profile = verification_service.approve_transporter(
            current_app.get_db(),
            transporter_id=transporter_id,
            officer_user_id=g.user_id,
        )
    except VerificationError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return jsonify({"success": True, "data": profile}), 200


@compliance_bp.route("/verifications/<int:transporter_id>/reject", methods=["POST"])
@token_required
def reject_transporter_verification(transporter_id: int):
    """Reject a pending transporter verification profile with a mandatory reason."""
    if g.role != "compliance_officer":
        return _deny_role()

    payload = request.get_json(silent=True)
    reason = payload.get("reason") if isinstance(payload, dict) else None

    try:
        profile = verification_service.reject_transporter(
            current_app.get_db(),
            transporter_id=transporter_id,
            officer_user_id=g.user_id,
            reason=reason,
        )
    except VerificationError as exc:
        return jsonify({"success": False, "error": exc.message}), exc.status_code

    return jsonify({"success": True, "data": profile}), 200
