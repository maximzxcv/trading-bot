"""Load and validate the tracked M81 runtime configuration."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from m81.smc.swing.config import SwingConfig


M81_CONFIG_FILENAME = "config.m81.json"
SUPPORTED_CONFIG_VERSION = 1


class M81ConfigurationError(ValueError):
    """The tracked M81 configuration is missing or invalid."""


def load_swing_config(user_data_dir: str | Path) -> SwingConfig:
    """Load config.m81.json from a Freqtrade user_data directory.

    No defaults are silently substituted: the file and supported config version
    must be present, and the Swing section must pass domain validation.
    """
    try:
        directory = Path(user_data_dir).expanduser()
    except (TypeError, ValueError) as exc:
        raise M81ConfigurationError(
            f"invalid Freqtrade user_data_dir: {user_data_dir!r}"
        ) from exc

    path = directory / M81_CONFIG_FILENAME
    try:
        with path.open("r", encoding="utf-8") as file_handle:
            payload: Any = json.load(file_handle)
    except FileNotFoundError as exc:
        raise M81ConfigurationError(
            f"M81 configuration file does not exist: {path}"
        ) from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise M81ConfigurationError(
            f"cannot read valid JSON from M81 configuration file: {path}: {exc}"
        ) from exc

    if not isinstance(payload, dict):
        raise M81ConfigurationError("M81 configuration root must be a JSON object")

    unknown = set(payload) - {"config_version", "swing"}
    if unknown:
        raise M81ConfigurationError(
            f"unknown top-level M81 configuration fields: {sorted(unknown)}"
        )

    version = payload.get("config_version")
    if type(version) is not int or version != SUPPORTED_CONFIG_VERSION:
        raise M81ConfigurationError(
            "unsupported M81 config_version: "
            f"{version!r}; supported version is {SUPPORTED_CONFIG_VERSION}"
        )

    if "swing" not in payload:
        raise M81ConfigurationError("M81 configuration must contain a 'swing' section")

    try:
        return SwingConfig.from_mapping(payload["swing"])
    except (TypeError, ValueError) as exc:
        raise M81ConfigurationError(
            f"invalid Swing configuration in {path}: {exc}"
        ) from exc


__all__ = [
    "M81_CONFIG_FILENAME",
    "SUPPORTED_CONFIG_VERSION",
    "M81ConfigurationError",
    "load_swing_config",
]
