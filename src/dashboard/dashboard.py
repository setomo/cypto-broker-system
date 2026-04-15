"""Streamlit dashboard for the trading bot.

This dashboard connects to the bot via a shared JSON state file for:
- Live market data display
- HMM predictions visualization
- Portfolio tracking
- Bot control and configuration
- Financial charts with buy/sell markers
"""

import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import pandas as pd
import numpy as np
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, List, Tuple
import json
from pathlib import Path
import urllib.request
import ssl

# Use absolute imports
from src.models.models import HMMOutput, TradeSignal, PortfolioState, BacktestResult
from src.utils.logger import setup_logger

# State file path for bot communication
STATE_FILE = Path("data/bot_state.json")

# Kraken public API base URL
KRAKEN_PUBLIC_API = "https://api.kraken.com/0"


def fetch_ohlc_data(pair: str, interval: int = 60, count: int = 500) -> pd.DataFrame:
    """
    Fetch OHLC data from Kraken public API.

    Args:
        pair: Trading pair (e.g., "BTCUSD")
        interval: Candle interval in minutes (1, 5, 15, 30, 60, 240, 720, 1440)
        count: Number of candles to fetch

    Returns:
        DataFrame with OHLCV data
    """
    try:
        # Map interval to Kraken's interval codes
        interval_map = {
            1: 1, 5: 5, 15: 15, 30: 30,
            60: 60, 240: 240, 720: 720, 1440: 1440
        }
        kraken_interval = interval_map.get(interval, 60)

        url = f"{KRAKEN_PUBLIC_API}/public/OHLC?pair={pair}&interval={kraken_interval}"

        # Create SSL context that doesn't verify (for containers without certs)
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, context=ctx, timeout=10) as response:
            data = json.loads(response.read().decode())

        if 'result' not in data:
            return pd.DataFrame()

        # Get OHLC data for the pair
        pair_key = pair
        if pair_key not in data['result']:
            # Try alternative pair names
            for key in data['result']:
                if key != 'last':
                    pair_key = key
                    break

        ohlc_list = data['result'].get(pair_key, [])

        if not ohlc_list:
            return pd.DataFrame()

        # Parse OHLC data
        df = pd.DataFrame(ohlc_list, columns=[
            'time', 'open', 'high', 'low', 'close', 'vwap', 'volume', 'count'
        ])

        # Convert types
        df['time'] = pd.to_datetime(df['time'], unit='s')
        for col in ['open', 'high', 'low', 'close', 'vwap', 'volume']:
            df[col] = df[col].astype(float)

        df.set_index('time', inplace=True)
        df = df.tail(count)  # Get most recent candles

        return df

    except Exception as e:
        st.warning(f"Could not fetch OHLC data: {e}")
        return pd.DataFrame()


def load_state() -> Dict[str, Any]:
    """Load state from JSON file."""
    try:
        if STATE_FILE.exists():
            with open(STATE_FILE, 'r') as f:
                return json.load(f)
    except Exception as e:
        st.warning(f"Could not load state file: {e}")
    return get_default_state()


def get_default_state() -> Dict[str, Any]:
    """Get default state structure."""
    return {
        "bot_status": {
            "is_running": False,
            "last_update": datetime.now().isoformat(),
            "mode": "paper",
            "state": "idle"
        },
        "config": {
            "trading_pair": "BTCUSD",
            "strategy": "hmm_regime",
            "paper_initial_balance": 10000.0,
            "max_position_size_usd": 10000,
            "max_risk_per_trade_pct": 1.0,
            "weekly_drawdown_limit_pct": 5.0,
            "max_drawdown_halt_pct": 10.0,
            "trading_enabled": True,
            "trading_hours": {
                "enabled": False,
                "start_hour": 8,
                "end_hour": 17,
                "timezone": "EST"
            }
        },
        "market_data": {
            "timestamp": None,
            "price": None,
            "price_change_24h": None,
            "volume_24h": None,
            "high_24h": None,
            "low_24h": None
        },
        "hmm_predictions": {
            "timestamp": None,
            "current_regime": None,
            "regime_probabilities": {},
            "scenarios": [],
            "confidence": None
        },
        "signals": {
            "last_signal": None,
            "signal_history": []
        },
        "portfolio": {
            "timestamp": None,
            "total_value_usd": 10000.0,
            "buying_power": 10000.0,
            "positions": [],
            "unrealized_pnl": 0.0,
            "realized_pnl": 0.0
        },
        "performance": {
            "total_return": 0.0,
            "daily_pnl": 0.0,
            "weekly_pnl": 0.0,
            "win_rate": 0.0,
            "total_trades": 0,
            "sharpe_ratio": 0.0,
            "max_drawdown": 0.0
        }
    }


