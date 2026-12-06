#!/usr/bin/env python3
"""
Agri-Grid — One-Click Launcher
==============================
Starts the Flask backend API (port 5000) and the static frontend server
(port 5500), waits until both respond, then opens the app in the default
browser. No commands to remember.

Usage:
    Windows : double-click  start-agri-grid.bat   (or: python launch_agrigrid.py)
    macOS   : ./start-agri-grid.sh  (rename to .command for double-click)
    Linux   : ./start-agri-grid.sh  (or: python3 launch_agrigrid.py)

Press Ctrl+C in this window (or just close it) to stop both servers.
Standard library only — no new dependencies.
"""

import os
import sys
import time
import json
import shutil
import signal
import socket
import subprocess
import threading
import urllib.error
import urllib.request
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
BACKEND_PORT = 5000
FRONTEND_PORT = 5500
APP_URL = f"http://127.0.0.1:{FRONTEND_PORT}/"
LOG_DIR = os.path.join(ROOT, "logs")

DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL = "qwen3:4b-instruct-2507-q4_K_M"
OLLAMA_TAG_TIMEOUT_S = 2.0
OLLAMA_START_POLL_TIMEOUT_S = 15.0
OLLAMA_START_POLL_INTERVAL_S = 1.0
_TRUE_VALUES = {"1", "true", "yes", "on"}


def pick_python():
    """Prefer the project virtualenv when present, else the current interpreter."""
    candidates = [
        os.path.join(ROOT, "venv", "Scripts", "python.exe"),  # Windows venv
        os.path.join(ROOT, "venv", "bin", "python"),           # macOS/Linux venv
        sys.executable,
    ]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    return sys.executable


def port_is_open(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def wait_for_port(port, timeout=25):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if port_is_open(port):
            return True
        time.sleep(0.4)
    return False


def ensure_dependencies(py):
    """Install backend requirements on first run if Flask (etc.) is missing."""
    probe = subprocess.run(
        [py, "-c", "import flask, flask_cors, bcrypt, jwt, requests"],
        capture_output=True,
    )
    if probe.returncode != 0:
        print(">> First run: installing backend dependencies (one-time)...")
        subprocess.run(
            [py, "-m", "pip", "install", "-r",
             os.path.join(ROOT, "backend", "requirements.txt")],
            check=True,
        )
        print(">> Dependencies installed.")


def ensure_database(py, db_path=None):
    """Initialise + seed agrigrid.db (idempotent — safe on every start)."""
    init_script = os.path.join(ROOT, "backend", "database", "init_db.py")
    cmd = [py, init_script] if db_path is None else [py, init_script, db_path]
    print(">> Ensuring database is initialised and seeded...")
    try:
        subprocess.run(cmd, check=True, cwd=ROOT)
    except (subprocess.CalledProcessError, Exception):
        print(">> Database initialization failed — backend not started.")
        sys.exit(1)


def ensure_migrated(py):
    """Run migrate.py to apply any pending database migrations before startup."""
    migrate_script = os.path.join(ROOT, "backend", "database", "migrate.py")
    try:
        subprocess.run([py, migrate_script], check=True, cwd=ROOT)
    except (subprocess.CalledProcessError, Exception):
        print(">> Migration failed — backend not started.")
        sys.exit(1)


def resolve_ollama_config(env=None):
    """Resolve Ollama base URL and model tag identically to backend/services/ai_service.py."""
    source = os.environ if env is None else env
    raw_url = (source.get("OLLAMA_BASE_URL") or DEFAULT_OLLAMA_BASE_URL).strip().rstrip("/")
    base_url = raw_url or DEFAULT_OLLAMA_BASE_URL
    model_tag = (source.get("OLLAMA_MODEL") or DEFAULT_OLLAMA_MODEL).strip() or DEFAULT_OLLAMA_MODEL
    return base_url, model_tag


def probe_ollama_models(base_url, timeout=OLLAMA_TAG_TIMEOUT_S):
    """Query Ollama /api/tags and return model tag names, or None if unreachable/invalid."""
    url = f"{base_url.rstrip('/')}/api/tags"
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if getattr(resp, "status", 200) != 200:
                return None
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, TimeoutError, ValueError):
        return None

    models = []
    for item in payload.get("models") or []:
        if not isinstance(item, dict):
            continue
        name = item.get("name") or item.get("model")
        if isinstance(name, str) and name.strip():
            models.append(name.strip())
    return models


