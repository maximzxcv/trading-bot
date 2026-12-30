"""Thin Freqtrade strategy entry point for M81 analysis-only v1."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pandas import DataFrame
from freqtrade.strategy import IStrategy

from m81.integrations.freqtrade import (
    M81StrategyBridge,
    load_swing_config,
)


class M81Strategy(IStrategy):
    """Analysis-only Freqtrade strategy wrapper.

    The 15m timeframe is a scaffold default, not an approved trading-system
    timeframe. It can be overridden by Freqtrade's normal timeframe setting.
    No entry or exit rules are enabled in this integration stage.
    """

    INTERFACE_VERSION = 3

    timeframe = "15m"  # Scaffold default; finalize separately before operation.
    minimal_roi: dict[str, float] = {}
    stoploss = -0.10
    can_short = False
    use_exit_signal = False
    process_only_new_candles = True
    startup_candle_count = 0

    def bot_start(self, **kwargs: Any) -> None:
        """Load the M81 config and initialize the bridge after startup."""
        user_data_dir = self.config.get("user_data_dir")
        if user_data_dir is None:
            raise RuntimeError(
                "Freqtrade config does not contain the resolved 'user_data_dir'"
            )
        swing_config = load_swing_config(Path(user_data_dir))
        self._m81_bridge = M81StrategyBridge(swing_config=swing_config)

    def populate_indicators(
        self, dataframe: DataFrame, metadata: dict
    ) -> DataFrame:
        """Analyze the main pair/timeframe DataFrame supplied by Freqtrade."""
        pair = metadata.get("pair")
        result = self._require_bridge().analyze_dataframe(
            dataframe,
            pair=pair,
            timeframe=self.timeframe,
        )
        return result.dataframe

    def analyze_informative_dataframe(
        self,
        dataframe: DataFrame,
        metadata: dict,
        *,
        timeframe: str,
    ) -> DataFrame:
        """Analyze a raw informative DataFrame before Freqtrade merges it.

        A concrete @informative-decorated method should call this method once
        the strategy's actual higher-timeframe hierarchy has been approved.
        """
        pair = metadata.get("pair")
        result = self._require_bridge().analyze_dataframe(
            dataframe,
            pair=pair,
            timeframe=timeframe,
        )
        return result.dataframe

    def populate_entry_trend(
        self, dataframe: DataFrame, metadata: dict
    ) -> DataFrame:
        """Keep entries disabled until Strategy Engine rules are approved."""
        result = dataframe.copy(deep=True)
        result["enter_long"] = 0
        result["enter_tag"] = ""
        return result

    def populate_exit_trend(
        self, dataframe: DataFrame, metadata: dict
    ) -> DataFrame:
        """Keep signal-based exits disabled in analysis-only v1."""
        result = dataframe.copy(deep=True)
        result["exit_long"] = 0
        result["exit_tag"] = ""
        return result

    def _require_bridge(self) -> M81StrategyBridge:
        bridge = getattr(self, "_m81_bridge", None)
        if bridge is None:
            raise RuntimeError(
                "M81StrategyBridge is not initialized; Freqtrade bot_start() "
                "must complete before strategy analysis"
            )
        return bridge
