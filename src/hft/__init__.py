"""
HFT (High-Frequency Trading) Layer for HMM Trading Bot.

This module provides real-time data processing and inference capabilities
for second-by-second trading decisions.
"""

from .websocket_manager import WebSocketManager, MockWebSocketProvider
from .feature_engine import FeatureEngine
from .hft_processor import HFTProcessor
from .hft_executor import HFTEditor
from .hft_models import (
    TickData,
    OrderBookData,
    HFTSignal,
    HFTState,
    FeatureVector,
    SignalType,
    HMMState
)

__all__ = [
    'WebSocketManager',
    'MockWebSocketProvider',
    'FeatureEngine',
    'HFTProcessor',
    'HFTEditor',
    'TickData',
    'OrderBookData',
    'HFTSignal',
    'HFTState',
    'FeatureVector',
    'SignalType',
    'HMMState'
]
