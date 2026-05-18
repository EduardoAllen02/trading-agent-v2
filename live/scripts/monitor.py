#!/usr/bin/env python3
"""
monitor.py — Daemon principal del trading-agent-v2.

Loop cada 30 segundos:
  1. Verificar TP/SL de posición abierta
  2. Verificar alertas de precio
  3. Verificar heartbeat
  4. Verificar inicio de sesión NY (13:00 UTC)
  5. Correr scanner durante sesión activa

Sesión: Solo NY (13:00–16:00 UTC). No hay London ni mid-session.

Arrancar con: python live/scripts/monitor.py
"""

import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone, timedelta

# Forzar UTF-8 en stdout/stderr para evitar UnicodeEncodeError en Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LIVE_DIR = os.path.dirname(SCRIPT_DIR)
WORKSPACE = os.path.dirname(LIVE_DIR)
STATE_DIR = os.path.join(LIVE_DIR, "state")
CONFIG_FILE = os.path.join(LIVE_DIR, "config.json")
ALERTS_FILE = os.path.join(STATE_DIR, "alerts.json")
POSITION_FILE = os.path.join(STATE_DIR, "position.json")
LOG_FILE = os.path.join(STATE_DIR, "monitor.log")
TRADE_HISTORY_FILE = os.path.join(WORKSPACE, "logs", "trade_history.md")


def log(msg):
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def load_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception as e:
        log(f"ERROR cargando {os.path.basename(path)}: {e}")
        return None


def save_json_atomic(path, data):
    tmp = path + ".tmp"
    try:
        with open(tmp, "w") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, path)
        return True
    except Exception as e:
        log(f"ERROR guardando {os.path.basename(path)}: {e}")
        return False


def update_trade_history(position, tpsl_hit, r_actual, close_price):
    """Añade el trade cerrado al historial."""
    try:
        with open(TRADE_HISTORY_FILE) as f:
            content = f.read()

        import re
        trades = re.findall(r'^\| \d+', content, re.MULTILINE)
        trade_num = len(trades) + 1

        direction = position.get("direction", "?").upper()
        archetype = position.get("archetype", position.get("setup_type", "?"))
        entry = position.get("entry", "?")
        sl = position.get("sl", "?")
        tp_real = position.get("tp_real", "?")
        paroli = position.get("paroli_state", "?")
        risk_usd = position.get("risk_usd", "?")
        opened_at = position.get("opened_at", "")
        notes = position.get("notes", "")[:60].replace("|", "/")

        try:
            dt = datetime.fromisoformat(opened_at.replace("Z", "+00:00"))
            date_str = dt.strftime("%Y-%m-%d")
        except Exception:
            date_str = "?"

        r_str = f"{r_actual:+.2f}R"
        pnl = r_actual * float(risk_usd) if isinstance(risk_usd, (int, float)) else 0
        pnl_str = f"{pnl:+.2f}" if pnl else "?"
        close_label = f"{close_price:,.0f}"

        new_row = (
            f"| {trade_num:03d} | {date_str} | {direction} | {archetype} | "
            f"{float(entry):,.0f} | {float(sl):,.0f} | {float(tp_real):,.0f} | "
            f"{close_label} | {r_str} | {pnl_str} | {paroli} | {notes} |"
        )

        # Insertar en la tabla
        separator = "|---|---|---|---|---|---|---|---|---|"
        if separator in content:
            content = content.replace(
                separator + "\n",
                separator + "\n" + new_row + "\n",
                1,
            )
        else:
            content += "\n" + new_row

        # Actualizar resumen
        wins_all = re.findall(r'\+\d+\.\d+R', content)
        losses_all = re.findall(r'-\d+\.\d+R', content)
        wins = len(wins_all)
        losses = len(losses_all)
        total = wins + losses
        wr = f"{int(wins/total*100)}%" if total > 0 else "0%"
        all_r = re.findall(r'([+-]\d+\.\d+)R', content)
        net_r = sum(float(x) for x in all_r)
        content = re.sub(
            r'(\| Trades \| WIN \| LOSS \| WR \| Net R \|\n\|[-|]+\n)\|.*\|',
            f'\\g<1>| {total} | {wins} | {losses} | {wr} | {net_r:+.2f}R |',
            content,
        )

        with open(TRADE_HISTORY_FILE, "w") as f:
            f.write(content)

        log(f"trade_history.md actualizado — trade #{trade_num:03d} {r_str} ${pnl_str}")
    except Exception as e:
        log(f"ERROR actualizando trade_history: {e}")


def get_price(coin, api_url):
    import requests
    try:
        r = requests.post(api_url, json={"type": "allMids"}, timeout=5)
        r.raise_for_status()
        return float(r.json()[coin])
    except Exception as e:
        log(f"ERROR precio: {e}")
        return None


