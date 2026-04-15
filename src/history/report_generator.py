"""
Report Generator for Trading History Analysis.

This module generates comprehensive reports for various time periods
including hourly, 3h, 6h, 12h, 18h, 24h, daily, and weekly reports.
"""

import json
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, asdict
from enum import Enum
from pathlib import Path

from .trading_history import TradingHistoryRecorder, TradeRecord, PriceSnapshot


class ReportPeriod(Enum):
    """Report period options."""
    HOUR = "1h"
    THREE_HOURS = "3h"
    SIX_HOURS = "6h"
    TWELVE_HOURS = "12h"
    EIGHTEEN_HOURS = "18h"
    TWENTY_FOUR_HOURS = "24h"
    DAY = "day"
    WEEK = "week"


@dataclass
class TradeSummary:
    """Summary of a single trade for the report."""
    timestamp: str
    action: str
    price: float
    amount: float
    pnl: Optional[float]
    pnl_pct: Optional[float]
    mode: str
    signal_type: str
    confidence: float
    hmm_regime: str


@dataclass
class TradingReport:
    """Comprehensive trading report."""
    report_period: str
    start_time: str
    end_time: str
    duration_hours: float

    # Trade statistics
    total_trades: int
    buy_trades: int
    sell_trades: int
    bot_trades: int
    manual_trades: int

    # Performance metrics
    total_pnl: float
    realized_pnl: float
    win_rate: float
    profitable_trades: int
    losing_trades: int
    avg_win: float
    avg_loss: float
    profit_factor: float

    # Best and worst
    best_trade: Optional[Dict[str, Any]]
    worst_trade: Optional[Dict[str, Any]]

    # Signal analysis
    signal_accuracy: Dict[str, float]
    avg_confidence: float

    # HMM regime performance
    regime_performance: Dict[str, Dict[str, Any]]

    # Mode comparison
    bot_performance: Dict[str, Any]
    manual_performance: Dict[str, Any]

    # Aggressiveness breakdown
    aggressiveness_breakdown: Dict[str, Dict[str, Any]]

    # Price analysis
    price_range: Dict[str, float]
    avg_price: float

    # Recommendations
    recommendations: List[str]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'TradingReport':
        """Create from dictionary."""
        return cls(**data)


