"""Stable fingerprints and identifiers for swing calculations."""

from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from typing import Any, Mapping


def canonical_json(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def utc_isoformat(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def config_fingerprint(payload: Mapping[str, Any]) -> str:
    return sha256(canonical_json(payload)).hexdigest()


def event_id(*, pair: str, timeframe: str, swing_type: str, pivot_open_time: datetime,
             algorithm_version: str, fingerprint: str) -> str:
    identity = {
        "pair": pair,
        "timeframe": timeframe,
        "swing_type": swing_type,
        "pivot_open_time": utc_isoformat(pivot_open_time),
        "algorithm_version": algorithm_version,
        "config_fingerprint": fingerprint,
    }
    return sha256(canonical_json(identity)).hexdigest()


def group_id(*, pair: str, timeframe: str, pivot_open_time: datetime,
             algorithm_version: str, fingerprint: str) -> str:
    identity = {
        "pair": pair,
        "timeframe": timeframe,
        "pivot_open_time": utc_isoformat(pivot_open_time),
        "algorithm_version": algorithm_version,
        "config_fingerprint": fingerprint,
    }
    return sha256(canonical_json(identity)).hexdigest()
