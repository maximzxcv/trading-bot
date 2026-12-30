import unittest

from m81.smc.swing.config import SwingConfig
from m81.smc.swing.detector import SwingDetector
from m81.smc.swing.exceptions import HistoricalCorrectionRequiredError

from .helpers import high_pattern, low_pattern, series


class TestSwingDetectorIncremental(unittest.TestCase):
    def test_full_and_incremental_results_match(self):
        candles = high_pattern() + low_pattern(start_index=5) + high_pattern(start_index=10)
        detector = SwingDetector()
        config = SwingConfig()
        full = detector.calculate(series(candles), config)
        state = detector.calculate(series([]), config).state
        incremental_events = []

        for start in range(0, len(candles), 3):
            update = detector.update(series(candles[start : start + 3]), state, config)
            incremental_events.extend(update.added_events)
            state = update.state

        self.assertEqual(
            [event.event_id for event in full.events],
            [event.event_id for event in incremental_events],
        )
        self.assertEqual(full.state, state)

    def test_identical_recent_duplicate_is_ignored(self):
        candles = high_pattern()
        detector = SwingDetector()
        config = SwingConfig()
        state = detector.calculate(series(candles), config).state
        update = detector.update(series([candles[-1]]), state, config)
        self.assertEqual(update.added_events, ())
        self.assertEqual(update.state, state)

    def test_old_candle_outside_buffer_requires_reconciliation(self):
        candles = high_pattern() + low_pattern(start_index=5) + high_pattern(start_index=10)
        detector = SwingDetector()
        config = SwingConfig()
        state = detector.calculate(series(candles), config).state
        with self.assertRaises(HistoricalCorrectionRequiredError):
            detector.update(series([candles[0]]), state, config)


if __name__ == "__main__":
    unittest.main()