def save_config(config: Dict[str, Any]) -> bool:
    """Save configuration to state file."""
    try:
        state = load_state()
        state["config"].update(config)
        state["bot_status"]["last_update"] = datetime.now().isoformat()
        with open(STATE_FILE, 'w') as f:
            json.dump(state, f, indent=2)
        return True
    except Exception as e:
        st.error(f"Failed to save configuration: {e}")
        return False


def create_candlestick_chart(df: pd.DataFrame, signals: List[Dict],
                              show_volume: bool = True) -> go.Figure:
    """Create candlestick chart with buy/sell markers."""

    fig = make_subplots(
        rows=2 if show_volume else 1, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.03,
        row_heights=[0.7, 0.3] if show_volume else [1.0],
    )

    # Candlestick chart
    fig.add_trace(
        go.Candlestick(
            x=df.index,
            open=df['open'],
            high=df['high'],
            low=df['low'],
            close=df['close'],
            name='OHLC',
            increasing_line_color='#26a69a',
            decreasing_line_color='#ef5350',
            increasing_fillcolor='#26a69a',
            decreasing_fillcolor='#ef5350',
        ),
        row=1, col=1
    )

    # Add buy/sell markers
    buy_signals = []
    sell_signals = []

    for signal in signals:
        if signal.get('type') in ['buy', 'sell'] and 'timestamp' in signal:
            try:
                ts = pd.to_datetime(signal['timestamp'])
                # Find closest candle
                closest_candle = df.iloc[(df.index - ts).abs().argsort()[:1]]
                if not closest_candle.empty:
                    price = closest_candle['close'].values[0]
                    if signal.get('type') == 'buy':
                        buy_signals.append((ts, price))
                    else:
                        sell_signals.append((ts, price))
            except:
                continue

    # Add buy markers (green triangles pointing up)
    for ts, price in buy_signals:
        fig.add_trace(
            go.Scatter(
                x=[ts],
                y=[price * 0.98],
                mode='markers',
                name='Buy',
                marker=dict(
                    symbol='triangle-up',
                    size=15,
                    color='#26a69a',
                    line=dict(width=2, color='white')
                )
            ),
            row=1, col=1
        )

    # Add sell markers (red triangles pointing down)
    for ts, price in sell_signals:
        fig.add_trace(
            go.Scatter(
                x=[ts],
                y=[price * 1.02],
                mode='markers',
                name='Sell',
                marker=dict(
                    symbol='triangle-down',
                    size=15,
                    color='#ef5350',
                    line=dict(width=2, color='white')
                )
            ),
            row=1, col=1
        )

    # Add volume bars if requested
    if show_volume:
        colors = ['#26a69a' if df['close'].iloc[i] >= df['open'].iloc[i] else '#ef5350'
                  for i in range(len(df))]
        fig.add_trace(
            go.Bar(
                x=df.index,
                y=df['volume'],
                name='Volume',
                marker_color=colors,
                opacity=0.5
            ),
            row=2, col=1
        )

    # Update layout
    fig.update_layout(
        title='Price Chart',
        height=600,
        showlegend=False,
        xaxis_rangeslider_visible=False,
        template='plotly_dark',
    )

    fig.update_yaxes(title_text="Price", row=1, col=1)
    if show_volume:
        fig.update_yaxes(title_text="Volume", row=2, col=1)

    return fig


def create_line_chart(df: pd.DataFrame, signals: List[Dict]) -> go.Figure:
    """Create line chart with buy/sell markers."""

    fig = go.Figure()

    # Main price line
    fig.add_trace(
        go.Scatter(
            x=df.index,
            y=df['close'],
            name='Close Price',
            mode='lines',
            line=dict(color='#2986cc', width=2)
        )
    )

    # Add moving averages
    if len(df) >= 20:
        df['ma20'] = df['close'].rolling(window=20).mean()
        fig.add_trace(
            go.Scatter(
                x=df.index,
                y=df['ma20'],
                name='MA 20',
                mode='lines',
                line=dict(color='#f39c12', width=1.5, dash='dash')
            )
        )

    if len(df) >= 50:
        df['ma50'] = df['close'].rolling(window=50).mean()
        fig.add_trace(
            go.Scatter(
                x=df.index,
                y=df['ma50'],
                name='MA 50',
                mode='lines',
                line=dict(color='#9b59b6', width=1.5, dash='dot')
            )
        )

    # Add buy/sell markers
    for signal in signals:
        if signal.get('type') in ['buy', 'sell'] and 'timestamp' in signal:
            try:
                ts = pd.to_datetime(signal['timestamp'])
                closest_candle = df.iloc[(df.index - ts).abs().argsort()[:1]]
                if not closest_candle.empty:
                    price = closest_candle['close'].values[0]
                    if signal.get('type') == 'buy':
                        fig.add_trace(
                            go.Scatter(
                                x=[ts], y=[price * 0.97],
                                mode='markers', name='Buy',
                                marker=dict(symbol='triangle-up', size=12, color='#26a69a')
                            )
                        )
                    else:
                        fig.add_trace(
                            go.Scatter(
                                x=[ts], y=[price * 1.03],
                                mode='markers', name='Sell',
                                marker=dict(symbol='triangle-down', size=12, color='#ef5350')
                            )
                        )
            except:
                continue

    fig.update_layout(
        title='Price Line Chart',
        height=400,
        template='plotly_dark',
        showlegend=True,
        xaxis_rangeslider_visible=False,
    )

    fig.update_yaxes(title_text="Price")

    return fig


