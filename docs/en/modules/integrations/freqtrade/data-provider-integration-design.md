# M81 — Freqtrade DataProvider Integration Layer

**Status:** Approved v1 design; implementation authorized  
**Version:** 1.0.0  
**Target API version:** Freqtrade 2026.11

## 1. Purpose

The DataProvider Integration Layer is a thin integration component. It retrieves OHLCV through the public Freqtrade DataProvider API, determines the runtime mode, passes the DataFrame to the Freqtrade Candle Adapter, and returns CandleSeries with diagnostics to the calling M81 component.

~~~text
Freqtrade Strategy / Callback
        |
        | pair, timeframe, evaluation_time
        v
FreqtradeDataProviderGateway
        |
        | DataProvider.get_pair_dataframe(...)
        v
Freqtrade DataProvider
        |
        | pandas DataFrame
        v
Freqtrade Candle Adapter
        |
        | CandleSeries + diagnostics
        v
M81 Core / SMC component
~~~

The Gateway does not perform market analysis or make trading decisions.

## 2. V1 goals and boundaries

In scope:
- Use the public DataProvider.get_pair_dataframe() method.
- Read the runtime mode from DataProvider.runmode.
- Support live, dry_run, backtest, and hyperopt.
- Require an explicit evaluation_time for every point-in-time request.
- Pass the correct CandleDataMode to the Candle Adapter.
- Specify pair, timeframe, and candle_type explicitly.
- Return CandleSeries and diagnostics without losing context.
- Do not create another store, network client, or cache.
- Preserve M81 Core independence from Freqtrade.

Out of scope:
- Modifying DataProvider or accessing CCXT/Exchange directly.
- Running Swing Detector or another SMC algorithm inside the Gateway.
- Managing incremental SwingDetectorState or Swing Event history.
- Automatically registering informative pairs or merging MTF DataFrames.
- Creating entry/exit signals, managing orders, positions, or Risk Engine decisions.

The Gateway only retrieves and converts data. The calling M81 component is responsible for running Core and using its result.

## 3. Placement and dependencies

Proposed structure:

~~~text
m81/
└── integrations/
    └── freqtrade/
        ├── __init__.py
        ├── candle_adapter.py
        ├── data_provider_gateway.py
        ├── diagnostics.py
        └── exceptions.py
~~~

The only new production file in v1 is data_provider_gateway.py. Additional exceptions may be placed in the existing exceptions.py.

Rules:
- The Gateway lives in the integration layer and may know the Freqtrade API.
- The Gateway uses the existing Freqtrade Candle Adapter.
- The Candle Adapter must not access DataProvider.
- M81 domain and M81 SMC Core must not import Freqtrade.
- The Gateway must not call private DataProvider methods.
- Unit tests use a fake DataProvider implementing the minimum public contract.

## 4. Verified Freqtrade 2026.11 API

DataProvider exposes:
- runmode — runtime mode;
- get_pair_dataframe(pair, timeframe, candle_type="") — OHLCV DataFrame for a pair and timeframe.

get_pair_dataframe selects live/cached or historical sources according to runmode. Live / Dry-run uses live OHLCV, while Backtesting / Hyperopt uses historical data. During backtesting, DataProvider can restrict history to the current simulation time so callbacks do not see future candles.

The get_pair_dataframe docstring states that only pair/timeframe combinations in the pairlist or declared as informative pairs are available.

The Gateway uses only this public method. It must not call dp.ohlcv(), dp.historic_ohlcv(), private cache methods, or read historical files itself.

## 5. Gateway public contract

Proposed name: FreqtradeDataProviderGateway.

~~~python
result = gateway.load_candles(
    pair="BTC/GBP",
    timeframe="1h",
    evaluation_time=current_time,
    candle_type="spot",
)

series = result.series
diagnostics = result.diagnostics
~~~

~~~python
class FreqtradeDataProviderGateway:
    def __init__(self, data_provider, candle_adapter=None):
        ...

    def load_candles(
        self,
        *,
        pair: str,
        timeframe: str,
        evaluation_time: datetime,
        candle_type: str = "spot",
    ) -> CandleAdapterResult:
        ...
~~~

data_provider and candle_adapter are supplied through dependency injection. If no adapter is supplied, the Gateway may create a default FreqtradeCandleAdapter.

The Gateway does not obtain time by itself. evaluation_time is supplied by the callback or outer calling layer. Each call concerns one pair, one timeframe, and one candle_type. MTF requires separate requests.

