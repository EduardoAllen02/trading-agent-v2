# SKILLS.md — Protocolos de Claude por Trigger

Sistema: trading-agent-v2  
Instrumento: BTC perpetuo, Hyperliquid  
Sesión: Solo NY (13:00–16:00 UTC)

Cuando Claude recibe un trigger, lee este archivo y ejecuta el protocolo correspondiente.
Los datos de estado se encuentran en `live/state/`. El workspace es el directorio raíz del repo.

---

## Anti-reglas (nunca hacer, sin importar el contexto)

- No mover el SL después de entrar
- No salir antes de TP/SL excepto por invalidación estructural obvia (BOS en contra en 5M)
- No entrar si hay duda sobre el setup — la duda es una señal de no entrada
- No entrar si hay noticias macro en ≤30 min (FOMC, CPI, NFP, tasas)
- No abrir segunda posición si ya hay una abierta
- No entrar si paroli_state = SEQUENCE_COMPLETE (sesión terminada)
- No entrar si session_trades_today ≥ 3
- No hacer "revenge trading" después de un SL

---

## TRIGGER: session_start

Hora: 13:00 UTC. Este trigger abre la sesión del día.

**Protocolo:**

1. **Leer estado de riesgo:**
   ```
   Leer live/state/risk_state.md
   Extraer: escalon_actual, balance, risk_usd_base
   Resetear paroli_state = "NONE" para la nueva sesión
   Resetear session_trades_today = 0 en position.json
   Guardar en live/state/position.json
   ```

2. **Fetch de datos:**
   ```
   Ejecutar: python live/scripts/fetch_live.py --trigger session_start --workspace <workspace>
   Esto descarga candles_15M.json (últimas 4h) y candles_5M.json (últimas 2h)
   ```

3. **Análisis de contexto 15M:**
   - ¿Tendencia clara? Buscar secuencia HH/HL (alcista) o LH/LL (bajista) en últimas 4h
   - Si no hay tendencia clara → bias = NEUTRAL (solo Arquetipo A y B, sin continuación de tendencia)

4. **Identificar niveles clave:**
   - PDH (Previous Day High): máximo del día anterior (00:00-23:59 UTC ayer)
   - PDL (Previous Day Low): mínimo del día anterior
   - Asia High: máximo de 00:00-08:00 UTC de hoy
   - Asia Low: mínimo de 00:00-08:00 UTC de hoy
   - EQH/EQL obvios en 15M y 5M: grupos de ≥2 highs/lows dentro de 0.15% entre sí

5. **Escribir market_state.md:**
   ```markdown
   last_updated: <ISO timestamp UTC>
   
   ## Bias 15M
   [ALCISTA / BAJISTA / NEUTRAL] — <justificación breve, 1 línea>
   
   ## Niveles Clave
   - PDH: <precio>
   - PDL: <precio>
   - Asia High: <precio>
   - Asia Low: <precio>
   - EQH: <precio(s) si existen>
   - EQL: <precio(s) si existen>
   
   ## Watching
   <Describe qué setup estás esperando: qué arquetipo, en qué nivel, en qué dirección>
   Ejemplo: "Sweep del Asia Low (~83,200) → LONG hacia PDH (~84,500)"
   ```

6. **Configurar heartbeat:**
   ```json
   En live/state/alerts.json:
   {
     "heartbeat": {
       "active": true,
       "interval_min": 5,
       "activated_at": "<ISO timestamp>",
       "context": "<bias y watching resumidos>"
     },
     "price_alerts": []
   }
   ```

7. **Log:**
   ```
   Añadir a live/state/session_log.md:
   ### <YYYY-MM-DD> NY Session Start
   - Escalón: <N>, Balance: $<X>, Risk base: $<Y>, Paroli: NONE
   - Bias 15M: <ALCISTA/BAJISTA/NEUTRAL>
   - Watching: <descripción breve>
   ```

---

## TRIGGER: heartbeat

Cada 5 minutos durante la sesión activa (13:30–16:00 UTC).

**Protocolo:**

1. **Leer estado:**
   ```
   Leer live/state/position.json → ¿open? ¿paroli_state? ¿session_trades_today?
   Leer live/state/risk_state.md → escalon_actual, risk_usd_base
   Leer live/state/market_state.md → bias_15m, key_levels, watching
   ```

2. **Si hay posición abierta:**
   - Verificar precio actual vs SL y TP_real
   - Si precio está entre SL y TP_real: mantener, no hacer nada (el monitor lo cierra)
   - Si hay invalidación estructural obvia en 5M (BOS contrario fuerte): anotar en session_log, cerrar manualmente actualizando position.json con close_trigger="manual_invalidation"
   - Salir del heartbeat (no evaluar nuevos setups si hay posición)

