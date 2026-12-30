"""Orchestrate Freqtrade candle conversion and M81 SMC analysis."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import isfinite
from typing import Any

from m81.domain.smc.swing_event import SwingType
from m81.smc.swing.config import SwingConfig
from m81.smc.swing.detector import SwingDetector
from m81.smc.swing.results import SwingCalculationResult

from .candle_adapter import (
    CandleAdapterDiagnostics,
    CandleDataMode,
    FreqtradeCandleAdapter,
)
from .exceptions import ConfirmationCandleNotFoundError, StrategyBridgeError


_UTC = timezone.utc


@dataclass(frozen=True, slots=True)
class M81StrategyAnalysisResult:
    """Analysis output for one Freqtrade pair/timeframe DataFrame."""

    dataframe: Any
    candle_diagnostics: CandleAdapterDiagnostics
    swing_result: SwingCalculationResult


class M81StrategyBridge:
    """Convert one closed-candle DataFrame and run the independent M81 Core."""

    def __init__(
        self,
        *,
        swing_config: SwingConfig,
        candle_adapter: FreqtradeCandleAdapter | None = None,
        swing_detector: SwingDetector | None = None,
    ) -> None:
        if not isinstance(swing_config, SwingConfig):
            raise TypeError("swing_config must be a validated SwingConfig")
        self._swing_config = swing_config
        self._candle_adapter = (
            FreqtradeCandleAdapter() if candle_adapter is None else candle_adapter
        )
        self._swing_detector = (
            SwingDetector() if swing_detector is None else swing_detector
        )

    def analyze_dataframe(
        self,
        dataframe: Any,
        *,
        pair: str,
        timeframe: str,
    ) -> M81StrategyAnalysisResult:
        """Analyze the closed-candle batch supplied by Freqtrade.

        HISTORICAL is deliberately used for this batch API in every runmode:
        the strategy DataFrame represents closed candles and has no point-in-time
        callback timestamp. Point-in-time requests belong to DataProvider Gateway.
        """
        adapter_result = self._candle_adapter.convert(
            dataframe,
            pair=pair,
            timeframe=timeframe,
            mode=CandleDataMode.HISTORICAL,
            as_of=None,
        )
        swing_result = self._swing_detector.calculate(
            adapter_result.series,
            self._swing_config,
        )
        output = self._project_events(
            dataframe,
            pair=pair,
            timeframe=timeframe,
            swing_result=swing_result,
        )
        return M81StrategyAnalysisResult(
            dataframe=output,
            candle_diagnostics=adapter_result.diagnostics,
            swing_result=swing_result,
        )

    @staticmethod
    def _project_events(
        dataframe: Any,
        *,
        pair: str,
        timeframe: str,
        swing_result: SwingCalculationResult,
    ) -> Any:
        if not callable(getattr(dataframe, "copy", None)):
            raise StrategyBridgeError("dataframe must provide copy(deep=True)")
        if "date" not in getattr(dataframe, "columns", ()):
            raise StrategyBridgeError("dataframe must contain the Freqtrade 'date' column")

        row_positions: dict[datetime, list[int]] = {}
        for position, raw_timestamp in enumerate(dataframe["date"]):
            timestamp = M81StrategyBridge._normalize_timestamp(raw_timestamp)
            row_positions.setdefault(timestamp, []).append(position)

        swing_high = [False] * len(dataframe)
        swing_low = [False] * len(dataframe)
        swing_high_price = [float("nan")] * len(dataframe)
        swing_low_price = [float("nan")] * len(dataframe)

        for event in swing_result.events:
            confirmation_time = event.confirmation_candle_open_time
            positions = row_positions.get(confirmation_time)
            if not positions:
                raise ConfirmationCandleNotFoundError(
                    "confirmed Swing event has no matching confirmation row: "
                    f"pair={pair}, timeframe={timeframe}, "
                    f"confirmation_candle_open_time={confirmation_time.isoformat()}, "
                    f"event_id={event.event_id}"
                )

            projected_price = float(event.price)
            if not isfinite(projected_price):
                raise StrategyBridgeError(
                    "Swing event price cannot be represented as a finite DataFrame float: "
                    f"pair={pair}, timeframe={timeframe}, event_id={event.event_id}"
                )

            if event.type is SwingType.SWING_HIGH:
                for position in positions:
                    swing_high[position] = True
                    swing_high_price[position] = projected_price
            elif event.type is SwingType.SWING_LOW:
                for position in positions:
                    swing_low[position] = True
                    swing_low_price[position] = projected_price
            else:
                raise StrategyBridgeError(
                    f"unsupported Swing event type: {event.type!r}"
                )

        enriched = dataframe.copy(deep=True)
        enriched["m81_swing_high"] = swing_high
        enriched["m81_swing_low"] = swing_low
        enriched["m81_swing_high_price"] = swing_high_price
        enriched["m81_swing_low_price"] = swing_low_price
        return enriched

    @staticmethod
    def _normalize_timestamp(value: Any) -> datetime:
        converter = getattr(value, "to_pydatetime", None)
        if callable(converter):
            value = converter()
        if (
            not isinstance(value, datetime)
            or value.tzinfo is None
            or value.utcoffset() is None
        ):
            raise StrategyBridgeError(
                "Freqtrade DataFrame date values must be timezone-aware datetimes"
            )
        if value.utcoffset() != timedelta(0):
            raise StrategyBridgeError(
                "Freqtrade DataFrame date values must be expressed in UTC"
            )
        return value.astimezone(_UTC)


__all__ = ["M81StrategyAnalysisResult", "M81StrategyBridge"]
