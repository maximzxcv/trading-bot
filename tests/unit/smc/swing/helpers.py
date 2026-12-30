from datetime import datetime, timedelta, timezone
from decimal import Decimal

from m81.domain.market_data.candle import Candle, CandleSeries

BASE = datetime(2026, 12, 30, 10, 0, tzinfo=timezone.utc)


def make_candle(index, *, high, low, open_=None, close=None, volume="1", synthetic=False):
    open_value = Decimal(str(open_ if open_ is not None else low))
    close_value = Decimal(str(close if close is not None else low))
    return Candle(
        open_time=BASE + timedelta(minutes=15 * index),
        open=open_value,
        high=Decimal(str(high)),
        low=Decimal(str(low)),
        close=close_value,
        volume=Decimal(str(volume)),
        is_synthetic=synthetic,
    )


def series(candles, pair="BTC/GBP", timeframe="15m"):
    return CandleSeries(pair=pair, timeframe=timeframe, candles=tuple(candles))


def high_pattern(start_index=0):
    return [
        make_candle(start_index + 0, high="100", low="95"),
        make_candle(start_index + 1, high="101", low="96"),
        make_candle(start_index + 2, high="105", low="97"),
        make_candle(start_index + 3, high="103", low="96"),
        make_candle(start_index + 4, high="104", low="98"),
    ]


def low_pattern(start_index=0):
    return [
        make_candle(start_index + 0, high="105", low="100"),
        make_candle(start_index + 1, high="104", low="99"),
        make_candle(start_index + 2, high="103", low="95"),
        make_candle(start_index + 3, high="102", low="98"),
        make_candle(start_index + 4, high="101", low="97"),
    ]
