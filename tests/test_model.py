import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from dcf import capm_cost_of_equity, gordon_terminal_value, wacc  # noqa: E402
from dcf.data_sources import statements_to_history  # noqa: E402
from dcf.private import apply_dlom, relever_beta, unlever_beta  # noqa: E402


def test_capm_and_wacc():
    ke = capm_cost_of_equity(0.07, 1.0, 0.07)
    assert ke == pytest.approx(0.14)
    assert wacc(ke, 0.10, 0.25, 0.0) == pytest.approx(0.14)
    assert wacc(0.14, 0.10, 0.25, 0.5) == pytest.approx(0.5 * 0.14 + 0.5 * 0.075)


def test_gordon_guard_and_value():
    assert gordon_terminal_value(100, 0.10, 0.05) == pytest.approx(2100)
    with pytest.raises(ValueError):
        gordon_terminal_value(100, 0.05, 0.05)


def test_beta_round_trip_and_dlom():
    bu = unlever_beta(1.2, 0.5, 0.25)
    assert relever_beta(bu, 0.5, 0.25) == pytest.approx(1.2)
    assert apply_dlom(100, 0.2) == pytest.approx(80)


def test_yahoo_statement_mapping():
    dates = pd.to_datetime(["2025-03-31", "2026-03-31"])
    income = pd.DataFrame({dates[0]: [1e11, 2e10, 0.25], dates[1]: [1.1e11, 2.2e10, 0.25]},
                          index=["Total Revenue", "EBITDA", "Tax Rate For Calcs"])
    cash = pd.DataFrame({dates[0]: [3e9, -4e9, -1e9], dates[1]: [3.3e9, -4.4e9, -1.2e9]},
                        index=["Depreciation And Amortization", "Capital Expenditure",
                               "Change In Working Capital"])
    h = statements_to_history(income, cash)
    assert list(h.fiscal_year) == ["FY2025", "FY2026"]
    assert h.revenue.iloc[-1] == pytest.approx(11000)       # INR crore
    assert h.capex.iloc[0] == pytest.approx(400)
    assert h.change_in_nwc.iloc[0] == pytest.approx(100)    # investment is positive


def test_listed_and_unlisted_end_to_end(tmp_path, monkeypatch):
    import run_dcf

    run_dcf.main([str(ROOT / "examples/unlisted_sample/assumptions.json"),
                  "--out", str(tmp_path / "u")])
    assert (tmp_path / "u" / "valuation_summary.md").exists()

    hist = pd.read_csv(ROOT / "examples/unlisted_sample/historical_financials.csv")
    fake = {"name": "Fake Listed Ltd", "shares_outstanding_cr": 1.0, "net_debt": 10.0,
            "current_share_price": 300.0, "beta": 0.9}
    res = run_dcf.main([str(ROOT / "examples/listed_nse/assumptions.json"),
                        "--ticker", "FAKE.NS", "--out", str(tmp_path / "l")],
                       fetch=lambda t: (hist, fake))
    sc = res["scenarios"]["value_per_share"]
    assert sc["bear"] < sc["base"] < sc["bull"]
    text = (tmp_path / "l" / "valuation_summary.md").read_text()
    assert "Fake Listed Ltd" in text and "market data" in text
