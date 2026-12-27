
import importlib.util
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock


strategy_path = (
    Path(__file__).parent.parent
    / "user_data"
    / "strategies"
    / "momentum-strategy.py"
)

spec = importlib.util.spec_from_file_location(
    "momentum_strategy",
    strategy_path,
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

MomentumStrategy = module.MomentumStrategy


class TestMomentumStrategy(unittest.TestCase):

    def setUp(self):
        self.strategy = MomentumStrategy.__new__(MomentumStrategy)
        self.current_time = datetime(
            2026, 12, 23, 10, tzinfo=timezone.utc
        )

    def test_entry_blocked_when_daily_limit_reached(self):
        self.strategy.daily_loss_limit_reached = True

        result = self.strategy.confirm_trade_entry(
            pair="BTC/GBP",
            order_type="limit",
            amount=0.001,
            rate=50000,
            time_in_force="GTC",
            current_time=self.current_time,
            entry_tag=None,
            side="long",
        )

        self.assertFalse(result)

    def test_entry_allowed_when_daily_limit_not_reached(self):
        self.strategy.daily_loss_limit_reached = False

        result = self.strategy.confirm_trade_entry(
            pair="BTC/GBP",
            order_type="limit",
            amount=0.001,
            rate=50000,
            time_in_force="GTC",
            current_time=self.current_time,
            entry_tag=None,
            side="long",
        )

        self.assertTrue(result)
        
    def test_entry_blocked_when_equity_check_fails(self):
        self.strategy.daily_loss_limit_reached = False
        self.strategy.config = {"stake_currency": "GBP"}
        self.strategy.equity_provider = Mock()
        self.strategy.equity_provider.get_current_equity.side_effect = (
            RuntimeError("Equity unavailable")
        )

        self.strategy.bot_loop_start(current_time=self.current_time)

        self.assertTrue(self.strategy.daily_loss_limit_reached)

        result = self.strategy.confirm_trade_entry(
            pair="BTC/GBP",
            order_type="limit",
            amount=0.001,
            rate=50000,
            time_in_force="GTC",
            current_time=self.current_time,
            entry_tag=None,
            side="long",
        )

        self.assertFalse(result)

if __name__ == "__main__":
    unittest.main()
