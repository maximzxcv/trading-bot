"""Domain-level validation exceptions."""


class M81DomainError(ValueError):
    """Base exception for invalid M81 domain data."""


class InvalidCandleError(M81DomainError):
    """A candle contains invalid market data."""


class InvalidCandleSeriesError(M81DomainError):
    """A candle series has an invalid structure."""


class ConflictingCandleError(InvalidCandleSeriesError):
    """Different candle values use the same open timestamp."""
