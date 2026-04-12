# Docker Deployment Manual

Complete guide to running the HMM Trading Bot with Docker.

---

## Prerequisites

### Install Docker Desktop

1. Download Docker Desktop for Windows: https://www.docker.com/products/docker-desktop/
2. Install and restart your computer
3. Verify installation:
   ```bash
   docker --version
   docker-compose --version
   ```

---

## Step 1: Clone/Navigate to Project

```bash
cd E:\repository\crypto-broker-system\cypto-broker-system
```

---

## Step 2: Configure Environment Variables

Create a `.env` file in the project root:

```bash
# Copy the example file
copy .env.example .env
```

Edit `.env` with your settings:

```env
# Kraken API Credentials (required for live trading)
KRAKEN_API_KEY=your_actual_api_key
KRAKEN_API_SECRET=your_actual_secret_key

# Trading Mode
KRAKEN_PAPER_ENABLED=true

# Paper Trading Balance
PAPER_INITIAL_BALANCE=10000.0

# Risk Management
MAX_POSITION_SIZE_USD=10000
MAX_RISK_PER_TRADE_PCT=1.0
WEEKLY_DRAWDOWN_LIMIT_PCT=5.0
MAX_DRAWDOWN_HALT_PCT=10.0

# Trading Settings
TRADING_PAIR=BTCUSD
DATA_INTERVAL=60
HMM_RETRAIN_INTERVAL_HOURS=24
```

---

## Step 3: Build Docker Images

```bash
# Build all services
docker-compose build

# Or build with no cache (if you encounter issues)
docker-compose build --no-cache
```

---

## Step 4: Start Services

### Option A: Start All Services (Bot + Dashboard)

```bash
# Run in background (detached mode)
docker-compose up -d

# View running containers
docker-compose ps
```

### Option B: Start Only Trading Bot

```bash
docker-compose up -d trading-bot
```

### Option C: Start Only Dashboard

```bash
docker-compose up -d dashboard
```

---

## Step 5: Access the Web UI Dashboard

### Default URL
```
http://localhost:8501
```

### Open in Browser
1. Open Chrome, Firefox, or Edge
2. Navigate to: `http://localhost:8501`

### Dashboard Features
- Live portfolio value and buying power
- Active positions display
- Signal feed with trade history
- HMM regime visualization
- Scenario probability charts
- Equity curve tracking

---

## Step 6: Monitor Logs

### View All Logs
```bash
docker-compose logs -f
```

### View Trading Bot Logs Only
```bash
docker-compose logs -f trading-bot
```

### View Dashboard Logs Only
```bash
docker-compose logs -f dashboard
```

### View Last 100 Lines
```bash
docker-compose logs --tail=100
```

---

## Step 7: Stop Services

### Stop All Services
```bash
docker-compose down
```

### Stop and Remove Volumes (clean slate)
```bash
docker-compose down -v
```

### Restart a Service
```bash
docker-compose restart trading-bot
```

---

## Troubleshooting

### Port Already in Use

If port 8501 is already in use:

```bash
# Edit docker-compose.yml and change:
ports:
  - "8502:8501"  # Use port 8502 instead
```

Then access dashboard at `http://localhost:8502`

### Container Won't Start

```bash
# Check container status
docker-compose ps

# View error logs
docker-compose logs trading-bot

# Rebuild with no cache
docker-compose build --no-cache
docker-compose up -d
```

### Check Docker Resources

Ensure Docker Desktop has enough resources:
1. Open Docker Desktop Settings
2. Go to "Resources"
3. Allocate at least:
   - CPU: 4 cores
   - Memory: 4 GB
   - Disk: 20 GB

### View Container Shell

```bash
# Access trading bot container shell
docker-compose exec trading-bot bash

# Inside container, you can run:
python main.py --mode trade --help
```

---

## Quick Reference Commands

| Command | Description |
|---------|-------------|
| `docker-compose up -d` | Start all services in background |
| `docker-compose down` | Stop all services |
| `docker-compose ps` | List running containers |
| `docker-compose logs -f` | Follow all logs |
| `docker-compose build` | Rebuild images |
| `docker-compose restart` | Restart all services |

---

## Environment Variables Reference

| Variable | Description | Default |
|----------|-------------|---------|
| `KRAKEN_API_KEY` | Kraken API key | Required for live |
| `KRAKEN_API_SECRET` | Kraken API secret | Required for live |
| `KRAKEN_PAPER_ENABLED` | Enable paper mode | `true` |
| `PAPER_INITIAL_BALANCE` | Starting balance | `10000.0` |
| `TRADING_PAIR` | Trading pair | `BTCUSD` |
| `DATA_INTERVAL` | Refresh interval (seconds) | `60` |

---

## Example: Full Setup from Scratch

```bash
# 1. Navigate to project
cd E:\repository\crypto-broker-system\cypto-broker-system

# 2. Create .env file
copy .env.example .env

# 3. Edit .env with your API credentials
notepad .env

# 4. Build images
docker-compose build

# 5. Start services
docker-compose up -d

# 6. Verify running
docker-compose ps

# 7. Open browser to dashboard
# http://localhost:8501

# 8. Monitor logs
docker-compose logs -f
```

---

## Production Deployment (Optional)

For production deployment with auto-restart:

```yaml
# In docker-compose.yml, ensure restart policy:
services:
  trading-bot:
    restart: unless-stopped
  dashboard:
    restart: unless-stopped
```

---

## Security Notes

1. **Never commit `.env` file** - It's in `.dockerignore`
2. **Use paper trading first** - Test before using real funds
3. **Keep API keys secure** - Only in `.env` file
4. **Firewall** - Dashboard is only accessible locally by default
