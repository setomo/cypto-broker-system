"""
HFT Executor for executing trading signals with asset accumulation logic.

This module handles order placement, position tracking, and the special
asset accumulation strategy where buys are placed at lower prices on peaks.
"""

from datetime import datetime
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from collections import deque

from .hft_models import HFTSignal, SignalType
from .hft_processor import AggressivenessLevel
from ..utils.logger import log


@dataclass
class HFTOrder:
    """Represents an HFT order."""
    order_id: str
    timestamp: datetime
    side: str  # 'buy' or 'sell'
    amount: float
    price: float
    order_type: str  # 'market' or 'limit'
    status: str = 'pending'
    filled_amount: float = 0.0
    filled_price: float = 0.0

    def is_complete(self) -> bool:
        """Check if order is fully filled."""
        return self.filled_amount >= self.amount


@dataclass
class PositionState:
    """Tracks the current position state."""
    base_asset_held: float = 0.0  # Amount of base asset (e.g., BTC)
    quote_asset_held: float = 0.0  # Amount of quote asset (e.g., USD)
    entry_price: Optional[float] = None
    total_bought: float = 0.0  # Total base asset purchased in session
    total_sold: float = 0.0  # Total base asset sold in session
    realized_pnl: float = 0.0
    unrealized_pnl: float = 0.0

    @property
    def net_delta(self) -> float:
        """Net change in base asset held."""
        return self.base_asset_held

    @property
    def avg_entry_price(self) -> Optional[float]:
        """Calculate average entry price."""
        if self.total_bought == 0:
            return None
        # Simple average - could be weighted by volume
        return self.entry_price

    @property
    def total_btc(self) -> float:
        """Total BTC held (alias for base_asset_held)."""
        return self.base_asset_held

    @property
    def cash_usd(self) -> float:
        """Available USD cash (alias for quote_asset_held)."""
        return self.quote_asset_held

    def calculate_total_value(self, current_price: float) -> float:
        """Calculate total portfolio value in USD."""
        return self.base_asset_held * current_price + self.quote_asset_held

    @property
    def total_value_usd(self) -> float:
        """Total portfolio value in USD (requires current price, will be calculated externally)."""
        # This is a placeholder - actual value needs current price
        return self.quote_asset_held


