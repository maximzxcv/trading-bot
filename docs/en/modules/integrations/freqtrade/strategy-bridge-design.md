# M81 — Freqtrade Strategy Bridge

**Status:** Approved v1 design; implementation committed, test execution pending  
**Version:** 0.1.0-draft  
**Target API:** Freqtrade 2026.11 | **Market:** Spot-first

## 1. Purpose

The Strategy Bridge is the thin orchestration layer between the Freqtrade strategy lifecycle and M81 Core. It accepts candle DataFrames already supplied by Freqtrade, converts each pair/timeframe independently into M81 domain data, runs the selected M81 analysis, and exposes confirmed results to the Freqtrade strategy.

It does not make trading decisions, create orders, or replace Freqtrade lifecycle functionality.

## 2. V1 scope

In scope:
- Initialize the M81 integration once from the strategy startup hook.
- Process the main pair/timeframe DataFrame in populate_indicators().
- Reuse the existing Candle Adapter and Swing Detector.
- Preserve confirmation timing and prevent pivot-time lookahead.
- Expose stable M81 analysis columns for later Strategy Engine logic.
- Reuse the same analysis entry point for separately supplied informative DataFrames.
- Keep M81 Core independent of Freqtrade.
- Use stateless full-history calculation in v1.

Out of scope:
- Entry/exit rules and actual trading.
- Strategy Engine, BOS/CHoCH, Order Blocks, FVG, Liquidity, Risk Engine.
- Orders, position sizing, stoploss, ROI, trade persistence.
- Selecting the MTF hierarchy, actual pairs, or timeframes.
- An independent MTF service or cache.
- Re-fetching the main DataFrame through DataProvider Gateway.
- Persisting SwingDetectorState or SwingEvent history.

V1 is analysis-only. Swing High/Low events must not directly become trade signals. Entry and exit signals remain disabled until a separate Strategy Engine design is approved.

## 3. Placement and dependency boundary

Proposed structure:

~~~text
m81/
└── integrations/freqtrade/
    ├── candle_adapter.py
    ├── data_provider_gateway.py
    └── strategy_bridge.py          # new

user_data/strategies/
└── M81Strategy.py                  # thin Freqtrade IStrategy entry point

tests/
├── unit/integrations/freqtrade/test_strategy_bridge.py
└── integration/freqtrade/test_strategy_bridge.py

docs/
├── en/modules/integrations/freqtrade/strategy-bridge-design.md
└── ru/modules/integrations/freqtrade/strategy-bridge-design.md
~~~

Dependency rules:
- M81 domain and SMC Core do not import Freqtrade.
- M81StrategyBridge may use the existing adapter and M81 Core types, but must not subclass IStrategy or depend on Freqtrade internals.
- Only the strategy entry-point file imports Freqtrade strategy classes.
- The bridge accepts DataFrame-like inputs; it does not obtain exchange data itself.
- Freqtrade owns connectivity, pair/timeframe registration, candle refresh, strategy lifecycle, execution and trade persistence.
- DataProvider Gateway remains a separate point-in-time retrieval component. It is not used to fetch the main DataFrame a second time.

## 4. Freqtrade lifecycle mapping

| Freqtrade hook | V1 responsibility | M81 action |
|---|---|---|
| bot_start() | One-time initialization; DataProvider is already set | Load/validate M81 config; create M81StrategyBridge |
| populate_indicators(dataframe, metadata) | Vectorized analysis for one pair | Analyze supplied main DataFrame; return enriched DataFrame |
| populate_indicators_* informative hook | Analysis of one declared informative pair/timeframe | Analyze that raw informative DataFrame separately |
| populate_entry_trend() | Entry signal construction | No M81 trade rules; keep entry disabled |
| populate_exit_trend() | Exit signal construction | No M81 trade rules; keep exit disabled |
| bot_loop_start(current_time) | One call per bot loop, not per pair | No pair-specific SMC batch analysis in v1 |
| custom_* / order callbacks | Trade/order-specific runtime decisions | Out of v1 scope |

Freqtrade calls populate_indicators(), populate_entry_trend(), and populate_exit_trend() in a vectorized manner; in backtesting these functions are called once per pair before the per-candle simulation. bot_loop_start() is called once per live/dry-run iteration and once per candle in backtesting/hyperopt. Pair-specific batch analysis therefore belongs in populate_indicators(), not bot_loop_start().

