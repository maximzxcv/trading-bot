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
]
