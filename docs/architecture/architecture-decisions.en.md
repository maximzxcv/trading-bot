# M81 Platform — Architecture Decisions

**Status:** Agreed architectural direction; detailed design pending  
**Framework:** Freqtrade | **Language:** Python

## 1. Vision
M81 is a modular cryptocurrency trading system built on Freqtrade. M81 owns SMC analysis and differentiated strategy logic; Freqtrade provides trading infrastructure. Reuse existing Freqtrade capabilities instead of rebuilding them.

## 2. Confirmed decisions

| Area | Decision |
|---|---|
| Existing baseline | https://github.com/maximzxcv/trading-bot |
| Framework | Freqtrade |
| Architecture | Freqtrade-oriented |
| Integration | Option A: M81 runs inside the Freqtrade Python runtime |
| Initial exchange / market | Kraken / Spot |
| Futures | Future possibility, not initial scope |
| Market data | Freqtrade exchange integration and DataProvider |
| Multi-timeframe | Freqtrade informative data plus M81 analysis |
| Dashboard | FreqUI; custom M81 dashboard deferred |
| Redis Streams | Not required initially |
| Independent Market Data service | Not required initially |
| Storage | Freqtrade persistent database initially; extra storage undecided |
| Development / deployment | Local first; Docker and VPS/cloud later |
| AI | Not in initial scope; avoid provider-specific coupling |

## 3. Architecture

M81 modules run in the Freqtrade runtime and are called through a thin Freqtrade strategy integration layer.

### M81 modules
- **SMC Core:** Swing High/Low, BOS, CHoCH, Order Blocks, FVG, Liquidity Sweeps, Premium/Discount.
- **Strategy Engine:** MTF interpretation, SMC event evaluation, entry/exit rules, signal validation and optional scoring.
- **Risk Engine:** M81-specific risk calculations, limits and trade permission decisions.
- **Domain models/configuration:** internal candle, event, signal and risk models; validated configuration and logging.

### Freqtrade capabilities to reuse
Exchange connectivity, market data, historical candles, DataProvider, informative pairs, order execution, trade lifecycle, native stop-loss/ROI/trailing stop, position adjustment, backtesting, Hyperopt, dry-run, live trading and FreqUI.

### Integration layer
Keep Freqtrade-specific callbacks, DataProvider access and framework objects in a thin integration layer. Core M81 algorithms should not depend on Freqtrade internals.

## 4. Modularity rules
1. SMC Core must not import Freqtrade.
2. Core Strategy Engine must not import Freqtrade.
3. Core Risk Engine should use M81 domain models, not Freqtrade-specific objects.
4. Keep Freqtrade callbacks/adapters thin.
5. Define explicit module inputs and outputs.
6. Keep modules independently unit-testable.
7. Avoid reaching into another module's internals.
8. Do not add microservices, Redis or a separate data pipeline without demonstrated need.
9. Preserve a practical extraction path without prematurely designing a distributed system.

## 5. Module-by-module design and approval

Every M81 module must be discussed and designed before implementation begins. This is a mandatory design gate, not optional documentation.

For each module, agree and document:
- Purpose, scope and explicit non-goals.
- Responsibilities and boundaries.
- Public interfaces, inputs, outputs and domain models.
- Dependencies and allowed/forbidden dependency directions.
- Core algorithms, business rules and configuration.
- Error handling, state ownership and failure behavior.
- Testing strategy, test cases and acceptance criteria.
- Freqtrade integration points, where applicable.
- Future extraction considerations without premature infrastructure.

Review the module design together and obtain agreement before writing its production implementation. If implementation reveals a material design gap, pause, discuss the change, update the documentation and tests, then continue.

## 6. Exchange approach
Use Kraken initially through Freqtrade. Switching to another Freqtrade-supported exchange (for example Binance) should primarily require configuration and compatibility validation, not changes to SMC algorithms. Only one active exchange is required at a time. Credentials, pair selection, precision and market constraints remain outside SMC Core. Switching exchanges does not automatically migrate open orders or positions; handle existing trading state safely first.

## 7. Dashboard
Use FreqUI initially. Do not build a separate M81 dashboard in the first version. A custom dashboard and TradingView Lightweight Charts may be considered later for SMC overlays and advanced analytics.

## 8. Infrastructure and storage
Initial setup: one Freqtrade runtime containing M81, Freqtrade exchange connectivity, persistent Freqtrade database and FreqUI. Redis Streams and an independent Market Data service are out of initial scope. The technology for additional M81-specific storage is undecided.

## 9. Risks and mitigations
- **Freqtrade coupling:** isolate framework-specific code, keep callbacks thin, use domain models, test backtesting/dry-run/live separately.
- **SMC correctness:** specify algorithms and confirmation/invalidation rules; deterministic calculations, unit tests and historical scenarios; prevent lookahead bias and unintended repainting.
- **MTF alignment:** use informative data, define timeframe responsibilities, respect candle close times and test MTF behavior.
- **Risk management:** reuse native protections where sufficient; add only necessary M81-specific controls; validate entries, provide emergency-stop behavior and reconcile state after restarts. Avoid duplicate ownership of the same risk function.
- **Strategy reliability:** maintain a written strategy specification, separate signal generation from execution, version configuration and log signal decisions.
- **Backtesting validity:** unit/integration and historical scenario tests, out-of-sample and walk-forward validation, realistic fees/execution assumptions and dry-run before live.
- **Future extraction:** use independent domain models, explicit contracts, isolated integration and independent tests. Extraction will still require application lifecycle, data access and execution integration work.

## 10. Governing principle
**M81 owns trading intelligence. Freqtrade owns trading infrastructure.** Use Freqtrade wherever it already meets the requirement. Build custom functionality for M81's differentiated SMC and strategy behavior. Keep code modular, but initial infrastructure simple.
