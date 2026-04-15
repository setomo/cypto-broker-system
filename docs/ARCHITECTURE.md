# Crypto Broker System - Architecture Documentation

## Overview

The Crypto Broker System is a cryptocurrency trading platform that combines Hidden Markov Model (HMM) regime detection with High-Frequency Trading (HFT) signals. It supports both automated bot trading and manual trading modes, with comprehensive history tracking and performance analytics.

---

## System Architecture

```mermaid
graph TB
    subgraph "External Services"
        Kraken[Kraken Exchange API]
    end

    subgraph "Core Application"
        Bot[Trading Bot]
        WebUI[Web UI Server]
        HFT[HFT Layer Server]
    end

    subgraph "Data Layer"
        StateFile[bot_state.json]
        HistoryFile[trading_history.json]
        Reports[Reports Directory]
    end

    subgraph "Docker Containers"
        TradingBot[Trading Bot Container]
        WebUIContainer[Web UI Container]
        HFTContainer[HFT Layer Container]
    end

    Kraken <-->|HTTP Requests| TradingBot
    Kraken <-->|WebSocket| HFTContainer

    TradingBot <-->|Read/Write| StateFile
    WebUI <-->|Read/Write| StateFile
    HFT <-->|Read| StateFile

    TradingBot -->|Trade Records| HistoryFile
    HFT -->|Trade Records| HistoryFile
    HFT -->|Reports| Reports

    TradingBot -.->|Docker Compose| TradingBot
    WebUI -.->|Docker Compose| WebUIContainer
    HFT -.->|Docker Compose| HFTContainer
```

---

## Component Diagram

```mermaid
classDiagram
    class TradingBot {
        -DataManager data_manager
        -RegimePredictor regime_predictor
        -HMMStrategy strategy
        -RiskManager risk_manager
        -PaperTrader paper_trader
        +fetch_market_data()
        +update_predictions()
        +generate_signal()
        +execute_trade()
        +run_cycle()
    }

    class StateManager {
        -str state_file
        -Lock _lock
        +update_market_data()
        +update_hmm_predictions()
        +add_signal()
        +update_portfolio()
        +get_state()
    }

    class HFTProcessor {
        -XGBClassifier model
        -AggressivenessLevel aggressiveness
        +train()
        +predict()
        +set_aggressiveness()
    }

    class HFTEditor {
        -PositionState _position
        -deque _pending_orders
        +execute_signal()
        +check_pending_orders()
        +get_position()
    }

    class TradingHistoryRecorder {
        -List~TradeRecord~ _trades
        -List~PriceSnapshot~ _price_snapshots
        +record_trade()
        +record_price_snapshot()
        +get_trades()
        +get_statistics()
    }

    class ReportGenerator {
        +generate_report()
        +generate_custom_range_report()
        +save_report()
    }

    class AnalyticsEngine {
        +analyze_optimal_timing()
        +calculate_missed_opportunities()
        +generate_optimization_suggestions()
    }

    class RiskManager {
        -AppConfig config
        +can_trade()
        +check_position_limits()
        +check_drawdown()
    }

    class KrakenClient {
        +fetch_ohlc()
        +submit_order()
        +get_account_balance()
    }

    TradingBot --> StateManager
    TradingBot --> KrakenClient
    TradingBot --> RiskManager
    TradingBot --> PaperTrader
    HFTProcessor --> HFTEditor
    HFTEditor --> TradingHistoryRecorder
    ReportGenerator --> TradingHistoryRecorder
    AnalyticsEngine --> ReportGenerator
```

---

## HFT Layer Architecture

```mermaid
graph LR
    subgraph "HFT Data Pipeline"
        WS[WebSocket Manager]
        FE[Feature Engine]
        HP[HFT Processor]
        HE[HFT Executor]
    end

    subgraph "Supporting Components"
        HR[History Recorder]
        RG[Report Generator]
        AN[Analytics Engine]
    end

    WS -->|Price Ticks| FE
    WS -->|Order Book| FE
    FE -->|Feature Vector| HP
    HP -->|HFT Signal| HE
    HE -->|Trade Execution| HR
    HR -->|Analysis| RG
    RG -->|Insights| AN

    subgraph "Configuration"
        AG[Aggressiveness Level]
    end

    AG -.->|Settings| HP
    AG -.->|Settings| HE
```

