"""
Trading History Recording Module.

This module handles recording and persisting trade history and price snapshots.
"""

import json
import os
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, asdict
from pathlib import Path
from collections import deque


@dataclass
class TradeRecord:
    """Represents a recorded trade."""
    timestamp: str  # ISO format string
    mode: str  # 'bot' or 'manual'
    action: str  # 'buy' or 'sell'
    price: float
    amount: float
    value_usd: float
    signal_type: str  # from HFT model (buy/sell/hold)
    confidence: float
    hmm_regime: str  # bullish/neutral/bearish
    aggressiveness: Optional[str] = None  # aggressive/moderate/conservative (bot mode only)
    pnl: Optional[float] = None  # For sell trades
    holding_period_minutes: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'TradeRecord':
        """Create from dictionary."""
        return cls(**data)


@dataclass
class PriceSnapshot:
    """Represents a price snapshot for analysis."""
    timestamp: str  # ISO format string
    price: float
    hft_signal: str  # buy/sell/hold
    hft_confidence: float
    hmm_regime: str  # bullish/neutral/bearish
    trading_mode: str  # bot/manual
    aggressiveness: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'PriceSnapshot':
        """Create from dictionary."""
        return cls(**data)


class TradingHistoryRecorder:
    """
    Records and manages trading history.

    Features:
    - Record trades (both bot and manual mode)
    - Record price snapshots at intervals
    - Persist to JSON file
    - Load and query historical data
    """

    def __init__(self, data_dir: str = "data"):
        """
        Initialize the trading history recorder.

        Args:
            data_dir: Directory to store history files
        """
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self.history_file = self.data_dir / "trading_history.json"

        # In-memory buffers
        self._trades: List[TradeRecord] = []
        self._price_snapshots: List[PriceSnapshot] = []

        # Recording state
        self._recording = False
        self._start_time: Optional[datetime] = None

        # Track open positions for P&L calculation
        self._open_positions: Dict[str, Dict[str, Any]] = {}

        # Load existing history if available
        self._load_history()

    def _load_history(self) -> None:
        """Load existing history from file."""
        if not self.history_file.exists():
            return

        try:
            with open(self.history_file, 'r') as f:
                data = json.load(f)

            self._trades = [TradeRecord.from_dict(t) for t in data.get('trades', [])]
            self._price_snapshots = [
                PriceSnapshot.from_dict(s) for s in data.get('price_snapshots', [])
            ]

            # Restore recording state if was in progress
            if data.get('recording'):
                self._recording = True
                if data.get('start_time'):
                    self._start_time = datetime.fromisoformat(data['start_time'])
        except (json.JSONDecodeError, KeyError, TypeError):
            # Start fresh if file is corrupted
            self._trades = []
            self._price_snapshots = []

    def _save_history(self) -> None:
        """Save history to file."""
        data = {
            'trades': [t.to_dict() for t in self._trades],
            'price_snapshots': [s.to_dict() for s in self._price_snapshots],
            'recording': self._recording,
            'start_time': self._start_time.isoformat() if self._start_time else None,
            'last_updated': datetime.now().isoformat()
        }

        with open(self.history_file, 'w') as f:
            json.dump(data, f, indent=2)

    def start_recording(self) -> None:
        """Start recording trading history."""
        self._recording = True
        self._start_time = datetime.now()
        self._save_history()

    def stop_recording(self) -> None:
        """Stop recording trading history."""
        self._recording = False
        self._save_history()

    def is_recording(self) -> bool:
        """Check if recording is active."""
        return self._recording

    def record_trade(
        self,
        action: str,  # 'buy' or 'sell'
        price: float,
        amount: float,
        signal_type: str,
        confidence: float,
        hmm_regime: str,
        mode: str,  # 'bot' or 'manual'
        aggressiveness: Optional[str] = None
    ) -> TradeRecord:
        """
        Record a trade.

        Args:
            action: 'buy' or 'sell'
            price: Execution price
            amount: Amount of base asset
            signal_type: HFT signal type
            confidence: Signal confidence
            hmm_regime: Current HMM regime
            mode: Trading mode (bot/manual)
            aggressiveness: Aggressiveness level (for bot mode)

        Returns:
            The created TradeRecord
        """
        value_usd = price * amount
        timestamp = datetime.now()

        # Calculate P&L for sell trades
        pnl = None
        holding_period = None

        if action == 'sell':
            # Find the corresponding buy position
            position_key = 'default'  # Could be made pair-specific
            if position_key in self._open_positions:
                pos = self._open_positions[position_key]
                buy_price = pos['price']
                buy_time = pos['timestamp']

                # Calculate P&L
                pnl = (price - buy_price) * amount

                # Calculate holding period
                if isinstance(buy_time, datetime):
                    holding_period = int((timestamp - buy_time).total_seconds() / 60)

                # Remove the position
                del self._open_positions[position_key]

        # Create trade record
        trade = TradeRecord(
            timestamp=timestamp.isoformat(),
            mode=mode,
            action=action,
            price=price,
            amount=amount,
            value_usd=value_usd,
            signal_type=signal_type,
            confidence=confidence,
            hmm_regime=hmm_regime,
            aggressiveness=aggressiveness,
            pnl=pnl,
            holding_period_minutes=holding_period
        )

        # Track open positions
        if action == 'buy':
            self._open_positions['default'] = {
                'price': price,
                'amount': amount,
                'timestamp': timestamp
            }

        # Add to history
        self._trades.insert(0, trade)  # Most recent first

        # Save to file
        self._save_history()

        return trade

    def record_price_snapshot(
        self,
        price: float,
        hft_signal: str,
        hft_confidence: float,
        hmm_regime: str,
        trading_mode: str,
        aggressiveness: Optional[str] = None
    ) -> PriceSnapshot:
        """
        Record a price snapshot.

        Args:
            price: Current price
            hft_signal: HFT signal at this moment
            hft_confidence: Signal confidence
            hmm_regime: Current HMM regime
            trading_mode: Current trading mode
            aggressiveness: Current aggressiveness level

        Returns:
            The created PriceSnapshot
        """
        snapshot = PriceSnapshot(
            timestamp=datetime.now().isoformat(),
            price=price,
            hft_signal=hft_signal,
            hft_confidence=hft_confidence,
            hmm_regime=hmm_regime,
            trading_mode=trading_mode,
            aggressiveness=aggressiveness
        )

        self._price_snapshots.insert(0, snapshot)
        self._save_history()

        return snapshot

    def get_trades(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        mode: Optional[str] = None,
        action: Optional[str] = None
    ) -> List[TradeRecord]:
        """
        Get trades with optional filtering.

        Args:
            start_time: Filter trades after this time
            end_time: Filter trades before this time
            mode: Filter by mode ('bot' or 'manual')
            action: Filter by action ('buy' or 'sell')

        Returns:
            List of filtered TradeRecords
        """
        filtered = self._trades

        if start_time:
            filtered = [
                t for t in filtered
                if datetime.fromisoformat(t.timestamp) >= start_time
            ]

        if end_time:
            filtered = [
                t for t in filtered
                if datetime.fromisoformat(t.timestamp) <= end_time
            ]

        if mode:
            filtered = [t for t in filtered if t.mode == mode]

        if action:
            filtered = [t for t in filtered if t.action == action]

        return filtered

    def get_snapshots(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ) -> List[PriceSnapshot]:
        """
        Get price snapshots with optional filtering.

        Args:
            start_time: Filter snapshots after this time
            end_time: Filter snapshots before this time

        Returns:
            List of filtered PriceSnapshots
        """
        filtered = self._price_snapshots

        if start_time:
            filtered = [
                s for s in filtered
                if datetime.fromisoformat(s.timestamp) >= start_time
            ]

        if end_time:
            filtered = [
                s for s in filtered
                if datetime.fromisoformat(s.timestamp) <= end_time
            ]

        return filtered

    def get_recording_duration(self) -> Optional[timedelta]:
        """Get the duration of the current recording session."""
        if not self._start_time:
            return None
        return datetime.now() - self._start_time

    def get_statistics(self) -> Dict[str, Any]:
        """Get overall statistics about the recorded history."""
        total_trades = len(self._trades)
        buy_trades = len([t for t in self._trades if t.action == 'buy'])
        sell_trades = len([t for t in self._trades if t.action == 'sell'])

        # Calculate total P&L from completed trades
        total_pnl = sum(t.pnl for t in self._trades if t.pnl is not None)

        # Win rate
        profitable_trades = len([t for t in self._trades if t.pnl and t.pnl > 0])
        losing_trades = len([t for t in self._trades if t.pnl and t.pnl < 0])
        win_rate = profitable_trades / (profitable_trades + losing_trades) if (profitable_trades + losing_trades) > 0 else 0

        # Mode breakdown
        bot_trades = len([t for t in self._trades if t.mode == 'bot'])
        manual_trades = len([t for t in self._trades if t.mode == 'manual'])

        return {
            'total_trades': total_trades,
            'buy_trades': buy_trades,
            'sell_trades': sell_trades,
            'total_pnl': total_pnl,
            'win_rate': win_rate,
            'profitable_trades': profitable_trades,
            'losing_trades': losing_trades,
            'bot_trades': bot_trades,
            'manual_trades': manual_trades,
            'price_snapshots': len(self._price_snapshots),
            'recording_active': self._recording,
            'recording_duration_seconds': self.get_recording_duration().total_seconds() if self.get_recording_duration() else 0
        }

    def clear_history(self) -> None:
        """Clear all recorded history."""
        self._trades = []
        self._price_snapshots = []
        self._open_positions = {}
        self._start_time = None
        self._recording = False
        self._save_history()
