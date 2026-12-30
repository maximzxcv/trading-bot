import unittest

from m81.smc.swing.config import DualSwingPolicy, SwingConfig
from m81.smc.swing.exceptions import InvalidConfigurationError


class TestSwingConfig(unittest.TestCase):
    def test_defaults(self):
        effective = SwingConfig().for_timeframe("15m")
        self.assertEqual(effective.left_bars, 2)
        self.assertEqual(effective.right_bars, 2)
        self.assertEqual(effective.dual_swing_policy, DualSwingPolicy.ALLOW_BOTH)

    def test_timeframe_override_inherits_omitted_field(self):
        config = SwingConfig(timeframe_overrides={"1h": {"left_bars": 3}})
        effective = config.for_timeframe("1h")
        self.assertEqual(effective.left_bars, 3)
        self.assertEqual(effective.right_bars, 2)

    def test_from_mapping_rejects_unknown_fields(self):
        with self.assertRaises(InvalidConfigurationError):
            SwingConfig.from_mapping({"left_bars": 2, "unknown": True})

    def test_boolean_is_not_accepted_as_integer(self):
        with self.assertRaises(InvalidConfigurationError):
            SwingConfig(left_bars=True)

    def test_invalid_timeframe_override_is_rejected(self):
        with self.assertRaises(InvalidConfigurationError):
            SwingConfig(timeframe_overrides={"1M": {"left_bars": 3}})


if __name__ == "__main__":
    unittest.main()