---

## Data Flow Diagram

```mermaid
flowchart TD
    subgraph "Data Ingestion"
        A[Kraken Public API]
        B[WebSocket Manager]
    end

    subgraph "Processing"
        C[DataManager]
        D[Feature Engine]
        E[HFT Processor]
        F[HMM Model]
    end

    subgraph "Decision Making"
        G[Risk Manager]
        H[HMM Strategy]
        I[HFT Executor]
    end

    subgraph "Execution"
        J[Kraken Client]
        K[Paper Trader]
    end

    subgraph "Storage"
        L[bot_state.json]
        M[trading_history.json]
    end

    A -->|OHLC Data| C
    B -->|Real-time Ticks| D
    C -->|Historical Data| F
    D -->|Features| E
    F -->|Regime State| D
    E -->|Signals| I
    H -->|Signals| I
    I -->|Pre-trade Checks| G
    G -->|Approved| J
    G -->|Approved| K
    I -->|Trade Records| M
    C -->|Market Data| L
    F -->|Predictions| L
    H -->|Signals| L
```

---

## Trading Flow Sequence

```mermaid
sequenceDiagram
    participant T as Trading Bot
    participant K as Kraken API
    participant S as State Manager
    participant R as Risk Manager
    participant P as Paper Trader
    participant H as HFT Layer

    T->>K: Fetch OHLC data
    K-->>T: Return market data
    T->>S: Update market data
    T->>F: Train HMM model
    F->>T: Regime predictions
    T->>S: Update predictions
    T->>H: Get HFT signal
    H->>H: Process features
    H->>H: Generate signal
    H-->>T: HFT Signal
    T->>R: Check risk limits
    R-->>T: Allow/Deny
    alt Risk Check Passed
        T->>P: Execute signal
        P->>S: Update portfolio
        S-->>T: Confirmation
        T->>S: Add signal to history
    else Risk Check Failed
        T->>T: Skip trade
    end
```

---

## HFT Signal Processing Flow

```mermaid
flowchart TD
    subgraph "Input"
        Price[Price Ticks]
        OrderBook[Order Book]
        HMMState[HMM Regime State]
    end

    subgraph "Feature Engineering"
        FE[Feature Engine]
        LogRet[Log Returns]
        Vol[Volatility]
        OBI[Order Book Imbalance]
        PP[Price Pressure]
    end

    subgraph "Prediction"
        XGB[XGBoost Model]
        Prob[Probability Distribution]
    end

    subgraph "Execution Decision"
        RiskCheck[Risk Validation]
        SizeCalc[Position Sizing]
        LimitOrder[Limit Order Logic]
    end

    subgraph "Output"
        Signal[HFT Signal]
        Order[Trade Order]
    end

    Price --> FE
    OrderBook --> FE
    HMMState --> FE
    FE --> LogRet
    FE --> Vol
    FE --> OBI
    FE --> PP
    LogRet --> XGB
    Vol --> XGB
    OBI --> XGB
    PP --> XGB
    XGB --> Prob
    Prob --> RiskCheck
    RiskCheck --> SizeCalc
    SizeCalc --> LimitOrder
    LimitOrder --> Order
```

---

## Aggressiveness Levels Configuration

```mermaid
graph LR
    subgraph "Aggressive Mode"
        A1[Threshold: 0.55]
        A2[Order Size: 3%]
        A3[Confidence Mult: 2.0x]
    end

    subgraph "Moderate Mode"
        M1[Threshold: 0.65]
        M2[Order Size: 2%]
        M3[Confidence Mult: 1.5x]
    end

    subgraph "Conservative Mode"
        C1[Threshold: 0.75]
        C2[Order Size: 1%]
        C3[Confidence Mult: 1.0x]
    end

    User[User Selection] --> Mode{Mode Selector}
    Mode -->|Aggressive| A1
    Mode -->|Aggressive| A2
    Mode -->|Aggressive| A3
    Mode -->|Moderate| M1
    Mode -->|Moderate| M2
    Mode -->|Moderate| M3
    Mode -->|Conservative| C1
    Mode -->|Conservative| C2
    Mode -->|Conservative| C3
```

