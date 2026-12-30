import json
from pathlib import Path
import tempfile
import unittest

from m81.integrations.freqtrade.strategy_config import (
    M81ConfigurationError,
    load_swing_config,
)


VALID_CONFIG = {
    "config_version": 1,
    "swing": {
        "algorithm": "fractal_pivot",
        "left_bars": 2,
        "right_bars": 2,
        "dual_swing_policy": "allow_both",
        "timeframe_overrides": {},
    },
}


class TestM81StrategyConfig(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.directory = Path(self.tempdir.name)
        self.path = self.directory / "config.m81.json"

    def write_config(self, payload):
        self.path.write_text(json.dumps(payload), encoding="utf-8")

    def test_loads_valid_swing_configuration(self):
        self.write_config(VALID_CONFIG)
        config = load_swing_config(self.directory)
        self.assertEqual(config.algorithm, "fractal_pivot")
        self.assertEqual(config.left_bars, 2)
        self.assertEqual(config.right_bars, 2)

    def test_missing_file_fails_closed(self):
        with self.assertRaisesRegex(M81ConfigurationError, "does not exist"):
            load_swing_config(self.directory)

    def test_invalid_json_fails_closed(self):
        self.path.write_text("{ invalid", encoding="utf-8")
        with self.assertRaisesRegex(M81ConfigurationError, "valid JSON"):
            load_swing_config(self.directory)

    def test_unsupported_config_version_fails_closed(self):
        payload = dict(VALID_CONFIG, config_version=2)
        self.write_config(payload)
        with self.assertRaisesRegex(M81ConfigurationError, "unsupported"):
            load_swing_config(self.directory)

    def test_missing_swing_section_fails_closed(self):
        self.write_config({"config_version": 1})
        with self.assertRaisesRegex(M81ConfigurationError, "swing"):
            load_swing_config(self.directory)

    def test_unknown_top_level_field_fails_closed(self):
        payload = dict(VALID_CONFIG, exchange_api_key="must_not_exist")
        self.write_config(payload)
        with self.assertRaisesRegex(M81ConfigurationError, "unknown top-level"):
            load_swing_config(self.directory)

    def test_invalid_swing_settings_are_not_replaced_by_defaults(self):
        payload = {
            "config_version": 1,
            "swing": {"left_bars": 0},
        }
        self.write_config(payload)
        with self.assertRaisesRegex(M81ConfigurationError, "invalid Swing"):
            load_swing_config(self.directory)


if __name__ == "__main__":
    unittest.main()