def start_ollama_serve(log_file, env=None):
    """Best-effort detached launch of `ollama serve`. Returns Popen handle or None."""
    ollama_bin = shutil.which("ollama")
    if not ollama_bin:
        return None

    kwargs = {
        "cwd": ROOT,
        "env": os.environ.copy() if env is None else env,
        "stdout": log_file,
        "stderr": subprocess.STDOUT,
    }
    if os.name == "nt":
        kwargs["creationflags"] = (
            subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        )
    else:
        kwargs["start_new_session"] = True

    try:
        return subprocess.Popen([ollama_bin, "serve"], **kwargs)
    except OSError:
        return None


def prepare_ai_environment(env=None, log_dir=LOG_DIR):
    """
    Configure AI_ENABLED in `env` prior to backend startup.
    Returns (self_started_ollama_proc, ollama_log_file) for shutdown cleanup.
    """
    target_env = os.environ if env is None else env

    # 1. Explicit env wins: skip auto-detection when AI_ENABLED is pre-set.
    explicit = target_env.get("AI_ENABLED")
    if explicit is not None and explicit.strip() != "":
        is_on = explicit.strip().lower() in _TRUE_VALUES
        if is_on:
            print(f">> AI explanations: ON (explicit AI_ENABLED={explicit.strip()})")
        else:
            print(
                f">> AI explanations: OFF (explicit AI_ENABLED={explicit.strip()} "
                "— standard summaries will be shown)"
            )
        return None, None

    base_url, model_tag = resolve_ollama_config(target_env)

    # 2. Auto-detect already-running Ollama instance (2s timeout).
    models = probe_ollama_models(base_url, timeout=OLLAMA_TAG_TIMEOUT_S)
    if models is not None:
        if model_tag in models:
            target_env["AI_ENABLED"] = "1"
            print(f">> AI explanations: ON (Ollama detected, model {model_tag})")
        else:
            target_env["AI_ENABLED"] = "0"
            print(
                f">> AI explanations: OFF (model {model_tag} not found in running Ollama "
                "— standard summaries will be shown)"
            )
        return None, None

    # 3. Best-effort auto-start `ollama serve` and poll /api/tags up to 15s.
    os.makedirs(log_dir, exist_ok=True)
    ollama_log = open(os.path.join(log_dir, "ollama.log"), "w", encoding="utf-8", errors="replace")
    ollama_proc = start_ollama_serve(ollama_log, env=target_env)
    if ollama_proc is None:
        ollama_log.close()
        target_env["AI_ENABLED"] = "0"
        print(">> AI explanations: OFF (Ollama not found or failed to start — standard summaries will be shown)")
        return None, None

    deadline = time.monotonic() + OLLAMA_START_POLL_TIMEOUT_S
    detected_models = None
    while time.monotonic() < deadline:
        if ollama_proc.poll() is not None:
            break
        detected_models = probe_ollama_models(base_url, timeout=OLLAMA_TAG_TIMEOUT_S)
        if detected_models is not None:
            break
        remaining = deadline - time.monotonic()
        if remaining > 0:
            time.sleep(min(OLLAMA_START_POLL_INTERVAL_S, remaining))

    if detected_models is not None and model_tag in detected_models:
        target_env["AI_ENABLED"] = "1"
        print(f">> AI explanations: ON (Ollama started, model {model_tag})")
        return ollama_proc, ollama_log

    if detected_models is not None:
        target_env["AI_ENABLED"] = "0"
        print(
            f">> AI explanations: OFF (Ollama started, model {model_tag} not found "
            "— standard summaries will be shown)"
        )
        return ollama_proc, ollama_log

    target_env["AI_ENABLED"] = "0"
    print(">> AI explanations: OFF (Ollama did not become ready in time — standard summaries will be shown)")
    return ollama_proc, ollama_log


def stop_launcher_ollama(ollama_proc, ollama_log):
    """Stop ONLY an Ollama process started by this launcher, then close its log."""
    if ollama_proc is not None:
        try:
            if ollama_proc.poll() is None:
                ollama_proc.terminate()
                try:
                    ollama_proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    ollama_proc.kill()
        except OSError:
            pass
    if ollama_log is not None:
        try:
            ollama_log.close()
        except OSError:
            pass


