# MODEL.md — Modelo Operacional v1.0

Versión: 1.0  
Fecha: 2026-04-26  
Estado: Nuevo — sin trades registrados aún

Este documento es el modelo operacional. Describe cómo Claude identifica y ejecuta cada arquetipo de setup. A diferencia del v1, no hay checklist de pasos obligatorios — hay criterios de juicio.

---

## Principio de operación

**Pregunta clave antes de entrar:** "¿Un trader competente mirando este gráfico entraría sin dudarlo?"

Si la respuesta es sí → entrar.  
Si hay que convencerse → no entrar.

La rigidez viene del *sistema de riesgo*, no del modelo. El modelo es flexible. El riesgo ($10, $20 según escalón y Paroli) es fijo e inamovible.

---

## Timeframes

| Timeframe | Uso |
|-----------|-----|
| 15M | Contexto: tendencia, BOS, niveles estructurales macro de sesión |
| 5M | Operacional: entrada, piscinas de liquidez, sweeps, BOS locales |

No se usa 4H ni 1H para entrada en el v2. El análisis de sesión es intradía puro.

---

## Cómo identificar cada arquetipo

### A — Sweep Reversal

**Señales en 5M:**
- Dos o más highs/lows consecutivos en el mismo nivel (±0.1%): Equal Highs (EQH) o Equal Lows (EQL)
- O un nivel obvio: máximo/mínimo de la sesión de Asia, PDH (Previous Day High), PDL (Previous Day Low)
- El precio barre esa liquidez con un wick que cruza el nivel y luego la vela cierra de vuelta adentro
- O bien dos velas: una rompe el nivel y la siguiente lo recupera con cuerpo fuerte

**¿Cómo se ve en el gráfico?**
- Se ven dos o tres lows al mismo nivel (EQL) → precio cae, hace wick por debajo → recupera → LONG
- O un high reciente obvio → precio sube, hace wick por encima → cae rápido → SHORT

**Cálculo de SL:**
- Para LONG: 5-8 puntos por debajo del wick más bajo del sweep
- Para SHORT: 5-8 puntos por encima del wick más alto del sweep
- Regla: el SL nunca debe ser mayor a $150 en BTC (distancia). Si la zona requiere más margen, el setup es demasiado amplio.

**Cálculo de TP:**
- TP estructural: el nivel de liquidez opuesto más cercano (EQH si long, EQL si short, o siguiente swing high/low obvio en 5M)
- Verificar que TP estructural esté al menos a 1:1 de distancia (si el TP estructural da menos de 1:1, el setup no tiene espacio)
- TP real (cierre): 1:1 por defecto, evaluar 1:1.5 al llegar

**Confluencias que mejoran el setup:**
- Tendencia 15M alineada (el sweep va contra la tendencia, la recovery la reanuda)
- Zona de OB o FVG en 5M coincide con el nivel de la piscina
- Timing: dentro de los primeros 60 min de NY (13:30-14:30 UTC) → los sweeps de apertura son los más predecibles

---

### B — Primer Retest Post-BOS

**Señales en 5M o 15M:**
- Swing high previo identificable → precio cierra por encima con impulso claro → BOS alcista
- Swing low previo identificable → precio cierra por debajo → BOS bajista
- "Impulso claro" = cuerpo de vela grande, no solo wick; el precio no vuelve a cerrar dentro del swing antes de continuar

**¿Cómo se ve?**
- Hay un swing high marcado en 5M → precio sube, cierra sobre ese nivel con vela grande → baja a testear el nivel (ahora soporte) → primera vez que lo toca → LONG
- O swing low en 15M roto a la baja → precio sube a retestear esa zona (ahora resistencia) → primera vez → SHORT

**Primera vez = zona fresca:** Si el precio ya tocó ese nivel y rebotó antes, el setup pierde fuerza. No entrar en retests 2+.

**Cálculo de SL:**
- Por debajo del nivel del BOS si LONG (el nivel no debe ser roto en dirección contraria)
- Por encima si SHORT
- Margen: 3-5 puntos más allá del nivel

**Cálculo de TP:**
- TP estructural: el siguiente swing relevante en dirección del BOS
- TP real: 1:1 por defecto, 1:1.5 si el BOS fue fuerte y el retest fue de wick limpio (precio tocó el nivel y rebotó sin penetrarlo)

**Confluencias:**
- FVG en 5M justo en la zona del BOS (el gap sin llenar actúa como imán del precio)
- BOS en 15M es más fuerte que solo en 5M
- Timing: 14:00-15:30 UTC suele tener los retests más limpios de NY

---

### C — Continuación en Tendencia Obvia

**Señales en 15M:**
- Al menos 3 swings en la misma dirección: HH1, HL1, HH2, HL2 (alcista) o LH1, LL1, LH2, LL2 (bajista)
- Los swings son visibles sin necesidad de buscarlos — si hay que convencerse de que hay tendencia, no hay

**En 5M:**
- Pullback a un nivel que fue soporte o resistencia (swing high previo ahora soporte, o OB de 5M)
- Primera vela de rechazo: wick en el nivel, cierre lejos

**Cálculo de SL:**
- Por debajo del mínimo del pullback (para LONG) o encima del máximo (para SHORT)
- Si el pullback es profundo (>50% del último swing), la tendencia puede estar terminando — no entrar

**Cálculo de TP:**
- TP estructural: siguiente HH o LL proyectado de la tendencia
- TP real: 1:1, o 1:1.5 si la tendencia es muy limpia y el pullback fue mínimo (<30% del swing)

**Confluencias:**
- El nivel de soporte coincide con FVG o OB de 5M
- Timing: cualquier parte de la sesión NY sirve, pero evitar los últimos 30 min (15:30-16:00) porque la tendencia puede revertir al cierre de NY

---

## Regla de cierre — criterio exacto para 1:1 vs 1:1.5

Al llegar precio a exactamente 1:1 de distancia del SL, evaluar la vela **activa** en ese momento:

```
¿La vela activa tiene cuerpo >60% de su rango total Y mecha en dirección contraria <20%?
  → SÍ: cerrar en 1:1.5
  → NO: cerrar en 1:1 (vela con indecisión, cuerpo pequeño, o mecha grande contraria)
```

**Ejemplos:**
- Vela alcista: cuerpo sube 30 puntos, mecha inferior de 5 puntos → cuerpo = 30/35 = 86% del rango → momentum fuerte → 1:1.5
- Vela alcista: cuerpo sube 10 puntos, mecha superior de 20 puntos → cuerpo = 10/30 = 33% → indecisión → cerrar en 1:1

**Importancia:** Esta regla elimina la subjetividad del cierre. No es "parece que va a seguir", es una condición medible en la vela activa.

---

## Gestión de riesgo por trade

| Campo | Valor |
|-------|-------|
| Risk USD | `live/state/risk_state.md` → `risk_usd_actual` |
| SL | Nivel estructural calculado por arquetipo |
| TP real | 1:1 o 1:1.5 (regla de vela activa) |
| TP estructural | Solo para validar espacio disponible |
| Max trades/sesión | 3 evaluados, pero WIN→WIN termina la sesión |
| Posiciones simultáneas | 1 |

---

## Estado del modelo (historial de hipótesis)

_Vacío — modelo nuevo sin datos_

| Hipótesis | Observaciones | Estado |
|-----------|---------------|--------|
| — | — | — |

A medida que se acumulen trades, registrar aquí los patrones emergentes (como H5 en v1).

---

## Trade History

_Sin trades registrados aún_

Ver `logs/trade_history.md` para el historial completo cuando empiece el paper trading.
