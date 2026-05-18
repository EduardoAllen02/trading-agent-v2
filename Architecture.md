# Trading Agent v2.0 — Arquitectura del Sistema

## Principios

Este sistema reemplaza completamente al v1. Los principios anteriores (3 capas obligatorias, sesión London, modelo checklist, ratio 1:2 objetivo) quedan **descartados**.

El nuevo sistema se basa en tres pilares:
1. **Alta frecuencia de wins** — setups predecibles y obvios en 5M durante NY, ratio 1:1/1:1.5
2. **Sin checklist rígida** — Claude analiza el mercado libremente con ICT/SMC, decide si hay un setup obvio
3. **Compounding agresivo pero estructurado** — sistema de escalones + Paroli de sesión

---

## Instrumento y Exchange

- **Activo:** BTC perpetuo en Hyperliquid (BTC-USDC)
- **Exchange:** Hyperliquid (`https://api.hyperliquid.xyz/info`)
- **Modo actual:** Paper trading (simulado en `live/state/position.json`)
- **Capital inicial:** $146 USD simulados

---

## Sesión: Solo NY

| Ventana | UTC | Propósito |
|---------|-----|-----------|
| Pre-sesión | 13:00–13:30 | Análisis de contexto, marcar niveles, configurar heartbeat |
| Sesión activa | 13:30–16:00 | Zona de entrada. Máx 3 setups evaluados |
| Post-sesión | 16:00 | Cierre si hay posición abierta, log del día |

**Fuera de este horario:** sin nuevas entradas, sin análisis.

---

## Estrategia: 3 Arquetipos de Setup en 5M

**Condición base:** Claude analiza el mercado y decide si hay un setup "obvio". No hay checklist. El criterio es: si un trader competente mirando el mismo gráfico lo vería claramente, se entra. Si hay duda, se pasa.

**Confluencias posibles** (se requieren mínimo 2 para entrar):
- Piscina de liquidez obvia (equal highs/lows, sesión high/low, PDH/PDL)
- OB o FVG en 5M o 15M en la zona de entrada
- Timing: NY open (13:30-14:30) o mid-session (15:00-16:00)
- Tendencia clara en 15M alineada con la dirección del trade
- Sweep previo de liquidez (wick fuera del nivel + recovery)
- Primera vez que se toca el nivel (zona fresca)

---

### Arquetipo A — Sweep Reversal (prioridad máxima)

El más predecible. Se entra contra el barrido de liquidez.

**Lógica:**
1. Identificar piscina de liquidez obvia en 5M: equal highs (EQH), equal lows (EQL), sesión high/low, PDH/PDL
2. BTC barre esa liquidez: wick que cruza el nivel, o cierre fugaz más allá
3. Recovery inmediata: la siguiente vela cierra de vuelta dentro del rango → rechazo confirmado
4. Entrar en dirección de la recovery

**Ejemplo long:** Tendencia alcista en 15M → igual número de lows cercanos forman EQL → BTC barre esos lows con wick → recovery alcista → LONG

**Gestión:**
- SL: 5-8 puntos más allá del wick del sweep (por debajo si long, por encima si short)
- TP estructural: piscina opuesta más cercana (puede estar a 1:2 o más de distancia)
- **Cierre real:** 1:1 por defecto. Si en 1:1 la vela activa tiene cuerpo fuerte en dirección del trade (poca mecha opuesta), cerrar en 1:1.5

---

### Arquetipo B — Primer Retest Post-BOS (alta probabilidad)

Entrar en la primera vez que el precio regresa al nivel que rompió.

**Lógica:**
1. BOS limpio en 5M o 15M: cierre sobre swing high previo (BOS alcista) o bajo swing low previo (BOS bajista)
2. El impulso que causó el BOS debe ser visible (no un cierre rasante)
3. Pullback al nivel exacto del BOS (primera vez = zona fresca)
4. Entrar en continuación del BOS

**Ejemplo short:** Estructura bajista en 15M → BOS bajista limpio en 5M → precio sube a retestear el nivel del BOS (ahora resistencia) → primera vez que lo toca → SHORT

