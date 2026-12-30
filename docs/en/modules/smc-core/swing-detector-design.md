# M81 SMC Core — Swing Detector

**Status:** Design specification; requires separate approval before implementation  
**Specification version:** 1.0.0-draft  
**Scope:** Independent component of M81 SMC Core  
**Freqtrade dependency:** None in core; integration is provided through an adapter

## 1. Purpose and boundaries

Swing Detector identifies confirmed Swing High and Swing Low events from a sequence of closed OHLCV candles.

### In scope

- Fractal / Pivot detection.
- Configurable sensitivity through left and right bar counts.
- Per-timeframe parameter overrides.
- Swing confirmation without lookahead bias.
- Full and incremental calculation.
- Input data validation.
- Gap and synthetic candle handling.
- Event reconciliation after historical corrections.
- Deterministic identifiers and reproducible results.

### Out of scope

- BOS and CHoCH.
- Equal Highs / Equal Lows.
- Liquidity Sweeps.
- Order Blocks and FVG.
- Trading signals and entry/exit decisions.
- Risk management.
- Exchange data retrieval, order execution, and market-history storage.

Swing Detector must not import Freqtrade, CCXT, pandas, or exchange-specific classes. Freqtrade data is converted into domain models at the integration boundary.

## 2. Terminology

- **Pivot candle** — the central candle that satisfies the Swing High or Swing Low conditions.
- **Left bars** — the number of preceding closed candles used for comparison.
- **Right bars** — the number of subsequent closed candles required for confirmation.
- **Confirmed swing** — a pivot for which all required right-side candles have closed.
- **Synthetic candle** — an artificial candle inserted by a data source to fill a missing interval.
- **Continuous sequence** — a sequence of real, closed candles for one pair/timeframe with no time gaps.

## 3. Detection algorithm

The module uses a Fractal / Pivot algorithm.

For a candle at index i, a Swing High is confirmed when:

~~~text
high[i] > max(high[i-L], ..., high[i-1])
and
high[i] > max(high[i+1], ..., high[i+R])
~~~

A Swing Low is confirmed using the corresponding strict comparisons on low:

~~~text
low[i] < min(low[i-L], ..., low[i-1])
and
low[i] < min(low[i+1], ..., low[i+R])
~~~

Where L = left_bars and R = right_bars.

Rules:

1. The central candle is excluded from both comparison windows.
2. Only closed candles are eligible.
3. A candidate is confirmed only after all right_bars candles have closed.
4. Comparisons are strict: equality with a neighbouring extreme does not confirm a pivot.
5. Each pair/timeframe is analysed independently.
6. Swing Detector does not calculate a subjective strength score; defining such a metric is outside v1.

Default configuration: left_bars = 2, right_bars = 2.

## 4. Configuration

The single M81 runtime configuration file is user_data/config.m81.json. It contains M81 settings and must not contain exchange keys, passwords, or other secrets.

Example Swing Detector section:

~~~json
{
  "config_version": 1,
  "swing": {
    "algorithm": "fractal_pivot",
    "left_bars": 2,
    "right_bars": 2,
    "dual_swing_policy": "allow_both",
    "timeframe_overrides": {
      "1h": {
        "left_bars": 3,
        "right_bars": 3
      }
    }
  }
}
~~~

### Parameters

| Parameter | Type | Rule |
|---|---|---|
| algorithm | string | v1 supports fractal_pivot |
| left_bars | integer | Minimum 1 |
| right_bars | integer | Minimum 1 |
| dual_swing_policy | enum | allow_both or reject_ambiguous |
| timeframe_overrides | object | Optional per-timeframe settings |

A timeframe override replaces only fields explicitly supplied. Other fields inherit from the base configuration.

The v1 Data Gap Policy is fixed to RESET; it does not require a configuration setting.

Unknown fields, unsupported algorithms, invalid types, or invalid values must cause configuration validation to fail. An explicitly supplied invalid value must not silently fall back to a default.

### Effective configuration

Before calculation, an effective configuration is built for the requested timeframe by applying the relevant overrides to the base configuration. This effective configuration is used to calculate the fingerprint.

## 5. Domain models

### 5.1. Candle

A candle contains only its own market data. Pair and timeframe are held by CandleSeries and are not duplicated in every candle.

