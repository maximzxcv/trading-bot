"""Validation helpers for Swing Detector inputs."""

from m81.domain.market_data.candle import CandleSeries
from m81.domain.exceptions import InvalidCandleSeriesError
from .timeframes import timeframe_to_timedelta


def validate_series(series: CandleSeries) -> None:
    if not isinstance(series, CandleSeries):
        raise InvalidCandleSeriesError("series must be a CandleSeries")
    timeframe_to_timedelta(series.timeframe)
    # Ordering and duplicate timestamps are enforced by CandleSeries.
    # Gaps and synthetic candles are valid inputs and are handled as RESET.