**Gestión:**
- SL: por encima del nivel del BOS + margen (lo que rompió ya no debe romperse en sentido contrario)
- TP estructural: siguiente swing en dirección del BOS
- **Cierre real:** 1:1 por defecto. 1:1.5 si el impulso del BOS fue fuerte y el retest fue limpio (wick preciso, no penetración)

---

### Arquetipo C — Continuación en Tendencia Obvia

Solo si la tendencia en 15M es inequívoca.

**Lógica:**
1. Tendencia clara en 15M: secuencia obvia de HH/HL (alcista) o LH/LL (bajista)
2. Pullback en 5M a un nivel estructural: swing high previo convertido en soporte, o FVG sin mitigar, o OB de 5M
3. Primera vela de rechazo/recuperación desde ese nivel
4. Entrar en continuación de la tendencia

**Gestión:**
- SL: bajo el nivel de soporte con margen
- TP estructural: siguiente swing high/low en dirección de tendencia
- **Cierre real:** 1:1 por defecto. 1:1.5 solo si la tendencia es muy fuerte y no hay obstáculos estructurales visibles antes del target

---

### Regla de cierre (aplica a los 3 arquetipos)

El target estructural (TP estructural) valida que hay dirección y espacio disponible. **No es el cierre obligatorio.**

```
En el momento en que precio llega a 1:1 (distancia recorrida = distancia SL):
  → Si vela activa en 5M tiene cuerpo fuerte en dirección del trade (>60% cuerpo, mecha opuesta <20%):
      Cerrar en 1:1.5
  → En cualquier otro caso:
      Cerrar en 1:1

Nunca extender más allá de 1:1.5 en este sistema.
Si el precio sigue yendo, hay que soltar. Habrá otro setup.
```

---

## Condiciones absolutas de NO entrada

Estas son las únicas reglas obligatorias:

1. **Noticias macro en ≤30 min:** FOMC, CPI, NFP, decisiones de tasas, cualquier evento de alta volatilidad programado
2. **Posición ya abierta:** Una sola posición simultánea, sin excepción
3. **Paroli completado en sesión:** Si ya se completó WIN→WIN en la sesión, no más trades
4. **Drawdown de escalón:** Si el balance cayó al piso del escalón actual → no entrar hasta el día siguiente
5. **Setup no obvio:** Si hay duda sobre si es un setup válido, no se entra. La duda es una señal.

---

## Gestión de Capital: Sistema de Escalones

El riesgo por trade es fijo dentro de cada escalón. No cambia con cada trade individual (no es porcentaje del balance actual sino del piso del escalón).

| Escalón | Piso ($) | Desbloqueo ($) | Riesgo por trade | Buffer (trades antes de bajar) |
|---------|----------|----------------|------------------|-------------------------------|
| 0 | 50 | — | $5 | Modo supervivencia |
| 1 | 100 | — | $10 | Variable según posición |
| 2 | 200 | 240 | $20 | ≥2 trades |
| 3 | 400 | 480 | $40 | ≥2 trades |
| 4 | 800 | 960 | $80 | ≥2 trades |

**Estado inicial:** Balance $146, Escalón 1, riesgo $10.

**Subir de escalón:**
- Balance supera el nivel de desbloqueo del escalón siguiente (piso × 1.2)
- El cambio aplica desde la próxima sesión, no en medio de una sesión

**Bajar de escalón:**
- Balance cae al piso del escalón actual
- Riesgo baja al del escalón anterior
- No entrar trades ese mismo día → retomar al día siguiente

**¿Por qué piso × 1.2 para desbloquear?**
Protege contra falsos avances. Si el balance llega a $240, hay $40 de colchón antes de volver al escalón 1. Esto da 2 trades de margen en escalón 2 antes de bajar.

---

## Paroli de Sesión

Dentro de cada sesión, el riesgo se dobla tras una primera win:

```
Trade 1: riesgo = base_escalón (ej. $10)
  → WIN (+$10):
      paroli_state = FIRST_WIN
      Trade 2: riesgo = 2 × base ($20)
        → WIN (+$20): sesión terminada (WIN→WIN completado), resetear, profit $30
        → LOSS (-$20): net sesión = -$10, resetear paroli_state = NONE
  → LOSS (-$10): paroli_state = NONE, próximo trade = base
```