~~~text
Candle
├── open_time: datetime
├── open: Decimal
├── high: Decimal
├── low: Decimal
├── close: Decimal
├── volume: Decimal
└── is_synthetic: bool
~~~

Requirements:

- open_time is a timezone-aware UTC timestamp representing the candle open.
- OHLC and volume are represented as Decimal.
- Prices must be positive and finite.
- Volume must be finite and non-negative.
- is_synthetic is required and must be a boolean.
- A candle does not contain timeframe.

Example (JSON illustrates the values; the Python domain model stores them as Decimal):

~~~json
{
  "open_time": "2026-12-30T10:30:00Z",
  "open": 100.0,
  "high": 105.0,
  "low": 99.0,
  "close": 103.0,
  "volume": 12.5,
  "is_synthetic": false
}
~~~

The adapter converts DataFrame numeric values to Decimal through their string representation, for example Decimal(str(value)). Creating Decimal directly from a binary float (Decimal(float_value)) is prohibited. JSON tests must preserve decimal precision (for example, use parse_float=Decimal) or explicitly convert string fixtures.

### 5.2. CandleSeries

CandleSeries provides context for an ordered sequence of candles.

~~~text
CandleSeries
├── pair: str
├── timeframe: str
└── candles: Sequence[Candle]
~~~

Requirements:

- All candles belong to one pair and one timeframe.
- Candles are sorted by ascending open_time.
- There are no duplicate open_time values within the series.
- Timestamps align with the timeframe; gaps are permitted as input but break a continuous sequence.
- Core must not silently sort or repair a series.

timeframe is series context. Core uses its own Freqtrade-independent parser for supported fixed timeframes to validate intervals and calculate candle close times. An unsupported format raises UnsupportedTimeframeError.

Example with five candles, enough to evaluate a candidate using 2+2:

~~~json
{
  "pair": "BTC/GBP",
  "timeframe": "15m",
  "candles": [
    {
      "open_time": "2026-12-30T10:00:00Z",
      "open": 98,
      "high": 100,
      "low": 97,
      "close": 99,
      "volume": 12,
      "is_synthetic": false
    },
    {
      "open_time": "2026-12-30T10:15:00Z",
      "open": 99,
      "high": 101,
      "low": 98,
      "close": 100,
      "volume": 14,
      "is_synthetic": false
    },
    {
      "open_time": "2026-12-30T10:30:00Z",
      "open": 100,
      "high": 105,
      "low": 99,
      "close": 103,
      "volume": 18,
      "is_synthetic": false
    },
    {
      "open_time": "2026-12-30T10:45:00Z",
      "open": 103,
      "high": 104,
      "low": 100,
      "close": 102,
      "volume": 11,
      "is_synthetic": false
    },
    {
      "open_time": "2026-12-30T11:00:00Z",
      "open": 102,
      "high": 103,
      "low": 101,
      "close": 102,
      "volume": 9,
      "is_synthetic": false
    }
  ]
}
~~~

In this example, the central candle has a High of 105, higher than the High of the two candles on either side. It forms a Swing High after the fifth candle closes.

### 5.3. SwingEvent

~~~text
SwingEvent
├── event_id: str
├── pair: str
├── timeframe: str
├── type: SWING_HIGH | SWING_LOW
├── price: Decimal
├── pivot_candle_open_time: datetime
├── confirmation_candle_open_time: datetime
├── confirmed_at: datetime
├── left_bars: int
├── right_bars: int
├── algorithm_version: str
├── config_fingerprint: str
├── same_candle_group_id: str | null
└── intrabar_order: UNKNOWN | null
~~~

Example:

~~~json
{
  "event_id": "<deterministic-sha256-id>",
  "pair": "BTC/GBP",
  "timeframe": "15m",
  "type": "SWING_HIGH",
  "price": 105.0,
  "pivot_candle_open_time": "2026-12-30T10:30:00Z",
  "confirmation_candle_open_time": "2026-12-30T11:00:00Z",
  "confirmed_at": "2026-12-30T11:15:00Z",
  "left_bars": 2,
  "right_bars": 2,
  "algorithm_version": "1.0.0",
  "config_fingerprint": "<sha256>",
  "same_candle_group_id": null,
  "intrabar_order": null
}
~~~

