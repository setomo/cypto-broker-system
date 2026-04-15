"""
Analytics Engine for Trading Optimization.

This module provides advanced analytics and optimization suggestions
based on trading history and price patterns.
"""

from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Tuple
from dataclasses import dataclass
from collections import defaultdict

from .trading_history import TradingHistoryRecorder, TradeRecord, PriceSnapshot
from .report_generator import ReportGenerator, ReportPeriod


@dataclass
class OptimizationSuggestion:
    """A suggestion for optimizing trading performance."""
    category: str  # 'timing', 'mode', 'aggressiveness', 'signal_threshold'
    title: str
    description: str
    potential_improvement: str  # Estimated improvement
    confidence: float  # How confident we are in this suggestion (0-1)
    details: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'category': self.category,
            'title': self.title,
            'description': self.description,
            'potential_improvement': self.potential_improvement,
            'confidence': self.confidence,
            'details': self.details
        }


@dataclass
class OptimalTrade:
    """Represents an optimal trade opportunity from historical data."""
    timestamp: str
    action: str  # 'buy' or 'sell'
    price: float
    expected_pnl: float
    reason: str


class AnalyticsEngine:
    """
    Analytics engine for trading optimization.

    Features:
    - Identify optimal entry/exit points from historical data
    - Compare actual trades vs optimal timing
    - Calculate missed opportunities
    - Generate actionable suggestions for improvement
    """

    def __init__(self, recorder: TradingHistoryRecorder):
        """
        Initialize the analytics engine.

        Args:
            recorder: TradingHistoryRecorder instance
        """
        self.recorder = recorder
        self.report_generator = ReportGenerator(recorder)

    def analyze_optimal_timing(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Analyze optimal timing for trades in the given period.

        Args:
            start_time: Start of analysis period
            end_time: End of analysis period

        Returns:
            Dictionary with optimal timing analysis
        """
        snapshots = self.recorder.get_snapshots(start_time=start_time, end_time=end_time)
        trades = self.recorder.get_trades(start_time=start_time, end_time=end_time)

        if not snapshots:
            return {'error': 'No snapshot data available'}

        # Find local minima (good buy points) and maxima (good sell points)
        local_minima = self._find_local_extrema(snapshots, 'min')
        local_maxima = self._find_local_extrema(snapshots, 'max')

        # Analyze actual trade timing vs optimal
        timing_analysis = self._analyze_trade_timing(trades, local_minima, local_maxima)

        return {
            'local_minima': [
                {'timestamp': s.timestamp, 'price': s.price}
                for s in local_minima[:10]  # Top 10 buy opportunities
            ],
            'local_maxima': [
                {'timestamp': s.timestamp, 'price': s.price}
                for s in local_maxima[:10]  # Top 10 sell opportunities
            ],
            'timing_analysis': timing_analysis
        }

    def _find_local_extrema(
        self,
        snapshots: List[PriceSnapshot],
        extremum_type: str = 'min'
    ) -> List[PriceSnapshot]:
        """Find local minima or maxima in price data."""
        if len(snapshots) < 5:
            return []

        window_size = 5
        extrema = []

        for i in range(window_size, len(snapshots) - window_size):
            center = snapshots[i]
            window = snapshots[i - window_size:i + window_size + 1]
            prices = [s.price for s in window]

            if extremum_type == 'min':
                if center.price == min(prices):
                    # Check if it's significantly lower
                    if center.price < min(prices) * 1.001:  # At least 0.1% lower
                        extrema.append(center)
            else:  # max
                if center.price == max(prices):
                    if center.price > max(prices) * 0.999:  # At least 0.1% higher
                        extrema.append(center)

        # Sort by significance (distance from average)
        avg_price = sum(s.price for s in snapshots) / len(snapshots)

        if extremum_type == 'min':
            extrema.sort(key=lambda s: (avg_price - s.price) / avg_price, reverse=True)
        else:
            extrema.sort(key=lambda s: (s.price - avg_price) / avg_price, reverse=True)

        return extrema

    def _analyze_trade_timing(
        self,
        trades: List[TradeRecord],
        local_minima: List[PriceSnapshot],
        local_maxima: List[PriceSnapshot]
    ) -> Dict[str, Any]:
        """Analyze how well actual trades timed with optimal points."""
        analysis = {
            'total_trades': len(trades),
            'well_timed_buys': 0,
            'poorly_timed_buys': 0,
            'well_timed_sells': 0,
            'poorly_timed_sells': 0,
            'avg_timing_score': 0.0
        }

        timing_scores = []

        for trade in trades:
            trade_time = datetime.fromisoformat(trade.timestamp)
            trade_price = trade.price

            if trade.action == 'buy':
                # Find nearest local minimum
                nearest_min = self._find_nearest_extremum(trade_time, local_minima, 'before')
                if nearest_min:
                    # Calculate how close the trade was to optimal buy point
                    price_diff_pct = (trade_price - nearest_min.price) / nearest_min.price
                    timing_score = max(0, 1 - price_diff_pct * 10)  # Score decreases as we miss the bottom
                    analysis['well_timed_buys'] += 1 if timing_score > 0.7 else 0
                    analysis['poorly_timed_buys'] += 1 if timing_score <= 0.7 else 0
                    timing_scores.append(timing_score)

            else:  # sell
                # Find nearest local maximum
                nearest_max = self._find_nearest_extremum(trade_time, local_maxima, 'before')
                if nearest_max:
                    price_diff_pct = (nearest_max.price - trade_price) / nearest_max.price
                    timing_score = max(0, 1 - price_diff_pct * 10)
                    analysis['well_timed_sells'] += 1 if timing_score > 0.7 else 0
                    analysis['poorly_timed_sells'] += 1 if timing_score <= 0.7 else 0
                    timing_scores.append(timing_score)

        analysis['avg_timing_score'] = sum(timing_scores) / len(timing_scores) if timing_scores else 0.0

        return analysis

    def _find_nearest_extremum(
        self,
        trade_time: datetime,
        extrema: List[PriceSnapshot],
        direction: str = 'before'
    ) -> Optional[PriceSnapshot]:
        """Find the nearest extremum before or after a given time."""
        relevant = [
            e for e in extrema
            if (direction == 'before' and datetime.fromisoformat(e.timestamp) <= trade_time)
            or (direction == 'after' and datetime.fromisoformat(e.timestamp) >= trade_time)
        ]

        if not relevant:
            return None

        # Find closest by time
        return min(
            relevant,
            key=lambda e: abs((datetime.fromisoformat(e.timestamp) - trade_time).total_seconds())
        )

    def calculate_missed_opportunities(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        """
        Calculate missed trading opportunities.

        Args:
            start_time: Start of analysis period
            end_time: End of analysis period

        Returns:
            List of missed opportunities with potential gains
        """
        snapshots = self.recorder.get_snapshots(start_time=start_time, end_time=end_time)
        trades = self.recorder.get_trades(start_time=start_time, end_time=end_time)

        if not snapshots or len(snapshots) < 10:
            return []

        missed = []

        # Find strong buy signals that weren't acted upon
        strong_buy_snapshots = [
            s for s in snapshots
            if s.hft_signal == 'buy' and s.hft_confidence > 0.7
        ]

        for buy_snapshot in strong_buy_snapshots[:20]:  # Top 20 opportunities
            buy_time = datetime.fromisoformat(buy_snapshot.timestamp)

            # Check if we had a position (i.e., we could have bought)
            # For simplicity, assume we could have bought at any time
            # Find the best sell after this buy
            future_snapshots = [
                s for s in snapshots
                if datetime.fromisoformat(s.timestamp) > buy_time
            ]

            if future_snapshots:
                # Find the best sell opportunity after this buy
                best_sell = max(future_snapshots, key=lambda s: s.price)
                sell_time = datetime.fromisoformat(best_sell.timestamp)

                # Calculate potential gain
                price_change_pct = (best_sell.price - buy_snapshot.price) / buy_snapshot.price

                if price_change_pct > 0.01:  # At least 1% gain
                    missed.append({
                        'type': 'missed_buy',
                        'buy_timestamp': buy_snapshot.timestamp,
                        'buy_price': buy_snapshot.price,
                        'sell_timestamp': best_sell.timestamp,
                        'sell_price': best_sell.price,
                        'potential_gain_pct': price_change_pct * 100,
                        'confidence': buy_snapshot.hft_confidence
                    })

        # Sort by potential gain
        missed.sort(key=lambda x: x['potential_gain_pct'], reverse=True)

        return missed[:20]  # Return top 20 missed opportunities

    def generate_optimization_suggestions(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ) -> List[OptimizationSuggestion]:
        """
        Generate optimization suggestions based on analysis.

        Args:
            start_time: Start of analysis period
            end_time: End of analysis period

        Returns:
            List of OptimizationSuggestion objects
        """
        suggestions = []

        # Get report for analysis
        report = self.report_generator.generate_report(
            period=ReportPeriod.SIX_HOURS,
            end_time=end_time
        )

        # 1. Timing-based suggestions
        timing_analysis = self.analyze_optimal_timing(start_time, end_time)
        if timing_analysis.get('avg_timing_score', 1) < 0.5:
            suggestions.append(OptimizationSuggestion(
                category='timing',
                title='Improve Trade Timing',
                description='Your trades are not well-timed with price movements. Consider waiting for pullbacks before buying.',
                potential_improvement='10-20% better entry prices',
                confidence=0.75,
                details={
                    'current_timing_score': timing_analysis.get('avg_timing_score', 0),
                    'poorly_timed_buys': timing_analysis.get('poorly_timed_buys', 0),
                    'poorly_timed_sells': timing_analysis.get('poorly_timed_sells', 0)
                }
            ))

        # 2. Mode-based suggestions
        if report.bot_performance['trade_count'] > 5 and report.manual_performance['trade_count'] > 5:
            if report.bot_performance['win_rate'] > report.manual_performance['win_rate'] + 0.15:
                suggestions.append(OptimizationSuggestion(
                    category='mode',
                    title='Use Bot Mode More',
                    description='Bot mode shows significantly better performance. Consider relying more on automated signals.',
                    potential_improvement=f"{(report.bot_performance['win_rate'] - report.manual_performance['win_rate']) * 100:.1f}% higher win rate",
                    confidence=0.8,
                    details={
                        'bot_win_rate': report.bot_performance['win_rate'],
                        'manual_win_rate': report.manual_performance['win_rate']
                    }
                ))
            elif report.manual_performance['win_rate'] > report.bot_performance['win_rate'] + 0.15:
                suggestions.append(OptimizationSuggestion(
                    category='mode',
                    title='Increase Manual Intervention',
                    description='Manual trades show better performance. Consider using manual mode for better control.',
                    potential_improvement=f"{(report.manual_performance['win_rate'] - report.bot_performance['win_rate']) * 100:.1f}% higher win rate",
                    confidence=0.8,
                    details={
                        'bot_win_rate': report.bot_performance['win_rate'],
                        'manual_win_rate': report.manual_performance['win_rate']
                    }
                ))

        # 3. Aggressiveness suggestions
        if report.aggressiveness_breakdown:
            best_agg = max(
                report.aggressiveness_breakdown.items(),
                key=lambda x: x[1].get('total_pnl', 0)
            )
            worst_agg = min(
                report.aggressiveness_breakdown.items(),
                key=lambda x: x[1].get('total_pnl', 0)
            )

            if best_agg[0] != worst_agg[0]:
                suggestions.append(OptimizationSuggestion(
                    category='aggressiveness',
                    title=f'Prefer {best_agg[0].capitalize()} Mode',
                    description=f'{best_agg[0].capitalize()} mode shows better performance than {worst_agg[0]} mode.',
                    potential_improvement=f"${abs(best_agg[1]['total_pnl'] - worst_agg[1]['total_pnl']):.2f} difference",
                    confidence=0.7,
                    details={
                        'best': best_agg,
                        'worst': worst_agg
                    }
                ))

        # 4. Signal threshold suggestions
        if report.win_rate < 0.4:
            suggestions.append(OptimizationSuggestion(
                category='signal_threshold',
                title='Increase Confidence Threshold',
                description='Low win rate suggests trading on low-confidence signals. Increase the probability threshold.',
                potential_improvement='10-15% improvement in win rate',
                confidence=0.85,
                details={
                    'current_win_rate': report.win_rate,
                    'suggested_threshold_increase': 0.05
                }
            ))
        elif report.win_rate > 0.7:
            suggestions.append(OptimizationSuggestion(
                category='signal_threshold',
                title='Consider Lowering Confidence Threshold',
                description='High win rate with few trades. You might be missing opportunities by being too selective.',
                potential_improvement='More trades with maintained quality',
                confidence=0.6,
                details={
                    'current_win_rate': report.win_rate,
                    'total_trades': report.total_trades
                }
            ))

        # 5. Regime-based suggestions
        if report.regime_performance:
            regime_pnl = {r: d.get('total_pnl', 0) for r, d in report.regime_performance.items()}
            best_regime = max(regime_pnl.items(), key=lambda x: x[1])

            if best_regime[1] > 0:
                suggestions.append(OptimizationSuggestion(
                    category='timing',
                    title=f'Trade More During {best_regime[0].capitalize()} Regime',
                    description=f'Best performance during {best_regime[0]} regime. Consider increasing activity during this regime.',
                    potential_improvement=f"${best_regime[1]:.2f} gained during {best_regime[0]} regime",
                    confidence=0.75,
                    details=report.regime_performance.get(best_regime[0], {})
                ))

        # 6. Missed opportunities analysis
        missed = self.calculate_missed_opportunities(start_time, end_time)
        if missed:
            total_missed_gain = sum(m['potential_gain_pct'] for m in missed[:10])
            suggestions.append(OptimizationSuggestion(
                category='timing',
                title='Capture Missed Opportunities',
                description=f'Detected {len(missed)} missed opportunities. Consider acting on high-confidence signals more quickly.',
                potential_improvement=f"Up to {total_missed_gain:.1f}% total potential gain from top missed opportunities",
                confidence=0.65,
                details={
                    'missed_opportunities': len(missed),
                    'top_missed': missed[:5]
                }
            ))

        # Sort by confidence
        suggestions.sort(key=lambda s: s.confidence, reverse=True)

        return suggestions

    def generate_optimal_trade_history(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ) -> List[OptimalTrade]:
        """
        Generate a list of optimal trades based on historical data.

        Args:
            start_time: Start of analysis period
            end_time: End of analysis period

        Returns:
            List of OptimalTrade objects representing the best opportunities
        """
        snapshots = self.recorder.get_snapshots(start_time=start_time, end_time=end_time)

        if len(snapshots) < 10:
            return []

        # Find local minima as buy opportunities
        buy_opportunities = self._find_local_extrema(snapshots, 'min')

        # For each buy opportunity, find the best subsequent sell
        optimal_trades = []

        for buy_snap in buy_opportunities[:10]:  # Top 10 buy opportunities
            buy_time = datetime.fromisoformat(buy_snap.timestamp)
            future_snapshots = [
                s for s in snapshots
                if datetime.fromisoformat(s.timestamp) > buy_time
            ]

            if not future_snapshots:
                continue

            # Find the best sell point (highest price within reasonable timeframe)
            # Limit to 24 hours ahead
            cutoff = buy_time + timedelta(hours=24)
            relevant_future = [
                s for s in future_snapshots
                if datetime.fromisoformat(s.timestamp) < cutoff
            ]

            if not relevant_future:
                continue

            best_sell = max(relevant_future, key=lambda s: s.price)
            sell_time = datetime.fromisoformat(best_sell.timestamp)

            # Calculate expected P&L
            price_change = best_sell.price - buy_snap.price
            price_change_pct = price_change / buy_snap.price

            # Assume a standard position size for comparison
            position_size_usd = 1000
            amount = position_size_usd / buy_snap.price
            expected_pnl = price_change * amount

            optimal_trades.append(OptimalTrade(
                timestamp=buy_snap.timestamp,
                action='buy',
                price=buy_snap.price,
                expected_pnl=expected_pnl,
                reason=f"Sell at ${best_sell.price:.2f} at {best_sell.timestamp} (+{price_change_pct*100:.2f}%)"
            ))

        # Sort by expected P&L
        optimal_trades.sort(key=lambda t: t.expected_pnl, reverse=True)

        return optimal_trades

    def compare_actual_vs_optimal(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Compare actual trading performance vs optimal timing.

        Args:
            start_time: Start of analysis period
            end_time: End of analysis period

        Returns:
            Comparison analysis
        """
        # Get actual performance
        report = self.report_generator.generate_report(
            period=ReportPeriod.SIX_HOURS,
            end_time=end_time
        )

        # Get optimal trades
        optimal_trades = self.generate_optimal_trade_history(start_time, end_time)

        # Calculate optimal P&L (assuming $1000 per trade)
        optimal_pnl = sum(t.expected_pnl for t in optimal_trades)

        # Calculate actual P&L
        actual_pnl = report.total_pnl

        # Normalize for comparison (assume similar number of trades)
        trade_count = max(report.total_trades, len(optimal_trades))
        normalized_actual = actual_pnl / (trade_count / 2) if trade_count > 0 else 0  # Approximate

        return {
            'actual_pnl': actual_pnl,
            'optimal_pnl': optimal_pnl,
            'gap': optimal_pnl - actual_pnl,
            'optimal_trade_count': len(optimal_trades),
            'actual_trade_count': report.total_trades,
            'recommendations': [
                f"Potential to gain ${optimal_pnl - actual_pnl:.2f} more with optimal timing",
                "Consider using manual mode during identified optimal buy/sell points",
                "Review signal confidence thresholds to capture more opportunities"
            ]
        }
