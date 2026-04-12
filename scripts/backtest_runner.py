#!/usr/bin/env python3
"""
Backtest Runner Script

Run backtests for different time periods to evaluate strategy performance.
Supports paper trading simulation and historical backtesting.

Usage:
    python -m scripts.backtest_runner --period 1M --pair BTCUSD
    python -m scripts.backtest_runner --period 1W --initial-capital 50000
    python -m scripts.backtest_runner --period 1Y --walk-forward
"""

import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path
import pandas as pd

from src.utils.kraken_client import KrakenClient
from src.utils.data_manager import DataManager
from src.models.regime_predictor import RegimePredictor
from src.strategies.hmm_strategy import HMMStrategy
from src.backtesting.backtester import Backtester
from src.utils.logger import setup_logger, log


def run_backtest(
    pair: str,
    period: str,
    initial_capital: float = 10000.0,
    commission_pct: float = 0.02
) -> dict:
    """
    Run a backtest for the specified period.

    Args:
        pair: Trading pair (e.g., "BTCUSD")
        period: Time period (1D, 1W, 1M, 3M, 6M, 1Y)
        initial_capital: Starting capital
        commission_pct: Commission percentage

    Returns:
        Dictionary with backtest results
    """
    log.info(f"Starting backtest for {pair}, period={period}")

    # Initialize components
    kraken_client = KrakenClient(paper_mode=True)
    data_manager = DataManager(kraken_client)

    # Fetch historical data
    days_map = {
        "1D": 1, "1W": 7, "1M": 30, "3M": 90,
        "6M": 180, "1Y": 365, "1YEAR": 365
    }
    days = days_map.get(period.upper(), 30)

    df = data_manager.fetch_ohlc_data(pair, interval=60, days=days + 30)

    # Initialize strategy and backtester
    predictor = RegimePredictor()
    strategy = HMMStrategy(predictor)

    # Train the model
    log.info("Training HMM model...")
    predictor.train(df)

    # Run backtest
    backtester = Backtester(strategy)
    result = backtester.run(df, initial_capital, commission_pct)

    # Calculate benchmark comparison
    comparison = backtester.compare_with_benchmark(df, initial_capital)

    return {
        "period": period,
        "pair": pair,
        "initial_capital": initial_capital,
        "final_value": initial_capital * (1 + result.total_return),
        "total_return": result.total_return,
        "annualized_return": result.annualized_return,
        "sharpe_ratio": result.sharpe_ratio,
        "sortino_ratio": result.sortino_ratio,
        "max_drawdown": result.max_drawdown,
        "win_rate": result.win_rate,
        "total_trades": result.total_trades,
        "winning_trades": result.winning_trades,
        "losing_trades": result.losing_trades,
        "avg_win": result.avg_win,
        "avg_loss": result.avg_loss,
        "profit_factor": result.profit_factor,
        "benchmark_return": comparison["benchmark_return"],
        "alpha": comparison["alpha"],
        "outperformed_benchmark": comparison["outperformed"],
        "timestamp": datetime.now().isoformat()
    }


def run_walk_forward(
    pair: str,
    train_days: int = 90,
    test_days: int = 30,
    step_days: int = 30,
    initial_capital: float = 10000.0
) -> dict:
    """
    Run walk-forward analysis.

    Args:
        pair: Trading pair
        train_days: Training window size
        test_days: Test window size
        step_days: Step between windows
        initial_capital: Starting capital

    Returns:
        Dictionary with walk-forward results
    """
    log.info(f"Running walk-forward analysis: train={train_days}d, test={test_days}d")

    kraken_client = KrakenClient(paper_mode=True)
    data_manager = DataManager(kraken_client)

    # Fetch enough data for walk-forward
    total_days = train_days + test_days * 5  # Allow for multiple folds
    df = data_manager.fetch_ohlc_data(pair, interval=60, days=total_days + 60)

    predictor = RegimePredictor()
    strategy = HMMStrategy(predictor)
    predictor.train(df)

    backtester = Backtester(strategy)
    results = backtester.run_walk_forward(df, train_days, test_days, step_days, initial_capital)

    # Aggregate results
    avg_return = sum(r.total_return for r in results) / len(results) if results else 0
    avg_sharpe = sum(r.sharpe_ratio for r in results) / len(results) if results else 0
    avg_win_rate = sum(r.win_rate for r in results) / len(results) if results else 0

    return {
        "method": "walk_forward",
        "pair": pair,
        "train_days": train_days,
        "test_days": test_days,
        "step_days": step_days,
        "num_folds": len(results),
        "avg_total_return": avg_return,
        "avg_sharpe_ratio": avg_sharpe,
        "avg_win_rate": avg_win_rate,
        "individual_folds": [
            {
                "fold": i + 1,
                "return": r.total_return,
                "sharpe": r.sharpe_ratio,
                "trades": r.total_trades,
                "win_rate": r.win_rate
            }
            for i, r in enumerate(results)
        ],
        "timestamp": datetime.now().isoformat()
    }