---

## History Recording & Reporting Flow

```mermaid
flowchart TD
    subgraph "Recording Phase"
        Start[Start Recording]
        Trade[Trade Executed]
        Snapshot[Price Snapshot]
        Record[Write to History File]
    end

    subgraph "Analysis Phase"
        Filter[Filter by Time Range]
        Calculate[Calculate Metrics]
        PnL[P&L Calculation]
        WinRate[Win Rate]
        SignalAcc[Signal Accuracy]
    end

    subgraph "Report Generation"
        Report[Trading Report]
        Regime[Regime Performance]
        Mode[Mode Comparison]
        Agg[Aggressiveness Breakdown]
    end

    subgraph "Analytics"
        Optimal[Optimal Timing]
        Missed[Missed Opportunities]
        Suggestions[Recommendations]
    end

    Start --> Trade
    Trade --> Record
    Snapshot --> Record
    Record --> Filter
    Filter --> Calculate
    Calculate --> PnL
    Calculate --> WinRate
    Calculate --> SignalAcc
    PnL --> Report
    WinRate --> Report
    SignalAcc --> Report
    Report --> Regime
    Report --> Mode
    Report --> Agg
    Regime --> Optimal
    Mode --> Missed
    Agg --> Suggestions
```

---

## Component Interaction Matrix

| Component | Reads From | Writes To | Dependencies |
|-----------|------------|-----------|--------------|
| TradingBot | bot_state.json | bot_state.json | DataManager, RegimePredictor, HMMStrategy, RiskManager |
| HFTProcessor | bot_state.json | hft_state | FeatureEngine, WebSocketManager |
| HFTEditor | hft_state | trading_history.json | HFTProcessor, TradingHistoryRecorder |
| StateManager | bot_state.json | bot_state.json | None |
| TradingHistoryRecorder | trading_history.json | trading_history.json | None |
| ReportGenerator | trading_history.json | reports/ | TradingHistoryRecorder |
| AnalyticsEngine | trading_history.json | - | ReportGenerator |
| RiskManager | bot_state.json | - | Config |

---

## Docker Deployment Architecture

```mermaid
graph TB
    subgraph "Docker Network: crypto-broker-network"
        subgraph "Container: trading-bot"
            TB[Trading Bot Process]
            TB -->|Writes| StateFile
        end

        subgraph "Container: webui"
            WUI[Flask Web UI]
            WUI -->|Reads| StateFile
        end

        subgraph "Container: hft-layer"
            HFT[HFT Flask Server]
            HFT -->|Reads| StateFile
            HFT -->|Writes| HistoryFile
        end
    end

    subgraph "Shared Volumes"
        StateFile[./data/bot_state.json]
        HistoryFile[./data/trading_history.json]
        Reports[./data/reports/]
    end

    subgraph "External"
        Kraken[Kraken API]
        Browser[User Browser]
    end

    TB -->|HTTP| Kraken
    WUI -->|HTTP| Browser
    HFT -->|WebSocket| Kraken

    StateFile -.->|Mounted| TB
    StateFile -.->|Mounted| WUI
    StateFile -.->|Mounted| HFT
    HistoryFile -.->|Mounted| HFT
    Reports -.->|Mounted| HFT
```

---

## File Structure

