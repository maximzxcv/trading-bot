import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

from user_data.risk.risk_manager import RiskManager


class TestRiskManager(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        state_file = Path(self.temp_dir.name) / "daily_state.json"
        self.manager = RiskManager(state_file=str(state_file))

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_initial_balance(self):
        now = datetime(2026, 12, 20, 10, tzinfo=timezone.utc)
        self.assertFalse(self.manager.check_daily_limit(1000, now))

    def test_daily_loss_limit_reached(self):
        now = datetime(2026, 12, 20, 10, tzinfo=timezone.utc)
        self.manager.check_daily_limit(1000, now)

        self.assertTrue(self.manager.check_daily_limit(980, now))

    def test_new_day_resets_baseline(self):
        day_one = datetime(2026, 12, 20, 10, tzinfo=timezone.utc)
        day_two = datetime(2026, 12, 21, 10, tzinfo=timezone.utc)

        self.manager.check_daily_limit(1000, day_one)

        self.assertFalse(self.manager.check_daily_limit(950, day_two))

    def test_same_balance(self):
        now = datetime(2026, 12, 20, 10, tzinfo=timezone.utc)
        self.manager.check_daily_limit(1000, now)

        new_manager = RiskManager(
            state_file=str(self.manager.state_file)
        )

        self.assertTrue(new_manager.check_daily_limit(980, now))

    def test_limit_remains_reached_after_recovery(self):
        now = datetime(2026, 12, 20, 10, tzinfo=timezone.utc)

        self.manager.check_daily_limit(1000, now)

        self.assertTrue(
            self.manager.check_daily_limit(980, now)
        )

        self.assertTrue(
            self.manager.check_daily_limit(1000, now)
        )


    def test_state_restored_after_restart(self):
        now = datetime(2026, 12, 20, 10, tzinfo=timezone.utc)

        self.manager.check_daily_limit(1000.0, now)

        restarted_manager = RiskManager(
            state_file=str(self.manager.state_file)
        )

        result = restarted_manager.check_daily_limit(990.0, now)

        state = restarted_manager.load_state()

        self.assertFalse(result)
        self.assertEqual(state["start_balance"], 1000.0)


    def test_daily_loss_limit_at_exact_threshold(self):
        current_time = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)

        self.manager.check_daily_limit(
            current_equity=1000.0,
            current_time=current_time,
        )

        limit_reached = self.manager.check_daily_limit(
            current_equity=980.0,
            current_time=current_time,
        )

        self.assertTrue(limit_reached)
        
        
    def test_limit_remains_reached_after_restart(self):
        now = datetime(2026, 12, 20, 10, tzinfo=timezone.utc)

        self.manager.check_daily_limit(1000.0, now)
        self.manager.check_daily_limit(980.0, now)

        restarted_manager = RiskManager(
            state_file=str(self.manager.state_file)
        )

        result = restarted_manager.check_daily_limit(995.0, now)

        state = restarted_manager.load_state()

        self.assertTrue(result)
        self.assertTrue(state["limit_reached"])
        self.assertEqual(state["start_balance"], 1000.0)
    
    
    def test_corrupted_state_raises_error(self):
        self.manager.state_file.write_text("{invalid json")

        now = datetime(2026, 12, 20, 10, tzinfo=timezone.utc)

        with self.assertRaises(ValueError):
            self.manager.check_daily_limit(1000, now)

    def test_invalid_start_balance_raises_error(self):
        self.manager.state_file.write_text(
            '{"date":"2026-12-20",'
            '"start_balance":0,'
            '"limit_reached":false}'
        )

        now = datetime(2026, 12, 20, 10, tzinfo=timezone.utc)

        with self.assertRaises(ValueError):
            self.manager.check_daily_limit(1000, now)

    def test_naive_datetime_is_rejected(self):
        now = datetime(2026, 12, 20, 10)

        with self.assertRaises(ValueError):
            self.manager.check_daily_limit(1000, now)

    def test_utc_day_changes_across_timezones(self):
        before_midnight = datetime(
            2026, 12, 20, 23, 30,
            tzinfo=timezone.utc,
        )
        after_midnight = datetime(
            2026, 12, 21, 0, 30,
            tzinfo=timezone.utc,
        )

        self.manager.check_daily_limit(1000, before_midnight)

        result = self.manager.check_daily_limit(950, after_midnight)

        state = self.manager.load_state()

        self.assertFalse(result)
        self.assertEqual(state["date"], "2026-12-21")
        self.assertEqual(state["start_balance"], 950.0)


    def test_risk_status_normal_after_successful_check(self):
        self.strategy.daily_loss_limit_reached = False
        self.strategy.risk_status = "NORMAL"
        self.strategy.config = {"stake_currency": "GBP"}
        self.strategy.equity_provider = Mock()
        self.strategy.risk_manager = Mock()

        self.strategy.equity_provider.get_current_equity.return_value = 1000.0
        self.strategy.risk_manager.check_daily_limit.return_value = False

        self.strategy.bot_loop_start(current_time=self.current_time)

        self.assertEqual(self.strategy.risk_status, "NORMAL")


    def test_risk_status_error_after_failed_check(self):
        self.strategy.daily_loss_limit_reached = False
        self.strategy.risk_status = "NORMAL"
        self.strategy.config = {"stake_currency": "GBP"}
        self.strategy.equity_provider = Mock()
        self.strategy.equity_provider.get_current_equity.side_effect = (
            RuntimeError("Market data unavailable")
        )

        self.strategy.bot_loop_start(current_time=self.current_time)

        self.assertEqual(self.strategy.risk_status, "ERROR")
        self.assertTrue(self.strategy.daily_loss_limit_reached)


    def test_risk_status_blocked_when_daily_limit_reached(self):
        self.strategy.daily_loss_limit_reached = False
        self.strategy.risk_status = "NORMAL"
        self.strategy.config = {"stake_currency": "GBP"}
        self.strategy.equity_provider = Mock()
        self.strategy.risk_manager = Mock()

        self.strategy.equity_provider.get_current_equity.return_value = 970.0
        self.strategy.risk_manager.check_daily_limit.return_value = True

        self.strategy.bot_loop_start(current_time=self.current_time)

        self.assertEqual(self.strategy.risk_status, "BLOCKED")
        self.assertTrue(self.strategy.daily_loss_limit_reached)
        
if __name__ == "__main__":
    unittest.main()