"""Freqtrade-independent parser for fixed-length timeframes."""

from datetime import timedelta
import re

from .exceptions import UnsupportedTimeframeError

_TIMEFRAME_RE = re.compile(r"^(?P<count>[1-9][0-9]*)(?P<unit>s|m|h|d|w)$")


def timeframe_to_timedelta(timeframe: str) -> timedelta:
    """Convert a fixed-length timeframe such as 15m or 1h to timedelta."""
    if not isinstance(timeframe, str):
        raise UnsupportedTimeframeError("timeframe must be a string")
    match = _TIMEFRAME_RE.fullmatch(timeframe)
    if match is None:
        raise UnsupportedTimeframeError(f"unsupported fixed timeframe: {timeframe!r}")
    count = int(match.group("count"))
    factors = {
        "s": timedelta(seconds=1),
        "m": timedelta(minutes=1),
        "h": timedelta(hours=1),
        "d": timedelta(days=1),
        "w": timedelta(weeks=1),
    }
    return factors[match.group("unit")] * count
