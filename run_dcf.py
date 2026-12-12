"""Value any company, listed or unlisted, with a DCF (command-line version).

Usage:
    python run_dcf.py examples/unlisted_sample/assumptions.json
    python run_dcf.py examples/listed_nse/assumptions.json
    python run_dcf.py examples/listed_nse/assumptions.json --ticker TCS.NS
    python run_dcf.py my.json --data my_financials.csv   # manual override for any company

For the interactive dashboard: streamlit run app.py
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from dcf.data_sources import from_yfinance  # noqa: E402
from dcf.engine import analyse, load_company  # noqa: E402


def make_chart(res, path):
    hist, fc, gordon, sens, co = res['hist'], res['fc'], res['gordon'], res['sens_g'], res['co']
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 3, figsize=(18, 5.6))
    fig.suptitle(f"DCF valuation: {co['name']}", fontsize=14, weight="bold")

    # 1. Historical vs forecast FCFF
    ax = axes[0]
    ax.bar(hist.fiscal_year, hist.fcff, color="#9aa5b1", label="Historical FCFF")
    ax.bar(fc.fiscal_year, fc.fcff, color="#1f6feb", label="Forecast FCFF")
    ax.set_title("Free cash flow to firm (INR cr)")
    ax.tick_params(axis="x", rotation=45)
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)

    # 2. EV to equity bridge (Gordon growth case)
    ax = axes[1]
    steps = [("PV of FCFF", gordon.pv_fcff), ("PV of TV", gordon.pv_terminal_value),
             ("Less net debt", -co["net_debt"])]
    bottom = 0.0
    for label, val in steps:
        ax.bar(label, val, bottom=bottom if val >= 0 else bottom + val,
               color="#2da44e" if val >= 0 else "#cf222e")
        bottom += val
    ax.bar("Equity value", gordon.equity_value, color="#1f6feb")
    ax.set_title("Enterprise to equity bridge (Gordon, INR cr)")
    ax.spines[["top", "right"]].set_visible(False)

    # 3. Sensitivity heatmap
    ax = axes[2]
    data = sens.to_numpy(dtype=float)
    im = ax.imshow(data, cmap="RdYlGn", aspect="auto")
    ax.set_xticks(range(len(sens.columns)), sens.columns)
    ax.set_yticks(range(len(sens.index)), sens.index)
    ax.set_xlabel("Terminal growth")
    ax.set_ylabel("WACC")
    ax.set_title("Value per share (INR): WACC vs growth")
    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            if not np.isnan(data[i, j]):
                ax.text(j, i, f"{data[i, j]:,.0f}", ha="center", va="center", fontsize=8)
    fig.colorbar(im, ax=ax, shrink=0.8)

    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def fmt(x):
    return f"{x:,.1f}"


def write_report(res, cfg_path: Path) -> str:
    co, c, g, m = res["co"], res["coc"], res["gordon"], res["multiple"]
    term, price, dlom = res["cfg"]["terminal"], res["price"], res["dlom"]
    rows = [
        ("PV of forecast FCFF", g.pv_fcff, m.pv_fcff),
        ("Terminal value", g.terminal_value, m.terminal_value),
        ("PV of terminal value", g.pv_terminal_value, m.pv_terminal_value),
        ("Enterprise value", g.enterprise_value, m.enterprise_value),
        ("Less: net debt", -co["net_debt"], -co["net_debt"]),
        ("Equity value", g.equity_value, m.equity_value),
    ]
    table = "\n".join(f"| {n} | {fmt(a)} | {fmt(b)} |" for n, a, b in rows)
    verdict = f"**Blended value per share:** INR {res['blended_pre']:,.0f}"
    if dlom:
        verdict += (f", less a {dlom:.0%} marketability discount (DLOM) = **INR {res['blended']:,.0f}**"
                    f" (equity value INR {res['blended'] * co['shares_outstanding_cr']:,.1f} cr)")
    if price:
        verdict += f". Market price INR {price:,.0f} -> **{res['blended'] / price - 1:+.1%}**"
    sc = res["scenarios"].copy()
    for col in ("wacc", "terminal_growth", "upside"):
        if col in sc:
            sc[col] = sc[col].map(lambda v: f"{v:+.1%}" if col == "upside" else f"{v:.1%}")
    sc["enterprise_value"] = sc["enterprise_value"].map(lambda v: f"{v:,.1f}")
    sc["value_per_share"] = sc["value_per_share"].map(lambda v: f"{v:,.0f}")
    return f"""# DCF valuation summary: {co['name']}

