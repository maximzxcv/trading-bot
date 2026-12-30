"""Exceptions raised while adapting Freqtrade market data to M81."""

from m81.domain.exceptions import ConflictingCandleError
from m81.smc.swing.exceptions import UnsupportedTimeframeError


class CandleAdapterError(Exception):
    """Base exception for Freqtrade candle conversion failures."""


class InvalidDataFrameError(CandleAdapterError, TypeError):
    """The supplied object is not a supported tabular DataFrame."""


class MissingDataColumnError(CandleAdapterError, ValueError):
    """A required Freqtrade OHLCV column is missing or ambiguous."""


class InvalidTimestampError(CandleAdapterError, ValueError):
    """A candle timestamp is missing, naive, malformed, or misaligned."""


class InvalidMarketDataValueError(CandleAdapterError, ValueError):
    """An OHLCV value is non-numeric, non-finite, or violates candle rules."""


class InvalidAdapterModeError(CandleAdapterError, ValueError):
    """The conversion mode or its point-in-time argument is invalid."""


class EmptyMarketDataError(CandleAdapterError, ValueError):
    """No usable market-data rows remain after validation and filtering."""


class UnsupportedRunModeError(CandleAdapterError, ValueError):
    """The DataProvider runmode is not supported by M81."""


class InvalidEvaluationTimeError(CandleAdapterError, ValueError):
    """The point-in-time evaluation timestamp is missing or invalid."""


class DataProviderContractError(CandleAdapterError, TypeError):
    """The supplied DataProvider does not expose the expected public API."""


class MarketDataUnavailableError(CandleAdapterError, ValueError):
    """DataProvider has no OHLCV rows for the requested pair/timeframe."""


class UnsupportedCandleTypeError(CandleAdapterError, ValueError):
    """The requested Freqtrade candle type is outside the v1 Spot scope."""


class StrategyBridgeError(CandleAdapterError):
    """The Freqtrade strategy bridge could not produce a consistent analysis result."""


class ConfirmationCandleNotFoundError(StrategyBridgeError, ValueError):
    """A confirmed SMC event cannot be mapped to its confirmation candle row."""


__all__ = [
    "CandleAdapterError",
    "InvalidDataFrameError",
    "MissingDataColumnError",
    "InvalidTimestampError",
    "InvalidMarketDataValueError",
    "ConflictingCandleError",
    "UnsupportedTimeframeError",
    "InvalidAdapterModeError",
    "EmptyMarketDataError",
    "UnsupportedRunModeError",
    "InvalidEvaluationTimeError",
    "DataProviderContractError",
    "MarketDataUnavailableError",
    "UnsupportedCandleTypeError",
    "StrategyBridgeError",
    "ConfirmationCandleNotFoundError",
]
