# Crypto Broker System - HMM Trading Bot

A fully automated, regime-based cryptocurrency trading bot that uses Hidden Markov Models (HMM) to predict market scenarios and execute trades via the Kraken exchange.

## Features

- **HMM Market Regime Detection**: Identifies bull, bear, and neutral market regimes using probabilistic modeling
- **Scenario Prediction**: Generates three distinct market scenarios with probability scores
- **Adaptive Strategy**: Position sizing and risk management that adapts to predicted regimes
- **Circuit Breakers**: Multi-level risk protection with automatic trading halts
- **Walk-Forward Backtesting**: Rolling window backtesting with performance metrics
- **Paper Trading**: Simulated trading using Kraken's paper trading API
- **Streamlit Dashboard**: Real-time web UI for monitoring and control

## Architecture

```
src/
├── models/           # HMM and regime prediction models
├── strategies/       # Trading strategy implementations
├── risk/            # Risk management and circuit breakers
├── backtesting/     # Backtesting and paper trading engines
├── dashboard/       # Streamlit web UI
├── utils/           # Kraken client, data management, utilities
└── bot.py           # Main orchestration loop
```

## Installation

1. Install Python 3.10+

2. Install Python dependencies:
```bash
pip install -r requirements.txt
```

3. Configure environment variables:
```bash
cp .env.example .env
# Edit .env with your Kraken API credentials
```

## Usage

### Paper Trading (Recommended for Testing)

Paper trading uses Kraken's testnet - no real money is involved.

```bash
# Run the bot in paper mode (default balance: $10,000)
python main.py --mode trade --pair BTCUSD

# With custom initial balance
python main.py --mode trade --pair BTCUSD --balance 100
python main.py --mode trade --pair BTCUSD --balance 500
python main.py --mode trade --pair BTCUSD --balance 1000
python main.py --mode trade --pair BTCUSD --balance 50000
```

The bot will:
- Connect to Kraken testnet
- Simulate trades with your specified virtual money
- Test your HMM strategy risk-free

### Live Trading (Real Funds - Use With Caution)

```bash
# WARNING: This uses real money!
python main.py --mode trade --live --pair BTCUSD
```

**Before switching to live trading:**
1. Run paper trading for at least 1-4 weeks
2. Review backtest results
3. Ensure your strategy is profitable in paper mode
4. Start with small position sizes

### Dashboard

```bash
python main.py --mode dashboard
```

Access the web UI at http://localhost:8501

### Backtesting

Test your strategy on historical data:

```bash
# Backtest for 1 month
python main.py --mode backtest --period 1M --pair BTCUSD

# Backtest for 1 week
python main.py --mode backtest --period 1W

# Backtest for 1 year
python main.py --mode backtest --period 1Y

# Walk-forward analysis (more rigorous)
python -m scripts.backtest_runner --walk-forward --train-days 90 --test-days 30
```

Available periods: `1D` (1 day), `1W` (1 week), `1M` (1 month), `3M` (3 months), `6M` (6 months), `1Y` (1 year)

## Configuration

Edit `.env` to configure:

- `KRAKEN_API_KEY` / `KRAKEN_API_SECRET`: Kraken API credentials
- `MAX_POSITION_SIZE_USD`: Maximum position size
- `MAX_RISK_PER_TRADE_PCT`: Risk per trade percentage
- `WEEKLY_DRAWDOWN_LIMIT_PCT`: Weekly drawdown limit
- `MAX_DRAWDOWN_HALT_PCT`: Emergency halt threshold

## Safety Features

- **Circuit Breakers**: Automatic trading halt on drawdown limits
- **Lock File**: Emergency stop requiring manual intervention
- **Paper Trading First**: Test strategies without real money
- **Guarded Mode**: MCP server requires confirmation for dangerous actions

## License

MIT
