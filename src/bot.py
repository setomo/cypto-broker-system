"""Main bot orchestration loop."""

import time
from datetime import datetime
from typing import Optional
from src.utils.config import get_config, AppConfig
from src.utils.logger import setup_logger, log
from src.utils.kraken_client import KrakenClient
from src.utils.kraken_public_api import KrakenPublicAPI
from src.utils.data_manager import DataManager
from src.utils.state_manager import StateManager, get_state_manager
from src.utils.trading_scheduler import TradingScheduler, get_scheduler
from src.models.hmm_model import HiddenMarkovModel
from src.models.regime_predictor import RegimePredictor
from src.strategies.hmm_strategy import HMMStrategy
from src.risk.risk_manager import RiskManager
from src.backtesting.paper_trader import PaperTrader


class TradingBot:
    """
    Main trading bot orchestrator.

    Coordinates:
    - Market data fetching
    - HMM regime prediction
    - Strategy signal generation
    - Risk management checks
    - Trade execution
    """

    def __init__(self, config: Optional[AppConfig] = None):
        """
        Initialize the trading bot.

        Args:
            config: Application configuration
        """
        self.config = config or get_config()
        self.logger = setup_logger()

        # Initialize components
        initial_balance = self.config.trading.paper_initial_balance
        self.kraken_client = KrakenClient(
            paper_mode=self.config.trading.paper_trading,
            initial_balance=initial_balance
        )
        # Public API for live market data (no auth required)
        self.public_api = KrakenPublicAPI()
        # State manager for UI communication
        self.state_manager = get_state_manager()
        # Trading scheduler for time-based restrictions
        self.scheduler = get_scheduler()

        self.data_manager = DataManager(self.kraken_client)
        self.regime_predictor = RegimePredictor()
        self.strategy = HMMStrategy(self.regime_predictor)
        self.risk_manager = RiskManager(self.config)
        self.paper_trader = PaperTrader(initial_balance=initial_balance) if self.config.trading.paper_trading else None

        # Bot state
        self.is_running = False
        self.last_prediction: Optional[dict] = None
        self.last_signal: Optional[dict] = None

    def initialize(self) -> None:
        """Initialize the bot components."""
        log.info("Initializing trading bot...")

        # Initialize paper trading account if enabled
        if self.config.trading.paper_trading and self.paper_trader:
            try:
                self.paper_trader.initialize_account()
                log.info("Paper trading account initialized")
            except Exception as e:
                log.warning(f"Failed to initialize paper account: {e}")

        log.info("Bot initialization complete")

    def fetch_market_data(self) -> None:
        """Fetch latest market data from Kraken public API."""
        pair = self.config.trading.trading_pair

        try:
            # Fetch OHLC data for HMM
            df = self.data_manager.fetch_ohlc_data(
                pair,
                interval=60,  # 1-hour candles
                days=30
            )

            self.current_data = df
            self.current_price = self.data_manager.get_current_price(pair)

            # Get 24h stats from public API
            stats = self.public_api.get_24h_stats(pair)

            # Update state manager with live market data
            self.state_manager.update_market_data(
                price=stats.get("price", self.current_price),
                price_change_24h=stats.get("price_change_24h", 0),
                volume_24h=stats.get("volume_24h", 0),
                high_24h=stats.get("high_24h", 0),
                low_24h=stats.get("low_24h", 0)
            )

            log.info(f"Fetched data for {pair}, current price: ${self.current_price:.2f}")

        except Exception as e:
            log.error(f"Failed to fetch market data: {e}")
            raise

    def update_predictions(self) -> None:
        """Update HMM regime predictions."""
        if not hasattr(self, 'current_data'):
            log.warning("No market data available for prediction")
            return

        try:
            # Train the model if not already trained
            if not self.regime_predictor.hmm.is_trained:
                log.info("Training HMM model on fetched data...")
                self.regime_predictor.train(self.current_data, n_iterations=100)
                log.info("HMM model training complete")

            # Predict regimes
            prediction = self.regime_predictor.predict(
                self.current_data,
                horizon_days=7
            )

            self.last_prediction = {
                "current_regime": prediction.current_regime,
                "probabilities": prediction.current_regime_probabilities,
                "scenarios": [
                    {
                        "name": s.scenario_name,
                        "probability": s.probability,
                        "direction": s.expected_direction
                    }
                    for s in prediction.predicted_scenarios
                ],
                "confidence": self.regime_predictor.get_confidence(self.current_data),
                "timestamp": datetime.now()
            }

            # Update state manager with predictions
            self.state_manager.update_hmm_predictions(
                regime=prediction.current_regime,
                probabilities=prediction.current_regime_probabilities,
                scenarios=self.last_prediction["scenarios"],
                confidence=self.last_prediction["confidence"]
            )

            log.info(
                f"Regime: {prediction.current_regime}, "
                f"Confidence: {self.last_prediction['confidence']:.2f}"
            )

        except Exception as e:
            log.error(f"Failed to update predictions: {e}")

    def generate_signal(self) -> None:
        """Generate trading signal based on predictions."""
        if not hasattr(self, 'current_data') or not hasattr(self, 'current_price'):
            log.warning("Missing data for signal generation")
            return

        try:
            signal = self.strategy.generate_signal(
                self.current_data,
                current_price=self.current_price,
                portfolio_value=10000  # Placeholder - should get from account
            )

            self.last_signal = {
                "type": signal.signal_type,
                "confidence": signal.confidence,
                "size_pct": signal.suggested_size_pct,
                "stop_loss": signal.stop_loss,
                "take_profit": signal.take_profit,
                "reasoning": signal.reasoning,
                "timestamp": datetime.now()
            }

            # Update state manager with signal
            self.state_manager.add_signal(
                signal_type=signal.signal_type,
                confidence=signal.confidence,
                pair=self.config.trading.trading_pair,
                reasoning=signal.reasoning
            )

            log.info(f"Signal: {signal.signal_type} (confidence: {signal.confidence:.2f})")

        except Exception as e:
            log.error(f"Failed to generate signal: {e}")

    def execute_trade(self) -> bool:
        """
        Execute trade if conditions are met.

        Returns:
            True if trade was executed, False otherwise
        """
        if self.last_signal is None:
            return False

        # Check if signal is actionable
        if self.last_signal["type"] == "hold":
            log.info("No trade - holding")
            return False

        # Check risk limits
        can_trade, reason = self.risk_manager.can_trade()
        if not can_trade:
            log.warning(f"Trading blocked: {reason}")
            return False

        # Check if signal meets confidence threshold
        if self.last_signal["confidence"] < 0.6:
            log.info(f"Signal confidence too low: {self.last_signal['confidence']:.2f}")
            return False

        # Execute the trade
        if self.paper_trader:
            try:
                result = self.paper_trader.execute_signal(
                    signal=self.last_signal,
                    current_price=self.current_price
                )

                if result:
                    log.info(f"Trade executed successfully")
                    return True

            except Exception as e:
                log.error(f"Trade execution failed: {e}")

        return False

    def load_config_from_state(self) -> None:
        """Load configuration from state file (updated via UI)."""
        try:
            state = self.state_manager.get_state()
            config = state.get("config", {})
            bot_status = state.get("bot_status", {})

            # Update trading pair
            if config.get("trading_pair"):
                self.config.trading.trading_pair = config["trading_pair"]

            # Update trading mode (paper/live)
            if config.get("mode"):
                new_mode = config["mode"]
                if new_mode == "live" and self.config.trading.paper_trading:
                    log.warning("Switching to LIVE trading mode. REAL money will be used!")
                elif new_mode == "paper" and not self.config.trading.paper_trading:
                    log.info("Switching to PAPER trading mode. Using simulated money.")
                self.config.trading.paper_trading = (new_mode == "paper")

            # Reinitialize clients with new mode if needed
            initial_balance = self.config.trading.paper_initial_balance
            self.kraken_client = KrakenClient(
                paper_mode=self.config.trading.paper_trading,
                initial_balance=initial_balance
            )
            self.data_manager = DataManager(self.kraken_client)
            self.paper_trader = PaperTrader(initial_balance=initial_balance) if self.config.trading.paper_trading else None

            # Update trading hours in scheduler
            trading_hours = config.get("trading_hours", {})
            self.scheduler.is_enabled = trading_hours.get("enabled", False)
            self.scheduler.start_hour = trading_hours.get("start_hour", 8)
            self.scheduler.end_hour = trading_hours.get("end_hour", 17)
            self.scheduler.timezone = trading_hours.get("timezone", "EST")

            # Update risk manager config
            if config.get("weekly_drawdown_limit_pct"):
                self.config.risk.weekly_drawdown_limit_pct = config["weekly_drawdown_limit_pct"]
            if config.get("max_drawdown_halt_pct"):
                self.config.risk.max_drawdown_halt_pct = config["max_drawdown_halt_pct"]
            if config.get("max_position_size_usd"):
                self.config.risk.max_position_size_usd = config["max_position_size_usd"]

            log.debug("Configuration loaded from state")
        except Exception as e:
            log.warning(f"Failed to load config from state: {e}")

    def run_cycle(self) -> None:
        """Run one complete bot cycle."""
        try:
            log.debug("Starting bot cycle...")

            # Load latest config from state (may have been updated via UI)
            self.load_config_from_state()

            # Check if trading is enabled
            if not self.config.trading.trading_enabled:
                log.info("Trading disabled via configuration. Skipping cycle.")
                return

            # Check trading hours
            can_trade, reason = self.scheduler.can_trade()
            if not can_trade:
                log.info(f"Trading paused: {reason}")
                # Still update market data but don't trade
                try:
                    self.fetch_market_data()
                    self.update_predictions()
                except Exception as e:
                    log.error(f"Failed to update data: {e}")
                return

            # Step 1: Fetch market data
            self.fetch_market_data()

            # Step 2: Update predictions
            self.update_predictions()

            # Step 3: Generate signal
            self.generate_signal()

            # Step 4: Execute trade if conditions met
            if self.last_signal and self.last_signal["type"] != "hold":
                self.execute_trade()

            log.debug("Bot cycle complete")

        except Exception as e:
            log.error(f"Bot cycle failed: {e}")

    def start(self) -> None:
        """Start the main trading loop."""
        log.info("Starting trading bot...")
        self.is_running = True
        self.state_manager.set_bot_running(True)
        self.state_manager.set_bot_state("running")

        try:
            while self.is_running:
                self.run_cycle()
                time.sleep(self.config.trading.data_interval)

        except KeyboardInterrupt:
            log.info("Bot stopped by user")
            self.is_running = False
            self.state_manager.set_bot_running(False)

        except Exception as e:
            log.error(f"Bot error: {e}")
            self.is_running = False
            self.state_manager.set_bot_running(False)
            raise

    def stop(self) -> None:
        """Stop the trading bot."""
        log.info("Stopping trading bot...")
        self.is_running = False
        self.state_manager.set_bot_running(False)
        self.state_manager.set_bot_state("stopped")


def main():
    """Main entry point for the trading bot."""
    # Initialize bot
    bot = TradingBot()
    bot.initialize()

    # Start trading loop
    bot.start()


if __name__ == "__main__":
    main()