## 6. Runmode mapping

The Gateway reads data_provider.runmode, not config or a global variable.

| Freqtrade runmode | CandleDataMode |
|---|---|
| live | LIVE |
| dry_run | LIVE |
| backtest | HISTORICAL |
| hyperopt | HISTORICAL |

The value may be a RunMode enum or a string; the Gateway normalizes it to its string value.

util_exchange, util_no_exchange, plot, webserver, other, and unknown values are unsupported and raise UnsupportedRunModeError. An unknown mode must not silently be treated as historical.

## 7. Time semantics

evaluation_time is required for every Gateway call, regardless of mode.

- Type: timezone-aware datetime.
- Timezone: UTC.
- The Gateway does not call the system clock.
- The Candle Adapter receives as_of=evaluation_time.

The Gateway serves a point-in-time request for a trading decision, not an arbitrary full historical dataset load. The Candle Adapter retains only candles whose close_time is no later than evaluation_time.

Example for 15m:

| Candle | Open | Close | evaluation_time | Result |
|---|---|---|---|---|
| A | 10:00 | 10:15 | 10:15 | include |
| B | 10:15 | 10:30 | 10:15 | exclude |
| C | 10:30 | 10:45 | 10:15 | exclude |

During Backtesting, DataProvider may already restrict history to simulation time. The Candle Adapter filter is an additional explicit boundary; it must not expand the range returned by DataProvider.

A full historical calculation in populate_indicators() is a separate use case and is not performed by this point-in-time Gateway. For that use case, the strategy uses the DataFrame passed directly by Freqtrade to the callback and calls the Candle Adapter in HISTORICAL mode without as_of, when required by the algorithm.

## 8. Use in a Freqtrade Strategy

### Main pair/timeframe

In populate_indicators(dataframe, metadata), Freqtrade already supplies the main pair and timeframe DataFrame. For analysis of that series, pass the DataFrame directly to the Candle Adapter. Calling dp.get_pair_dataframe() again for the same pair/timeframe is unnecessary.

The Gateway is primarily intended for point-in-time requests for additional pairs/timeframes and callbacks.

### Informative pairs and MTF

Additional pair/timeframe combinations must be declared to Freqtrade in advance through informative_pairs() or the supported @informative decorator.

The Gateway does not register pairs or manage subscriptions. Each MTF timeframe is processed through a separate load_candles() call; candles from different timeframes must not be combined into one CandleSeries.

When @informative is used, Freqtrade retrieves and merges the informative DataFrame itself. The Gateway must not duplicate that merge. A manual Gateway request is used when the strategy needs a separate domain CandleSeries in a callback or custom SMC component.

### Callback time

For callbacks that provide current_time, pass that value as evaluation_time. bot_loop_start(current_time=...) may also use it for point-in-time requests.

The standard populate_indicators() contract does not provide current_time. Therefore, the Gateway must not be called from populate_indicators() for LIVE requests while relying on system time or hidden strategy state.

## 9. Candle type and Spot-only v1

M81 v1 operates in Spot. By default, the Gateway calls:

~~~python
data_provider.get_pair_dataframe(
    pair=pair,
    timeframe=timeframe,
    candle_type="spot",
)
~~~

Other candle types — futures, funding_rate, mark, index, open interest, etc. — are outside v1. An unsupported candle_type is rejected before DataProvider is called. A funding/open-interest DataFrame must never be used accidentally as OHLCV.

## 10. Errors and failure behaviour

Proposed errors:

| Error | Condition |
|---|---|
| UnsupportedRunModeError | Runmode is unsupported |
| InvalidEvaluationTimeError | evaluation_time is missing, naive, or not UTC |
| DataProviderContractError | Expected public API is missing |
| MarketDataUnavailableError | DataProvider returned an empty DataFrame |
| UnsupportedCandleTypeError | Candle type is unsupported in v1 |

Candle Adapter errors retain their original type and context. DataProvider exceptions must not be converted into an empty result. The Gateway may add pair/timeframe context using exception chaining.

If data is unavailable or invalid, the Gateway must not return a previous series or substitute a stale cache result.

## 11. Caching, state, and performance

The Gateway is stateless in v1:
- stores no DataFrame or CandleSeries;
- stores no SwingDetectorState or Swing Events;
- creates no additional TTL/LRU cache.

DataProvider already manages its data and caching. An additional Gateway cache may hide updates or violate the backtesting time boundary.