def create_mountain_chart(df: pd.DataFrame, signals: List[Dict]) -> go.Figure:
    """Create mountain/area chart with buy/sell markers."""

    fig = go.Figure()

    # Filled area chart
    fig.add_trace(
        go.Scatter(
            x=df.index,
            y=df['close'],
            name='Price',
            fill='tozeroy',
            fillcolor='rgba(41, 130, 189, 0.3)',
            line=dict(color='#2986cc', width=2)
        )
    )

    # Add buy/sell markers
    for signal in signals:
        if signal.get('type') in ['buy', 'sell'] and 'timestamp' in signal:
            try:
                ts = pd.to_datetime(signal['timestamp'])
                closest_candle = df.iloc[(df.index - ts).abs().argsort()[:1]]
                if not closest_candle.empty:
                    price = closest_candle['close'].values[0]
                    if signal.get('type') == 'buy':
                        fig.add_trace(
                            go.Scatter(
                                x=[ts], y=[price * 0.95],
                                mode='markers', name='Buy',
                                marker=dict(symbol='triangle-up', size=12, color='#26a69a')
                            )
                        )
                    else:
                        fig.add_trace(
                            go.Scatter(
                                x=[ts], y=[price * 1.05],
                                mode='markers', name='Sell',
                                marker=dict(symbol='triangle-down', size=12, color='#ef5350')
                            )
                        )
            except:
                continue

    fig.update_layout(
        title='Mountain Chart',
        height=400,
        template='plotly_dark',
        showlegend=False,
        xaxis_rangeslider_visible=False,
    )

    fig.update_yaxes(title_text="Price")

    return fig


def create_baseline_chart(df: pd.DataFrame, signals: List[Dict],
                          baseline_period: int = 20) -> go.Figure:
    """Create baseline chart showing price relative to a baseline."""

    # Calculate baseline (SMA)
    baseline = df['close'].rolling(window=baseline_period).mean()

    # Calculate deviation from baseline
    deviation = ((df['close'] - baseline) / baseline) * 100

    fig = make_subplots(
        rows=2, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.08,
        row_heights=[0.6, 0.4],
    )

    # Price chart with baseline
    fig.add_trace(
        go.Scatter(
            x=df.index,
            y=df['close'],
            name='Price',
            mode='lines',
            line=dict(color='#2986cc', width=2)
        ),
        row=1, col=1
    )

    fig.add_trace(
        go.Scatter(
            x=df.index,
            y=baseline,
            name='Baseline (SMA)',
            mode='lines',
            line=dict(color='#f39c12', width=2, dash='dash')
        ),
        row=1, col=1
    )

    # Add buy/sell markers on price chart
    for signal in signals:
        if signal.get('type') in ['buy', 'sell'] and 'timestamp' in signal:
            try:
                ts = pd.to_datetime(signal['timestamp'])
                closest_candle = df.iloc[(df.index - ts).abs().argsort()[:1]]
                if not closest_candle.empty:
                    price = closest_candle['close'].values[0]
                    if signal.get('type') == 'buy':
                        fig.add_trace(
                            go.Scatter(
                                x=[ts], y=[price * 0.97],
                                mode='markers', name='Buy',
                                marker=dict(symbol='triangle-up', size=10, color='#26a69a')
                            ),
                            row=1, col=1
                        )
                    else:
                        fig.add_trace(
                            go.Scatter(
                                x=[ts], y=[price * 1.03],
                                mode='markers', name='Sell',
                                marker=dict(symbol='triangle-down', size=10, color='#ef5350')
                            ),
                            row=1, col=1
                        )
            except:
                continue

    # Deviation from baseline (green above, red below)
    deviation_colors = ['#26a69a' if d >= 0 else '#ef5350' for d in deviation]

    fig.add_trace(
        go.Bar(
            x=df.index,
            y=deviation,
            name='Deviation',
            marker_color=deviation_colors,
            opacity=0.7
        ),
        row=2, col=1
    )

    # Add zero line
    fig.add_hline(y=0, line_dash="dot", line_color="gray", row=2, col=1)

    fig.update_layout(
        title=f'Baseline Chart (SMA {baseline_period})',
        height=500,
        template='plotly_dark',
        showlegend=True,
        xaxis_rangeslider_visible=False,
    )

    fig.update_yaxes(title_text="Price", row=1, col=1)
    fig.update_yaxes(title_text="Deviation (%)", row=2, col=1)

    return fig