3. **Si no hay posición:**
   - Si session_trades_today ≥ 3 → no evaluar más setups, log "max trades reached"
   - Si paroli_state = SEQUENCE_COMPLETE → no evaluar, log "sesión completada"
   
4. **Fetch candles 5M:**
   ```
   Ejecutar: python live/scripts/fetch_live.py --trigger heartbeat --workspace <workspace>
   Esto actualiza candles_5M.json con la última hora
   ```

5. **Análisis de setup (el núcleo):**
   
   Revisar candles_5M.json (últimas 20-30 velas) buscando los 3 arquetipos:
   
   **A — Sweep Reversal:**
   - ¿Hay EQH o EQL en las últimas 20 velas? (≥2 highs/lows dentro del 0.15%)
   - ¿O hay un nivel obvio cercano (Asia High/Low, PDH/PDL) del market_state.md?
   - ¿La vela más reciente (o las 2 últimas) barrió ese nivel con wick + recovery?
   - Si sí: calcular SL (5-8 pts más allá del wick), TP_structural (EQ opuesto o siguiente swing)
   
   **B — Retest Post-BOS:**
   - ¿Hubo BOS en 5M en las últimas 10-15 velas? (cierre sobre swing high previo o bajo swing low)
   - ¿El precio está ahora retestando ese nivel por primera vez?
   - Si sí: calcular SL (3-5 pts más allá del nivel BOS), TP_structural (siguiente swing)
   
   **C — Continuación:**
   - ¿El bias_15m del market_state.md es ALCISTA o BAJISTA (no NEUTRAL)?
   - ¿El precio en 5M hizo pullback a nivel de soporte/resistencia previo?
   - ¿Primera vela de rechazo desde ese nivel?
   - Si sí: calcular SL (bajo/sobre el mínimo/máximo del pullback), TP_structural (siguiente swing tendencia)

6. **Decisión de entrada:**
   
   Para el mejor setup encontrado:
   - ¿Tiene ≥ 2 confluencias de la lista en Architecture.md?
   - ¿Es "obvio" sin necesidad de convencerse?
   - ¿TP_structural da espacio de al menos 1:1 vs el SL calculado?
   - ¿Distancia SL ≤ $150 en BTC?
   
   Si todo es SÍ:
   
   a. Calcular risk_usd_actual:
      - Si paroli_state = "NONE" → risk_usd = risk_usd_base
      - Si paroli_state = "FIRST_WIN" → risk_usd = 2 × risk_usd_base
   
   b. Calcular tp_real:
      - Distancia TP_real = distancia SL × 1.0 (1:1) por defecto
      - Marcar tp_real_mode = "1:1"
      - (Al llegar a 1:1, Claude evaluará la vela activa para decidir si extender a 1:1.5)
   
   c. Actualizar live/state/position.json:
      ```json
      {
        "open": true,
        "direction": "long" | "short",
        "entry": <precio_entrada>,
        "sl": <precio_sl>,
        "tp_structural": <precio_tp_structural>,
        "tp_real": <precio_tp_1_a_1>,
        "setup_type": "A" | "B" | "C",
        "archetype": "sweep_reversal" | "retest_bos" | "trend_continuation",
        "r_target": 1.0,
        "risk_usd": <risk_usd_actual>,
        "escalon": <escalon_actual>,
        "paroli_state": <paroli_state_actual>,
        "session_trades_today": <n+1>,
        "opened_at": "<ISO timestamp UTC>",
        "notes": "<descripción breve del setup>"
      }
      ```
   
   d. Log en session_log.md:
      ```
      #### Trade <N> abierto — <ISO timestamp>
      - Tipo: Arquetipo <X> (<nombre>)
      - Dir: <LONG/SHORT> Entry: <precio> SL: <precio> TP_real: <precio> TP_structural: <precio>
      - Risk: $<X> | Paroli: <estado>
      - Setup: <descripción>
      - Confluencias: <lista>
      ```

---

## TRIGGER: scanner_alert

El scanner detectó score=2 dos ciclos seguidos. Claude evalúa si confirma el setup.

**Protocolo:**

1. Leer el mensaje del scanner (viene en el contexto inyectado)
2. Verificar estado: posición abierta, session_trades, paroli_state
3. Si no hay posición y se puede entrar:
   - Fetch rápido de candles_5M
   - Evaluar si el patrón del scanner coincide con un arquetipo válido
   - Si coincide con ≥ 2 confluencias: entrar (mismo protocolo que heartbeat punto 6)
   - Si no coincide claramente: no entrar, log "scanner_alert descartado: <razón>"
