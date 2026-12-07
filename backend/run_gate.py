"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    run_gate.py
Module:  Isolated Full Regression Gate Runner
Version: 1.0

Purpose
-------
Runs all 7 verification suites sequentially against a temporary SQLite backup
copy of backend/database/agrigrid.db stored in the system temp directory, so
destructive test cleanups (_teardown_baseline) never touch the live database.

Usage
-----
  python backend/run_gate.py
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
LIVE_DB_PATH = SCRIPT_DIR / "database" / "agrigrid.db"

LIVE_SERVER_PORT = 5000
TEST_PORTS = (5001, 5002, 5003, 5004, 5005, 5006)
MONITORED_TABLES = ("users", "listings", "orders")

SUITES: list[tuple[str, int]] = [
    ("test_auth.py", 17),
    ("test_crops_api.py", 23),
    ("test_frontend_contract.py", 5),
    ("test_marketplace_api.py", 20),
    ("test_escrow_orders.py", 18),
    ("test_yield_telemetry.py", 12),
    ("test_farmer_wallet.py", 4),
    ("test_ai_explainer.py", 14),
    ("test_launcher_ai.py", 8),
    ("test_logistics.py", 11),
    ("test_coldchain.py", 7),
    ("test_transporter_verification.py", 9),
    ("test_transporter_payments.py", 10),
    ("test_admin_portal.py", 12),
    ("test_delivered_quantity.py", 10),
]

RESULTS_PATTERN = re.compile(
    r"RESULTS:\s*(\d+)\s*/\s*(\d+)\s+passed\s*\|\s*(\d+)\s+failed"
)


def _configure_utf8_output() -> None:
    """Ensure stdout/stderr handle UTF-8 test output cleanly on Windows."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def _is_port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.5) -> bool:
    """Return True if a TCP listener is accepting connections on host:port."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _preflight_ports() -> bool:
    """Refuse to run if port 5000 (live server) or any suite test port is occupied."""
    if _is_port_open(LIVE_SERVER_PORT):
        print(
            f"[ABORT] Port {LIVE_SERVER_PORT} is already in use (live dev server detected).\n"
            f"        Suites such as test_marketplace_api.py and test_escrow_orders.py probe "
            f"port {LIVE_SERVER_PORT}\n"
            "        and would mutate the live database if allowed to continue.\n"
            f"        Please stop the dev server on port {LIVE_SERVER_PORT} and re-run:\n"
            "          python backend/run_gate.py",
            file=sys.stderr,
        )
        return False

    occupied = [p for p in TEST_PORTS if _is_port_open(p)]
    if occupied:
        ports_str = ", ".join(str(p) for p in occupied)
        print(
            f"[ABORT] Test port(s) already occupied: {ports_str}.\n"
            "        A stale test server or another process is listening on a suite port.\n"
            "        Please stop the process(es) occupying those port(s) and re-run.",
            file=sys.stderr,
        )
        return False

    return True


def _live_readonly_uri(db_path: Path) -> str:
    """Build a read-only SQLite URI that avoids creating orphan WAL/SHM files."""
    wal_path = Path(f"{db_path}-wal")
    has_active_wal = wal_path.exists() and wal_path.stat().st_size > 0
    base_uri = db_path.resolve().as_uri()
    if has_active_wal:
        return f"{base_uri}?mode=ro"
    return f"{base_uri}?mode=ro&immutable=1"


def _compute_file_metrics(db_path: Path) -> dict[str, object]:
    """Read raw file SHA-256, byte size, and mtime without opening SQLite."""
    digest = hashlib.sha256()
    with db_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    stat = db_path.stat()
    mtime_iso = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%S.%fZ"
    )
    return {
        "sha256": digest.hexdigest(),
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "mtime_iso": mtime_iso,
    }


def _read_table_counts(conn: sqlite3.Connection) -> dict[str, int]:
    """Return exact row counts for monitored tables."""
    counts: dict[str, int] = {}
    for table in MONITORED_TABLES:
        row = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
        counts[table] = int(row[0]) if row else 0
    return counts


def _snapshot_and_backup(live_db: Path, temp_db: Path) -> dict[str, object]:
    """Record live DB checksum/counts and create an isolated SQLite backup copy."""
    metrics = _compute_file_metrics(live_db)
    uri = _live_readonly_uri(live_db)
    src_conn = sqlite3.connect(uri, uri=True)
    try:
        counts = _read_table_counts(src_conn)
        dst_conn = sqlite3.connect(str(temp_db))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
    finally:
        src_conn.close()

    metrics["counts"] = counts
    return metrics


def _inspect_live_after(live_db: Path) -> dict[str, object]:
    """Verify live DB metrics and row counts after the gate run without writing."""
    metrics = _compute_file_metrics(live_db)
    uri = _live_readonly_uri(live_db)
    conn = sqlite3.connect(uri, uri=True)
    try:
        metrics["counts"] = _read_table_counts(conn)
    finally:
        conn.close()
    return metrics


def _format_counts(counts: dict[str, int]) -> str:
    """Format row counts cleanly for console display."""
    return ", ".join(f"{tbl}={counts[tbl]}" for tbl in MONITORED_TABLES)


