"""
HFT Processor using XGBoost for real-time inference.

This module provides the gradient boosting classifier that generates
trading signals based on features from the FeatureEngine.
"""

import numpy as np
import xgboost as xgb
from datetime import datetime
from typing import Optional, Dict, Any, List, Tuple
from pathlib import Path
from enum import Enum

from .hft_models import FeatureVector, HFTSignal, SignalType, HMMState
from ..utils.logger import log


class AggressivenessLevel(Enum):
    """HFT trading aggressiveness levels."""
    AGGRESSIVE = ("aggressive", {
        "probability_threshold": 0.55,
        "base_order_size_pct": 3.0,
        "confidence_multiplier": 2.0,
        "expected_gain_threshold_pct": 0.05
    })
    MODERATE = ("moderate", {
        "probability_threshold": 0.65,
        "base_order_size_pct": 2.0,
        "confidence_multiplier": 1.5,
        "expected_gain_threshold_pct": 0.1
    })
    CONSERVATIVE = ("conservative", {
        "probability_threshold": 0.75,
        "base_order_size_pct": 1.0,
        "confidence_multiplier": 1.0,
        "expected_gain_threshold_pct": 0.15
    })

    def __init__(self, display_name: str, settings: dict):
        self._display_name = display_name
        self._settings = settings

    @property
    def display_name(self) -> str:
        """Get the display name."""
        return self._display_name

    @property
    def settings(self) -> dict:
        """Get the settings for this level."""
        return self._settings

    @classmethod
    def get_settings(cls, level: 'AggressivenessLevel') -> dict:
        """Get settings for a given aggressiveness level."""
        return level.settings

    @classmethod
    def from_string(cls, name: str) -> 'AggressivenessLevel':
        """Get AggressivenessLevel from string name."""
        name_lower = name.lower()
        for level in cls:
            if level.display_name == name_lower:
                return level
        return cls.MODERATE  # Default


