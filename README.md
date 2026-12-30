# M81 Platform

M81 is a modular, SMC-oriented trading platform built on top of Freqtrade. The initial target is spot trading, with Freqtrade handling exchange connectivity, market data delivery, order execution, trade lifecycle, backtesting and operational interfaces.

## Development status

**Actual time spent is not currently tracked.** Remaining-time figures below are engineering estimates, not calendar deadlines. The total estimate excludes extended live-market observation.

| Workstream / major subtasks | Status | Progress and verification | Remaining estimate |
|---|---|---|---:|
| Architecture and foundation — package structure, domain models, module boundaries, Freqtrade integration approach, configuration and bilingual documentation | ![Done](https://img.shields.io/badge/status-done-brightgreen) | Architecture agreed and documented; M81 Core remains independent of Freqtrade internals | — |
| Swing Detector — fractal pivots, confirmation rules, dual swings, gap handling, reconciliation and deterministic event IDs | ![Done](https://img.shields.io/badge/status-done-brightgreen) | Implemented; 18 unit tests passed | — |
| Freqtrade Candle Adapter — live/historical modes, UTC timestamps, closed-candle filtering, Decimal conversion, duplicate handling and synthetic-candle detection | ![Done](https://img.shields.io/badge/status-done-brightgreen) | Implemented; 23 unit tests passed | — |
| DataProvider Gateway — runmode mapping, public DataProvider API, evaluation-time handling, spot-only support and error handling | ![Done](https://img.shields.io/badge/status-done-brightgreen) | Implemented; 18 unit tests and 4 integration tests passed | — |
| Strategy Bridge — startup/config loading, indicator projection, confirmation timing and informative-data analysis interface | ![Validation pending](https://img.shields.io/badge/status-validation_pending-yellow) | Implemented; 11 Bridge + 7 config unit tests and 5 integration tests added, but not yet run | 1–2 h |
| BOS / CHoCH — market-structure break definitions, confirmation rules, event models and tests | ![Not started](https://img.shields.io/badge/status-not_started-lightgrey) | Design and implementation pending | 5–8 h |
| Order Blocks — detection, validity, mitigation, invalidation rules and tests | ![Not started](https://img.shields.io/badge/status-not_started-lightgrey) | Design and implementation pending | 4–7 h |
| Fair Value Gaps — detection, boundaries, mitigation rules and tests | ![Not started](https://img.shields.io/badge/status-not_started-lightgrey) | Design and implementation pending | 3–5 h |
| Liquidity Sweeps — equal highs/lows, sweep detection, confirmation rules and tests | ![Not started](https://img.shields.io/badge/status-not_started-lightgrey) | Design and implementation pending | 5–8 h |
| Premium / Discount — dealing-range definition, equilibrium and zone calculations with tests | ![Not started](https://img.shields.io/badge/status-not_started-lightgrey) | Design and implementation pending; SMC Core subtotal: 20–35 h | 3–7 h |
| MTF Specification and implementation — timeframe hierarchy and roles, event synchronization, conflict resolution, informative-data integration and lookahead-bias tests | ![Next](https://img.shields.io/badge/status-next-blue) | Integration groundwork exists; timeframe hierarchy and strategy rules are not yet approved | 8–14 h |
| Strategy Engine — entry/exit rules, setup qualification, signal confirmation, decision logic and reproducibility tests | ![Not started](https://img.shields.io/badge/status-not_started-lightgrey) | Design and implementation pending | 12–20 h |
| Risk Engine — risk per trade, position sizing, daily loss limits, exposure limits, pre-trade checks, emergency stop and recovery tests | ![Not started](https://img.shields.io/badge/status-not_started-lightgrey) | Design and implementation pending | 10–18 h |
| Backtesting and validation — historical datasets, baseline tests, fees/slippage, out-of-sample and walk-forward validation, reproducible results | ![Not started](https://img.shields.io/badge/status-not_started-lightgrey) | Planned after Strategy and Risk Engine milestones | 12–25 h |
| Dry-run and operational validation — order lifecycle, callbacks, API failures, restarts, risk checks, recovery and log monitoring | ![Not started](https://img.shields.io/badge/status-not_started-lightgrey) | Planned after backtesting and validation | 8–15 h |
| Live trading — conservative launch, monitoring and controlled expansion | ![Blocked by validation](https://img.shields.io/badge/status-after_validation-lightgrey) | Only after all validation gates are passed | — |
| **Total remaining engineering effort** | ![In development](https://img.shields.io/badge/status-in_development-orange) | **59 unit tests + 4 integration tests previously passed.** Strategy Bridge adds 18 unit + 5 integration tests; expected overall totals are 77 unit + 9 integration tests, pending execution. | **71–129 h** |

### Next steps

1. Run the Strategy Bridge unit and integration tests, run the compile check, and fix any failures.
2. Begin the BOS / CHoCH design review. As with every M81 module, agree the specification before production implementation.
3. Complete the remaining SMC Core components, then approve the MTF hierarchy and proceed to Strategy Engine design.

For every module, the workflow is: design and document → review and approval → implementation → unit/integration testing.
