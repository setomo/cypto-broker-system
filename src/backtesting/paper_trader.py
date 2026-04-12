"""Paper trading engine for simulated live trading."""

from typing import Optional, Dict, Any
from datetime import datetime
import pandas as pd
from ..utils.kraken_client import KrakenClient
from ..utils.logger import log
from ..models.models import TradeSignal


class PaperTrader:
    """
    Paper trading engine using Kraken CLI.

    Simulates trading using live Kraken data but without real money.
    Uses the kraken paper trading commands for execution.
    """

    def __init__(self, initial_balance: float = 10000.0):
        """
        Initialize the paper trader.

        Args:
            initial_balance: Starting USD balance
        """
        self.client = KrakenClient(paper_mode=True)
        self.initial_balance = initial_balance
        self.balance_usd = initial_balance
        self.positions: Dict[str, Dict[str, Any]] = {}
        self.trade_history: list = []

    def initialize_account(self) -> Dict[str, Any]:
        """
        Initialize a paper trading account with Kraken.

        Returns:
            Account initialization response
        """
        log.info(f"Initializing paper account with ${self.initial_balance:.2f}")
        return self.client.init_paper_account(self.initial_balance)

    def get_balance(self) -> float:
        """
        Get current paper trading balance.

        Returns:
            Current USD balance
        """
        return self.balance_usd

    def execute_signal(self, signal: TradeSignal, current_price: float) -> Optional[Dict[str, Any]]:
        """
        Execute a trading signal using paper trading.

        Args:
            signal: Trading signal to execute
            current_price: Current market price

        Returns:
            Order result or None if no trade
        """
        if signal.signal_type == "hold" or signal.suggested_size_pct == 0:
            log.info("No trade - holding position")
            return None

        # Determine order side
        if signal.signal_type in ["buy", "strong_buy"]:
            side = "buy"
        elif signal.signal_type in ["sell", "strong_sell"]:
            side = "sell"
        else:
            return None

        # Calculate position size
        position_value = self.balance_usd * (signal.suggested_size_pct / 100)
        amount = position_value / current_price

        log.info(
            f"Paper {side} signal: {signal.pair} - "
            f"{amount:.6f} units @ ${current_price:.2f}"
        )

        try:
            result = self.client.place_order(
                side=side,
                pair=signal.pair,
                amount=amount,
                order_type="market"
            )

            # Record trade
            self.trade_history.append({
                "timestamp": datetime.now(),
                "signal": signal.signal_type,
                "side": side,
                "pair": signal.pair,
                "amount": amount,
                "price": current_price,
                "pnl": 0  # Will update on exit
            })

            return result

        except Exception as e:
            log.error(f"Paper trade execution failed: {e}")
            return None

    def get_positions(self) -> list:
        """
        Get current paper trading positions.

        Returns:
            List of open positions
        """
        try:
            return self.client.get_positions()
        except Exception as e:
            log.error(f"Failed to get positions: {e}")
            return []

    def simulate_pnl(self, pair: str, entry_price: float, current_price: float, size: float) -> float:
        """
        Simulate P&L for a position.

        Args:
            pair: Trading pair
            entry_price: Entry price
            current_price: Current price
            size: Position size

        Returns:
            Unrealized P&L in USD
        """
        return (current_price - entry_price) * size

    def check_risk_limits(
        self,
        signal: TradeSignal,
        current_price: float
    ) -> tuple[bool, str]:
        """
        Check if a signal meets risk limits before execution.

        Args:
            signal: Trading signal
            current_price: Current market price

        Returns:
            Tuple of (allowed, reason)
        """
        # Calculate proposed position value
        position_value = self.balance_usd * (signal.suggested_size_pct / 100)

        # Check against limits
        if position_value > 10000:  # Max position limit
            return False, f"Position ${position_value:.2f} exceeds $10,000 limit"

        if signal.suggested_size_pct > 10:
            return False, f"Position size {signal.suggested_size_pct}% exceeds 10% limit"

        return True, "Within risk limits"
