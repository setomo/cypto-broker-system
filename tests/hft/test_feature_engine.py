"""
Tests for Feature Engine module.

Run with:
    python -m pytest tests/hft/test_feature_engine.py -v
"""

import pytest
import numpy as np
from datetime import datetime
from collections import deque

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.hft.feature_engine import FeatureEngine
from src.hft.hft_models import TickData, OrderBookData, HMMState


class TestFeatureEngineInitialization:
    """Tests for FeatureEngine initialization."""

    def test_default_initialization(self):
        """Test default initialization values."""
        engine = FeatureEngine()

        assert engine.log_return_window == 10
        assert engine.volatility_window == 30
        assert engine.price_pressure_window == 20
        assert engine._hmm_state == HMMState.NEUTRAL

    def test_custom_window_initialization(self):
        """Test initialization with custom windows."""
        engine = FeatureEngine(
            log_return_window=5,
            volatility_window=20,
            price_pressure_window=15
        )

        assert engine.log_return_window == 5
        assert engine.volatility_window == 20
        assert engine.price_pressure_window == 15

    def test_initial_hmm_state(self):
        """Test initialization with specific HMM state."""
        engine = FeatureEngine(hmm_state=HMMState.BULLISH)
        assert engine._hmm_state == HMMState.BULLISH


class TestLogReturnCalculation:
    """Tests for log return calculation."""

    def test_no_data_returns_zero(self):
        """Test log return returns 0 with no data."""
        engine = FeatureEngine()
        assert engine.calculate_log_return() == 0.0

    def test_single_price_no_return(self):
        """Test log return with single price point."""
        engine = FeatureEngine()
        tick = TickData(
            timestamp=datetime.now(),
            price=50000.0,
            quantity=0.1,
            side='buy'
        )
        engine.on_tick(tick)
        assert engine.calculate_log_return() == 0.0

    def test_log_return_calculation(self):
        """Test correct log return calculation."""
        engine = FeatureEngine()

        # First tick at price 50000
        tick1 = TickData(
            timestamp=datetime.now(),
            price=50000.0,
            quantity=0.1,
            side='buy'
        )
        engine.on_tick(tick1)

        # Second tick at price 50100 (0.2% increase)
        tick2 = TickData(
            timestamp=datetime.now(),
            price=50100.0,
            quantity=0.1,
            side='buy'
        )
        engine.on_tick(tick2)

        log_return = engine.calculate_log_return()
        expected = np.log(50100 / 50000)

        assert abs(log_return - expected) < 1e-10

    def test_log_return_negative(self):
        """Test negative log return on price decrease."""
        engine = FeatureEngine()

        tick1 = TickData(
            timestamp=datetime.now(),
            price=50000.0,
            quantity=0.1,
            side='sell'
        )
        engine.on_tick(tick1)

        tick2 = TickData(
            timestamp=datetime.now(),
            price=49900.0,
            quantity=0.1,
            side='sell'
        )
        engine.on_tick(tick2)

        log_return = engine.calculate_log_return()
        expected = np.log(49900 / 50000)

        assert abs(log_return - expected) < 1e-10
        assert log_return < 0


class TestVolatilityCalculation:
    """Tests for volatility calculation."""

    def test_no_data_returns_zero(self):
        """Test volatility returns 0 with insufficient data."""
        engine = FeatureEngine()
        assert engine.calculate_volatility() == 0.0

    def test_single_return_zero_volatility(self):
        """Test volatility with single return value."""
        engine = FeatureEngine()

        tick1 = TickData(timestamp=datetime.now(), price=50000.0, quantity=0.1, side='buy')
        tick2 = TickData(timestamp=datetime.now(), price=50100.0, quantity=0.1, side='buy')

        engine.on_tick(tick1)
        engine.on_tick(tick2)

        # Need at least 2 returns for volatility
        assert engine.calculate_volatility() == 0.0

    def test_volatility_calculation(self):
        """Test correct volatility calculation."""
        engine = FeatureEngine(volatility_window=10)

        # Generate price series with known volatility
        base_price = 50000.0
        returns = [0.001, -0.001, 0.002, -0.0015, 0.0005, 0.001, -0.001, 0.0015, -0.0005, 0.001]

        price = base_price
        for ret in returns:
            tick = TickData(
                timestamp=datetime.now(),
                price=price,
                quantity=0.1,
                side='buy'
            )
            engine.on_tick(tick)
            price = price * (1 + ret)

        volatility = engine.calculate_volatility()
        expected_vol = np.std(returns)

        # Allow small tolerance due to rolling window calculation differences
        assert abs(volatility - expected_vol) < 1e-4


