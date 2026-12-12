"""Adjustments for valuing unlisted (private) companies.

Private firms have no traded beta and their shares cannot be sold easily, so:
1. Beta comes from listed comparables: unlever each peer, take the median,
   re-lever at the target company's debt/equity.
2. Cost of equity gets a size premium and a company-specific risk premium.
3. Equity value gets a discount for lack of marketability (DLOM).
"""
from __future__ import annotations

from statistics import median


def unlever_beta(levered_beta: float, debt_to_equity: float, tax_rate: float) -> float:
    """Hamada: beta_u = beta_l / (1 + (1 - t) * D/E)."""
    return levered_beta / (1 + (1 - tax_rate) * debt_to_equity)


def relever_beta(unlevered_beta: float, debt_to_equity: float, tax_rate: float) -> float:
    """Hamada: beta_l = beta_u * (1 + (1 - t) * D/E)."""
    return unlevered_beta * (1 + (1 - tax_rate) * debt_to_equity)


def beta_from_comparables(peers: list[dict], target_de: float, tax_rate: float) -> float:
    """peers: [{"name": ..., "beta": 0.8, "debt_to_equity": 0.1}, ...]"""
    if not peers:
        raise ValueError("Need at least one comparable company")
    unlevered = [unlever_beta(p["beta"], p["debt_to_equity"], tax_rate) for p in peers]
    return relever_beta(median(unlevered), target_de, tax_rate)


def private_cost_of_equity(base_cost_of_equity: float, size_premium: float = 0.0,
                           specific_risk_premium: float = 0.0) -> float:
    """Build-up: CAPM cost of equity + size premium + company-specific premium."""
    return base_cost_of_equity + size_premium + specific_risk_premium


def apply_dlom(equity_value: float, dlom: float) -> float:
    """Discount for lack of marketability, e.g. 0.20 = 20% haircut."""
    if not 0 <= dlom < 1:
        raise ValueError("DLOM must be in [0, 1)")
    return equity_value * (1 - dlom)
