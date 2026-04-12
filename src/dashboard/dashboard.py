"""Streamlit dashboard for the trading bot."""

import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
import numpy as np
from datetime import datetime
from typing import Optional, Dict, Any, List
from ..models.models import HMMOutput, TradeSignal, PortfolioState, BacktestResult
from ..utils.logger import setup_logger


def create_dashboard():
    """Create and run the Streamlit dashboard."""
    st.set_page_config(
        page_title="Crypto Broker - HMM Trading Bot",
        page_icon="📊",
        layout="wide"
    )

    st.title("🤖 HMM Cryptocurrency Trading Bot")
    st.markdown("---")

    # Create tabs
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "📈 Dashboard",
        "🧠 HMM Predictions",
        "💼 Portfolio",
        "📊 Backtesting",
        "⚙️ Settings"
    ])

    with tab1:
        render_dashboard_tab()

    with tab2:
        render_predictions_tab()

    with tab3:
        render_portfolio_tab()

    with tab4:
        render_backtesting_tab()

    with tab5:
        render_settings_tab()


def render_dashboard_tab():
    """Render the main dashboard tab."""
    st.header("Live Trading Dashboard")

    # Placeholder metrics - in production, these would come from the bot
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric("Portfolio Value", "$10,245.32", "+2.45%")
    with col2:
        st.metric("Buying Power", "$8,196.26", "-1.20%")
    with col3:
        st.metric("Active Positions", "2", "+1")
    with col4:
        st.metric("Today's P&L", "+$124.50", "+1.23%")

    # Recent signals
    st.subheader("Recent Signal Feed")

    # Sample signal data
    signals_data = {
        "Timestamp": [
            "2024-01-15 10:30",
            "2024-01-15 09:45",
            "2024-01-15 09:00",
            "2024-01-14 16:30",
        ],
        "Pair": ["BTCUSD", "ETHUSD", "BTCUSD", "SOLUSD"],
        "Signal": ["BUY", "HOLD", "SELL", "BUY"],
        "Confidence": [0.85, 0.45, 0.72, 0.68],
        "Regime": ["bullish", "neutral", "bearish", "bullish"]
    }

    df_signals = pd.DataFrame(signals_data)
    st.dataframe(
        df_signals,
        column_config={
            "Confidence": st.column_config.ProgressColumn(
                "Confidence",
                format="%f",
                min_value=0,
                max_value=1,
            ),
        },
        hide_index=True,
        use_container_width=True
    )


def render_predictions_tab():
    """Render the HMM predictions tab."""
    st.header("Market Regime Predictions")

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Current Regime")

        # Current regime gauge
        fig_gauge = go.Figure(go.Indicator(
            mode="gauge+number",
            value=72,
            domain={'x': [0, 1], 'y': [0, 1]},
            title={'text': "Bullish Confidence"},
            gauge={
                'axis': {'range': [0, 100]},
                'bar': {'color': "darkgreen"},
                'steps': [
                    {'range': [0, 30], 'color': "#ffe0e0"},
                    {'range': [30, 60], 'color': "#fff8e0"},
                    {'range': [60, 100], 'color': "#e0ffe0"}
                ],
                'threshold': {
                    'line': {'color': "red", 'width': 4},
                    'thickness': 0.75,
                    'value': 90
                }
            }
        ))
        st.plotly_chart(fig_gauge, use_container_width=True)

    with col2:
        st.subheader("Scenario Probabilities")

        # Scenario pie chart
        scenarios = {
            "Uptrend Continuation": 0.55,
            "Sideways Consolidation": 0.30,
            "Reversal": 0.15
        }

        fig_pie = px.pie(
            names=list(scenarios.keys()),
            values=list(scenarios.values()),
            title="Predicted Scenarios",
            color_discrete_sequence=px.colors.sequential.RdYlGn
        )
        st.plotly_chart(fig_pie, use_container_width=True)

    # Regime history
    st.subheader("Regime History")

    # Generate sample regime history
    dates = pd.date_range(end=datetime.now(), periods=30, freq='D')
    regimes = np.random.choice(['bullish', 'neutral', 'bearish'], size=30, p=[0.4, 0.35, 0.25])

    fig_regime = go.Figure()
    fig_regime.add_trace(go.Scatter(
        x=dates,
        y=[1 if r == 'bullish' else (0 if r == 'neutral' else -1) for r in regimes],
        mode='markers+lines',
        marker=dict(
            color=['green' if r == 'bullish' else 'gray' if r == 'neutral' else 'red' for r in regimes],
            size=10
        ),
        name='Regime'
    ))

    fig_regime.update_layout(
        yaxis=dict(
            tickmode='array',
            tickvals=[-1, 0, 1],
            ticktext=['Bearish', 'Neutral', 'Bullish']
        ),
        height=300
    )

    st.plotly_chart(fig_regime, use_container_width=True)


