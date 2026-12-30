"""Freqtrade integration boundary for M81."""

from .data_provider_gateway import FreqtradeDataProviderGateway
from .candle_adapter import (
    CandleAdapterDiagnostics,
    CandleAdapterResult,
    CandleDataMode,
    FreqtradeCandleAdapter,
)

__all__ = [
    "CandleAdapterDiagnostics",
    "CandleAdapterResult",
    "CandleDataMode",
    "FreqtradeCandleAdapter",
    "FreqtradeDataProviderGateway",
    "M81StrategyAnalysisResult",
    "M81StrategyBridge",
    "M81ConfigurationError",
    "load_swing_config",
]

from .strategy_bridge import M81StrategyAnalysisResult, M81StrategyBridge
from .strategy_config import M81ConfigurationError, load_swing_config