same_candle_group_id and intrabar_order are populated for dual swings. Both fields are null for a regular single event.

### 5.4. SwingDetectorState

State is maintained separately for each pair/timeframe.

~~~text
SwingDetectorState
├── pair
├── timeframe
├── algorithm_version
├── config_fingerprint
├── last_processed_candle_open_time
├── sequence_start_time
├── recent_candles
└── state_version
~~~

recent_candles contains up to left_bars + right_bars most recent real candles in the current continuous sequence. Synthetic candles are not included in this buffer. last_processed_candle_open_time records the latest input candle consumed, including a synthetic candle. sequence_start_time is the first real candle in the current continuous sequence, or null when no current sequence has started after a gap.

Example (abbreviated):

~~~json
{
  "pair": "BTC/GBP",
  "timeframe": "15m",
  "algorithm_version": "1.0.0",
  "config_fingerprint": "<sha256>",
  "last_processed_candle_open_time": "2026-12-30T11:00:00Z",
  "sequence_start_time": "2026-12-30T10:00:00Z",
  "recent_candles": [
    {
      "open_time": "2026-12-30T10:15:00Z",
      "open": 99,
      "high": 101,
      "low": 98,
      "close": 100,
      "volume": 14,
      "is_synthetic": false
    },
    {
      "open_time": "2026-12-30T10:30:00Z",
      "open": 100,
      "high": 105,
      "low": 99,
      "close": 103,
      "volume": 18,
      "is_synthetic": false
    },
    {
      "open_time": "2026-12-30T10:45:00Z",
      "open": 103,
      "high": 104,
      "low": 100,
      "close": 102,
      "volume": 11,
      "is_synthetic": false
    },
    {
      "open_time": "2026-12-30T11:00:00Z",
      "open": 102,
      "high": 103,
      "low": 101,
      "close": 102,
      "volume": 9,
      "is_synthetic": false
    }
  ],
  "state_version": 1
}
~~~

In v1, a separate persistent state store is not required. A full calculation over available history is performed after restart.

## 6. Time model and confirmation

All timestamps must be timezone-aware UTC.

For a fixed-length timeframe:

- candle_close_time = candle_open_time + timeframe_duration;
- confirmation_candle_open_time is the open time of the final right-side candle;
- confirmed_at is the close time of that final right-side candle.

Example for 15m and 2+2:

| Element | Time |
|---|---|
| Pivot candle open | 10:30 |
| First right candle open | 10:45 |
| Second right candle open | 11:00 |
| Confirmation time | 11:15 UTC |

An event is unavailable to consumers before confirmed_at.

The Freqtrade adapter must exclude the current incomplete candle. The backtesting integration must emit a signal on or after the confirmation point, not on the pivot candle. A full historical series may be calculated in advance, but a consumer must enforce confirmed_at when evaluating each historical point in time.

## 7. Equal Highs / Equal Lows

Equal Highs / Equal Lows are outside Swing Detector responsibility. They are detected by a separate Liquidity Analyzer.

Swing Detector uses strict > and < comparisons. Equality with a neighbouring candle's High or Low does not confirm a pivot.

Separate pivot points that later prove to be near the same price level may be grouped by Liquidity Analyzer using its own tolerance.

## 8. Dual Swing Policy

If one central candle satisfies both Swing High and Swing Low conditions:

| dual_swing_policy value | Behaviour |
|---|---|
| allow_both | Emit both events |
| reject_ambiguous | Emit neither event |

Default: allow_both.

When allow_both is used:

- both events have the same pair, timeframe, and pivot timestamp;
- both events share the same deterministic same_candle_group_id;
- intrabar_order = UNKNOWN;
- the algorithm makes no assumption about which extreme occurred first.

Example (both events belong to the same candle; field values are abbreviated):

~~~json
{
  "events": [
    {
      "type": "SWING_HIGH",
      "same_candle_group_id": "<shared-group-id>",
      "intrabar_order": "UNKNOWN"
    },
    {
      "type": "SWING_LOW",
      "same_candle_group_id": "<shared-group-id>",
      "intrabar_order": "UNKNOWN"
    }
  ]
}
~~~