class TestOrderBookImbalance:
    """Tests for order book imbalance calculation."""

    def test_no_orderbook_returns_zero(self):
        """Test imbalance returns 0 with no order book."""
        engine = FeatureEngine()
        assert engine.calculate_order_book_imbalance() == 0.0

    def test_imbalance_calculation(self):
        """Test correct order book imbalance calculation."""
        engine = FeatureEngine()

        orderbook = OrderBookData(
            timestamp=datetime.now(),
            bids=[[50000, 2.0], [49999, 1.5]],  # Total bid: 3.5
            asks=[[50001, 1.0], [50002, 0.5]],  # Total ask: 1.5
            exchange='mock'
        )

        engine.on_orderbook(orderbook)

        imbalance = engine.calculate_order_book_imbalance()
        expected = (3.5 - 1.5) / (3.5 + 1.5)  # 2.0 / 5.0 = 0.4

        assert abs(imbalance - expected) < 0.001

    def test_imbalance_range(self):
        """Test imbalance is within valid range [-1, 1]."""
        engine = FeatureEngine()

        # All bids
        ob1 = OrderBookData(
            timestamp=datetime.now(),
            bids=[[50000, 10.0]],
            asks=[],
            exchange='mock'
        )
        engine.on_orderbook(ob1)
        assert -1 <= engine.calculate_order_book_imbalance() <= 1

        # All asks
        ob2 = OrderBookData(
            timestamp=datetime.now(),
            bids=[],
            asks=[[50001, 10.0]],
            exchange='mock'
        )
        engine.on_orderbook(ob2)
        assert -1 <= engine.calculate_order_book_imbalance() <= 1


class TestPricePressure:
    """Tests for price pressure calculation."""

    def test_no_ticks_returns_zero(self):
        """Test price pressure returns 0 with no ticks."""
        engine = FeatureEngine()
        assert engine.calculate_price_pressure() == 0.0

    def test_all_buy_pressure(self):
        """Test positive pressure with all buy ticks."""
        engine = FeatureEngine(price_pressure_window=10)

        for i in range(10):
            tick = TickData(
                timestamp=datetime.now(),
                price=50000.0 + i,
                quantity=0.1,
                side='buy'
            )
            engine.on_tick(tick)

        pressure = engine.calculate_price_pressure()
        assert pressure > 0

    def test_all_sell_pressure(self):
        """Test negative pressure with all sell ticks."""
        engine = FeatureEngine(price_pressure_window=10)

        for i in range(10):
            tick = TickData(
                timestamp=datetime.now(),
                price=50000.0 - i,
                quantity=0.1,
                side='sell'
            )
            engine.on_tick(tick)

        pressure = engine.calculate_price_pressure()
        assert pressure < 0

    def test_balanced_pressure(self):
        """Test near-zero pressure with balanced buys and sells."""
        engine = FeatureEngine(price_pressure_window=10)

        for i in range(5):
            engine.on_tick(TickData(timestamp=datetime.now(), price=50000.0, quantity=0.1, side='buy'))
            engine.on_tick(TickData(timestamp=datetime.now(), price=50000.0, quantity=0.1, side='sell'))

        pressure = engine.calculate_price_pressure()
        # Should be close to zero (may not be exactly 0 due to weighting)
        assert abs(pressure) < 0.3


class TestFeatureVector:
    """Tests for complete feature vector generation."""

    def test_feature_vector_structure(self):
        """Test feature vector has all required fields."""
        engine = FeatureEngine()

        # Add some data
        for i in range(20):
            tick = TickData(
                timestamp=datetime.now(),
                price=50000.0 + i * 10,
                quantity=0.1,
                side='buy' if i % 2 == 0 else 'sell'
            )
            engine.on_tick(tick)

        ob = OrderBookData(
            timestamp=datetime.now(),
            bids=[[50100, 1.0]],
            asks=[[50101, 1.0]],
            exchange='mock'
        )
        engine.on_orderbook(ob)

        fv = engine.get_feature_vector()

        assert fv.log_returns is not None
        assert fv.order_book_imbalance is not None
        assert fv.volatility is not None
        assert fv.hmm_state == HMMState.NEUTRAL
        assert fv.price_pressure is not None
        assert 'spread_pct' in fv.additional_features
        assert 'volume_imbalance' in fv.additional_features

    def test_hmm_state_in_feature(self):
        """Test HMM state is included in feature vector."""
        engine = FeatureEngine(hmm_state=HMMState.BULLISH)

        fv = engine.get_feature_vector()
        assert fv.hmm_state == HMMState.BULLISH

    def test_hmm_state_update(self):
        """Test HMM state update propagates to features."""
        engine = FeatureEngine(hmm_state=HMMState.BULLISH)

        engine.update_hmm_state(HMMState.BEARISH)
        fv = engine.get_feature_vector()
        assert fv.hmm_state == HMMState.BEARISH


class TestGetFeaturesDict:
    """Tests for dictionary feature output."""

    def test_features_dict_structure(self):
        """Test features dictionary has all required keys."""
        engine = FeatureEngine()

        # Add minimal data
        engine.on_tick(TickData(timestamp=datetime.now(), price=50000.0, quantity=0.1, side='buy'))
        engine.on_tick(TickData(timestamp=datetime.now(), price=50001.0, quantity=0.1, side='buy'))

        features = engine.get_features_dict()

        assert 'timestamp' in features
        assert 'log_returns' in features
        assert 'order_book_imbalance' in features
        assert 'volatility' in features
        assert 'hmm_state' in features
        assert 'price_pressure' in features
        assert 'spread_pct' in features
        assert 'volume_imbalance' in features


