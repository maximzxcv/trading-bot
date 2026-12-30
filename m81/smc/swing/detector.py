"""Deterministic Fractal / Pivot Swing Detector."""

from __future__ import annotations

from datetime import datetime
from typing import Iterable

from m81.domain.market_data.candle import Candle, CandleSeries
from m81.domain.smc.swing_event import IntrabarOrder, SwingEvent, SwingType
from .config import SwingConfig
from .exceptions import HistoricalCorrectionRequiredError, InvalidIncrementalStateError
from .fingerprint import config_fingerprint, event_id, group_id
from .results import (
    SwingCalculationResult,
    SwingReconciliationResult,
    SwingUpdateResult,
    UpdatedSwingEvent,
)
from .state import SwingDetectorState
from .timeframes import timeframe_to_timedelta
from .validation import validate_series


class SwingDetector:
    """Stateless detector; incremental state is passed explicitly by the caller."""

    ALGORITHM_VERSION = "1.0.0"
    STATE_VERSION = 1

    def calculate(self, series: CandleSeries, config: SwingConfig) -> SwingCalculationResult:
        """Calculate all confirmed events for the supplied candle history."""
        validate_series(series)
        if not isinstance(config, SwingConfig):
            raise TypeError("config must be SwingConfig")
        effective = config.for_timeframe(series.timeframe)
        fingerprint = config_fingerprint(effective.fingerprint_payload())
        duration = timeframe_to_timedelta(series.timeframe)

        events: list[SwingEvent] = []
        window: list[Candle] = []
        sequence_start: datetime | None = None
        last_processed: datetime | None = None
        capacity = effective.left_bars + effective.right_bars

        for candle in series.candles:
            if last_processed is not None and candle.open_time - last_processed != duration:
                window.clear()
                sequence_start = None
            if candle.is_synthetic:
                window.clear()
                sequence_start = None
                last_processed = candle.open_time
                continue
            if sequence_start is None:
                sequence_start = candle.open_time
            window.append(candle)
            if len(window) == capacity + 1:
                events.extend(self._events_for_window(
                    pair=series.pair, timeframe=series.timeframe, window=window,
                    effective=effective, fingerprint=fingerprint, duration=duration,
                ))
            if len(window) > capacity:
                del window[:-capacity]
            last_processed = candle.open_time

        state = SwingDetectorState(
            pair=series.pair,
            timeframe=series.timeframe,
            algorithm_version=self.ALGORITHM_VERSION,
            config_fingerprint=fingerprint,
            last_processed_candle_open_time=last_processed,
            sequence_start_time=sequence_start,
            recent_candles=tuple(window),
            state_version=self.STATE_VERSION,
        )
        return SwingCalculationResult(events=self._sort_events(events), state=state)

    def update(
        self, series: CandleSeries, state: SwingDetectorState, config: SwingConfig
    ) -> SwingUpdateResult:
        """Process only new candles; previously processed history is immutable here."""
        validate_series(series)
        if not isinstance(config, SwingConfig):
            raise TypeError("config must be SwingConfig")
        effective = config.for_timeframe(series.timeframe)
        fingerprint = config_fingerprint(effective.fingerprint_payload())
        duration = timeframe_to_timedelta(series.timeframe)
        self._validate_state(state, series, effective, fingerprint)

        window = list(state.recent_candles)
        sequence_start = state.sequence_start_time
        last_processed = state.last_processed_candle_open_time
        added: list[SwingEvent] = []
        capacity = effective.left_bars + effective.right_bars
        retained_by_time = {c.open_time: c for c in state.recent_candles}

        for candle in series.candles:
            if last_processed is not None and candle.open_time <= last_processed:
                retained = retained_by_time.get(candle.open_time)
                if retained is not None and retained == candle:
                    continue
                raise HistoricalCorrectionRequiredError(
                    "incremental input contains an already processed or unverifiable "
                    f"candle at {candle.open_time.isoformat()}; use reconcile()"
                )
            if last_processed is not None and candle.open_time - last_processed != duration:
                window.clear()
                sequence_start = None
            if candle.is_synthetic:
                window.clear()
                sequence_start = None
                last_processed = candle.open_time
                continue
            if sequence_start is None:
                sequence_start = candle.open_time
            window.append(candle)
            if len(window) == capacity + 1:
                added.extend(self._events_for_window(
                    pair=series.pair, timeframe=series.timeframe, window=window,
                    effective=effective, fingerprint=fingerprint, duration=duration,
                ))
            if len(window) > capacity:
                del window[:-capacity]
            last_processed = candle.open_time

        updated_state = SwingDetectorState(
            pair=series.pair,
            timeframe=series.timeframe,
            algorithm_version=self.ALGORITHM_VERSION,
            config_fingerprint=fingerprint,
            last_processed_candle_open_time=last_processed,
            sequence_start_time=sequence_start,
            recent_candles=tuple(window),
            state_version=self.STATE_VERSION,
        )
        return SwingUpdateResult(added_events=self._sort_events(added), state=updated_state)

    def reconcile(
        self, series: CandleSeries, previous_events: Iterable[SwingEvent], config: SwingConfig
    ) -> SwingReconciliationResult:
        """Recalculate an authoritative series and diff it against prior events."""
        calculation = self.calculate(series, config)
        old_by_id: dict[str, SwingEvent] = {}
        for event in previous_events:
            if event.event_id in old_by_id:
                raise ValueError(f"duplicate previous event id: {event.event_id}")
            old_by_id[event.event_id] = event
        new_by_id = {event.event_id: event for event in calculation.events}

        added = [event for identifier, event in new_by_id.items() if identifier not in old_by_id]
        removed = [identifier for identifier in old_by_id if identifier not in new_by_id]
        updated = [
            UpdatedSwingEvent(previous=old_by_id[identifier], current=event)
            for identifier, event in new_by_id.items()
            if identifier in old_by_id and old_by_id[identifier] != event
        ]

        changed_times = [event.pivot_candle_open_time for event in added]
        changed_times.extend(old_by_id[identifier].pivot_candle_open_time for identifier in removed)
        for item in updated:
            changed_times.extend([
                item.previous.pivot_candle_open_time,
                item.current.pivot_candle_open_time,
            ])

        return SwingReconciliationResult(
            added_events=self._sort_events(added),
            updated_events=tuple(sorted(updated, key=lambda item: self._event_sort_key(item.current))),
            removed_event_ids=tuple(sorted(removed)),
            state=calculation.state,
            recalculated_from=min(changed_times) if changed_times else None,
        )

    def _events_for_window(
        self, *, pair: str, timeframe: str, window: list[Candle],
        effective, fingerprint: str, duration,
    ) -> list[SwingEvent]:
        left = window[: effective.left_bars]
        pivot = window[effective.left_bars]
        right = window[effective.left_bars + 1 :]
        if len(left) != effective.left_bars or len(right) != effective.right_bars:
            return []

        is_high = all(pivot.high > candle.high for candle in (*left, *right))
        is_low = all(pivot.low < candle.low for candle in (*left, *right))
        if not is_high and not is_low:
            return []
        if is_high and is_low and effective.dual_swing_policy.value == "reject_ambiguous":
            return []

        confirmation_candle = window[-1]
        confirmed_at = confirmation_candle.open_time + duration
        dual_group = None
        if is_high and is_low:
            dual_group = group_id(
                pair=pair, timeframe=timeframe, pivot_open_time=pivot.open_time,
                algorithm_version=self.ALGORITHM_VERSION, fingerprint=fingerprint,
            )

        events: list[SwingEvent] = []
        candidates = (
            (is_high, SwingType.SWING_HIGH, pivot.high),
            (is_low, SwingType.SWING_LOW, pivot.low),
        )
        for matched, swing_type, price in candidates:
            if not matched:
                continue
            events.append(SwingEvent(
                event_id=event_id(
                    pair=pair, timeframe=timeframe, swing_type=swing_type.value,
                    pivot_open_time=pivot.open_time,
                    algorithm_version=self.ALGORITHM_VERSION, fingerprint=fingerprint,
                ),
                pair=pair,
                timeframe=timeframe,
                type=swing_type,
                price=price,
                pivot_candle_open_time=pivot.open_time,
                confirmation_candle_open_time=confirmation_candle.open_time,
                confirmed_at=confirmed_at,
                left_bars=effective.left_bars,
                right_bars=effective.right_bars,
                algorithm_version=self.ALGORITHM_VERSION,
                config_fingerprint=fingerprint,
                same_candle_group_id=dual_group,
                intrabar_order=IntrabarOrder.UNKNOWN if dual_group else None,
            ))
        return events

    def _validate_state(self, state, series, effective, fingerprint) -> None:
        if not isinstance(state, SwingDetectorState):
            raise InvalidIncrementalStateError("state must be SwingDetectorState")
        if (
            state.pair != series.pair
            or state.timeframe != series.timeframe
            or state.algorithm_version != self.ALGORITHM_VERSION
            or state.config_fingerprint != fingerprint
            or state.state_version != self.STATE_VERSION
        ):
            raise InvalidIncrementalStateError(
                "state pair/timeframe/algorithm/config/version does not match update"
            )

        if state.last_processed_candle_open_time is None:
            if state.recent_candles or state.sequence_start_time is not None:
                raise InvalidIncrementalStateError("empty state contains sequence data")
            return
        if len(state.recent_candles) > effective.left_bars + effective.right_bars:
            raise InvalidIncrementalStateError("state recent_candles buffer is too large")
        if state.recent_candles:
            if state.recent_candles[-1].open_time != state.last_processed_candle_open_time:
                raise InvalidIncrementalStateError(
                    "state buffer does not end at last_processed_candle_open_time"
                )
            duration = timeframe_to_timedelta(series.timeframe)
            for previous, current in zip(state.recent_candles, state.recent_candles[1:]):
                if current.open_time - previous.open_time != duration:
                    raise InvalidIncrementalStateError(
                        "state buffer is not a continuous candle sequence"
                    )
        elif state.sequence_start_time is not None:
            raise InvalidIncrementalStateError(
                "sequence_start_time cannot be set with an empty buffer"
            )

    @staticmethod
    def _sort_events(events: Iterable[SwingEvent]) -> tuple[SwingEvent, ...]:
        return tuple(sorted(events, key=SwingDetector._event_sort_key))

    @staticmethod
    def _event_sort_key(event: SwingEvent) -> tuple:
        return (
            event.confirmed_at, event.pivot_candle_open_time, event.type.value, event.event_id
        )
