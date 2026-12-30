"""Exchange-independent candle domain models."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Sequence

from m81.domain.exceptions import (
    ConflictingCandleError,
    InvalidCandleError,
    InvalidCandleSeriesError,
)


def _normalize_utc(value: datetime, field_name: str) -> datetime:
    if not isinstance(value, datetime):
        raise InvalidCandleError(f"{field_name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise InvalidCandleError(f"{field_name} must be timezone-aware")
    if value.utcoffset() != timedelta(0):
        raise InvalidCandleError(f"{field_name} must be expressed in UTC")
    return value.astimezone(timezone.utc)


def _validate_decimal(value: Decimal, field_name: str) -> None:
    if not isinstance(value, Decimal):
        raise InvalidCandleError(f"{field_name} must be Decimal")
    if not value.is_finite():
        raise InvalidCandleError(f"{field_name} must be finite")


@dataclass(frozen=True, slots=True)
class Candle:
    """One OHLCV candle. Pair and timeframe belong to CandleSeries."""

    open_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    is_synthetic: bool

    def __post_init__(self) -> None:
        object.__setattr__(self, "open_time", _normalize_utc(self.open_time, "open_time"))
        for name in ("open", "high", "low", "close", "volume"):
            _validate_decimal(getattr(self, name), name)
        if any(getattr(self, name) <= 0 for name in ("open", "high", "low", "close")):
            raise InvalidCandleError("OHLC prices must be greater than zero")
        if self.volume < 0:
            raise InvalidCandleError("volume must be non-negative")
        if self.high < max(self.open, self.close, self.low):
            raise InvalidCandleError("high must be >= open, close, and low")
        if self.low > min(self.open, self.close, self.high):
            raise InvalidCandleError("low must be <= open, close, and high")
        if type(self.is_synthetic) is not bool:
            raise InvalidCandleError("is_synthetic must be a boolean")


@dataclass(frozen=True, slots=True)
class CandleSeries:
    """Ordered candles for exactly one trading pair and timeframe."""

    pair: str
    timeframe: str
    candles: Sequence[Candle]

    def __post_init__(self) -> None:
        if not isinstance(self.pair, str) or not self.pair.strip():
            raise InvalidCandleSeriesError("pair must be a non-empty string")
        if not isinstance(self.timeframe, str) or not self.timeframe.strip():
            raise InvalidCandleSeriesError("timeframe must be a non-empty string")
        try:
            values = tuple(self.candles)
        except TypeError as exc:
            raise InvalidCandleSeriesError("candles must be a sequence") from exc
        if any(not isinstance(candle, Candle) for candle in values):
            raise InvalidCandleSeriesError("candles must contain Candle objects")
        previous_time = None
        for candle in values:
            if previous_time is not None:
                if candle.open_time == previous_time:
                    raise ConflictingCandleError(
                        f"duplicate candle open_time: {candle.open_time.isoformat()}"
                    )
                if candle.open_time < previous_time:
                    raise InvalidCandleSeriesError("candles must be ordered by open_time")
            previous_time = candle.open_time
        object.__setattr__(self, "candles", values)
