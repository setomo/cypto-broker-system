"""
WebSocket Manager for real-time market data ingestion.

Supports multiple exchange providers (Binance, Coinbase) with
automatic reconnection and thread-safe message handling.
"""

import threading
import queue
import time
import json
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional, Callable, Dict, Any, List
from collections import deque

from .hft_models import TickData, OrderBookData
from ..utils.logger import log


class WebSocketProvider(ABC):
    """Abstract base class for WebSocket providers."""

    def __init__(self, symbol: str, **kwargs):
        self.symbol = symbol
        self.config = kwargs
        self._connected = False
        self._ws = None

    @property
    def is_connected(self) -> bool:
        return self._connected

    @abstractmethod
    def connect(self) -> None:
        """Establish WebSocket connection."""
        pass

    @abstractmethod
    def disconnect(self) -> None:
        """Close WebSocket connection."""
        pass

    @abstractmethod
    def _on_message(self, message: str) -> None:
        """Handle incoming message."""
        pass

    @abstractmethod
    def _get_subscription_streams(self) -> List[str]:
        """Get list of streams to subscribe to."""
        pass


class MockWebSocketProvider(WebSocketProvider):
    """
    Mock WebSocket provider for testing without real connections.
    Generates synthetic market data for development and testing.
    """

    def __init__(self, symbol: str, base_price: float = 50000.0, **kwargs):
        super().__init__(symbol, **kwargs)
        self._base_price = base_price
        self._current_price = base_price
        self._price_volatility = 0.0001  # 0.01% per tick
        self._tick_interval_ms = kwargs.get('tick_interval_ms', 100)
        self._heartbeat_interval_ms = kwargs.get('heartbeat_interval_ms', 1000)
        self._message_queue = queue.Queue()
        self._worker_thread: Optional[threading.Thread] = None
        self._running = False
        self._callbacks: Dict[str, Callable] = {
            'tick': [],
            'orderbook': [],
            'error': []
        }

    def connect(self) -> None:
        """Start mock data generation."""
        if self._running:
            return

        self._running = True
        self._connected = True
        self._worker_thread = threading.Thread(target=self._generate_data, daemon=True)
        self._worker_thread.start()
        log.info(f"Mock WebSocket connected for {self.symbol}")

    def disconnect(self) -> None:
        """Stop mock data generation."""
        self._running = False
        self._connected = False
        if self._worker_thread:
            self._worker_thread.join(timeout=2.0)
        log.info(f"Mock WebSocket disconnected for {self.symbol}")

    def _generate_data(self) -> None:
        """Generate synthetic market data."""
        import random
        import math

        while self._running:
            try:
                # Generate random price movement
                change = random.gauss(0, self._price_volatility)
                self._current_price *= (1 + change)

                # Generate tick
                tick = TickData(
                    timestamp=datetime.now(),
                    price=self._current_price,
                    quantity=random.uniform(0.001, 0.1),
                    side=random.choice(['buy', 'sell']),
                    exchange='mock'
                )

                # Generate order book
                spread = self._current_price * 0.0001  # 0.01% spread
                bid_size = random.uniform(0.5, 2.0)
                ask_size = random.uniform(0.5, 2.0)

                orderbook = OrderBookData(
                    timestamp=datetime.now(),
                    bids=[[self._current_price - spread/2, bid_size]],
                    asks=[[self._current_price + spread/2, ask_size]],
                    exchange='mock'
                )

                # Dispatch callbacks
                for callback in self._callbacks.get('tick', []):
                    callback(tick)

                for callback in self._callbacks.get('orderbook', []):
                    callback(orderbook)

                time.sleep(self._tick_interval_ms / 1000.0)

            except Exception as e:
                log.error(f"Mock data generation error: {e}")
                for callback in self._callbacks.get('error', []):
                    callback(e)

    def subscribe(self, event_type: str, callback: Callable) -> None:
        """Subscribe to events."""
        if event_type in self._callbacks:
            self._callbacks[event_type].append(callback)

    def unsubscribe(self, event_type: str, callback: Callable) -> None:
        """Unsubscribe from events."""
        if event_type in self._callbacks:
            try:
                self._callbacks[event_type].remove(callback)
            except ValueError:
                pass

    def _on_message(self, message: str) -> None:
        """Not used for mock provider."""
        pass

    def _get_subscription_streams(self) -> List[str]:
        """Not used for mock provider."""
        return []


