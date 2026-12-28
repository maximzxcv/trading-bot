
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

import pandas as pd

from user_data.risk.equity_provider import EquityProvider


class TestEquityProvider(unittest.TestCase):

    def setUp(self):
        self.wallets = Mock()
        self.data_provider = Mock()

        self.provider = EquityProvider(
            wallets=self.wallets,
            data_provider=self.data_provider,
            timeframe="15m",
        )

        self.now = datetime(
            2026, 12, 20, 10, tzinfo=timezone.utc
        )

    def test_equity_without_open_trades(self):
        self.wallets.get_total.return_value = 1000.0

        with patch(
            "user_data.risk.equity_provider.Trade.get_open_trades",
            return_value=[],
        ):
            equity = self.provider.get_current_equity(
                "GBP", self.now
            )

        self.assertEqual(equity, 1000.0)

    def test_equity_includes_full_open_position_value(self):
        self.wallets.get_total.return_value = 975.0

        trade = Mock()
        trade.pair = "SOL/GBP"
        trade.calc_close_trade_value.return_value = 25.04

        dataframe = pd.DataFrame({
            "date": [
                datetime(
                    2026, 12, 20, 9, 45,
                    tzinfo=timezone.utc,
                ),
                datetime(
                    2026, 12, 20, 10, 15,
                    tzinfo=timezone.utc,
                ),
            ],
            "close": [47.10, 47.30],
        })

        self.data_provider.get_analyzed_dataframe.return_value = (
            dataframe, None
        )

        with patch(
            "user_data.risk.equity_provider.Trade.get_open_trades",
            return_value=[trade],
        ):
            equity = self.provider.get_current_equity(
                "GBP", self.now
            )

        self.assertAlmostEqual(equity, 1000.04)
        trade.calc_close_trade_value.assert_called_once_with(
            rate=47.10
        )

    def test_equity_includes_multiple_open_positions(self):
        self.wallets.get_total.return_value = 950.0

        trade1 = Mock(pair="SOL/GBP")
        trade1.calc_close_trade_value.return_value = 25.0

        trade2 = Mock(pair="BTC/GBP")
        trade2.calc_close_trade_value.return_value = 25.0

        dataframe = pd.DataFrame({
            "date": [
                datetime(
                    2026, 12, 20, 9, 45,
                    tzinfo=timezone.utc,
                )
            ],
            "close": [100.0],
        })

        self.data_provider.get_analyzed_dataframe.return_value = (
            dataframe, None
        )

        with patch(
            "user_data.risk.equity_provider.Trade.get_open_trades",
            return_value=[trade1, trade2],
        ):
            equity = self.provider.get_current_equity(
                "GBP", self.now
            )

        self.assertAlmostEqual(equity, 1000.0)

    def test_empty_dataframe_raises_error(self):
        self.wallets.get_total.return_value = 1000.0

        trade = Mock(pair="BTC/GBP")

        self.data_provider.get_analyzed_dataframe.return_value = (
            pd.DataFrame(), None
        )

        with patch(
            "user_data.risk.equity_provider.Trade.get_open_trades",
            return_value=[trade],
        ):
            with self.assertRaises(RuntimeError):
                self.provider.get_current_equity(
                    "GBP", self.now
                )


    def test_future_candle_is_not_used(self):
        self.wallets.get_total.return_value = 975.0

        trade = Mock(pair="SOL/GBP")
        trade.calc_close_trade_value.return_value = 25.0

        dataframe = pd.DataFrame({
            "date": [
                datetime(2026, 12, 20, 9, 45, tzinfo=timezone.utc),
                datetime(2026, 12, 20, 10, 15, tzinfo=timezone.utc),
            ],
            "close": [47.10, 99.0],
        })

        self.data_provider.get_analyzed_dataframe.return_value = (
            dataframe, None
        )

        with patch(
            "user_data.risk.equity_provider.Trade.get_open_trades",
            return_value=[trade],
        ):
            result = self.provider.get_current_equity("GBP", self.now)

        self.assertAlmostEqual(result, 1000.0)
        trade.calc_close_trade_value.assert_called_once_with(rate=47.10)

    def test_invalid_market_rate_raises_error(self):
        self.wallets.get_total.return_value = 975.0

        trade = Mock(pair="SOL/GBP")
        dataframe = pd.DataFrame({
            "date": [
                datetime(2026, 12, 20, 9, 45, tzinfo=timezone.utc)
            ],
            "close": [float("nan")],
        })

        self.data_provider.get_analyzed_dataframe.return_value = (
            dataframe, None
        )

        with patch(
            "user_data.risk.equity_provider.Trade.get_open_trades",
            return_value=[trade],
        ):
            with self.assertRaises(ValueError):
                self.provider.get_current_equity("GBP", self.now)

    def test_invalid_wallet_equity_raises_error(self):
        self.wallets.get_total.return_value = float("nan")

        with patch(
            "user_data.risk.equity_provider.Trade.get_open_trades",
            return_value=[],
        ):
            with self.assertRaises(ValueError):
                self.provider.get_current_equity("GBP", self.now)

    def test_missing_candle_at_current_time_raises_error(self):
        self.wallets.get_total.return_value = 975.0

        trade = Mock(pair="SOL/GBP")
        dataframe = pd.DataFrame({
            "date": [
                datetime(2026, 12, 20, 10, 15, tzinfo=timezone.utc)
            ],
            "close": [47.10],
        })

        self.data_provider.get_analyzed_dataframe.return_value = (
            dataframe, None
        )

        with patch(
            "user_data.risk.equity_provider.Trade.get_open_trades",
            return_value=[trade],
        ):
            with self.assertRaises(RuntimeError):
                self.provider.get_current_equity("GBP", self.now)


if __name__ == "__main__":
    unittest.main()
