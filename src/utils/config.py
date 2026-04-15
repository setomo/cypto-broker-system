"""Configuration management for the trading bot."""

import os
from pathlib import Path
from typing import Optional
from pydantic import BaseModel, Field
from dotenv import load_dotenv

# Load environment variables
load_dotenv()


class RiskConfig(BaseModel):
    """Risk management configuration."""
    max_position_size_usd: float = Field(default=10000, description="Maximum position size in USD")
    max_risk_per_trade_pct: float = Field(default=1.0, description="Maximum risk per trade as percentage")
    weekly_drawdown_limit_pct: float = Field(default=5.0, description="Weekly drawdown limit percentage")
    max_drawdown_halt_pct: float = Field(default=10.0, description="Max drawdown from peak to halt trading")


class TradingConfig(BaseModel):
    """Trading configuration."""
    trading_pair: str = Field(default="BTCUSD", description="Trading pair to trade")
    data_interval: int = Field(default=60, description="Data refresh interval in seconds")
    hmm_retrain_interval_hours: int = Field(default=24, description="HMM model retrain interval")
    paper_trading: bool = Field(default=True, description="Enable paper trading mode")
    paper_initial_balance: float = Field(default=10000.0, description="Initial balance for paper trading")
    trading_enabled: bool = Field(default=True, description="Enable/disable trading")
    mode: str = Field(default="paper", description="Trading mode: paper or live")

    class Config:
        extra = "ignore"


class KrakenConfig(BaseModel):
    """Kraken API configuration."""
    api_key: Optional[str] = Field(default=None, description="Kraken API key")
    api_secret: Optional[str] = Field(default=None, description="Kraken API secret")
    mcp_enabled: bool = Field(default=True, description="Enable MCP server integration")


class AppConfig(BaseModel):
    """Main application configuration."""
    risk: RiskConfig = Field(default_factory=RiskConfig)
    trading: TradingConfig = Field(default_factory=TradingConfig)
    kraken: KrakenConfig = Field(default_factory=KrakenConfig)

    @classmethod
    def from_env(cls) -> "AppConfig":
        """Load configuration from environment variables."""
        return cls(
            risk=RiskConfig(
                max_position_size_usd=float(os.getenv("MAX_POSITION_SIZE_USD", 10000)),
                max_risk_per_trade_pct=float(os.getenv("MAX_RISK_PER_TRADE_PCT", 1.0)),
                weekly_drawdown_limit_pct=float(os.getenv("WEEKLY_DRAWDOWN_LIMIT_PCT", 5.0)),
                max_drawdown_halt_pct=float(os.getenv("MAX_DRAWDOWN_HALT_PCT", 10.0)),
            ),
            trading=TradingConfig(
                trading_pair=os.getenv("TRADING_PAIR", "BTCUSD"),
                data_interval=int(os.getenv("DATA_INTERVAL", 60)),
                hmm_retrain_interval_hours=int(os.getenv("HMM_RETRAIN_INTERVAL_HOURS", 24)),
                paper_trading=os.getenv("KRAKEN_PAPER_ENABLED", "true").lower() == "true",
                paper_initial_balance=float(os.getenv("PAPER_INITIAL_BALANCE", 10000.0)),
                trading_enabled=os.getenv("TRADING_ENABLED", "true").lower() == "true",
                mode=os.getenv("TRADING_MODE", "paper"),
            ),
            kraken=KrakenConfig(
                api_key=os.getenv("KRAKEN_API_KEY"),
                api_secret=os.getenv("KRAKEN_API_SECRET"),
            )
        )


# Global config instance
_config: Optional[AppConfig] = None


def get_config() -> AppConfig:
    """Get the global configuration instance."""
    global _config
    if _config is None:
        _config = AppConfig.from_env()
    return _config


def reload_config() -> AppConfig:
    """Reload configuration from environment."""
    global _config
    _config = AppConfig.from_env()
    return _config
