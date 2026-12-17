# DCF Valuation Engine: listed and unlisted companies

> This project is **Episode 6: The fog of terminal value** of [Alpha Analyst](https://alpha-analyst.github.io/#ep-dcf-valuation), my portfolio told as a manga.

A Python discounted cash flow (DCF) model that values **any company**:

- **Listed** (NSE/BSE or any Yahoo Finance ticker): pulls annual financials, shares, net debt, price and beta by ticker. Every fetched number can be overridden.
- **Unlisted / private**: reads a simple CSV of historical financials and adds the adjustments private valuations need: beta from listed comparables, a size and company-specific risk premium, and a discount for lack of marketability (DLOM).

Two ways to use it:

- **Alpha DCF Workspace** (`streamlit run app.py`): a modern dark dashboard with KPI tiles, live sliders for every driver, an FCF chart, an EV-to-equity waterfall, sensitivity heatmaps and a bear/base/bull switch.
- **Command line** (`python run_dcf.py ...`): writes a valuation summary, forecast tables, scenarios, two sensitivity grids and a one-page chart.

![DCF dashboard](output/unlisted_sample_ganga_foods/dcf_dashboard.png)

## Method

1. **Historical FCFF** = EBIT × (1 − tax) + D&A − Capex − ΔNWC
2. **Forecast** 5 years from revenue growth, EBITDA margin, D&A %, capex % and NWC % of incremental revenue.
3. **Discount rate**
   - Cost of equity (CAPM) = Rf + β × ERP
   - Private build-up: + size premium + company-specific premium
   - β source, in order: your config → market beta (listed) → median of comparables unlevered and re-levered with Hamada at target D/E
   - WACC = We × Ke + Wd × Kd × (1 − t)
4. **Terminal value**, two ways, each cross-checked against the other:
   - Gordon growth: FCF(n+1) / (WACC − g) → shows the implied EV/EBITDA
   - Exit multiple: EBITDA(n) × multiple → shows the implied perpetual growth
5. **Enterprise value** = PV(FCFF, mid-year convention) + PV(TV) → less net debt → equity value → per share.
6. **Blend** the two methods (50/50 by default) and, for private companies, apply DLOM.
7. **Sensitivity**: value per share across WACC × terminal growth and WACC × exit multiple.
8. **Scenarios**: bear / base / bull shift growth, margins, WACC, terminal growth and exit multiple together.

## Every DCF parameter, in one line each

| Parameter | What it does in the model |
|---|---|
| Revenue growth (per year) | Drives revenue, the base for every other line. |
| EBITDA margin (per year) | Operating profit before D&A as a share of revenue. |
| D&A % revenue | Non-cash charge: lowers EBIT (so tax), then added back to cash flow. |
| EBIT | EBITDA − D&A; the taxable operating profit. |
| Tax rate | Applied to EBIT to get NOPAT (India new regime ≈ 25.17%). |
| Capex % revenue | Cash spent on fixed assets; subtracted from cash flow. |
| NWC % of incremental revenue | Cash tied up in receivables and inventory as the company grows. |
| FCFF | NOPAT + D&A − Capex − ΔNWC: cash available to all capital providers. |
| Risk-free rate | 10-year Government of India bond yield (assumed 7%). |
| Equity risk premium | Extra return investors want for equities over bonds. |
| Beta (levered) | Stock's market risk. Listed: fetched; private: from comparables. |
| Unlevered beta (Hamada) | βu = βl / (1 + (1 − t) × D/E); removes peers' debt effect before re-levering. |
| Size premium | Extra return for small companies (private build-up). |
| Company-specific premium | Extra return for key-person, customer-concentration or governance risk. |
| Cost of equity | Rf + β × ERP (+ premiums for private companies). |
| Cost of debt, pre-tax and after-tax | Borrowing rate; after-tax = Kd × (1 − t) because interest is tax-deductible. |
| Capital structure weights | Target debt and equity shares of total capital. |
| WACC | Weighted cost of capital used to discount FCFF. |
| Mid-year convention | Discounts each year's cash flow at mid-year, since cash arrives through the year. |
| Terminal growth (g) | Long-run growth after year 5; the model refuses g ≥ WACC. |
| Exit EV/EBITDA multiple | Alternative terminal value: what a buyer would pay at year 5. |
| Terminal value share of EV | Warning light: above ~75–80% the value rests mostly on the far future. |
| Net debt | Debt − cash; subtracted from EV to reach equity (negative = net cash adds value). |
| Shares outstanding | Converts equity value to value per share (in crore). |
| DLOM | Haircut for private shares that cannot be sold easily (typically 15–30%). |
| Upside / downside | Value per share ÷ market price − 1 (listed companies). |
| Sensitivity tables | Show how value moves with WACC, g and exit multiple. |
| Scenarios | Bear/base/bull bundles of the drivers above. |

## Project layout

```
app.py                        Alpha DCF Workspace dashboard (Streamlit + Plotly)
run_dcf.py                    command-line entry point
src/dcf/engine.py             runs the full valuation, scenarios and sensitivities
src/dcf/model.py              forecast, WACC, terminal value, valuation, sensitivity
src/dcf/private.py            beta un/re-levering, size premium, DLOM
src/dcf/data_sources.py       Yahoo Finance fetch (listed) and CSV loader (unlisted)
examples/listed_nse/          ticker-driven config (Hindustan Unilever as default)
examples/unlisted_sample/     hypothetical private company: config + financials CSV
tests/                        unit and end-to-end tests (pytest)
output/                       generated results
```

## How to run

```bash
pip install -r requirements.txt

# Dashboard (opens in your browser)
streamlit run app.py

# Unlisted company from a CSV
python run_dcf.py examples/unlisted_sample/assumptions.json

# Listed company by ticker (needs internet)
python run_dcf.py examples/listed_nse/assumptions.json
python run_dcf.py examples/listed_nse/assumptions.json --ticker TCS.NS

# Any company with your own financials (manual override)
python run_dcf.py my_assumptions.json --data my_financials.csv

pytest -q
```

Results land in `output/<company>/`: `valuation_summary.md`, `forecast.csv`, `historical_fcff.csv`, `sensitivity_wacc_vs_growth.csv`, `sensitivity_wacc_vs_exit_multiple.csv` and `scenarios.csv` and `dcf_dashboard.png`.

### Inputs

`historical_financials.csv` (INR crore): `fiscal_year, revenue, ebitda, depreciation, capex, change_in_nwc, tax_rate`.

`assumptions.json` sections: `company` (type, ticker or data file, shares in crore, net debt, price), `forecast` (yearly growth and margin paths), `wacc`, `terminal`, `private` (DLOM) and `settings`. **Every value in the configs is an assumption; change them to fit your view of the business.**

## Worked example 1: unlisted company (hypothetical)

*Ganga Packaged Foods Pvt Ltd* is a made-up private snacks maker with ₹236 cr revenue (FY2026). Peers' betas (0.75 / 0.90 / 0.82) are unlevered, the median is re-levered at 25% D/E, then a 3% size premium and 2% company-specific premium are added.

| Item | Value |
|---|---|
| Beta (re-levered comparables) | 0.91 |
| Cost of equity: CAPM → build-up | 13.3% → 18.3% |
| WACC | 16.2% |
| Value per share: Gordon (g = 5%) | ₹352 |
| Value per share: exit multiple (7x EBITDA) | ₹543 |
| Blended, after 20% DLOM | **₹358** (equity ≈ ₹179 cr) |
| Scenarios: bear / base / bull | ₹221 / ₹358 / ₹481 |

Full output: [`output/unlisted_sample_ganga_foods/valuation_summary.md`](output/unlisted_sample_ganga_foods/valuation_summary.md).

**Reading the cross-check:** the Gordon case implies only ~4x EV/EBITDA, while 7x implies ~10% growth forever. That gap is the point of showing both: at a 16% discount rate, a 7x exit is aggressive, so the lower Gordon value is the more defensible anchor.

## Worked example 2: listed company (NSE)

```bash
python run_dcf.py examples/listed_nse/assumptions.json            # HINDUNILVR.NS
python run_dcf.py examples/listed_nse/assumptions.json --ticker INFY.NS
```

History, shares outstanding, net debt, current price and beta come from Yahoo Finance; the summary then shows upside or downside against the market price. Forecast drivers in the config (8–9% growth, ~24% EBITDA margin, 5.5% terminal growth, 35x exit) are illustrative assumptions for an FMCG leader: set your own for each company.

## Limitations

- Yahoo Finance data can have gaps or label changes; check the fetched `historical_fcff.csv` and override with `--data` if needed.
- Banks and insurers need a dividend or FCFE model, not FCFF.
- Net debt excludes leases, minorities and investments unless you add them in the config.
- FCFE (cash flow to equity) is not modelled; the engine values the firm with FCFF.
- This is a learning and portfolio project, not investment advice.

## License

MIT
