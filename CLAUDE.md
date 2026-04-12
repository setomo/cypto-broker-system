# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Crypto Broker System is a fully automated, regime-based cryptocurrency trading bot that uses Hidden Markov Models (HMM) to predict market scenarios and execute trades via the Kraken exchange.

**Key Features:**
- HMM market regime detection (bull/bear/neutral)
- Three-scenario prediction with probability scores
- Adaptive position sizing based on regime
- Circuit breakers and risk management
- Walk-forward backtesting engine
- Paper trading with Kraken CLI
- Streamlit web dashboard

## Project Structure

```
src/
├── models/              # HMM and regime prediction
│   ├── hmm_model.py     # Hidden Markov Model implementation
│   ├── regime_predictor.py  # Scenario prediction engine
│   └── models.py        # Data models (Pydantic)
├── strategies/          # Trading strategies
│   ├── base_strategy.py # Abstract strategy interface
│   └── hmm_strategy.py  # HMM-based strategy
├── risk/                # Risk management
│   ├── risk_manager.py  # Position sizing, limits
│   └── circuit_breaker.py  # Trading halts
├── backtesting/         # Testing engines
│   ├── backtester.py    # Walk-forward backtesting
│   └── paper_trader.py  # Paper trading
├── dashboard/           # Streamlit web UI
│   └── dashboard.py     # Dashboard implementation
├── utils/               # Core utilities
│   ├── kraken_client.py # Kraken CLI wrapper
│   ├── data_manager.py  # Data fetching/processing
│   ├── config.py        # Configuration management
│   └── logger.py        # Logging setup
└── bot.py               # Main orchestration loop
```

## Commands

### Install Dependencies
```bash
pip install -r requirements.txt
```

### Install Kraken CLI
```bash
curl --proto '=https' --tlsv1.2 -LsSf https://github.com/krakenfx/kraken-cli/releases/latest/download/kraken-cli-installer.sh | sh
```

### Configure Environment
```bash
cp .env.example .env
# Edit .env with your Kraken API credentials
```

### Initialize Paper Account
```bash
kraken paper init --balance 10000
```

### Run Trading Bot
```bash
python main.py --mode trade --paper    # Paper trading
python main.py --mode trade --live     # Live trading (WARNING: Real funds)
```

### Run Dashboard
```bash
python main.py --mode dashboard
# Or directly:
streamlit run src/dashboard/dashboard.py
```

### Run Backtest
```bash
python main.py --mode backtest
```

## Architecture Notes

### HMM Model (`src/models/hmm_model.py`)
- Uses Gaussian HMM with 3 hidden states (bull/bear/neutral)
- Features: returns, range%, volume volatility, rolling volatility
- Predicts current regime and forecasts future probabilities via transition matrix

### Regime Predictor (`src/models/regime_predictor.py`)
- Wraps HMM for scenario generation
- Outputs 3 scenarios with probability percentages
- Provides confidence scores and trade recommendations

### Kraken Client (`src/utils/kraken_client.py`)
- Wraps kraken-cli binary for all API interactions
- Supports both paper and live trading modes
- Returns structured JSON for easy parsing

### Risk Manager (`src/risk/risk_manager.py`)
- Position sizing based on stop-loss distance
- Circuit breakers for drawdown limits
- Lock file mechanism for emergency halts

### Strategy (`src/strategies/hmm_strategy.py`)
- Adapts position sizing to regime
- Bullish: 2% base, 1.5x multiplier
- Bearish: 1% base, 0.5x multiplier
- Neutral: 0.5% base, 0.25x multiplier

## Development Guidelines

### Adding a New Strategy
1. Create class inheriting `BaseStrategy`
2. Implement `name` property and `generate_signal()` method
3. Return `TradeSignal` with signal_type, confidence, size_pct

### Adding New Features
1. Define data models in `src/models/models.py`
2. Add configuration to `src/utils/config.py`
3. Update `src/utils/logger.py` for logging

### Testing
```bash
pytest tests/ -v
pytest tests/ -v --cov=src
```

## Security Notes

- API credentials stored in `.env` (never commit)
- Paper trading enabled by default
- MCP server runs in guarded mode by default
- Emergency halt requires manual file deletion to resume
