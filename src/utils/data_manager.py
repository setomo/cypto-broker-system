"""Data management utilities for fetching and processing market data."""

import pandas as pd
import numpy as np
from typing import Optional, List, Tuple
from datetime import datetime, timedelta
from .kraken_client import KrakenClient
from .logger import log


class DataManager:
    """
    Manages market data fetching and preprocessing for the trading bot.
    """

    def __init__(self, client: Optional[KrakenClient] = None):
        """
        Initialize the data manager.

        Args:
            client: KrakenClient instance. Creates new instance if not provided.
        """
        self.client = client or KrakenClient()

    def fetch_ohlc_data(
        self,
        pair: str,
        interval: int = 60,
        days: int = 30
    ) -> pd.DataFrame:
        """
        Fetch OHLC data from Kraken.

        Args:
            pair: Trading pair (e.g., "BTCUSD")
            interval: Candle interval in minutes
            days: Number of days of data to fetch

        Returns:
            DataFrame with OHLCV data
        """
        log.info(f"Fetching OHLC data for {pair}, interval={interval}m, days={days}")

        # Calculate limit based on interval and days
        minutes_per_day = 24 * 60
        limit = int((minutes_per_day * days) / interval)

        try:
            result = self.client.get_ohlc(pair, interval=interval, limit=limit)

            # Parse the response - Kraken returns OHLC data
            if isinstance(result, dict) and 'result' in result:
                ohlc_data = result['result'].get(pair, [])
            elif isinstance(result, list):
                ohlc_data = result
            else:
                raise ValueError("Unexpected response format from Kraken CLI")

            # Convert to DataFrame
            df = pd.DataFrame(ohlc_data, columns=[
                'time', 'open', 'high', 'low', 'close', 'vwap', 'volume', 'count'
            ])

            # Convert types
            df['time'] = pd.to_datetime(df['time'], unit='s')
            for col in ['open', 'high', 'low', 'close', 'vwap', 'volume']:
                df[col] = df[col].astype(float)

            df.set_index('time', inplace=True)

            log.info(f"Fetched {len(df)} candles for {pair}")
            return df

        except Exception as e:
            log.error(f"Failed to fetch OHLC data: {e}")
            raise

    def fetch_historical_data(
        self,
        pair: str,
        start_date: datetime,
        end_date: datetime,
        interval: int = 60
    ) -> pd.DataFrame:
        """
        Fetch historical OHLC data for a specific date range.

        Args:
            pair: Trading pair
            start_date: Start datetime
            end_date: End datetime
            interval: Candle interval in minutes

        Returns:
            DataFrame with OHLCV data
        """
        log.info(f"Fetching historical data for {pair} from {start_date} to {end_date}")

        # Calculate number of days and candles needed
        days = (end_date - start_date).days
        minutes_per_day = 24 * 60
        limit = int((minutes_per_day * days) / interval) + 100  # Add buffer

        try:
            result = self.client.get_ohlc(pair, interval=interval, limit=limit)

            if isinstance(result, dict) and 'result' in result:
                ohlc_data = result['result'].get(pair, [])
            elif isinstance(result, list):
                ohlc_data = result
            else:
                raise ValueError("Unexpected response format")

            df = pd.DataFrame(ohlc_data, columns=[
                'time', 'open', 'high', 'low', 'close', 'vwap', 'volume', 'count'
            ])

            df['time'] = pd.to_datetime(df['time'], unit='s')
            for col in ['open', 'high', 'low', 'close', 'vwap', 'volume']:
                df[col] = df[col].astype(float)

            df.set_index('time', inplace=True)

            # Filter by date range
            mask = (df.index >= start_date) & (df.index <= end_date)
            df = df[mask]

            log.info(f"Fetched {len(df)} historical candles for {pair}")
            return df

        except Exception as e:
            log.error(f"Failed to fetch historical data: {e}")
            raise

    def calculate_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate features for HMM model training.

        Args:
            df: DataFrame with OHLCV data

        Returns:
            DataFrame with calculated features
        """
        log.debug("Calculating features for HMM model")

        features = pd.DataFrame(index=df.index)

        # Returns
        features['returns'] = df['close'].pct_change()

        # Range (high - low) as percentage of close
        features['range_pct'] = ((df['high'] - df['low']) / df['close']) * 100

        # Volume volatility (rolling std of volume)
        features['volume_volatility'] = df['volume'].rolling(window=20).std() / df['volume'].rolling(window=20).mean()

        # Price volatility (rolling std of returns)
        features['volatility'] = features['returns'].rolling(window=20).std()

        # Moving averages
        features['ma_short'] = df['close'].rolling(window=10).mean()
        features['ma_long'] = df['close'].rolling(window=50).mean()
        features['ma_ratio'] = features['ma_short'] / features['ma_long']

        # RSI
        delta = df['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        features['rsi'] = 100 - (100 / (1 + rs))

        # Momentum
        features['momentum'] = df['close'] / df['close'].shift(10) - 1

        # Drop rows with NaN values
        features = features.dropna()

        log.debug(f"Calculated {len(features.columns)} features, {len(features)} samples")
        return features

    def get_current_price(self, pair: str) -> float:
        """
        Get the current price for a trading pair.

        Args:
            pair: Trading pair

        Returns:
            Current price
        """
        ticker = self.client.get_ticker(pair)

        if isinstance(ticker, dict):
            # Parse ticker response
            if 'result' in ticker:
                pair_data = ticker['result'].get(pair, ticker['result'])
                return float(pair_data.get('c', [0])[0])
            elif 'c' in ticker:
                return float(ticker['c'][0])
            elif 'close' in ticker:
                return float(ticker['close'])

        raise ValueError("Could not parse ticker response")