One Gateway call performs one DataProvider request. The main DataFrame is not requested again when Freqtrade has already supplied it. Pairs not declared by the strategy are not requested. The Gateway does not merge MTF data or perform network requests.

## 12. Unit and integration tests

### Unit tests with a fake DataProvider

1. live and dry_run map to LIVE.
2. backtest and hyperopt map to HISTORICAL.
3. Unknown runmode raises an error.
4. get_pair_dataframe is called with exact pair/timeframe/candle_type.
5. Missing public method raises DataProviderContractError.
6. Empty DataFrame raises MarketDataUnavailableError.
7. evaluation_time is required and validated as UTC.
8. as_of=evaluation_time is passed to the Candle Adapter.
9. Candle Adapter errors propagate without losing their type.
10. DataProvider errors are not converted into an empty series.
11. The Gateway performs no file reads or unnecessary calls and keeps no hidden state.

### Integration tests with Freqtrade 2026.11

- Connect the real strategy.dp to the Gateway.
- Retrieve a registered informative pair/timeframe through get_pair_dataframe().
- Verify runmode in Dry-run/Live and Backtesting/Hyperopt.
- Verify the point-in-time cutoff in backtesting with evaluation_time.
- Verify availability only for registered pair/timeframe combinations.
- Verify the real Spot OHLCV DataFrame and Candle Adapter.
- End-to-end path: DataProvider → Gateway → Candle Adapter → CandleSeries → SwingDetector.

Unit tests with a fake DataProvider do not replace an integration run inside Freqtrade.

A smoke suite using the real Freqtrade DataProvider class is also included:
`tests/integration/freqtrade/test_data_provider_gateway.py`.

Run it with:

~~~bash
python -m unittest discover -s tests/integration -t . -v
~~~

The tests use the real DataProvider and its public get_pair_dataframe() method, but stub only the lower-level OHLCV retrieval methods (ohlcv / historic_ohlcv). They verify runmode routing and Gateway integration without network requests, exchange credentials, or a real Exchange. This does not replace a full Dry-run against a connected exchange.

## 13. Acceptance criteria

- Main and additional data are not mixed.
- Only the public DataProvider API is used.
- Runmode mapping is exact; unknown modes are rejected.
- Every point-in-time request is bounded by evaluation_time.
- The main DataFrame is not requested a second time unnecessarily.
- MTF combinations are declared to Freqtrade.
- Errors and diagnostics are preserved.
- Core remains independent of Freqtrade.
- Tests cover modes, time boundaries, and failure cases.

## 14. V1 limitations and future work

V1 supports Spot only, only Freqtrade-registered pairs/timeframes, only public get_pair_dataframe(), no custom cache/state, no automatic informative-pair registration, and no SMC Core invocation inside the Gateway.

Potential separate future tasks: MTF orchestrator, incremental state manager, source-health monitoring, and futures candle types. The Strategy Bridge has been designed and implemented separately.

## 15. Approval and implementation status

The v1 design has been approved by the user. The Gateway contract and v1 scope are the implementation baseline.

The Gateway implementation is in `m81/integrations/freqtrade/data_provider_gateway.py`; unit tests are in `tests/unit/integrations/freqtrade/test_data_provider_gateway.py`.

The user confirmed that the combined 59-test M81 unit suite passes in WSL and the 4 DataProvider integration smoke tests pass in Docker with Freqtrade 2026.11. These integration tests use the real DataProvider class and public API while stubbing only the lower-level OHLCV retrieval functions. A connected-exchange Dry-run remains a separate operational validation step.

Any material contract change requires updating both Russian and English documentation and tests.

## 16. Verified API sources

- DataProvider API, get_pair_dataframe(), runmode, and historical slice_date restriction:
  https://github.com/freqtrade/freqtrade/blob/2026.11/freqtrade/data/dataprovider.py
- RunMode values:
  https://github.com/freqtrade/freqtrade/blob/2026.11/freqtrade/enums/runmode.py
- Strategy callbacks and informative_pairs():
  https://github.com/freqtrade/freqtrade/blob/2026.11/freqtrade/strategy/interface.py
- Informative DataFrame retrieval and merging:
  https://github.com/freqtrade/freqtrade/blob/2026.11/freqtrade/strategy/informative_decorator.py
- DataProvider point-in-time limits during backtesting:
  https://github.com/freqtrade/freqtrade/blob/2026.11/freqtrade/optimize/backtesting.py
