"""Immutable result objects returned by Swing Detector operations."""

from dataclasses import dataclass
from datetime import datetime

from m81.domain.smc.swing_event import SwingEvent
from .state import SwingDetectorState


@dataclass(frozen=True, slots=True)
class SwingCalculationResult:
    events: tuple[SwingEvent, ...]
    state: SwingDetectorState


@dataclass(frozen=True, slots=True)
class SwingUpdateResult:
    added_events: tuple[SwingEvent, ...]
    state: SwingDetectorState


@dataclass(frozen=True, slots=True)
class UpdatedSwingEvent:
    previous: SwingEvent
    current: SwingEvent


@dataclass(frozen=True, slots=True)
class SwingReconciliationResult:
    added_events: tuple[SwingEvent, ...]
    updated_events: tuple[UpdatedSwingEvent, ...]
    removed_event_ids: tuple[str, ...]
    state: SwingDetectorState
    recalculated_from: datetime | None
