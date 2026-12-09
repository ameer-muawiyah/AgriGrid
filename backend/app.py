"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    app.py
Module:  Flask Application Factory & Authentication Endpoints
Version: 2.0  (Increment 2 - Phase 1: Service Layer & Startup Schema Check)
Author:  Ameer Muawiyah (Core Backend Engineer)
Source:  AG-API-INC1-003 v1.0 Section 3 & 4 | AG-PLAN-INC2-001 §4.1, §4.2

Endpoints (Run 2)
-----------------
  POST /api/auth/register   — Atomic user + farmer-profile creation
  POST /api/auth/login      — Credential verification + JWT issuance
  POST /api/auth/logout     — Session termination acknowledgement
  GET  /api/auth/me         — Protected JWT/RBAC smoke-test route

Blueprints registered (Run 3+)
------------------------------
  crops_bp  — /api/crops  (POST, GET, GET/<id>, PUT/<id>, DELETE/<id>)

Run the server
--------------
  python backend/app.py              (development mode, from project root)
  python app.py                      (from backend/ directory)
"""

import os
import re
import sys
import sqlite3
from pathlib import Path

from flask import Flask, g, jsonify, request
from flask_cors import CORS

from auth import (
    hash_password,
    verify_password,
    validate_password_complexity,
    generate_token,
    token_required,
    role_required,
    VALID_ROLES,
)
import services.buyer_service as buyer_service
import services.verification_service as verification_service
from services.verification_service import (
    VALID_VEHICLE_TYPES,
    TransporterRegistrationError,
)

# ---------------------------------------------------------------------------
# Path resolution — runnable from project root OR backend/ directory
# ---------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH  = os.environ.get(
    "AGRIGRID_DB_PATH",
    os.path.join(BASE_DIR, "database", "agrigrid.db"),
)


# ---------------------------------------------------------------------------
# Startup Schema Verification (Plan v1.1 §4.1)
# ---------------------------------------------------------------------------

def _verify_schema_version(app: Flask) -> None:
    """
    Startup schema integrity check (Plan v1.1 §4.1).
    Ensures the SQLite database is migrated to the latest version required
    by the codebase before registering blueprints or serving requests.
    """
    migrations_dir = os.path.join(BASE_DIR, "database", "migrations")
    expected_version = 0

    if os.path.isdir(migrations_dir):
        for fname in os.listdir(migrations_dir):
            m = re.match(r"^(\d+)_.*\.sql$", fname)
            if m:
                expected_version = max(expected_version, int(m.group(1)))

    if expected_version == 0:
        return

    db_path = app.config.get("DB_PATH", DB_PATH)
    actual_version = 0

    if os.path.isfile(db_path):
        uri = Path(os.path.abspath(db_path)).as_uri() + "?mode=ro"
        try:
            conn = sqlite3.connect(uri, uri=True)
            try:
                tbl = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_versions'"
                ).fetchone()
                if tbl:
                    row = conn.execute("SELECT MAX(version) FROM schema_versions").fetchone()
                    if row and row[0] is not None:
                        actual_version = int(row[0])
            finally:
                conn.close()
        except sqlite3.Error:
            actual_version = 0

    if actual_version < expected_version:
        print(
            f"Database schema is at version {actual_version} but this code requires {expected_version}. "
            f"Run: python backend/database/migrate.py"
        )
        sys.exit(1)


# ---------------------------------------------------------------------------
# Application Factory
# ---------------------------------------------------------------------------

def create_app() -> Flask:
    """
    Create and configure the Flask application instance.
    Using the factory pattern ensures the app is testable and extensible
    for future Blueprints (crops, logistics, etc.).
    """
    app = Flask(__name__)

    # ------------------------------------------------------------------
    # Configuration
    # ------------------------------------------------------------------
    # SECURITY: In production, load JWT_SECRET_KEY from an environment
    # variable or secrets manager — never hard-code in source.
    app.config["JWT_SECRET_KEY"] = os.environ.get(
        "AGRIGRID_JWT_SECRET",
        "agrigrid-dev-secret-CHANGE-IN-PRODUCTION-2026",
    )
    try:
        app.config["JWT_EXPIRY_MINUTES"] = int(os.environ.get("JWT_EXPIRY_MINUTES", 30))
    except (TypeError, ValueError):
        print("[WARN] Invalid JWT_EXPIRY_MINUTES; falling back to 30 minutes.")
        app.config["JWT_EXPIRY_MINUTES"] = 30
    app.config["DB_PATH"] = DB_PATH

    # Startup schema integrity check (Plan v1.1 §4.1)
    _verify_schema_version(app)

    # ------------------------------------------------------------------
    # CORS (NFR-SEC-007)
    # Restricts API access to the local dev frontend origin.
    # The origins list should be tightened to the deployed frontend URL
    # before production release.
    # ------------------------------------------------------------------
    _cors_policy = {
        "origins": [
            "http://localhost:5500",   # VS Code Live Server default
            "http://127.0.0.1:5500",
            "http://localhost:3000",   # Alternative dev server
            "http://127.0.0.1:3000",
        ],
        "supports_credentials": True,
    }
    CORS(app, resources={
        r"/api/*": _cors_policy,
        r"/dashboard/*": _cors_policy,
    })

    # ------------------------------------------------------------------
    # Database connection helpers
    # ------------------------------------------------------------------

    def get_db() -> sqlite3.Connection:
        """
        Return a per-request SQLite connection stored in Flask's g object.

        Critical (pre-run agreement point 1):
          PRAGMA foreign_keys = ON is executed on EVERY new connection.
          SQLite disables FK enforcement by default; omitting this would
          silently allow orphaned listings and broken farmer references.

        Row factory:
          sqlite3.Row enables column access by name (dict-like), producing
          clean dictionary output for JSON serialisation without manual
          column-index mapping.
        """
        if "db" not in g:
            g.db = sqlite3.connect(
                current_app.config["DB_PATH"],
                detect_types=sqlite3.PARSE_DECLTYPES,
            )
            g.db.row_factory = sqlite3.Row
            # ── CRITICAL: enforce referential integrity ──────────────────
            g.db.execute("PRAGMA foreign_keys = ON;")
            # ── WAL mode for better concurrent read performance ──────────
            g.db.execute("PRAGMA journal_mode = WAL;")
        return g.db

    def close_db(exception=None) -> None:
        """Teardown: close DB connection at end of request lifecycle."""
        db = g.pop("db", None)
        if db is not None:
            db.close()

    app.teardown_appcontext(close_db)

    # Make get_db accessible inside route handlers via app context
    app.get_db = get_db  # type: ignore[attr-defined]

    # ------------------------------------------------------------------
    # Register authentication routes
    # ------------------------------------------------------------------
    _register_auth_routes(app, get_db)

    # ------------------------------------------------------------------
    # Register Blueprints (Run 3+)
    # ------------------------------------------------------------------
    import importlib
    from crops import crops_bp          # noqa: E402 (import inside factory)
    from marketplace import marketplace_bp
    from orders import orders_bp
    from telemetry import telemetry_bp
    from wallet import wallet_bp, transporter_wallet_bp
    yield_bp = importlib.import_module("yield").yield_bp
    ai_bp = importlib.import_module("ai").ai_bp
    logistics_bp = importlib.import_module("logistics").logistics_bp
    compliance_bp = importlib.import_module("compliance").compliance_bp
    admin_bp = importlib.import_module("admin").admin_bp

    app.register_blueprint(crops_bp)
    app.register_blueprint(marketplace_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(telemetry_bp)
    app.register_blueprint(yield_bp)
    app.register_blueprint(wallet_bp)
    app.register_blueprint(transporter_wallet_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(logistics_bp)
    app.register_blueprint(compliance_bp)
    app.register_blueprint(admin_bp)

    # ------------------------------------------------------------------
    # Telemetry Cache Startup Purge (PD-9)
    # ------------------------------------------------------------------
    try:
        from services.telemetry_service import purge_expired_cache
        purge_expired_cache()
    except Exception as exc:
        app.logger.warning("Telemetry cache startup purge failed: %s", exc)

    return app


def _validate_transporter_fields(data: dict) -> tuple[dict[str, str] | None, str | None]:
    """
    Validate and normalize Amendment A1 transporter onboarding fields.
    Returns (normalized_dict, None) or (None, error_message).
    """
    def _str_field(key: str) -> str:
        val = data.get(key)
        return val.strip() if isinstance(val, str) else ""

    full_name = _str_field("full_name")
    phone_raw = _str_field("phone")
    cnic_raw = _str_field("cnic")
    vehicle_type = _str_field("vehicle_type")
    plate_raw = _str_field("vehicle_plate")

    if not all((full_name, phone_raw, cnic_raw, vehicle_type, plate_raw)):
        return (
            None,
            "Transporter name, phone, CNIC, vehicle type, and plate number are required.",
        )

    if len(full_name) < 3 or len(full_name) > 100:
        return None, "Invalid transporter details."

    phone_compact = re.sub(r"[\s-]+", "", phone_raw)
    if re.fullmatch(r"03\d{9}", phone_compact):
        norm_phone = phone_compact
    elif re.fullmatch(r"\+923\d{9}", phone_compact):
        norm_phone = "0" + phone_compact[3:]
    else:
        return None, "Invalid transporter details."

    if re.fullmatch(r"\d{13}", cnic_raw):
        norm_cnic = cnic_raw
    elif re.fullmatch(r"\d{5}-\d{7}-\d", cnic_raw):
        norm_cnic = cnic_raw.replace("-", "")
    else:
        return None, "Invalid transporter details."

    if vehicle_type not in VALID_VEHICLE_TYPES:
        return None, "Invalid transporter details."

    if not re.fullmatch(r"[A-Za-z0-9 -]{3,12}", plate_raw):
        return None, "Invalid transporter details."

    return {
        "full_name": full_name,
        "phone": norm_phone,
        "cnic": norm_cnic,
        "vehicle_type": vehicle_type,
        "vehicle_plate": plate_raw.upper(),
    }, None


# ---------------------------------------------------------------------------
# Authentication Route Registration
# ---------------------------------------------------------------------------

def _register_auth_routes(app: Flask, get_db) -> None:
    """Attach all /api/auth/* endpoints to the app instance."""

    # ------------------------------------------------------------------ #
    #  POST /api/auth/register                                            #
    #  AG-API-INC1-003 §3.1                                              #
    # ------------------------------------------------------------------ #
    @app.route("/api/auth/register", methods=["POST"])
    def register():
        """
        Atomic user onboarding.

        Flow (pre-run agreement point 3 — mirrors sequence diagram Flow 1A):
          BEGIN TRANSACTION
            1. Validate payload fields & password complexity.
            2. Check for duplicate username (HTTP 409 if found).
            3. INSERT INTO users (username, password_hash, role, email).
            4. IF role == 'farmer':
                 INSERT INTO farmers (user_id, farm_name).
          COMMIT
          (Any exception triggers ROLLBACK — no orphan records possible)
        """
        db = get_db()

        # -- 1. Parse & validate payload --
        data = request.get_json(silent=True)
        if not data:
            return jsonify({
                "success": False,
                "error": "Invalid request format.",
            }), 400

        username  = (data.get("username") or "").strip()
        password  = data.get("password") or ""
        role      = (data.get("role") or "").strip().lower()
        email     = (data.get("email") or "").strip() or None
        farm_name = (data.get("farm_name") or "").strip() or None

        # Required field presence check
        if not username or not password or not role:
            return jsonify({
                "success": False,
                "error": "All fields are required: username, password, role.",
            }), 400

        # Username length (schema CHECK mirrors this)
        if len(username) < 3 or len(username) > 50:
            return jsonify({
                "success": False,
                "error": "Username must be between 3 and 50 characters.",
            }), 400

        # RBAC role validation
        if role not in VALID_ROLES:
            return jsonify({
                "success": False,
                "error": "Invalid role. Must be one of: farmer, buyer, transporter, agronomist, compliance_officer.",
            }), 400

        if role in ("compliance_officer", "agronomist"):
            return jsonify({
                "success": False,
                "error": "This role is provisioned by the platform operator and cannot be self-registered.",
            }), 400

        # Farmer-specific: farm_name is mandatory
        if role == "farmer" and not farm_name:
            return jsonify({
                "success": False,
                "error": "Farm name is required when registering as a farmer.",
            }), 400

        # Password complexity (NFR-SEC-008)
        is_valid, complexity_error = validate_password_complexity(password)
        if not is_valid:
            return jsonify({"success": False, "error": complexity_error}), 400

        # Buyer-specific validation (Increment 2, Package Part A, FR-BYR-001/002 & D-INC2-11)
        if role == "buyer":
            company_name = (data.get("company_name") or "").strip()
            contact_phone = (data.get("contact_phone") or "").strip()
            warehouse_address = (data.get("warehouse_address") or "").strip()

            n = sum(1 for v in (company_name, contact_phone, warehouse_address) if v != "")

            if n == 0:
                company_name = ""
                contact_phone = ""
                warehouse_address = ""
                gps_lat = None
                gps_lon = None
            elif 1 <= n <= 2:
                return jsonify({
                    "success": False,
                    "error": "Company name, phone, and warehouse address are required.",
                }), 400
            else:  # n == 3
                if (
                    len(company_name) < 2
                    or len(company_name) > 100
                    or len(contact_phone) < 7
                    or len(contact_phone) > 20
                    or len(warehouse_address) < 5
                ):
                    return jsonify({
                        "success": False,
                        "error": "Invalid buyer company details.",
                    }), 400

                gps_lat = data.get("warehouse_gps_latitude")
                gps_lon = data.get("warehouse_gps_longitude")
                if gps_lat is not None:
                    if (
                        isinstance(gps_lat, bool)
                        or not isinstance(gps_lat, (int, float))
                        or gps_lat < -90.0
                        or gps_lat > 90.0
                    ):
                        return jsonify({
                            "success": False,
                            "error": "Invalid buyer company details.",
                        }), 400
                    gps_lat = float(gps_lat)
                if gps_lon is not None:
                    if (
                        isinstance(gps_lon, bool)
                        or not isinstance(gps_lon, (int, float))
                        or gps_lon < -180.0
                        or gps_lon > 180.0
                    ):
                        return jsonify({
                            "success": False,
                            "error": "Invalid buyer company details.",
                        }), 400
                    gps_lon = float(gps_lon)

        # Transporter-specific validation (Amendment A1 / D-INC3-02)
        transporter_fields: dict[str, str] | None = None
        if role == "transporter":
            transporter_fields, tr_err = _validate_transporter_fields(data)
            if tr_err:
                return jsonify({"success": False, "error": tr_err}), 400

        # -- 2. Duplicate username check --
        existing = db.execute(
            "SELECT id FROM users WHERE username = ?", (username,)
        ).fetchone()
        if existing:
            return jsonify({
                "success": False,
                "error": "Username already exists.",
            }), 409

        # -- 3 & 4. Atomic transaction --
        pw_hash   = hash_password(password)

        if role == "buyer":
            try:
                buyer_data = buyer_service.create_buyer(
                    db,
                    username=username,
                    password_hash=pw_hash,
                    email=email,
                    company_name=company_name,
                    contact_phone=contact_phone,
                    warehouse_address=warehouse_address,
                    warehouse_gps_latitude=gps_lat,
                    warehouse_gps_longitude=gps_lon,
                )
                return jsonify({
                    "success": True,
                    "message": "Buyer registration successful. Please log in.",
                    "user": {
                        "user_id":            buyer_data["user_id"],
                        "username":           buyer_data["username"],
                        "role":               "buyer",
                        "farmer_id":          None,
                        "buyer_id":           buyer_data["buyer_id"],
                        "company_name":       buyer_data["company_name"],
                        "wallet_balance_pkr": buyer_data["wallet_balance_pkr"],
                    },
                }), 201
            except sqlite3.IntegrityError as exc:
                if "UNIQUE" in str(exc).upper():
                    return jsonify({"success": False, "error": "Username already exists."}), 409
                return jsonify({"success": False, "error": "Registration failed. Please try again."}), 500
            except Exception:
                return jsonify({"success": False, "error": "Registration failed. Please try again."}), 500

        if role == "transporter":
            assert transporter_fields is not None
            try:
                tr_data = verification_service.create_transporter_account(
                    db,
                    username=username,
                    password_hash=pw_hash,
                    email=email,
                    full_name=transporter_fields["full_name"],
                    phone=transporter_fields["phone"],
                    cnic=transporter_fields["cnic"],
                    vehicle_type=transporter_fields["vehicle_type"],
                    vehicle_plate=transporter_fields["vehicle_plate"],
                )
                return jsonify({
                    "success": True,
                    "message": "Transporter registration successful. Your account is pending verification.",
                    "user": {
                        "user_id": tr_data["user_id"],
                        "username": tr_data["username"],
                        "role": "transporter",
                        "farmer_id": None,
                        "buyer_id": None,
                        "transporter_id": tr_data["transporter_id"],
                        "verification_status": "pending",
                    },
                }), 201
            except TransporterRegistrationError as exc:
                return jsonify({"success": False, "error": exc.message}), exc.status_code
            except sqlite3.IntegrityError as exc:
                err_txt = str(exc).upper()
                if "UNIQUE" in err_txt:
                    if "CNIC" in err_txt:
                        return jsonify({"success": False, "error": "CNIC is already registered."}), 409
                    if "PHONE" in err_txt:
                        return jsonify({"success": False, "error": "Phone number is already registered."}), 409
                    return jsonify({"success": False, "error": "Username already exists."}), 409
                return jsonify({"success": False, "error": "Registration failed. Please try again."}), 500
            except Exception:
                return jsonify({"success": False, "error": "Registration failed. Please try again."}), 500

        # Non-buyer roles (Farmer, etc.)
        farmer_id = None
        try:
            # Explicit transaction — isolation & atomicity guaranteed
            db.execute("BEGIN")

            cursor = db.execute(
                """
                INSERT INTO users (username, password_hash, role, email)
                VALUES (?, ?, ?, ?)
                """,
                (username, pw_hash, role, email),
            )
            user_id = cursor.lastrowid

            if role == "farmer":
                cursor = db.execute(
                    """
                    INSERT INTO farmers (user_id, farm_name)
                    VALUES (?, ?)
                    """,
                    (user_id, farm_name),
                )
                farmer_id = cursor.lastrowid

            db.execute("COMMIT")

        except sqlite3.IntegrityError as exc:
            db.execute("ROLLBACK")
            if "UNIQUE" in str(exc).upper():
                return jsonify({"success": False, "error": "Username already exists."}), 409
            return jsonify({
                "success": False,
                "error": "Registration failed. Please try again.",
            }), 500
        except Exception:
            db.execute("ROLLBACK")
            return jsonify({
                "success": False,
                "error": "Registration failed. Please try again.",
            }), 500

        # -- 5. Success response (AG-API-INC1-003 §3.1 exact structure) --
        return jsonify({
            "success": True,
            "message": "Registration successful. Please log in.",
            "user": {
                "user_id":   user_id,
                "username":  username,
                "role":      role,
                "farmer_id": farmer_id,
            },
        }), 201

    # ------------------------------------------------------------------ #
    #  POST /api/auth/login                                               #
    #  AG-API-INC1-003 §3.2                                              #
    # ------------------------------------------------------------------ #
    @app.route("/api/auth/login", methods=["POST"])
    def login():
        """
        Credential verification + JWT issuance.

        Uses a single LEFT JOIN query (per API contract §3.2) to fetch both
        the user record and the linked farmer_id in one round-trip.
        Returns generic "Invalid credentials." for both bad-username and
        bad-password to prevent username enumeration (FR-LGN-016).
        """
        db = get_db()

        data = request.get_json(silent=True)
        if not data:
            return jsonify({"success": False, "error": "Invalid request format."}), 400

        username = (data.get("username") or "").strip()
        password = data.get("password") or ""

        if not username or not password:
            return jsonify({
                "success": False,
                "error": "Username and password are required.",
            }), 400

        # Single query with LEFT JOINs: covers users, farmers, buyers, and buyer_wallets
        # (AG-API-INC1-003 §3.2 & AG-API-INC2-003 §4.2)
        row = db.execute(
            """
            SELECT  u.id                    AS user_id,
                    u.username,
                    u.password_hash,
                    u.role,
                    u.is_active,
                    f.id                    AS farmer_id,
                    b.id                    AS buyer_id,
                    b.company_name          AS buyer_company_name,
                    bw.balance_pkr          AS buyer_wallet_balance
            FROM    users u
            LEFT JOIN farmers f ON f.user_id = u.id
            LEFT JOIN buyers b ON b.user_id = u.id
            LEFT JOIN buyer_wallets bw ON bw.buyer_id = b.id
            WHERE   u.username = ?
            """,
            (username,),
        ).fetchone()

        # Generic 401 for both "not found" and "wrong password" (anti-enum)
        if row is None:
            return jsonify({"success": False, "error": "Invalid credentials."}), 401

        if not row["is_active"]:
            return jsonify({"success": False, "error": "Invalid credentials."}), 401

        if not verify_password(password, row["password_hash"]):
            return jsonify({"success": False, "error": "Invalid credentials."}), 401

        # Issue JWT with exact claim structure (AG-API-INC2-003 §3)
        token = generate_token(
            user_id=row["user_id"],
            farmer_id=row["farmer_id"],   # None for non-farmer roles
            role=row["role"],
            buyer_id=row["buyer_id"],     # None for non-buyer roles
        )

        if row["role"] == "buyer":
            wallet_bal = (
                float(row["buyer_wallet_balance"])
                if row["buyer_wallet_balance"] is not None
                else 0.0
            )
            return jsonify({
                "success": True,
                "token":   token,
                "role":    "buyer",
                "user": {
                    "user_id":            row["user_id"],
                    "buyer_id":           row["buyer_id"],
                    "username":           row["username"],
                    "role":               row["role"],
                    "company_name":       row["buyer_company_name"] or "",
                    "wallet_balance_pkr": wallet_bal,
                },
            }), 200

        return jsonify({
            "success": True,
            "token":   token,
            "role":    row["role"],
            "user": {
                "user_id":   row["user_id"],
                "farmer_id": row["farmer_id"],
                "username":  row["username"],
                "role":      row["role"],
            },
        }), 200

    # ------------------------------------------------------------------ #
    #  POST /api/auth/logout                                              #
    #  AG-API-INC1-003 §3.3                                              #
    # ------------------------------------------------------------------ #
    @app.route("/api/auth/logout", methods=["POST"])
    @token_required
    def logout():
        """
        Session termination acknowledgement.

        Since JWTs are stateless, true invalidation requires a token
        blocklist (deferred to a future increment when Redis is available).
        The frontend contract is: remove agrigrid_token from sessionStorage
        and redirect to /login (AG-API-INC1-003 §3.3 frontend rule).
        """
        return jsonify({
            "success": True,
            "message": "Logged out successfully.",
        }), 200

    # ------------------------------------------------------------------ #
    #  GET /api/auth/me  (RBAC smoke-test route)                         #
    #  Not in the API contract — internal V&V endpoint for test_auth.py  #
    # ------------------------------------------------------------------ #
    @app.route("/api/auth/me", methods=["GET"])
    @token_required
    def me():
        """
        Returns the authenticated user's identity extracted from the JWT.
        Used by test_auth.py to confirm token validation + g context injection.
        """
        return jsonify({
            "success":   True,
            "user_id":   g.user_id,
            "farmer_id": g.farmer_id,
            "role":      g.role,
        }), 200

    # ------------------------------------------------------------------ #
    #  GET /api/dashboard/<role>  (Placeholder routes — FR-LGN-013)      #
    # ------------------------------------------------------------------ #
    @app.route("/dashboard/farmer", methods=["GET"])
    @token_required
    @role_required("farmer")
    def dashboard_farmer():
        return jsonify({
            "success": True,
            "message": "Farmer Dashboard — functional in Increment 1.",
        }), 200

    @app.route("/dashboard/transporter", methods=["GET"])
    @token_required
    @role_required("transporter")
    def dashboard_transporter():
        from services.logistics_service import get_transporter_dashboard_summary
        summary = get_transporter_dashboard_summary(get_db(), g.user_id)
        return jsonify({
            "success": True,
            "message": "Transporter Console — active in Increment 3.",
            "data": summary,
        }), 200

    @app.route("/dashboard/compliance", methods=["GET"])
    @token_required
    @role_required("compliance_officer")
    def dashboard_compliance():
        summary = verification_service.get_compliance_summary(get_db())
        return jsonify({
            "success": True,
            "message": "Compliance Console — active in Increment 3.",
            "data": summary,
        }), 200

    for _role in ("buyer", "agronomist"):
        # Build placeholder routes for non-farmer dashboards (FR-LGN-013)
        def _make_placeholder(role_name):
            @token_required
            @role_required(role_name if role_name != "compliance" else "compliance_officer")
            def _placeholder():
                return jsonify({
                    "success": True,
                    "message": f"Dashboard under construction — available in a future increment.",
                }), 200
            _placeholder.__name__ = f"dashboard_{role_name}"
            return _placeholder

        app.add_url_rule(
            f"/dashboard/{_role}",
            endpoint=f"dashboard_{_role}",
            view_func=_make_placeholder(_role),
            methods=["GET"],
        )


# ---------------------------------------------------------------------------
# Standard Error Handlers (AG-API-INC1-003 §5)
# ---------------------------------------------------------------------------

def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(404)
    def not_found(_e):
        return jsonify({"success": False, "error": "Endpoint not found."}), 404

    @app.errorhandler(405)
    def method_not_allowed(_e):
        return jsonify({"success": False, "error": "Method not allowed."}), 405

    @app.errorhandler(500)
    def internal_error(_e):
        return jsonify({
            "success": False,
            "error": "An internal error occurred. Please try again later.",
        }), 500


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------

# Import here to keep module-level clean when imported by test_auth.py
from flask import current_app  # noqa: E402

if __name__ == "__main__":
    application = create_app()
    _register_error_handlers(application)
    print("=" * 60)
    print("  Agri-Grid Backend  —  Increment 1  (Run 2)")
    print(f"  DB : {DB_PATH}")
    print("  Endpoints: /api/auth/register | /api/auth/login | /api/auth/logout")
    print("=" * 60)
    # debug=True enables auto-reloader and detailed tracebacks during dev.
    # MUST be False in production.
    application.run(host="127.0.0.1", port=5000, debug=True)