bot_start() runs once after strategy construction and after DataProvider and wallets have been set. It is the startup point for loading M81 configuration and constructing the bridge.

## 5. Candle and time semantics

### Main pair/timeframe

Freqtrade supplies the main pair/timeframe DataFrame directly to populate_indicators(). This is the source of truth for that series. Freqtrade 2026.11 documents that incomplete/unfinished candles are not stored in the strategy DataFrame; only finished candles are available.

The bridge converts the supplied batch using:

~~~python
adapter.convert(
    dataframe=dataframe,
    pair=pair,
    timeframe=timeframe,
    mode=CandleDataMode.HISTORICAL,
    as_of=None,
)
~~~

Here HISTORICAL describes a closed-candle batch, not the current Freqtrade runmode. It is used for full vectorized history in live, dry-run, backtesting, and hyperopt. LIVE mode with explicit UTC evaluation_time remains for point-in-time Gateway calls.

The bridge must not call DataProvider.get_pair_dataframe() for the same main pair/timeframe: Freqtrade has already supplied the DataFrame.

### Swing confirmation and no-lookahead mapping

Swing Detector provides:
- pivot_candle_open_time — where the price extreme occurred;
- confirmation_candle_open_time — the final right-side candle;
- confirmed_at — the close time of that confirmation candle.

A confirmed event must be projected onto the DataFrame row whose date/open time equals confirmation_candle_open_time, never onto the pivot row. The strategy must not see the event before the confirmation candle closes.

Example: for 15m, if the pivot is at 10:30 and the final right-side candle opens at 11:00, the event is exposed on the 11:00 row after that candle closes (confirmed_at 11:15). The 10:30 pivot row must not carry a confirmed-event marker.

If an event cannot be matched to its confirmation row, the bridge raises a contextual integration error. It must not silently move the event to another row.

## 6. MTF handling

Each pair/timeframe is a separate CandleSeries and is analyzed independently.

For v1, Freqtrade's @informative decorator is the preferred way to supply fixed informative timeframes or fixed informative assets. Each informative method receives its own raw DataFrame and calls the same bridge analysis method. Freqtrade then performs the informative merge and availability alignment.

Rules:
1. Never pass an already merged/forward-filled multi-timeframe DataFrame into Swing Detector as one candle series.
2. Run M81 analysis on original OHLCV rows for each informative timeframe.
3. Preserve pair and timeframe on each CandleSeries and SwingEvent.
4. Do not apply a second manual timestamp shift after Freqtrade's informative merge.
5. For the standard informative merge/decorator, the informative timeframe must be equal to or higher than the strategy timeframe.
6. The actual MTF hierarchy and pair list belong to a later strategy/MTF specification.

Manual dynamic informative-pair orchestration and lower-timeframe aggregation are not part of Strategy Bridge v1.

The existing DataProvider Gateway remains available for callback-driven point-in-time requests with explicit evaluation_time. It is not the batch path for populate_indicators(). Freqtrade documents that, during hyperopt, DataProvider use is limited to populate_indicators(); it must not be called from populate_entry_trend() or populate_exit_trend().

## 7. Proposed public contract

The bridge is a composition object, not an IStrategy subclass.

~~~python
class M81StrategyBridge:
    def __init__(
        self,
        *,
        swing_config: SwingConfig,
        candle_adapter: FreqtradeCandleAdapter | None = None,
        swing_detector: SwingDetector | None = None,
    ) -> None:
        ...

    def analyze_dataframe(
        self,
        dataframe,
        *,
        pair: str,
        timeframe: str,
    ) -> M81StrategyAnalysisResult:
        ...
~~~

Proposed result:

~~~text
M81StrategyAnalysisResult
├── dataframe                 # copied/enriched Freqtrade DataFrame
├── candle_diagnostics        # CandleAdapterDiagnostics
└── swing_result              # SwingCalculationResult
    ├── events                 # authoritative Decimal-valued SwingEvents
    └── state                  # ephemeral calculation state
~~~

The result retains authoritative SwingEvent objects (Decimal prices, event IDs, pivot and confirmation timestamps) and the DataFrame representation required by Freqtrade. Adapter diagnostics must be preserved.