Determining intrabar order using a lower timeframe is outside v1.

## 9. Data validation

Before calculation, validate:

- UTC and timezone-aware timestamps;
- strictly ascending open_time;
- unique open_time;
- finite numeric values;
- positive OHLC prices;
- high >= max(open, close, low);
- low <= min(open, close, high);
- volume >= 0;
- timestamp alignment with the timeframe.

Duplicate rules:

- identical duplicates may be removed at the integration boundary;
- conflicting candles with the same timestamp must raise ConflictingCandleError;
- Core must not arbitrarily choose one of conflicting candles.

Core expects an already ordered CandleSeries; sorting of historical DataFrames belongs to the adapter. Incremental batches must also be ordered.

Insufficient candle history is not an error: return an empty event collection and a valid state.

## 10. Data Gap Policy

**Agreed v1 policy: RESET.**

A sequence is reset when:

- an expected timestamp is missing between adjacent real candles;
- a candle with is_synthetic = true is encountered.

On a gap:

1. The current continuous sequence ends.
2. Unconfirmed pivot candidates are discarded.
3. Previously confirmed Swing Events remain valid.
4. The synthetic candle is excluded from analysis.
5. The next real candle starts a new sequence.

With 2+2, five new consecutive real closed candles are required after the start of the new sequence to confirm the first new pivot.

Swing Detector must not create synthetic candles.

### Freqtrade adapter

Freqtrade 2026.11 can fill missing OHLCV intervals with candles using the previous price for OHLC and zero volume. This behaviour must be accounted for in both historical and trading data paths.

The adapter must set is_synthetic = true for recognized Freqtrade fill-up rows. The proposed conservative v1 heuristic is:

- volume is zero;
- open, high, low, and close equal the previous close;


This is a heuristic, not definitive provenance metadata. Freqtrade's fill-up transformation does not attach an explicit synthetic marker to the resulting OHLCV row. A genuine zero-volume candle with unchanged price may therefore look identical. In v1, any row matching the heuristic is conservatively treated as a sequence gap. If a future upstream adapter can provide reliable provenance, an explicit source marker should take precedence.

The adapter must have integration tests against the actual Freqtrade 2026.11 DataFrame format. Core receives a Candle with is_synthetic already set and does not know how that flag was determined.

## 11. Public API

Operations are synchronous and deterministic. They perform no network requests, file reads, or Freqtrade access.

### 11.1. Full calculation

~~~python
result = detector.calculate(
    series=candle_series,
    config=swing_config,
)
~~~

Result type:

~~~text
SwingCalculationResult
├── events: tuple[SwingEvent, ...]
└── state: SwingDetectorState
~~~

Example response (shortened):

~~~json
{
  "events": [
    {
      "event_id": "<deterministic-event-id>",
      "pair": "BTC/GBP",
      "timeframe": "15m",
      "type": "SWING_HIGH",
      "price": 105.0,
      "pivot_candle_open_time": "2026-12-30T10:30:00Z",
      "confirmation_candle_open_time": "2026-12-30T11:00:00Z",
      "confirmed_at": "2026-12-30T11:15:00Z"
    }
  ],
  "state": {
    "pair": "BTC/GBP",
    "timeframe": "15m",
    "last_processed_candle_open_time": "2026-12-30T11:00:00Z",
    "state_version": 1
  }
}
~~~

Used for backtesting, initial historical calculation, restart recovery, and full recalculation.

### 11.2. Incremental calculation

series contains only new closed candles for the same pair/timeframe.

~~~python
result = detector.update(
    series=new_candle_series,
    state=previous_state,
    config=swing_config,
)
~~~

Result type:

~~~text
SwingUpdateResult
├── added_events: tuple[SwingEvent, ...]
└── state: SwingDetectorState
~~~

Example: assume the previous state has processed candles through 13:00. The incremental batch contains closed candles at 13:15, 13:30, and 13:45. The 13:15 candle has a Low of 97, lower than the two left and two right candles. After the 13:45 candle closes, a Swing Low is confirmed:

