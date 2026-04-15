# UI-Bot Integration Guide

## Overview

The dashboard and trading bot communicate through a shared JSON state file (`data/bot_state.json`). This allows:
- **Bot → UI**: Live market data, HMM predictions, trading signals, portfolio state
- **UI → Bot**: Configuration changes, trading controls, strategy settings

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    data/bot_state.json                          │
│                    (Shared State File)                          │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌─────────────────┐              ┌─────────────────┐          │
│  │   Trading Bot   │◄────────────►│   Dashboard     │          │
│  │                 │   Read/Write │                 │          │
│  │ - Fetches data  │              │ - Displays data │          │
│  │ - Runs HMM      │              │ - Sends config  │          │
│  │ - Executes      │              │ - Controls bot  │          │
│  └─────────────────┘              └─────────────────┘          │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## State File Structure

```json
{
  "bot_status": {
    "is_running": true,
    "last_update": "2026-04-12T16:00:00",
    "mode": "paper",
    "state": "running"
  },
  "config": {
    "trading_pair": "BTCUSD",
    "strategy": "hmm_regime",
    "max_position_size_usd": 10000,
    "max_risk_per_trade_pct": 1.0,
    "trading_enabled": true,
    "trading_hours": {
      "enabled": true,
      "start_hour": 8,
      "end_hour": 17,
      "timezone": "EST"
    }
  },
  "market_data": {
    "timestamp": "2026-04-12T16:00:00",
    "price": 43250.00,
    "price_change_24h": 1250.50,
    "volume_24h": 15000000,
    "high_24h": 43500.00,
    "low_24h": 42000.00
  },
  "hmm_predictions": {
    "timestamp": "2026-04-12T16:00:00",
    "current_regime": "bullish",
    "regime_probabilities": {
      "bullish": 0.65,
      "neutral": 0.25,
      "bearish": 0.10
    },
    "scenarios": [
      {"name": "Uptrend Continuation", "probability": 0.65, "direction": "up"},
      {"name": "Sideways Consolidation", "probability": 0.25, "direction": "sideways"},
      {"name": "Reversal", "probability": 0.10, "direction": "down"}
    ],
    "confidence": 0.72
  },
  "signals": {
    "last_signal": {
      "timestamp": "2026-04-12T15:55:00",
      "type": "buy",
      "confidence": 0.75,
      "pair": "BTCUSD",
      "reasoning": "Uptrend Continuation (65% prob)"
    },
    "signal_history": []
  },
  "portfolio": {
    "total_value_usd": 10500.00,
    "buying_power": 8000.00,
    "positions": [],
    "unrealized_pnl": 150.00,
    "realized_pnl": 350.00
  },
  "performance": {
    "total_return": 0.05,
    "daily_pnl": 150.00,
    "weekly_pnl": 500.00,
    "win_rate": 0.62,
    "total_trades": 24,
    "sharpe_ratio": 1.85,
    "max_drawdown": 0.08
  }
}
```

---

## How It Works

### Bot Writes to State File

1. **Market Data** - After fetching from Kraken API
2. **HMM Predictions** - After regime analysis
3. **Trading Signals** - After signal generation
4. **Portfolio** - After trade execution
5. **Bot Status** - On state changes

### Dashboard Reads from State File

1. **Auto-refresh** - Every 5 seconds (when enabled)
2. **Displays** - Market data, predictions, signals, portfolio
3. **User Actions** - Updates configuration via state file

---

## Trading Hours Feature

### Configuration

```json
{
  "trading_hours": {
    "enabled": true,
    "start_hour": 8,
    "end_hour": 17,
    "timezone": "EST"
  }
}
```

### Behavior

- **Enabled**: Bot only trades within the specified time window
- **Disabled**: Bot trades 24/7 (if other conditions met)
- **Outside Hours**: Bot fetches data but does NOT execute trades

### Example: 8AM - 5PM EST

```
Trading Window: 08:00 - 17:00 EST
- Before 8AM: Bot runs but skips trading
- 8AM-5PM: Full operation (data + trading)
- After 5PM: Bot runs but skips trading
```

---

## UI Controls

### Start/Stop Bot

The dashboard can request the bot to start/stop by updating `trading_enabled` in the config. The bot checks this value each cycle.

### Change Trading Pair

Update `config.trading_pair` via UI. Bot picks up the change on next cycle.

### Adjust Risk Parameters

Update `max_position_size_usd`, `max_risk_per_trade_pct` via UI. Bot applies immediately.

---

## Files Modified/Created

| File | Purpose |
|------|---------|
| `src/utils/state_manager.py` | Manages shared JSON state |
| `src/utils/kraken_public_api.py` | Public Kraken API (no auth) |
| `src/utils/trading_scheduler.py` | Trading hours logic |
| `src/dashboard/dashboard.py` | Updated with live data |
| `src/bot.py` | Integrated state manager & scheduler |

---

## Running the System

### 1. Start the Trading Bot

```bash
docker-compose up -d trading-bot
```

### 2. Open the Dashboard

```
http://localhost:8501
```

### 3. Configure Trading Hours

In the Settings tab:
1. Enable "Trading Hours Restriction"
2. Set Start Hour: 8
3. Set End Hour: 17
4. Select Timezone: EST
5. Click "Save Settings"

---

## Troubleshooting

### Dashboard Not Showing Data

```bash
# Check if bot is running
docker-compose logs trading-bot | grep "Fetched data"

# Verify state file exists
docker-compose exec trading-bot ls -la data/
```

### Configuration Not Saving

```bash
# Check file permissions
docker-compose exec dashboard ls -la data/

# Check state file content
docker-compose exec dashboard cat data/bot_state.json
```

---

## Security Notes

1. State file contains no sensitive data (API keys stay in environment)
2. Dashboard is only accessible locally (localhost:8501)
3. Trading hours prevent unwanted trades outside business hours
