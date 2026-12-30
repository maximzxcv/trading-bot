"""Convert Freqtrade OHLCV DataFrames into exchange-independent M81 models.

This module deliberately does not access Freqtrade's DataProvider. The caller
owns data retrieval and passes one pair/timeframe DataFrame to this adapter.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Any

from m81.domain.exceptions import InvalidCandleError
from m81.domain.market_data.candle import Candle, CandleSeries
from m81.smc.swing.exceptions import UnsupportedTimeframeError
from m81.smc.swing.timeframes import timeframe_to_timedelta

from .diagnostics import CandleAdapterDiagnostics
from .exceptions import (
    ConflictingCandleError,
    EmptyMarketDataError,
    InvalidAdapterModeError,
    InvalidDataFrameError,
    InvalidMarketDataValueError,
    InvalidTimestampError,
    MissingDataColumnError,
)

_REQUIRED_COLUMNS = ("date", "open", "high", "low", "close", "volume")
_UTC = timezone.utc
_UNIX_EPOCH = datetime(1970, 1, 1, tzinfo=_UTC)
_MONDAY_EPOCH = datetime(1970, 1, 5, tzinfo=_UTC)


class CandleDataMode(str, Enum):
    """Controls whether the input represents live or historical candles."""

    LIVE = "LIVE"
    HISTORICAL = "HISTORICAL"


@dataclass(frozen=True, slots=True)
class CandleAdapterResult:
    """Converted domain series and diagnostics for one adapter invocation."""

    series: CandleSeries
    diagnostics: CandleAdapterDiagnostics


class FreqtradeCandleAdapter:
    """Stateless converter for Freqtrade-shaped OHLCV DataFrames."""

    def convert(
        self,
        dataframe: Any,
        *,
        pair: str,
        timeframe: str,
        mode: CandleDataMode,
        as_of: datetime | None = None,
    ) -> CandleAdapterResult:
        """Convert one pair/timeframe DataFrame into a CandleSeries.

        LIVE mode requires a UTC-aware as_of and includes only candles
        whose close time is at or before it. HISTORICAL mode includes all
        closed historical rows unless an optional point-in-time as_of is
        supplied.
        """
        if not isinstance(mode, CandleDataMode):
            raise InvalidAdapterModeError("mode must be a CandleDataMode value")
        cutoff = self._parse_as_of(as_of, required=mode is CandleDataMode.LIVE)
        duration = timeframe_to_timedelta(timeframe)
        self._validate_dataframe(dataframe)

        input_rows = len(dataframe)
        if input_rows == 0:
            raise EmptyMarketDataError("input DataFrame contains no rows")

        selected = dataframe.loc[:, list(_REQUIRED_COLUMNS)]
        timestamped_rows: list[tuple[datetime, tuple[Any, ...]]] = []
        for row_number, row in enumerate(selected.itertuples(index=False, name=None)):
            open_time = self._parse_timestamp(row[0], row_number)
            self._validate_time_alignment(open_time, timeframe, duration, row_number)
            timestamped_rows.append((open_time, row[1:]))

        timestamped_rows.sort(key=lambda item: item[0])
        excluded_incomplete = 0
        parsed_rows: list[tuple[datetime, tuple[Decimal, ...]]] = []
        for open_time, raw_values in timestamped_rows:
            close_time = open_time + duration
            if cutoff is not None and close_time > cutoff:
                excluded_incomplete += 1
                continue
            values = tuple(
                self._parse_decimal(value, field, open_time)
                for field, value in zip(_REQUIRED_COLUMNS[1:], raw_values, strict=True)
            )
            self._validate_ohlcv(values, open_time)
            parsed_rows.append((open_time, values))

        if not parsed_rows:
            raise EmptyMarketDataError(
                "no closed market-data rows remain after validation and time filtering"
            )

        unique_rows: list[tuple[datetime, tuple[Decimal, ...]]] = []
        deduplicated_rows = 0
        for open_time, values in parsed_rows:
            if unique_rows and open_time == unique_rows[-1][0]:
                if values != unique_rows[-1][1]:
                    raise ConflictingCandleError(
                        f"conflicting OHLCV rows share timestamp {open_time.isoformat()}"
                    )
                deduplicated_rows += 1
                continue
            unique_rows.append((open_time, values))

        warnings: list[str] = []
        candles: list[Candle] = []
        synthetic_rows = 0
        ambiguous_synthetic_rows = 0
        gap_count = 0
        previous_close: Decimal | None = None
        previous_open_time: datetime | None = None

        for open_time, values in unique_rows:
            open_price, high, low, close, volume = values
            if previous_open_time is not None and open_time - previous_open_time > duration:
                gap_count += 1
                warnings.append(
                    f"time gap before {open_time.isoformat()} ({timeframe})"
                )

            is_flat_zero_volume = (
                volume == 0
                and open_price == high == low == close
            )
            is_synthetic = False
            if is_flat_zero_volume:
                if previous_close is None:
                    is_synthetic = True
                    ambiguous_synthetic_rows += 1
                    warnings.append(
                        "first flat zero-volume candle classified as synthetic "
                        f"without previous-close context at {open_time.isoformat()}"
                    )
                elif close == previous_close:
                    is_synthetic = True
                    warnings.append(
                        f"fill-up candle heuristic matched at {open_time.isoformat()}"
                    )

            if is_synthetic:
                synthetic_rows += 1

            try:
                candle = Candle(
                    open_time=open_time,
                    open=open_price,
                    high=high,
                    low=low,
                    close=close,
                    volume=volume,
                    is_synthetic=is_synthetic,
                )
            except InvalidCandleError as exc:
                raise InvalidMarketDataValueError(
                    f"invalid OHLCV at {open_time.isoformat()}: {exc}"
                ) from exc
            candles.append(candle)
            previous_close = close
            previous_open_time = open_time

        series = CandleSeries(pair=pair, timeframe=timeframe, candles=tuple(candles))
        diagnostics = CandleAdapterDiagnostics(
            input_rows=input_rows,
            output_rows=len(candles),
            excluded_incomplete_rows=excluded_incomplete,
            deduplicated_rows=deduplicated_rows,
            synthetic_rows=synthetic_rows,
            ambiguous_synthetic_rows=ambiguous_synthetic_rows,
            gap_count=gap_count,
            warnings=tuple(warnings),
        )
        return CandleAdapterResult(series=series, diagnostics=diagnostics)

    @staticmethod
    def _validate_dataframe(dataframe: Any) -> None:
        if (
            dataframe is None
            or not hasattr(dataframe, "columns")
            or not hasattr(dataframe, "loc")
            or not hasattr(dataframe, "itertuples")
        ):
            raise InvalidDataFrameError(
                "dataframe must provide pandas DataFrame columns, loc, and itertuples"
            )
        columns = list(dataframe.columns)
        missing = [column for column in _REQUIRED_COLUMNS if column not in columns]
        if missing:
            raise MissingDataColumnError(
                "missing required Freqtrade columns: " + ", ".join(missing)
            )
        duplicated = [column for column in _REQUIRED_COLUMNS if columns.count(column) > 1]
        if duplicated:
            raise MissingDataColumnError(
                "required Freqtrade columns must be unique: " + ", ".join(duplicated)
            )

    @staticmethod
    def _parse_as_of(value: datetime | None, *, required: bool) -> datetime | None:
        if value is None:
            if required:
                raise InvalidAdapterModeError("as_of is required in LIVE mode")
            return None
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise InvalidAdapterModeError("as_of must be a timezone-aware UTC datetime")
        if value.utcoffset() != timedelta(0):
            raise InvalidAdapterModeError("as_of must be expressed in UTC")
        return value.astimezone(_UTC)

    @staticmethod
    def _parse_timestamp(value: Any, row_number: int) -> datetime:
        if not isinstance(value, datetime):
            converter = getattr(value, "to_pydatetime", None)
            if callable(converter):
                value = converter()
        if not isinstance(value, datetime):
            raise InvalidTimestampError(
                f"date at input row {row_number} must be a datetime value"
            )
        if value.tzinfo is None or value.utcoffset() is None:
            raise InvalidTimestampError(
                f"date at input row {row_number} must be timezone-aware"
            )
        return value.astimezone(_UTC)

    @staticmethod
    def _validate_time_alignment(
        open_time: datetime,
        timeframe: str,
        duration: timedelta,
        row_number: int,
    ) -> None:
        # Freqtrade weekly candles are anchored to Monday 00:00 UTC.
        anchor = _MONDAY_EPOCH if timeframe.endswith("w") else _UNIX_EPOCH
        if (open_time - anchor) % duration != timedelta(0):
            raise InvalidTimestampError(
                f"date at input row {row_number} is not aligned to timeframe {timeframe}"
            )

    @staticmethod
    def _parse_decimal(value: Any, field: str, open_time: datetime) -> Decimal:
        try:
            parsed = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise InvalidMarketDataValueError(
                f"{field} at {open_time.isoformat()} must be numeric"
            ) from exc
        if not parsed.is_finite():
            raise InvalidMarketDataValueError(
                f"{field} at {open_time.isoformat()} must be finite"
            )
        return parsed

    @staticmethod
    def _validate_ohlcv(values: tuple[Decimal, ...], open_time: datetime) -> None:
        open_price, high, low, close, volume = values
        if any(price <= 0 for price in (open_price, high, low, close)):
            raise InvalidMarketDataValueError(
                f"OHLC prices at {open_time.isoformat()} must be greater than zero"
            )
        if volume < 0:
            raise InvalidMarketDataValueError(
                f"volume at {open_time.isoformat()} must be non-negative"
            )
        if high < max(open_price, close, low):
            raise InvalidMarketDataValueError(
                f"high at {open_time.isoformat()} is below another OHLC value"
            )
        if low > min(open_price, close, high):
            raise InvalidMarketDataValueError(
                f"low at {open_time.isoformat()} is above another OHLC value"
            )


__all__ = [
    "CandleDataMode",
    "CandleAdapterResult",
    "CandleAdapterDiagnostics",
    "FreqtradeCandleAdapter",
]
