"""
Agri-Grid: Smart Agriculture & Food Security Ecosystem
File:    test_launcher_ai.py
Module:  Launcher AI Auto-Detection & Lifecycle Verification Suite (Part 4)
Version: 1.0  (Branch: feature/ai-forecast-explainer)
Author:  Ameer Muawiyah (Core Backend Engineer)
Date:    2026-12-05
Source:  AgriGrid AI Launcher Automation Prompt (Step 2 & Step 3)

Test Coverage (8 Tests)
-----------------------
  TC-LCH-01  Explicit AI_ENABLED=1 respected (skips probe & auto-start)
  TC-LCH-02  Explicit AI_ENABLED=0 respected (skips probe & auto-start)
  TC-LCH-03  Pre-existing Ollama up + model listed -> AI_ENABLED=1, respects OLLAMA_MODEL, no Popen
  TC-LCH-04  Pre-existing Ollama up + model missing -> AI_ENABLED=0, no Popen
  TC-LCH-05  Ollama down -> starts `ollama serve`, polls /api/tags, model found -> AI_ENABLED=1 & proc returned
  TC-LCH-06  Ollama down -> binary missing or Popen OSError -> AI_ENABLED=0 cleanly without raising
  TC-LCH-07  Ollama down -> comes up without target model (and timeout case) -> AI_ENABLED=0
  TC-LCH-08  Shutdown: stop_launcher_ollama stops ONLY self-started proc (handles TimeoutExpired -> kill)

Usage
-----
  python backend/run_gate.py
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
from unittest.mock import MagicMock, patch

# ---------------------------------------------------------------------------
# Path resolution — import launch_agrigrid cleanly from project root
# ---------------------------------------------------------------------------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import launch_agrigrid as launcher  # noqa: E402

RESULTS: list[dict[str, str]] = []


def _pass(tc: str, desc: str, detail: str = "") -> None:
    msg = f"[PASS] {tc}: {desc}"
    if detail:
        msg += f"\n       {detail}"
    print(msg)
    RESULTS.append({"tc": tc, "status": "PASS", "desc": desc})


def _fail(tc: str, desc: str, detail: str = "") -> None:
    msg = f"[FAIL] {tc}: {desc}"
    if detail:
        msg += f"\n       {detail}"
    print(msg)
    RESULTS.append({"tc": tc, "status": "FAIL", "desc": desc})


def _check(tc: str, desc: str, condition: bool, detail: str = "") -> None:
    (_pass if condition else _fail)(tc, desc, detail)


def _mock_tags_response(models: list[str], status: int = 200) -> MagicMock:
    resp = MagicMock()
    resp.status = status
    body = json.dumps({"models": [{"name": m, "model": m} for m in models]}).encode("utf-8")
    resp.read.return_value = body
    cm = MagicMock()
    cm.__enter__.return_value = resp
    cm.__exit__.return_value = False
    return cm


def _mock_popen_running() -> MagicMock:
    proc = MagicMock()
    proc.poll.return_value = None
    return proc


# ===========================================================================
# TEST CASES (TC-LCH-01 .. TC-LCH-08)
# ===========================================================================

def tc_lch_01_explicit_env_1_respected():
    """TC-LCH-01: Explicit AI_ENABLED=1 wins without HTTP probe or subprocess start."""
    env = {"AI_ENABLED": "1"}
    with tempfile.TemporaryDirectory() as tmp:
        with patch.object(launcher.urllib.request, "urlopen") as mock_http, \
             patch.object(launcher.subprocess, "Popen") as mock_popen:
            proc, log = launcher.prepare_ai_environment(env, log_dir=tmp)
    ok = (
        env["AI_ENABLED"] == "1"
        and proc is None and log is None
        and mock_http.call_count == 0
        and mock_popen.call_count == 0
    )
    _check("TC-LCH-01", "Explicit AI_ENABLED=1 respected without probe/start", ok)


def tc_lch_02_explicit_env_0_respected():
    """TC-LCH-02: Explicit AI_ENABLED=0 wins without HTTP probe or subprocess start."""
    env = {"AI_ENABLED": "0"}
    with tempfile.TemporaryDirectory() as tmp:
        with patch.object(launcher.urllib.request, "urlopen") as mock_http, \
             patch.object(launcher.subprocess, "Popen") as mock_popen:
            proc, log = launcher.prepare_ai_environment(env, log_dir=tmp)
    ok = (
        env["AI_ENABLED"] == "0"
        and proc is None and log is None
        and mock_http.call_count == 0
        and mock_popen.call_count == 0
    )
    _check("TC-LCH-02", "Explicit AI_ENABLED=0 respected without probe/start", ok)


def tc_lch_03_ollama_up_model_listed():
    """TC-LCH-03: Pre-existing Ollama up + model listed -> AI_ENABLED=1, custom OLLAMA_MODEL supported, no Popen."""
    env_default: dict[str, str] = {}
    env_custom = {"OLLAMA_MODEL": "custom-model:latest"}
    with tempfile.TemporaryDirectory() as tmp:
        with patch.object(
            launcher.urllib.request,
            "urlopen",
            return_value=_mock_tags_response([launcher.DEFAULT_OLLAMA_MODEL]),
        ), patch.object(launcher.subprocess, "Popen") as mock_popen:
            p1, l1 = launcher.prepare_ai_environment(env_default, log_dir=tmp)

        with patch.object(
            launcher.urllib.request,
            "urlopen",
            return_value=_mock_tags_response(["custom-model:latest"]),
        ), patch.object(launcher.subprocess, "Popen") as mock_popen2:
            p2, l2 = launcher.prepare_ai_environment(env_custom, log_dir=tmp)

    ok = (
        env_default.get("AI_ENABLED") == "1" and p1 is None and l1 is None and mock_popen.call_count == 0
        and env_custom.get("AI_ENABLED") == "1" and p2 is None and l2 is None and mock_popen2.call_count == 0
    )
    _check("TC-LCH-03", "Pre-existing Ollama + listed model -> AI_ENABLED=1 (no Popen)", ok)


def tc_lch_04_ollama_up_model_missing():
    """TC-LCH-04: Pre-existing Ollama up + model missing -> AI_ENABLED=0, no Popen."""
    env: dict[str, str] = {}
    with tempfile.TemporaryDirectory() as tmp:
        with patch.object(
            launcher.urllib.request,
            "urlopen",
            return_value=_mock_tags_response(["some-other-model:7b"]),
        ), patch.object(launcher.subprocess, "Popen") as mock_popen:
            proc, log = launcher.prepare_ai_environment(env, log_dir=tmp)

    ok = env.get("AI_ENABLED") == "0" and proc is None and log is None and mock_popen.call_count == 0
    _check("TC-LCH-04", "Pre-existing Ollama without target model -> AI_ENABLED=0 (no Popen)", ok)


def tc_lch_05_ollama_down_autostart_succeeds():
    """TC-LCH-05: Ollama down -> auto-starts `ollama serve`, polls /api/tags, model present -> AI_ENABLED=1."""
    env: dict[str, str] = {}
    fake_proc = _mock_popen_running()
    tags_ok = _mock_tags_response([launcher.DEFAULT_OLLAMA_MODEL])
    # Call 1 (initial probe): Connection refused; Call 2 (poll 1): still starting; Call 3 (poll 2): ready
    side_effects = [
        urllib.error.URLError("Connection refused"),
        urllib.error.URLError("Still booting"),
        tags_ok,
    ]
    with tempfile.TemporaryDirectory() as tmp:
        with patch.object(launcher.shutil, "which", return_value="/usr/bin/ollama"), \
             patch.object(launcher.urllib.request, "urlopen", side_effect=side_effects), \
             patch.object(launcher.subprocess, "Popen", return_value=fake_proc) as mock_popen, \
             patch.object(launcher.time, "sleep"):
            proc, log = launcher.prepare_ai_environment(env, log_dir=tmp)
            popen_kwargs = mock_popen.call_args.kwargs if mock_popen.call_args else {}
            log_exists = os.path.isfile(os.path.join(tmp, "ollama.log"))
        launcher.stop_launcher_ollama(None, log)

    if os.name == "nt":
        detached_ok = bool(
            popen_kwargs.get("creationflags", 0)
            & (subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
        )
    else:
        detached_ok = popen_kwargs.get("start_new_session") is True

    ok = (
        env.get("AI_ENABLED") == "1"
        and proc is fake_proc
        and log is not None
        and log_exists
        and detached_ok
        and mock_popen.call_count == 1
    )
    _check("TC-LCH-05", "Ollama auto-start polls /api/tags & enables AI when model ready", ok, f"log_exists={log_exists} detached={detached_ok}")


def tc_lch_06_ollama_missing_or_start_fails():
    """TC-LCH-06: Missing ollama binary or Popen OSError -> AI_ENABLED=0 cleanly without raising."""
    env_missing: dict[str, str] = {}
    env_oserr: dict[str, str] = {}
    with tempfile.TemporaryDirectory() as tmp:
        with patch.object(launcher.shutil, "which", return_value=None), \
             patch.object(launcher.urllib.request, "urlopen", side_effect=urllib.error.URLError("down")), \
             patch.object(launcher.subprocess, "Popen") as mock_popen1:
            p1, l1 = launcher.prepare_ai_environment(env_missing, log_dir=tmp)

        with patch.object(launcher.shutil, "which", return_value="/usr/bin/ollama"), \
             patch.object(launcher.urllib.request, "urlopen", side_effect=urllib.error.URLError("down")), \
             patch.object(launcher.subprocess, "Popen", side_effect=OSError("exec failed")):
            p2, l2 = launcher.prepare_ai_environment(env_oserr, log_dir=tmp)

    ok = (
        env_missing.get("AI_ENABLED") == "0" and p1 is None and l1 is None and mock_popen1.call_count == 0
        and env_oserr.get("AI_ENABLED") == "0" and p2 is None and l2 is None
    )
    _check("TC-LCH-06", "Missing Ollama binary & Popen OSError degrade to AI_ENABLED=0", ok)


def tc_lch_07_autostart_without_model_or_timeout():
    """TC-LCH-07: Ollama down -> comes up without target model OR times out -> AI_ENABLED=0."""
    env_nomodel: dict[str, str] = {}
    env_timeout: dict[str, str] = {}
    p_nomodel = _mock_popen_running()
    p_timeout = _mock_popen_running()

    with tempfile.TemporaryDirectory() as tmp:
        # Case A: starts and answers /api/tags, but lacks target model
        with patch.object(launcher.shutil, "which", return_value="/usr/bin/ollama"), \
             patch.object(
                 launcher.urllib.request,
                 "urlopen",
                 side_effect=[urllib.error.URLError("down"), _mock_tags_response(["llama3:8b"])],
             ), \
             patch.object(launcher.subprocess, "Popen", return_value=p_nomodel), \
             patch.object(launcher.time, "sleep"):
            proc_a, log_a = launcher.prepare_ai_environment(env_nomodel, log_dir=tmp)
        launcher.stop_launcher_ollama(None, log_a)

        # Case B: starts, never becomes ready before 15s deadline (simulated monotonic steps)
        mono_values = iter([100.0, 100.5, 110.0, 116.0])
        with patch.object(launcher.shutil, "which", return_value="/usr/bin/ollama"), \
             patch.object(launcher.urllib.request, "urlopen", side_effect=urllib.error.URLError("down")), \
             patch.object(launcher.subprocess, "Popen", return_value=p_timeout), \
             patch.object(launcher.time, "monotonic", side_effect=lambda: next(mono_values, 120.0)), \
             patch.object(launcher.time, "sleep"):
            proc_b, log_b = launcher.prepare_ai_environment(env_timeout, log_dir=tmp)
        launcher.stop_launcher_ollama(None, log_b)

    ok = (
        env_nomodel.get("AI_ENABLED") == "0" and proc_a is p_nomodel
        and env_timeout.get("AI_ENABLED") == "0" and proc_b is p_timeout
    )
    _check("TC-LCH-07", "Auto-start without target model or poll timeout sets AI_ENABLED=0", ok)


def tc_lch_08_shutdown_stops_only_self_started():
    """TC-LCH-08: Shutdown terminates self-started Ollama cleanly (incl. TimeoutExpired -> kill) and ignores None."""
    # Pre-existing Ollama (proc=None, log=None) -> no-op, no exception
    launcher.stop_launcher_ollama(None, None)

    # Self-started running proc -> terminate + wait + close log
    proc_clean = _mock_popen_running()
    log_clean = io.StringIO()
    launcher.stop_launcher_ollama(proc_clean, log_clean)
    clean_ok = proc_clean.terminate.call_count == 1 and proc_clean.wait.call_count == 1 and log_clean.closed

    # Stubborn self-started proc -> wait raises TimeoutExpired -> kill() called
    proc_stubborn = _mock_popen_running()
    proc_stubborn.wait.side_effect = subprocess.TimeoutExpired(cmd="ollama", timeout=5)
    log_stubborn = io.StringIO()
    launcher.stop_launcher_ollama(proc_stubborn, log_stubborn)
    stubborn_ok = (
        proc_stubborn.terminate.call_count == 1
        and proc_stubborn.kill.call_count == 1
        and log_stubborn.closed
    )

    _check("TC-LCH-08", "Shutdown stops only self-started Ollama cleanly", clean_ok and stubborn_ok)


def main() -> None:
    print("=" * 65)
    print("  AGRI-GRID  Launcher AI Auto-Start Verification Suite")
    print("=" * 65)

    tests = [
        tc_lch_01_explicit_env_1_respected,
        tc_lch_02_explicit_env_0_respected,
        tc_lch_03_ollama_up_model_listed,
        tc_lch_04_ollama_up_model_missing,
        tc_lch_05_ollama_down_autostart_succeeds,
        tc_lch_06_ollama_missing_or_start_fails,
        tc_lch_07_autostart_without_model_or_timeout,
        tc_lch_08_shutdown_stops_only_self_started,
    ]

    for fn in tests:
        try:
            fn()
        except Exception as exc:
            _fail(fn.__name__, f"Unexpected exception: {exc}")

    passed = sum(1 for r in RESULTS if r["status"] == "PASS")
    failed = sum(1 for r in RESULTS if r["status"] == "FAIL")
    total = len(RESULTS)

    print()
    print("=" * 65)
    print(f"  RESULTS: {passed}/{total} passed  |  {failed} failed")
    print("=" * 65)

    if failed:
        sys.exit(1)
    print("\n  All tests passed. Launcher AI automation verified.")
    sys.exit(0)


if __name__ == "__main__":
    main()
