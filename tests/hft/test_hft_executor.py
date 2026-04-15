"""
Tests for HFT Executor module.

Run with:
    python -m pytest tests/hft/test_hft_executor.py -v
"""

import pytest
from datetime import datetime

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.hft.hft_executor import HFTEditor, HFTOrder, PositionState
from src.hft.hft_models import HFTSignal, SignalType


class TestHFTEditorInitialization:
    """Tests for HFTEditor initialization."""

    def test_default_initialization(self):
        """Test default initialization values."""
        executor = HFTEditor()

        assert executor.max_position_size_usd == 5000.0
        assert executor.min_order_size_usd == 10.0
        assert executor.accumulation_enabled is True
        assert executor.limit_order_offset_pct == 0.5
        assert executor.quote_balance == 10000.0

    def test_custom_initialization(self):
        """Test initialization with custom parameters."""
        executor = HFTEditor(
            max_position_size_usd=10000.0,
            min_order_size_usd=25.0,
            accumulation_enabled=False,
            limit_order_offset_pct=1.0,
            initial_quote_balance=50000.0
        )

        assert executor.max_position_size_usd == 10000.0
        assert executor.min_order_size_usd == 25.0
        assert executor.accumulation_enabled is False
        assert executor.limit_order_offset_pct == 1.0
        assert executor.quote_balance == 50000.0


class TestOrderExecution:
    """Tests for order execution."""

    def test_buy_signal_execution(self):
        """Test buy signal execution."""
        executor = HFTEditor(max_position_size_usd=5000.0)

        signal = HFTSignal(
            timestamp=datetime.now(),
            signal_type=SignalType.BUY,
            confidence=0.8,
            expected_return=0.05
        )

        order = executor.execute_signal(signal, current_price=50000.0)

        assert order is not None
        assert order.side == 'buy'
        assert order.amount > 0
        assert order.status == 'filled'

        # Verify position updated
        assert executor._position.base_asset_held > 0
        assert executor.quote_balance < 10000.0

    def test_sell_signal_execution(self):
        """Test sell signal execution after a buy."""
        executor = HFTEditor(max_position_size_usd=5000.0)

        # First buy
        buy_signal = HFTSignal(
            timestamp=datetime.now(),
            signal_type=SignalType.BUY,
            confidence=0.8
        )
        executor.execute_signal(buy_signal, current_price=50000.0)

        # Then sell
        sell_signal = HFTSignal(
            timestamp=datetime.now(),
            signal_type=SignalType.SELL,
            confidence=0.8
        )
        order = executor.execute_signal(sell_signal, current_price=51000.0)

        assert order is not None
        assert order.side == 'sell'
        # Position should be nearly zero after sell (allowing for floating point)
        assert executor._position.base_asset_held < 0.001

    def test_hold_signal_no_action(self):
        """Test that HOLD signals don't execute orders."""
        executor = HFTEditor()

        signal = HFTSignal(
            timestamp=datetime.now(),
            signal_type=SignalType.HOLD,
            confidence=0.9
        )

        order = executor.execute_signal(signal, current_price=50000.0)

        assert order is None
        assert executor._position.base_asset_held == 0.0

    def test_low_confidence_filtered(self):
        """Test that low confidence signals are filtered."""
        executor = HFTEditor()

        signal = HFTSignal(
            timestamp=datetime.now(),
            signal_type=SignalType.BUY,
            confidence=0.5  # Below 0.6 threshold
        )

        order = executor.execute_signal(signal, current_price=50000.0)

        assert order is None

    def test_insufficient_balance_prevents_buy(self):
        """Test that insufficient quote balance prevents buy."""
        executor = HFTEditor(
            max_position_size_usd=100000.0,  # Large max to trigger balance check
            initial_quote_balance=100.0  # Small balance
        )

        signal = HFTSignal(
            timestamp=datetime.now(),
            signal_type=SignalType.BUY,
            confidence=0.9
        )

        order = executor.execute_signal(signal, current_price=50000.0)

        # Should fail due to insufficient balance
        assert order is None


class TestPositionTracking:
    """Tests for position tracking."""

    def test_position_state_after_buy(self):
        """Test position state after buy."""
        executor = HFTEditor()

        signal = HFTSignal(
            timestamp=datetime.now(),
            signal_type=SignalType.BUY,
            confidence=0.8
        )
        executor.execute_signal(signal, current_price=50000.0)

        position = executor.get_position()

        assert position.base_asset_held > 0
        # Check that quote balance was reduced (via executor, not position)
        assert executor.quote_balance < 10000.0
        assert position.entry_price is not None
        assert position.entry_price > 0

    def test_net_delta_tracking(self):
        """Test net delta tracking."""
        executor = HFTEditor()

        # Buy
        executor.execute_signal(
            HFTSignal(timestamp=datetime.now(), signal_type=SignalType.BUY, confidence=0.8),
            50000.0
        )

        initial_delta = executor.get_position().net_delta

        # Sell half
        executor.execute_signal(
            HFTSignal(timestamp=datetime.now(), signal_type=SignalType.SELL, confidence=0.8),
            51000.0
        )

        final_delta = executor.get_position().net_delta

        # Delta should be reduced after sell
        assert final_delta < initial_delta

    def test_realized_pnl_calculation(self):
        """Test realized P&L calculation."""
        executor = HFTEditor()

        # Buy at 50000
        executor.execute_signal(
            HFTSignal(timestamp=datetime.now(), signal_type=SignalType.BUY, confidence=0.8),
            50000.0
        )

        # Sell at 52000 (profit)
        executor.execute_signal(
            HFTSignal(timestamp=datetime.now(), signal_type=SignalType.SELL, confidence=0.8),
            52000.0
        )

        position = executor.get_position()

        # Should have positive realized P&L
        assert position.realized_pnl > 0