All amounts in {co['currency']} unless stated. Inputs are assumptions from `{cfg_path.parent.name}/{cfg_path.name}`.

## Discount rate
| Item | Value |
|---|---|
| Company type | {co['type']} |
| Risk-free rate / equity risk premium | {c['rf']:.2%} / {c['erp']:.2%} |
| Beta | {c['beta']:.2f} ({c['beta_source']}) |
| Cost of equity (CAPM) | {c['ke_capm']:.2%} |
| Size + company-specific premium | {c['size_premium'] + c['specific_premium']:.2%} |
| Cost of equity used | {c['ke']:.2%} |
| Cost of debt: pre-tax / after-tax | {c['kd_pre']:.2%} / {c['kd_after']:.2%} |
| Weights: equity / debt | {c['we']:.0%} / {c['wd']:.0%} |
| **WACC** | **{res['r']:.2%}** |

## Valuation
| Line | Gordon growth ({term['perpetual_growth']:.1%}) | Exit multiple ({term['exit_ev_ebitda_multiple']:.1f}x) |
|---|---|---|
{table}
| **Value per share (INR)** | **{g.value_per_share:,.0f}** | **{m.value_per_share:,.0f}** |
| Terminal value share of EV | {g.tv_share_of_ev:.0%} | {m.tv_share_of_ev:.0%} |
| Cross-check | implied exit multiple {g.implied_metric:.1f}x | implied perpetual growth {m.implied_metric:.1%} |

{verdict}.

## Scenarios (bear / base / bull)
{sc.to_markdown()}

## Sensitivity: value per share, WACC vs terminal growth (after any DLOM)
{res['sens_g'].round(0).to_markdown()}

## Sensitivity: value per share, WACC vs exit EV/EBITDA (after any DLOM)
{res['sens_m'].round(0).to_markdown()}
"""


def main(argv=None, fetch=from_yfinance):
    ap = argparse.ArgumentParser(description="DCF valuation for listed or unlisted companies")
    ap.add_argument("config", type=Path, nargs="?",
                    default=ROOT / "examples" / "unlisted_sample" / "assumptions.json")
    ap.add_argument("--ticker", help="Listed company ticker, e.g. TCS.NS or RELIANCE.BO")
    ap.add_argument("--data", type=Path, help="CSV of historical financials (overrides fetch)")
    ap.add_argument("--out", type=Path, help="Output folder (default: output/<company>)")
    args = ap.parse_args(argv)

    cfg = json.loads(args.config.read_text())
    hist, co = load_company(cfg, args.config, args.data, args.ticker, fetch=fetch)
    res = analyse(cfg, hist, co)

    slug = "".join(ch if ch.isalnum() else "_" for ch in co.get("ticker") or co["name"]).strip("_")
    out = args.out or ROOT / "output" / slug[:40]
    out.mkdir(parents=True, exist_ok=True)
    res["fc"].round(2).to_csv(out / "forecast.csv", index=False)
    res["hist"].round(4).to_csv(out / "historical_fcff.csv", index=False)
    res["sens_g"].round(1).to_csv(out / "sensitivity_wacc_vs_growth.csv")
    res["sens_m"].round(1).to_csv(out / "sensitivity_wacc_vs_exit_multiple.csv")
    res["scenarios"].round(4).to_csv(out / "scenarios.csv")
    make_chart(res, out / "dcf_dashboard.png")
    (out / "valuation_summary.md").write_text(write_report(res, args.config), encoding="utf-8")

    price = res["price"]
    print(f"{co['name']} | WACC {res['r']:.2%} | Gordon INR {res['gordon'].value_per_share:,.0f}/sh"
          f" | Exit multiple INR {res['multiple'].value_per_share:,.0f}/sh | Blended INR "
          f"{res['blended']:,.0f}" + (f" ({res['blended'] / price - 1:+.1%} vs INR {price:,.0f})"
                                      if price else f" after {res['dlom']:.0%} DLOM"))
    print(res["scenarios"].round(3).to_string())
    print(f"Outputs written to {out}")
    return res


if __name__ == "__main__":
    main()