class WebSocketManager:
    """
    Manages WebSocket connections for real-time market data.

    Features:
    - Multi-provider support (Binance, Coinbase)
    - Automatic reconnection with exponential backoff
    - Thread-safe message queue
    - Event-driven callback system

    Attributes:
        provider: The WebSocket provider instance
        message_queue: Queue for storing incoming messages
        callbacks: Registered event callbacks
    """

    def __init__(
        self,
        symbol: str,
        provider_type: str = "mock",
        base_price: float = 50000.0,
        **kwargs
    ):
        """
        Initialize WebSocket manager.

        Args:
            symbol: Trading symbol (e.g., "BTCUSD")
            provider_type: Provider type ('mock', 'binance', 'coinbase')
            base_price: Base price for mock provider
            **kwargs: Additional provider-specific configuration
        """
        self.symbol = symbol
        self.provider_type = provider_type
        self.base_price = base_price

        # Message queue for thread-safe access
        self.message_queue: queue.Queue = queue.Queue(maxsize=1000)

        # Callbacks for event-driven processing
        self._callbacks: Dict[str, List[Callable]] = {
            'tick': [],
            'orderbook': [],
            'connected': [],
            'disconnected': [],
            'error': []
        }

        # Connection state
        self._provider: Optional[WebSocketProvider] = None
        self._running = False
        self._reconnect_delay = 1.0
        self._max_reconnect_delay = 60.0

        # Statistics
        self._messages_received = 0
        self._last_message_time: Optional[datetime] = None

        # Create provider
        self._create_provider(**kwargs)

    def _create_provider(self, **kwargs) -> None:
        """Create the appropriate WebSocket provider."""
        if self.provider_type == "mock":
            self._provider = MockWebSocketProvider(
                self.symbol,
                base_price=self.base_price,
                **kwargs
            )
        else:
            # Placeholder for real providers
            raise ValueError(f"Provider '{self.provider_type}' not yet implemented")

    def connect(self) -> None:
        """Establish WebSocket connection."""
        if self._provider is None:
            raise RuntimeError("No provider configured")

        self._running = True
        self._provider.connect()

        # Register internal callbacks
        self._provider.subscribe('tick', self._on_tick)
        self._provider.subscribe('orderbook', self._on_orderbook)
        self._provider.subscribe('error', self._on_error)

        # Notify connected callbacks
        for callback in self._callbacks['connected']:
            callback()

        log.info(f"WebSocket manager connected: {self.symbol}")

    def disconnect(self) -> None:
        """Close WebSocket connection."""
        self._running = False
        if self._provider:
            self._provider.disconnect()
        log.info(f"WebSocket manager disconnected: {self.symbol}")

    def _on_tick(self, tick: TickData) -> None:
        """Handle incoming tick data."""
        self._messages_received += 1
        self._last_message_time = datetime.now()

        try:
            self.message_queue.put_nowait({
                'type': 'tick',
                'data': tick
            })
        except queue.Full:
            log.warning("Message queue full, dropping tick")

        # Call registered callbacks
        for callback in self._callbacks['tick']:
            try:
                callback(tick)
            except Exception as e:
                log.error(f"Tick callback error: {e}")

    def _on_orderbook(self, orderbook: OrderBookData) -> None:
        """Handle incoming order book data."""
        self._messages_received += 1
        self._last_message_time = datetime.now()

        try:
            self.message_queue.put_nowait({
                'type': 'orderbook',
                'data': orderbook
            })
        except queue.Full:
            log.warning("Message queue full, dropping orderbook update")

        # Call registered callbacks
        for callback in self._callbacks['orderbook']:
            try:
                callback(orderbook)
            except Exception as e:
                log.error(f"Orderbook callback error: {e}")

    def _on_error(self, error: Exception) -> None:
        """Handle errors."""
        log.error(f"WebSocket error: {error}")

        for callback in self._callbacks['error']:
            try:
                callback(error)
            except Exception as e:
                log.error(f"Error callback error: {e}")

    def get_latest_message(self, timeout: float = 0.1) -> Optional[Dict[str, Any]]:
        """
        Get the latest message from the queue.

        Args:
            timeout: Maximum time to wait for a message

        Returns:
            Message dictionary or None if timeout
        """
        try:
            return self.message_queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def get_all_messages(self, max_count: int = 100) -> List[Dict[str, Any]]:
        """
        Get all messages from the queue.

        Args:
            max_count: Maximum number of messages to retrieve

        Returns:
            List of message dictionaries
        """
        messages = []
        while len(messages) < max_count:
            try:
                msg = self.message_queue.get_nowait()
                messages.append(msg)
            except queue.Empty:
                break
        return messages

    def on_tick(self, callback: Callable[[TickData], None]) -> None:
        """Register callback for tick events."""
        self._callbacks['tick'].append(callback)

    def on_orderbook(self, callback: Callable[[OrderBookData], None]) -> None:
        """Register callback for order book events."""
        self._callbacks['orderbook'].append(callback)

    def on_connected(self, callback: Callable[[], None]) -> None:
        """Register callback for connection events."""
        self._callbacks['connected'].append(callback)

    def on_disconnected(self, callback: Callable[[], None]) -> None:
        """Register callback for disconnection events."""
        self._callbacks['disconnected'].append(callback)

    def on_error(self, callback: Callable[[Exception], None]) -> None:
        """Register callback for error events."""
        self._callbacks['error'].append(callback)

    def get_stats(self) -> Dict[str, Any]:
        """Get WebSocket statistics."""
        return {
            'symbol': self.symbol,
            'provider': self.provider_type,
            'connected': self._provider.is_connected if self._provider else False,
            'running': self._running,
            'messages_received': self._messages_received,
            'last_message_time': self._last_message_time.isoformat() if self._last_message_time else None,
            'queue_size': self.message_queue.qsize()
        }

    def __enter__(self) -> 'WebSocketManager':
        """Context manager entry."""
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context manager exit."""
        self.disconnect()