def create_baseline_delta_chart(df: pd.DataFrame, signals: List[Dict],
                                 baseline_period: int = 20) -> go.Figure:
    """Create baseline delta chart showing cumulative deviation from baseline."""

    # Calculate baseline (SMA)
    baseline = df['close'].rolling(window=baseline_period).mean()

    # Calculate percentage deviation
    deviation_pct = ((df['close'] - baseline) / baseline) * 100

    # Calculate cumulative delta (smoothed)
    cumulative_delta = deviation_pct.ewm(span=10).mean()

    fig = go.Figure()

    # Main delta line
    fig.add_trace(
        go.Scatter(
            x=df.index,
            y=cumulative_delta,
            name='Cumulative Delta',
            mode='lines',
            line=dict(color='#9b59b6', width=2)
        )
    )

    # Fill area
    fig.add_trace(
        go.Scatter(
            x=df.index,
            y=[0] * len(df),
            fill='tonexty',
            fillcolor='rgba(155, 89, 182, 0.3)',
            line=dict(color='rgba(155, 89, 182, 0)'),
            name='Delta Zone'
        )
    )

    # Add buy/sell markers
    for signal in signals:
        if signal.get('type') in ['buy', 'sell'] and 'timestamp' in signal:
            try:
                ts = pd.to_datetime(signal['timestamp'])
                closest_candle = df.iloc[(df.index - ts).abs().argsort()[:1]]
                if not closest_candle.empty:
                    delta_val = cumulative_delta.iloc[-1]  # Use latest delta for y position
                    if signal.get('type') == 'buy':
                        fig.add_trace(
                            go.Scatter(
                                x=[ts], y=[delta_val * 1.1 + 2],
                                mode='markers', name='Buy',
                                marker=dict(symbol='triangle-up', size=12, color='#26a69a')
                            )
                        )
                    else:
                        fig.add_trace(
                            go.Scatter(
                                x=[ts], y=[delta_val * 1.1 - 2],
                                mode='markers', name='Sell',
                                marker=dict(symbol='triangle-down', size=12, color='#ef5350')
                            )
                        )
            except:
                continue

    # Add zero line
    fig.add_hline(y=0, line_dash="dash", line_color="gray")

    fig.update_layout(
        title='Baseline Delta (Cumulative Deviation from SMA)',
        height=400,
        template='plotly_dark',
        showlegend=True,
        xaxis_rangeslider_visible=False,
    )

    fig.update_yaxes(title_text="Delta (%)")

    return fig


