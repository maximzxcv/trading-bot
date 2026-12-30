"""Read OHLCV from Freqtrade DataProvider and adapt it for M81."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from .candle_adapter import (
    CandleAdapterResult,
    CandleDataMode,
    FreqtradeCandleAdapter,
)
from .exceptions import (
    DataProviderContractError,
    InvalidEvaluationTimeError,
    MarketDataUnavailableError,
    UnsupportedCandleTypeError,
    UnsupportedRunModeError,
)

_SUPPORTED_RUNMODES = {
    "live": CandleDataMode.LIVE,
    "dry_run": CandleDataMode.LIVE,
    "backtest": CandleDataMode.HISTORICAL,
    "hyperopt": CandleDataMode.HISTORICAL,
}
_SUPPORTED_CANDLE_TYPE = "spot"
_UTC = timezone.utc


class FreqtradeDataProviderGateway:
    """Stateless gateway over the public Freqtrade DataProvider API.

    DataProvider and adapter are injected so the gateway can be unit-tested
    without importing or constructing Freqtrade internals.
    """

    def __init__(
        self,
        data_provider: Any,
        candle_adapter: FreqtradeCandleAdapter | None = None,
    ) -> None:
        self._data_provider = data_provider
        self._candle_adapter = (
            FreqtradeCandleAdapter() if candle_adapter is None else candle_adapter
        )

    def load_candles(
        self,
        *,
        pair: str,
        timeframe: str,
        evaluation_time: datetime,
        candle_type: str = "spot",
    ) -> CandleAdapterResult:
        """Load and convert one registered pair/timeframe at a fixed time.

        The Gateway never reads the system clock, caches data, or catches
        exceptions raised by DataProvider or the Candle Adapter.
        """
        self._validate_request(pair, timeframe, candle_type)
        as_of = self._normalize_evaluation_time(evaluation_time)
        mode = self._resolve_mode()

        get_pair_dataframe = getattr(
            self._data_provider, "get_pair_dataframe", None
        )
        if not callable(get_pair_dataframe):
            raise DataProviderContractError(
                "DataProvider must expose callable get_pair_dataframe()"
            )

        dataframe = get_pair_dataframe(
            pair=pair,
            timeframe=timeframe,
            candle_type=_SUPPORTED_CANDLE_TYPE,
        )
        self._validate_dataframe_result(dataframe)

        return self._candle_adapter.convert(
            dataframe=dataframe,
            pair=pair,
            timeframe=timeframe,
            mode=mode,
            as_of=as_of,
        )

    def _resolve_mode(self) -> CandleDataMode:
        if not hasattr(self._data_provider, "runmode"):
            raise DataProviderContractError(
                "DataProvider must expose the public runmode property"
            )
        raw_mode = self._data_provider.runmode
        mode_value = getattr(raw_mode, "value", raw_mode)
        if not isinstance(mode_value, str):
            raise UnsupportedRunModeError(
                f"unsupported DataProvider runmode value: {mode_value!r}"
            )
        normalized = mode_value.strip().lower()
        try:
            return _SUPPORTED_RUNMODES[normalized]
        except KeyError as exc:
            raise UnsupportedRunModeError(
                f"unsupported DataProvider runmode: {normalized!r}"
            ) from exc

    @staticmethod
    def _validate_request(pair: str, timeframe: str, candle_type: str) -> None:
        if not isinstance(pair, str) or not pair.strip():
            raise ValueError("pair must be a non-empty string")
        if not isinstance(timeframe, str) or not timeframe.strip():
            raise ValueError("timeframe must be a non-empty string")
        if not isinstance(candle_type, str):
            raise UnsupportedCandleTypeError("candle_type must be a string")
        if candle_type.strip().lower() != _SUPPORTED_CANDLE_TYPE:
            raise UnsupportedCandleTypeError(
                f"candle_type {candle_type!r} is not supported; v1 supports Spot only"
            )

    @staticmethod
    def _normalize_evaluation_time(value: datetime) -> datetime:
        if (
            not isinstance(value, datetime)
            or value.tzinfo is None
            or value.utcoffset() is None
        ):
            raise InvalidEvaluationTimeError(
                "evaluation_time must be a timezone-aware UTC datetime"
            )
        if value.utcoffset() != timedelta(0):
            raise InvalidEvaluationTimeError(
                "evaluation_time must be expressed in UTC"
            )
        return value.astimezone(_UTC)

    @staticmethod
    def _validate_dataframe_result(dataframe: Any) -> None:
        if dataframe is None or not all(
            hasattr(dataframe, attribute)
            for attribute in ("columns", "loc", "itertuples", "empty")
        ):
            raise DataProviderContractError(
                "get_pair_dataframe() must return a pandas-compatible DataFrame"
            )
        if bool(dataframe.empty):
            raise MarketDataUnavailableError(
                "DataProvider returned an empty DataFrame for the requested pair/timeframe"
            )


__all__ = ["FreqtradeDataProviderGateway"]
