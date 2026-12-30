import unittest
from decimal import Decimal
from datetime import datetime, timezone
from unittest.mock import Mock

import pandas as pd

from m81.integrations.freqtrade import (
    CandleDataMode,
    FreqtradeCandleAdapter,
    M81StrategyBridge,
)
from m81.integrations.freqtrade.candle_adapter import CandleAdapterResult
from m81.integrations.freqtrade.exceptions import (
    ConfirmationCandleNotFoundError,
)
from m81.smc.swing.config import SwingConfig
from m81.smc.swing.detector import SwingDetector


UTC = timezone.utc
BASE = datetime(2026, 12, 30, 10, 0, tzinfo=UTC)


def make_frame(*, dual=False):
    if dual:
        highs = [100, 101, 110, 105, 106]
        lows = [90, 89, 80, 85, 84]
    else:
        highs = [100, 101, 105, 103, 104]
        lows = [95, 96, 97, 96, 98]

    rows = []
    for index, (high, low) in enumerate(zip(highs, lows, strict=True)):
        open_price = low + 1
        close_price = low + 2
        rows.append(
            {
                "date": pd.Timestamp(BASE) + pd.Timedelta(minutes=15 * index),
                "open": float(open_price),
                "high": float(high),
                "low": float(low),
                "close": float(close_price),
                "volume": 1.0,
            }
        )
    return pd.DataFrame(rows)


