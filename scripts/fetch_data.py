"""
fetch_data.py — Descarga datos históricos de Hyperliquid y los guarda en data/raw/
Uso: python scripts/fetch_data.py
"""

import requests
import json
import os
from datetime import datetime, timezone

BASE_URL = "https://api.hyperliquid.xyz/info"
RAW_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "raw")

INTERVALS = ["15m", "5m"]  # v2: solo 15M y 5M (timeframes operacionales)


def fetch_candles(coin: str, interval: str, start_ms: int, end_ms: int) -> list:
    payload = {
        "type": "candleSnapshot",
        "req": {
            "coin": coin,
            "interval": interval,
            "startTime": start_ms,
            "endTime": end_ms
        }
    }
    r = requests.post(BASE_URL, json=payload, timeout=30)
    r.raise_for_status()
    data = r.json()
    candles = []
    for c in data:
        candles.append({
            "t": c["t"],
            "T": c["T"],
            "o": float(c["o"]),
            "h": float(c["h"]),
            "l": float(c["l"]),
            "c": float(c["c"]),
            "v": float(c["v"]),
            "time_utc": datetime.fromtimestamp(c["t"] / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
        })
    return candles


def save(coin: str, interval: str, start_label: str, end_label: str, candles: list):
    filename = f"{coin}_{interval}_{start_label}_{end_label}.json"
    path = os.path.join(RAW_DIR, filename)
    with open(path, "w") as f:
        json.dump(candles, f, indent=2)
    print(f"  Guardado: {filename} ({len(candles)} velas)")


def dt_to_ms(year, month, day, hour=0, minute=0) -> int:
    return int(datetime(year, month, day, hour, minute, tzinfo=timezone.utc).timestamp() * 1000)


def download_period(coin: str, start: tuple, end: tuple, label: str):
    start_ms = dt_to_ms(*start)
    end_ms = dt_to_ms(*end)
    start_str = f"{start[0]}{start[1]:02d}{start[2]:02d}"
    end_str = f"{end[0]}{end[1]:02d}{end[2]:02d}"
    print(f"\n[{label}] {coin} - {start_str} to {end_str}")
    for iv in INTERVALS:
        candles = fetch_candles(coin, iv, start_ms, end_ms)
        save(coin, iv, start_str, end_str, candles)


if __name__ == "__main__":
    os.makedirs(RAW_DIR, exist_ok=True)

    # Ajustar fechas según el período de backtesting deseado
    # v2: sesión NY (13:30-16:00 UTC) como foco del análisis
    periods = [
        ("BTC", (2026, 4, 1),  (2026, 4, 8),  "week1"),
        ("BTC", (2026, 4, 8),  (2026, 4, 15), "week2"),
        ("BTC", (2026, 4, 15), (2026, 4, 22), "week3"),
    ]

    for coin, start, end, label in periods:
        download_period(coin, start, end, label)

    print("\nDescarga completa. Datos en data/raw/")