~~~json
{
  "added_events": [
    {
      "event_id": "<deterministic-event-id>",
      "pair": "BTC/GBP",
      "timeframe": "15m",
      "type": "SWING_LOW",
      "price": 97.0,
      "pivot_candle_open_time": "2026-12-30T13:15:00Z",
      "confirmation_candle_open_time": "2026-12-30T13:45:00Z",
      "confirmed_at": "2026-12-30T14:00:00Z"
    }
  ],
  "state": {
    "pair": "BTC/GBP",
    "timeframe": "15m",
    "last_processed_candle_open_time": "2026-12-30T13:45:00Z",
    "state_version": 1
  }
}
~~~

This operation is append-only:

- new timestamps must follow last_processed_candle_open_time;
- a repeated identical candle may be ignored only when it can be verified against the retained state buffer;
- a changed previously processed candle requires reconcile();
- an incompatible state or config raises an error;
- a new time gap triggers RESET, not an error.

### 11.3. Event reconciliation

~~~python
result = detector.reconcile(
    series=authoritative_series,
    previous_events=previous_events,
    config=swing_config,
)
~~~

This operation performs a full calculation over the supplied authoritative series and compares it with the previous event set.

Result type:

~~~text
SwingReconciliationResult
├── added_events
├── updated_events
├── removed_event_ids
├── state
└── recalculated_from
~~~

Each item in updated_events is an UpdatedSwingEvent containing the previous and current SwingEvent objects. Event lists are returned in deterministic order: ascending confirmed_at, then pivot timestamp, then event type. This ordering is for stable presentation only and does not imply intrabar order.

Example: an old event is no longer valid after a historical candle correction, while another event retains its identity but its price changes.

~~~json
{
  "added_events": [],
  "updated_events": [
    {
      "previous": {
        "event_id": "<same-event-id>",
        "type": "SWING_HIGH",
        "price": 105.0
      },
      "current": {
        "event_id": "<same-event-id>",
        "type": "SWING_HIGH",
        "price": 104.5
      }
    }
  ],
  "removed_event_ids": [
    "<removed-event-id>"
  ],
  "recalculated_from": "2026-12-30T10:30:00Z"
}
~~~

If a historical correction changes a pivot, the previous event may be updated or removed. New events may also be added.

Reconciliation updates M81 analytical state. It must not rewrite the history of executed orders or trades.

### 11.4. Historical correction retrieval limitation

Swing Detector does not detect corrections at the exchange by itself. reconcile() can only operate on a new authoritative CandleSeries supplied by the caller after data has been reloaded or refreshed.

v1 does not promise automatic detection of arbitrary corrections to old Kraken or Freqtrade candles. A normal live incremental update does not scan all history for changes.

## 12. State and recovery

State is isolated by (pair, timeframe).

For update(), the following must match:
- pair;
- timeframe;
- algorithm version;
- config fingerprint;
- state version.

A change to effective configuration or an incompatible state version requires Full calculation.

In v1, restart recovery performs Full calculation over available history; a separate persistent state store is not required.

If available history does not cover the full previous period, events that cannot be reconstructed from that history must not be assumed to have been restored. The consumer must know the available historical window.

## 13. Identifiers and versioning

### 13.1. Versions

| Field | Purpose |
|---|---|
| config_version | M81 configuration schema version |
| algorithm_version | Swing Detector semantic version |
| state_version | Serializable state format version |
| config_fingerprint | Effective Swing configuration identifier for a timeframe |

algorithm_version is an implementation-owned version constant, not a user parameter.

### 13.2. Configuration fingerprint

The fingerprint is SHA-256 of the canonical JSON representation of the effective configuration for the selected timeframe.

Only Swing Detector parameters that affect the result are included:
- algorithm;
- left_bars;
- right_bars;
- dual_swing_policy.

The following are excluded:
- secrets;
- Freqtrade settings;
- settings for other M81 modules;
- ineffective overrides;
- global config_version.

Canonicalization uses sorted JSON keys, stable separators, and UTF-8 encoding.

### 13.3. Event ID

event_id is deterministically calculated using SHA-256 over a canonical identity payload containing:

- pair;
- timeframe;
- swing type;
- pivot candle open time;
- algorithm version;
- config fingerprint.

Price is excluded from identity. A price correction that preserves the same pivot may update the event while retaining its event_id.

same_candle_group_id is deterministically calculated from pair, timeframe, pivot timestamp, algorithm version, and config fingerprint. Both dual events share the same group ID.

