"""Kraken API client for interacting with the Kraken exchange.

This module provides a direct API connection to Kraken, supporting both
paper trading and live trading modes.
"""

import os
import time
from typing import Optional, Dict, Any, List
from datetime import datetime
from pykraken import Kraken
from .logger import log


class KrakenClientError(Exception):
    """Exception raised for Kraken API errors."""
    def __init__(self, message: str, error_code: Optional[str] = None):
        self.message = message
        self.error_code = error_code
        super().__init__(self.message)


class KrakenClient:
    """
    Kraken API client wrapper.

    Supports both:
    - Paper Trading Mode: Simulated trades with no real money
    - Live Trading Mode: Actual trades with real funds

    Credentials are resolved securely from environment variables.
    """

    def __init__(self, paper_mode: bool = True, initial_balance: Optional[float] = None):
        """
        Initialize the Kraken client.

        Args:
            paper_mode: If True, use paper trading. If False, use live trading.
            initial_balance: Starting balance for paper trading (default: $10,000)
        """
        self.paper_mode = paper_mode
        self._api_key = os.getenv("KRAKEN_API_KEY")
        self._api_secret = os.getenv("KRAKEN_API_SECRET")

        # Get initial balance from parameter or environment variable
        if initial_balance is None:
            initial_balance = float(os.getenv("PAPER_INITIAL_BALANCE", 10000.0))

        if not self._api_key or not self._api_secret:
            if not paper_mode:
                raise ValueError("KRAKEN_API_KEY and KRAKEN_API_SECRET required for live trading")
            log.warning("No API credentials found. Running in simulated mode.")

        # Initialize Kraken client
        self._client = Kraken(
            api_key=self._api_key,
            secret_key=self._api_secret,
            testnet=paper_mode  # Kraken uses testnet for paper trading
        )

        # Track simulated portfolio for paper mode
        self._simulated_balance = initial_balance
        self._simulated_positions: Dict[str, Dict[str, Any]] = {}
        log.info(f"Paper trading initialized with balance: ${initial_balance:,.2f}")

    def _ensure_credentials(self) -> None:
        """Ensure credentials are available for the current mode."""
        if not self.paper_mode:
            if not self._api_key or not self._api_secret:
                raise KrakenClientError(
                    "API credentials required for live trading. Set KRAKEN_API_KEY and KRAKEN_API_SECRET.",
                    "missing_credentials"
                )

    def get_ticker(self, pair: str) -> Dict[str, Any]:
        """
        Get ticker data for a trading pair.

        Args:
            pair: Trading pair (e.g., "XXBTZUSD" for BTC/USD)

        Returns:
            Ticker data as dictionary
        """
        try:
            result = self._client.fetch_ticker(pair)
            return result
        except Exception as e:
            log.error(f"Failed to fetch ticker for {pair}: {e}")
            raise KrakenClientError(f"Failed to fetch ticker: {e}")

    def get_ohlc(self, pair: str, interval: int = 1, limit: int = 1000) -> Dict[str, Any]:
        """
        Get OHLC (candlestick) data.

        Args:
            pair: Trading pair
            interval: Candle interval in minutes (1, 5, 15, 30, 60, etc.)
            limit: Number of candles to retrieve

        Returns:
            OHLC data as dictionary
        """
        try:
            result = self._client.fetch_ohlc(pair, interval=interval, count=limit)
            return result
        except Exception as e:
            log.error(f"Failed to fetch OHLC for {pair}: {e}")
            raise KrakenClientError(f"Failed to fetch OHLC: {e}")

    def get_account_balance(self) -> Dict[str, float]:
        """
        Get account balance information.

        Returns:
            Dictionary of currency balances
        """
        try:
            if self.paper_mode:
                return {"USD": self._simulated_balance}

            self._ensure_credentials()
            result = self._client.fetch_balance()
            return result
        except Exception as e:
            log.error(f"Failed to fetch balance: {e}")
            raise KrakenClientError(f"Failed to fetch balance: {e}")

    def get_positions(self) -> List[Dict[str, Any]]:
        """
        Get open positions.

        Returns:
            List of position dictionaries
        """
        try:
            if self.paper_mode:
                return list(self._simulated_positions.values())

            self._ensure_credentials()
            result = self._client.fetch_open_positions()
            return result
        except Exception as e:
            log.error(f"Failed to fetch positions: {e}")
            raise KrakenClientError(f"Failed to fetch positions: {e}")

    def place_order(
        self,
        side: str,
        pair: str,
        amount: float,
        order_type: str = "market",
        price: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        Place an order.

        Args:
            side: "buy" or "sell"
            pair: Trading pair
            amount: Order amount in base currency
            order_type: "market" or "limit"
            price: Limit price (required for limit orders)

        Returns:
            Order confirmation data
        """
        self._ensure_credentials()

        try:
            if self.paper_mode:
                return self._execute_paper_order(side, pair, amount, order_type, price)

            result = self._client.place_order(
                pair=pair,
                side=side,
                order_type=order_type,
                volume=amount,
                price=price
            )
            return result

        except Exception as e:
            log.error(f"Order placement failed: {e}")
            raise KrakenClientError(f"Failed to place order: {e}")

    def _execute_paper_order(
        self,
        side: str,
        pair: str,
        amount: float,
        order_type: str,
        price: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        Execute a simulated paper trade.

        Args:
            side: "buy" or "sell"
            pair: Trading pair
            amount: Order amount
            order_type: "market" or "limit"
            price: Limit price

        Returns:
            Simulated order confirmation
        """
        # Get current price for simulation
        if order_type == "market":
            ticker = self.get_ticker(pair)
            exec_price = ticker.get('c', [0])[0] if isinstance(ticker, dict) else 0
        else:
            exec_price = price or self.get_ticker(pair).get('c', [0])[0]

        exec_price = float(exec_price)
        order_value = exec_price * amount

        if side == "buy":
            # Check if we have enough simulated balance
            if self._simulated_balance < order_value:
                raise KrakenClientError(
                    f"Insufficient simulated balance. Need ${order_value:.2f}, have ${self._simulated_balance:.2f}",
                    "insufficient_funds"
                )

            # Deduct from balance
            self._simulated_balance -= order_value

            # Add to positions
            if pair not in self._simulated_positions:
                self._simulated_positions[pair] = {"size": 0, "entry_price": 0, "side": "long"}

            # Update position (simplified - assumes all long for now)
            current_size = self._simulated_positions[pair]["size"]
            if current_size > 0:
                # Average entry price
                total_value = (current_size * self._simulated_positions[pair]["entry_price"]) + order_value
                self._simulated_positions[pair]["entry_price"] = total_value / (current_size + amount)
            else:
                self._simulated_positions[pair]["entry_price"] = exec_price

            self._simulated_positions[pair]["size"] += amount
            self._simulated_positions[pair]["side"] = "long"

        elif side == "sell":
            # Check if we have the position
            if pair not in self._simulated_positions or self._simulated_positions[pair]["size"] < amount:
                raise KrakenClientError(
                    f"Insufficient position for {pair}",
                    "insufficient_position"
                )

            # Add proceeds to balance
            self._simulated_balance += order_value

            # Update position
            self._simulated_positions[pair]["size"] -= amount
            if self._simulated_positions[pair]["size"] <= 0:
                del self._simulated_positions[pair]

        return {
            "id": f"paper_{int(time.time())}",
            "pair": pair,
            "side": side,
            "type": order_type,
            "price": exec_price,
            "volume": amount,
            "status": "open",
            "timestamp": datetime.now().isoformat(),
            "paper_trade": True
        }

    def cancel_order(self, order_id: str) -> Dict[str, Any]:
        """
        Cancel an order.

        Args:
            order_id: Order ID to cancel

        Returns:
            Cancellation confirmation
        """
        self._ensure_credentials()

        if self.paper_mode:
            return {"id": order_id, "status": "cancelled", "paper_trade": True}

        try:
            result = self._client.cancel_order(order_id)
            return result
        except Exception as e:
            log.error(f"Order cancellation failed: {e}")
            raise KrakenClientError(f"Failed to cancel order: {e}")

    def get_trades(self, pair: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        """
        Get recent trades.

        Args:
            pair: Optional trading pair filter
            limit: Number of trades to retrieve

        Returns:
            List of trade dictionaries
        """
        try:
            result = self._client.fetch_trades(pair or "XXBTZUSD", count=limit)
            return result
        except Exception as e:
            log.error(f"Failed to fetch trades: {e}")
            raise KrakenClientError(f"Failed to fetch trades: {e}")

    def get_market_info(self, pair: str) -> Dict[str, Any]:
        """
        Get market information for a pair.

        Args:
            pair: Trading pair

        Returns:
            Market information
        """
        try:
            result = self._client.fetch_assets()
            return result.get(pair, {})
        except Exception as e:
            log.error(f"Failed to fetch market info: {e}")
            raise KrakenClientError(f"Failed to fetch market info: {e}")

    def get_simulated_balance(self) -> float:
        """Get current simulated balance for paper trading."""
        return self._simulated_balance

    def set_simulated_balance(self, balance: float) -> None:
        """Set simulated balance for paper trading."""
        self._simulated_balance = balance
        log.info(f"Simulated balance set to ${balance:.2f}")

    def get_simulated_pnl(self) -> float:
        """
        Calculate simulated P&L for all positions.

        Returns:
            Total unrealized P&L in USD
        """
        total_pnl = 0.0

        for pair, position in self._simulated_positions.items():
            try:
                ticker = self.get_ticker(pair)
                current_price = float(ticker.get('c', [0])[0])
                unrealized_pnl = (current_price - position["entry_price"]) * position["size"]
                total_pnl += unrealized_pnl
            except Exception as e:
                log.warning(f"Could not calculate P&L for {pair}: {e}")

        return total_pnl
