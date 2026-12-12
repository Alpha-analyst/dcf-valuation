"""One call that runs the whole valuation: used by both run_dcf.py and terminal.py."""
from __future__ import annotations

import copy
from pathlib import Path

import pandas as pd

from .data_sources import from_csv, from_yfinance
from .model import (build_forecast, capm_cost_of_equity, run_valuation,
                    sensitivity_table, wacc)
from .private import apply_dlom, beta_from_comparables, private_cost_of_equity

DEFAULT_SCENARIOS = {
    "bear": {"growth_shift": -0.03, "margin_shift": -0.02, "wacc_shift": 0.01,
             "terminal_growth_shift": -0.01, "multiple_shift": -0.15},
    "base": {},
    "bull": {"growth_shift": 0.02, "margin_shift": 0.015, "wacc_shift": -0.005,
             "terminal_growth_shift": 0.005, "multiple_shift": 0.10},
}


def load_company(cfg: dict, cfg_path: Path, data_override=None, ticker=None, fetch=from_yfinance):
    """Return (history, company dict) with fetched values filled in and overrides applied."""
    co = dict(cfg["company"])
    if ticker:
        co["ticker"], co["type"] = ticker, "listed"
    market = {}
    if data_override:
        hist = from_csv(data_override)
    elif co.get("data_file"):
        hist = from_csv(Path(cfg_path).parent / co["data_file"])
    elif co.get("type") == "listed" and co.get("ticker"):
        hist, market = fetch(co["ticker"])
    else:
        raise SystemExit("Give a ticker (listed) or a data_file / --data CSV (unlisted)")
    for k, v in market.items():           # config values override fetched ones
        if co.get(k) is None:
            co[k] = v
    co["name"] = co.get("name") or co.get("ticker", "Company")
    co["base_year"] = co.get("base_year") or hist.fiscal_year.iloc[-1]
    co["currency"] = co.get("currency", "INR crore")
    co.setdefault("type", "unlisted")
    for k in ("shares_outstanding_cr", "net_debt"):
        if co.get(k) is None:
            raise SystemExit(f"'{k}' is required in the config for this company")
    return hist, co


def historical_fcff(hist: pd.DataFrame) -> pd.DataFrame:
    h = hist.copy()
    h["ebit"] = h.ebitda - h.depreciation
    h["nopat"] = h.ebit * (1 - h.tax_rate)
    h["fcff"] = h.nopat + h.depreciation - h.capex - h.change_in_nwc
    h["ebitda_margin"] = h.ebitda / h.revenue
    h["revenue_growth"] = h.revenue.pct_change()
    return h


def cost_of_capital(w: dict, co: dict, tax: float) -> dict:
    """Beta: config > fetched market beta > comparables. Adds private premiums."""
    beta = w.get("beta") or co.get("beta")
    source = "config" if w.get("beta") else "market data"
    if not beta:
        dw = w["target_debt_weight"]
        beta = beta_from_comparables(w.get("comparables", []), dw / (1 - dw), tax)
        source = "re-levered median of comparables"
    ke_capm = capm_cost_of_equity(w["risk_free_rate"], beta, w["equity_risk_premium"])
    ke = private_cost_of_equity(ke_capm, w.get("size_premium", 0.0),
                                w.get("specific_risk_premium", 0.0))
    kd_after = w["pre_tax_cost_of_debt"] * (1 - tax)
    r = wacc(ke, w["pre_tax_cost_of_debt"], tax, w["target_debt_weight"])
    return dict(beta=beta, beta_source=source, ke_capm=ke_capm, ke=ke,
                kd_pre=w["pre_tax_cost_of_debt"], kd_after=kd_after,
                wd=w["target_debt_weight"], we=1 - w["target_debt_weight"], wacc=r,
                rf=w["risk_free_rate"], erp=w["equity_risk_premium"],
                size_premium=w.get("size_premium", 0.0),
                specific_premium=w.get("specific_risk_premium", 0.0))


def _core(cfg: dict, hist: pd.DataFrame, co: dict, wacc_shift: float = 0.0) -> dict:
    fcfg, term, st = cfg["forecast"], cfg["terminal"], cfg["settings"]
    fc = build_forecast(hist, fcfg, co["base_year"])
    coc = cost_of_capital(cfg["wacc"], co, fcfg["tax_rate"])
    r = coc["wacc"] + wacc_shift
    if term["perpetual_growth"] >= r:
        raise ValueError(f"Terminal growth {term['perpetual_growth']:.1%} must be below WACC {r:.1%}")
    common = dict(net_debt=co["net_debt"], shares=co["shares_outstanding_cr"],
                  mid_year=st["mid_year_convention"])
    g = run_valuation(fc, r, method="gordon", g=term["perpetual_growth"], **common)
    m = run_valuation(fc, r, method="multiple", multiple=term["exit_ev_ebitda_multiple"], **common)
    dlom = cfg.get("private", {}).get("dlom", 0.0) if co["type"] == "unlisted" else 0.0
    w_g = st.get("gordon_weight", 0.5)
    pre = w_g * g.value_per_share + (1 - w_g) * m.value_per_share
    return dict(fc=fc, coc=coc, r=r, gordon=g, multiple=m, dlom=dlom,
                blended_pre=pre, blended=apply_dlom(pre, dlom), common=common)


def scenario_cfg(cfg: dict, s: dict) -> dict:
    c = copy.deepcopy(cfg)
    f, t = c["forecast"], c["terminal"]
    f["revenue_growth"] = [x + s.get("growth_shift", 0) for x in f["revenue_growth"]]
    f["ebitda_margin"] = [x + s.get("margin_shift", 0) for x in f["ebitda_margin"]]
    t["perpetual_growth"] += s.get("terminal_growth_shift", 0)
    t["exit_ev_ebitda_multiple"] *= 1 + s.get("multiple_shift", 0)
    return c


def analyse(cfg: dict, hist: pd.DataFrame, co: dict) -> dict:
    hist_f = historical_fcff(hist)
    res = _core(cfg, hist_f, co)
    res["hist"], res["co"], res["cfg"] = hist_f, co, cfg
    res["price"] = co.get("current_share_price")
    st, term = cfg["settings"], cfg["terminal"]
    r = res["r"]
    rates = [round(r + k * st["sensitivity_wacc_step"], 4) for k in range(-2, 3)]
    growths = [round(term["perpetual_growth"] + k * st["sensitivity_growth_step"], 4)
               for k in range(-2, 3)]
    mults = [term["exit_ev_ebitda_multiple"] + k * st["sensitivity_multiple_step"]
             for k in range(-2, 3)]
    keep = 1 - res["dlom"]
    res["sens_g"] = sensitivity_table(res["fc"], rates=rates, second_axis=growths,
                                      method="gordon", **res["common"]) * keep
    res["sens_m"] = sensitivity_table(res["fc"], rates=rates, second_axis=mults,
                                      method="multiple", **res["common"]) * keep

    rows = []
    for name, s in cfg.get("scenarios", DEFAULT_SCENARIOS).items():
        sc = _core(scenario_cfg(cfg, s), hist_f, co, s.get("wacc_shift", 0))
        row = {"scenario": name, "wacc": sc["r"],
               "terminal_growth": cfg["terminal"]["perpetual_growth"] + s.get("terminal_growth_shift", 0),
               "enterprise_value": (sc["gordon"].enterprise_value + sc["multiple"].enterprise_value) / 2,
               "value_per_share": sc["blended"]}
        if res["price"]:
            row["upside"] = sc["blended"] / res["price"] - 1
        rows.append(row)
    res["scenarios"] = pd.DataFrame(rows).set_index("scenario")
    return res
