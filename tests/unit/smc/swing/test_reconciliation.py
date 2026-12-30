import unittest
from dataclasses import replace
from decimal import Decimal

from m81.smc.swing.config import SwingConfig
from m81.smc.swing.detector import SwingDetector

from .helpers import high_pattern, series


class TestSwingDetectorReconciliation(unittest.TestCase):
    def test_price_correction_updates_existing_event(self):
        detector = SwingDetector()
        config = SwingConfig()
        candles = high_pattern()
        original = detector.calculate(series(candles), config)
        corrected = list(candles)
        corrected[2] = replace(corrected[2], high=corrected[2].high + Decimal("1"))
        result = detector.reconcile(series(corrected), original.events, config)

        self.assertEqual(result.added_events, ())
        self.assertEqual(result.removed_event_ids, ())
        self.assertEqual(len(result.updated_events), 1)
        self.assertEqual(
            result.updated_events[0].previous.event_id,
            result.updated_events[0].current.event_id,
        )
        self.assertEqual(str(result.updated_events[0].current.price), "106")

    def test_invalidated_pivot_is_removed(self):
        detector = SwingDetector()
        config = SwingConfig()
        candles = high_pattern()
        original = detector.calculate(series(candles), config)
        corrected = list(candles)
        corrected[4] = replace(corrected[4], high=corrected[4].high + Decimal("2"))
        result = detector.reconcile(series(corrected), original.events, config)
        self.assertEqual(len(result.removed_event_ids), 1)
        self.assertEqual(result.added_events, ())


if __name__ == "__main__":
    unittest.main()
