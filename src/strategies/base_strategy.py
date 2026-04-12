"""Base strategy interface for the trading bot."""

from abc import ABC, abstractmethod
from typing import Tuple
import pandas as pd
from ..models.models import TradeSignal


class BaseStrategy(ABC):
    """
    Abstract base class for trading strategies.

    All strategies must implement:
    - generate_signal: Core strategy logic
    - name: Human-readable strategy name
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Return strategy name."""
        pass

    @abstractmethod
    def generate_signal(self, df: pd.DataFrame, **kwargs) -> TradeSignal:
        """
        Generate a trading signal based on market data.

        Args:
            df: DataFrame with OHLCV data
            **kwargs: Additional strategy-specific parameters

        Returns:
            TradeSignal with buy/sell/hold recommendation
        """
        pass

    def validate_data(self, df: pd.DataFrame) -> bool:
        """
        Validate that input data is sufficient for strategy analysis.

        Args:
            df: DataFrame to validate

        Returns:
            True if data is sufficient
        """
        if len(df) < 50:
            return False

        if df['close'].isna().any():
            return False

        return True
