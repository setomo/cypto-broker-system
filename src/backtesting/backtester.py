"""Backtesting engine for testing strategies on historical data."""

from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
import pandas as pd
import numpy as np
from dataclasses import dataclass, field
from ..utils.logger import log
from ..strategies.base_strategy import BaseStrategy


@dataclass
class Trade:
    """Represents a single trade in backtesting."""
    entry_time: datetime
    exit_time: datetime
    entry_price: float
    exit_price: float
    side: str  # "long" or "short"
    size: float
    pnl: float
    pnl_pct: float
    signal_type: str


@dataclass
class BacktestResult:
    """Results from a backtest run."""
    total_return: float
    annualized_return: float
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown: float
    win_rate: float
    total_trades: int
    winning_trades: int
    losing_trades: int
    avg_win: float
    avg_loss: float
    profit_factor: float
    trades: List[Trade] = field(default_factory=list)
    equity_curve: List[float] = field(default_factory=list)


class Backtester:
    """
    Walk-forward backtesting engine.

    Supports:
    - Rolling window backtesting
    - Strategy performance metrics
    - Comparison against buy-and-hold benchmark
    - Different time periods (day, week, month, year)
    """

    def __init__(self, strategy: BaseStrategy, risk_free_rate: float = 0.02):
        """
        Initialize the backtester.

        Args:
            strategy: Strategy to backtest
            risk_free_rate: Annual risk-free rate for Sharpe calculation
        """
        self.strategy = strategy
        self.risk_free_rate = risk_free_rate

    def run(
        self,
        df: pd.DataFrame,
        initial_capital: float = 10000.0,
        commission_pct: float = 0.02
    ) -> BacktestResult:
        """
        Run backtest on historical data.

        Args:
            df: DataFrame with OHLCV data
            initial_capital: Starting capital
            commission_pct: Commission as percentage

        Returns:
            BacktestResult with performance metrics
        """
        log.info("Starting backtest...")

        capital = initial_capital
        position = None
        trades = []
        equity_curve = [initial_capital]
        peak_value = initial_capital

        for i in range(50, len(df)):  # Skip initial warmup period
            current_row = df.iloc[:i+1]
            current_price = df['close'].iloc[i]
            current_time = df.index[i]

            # Generate signal
            signal = self.strategy.generate_signal(
                current_row,
                current_price=current_price,
                portfolio_value=capital
            )

            # Handle position entry
            if position is None and signal.signal_type in ["buy", "strong_buy"]:
                size_pct = signal.suggested_size_pct / 100
                position_size = (capital * size_pct) / current_price

                position = {
                    "entry_time": current_time,
                    "entry_price": current_price,
                    "side": "long",
                    "size": position_size,
                    "signal": signal.signal_type
                }

            # Handle position exit
            elif position is not None:
                should_exit = False

                if signal.signal_type in ["sell", "strong_sell"]:
                    should_exit = True
                elif signal.signal_type == "hold":
                    # Check stop loss
                    if signal.stop_loss and current_price <= signal.stop_loss:
                        should_exit = True

                if should_exit:
                    exit_price = current_price
                    pnl = (exit_price - position["entry_price"]) * position["size"]
                    pnl_pct = (exit_price - position["entry_price"]) / position["entry_price"]

                    # Apply commission
                    commission = exit_price * position["size"] * (commission_pct / 100)
                    pnl -= commission

                    trade = Trade(
                        entry_time=position["entry_time"],
                        exit_time=current_time,
                        entry_price=position["entry_price"],
                        exit_price=exit_price,
                        side=position["side"],
                        size=position["size"],
                        pnl=pnl,
                        pnl_pct=pnl_pct,
                        signal_type=signal.signal_type
                    )
                    trades.append(trade)

                    capital += pnl
                    position = None

            # Track equity
            current_equity = capital
            if position:
                current_equity += position["size"] * current_price

            equity_curve.append(current_equity)

            # Update peak
            if current_equity > peak_value:
                peak_value = current_equity

        # Close any open position at the end
        if position:
            final_price = df['close'].iloc[-1]
            final_time = df.index[-1]
            pnl = (final_price - position["entry_price"]) * position["size"]
            pnl_pct = (final_price - position["entry_price"]) / position["entry_price"]

            trade = Trade(
                entry_time=position["entry_time"],
                exit_time=final_time,
                entry_price=position["entry_price"],
                exit_price=final_price,
                side=position["side"],
                size=position["size"],
                pnl=pnl,
                pnl_pct=pnl_pct,
                signal_type=position["signal"]
            )
            trades.append(trade)
            capital += pnl

        # Calculate metrics
        return self._calculate_metrics(trades, equity_curve, initial_capital)

    def _calculate_metrics(
        self,
        trades: List[Trade],
        equity_curve: List[float],
        initial_capital: float
    ) -> BacktestResult:
        """
        Calculate performance metrics from backtest results.

        Args:
            trades: List of completed trades
            equity_curve: Equity curve values
            initial_capital: Starting capital

        Returns:
            BacktestResult with all metrics
        """
        total_return = (equity_curve[-1] - initial_capital) / initial_capital

        # Calculate daily returns
        equity_series = pd.Series(equity_curve)
        daily_returns = equity_series.pct_change().dropna()

        # Annualized return
        n_days = len(equity_curve)
        annualized_return = (1 + total_return) ** (365 / n_days) - 1 if n_days > 0 else 0

        # Sharpe ratio
        if len(daily_returns) > 1 and daily_returns.std() > 0:
            daily_risk_free = self.risk_free_rate / 365
            sharpe_ratio = np.sqrt(252) * (daily_returns.mean() - daily_risk_free) / daily_returns.std()
        else:
            sharpe_ratio = 0.0

        # Sortino ratio
        downside_returns = daily_returns[daily_returns < 0]
        if len(downside_returns) > 0 and downside_returns.std() > 0:
            sortino_ratio = np.sqrt(252) * (daily_returns.mean() - daily_risk_free) / downside_returns.std()
        else:
            sortino_ratio = 0.0

        # Max drawdown
        rolling_max = equity_series.expanding().max()
        drawdowns = (equity_series - rolling_max) / rolling_max
        max_drawdown = abs(drawdowns.min())

        # Trade statistics
        total_trades = len(trades)
        winning_trades = sum(1 for t in trades if t.pnl > 0)
        losing_trades = sum(1 for t in trades if t.pnl <= 0)
        win_rate = winning_trades / total_trades if total_trades > 0 else 0

        wins = [t.pnl for t in trades if t.pnl > 0]
        losses = [t.pnl for t in trades if t.pnl <= 0]

        avg_win = np.mean(wins) if wins else 0
        avg_loss = abs(np.mean(losses)) if losses else 0

        # Profit factor
        gross_profit = sum(wins) if wins else 0
        gross_loss = abs(sum(losses)) if losses else 0
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else 0

        log.info(
            f"Backtest complete: {total_trades} trades, "
            f"return={total_return:.2%}, sharpe={sharpe_ratio:.2f}, "
            f"max_dd={max_drawdown:.2%}"
        )

        return BacktestResult(
            total_return=total_return,
            annualized_return=annualized_return,
            sharpe_ratio=sharpe_ratio,
            sortino_ratio=sortino_ratio,
            max_drawdown=max_drawdown,
            win_rate=win_rate,
            total_trades=total_trades,
            winning_trades=winning_trades,
            losing_trades=losing_trades,
            avg_win=avg_win,
            avg_loss=avg_loss,
            profit_factor=profit_factor,
            trades=trades,
            equity_curve=equity_curve
        )

    def run_walk_forward(
        self,
        df: pd.DataFrame,
        train_window_days: int = 90,
        test_window_days: int = 30,
        step_days: int = 30,
        initial_capital: float = 10000.0
    ) -> List[BacktestResult]:
        """
        Run walk-forward analysis with rolling windows.

        Args:
            df: DataFrame with OHLCV data
            train_window_days: Training window size
            test_window_days: Test window size
            step_days: Step between windows
            initial_capital: Starting capital

        Returns:
            List of BacktestResult for each fold
        """
        log.info(f"Running walk-forward analysis: train={train_window_days}d, test={test_window_days}d")

        results = []
        start_idx = 0

        # Find start index based on training window
        while start_idx < len(df):
            end_idx = start_idx + train_window_days + test_window_days

            if end_idx > len(df):
                break

            train_end = start_idx + train_window_days
            train_df = df.iloc[start_idx:train_end]
            test_df = df.iloc[train_end:end_idx]

            # Train model on training window
            if hasattr(self.strategy, 'train'):
                self.strategy.train(train_df)

            # Run backtest on test window
            result = self.run(test_df, initial_capital)
            results.append(result)

            log.info(f"Fold {len(results)}: return={result.total_return:.2%}, trades={result.total_trades}")

            start_idx += step_days

        return results

    def compare_with_benchmark(
        self,
        df: pd.DataFrame,
        initial_capital: float = 10000.0
    ) -> Dict[str, Any]:
        """
        Compare strategy performance against buy-and-hold benchmark.

        Args:
            df: DataFrame with OHLCV data
            initial_capital: Starting capital

        Returns:
            Dictionary with comparison metrics
        """
        # Run strategy backtest
        strategy_result = self.run(df, initial_capital)

        # Calculate buy-and-hold return
        bnh_return = (df['close'].iloc[-1] - df['close'].iloc[0]) / df['close'].iloc[0]

        return {
            "strategy_return": strategy_result.total_return,
            "benchmark_return": bnh_return,
            "alpha": strategy_result.total_return - bnh_return,
            "strategy_sharpe": strategy_result.sharpe_ratio,
            "strategy_max_drawdown": strategy_result.max_drawdown,
            "outperformed": strategy_result.total_return > bnh_return
        }

    def backtest_period(
        self,
        df: pd.DataFrame,
        period: str = "1M",
        initial_capital: float = 10000.0
    ) -> BacktestResult:
        """
        Backtest a specific time period.

        Args:
            df: DataFrame with OHLCV data
            period: Time period (e.g., "1D", "1W", "1M", "3M", "1Y")
            initial_capital: Starting capital

        Returns:
            BacktestResult for the specified period
        """
        # Parse period
        period_map = {
            "1D": 1,
            "1W": 7,
            "1M": 30,
            "3M": 90,
            "6M": 180,
            "1Y": 365,
            "1YEAR": 365,
            "1DAY": 1,
            "1WEEK": 7,
            "1MONTH": 30,
        }

        days = period_map.get(period.upper(), 30)

        # Get data for the period
        end_date = df.index[-1]
        start_date = end_date - timedelta(days=days)
        filtered_df = df[(df.index >= start_date) & (df.index <= end_date)]

        log.info(f"Running backtest for {period} ({days} days)")

        return self.run(filtered_df, initial_capital)
