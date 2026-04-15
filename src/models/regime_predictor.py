"""Regime predictor that uses HMM to generate scenario predictions."""

import numpy as np
import pandas as pd
from typing import List, Dict, Tuple, Optional
from datetime import datetime, timedelta
from src.models.hmm_model import HiddenMarkovModel
from src.models.models import ScenarioPrediction, HMMOutput
from src.utils.logger import log


class RegimePredictor:
    """
    Uses HMM to predict future market scenarios and their probabilities.

    Generates three distinct scenarios with probability scores:
    1. Uptrend Continuation (Bullish)
    2. Reversal (Bearish)
    3. Sideways Consolidation (Neutral)
    """

    def __init__(self, hmm: Optional[HiddenMarkovModel] = None):
        """
        Initialize the regime predictor.

        Args:
            hmm: Pre-trained HMM model. Creates new instance if not provided.
        """
        self.hmm = hmm or HiddenMarkovModel(n_components=3)

        # Scenario definitions
        self.scenarios = {
            "bullish": {
                "name": "Uptrend Continuation",
                "description": "Strong upward momentum with high probability of continued gains",
                "expected_direction": "up",
                "typical_return_range": (0.02, 0.10)
            },
            "bearish": {
                "name": "Reversal / Downtrend",
                "description": "Downward pressure with high probability of continued losses",
                "expected_direction": "down",
                "typical_return_range": (-0.10, -0.02)
            },
            "neutral": {
                "name": "Sideways Consolidation",
                "description": "Range-bound trading with low volatility and unclear direction",
                "expected_direction": "sideways",
                "typical_return_range": (-0.02, 0.02)
            }
        }

    def train(self, df: pd.DataFrame, n_iterations: int = 100) -> None:
        """
        Train the underlying HMM model.

        Args:
            df: DataFrame with OHLCV data
            n_iterations: Maximum training iterations
        """
        self.hmm.train(df, n_iterations=n_iterations)
        log.info("Regime predictor trained successfully")

    def predict(self, df: pd.DataFrame, horizon_days: int = 7) -> HMMOutput:
        """
        Generate regime predictions and scenario probabilities.

        Args:
            df: DataFrame with OHLCV data
            horizon_days: Prediction horizon in days

        Returns:
            HMMOutput with current regime and predicted scenarios
        """
        if not self.hmm.is_trained:
            raise RuntimeError("Model must be trained before prediction")

        # Get current regime
        current_regime, regime_probs = self.hmm.get_current_regime(df)
        log.info(f"Current regime: {current_regime} (probabilities: {regime_probs})")

        # Forecast future regime probabilities
        future_probs = self.hmm.forecast_regime_probabilities(df, horizon=horizon_days)

        # Create scenario predictions
        predicted_scenarios = []
        for regime_name, prob in future_probs.items():
            scenario_info = self.scenarios.get(regime_name, self.scenarios["neutral"])
            predicted_scenarios.append(ScenarioPrediction(
                scenario_name=scenario_info["name"],
                probability=prob,
                description=scenario_info["description"],
                expected_direction=scenario_info["expected_direction"]
            ))

        # Sort by probability descending
        predicted_scenarios.sort(key=lambda x: x.probability, reverse=True)

        return HMMOutput(
            current_regime=current_regime,
            current_regime_probabilities=regime_probs,
            predicted_scenarios=predicted_scenarios,
            timestamp=datetime.now()
        )

    def get_scenario_probabilities(self, df: pd.DataFrame) -> Dict[str, float]:
        """
        Get probability scores for each scenario.

        Args:
            df: DataFrame with OHLCV data

        Returns:
            Dictionary mapping scenario names to probabilities
        """
        prediction = self.predict(df)

        return {
            scenario.scenario_name: scenario.probability
            for scenario in prediction.predicted_scenarios
        }

    def get_confidence(self, df: pd.DataFrame) -> float:
        """
        Get the confidence level of the current prediction.

        Confidence is based on how concentrated the probability distribution is.
        Higher confidence = one scenario has significantly higher probability.

        Args:
            df: DataFrame with OHLCV data

        Returns:
            Confidence score between 0 and 1
        """
        prediction = self.predict(df)

        # Calculate confidence as the difference between top two probabilities
        probs = [s.probability for s in prediction.predicted_scenarios]
        probs_sorted = sorted(probs, reverse=True)

        if len(probs_sorted) >= 2:
            confidence = probs_sorted[0] - probs_sorted[1]
        else:
            confidence = probs_sorted[0]

        return min(confidence, 1.0)

    def should_trade(self, df: pd.DataFrame, min_confidence: float = 0.6) -> Tuple[bool, str]:
        """
        Determine if conditions are favorable for trading.

        Args:
            df: DataFrame with OHLCV data
            min_confidence: Minimum confidence threshold for trading

        Returns:
            Tuple of (should_trade, reason)
        """
        prediction = self.predict(df)
        confidence = self.get_confidence(df)

        # Check if top scenario has high enough probability
        top_scenario = prediction.predicted_scenarios[0]

        if confidence < min_confidence:
            return False, f"Low confidence ({confidence:.2f}) - market is uncertain"

        if top_scenario.expected_direction == "sideways":
            return False, "Neutral regime detected - no clear directional opportunity"

        return True, f"High confidence ({confidence:.2f}) in {top_scenario.scenario_name}"