def _load_wake_module():
    wake_path = os.path.join(SCRIPT_DIR, "wake_claude.py")
    spec = importlib.util.spec_from_file_location("wake_claude", wake_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def call_wake_claude(trigger, context="", price=None, config=None, background=False):
    def _run():
        try:
            mod = _load_wake_module()
            mod.wake_claude(trigger, context=context, price=price, config=config)
        except Exception as e:
            log(f"ERROR en wake_claude({trigger}): {e}")

    if background:
        t = threading.Thread(target=_run, daemon=True, name=f"claude_{trigger}")
        t.start()
        return t
    else:
        _run()
        return None


def check_session_start(config, session_triggered_today):
    """Devuelve nombre de sesión si corresponde disparar session_start ahora (±1 min)."""
    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")

    for name, cfg in config.get("sessions", {}).items():
        h, m = map(int, cfg["start_utc"].split(":"))
        start_dt = now.replace(hour=h, minute=m, second=0, microsecond=0)
        diff = abs((now - start_dt).total_seconds())
        if diff <= 60 and session_triggered_today.get(name) != today:
            session_triggered_today[name] = today
            return name
    return None


def is_session_active(config):
    """True si el momento actual está dentro de la ventana de sesión NY."""
    now = datetime.now(timezone.utc)
    for cfg in config.get("sessions", {}).values():
        sh, sm = map(int, cfg["start_utc"].split(":"))
        eh, em = map(int, cfg["end_utc"].split(":"))
        start = now.replace(hour=sh, minute=sm, second=0, microsecond=0)
        end = now.replace(hour=eh, minute=em, second=0, microsecond=0)
        if start <= now <= end:
            return True
    return False


def check_price_alerts(alerts, price, prev_prices):
    triggered = []
    for alert in alerts.get("price_alerts", []):
        if not alert.get("active") or alert.get("triggered"):
            continue
        aid = alert["id"]
        alert_price = float(alert["price"])
        atype = alert.get("type", "crosses")
        adir = alert.get("direction", "")
        prev = prev_prices.get(aid)
        prev_prices[aid] = price
        if prev is None:
            continue
        fired = False
        if atype == "crosses_into":
            if adir == "up":
                fired = prev < alert_price <= price
            elif adir == "down":
                fired = prev > alert_price >= price
        elif atype == "crosses":
            fired = (prev < alert_price <= price) or (prev > alert_price >= price)
        if fired:
            alert["triggered"] = True
            alert["active"] = False
            triggered.append(alert)
    return triggered


def check_tp_sl(position, price):
    if not position or not position.get("open"):
        return None
    direction = position.get("direction")
    sl = position.get("sl")
    tp = position.get("tp_real")  # v2 usa tp_real como target de cierre
    if not direction or sl is None or tp is None:
        return None
    sl = float(sl)
    tp = float(tp)
    if direction == "long":
        if price <= sl:
            return "sl_hit"
        if price >= tp:
            return "tp_hit"
    elif direction == "short":
        if price >= sl:
            return "sl_hit"
        if price <= tp:
            return "tp_hit"
    return None


class HeartbeatTracker:
    def __init__(self):
        self._activated_at_str = None
        self._last_call_ts = 0.0

    def should_fire(self, heartbeat: dict) -> bool:
        if not heartbeat.get("active"):
            self._activated_at_str = None
            self._last_call_ts = 0.0
            return False
        interval_min = heartbeat.get("interval_min", 5)
        interval_sec = interval_min * 60
        activated_at_str = heartbeat.get("activated_at", "")
        now_ts = time.time()
        if activated_at_str != self._activated_at_str:
            self._activated_at_str = activated_at_str
            self._last_call_ts = now_ts
        elapsed = now_ts - self._last_call_ts
        if elapsed >= interval_sec:
            self._last_call_ts = now_ts
            return True
        return False


def main():
    log("=== monitor.py v2 iniciado === Solo NY (13:00–16:00 UTC)")
    log(f"Workspace: {WORKSPACE}")

    session_triggered_today = {}
    prev_prices = {}
    last_scanner_ts = 0.0
    last_tpsl_hit = None
    hb_tracker = HeartbeatTracker()
    scanner_consecutive_score2 = 0

    while True:
        try:
            config = load_json(CONFIG_FILE)
            if not config:
                time.sleep(30)
                continue

            coin = config.get("coin", "BTC")
            api_url = config.get("data_api", "https://api.hyperliquid.xyz/info")
            scanner_interval = config.get("scanner", {}).get("interval_seconds_during_session", 300)

            price = get_price(coin, api_url)
            if price is None:
                time.sleep(30)
                continue

            # ── 1. CHECK TP/SL ─────────────────────────────────────────────────
            position = load_json(POSITION_FILE)
            tpsl_hit = check_tp_sl(position, price)

            if tpsl_hit and last_tpsl_hit is None:
                entry = position.get("entry", "?")
                sl_val = position.get("sl", "?")
                tp_val = position.get("tp_real", "?")
                direction = position.get("direction", "?")
                risk_usd = float(position.get("risk_usd", 0) or 0)
                r_target = float(position.get("r_target", 1.0) or 1.0)
                r_actual = r_target if tpsl_hit == "tp_hit" else -1.0

                closed_position = dict(position)
                closed_position["open"] = False
                closed_position["closed_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                closed_position["result"] = "WIN" if tpsl_hit == "tp_hit" else "LOSS"
                closed_position["r_actual"] = r_actual
                closed_position["close_price"] = price
                closed_position["close_trigger"] = tpsl_hit

                save_json_atomic(POSITION_FILE, closed_position)
                update_trade_history(position, tpsl_hit, r_actual, price)

                ctx = (
                    f"{tpsl_hit.upper()}: precio={price:.2f}, entry={entry}, "
                    f"sl={sl_val}, tp_real={tp_val}, dir={direction}, r={r_actual:+.2f}R, "
                    f"risk=${risk_usd:.0f}"
                )
                log(f">>> {tpsl_hit.upper()} — posición cerrada — {ctx}")
                last_tpsl_hit = tpsl_hit
                # Monitor cierra position.json. Claude actualiza risk_state.md en el próximo heartbeat/trigger.
                call_wake_claude(tpsl_hit, context=ctx, price=price, config=config, background=True)

            elif last_tpsl_hit is not None and not tpsl_hit:
                log(f"Tracker TP/SL reseteado ({last_tpsl_hit})")
                last_tpsl_hit = None

            # ── 2. CHECK ALERTAS DE PRECIO ─────────────────────────────────────
            alerts = load_json(ALERTS_FILE)
            if alerts:
                fired = check_price_alerts(alerts, price, prev_prices)
                if fired:
                    save_json_atomic(ALERTS_FILE, alerts)
                    for alert in fired:
                        msg = alert.get("message", alert["id"])
                        log(f"PRICE ALERT: {alert['id']} — {msg}")
                        call_wake_claude("price_alert", context=msg, price=price,
                                         config=config, background=True)

                # ── 3. CHECK HEARTBEAT ─────────────────────────────────────────
                if hb_tracker.should_fire(alerts.get("heartbeat", {})):
                    ctx = alerts.get("heartbeat", {}).get("context", "")
                    log(f"HEARTBEAT — precio={price:,.2f}")
                    call_wake_claude("heartbeat", context=ctx, price=price,
                                     config=config, background=True)

            # ── 4. CHECK SESSION START ─────────────────────────────────────────
            session_name = check_session_start(config, session_triggered_today)
            if session_name:
                log(f"SESSION START: {session_name} @ precio={price:,.2f}")
                call_wake_claude("session_start", context=session_name, price=price,
                                 config=config, background=True)

            # ── 5. SCANNER (solo en sesión activa, sin posición, cada 5 min) ───
            now_ts = time.time()
            hb_active = alerts.get("heartbeat", {}).get("active", False) if alerts else False
            position_open = position.get("open", False) if position else False

            if (is_session_active(config)
                    and not hb_active
                    and not position_open
                    and (now_ts - last_scanner_ts) >= scanner_interval):
                last_scanner_ts = now_ts
                scanner_path = os.path.join(SCRIPT_DIR, "scanner.py")
                try:
                    result = subprocess.run(
                        [sys.executable, scanner_path,
                         "--workspace", WORKSPACE, "--price", str(price)],
                        capture_output=True, text=True, timeout=20,
                    )
                    if result.returncode == 0 and result.stdout.strip():
                        sr = json.loads(result.stdout.strip())
                        score = sr.get("score", 0)
                        msg = sr.get("message", "")
                        patterns = sr.get("patterns", [])
                        log(f"SCANNER score={score}: {msg} ({len(patterns)} patrones)")
                        if score >= 2:
                            scanner_consecutive_score2 += 1
                            if scanner_consecutive_score2 >= 2:
                                scanner_consecutive_score2 = 0
                                call_wake_claude("scanner_alert", context=msg, price=price,
                                                 config=config, background=True)
                            else:
                                log("SCANNER score=2 (1/2) — esperando confirmación")
                        else:
                            scanner_consecutive_score2 = 0
                    elif result.stderr:
                        log(f"scanner.py stderr: {result.stderr[:200]}")
                except subprocess.TimeoutExpired:
                    log("scanner.py timeout")
                except Exception as e:
                    log(f"ERROR scanner: {e}")

        except KeyboardInterrupt:
            log("=== monitor.py detenido por usuario ===")
            break
        except Exception as e:
            log(f"ERROR en loop principal: {e}")

        time.sleep(30)


if __name__ == "__main__":
    main()