def start_backend(py, log_file, env=None):
    """
    Run the Flask app WITHOUT the debug reloader so it stays a single
    process that shuts down cleanly. Identical routes, error handlers and
    config to `python backend/app.py` — only auto-reload is off.
    """
    code = (
        "import sys; sys.path.insert(0, 'backend');"
        "from app import create_app, _register_error_handlers;"
        "app = create_app(); _register_error_handlers(app);"
        f"app.run(host='127.0.0.1', port={BACKEND_PORT}, debug=False, use_reloader=False)"
    )
    return subprocess.Popen(
        [py, "-c", code],
        cwd=ROOT,
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )


def start_frontend(py, log_file):
    return subprocess.Popen(
        [py, "-m", "http.server", str(FRONTEND_PORT), "--directory", "frontend"],
        cwd=ROOT,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )


def print_log_tail(path, lines=20):
    try:
        with open(path, "r", errors="replace") as fh:
            tail = fh.read().splitlines()[-lines:]
        print(f"--- last {lines} lines of {os.path.basename(path)} ---")
        for line in tail:
            print("    " + line)
    except OSError:
        print(f"    (no log file at {path})")


def main():
    print("=" * 58)
    print("  Agri-Grid Launcher — starting AgriGrid")
    print("=" * 58)

    os.makedirs(LOG_DIR, exist_ok=True)
    backend_log = open(os.path.join(LOG_DIR, "backend.log"), "w")
    frontend_log = open(os.path.join(LOG_DIR, "frontend.log"), "w")

    py = pick_python()
    print(f">> Using Python: {py}")

    for port, name in ((BACKEND_PORT, "backend (5000)"),
                       (FRONTEND_PORT, "frontend (5500)")):
        if port_is_open(port):
            print(f">> ERROR: port {port} is already in use — cannot start {name}.")
            print("   Close whatever is using it (maybe an old Agri-Grid window) and try again.")
            backend_log.close(); frontend_log.close()
            if os.name == "nt":
                os.system("pause")
            sys.exit(1)

    ensure_dependencies(py)
    ensure_database(py)
    ensure_migrated(py)

    backend_env = os.environ.copy()
    ollama_proc, ollama_log = prepare_ai_environment(backend_env, LOG_DIR)

    print(">> Starting backend API (port 5000)...")
    backend = start_backend(py, backend_log, env=backend_env)
    print(">> Starting frontend server (port 5500)...")
    frontend = start_frontend(py, frontend_log)

    print(">> Waiting for servers to respond...")
    ok = wait_for_port(BACKEND_PORT) and wait_for_port(FRONTEND_PORT)
    if not ok:
        print(">> ERROR: a server did not start in time. Recent log output:")
        print_log_tail(os.path.join(LOG_DIR, "backend.log"))
        print_log_tail(os.path.join(LOG_DIR, "frontend.log"))
        backend.terminate(); frontend.terminate()
        stop_launcher_ollama(ollama_proc, ollama_log)
        backend_log.close(); frontend_log.close()
        if os.name == "nt":
            os.system("pause")
        sys.exit(1)

    print(">> Opening Agri-Grid in your browser...")
    threading.Thread(target=webbrowser.open, args=(APP_URL,), daemon=True).start()

    print()
    print(f"  App is running at {APP_URL}")
    print("  Keep this window open. Press Ctrl+C (or close it) to stop everything.")
    print("=" * 58)

    def _raise_interrupt(signum, frame):
        raise KeyboardInterrupt

    for sig_name in ("SIGTERM", "SIGBREAK"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, _raise_interrupt)
            except (ValueError, OSError):
                pass

    try:
        while True:
            time.sleep(1)
            if backend.poll() is not None or frontend.poll() is not None:
                print(">> A server stopped unexpectedly — shutting down the other.")
                break
    except KeyboardInterrupt:
        print("\n>> Stopping Agri-Grid...")
    finally:
        for proc in (backend, frontend):
            if proc.poll() is None:
                proc.terminate()
        stop_launcher_ollama(ollama_proc, ollama_log)
        backend_log.close(); frontend_log.close()
        print(">> All servers stopped. You can close this window.")


if __name__ == "__main__":
    main()