def create_prediction_chart(df: pd.DataFrame, hmm_predictions: Dict,
                            signals: List[Dict]) -> go.Figure:
    """Create prediction chart showing predicted scenarios vs actual price."""

    if not hmm_predictions or not hmm_predictions.get('scenarios'):
        return None

    scenarios = hmm_predictions.get('scenarios', [])
    current_regime = hmm_predictions.get('current_regime', 'unknown')
    confidence = hmm_predictions.get('confidence', 0)

    # Create subplots: actual price and predicted scenarios
    fig = make_subplots(
        rows=2, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.05,
        row_heights=[0.6, 0.4],
        subplot_titles=('Actual Price with Signals', 'Regime Prediction Confidence')
    )

    # Top: Price with buy/sell markers
    fig.add_trace(
        go.Candlestick(
            x=df.index,
            open=df['open'],
            high=df['high'],
            low=df['low'],
            close=df['close'],
            name='OHLC',
            increasing_line_color='#26a69a',
            decreasing_line_color='#ef5350',
        ),
        row=1, col=1
    )

    # Add buy/sell markers
    for signal in signals:
        if signal.get('type') in ['buy', 'sell'] and 'timestamp' in signal:
            try:
                ts = pd.to_datetime(signal['timestamp'])
                closest_candle = df.iloc[(df.index - ts).abs().argsort()[:1]]
                if not closest_candle.empty:
                    price = closest_candle['close'].values[0]
                    if signal.get('type') == 'buy':
                        fig.add_trace(
                            go.Scatter(
                                x=[ts], y=[price * 0.98],
                                mode='markers', name='Buy',
                                marker=dict(symbol='triangle-up', size=10, color='#26a69a')
                            ),
                            row=1, col=1
                        )
                    else:
                        fig.add_trace(
                            go.Scatter(
                                x=[ts], y=[price * 1.02],
                                mode='markers', name='Sell',
                                marker=dict(symbol='triangle-down', size=10, color='#ef5350')
                            ),
                            row=1, col=1
                        )
            except:
                continue

    # Bottom: Regime probabilities over time (use latest prediction)
    probabilities = hmm_predictions.get('regime_probabilities', {})

    # Create regime probability bars
    regime_names = list(probabilities.keys())
    regime_values = [probabilities.get(r, 0) for r in regime_names]

    # Use the last few candles to show probability context
    n_points = min(50, len(df))
    x_range = df.index[-n_points:]

    # Add probability lines for each regime
    colors = {'bearish': '#ef5350', 'neutral': '#95a5a6', 'bullish': '#26a69a'}

    for regime, color in colors.items():
        if regime in probabilities:
            # Create a horizontal line showing current probability
            prob = probabilities[regime]
            fig.add_trace(
                go.Scatter(
                    x=x_range,
                    y=[prob * 100] * len(x_range),
                    mode='lines',
                    name=f'{regime.capitalize()} ({prob:.1%})',
                    line=dict(color=color, width=2, dash='dot')
                ),
                row=2, col=1
            )

    # Add current regime highlight
    if current_regime in colors:
        fig.add_hline(
            y=probabilities.get(current_regime, 0) * 100,
            line_color=colors[current_regime],
            line_width=3,
            row=2, col=1
        )

    fig.update_layout(
        title=f'HMM Prediction - Current Regime: {current_regime.capitalize()} (Confidence: {confidence:.1%})',
        height=550,
        template='plotly_dark',
        showlegend=True,
        xaxis_rangeslider_visible=False,
    )

    fig.update_yaxes(title_text="Price", row=1, col=1)
    fig.update_yaxes(title_text="Probability (%)", row=2, col=1)

    return fig