class HFTEditor:
    """
    HFT Order Executor with Asset Accumulation Strategy.

    Features:
    - Execute BUY/SELL signals with position limits
    - Asset accumulation: On SELL at peak, place LIMIT BUY lower
    - Track unrealized and realized P&L
    - Maintain position within configured limits

    Attributes:
        max_position_size_usd: Maximum position size in USD
        min_order_size_usd: Minimum order size in USD
        accumulation_enabled: Enable asset accumulation strategy
        limit_order_offset_pct: Offset for limit buy orders below current price
    """

    def __init__(
        self,
        max_position_size_usd: float = 5000.0,
        min_order_size_usd: float = 10.0,
        accumulation_enabled: bool = True,
        limit_order_offset_pct: float = 0.5,
        initial_quote_balance: float = 10000.0,
        aggressiveness: AggressivenessLevel = AggressivenessLevel.MODERATE,
        history_recorder: Optional[Any] = None
    ):
        """
        Initialize the HFT executor.

        Args:
            max_position_size_usd: Maximum position size in USD
            min_order_size_usd: Minimum order size in USD
            accumulation_enabled: Enable asset accumulation strategy
            limit_order_offset_pct: Percentage below current price for limit buys
            initial_quote_balance: Initial USD balance
            aggressiveness: Trading aggressiveness level
            history_recorder: Optional TradingHistoryRecorder for logging trades
        """
        self.max_position_size_usd = max_position_size_usd
        self.min_order_size_usd = min_order_size_usd
        self.accumulation_enabled = accumulation_enabled
        self.limit_order_offset_pct = limit_order_offset_pct
        self.quote_balance = initial_quote_balance
        self.aggressiveness = aggressiveness
        self.history_recorder = history_recorder

        # Position tracking
        self._position = PositionState(
            quote_asset_held=initial_quote_balance
        )

        # Order history
        self._orders: List[HFTOrder] = []
        self._pending_orders: deque = deque()

        # Peak tracking for accumulation strategy
        self._price_history: deque = deque(maxlen=100)
        self._local_peak: Optional[float] = None

        # Statistics
        self._total_orders = 0
        self._total_filled = 0
        self._accumulation_buys = 0

    def execute_signal(
        self,
        signal: HFTSignal,
        current_price: float,
        pair: str = "BTCUSD"
    ) -> Optional[HFTOrder]:
        """
        Execute a trading signal.

        Args:
            signal: HFT signal to execute
            current_price: Current market price
            pair: Trading pair

        Returns:
            HFTOrder if executed, None otherwise
        """
        if signal.signal_type == SignalType.HOLD:
            log.debug("HFT signal is HOLD - no action")
            return None

        if signal.confidence < 0.6:
            log.debug(f"Signal confidence too low: {signal.confidence:.2f}")
            return None

        # Update price history and track peaks
        self._price_history.append(current_price)
        self._update_peak()

        # Determine order side
        if signal.signal_type in [SignalType.BUY, SignalType.SELL]:
            side = 'buy' if signal.signal_type == SignalType.BUY else 'sell'
        else:
            return None

        # Calculate order size
        order_size_usd = self._calculate_order_size(current_price, signal)

        if order_size_usd < self.min_order_size_usd:
            log.debug(f"Order size {order_size_usd:.2f} below minimum")
            return None

        if order_size_usd > self.max_position_size_usd:
            order_size_usd = self.max_position_size_usd

        # Calculate amount
        amount = order_size_usd / current_price

        # Check if we can execute this order
        if side == 'buy':
            if self.quote_balance < order_size_usd:
                log.debug("Insufficient quote balance")
                return None
        else:  # sell
            if self._position.base_asset_held < amount:
                log.debug("Insufficient base asset balance")
                return None

        # Create order
        order = HFTOrder(
            order_id=f"HFT-{datetime.now().strftime('%Y%m%d%H%M%S')}-{self._total_orders}",
            timestamp=datetime.now(),
            side=side,
            amount=amount,
            price=current_price,
            order_type='market'
        )

        # Execute the order
        self._execute_order(order, current_price)

        # Record trade in history if recorder is available
        if self.history_recorder and self.history_recorder.is_recording():
            try:
                self.history_recorder.record_trade(
                    action=side,
                    price=current_price,
                    amount=amount,
                    signal_type=signal.signal_type.value,
                    confidence=signal.confidence,
                    hmm_regime="unknown",  # Will be set from HFT server
                    mode="bot",
                    aggressiveness=self.aggressiveness.value
                )
            except Exception as e:
                log.warning(f"Failed to record trade: {e}")

        # Handle accumulation strategy for sells
        if side == 'sell' and self.accumulation_enabled:
            self._handle_accumulation_strategy(current_price, amount)

        return order

    def _update_peak(self) -> None:
        """Update the local peak price."""
        if not self._price_history:
            return

        current_peak = max(self._price_history)
        if self._local_peak is None or current_peak > self._local_peak:
            self._local_peak = current_peak

    def _is_local_peak(self, price: float) -> bool:
        """Check if current price is a local peak."""
        if len(self._price_history) < 10:
            return False

        recent_high = max(list(self._price_history)[-10:])
        return price >= recent_high * 0.999  # Within 0.1% of recent high

    def _calculate_order_size(
        self,
        current_price: float,
        signal: HFTSignal
    ) -> float:
        """
        Calculate order size based on signal, position limits, and aggressiveness.

        Args:
            current_price: Current price
            signal: Trading signal

        Returns:
            Order size in USD
        """
        # Get aggressiveness settings from the enum class
        if isinstance(self.aggressiveness, AggressivenessLevel):
            settings = self.aggressiveness.settings
        else:
            # Try to find matching level by name
            target_level = AggressivenessLevel.from_string(str(self.aggressiveness))
            settings = target_level.settings

        # Base allocation from aggressiveness settings
        base_size = self.max_position_size_usd * (settings["base_order_size_pct"] / 100)

        # Adjust by confidence with aggressiveness multiplier
        confidence_factor = min(signal.confidence / 0.6, settings["confidence_multiplier"])

        return base_size * confidence_factor

    def _execute_order(self, order: HFTOrder, current_price: float) -> None:
        """
        Execute an order and update position state.

        Args:
            order: Order to execute
            current_price: Current market price
        """
        self._total_orders += 1

        if order.side == 'buy':
            # Execute buy
            cost = order.amount * current_price

            # Update balances
            self.quote_balance -= cost
            self._position.base_asset_held += order.amount
            self._position.total_bought += order.amount

            # Track entry price (average)
            if self._position.entry_price is None:
                self._position.entry_price = current_price
            else:
                total_value = (self._position.entry_price *
                              (self._position.total_bought - order.amount) +
                              current_price * order.amount)
                self._position.entry_price = total_value / self._position.total_bought

            order.status = 'filled'
            order.filled_amount = order.amount
            order.filled_price = current_price

            log.info(
                f"HFT BUY: {order.amount:.8f} @ ${current_price:.2f} "
                f"= ${cost:.2f}"
            )

        else:  # sell
            # Execute sell
            proceeds = order.amount * current_price

            # Calculate realized P&L
            if self._position.entry_price:
                pnl = (current_price - self._position.entry_price) * order.amount
                self._position.realized_pnl += pnl

            # Update balances
            self.quote_balance += proceeds
            self._position.base_asset_held -= order.amount
            self._position.total_sold += order.amount

            order.status = 'filled'
            order.filled_amount = order.amount
            order.filled_price = current_price

            log.info(
                f"HFT SELL: {order.amount:.8f} @ ${current_price:.2f} "
                f"= ${proceeds:.2f} P&L: ${pnl:.2f}"
            )

        self._total_filled += 1
        self._orders.append(order)

    def _handle_accumulation_strategy(
        self,
        current_price: float,
        sold_amount: float
    ) -> None:
        """
        Handle asset accumulation strategy after a sell.

        If we sold at a local peak, place a limit buy order at a lower price
        to increase total asset holdings.

        Args:
            current_price: Price at which we sold
            sold_amount: Amount sold
        """
        if not self._is_local_peak(current_price):
            return

        # Calculate limit buy price (below current price)
        limit_price = current_price * (1 - self.limit_order_offset_pct / 100)

        # Calculate amount to accumulate (same as sold or proportional)
        accumulate_amount = sold_amount * 0.5  # Accumulate 50% of what we sold

        # Check if we have enough quote balance
        required_quote = accumulate_amount * limit_price
        if required_quote > self.quote_balance:
            log.debug("Insufficient balance for accumulation buy")
            return

        # Create accumulation limit order
        order = HFTOrder(
            order_id=f"HFT-ACC-{datetime.now().strftime('%Y%m%d%H%M%S')}-{self._accumulation_buys}",
            timestamp=datetime.now(),
            side='buy',
            amount=accumulate_amount,
            price=limit_price,
            order_type='limit'
        )

        self._accumulation_buys += 1
        self._pending_orders.append(order)

        log.info(
            f"HFT Accumulation: LIMIT BUY {accumulate_amount:.8f} @ ${limit_price:.2f} "
            f"(was sold at peak ${current_price:.2f})"
        )

    def check_pending_orders(self, current_price: float) -> List[HFTOrder]:
        """
        Check and fill pending limit orders.

        Args:
            current_price: Current market price

        Returns:
            List of filled orders
        """
        filled = []

        while self._pending_orders:
            order = self._pending_orders[0]

            if order.order_type != 'limit':
                self._pending_orders.popleft()
                continue

            # Check if limit price is reached
            if order.side == 'buy' and current_price <= order.price:
                # Fill the order
                self._execute_order(order, current_price)
                filled.append(order)
                self._pending_orders.popleft()

            elif order.side == 'sell' and current_price >= order.price:
                # Fill the order
                self._execute_order(order, current_price)
                filled.append(order)
                self._pending_orders.popleft()

            else:
                # Order not yet filled
                break

        return filled

    def get_position(self) -> PositionState:
        """Get current position state."""
        return self._position

    def get_statistics(self) -> Dict[str, Any]:
        """Get executor statistics."""
        return {
            'total_orders': self._total_orders,
            'total_filled': self._total_filled,
            'accumulation_buys': self._accumulation_buys,
            'pending_orders': len(self._pending_orders),
            'quote_balance': self.quote_balance,
            'base_asset_held': self._position.base_asset_held,
            'realized_pnl': self._position.realized_pnl,
            'unrealized_pnl': self._position.unrealized_pnl,
            'net_delta': self._position.net_delta
        }

    def reset(self) -> None:
        """Reset executor state."""
        self._position = PositionState(
            quote_asset_held=self.quote_balance
        )
        self._orders.clear()
        self._pending_orders.clear()
        self._price_history.clear()
        self._local_peak = None
        self._total_orders = 0
        self._total_filled = 0
        self._accumulation_buys = 0
        log.info("HFT Executor reset complete")
