"""Confirmed swing-event domain model."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum


class SwingType(str, Enum):
    SWING_HIGH = "SWING_HIGH"
    SWING_LOW = "SWING_LOW"


class IntrabarOrder(str, Enum):
    UNKNOWN = "UNKNOWN"


def _utc(value: datetime, field_name: str) -> datetime:
    if not isinstance(value, datetime):
        raise ValueError(f"{field_name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    if value.utcoffset() != timedelta(0):
        raise ValueError(f"{field_name} must be UTC")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class SwingEvent:
    event_id: str
    pair: str
    timeframe: str
    type: SwingType
    price: Decimal
    pivot_candle_open_time: datetime
    confirmation_candle_open_time: datetime
    confirmed_at: datetime
    left_bars: int
    right_bars: int
    algorithm_version: str
    config_fingerprint: str
    same_candle_group_id: str | None = None
    intrabar_order: IntrabarOrder | None = None

    def __post_init__(self) -> None:
        for name in ("event_id", "pair", "timeframe", "algorithm_version", "config_fingerprint"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
        if not isinstance(self.type, SwingType):
            raise ValueError("type must be a SwingType")
        if not isinstance(self.price, Decimal) or not self.price.is_finite() or self.price <= 0:
            raise ValueError("price must be a positive finite Decimal")
        if type(self.left_bars) is not int or self.left_bars < 1:
            raise ValueError("left_bars must be an integer >= 1")
        if type(self.right_bars) is not int or self.right_bars < 1:
            raise ValueError("right_bars must be an integer >= 1")
        for name in ("pivot_candle_open_time", "confirmation_candle_open_time", "confirmed_at"):
            object.__setattr__(self, name, _utc(getattr(self, name), name))
        if self.confirmation_candle_open_time < self.pivot_candle_open_time:
            raise ValueError("confirmation candle cannot precede pivot candle")
        if self.confirmed_at <= self.confirmation_candle_open_time:
            raise ValueError("confirmed_at must be after confirmation candle open")
        if self.same_candle_group_id is None:
            if self.intrabar_order is not None:
                raise ValueError("intrabar_order requires same_candle_group_id")
        else:
            if not self.same_candle_group_id.strip():
                raise ValueError("same_candle_group_id cannot be empty")
            if self.intrabar_order is not IntrabarOrder.UNKNOWN:
                raise ValueError("dual swing intrabar_order must be UNKNOWN")