**El Paroli solo corre una vez por sesión.** Después de WIN→WIN o después de una pérdida que resetea, si queda tiempo de sesión, los trades restantes son a riesgo base (sin Paroli).

**Matemáticas con WR 70%:**
- P(WIN→WIN) = 49% → ganancia $30
- P(WIN→LOSS) = 21% → ganancia neta $0 (break even)
- P(LOSS primera) = 30% → pérdida $10
- EV por ronda = +$11.7 vs +$4 con tamaño fijo → **2.9x mejor expectativa**

---

## Flujo de Operación por Sesión

```
13:00 UTC — SESSION START (trigger automático del monitor)
  1. Fetch candles_15M (últimas 4h) y candles_5M (últimas 2h)
  2. Leer risk_state.md → escalon_actual, balance, paroli_state
  3. Analizar 15M: ¿tendencia? (HH/HL = alcista, LH/LL = bajista, mixto = neutral)
  4. Identificar piscinas de liquidez obvias (equal highs/lows en 5M/15M)
  5. Marcar: HOD/LOD del día anterior, Asia session high/low (aprox 00:00-08:00 UTC)
  6. Escribir market_state.md: bias_15m, key_levels, watching
  7. Configurar heartbeat 5min en alerts.json

13:30–16:00 UTC — HEARTBEAT cada 5 min
  1. Fetch candles_5M última hora
  2. ¿Hay Arquetipo A, B, o C presente? ¿Al menos 2 confluencias?
  3. Si sí Y paroli permite entrada Y session_trades < 3:
     → Calcular SL, TP_structural, TP_real (1:1 o 1:1.5 según criterio)
     → risk_usd = base_escalon si paroli_state=NONE, 2×base si paroli_state=FIRST_WIN
     → Registrar en position.json
     → Actualizar session_log.md
  4. Si hay posición abierta: monitorear

TP_HIT (trigger del monitor)
  1. Monitor ya cerró position.json y trade_history.md
  2. Actualizar risk_state.md con el resultado
  3. Si paroli_state=NONE → cambiar a FIRST_WIN
  4. Si paroli_state=FIRST_WIN → WIN→WIN completado, sesión terminada, desactivar heartbeat
  5. Evaluar cambio de escalon si aplica

SL_HIT (trigger del monitor)
  1. Monitor ya cerró position.json
  2. Resetear paroli_state = NONE en risk_state.md
  3. Reducir balance, verificar si cayó al piso del escalon
  4. Si cayó al piso: bajar escalon, anotar "no entrar mañana"

16:00 UTC — FIN DE SESIÓN
  1. Si hay posición abierta: evaluar precio vs TP_real — si está a <20% de TP_real, mantener; si no, cerrar
  2. Desactivar heartbeat
  3. Anotar resumen del día en session_log.md
```

---

## Tecnología

- **Exchange API:** Hyperliquid (`https://api.hyperliquid.xyz/info`)
- **Lenguaje:** Python 3.x (scripts de backend)
- **Agente:** Claude Code CLI (`claude --dangerously-skip-permissions`)
- **Modelos:** Claude Sonnet 4.6 (análisis de sesión)
- **Estado:** Archivos Markdown y JSON en `live/state/`
- **Daemon:** `live/scripts/monitor.py` (loop cada 30s)
- **Modo actual:** Paper trading (simulado)

---

## Diferencias con v1

| Aspecto | v1 | v2 |
|---------|----|----|
| Sesiones | London + NY | Solo NY |
| Modelo | 3 capas obligatorias (4H bias, 1H zona, 15M trigger) | 3 arquetipos + criterio de "setup obvio" |
| Ratio objetivo | 1:1.5–1:2+ | 1:1 por defecto, 1:1.5 si momentum |
| Target | TP estructural = cierre | TP estructural = validador de dirección, cierre es 1:1/1:1.5 |
| Riesgo | % del capital (1–2%) | Fijo por escalón (10% del piso) |
| Compounding | Fases lentas | Paroli sesión + escalones |
| Checklist | 10 condiciones obligatorias | Ninguna — criterio de "setup obvio" |
