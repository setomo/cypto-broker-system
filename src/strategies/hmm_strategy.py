"""HMM-based trading strategy."""

from typing import Dict, Optional, Tuple
import pandas as pd
from .base_strategy import BaseStrategy
from ..models.models import TradeSignal, ScenarioPrediction
from ..models.regime_predictor import RegimePredictor
from ..utils.logger import log


class HMMStrategy(BaseStrategy):
    """
    HMM-based trading strategy that adapts to market regimes.

    Uses regime predictions to determine:
    - Whether to trade (confidence threshold)
    - Position sizing based on regime
    - Direction based on expected scenario
    """

    # Regime-specific allocation multipliers
    REGIME_ALLOCATION = {
        "bullish": {"base": 0.02, "multiplier": 1.5, "stop_loss_pct": 0.03},
        "bearish": {"base": 0.01, "multiplier": 0.5, "stop_loss_pct": 0.02},
        "neutral": {"base": 0.005, "multiplier": 0.25, "stop_loss_pct": 0.015}
    }

    def __init__(
        self,
        predictor: Optional[RegimePredictor] = None,
        min_confidence: float = 0.6
    ):
        """
        Initialize the HMM strategy.

        Args:
            predictor: Regime predictor instance
            min_confidence: Minimum confidence threshold for trading
        """
        self.predictor = predictor or RegimePredictor()
        self.min_confidence = min_confidence

    @property
    def name(self) -> str:
        return "HMM Regime Strategy"

    def generate_signal(
        self,
        df: pd.DataFrame,
        current_price: float,
        portfolio_value: float
    ) -> TradeSignal:
        """
        Generate trading signal based on HMM regime prediction.

        Args:
            df: DataFrame with OHLCV data
            current_price: Current market price
            portfolio_value: Current portfolio value

        Returns:
            TradeSignal with recommendation
        """
        # Get regime prediction
        prediction = self.predictor.predict(df)
        confidence = self.predictor.get_confidence(df)

        log.info(
            f"Strategy signal: regime={prediction.current_regime}, "
            f"confidence={confidence:.2f}"
        )

        # Check if we should trade
        should_trade, reason = self.predictor.should_trade(df, self.min_confidence)

        if not should_trade:
            return TradeSignal(
                signal_type="hold",
                pair=df.index.name or "UNKNOWN",
                confidence=confidence,
                suggested_size_pct=0,
                reasoning=reason
            )

        # Get top predicted scenario
        top_scenario = prediction.predicted_scenarios[0]

        # Determine signal type based on scenario
        signal_type, confidence_score = self._determine_signal(
            top_scenario, confidence
        )

        # Calculate position size based on regime
        size_pct = self._calculate_position_size(top_scenario.scenario_name, confidence)

        # Calculate stop loss and take profit
        stop_loss, take_profit = self._calculate_exit_prices(
            top_scenario.scenario_name, current_price
        )

        return TradeSignal(
            signal_type=signal_type,
            pair=df.index.name or "UNKNOWN",
            confidence=confidence_score,
            suggested_size_pct=size_pct,
            stop_loss=stop_loss,
            take_profit=take_profit,
            reasoning=f"{top_scenario.scenario_name} ({top_scenario.probability:.0%} prob)"
        )

    def _determine_signal(
        self,
        scenario: ScenarioPrediction,
        base_confidence: float
    ) -> Tuple[str, float]:
        """
        Determine signal type and confidence from scenario.

        Args:
            scenario: Predicted scenario
            base_confidence: Base confidence from HMM

        Returns:
            Tuple of (signal_type, confidence)
        """
        direction = scenario.expected_direction
        prob = scenario.probability

        if direction == "up":
            if prob > 0.7:
                return "strong_buy", min(prob, 1.0)
            return "buy", base_confidence

        elif direction == "down":
            if prob > 0.7:
                return "strong_sell", min(prob, 1.0)
            return "sell", base_confidence

        else:  # sideways
            return "hold", 1.0 - prob  # Lower confidence in sideways

    def _calculate_position_size(
        self,
        regime: str,
        confidence: float
    ) -> float:
        """
        Calculate position size percentage based on regime and confidence.

        Args:
            regime: Current regime name
            confidence: Prediction confidence

        Returns:
            Position size as percentage of portfolio
        """
        config = self.REGIME_ALLOCATION.get(regime, self.REGIME_ALLOCATION["neutral"])

        base = config["base"]
        multiplier = config["multiplier"]

        # Adjust for confidence
        confidence_factor = confidence / 0.5  # Normalize around 50%

        size_pct = base * multiplier * confidence_factor

        # Cap at reasonable maximum
        return min(size_pct, 0.10)  # Max 10% per trade

    def _calculate_exit_prices(
        self,
        regime: str,
        current_price: float
    ) -> Tuple[Optional[float], Optional[float]]:
        """
        Calculate stop loss and take profit prices.

        Args:
            regime: Current regime name
            current_price: Current market price

        Returns:
            Tuple of (stop_loss, take_profit)
        """
        config = self.REGIME_ALLOCATION.get(regime, self.REGIME_ALLOCATION["neutral"])
        stop_loss_pct = config["stop_loss_pct"]

        # Default to long position calculations
        stop_loss = current_price * (1 - stop_loss_pct)
        take_profit = current_price * (1 + stop_loss_pct * 2)  # 2:1 reward ratio

        return stop_loss, take_profit

    def get_regime_info(self, df: pd.DataFrame) -> Dict:
        """
        Get detailed regime information.

        Args:
            df: DataFrame with OHLCV data

        Returns:
            Dictionary with regime details
        """
        prediction = self.predictor.predict(df)

        return {
            "current_regime": prediction.current_regime,
            "regime_probabilities": prediction.current_regime_probabilities,
            "scenarios": [
                {
                    "name": s.scenario_name,
                    "probability": s.probability,
                    "direction": s.expected_direction,
                    "description": s.description
                }
                for s in prediction.predicted_scenarios
            ],
            "confidence": self.predictor.get_confidence(df)
        }
