"""
Data models for HFT layer.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, Any
from enum import Enum


class SignalType(Enum):
    """HFT signal types."""
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"


class HMMState(Enum):
    """HMM regime states."""
    BULLISH = "bullish"
    NEUTRAL = "neutral"
    BEARISH = "bearish"


@dataclass
class TickData:
    """
    Represents a single tick from the market.

    Attributes:
        timestamp: Time of the tick
        price: Trade price
        quantity: Trade quantity
        side: 'buy' or 'sell' (aggressor side)
        exchange: Source exchange
    """
    timestamp: datetime
    price: float
    quantity: float
    side: str  # 'buy' or 'sell'
    exchange: str = "unknown"

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'TickData':
        """Create TickData from dictionary."""
        return cls(
            timestamp=data.get('timestamp', datetime.now()),
            price=float(data.get('price', 0)),
            quantity=float(data.get('quantity', 0)),
            side=data.get('side', 'unknown'),
            exchange=data.get('exchange', 'unknown')
        )


@dataclass
class OrderBookData:
    """
    Represents L2 order book snapshot.

    Attributes:
        timestamp: Time of snapshot
        bids: List of (price, size) tuples for bid levels
        asks: List of (price, size) tuples for ask levels
        exchange: Source exchange
    """
    timestamp: datetime
    bids: list = field(default_factory=list)  # List of [price, size]
    asks: list = field(default_factory=list)  # List of [price, size]
    exchange: str = "unknown"

    @property
    def best_bid(self) -> Optional[float]:
        """Get best bid price."""
        return self.bids[0][0] if self.bids else None

    @property
    def best_ask(self) -> Optional[float]:
        """Get best ask price."""
        return self.asks[0][0] if self.asks else None

    @property
    def mid_price(self) -> Optional[float]:
        """Get mid price."""
        if self.best_bid and self.best_ask:
            return (self.best_bid + self.best_ask) / 2
        return None

    def get_order_book_imbalance(self, depth: int = 5) -> float:
        """
        Calculate order book imbalance.

        Formula: (BidSize - AskSize) / (BidSize + AskSize)

        Args:
            depth: Number of levels to consider

        Returns:
            Imbalance value between -1 (all ask) and 1 (all bid)
        """
        bid_size = sum(size for price, size in self.bids[:depth])
        ask_size = sum(size for price, size in self.asks[:depth])

        total = bid_size + ask_size
        if total == 0:
            return 0.0

        return (bid_size - ask_size) / total

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'OrderBookData':
        """Create OrderBookData from dictionary."""
        return cls(
            timestamp=data.get('timestamp', datetime.now()),
            bids=data.get('bids', []),
            asks=data.get('asks', []),
            exchange=data.get('exchange', 'unknown')
        )


@dataclass
class FeatureVector:
    """
    Feature vector for HFT inference.

    Attributes:
        timestamp: Time of feature calculation
        log_returns: Recent log returns
        order_book_imbalance: Current OBI
        volatility: Rolling volatility
        hmm_state: Current HMM regime state
        price_pressure: Price pressure metric
        additional_features: Dictionary of other features
    """
    timestamp: datetime
    log_returns: float
    order_book_imbalance: float
    volatility: float
    hmm_state: HMMState
    price_pressure: float = 0.0
    additional_features: Dict[str, float] = field(default_factory=dict)

    def to_numpy(self) -> 'np.ndarray':
        """Convert to numpy array for model inference.

        Returns exactly 7 features in fixed order:
        [log_returns, order_book_imbalance, volatility, hmm_state, price_pressure, spread_pct, volume_imbalance]
        """
        import numpy as np

        state_mapping = {
            HMMState.BULLISH: 0,
            HMMState.NEUTRAL: 1,
            HMMState.BEARISH: 2
        }

        # Get additional features with defaults
        spread_pct = self.additional_features.get('spread_pct', 0.0)
        volume_imbalance = self.additional_features.get('volume_imbalance', 0.0)

        features = [
            self.log_returns,
            self.order_book_imbalance,
            self.volatility,
            float(state_mapping[self.hmm_state]),
            self.price_pressure,
            spread_pct,
            volume_imbalance
        ]

        return np.array(features, dtype=np.float32)


@dataclass
class HFTSignal:
    """
    HFT trading signal.

    Attributes:
        timestamp: Time of signal generation
        signal_type: BUY, SELL, or HOLD
        confidence: Model confidence (0-1)
        expected_return: Expected return percentage
        latency_ms: Processing latency in milliseconds
        reasoning: Human-readable explanation
    """
    timestamp: datetime
    signal_type: SignalType
    confidence: float
    expected_return: float = 0.0
    latency_ms: float = 0.0
    reasoning: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def is_actionable(self, min_confidence: float = 0.65) -> bool:
        """Check if signal is actionable (not HOLD and meets confidence)."""
        return (
            self.signal_type != SignalType.HOLD and
            self.confidence >= min_confidence
        )


@dataclass
class HFTState:
    """
    Current state of HFT processor.

    Attributes:
        is_running: Whether HFT layer is active
        hmm_state: Current HMM regime
        last_signal: Most recent signal
        asset_delta: Net change in base asset held
        avg_latency_ms: Average processing latency
        total_signals: Total signals generated
        total_trades: Total trades executed
    """
    is_running: bool = False
    hmm_state: HMMState = HMMState.NEUTRAL
    last_signal: Optional[HFTSignal] = None
    asset_delta: float = 0.0
    avg_latency_ms: float = 0.0
    total_signals: int = 0
    total_trades: int = 0
    signal_history: list = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API response."""
        return {
            'is_running': self.is_running,
            'hmm_state': self.hmm_state.value,
            'last_signal': {
                'type': self.last_signal.signal_type.value if self.last_signal else None,
                'confidence': self.last_signal.confidence if self.last_signal else 0,
                'expected_return': self.last_signal.expected_return if self.last_signal else 0,
                'latency_ms': self.last_signal.latency_ms if self.last_signal else 0,
                'reasoning': self.last_signal.reasoning if self.last_signal else ""
            } if self.last_signal else None,
            'asset_delta': self.asset_delta,
            'avg_latency_ms': self.avg_latency_ms,
            'total_signals': self.total_signals,
            'total_trades': self.total_trades
        }
