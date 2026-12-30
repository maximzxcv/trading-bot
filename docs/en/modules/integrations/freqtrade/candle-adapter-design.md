# M81 — Freqtrade Candle Adapter

**Status:** Approved v1 design; implementation authorized  
**Specification version:** 1.0.0  
**Scope:** M81 / Freqtrade integration layer  
**Architecture:** M81 runs inside the Freqtrade Python runtime; the M81 core remains independent of Freqtrade

## 1. Purpose

The Freqtrade Candle Adapter converts OHLCV data supplied by Freqtrade into M81 domain models: Candle and CandleSeries.

Data flow:

~~~text
Freqtrade DataProvider
        |
        v
Freqtrade DataFrame
        |
        v
Freqtrade Candle Adapter
        |
        v
CandleSeries
        |
        v
M81 SMC Core (for example, Swing Detector)
~~~

The adapter is the boundary between Freqtrade's data representation and M81's independent domain models. It does not retrieve exchange data itself and does not make trading decisions.

## 2. Responsibilities and non-goals

### In scope for v1

- Accept an OHLCV DataFrame obtained by the caller from Freqtrade DataProvider.
- Require pair and timeframe explicitly.
- Validate required columns and values.
- Convert numeric values to Decimal.
- Normalize timestamps to UTC.
- Exclude incomplete candles in LIVE mode.
- Sort rows by time at the integration boundary.
- Detect identical and conflicting duplicates.
- Preserve time gaps.
- Heuristically recognize Freqtrade fill-up candles and set is_synthetic.
- Return CandleSeries together with conversion diagnostics.

### Out of scope for v1

- Retrieving data through DataProvider or contacting an exchange directly.
- Managing websocket, REST, CCXT, or Freqtrade caches.
- Creating, modifying, or filling candles.
- Interpolating missing data.
- Persisting adapter state between calls.
- Detecting or repairing historical data revisions.
- Calculating Swing, BOS, CHoCH, Liquidity, or trading signals.
- Making decisions about orders, positions, or risk.

## 3. Placement and dependencies

Proposed location:

~~~text
m81/
└── integrations/
    └── freqtrade/
        ├── __init__.py
        ├── candle_adapter.py
        ├── exceptions.py
        └── diagnostics.py
~~~

The adapter may use pandas because converting a DataFrame is its integration-boundary responsibility. It may import M81 domain models and shared time utilities that are independent of Freqtrade.

Dependency rules:

- M81 domain and M81 SMC Core must not import Freqtrade, CCXT, or pandas.
- The adapter must not import Freqtrade internal classes. DataProvider is called by an outer layer, which passes the DataFrame to the adapter.
- The adapter must contain no trading logic.
- M81 configuration must not contain exchange keys or secrets.
- Each pair and timeframe is converted into a separate CandleSeries.

## 4. Public contract

Proposed interface:

~~~python
result = adapter.convert(
    dataframe=dataframe,
    pair="BTC/GBP",
    timeframe="15m",
    mode=CandleDataMode.LIVE,
    as_of=now_utc,
)

series = result.series
diagnostics = result.diagnostics
~~~

Proposed models:

~~~text
CandleDataMode
├── LIVE
└── HISTORICAL

CandleAdapterResult
├── series: CandleSeries
└── diagnostics: CandleAdapterDiagnostics
~~~

Pair and timeframe are explicit inputs. The adapter must not infer them from a strategy name, columns, or global state.

The operation is synchronous, deterministic, and performs no network or file operations. The adapter retains no state between calls.

## 5. Processing modes

### LIVE

Used for Dry-run and Live.

- as_of is required.
- as_of must be a timezone-aware UTC datetime.
- A candle is included only when its close time is no later than as_of.
- For a fixed timeframe: close_time = open_time + timeframe_duration.
- Incomplete candles are excluded.
- The adapter does not read the system clock itself; the caller supplies the evaluation time.

This makes filtering reproducible and testable. The adapter must not simply drop the last DataFrame row: the last row may already be closed.

### HISTORICAL

Used for historical data and full recalculation.

- All rows in the input set are treated as historical, i.e. closed.
- The last row is not removed merely because it is last.
- If the caller needs a point-in-time historical slice, it supplies as_of; rows with close_time later than as_of are excluded.
- During backtesting, the consumer must respect confirmed_at and must not use an event before its confirmation time.

