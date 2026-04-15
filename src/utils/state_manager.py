"""State manager for bot-to-UI communication.

This module handles reading/writing bot state to a shared JSON file
that the dashboard can read for live updates.
"""

import json
import threading
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime
from .logger import log


class StateManager:
    """
    Manages shared state between the trading bot and dashboard.

    Uses a JSON file for communication:
    - Bot writes: market data, current signals, portfolio state
    - Dashboard reads: displays live data
    - Dashboard writes: configuration changes, manual overrides
    - Bot reads: strategy settings, trading hours, mode changes
    """

    def __init__(self, state_file: str = "data/bot_state.json"):
        """
        Initialize the state manager.

        Args:
            state_file: Path to the JSON state file
        """
        # Use absolute path to ensure correct location regardless of working directory
        self.state_file = Path(state_file).resolve()

        # Log the full path for debugging
        log.info(f"StateManager: State file path = {self.state_file}")
        log.info(f"StateManager: Parent directory = {self.state_file.parent}")

        import os
        log.info(f"StateManager: Current working directory = {os.getcwd()}")
        log.info(f"StateManager: User = {os.getenv('USER', 'unknown')}")

        self.state_file.parent.mkdir(parents=True, exist_ok=True)

        # Ensure parent directory is writable
        try:
            os.chmod(self.state_file.parent, 0o777)
            log.info(f"StateManager: Set permissions on {self.state_file.parent}")
        except Exception as e:
            log.warning(f"StateManager: Could not set permissions: {e}")

        self._lock = threading.Lock()

        # Initialize state file if it doesn't exist
        if not self.state_file.exists():
            log.info(f"StateManager: Creating state file at {self.state_file}")
            self._save_state(self._get_default_state())
        else:
            log.info(f"StateManager: State file already exists at {self.state_file}")

    def _get_default_state(self) -> Dict[str, Any]:
        """Get default bot state structure."""
        return {
            # Bot status
            "bot_status": {
                "is_running": False,
                "last_update": datetime.now().isoformat(),
                "mode": "paper",  # "paper" or "live"
                "state": "idle"  # "idle", "fetching_data", "analyzing", "trading"
            },

            # Configuration (written by UI, read by bot)
            "config": {
                "trading_pair": "BTCUSD",
                "strategy": "hmm_regime",
                "paper_initial_balance": 10000.0,
                "max_position_size_usd": 10000,
                "max_risk_per_trade_pct": 1.0,
                "weekly_drawdown_limit_pct": 5.0,
                "max_drawdown_halt_pct": 10.0,
                "trading_enabled": True,
                "mode": "paper",  # "paper" or "live"
                "trading_hours": {
                    "enabled": False,
                    "start_hour": 8,
                    "end_hour": 17,
                    "timezone": "EST"
                }
            },

            # Live market data (written by bot, read by UI)
            "market_data": {
                "timestamp": None,
                "price": None,
                "price_change_24h": None,
                "volume_24h": None,
                "high_24h": None,
                "low_24h": None
            },

            # HMM Predictions (written by bot, read by UI)
            "hmm_predictions": {
                "timestamp": None,
                "current_regime": None,
                "regime_probabilities": {},
                "scenarios": [],
                "confidence": None
            },

            # Trading signals (written by bot, read by UI)
            "signals": {
                "last_signal": None,
                "signal_history": []
            },

            # Portfolio state (written by bot, read by UI)
            "portfolio": {
                "timestamp": None,
                "total_value_usd": 10000.0,
                "buying_power": 10000.0,
                "positions": [],
                "unrealized_pnl": 0.0,
                "realized_pnl": 0.0
            },

            # Performance metrics (written by bot, read by UI)
            "performance": {
                "total_return": 0.0,
 "daily_pnl": 0.0,
                "weekly_pnl": 0.0,
                "win_rate": 0.0,
                "total_trades": 0,
                "sharpe_ratio": 0.0,
                "max_drawdown": 0.0
            }
        }

    def _read_state(self) -> Dict[str, Any]:
        """Read current state from file."""
        try:
            with open(self.state_file, 'r') as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return self._get_default_state()

    def _save_state(self, state: Dict[str, Any]) -> None:
        """Save state to file."""
        import os
        log.info(f"StateManager._save_state: Attempting to write to {self.state_file}")
        log.info(f"StateManager._save_state: File exists = {self.state_file.exists()}")
        log.info(f"StateManager._save_state: Parent exists = {self.state_file.parent.exists()}")

        # Check permissions
        try:
            parent_stat = os.stat(self.state_file.parent)
            log.info(f"StateManager._save_state: Parent directory permissions = {oct(parent_stat.st_mode)}")
            log.info(f"StateManager._save_state: Parent directory owner UID = {parent_stat.st_uid}")
        except Exception as e:
            log.warning(f"StateManager._save_state: Could not stat parent: {e}")

        try:
            with open(self.state_file, 'w') as f:
                json.dump(state, f, indent=2, default=str)
            log.info(f"StateManager._save_state: Successfully wrote state to {self.state_file}")
        except PermissionError as e:
            log.error(f"StateManager._save_state: Permission denied writing to {self.state_file}")
            log.error(f"StateManager._save_state: Error details = {e}")
            # Try to list directory contents
            try:
                import subprocess
                result = subprocess.run(['ls', '-la', str(self.state_file.parent)],
                                       capture_output=True, text=True)
                log.error(f"StateManager._save_state: Directory listing = {result.stdout}")
            except:
                pass
            raise

    def update_field(self, section: str, field: str, value: Any) -> None:
        """
        Update a specific field in the state.

        Args:
            section: State section (e.g., 'market_data', 'config')
            field: Field name within section
            value: New value
        """
        with self._lock:
            state = self._read_state()
            if section not in state:
                state[section] = {}
            state[section][field] = value
            state["bot_status"]["last_update"] = datetime.now().isoformat()
            self._save_state(state)
            log.debug(f"Updated state: {section}.{field} = {value}")

    def update_section(self, section: str, data: Dict[str, Any]) -> None:
        """
        Update an entire section of the state.

        Args:
            section: State section to update
            data: Dictionary of fields to update
        """
        with self._lock:
            state = self._read_state()
            if section not in state:
                state[section] = {}
            state[section].update(data)
            state["bot_status"]["last_update"] = datetime.now().isoformat()
            self._save_state(state)

    def get_state(self) -> Dict[str, Any]:
        """Get complete state."""
        return self._read_state()

    def get_section(self, section: str) -> Dict[str, Any]:
        """Get a specific section of the state."""
        state = self._read_state()
        return state.get(section, {})

    def get_field(self, section: str, field: str, default: Any = None) -> Any:
        """Get a specific field from the state."""
        state = self._read_state()
        return state.get(section, {}).get(field, default)

    def update_config(self, config: Dict[str, Any]) -> None:
        """
        Update configuration from UI.

        Args:
            config: Configuration dictionary from UI
        """
        with self._lock:
            state = self._read_state()
            state["config"].update(config)
            state["bot_status"]["last_update"] = datetime.now().isoformat()
            self._save_state(state)
            log.info(f"Configuration updated via UI: {config}")

    def update_market_data(self, price: float, **kwargs) -> None:
        """
        Update live market data.

        Args:
            price: Current price
            **kwargs: Additional market data fields
        """
        market_data = {
            "timestamp": datetime.now().isoformat(),
            "price": price,
            **kwargs
        }
        self.update_section("market_data", market_data)

    def update_hmm_predictions(self, regime: str, probabilities: Dict[str, float],
                               scenarios: List[Dict], confidence: float) -> None:
        """
        Update HMM prediction results.

        Args:
            regime: Current detected regime
            probabilities: Regime probability distribution
            scenarios: List of predicted scenarios
            confidence: Prediction confidence score
        """
        prediction_data = {
            "timestamp": datetime.now().isoformat(),
            "current_regime": regime,
            "regime_probabilities": probabilities,
            "scenarios": scenarios,
            "confidence": confidence
        }
        self.update_section("hmm_predictions", prediction_data)

    def add_signal(self, signal_type: str, confidence: float, pair: str,
                   reasoning: str) -> None:
        """
        Add a new trading signal to history.

        Args:
            signal_type: Signal type (buy/sell/hold)
            confidence: Signal confidence
            pair: Trading pair
            reasoning: Signal reasoning
        """
        with self._lock:
            state = self._read_state()

            new_signal = {
                "timestamp": datetime.now().isoformat(),
                "type": signal_type,
                "confidence": confidence,
                "pair": pair,
                "reasoning": reasoning
            }

            state["signals"]["last_signal"] = new_signal
            # Keep last 50 signals
            state["signals"]["signal_history"].insert(0, new_signal)
            state["signals"]["signal_history"] = state["signals"]["signal_history"][:50]

            self._save_state(state)

    def update_portfolio(self, total_value: float, buying_power: float,
                        positions: List[Dict], unrealized_pnl: float) -> None:
        """
        Update portfolio state.

        Args:
            total_value: Total portfolio value
            buying_power: Available cash
            positions: List of open positions
            unrealized_pnl: Unrealized profit/loss
        """
        portfolio_data = {
            "timestamp": datetime.now().isoformat(),
            "total_value_usd": total_value,
            "buying_power": buying_power,
            "positions": positions,
            "unrealized_pnl": unrealized_pnl
        }
        self.update_section("portfolio", portfolio_data)

    def set_bot_running(self, is_running: bool) -> None:
        """Set bot running status."""
        with self._lock:
            state = self._read_state()
            state["bot_status"]["is_running"] = is_running
            state["bot_status"]["state"] = "running" if is_running else "idle"
            state["bot_status"]["last_update"] = datetime.now().isoformat()
            self._save_state(state)

    def set_bot_state(self, state: str) -> None:
        """Set bot internal state."""
        with self._lock:
            current_state = self._read_state()
            current_state["bot_status"]["state"] = state
            current_state["bot_status"]["last_update"] = datetime.now().isoformat()
            self._save_state(current_state)

    def reset_portfolio(self, initial_balance: float) -> None:
        """
        Reset portfolio to initial state for new simulation.

        Args:
            initial_balance: New initial balance in USD
        """
        with self._lock:
            state = self._read_state()

            # Reset portfolio
            state["portfolio"] = {
                "timestamp": datetime.now().isoformat(),
                "total_value_usd": initial_balance,
                "buying_power": initial_balance,
                "positions": [],
                "unrealized_pnl": 0.0,
                "realized_pnl": 0.0
            }

            # Reset performance metrics
            state["performance"] = {
                "total_return": 0.0,
                "daily_pnl": 0.0,
                "weekly_pnl": 0.0,
                "win_rate": 0.0,
                "total_trades": 0,
                "sharpe_ratio": 0.0,
                "max_drawdown": 0.0
            }

            # Update config with new initial balance
            state["config"]["paper_initial_balance"] = initial_balance

            state["bot_status"]["last_update"] = datetime.now().isoformat()
            self._save_state(state)
            log.info(f"Portfolio reset with initial balance: ${initial_balance:.2f}")


# Global state manager instance
_state_manager: Optional[StateManager] = None


def get_state_manager() -> StateManager:
    """Get the global state manager instance."""
    global _state_manager
    if _state_manager is None:
        _state_manager = StateManager()
    return _state_manager