def main():
    """Main entry point for backtest runner."""
    parser = argparse.ArgumentParser(description="HMM Trading Bot Backtest Runner")

    parser.add_argument(
        "--period",
        type=str,
        default="1M",
        help="Backtest period: 1D, 1W, 1M, 3M, 6M, 1Y"
    )

    parser.add_argument(
        "--pair",
        type=str,
        default="BTCUSD",
        help="Trading pair (default: BTCUSD)"
    )

    parser.add_argument(
        "--initial-capital",
        type=float,
        default=10000.0,
        help="Initial capital (default: 10000)"
    )

    parser.add_argument(
        "--commission",
        type=float,
        default=0.02,
        help="Commission percentage (default: 0.02)"
    )

    parser.add_argument(
        "--walk-forward",
        action="store_true",
        help="Run walk-forward analysis instead of single period"
    )

    parser.add_argument(
        "--train-days",
        type=int,
        default=90,
        help="Training window days for walk-forward (default: 90)"
    )

    parser.add_argument(
        "--test-days",
        type=int,
        default=30,
        help="Test window days for walk-forward (default: 30)"
    )

    parser.add_argument(
        "--output",
        type=str,
        help="Output file for results (JSON)"
    )

    args = parser.parse_args()

    # Setup logging
    setup_logger(log_level="INFO")

    print("=" * 60)
    print("HMM Trading Bot - Backtest Results")
    print("=" * 60)

    if args.walk_forward:
        results = run_walk_forward(
            pair=args.pair,
            train_days=args.train_days,
            test_days=args.test_days,
            initial_capital=args.initial_capital
        )
    else:
        results = run_backtest(
            pair=args.pair,
            period=args.period,
            initial_capital=args.initial_capital,
            commission_pct=args.commission
        )

    # Print results
    print("\n--- Performance Summary ---")
    if "avg_total_return" in results:
        print(f"Method: Walk-Forward ({results['num_folds']} folds)")
        print(f"Average Return: {results['avg_total_return']:.2%}")
        print(f"Average Sharpe: {results['avg_sharpe_ratio']:.2f}")
        print(f"Average Win Rate: {results['avg_win_rate']:.2%}")
    else:
        print(f"Period: {results['period']}")
        print(f"Initial Capital: ${results['initial_capital']:,.2f}")
        print(f"Final Value: ${results['final_value']:,.2f}")
        print(f"Total Return: {results['total_return']:.2%}")
        print(f"Annualized Return: {results['annualized_return']:.2%}")
        print(f"Sharpe Ratio: {results['sharpe_ratio']:.2f}")
        print(f"Sortino Ratio: {results['sortino_ratio']:.2f}")
        print(f"Max Drawdown: {results['max_drawdown']:.2%}")
        print(f"Win Rate: {results['win_rate']:.2%}")
        print(f"Total Trades: {results['total_trades']}")
        print(f"Winning Trades: {results['winning_trades']}")
        print(f"Losing Trades: {results['losing_trades']}")
        print(f"Profit Factor: {results['profit_factor']:.2f}")
        print(f"Benchmark Return: {results['benchmark_return']:.2%}")
        print(f"Alpha vs Benchmark: {results['alpha']:.2%}")
        print(f"Outperformed Benchmark: {'Yes' if results['outperformed_benchmark'] else 'No'}")

    # Save to file if requested
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w') as f:
            json.dump(results, f, indent=2)
        print(f"\nResults saved to: {output_path}")

    print("\n" + "=" * 60)


if __name__ == "__main__":
    main()
