"""Trading scheduler for time-based trading windows.

This module handles:
- Trading hours configuration (e.g., 8AM-5PM EST)
- Timezone handling
- Trading enabled/disabled status based on time
"""

from datetime import datetime, time
from typing import Optional, Tuple
from zoneinfo import ZoneInfo
from .logger import log


class TradingScheduler:
    """
    Manages trading hours and determines if trading is currently allowed.

    Supports:
    - Configurable start/end hours
    - Timezone support (default: EST)
    - Day of week filtering
    - Automatic enable/disable based on current time
    """

    def __init__(self):
        """Initialize the trading scheduler."""
        # Default trading hours: 8AM to 5PM EST
        self._enabled = False
        self._start_hour = 8
        self._end_hour = 17
        self._timezone = "EST"
        self._trading_days = [0, 1, 2, 3, 4]  # Monday-Friday

    @property
    def is_enabled(self) -> bool:
        """Check if trading hours restriction is enabled."""
        return self._enabled

    @is_enabled.setter
    def is_enabled(self, value: bool) -> None:
        """Enable or disable trading hours restriction."""
        self._enabled = value
        log.info(f"Trading hours restriction {'enabled' if value else 'disabled'}")

    @property
    def start_hour(self) -> int:
        """Get trading start hour."""
        return self._start_hour

    @start_hour.setter
    def start_hour(self, value: int) -> None:
        """Set trading start hour (0-23)."""
        if 0 <= value <= 23:
            self._start_hour = value
            log.info(f"Trading start hour set to {value}:00")
        else:
            raise ValueError("Start hour must be between 0 and 23")

    @property
    def end_hour(self) -> int:
        """Get trading end hour."""
        return self._end_hour

    @end_hour.setter
    def end_hour(self, value: int) -> None:
        """Set trading end hour (0-23)."""
        if 0 <= value <= 23:
            self._end_hour = value
            log.info(f"Trading end hour set to {value}:00")
        else:
            raise ValueError("End hour must be between 0 and 23")

    @property
    def timezone(self) -> str:
        """Get trading timezone."""
        return self._timezone

    @timezone.setter
    def timezone(self, value: str) -> None:
        """Set trading timezone."""
        try:
            ZoneInfo(value)
            self._timezone = value
            log.info(f"Trading timezone set to {value}")
        except Exception:
            raise ValueError(f"Invalid timezone: {value}")

    def set_trading_days(self, days: list[int]) -> None:
        """
        Set which days trading is allowed.

        Args:
            days: List of day numbers (0=Monday, 6=Sunday)
        """
        self._trading_days = days
        log.info(f"Trading days set: {days}")

    def get_current_time(self) -> datetime:
        """
        Get current time in the trading timezone.

        Returns:
            Current datetime in configured timezone
        """
        tz = ZoneInfo(self._timezone)
        return datetime.now(tz)

    def is_trading_hours(self) -> Tuple[bool, str]:
        """
        Check if current time is within trading hours.

        Returns:
            Tuple of (is_trading_hours, reason)
        """
        if not self._enabled:
            return True, "Trading hours restriction disabled"

        current_time = self.get_current_time()
        current_day = current_time.weekday()
        current_hour = current_time.hour
        current_minute = current_time.minute

        # Check day of week
        if current_day not in self._trading_days:
            day_name = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][current_day]
            return False, f"Today is {day_name}, trading disabled"

        # Check time range
        current_minutes = current_hour * 60 + current_minute
        start_minutes = self._start_hour * 60
        end_minutes = self._end_hour * 60

        # Handle overnight trading (e.g., 22:00 to 06:00)
        if start_minutes > end_minutes:
            # Trading window crosses midnight
            is_in_range = current_minutes >= start_minutes or current_minutes < end_minutes
        else:
            # Normal trading window
            is_in_range = start_minutes <= current_minutes < end_minutes

        if not is_in_range:
            return False, f"Current time {current_time.strftime('%H:%M')} is outside trading hours ({self._start_hour}:00-{self._end_hour}:00 {self._timezone})"

        return True, f"Current time {current_time.strftime('%H:%M')} is within trading hours"

    def can_trade(self) -> Tuple[bool, str]:
        """
        Check if trading is currently allowed.

        Returns:
            Tuple of (can_trade, reason)
        """
        return self.is_trading_hours()

    def get_next_trading_window(self) -> dict:
        """
        Get information about the next trading window.

        Returns:
            Dictionary with next trading window details
        """
        current_time = self.get_current_time()
        current_day = current_time.weekday()

        # Find next trading day
        for offset in range(1, 8):
            next_day = (current_day + offset) % 7
            if next_day in self._trading_days:
                next_trading_day = next_day
                break
        else:
            next_trading_day = current_day

        # Calculate next trading window start
        if current_day in self._trading_days:
            # Today is a trading day
            today_start = current_time.replace(
                hour=self._start_hour, minute=0, second=0, microsecond=0
            )
            today_end = current_time.replace(
                hour=self._end_hour, minute=0, second=0, microsecond=0
            )

            if current_time < today_start:
                next_window_start = today_start
                next_window_end = today_end
            elif current_time < today_end:
                next_window_start = today_start
                next_window_end = today_end
            else:
                # Today's window has passed
                next_day = (current_day + 1) % 7
                while next_day not in self._trading_days:
                    next_day = (next_day + 1) % 8
                days_until = 7 - current_day + next_day if next_day < current_day else next_day - current_day
                next_window_start = current_time.replace(
                    hour=self._start_hour, minute=0, second=0, microsecond=0
                )
                from datetime import timedelta
                next_window_start += timedelta(days=days_until)
                next_window_end = next_window_start.replace(hour=self._end_hour)
        else:
            # Today is not a trading day
            from datetime import timedelta
            days_until = 0
            for i in range(1, 8):
                next_day = (current_day + i) % 7
                if next_day in self._trading_days:
                    days_until = i
                    break

            next_window_start = current_time.replace(
                hour=self._start_hour, minute=0, second=0, microsecond=0
            ) + timedelta(days=days_until)
            next_window_end = next_window_start.replace(hour=self._end_hour)

        return {
            "next_start": next_window_start.isoformat(),
            "next_end": next_window_end.isoformat(),
            "days_until": days_until,
            "is_currently_trading": self.is_trading_hours()[0]
        }

    def update_config(self, config: dict) -> None:
        """
        Update scheduler configuration from UI/state.

        Args:
            config: Configuration dictionary
        """
        if "enabled" in config:
            self.is_enabled = config["enabled"]
        if "start_hour" in config:
            self.start_hour = config["start_hour"]
        if "end_hour" in config:
            self.end_hour = config["end_hour"]
        if "timezone" in config:
            self.timezone = config["timezone"]
        if "trading_days" in config:
            self.set_trading_days(config["trading_days"])

        log.info(f"Trading scheduler config updated: {config}")


# Global scheduler instance
_scheduler: Optional[TradingScheduler] = None


def get_scheduler() -> TradingScheduler:
    """Get the global trading scheduler instance."""
    global _scheduler
    if _scheduler is None:
        _scheduler = TradingScheduler()
    return _scheduler
