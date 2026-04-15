"""
Feature Engine for HFT layer.

Calculates real-time features from tick data and order book updates
for use by the XGBoost inference model.
"""

import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Deque
from collections import deque

from .hft_models import TickData, OrderBookData, FeatureVector, HMMState
from ..utils.logger import log


class FeatureEngine:
    """
    Real-time feature calculator for HFT inference.

    Features calculated:
    1. Log Returns: ln(P_t / P_{t-1})
    2. Order Book Imbalance (OBI): (BidSize - AskSize) / (BidSize + AskSize)
    3. Volatility: Rolling standard deviation of log returns
    4. HMM Context: Current regime state from macro layer
    5. Price Pressure: Net trade imbalance over window

    Attributes:
        log_return_window: Number of ticks for log return calculation
        volatility_window: Number of ticks for volatility calculation
        price_pressure_window: Number of ticks for price pressure
    """

    def __init__(
        self,
        log_return_window: int = 10,
        volatility_window: int = 30,
        price_pressure_window: int = 20,
        hmm_state: HMMState = HMMState.NEUTRAL
    ):
        """
        Initialize the feature engine.

        Args:
            log_return_window: Number of recent ticks for log return
            volatility_window: Number of ticks for volatility calculation
            price_pressure_window: Number of ticks for price pressure
            hmm_state: Initial HMM state
        """
        self.log_return_window = log_return_window
        self.volatility_window = volatility_window
        self.price_pressure_window = price_pressure_window

        # HMM state from macro layer
        self._hmm_state = hmm_state

        # Rolling data buffers
        self._price_history: Deque[float] = deque(maxlen=volatility_window + 10)
        self._log_returns: Deque[float] = deque(maxlen=volatility_window + 10)
        self._orderbook_history: Deque[OrderBookData] = deque(maxlen=price_pressure_window + 10)
        self._tick_history: Deque[TickData] = deque(maxlen=price_pressure_window + 10)

        # Latest values
        self._latest_price: Optional[float] = None
        self._latest_orderbook: Optional[OrderBookData] = None
        self._latest_tick: Optional[TickData] = None

        # Feature cache
        self._cached_features: Optional[FeatureVector] = None
        self._last_update_time: Optional[datetime] = None

        # Statistics
        self._feature_calculations = 0
        self._total_log_return = 0.0
        self._total_volatility = 0.0

    def update_hmm_state(self, state: HMMState) -> None:
        """
        Update the HMM state from the macro layer.

        Args:
            state: New HMM regime state
        """
        self._hmm_state = state
        log.debug(f"FeatureEngine HMM state updated to: {state.value}")

    def on_tick(self, tick: TickData) -> None:
        """
        Process incoming tick data.

        Args:
            tick: New tick data
        """
        self._latest_tick = tick
        self._price_history.append(tick.price)

        # Calculate log return if we have previous price
        if len(self._price_history) > 1:
            prices = list(self._price_history)
            log_return = np.log(tick.price / prices[-2])
            self._log_returns.append(log_return)

        self._latest_price = tick.price
        self._tick_history.append(tick)

    def on_orderbook(self, orderbook: OrderBookData) -> None:
        """
        Process incoming order book data.

        Args:
            orderbook: New order book snapshot
        """
        self._latest_orderbook = orderbook
        self._orderbook_history.append(orderbook)

    def calculate_log_return(self) -> float:
        """
        Calculate the most recent log return.

        Returns:
            Log return value, or 0.0 if insufficient data
        """
        if len(self._log_returns) == 0:
            return 0.0
        return self._log_returns[-1]

    def calculate_volatility(self) -> float:
        """
        Calculate rolling volatility (standard deviation of log returns).

        Returns:
            Volatility value, or 0.0 if insufficient data
        """
        if len(self._log_returns) < 2:
            return 0.0

        returns_array = np.array(self._log_returns)
        return float(np.std(returns_array[-self.volatility_window:]))

    def calculate_order_book_imbalance(self, depth: int = 5) -> float:
        """
        Calculate order book imbalance from latest order book.

        Args:
            depth: Number of order book levels to consider

        Returns:
            Imbalance value between -1 and 1
        """
        if self._latest_orderbook is None:
            return 0.0
        return self._latest_orderbook.get_order_book_imbalance(depth=depth)

    def calculate_price_pressure(self) -> float:
        """
        Calculate price pressure from recent tick flow.

        Price pressure is the weighted sum of tick directions,
        where buy ticks contribute +1 and sell ticks contribute -1.

        Returns:
            Price pressure value between -1 and 1
        """
        if len(self._tick_history) == 0:
            return 0.0

        pressure = 0.0
        weights = np.linspace(0.5, 1.0, len(self._tick_history))

        for i, tick in enumerate(self._tick_history):
            direction = 1.0 if tick.side == 'buy' else -1.0
            pressure += direction * weights[i]

        return pressure / len(self._tick_history)

    def calculate_mid_price_spread(self) -> Optional[float]:
        """
        Calculate the bid-ask spread as a percentage of mid price.

        Returns:
            Spread percentage, or None if insufficient data
        """
        if self._latest_orderbook is None:
            return None

        best_bid = self._latest_orderbook.best_bid
        best_ask = self._latest_orderbook.best_ask

        if best_bid is None or best_ask is None:
            return None

        mid_price = (best_bid + best_ask) / 2
        spread = best_ask - best_bid

        return (spread / mid_price) * 100

    def calculate_volume_imbalance(self) -> float:
        """
        Calculate volume imbalance from recent ticks.

        Returns:
            Volume imbalance between -1 (all sell volume) and 1 (all buy volume)
        """
        if len(self._tick_history) == 0:
            return 0.0

        buy_volume = sum(tick.quantity for tick in self._tick_history if tick.side == 'buy')
        sell_volume = sum(tick.quantity for tick in self._tick_history if tick.side == 'sell')

        total = buy_volume + sell_volume
        if total == 0:
            return 0.0

        return (buy_volume - sell_volume) / total

    def get_feature_vector(self) -> FeatureVector:
        """
        Get the complete feature vector for model inference.

        Returns:
            FeatureVector with all calculated features
        """
        log_return = self.calculate_log_return()
        volatility = self.calculate_volatility()
        obi = self.calculate_order_book_imbalance()
        price_pressure = self.calculate_price_pressure()

        # Additional features
        additional = {
            'spread_pct': self.calculate_mid_price_spread() or 0.0,
            'volume_imbalance': self.calculate_volume_imbalance()
        }

        feature_vector = FeatureVector(
            timestamp=datetime.now(),
            log_returns=log_return,
            order_book_imbalance=obi,
            volatility=volatility,
            hmm_state=self._hmm_state,
            price_pressure=price_pressure,
            additional_features=additional
        )

        # Update cache and statistics
        self._cached_features = feature_vector
        self._last_update_time = datetime.now()
        self._feature_calculations += 1
        self._total_log_return += abs(log_return)
        self._total_volatility += volatility

        return feature_vector

    def get_features_dict(self) -> Dict[str, Any]:
        """
        Get features as a dictionary (useful for logging/debugging).

        Returns:
            Dictionary of feature names to values
        """
        fv = self.get_feature_vector()

        return {
            'timestamp': fv.timestamp.isoformat(),
            'log_returns': fv.log_returns,
            'order_book_imbalance': fv.order_book_imbalance,
            'volatility': fv.volatility,
            'hmm_state': fv.hmm_state.value,
            'price_pressure': fv.price_pressure,
            'spread_pct': fv.additional_features.get('spread_pct', 0),
            'volume_imbalance': fv.additional_features.get('volume_imbalance', 0)
        }

    def get_statistics(self) -> Dict[str, Any]:
        """
        Get feature engine statistics.

        Returns:
            Dictionary with engine statistics
        """
        return {
            'feature_calculations': self._feature_calculations,
            'avg_log_return_magnitude': self._total_log_return / max(self._feature_calculations, 1),
            'avg_volatility': self._total_volatility / max(self._feature_calculations, 1),
            'price_history_length': len(self._price_history),
            'log_returns_length': len(self._log_returns),
            'tick_history_length': len(self._tick_history),
            'orderbook_history_length': len(self._orderbook_history),
            'hmm_state': self._hmm_state.value
        }

    def reset(self) -> None:
        """Reset all feature buffers and statistics."""
        self._price_history.clear()
        self._log_returns.clear()
        self._orderbook_history.clear()
        self._tick_history.clear()
        self._latest_price = None
        self._latest_orderbook = None
        self._latest_tick = None
        self._cached_features = None
        self._last_update_time = None
        self._feature_calculations = 0
        self._total_log_return = 0.0
        self._total_volatility = 0.0
        log.info("FeatureEngine reset complete")

    def is_ready(self, min_data_points: int = 10) -> bool:
        """
        Check if enough data has been collected for reliable features.

        Args:
            min_data_points: Minimum number of data points required

        Returns:
            True if engine is ready for inference
        """
        return len(self._log_returns) >= min_data_points
