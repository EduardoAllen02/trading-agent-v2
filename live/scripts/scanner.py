#!/usr/bin/env python3
"""
scanner.py — Detección de patrones en tiempo real para trading-agent-v2.

Analiza velas 5M buscando:
  1. Piscinas de liquidez (equal highs/lows)
  2. Sweeps recientes de piscinas con recovery
  3. BOS en 5M (cierre sobre swing high previo o bajo swing low)

Salida stdout (JSON):
    {"score": 0|1|2, "message": "...", "patterns": [...]}

Score:
    2 = sweep + recovery detectado, o BOS + retest en curso
    1 = piscina próxima al precio actual (precio a <0.5% de EQH/EQL)
    0 = sin patrones relevantes
"""

import argparse
import json
import os
import sys

import requests

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LIVE_DIR = os.path.dirname(SCRIPT_DIR)
WORKSPACE = os.path.dirname(LIVE_DIR)
API_URL = "https://api.hyperliquid.xyz/info"


def get_price(coin, api_url):
    resp = requests.post(api_url, json={"type": "allMids"}, timeout=5)
    resp.raise_for_status()
    return float(resp.json()[coin])


def load_candles(state_dir, interval_key):
    path = os.path.join(state_dir, f"candles_{interval_key}.json")
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return []


def find_liquidity_pools(candles, tolerance_pct=0.0015, min_count=2, lookback=30):
    """
    Detecta piscinas de equal highs (EQH) y equal lows (EQL) en las últimas N velas.
    Retorna lista de dicts: {type: "EQH"|"EQL", level: float, count: int, indices: [...]}
    """
    if len(candles) < 3:
        return []

    recent = candles[-lookback:]
    highs = [c["h"] for c in recent]
    lows  = [c["l"] for c in recent]
    pools = []

    # Agrupar highs cercanos
    used = [False] * len(highs)
    for i in range(len(highs)):
        if used[i]:
            continue
        group = [i]
        for j in range(i + 1, len(highs)):
            if not used[j] and abs(highs[j] - highs[i]) / highs[i] <= tolerance_pct:
                group.append(j)
                used[j] = True
        if len(group) >= min_count:
            level = sum(highs[k] for k in group) / len(group)
            pools.append({"type": "EQH", "level": level, "count": len(group)})
        used[i] = True

    # Agrupar lows cercanos
    used = [False] * len(lows)
    for i in range(len(lows)):
        if used[i]:
            continue
        group = [i]
        for j in range(i + 1, len(lows)):
            if not used[j] and abs(lows[j] - lows[i]) / lows[i] <= tolerance_pct:
                group.append(j)
                used[j] = True
        if len(group) >= min_count:
            level = sum(lows[k] for k in group) / len(group)
            pools.append({"type": "EQL", "level": level, "count": len(group)})
        used[i] = True

    return pools


def detect_sweep(candles, pools, sweep_lookback=5):
    """
    Detecta si las últimas N velas barrieron alguna piscina de liquidez con recovery.

    Sweep alcista de EQL (=> potential LONG):
      - Una de las últimas N velas tiene low < nivel EQL (wick atraviesa el pool)
      - La vela cierra POR ENCIMA del nivel EQL (recovery en la misma vela)
      - O la siguiente vela cierra por encima (recovery en vela siguiente)

    Sweep bajista de EQH (=> potential SHORT):
      - Una vela tiene high > nivel EQH
      - Cierra por debajo del nivel (recovery)

    Retorna lista de dicts: {pool: ..., direction: "long"|"short", candle_idx: int}
    """
    if len(candles) < sweep_lookback + 1:
        return []

    recent = candles[-(sweep_lookback + 1):]
    sweeps = []

    for pool in pools:
        level = pool["level"]
        ptype = pool["type"]

        for i in range(len(recent) - 1):
            c = recent[i]
            c_next = recent[i + 1] if i + 1 < len(recent) else None

            if ptype == "EQL":
                # Sweep de lows → potencial LONG
                if c["l"] < level and c["c"] > level:
                    # Recovery en la misma vela
                    sweeps.append({
                        "pool": pool,
                        "direction": "long",
                        "sweep_low": c["l"],
                        "recovery_close": c["c"],
                        "same_candle": True,
                    })
                elif c["l"] < level and c["c"] <= level and c_next and c_next["c"] > level:
                    # Recovery en la vela siguiente
                    sweeps.append({
                        "pool": pool,
                        "direction": "long",
                        "sweep_low": c["l"],
                        "recovery_close": c_next["c"],
                        "same_candle": False,
                    })

            elif ptype == "EQH":
                # Sweep de highs → potencial SHORT
                if c["h"] > level and c["c"] < level:
                    sweeps.append({
                        "pool": pool,
                        "direction": "short",
                        "sweep_high": c["h"],
                        "recovery_close": c["c"],
                        "same_candle": True,
                    })
                elif c["h"] > level and c["c"] >= level and c_next and c_next["c"] < level:
                    sweeps.append({
                        "pool": pool,
                        "direction": "short",
                        "sweep_high": c["h"],
                        "recovery_close": c_next["c"],
                        "same_candle": False,
                    })

    return sweeps