class TestAccumulationStrategy:
    """Tests for asset accumulation strategy."""

    def test_accumulation_buy_on_peak(self):
        """Test accumulation buy is placed after sell at peak."""
        executor = HFTEditor(
            accumulation_enabled=True,
            limit_order_offset_pct=1.0
        )

        # Build up price history to create a peak
        for i in range(15):
            price = 50000.0 + i * 100
            executor._price_history.append(price)

        # Buy first
        executor.execute_signal(
            HFTSignal(timestamp=datetime.now(), signal_type=SignalType.BUY, confidence=0.8),
            51400.0
        )

        # Sell at peak
        sell_order = executor.execute_signal(
            HFTSignal(timestamp=datetime.now(), signal_type=SignalType.SELL, confidence=0.8),
            51500.0  # Peak price
        )

        assert sell_order is not None

        # Check for pending accumulation order
        assert len(executor._pending_orders) > 0

    def test_accumulation_disabled_no_pending(self):
        """Test no accumulation orders when disabled."""
        executor = HFTEditor(accumulation_enabled=False)

        # Build up price history
        for i in range(15):
            executor._price_history.append(50000.0 + i * 100)

        # Buy and sell
        executor.execute_signal(
            HFTSignal(timestamp=datetime.now(), signal_type=SignalType.BUY, confidence=0.8),
            51400.0
        )
        executor.execute_signal(
            HFTSignal(timestamp=datetime.now(), signal_type=SignalType.SELL, confidence=0.8),
            51500.0
        )

        # No pending orders when accumulation disabled
        assert len(executor._pending_orders) == 0


class TestPendingOrders:
    """Tests for pending order handling."""

    def test_check_pending_orders_fills(self):
        """Test that pending orders are filled when price condition met."""
        executor = HFTEditor()

        # Create a pending limit buy order manually
        order = HFTOrder(
            order_id="TEST-LIMIT-1",
            timestamp=datetime.now(),
            side='buy',
            amount=0.01,
            price=49000.0,  # Limit below current
            order_type='limit'
        )
        executor._pending_orders.append(order)

        # Check with price below limit
        filled = executor.check_pending_orders(48500.0)

        assert len(filled) == 1
        assert filled[0].status == 'filled'

    def test_pending_order_not_filled(self):
        """Test pending order not filled when price condition not met."""
        executor = HFTEditor()

        order = HFTOrder(
            order_id="TEST-LIMIT-2",
            timestamp=datetime.now(),
            side='buy',
            amount=0.01,
            price=49000.0,
            order_type='limit'
        )
        executor._pending_orders.append(order)

        # Check with price above limit
        filled = executor.check_pending_orders(50000.0)

        assert len(filled) == 0
        assert len(executor._pending_orders) == 1


class TestStatistics:
    """Tests for executor statistics."""

    def test_statistics_structure(self):
        """Test statistics dictionary structure."""
        executor = HFTEditor()

        stats = executor.get_statistics()

        assert 'total_orders' in stats
        assert 'total_filled' in stats
        assert 'accumulation_buys' in stats
        assert 'pending_orders' in stats
        assert 'quote_balance' in stats
        assert 'base_asset_held' in stats
        assert 'realized_pnl' in stats
        assert 'net_delta' in stats

    def test_statistics_after_trading(self):
        """Test statistics update after trading."""
        executor = HFTEditor()

        executor.execute_signal(
            HFTSignal(timestamp=datetime.now(), signal_type=SignalType.BUY, confidence=0.8),
            50000.0
        )
        executor.execute_signal(
            HFTSignal(timestamp=datetime.now(), signal_type=SignalType.SELL, confidence=0.8),
            51000.0
        )

        stats = executor.get_statistics()

        assert stats['total_orders'] == 2
        assert stats['total_filled'] == 2


class TestReset:
    """Tests for executor reset."""

    def test_reset_clears_state(self):
        """Test reset clears all state."""
        executor = HFTEditor()

        # Execute some orders
        executor.execute_signal(
            HFTSignal(timestamp=datetime.now(), signal_type=SignalType.BUY, confidence=0.8),
            50000.0
        )

        # Reset
        executor.reset()

        stats = executor.get_statistics()
        assert stats['total_orders'] == 0
        assert stats['total_filled'] == 0
        assert executor._position.base_asset_held == 0.0


class TestIntegration:
    """Integration tests for HFTEditor."""

    def test_full_trading_session(self):
        """Test complete trading session with multiple orders."""
        executor = HFTEditor(
            max_position_size_usd=5000.0,
            accumulation_enabled=True
        )

        # Simulate a trading session
        signals = [
            (SignalType.BUY, 50000.0),
            (SignalType.BUY, 50500.0),
            (SignalType.SELL, 51000.0),
            (SignalType.BUY, 50800.0),
            (SignalType.SELL, 51500.0),
        ]

        for signal_type, price in signals:
            signal = HFTSignal(
                timestamp=datetime.now(),
                signal_type=signal_type,
                confidence=0.75
            )
            executor.execute_signal(signal, price)

        stats = executor.get_statistics()

        # Verify session statistics
        assert stats['total_orders'] > 0
        assert stats['total_filled'] > 0
        assert 'realized_pnl' in stats

    def test_position_limits_respected(self):
        """Test that position limits are respected."""
        executor = HFTEditor(max_position_size_usd=1000.0)

        # Execute multiple buys
        for i in range(10):
            signal = HFTSignal(
                timestamp=datetime.now(),
                signal_type=SignalType.BUY,
                confidence=0.8
            )
            executor.execute_signal(signal, 50000.0)

        # Position should be within limits
        position_value = executor._position.base_asset_held * 50000.0
        assert position_value <= executor.max_position_size_usd + 100  # Small tolerance


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