### Proposed DataFrame columns

| Column | Type | Meaning |
|---|---|---|
| m81_swing_high | bool | True on the confirmation row for a confirmed Swing High |
| m81_swing_low | bool | True on the confirmation row for a confirmed Swing Low |
| m81_swing_high_price | float / NaN | Pivot high price projected onto the confirmation row |
| m81_swing_low_price | float / NaN | Pivot low price projected onto the confirmation row |

Price columns are a Pandas/Freqtrade projection for downstream vectorized processing. SwingEvent objects remain the authoritative Decimal representation. Both flags may be True on the same row for a dual swing.

The bridge returns an enriched copy and does not mutate the caller's DataFrame in place. Column names are proposed public v1 API and require approval.

## 8. Configuration and startup

The Freqtrade strategy entry point loads the tracked M81 configuration from the configured user_data directory during bot_start(). It validates the document and creates SwingConfig through SwingConfig.from_mapping().

The bridge receives a validated SwingConfig; it does not read files, inspect the working directory, or silently substitute defaults.

A missing file, invalid JSON, unsupported config version, or invalid Swing configuration fails startup with a clear configuration error. No secrets belong in config.m81.json.

The strategy entry point remains thin: load configuration, construct the bridge once, delegate each supplied DataFrame, return the resulting DataFrame, and provide safe no-trade signal columns. It adds no trading rules at this stage.

## 9. State, caching and performance

V1 uses full-history calculation on the closed-candle DataFrame supplied by Freqtrade.

- No per-pair DataFrame cache.
- No persistence of SwingDetectorState or SwingEvents.
- No independent TTL/LRU cache.
- SwingCalculationResult.state is returned for diagnostics/testing only and is not restart-persistent.
- Freqtrade's process_only_new_candles default remains enabled unless separately changed by an approved requirement.

This is the simplest deterministic integration. Repeated full-history calculations may become costly as history grows; measure with representative pair/timeframe counts before introducing incremental state. A future state manager must separately define restart bootstrap, gaps, historical corrections and per-pair/timeframe concurrency.

## 10. Errors and failure behavior

- DataFrame, timestamp, OHLCV, duplicate-candle and timeframe errors propagate with pair/timeframe context.
- Swing Detector validation errors are not converted into an empty successful result.
- Insufficient history is valid and may produce zero events.
- A missing confirmation row is an integration error.
- Invalid M81 configuration fails startup.
- No stale prior result or cached analysis is substituted after failure.
- Analysis must not grant entry/exit permission as a side effect.

The Freqtrade wrapper must never convert a failed M81 calculation into a positive trade signal. Exact operational handling of callback exceptions will be verified in integration tests.

## 11. Tests and acceptance criteria

### Unit tests (without importing Freqtrade)

1. Main DataFrame converts in HISTORICAL mode with no as_of in all runmodes.
2. Pair and timeframe pass through exactly.
3. Input DataFrame is not mutated.
4. Events project by confirmation_candle_open_time, never pivot_candle_open_time.
5. Missing confirmation row raises an integration error.
6. Dual swing sets both flags on one confirmation row.
7. Decimal event prices remain available in SwingCalculationResult.
8. Projected columns have documented values and dtypes.
9. Adapter diagnostics are preserved.
10. Insufficient history and candle gaps follow existing adapter/detector rules.
11. Each pair/timeframe invocation is independent; no hidden cache.
12. Invalid inputs and Core errors propagate.

### Integration tests (Docker, Freqtrade 2026.11)

1. Thin M81Strategy IStrategy class is discoverable/loadable by Freqtrade.
2. bot_start() initializes the bridge after DataProvider is available.
3. populate_indicators() processes the main DataFrame without a duplicate DataProvider request.
4. Swing High/Low appears only on the confirmation row.
5. At least one @informative timeframe is analyzed separately and merged without exposing an unfinished/future higher-timeframe candle.
6. populate_entry_trend() and populate_exit_trend() remain no-trade in this stage.
7. The path works in backtest-mode runtime with fixture/history data and no exchange credentials.

Unit tests remain runnable in M81's development environment without Freqtrade. Freqtrade-dependent integration tests run in the pinned Docker image.

