"""Circuit breaker implementation for risk management."""

from typing import Tuple, Optional
from datetime import datetime
from enum import Enum
from ..utils.config import AppConfig
from ..utils.logger import log


class CircuitState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"       # Normal operation
    OPEN = "open"           # Trading halted
    HALF_OPEN = "half_open" # Testing if conditions improved


class CircuitBreaker:
    """
    Circuit breaker for halting trading when risk limits are breached.

    Implements multiple levels of protection:
    - Level 1: Warning - approach limits
    - Level 2: Reduce - reduce position sizes
    - Level 3: Halt - stop all trading
    """

    def __init__(self, config: AppConfig):
        """
        Initialize the circuit breaker.

        Args:
            config: Application configuration
        """
        self.config = config
        self.state = CircuitState.CLOSED
        self.halt_reason: Optional[str] = None
        self.halt_timestamp: Optional[datetime] = None
        self.trigger_count = 0

        # Thresholds
        self.warning_threshold = 0.5  # 50% of limit
        self.reduce_threshold = 0.8   # 80% of limit
        self.halt_threshold = 1.0     # 100% of limit

    def check_drawdown(self, current_drawdown_pct: float) -> Tuple[CircuitState, Optional[str]]:
        """
        Check drawdown and update circuit breaker state.

        Args:
            current_drawdown_pct: Current drawdown as percentage

        Returns:
            Tuple of (new_state, message)
        """
        max_drawdown = self.config.risk.max_drawdown_halt_pct
        normalized_drawdown = current_drawdown_pct / max_drawdown

        if normalized_drawdown >= self.halt_threshold:
            self._trigger_halt(
                f"Drawdown {current_drawdown_pct:.2f}% exceeds maximum {max_drawdown:.2f}%"
            )
            return self.state, f"HALT: Drawdown {current_drawdown_pct:.2f}% exceeds limit"

        elif normalized_drawdown >= self.reduce_threshold:
            return CircuitState.OPEN, (
                f"WARNING: Drawdown {current_drawdown_pct:.2f}% approaching limit. "
                "Consider reducing position sizes."
            )

        elif normalized_drawdown >= self.warning_threshold:
            return CircuitState.CLOSED, (
                f"Notice: Drawdown {current_drawdown_pct:.2f}% - monitor closely"
            )

        return CircuitState.CLOSED, "Normal operation"

    def check_weekly_loss(self, weekly_loss_pct: float) -> Tuple[CircuitState, Optional[str]]:
        """
        Check weekly loss and update circuit breaker state.

        Args:
            weekly_loss_pct: Weekly loss as percentage

        Returns:
            Tuple of (new_state, message)
        """
        max_weekly_loss = self.config.risk.weekly_drawdown_limit_pct
        normalized_loss = weekly_loss_pct / max_weekly_loss

        if normalized_loss >= self.halt_threshold:
            self._trigger_halt(
                f"Weekly loss {weekly_loss_pct:.2f}% exceeds maximum {max_weekly_loss:.2f}%"
            )
            return self.state, f"HALT: Weekly loss {weekly_loss_pct:.2f}% exceeds limit"

        elif normalized_loss >= self.reduce_threshold:
            return CircuitState.OPEN, (
                f"WARNING: Weekly loss {weekly_loss_pct:.2f}% approaching limit. "
                "Reduce position sizes."
            )

        return CircuitState.CLOSED, "Normal operation"

    def _trigger_halt(self, reason: str) -> None:
        """
        Trigger a circuit breaker halt.

        Args:
            reason: Reason for the halt
        """
        self.state = CircuitState.OPEN
        self.halt_reason = reason
        self.halt_timestamp = datetime.now()
        self.trigger_count += 1

        log.critical(f"Circuit breaker TRIPPED: {reason}")

    def is_halted(self) -> Tuple[bool, Optional[str]]:
        """
        Check if the circuit breaker is currently halting trading.

        Returns:
            Tuple of (is_halted, reason)
        """
        if self.state == CircuitState.OPEN:
            return True, self.halt_reason
        return False, None

    def reset(self) -> None:
        """Reset the circuit breaker to closed state."""
        if self.state == CircuitState.OPEN:
            log.info(
                f"Circuit breaker reset. Was halted since "
                f"{self.halt_timestamp} due to: {self.halt_reason}"
            )

        self.state = CircuitState.CLOSED
        self.halt_reason = None
        self.halt_timestamp = None

    def halt(self, reason: str) -> None:
        """
        Manually halt trading.

        Args:
            reason: Reason for the halt
        """
        self._trigger_halt(reason)

    def get_status(self) -> dict:
        """
        Get current circuit breaker status.

        Returns:
            Dictionary with status information
        """
        return {
            "state": self.state.value,
            "is_halted": self.state == CircuitState.OPEN,
            "halt_reason": self.halt_reason,
            "halt_timestamp": self.halt_timestamp.isoformat() if self.halt_timestamp else None,
            "trigger_count": self.trigger_count,
            "config": {
                "max_drawdown_pct": self.config.risk.max_drawdown_halt_pct,
                "weekly_drawdown_pct": self.config.risk.weekly_drawdown_limit_pct,
                "max_position_usd": self.config.risk.max_position_size_usd,
                "max_risk_per_trade_pct": self.config.risk.max_risk_per_trade_pct
            }
        }
