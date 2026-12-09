"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    wallet.py
Module:  Farmer Wallet Controller
Version: 2.0  (Increment 2 — Settlement & Ledgers)
Author:  Ameer Muawiyah (Core Backend Engineer)
Date:    2026-11-16
Source:  AG-PLAN-INC2-001, agrigrid-farmer-wallet-patch-package.md (PD-W1)

Purpose
-------
REST API controller for farmer wallet operations.
Surfaces the farmer's current wallet balance (read-only).
"""

from flask import Blueprint, current_app, g, jsonify
from auth import token_required
from services.escrow_service import get_farmer_wallet_balance
from services.payments_service import (
    get_or_create_transporter_id,
    get_transporter_wallet_balance,
)

wallet_bp = Blueprint("wallet", __name__, url_prefix="/api/farmer")


@wallet_bp.route("/wallet", methods=["GET"])
@token_required
def get_farmer_wallet():
    """
    Retrieve current wallet balance for the authenticated farmer.
    Role: farmer only.

    Responses:
      401 — no or invalid token (decorator handles this)
      403 — authenticated but role != farmer
      200 — {"success": true, "data": {"balance_pkr": <float>}}
    """
    if g.role != "farmer":
        return jsonify({"success": False, "error": "Access denied."}), 403

    balance = get_farmer_wallet_balance(g.farmer_id)
    return jsonify({
        "success": True,
        "data": {
            "balance_pkr": float(balance)
        }
    }), 200


transporter_wallet_bp = Blueprint("transporter_wallet", __name__, url_prefix="/api/transporter")


@transporter_wallet_bp.route("/wallet", methods=["GET"])
@token_required
def get_transporter_wallet():
    """
    Retrieve current wallet balance for the authenticated transporter.
    Role: transporter only.

    Responses:
      401 — no or invalid token (decorator handles this)
      403 — authenticated but role != transporter
      200 — {"success": true, "data": {"balance_pkr": <float>}}
    """
    if g.role != "transporter":
        return jsonify({"success": False, "error": "Access denied."}), 403

    db = current_app.get_db()
    transporter_id = get_or_create_transporter_id(db, g.user_id)
    balance = get_transporter_wallet_balance(db, transporter_id)
    if db.in_transaction:
        db.commit()
    return jsonify({
        "success": True,
        "data": {
            "balance_pkr": float(balance)
        }
    }), 200
