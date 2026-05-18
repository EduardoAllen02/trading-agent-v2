#!/usr/bin/env python3
"""
fetch_live.py — Descarga incremental de velas desde Hyperliquid.

Uso:
    python3 fetch_live.py --trigger session_start [--workspace /ruta] [--coin BTC]

Guarda archivos en live/state/:
    candles_15M.json, candles_5M.json

Triggers soportados:
    session_start → 15M (4h) + 5M (2h)
    heartbeat     → 5M (1h)
    scanner_alert → 5M (1h)
    price_alert   → 5M (1h)
    tp_hit / sl_hit → sin fetch (precio ya conocido)
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone, timedelta

import requests

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LIVE_DIR = os.path.dirname(SCRIPT_DIR)
WORKSPACE = os.path.dirname(LIVE_DIR)
API_URL = "https://api.hyperliquid.xyz/info"

INTERVAL_API_MAP = {
    "15M": "15m",
    "5M":  "5m",
}


def fetch_candles(coin, interval_key, start_ms, end_ms, api_url=API_URL):
    payload = {
        "type": "candleSnapshot",
        "req": {
            "coin": coin,
            "interval": INTERVAL_API_MAP[interval_key],
            "startTime": int(start_ms),
            "endTime": int(end_ms),
        },
    }
    resp = requests.post(api_url, json=payload, timeout=15)
    resp.raise_for_status()
    return resp.json()


def get_last_updated(market_state_path):
    try:
        with open(market_state_path) as f:
            for line in f:
                if line.startswith("last_updated:"):
                    val = line.split(":", 1)[1].strip()
                    if val.upper().startswith("PENDIENTE") or "sin análisis" in val.lower():
                        return None
                    val = val.replace("Z", "+00:00")
                    return datetime.fromisoformat(val)
    except Exception:
        pass
    return None


def save_candles(state_dir, interval_key, candles):
    path = os.path.join(state_dir, f"candles_{interval_key}.json")
    with open(path, "w") as f:
        json.dump(candles, f)
    return path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--trigger", required=True,
                        choices=["session_start", "heartbeat", "scanner_alert",
                                 "price_alert", "tp_hit", "sl_hit"])
    parser.add_argument("--workspace", default=WORKSPACE)
    parser.add_argument("--coin", default="BTC")
    args = parser.parse_args()

    if args.trigger in ("tp_hit", "sl_hit"):
        print("No se necesita fetch para tp_hit/sl_hit — precio ya conocido.", flush=True)
        return

    live_dir = os.path.join(args.workspace, "live")
    state_dir = os.path.join(live_dir, "state")
    config_path = os.path.join(live_dir, "config.json")
    market_state_path = os.path.join(state_dir, "market_state.md")

    try:
        with open(config_path) as f:
            config = json.load(f)
        api_url = config.get("data_api", API_URL)
        coin = config.get("coin", args.coin)
        fetch_cfg = config.get("fetch", {})
    except Exception:
        api_url = API_URL
        coin = args.coin
        fetch_cfg = {}

    now = datetime.now(timezone.utc)

    if args.trigger == "session_start":
        hours_15m = fetch_cfg.get("session_start_15m_hours", 4)
        hours_5m = fetch_cfg.get("session_start_5m_hours", 2)
        fetch_tasks = [
            ("15M", now - timedelta(hours=hours_15m)),
            ("5M",  now - timedelta(hours=hours_5m)),
        ]
    else:
        # heartbeat, scanner_alert, price_alert: solo 5M última hora
        hours_5m = fetch_cfg.get("heartbeat_5m_hours", 1)
        fetch_tasks = [
            ("5M", now - timedelta(hours=hours_5m)),
        ]

    errors = 0
    for interval_key, start_dt in fetch_tasks:
        start_ms = int(start_dt.timestamp() * 1000)
        end_ms = int(now.timestamp() * 1000)
        print(f"Fetching {interval_key} desde {start_dt.strftime('%Y-%m-%d %H:%M')} UTC...", flush=True)
        try:
            candles = fetch_candles(coin, interval_key, start_ms, end_ms, api_url)
            path = save_candles(state_dir, interval_key, candles)
            print(f"  OK {len(candles)} velas -> {os.path.basename(path)}", flush=True)
        except Exception as e:
            print(f"  ERROR {interval_key}: {e}", file=sys.stderr, flush=True)
            errors += 1

    if errors:
        sys.exit(1)
    print("fetch_live.py completado.", flush=True)


if __name__ == "__main__":
    main()