A configuration or algorithm version change creates a new event identity space: old events are removed from the current analytical set and new events are added.

## 14. Error handling

Proposed error types:

| Error | Condition |
|---|---|
| InvalidConfigurationError | Invalid or unsupported configuration |
| UnsupportedTimeframeError | Core does not support the timeframe format |
| InvalidCandleError | Invalid OHLCV or timestamp on an individual candle |
| InvalidCandleSeriesError | Invalid ordering or series structure |
| ConflictingCandleError | Different candle data share one timestamp |
| InvalidIncrementalStateError | State is incompatible with pair/timeframe/version/config |
| HistoricalCorrectionRequiredError | Incremental batch attempts to change previously processed history |

A missing time interval or is_synthetic = true is not itself an error; it triggers RESET.

Validation errors must not result in partial publication of an event set for an invalid series.

### Integration-layer behaviour on error

If Swing Detector cannot reliably process a pair/timeframe series, the integration layer must not generate new entry signals based on stale or incomplete SMC analysis for that series. The error is logged with pair/timeframe context.

Existing open trades and orders continue to be managed by Freqtrade. A Swing Detector error alone does not close a position or cancel an order.

## 15. Backtesting, Dry-run, and Live

| Mode | Swing Detector operation |
|---|---|
| Backtesting | Full calculation over historical series; events are available only from confirmed_at |
| Dry-run | Incremental calculation over new closed candles |
| Live | Incremental calculation over new closed candles |

The core algorithm is identical in all modes.

For the same Candle sequence and effective configuration, the resulting Swing Events must be identical regardless of execution mode.

Backtesting must not place a signal on the pivot candle before confirmed_at, even if Full calculation can see subsequent candles in advance.

## 16. Testing and acceptance criteria

Required unit tests:

1. Clear Swing High.
2. Clear Swing Low.
3. Insufficient candle history.
4. 1+1, 2+2, and 3+3 configurations.
5. Different left/right values.
6. Timeframe overrides and inheritance of omitted fields.
7. Strict equality of neighbouring High/Low values.
8. Dual swing with allow_both.
9. Dual swing with reject_ambiguous.
10. Correct group ID and intrabar_order.
11. Incomplete candle is excluded by the adapter.
12. is_synthetic = true triggers RESET.
13. Missing timestamp triggers RESET.
14. Confirmed events before a gap are preserved.
15. After a gap, a new continuous window of L + R + 1 real closed candles is required.
16. Identical repeated incremental input creates no duplicate events.
17. Changed previously processed candle requires reconciliation.
18. Reconciliation adds, updates, and removes the correct events.
19. Full and Incremental calculation produce identical events.
20. Full calculation after restart produces identical results.
21. Fingerprint is identical for equivalent normalized configurations.
22. A change to effective configuration changes the fingerprint and requires recalculation.
23. No lookahead bias: an event is unavailable before confirmed_at.
24. Determinism: identical input always produces identical IDs and events.

Required integration tests with Freqtrade 2026.11:

- OHLCV DataFrame conversion into CandleSeries;
- correct conversion of float/number values to Decimal;
- recognition of Freqtrade fill-up candles and setting is_synthetic;
- preservation of time-gap information;
- exclusion of incomplete candles;
- identical confirmation semantics in backtesting and dry-run/live.

## 17. v1 limitations

- Intrabar ordering of High and Low is not determined.
- A genuine zero-volume candle with unchanged price may be conservatively classified as synthetic if it is indistinguishable from a Freqtrade fill-up row.
- Automatic detection of arbitrary historical data corrections is not guaranteed.
- A separate persistent store for Swing Events and state is not implemented.
- Optimized partial recalculation after historical corrections is out of scope; reconciliation recalculates the supplied authoritative series in full.
- The module does not make trading decisions.

## 18. Design approval gate

This document describes a design; it is not authorization to implement it.

Before production implementation, the following must be separately confirmed:
- public models and API;
- exact validation and synthetic-detection semantics;
- Freqtrade adapter contract;
- test fixtures and acceptance criteria.

Any material change to the agreed design requires discussion, updates to both Russian and English documentation, and updated tests before implementation continues.
