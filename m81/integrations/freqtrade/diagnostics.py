"""Immutable diagnostics produced by Freqtrade candle conversion."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CandleAdapterDiagnostics:
    input_rows: int
    output_rows: int
    excluded_incomplete_rows: int = 0
    deduplicated_rows: int = 0
    synthetic_rows: int = 0
    ambiguous_synthetic_rows: int = 0
    gap_count: int = 0
    warnings: tuple[str, ...] = ()