Historical mode does not permit lookahead bias. A full historical DataFrame may contain data that was unavailable at an earlier simulation step.

## 6. Input format and conversion

Required Freqtrade columns:

| Column | Purpose |
|---|---|
| date | Candle open time |
| open | Open price |
| high | Highest price |
| low | Lowest price |
| close | Close price |
| volume | Volume |

Rules:

1. Missing any required column is an error.
2. Timestamps must be timezone-aware; a naive timestamp is not silently interpreted as UTC.
3. Timestamps are normalized to UTC.
4. Rows are sorted by date in ascending order at the adapter boundary.
5. Numeric values are converted through Decimal(str(value)); direct Decimal(float_value) is prohibited.
6. bool, NaN, Infinity, non-numeric values, and invalid OHLCV are rejected.
7. Price and volume validation follows the Candle domain model constraints.
8. Candle does not contain pair or timeframe; those values belong to CandleSeries.
9. The adapter does not round prices or volumes and does not alter source values.

V1 supports only fixed timeframes understood by the M81 Freqtrade-independent parser (seconds, minutes, hours, days, and weeks). Calendar months and other variable intervals are not supported. Open times must align to fixed timeframe boundaries in UTC. A one-week interval lasting exactly seven days (`1w` or `7d`) is anchored to Monday 00:00 UTC, matching Freqtrade.

## 7. Duplicates and time gaps

### Duplicates

After timestamp normalization:

- Fully identical rows with the same timestamp may be collapsed into one row; the number removed is reported in diagnostics.
- Different OHLCV values for the same timestamp raise ConflictingCandleError.
- Arbitrarily choosing the first or last conflicting row is prohibited.

### Time gaps

The expected next candle time is the previous open_time plus the timeframe duration.

- If the interval is greater than expected, the adapter preserves the gap and increments gap_count.
- The adapter does not create a candle for a missing interval.
- The gap is handled by M81 Core according to the agreed RESET policy.
- A synthetic candle is also passed in CandleSeries with is_synthetic=true so Core resets the current continuous sequence.

The adapter must not turn a time gap into a continuous series.

## 8. Synthetic candle detection

In Freqtrade 2026.11, missing intervals may be filled with rows whose OHLC values repeat the previous close and whose Volume is zero. Such rows do not carry a guaranteed, separate provenance marker.

Agreed conservative v1 heuristic:

- volume is zero;
- open = high = low = close;
- the price equals the previous available row's close.

A row satisfying all conditions is marked is_synthetic=true.

**Ambiguity:** a genuine zero-volume candle with an unchanged price may be indistinguishable from a fill-up candle. In v1, such a row is conservatively treated as synthetic and breaks the analysis sequence. This is an intentional trade-off in favour of avoiding a potentially invalid signal.

For the first input DataFrame row, a previous price may be unavailable. If that row has zero volume and equal OHLC values, it is also conservatively marked synthetic; diagnostics must indicate that the classification is ambiguous because the previous row is unavailable. The caller may include one additional historical row as context to apply the normal previous-close check.

If a source later provides a trustworthy candle-provenance marker, that marker should take precedence over the heuristic. No such marker is assumed in the current Freqtrade contract.

The adapter does not create synthetic candles and does not attempt to reconstruct missing intervals.

## 9. Diagnostics

CandleAdapterResult includes diagnostics as part of the conversion result.

Proposed fields:

~~~text
CandleAdapterDiagnostics
├── input_rows
├── output_rows
├── excluded_incomplete_rows
├── deduplicated_rows
├── synthetic_rows
├── ambiguous_synthetic_rows
├── gap_count
└── warnings
~~~

Diagnostics are intended for logging, testing, and data-quality analysis. They do not directly change Swing Detector decisions.

Diagnostics must not contain secrets, API keys, or unnecessary copies of market data.

## 10. Errors and failure behaviour

Proposed errors:

| Error | Condition |
|---|---|
| InvalidDataFrameError | Input object is not a compatible DataFrame |\n| MissingDataColumnError | Required column is missing or duplicated |
| InvalidTimestampError | Timestamp is missing, naive, or invalid |
| InvalidMarketDataValueError | Non-numeric, non-finite, or invalid OHLCV |
| ConflictingCandleError | Different candles share one timestamp |
| UnsupportedTimeframeError | Timeframe is not supported by M81 |
| InvalidAdapterModeError | Unknown mode or invalid as_of |
| EmptyMarketDataError | Input is empty after validation and filtering |

