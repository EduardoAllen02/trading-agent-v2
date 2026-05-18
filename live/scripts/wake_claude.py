#!/usr/bin/env python3
"""
wake_claude.py — Invoca Claude Code CLI con contexto estructurado.

Una sola sesión por día: session_start abre sesión nueva, todos los
triggers siguientes usan --continue para mantener el contexto del día.
"""

import json
import os
import subprocess
import sys
from datetime import datetime, timezone

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LIVE_DIR = os.path.dirname(SCRIPT_DIR)
WORKSPACE = os.path.dirname(LIVE_DIR)
STATE_DIR = os.path.join(LIVE_DIR, "state")
LOCK_FILE = os.path.join(STATE_DIR, ".claude_lock")
SESSION_FILE = os.path.join(STATE_DIR, ".session_date")
LOCK_MAX_AGE_SECONDS = 600


def _now_str():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_locked():
    if not os.path.exists(LOCK_FILE):
        return False
    age = datetime.now().timestamp() - os.path.getmtime(LOCK_FILE)
    if age > LOCK_MAX_AGE_SECONDS:
        try:
            os.remove(LOCK_FILE)
        except OSError:
            pass
        return False
    return True


def _acquire_lock():
    with open(LOCK_FILE, "w") as f:
        f.write(_now_str())


def _release_lock():
    try:
        os.remove(LOCK_FILE)
    except OSError:
        pass


def _is_new_session(trigger_type):
    if trigger_type == "session_start":
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        with open(SESSION_FILE, "w") as f:
            f.write(today)
        return True

    try:
        with open(SESSION_FILE) as f:
            session_date = f.read().strip()
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if session_date == today:
            return False
    except FileNotFoundError:
        pass

    return True


def _read_file(path):
    try:
        with open(path) as f:
            return f.read()
    except Exception:
        return None


def _build_state_snapshot(trigger_type, price, workspace):
    lines = ["=== ESTADO ACTUAL (inyectado por monitor) ==="]

    if price is not None:
        lines.append(f"PRECIO BTC: {price:,.2f}")

    # Bias y watching desde market_state.md
    ms = _read_file(os.path.join(workspace, "live", "state", "market_state.md"))
    if ms:
        bias_line = next(
            (l.strip() for l in ms.splitlines()
             if any(w in l.upper() for w in ["ALCISTA", "BAJISTA", "NEUTRAL", "BIAS"])),
            None,
        )
        if bias_line:
            lines.append(f"BIAS 15M: {bias_line}")
        # Watching
        watching_idx = next(
            (i for i, l in enumerate(ms.splitlines()) if "## Watching" in l), None
        )
        if watching_idx is not None:
            watching_lines = ms.splitlines()[watching_idx + 1 : watching_idx + 3]
            for wl in watching_lines:
                if wl.strip():
                    lines.append(f"WATCHING: {wl.strip()}")

    # Posición abierta
    pos_path = os.path.join(workspace, "live", "state", "position.json")
    try:
        with open(pos_path) as f:
            pos = json.load(f)
        if pos.get("open"):
            lines.append(
                f"POSICIÓN ABIERTA: {pos.get('direction','?').upper()} "
                f"entry={pos.get('entry','?')} SL={pos.get('sl','?')} "
                f"TP_real={pos.get('tp_real','?')} TP_struct={pos.get('tp_structural','?')} "
                f"arquetipo={pos.get('archetype','?')} "
                f"risk_usd=${pos.get('risk_usd','?')}"
            )
        else:
            lines.append("POSICIÓN: ninguna")
        lines.append(
            f"PAROLI: {pos.get('paroli_state','NONE')} | "
            f"trades_hoy={pos.get('session_trades_today', 0)} | "
            f"escalon={pos.get('escalon', 1)}"
        )
    except Exception:
        lines.append("POSICIÓN: error leyendo position.json")

    # Estado de riesgo
    rs = _read_file(os.path.join(workspace, "live", "state", "risk_state.md"))
    if rs:
        for line in rs.splitlines():
            if any(k in line for k in ["Balance:", "Risk base:", "Escalon:", "flag_no_trade"]):
                lines.append(f"RISK: {line.strip()}")

    lines.append("=== FIN ESTADO ===")
    return "\n".join(lines)


def wake_claude(trigger_type, context="", price=None, config=None):
    if is_locked():
        print(f"[{_now_str()}] SKIP wake_claude({trigger_type}): Claude ya está corriendo", flush=True)
        return False

    if config is None:
        config_path = os.path.join(LIVE_DIR, "config.json")
        try:
            with open(config_path) as f:
                config = json.load(f)
        except Exception as e:
            print(f"[{_now_str()}] ERROR cargando config: {e}", flush=True)
            config = {}

    workspace = config.get("workspace_root", WORKSPACE)
    claude_cmd = config.get("claude_cmd", "claude")
    price_str = f"{price:,.2f}" if price is not None else "obtener via API"

    state_snapshot = _build_state_snapshot(trigger_type, price, workspace)

    prompt = (
        f"WAKE_UP | TRIGGER: {trigger_type} | {_now_str()}\n"
        f"Precio BTC actual: {price_str}\n"
        f"Contexto del trigger: {context}\n\n"
        f"{state_snapshot}\n\n"
        f"Lee {workspace}/live/SKILLS.md y ejecuta el protocolo para trigger: {trigger_type}\n"
        f"Lee también {workspace}/Architecture.md y {workspace}/MODEL.md si necesitas referencia de los arquetipos.\n"
        f"Workspace: {workspace}\n"
    )

    new_session = _is_new_session(trigger_type)
    if new_session:
        cmd = [claude_cmd, "--dangerously-skip-permissions", "-p", prompt]
        mode = "nueva sesión"
    else:
        cmd = [claude_cmd, "--dangerously-skip-permissions", "--continue", "-p", prompt]
        mode = "continuar sesión"

    _acquire_lock()
    print(f"[{_now_str()}] Invocando Claude ({mode}): trigger={trigger_type} precio={price_str}", flush=True)
    try:
        result = subprocess.run(cmd, cwd=workspace, timeout=480)
        if result.returncode != 0:
            print(f"[{_now_str()}] Claude returncode={result.returncode}", flush=True)
    except subprocess.TimeoutExpired:
        print(f"[{_now_str()}] TIMEOUT en wake_claude({trigger_type})", flush=True)
    except FileNotFoundError:
        print(f"[{_now_str()}] ERROR: '{claude_cmd}' no encontrado", flush=True)
    except Exception as e:
        print(f"[{_now_str()}] ERROR wake_claude({trigger_type}): {e}", flush=True)
    finally:
        _release_lock()
    return True


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--trigger", required=True,
                        choices=["session_start", "scanner_alert",
                                 "price_alert", "heartbeat", "tp_hit", "sl_hit"])
    parser.add_argument("--context", default="")
    parser.add_argument("--price", type=float, default=None)
    args = parser.parse_args()

    wake_claude(args.trigger, context=args.context, price=args.price)
