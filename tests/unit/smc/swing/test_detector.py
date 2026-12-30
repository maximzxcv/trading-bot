import unittest

from m81.domain.smc.swing_event import IntrabarOrder, SwingType
from m81.smc.swing.config import DualSwingPolicy, SwingConfig
from m81.smc.swing.detector import SwingDetector

from .helpers import high_pattern, low_pattern, make_candle, series


class TestSwingDetector(unittest.TestCase):
    def setUp(self):
        self.detector = SwingDetector()

    def test_detects_swing_high_and_confirmation_time(self):
        result = self.detector.calculate(series(high_pattern()), SwingConfig())
        self.assertEqual(len(result.events), 1)
        event = result.events[0]
        self.assertEqual(event.type, SwingType.SWING_HIGH)
        self.assertEqual(str(event.price), "105")
        self.assertEqual(event.pivot_candle_open_time.isoformat(), "2026-12-30T10:30:00+00:00")
        self.assertEqual(event.confirmed_at.isoformat(), "2026-12-30T11:15:00+00:00")

    def test_detects_swing_low(self):
        result = self.detector.calculate(series(low_pattern()), SwingConfig())
        self.assertEqual(len(result.events), 1)
        self.assertEqual(result.events[0].type, SwingType.SWING_LOW)
        self.assertEqual(str(result.events[0].price), "95")

    def test_insufficient_history_returns_no_events(self):
        result = self.detector.calculate(series(high_pattern()[:4]), SwingConfig())
        self.assertEqual(result.events, ())

    def test_equal_neighbour_high_does_not_confirm_pivot(self):
        candles = [
            make_candle(0, high="100", low="95"),
            make_candle(1, high="105", low="96"),
            make_candle(2, high="105", low="97"),
            make_candle(3, high="103", low="96"),
            make_candle(4, high="104", low="98"),
        ]
        result = self.detector.calculate(series(candles), SwingConfig())
        self.assertFalse(any(e.type is SwingType.SWING_HIGH for e in result.events))

    def test_dual_swing_allow_both(self):
        candles = [
            make_candle(0, high="100", low="90"),
            make_candle(1, high="101", low="89"),
            make_candle(2, high="110", low="80"),
            make_candle(3, high="105", low="85"),
            make_candle(4, high="106", low="84"),
        ]
        result = self.detector.calculate(series(candles), SwingConfig())
        self.assertEqual(
            {e.type for e in result.events},
            {SwingType.SWING_HIGH, SwingType.SWING_LOW},
        )
        self.assertEqual(len({e.same_candle_group_id for e in result.events}), 1)
        self.assertTrue(all(e.intrabar_order is IntrabarOrder.UNKNOWN for e in result.events))

    def test_dual_swing_reject_ambiguous(self):
        candles = [
            make_candle(0, high="100", low="90"),
            make_candle(1, high="101", low="89"),
            make_candle(2, high="110", low="80"),
            make_candle(3, high="105", low="85"),
            make_candle(4, high="106", low="84"),
        ]
        config = SwingConfig(dual_swing_policy=DualSwingPolicy.REJECT_AMBIGUOUS)
        self.assertEqual(self.detector.calculate(series(candles), config).events, ())

    def test_synthetic_candle_resets_sequence_and_preserves_prior_events(self):
        first = high_pattern()
        second = high_pattern(start_index=6)
        gap = make_candle(5, high="104", low="100", synthetic=True)
        result = self.detector.calculate(series(first + [gap] + second), SwingConfig())
        self.assertEqual(len(result.events), 2)

    def test_missing_timestamp_resets_sequence(self):
        result = self.detector.calculate(
            series(high_pattern() + high_pattern(start_index=6)), SwingConfig()
        )
        self.assertEqual(len(result.events), 2)


if __name__ == "__main__":
    unittest.main()