A conversion error must not produce a partial CandleSeries.

If the adapter cannot reliably convert data for a pair/timeframe, the calling layer must not create new entry signals based on stale or incomplete SMC analysis for that series. The error is logged with pair and timeframe context.

Open trades and orders continue to be managed by Freqtrade. An adapter error alone does not close a position or cancel an order.

## 11. Freqtrade integration points

The outer integration/strategy layer:

1. Requests the required pair and timeframe through Freqtrade DataProvider.
2. Passes the DataFrame, pair, timeframe, and mode to the adapter.
3. Supplies a single UTC as_of for the current processing pass in LIVE mode.
4. Receives CandleSeries and diagnostics.
5. Passes CandleSeries to M81 Core.
6. Publishes only events available at the corresponding point in time.

Each timeframe is processed separately for MTF. Candles from different timeframes must not be combined into one CandleSeries.

The adapter does not import DataProvider or call its methods. This allows conversion to be tested without starting Freqtrade and preserves the dependency boundary.

## 12. State, performance, and restart

- The adapter is stateless: one call converts one input DataFrame.
- The previous price for the heuristic is read from the previous row in the input set.
- For reliable classification of the first row, the caller should include one preceding candle as context when possible.
- If context is unavailable, the conservative fallback for the first flat zero-volume row applies.
- The adapter does not maintain a cache or persist checkpoints.
- Re-converting an identical DataFrame with identical parameters produces an identical CandleSeries and diagnostics.

## 13. Testing and acceptance criteria

### Unit tests

1. Conversion of standard Freqtrade columns.
2. Decimal conversion without binary-float artefacts, including values supplied in float DataFrame columns.
3. UTC timestamps and rejection of naive timestamps.
4. Missing-column error.
5. Rejection of NaN, Infinity, bool, and invalid OHLCV.
6. Sorting rows by time.
7. Removal of only fully identical duplicates.
8. Error for conflicting duplicates.
9. Detection of a time gap without creating a candle.
10. Exclusion of an incomplete candle in LIVE at the as_of boundary.
11. as_of is required in LIVE.
12. Preservation of the last candle in HISTORICAL.
13. Historical as_of slice contains no candle closing after the cutoff.
14. Recognition of a standard fill-up candle.
15. Conservative handling of an ambiguous zero-volume flat candle.
16. Diagnostics for a first row without a previous close.
17. Propagation of is_synthetic into Candle.
18. Explicit handling of an empty set after filtering.
19. Identical input produces identical output.

### Integration tests with Freqtrade 2026.11

- Obtain a DataFrame through DataProvider using a test caller.
- Convert the actual date and OHLCV representation.
- Verify fill-up behaviour in historical and live/dry-run data paths.
- Verify exclusion of the current incomplete candle.
- Pass the result to SwingDetector.calculate() and assert expected events.
- Verify that backtesting does not use events before confirmed_at.

## 14. V1 limitations and future extraction

Limitations:

- The heuristic cannot distinguish a fill-up candle from a genuine zero-volume flat candle with absolute certainty.
- Classification of the first row without previous context is less certain; the conservative fallback applies.
- The adapter does not independently detect historical exchange revisions.
- Only fixed timeframes are supported.
- The adapter is not responsible for data freshness, exchange availability, or DataProvider latency.

If M81 is later extracted from the Freqtrade process, this adapter can be replaced by an adapter for another data source. Domain Candle, CandleSeries, and SMC Core must not change because the source changes.

## 15. Design approval gate

This document records the agreed key decisions:

- Processing mode is explicit: LIVE or HISTORICAL.
- In LIVE, incomplete candles are excluded using the supplied UTC as_of.
- In HISTORICAL, the last row is not removed automatically.
- Ambiguous zero-volume flat candles are conservatively classified as synthetic.
- The adapter has no direct DataProvider access and stores no state.

The v1 design is approved and is the implementation contract. The production adapter and unit tests may be implemented within this contract. Integration checks against the real Freqtrade 2026.11 DataProvider must still be performed separately in the user's environment.

After approval, implementation must be accompanied by unit tests and integration tests against Freqtrade 2026.11. Any material contract change requires updating both Russian and English documentation.
