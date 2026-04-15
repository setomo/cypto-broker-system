"""Kraken API client for interacting with the Kraken exchange.

This module provides a direct API connection to Kraken, supporting both
paper trading and live trading modes.
"""

import os
import time
import hashlib
import hmac
import base64
import urllib.parse
from typing import Optional, Dict, Any, List
from datetime import datetime
import requests
from .logger import log


class KrakenClientError(Exception):
    """Exception raised for Kraken API errors."""
    def __init__(self, message: str, error_code: Optional[str] = None):
        self.message = message
        self.error_code = error_code
        super().__init__(self.message)


class KrakenClient:
    """
    Kraken API client wrapper using direct HTTP requests.

    Supports both:
    - Paper Trading Mode: Simulated trades with no real money
    - Live Trading Mode: Actual trades with real funds
    """

    # Kraken API base URL
    # Public endpoints: https://api.kraken.com/0/public/{endpoint}
    # Private endpoints: https://api.kraken.com/0/private/{endpoint}
    BASE_URL = "https://api.kraken.com"

    # Kraken no longer maintains a public testnet for Spot trading.
    # Paper trading is simulated internally using the same API with validation mode.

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

        # Kraken doesn't have a public testnet - always use the same base URL
        # Paper mode is handled by simulating trades internally
        self._base_url = self.BASE_URL

        # Track simulated portfolio for paper mode
        self._simulated_balance = initial_balance
        self._simulated_positions: Dict[str, Dict[str, Any]] = {}
        log.info(f"Paper trading initialized with balance: ${initial_balance:,.2f}")

    def _generate_signature(self, nonce: str, path: str, data: str) -> str:
        """
        Generate Kraken API signature.

        Args:
            nonce: Unique nonce
            path: API path
            data: POST data

        Returns:
            Base64-encoded HMAC-SHA512 signature
        """
        message = (nonce + path + data).encode('utf-8')
        secret = base64.b64decode(self._api_secret)
        signature = hmac.new(secret, message, hashlib.sha512).digest()
        return base64.b64encode(signature).decode('utf-8')

    def _request(
        self,
        endpoint: str,
        data: Optional[Dict[str, Any]] = None,
        auth: bool = False
    ) -> Any:
        """
        Make a request to the Kraken API.

        Args:
            endpoint: API endpoint
            data: POST data
            auth: Whether to include authentication

        Returns:
            API response
        """
        # Kraken uses /0/public/ for public endpoints and /0/private/ for authenticated
        # Strip leading slash from endpoint to avoid double slashes
        endpoint_clean = endpoint.lstrip('/')

        if auth:
            url = f"{self._base_url}/0/private/{endpoint_clean}"
        else:
            url = f"{self._base_url}/0/public/{endpoint_clean}"

        log.debug(f"KrakenClient request URL: {url}")

        if data is None:
            data = {}

        headers = {}

        if auth and self._api_key and self._api_secret:
            nonce = str(int(time.time() * 1000000))
            data['nonce'] = nonce

            # For POST requests, encode data
            post_data = urllib.parse.urlencode(data)
            signature = self._generate_signature(nonce, endpoint_clean, post_data)

            headers = {
                'API-Key': self._api_key,
                'API-Sign': signature,
                'Content-Type': 'application/x-www-form-urlencoded'
            }

            response = requests.post(url, data=post_data, headers=headers, timeout=30)
        else:
            # Public API uses GET requests with query parameters
            response = requests.get(url, params=data, timeout=30)

        if response.status_code != 200:
            log.error(f"Kraken API HTTP error: {response.status_code} - {response.text}")
            raise KrakenClientError(f"HTTP {response.status_code}: {response.text}")

        result = response.json()
        log.debug(f"Kraken API response: {result}")

        if 'error' in result and result['error']:
            raise KrakenClientError(f"Kraken API error: {result['error']}")

        # Kraken API wraps data in 'result'
        return result.get('result', {})

    def get_ticker(self, pair: str) -> Dict[str, Any]:
        """
        Get ticker data for a trading pair.

        Kraken API endpoint: GET /0/public/Ticker

        Args:
            pair: Trading pair (e.g., "XBTUSD")

        Returns:
            Ticker data as dictionary
        """
        try:
            result = self._request("/Ticker", data={"pair": pair})
            return result.get(pair, {})
        except Exception as e:
            log.error(f"Failed to fetch ticker for {pair}: {e}")
            raise KrakenClientError(f"Failed to fetch ticker: {e}")

    def get_ohlc(self, pair: str, interval: int = 1, limit: int = 720) -> List[List]:
        """
        Get OHLC (candlestick) data.

        Kraken API endpoint: GET /0/public/OHLC

        Args:
            pair: Trading pair
            interval: Candle interval in minutes
            limit: Number of candles to retrieve (max 720)

        Returns:
            List of OHLC arrays
        """
        try:
            result = self._request("/OHLC", data={"pair": pair, "interval": interval, "limit": min(limit, 720)})
            return result.get(pair, [])
        except Exception as e:
            log.error(f"Failed to fetch OHLC for {pair}: {e}")
            raise KrakenClientError(f"Failed to fetch OHLC: {e}")

    def get_account_balance(self) -> Dict[str, float]:
        """
        Get account balance information.

        Kraken API endpoint: POST /0/private/Balance

        Returns:
            Dictionary of currency balances
        """
        try:
            if self.paper_mode:
                return {"USD": self._simulated_balance}

            result = self._request("/Balance", auth=True)
            return result
        except Exception as e:
            log.error(f"Failed to fetch balance: {e}")
            raise KrakenClientError(f"Failed to fetch balance: {e}")

    def get_positions(self) -> List[Dict[str, Any]]:
        """
        Get open positions.

        Kraken API endpoint: POST /0/private/OpenPositions

        Returns:
            List of position dictionaries
        """
        try:
            if self.paper_mode:
                return list(self._simulated_positions.values())

            result = self._request("/OpenPositions", auth=True)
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
        price: Optional[float] = None,
        validate: bool = False
    ) -> Dict[str, Any]:
        """
        Place an order.

        Kraken API endpoint: POST /0/private/AddOrder

        Args:
            side: "buy" or "sell"
            pair: Trading pair
            amount: Order amount in base currency
            order_type: "market" or "limit"
            price: Limit price (required for limit orders)
            validate: If True, validate the order without executing (useful for testing)

        Returns:
            Order confirmation data
        """
        if not self.paper_mode:
            self._ensure_credentials()

        try:
            if self.paper_mode:
                return self._execute_paper_order(side, pair, amount, order_type, price)

            # Build order data for Kraken v0 API
            order_data = {
                "pair": pair,
                "side": side,
                "type": order_type,  # v0 uses "type" not "ordertype"
                "volume": str(amount)
            }

            if order_type == "limit" and price:
                order_data["price"] = str(price)

            # Add validate parameter for testing without executing real orders
            if validate:
                order_data["validate"] = "true"
                log.info("Order validation mode enabled - no real order will be placed")

            result = self._request("/AddOrder", data=order_data, auth=True)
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
            exec_price = float(ticker.get('c', [0])[0]) if isinstance(ticker, dict) and ticker.get('c') else 42000.0
        else:
            exec_price = price or 42000.0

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
        if self.paper_mode:
            return {"id": order_id, "status": "cancelled", "paper_trade": True}

        self._ensure_credentials()

        try:
            result = self._request("/CancelOrder", data={"txid": order_id}, auth=True)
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
            pair = pair or "XBTUSD"
            result = self._request("/Trades", data={"pair": pair, "count": limit})
            return result.get(pair, [])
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
            result = self._request("/Assets", data={"pair": pair})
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
                current_price = float(ticker.get('c', [0])[0]) if isinstance(ticker, dict) and ticker.get('c') else position["entry_price"]
                unrealized_pnl = (current_price - position["entry_price"]) * position["size"]
                total_pnl += unrealized_pnl
            except Exception as e:
                log.warning(f"Could not calculate P&L for {pair}: {e}")

        return total_pnl

    def init_paper_account(self, initial_balance: float) -> Dict[str, Any]:
        """
        Initialize or reset the paper trading account.

        Args:
            initial_balance: Starting balance for the paper account

        Returns:
            Account initialization confirmation
        """
        if not self.paper_mode:
            raise KrakenClientError(
                "Cannot initialize paper account in live trading mode",
                "invalid_mode"
            )

        self._simulated_balance = initial_balance
        self._simulated_positions = {}
        log.info(f"Paper account initialized with balance: ${initial_balance:,.2f}")

        return {
            "status": "initialized",
            "balance": initial_balance,
            "positions": [],
            "timestamp": datetime.now().isoformat()
        }

    def _ensure_credentials(self) -> None:
        """Ensure credentials are available for the current mode."""
        if not self.paper_mode:
            if not self._api_key or not self._api_secret:
                raise KrakenClientError(
                    "API credentials required for live trading. Set KRAKEN_API_KEY and KRAKEN_API_SECRET.",
                    "missing_credentials"
                )