class TestStatistics:
    """Tests for feature engine statistics."""

    def test_statistics_structure(self):
        """Test statistics dictionary structure."""
        engine = FeatureEngine()

        stats = engine.get_statistics()

        assert 'feature_calculations' in stats
        assert 'avg_log_return_magnitude' in stats
        assert 'avg_volatility' in stats
        assert 'price_history_length' in stats
        assert 'hmm_state' in stats

    def test_statistics_after_data(self):
        """Test statistics update after processing data."""
        engine = FeatureEngine()

        for i in range(10):
            engine.on_tick(TickData(
                timestamp=datetime.now(),
                price=50000.0 + i,
                quantity=0.1,
                side='buy'
            ))

        stats = engine.get_statistics()
        assert stats['price_history_length'] == 10
        assert stats['log_returns_length'] == 9  # One less than prices


class TestReset:
    """Tests for feature engine reset."""

    def test_reset_clears_data(self):
        """Test reset clears all buffers."""
        engine = FeatureEngine()

        # Add data
        for i in range(20):
            engine.on_tick(TickData(
                timestamp=datetime.now(),
                price=50000.0 + i,
                quantity=0.1,
                side='buy'
            ))

        # Reset
        engine.reset()

        stats = engine.get_statistics()
        assert stats['price_history_length'] == 0
        assert stats['log_returns_length'] == 0
        assert stats['feature_calculations'] == 0


class TestIsReady:
    """Tests for readiness check."""

    def test_not_ready_without_data(self):
        """Test engine not ready without data."""
        engine = FeatureEngine()
        assert not engine.is_ready(min_data_points=10)

    def test_ready_with_sufficient_data(self):
        """Test engine ready with sufficient data."""
        engine = FeatureEngine()

        for i in range(15):
            engine.on_tick(TickData(
                timestamp=datetime.now(),
                price=50000.0 + i,
                quantity=0.1,
                side='buy'
            ))

        assert engine.is_ready(min_data_points=10)

    def test_not_ready_with_insufficient_data(self):
        """Test engine not ready with insufficient data."""
        engine = FeatureEngine()

        for i in range(5):
            engine.on_tick(TickData(
                timestamp=datetime.now(),
                price=50000.0 + i,
                quantity=0.1,
                side='buy'
            ))

        assert not engine.is_ready(min_data_points=10)


class TestIntegration:
    """Integration tests for FeatureEngine."""

    def test_full_feature_pipeline(self):
        """Test complete feature generation pipeline."""
        engine = FeatureEngine(
            log_return_window=10,
            volatility_window=20,
            price_pressure_window=15,
            hmm_state=HMMState.BULLISH
        )

        # Simulate realistic data stream
        base_price = 50000.0
        price = base_price

        for i in range(50):
            # Generate price movement
            change = np.random.normal(0, 0.0005)
            price = price * (1 + change)

            tick = TickData(
                timestamp=datetime.now(),
                price=price,
                quantity=np.random.uniform(0.01, 0.5),
                side='buy' if np.random.random() > 0.5 else 'sell'
            )
            engine.on_tick(tick)

            # Occasionally update order book
            if i % 5 == 0:
                spread = price * 0.0001
                engine.on_orderbook(OrderBookData(
                    timestamp=datetime.now(),
                    bids=[[price - spread/2, np.random.uniform(0.5, 2.0)]],
                    asks=[[price + spread/2, np.random.uniform(0.5, 2.0)]],
                    exchange='mock'
                ))

        # Generate feature vector
        fv = engine.get_feature_vector()

        # Verify all features are present and reasonable
        assert isinstance(fv.log_returns, float)
        assert isinstance(fv.volatility, float) and fv.volatility >= 0
        assert -1 <= fv.order_book_imbalance <= 1
        assert -1 <= fv.price_pressure <= 1
        assert fv.hmm_state == HMMState.BULLISH

    def test_hmm_state_transition(self):
        """Test feature engine handles HMM state transitions."""
        engine = FeatureEngine(hmm_state=HMMState.BULLISH)

        # Add some data
        for i in range(10):
            engine.on_tick(TickData(
                timestamp=datetime.now(),
                price=50000.0 + i,
                quantity=0.1,
                side='buy'
            ))

        # Get features with bullish state
        fv_bull = engine.get_feature_vector()
        assert fv_bull.hmm_state == HMMState.BULLISH

        # Transition to bearish
        engine.update_hmm_state(HMMState.BEARISH)

        # Get features with bearish state
        fv_bear = engine.get_feature_vector()
        assert fv_bear.hmm_state == HMMState.BEARISH

        # Neutral transition
        engine.update_hmm_state(HMMState.NEUTRAL)
        fv_neu = engine.get_feature_vector()
        assert fv_neu.hmm_state == HMMState.NEUTRAL


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
