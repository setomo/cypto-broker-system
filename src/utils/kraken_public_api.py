"""Kraken Public API client for fetching live market data without authentication.

This module provides access to public Kraken endpoints for:
- Ticker prices
- OHLC/candlestick data
- Recent trades
- Order book
- Asset pairs

Kraken REST API v0: https://docs.kraken.com/rest/
Base URL: https://api.kraken.com/0/public/
"""

import urllib.parse
from typing import Optional, Dict, Any, List
import requests
from .logger import log


class KrakenPublicAPIError(Exception):
    """Exception raised for Kraken Public API errors."""
    def __init__(self, message: str, error_code: Optional[str] = None):
        self.message = message
        self.error_code = error_code
        super().__init__(self.message)


class KrakenPublicAPI:
    """
    Kraken Public API client.

    No authentication required - uses public endpoints only.
    Base URL: https://api.kraken.com/0/public/
    """

    BASE_URL = "https://api.kraken.com"

    # Kraken pair mapping (internal name -> Kraken API name)
    PAIR_MAPPING = {
        "BTCUSD": "XBTUSD",
        "ETHUSD": "XETHZUSD",
        "BTCEUR": "XXBTZEUR",
        "ETHEUR": "XETHZEUR",
        "SOLUSD": "SOLUSD",
        "ADAUSD": "ADAUSD",
        "DOTUSD": "DOTUSD",
        "MATICUSD": "MATICUSD",
        "LINKUSD": "LINKUSD",
        "AVAXUSD": "AVAXUSD",
    }

    def __init__(self):
        """Initialize the Kraken Public API client."""
        self._session = requests.Session()
        self._session.headers.update({
            "User-Agent": "CryptoBrokerBot/1.0"
        })

    def _request(self, endpoint: str, params: Optional[Dict[str, Any]] = None) -> Any:
        """
        Make a request to the Kraken Public API.

        Args:
            endpoint: API endpoint (e.g., "/Ticker")
            params: Query parameters

        Returns:
            API response
        """
        # Kraken uses /0/public/ for public endpoints
        url = f"{self.BASE_URL}/0/public{endpoint}"

        try:
            response = self._session.get(url, params=params, timeout=30)
            response.raise_for_status()

            result = response.json()

            if "error" in result and result["error"]:
                raise KrakenPublicAPIError(f"Kraken API error: {result['error']}")

            return result.get("result", {})

        except requests.RequestException as e:
            raise KrakenPublicAPIError(f"Request failed: {e}")
        except ValueError as e:
            raise KrakenPublicAPIError(f"JSON decode error: {e}")

    def _normalize_pair(self, pair: str) -> str:
        """
        Normalize trading pair to Kraken API format.

        Args:
            pair: Trading pair (e.g., "BTCUSD")

        Returns:
            Kraken API pair format
        """
        pair = pair.upper()
        return self.PAIR_MAPPING.get(pair, pair)

    def get_ticker(self, pair: str) -> Dict[str, Any]:
        """
        Get ticker data for a trading pair.

        Kraken API endpoint: GET /0/public/Ticker

        Args:
            pair: Trading pair (e.g., "BTCUSD")

        Returns:
            Ticker data with price, volume, etc.
        """
        api_pair = self._normalize_pair(pair)
        try:
            result = self._request("/Ticker", params={"pair": api_pair})
            return result.get(api_pair, result)
        except Exception as e:
            log.error(f"Failed to fetch ticker for {pair}: {e}")
            raise

    def get_price(self, pair: str) -> float:
        """
        Get current price for a trading pair.

        Args:
            pair: Trading pair

        Returns:
            Current price as float
        """
        ticker = self.get_ticker(pair)
        if isinstance(ticker, dict) and "c" in ticker:
            return float(ticker["c"][0])
        raise KrakenPublicAPIError(f"Could not parse price for {pair}")

    def get_ohlc(self, pair: str, interval: int = 60, limit: int = 720) -> List[List]:
        """
        Get OHLC (candlestick) data.

        Kraken API endpoint: GET /0/public/OHLC
        Interval options: 1, 5, 15, 30, 60, 240, 720, 1440 (minutes)

        Args:
            pair: Trading pair
            interval: Candle interval in minutes
            limit: Number of candles to retrieve (max 720)

        Returns:
            List of OHLC arrays
        """
        api_pair = self._normalize_pair(pair)
        try:
            result = self._request("/OHLC", params={
                "pair": api_pair,
                "interval": interval,
                "limit": min(limit, 720)
            })
            # OHLC returns a dict with pair name as key containing list of OHLC arrays
            return result.get(api_pair, [])
        except Exception as e:
            log.error(f"Failed to fetch OHLC for {pair}: {e}")
            raise

    def get_recent_trades(self, pair: str, limit: int = 100) -> List[Dict[str, Any]]:
        """
        Get recent trades for a pair.

        Kraken API endpoint: GET /0/public/Trades

        Args:
            pair: Trading pair
            limit: Number of trades to retrieve

        Returns:
            List of trade dictionaries
        """
        api_pair = self._normalize_pair(pair)
        try:
            result = self._request("/Trades", params={
                "pair": api_pair,
                "count": min(limit, 1000)
            })
            trades = result.get(api_pair, [])
            return [
                {
                    "price": float(t[0]),
                    "volume": float(t[1]),
                    "direction": t[2],
                    "timestamp": int(float(t[3])),
                }
                for t in trades
            ]
        except Exception as e:
            log.error(f"Failed to fetch trades for {pair}: {e}")
            raise

    def get_orderbook(self, pair: str, count: int = 25) -> Dict[str, List[Dict]]:
        """
        Get order book for a pair.

        Kraken API endpoint: GET /0/public/Depth

        Args:
            pair: Trading pair
            count: Number of levels to retrieve

        Returns:
            Dictionary with 'bids' and 'asks' lists
        """
        api_pair = self._normalize_pair(pair)
        try:
            result = self._request("/Depth", params={
                "pair": api_pair,
                "count": min(count, 100)
            })
            data = result.get(api_pair, {})
            return {
                "bids": [
                    {"price": float(b[0]), "volume": float(b[1]), "timestamp": int(b[2])}
                    for b in data.get("bids", [])
                ],
                "asks": [
                    {"price": float(a[0]), "volume": float(a[1]), "timestamp": int(a[2])}
                    for a in data.get("asks", [])
                ]
            }
        except Exception as e:
            log.error(f"Failed to fetch orderbook for {pair}: {e}")
            raise

    def get_24h_stats(self, pair: str) -> Dict[str, Any]:
        """
        Get 24-hour statistics for a pair.

        Kraken API endpoint: GET /0/public/Ticker

        Args:
            pair: Trading pair

        Returns:
            Dictionary with 24h stats
        """
        api_pair = self._normalize_pair(pair)
        try:
            result = self._request("/Ticker", params={"pair": api_pair})
            ticker = result.get(api_pair, {})

            close_price = float(ticker.get("c", [0])[0]) if ticker.get("c") else 0
            open_price = float(ticker.get("o")) if ticker.get("o") else close_price

            return {
                "price": close_price,
                "price_change_24h": close_price - open_price,
                "high_24h": float(ticker.get("h", [0])[0]) if ticker.get("h") else 0,
                "low_24h": float(ticker.get("l", [0])[0]) if ticker.get("l") else 0,
                "volume_24h": float(ticker.get("v", [0])[0]) if ticker.get("v") else 0,
                "opening_price": open_price,
                "closing_price": close_price,
            }
        except Exception as e:
            log.error(f"Failed to fetch 24h stats for {pair}: {e}")
            raise

    def get_asset_pairs(self) -> Dict[str, Any]:
        """
        Get all available trading pairs.

        Kraken API endpoint: GET /0/public/AssetPairs

        Returns:
            Dictionary of asset pair information
        """
        try:
            return self._request("/AssetPairs")
        except Exception as e:
            log.error(f"Failed to fetch asset pairs: {e}")
            raise

    def get_assets(self) -> Dict[str, Any]:
        """
        Get information on assets.

        Kraken API endpoint: GET /0/public/Assets

        Returns:
            Dictionary of asset information
        """
        try:
            return self._request("/Assets")
        except Exception as e:
            log.error(f"Failed to fetch assets: {e}")
            raise

    def get_server_time(self) -> Dict[str, Any]:
        """
        Get Kraken server time.

        Kraken API endpoint: GET /0/public/Time

        Returns:
            Server time information
        """
        try:
            return self._request("/Time")
        except Exception as e:
            log.error(f"Failed to fetch server time: {e}")
            raise