def create_dashboard():
    """Create and run the Streamlit dashboard."""
    st.set_page_config(
        page_title="Crypto Broker - HMM Trading Bot",
        page_icon="📊",
        layout="wide"
    )

    st.title("🤖 HMM Cryptocurrency Trading Bot")
    st.markdown("---")

    # Auto-refresh toggle
    auto_refresh = st.sidebar.checkbox("Auto-refresh (5s)", value=False)

    # Chart height control
    st.sidebar.subheader("Chart Settings")
    chart_height = st.sidebar.slider("Chart Height", min_value=300, max_value=800, value=500)
    show_volume = st.sidebar.checkbox("Show Volume", value=True)
    baseline_period = st.sidebar.slider("Baseline Period (SMA)", min_value=5, max_value=50, value=20)

    # Load state
    state = load_state()
    bot_status = state.get("bot_status", {})
    market_data = state.get("market_data", {})
    signals = state.get("signals", {})
    portfolio = state.get("portfolio", {})
    performance = state.get("performance", {})
    config = state.get("config", {})
    hmm_predictions = state.get("hmm_predictions", {})

    # Create tabs
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "📈 Dashboard",
        "🧠 HMM Predictions",
        "💼 Portfolio",
        "📊 Backtesting",
        "⚙️ Settings"
    ])

    # Main Dashboard Tab
    with tab1:
        st.header("Live Trading Dashboard")

        # Bot status indicator
        status_color = "🟢" if bot_status.get("is_running", False) else "🔴"
        status_text = "Running" if bot_status.get("is_running", False) else "Stopped"
        st.metric("Bot Status", f"{status_color} {status_text}")

        # Key metrics
        col1, col2, col3, col4 = st.columns(4)

        with col1:
            total_value = portfolio.get("total_value_usd", 10000.0)
            st.metric("Portfolio Value", f"${total_value:,.2f}")

        with col2:
            buying_power = portfolio.get("buying_power", 0.0)
            st.metric("Buying Power", f"${buying_power:,.2f}")

        with col3:
            positions = portfolio.get("positions", [])
            st.metric("Active Positions", len(positions))

        with col4:
            daily_pnl = performance.get("daily_pnl", 0.0)
            pnl_color = "🟢" if daily_pnl >= 0 else "🔴"
            st.metric("Today's P&L", f"{pnl_color} ${abs(daily_pnl):,.2f}")

        # Market data
        st.subheader("Live Market Data")
        col1, col2, col3, col4 = st.columns(4)

        with col1:
            price = market_data.get("price")
            if price:
                st.metric("Current Price", f"${price:,.2f}")
            else:
                st.metric("Current Price", "N/A")

        with col2:
            change_24h = market_data.get("price_change_24h", 0)
            if change_24h:
                color = "🟢" if change_24h >= 0 else "🔴"
                st.metric("24h Change", f"{color} ${abs(change_24h):,.2f}")
            else:
                st.metric("24h Change", "N/A")

        with col3:
            high_24h = market_data.get("high_24h")
            if high_24h:
                st.metric("24h High", f"${high_24h:,.2f}")
            else:
                st.metric("24h High", "N/A")

        with col4:
            low_24h = market_data.get("low_24h")
            if low_24h:
                st.metric("24h Low", f"${low_24h:,.2f}")
            else:
                st.metric("Low", "N/A")

        # Signal feed
        st.subheader("Recent Signal Feed")
        signal_history = signals.get("signal_history", [])

        if signal_history:
            df_signals = pd.DataFrame(signal_history[:10])
            st.dataframe(
                df_signals,
                column_config={
                    "confidence": st.column_config.ProgressColumn(
                        "Confidence",
                        format="%f",
                        min_value=0,
                        max_value=1,
                    ),
                },
                hide_index=True,
                use_container_width=True
            )
        else:
            st.info("No signals yet. Start the bot to see trading signals.")

        # Performance metrics
        st.subheader("Performance Metrics")
        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric("Total Return", f"{performance.get('total_return', 0):.2%}")

        with col2:
            st.metric("Win Rate", f"{performance.get('win_rate', 0):.2%}")

        with col3:
            st.metric("Sharpe Ratio", f"{performance.get('sharpe_ratio', 0):.2f}")

        with col4:
            st.metric("Max Drawdown", f"{performance.get('max_drawdown', 0):.2%}")

        st.markdown("---")

        # Charts Section
        st.header("📊 Financial Charts")

        # Get trading pair from config
        trading_pair = config.get("trading_pair", "BTCUSD")

        # Fetch OHLC data
        with st.spinner(f"Fetching OHLC data for {trading_pair}..."):
            df = fetch_ohlc_data(trading_pair, interval=60, count=200)

        if df.empty:
            st.warning("Could not fetch OHLC data. Make sure the trading pair is valid.")
        else:
            # Chart type selector
            chart_tabs = st.tabs(["Candlestick", "Line", "Mountain", "Baseline", "Baseline Delta", "Prediction"])

            with chart_tabs[0]:
                st.subheader("Candlestick Chart")
                fig_candle = create_candlestick_chart(df, signal_history, show_volume=show_volume)
                fig_candle.update_layout(height=chart_height)
                st.plotly_chart(fig_candle, use_container_width=True)

            with chart_tabs[1]:
                st.subheader("Line Chart")
                fig_line = create_line_chart(df, signal_history)
                fig_line.update_layout(height=chart_height)
                st.plotly_chart(fig_line, use_container_width=True)

            with chart_tabs[2]:
                st.subheader("Mountain Chart")
                fig_mountain = create_mountain_chart(df, signal_history)
                fig_mountain.update_layout(height=chart_height)
                st.plotly_chart(fig_mountain, use_container_width=True)

            with chart_tabs[3]:
                st.subheader(f"Baseline Chart (SMA {baseline_period})")
                fig_baseline = create_baseline_chart(df, signal_history, baseline_period=baseline_period)
                fig_baseline.update_layout(height=chart_height)
                st.plotly_chart(fig_baseline, use_container_width=True)

            with chart_tabs[4]:
                st.subheader("Baseline Delta Chart")
                fig_delta = create_baseline_delta_chart(df, signal_history, baseline_period=baseline_period)
                fig_delta.update_layout(height=chart_height)
                st.plotly_chart(fig_delta, use_container_width=True)

            with chart_tabs[5]:
                st.subheader("Prediction Chart")
                fig_prediction = create_prediction_chart(df, hmm_predictions, signal_history)
                if fig_prediction:
                    fig_prediction.update_layout(height=chart_height)
                    st.plotly_chart(fig_prediction, use_container_width=True)
                else:
                    st.info("No prediction data available. Start the bot to see predictions.")

    # HMM Predictions Tab
    with tab2:
        st.header("Market Regime Predictions")

        hmm = state.get("hmm_predictions", {})

        col1, col2 = st.columns(2)

        with col1:
            st.subheader("Current Regime")
            regime = hmm.get("current_regime", "Unknown")
            confidence = hmm.get("confidence")
            confidence = confidence if confidence is not None else 0.0

            fig_gauge = go.Figure(go.Indicator(
                mode="gauge+number",
                value=confidence * 100,
                domain={'x': [0, 1], 'y': [0, 1]},
                title={'text': "Prediction Confidence"},
                gauge={
                    'axis': {'range': [0, 100]},
                    'bar': {'color': "darkgreen"},
                    'steps': [
                        {'range': [0, 30], 'color': "#ffe0e0"},
                        {'range': [30, 60], 'color': "#fff8e0"},
                        {'range': [60, 100], 'color': "#e0ffe0"}
                    ]
                }
            ))
            st.plotly_chart(fig_gauge, use_container_width=True)

            st.info(f"**Current Regime:** {regime}")

        with col2:
            st.subheader("Scenario Probabilities")
            scenarios = hmm.get("scenarios", [])

            if scenarios:
                scenario_names = [s.get("name", "Unknown") for s in scenarios]
                scenario_probs = [s.get("probability", 0) for s in scenarios]

                fig_pie = px.pie(
                    names=scenario_names,
                    values=scenario_probs,
                    title="Predicted Scenarios",
                    color_discrete_sequence=px.colors.sequential.RdBu
                )
                st.plotly_chart(fig_pie, use_container_width=True)
            else:
                st.info("No scenario predictions available. Start the bot to see predictions.")

    # Portfolio Tab
    with tab3:
        st.header("Portfolio Overview")

        col1, col2 = st.columns(2)

        with col1:
            st.subheader("Current Positions")
            positions = portfolio.get("positions", [])

            if positions:
                df_positions = pd.DataFrame(positions)
                st.dataframe(df_positions, hide_index=True, use_container_width=True)
            else:
                st.info("No open positions.")

        with col2:
            st.subheader("Performance Summary")
            st.metric("Total Value", f"${portfolio.get('total_value_usd', 0):,.2f}")
            st.metric("Unrealized P&L", f"${portfolio.get('unrealized_pnl', 0):,.2f}")
            st.metric("Realized P&L", f"${portfolio.get('realized_pnl', 0):,.2f}")

    # Backtesting Tab
    with tab4:
        st.header("Backtesting Results")

        st.subheader("Configuration")
        col1, col2, col3 = st.columns(3)

        with col1:
            start_date = st.date_input("Start Date", datetime.now() - timedelta(days=90))

        with col2:
            end_date = st.date_input("End Date", datetime.now())

        with col3:
            initial_capital = st.number_input("Initial Capital", min_value=1000, value=10000, step=1000)

        if st.button("Run Backtest"):
            st.info("Running backtest... (Feature coming soon)")

        st.subheader("Latest Results")
        st.info("Run a backtest to see results.")

    # Settings Tab
    with tab5:
        st.header("Bot Settings")

        # Trading Mode Selection
        st.subheader("Trading Mode")
        current_mode = bot_status.get("mode", "paper")

        mode_col1, mode_col2 = st.columns(2)
        with mode_col1:
            if st.button("🟢 Paper Trading", use_container_width=True):
                if save_config({"mode": "paper"}):
                    st.success("Switched to PAPER trading mode. No real money at risk.")
        with mode_col2:
            if st.button("🔴 Live Trading", use_container_width=True):
                st.warning("⚠️ LIVE trading will use REAL money. Ensure you understand the risks!")
                if save_config({"mode": "live"}):
                    st.success("Switched to LIVE trading mode. Real trades will be executed.")

        st.info(f"Current Mode: **{'🟢 Paper' if current_mode == 'paper' else '🔴 Live'}**")

        st.subheader("Trading Configuration")

        col1, col2 = st.columns(2)

        with col1:
            trading_pair = st.text_input("Trading Pair", value=config.get("trading_pair", "BTCUSD"))
            max_position = st.number_input("Max Position Size ($)", min_value=1000, value=int(config.get("max_position_size_usd", 10000)))

        with col2:
            max_risk = st.number_input("Max Risk per Trade (%)", min_value=0.1, max_value=10.0, value=float(config.get("max_risk_per_trade_pct", 1.0)), step=0.1)
            initial_balance = st.number_input("Initial Balance ($)", min_value=100.0, value=float(config.get("paper_initial_balance", 10000.0)), step=100.0)

        # Circuit Breaker Settings
        st.subheader("🛡️ Circuit Breaker (Risk Protection)")

        col1, col2, col3 = st.columns(3)
        with col1:
            weekly_drawdown = st.number_input(
                "Weekly Drawdown Limit (%)",
                min_value=1.0, max_value=50.0,
                value=float(config.get("weekly_drawdown_limit_pct", 5.0)),
                step=0.5
            )
        with col2:
            max_drawdown_halt = st.number_input(
                "Max Drawdown Halt (%)",
                min_value=5.0, max_value=50.0,
                value=float(config.get("max_drawdown_halt_pct", 10.0)),
                step=1.0
            )
        with col3:
            st.number_input(
                "Max Position Size ($)",
                min_value=1000, max_value=1000000,
                value=int(config.get("max_position_size_usd", 10000)),
                step=1000
            )

        # Circuit Breaker Status Display
        st.subheader("Circuit Breaker Status")

        # Calculate current drawdown from portfolio
        total_value = portfolio.get("total_value_usd", 10000.0)
        peak_value = max(total_value, portfolio.get("realized_pnl", 0) + 10000)
        current_drawdown = ((peak_value - total_value) / peak_value) * 100 if peak_value > 0 else 0

        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Current Drawdown", f"{current_drawdown:.2f}%")
        with col2:
            st.metric("Weekly Drawdown Limit", f"{weekly_drawdown:.1f}%")
        with col3:
            st.metric("Max Drawdown Halt", f"{max_drawdown_halt:.1f}%")

        # Visual indicator
        if current_drawdown >= max_drawdown_halt:
            st.error("🚨 CIRCUIT BREAKER TRIGGERED! Trading halted. Delete lock file to resume.")
        elif current_drawdown >= weekly_drawdown:
            st.warning("⚠️ Drawdown approaching limit. Consider reducing position sizes.")
        else:
            st.success("✅ Circuit breaker: Normal operation")

        st.subheader("Trading Hours")

        trading_hours = config.get("trading_hours", {})
        hours_enabled = st.checkbox("Enable Trading Hours Restriction", value=trading_hours.get("enabled", False))

        if hours_enabled:
            col1, col2, col3 = st.columns(3)
            with col1:
                start_hour = st.number_input("Start Hour", min_value=0, max_value=23, value=trading_hours.get("start_hour", 8))
            with col2:
                end_hour = st.number_input("End Hour", min_value=0, max_value=23, value=trading_hours.get("end_hour", 17))
            with col3:
                timezone = st.selectbox("Timezone", ["EST", "PST", "UTC", "GMT"], index=["EST", "PST", "UTC", "GMT"].index(trading_hours.get("timezone", "EST")))

        st.subheader("Control")

        col1, col2 = st.columns(2)

        with col1:
            if st.button("Start Bot"):
                if save_config({"trading_enabled": True}):
                    st.success("Bot start requested. Make sure the bot is running with --mode trade.")

        with col2:
            if st.button("Stop Bot"):
                if save_config({"trading_enabled": False}):
                    st.warning("Bot stop requested. The bot will stop after completing current cycle.")

        if st.button("Save Settings"):
            new_config = {
                "trading_pair": trading_pair,
                "max_position_size_usd": max_position,
                "max_risk_per_trade_pct": max_risk,
                "paper_initial_balance": initial_balance,
                "weekly_drawdown_limit_pct": weekly_drawdown,
                "max_drawdown_halt_pct": max_drawdown_halt,
                "trading_hours": {
                    "enabled": hours_enabled,
                    "start_hour": start_hour if hours_enabled else 8,
                    "end_hour": end_hour if hours_enabled else 17,
                    "timezone": timezone if hours_enabled else "EST"
                }
            }
            if save_config(new_config):
                st.success("Settings saved! The bot will use these settings on next cycle.")

        st.markdown("---")

        # Re-initialize Portfolio Section
        st.subheader("🔄 Re-initialize Portfolio (Paper Trading)")

        col1, col2, col3 = st.columns([2, 1, 1])

        with col1:
            new_balance = st.number_input(
                "New Initial Balance ($)",
                min_value=100.0,
                max_value=1000000.0,
                value=float(config.get("paper_initial_balance", 10000.0)),
                step=100.0,
                help="Set a new initial balance for paper trading simulation. This will reset all positions and performance metrics."
            )

        with col2:
            if st.button("🔄 Reset Portfolio", use_container_width=True):
                try:
                    from src.utils.state_manager import get_state_manager
                    sm = get_state_manager()
                    sm.reset_portfolio(new_balance)
                    st.success(f"Portfolio re-initialized with ${new_balance:,.2f}")
                    st.rerun()
                except Exception as e:
                    st.error(f"Failed to reset portfolio: {e}")

        with col3:
            st.info("This will clear all positions, reset P&L, and start a fresh simulation.")

        # Display current portfolio status
        st.markdown("**Current Portfolio Status:**")
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Total Value", f"${portfolio.get('total_value_usd', 0):,.2f}")
        with col2:
            st.metric("Buying Power", f"${portfolio.get('buying_power', 0):,.2f}")
        with col3:
            st.metric("Unrealized P&L", f"${portfolio.get('unrealized_pnl', 0):,.2f}")
        with col4:
            st.metric("Realized P&L", f"${portfolio.get('realized_pnl', 0):,.2f}")


if __name__ == "__main__":
    create_dashboard()
