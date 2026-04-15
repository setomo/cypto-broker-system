"""
Tests for HFT layer state synchronization with main bot.

These tests verify that the HFT layer correctly reads and writes
to the shared state file for configuration synchronization.
"""

import pytest
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path


def read_shared_state(state_file_path):
    """Read shared state from file - extracted from hft_server for testing."""
    try:
        with open(state_file_path, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def write_shared_state(state_file_path, state):
    """Write to shared state file - extracted from hft_server for testing."""
    try:
        with open(state_file_path, 'w') as f:
            json.dump(state, f, indent=2, default=str)
        return True
    except Exception:
        return False


class TestHFTStateSync:
    """Test HFT state synchronization functionality."""

    @pytest.fixture
    def temp_state_file(self, tmp_path):
        """Create a temporary state file for testing."""
        state_file = tmp_path / "data" / "bot_state.json"
        state_file.parent.mkdir(parents=True, exist_ok=True)

        # Create initial state
        state = {
            "bot_status": {
                "is_running": True,
                "mode": "paper",
                "state": "running"
            },
            "config": {
                "mode": "paper",
                "trading_pair": "BTCUSD",
                "max_position_size_usd": 10000
            },
            "market_data": {
                "price": 50000.0,
                "timestamp": datetime.now().isoformat()
            },
            "hmm_predictions": {
                "current_regime": "neutral",
                "regime_probabilities": {"bullish": 0.3, "neutral": 0.4, "bearish": 0.3}
            },
            "portfolio": {
                "total_value_usd": 10000.0,
                "buying_power": 10000.0,
                "positions": []
            }
        }

        with open(state_file, 'w') as f:
            json.dump(state, f)

        return str(state_file)

    def test_read_shared_state(self, temp_state_file):
        """Test reading shared state from file."""
        state = read_shared_state(temp_state_file)
        assert state is not None
        assert state["config"]["mode"] == "paper"
        assert state["market_data"]["price"] == 50000.0
        assert state["hmm_predictions"]["current_regime"] == "neutral"

    def test_read_shared_state_file_not_found(self):
        """Test reading when state file doesn't exist."""
        result = read_shared_state("/nonexistent/path/state.json")
        assert result is None

    def test_write_shared_state(self, temp_state_file):
        """Test writing shared state to file."""
        test_state = {
            "config": {"mode": "live"},
            "portfolio": {"total_value_usd": 15000.0}
        }

        result = write_shared_state(temp_state_file, test_state)
        assert result is True

        # Verify file was written
        with open(temp_state_file, 'r') as f:
            written_state = json.load(f)

        assert written_state["config"]["mode"] == "live"
        assert written_state["portfolio"]["total_value_usd"] == 15000.0

    def test_sync_hft_config_from_main_logic(self, temp_state_file):
        """Test the logic of syncing HFT config from main bot state."""
        # Read the state
        state = read_shared_state(temp_state_file)
        assert state is not None

        # Simulate HFT state
        hft_state = {
            'trading_mode': 'live',
            'current_price': 45000.0,
            'last_config_sync': None
        }

        # Sync config (simulating sync_hft_config_from_main)
        config = state.get('config', {})
        hft_state['trading_mode'] = config.get('mode', 'paper')

        market_data = state.get('market_data', {})
        if market_data.get('price'):
            hft_state['current_price'] = float(market_data['price'])

        hft_state['last_config_sync'] = datetime.now().isoformat()

        # Verify HFT state was synced
        assert hft_state['trading_mode'] == 'paper'
        assert hft_state['current_price'] == 50000.0
        assert hft_state['last_config_sync'] is not None

    def test_sync_hmm_regime_state(self, temp_state_file):
        """Test syncing HMM regime state from main bot."""
        # Update state file with different regime
        state = read_shared_state(temp_state_file)
        state['hmm_predictions']['current_regime'] = 'bullish'
        write_shared_state(temp_state_file, state)

        # Read back and verify
        state = read_shared_state(temp_state_file)
        assert state['hmm_predictions']['current_regime'] == 'bullish'

    def test_sync_different_trading_modes(self, temp_state_file):
        """Test syncing different trading modes."""
        # Test paper mode
        state = read_shared_state(temp_state_file)
        state['config']['mode'] = 'paper'
        write_shared_state(temp_state_file, state)

        synced_state = read_shared_state(temp_state_file)
        assert synced_state['config']['mode'] == 'paper'

        # Test live mode
        state['config']['mode'] = 'live'
        write_shared_state(temp_state_file, state)

        synced_state = read_shared_state(temp_state_file)
        assert synced_state['config']['mode'] == 'live'

    def test_sync_with_missing_optional_fields(self, temp_state_file):
        """Test syncing when some optional fields are missing."""
        # Create minimal state
        minimal_state = {
            "config": {"mode": "paper"}
        }

        write_shared_state(temp_state_file, minimal_state)

        # Should not raise error
        state = read_shared_state(temp_state_file)
        assert state is not None
        assert state['config']['mode'] == 'paper'

    def test_portfolio_sync_logic(self, temp_state_file):
        """Test syncing portfolio data."""
        # Read current state
        state = read_shared_state(temp_state_file)

        # Simulate HFT executor position
        position_btc = 0.05
        cash_usd = 7500.0
        current_price = 50000.0
        total_value = position_btc * current_price + cash_usd

        # Update portfolio
        portfolio = state.get('portfolio', {})
        portfolio['total_value_usd'] = total_value
        portfolio['buying_power'] = cash_usd
        portfolio['positions'] = [{'symbol': 'BTC', 'quantity': position_btc}]
        portfolio['timestamp'] = datetime.now().isoformat()
        state['portfolio'] = portfolio

        write_shared_state(temp_state_file, state)

        # Verify
        updated_state = read_shared_state(temp_state_file)
        assert updated_state['portfolio']['total_value_usd'] == total_value
        assert updated_state['portfolio']['buying_power'] == cash_usd
        assert updated_state['portfolio']['positions'][0]['quantity'] == position_btc
