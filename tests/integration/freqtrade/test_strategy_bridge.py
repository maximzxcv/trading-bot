"""Docker integration tests for the M81 Freqtrade Strategy Bridge."""

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
import unittest

import pandas as pd

from freqtrade.data.dataprovider import DataProvider
from freqtrade.enums import CandleType, RunMode, TradingMode
from freqtrade.resolvers.strategy_resolver import StrategyResolver
from freqtrade.strategy import IStrategy, informative

from m81.integrations.freqtrade import M81StrategyBridge, load_swing_config
from user_data.strategies.M81Strategy import M81Strategy


UTC = timezone.utc
PAIR = "BTC/GBP"
USER_DATA_DIR = Path(__file__).resolve().parents[3] / "user_data"


def make_frame(
    *,
    start: datetime,
    timeframe_minutes: int,
    highs: list[float],
    lows: list[float],
) -> pd.DataFrame:
    rows = []
    for index, (high, low) in enumerate(zip(highs, lows, strict=True)):
        rows.append(
            {
                "date": pd.Timestamp(start)
                + pd.Timedelta(minutes=timeframe_minutes * index),
                "open": low + 1.0,
                "high": high,
                "low": low,
                "close": low + 2.0,
                "volume": 1.0,
            }
        )
    return pd.DataFrame(rows)


def make_strategy_config(strategy_name="M81Strategy"):
    return {
        "strategy": strategy_name,
        "user_data_dir": USER_DATA_DIR,
        "timeframe": "15m",
        "runmode": RunMode.BACKTEST,
        "candle_type_def": CandleType.SPOT,
        "trading_mode": TradingMode.SPOT,
        "stake_currency": "GBP",
        "exchange": {
            "name": "kraken",
            "pair_whitelist": [PAIR],
        },
    }


class M81InformativeIntegrationStrategy(M81Strategy):
    """Test-only strategy fixture: the actual production HTF is not selected yet."""

    timeframe = "15m"

    @informative("1h", cache=False)
    def populate_indicators_1h(self, dataframe, metadata):
        return self.analyze_informative_dataframe(
            dataframe,
            metadata,
            timeframe="1h",
        )


class TestM81StrategyBridgeIntegration(unittest.TestCase):
    def test_strategy_is_discoverable_by_freqtrade_strategy_resolver(self):
        self.assertTrue(issubclass(M81Strategy, IStrategy))
        strategy = StrategyResolver.load_strategy(make_strategy_config())
        # The resolver may load the same source file under its own module name.
        self.assertEqual(strategy.__class__.__name__, "M81Strategy")
        self.assertIsInstance(strategy, IStrategy)
        self.assertEqual(strategy.timeframe, "15m")

    def test_bot_start_loads_tracked_m81_config_and_initializes_bridge(self):
        config = load_swing_config(USER_DATA_DIR)
        self.assertEqual(config.algorithm, "fractal_pivot")

        strategy = StrategyResolver.load_strategy(make_strategy_config())
        strategy.bot_start()
        self.assertIsInstance(strategy._m81_bridge, M81StrategyBridge)

    def test_main_dataframe_is_analyzed_without_data_provider_reread(self):
        strategy = StrategyResolver.load_strategy(make_strategy_config())
        strategy.bot_start()

        frame = make_frame(
            start=datetime(2026, 12, 30, 10, 0, tzinfo=UTC),
            timeframe_minutes=15,
            highs=[100, 101, 105, 103, 104],
            lows=[95, 96, 97, 96, 98],
        )
        result = strategy.populate_indicators(frame, {"pair": PAIR})

        self.assertFalse(result.loc[2, "m81_swing_high"])
        self.assertTrue(result.loc[4, "m81_swing_high"])
        self.assertEqual(result.loc[4, "m81_swing_high_price"], 105.0)
        # populate_indicators consumes the provided DataFrame; it does not need dp.
        self.assertFalse(hasattr(strategy, "dp"))

    def test_entry_and_exit_signals_remain_disabled(self):
        strategy = StrategyResolver.load_strategy(make_strategy_config())
        frame = make_frame(
            start=datetime(2026, 12, 30, 10, 0, tzinfo=UTC),
            timeframe_minutes=15,
            highs=[100, 101, 105, 103, 104],
            lows=[95, 96, 97, 96, 98],
        )
        entries = strategy.populate_entry_trend(frame, {"pair": PAIR})
        exits = strategy.populate_exit_trend(frame, {"pair": PAIR})
        self.assertTrue(entries["enter_long"].eq(0).all())
        self.assertTrue(exits["exit_long"].eq(0).all())

    def test_real_informative_decorator_merges_only_after_htf_confirmation(self):
        config = make_strategy_config()
        strategy = M81InformativeIntegrationStrategy(config)
        strategy.bot_start()

        provider = DataProvider(config=config, exchange=None)
        strategy.dp = provider

        htf = make_frame(
            start=datetime(2026, 12, 30, 8, 0, tzinfo=UTC),
            timeframe_minutes=60,
            highs=[100, 101, 105, 103, 104],
            lows=[95, 96, 97, 96, 98],
        )
        main_dates = pd.date_range(
            start="2026-12-30T10:00:00Z",
            end="2026-12-30T13:00:00Z",
            freq="15min",
        )
        main = pd.DataFrame(
            {
                "date": main_dates,
                "open": [100.0] * len(main_dates),
                "high": [102.0] * len(main_dates),
                "low": [99.0] * len(main_dates),
                "close": [101.0] * len(main_dates),
                "volume": [1.0] * len(main_dates),
            }
        )

        with (
            patch.object(provider, "market", return_value={"base": "BTC", "quote": "GBP"}),
            patch.object(provider, "get_pair_dataframe", return_value=htf) as get_pair_dataframe,
        ):
            result = strategy.advise_indicators(main, {"pair": PAIR})

        get_pair_dataframe.assert_called_once_with(PAIR, "1h", CandleType.SPOT)
        self.assertIn("m81_swing_high_1h", result.columns)
        self.assertFalse(bool(result.loc[result["date"] < pd.Timestamp("2026-12-30T12:45:00Z"), "m81_swing_high_1h"].fillna(False).any()))
        confirmed_rows = result.loc[
            result["date"] == pd.Timestamp("2026-12-30T12:45:00Z"),
            "m81_swing_high_1h",
        ]
        self.assertEqual(len(confirmed_rows), 1)
        self.assertTrue(bool(confirmed_rows.iloc[0]))
        self.assertEqual(
            result.loc[
                result["date"] == pd.Timestamp("2026-12-30T12:45:00Z"),
                "m81_swing_high_price_1h",
            ].iloc[0],
            105.0,
        )


if __name__ == "__main__":
    unittest.main()
