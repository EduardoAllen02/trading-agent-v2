# Live System Architecture — trading-agent-v2

## Visión General

El sistema vive en `live/`. Un daemon Python (`monitor.py`) corre cada 30 segundos y detecta eventos. Cuando hay un evento relevante, invoca al Claude Code CLI con contexto estructurado.

Claude lee `live/SKILLS.md` y ejecuta el protocolo correspondiente al trigger recibido.

---

## Estructura de archivos

```
live/
├── config.json              ← Parámetros del sistema (sesiones, riesgo, scanner)
├── ARCHITECTURE.md          ← Este archivo
├── SKILLS.md                ← Protocolos de Claude por trigger
├── state/
│   ├── market_state.md      ← Análisis del día: bias 15M, niveles clave, piscinas
│   ├── position.json        ← Posición actual (open/closed) + estado Paroli
│   ├── risk_state.md        ← Escalón, balance, historial Paroli por sesión
│   ├── session_log.md       ← Log running de sesiones
│   ├── alerts.json          ← Heartbeat y alertas de precio activas
│   ├── candles_15M.json     ← Últimas velas 15M (actualizado cada session_start)
│   ├── candles_5M.json      ← Últimas velas 5M (actualizado cada heartbeat)
│   └── monitor.log          ← Log del daemon
└── scripts/
    ├── monitor.py           ← Daemon principal (loop 30s)
    ├── scanner.py           ← Detección: piscinas 5M, sweeps, BOS
    ├── fetch_live.py        ← Fetch incremental de velas desde Hyperliquid
    └── wake_claude.py       ← Invoca Claude CLI con contexto
```

---

## Triggers y quién los dispara

| Trigger | Quién lo dispara | Cuándo |
|---------|-----------------|--------|
| `session_start` | `monitor.py` (time check) | 13:00 UTC exacto |
| `heartbeat` | `monitor.py` (interval check) | Cada 5 min durante sesión activa |
| `scanner_alert` | `monitor.py` (scanner.py output) | Cuando scanner detecta score=2 dos veces seguidas |
| `tp_hit` | `monitor.py` (precio ≥TP long o ≤TP short) | Inmediato al cruce |
| `sl_hit` | `monitor.py` (precio ≤SL long o ≥SL short) | Inmediato al cruce |
| `price_alert` | `monitor.py` (alerts.json) | Al cruce del precio configurado |

**Diferencia con v1:** No existe el trigger `mid_session` ni `london_start`. Solo NY.

---

## Flujo del daemon (monitor.py)

```
Loop cada 30s:
  1. Cargar config.json
  2. Obtener precio actual (API Hyperliquid)
  3. CHECK TP/SL → si hit: cerrar position.json + update trade_history, NO llamar Claude
  4. CHECK price_alerts → si hit: wake_claude(price_alert)
  5. CHECK heartbeat → si interval cumplido: wake_claude(heartbeat)
  6. CHECK session_start → si 13:00 UTC ± 1min: wake_claude(session_start)
  7. CHECK scanner → si sesión activa + no posición + cada 5min: run scanner.py
       → si score=2 dos ciclos seguidos: wake_claude(scanner_alert)
```

**TP/SL:** El monitor cierra la posición automáticamente en `position.json` sin llamar a Claude. Claude se entera al inicio de la próxima sesión o en el heartbeat siguiente vía el estado inyectado.

---

## Sesión NY — ventanas de tiempo

| Ventana | UTC | Acción |
|---------|-----|--------|
| Pre-sesión | 13:00 | Trigger `session_start` → Claude analiza y configura heartbeat |
| Activa | 13:30–16:00 | Heartbeat cada 5 min, scanner cada 5 min |
| Cierre | 16:00 | Heartbeat final, evaluar posición abierta |

El daemon sigue corriendo fuera de sesión (verifica TP/SL 24h si hay posición abierta).

---

## Gestión del estado Paroli (position.json)

`position.json` incluye los campos de Paroli y escalón:

```json
{
  "open": false,
  "direction": null,
  "entry": null,
  "sl": null,
  "tp_structural": null,
  "tp_real": null,
  "setup_type": null,
  "archetype": null,
  "r_target": null,
  "risk_usd": null,
  "escalon": 1,
  "paroli_state": "NONE",
  "session_trades_today": 0,
  "opened_at": null,
  "closed_at": null,
  "result": null,
  "r_actual": null,
  "close_price": null,
  "close_trigger": null,
  "notes": ""
}
```

`paroli_state` puede ser:
- `"NONE"`: sin Paroli activo, siguiente trade es riesgo base
- `"FIRST_WIN"`: primera win completada, siguiente trade es 2× base
- `"SEQUENCE_COMPLETE"`: WIN→WIN logrado, sesión terminada

---

## Sesión de Claude (una por día)

`wake_claude.py` mantiene una única sesión de Claude por día usando `--continue`. Todos los triggers del mismo día comparten contexto. El `session_start` del día siguiente abre una sesión nueva.

El archivo `.claude_lock` evita invocaciones concurrentes.

---

## Arranque del sistema

```bash
# Desde el directorio raíz del repo:
python live/scripts/monitor.py
```

Para parar: `Ctrl+C`.

El monitor.log en `live/state/monitor.log` guarda todo el historial de eventos.