def _run_single_suite(
    suite_name: str, expected_total: int, env: dict[str, str]
) -> dict[str, object]:
    """Execute one suite subprocess and return parsed pass/fail telemetry."""
    suite_path = SCRIPT_DIR / suite_name
    print("=" * 72)
    print(f"  RUNNING: {suite_name} (expected {expected_total})")
    print("=" * 72)
    sys.stdout.flush()

    start = time.monotonic()
    proc = subprocess.run(
        [sys.executable, str(suite_path)],
        cwd=str(PROJECT_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    elapsed = time.monotonic() - start

    if proc.stdout:
        print(proc.stdout, end="" if proc.stdout.endswith("\n") else "\n")
    if proc.stderr:
        print("--- STDERR ---", file=sys.stderr)
        print(proc.stderr, end="" if proc.stderr.endswith("\n") else "\n", file=sys.stderr)

    matches = RESULTS_PATTERN.findall(proc.stdout or "")
    if matches:
        passed_str, total_str, failed_str = matches[-1]
        passed = int(passed_str)
        total = int(total_str)
        failed = int(failed_str)
    else:
        passed, total, failed = 0, expected_total, expected_total

    suite_ok = (
        proc.returncode == 0
        and failed == 0
        and total == expected_total
        and passed == expected_total
    )
    return {
        "name": suite_name,
        "expected": expected_total,
        "passed": passed,
        "total": total,
        "failed": failed,
        "returncode": proc.returncode,
        "elapsed": elapsed,
        "ok": suite_ok,
    }


def _cleanup_temp_dir(temp_dir: Path) -> None:
    """Delete the temporary backup directory cleanly, tolerating brief Windows handle release."""
    for _ in range(5):
        if not temp_dir.exists():
            return
        shutil.rmtree(temp_dir, ignore_errors=True)
        if not temp_dir.exists():
            return
        time.sleep(0.2)
    shutil.rmtree(temp_dir, ignore_errors=True)


def main() -> int:
    """Run all AgriGrid verification suites in isolation against a temp SQLite backup."""
    _configure_utf8_output()

    print("=" * 72)
    print("  AGRI-GRID  Isolated Full Regression Gate Runner")
    print("=" * 72)

    if not LIVE_DB_PATH.is_file():
        print(f"[ABORT] Live database not found: {LIVE_DB_PATH}", file=sys.stderr)
        return 1

    if not _preflight_ports():
        return 1

    temp_dir = Path(tempfile.mkdtemp(prefix="agrigrid_gate_"))
    temp_db_path = temp_dir / "agrigrid_gate.db"

    before_metrics: dict[str, object] | None = None
    suite_reports: list[dict[str, object]] = []

    try:
        before_metrics = _snapshot_and_backup(LIVE_DB_PATH, temp_db_path)
        print(f"[DB] Live database (read-only): {LIVE_DB_PATH}")
        print(f"[DB] Before SHA-256 : {before_metrics['sha256']}")
        print(
            f"[DB] Before Meta    : size={before_metrics['size']} bytes | "
            f"mtime={before_metrics['mtime_iso']} | "
            f"{_format_counts(before_metrics['counts'])}"
        )
        print(f"[DB] Temp backup    : {temp_db_path}")
        print()

        child_env = os.environ.copy()
        child_env["AGRIGRID_DB_PATH"] = str(temp_db_path)
        child_env["PYTHONIOENCODING"] = "utf-8"
        child_env["PYTHONUNBUFFERED"] = "1"

        for suite_name, expected in SUITES:
            report = _run_single_suite(suite_name, expected, child_env)
            suite_reports.append(report)
            print()

    finally:
        _cleanup_temp_dir(temp_dir)
        temp_removed = not temp_dir.exists()

    after_metrics = _inspect_live_after(LIVE_DB_PATH)
    assert before_metrics is not None

    sha_match = before_metrics["sha256"] == after_metrics["sha256"]
    size_match = before_metrics["size"] == after_metrics["size"]
    mtime_match = before_metrics["mtime_ns"] == after_metrics["mtime_ns"]
    counts_match = before_metrics["counts"] == after_metrics["counts"]
    live_intact = sha_match and size_match and mtime_match and counts_match

    print("=" * 72)
    print("  GATE SUMMARY")
    print("=" * 72)
    print(f"  {'Suite':<28} {'Pass/Total':>12} {'Expected':>10} {'Time':>8} {'Status':>8}")
    print("  " + "-" * 68)

    total_passed = 0
    total_expected = sum(exp for _, exp in SUITES)
    all_suites_ok = len(suite_reports) == len(SUITES)

    for rep in suite_reports:
        status_label = "PASS" if rep["ok"] else "FAIL"
        all_suites_ok = all_suites_ok and bool(rep["ok"])
        total_passed += int(rep["passed"])
        ratio_str = f"{rep['passed']}/{rep['total']}"
        print(
            f"  {rep['name']:<28} {ratio_str:>12} {rep['expected']:>10} "
            f"{rep['elapsed']:>7.2f}s {status_label:>8}"
        )

    print("  " + "-" * 68)
    print(f"  TOTAL: {total_passed}/{total_expected} passed")
    print()
    print(f"  Temp cleanup      : {'DELETED' if temp_removed else 'REMAINS (' + str(temp_dir) + ')'}")
    print(f"  Live SHA-256 pre  : {before_metrics['sha256']}")
    print(f"  Live SHA-256 post : {after_metrics['sha256']}")
    print(
        f"  Live Post Meta    : size={after_metrics['size']} bytes | "
        f"mtime={after_metrics['mtime_iso']} | "
        f"{_format_counts(after_metrics['counts'])}"
    )

    if live_intact:
        print("  Live DB Integrity : UNCHANGED (SHA-256, size, mtime, and row counts identical)")
    else:
        print(
            "\n[WARNING] LIVE DATABASE CHANGED DURING GATE RUN!\n"
            f"          sha_match={sha_match} size_match={size_match} "
            f"mtime_match={mtime_match} counts_match={counts_match}",
            file=sys.stderr,
        )

    print("=" * 72)

    if all_suites_ok and live_intact and total_passed == total_expected:
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
