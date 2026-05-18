# Trading Agent v2

An autonomous AI trading agent built on Claude. It monitors the BTC/USDC perpetual market on Hyperliquid, identifies high-probability setups using ICT/SMC methodology, and manages risk through a structured compounding system — all without human intervention during active sessions.

> **Status:** Paper trading (simulated). Live deployment pending validation.

---

## How it works

The agent runs as a background daemon that wakes up every 30 seconds. During the NY session (13:00–16:00 UTC), it fetches live candle data, analyzes market structure, and decides whether to enter a trade. The decision logic is handled entirely by Claude — no rule-based checklist, just market judgment guided by a well-defined operational model.

```
[monitor.py daemon — loop every 30s]
        │
        ├─ Session start (13:00 UTC)
        │     └─ Fetch 15M + 5M candles → Claude analyzes context
        │         → Marks key levels, sets bias, configures heartbeat
        │
        ├─ Heartbeat (every 5 min during session)
        │     └─ Fetch latest 5M candles → Claude scans for setups
        │         → If setup found: calculate SL/TP, log position
        │         → If position open: monitor TP/SL hit
        │
        └─ Session end (16:00 UTC)
              └─ Close open positions, log daily summary
```

---

## Setup archetypes

Claude recognizes three trade setups. Entry requires at least 2 confluences from the list below each archetype.

### A — Sweep Reversal *(highest priority)*
Price sweeps an obvious liquidity pool (equal highs/lows, PDH/PDL, session high/low) with a wick beyond the level, then recovers. Entry in direction of recovery.

**Confluences:** aligned 15M trend · OB or FVG at the level · NY open timing (13:30–14:30)

### B — First Retest Post-BOS
A clean break of structure (BOS) in 5M or 15M, followed by the first pullback to the broken level (now support/resistance). Entry in direction of the BOS.

**Confluences:** FVG at the BOS zone · 15M BOS stronger than 5M · mid-session timing (14:00–15:30)

### C — Trend Continuation
An obvious 15M trend (3+ clear swings) with a clean pullback to a structural level. Entry in trend direction.

**Confluences:** FVG or OB at pullback level · pullback < 30% of last swing

---

## Risk management

Two-layer system: **tier escalation** (long-term compounding) + **Paroli** (intra-session doubling on wins).

### Tier escalation

Risk per trade is fixed to the floor of the current tier — not a percentage of current balance.

| Tier | Floor ($) | Unlock at ($) | Risk/trade |
|------|-----------|---------------|------------|
| 0 | 50 | — | $5 |
| 1 | 100 | 120 | $10 |
| 2 | 200 | 240 | $20 |
| 3 | 400 | 480 | $40 |
| 4 | 800 | 960 | $80 |

### Paroli (per session)

After a win, risk doubles for the next trade. After WIN→WIN, the session ends. A loss resets Paroli to base.

```
Trade 1: $10 risk
  WIN → Trade 2: $20 risk
    WIN → session done (+$30 net)
    LOSS → net -$10, reset
  LOSS → net -$10, reset
```

At 70% WR: EV = +$11.7/session vs +$4 with flat sizing → **2.9× better expectancy**

---

## Entry rules (hard stops)

No trade if any of the following:
- High-impact macro news within 30 minutes (FOMC, CPI, NFP)
- Position already open
- WIN→WIN already completed this session
- Balance at tier floor (skip trading until next day)
- Setup is not obvious — if there's doubt, there's no trade

---

## Project structure

```
trading-agent-v2/
├── Architecture.md         # System design and operational flow
├── MODEL.md                # Claude's decision model per archetype
├── live/
│   ├── config.json         # Session windows, tier config, scanner params
│   ├── fetch_data.py       # Initial candle fetch at session start
│   └── scripts/
│       ├── monitor.py      # Main daemon — orchestrates everything
│       ├── scanner.py      # Candle scanner, passes data to Claude
│       ├── fetch_live.py   # Live candle fetcher (heartbeat)
│       └── wake_claude.py  # Claude CLI invocation wrapper
└── scripts/
    └── fetch_data.py       # Standalone data fetcher
```

`live/state/` (gitignored) — runtime files: candles, position, risk state, session logs.

---

## Tech stack

| Layer | Technology |
|-------|------------|
| AI agent | Claude Sonnet 4.6 via Claude Code CLI |
| Market data | Hyperliquid REST API (no auth required for public data) |
| Language | Python 3.x |
| Execution | Paper trading (simulated state in JSON/Markdown files) |
| Daemon | `monitor.py` — polling loop, no framework |

---

## Running locally

```bash
# Start the daemon (paper trading mode)
python live/scripts/monitor.py

# Manual candle fetch
python live/fetch_data.py
```

Requires: Python 3.10+, Claude Code CLI installed and authenticated.

---

## Design philosophy

The core insight behind this agent: **the strategy logic should be in the model's judgment, not in code**. The Python layer handles scheduling, data fetching, and state persistence. Claude handles the actual trading decisions — pattern recognition, confluence evaluation, contextual judgment. This separation makes the system easier to iterate on: changing the strategy means updating `MODEL.md`, not rewriting control flow.
