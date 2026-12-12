"""Core DCF maths: forecast, WACC, terminal value, valuation and sensitivity.

All functions are pure (no file I/O) so they are easy to test and reuse.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


# ---------------------------------------------------------------- discount rate
def capm_cost_of_equity(risk_free: float, beta: float, erp: float) -> float:
    """Cost of equity = Rf + beta * equity risk premium."""
    return risk_free + beta * erp


def wacc(cost_of_equity: float, pre_tax_cost_of_debt: float,
         tax_rate: float, debt_weight: float) -> float:
    """Weighted average cost of capital with a tax shield on debt."""
    if not 0 <= debt_weight < 1:
        raise ValueError("debt_weight must be in [0, 1)")
    equity_weight = 1 - debt_weight
    after_tax_kd = pre_tax_cost_of_debt * (1 - tax_rate)
    return equity_weight * cost_of_equity + debt_weight * after_tax_kd


# --------------------------------------------------------------------- forecast
def build_forecast(history: pd.DataFrame, fc: dict, base_year: str) -> pd.DataFrame:
    """Project unlevered free cash flow (FCFF) from the last historical year.

    FCFF = EBIT * (1 - tax) + D&A - Capex - increase in net working capital
    """
    last_rev = float(history.loc[history.fiscal_year == base_year, "revenue"].iloc[0])
    start = int(base_year.replace("FY", ""))
    rows, prev_rev = [], last_rev
    for i in range(fc["years"]):
        rev = prev_rev * (1 + fc["revenue_growth"][i])
        ebitda = rev * fc["ebitda_margin"][i]
        da = rev * fc["da_pct_revenue"]
        ebit = ebitda - da
        nopat = ebit * (1 - fc["tax_rate"])
        capex = rev * fc["capex_pct_revenue"]
        d_nwc = (rev - prev_rev) * fc["nwc_pct_incremental_revenue"]
        fcff = nopat + da - capex - d_nwc
        rows.append({
            "fiscal_year": f"FY{start + i + 1}", "revenue": rev,
            "revenue_growth": fc["revenue_growth"][i], "ebitda": ebitda,
            "ebitda_margin": fc["ebitda_margin"][i], "depreciation": da,
            "ebit": ebit, "nopat": nopat, "capex": capex,
            "change_in_nwc": d_nwc, "fcff": fcff,
        })
        prev_rev = rev
    return pd.DataFrame(rows)


def discount_factors(rate: float, n: int, mid_year: bool = True) -> np.ndarray:
    """Discount factor for each forecast year (mid-year convention optional)."""
    t = np.arange(1, n + 1, dtype=float) - (0.5 if mid_year else 0.0)
    return 1 / (1 + rate) ** t


# ---------------------------------------------------------------- terminal value
def gordon_terminal_value(final_fcff: float, rate: float, g: float) -> float:
    """Terminal value at the end of the last forecast year: FCF(n+1) / (WACC - g)."""
    if g >= rate:
        raise ValueError("Terminal growth must be below the discount rate")
    return final_fcff * (1 + g) / (rate - g)


def exit_multiple_terminal_value(final_ebitda: float, multiple: float) -> float:
    """Terminal value from an EV/EBITDA exit multiple."""
    return final_ebitda * multiple


# -------------------------------------------------------------------- valuation
@dataclass
class ValuationResult:
    method: str
    pv_fcff: float
    terminal_value: float
    pv_terminal_value: float
    enterprise_value: float
    equity_value: float
    value_per_share: float
    tv_share_of_ev: float
    implied_metric: float  # implied exit multiple (Gordon) or implied growth (multiple)


def run_valuation(forecast: pd.DataFrame, rate: float, net_debt: float,
                  shares: float, *, method: str = "gordon", g: float = 0.05,
                  multiple: float = 15.0, mid_year: bool = True) -> ValuationResult:
    n = len(forecast)
    dfs = discount_factors(rate, n, mid_year)
    pv_fcff = float((forecast["fcff"].to_numpy() * dfs).sum())
    final_fcff = float(forecast["fcff"].iloc[-1])
    final_ebitda = float(forecast["ebitda"].iloc[-1])

    if method == "gordon":
        tv = gordon_terminal_value(final_fcff, rate, g)
        implied = tv / final_ebitda                      # implied EV/EBITDA
    elif method == "multiple":
        tv = exit_multiple_terminal_value(final_ebitda, multiple)
        implied = (tv * rate - final_fcff) / (tv + final_fcff)  # implied perpetual g
    else:
        raise ValueError("method must be 'gordon' or 'multiple'")

    # TV sits at the end of year n; with mid-year cash flows it is discounted n years.
    pv_tv = tv / (1 + rate) ** n
    ev = pv_fcff + pv_tv
    equity = ev - net_debt
    return ValuationResult(method, pv_fcff, tv, pv_tv, ev, equity,
                           equity / shares, pv_tv / ev, implied)


def sensitivity_table(forecast: pd.DataFrame, net_debt: float, shares: float,
                      rates: list[float], second_axis: list[float], *,
                      method: str = "gordon", mid_year: bool = True) -> pd.DataFrame:
    """Value per share across WACC (rows) and growth or exit multiple (columns)."""
    out = pd.DataFrame(index=[f"{r:.1%}" for r in rates],
                       columns=[f"{x:.1%}" if method == "gordon" else f"{x:.1f}x"
                                for x in second_axis], dtype=float)
    for r, rl in zip(rates, out.index):
        for x, cl in zip(second_axis, out.columns):
            if method == "gordon" and x >= r:
                out.loc[rl, cl] = np.nan
                continue
            kw = {"g": x} if method == "gordon" else {"multiple": x}
            res = run_valuation(forecast, r, net_debt, shares, method=method,
                                mid_year=mid_year, **kw)
            out.loc[rl, cl] = res.value_per_share
    out.index.name = "WACC"
    return out
