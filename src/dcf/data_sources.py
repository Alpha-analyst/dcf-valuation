"""Load historical financials for listed or unlisted companies.

* Listed companies: `from_yfinance("TCS.NS")` pulls the last annual statements
  from Yahoo Finance (NSE tickers end in .NS, BSE in .BO). Needs internet.
* Unlisted companies: `from_csv(path)` reads a simple template you fill in from
  the company's financial statements (see examples/unlisted_sample).

Both return a DataFrame with the same columns, so the DCF engine does not care
where the numbers came from.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

COLUMNS = ["fiscal_year", "revenue", "ebitda", "depreciation", "capex",
           "change_in_nwc", "tax_rate"]
CRORE = 1e7  # 1 crore = 10 million


def from_csv(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    missing = set(COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"{path} is missing columns: {sorted(missing)}")
    return df[COLUMNS]


def _row(frame: pd.DataFrame, *names: str) -> pd.Series:
    """First matching line item (Yahoo labels vary slightly between companies)."""
    for n in names:
        if n in frame.index:
            return frame.loc[n]
    return pd.Series(0.0, index=frame.columns)


def statements_to_history(income: pd.DataFrame, cashflow: pd.DataFrame,
                          default_tax: float = 0.2517) -> pd.DataFrame:
    """Map Yahoo-style statements (line items x dates) to the model's columns, in INR crore."""
    cols = sorted(income.columns)
    income, cashflow = income[cols], cashflow.reindex(columns=cols)
    revenue = _row(income, "Total Revenue", "Operating Revenue")
    da = _row(cashflow, "Depreciation And Amortization",
              "Depreciation Amortization Depletion").abs()
    ebitda = _row(income, "EBITDA", "Normalized EBITDA")
    if (ebitda == 0).all():
        ebitda = _row(income, "Operating Income", "EBIT") + da
    capex = _row(cashflow, "Capital Expenditure").abs()
    # Yahoo reports "Change In Working Capital" as a cash-flow effect (negative = investment)
    d_nwc = -_row(cashflow, "Change In Working Capital")
    tax = _row(income, "Tax Rate For Calcs").replace(0, default_tax).fillna(default_tax)
    out = pd.DataFrame({
        "fiscal_year": [f"FY{pd.Timestamp(c).year}" for c in cols],
        "revenue": (revenue / CRORE).values,
        "ebitda": (ebitda / CRORE).values,
        "depreciation": (da / CRORE).values,
        "capex": (capex / CRORE).values,
        "change_in_nwc": (d_nwc / CRORE).values,
        "tax_rate": tax.values,
    })
    return out.dropna(subset=["revenue"]).query("revenue > 0").reset_index(drop=True)


def from_yfinance(ticker: str) -> tuple[pd.DataFrame, dict]:
    """Return (history, market_data) for a listed company. Amounts in INR crore."""
    try:
        import yfinance as yf
    except ImportError as e:  # pragma: no cover
        raise SystemExit("pip install yfinance to fetch listed-company data") from e
    t = yf.Ticker(ticker)
    hist = statements_to_history(t.financials, t.cashflow)
    if hist.empty:
        raise SystemExit(f"No annual financials found for {ticker}")
    info = t.info or {}
    market = {
        "name": info.get("longName", ticker),
        "shares_outstanding_cr": (info.get("sharesOutstanding") or 0) / CRORE,
        "net_debt": ((info.get("totalDebt") or 0) - (info.get("totalCash") or 0)) / CRORE,
        "current_share_price": info.get("currentPrice") or info.get("regularMarketPrice"),
        "beta": info.get("beta"),
    }
    return hist, market
