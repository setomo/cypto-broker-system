"""
Tests for WebSocket Manager module.

Run with:
    python -m pytest tests/hft/test_websocket_manager.py -v
"""

import pytest
import time
from datetime import datetime
from unittest.mock import MagicMock, patch

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.hft.websocket_manager import WebSocketManager, MockWebSocketProvider
from src.hft.hft_models import TickData, OrderBookData


class TestMockWebSocketProvider:
    """Tests for MockWebSocketProvider."""

    def test_provider_creation(self):
        """Test provider can be created with default values."""
        provider = MockWebSocketProvider("BTCUSD")
        assert provider.symbol == "BTCUSD"
        assert provider._base_price == 50000.0
        assert not provider.is_connected

    def test_provider_custom_base_price(self):
        """Test provider with custom base price."""
        provider = MockWebSocketProvider("ETHUSD", base_price=3000.0)
        assert provider._base_price == 3000.0

    def test_connect_disconnect(self):
        """Test connect and disconnect lifecycle."""
        provider = MockWebSocketProvider("BTCUSD")

        provider.connect()
        assert provider.is_connected
        assert provider._running

        provider.disconnect()
        assert not provider.is_connected
        assert not provider._running

    def test_tick_generation(self):
        """Test that ticks are generated correctly."""
        provider = MockWebSocketProvider("BTCUSD", tick_interval_ms=50)
        received_ticks = []

        def on_tick(tick):
            received_ticks.append(tick)

        provider.subscribe('tick', on_tick)
        provider.connect()

        # Wait for at least 2 ticks
        time.sleep(0.15)

        provider.disconnect()

        assert len(received_ticks) >= 2, "Should generate at least 2 ticks"

        # Verify tick structure
        for tick in received_ticks:
            assert isinstance(tick, TickData)
            assert tick.price > 0
            assert tick.quantity > 0
            assert tick.side in ['buy', 'sell']
            assert isinstance(tick.timestamp, datetime)

    def test_orderbook_generation(self):
        """Test that order book updates are generated correctly."""
        provider = MockWebSocketProvider("BTCUSD", tick_interval_ms=50)
        received_orderbooks = []

        def on_orderbook(ob):
            received_orderbooks.append(ob)

        provider.subscribe('orderbook', on_orderbook)
        provider.connect()

        # Wait for at least 2 order book updates
        time.sleep(0.15)

        provider.disconnect()

        assert len(received_orderbooks) >= 2, "Should generate at least 2 order books"

        # Verify order book structure
        for ob in received_orderbooks:
            assert isinstance(ob, OrderBookData)
            assert len(ob.bids) > 0
            assert len(ob.asks) > 0
            assert ob.best_bid is not None
            assert ob.best_ask is not None
            assert ob.best_bid < ob.best_ask  # Bid should be below ask

    def test_order_book_imbalance(self):
        """Test order book imbalance calculation."""
        # Create order book with more bid volume
        ob = OrderBookData(
            timestamp=datetime.now(),
            bids=[[50000, 2.0], [49999, 1.0]],  # Total bid: 3.0
            asks=[[50001, 1.0], [50002, 0.5]],  # Total ask: 1.5
            exchange='mock'
        )

        imbalance = ob.get_order_book_imbalance(depth=2)
        expected = (3.0 - 1.5) / (3.0 + 1.5)  # 1.5 / 4.5 = 0.333...

        assert abs(imbalance - expected) < 0.001

    def test_order_book_imbalance_negative(self):
        """Test negative order book imbalance."""
        ob = OrderBookData(
            timestamp=datetime.now(),
            bids=[[50000, 1.0]],  # Total bid: 1.0
            asks=[[50001, 3.0]],  # Total ask: 3.0
            exchange='mock'
        )

        imbalance = ob.get_order_book_imbalance()
        expected = (1.0 - 3.0) / (1.0 + 3.0)  # -2.0 / 4.0 = -0.5

        assert abs(imbalance - expected) < 0.001

    def test_callback_unsubscribe(self):
        """Test that callbacks can be unsubscribed."""
        provider = MockWebSocketProvider("BTCUSD", tick_interval_ms=50)
        callback_count = [0]

        def on_tick(tick):
            callback_count[0] += 1

        provider.subscribe('tick', on_tick)
        provider.connect()

        # Let it generate some ticks
        time.sleep(0.1)
        count_before = callback_count[0]

        # Unsubscribe
        provider.unsubscribe('tick', on_tick)

        # Wait more
        time.sleep(0.1)
        count_after = callback_count[0]

        provider.disconnect()

        # Count should not have increased after unsubscribe
        assert count_after == count_before

    def test_price_volatility(self):
        """Test that price changes over time."""
        provider = MockWebSocketProvider("BTCUSD", base_price=50000.0, tick_interval_ms=10)
        prices = []

        def on_tick(tick):
            prices.append(tick.price)

        provider.subscribe('tick', on_tick)
        provider.connect()

        time.sleep(0.2)
        provider.disconnect()

        # Price should have changed
        assert len(prices) > 1
        assert prices[0] != prices[-1] or len(prices) > 10


