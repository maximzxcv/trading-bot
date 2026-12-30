from datetime import datetime, timedelta, timezone
from enum import Enum
from unittest.mock import Mock, sentinel
import unittest

import pandas as pd

from m81.integrations.freqtrade import (
    CandleDataMode,
    FreqtradeCandleAdapter,
    FreqtradeDataProviderGateway,
)
from m81.integrations.freqtrade.exceptions import (
    CandleAdapterError,
    DataProviderContractError,
    InvalidEvaluationTimeError,
    MarketDataUnavailableError,
    UnsupportedCandleTypeError,
    UnsupportedRunModeError,
)


UTC = timezone.utc
EVALUATION_TIME = datetime(2026, 12, 30, 10, 15, tzinfo=UTC)


class FakeRunMode(Enum):
    LIVE = "live"
    DRY_RUN = "dry_run"
    BACKTEST = "backtest"
    HYPEROPT = "hyperopt"


def make_dataframe():
    return pd.DataFrame(
        [
            {
                "date": pd.Timestamp("2026-12-30T10:00:00Z"),
                "open": 100.0,
                "high": 102.0,
                "low": 99.0,
                "close": 101.0,
                "volume": 10.0,
            }
        ]
    )


class TestFreqtradeDataProviderGateway(unittest.TestCase):
    def make_gateway(self, runmode="live", dataframe=None, adapter=None):
        provider = Mock()
        provider.runmode = runmode
        provider.get_pair_dataframe.return_value = (
            make_dataframe() if dataframe is None else dataframe
        )
        adapter = Mock() if adapter is None else adapter
        adapter.convert.return_value = sentinel.adapter_result
        gateway = FreqtradeDataProviderGateway(provider, adapter)
        return gateway, provider, adapter

    def test_live_mode_maps_to_live_and_passes_evaluation_time(self):
        gateway, provider, adapter = self.make_gateway(FakeRunMode.LIVE)

        result = gateway.load_candles(
            pair="BTC/GBP",
            timeframe="15m",
            evaluation_time=EVALUATION_TIME,
        )

        self.assertIs(result, sentinel.adapter_result)
        provider.get_pair_dataframe.assert_called_once_with(
            pair="BTC/GBP", timeframe="15m", candle_type="spot"
        )
        adapter.convert.assert_called_once_with(
            dataframe=provider.get_pair_dataframe.return_value,
            pair="BTC/GBP",
            timeframe="15m",
            mode=CandleDataMode.LIVE,
            as_of=EVALUATION_TIME,
        )

    def test_dry_run_mode_maps_to_live(self):
        gateway, _, adapter = self.make_gateway("dry_run")
        gateway.load_candles(
            pair="BTC/GBP",
            timeframe="15m",
            evaluation_time=EVALUATION_TIME,
        )
        self.assertEqual(
            adapter.convert.call_args.kwargs["mode"], CandleDataMode.LIVE
        )

    def test_backtest_mode_maps_to_historical(self):
        gateway, _, adapter = self.make_gateway(FakeRunMode.BACKTEST)
        gateway.load_candles(
            pair="BTC/GBP",
            timeframe="15m",
            evaluation_time=EVALUATION_TIME,
        )
        self.assertEqual(
            adapter.convert.call_args.kwargs["mode"], CandleDataMode.HISTORICAL
        )

    def test_hyperopt_mode_maps_to_historical(self):
        gateway, _, adapter = self.make_gateway("hyperopt")
        gateway.load_candles(
            pair="BTC/GBP",
            timeframe="15m",
            evaluation_time=EVALUATION_TIME,
        )
        self.assertEqual(
            adapter.convert.call_args.kwargs["mode"], CandleDataMode.HISTORICAL
        )

    def test_unknown_runmode_is_rejected_before_data_request(self):
        gateway, provider, adapter = self.make_gateway("plot")
        with self.assertRaises(UnsupportedRunModeError):
            gateway.load_candles(
                pair="BTC/GBP",
                timeframe="15m",
                evaluation_time=EVALUATION_TIME,
            )
        provider.get_pair_dataframe.assert_not_called()
        adapter.convert.assert_not_called()

    def test_missing_runmode_is_a_provider_contract_error(self):
        provider = Mock(spec=["get_pair_dataframe"])
        gateway = FreqtradeDataProviderGateway(provider)
        with self.assertRaises(DataProviderContractError):
            gateway.load_candles(
                pair="BTC/GBP",
                timeframe="15m",
                evaluation_time=EVALUATION_TIME,
            )
        provider.get_pair_dataframe.assert_not_called()

    def test_missing_get_pair_dataframe_is_a_provider_contract_error(self):
        provider = Mock(spec=["runmode"])
        provider.runmode = "live"
        gateway = FreqtradeDataProviderGateway(provider)
        with self.assertRaises(DataProviderContractError):
            gateway.load_candles(
                pair="BTC/GBP",
                timeframe="15m",
                evaluation_time=EVALUATION_TIME,
            )

    def test_non_dataframe_result_is_a_provider_contract_error(self):
        gateway, provider, adapter = self.make_gateway(dataframe=[1, 2, 3])
        with self.assertRaises(DataProviderContractError):
            gateway.load_candles(
                pair="BTC/GBP",
                timeframe="15m",
                evaluation_time=EVALUATION_TIME,
            )
        adapter.convert.assert_not_called()

    def test_empty_dataframe_is_market_data_unavailable(self):
        gateway, _, adapter = self.make_gateway(dataframe=make_dataframe().iloc[0:0])
        with self.assertRaises(MarketDataUnavailableError):
            gateway.load_candles(
                pair="BTC/GBP",
                timeframe="15m",
                evaluation_time=EVALUATION_TIME,
            )
        adapter.convert.assert_not_called()

    def test_evaluation_time_is_required(self):
        gateway, provider, _ = self.make_gateway()
        with self.assertRaises(InvalidEvaluationTimeError):
            gateway.load_candles(
                pair="BTC/GBP",
                timeframe="15m",
                evaluation_time=None,
            )
        provider.get_pair_dataframe.assert_not_called()

    def test_naive_evaluation_time_is_rejected(self):
        gateway, provider, _ = self.make_gateway()
        with self.assertRaises(InvalidEvaluationTimeError):
            gateway.load_candles(
                pair="BTC/GBP",
                timeframe="15m",
                evaluation_time=datetime(2026, 12, 30, 10, 15),
            )
        provider.get_pair_dataframe.assert_not_called()

    def test_non_utc_evaluation_time_is_rejected(self):
        gateway, provider, _ = self.make_gateway()
        non_utc = datetime(
            2026, 12, 30, 11, 15, tzinfo=timezone(timedelta(hours=1))
        )
        with self.assertRaises(InvalidEvaluationTimeError):
            gateway.load_candles(
                pair="BTC/GBP",
                timeframe="15m",
                evaluation_time=non_utc,
            )
        provider.get_pair_dataframe.assert_not_called()

    def test_non_spot_candle_type_is_rejected_before_provider_call(self):
        gateway, provider, _ = self.make_gateway()
        with self.assertRaises(UnsupportedCandleTypeError):
            gateway.load_candles(
                pair="BTC/GBP",
                timeframe="15m",
                evaluation_time=EVALUATION_TIME,
                candle_type="funding_rate",
            )
        provider.get_pair_dataframe.assert_not_called()

    def test_spot_candle_type_is_normalized_to_spot(self):
        gateway, provider, _ = self.make_gateway()
        gateway.load_candles(
            pair="BTC/GBP",
            timeframe="15m",
            evaluation_time=EVALUATION_TIME,
            candle_type=" SPOT ",
        )
        provider.get_pair_dataframe.assert_called_once_with(
            pair="BTC/GBP", timeframe="15m", candle_type="spot"
        )

    def test_provider_exception_is_not_swallowed_or_replaced(self):
        gateway, provider, adapter = self.make_gateway()
        failure = RuntimeError("provider unavailable")
        provider.get_pair_dataframe.side_effect = failure
        with self.assertRaises(RuntimeError) as raised:
            gateway.load_candles(
                pair="BTC/GBP",
                timeframe="15m",
                evaluation_time=EVALUATION_TIME,
            )
        self.assertIs(raised.exception, failure)
        adapter.convert.assert_not_called()

    def test_adapter_exception_is_not_swallowed_or_replaced(self):
        gateway, _, adapter = self.make_gateway()
        failure = CandleAdapterError("invalid candle series")
        adapter.convert.side_effect = failure
        with self.assertRaises(CandleAdapterError) as raised:
            gateway.load_candles(
                pair="BTC/GBP",
                timeframe="15m",
                evaluation_time=EVALUATION_TIME,
            )
        self.assertIs(raised.exception, failure)

    def test_gateway_does_not_cache_provider_results(self):
        gateway, provider, _ = self.make_gateway()
        for _ in range(2):
            gateway.load_candles(
                pair="BTC/GBP",
                timeframe="15m",
                evaluation_time=EVALUATION_TIME,
            )
        self.assertEqual(provider.get_pair_dataframe.call_count, 2)

    def test_default_adapter_converts_provider_frame(self):
        provider = Mock()
        provider.runmode = "backtest"
        provider.get_pair_dataframe.return_value = make_dataframe()
        gateway = FreqtradeDataProviderGateway(provider)

        result = gateway.load_candles(
            pair="BTC/GBP",
            timeframe="15m",
            evaluation_time=EVALUATION_TIME,
        )

        self.assertEqual(result.series.pair, "BTC/GBP")
        self.assertEqual(result.series.timeframe, "15m")
        self.assertEqual(len(result.series.candles), 1)
        self.assertFalse(result.series.candles[0].is_synthetic)
        self.assertIsInstance(result, type(FreqtradeCandleAdapter().convert(
            make_dataframe(),
            pair="BTC/GBP",
            timeframe="15m",
            mode=CandleDataMode.HISTORICAL,
            as_of=EVALUATION_TIME,
        )))


if __name__ == "__main__":
    unittest.main()
