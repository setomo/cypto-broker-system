"""Risk management module for the trading bot."""

from typing import Optional, Tuple
from datetime import datetime, timedelta
from pathlib import Path
from .circuit_breaker import CircuitBreaker
from ..utils.config import get_config, AppConfig
from ..utils.logger import log
from ..models.models import PortfolioState, RiskState


class RiskManager:
    """
    Manages risk controls and position sizing for the trading bot.

    Implements:
    - Maximum position size limits
    - Per-trade risk limits
    - Drawdown monitoring and circuit breakers
    - Lock file mechanism for emergency halts
    """

    def __init__(self, config: Optional[AppConfig] = None):
        """
        Initialize the risk manager.

        Args:
            config: Application configuration. Loads from env if not provided.
        """
        self.config = config or get_config()
        self.circuit_breaker = CircuitBreaker(self.config)

        # Track performance metrics
        self.daily_pnl = 0.0
        self.weekly_pnl = 0.0
        self.peak_portfolio_value = 0.0
        self.last_pnl_update = datetime.now()

        # Lock file path for emergency halt
        self.lock_file_path = Path("data/trading_halt.lock")

    def calculate_position_size(
        self,
        portfolio_value: float,
        entry_price: float,
        stop_loss_price: float
    ) -> float:
        """
        Calculate the maximum position size based on risk parameters.

        Args:
            portfolio_value: Current portfolio value in USD
            entry_price: Entry price for the position
            stop_loss_price: Stop loss price

        Returns:
            Maximum position size in the asset
        """
        # Get risk limits from config
        max_risk_pct = self.config.risk.max_risk_per_trade_pct
        max_position_usd = self.config.risk.max_position_size_usd

        # Calculate risk per trade in USD
        risk_usd = portfolio_value * (max_risk_pct / 100)

        # Calculate stop loss distance
        if entry_price > stop_loss_price:
            # Long position
            stop_loss_distance = (entry_price - stop_loss_price) / entry_price
        else:
            # Short position
            stop_loss_distance = (stop_loss_price - entry_price) / entry_price

        if stop_loss_distance <= 0:
            log.warning("Invalid stop loss price")
            return 0.0

        # Calculate position size based on risk
        position_value = risk_usd / stop_loss_distance

        # Apply maximum position size limit
        position_value = min(position_value, max_position_usd)

        # Convert to asset units
        position_size = position_value / entry_price

        log.info(
            f"Position size calculated: {position_size:.6f} units "
            f"(${position_value:.2f})"
        )

        return position_size

    def check_position_limits(self, proposed_size_usd: float) -> Tuple[bool, str]:
        """
        Check if a proposed position meets size limits.

        Args:
            proposed_size_usd: Proposed position size in USD

        Returns:
            Tuple of (is_allowed, reason)
        """
        max_position = self.config.risk.max_position_size_usd

        if proposed_size_usd > max_position:
            return False, f"Position ${proposed_size_usd:.2f} exceeds limit ${max_position:.2f}"

        return True, "Position within limits"

    def update_portfolio_state(self, portfolio: PortfolioState) -> None:
        """
        Update internal state with current portfolio information.

        Args:
            portfolio: Current portfolio state
        """
        # Update peak value
        if portfolio.total_value_usd > self.peak_portfolio_value:
            self.peak_portfolio_value = portfolio.total_value_usd

        # Calculate drawdown
        if self.peak_portfolio_value > 0:
            current_drawdown = (
                (self.peak_portfolio_value - portfolio.total_value_usd)
                / self.peak_portfolio_value
            ) * 100

            # Check if we should halt trading
            if current_drawdown >= self.config.risk.max_drawdown_halt_pct:
                self._trigger_emergency_halt(
                    f"Max drawdown of {current_drawdown:.2f}% exceeded limit of "
                    f"{self.config.risk.max_drawdown_halt_pct}%"
                )

        self.last_pnl_update = datetime.now()

    def get_risk_state(self) -> RiskState:
        """
        Get current risk state.

        Returns:
            RiskState with current metrics
        """
        # Check if trading is halted
        is_halted, halt_reason = self.circuit_breaker.is_halted()

        # Check for lock file
        if self.lock_file_path.exists():
            is_halted = True
            halt_reason = "Emergency halt triggered - manual intervention required"

        return RiskState(
            daily_pnl=self.daily_pnl,
            weekly_pnl=self.weekly_pnl,
            max_drawdown=self.config.risk.max_drawdown_halt_pct,
            current_drawdown=(
                ((self.peak_portfolio_value - self.peak_portfolio_value * 0.95)
                 / self.peak_portfolio_value) * 100 if self.peak_portfolio_value > 0 else 0
            ),
            is_halted=is_halted,
            halt_reason=halt_reason,
            lock_file_path=str(self.lock_file_path) if self.lock_file_path.exists() else None
        )

    def _trigger_emergency_halt(self, reason: str) -> None:
        """
        Trigger an emergency halt by creating a lock file.

        Args:
            reason: Reason for the halt
        """
        log.critical(f"EMERGENCY HALT TRIGGERED: {reason}")

        # Create lock file
        self.lock_file_path.parent.mkdir(parents=True, exist_ok=True)

        with open(self.lock_file_path, 'w') as f:
            f.write(f"EMERGENCY HALT\n")
            f.write(f"Reason: {reason}\n")
            f.write(f"Timestamp: {datetime.now().isoformat()}\n")
            f.write(f"\nTo resume trading, delete this file manually.\n")

        self.circuit_breaker.halt(reason)

    def record_trade_result(self, pnl: float, is_daily_reset: bool = False, is_weekly_reset: bool = False) -> None:
        """
        Record the result of a trade.

        Args:
            pnl: Profit/loss from the trade
            is_daily_reset: Whether to reset daily PnL
            is_weekly_reset: Whether to reset weekly PnL
        """
        if is_daily_reset:
            self.daily_pnl = 0.0
        if is_weekly_reset:
            self.weekly_pnl = 0.0

        self.daily_pnl += pnl
        self.weekly_pnl += pnl

        # Check weekly drawdown limit
        if self.weekly_pnl < 0:
            weekly_drawdown_pct = abs(self.weekly_pnl) / (
                self.daily_pnl - self.weekly_pnl if self.daily_pnl != self.weekly_pnl else 1
            ) * 100

            if weekly_drawdown_pct >= self.config.risk.weekly_drawdown_limit_pct:
                log.warning(
                    f"Weekly drawdown of {weekly_drawdown_pct:.2f}% reached limit. "
                    "Reducing position sizes."
                )
                # Could trigger position size reduction here

    def can_trade(self) -> Tuple[bool, str]:
        """
        Check if trading is currently allowed.

        Returns:
            Tuple of (can_trade, reason)
        """
        # Check circuit breaker
        is_halted, reason = self.circuit_breaker.is_halted()
        if is_halted:
            return False, reason

        # Check lock file
        if self.lock_file_path.exists():
            return False, "Trading halted due to emergency halt (lock file exists)"

        return True, "Trading allowed"
