"""
Tests for the Report Generator module.
"""

import pytest
import json
from datetime import datetime, timedelta

from src.history.trading_history import TradeRecord, PriceSnapshot, TradingHistoryRecorder
from src.history.report_generator import ReportGenerator, ReportPeriod, TradingReport


@pytest.fixture
def sample_recorder(tmp_path):
    """Create a recorder with sample data for testing."""
    from pathlib import Path

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    recorder = TradingHistoryRecorder(str(data_dir))
    recorder.start_recording()

    # Add sample trades
    base_time = datetime.now() - timedelta(hours=6)

    # Buy trades
    for i in range(3):
        recorder.record_trade(
            action='buy',
            price=50000.0 + (i * 1000),
            amount=0.02,
            signal_type='buy',
            confidence=0.8 + (i * 0.05),
            hmm_regime='bullish',
            mode='bot',
            aggressiveness='moderate'
        )

    # Sell trades with P&L
    recorder.record_trade(
        action='sell',
        price=55000.0,
        amount=0.02,
        signal_type='sell',
        confidence=0.75,
        hmm_regime='neutral',
        mode='bot',
        aggressiveness='moderate'
    )

    recorder.record_trade(
        action='sell',
        price=48000.0,
        amount=0.02,
        signal_type='sell',
        confidence=0.7,
        hmm_regime='bearish',
        mode='manual',
        aggressiveness='conservative'
    )

    # Add price snapshots
    for i in range(10):
        recorder.record_price_snapshot(
            price=50000.0 + (i * 500),
            hft_signal='buy' if i < 5 else 'sell',
            hft_confidence=0.75,
            hmm_regime='bullish' if i < 5 else 'neutral',
            trading_mode='bot'
        )

    recorder.stop_recording()

    return recorder


class TestReportGenerator:
    """Test ReportGenerator class."""

    def test_report_period_enum(self):
        """Test ReportPeriod enum values."""
        assert ReportPeriod.HOUR.value == "1h"
        assert ReportPeriod.SIX_HOURS.value == "6h"
        assert ReportPeriod.DAY.value == "day"
        assert ReportPeriod.WEEK.value == "week"

    def test_generate_report(self, sample_recorder):
        """Test generating a report."""
        generator = ReportGenerator(sample_recorder)
        report = generator.generate_report(ReportPeriod.SIX_HOURS)

        assert isinstance(report, TradingReport)
        assert report.total_trades >= 2
        assert report.total_pnl is not None

    def test_report_contains_expected_fields(self, sample_recorder):
        """Test that report contains all expected fields."""
        generator = ReportGenerator(sample_recorder)
        report = generator.generate_report(ReportPeriod.SIX_HOURS)

        # Check basic fields
        assert report.total_trades > 0
        assert report.buy_trades >= 0
        assert report.sell_trades >= 0
        assert report.bot_trades >= 0
        assert report.manual_trades >= 0

        # Check performance metrics
        assert report.total_pnl is not None
        assert report.win_rate >= 0 and report.win_rate <= 1
        assert report.profitable_trades >= 0
        assert report.losing_trades >= 0

        # Check signal analysis
        assert report.avg_confidence >= 0 and report.avg_confidence <= 1
        assert isinstance(report.signal_accuracy, dict)

        # Check regime performance
        assert isinstance(report.regime_performance, dict)

        # Check mode performance
        assert isinstance(report.bot_performance, dict)
        assert isinstance(report.manual_performance, dict)

    def test_win_rate_calculation(self, sample_recorder):
        """Test win rate calculation."""
        generator = ReportGenerator(sample_recorder)
        report = generator.generate_report(ReportPeriod.SIX_HOURS)

        # Win rate is calculated only from sell trades with P&L
        # Only sell trades that close a position have P&L calculated
        # The test data has 3 buys and 2 sells, but only sells with open positions get P&L
        assert report.win_rate >= 0 and report.win_rate <= 1
        # At least one profitable trade should exist from the test data
        assert report.profitable_trades >= 1
        # Total trades should match
        assert report.total_trades == 5
        assert report.buy_trades == 3
        assert report.sell_trades == 2

    def test_pnl_calculation(self, sample_recorder):
        """Test P&L calculation."""
        generator = ReportGenerator(sample_recorder)
        report = generator.generate_report(ReportPeriod.SIX_HOURS)

        # First sell: (55000 - 50000) * 0.02 = 100
        # Second sell: (48000 - 50000) * 0.02 = -40
        # Total: 60
        assert report.total_pnl == 60.0

    def test_report_to_dict(self, sample_recorder):
        """Test converting report to dictionary."""
        generator = ReportGenerator(sample_recorder)
        report = generator.generate_report(ReportPeriod.SIX_HOURS)

        report_dict = report.to_dict()

        assert 'total_trades' in report_dict
        assert 'total_pnl' in report_dict
        assert 'win_rate' in report_dict

    def test_save_report(self, sample_recorder, tmp_path):
        """Test saving report to file."""
        generator = ReportGenerator(sample_recorder)
        report = generator.generate_report(ReportPeriod.SIX_HOURS)

        filepath = generator.save_report(report, "test_report.json")

        # Verify file was created
        import os
        assert os.path.exists(filepath)

        # Verify file contains valid JSON
        with open(filepath, 'r') as f:
            saved_data = json.load(f)
            assert saved_data['total_trades'] == report.total_trades

    def test_custom_range_report(self, sample_recorder):
        """Test generating report for custom date range."""
        generator = ReportGenerator(sample_recorder)

        end_time = datetime.now()
        start_time = end_time - timedelta(hours=3)

        report = generator.generate_custom_range_report(start_time, end_time)

        assert isinstance(report, TradingReport)
        assert report.duration_hours <= 3

    def test_aggressiveness_breakdown(self, sample_recorder):
        """Test aggressiveness breakdown in report."""
        generator = ReportGenerator(sample_recorder)
        report = generator.generate_report(ReportPeriod.SIX_HOURS)

        # We have trades with 'moderate' and 'conservative' aggressiveness
        assert isinstance(report.aggressiveness_breakdown, dict)

    def test_price_range_calculation(self, sample_recorder):
        """Test price range calculation."""
        generator = ReportGenerator(sample_recorder)
        report = generator.generate_report(ReportPeriod.SIX_HOURS)

        assert 'min' in report.price_range
        assert 'max' in report.price_range
        assert 'range' in report.price_range