def detect_bos(candles, swing_lookback=10):
    """
    Detecta BOS (Break of Structure) en las últimas velas.

    Swing high: vela con high mayor que las N/2 velas de cada lado.
    BOS alcista: cierre sobre el último swing high significativo.
    BOS bajista: cierre bajo el último swing low significativo.

    Retorna lista de dicts: {type: "bullish"|"bearish", level: float, candle_idx: int}
    """
    if len(candles) < swing_lookback * 2 + 3:
        return []

    n = swing_lookback // 2  # velas de cada lado para swing

    # Encontrar swing highs y lows en el rango reciente (excluye últimas 3 velas)
    analysis_range = candles[-(swing_lookback * 2 + 3):-3]
    swing_highs = []
    swing_lows = []

    for i in range(n, len(analysis_range) - n):
        c = analysis_range[i]
        is_swing_high = all(
            analysis_range[i]["h"] > analysis_range[j]["h"]
            for j in range(i - n, i + n + 1) if j != i
        )
        is_swing_low = all(
            analysis_range[i]["l"] < analysis_range[j]["l"]
            for j in range(i - n, i + n + 1) if j != i
        )
        if is_swing_high:
            swing_highs.append(c["h"])
        if is_swing_low:
            swing_lows.append(c["l"])

    if not swing_highs and not swing_lows:
        return []

    # Verificar si las últimas 3 velas rompen esos swings
    recent_3 = candles[-3:]
    bos_found = []

    last_swing_high = max(swing_highs) if swing_highs else None
    last_swing_low = min(swing_lows) if swing_lows else None

    for c in recent_3:
        if last_swing_high and c["c"] > last_swing_high:
            bos_found.append({"type": "bullish", "level": last_swing_high, "close": c["c"]})
        if last_swing_low and c["c"] < last_swing_low:
            bos_found.append({"type": "bearish", "level": last_swing_low, "close": c["c"]})

    return bos_found


def proximity_to_pools(price, pools, proximity_pct=0.003):
    """Retorna las piscinas que están dentro de proximity_pct del precio actual."""
    close_pools = []
    for pool in pools:
        dist = abs(price - pool["level"]) / price
        if dist <= proximity_pct:
            close_pools.append({**pool, "distance_pct": dist * 100})
    return close_pools


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", default=WORKSPACE)
    parser.add_argument("--price", type=float, default=None)
    parser.add_argument("--coin", default="BTC")
    args = parser.parse_args()

    live_dir = os.path.join(args.workspace, "live")
    state_dir = os.path.join(live_dir, "state")
    config_path = os.path.join(live_dir, "config.json")

    try:
        with open(config_path) as f:
            config = json.load(f)
    except Exception:
        config = {}

    scanner_cfg = config.get("scanner", {})
    tolerance_pct = scanner_cfg.get("liquidity_pool_tolerance_pct", 0.15) / 100.0
    min_pool_candles = scanner_cfg.get("min_pool_candles", 2)
    sweep_lookback = scanner_cfg.get("sweep_lookback_candles", 5)
    bos_lookback = scanner_cfg.get("bos_swing_lookback", 10)
    proximity_pct = scanner_cfg.get("proximity_pct", 0.3) / 100.0
    api_url = config.get("data_api", API_URL)
    coin = config.get("coin", args.coin)

    # Obtener precio
    price = args.price
    if price is None:
        try:
            price = get_price(coin, api_url)
        except Exception as e:
            print(json.dumps({"score": 0, "message": f"ERROR precio: {e}", "patterns": []}))
            return

    # Cargar velas 5M
    candles = load_candles(state_dir, "5M")
    if len(candles) < 15:
        print(json.dumps({"score": 0, "message": "Sin candles_5M.json o muy pocas velas", "patterns": []}))
        return

    patterns = []
    best_score = 0
    best_message = "Sin patrones relevantes en 5M"

    # 1. Detectar piscinas de liquidez
    pools = find_liquidity_pools(
        candles,
        tolerance_pct=tolerance_pct,
        min_count=min_pool_candles,
        lookback=30,
    )

    # 2. Detectar sweeps recientes
    sweeps = detect_sweep(candles, pools, sweep_lookback=sweep_lookback)
    for sw in sweeps:
        ptype = sw["pool"]["type"]
        level = sw["pool"]["level"]
        direction = sw["direction"]
        same = sw.get("same_candle", False)
        msg = (
            f"SWEEP {'EQL' if ptype == 'EQL' else 'EQH'} @ {level:.0f} → "
            f"potential {direction.upper()} "
            f"({'misma vela' if same else 'vela siguiente'})"
        )
        patterns.append({"type": "sweep", "direction": direction, "level": level, "message": msg})
        if best_score < 2:
            best_score = 2
            best_message = msg

    # 3. Detectar BOS reciente
    bos_list = detect_bos(candles, swing_lookback=bos_lookback)
    for bos in bos_list:
        msg = (
            f"BOS {bos['type'].upper()} @ {bos['level']:.0f} "
            f"(close={bos['close']:.0f})"
        )
        patterns.append({"type": "bos", "bos_type": bos["type"], "level": bos["level"], "message": msg})
        if best_score < 2:
            best_score = 2
            best_message = msg

    # 4. Piscinas próximas al precio (score=1 si no hay sweep/BOS)
    if best_score < 2:
        close_pools = proximity_to_pools(price, pools, proximity_pct=proximity_pct)
        for cp in close_pools:
            msg = (
                f"Precio a {cp['distance_pct']:.2f}% de {cp['type']} @ {cp['level']:.0f} "
                f"(x{cp['count']} velas)"
            )
            patterns.append({"type": "pool_proximity", "pool_type": cp["type"], "level": cp["level"], "message": msg})
            if best_score < 1:
                best_score = 1
                best_message = msg

    print(json.dumps({"score": best_score, "message": best_message, "patterns": patterns}))


if __name__ == "__main__":
    main()
