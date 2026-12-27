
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

        self.now = datetime(2026, 12, 20, 10, tzinfo=timezone.utc)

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
        self.wallets.get_total.assert_called_once_with("GBP")

    def test_equity_includes_unrealized_profit(self):
        self.wallets.get_total.return_value = 975.0

        trade = Mock()
        trade.pair = "BTC/GBP"
        trade.calculate_profit.return_value.profit_abs = 0.50

        dataframe = pd.DataFrame({
            "date": [
                datetime(2026, 12, 20, 9, 45, tzinfo=timezone.utc),
                datetime(2026, 12, 20, 10, 15, tzinfo=timezone.utc),
            ],
            "close": [60000.0, 61000.0],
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

        self.assertEqual(equity, 975.50)
        trade.calculate_profit.assert_called_once_with(
            rate=60000.0
        )

    def test_equity_includes_unrealized_loss(self):
        self.wallets.get_total.return_value = 1000.0

        trade = Mock()
        trade.pair = "BTC/GBP"
        trade.calculate_profit.return_value.profit_abs = -25.0

        dataframe = pd.DataFrame({
            "date": [
                datetime(2026, 12, 20, 9, 45, tzinfo=timezone.utc),
            ],
            "close": [60000.0],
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

        self.assertEqual(equity, 975.0)

    def test_empty_dataframe_raises_error(self):
        self.wallets.get_total.return_value = 1000.0

        trade = Mock()
        trade.pair = "BTC/GBP"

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


if __name__ == "__main__":
    unittest.main()
