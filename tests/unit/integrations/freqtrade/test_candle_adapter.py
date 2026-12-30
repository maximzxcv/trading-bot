from datetime import datetime, timezone
from decimal import Decimal
import unittest

import pandas as pd

from m81.domain.smc.swing_event import SwingType
from m81.integrations.freqtrade import CandleDataMode, FreqtradeCandleAdapter
from m81.integrations.freqtrade.exceptions import (
    ConflictingCandleError,
    EmptyMarketDataError,
    InvalidAdapterModeError,
    InvalidMarketDataValueError,
    InvalidTimestampError,
    MissingDataColumnError,
)
from m81.smc.swing.config import SwingConfig
from m81.smc.swing.detector import SwingDetector
from m81.smc.swing.exceptions import UnsupportedTimeframeError


UTC = timezone.utc
BASE = datetime(2026, 12, 30, 10, 0, tzinfo=UTC)


def row(offset, *, open_="100", high="102", low="99", close="101", volume="1"):
    return {
        "date": BASE + pd.Timedelta(minutes=15 * offset),
        "open": open_,
        "high": high,
        "low": low,
        "close": close,
        "volume": volume,
    }


def dataframe(*rows):
    return pd.DataFrame(list(rows))


class TestFreqtradeCandleAdapter(unittest.TestCase):
    def setUp(self):
        self.adapter = FreqtradeCandleAdapter()

    def convert(self, frame, *, mode=CandleDataMode.HISTORICAL, as_of=None, timeframe="15m"):
        return self.adapter.convert(
            frame,
            pair="BTC/GBP",
            timeframe=timeframe,
            mode=mode,
            as_of=as_of,
        )

    def test_converts_and_sorts_rows_with_decimal_and_utc_values(self):
        later = row(1, open_="101.10", high="102.20", low="100.10", close="101.50")
        earlier = row(0, open_="100.10", high="101.20", low="99.10", close="101.00")
        result = self.convert(dataframe(later, earlier))

        self.assertEqual(len(result.series.candles), 2)
        first = result.series.candles[0]
        self.assertEqual(first.open_time, BASE)
        self.assertEqual(first.open, Decimal("100.10"))
        self.assertEqual(first.close, Decimal("101.00"))
        self.assertEqual(result.diagnostics.output_rows, 2)

    def test_float_values_are_converted_through_decimal_string(self):
        item = row(0, open_=100.1, high=101.2, low=99.1, close=100.8, volume=1.5)
        result = self.convert(dataframe(item))
        candle = result.series.candles[0]
        self.assertEqual(candle.open, Decimal("100.1"))
        self.assertEqual(candle.high, Decimal("101.2"))
        self.assertEqual(candle.volume, Decimal("1.5"))

    def test_normalizes_timezone_aware_non_utc_timestamps(self):
        item = row(0)
        item["date"] = pd.Timestamp("2026-12-30T11:00:00+01:00")
        result = self.convert(dataframe(item))
        self.assertEqual(result.series.candles[0].open_time, BASE)

    def test_seven_day_timeframe_uses_monday_week_boundary(self):
        item = row(0)
        item["date"] = datetime(2026, 12, 28, 0, 0, tzinfo=UTC)
        result = self.convert(dataframe(item), timeframe="7d")
        self.assertEqual(result.series.candles[0].open_time, datetime(2026, 12, 28, 0, 0, tzinfo=UTC))

    def test_live_requires_as_of(self):
        with self.assertRaises(InvalidAdapterModeError):
            self.convert(dataframe(row(0)), mode=CandleDataMode.LIVE)

    def test_live_includes_close_boundary_and_excludes_incomplete_candle(self):
        result = self.convert(
            dataframe(row(0), row(1)),
            mode=CandleDataMode.LIVE,
            as_of=BASE + pd.Timedelta(minutes=15),
        )
        self.assertEqual(len(result.series.candles), 1)
        self.assertEqual(result.series.candles[0].open_time, BASE)
        self.assertEqual(result.diagnostics.excluded_incomplete_rows, 1)

    def test_live_does_not_parse_values_of_excluded_incomplete_row(self):
        incomplete = row(1, open_=None, high=None, low=None, close=None, volume=None)
        result = self.convert(
            dataframe(row(0), incomplete),
            mode=CandleDataMode.LIVE,
            as_of=BASE + pd.Timedelta(minutes=15),
        )
        self.assertEqual(len(result.series.candles), 1)
        self.assertEqual(result.diagnostics.excluded_incomplete_rows, 1)

    def test_historical_mode_preserves_last_row(self):
        result = self.convert(dataframe(row(0), row(1)))
        self.assertEqual(len(result.series.candles), 2)
        self.assertEqual(result.series.candles[-1].open_time, BASE + pd.Timedelta(minutes=15))

    def test_historical_as_of_filters_rows_after_cutoff(self):
        result = self.convert(
            dataframe(row(0), row(1)),
            as_of=BASE + pd.Timedelta(minutes=15),
        )
        self.assertEqual(len(result.series.candles), 1)
        self.assertEqual(result.diagnostics.excluded_incomplete_rows, 1)

    def test_identical_duplicate_is_removed_and_counted(self):
        item = row(0)
        result = self.convert(dataframe(item, item.copy()))
        self.assertEqual(len(result.series.candles), 1)
        self.assertEqual(result.diagnostics.deduplicated_rows, 1)

    def test_conflicting_duplicate_raises(self):
        first = row(0, close="101")
        conflicting = row(0, close="100")
        with self.assertRaises(ConflictingCandleError):
            self.convert(dataframe(first, conflicting))

    def test_detects_fill_up_candle_using_previous_close(self):
        first = row(0, open_="99", high="102", low="98", close="100", volume="5")
        fill = row(1, open_="100", high="100", low="100", close="100", volume="0")
        result = self.convert(dataframe(first, fill))
        self.assertFalse(result.series.candles[0].is_synthetic)
        self.assertTrue(result.series.candles[1].is_synthetic)
        self.assertEqual(result.diagnostics.synthetic_rows, 1)
        self.assertEqual(result.diagnostics.ambiguous_synthetic_rows, 0)

    def test_first_flat_zero_volume_row_is_conservatively_synthetic_and_ambiguous(self):
        first = row(0, open_="100", high="100", low="100", close="100", volume="0")
        result = self.convert(dataframe(first))
        self.assertTrue(result.series.candles[0].is_synthetic)
        self.assertEqual(result.diagnostics.synthetic_rows, 1)
        self.assertEqual(result.diagnostics.ambiguous_synthetic_rows, 1)

    def test_zero_volume_flat_row_with_different_previous_close_is_not_synthetic(self):
        first = row(0, open_="99", high="101", low="98", close="99", volume="1")
        second = row(1, open_="100", high="100", low="100", close="100", volume="0")
        result = self.convert(dataframe(first, second))
        self.assertFalse(result.series.candles[1].is_synthetic)

    def test_gap_is_preserved_and_reported(self):
        result = self.convert(dataframe(row(0), row(2)))
        self.assertEqual(len(result.series.candles), 2)
        self.assertEqual(result.diagnostics.gap_count, 1)

    def test_missing_column_raises(self):
        frame = dataframe(row(0)).drop(columns=["volume"])
        with self.assertRaises(MissingDataColumnError):
            self.convert(frame)

    def test_naive_timestamp_raises(self):
        item = row(0)
        item["date"] = datetime(2026, 12, 30, 10, 0)
        with self.assertRaises(InvalidTimestampError):
            self.convert(dataframe(item))

    def test_unaligned_timestamp_raises(self):
        item = row(0)
        item["date"] = BASE + pd.Timedelta(minutes=5)
        with self.assertRaises(InvalidTimestampError):
            self.convert(dataframe(item))

    def test_non_finite_or_boolean_market_value_raises(self):
        for invalid in ("NaN", "Infinity", True):
            with self.subTest(invalid=invalid):
                item = row(0, open_=invalid)
                with self.assertRaises(InvalidMarketDataValueError):
                    self.convert(dataframe(item))

    def test_negative_volume_raises(self):
        with self.assertRaises(InvalidMarketDataValueError):
            self.convert(dataframe(row(0, volume="-1")))

    def test_empty_after_live_filtering_raises(self):
        with self.assertRaises(EmptyMarketDataError):
            self.convert(
                dataframe(row(0)),
                mode=CandleDataMode.LIVE,
                as_of=BASE,
            )

    def test_unsupported_timeframe_raises(self):
        with self.assertRaises(UnsupportedTimeframeError):
            self.convert(dataframe(row(0)), timeframe="1M")

    def test_output_is_accepted_by_swing_detector(self):
        rows = [
            row(0, open_="98", high="100", low="97", close="99"),
            row(1, open_="99", high="101", low="98", close="100"),
            row(2, open_="100", high="105", low="99", close="103"),
            row(3, open_="103", high="104", low="100", close="102"),
            row(4, open_="102", high="103", low="101", close="102"),
        ]
        result = self.convert(dataframe(*rows))
        swing_result = SwingDetector().calculate(result.series, SwingConfig())
        self.assertEqual(len(swing_result.events), 1)
        self.assertIs(swing_result.events[0].type, SwingType.SWING_HIGH)


if __name__ == "__main__":
    unittest.main()
