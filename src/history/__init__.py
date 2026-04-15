"""
Trading History Recording and Analytics Module.

This module provides:
- Trade recording and persistence
- Price snapshot collection
- Report generation for various time periods
- Analytics and optimization suggestions
"""

from .trading_history import (
    TradeRecord,
    PriceSnapshot,
    TradingHistoryRecorder
)
from .report_generator import (
    ReportGenerator,
    TradingReport,
    ReportPeriod
)
from .analytics import (
    AnalyticsEngine,
    OptimizationSuggestion
)

__all__ = [
    'TradeRecord',
    'PriceSnapshot',
    'TradingHistoryRecorder',
    'ReportGenerator',
    'TradingReport',
    'ReportPeriod',
    'AnalyticsEngine',
    'OptimizationSuggestion'
]
