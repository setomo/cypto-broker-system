# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

HMM (Hidden Markov Model) Cryptocurrency Trading Bot - A regime-based trading system that uses probabilistic market state detection to generate trading signals and execute trades via Kraken API.

## Quick Start

```bash
# Start all services (bot + webui)
docker-compose up -d

# Start only the trading bot
docker-compose up -d trading-bot

# Launch the Flask web UI (recommended)
docker-compose up -d webui
# Access at http://localhost:5000

# Run locally (development)
python main.py --mode trade --paper --pair BTCUSD

# Run backtest
python main.py --mode backtest --period 1M --pair BTCUSD
```

## Core Architecture

### Bot-to-UI Communication

The system uses a shared JSON state file (`data/bot_state.json`) for bidirectional communication:

- **Bot → UI**: Market data, HMM predictions, trading signals, portfolio state
- **UI → Bot**: Configuration changes, trading controls, strategy settings

The `StateManager` class (`src/utils/state_manager.py`) handles all state operations with thread-safe locking.

### Key Components

| Component | Path | Purpose |
|-----------|------|---------|
| Trading Bot | `src/bot.py` | Main orchestration loop coordinating all operations |
| HMM Model | `src/models/hmm_model.py` | Hidden Markov Model for regime detection |
| Regime Predictor | `src/models/regime_predictor.py` | Generates market scenarios and probabilities |
| HMM Strategy | `src/strategies/hmm_strategy.py` | Signal generation based on regime predictions |
| Risk Manager | `src/risk/risk_manager.py` | Position sizing, drawdown limits, circuit breaker |
| Paper Trader | `src/backtesting/paper_trader.py` | Simulated trading engine |
| Trading Scheduler | `src/utils/trading_scheduler.py` | Time-based trading restrictions |
| Kraken Client | `src/utils/kraken_client.py` | Private API for trade execution |
| Kraken Public API | `src/utils/kraken_public_api.py` | Public API for market data |
| State Manager | `src/utils/state_manager.py` | Shared state for bot-ui communication |
| Flask Web UI | `src/webui/app.py` | Flask web interface (port 5000) |

## Trading Flow

1. **Fetch Market Data** - OHLC data from Kraken via `DataManager`
2. **Update Predictions** - HMM regime detection via `RegimePredictor`
3. **Generate Signal** - Strategy produces buy/sell/hold signal
4. **Risk Check** - `RiskManager` validates against limits
5. **Execute Trade** - `PaperTrader` or `KrakenClient` executes if conditions met

## Configuration

Environment variables (see `.env.example`):
- `KRAKEN_API_KEY` / `KRAKEN_API_SECRET` - API credentials
- `KRAKEN_PAPER_ENABLED` - Toggle paper vs live trading
- `TRADING_PAIR` - Trading pair (default: BTCUSD)
- `MAX_POSITION_SIZE_USD` - Maximum position size
- `MAX_RISK_PER_TRADE_PCT` - Risk per trade percentage
- `WEEKLY_DRAWDOWN_LIMIT_PCT` - Weekly drawdown limit
- `MAX_DRAWDOWN_HALT_PCT` - Circuit breaker threshold

## Trading Hours

Configurable trading window via UI:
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

When enabled, bot fetches data continuously but only executes trades within the specified window.

## Circuit Breaker

Protects against excessive drawdown:
- **Weekly Drawdown Limit** - Alerts when approaching limit
- **Max Drawdown Halt** - Automatically halts trading when triggered
- Status displayed in UI

## Paper vs Live Trading

- **Paper Mode**: Simulated trades using internal balance tracking
- **Live Mode**: Real trades via Kraken API with actual funds

Switch via UI Settings tab or CLI `--live` flag.

## Development Commands

```bash
# Run bot with specific settings
python main.py --mode trade --pair ETHUSD --balance 5000

# Run web UI
python -m flask run --host=0.0.0.0 --port=5000

# Run backtest
python main.py --mode backtest --period 3M --pair BTCUSD

# Test with logging
python -m src.bot --mode trade --paper
```

## State File Structure

```json
{
  "bot_status": {"is_running": bool, "mode": "paper|live", "state": string},
  "config": {trading configuration},
  "market_data": {price, 24h stats},
  "hmm_predictions": {regime, probabilities, scenarios, confidence},
  "signals": {last_signal, signal_history},
  "portfolio": {total_value, buying_power, positions, pnl},
  "performance": {returns, win_rate, sharpe, drawdown}
}
```

## Troubleshooting

**Web UI not showing data:**
- Verify bot is running: `docker-compose logs trading-bot`
- Check state file exists: `docker-compose exec trading-bot ls -la data/`
- Check web UI logs: `docker logs crypto-broker-webui`

**Configuration not saving:**
- Check file permissions in container
- Verify state file is writable

**Trading not executing:**
- Check trading hours configuration
- Verify signal confidence threshold (≥0.6 required)
- Review risk manager logs for blocks

## Dependencies

- Python 3.11
- hmmlearn - HMM implementation
- scikit-learn - ML utilities
- pandas/numpy - Data processing
- flask - Web UI framework
- plotly - Interactive charts
- requests - HTTP client for Kraken API
