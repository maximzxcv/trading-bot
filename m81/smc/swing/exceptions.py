"""Swing Detector application exceptions."""

from m81.domain.exceptions import (
    ConflictingCandleError,
    InvalidCandleError,
    InvalidCandleSeriesError,
)


class SwingDetectorError(Exception):
    """Base exception for Swing Detector failures."""


class InvalidConfigurationError(SwingDetectorError, ValueError):
    """Swing Detector configuration is invalid."""


class UnsupportedTimeframeError(SwingDetectorError, ValueError):
    """The timeframe is not supported by the core parser."""


class InvalidIncrementalStateError(SwingDetectorError, ValueError):
    """Incremental state is incompatible with the requested update."""


class HistoricalCorrectionRequiredError(SwingDetectorError, ValueError):
    """An already processed candle changed and reconciliation is required."""


__all__ = [
    "SwingDetectorError", "InvalidConfigurationError", "UnsupportedTimeframeError",
    "InvalidIncrementalStateError", "HistoricalCorrectionRequiredError",
    "InvalidCandleError", "InvalidCandleSeriesError", "ConflictingCandleError",
]