class ReportGenerator:
    """
    Generates trading reports from recorded history.

    Supports various time periods and provides comprehensive
    analysis including performance metrics, signal accuracy,
    and optimization recommendations.
    """

    def __init__(self, recorder: TradingHistoryRecorder):
        """
        Initialize the report generator.

        Args:
            recorder: TradingHistoryRecorder instance
        """
        self.recorder = recorder

    def _get_period_delta(self, period: ReportPeriod) -> timedelta:
        """Get timedelta for report period."""
        period_map = {
            ReportPeriod.HOUR: timedelta(hours=1),
            ReportPeriod.THREE_HOURS: timedelta(hours=3),
            ReportPeriod.SIX_HOURS: timedelta(hours=6),
            ReportPeriod.TWELVE_HOURS: timedelta(hours=12),
            ReportPeriod.EIGHTEEN_HOURS: timedelta(hours=18),
            ReportPeriod.TWENTY_FOUR_HOURS: timedelta(hours=24),
            ReportPeriod.DAY: timedelta(days=1),
            ReportPeriod.WEEK: timedelta(weeks=1)
        }
        return period_map[period]

    def _get_period_hours(self, period: ReportPeriod) -> float:
        """Get period duration in hours."""
        return self._get_period_delta(period).total_seconds() / 3600

    def generate_report(
        self,
        period: ReportPeriod,
        end_time: Optional[datetime] = None
    ) -> TradingReport:
        """
        Generate a trading report for the specified period.

        Args:
            period: Report period (1h, 3h, 6h, etc.)
            end_time: End time for the report (defaults to now)

        Returns:
            TradingReport with comprehensive analysis
        """
        if end_time is None:
            end_time = datetime.now()

        start_time = end_time - self._get_period_delta(period)

        # Get filtered trades and snapshots
        trades = self.recorder.get_trades(start_time=start_time, end_time=end_time)
        snapshots = self.recorder.get_snapshots(start_time=start_time, end_time=end_time)

        return self._generate_report_from_data(
            trades=trades,
            snapshots=snapshots,
            period=period.value,
            start_time=start_time,
            end_time=end_time
        )

    def generate_custom_range_report(
        self,
        start_time: datetime,
        end_time: datetime
    ) -> TradingReport:
        """
        Generate a report for a custom date range.

        Args:
            start_time: Report start time
            end_time: Report end time

        Returns:
            TradingReport with comprehensive analysis
        """
        trades = self.recorder.get_trades(start_time=start_time, end_time=end_time)
        snapshots = self.recorder.get_snapshots(start_time=start_time, end_time=end_time)

        duration_hours = (end_time - start_time).total_seconds() / 3600

        return self._generate_report_from_data(
            trades=trades,
            snapshots=snapshots,
            period="custom",
            start_time=start_time,
            end_time=end_time,
            duration_hours=duration_hours
        )

    def _generate_report_from_data(
        self,
        trades: List[TradeRecord],
        snapshots: List[PriceSnapshot],
        period: str,
        start_time: datetime,
        end_time: datetime,
        duration_hours: Optional[float] = None
    ) -> TradingReport:
        """Generate report from pre-filtered data."""
        if duration_hours is None:
            duration_hours = (end_time - start_time).total_seconds() / 3600

        # Basic trade counts
        total_trades = len(trades)
        buy_trades = len([t for t in trades if t.action == 'buy'])
        sell_trades = len([t for t in trades if t.action == 'sell'])
        bot_trades = len([t for t in trades if t.mode == 'bot'])
        manual_trades = len([t for t in trades if t.mode == 'manual'])

        # P&L calculations
        sell_trades_with_pnl = [t for t in trades if t.pnl is not None]
        total_pnl = sum(t.pnl for t in sell_trades_with_pnl)
        realized_pnl = total_pnl  # All recorded P&L is realized

        # Win/loss analysis
        profitable = [t for t in sell_trades_with_pnl if t.pnl > 0]
        losing = [t for t in sell_trades_with_pnl if t.pnl < 0]
        profitable_count = len(profitable)
        losing_count = len(losing)
        win_rate = profitable_count / (profitable_count + losing_count) if (profitable_count + losing_count) > 0 else 0.0

        avg_win = sum(t.pnl for t in profitable) / len(profitable) if profitable else 0.0
        avg_loss = sum(t.pnl for t in losing) / len(losing) if losing else 0.0

        profit_factor = abs(avg_win * len(profitable) / (avg_loss * len(losing))) if losing and avg_loss != 0 else 0.0

        # Best and worst trades
        best_trade = None
        worst_trade = None

        if sell_trades_with_pnl:
            best = max(sell_trades_with_pnl, key=lambda t: t.pnl)
            worst = min(sell_trades_with_pnl, key=lambda t: t.pnl)

            best_trade = {
                'timestamp': best.timestamp,
                'action': best.action,
                'pnl': best.pnl,
                'price': best.price,
                'amount': best.amount
            }
            worst_trade = {
                'timestamp': worst.timestamp,
                'action': worst.action,
                'pnl': worst.pnl,
                'price': worst.price,
                'amount': worst.amount
            }

        # Signal accuracy by type
        signal_accuracy = self._calculate_signal_accuracy(trades)

        # Average confidence
        avg_confidence = sum(t.confidence for t in trades) / len(trades) if trades else 0.0

        # HMM regime performance
        regime_performance = self._calculate_regime_performance(trades)

        # Mode performance comparison
        bot_performance = self._calculate_mode_performance([t for t in trades if t.mode == 'bot'])
        manual_performance = self._calculate_mode_performance([t for t in trades if t.mode == 'manual'])

        # Aggressiveness breakdown
        aggressiveness_breakdown = self._calculate_aggressiveness_breakdown(trades)

        # Price analysis
        price_range = self._calculate_price_range(snapshots)
        avg_price = sum(s.price for s in snapshots) / len(snapshots) if snapshots else 0.0

        # Generate recommendations
        recommendations = self._generate_recommendations(
            trades=trades,
            snapshots=snapshots,
            win_rate=win_rate,
            total_pnl=total_pnl,
            bot_performance=bot_performance,
            manual_performance=manual_performance,
            regime_performance=regime_performance
        )

        return TradingReport(
            report_period=period,
            start_time=start_time.isoformat(),
            end_time=end_time.isoformat(),
            duration_hours=duration_hours,
            total_trades=total_trades,
            buy_trades=buy_trades,
            sell_trades=sell_trades,
            bot_trades=bot_trades,
            manual_trades=manual_trades,
            total_pnl=total_pnl,
            realized_pnl=realized_pnl,
            win_rate=win_rate,
            profitable_trades=profitable_count,
            losing_trades=losing_count,
            avg_win=avg_win,
            avg_loss=avg_loss,
            profit_factor=profit_factor,
            best_trade=best_trade,
            worst_trade=worst_trade,
            signal_accuracy=signal_accuracy,
            avg_confidence=avg_confidence,
            regime_performance=regime_performance,
            bot_performance=bot_performance,
            manual_performance=manual_performance,
            aggressiveness_breakdown=aggressiveness_breakdown,
            price_range=price_range,
            avg_price=avg_price,
            recommendations=recommendations
        )

    def _calculate_signal_accuracy(self, trades: List[TradeRecord]) -> Dict[str, float]:
        """Calculate accuracy by signal type."""
        signal_trades = {}
        signal_wins = {}

        for trade in trades:
            if trade.pnl is not None:
                signal = trade.signal_type
                if signal not in signal_trades:
                    signal_trades[signal] = 0
                    signal_wins[signal] = 0
                signal_trades[signal] += 1
                if trade.pnl > 0:
                    signal_wins[signal] += 1

        accuracy = {}
        for signal in signal_trades:
            accuracy[signal] = signal_wins[signal] / signal_trades[signal] if signal_trades[signal] > 0 else 0.0

        return accuracy

    def _calculate_regime_performance(self, trades: List[TradeRecord]) -> Dict[str, Dict[str, Any]]:
        """Calculate performance by HMM regime."""
        regime_trades = {}

        for trade in trades:
            regime = trade.hmm_regime
            if regime not in regime_trades:
                regime_trades[regime] = {'pnl': 0, 'count': 0, 'wins': 0}
            regime_trades[regime]['pnl'] += trade.pnl if trade.pnl else 0
            regime_trades[regime]['count'] += 1
            if trade.pnl and trade.pnl > 0:
                regime_trades[regime]['wins'] += 1

        performance = {}
        for regime, data in regime_trades.items():
            performance[regime] = {
                'total_pnl': data['pnl'],
                'trade_count': data['count'],
                'win_rate': data['wins'] / data['count'] if data['count'] > 0 else 0.0
            }

        return performance

    def _calculate_mode_performance(self, trades: List[TradeRecord]) -> Dict[str, Any]:
        """Calculate performance for a specific mode."""
        if not trades:
            return {
                'trade_count': 0,
                'total_pnl': 0.0,
                'win_rate': 0.0,
                'avg_pnl': 0.0
            }

        trades_with_pnl = [t for t in trades if t.pnl is not None]
        total_pnl = sum(t.pnl for t in trades_with_pnl)
        wins = len([t for t in trades_with_pnl if t.pnl > 0])
        losses = len([t for t in trades_with_pnl if t.pnl < 0])

        return {
            'trade_count': len(trades),
            'total_pnl': total_pnl,
            'win_rate': wins / len(trades_with_pnl) if trades_with_pnl else 0.0,
            'avg_pnl': total_pnl / len(trades_with_pnl) if trades_with_pnl else 0.0,
            'profitable': wins,
            'losing': losses
        }

    def _calculate_aggressiveness_breakdown(self, trades: List[TradeRecord]) -> Dict[str, Dict[str, Any]]:
        """Calculate performance breakdown by aggressiveness level."""
        agg_trades = {}

        for trade in trades:
            if trade.aggressiveness:
                agg = trade.aggressiveness
                if agg not in agg_trades:
                    agg_trades[agg] = {'pnl': 0, 'count': 0, 'wins': 0}
                agg_trades[agg]['pnl'] += trade.pnl if trade.pnl else 0
                agg_trades[agg]['count'] += 1
                if trade.pnl and trade.pnl > 0:
                    agg_trades[agg]['wins'] += 1

        breakdown = {}
        for agg, data in agg_trades.items():
            breakdown[agg] = {
                'total_pnl': data['pnl'],
                'trade_count': data['count'],
                'win_rate': data['wins'] / data['count'] if data['count'] > 0 else 0.0
            }

        return breakdown

    def _calculate_price_range(self, snapshots: List[PriceSnapshot]) -> Dict[str, float]:
        """Calculate price range from snapshots."""
        if not snapshots:
            return {'min': 0, 'max': 0, 'range': 0}

        prices = [s.price for s in snapshots]
        min_price = min(prices)
        max_price = max(prices)

        return {
            'min': min_price,
            'max': max_price,
            'range': max_price - min_price
        }

    def _generate_recommendations(
        self,
        trades: List[TradeRecord],
        snapshots: List[PriceSnapshot],
        win_rate: float,
        total_pnl: float,
        bot_performance: Dict[str, Any],
        manual_performance: Dict[str, Any],
        regime_performance: Dict[str, Dict[str, Any]]
    ) -> List[str]:
        """Generate actionable recommendations based on analysis."""
        recommendations = []

        # Mode comparison recommendation
        if bot_performance['trade_count'] > 0 and manual_performance['trade_count'] > 0:
            if bot_performance['win_rate'] > manual_performance['win_rate'] + 0.1:
                recommendations.append(
                    "Bot mode shows higher win rate than manual mode. Consider using bot mode more frequently."
                )
            elif manual_performance['win_rate'] > bot_performance['win_rate'] + 0.1:
                recommendations.append(
                    "Manual mode shows higher win rate than bot mode. Consider more manual intervention."
                )

        # Regime-based recommendations
        best_regime = max(regime_performance.items(), key=lambda x: x[1]['win_rate'], default=(None, {'win_rate': 0}))
        if best_regime[0]:
            recommendations.append(
                f"Best performance during {best_regime[0]} regime (win rate: {best_regime[1]['win_rate']:.1%}). "
                "Consider increasing trade frequency during this regime."
            )

        # Win rate recommendations
        if win_rate < 0.4 and total_pnl < 0:
            recommendations.append(
                "Low win rate with losses detected. Consider increasing confidence threshold or reducing trade frequency."
            )
        elif win_rate > 0.6:
            recommendations.append(
                "Good win rate achieved. Consider increasing position sizes to maximize gains."
            )

        # Aggressiveness recommendations
        agg_trades = [t for t in trades if t.aggressiveness]
        if agg_trades:
            agg_pnl = {}
            for t in agg_trades:
                if t.aggressiveness not in agg_pnl:
                    agg_pnl[t.aggressiveness] = 0
                agg_pnl[t.aggressiveness] += t.pnl if t.pnl else 0

            best_agg = max(agg_pnl.items(), key=lambda x: x[1])
            recommendations.append(
                f"Best performance with {best_agg[0]} mode (total P&L: ${best_agg[1]:.2f}). "
                "Consider using this aggressiveness level more often."
            )

        # Price-based recommendations from snapshots
        if len(snapshots) >= 10:
            prices = [s.price for s in snapshots]
            avg_price = sum(prices) / len(prices)

            # Find good buy opportunities (price below average with buy signals)
            good_buys = [s for s in snapshots if s.price < avg_price * 0.98 and s.hft_signal == 'buy']
            if good_buys:
                avg_buy_price = sum(s.price for s in good_buys) / len(good_buys)
                recommendations.append(
                    f"Good buying opportunities occurred around ${avg_buy_price:.2f} "
                    f"({len(good_buys)} instances detected)."
                )

            # Find good sell opportunities (price above average with sell signals)
            good_sells = [s for s in snapshots if s.price > avg_price * 1.02 and s.hft_signal == 'sell']
            if good_sells:
                avg_sell_price = sum(s.price for s in good_sells) / len(good_sells)
                recommendations.append(
                    f"Good selling opportunities occurred around ${avg_sell_price:.2f} "
                    f"({len(good_sells)} instances detected)."
                )

        # General recommendations based on total P&L
        if total_pnl > 0:
            recommendations.append(
                "Positive returns achieved. Continue current strategy while monitoring for regime changes."
            )
        elif total_pnl < 0:
            recommendations.append(
                "Negative returns detected. Review signal thresholds and consider reducing position sizes."
            )

        return recommendations

    def save_report(self, report: TradingReport, filename: Optional[str] = None) -> str:
        """
        Save report to a JSON file.

        Args:
            report: TradingReport to save
            filename: Optional custom filename

        Returns:
            Path to saved file
        """
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"report_{report.report_period}_{timestamp}.json"

        filepath = Path("data/reports") / filename
        filepath.parent.mkdir(parents=True, exist_ok=True)

        with open(filepath, 'w') as f:
            json.dump(report.to_dict(), f, indent=2)

        return str(filepath)
