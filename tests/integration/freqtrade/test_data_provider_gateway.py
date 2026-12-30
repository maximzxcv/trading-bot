"""Integration smoke tests using the real Freqtrade DataProvider class.

The DataProvider public API and runmode routing are real. Only the lowest
OHLCV retrieval boundary is stubbed, so no exchange, credentials, or network
connection is needed.
"""

from datetime import datetime, timezone
from unittest.mock import patch
import unittest

import pandas as pd

from freqtrade.data.dataprovider import DataProvider
from freqtrade.enums import CandleType, RunMode

from m81.integrations.freqtrade import (
    CandleDataMode,
    FreqtradeDataProviderGateway,
)


UTC = timezone.utc
PAIR = "BTC/GBP"
TIMEFRAME = "15m"
EVALUATION_TIME = datetime(2026, 12, 30, 10, 30, tzinfo=UTC)


def make_ohlcv_dataframe():
    return pd.DataFrame(
        [
            {
                "date": pd.Timestamp("2026-12-30T10:00:00Z"),
                "open": 100.0,
                "high": 102.0,
                "low": 99.0,
                "close": 101.0,
                "volume": 10.0,
            },
            {
                "date": pd.Timestamp("2026-12-30T10:15:00Z"),
                "open": 101.0,
                "high": 103.0,
                "low": 100.0,
                "close": 102.0,
                "volume": 12.0,
            },
        ]
    )


def make_data_provider(runmode):
    config = {
        "runmode": runmode,
        "timeframe": TIMEFRAME,
        "candle_type_def": CandleType.SPOT,
        "startup_candle_count": 0,
    }
    return DataProvider(config=config, exchange=None)


class TestDataProviderGatewayIntegration(unittest.TestCase):
    def test_live_and_dry_run_use_dataprovider_ohlcv_route(self):
        dataframe = make_ohlcv_dataframe()
        for runmode in (RunMode.LIVE, RunMode.DRY_RUN):
            with self.subTest(runmode=runmode):
                provider = make_data_provider(runmode)
                with patch.object(provider, "ohlcv", return_value=dataframe) as ohlcv:
                    result = FreqtradeDataProviderGateway(provider).load_candles(
                        pair=PAIR,
                        timeframe=TIMEFRAME,
                        evaluation_time=EVALUATION_TIME,
                    )

                ohlcv.assert_called_once_with(
                    pair=PAIR,
                    timeframe=TIMEFRAME,
                    candle_type="spot",
                )
                self.assertEqual(
                    result.series.pair,
                    PAIR,
                )
                self.assertEqual(len(result.series.candles), 2)
                self.assertEqual(
                    result.diagnostics.excluded_incomplete_rows,
                    0,
                )

    def test_backtest_and_hyperopt_use_historical_dataprovider_route(self):
        dataframe = make_ohlcv_dataframe()
        for runmode in (RunMode.BACKTEST, RunMode.HYPEROPT):
            with self.subTest(runmode=runmode):
                provider = make_data_provider(runmode)
                with patch.object(
                    provider, "historic_ohlcv", return_value=dataframe
                ) as historic_ohlcv:
                    result = FreqtradeDataProviderGateway(provider).load_candles(
                        pair=PAIR,
                        timeframe=TIMEFRAME,
                        evaluation_time=EVALUATION_TIME,
                    )

                historic_ohlcv.assert_called_once_with(
                    pair=PAIR,
                    timeframe=TIMEFRAME,
                    candle_type="spot",
                )
                self.assertEqual(len(result.series.candles), 2)
                self.assertEqual(
                    result.diagnostics.excluded_incomplete_rows,
                    0,
                )

    def test_live_gateway_excludes_the_current_incomplete_candle(self):
        dataframe = make_ohlcv_dataframe()
        provider = make_data_provider(RunMode.LIVE)

        with patch.object(provider, "ohlcv", return_value=dataframe):
            result = FreqtradeDataProviderGateway(provider).load_candles(
                pair=PAIR,
                timeframe=TIMEFRAME,
                evaluation_time=datetime(2026, 12, 30, 10, 15, tzinfo=UTC),
            )

        self.assertEqual(len(result.series.candles), 1)
        self.assertEqual(result.series.candles[0].open_time.isoformat(), "2026-12-30T10:00:00+00:00")
        self.assertEqual(result.diagnostics.excluded_incomplete_rows, 1)

    def test_gateway_output_is_compatible_with_real_swing_detector(self):
        from m81.smc.swing.config import SwingConfig
        from m81.smc.swing.detector import SwingDetector
        from m81.domain.smc.swing_event import SwingType

        dataframe = pd.DataFrame(
            [
                {"date": pd.Timestamp("2026-12-30T10:00:00Z"), "open": 98.0, "high": 100.0, "low": 97.0, "close": 99.0, "volume": 1.0},
                {"date": pd.Timestamp("2026-12-30T10:15:00Z"), "open": 99.0, "high": 101.0, "low": 98.0, "close": 100.0, "volume": 1.0},
                {"date": pd.Timestamp("2026-12-30T10:30:00Z"), "open": 100.0, "high": 105.0, "low": 99.0, "close": 103.0, "volume": 1.0},
                {"date": pd.Timestamp("2026-12-30T10:45:00Z"), "open": 103.0, "high": 104.0, "low": 100.0, "close": 102.0, "volume": 1.0},
                {"date": pd.Timestamp("2026-12-30T11:00:00Z"), "open": 102.0, "high": 103.0, "low": 101.0, "close": 102.0, "volume": 1.0},
            ]
        )
        provider = make_data_provider(RunMode.BACKTEST)
        with patch.object(provider, "historic_ohlcv", return_value=dataframe):
            result = FreqtradeDataProviderGateway(provider).load_candles(
                pair=PAIR,
                timeframe=TIMEFRAME,
                evaluation_time=datetime(2026, 12, 30, 11, 15, tzinfo=UTC),
            )

        swings = SwingDetector().calculate(result.series, SwingConfig())
        self.assertEqual(len(swings.events), 1)
        self.assertIs(swings.events[0].type, SwingType.SWING_HIGH)


if __name__ == "__main__":
    unittest.main()
