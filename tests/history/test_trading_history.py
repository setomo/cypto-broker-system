"""
Tests for the Trading History Recording module.
"""

import pytest
import json
from datetime import datetime, timedelta
from pathlib import Path

from src.history.trading_history import (
    TradeRecord,
    PriceSnapshot,
    TradingHistoryRecorder
)


class TestTradeRecord:
    """Test TradeRecord dataclass."""

    def test_trade_record_creation(self):
        """Test creating a TradeRecord."""
        trade = TradeRecord(
            timestamp=datetime.now().isoformat(),
            mode='bot',
            action='buy',
            price=50000.0,
            amount=0.02,
            value_usd=1000.0,
            signal_type='buy',
            confidence=0.85,
            hmm_regime='bullish',
            aggressiveness='moderate'
        )

        assert trade.mode == 'bot'
        assert trade.action == 'buy'
        assert trade.price == 50000.0
        assert trade.aggressiveness == 'moderate'

    def test_trade_record_to_dict(self):
        """Test converting TradeRecord to dictionary."""
        trade = TradeRecord(
            timestamp="2024-01-01T10:00:00",
            mode='manual',
            action='sell',
            price=55000.0,
            amount=0.01,
            value_usd=550.0,
            signal_type='sell',
            confidence=0.75,
            hmm_regime='neutral',
            pnl=250.0
        )

        data = trade.to_dict()
        assert data['mode'] == 'manual'
        assert data['action'] == 'sell'
        assert data['pnl'] == 250.0

    def test_trade_record_from_dict(self):
        """Test creating TradeRecord from dictionary."""
        data = {
            'timestamp': '2024-01-01T10:00:00',
            'mode': 'bot',
            'action': 'buy',
            'price': 48000.0,
            'amount': 0.025,
            'value_usd': 1200.0,
            'signal_type': 'buy',
            'confidence': 0.9,
            'hmm_regime': 'bullish',
            'aggressiveness': 'aggressive'
        }

        trade = TradeRecord.from_dict(data)
        assert trade.price == 48000.0
        assert trade.confidence == 0.9


class TestPriceSnapshot:
    """Test PriceSnapshot dataclass."""

    def test_price_snapshot_creation(self):
        """Test creating a PriceSnapshot."""
        snapshot = PriceSnapshot(
            timestamp=datetime.now().isoformat(),
            price=50000.0,
            hft_signal='buy',
            hft_confidence=0.8,
            hmm_regime='bullish',
            trading_mode='bot'
        )

        assert snapshot.price == 50000.0
        assert snapshot.hft_signal == 'buy'

    def test_price_snapshot_to_dict(self):
        """Test converting PriceSnapshot to dictionary."""
        snapshot = PriceSnapshot(
            timestamp="2024-01-01T10:00:00",
            price=52000.0,
            hft_signal='sell',
            hft_confidence=0.7,
            hmm_regime='bearish',
            trading_mode='manual',
            aggressiveness='conservative'
        )

        data = snapshot.to_dict()
        assert data['price'] == 52000.0
        assert data['aggressiveness'] == 'conservative'