class HFTProcessor:
    """
    XGBoost-based HFT inference processor.

    Features:
    - Real-time signal generation from feature vectors
    - Cost-aware filtering (fee + slippage threshold)
    - Probability threshold for signal confidence
    - Model persistence for saving/loading trained models

    Attributes:
        model: XGBoost classifier instance
        probability_threshold: Minimum probability for actionable signals
        exchange_fee_pct: Exchange fee percentage
        expected_gain_threshold_pct: Minimum expected gain percentage
    """

    # Feature order must match FeatureVector.to_numpy()
    FEATURE_NAMES = [
        'log_returns',
        'order_book_imbalance',
        'volatility',
        'hmm_state',  # 0=bullish, 1=neutral, 2=bearish
        'price_pressure',
        'spread_pct',
        'volume_imbalance'
    ]

    # Signal mapping
    SIGNAL_MAP = {
        0: SignalType.BUY,
        1: SignalType.HOLD,
        2: SignalType.SELL
    }

    def __init__(
        self,
        probability_threshold: float = 0.65,
        exchange_fee_pct: float = 0.1,
        expected_gain_threshold_pct: float = 0.1,
        n_estimators: int = 100,
        max_depth: int = 4,
        learning_rate: float = 0.1,
        aggressiveness: AggressivenessLevel = AggressivenessLevel.MODERATE
    ):
        """
        Initialize the HFT processor.

        Args:
            probability_threshold: Minimum probability for actionable signals
            exchange_fee_pct: Exchange fee percentage (e.g., 0.1 for 0.1%)
            expected_gain_threshold_pct: Minimum expected gain to trade
            n_estimators: Number of trees in XGBoost
            max_depth: Maximum tree depth
            learning_rate: Learning rate for gradient boosting
            aggressiveness: Trading aggressiveness level (aggressive/moderate/conservative)
        """
        self.probability_threshold = probability_threshold
        self.exchange_fee_pct = exchange_fee_pct
        self.expected_gain_threshold_pct = expected_gain_threshold_pct
        self.aggressiveness = aggressiveness

        # Initialize XGBoost classifier
        self.model = xgb.XGBClassifier(
            n_estimators=n_estimators,
            max_depth=max_depth,
            learning_rate=learning_rate,
            objective='multi:softprob',
            num_class=3,  # BUY, HOLD, SELL
            random_state=42
        )

        # Training data buffer
        self._training_features: List[np.ndarray] = []
        self._training_labels: List[int] = []

        # Statistics
        self._total_inferences = 0
        self._total_signals = 0
        self._signal_counts = {
            SignalType.BUY: 0,
            SignalType.HOLD: 0,
            SignalType.SELL: 0
        }

        # Is model trained
        self._is_trained = False

    def set_aggressiveness(self, level: AggressivenessLevel) -> None:
        """
        Set the aggressiveness level for trading.

        This adjusts the probability threshold, order size, and confidence
        multiplier to match the selected aggressiveness level.

        Args:
            level: Aggressiveness level (aggressive/moderate/conservative)
        """
        self.aggressiveness = level
        settings = level.settings

        self.probability_threshold = settings["probability_threshold"]
        self.exchange_fee_pct = settings.get("exchange_fee_pct", self.exchange_fee_pct)
        self.expected_gain_threshold_pct = settings["expected_gain_threshold_pct"]

        log.info(f"HFT aggressiveness set to {level.display_name}")

    def get_aggressiveness_settings(self) -> Dict[str, Any]:
        """
        Get current aggressiveness settings.

        Returns:
            Dictionary with current aggressiveness settings
        """
        return {
            "level": self.aggressiveness.value,
            "probability_threshold": self.probability_threshold,
            "expected_gain_threshold_pct": self.expected_gain_threshold_pct
        }

    def train(
        self,
        X: np.ndarray,
        y: np.ndarray,
        eval_set: Optional[Tuple[np.ndarray, np.ndarray]] = None
    ) -> None:
        """
        Train the XGBoost model.

        Args:
            X: Feature matrix
            y: Label array (0=BUY, 1=HOLD, 2=SELL)
            eval_set: Optional validation set for early stopping as tuple (X_test, y_test)
        """
        log.info(f"Training HFT processor with {len(X)} samples")

        # Handle case where X might be a list of arrays
        if isinstance(X, list):
            X = np.vstack(X)

        # Format eval_set correctly for newer XGBoost
        if eval_set is not None:
            X_test, y_test = eval_set
            eval_list = [(X_test, y_test)]
            self.model.fit(X, y, eval_set=eval_list, verbose=False)
        else:
            self.model.fit(X, y, verbose=False)

        self._is_trained = True

        log.info("HFT processor training complete")

    def partial_train(self, X: np.ndarray, y: np.ndarray, n_estimators: int = 10) -> None:
        """
        Continue training with new data (incremental learning).

        Args:
            X: New feature samples
            y: New labels
            n_estimators: Number of additional trees to add
        """
        if not self._is_trained:
            self.train(X, y)
            return

        log.info(f"Continuing training with {len(X)} new samples")

        # Get current n_estimators using the correct attribute
        current_n_estimators = self.model.n_estimators
        self.model.set_params(n_estimators=current_n_estimators + n_estimators)

        self.model.fit(
            X, y,
            xgb_model=self.model,
            verbose=False
        )

    def infer(self, feature_vector: FeatureVector) -> HFTSignal:
        """
        Generate a trading signal from a feature vector.

        Args:
            feature_vector: Features for inference

        Returns:
            HFTSignal with prediction and metadata
        """
        if not self._is_trained:
            # Return HOLD if model not trained
            return HFTSignal(
                timestamp=datetime.now(),
                signal_type=SignalType.HOLD,
                confidence=0.0,
                expected_return=0.0,
                reasoning="Model not trained"
            )

        # Convert feature vector to numpy array
        X = feature_vector.to_numpy().reshape(1, -1)

        # Get prediction probabilities
        start_time = datetime.now()
        probabilities = self.model.predict_proba(X)[0]
        latency_ms = (datetime.now() - start_time).total_seconds() * 1000

        # Get predicted class and confidence
        predicted_class = int(np.argmax(probabilities))
        confidence = float(probabilities[predicted_class])

        # Map to signal type
        signal_type = self.SIGNAL_MAP.get(predicted_class, SignalType.HOLD)

        # Calculate expected return based on probabilities
        expected_return = self._calculate_expected_return(probabilities)

        # Apply cost-aware filtering
        is_actionable = self._is_signal_actionable(
            signal_type=signal_type,
            confidence=confidence,
            expected_return=expected_return
        )

        # Generate reasoning
        reasoning = self._generate_reasoning(
            signal_type=signal_type,
            confidence=confidence,
            expected_return=expected_return,
            probabilities=probabilities
        )

        # Create signal
        signal = HFTSignal(
            timestamp=datetime.now(),
            signal_type=signal_type if is_actionable else SignalType.HOLD,
            confidence=confidence if is_actionable else 0.0,
            expected_return=expected_return if is_actionable else 0.0,
            latency_ms=latency_ms,
            reasoning=reasoning,
            metadata={
                'raw_probability_buy': float(probabilities[0]),
                'raw_probability_hold': float(probabilities[1]),
                'raw_probability_sell': float(probabilities[2]),
                'hmm_state': feature_vector.hmm_state.value
            }
        )

        # Update statistics
        self._total_inferences += 1
        if is_actionable:
            self._total_signals += 1
            self._signal_counts[signal_type] += 1

        return signal

    def _calculate_expected_return(self, probabilities: np.ndarray) -> float:
        """
        Calculate expected return based on class probabilities.

        Args:
            probabilities: Class probabilities from model

        Returns:
            Expected return percentage
        """
        # Simplified expected return calculation
        # In production, this would use historical return distributions per class

        # Base return assumptions (these should be calibrated from data)
        buy_return = 0.05  # Expected 0.05% gain on buy
        sell_return = 0.05  # Expected 0.05% gain on sell

        expected = (
            probabilities[0] * buy_return +
            probabilities[2] * (-sell_return)  # Sell short = profit from decline
        )

        return expected

    def _is_signal_actionable(
        self,
        signal_type: SignalType,
        confidence: float,
        expected_return: float
    ) -> bool:
        """
        Determine if a signal is actionable based on cost constraints.

        Args:
            signal_type: Predicted signal type
            confidence: Model confidence
            expected_return: Expected return percentage

        Returns:
            True if signal should be executed
        """
        # HOLD is never actionable
        if signal_type == SignalType.HOLD:
            return False

        # Check confidence threshold
        if confidence < self.probability_threshold:
            return False

        # Check if expected gain exceeds costs
        total_cost = self.exchange_fee_pct + self.expected_gain_threshold_pct
        if abs(expected_return) * 100 < total_cost:
            return False

        return True

    def _generate_reasoning(
        self,
        signal_type: SignalType,
        confidence: float,
        expected_return: float,
        probabilities: np.ndarray
    ) -> str:
        """
        Generate human-readable reasoning for a signal.

        Args:
            signal_type: Signal type
            confidence: Confidence score
            expected_return: Expected return
            probabilities: Raw probabilities

        Returns:
            Reasoning string
        """
        if signal_type == SignalType.HOLD:
            return f"Hold - confidence {confidence:.1%} below threshold or low expected return"

        direction = "buy" if signal_type == SignalType.BUY else "sell"
        return (
            f"{direction.upper()} signal with {confidence:.1%} confidence. "
            f"Expected return: {expected_return:.3%}. "
            f"Probabilities: BUY={probabilities[0]:.1%}, HOLD={probabilities[1]:.1%}, SELL={probabilities[2]:.1%}"
        )

    def get_probability_distribution(self, feature_vector: FeatureVector) -> Dict[str, float]:
        """
        Get the full probability distribution for a feature vector.

        Args:
            feature_vector: Features for inference

        Returns:
            Dictionary mapping signal types to probabilities
        """
        if not self._is_trained:
            return {
                'buy': 0.33,
                'hold': 0.34,
                'sell': 0.33
            }

        X = feature_vector.to_numpy().reshape(1, -1)
        probabilities = self.model.predict_proba(X)[0]

        return {
            'buy': float(probabilities[0]),
            'hold': float(probabilities[1]),
            'sell': float(probabilities[2])
        }

    def add_training_sample(
        self,
        feature_vector: FeatureVector,
        label: int
    ) -> None:
        """
        Add a sample to the training buffer for later training.

        Args:
            feature_vector: Feature vector from inference
            label: True label (0=BUY, 1=HOLD, 2=SELL)
        """
        self._training_features.append(feature_vector.to_numpy())
        self._training_labels.append(label)
        log.debug(f"Added training sample: label={label}")

    def train_from_buffer(self, test_size: float = 0.2) -> None:
        """
        Train model from buffered samples.

        Args:
            test_size: Percentage of data for validation
        """
        if len(self._training_features) < 10:
            log.warning("Insufficient training data in buffer")
            return

        X = np.vstack(self._training_features)
        y = np.array(self._training_labels)

        # Split for validation
        if test_size > 0 and len(X) > 10:
            split_idx = int(len(X) * (1 - test_size))
            X_train, X_test = X[:split_idx], X[split_idx:]
            y_train, y_test = y[:split_idx], y[split_idx:]
            self.train(X_train, y_train, eval_set=(X_test, y_test))
        else:
            self.train(X, y)

        # Clear buffer
        self._training_features.clear()
        self._training_labels.clear()

    def save(self, filepath: str) -> None:
        """
        Save the trained model to disk.

        Args:
            filepath: Path to save the model
        """
        if not self._is_trained:
            log.warning("Cannot save untrained model")
            return

        # Ensure directory exists
        path = Path(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)

        self.model.save_model(str(path))
        log.info(f"HFT processor model saved to {filepath}")

    def load(self, filepath: str) -> None:
        """
        Load a trained model from disk.

        Args:
            filepath: Path to the saved model
        """
        path = Path(filepath)
        if not path.exists():
            raise FileNotFoundError(f"Model file not found: {filepath}")

        self.model.load_model(str(path))
        self._is_trained = True
        log.info(f"HFT processor model loaded from {filepath}")

    def get_statistics(self) -> Dict[str, Any]:
        """
        Get processor statistics.

        Returns:
            Dictionary with processor statistics
        """
        return {
            'is_trained': self._is_trained,
            'total_inferences': self._total_inferences,
            'total_signals': self._total_signals,
            'signal_distribution': {
                'buy': self._signal_counts[SignalType.BUY],
                'hold': self._signal_counts[SignalType.HOLD],
                'sell': self._signal_counts[SignalType.SELL]
            },
            'probability_threshold': self.probability_threshold,
            'exchange_fee_pct': self.exchange_fee_pct,
            'expected_gain_threshold_pct': self.expected_gain_threshold_pct
        }

    def reset(self) -> None:
        """Reset processor state."""
        self._training_features.clear()
        self._training_labels.clear()
        self._total_inferences = 0
        self._total_signals = 0
        self._signal_counts = {
            SignalType.BUY: 0,
            SignalType.HOLD: 0,
            SignalType.SELL: 0
        }
        self._is_trained = False
        log.info("HFT processor reset complete")
