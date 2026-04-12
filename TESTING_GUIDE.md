# Testing Guide - Paper Trading to Live Trading

This guide explains how to properly test your HMM trading bot before using real funds.

## Overview

The bot supports two modes:

| Mode | Description | Risk |
|------|-------------|------|
| **Paper Trading** | Simulated trades using Kraken testnet | None |
| **Live Trading** | Real trades using Kraken mainnet | Real money at risk |

---

## Phase 1: Paper Trading (Recommended: 1-4 Weeks)

### Start Paper Trading

```bash
# Run the bot in paper mode (default)
python main.py --mode trade --pair BTCUSD

# The bot will use simulated money and Kraken's testnet
```

### What Happens in Paper Mode

- Trades are executed on Kraken's testnet (no real money)
- Your strategy receives real-time market data
- All metrics (P&L, win rate, etc.) are tracked
- You can observe how the bot behaves in live market conditions

### Monitoring Paper Trading

```bash
# View logs
docker-compose logs -f trading-bot

# Or check the dashboard
python main.py --mode dashboard
```

### What to Look For

1. **Win Rate**: Should be >50% for most strategies
2. **Max Drawdown**: Should be within your risk tolerance (<15% recommended)
3. **Sharpe Ratio**: Should be >1.0 for acceptable risk-adjusted returns
4. **Signal Accuracy**: Do predictions match actual market movement?

---

## Phase 2: Backtesting (Historical Analysis)

Run backtests to see how your strategy would have performed on historical data.

### Single Period Backtest

```bash
# 1 day
python -m scripts.backtest_runner --period 1D --pair BTCUSD

# 1 week
python -m scripts.backtest_runner --period 1W --pair BTCUSD

# 1 month
python -m scripts.backtest_runner --period 1M --pair BTCUSD

# 3 months
python -m scripts.backtest_runner --period 3M --pair BTCUSD

# 1 year
python -m scripts.backtest_runner --period 1Y --pair BTCUSD
```

### Walk-Forward Analysis (More Rigorous)

```bash
python -m scripts.backtest_runner --walk-forward --train-days 90 --test-days 30
```

This trains on 90 days, tests on 30 days, then rolls forward - preventing overfitting.

### Example Output

```
--- Performance Summary ---
Period: 1M
Initial Capital: $10,000.00
Final Value: $11,245.32
Total Return: +12.45%
Annualized Return: +48.23%
Sharpe Ratio: 1.85
Sortino Ratio: 2.31
Max Drawdown: -8.42%
Win Rate: 62.5%
Total Trades: 24
Winning Trades: 15
Losing Trades: 9
Profit Factor: 2.14
Benchmark Return: +8.32%
Alpha vs Benchmark: +4.13%
Outperformed Benchmark: Yes
```

---

## Phase 3: Transition to Live Trading

### Prerequisites

Before switching to live trading:

- [ ] Paper trading for at least 1-4 weeks
- [ ] Positive returns in paper mode
- [ ] Max drawdown within acceptable limits
- [ ] Backtest shows consistent performance
- [ ] You understand all risk parameters

### Enable Live Trading

```bash
# WARNING: This uses real money!
python main.py --mode trade --live --pair BTCUSD
```

Or with Docker:

```bash
# Set KRAKEN_PAPER_ENABLED=false in your .env file
KRAKEN_PAPER_ENABLED=false docker-compose up -d
```

### Start Small

When first going live:

1. **Reduce position sizes** - Start at 25% of normal
2. **Set lower limits** - Lower max position size in `.env`
3. **Monitor closely** - Watch the first few trades manually
4. **Have an exit plan** - Know when to stop losses

---

## Risk Management Settings

Edit `.env` to configure risk limits:

```env
# Maximum position size in USD
MAX_POSITION_SIZE_USD=10000

# Maximum risk per trade (percentage of portfolio)
MAX_RISK_PER_TRADE_PCT=1.0

# Weekly drawdown limit before reducing sizes
WEEKLY_DRAWDOWN_LIMIT_PCT=5.0

# Maximum drawdown from peak to halt trading
MAX_DRAWDOWN_HALT_PCT=10.0
```

### Emergency Halt

If the bot hits the max drawdown limit:
1. Trading stops automatically
2. A lock file is created (`data/trading_halt.lock`)
3. You must manually delete the file to resume

---

## Troubleshooting

### Paper Trading Not Working

```bash
# Check API credentials
echo $KRAKEN_API_KEY
echo $KRAKEN_API_SECRET

# Verify they're set correctly in .env
```

### No Trades Being Executed

- Check if confidence threshold is too high
- Verify HMM model is trained
- Check if market regime is "neutral" (bot may hold)

### Connection Errors

```bash
# Test Kraken API connection
python -c "from src.utils.kraken_client import KrakenClient; c = KrakenClient(); print(c.get_ticker('BTCUSD'))"
```

---

## Summary Checklist

| Step | Action | Duration |
|------|--------|----------|
| 1 | Install dependencies | 10 min |
| 2 | Configure `.env` | 5 min |
| 3 | Run backtest on historical data | 5 min |
| 4 | Paper trade monitoring | 1-4 weeks |
| 5 | Review metrics and adjust | Ongoing |
| 6 | Enable live trading (small sizes) | When ready |

**Remember**: Never risk more than you can afford to lose. Paper trading success does not guarantee live trading success due to slippage, emotional factors, and market conditions.