class TestTradingHistoryRecorder:
    """Test TradingHistoryRecorder class."""

    @pytest.fixture
    def temp_recorder(self, tmp_path):
        """Create a temporary recorder for testing."""
        data_dir = tmp_path / "data"
        data_dir.mkdir(parents=True, exist_ok=True)

        recorder = TradingHistoryRecorder(str(data_dir))
        return recorder

    def test_recorder_initialization(self, temp_recorder):
        """Test recorder initialization."""
        assert temp_recorder._trades == []
        assert temp_recorder._price_snapshots == []
        assert not temp_recorder.is_recording()

    def test_start_recording(self, temp_recorder):
        """Test starting recording."""
        temp_recorder.start_recording()

        assert temp_recorder.is_recording()
        assert temp_recorder._start_time is not None

    def test_stop_recording(self, temp_recorder):
        """Test stopping recording."""
        temp_recorder.start_recording()
        temp_recorder.stop_recording()

        assert not temp_recorder.is_recording()

    def test_record_trade(self, temp_recorder):
        """Test recording a trade."""
        temp_recorder.start_recording()

        trade = temp_recorder.record_trade(
            action='buy',
            price=50000.0,
            amount=0.02,
            signal_type='buy',
            confidence=0.85,
            hmm_regime='bullish',
            mode='bot',
            aggressiveness='moderate'
        )

        assert trade is not None
        assert trade.action == 'buy'
        assert trade.price == 50000.0
        assert len(temp_recorder._trades) == 1

    def test_record_sell_with_pnl(self, temp_recorder):
        """Test recording a sell trade with P&L calculation."""
        temp_recorder.start_recording()

        # Record a buy first
        temp_recorder.record_trade(
            action='buy',
            price=50000.0,
            amount=0.02,
            signal_type='buy',
            confidence=0.85,
            hmm_regime='bullish',
            mode='bot'
        )

        # Record a sell with profit
        trade = temp_recorder.record_trade(
            action='sell',
            price=55000.0,
            amount=0.02,
            signal_type='sell',
            confidence=0.75,
            hmm_regime='neutral',
            mode='bot'
        )

        assert trade.pnl == 100.0  # (55000 - 50000) * 0.02

    def test_record_price_snapshot(self, temp_recorder):
        """Test recording a price snapshot."""
        temp_recorder.start_recording()

        snapshot = temp_recorder.record_price_snapshot(
            price=50000.0,
            hft_signal='buy',
            hft_confidence=0.8,
            hmm_regime='bullish',
            trading_mode='bot'
        )

        assert snapshot is not None
        assert snapshot.price == 50000.0
        assert len(temp_recorder._price_snapshots) == 1

    def test_get_trades_with_filter(self, temp_recorder):
        """Test getting trades with filters."""
        temp_recorder.start_recording()

        # Record trades with different modes
        temp_recorder.record_trade(
            action='buy',
            price=50000.0,
            amount=0.02,
            signal_type='buy',
            confidence=0.85,
            hmm_regime='bullish',
            mode='bot'
        )

        temp_recorder.record_trade(
            action='sell',
            price=55000.0,
            amount=0.02,
            signal_type='sell',
            confidence=0.75,
            hmm_regime='neutral',
            mode='manual'
        )

        # Filter by mode
        bot_trades = temp_recorder.get_trades(mode='bot')
        assert len(bot_trades) == 1
        assert bot_trades[0].mode == 'bot'

        # Filter by action
        buy_trades = temp_recorder.get_trades(action='buy')
        assert len(buy_trades) == 1
        assert buy_trades[0].action == 'buy'

    def test_get_snapshots_with_filter(self, temp_recorder):
        """Test getting snapshots with filters."""
        temp_recorder.start_recording()

        start_time = datetime.now() - timedelta(hours=1)

        # Record snapshots
        temp_recorder.record_price_snapshot(
            price=50000.0,
            hft_signal='buy',
            hft_confidence=0.8,
            hmm_regime='bullish',
            trading_mode='bot'
        )

        # Get all snapshots
        snapshots = temp_recorder.get_snapshots(start_time=start_time)
        assert len(snapshots) >= 1

    def test_get_statistics(self, temp_recorder):
        """Test getting statistics."""
        temp_recorder.start_recording()

        # Record some trades
        temp_recorder.record_trade(
            action='buy',
            price=50000.0,
            amount=0.02,
            signal_type='buy',
            confidence=0.85,
            hmm_regime='bullish',
            mode='bot'
        )

        temp_recorder.record_trade(
            action='sell',
            price=55000.0,
            amount=0.02,
            signal_type='sell',
            confidence=0.75,
            hmm_regime='neutral',
            mode='bot'
        )

        stats = temp_recorder.get_statistics()

        assert stats['total_trades'] == 2
        assert stats['buy_trades'] == 1
        assert stats['sell_trades'] == 1
        assert stats['bot_trades'] == 2
        assert stats['total_pnl'] == 100.0

    def test_clear_history(self, temp_recorder):
        """Test clearing history."""
        temp_recorder.start_recording()

        temp_recorder.record_trade(
            action='buy',
            price=50000.0,
            amount=0.02,
            signal_type='buy',
            confidence=0.85,
            hmm_regime='bullish',
            mode='bot'
        )

        temp_recorder.clear_history()

        assert len(temp_recorder._trades) == 0
        assert len(temp_recorder._price_snapshots) == 0
        assert not temp_recorder.is_recording()

    def test_persistence(self, temp_recorder):
        """Test that history is persisted to disk."""
        temp_recorder.start_recording()

        temp_recorder.record_trade(
            action='buy',
            price=50000.0,
            amount=0.02,
            signal_type='buy',
            confidence=0.85,
            hmm_regime='bullish',
            mode='bot'
        )

        # Create a new recorder instance
        new_recorder = TradingHistoryRecorder(temp_recorder.data_dir)

        # Verify data was loaded
        assert len(new_recorder._trades) == 1
        assert new_recorder._trades[0].price == 50000.0
