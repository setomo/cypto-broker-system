"""Hidden Markov Model implementation for market regime detection."""

import numpy as np
import pandas as pd
from typing import List, Dict, Tuple, Optional
from sklearn.preprocessing import StandardScaler
from hmmlearn import hmm
from .logger import log


class HiddenMarkovModel:
    """
    Hidden Markov Model for detecting market regimes.

    Uses Gaussian HMM to identify latent market states (bull, bear, neutral)
    based on price features like returns, volatility, and volume.
    """

    def __init__(self, n_components: int = 3, random_state: int = 42):
        """
        Initialize the HMM model.

        Args:
            n_components: Number of hidden states (regimes)
            random_state: Random seed for reproducibility
        """
        self.n_components = n_components
        self.random_state = random_state
        self.model = None
        self.scaler = StandardScaler()
        self.is_trained = False

        # Regime definitions
        self.regime_names = {
            0: "bearish",
            1: "neutral",
            2: "bullish"
        }

    def prepare_features(self, df: pd.DataFrame) -> np.ndarray:
        """
        Prepare feature matrix from OHLCV data.

        Args:
            df: DataFrame with OHLCV data

        Returns:
            Normalized feature matrix
        """
        # Calculate features
        returns = df['close'].pct_change().dropna()
        range_pct = ((df['high'] - df['low']) / df['close']).dropna()
        volume_change = df['volume'].pct_change().dropna()

        # Calculate rolling volatility
        volatility = returns.rolling(window=20).std().dropna()

        # Align all series
        min_len = min(len(returns), len(range_pct), len(volume_change), len(volatility))
        features = np.column_stack([
            returns.iloc[-min_len:].values,
            range_pct.iloc[-min_len:].values,
            volume_change.iloc[-min_len:].values,
            volatility.iloc[-min_len:].values
        ])

        return features

    def train(self, df: pd.DataFrame, n_iterations: int = 100) -> None:
        """
        Train the HMM model on historical data.

        Args:
            df: DataFrame with OHLCV data
            n_iterations: Maximum iterations for training
        """
        log.info("Training HMM model...")

        # Prepare features
        X = self.prepare_features(df)

        if len(X) < 50:
            raise ValueError("Insufficient data for training. Need at least 50 samples.")

        # Scale features
        X_scaled = self.scaler.fit_transform(X)

        # Initialize and train the model
        self.model = hmm.GaussianHMM(
            n_components=self.n_components,
            covariance_type="full",
            n_iter=n_iterations,
            random_state=self.random_state,
            verbose=False
        )

        self.model.fit(X_scaled)
        self.is_trained = True

        log.info(f"HMM model trained with {self.n_components} regimes")

    def predict_regimes(self, df: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
        """
        Predict regimes for a dataset.

        Args:
            df: DataFrame with OHLCV data

        Returns:
            Tuple of (predicted regimes, probabilities)
        """
        if not self.is_trained:
            raise RuntimeError("Model must be trained before prediction")

        X = self.prepare_features(df)
        X_scaled = self.scaler.transform(X)

        # Predict hidden states
        regimes = self.model.predict(X_scaled)

        # Get posterior probabilities
        log_probs = self.model.predict_log_proba(X_scaled)
        probs = np.exp(log_probs)

        return regimes, probs

    def get_current_regime(self, df: pd.DataFrame) -> Tuple[str, Dict[str, float]]:
        """
        Get the current market regime and probabilities.

        Args:
            df: DataFrame with OHLCV data

        Returns:
            Tuple of (current regime name, regime probabilities)
        """
        if not self.is_trained:
            raise RuntimeError("Model must be trained before prediction")

        # Get the last sample
        X = self.prepare_features(df)
        X_scaled = self.scaler.transform(X)

        # Predict regime
        regime = self.model.predict(X_scaled)[0]
        regime_name = self.regime_names.get(regime, f"unknown_{regime}")

        # Get probabilities for all regimes
        log_probs = self.model.predict_log_proba(X_scaled)
        probs = np.exp(log_probs)[0]

        regime_probabilities = {
            self.regime_names.get(i, f"unknown_{i}"): float(p)
            for i, p in enumerate(probs)
        }

        return regime_name, regime_probabilities

    def forecast_regime_probabilities(self, df: pd.DataFrame, horizon: int = 5) -> Dict[str, float]:
        """
        Forecast regime probabilities for future periods.

        This uses the transition matrix to predict likely future regimes.

        Args:
            df: DataFrame with OHLCV data
            horizon: Number of steps ahead to forecast

        Returns:
            Dictionary mapping regime names to forecast probabilities
        """
        if not self.is_trained:
            raise RuntimeError("Model must be trained before prediction")

        # Get transition matrix
        transition_matrix = self.model.transmat_

        # Get current regime distribution
        X = self.prepare_features(df)
        X_scaled = self.scaler.transform(X)
        log_probs = self.model.predict_log_proba(X_scaled)
        current_probs = np.exp(log_probs)[0]

        # Project forward using transition matrix
        future_probs = current_probs.copy()
        for _ in range(horizon):
            future_probs = future_probs @ transition_matrix

        # Normalize
        future_probs = future_probs / future_probs.sum()

        # Return as dictionary
        return {
            self.regime_names.get(i, f"unknown_{i}"): float(p)
            for i, p in enumerate(future_probs)
        }

    def save(self, filepath: str) -> None:
        """
        Save the trained model to disk.

        Args:
            filepath: Path to save the model
        """
        import pickle

        if not self.is_trained:
            raise RuntimeError("Cannot save untrained model")

        model_data = {
            'model': self.model,
            'scaler': self.scaler,
            'n_components': self.n_components,
            'regime_names': self.regime_names
        }

        with open(filepath, 'wb') as f:
            pickle.dump(model_data, f)

        log.info(f"Model saved to {filepath}")

    def load(self, filepath: str) -> None:
        """
        Load a trained model from disk.

        Args:
            filepath: Path to the saved model
        """
        import pickle

        with open(filepath, 'rb') as f:
            model_data = pickle.load(f)

        self.model = model_data['model']
        self.scaler = model_data['scaler']
        self.n_components = model_data['n_components']
        self.regime_names = model_data['regime_names']
        self.is_trained = True

        log.info(f"Model loaded from {filepath}")
