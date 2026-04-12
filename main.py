#!/usr/bin/env python3
"""
Crypto Broker System - HMM Trading Bot

A fully automated, regime-based cryptocurrency trading bot that uses
Hidden Markov Models to predict market scenarios and execute trades.
"""

import argparse
import sys
from src.utils.logger import setup_logger, log
from src.utils.config import get_config
from src.bot import TradingBot
from src.dashboard.dashboard import create_dashboard


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="HMM Cryptocurrency Trading Bot")
    parser.add_argument(
        "--mode",
        choices=["trade", "dashboard", "backtest"],
        default="trade",
        help="Operating mode: trade, dashboard, or backtest"
    )
    parser.add_argument(
        "--pair",
        default="BTCUSD",
        help="Trading pair (default: BTCUSD)"
    )
    parser.add_argument(
        "--paper",
        action="store_true",
        default=True,
        help="Enable paper trading mode (default: True)"
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Enable live trading mode (WARNING: Uses real funds)"
    )
    parser.add_argument(
        "--period",
        type=str,
        help="Backtest period (1D, 1W, 1M, 3M, 6M, 1Y)"
    )
    parser.add_argument(
        "--balance",
        type=float,
        help="Initial balance for paper trading (overrides PAPER_INITIAL_BALANCE env)"
    )

    args = parser.parse_args()

    # Configure logging
    setup_logger(log_level="INFO")

    log.info("=" * 50)
    log.info("Crypto Broker System - HMM Trading Bot")
    log.info("=" * 50)

    if args.mode == "dashboard":
        # Launch the Streamlit dashboard
        log.info("Launching dashboard...")
        import subprocess
        subprocess.run([
            sys.executable, "-m", "streamlit", "run",
            "src/dashboard/app.py"
        ])

    elif args.mode == "trade":
        # Run the trading bot
        config = get_config()
        config.trading.paper_trading = not args.live
        config.trading.trading_pair = args.pair
        if args.balance:
            config.trading.paper_initial_balance = args.balance

        log.info(f"Initial balance: ${config.trading.paper_initial_balance:,.2f}")

        bot = TradingBot(config)
        bot.initialize()
        bot.start()

    elif args.mode == "backtest":
        # Run backtesting
        import subprocess
        subprocess.run([
            sys.executable, "-m", "scripts.backtest_runner",
            "--period", args.period or "1M",
            "--pair", args.pair
        ])


if __name__ == "__main__":
    main()