class TestM81StrategyBridge(unittest.TestCase):
    def setUp(self):
        self.bridge = M81StrategyBridge(swing_config=SwingConfig())

    def test_projects_swing_high_onto_confirmation_row_not_pivot_row(self):
        frame = make_frame()
        result = self.bridge.analyze_dataframe(
            frame, pair="BTC/GBP", timeframe="15m"
        )

        self.assertEqual(len(result.swing_result.events), 1)
        event = result.swing_result.events[0]
        self.assertEqual(event.price, Decimal("105.0"))
        self.assertEqual(
            event.pivot_candle_open_time,
            BASE + pd.Timedelta(minutes=30),
        )
        self.assertEqual(
            event.confirmation_candle_open_time,
            BASE + pd.Timedelta(minutes=60),
        )

        output = result.dataframe
        self.assertFalse(output.loc[2, "m81_swing_high"])
        self.assertTrue(output.loc[4, "m81_swing_high"])
        self.assertEqual(output.loc[4, "m81_swing_high_price"], 105.0)
        self.assertTrue(output["m81_swing_low"].eq(False).all())

    def test_projects_swing_low_onto_confirmation_row(self):
        highs = [105, 104, 103, 102, 101]
        lows = [100, 99, 95, 98, 97]
        rows = []
        for index, (high, low) in enumerate(zip(highs, lows, strict=True)):
            rows.append(
                {
                    "date": pd.Timestamp(BASE) + pd.Timedelta(minutes=15 * index),
                    "open": float(low + 1),
                    "high": float(high),
                    "low": float(low),
                    "close": float(low + 2),
                    "volume": 1.0,
                }
            )
        frame = pd.DataFrame(rows)
        result = self.bridge.analyze_dataframe(
            frame, pair="BTC/GBP", timeframe="15m"
        )
        self.assertTrue(result.dataframe.loc[4, "m81_swing_low"])
        self.assertEqual(result.dataframe.loc[4, "m81_swing_low_price"], 95.0)

    def test_dual_swing_projects_both_flags_on_same_confirmation_row(self):
        result = self.bridge.analyze_dataframe(
            make_frame(dual=True), pair="BTC/GBP", timeframe="15m"
        )
        self.assertEqual(len(result.swing_result.events), 2)
        self.assertTrue(result.dataframe.loc[4, "m81_swing_high"])
        self.assertTrue(result.dataframe.loc[4, "m81_swing_low"])
        self.assertEqual(result.dataframe.loc[4, "m81_swing_high_price"], 110.0)
        self.assertEqual(result.dataframe.loc[4, "m81_swing_low_price"], 80.0)

    def test_always_uses_historical_batch_mode_without_as_of(self):
        adapter = Mock(wraps=FreqtradeCandleAdapter())
        bridge = M81StrategyBridge(
            swing_config=SwingConfig(),
            candle_adapter=adapter,
        )
        frame = make_frame()
        bridge.analyze_dataframe(frame, pair="ETH/GBP", timeframe="15m")
        adapter.convert.assert_called_once()
        args, kwargs = adapter.convert.call_args
        self.assertIs(args[0], frame)
        self.assertEqual(kwargs["pair"], "ETH/GBP")
        self.assertEqual(kwargs["timeframe"], "15m")
        self.assertIs(kwargs["mode"], CandleDataMode.HISTORICAL)
        self.assertIsNone(kwargs["as_of"])

    def test_input_dataframe_is_not_mutated(self):
        frame = make_frame()
        original = frame.copy(deep=True)
        result = self.bridge.analyze_dataframe(
            frame, pair="BTC/GBP", timeframe="15m"
        )
        pd.testing.assert_frame_equal(frame, original)
        self.assertIsNot(result.dataframe, frame)

    def test_preserves_adapter_diagnostics(self):
        result = self.bridge.analyze_dataframe(
            make_frame(), pair="BTC/GBP", timeframe="15m"
        )
        self.assertEqual(result.candle_diagnostics.input_rows, 5)
        self.assertEqual(result.candle_diagnostics.output_rows, 5)

    def test_insufficient_history_returns_empty_analysis_columns(self):
        frame = make_frame().iloc[:4].copy()
        result = self.bridge.analyze_dataframe(
            frame, pair="BTC/GBP", timeframe="15m"
        )
        self.assertEqual(result.swing_result.events, ())
        self.assertFalse(result.dataframe["m81_swing_high"].any())
        self.assertFalse(result.dataframe["m81_swing_low"].any())

    def test_missing_confirmation_row_raises_contextual_error(self):
        complete = make_frame()
        adapter_result = FreqtradeCandleAdapter().convert(
            complete,
            pair="BTC/GBP",
            timeframe="15m",
            mode=CandleDataMode.HISTORICAL,
        )
        adapter = Mock()
        adapter.convert.return_value = adapter_result
        bridge = M81StrategyBridge(
            swing_config=SwingConfig(),
            candle_adapter=adapter,
        )

        shortened = complete.iloc[:4].copy()
        with self.assertRaisesRegex(
            ConfirmationCandleNotFoundError,
            "pair=BTC/GBP, timeframe=15m",
        ):
            bridge.analyze_dataframe(
                shortened, pair="BTC/GBP", timeframe="15m"
            )

    def test_timezone_aware_non_utc_timestamps_are_normalized_consistently(self):
        frame = make_frame()
        frame["date"] = frame["date"].dt.tz_convert("Etc/GMT+1")
        result = self.bridge.analyze_dataframe(
            frame, pair="BTC/GBP", timeframe="15m"
        )
        self.assertTrue(result.dataframe.loc[4, "m81_swing_high"])

    def test_naive_dataframe_timestamps_are_rejected(self):
        frame = make_frame()
        frame["date"] = frame["date"].dt.tz_localize(None)
        with self.assertRaises(ValueError):
            self.bridge.analyze_dataframe(
                frame, pair="BTC/GBP", timeframe="15m"
            )

    def test_each_call_is_independent_and_does_not_reuse_prior_events(self):
        first = self.bridge.analyze_dataframe(
            make_frame(), pair="BTC/GBP", timeframe="15m"
        )
        second = self.bridge.analyze_dataframe(
            make_frame().iloc[:4], pair="ETH/GBP", timeframe="15m"
        )
        self.assertEqual(len(first.swing_result.events), 1)
        self.assertEqual(second.swing_result.events, ())
        self.assertEqual(second.dataframe["m81_swing_high"].sum(), 0)


if __name__ == "__main__":
    unittest.main()
