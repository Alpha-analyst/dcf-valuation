# DCF valuation summary: Ganga Packaged Foods Pvt Ltd (hypothetical)

All amounts in INR crore unless stated. Inputs are assumptions from `unlisted_sample/assumptions.json`.

## Discount rate
| Item | Value |
|---|---|
| Company type | unlisted |
| Risk-free rate / equity risk premium | 7.00% / 7.00% |
| Beta | 0.91 (re-levered median of comparables) |
| Cost of equity (CAPM) | 13.34% |
| Size + company-specific premium | 5.00% |
| Cost of equity used | 18.34% |
| Cost of debt: pre-tax / after-tax | 10.50% / 7.86% |
| Weights: equity / debt | 80% / 20% |
| **WACC** | **16.24%** |

## Valuation
| Line | Gordon growth (5.0%) | Exit multiple (7.0x) |
|---|---|---|
| PV of forecast FCFF | 72.9 | 72.9 |
| Terminal value | 256.6 | 459.1 |
| PV of terminal value | 120.9 | 216.3 |
| Enterprise value | 193.8 | 289.3 |
| Less: net debt | -18.0 | -18.0 |
| Equity value | 175.8 | 271.3 |
| **Value per share (INR)** | **352** | **543** |
| Terminal value share of EV | 62% | 75% |
| Cross-check | implied exit multiple 3.9x | implied perpetual growth 9.7% |

**Blended value per share:** INR 447, less a 20% marketability discount (DLOM) = **INR 358** (equity value INR 178.8 cr).

## Scenarios (bear / base / bull)
| scenario   | wacc   | terminal_growth   |   enterprise_value |   value_per_share |
|:-----------|:-------|:------------------|-------------------:|------------------:|
| bear       | 17.2%  | 4.0%              |              156.4 |               221 |
| base       | 16.2%  | 5.0%              |              241.5 |               358 |
| bull       | 15.7%  | 5.5%              |              318.4 |               481 |

## Sensitivity: value per share, WACC vs terminal growth (after any DLOM)
| WACC   |   4.0% |   4.5% |   5.0% |   5.5% |   6.0% |
|:-------|-------:|-------:|-------:|-------:|-------:|
| 14.2%  |    322 |    335 |    350 |    366 |    384 |
| 15.2%  |    291 |    301 |    312 |    325 |    339 |
| 16.2%  |    264 |    272 |    281 |    291 |    302 |
| 17.2%  |    241 |    248 |    256 |    264 |    273 |
| 18.2%  |    222 |    228 |    234 |    241 |    248 |

## Sensitivity: value per share, WACC vs exit EV/EBITDA (after any DLOM)
| WACC   |   5.0x |   6.0x |   7.0x |   8.0x |   9.0x |
|:-------|-------:|-------:|-------:|-------:|-------:|
| 14.2%  |    363 |    417 |    471 |    525 |    578 |
| 15.2%  |    349 |    400 |    452 |    504 |    555 |
| 16.2%  |    335 |    385 |    434 |    484 |    533 |
| 17.2%  |    322 |    370 |    417 |    464 |    512 |
| 18.2%  |    310 |    356 |    401 |    446 |    492 |