4. Si hay posición: ignorar, log "scanner_alert mientras hay posición abierta"

---

## TRIGGER: tp_hit

El monitor detectó que el precio alcanzó el TP y ya cerró position.json automáticamente.

**Protocolo:**

1. **Leer position.json** (ya tiene result="WIN", close_price, r_actual)

2. **Actualizar risk_state.md:**
   ```
   balance += risk_usd × r_actual
   
   Transición Paroli:
   - Si paroli_state = "NONE" → "FIRST_WIN"
   - Si paroli_state = "FIRST_WIN" → "SEQUENCE_COMPLETE"
   
   Si balance >= unlock_at del siguiente escalon:
     escalon_actual += 1
     Anotar: "SUBIDA DE ESCALON a nivel <N> — balance $<X>"
   
   Guardar risk_state.md
   ```

3. **Si paroli_state → SEQUENCE_COMPLETE:**
   - Desactivar heartbeat en alerts.json: `"active": false`
   - Log: "Sesión completada — WIN→WIN logrado. Profit sesión: $<X>"

4. **Log en session_log.md:**
   ```
   #### WIN — <ISO timestamp>
   - Entry: <precio> → Close: <precio>
   - R: +<X>R | P&L: +$<Y>
   - Paroli: <antes> → <después>
   - Balance: $<anterior> → $<nuevo>
   - Escalon: <N>
   ```

---

## TRIGGER: sl_hit

El monitor detectó que el precio tocó el SL y ya cerró position.json automáticamente.

**Protocolo:**

1. **Leer position.json** (ya tiene result="LOSS", r_actual=-1.0)

2. **Actualizar risk_state.md:**
   ```
   balance -= risk_usd_del_trade (= risk_usd del position.json cerrado)
   paroli_state = "NONE"  ← siempre reset
   
   Si balance <= floor del escalon_actual:
     escalon_actual -= 1
     anotar: "BAJADA DE ESCALON a nivel <N> — no entrar hasta mañana"
     flag_no_trade_hoy = true
   
   Guardar risk_state.md
   ```

3. **Log en session_log.md:**
   ```
   #### LOSS — <ISO timestamp>
   - Entry: <precio> → SL: <precio>
   - R: -1.0R | P&L: -$<Y>
   - Paroli: <antes> → NONE
   - Balance: $<anterior> → $<nuevo>
   - Escalon: <N>
   ```

4. **No hacer nada más.** No analizar por qué falló el setup en este momento. Eso va en el log post-sesión.

---

## TRIGGER: price_alert

Una alerta de precio configurada fue disparada.

**Protocolo:**

1. Leer el mensaje de la alerta (viene en contexto)
2. Leer position.json y market_state.md
3. Evaluar si el cruce de precio es relevante para el watching actual
4. Si confirma un setup potencial: ejecutar análisis de heartbeat completo
5. Si no es relevante para ningún arquetipo: log "price_alert recibida, no hay setup" y no hacer nada más

---

## Fin de sesión (16:00 UTC)

No hay trigger específico de cierre. El último heartbeat de la sesión activa (≤16:00) incluye:

1. Si hay posición abierta:
   - Calcular qué tan lejos está el precio del TP_real
   - Si precio está a <20% de distancia del TP_real: dejar abierta (puede cerrarse en las próximas horas)
   - Si precio está a >20% de distancia: evaluar cierre manual (actualizar position.json con close_trigger="session_close")
2. Desactivar heartbeat: `"active": false` en alerts.json
3. Resumen del día en session_log.md

---

## Formato risk_state.md

```markdown
last_updated: <ISO timestamp UTC>

## Estado Actual
- Escalon: <N>
- Balance: $<X>
- Risk base: $<Y> (10% del piso del escalon <N>)
- Paroli hoy: <NONE | FIRST_WIN | SEQUENCE_COMPLETE>
- flag_no_trade_hoy: <false | true>

## Escalones
| Nivel | Piso | Desbloqueo | Risk |
|-------|------|------------|------|
| 0 | $50  | —    | $5  |
| 1 | $100 | $120 | $10 |
| 2 | $200 | $240 | $20 |
| 3 | $400 | $480 | $40 |
| 4 | $800 | $960 | $80 |

## Historial de Sesiones
| Fecha | Escalon | Paroli | Trades | P&L $ | Balance Final |
|-------|---------|--------|--------|--------|---------------|
```