def render_portfolio_tab():
    """Render the portfolio tab."""
    st.header("Portfolio Overview")

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Current Positions")

        positions_data = {
            "Symbol": ["BTCUSD", "ETHUSD"],
            "Side": ["Long", "Long"],
            "Size": ["0.15", "2.5"],
            "Entry Price": ["$42,150", "$2,245"],
            "Current Price": ["$43,200", "$2,280"],
            "P&L": ["+$157.50", "+$87.50"],
            "P&L %": ["+2.49%", "+1.56%"]
        }

        df_positions = pd.DataFrame(positions_data)
        st.dataframe(df_positions, hide_index=True, use_container_width=True)

    with col2:
        st.subheader("Performance Metrics")

        metrics_data = {
            "Metric": ["Total Return", "Sharpe Ratio", "Win Rate", "Max Drawdown", "Total Trades"],
            "Value": ["+24.5%", "1.85", "62%", "-8.2%", "47"]
        }

        df_metrics = pd.DataFrame(metrics_data)
        st.dataframe(df_metrics, hide_index=True, use_container_width=True)

    # Equity curve
    st.subheader("Equity Curve")

    # Generate sample equity curve
    days = pd.date_range(end=datetime.now(), periods=90, freq='D')
    equity = 10000 * np.cumprod(1 + np.random.normal(0.001, 0.02, 90))

    fig_equity = go.Figure()
    fig_equity.add_trace(go.Scatter(
        x=days,
        y=equity,
        mode='lines',
        name='Portfolio Value',
        line=dict(color='green', width=2)
    ))

    fig_equity.update_layout(
        xaxis_title="Date",
        yaxis_title="Portfolio Value ($)",
        height=300
    )

    st.plotly_chart(fig_equity, use_container_width=True)


def render_backtesting_tab():
    """Render the backtesting tab."""
    st.header("Backtesting Results")

    # Backtest configuration
    st.subheader("Configuration")

    col1, col2, col3 = st.columns(3)

    with col1:
        start_date = st.date_input("Start Date", datetime.now() - timedelta(days=90))
    with col2:
        end_date = st.date_input("End Date", datetime.now())
    with col3:
        initial_capital = st.number_input("Initial Capital", min_value=1000, value=10000, step=1000)

    if st.button("Run Backtest"):
        st.info("Running backtest...")
        # In production, this would call the backtester

    # Sample backtest results
    st.subheader("Latest Backtest Results")

    results = {
        "Metric": [
            "Total Return", "Annualized Return", "Sharpe Ratio",
            "Sortino Ratio", "Max Drawdown", "Win Rate", "Total Trades"
        ],
        "Value": [
            "+18.5%", "+24.2%", "1.65", "2.10", "-12.3%", "58%", "32"
        ]
    }

    df_results = pd.DataFrame(results)
    st.dataframe(df_results, hide_index=True, use_container_width=True)

    # Comparison with benchmark
    st.subheader("Strategy vs Buy & Hold")

    comparison_data = {
        "Strategy": ["HMM Strategy", "Buy & Hold"],
        "Return": ["+18.5%", "+12.3%"],
        "Max Drawdown": ["-12.3%", "-18.5%"],
        "Sharpe": ["1.65", "0.85"]
    }

    df_comparison = pd.DataFrame(comparison_data)
    st.bar_chart(df_comparison.set_index("Strategy"), height=300)


def render_settings_tab():
    """Render the settings tab."""
    st.header("Bot Settings")

    st.subheader("Trading Configuration")

    col1, col2 = st.columns(2)

    with col1:
        st.text_input("Trading Pair", value="BTCUSD")
        st.number_input("Data Interval (seconds)", min_value=10, value=60)
        st.number_input("Max Position Size ($)", min_value=1000, value=10000)

    with col2:
        st.number_input("Max Risk per Trade (%)", min_value=0.1, max_value=10.0, value=1.0, step=0.1)
        st.number_input("Weekly Drawdown Limit (%)", min_value=1.0, max_value=20.0, value=5.0, step=0.5)
        st.number_input("HMM Retrain Interval (hours)", min_value=1, value=24)

    st.subheader("Trading Mode")

    mode = st.radio(
        "Select Trading Mode",
        ["Paper Trading (Recommended)", "Live Trading"],
        help="Paper trading uses simulated money. Live trading uses real funds."
    )

    st.warning("⚠️ Live trading involves real financial risk. Use at your own discretion.")

    if st.button("Save Settings"):
        st.success("Settings saved!")