Acceptance:
- Only the thin user_data strategy entry point imports Freqtrade strategy classes.
- Bridge and M81 Core remain testable without Freqtrade.
- Main pair data is consumed once from the DataFrame supplied by Freqtrade.
- Events become visible no earlier than the close of the confirmation candle.
- Every MTF series is processed independently on original OHLCV.
- No trading rules or orders are introduced in this stage.
- No additional database, service, or cache is introduced.

## 12. Future extraction

The bridge depends on explicit domain/analysis contracts, not the Freqtrade runtime lifecycle. If M81 is later extracted, the analysis method can be reused behind another data adapter. Only the Freqtrade strategy entry point, callback wiring and DataFrame projection need replacement.

Potential future modules—MTF coordinator, incremental state manager, Strategy Engine and Risk Engine—require separate designs and approval.

## 13. Approval and implementation decisions

The user approved the v1 design. The following decisions are the implementation baseline:
1. M81StrategyBridge is a composition-based component in m81/integrations/freqtrade.
2. bot_start() loads and validates M81 config; populate_indicators() analyzes the supplied main DataFrame.
3. The full closed-candle batch is converted with HISTORICAL and no as_of, regardless of Freqtrade runmode.
4. Events are projected by confirmation_candle_open_time.
5. The four documented DataFrame columns form the v1 projection API.
6. @informative is the selected mechanism for fixed higher-timeframe inputs, but no production HTF is activated until the actual timeframe hierarchy is separately selected.
7. Analysis-only/no-trade behavior remains in place until Strategy Engine rules are designed.
8. Full-history stateless calculation is used in v1.

The production M81Strategy wrapper exposes analyze_informative_dataframe() for future @informative-decorated methods. It deliberately does not hardcode a higher timeframe. The integration test uses a test-only subclass with @informative("1h") to exercise Freqtrade's real informative merge without selecting the production MTF hierarchy.

The strategy's current class-level timeframe value of "15m" is a scaffold default only. It is not an approved final trading timeframe and must be explicitly finalized or overridden before operational use.

## 14. Verified Freqtrade 2026.11 sources

- Lifecycle and backtesting call sequence: https://www.freqtrade.io/en/2026.11/bot-basics/
- Strategy callbacks and bot_start()/bot_loop_start(): https://www.freqtrade.io/en/2026.11/strategy-callbacks/
- Strategy customization, DataProvider limits and informative pairs: https://www.freqtrade.io/en/2026.11/strategy-customization/
- IStrategy API source (tag 2026.11): https://github.com/freqtrade/freqtrade/blob/2026.11/freqtrade/strategy/interface.py


## 15. Implementation status

Implemented files:
- \`m81/integrations/freqtrade/strategy_bridge.py\` — closed-candle batch analysis, DataFrame projection, diagnostics preservation, and confirmation-row validation.
- \`m81/integrations/freqtrade/strategy_config.py\` — strict loading and validation of \`user_data/config.m81.json\`.
- \`user_data/strategies/M81Strategy.py\` — thin Freqtrade IStrategy wrapper; entry and exit signals remain disabled.
- \`m81/integrations/freqtrade/exceptions.py\` and \`__init__.py\` — bridge errors and public exports.

Tests added:
- \`tests/unit/integrations/freqtrade/test_strategy_bridge.py\` — 11 tests.
- \`tests/unit/integrations/freqtrade/test_strategy_config.py\` — 7 tests.
- \`tests/integration/freqtrade/test_strategy_bridge.py\` — 5 Docker integration tests, including StrategyResolver loading and a test-only @informative strategy.

The prior baseline is user-confirmed: 59 unit tests passed, and 4 DataProvider integration tests passed in Docker with Freqtrade 2026.11. The new tests have been committed but have not yet been executed in the user's environment. Expected totals after this change: 77 unit tests and 9 integration tests.

Unit tests:
\`\`\`bash
source .venv/bin/activate
python -m unittest discover -s tests/unit -t . -v
\`\`\`

Docker integration tests:
\`\`\`bash
docker run --rm \\
  -v "$PWD:/workspace" \\
  -w /workspace \\
  --entrypoint python \\
  freqtradeorg/freqtrade:2026.11 \\
  -m unittest discover -s tests/integration -t . -v
\`\`\`

The integration suite stubs only market-data retrieval boundaries; it does not connect to Kraken. A connected-exchange dry-run remains a separate operational validation step.
