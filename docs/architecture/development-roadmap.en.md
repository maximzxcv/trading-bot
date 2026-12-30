# M81 Platform — Development Roadmap

**Status:** Proposed sequence based on the agreed architecture  
**Scope:** Initial Spot release using Freqtrade and Kraken

## Mandatory design gate for every M81 module

Before implementation of any M81 module begins, discuss and agree its detailed architecture and principles. This applies individually to SMC Core, Strategy Engine, Risk Engine, shared domain models and the Freqtrade integration layer.

The module design review must cover:
- Purpose, scope and non-goals.
- Responsibilities and boundaries.
- Interfaces, inputs, outputs and data models.
- Dependencies and dependency rules.
- Algorithms, business rules and configuration.
- State management, error handling and failure modes.
- Unit/integration tests and acceptance criteria.
- Freqtrade-specific integration, where applicable.
- Future extraction considerations.

Do not start production implementation until the design is agreed. Update the bilingual documentation when an agreed design decision changes.

## Phase 1 — Architecture foundation
- Inspect the existing project, Freqtrade version, configuration and dependencies.
- Confirm supported Freqtrade integration points.
- Establish the M81 Python package structure.
- Define domain models and module contracts.
- Implement a thin Freqtrade integration layer.
- Establish unit and integration test conventions.

**Exit criteria:** M81 modules can be tested independently and a minimal Freqtrade strategy can call the integration layer.

## Phase 2 — SMC Core
- Specify swing detection and confirmation rules.
- Implement BOS and CHoCH.
- Implement Order Block detection and invalidation.
- Implement FVG detection and validity rules.
- Implement Liquidity Sweep detection.
- Define Premium / Discount calculations.
- Add deterministic unit tests and historical scenarios.
- Check for lookahead bias and unintended repainting.

**Exit criteria:** Every SMC component has documented rules and passing tests on known scenarios.

## Phase 3 — Multi-timeframe and Strategy Engine
- Define the role of each timeframe.
- Integrate Freqtrade informative data / DataProvider.
- Specify actual entry and exit rules.
- Define signal confirmation, conflict handling and optional scoring.
- Implement strategy logic using M81 domain models.
- Check consistency in backtesting and dry-run.

**Exit criteria:** The strategy produces explainable, reproducible signals from historical and current data.

## Phase 4 — Risk Engine
- Specify risk per trade and position sizing.
- Define daily loss and portfolio exposure limits.
- Decide which protections use native Freqtrade features and which require M81 logic.
- Implement pre-trade validation.
- Define emergency-stop behavior.
- Test restart and trade-state reconciliation scenarios.

**Exit criteria:** Every new entry is checked against agreed risk rules; failures block unsafe new entries.

## Phase 5 — Backtesting and validation
- Prepare reliable historical data for selected pairs and timeframes.
- Run baseline backtests.
- Check fees, slippage and execution assumptions.
- Perform out-of-sample tests.
- Perform walk-forward validation.
- Investigate discrepancies and overfitting.
- Record reproducible test configurations and results.

**Exit criteria:** Results are reproducible and limitations documented. Profitability is not inferred from a single backtest.

## Phase 6 — Dry-run and operational validation
- Run the strategy in Freqtrade dry-run.
- Validate order lifecycle and callbacks.
- Test exchange/API disconnections and restarts.
- Verify risk limits and emergency stop.
- Check state consistency after recovery.
- Monitor logs and operational health.

**Exit criteria:** The system behaves predictably in normal operation and tested failure scenarios.

## Phase 7 — Live trading
- Start only after validation gates are met.
- Begin with conservative exposure.
- Monitor orders, positions, risk controls and discrepancies.
- Expand only when supported by operational evidence.

## Deferred capabilities
Not required for the initial release: independent Market Data service, multiple simultaneously active exchanges, Redis Streams, separate M81 application/microservices, custom M81 dashboard, Futures and AI analysis. Revisit only when concrete requirements justify them.