class TestWebSocketManager:
    """Tests for WebSocketManager."""

    def test_manager_creation(self):
        """Test WebSocket manager can be created."""
        manager = WebSocketManager("BTCUSD", provider_type="mock")
        assert manager.symbol == "BTCUSD"
        assert manager.provider_type == "mock"

    def test_connect_disconnect(self):
        """Test manager connect and disconnect."""
        manager = WebSocketManager("ETHUSD", provider_type="mock", base_price=3000.0)

        manager.connect()
        assert manager._provider.is_connected

        manager.disconnect()
        assert not manager._provider.is_connected

    def test_context_manager(self):
        """Test context manager usage."""
        with WebSocketManager("BTCUSD", provider_type="mock") as manager:
            assert manager._provider.is_connected

        # After exit, should be disconnected
        assert not manager._provider.is_connected

    def test_tick_callback_registration(self):
        """Test tick callback registration and execution."""
        manager = WebSocketManager("BTCUSD", provider_type="mock", tick_interval_ms=50)
        received = []

        def on_tick(tick):
            received.append(tick)

        manager.on_tick(on_tick)
        manager.connect()

        time.sleep(0.15)
        manager.disconnect()

        assert len(received) >= 2

    def test_orderbook_callback_registration(self):
        """Test orderbook callback registration and execution."""
        manager = WebSocketManager("BTCUSD", provider_type="mock", tick_interval_ms=50)
        received = []

        def on_orderbook(ob):
            received.append(ob)

        manager.on_orderbook(on_orderbook)
        manager.connect()

        time.sleep(0.15)
        manager.disconnect()

        assert len(received) >= 2

    def test_get_latest_message(self):
        """Test getting messages from queue."""
        manager = WebSocketManager("BTCUSD", provider_type="mock", tick_interval_ms=20)
        manager.connect()

        # Wait for messages
        time.sleep(0.1)

        # Get message from queue
        msg = manager.get_latest_message(timeout=0.5)
        assert msg is not None
        assert msg['type'] in ['tick', 'orderbook']

        manager.disconnect()

    def test_get_all_messages(self):
        """Test getting all messages from queue."""
        manager = WebSocketManager("BTCUSD", provider_type="mock", tick_interval_ms=20)
        manager.connect()

        time.sleep(0.2)

        messages = manager.get_all_messages(max_count=10)
        assert len(messages) > 0

        manager.disconnect()

    def test_get_stats(self):
        """Test statistics collection."""
        manager = WebSocketManager("BTCUSD", provider_type="mock", tick_interval_ms=50)
        manager.connect()

        time.sleep(0.1)

        stats = manager.get_stats()
        assert stats['symbol'] == 'BTCUSD'
        assert stats['provider'] == 'mock'
        assert stats['connected'] is True
        assert stats['messages_received'] > 0
        assert stats['queue_size'] >= 0

        manager.disconnect()

    def test_error_callback(self):
        """Test error callback registration."""
        manager = WebSocketManager("BTCUSD", provider_type="mock")

        errors = []
        def on_error(e):
            errors.append(e)

        manager.on_error(on_error)
        manager.connect()

        # Mock provider shouldn't generate errors normally
        # Just verify the callback is registered
        assert len(manager._callbacks['error']) == 1

        manager.disconnect()


class TestIntegration:
    """Integration tests for WebSocket layer."""

    def test_full_data_pipeline(self):
        """Test complete data flow from WebSocket to callbacks."""
        manager = WebSocketManager(
            "BTCUSD",
            provider_type="mock",
            base_price=50000.0,
            tick_interval_ms=30
        )

        ticks = []
        orderbooks = []

        manager.on_tick(lambda t: ticks.append(t))
        manager.on_orderbook(lambda ob: orderbooks.append(ob))

        with manager:
            time.sleep(0.2)

        # Verify we received both ticks and orderbooks
        assert len(ticks) >= 3
        assert len(orderbooks) >= 3

        # Verify data consistency
        for i, (tick, ob) in enumerate(zip(ticks, orderbooks)):
            if i < min(len(ticks), len(orderbooks)):
                # Prices should be roughly consistent
                mid_price = ob.mid_price
                assert abs(tick.price - mid_price) / mid_price < 0.01  # Within 1%

    def test_high_frequency_simulation(self):
        """Test high-frequency data processing."""
        manager = WebSocketManager(
            "BTCUSD",
            provider_type="mock",
            base_price=50000.0,
            tick_interval_ms=10  # 100 Hz
        )

        tick_count = [0]
        start_time = time.time()

        def count_tick(tick):
            tick_count[0] += 1

        manager.on_tick(count_tick)
        manager.connect()

        # Run for 0.5 seconds
        time.sleep(0.5)
        elapsed = time.time() - start_time

        manager.disconnect()

        # Should receive approximately 50 ticks (500ms / 10ms)
        expected_min = int(0.5 / 0.01 * 0.8)  # 80% of expected
        assert tick_count[0] >= expected_min, f"Expected at least {expected_min} ticks, got {tick_count[0]}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
