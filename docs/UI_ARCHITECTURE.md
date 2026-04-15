# Web UI Dashboard Architecture

## Overview

The Streamlit dashboard provides real-time monitoring and control of the HMM trading bot. Currently shows **static placeholder data** - needs to be connected to live bot data.

---

## Dashboard Structure

```
┌─────────────────────────────────────────────────────────────────────┐
│  🤖 HMM Cryptocurrency Trading Bot                                  │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  [📈 Dashboard] [🧠 HMM Predictions] [💼 Portfolio] [📊 Backtesting] [⚙️ Settings] │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Tab 1: 📈 Dashboard (Main Overview)

### Displayed Components

| Component | Description | Data Source |
|-----------|-------------|-------------|
| **Portfolio Value** | Current total portfolio value | Bot state |
| **Buying Power** | Available cash for trading | Kraken API |
| **Active Positions** | Number of open trades | Kraken API |
| **Today's P&L** | Daily profit/loss | Trade history |
| **Signal Feed Table** | Recent trading signals | Strategy output |

### Current Status
- ⚠️ Shows **hardcoded placeholder values**
- Needs connection to live bot data

---

## Tab 2: 🧠 HMM Predictions

### Displayed Components

| Component | Description |
|-----------|-------------|
| **Current Regime Gauge** | Visual indicator of detected market regime |
| **Scenario Probability Pie Chart** | Distribution of 3 predicted scenarios |
| **Regime History Chart** | Timeline of detected regimes |

### Scenario Types
1. **Uptrend Continuation** - Bullish momentum expected
2. **Sideways Consolidation** - Range-bound trading
3. **Reversal** - Bearish trend expected

---

## Tab 3: 💼 Portfolio

### Displayed Components

| Component | Description |
|-----------|-------------|
| **Current Positions Table** | Open trades with P&L |
| **Performance Metrics** | Sharpe, Win Rate, Max Drawdown |
| **Equity Curve** | Portfolio value over time |

---

## Tab 4: 📊 Backtesting

### Displayed Components

| Component | Description |
|-----------|-------------|
| **Backtest Configuration** | Date range, initial capital |
| **Performance Metrics Table** | Returns, Sharpe, Drawdown |
| **Strategy vs Benchmark Comparison** | Bar chart comparison |

---

## Tab 5: ⚙️ Settings

### Displayed Components

| Component | Description |
|-----------|-------------|
| **Trading Configuration** | Pair, intervals, limits |
| **Risk Parameters** | Position size, drawdown limits |
| **Trading Mode Toggle** | Paper vs Live trading |

---

## Debugging the Dashboard

### 1. Check if Dashboard is Running

```bash
docker-compose ps
# Should show: crypto-broker-dashboard Up
```

### 2. View Dashboard Logs

```bash
docker-compose logs -f dashboard
```

### 3. Access Dashboard in Browser

```
http://localhost:8501
```

### 4. Check for Python Errors

```bash
docker-compose exec dashboard python -c "import sys; print(sys.version)"
docker-compose exec dashboard streamlit run src/dashboard/dashboard.py --server.headless true
```

---

## Connecting Live Data (Future Work)

The dashboard currently shows static data. To connect live data:

### Option A: WebSocket Connection
```python
# Create a WebSocket server in the bot
# Dashboard subscribes to real-time updates
```

### Option B: File-Based State
```python
# Bot writes state to JSON file periodically
# Dashboard reads from file on refresh
```

### Option C: Database
```python
# Bot writes to SQLite/PostgreSQL
# Dashboard queries database
```

---

## Current Limitations

1. **Static Data** - All values are hardcoded placeholders
2. **No Real-Time Updates** - Data doesn't refresh automatically
3. **No Bot Integration** - Dashboard runs independently

---

## Next Steps

1. Create a shared state file (JSON) that the bot updates
2. Modify dashboard to read from this file
3. Add auto-refresh functionality
4. Connect to Kraken API for live portfolio data
