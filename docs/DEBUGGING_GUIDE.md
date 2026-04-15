# Dashboard Debugging Guide

## Quick Reference

### Access the Dashboard
```
URL: http://localhost:8501
```

### View Live Logs
```bash
# Follow dashboard logs
docker-compose logs -f dashboard

# Follow trading bot logs
docker-compose logs -f trading-bot

# View all logs
docker-compose logs -f
```

---

## Common Issues

### Issue 1: Blank/White Page

**Symptoms:** Browser shows blank page or spinner forever

**Causes:**
- JavaScript error in Streamlit
- Python import error
- Port conflict

**Solution:**
```bash
# Check container status
docker-compose ps

# View error logs
docker-compose logs dashboard | grep -i error

# Check if port 8501 is in use
netstat -ano | findstr :8501
```

### Issue 2: No Data Showing

**Current Behavior:** Dashboard shows placeholder/static data

**Reason:** Dashboard is not connected to live bot data yet

**Solution:** This is expected behavior. The dashboard currently displays:
- Mock portfolio values
- Sample signal feed
- Static charts

To see real data, you need to:
1. Connect the bot to write state to a file/database
2. Modify dashboard to read from that source

### Issue 3: Import Errors

**Symptoms:** Traceback showing module not found

**Solution:**
```bash
# Rebuild with fresh cache
docker-compose down
docker-compose build --no-cache
docker-compose up -d
```

---

## Testing Dashboard Independently

```bash
# Run dashboard locally (outside Docker)
pip install -r requirements.txt
streamlit run src/dashboard/dashboard.py

# Or within container shell
docker-compose exec dashboard bash
python -c "import src.dashboard.dashboard; print('Import OK')"
```

---

## Verify Components

### Check Python Imports
```bash
docker-compose exec dashboard python -c "
import streamlit
import plotly
import pandas
import numpy
from src.models.models import HMMOutput, TradeSignal
from src.utils.logger import setup_logger
print('All imports successful!')
"
```

### Check Streamlit Version
```bash
docker-compose exec dashboard streamlit version
```

---

## Expected Dashboard Output

When working correctly, you should see:

```
┌─────────────────────────────────────────────────────────────┐
│  🤖 HMM Cryptocurrency Trading Bot                          │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Tabs: [📈 Dashboard] [🧠 HMM] [💼 Portfolio] [📊 Backtest] [⚙️ Settings] │
│                                                             │
│  === DASHBOARD TAB ===                                      │
│  ┌─────────────┬─────────────┬─────────────┬─────────────┐ │
│  │ Portfolio   │ Buying      │ Active      │ Today's     │ │
│  │ $10,245     │ $8,196      │ 2           │ +$124.50    │ │
│  │ +2.45%      │ -1.20%      │ +1          │ +1.23%      │ │
│  └─────────────┴─────────────┴─────────────┴─────────────┘ │
│                                                             │
│  Recent Signal Feed:                                        │
│  | Timestamp    | Pair   | Signal | Confidence |           │
│  | 2024-01-15   | BTCUSD | BUY    | 85%        |           │
│  ...                                                      │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

---

## Troubleshooting Commands

```bash
# Restart dashboard
docker-compose restart dashboard

# View container resources
docker stats crypto-broker-dashboard

# Enter container shell
docker-compose exec dashboard bash

# Check disk space
docker system df

# Clean up unused resources
docker system prune -f
```