```
crypto-broker-system/
├── src/
│   ├── bot.py                    # Main trading bot orchestrator
│   ├── utils/
│   │   ├── config.py             # Configuration management
│   │   ├── logger.py             # Logging setup
│   │   ├── state_manager.py      # Shared state for bot-UI communication
│   │   ├── kraken_client.py      # Kraken private API client
│   │   ├── kraken_public_api.py  # Kraken public API client
│   │   ├── data_manager.py       # Market data fetching
│   │   └── trading_scheduler.py  # Time-based trading restrictions
│   ├── models/
│   │   ├── hmm_model.py          # Hidden Markov Model implementation
│   │   ├── regime_predictor.py   # Regime prediction engine
│   │   └── models.py             # Data models
│   ├── strategies/
│   │   └── hmm_strategy.py       # HMM-based trading strategy
│   ├── risk/
│   │   ├── risk_manager.py       # Risk management
│   │   └── circuit_breaker.py    # Circuit breaker logic
│   ├── backtesting/
│   │   ├── backtester.py         # Backtesting engine
│   │   └── paper_trader.py       # Paper trading simulation
│   ├── hft/
│   │   ├── hft_server.py         # HFT Flask server
│   │   ├── hft_processor.py      # XGBoost signal processor
│   │   ├── hft_executor.py       # Order execution engine
│   │   ├── hft_models.py         # HFT data models
│   │   ├── feature_engine.py     # Feature extraction
│   │   └── websocket_manager.py  # WebSocket connection manager
│   ├── history/
│   │   ├── trading_history.py    # History recording
│   │   ├── report_generator.py   # Report generation
│   │   └── analytics.py          # Analytics engine
│   └── webui/
│       └── app.py                # Main web UI Flask app
├── data/
│   ├── bot_state.json            # Shared state file
│   ├── trading_history.json      # Trade history
│   └── reports/                  # Generated reports
├── tests/
│   ├── hft/                      # HFT layer tests
│   └── history/                  # History module tests
├── docker-compose.yml            # Docker orchestration
├── Dockerfile.*                  # Docker images
└── docs/                         # Documentation
```

---

## API Endpoints

### Main Web UI (Port 5000)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Main dashboard |
| `/api/state` | GET | Get current bot state |
| `/api/config` | POST | Update configuration |
| `/api/control` | POST | Start/stop bot |
| `/api/portfolio` | GET | Get portfolio state |

### HFT Layer (Port 5001)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/hft/` | GET | HFT dashboard |
| `/hft/api/config` | GET/POST | HFT configuration |
| `/hft/api/recording` | POST | Start/stop recording |
| `/hft/api/report` | GET | Generate report |
| `/hft/api/analytics` | GET | Get analytics |

---

## Configuration Schema

```json
{
  "bot_status": {
    "is_running": "boolean",
    "mode": "paper|live",
    "state": "idle|fetching_data|analyzing|trading"
  },
  "config": {
    "trading_pair": "string",
    "mode": "paper|live",
    "paper_initial_balance": "float",
    "max_position_size_usd": "float",
    "trading_hours": {
      "enabled": "boolean",
      "start_hour": "int",
      "end_hour": "int",
      "timezone": "string"
    }
  },
  "market_data": {
    "price": "float",
    "price_change_24h": "float",
    "volume_24h": "float"
  },
  "hft_config": {
    "aggressiveness": "aggressive|moderate|conservative",
    "operation_mode": "bot|manual"
  }
}
```

---

## Design Decisions

### 1. Shared State File Pattern
- **Decision**: Use `bot_state.json` for bot-to-UI communication
- **Rationale**: Simple, file-based IPC that works in both local and Docker environments
- **Trade-off**: File locking required for thread safety

### 2. HMM + HFT Hybrid Approach
- **Decision**: Combine HMM regime detection with HFT signals
- **Rationale**: HMM provides macro context, HFT provides micro-timing
- **Trade-off**: Increased complexity vs improved signal quality

### 3. Aggressiveness Levels
- **Decision**: Three-tier aggressiveness (aggressive/moderate/conservative)
- **Rationale**: Allows users to match trading style to market conditions
- **Trade-off**: Requires tuning to find optimal settings

### 4. History-Based Analytics
- **Decision**: Record all trades for post-analysis
- **Rationale**: Enables continuous improvement through data-driven insights
- **Trade-off**: Storage overhead, but valuable for optimization

---

## Security Considerations

1. **API Key Management**: Store Kraken API keys in environment variables, never in code
2. **Paper Trading Default**: System defaults to paper trading for safety
3. **Circuit Breaker**: Automatic trading halt on excessive drawdown
4. **Trading Hours**: Configurable trading window to limit exposure
5. **Position Limits**: Hard limits on position sizes

---

## Performance Considerations

1. **HFT Latency**: WebSocket-based data ingestion for minimal latency
2. **Feature Caching**: Feature engine maintains rolling window for efficiency
3. **State File Locking**: Thread-safe operations prevent race conditions
4. **Async Operations**: Non-blocking I/O for API calls
