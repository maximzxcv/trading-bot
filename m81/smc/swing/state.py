"""Incremental Swing Detector state."""

from dataclasses import dataclass
from datetime import datetime

from m81.domain.market_data.candle import Candle


@dataclass(frozen=True, slots=True)
class SwingDetectorState:
    pair: str
    timeframe: str
    algorithm_version: str
    config_fingerprint: str
    last_processed_candle_open_time: datetime | None
    sequence_start_time: datetime | None
    recent_candles: tuple[Candle, ...]
    state_version: int = 1

    def __post_init__(self) -> None:
        object.__setattr__(self, "recent_candles", tuple(self.recent_candles))
        if any(candle.is_synthetic for candle in self.recent_candles):
            raise ValueError("recent_candles must not contain synthetic candles")
        if type(self.state_version) is not int or self.state_version < 1:
            raise ValueError("state_version must be an integer >= 1")
