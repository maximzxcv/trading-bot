"""Validated Swing Detector configuration."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Any, Mapping

from .exceptions import InvalidConfigurationError
from .timeframes import timeframe_to_timedelta


class DualSwingPolicy(str, Enum):
    ALLOW_BOTH = "allow_both"
    REJECT_AMBIGUOUS = "reject_ambiguous"


@dataclass(frozen=True, slots=True)
class EffectiveSwingConfig:
    algorithm: str
    left_bars: int
    right_bars: int
    dual_swing_policy: DualSwingPolicy

    def fingerprint_payload(self) -> dict[str, str | int]:
        return {
            "algorithm": self.algorithm,
            "left_bars": self.left_bars,
            "right_bars": self.right_bars,
            "dual_swing_policy": self.dual_swing_policy.value,
        }


@dataclass(frozen=True, slots=True)
class SwingConfig:
    algorithm: str = "fractal_pivot"
    left_bars: int = 2
    right_bars: int = 2
    dual_swing_policy: DualSwingPolicy = DualSwingPolicy.ALLOW_BOTH
    timeframe_overrides: Mapping[str, Mapping[str, int]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.algorithm != "fractal_pivot":
            raise InvalidConfigurationError(f"unsupported swing algorithm: {self.algorithm!r}")
        self._validate_bar_count(self.left_bars, "left_bars")
        self._validate_bar_count(self.right_bars, "right_bars")
        try:
            policy = DualSwingPolicy(self.dual_swing_policy)
        except (TypeError, ValueError) as exc:
            raise InvalidConfigurationError(
                f"invalid dual_swing_policy: {self.dual_swing_policy!r}"
            ) from exc
        object.__setattr__(self, "dual_swing_policy", policy)

        if not isinstance(self.timeframe_overrides, Mapping):
            raise InvalidConfigurationError("timeframe_overrides must be an object")
        copied: dict[str, Mapping[str, int]] = {}
        for timeframe, override in self.timeframe_overrides.items():
            try:
                timeframe_to_timedelta(timeframe)
            except ValueError as exc:
                raise InvalidConfigurationError(str(exc)) from exc
            if not isinstance(override, Mapping):
                raise InvalidConfigurationError(
                    f"timeframe override for {timeframe} must be an object"
                )
            unknown = set(override) - {"left_bars", "right_bars"}
            if unknown:
                raise InvalidConfigurationError(
                    f"unknown override fields for {timeframe}: {sorted(unknown)}"
                )
            checked: dict[str, int] = {}
            for key, value in override.items():
                self._validate_bar_count(value, f"{timeframe}.{key}")
                checked[key] = value
            copied[timeframe] = MappingProxyType(checked)
        object.__setattr__(self, "timeframe_overrides", MappingProxyType(copied))

    @staticmethod
    def _validate_bar_count(value: int, field_name: str) -> None:
        if type(value) is not int or value < 1:
            raise InvalidConfigurationError(f"{field_name} must be an integer >= 1")

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> "SwingConfig":
        if not isinstance(values, Mapping):
            raise InvalidConfigurationError("swing configuration must be an object")
        allowed = {
            "algorithm", "left_bars", "right_bars",
            "dual_swing_policy", "timeframe_overrides",
        }
        unknown = set(values) - allowed
        if unknown:
            raise InvalidConfigurationError(
                f"unknown swing configuration fields: {sorted(unknown)}"
            )
        try:
            return cls(**dict(values))
        except TypeError as exc:
            raise InvalidConfigurationError(f"invalid swing configuration: {exc}") from exc

    def for_timeframe(self, timeframe: str) -> EffectiveSwingConfig:
        try:
            timeframe_to_timedelta(timeframe)
        except ValueError as exc:
            raise InvalidConfigurationError(str(exc)) from exc
        override = self.timeframe_overrides.get(timeframe, {})
        return EffectiveSwingConfig(
            algorithm=self.algorithm,
            left_bars=override.get("left_bars", self.left_bars),
            right_bars=override.get("right_bars", self.right_bars),
            dual_swing_policy=self.dual_swing_policy,
        )
