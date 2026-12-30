"""Freqtrade integration boundary for M81."""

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
]
