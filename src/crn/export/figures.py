"""Static figures for the slides and the brief [D-113].

matplotlib, the dashboard's palette tokens (dashboard/src/styles/tokens.css, D-082), and
numbers taken only from the frozen fact registry (labels use each fact's display string)
or from the registered result tables (the lead-lag curve). Every figure states the FX sign
convention when it shows USD/INR. Output: ``build/figures/static/*.png`` at 200 dpi.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

from crn import paths  # noqa: E402
from crn.facts import FactStore  # noqa: E402

OUT_DIR = paths.FIGURES_DIR / "static"
FX_SIGN = "USD/INR is INR per 1 USD; a positive return means the rupee weakens."

# palette tokens, copied from dashboard/src/styles/tokens.css [D-082]
INK, INK2, INK3 = "#16232f", "#4a5866", "#5d6a77"
GRID, AXIS, HAIR = "#e7ebef", "#b8c2cc", "#dde3e9"
BRENT_USD, BRENT_INR, USDINR = "#f47230", "#6a4ce2", "#00b894"
N50, N500 = "#257de0", "#ee7fac"
GOOD, BAD, ACCENT = "#0a7a1e", "#b42829", "#1b4f72"
H = "decision.holdout."


def _style() -> None:
    plt.rcParams.update(
        {
            "font.family": ["Segoe UI", "DejaVu Sans"],  # Plex ships as woff2 only
            "font.size": 10,
            "axes.edgecolor": AXIS,
            "axes.labelcolor": INK2,
            "axes.titlecolor": INK,
            "axes.titlesize": 12,
            "axes.titleweight": "bold",
            "xtick.color": INK3,
            "ytick.color": INK3,
            "axes.grid": True,
            "grid.color": GRID,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "savefig.dpi": 200,
            "savefig.bbox": "tight",
        }
    )


def _ci(store: FactStore, fid: str) -> tuple[float, float, float]:
    f = store.fact(fid)
    assert f.ci_low is not None and f.ci_high is not None, fid
    return float(f.value), float(f.ci_low), float(f.ci_high)


def _source(fig: plt.Figure, text: str) -> None:
    """Source line placed below everything already drawn (tick labels, axis titles)."""
    renderer = fig.canvas.get_renderer()  # type: ignore[attr-defined]  # Agg canvas
    bottom = fig.get_tightbbox(renderer).y0 / fig.get_figheight()
    fig.text(0.01, bottom - 0.03, text, fontsize=7.5, color=INK3, ha="left", va="top", wrap=True)


def _save(fig: plt.Figure, name: str, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / name
    fig.savefig(p, facecolor="white", metadata={"Software": None})
    plt.close(fig)
    return p


def _interval_rows(
    ax: plt.Axes,
    store: FactStore,
    rows: list[tuple[str, str, str]],
    *,
    unit: str = "",
) -> None:
    """Horizontal point-and-interval rows; labels carry the fact display."""
    for i, (_label, fid, colour) in enumerate(rows):
        v, lo, hi = _ci(store, fid)
        y = len(rows) - 1 - i
        ax.plot([lo, hi], [y, y], color=colour, lw=3, solid_capstyle="round")
        ax.plot([v], [y], "o", color=colour, ms=8, mec="white", mew=1.5)
        ax.annotate(
            f"{store.display(fid)}{unit}",
            (hi, y),
            xytext=(8, 0),
            textcoords="offset points",
            va="center",
            color=INK,
            fontsize=10,
            fontweight="bold",
        )
    ax.set_yticks(range(len(rows)), [r[0] for r in reversed(rows)])
    ax.axvline(0, color=INK3, lw=1)
    ax.grid(axis="y", visible=False)


def fig_headline(store: FactStore, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 3))
    _interval_rows(
        ax,
        store,
        [
            ("USD/INR (rupee)", "q5.beta.daily.n500_tri.usdinr_two_factor", USDINR),
            ("Brent in dollars", "q5.beta.daily.n500_tri.brent_usd_two_factor", BRENT_USD),
        ],
    )
    ax.set_xlabel("Nifty 500 move per 1% move in the factor (%, same trading date)")
    ax.set_title("The rupee, not crude: two-factor daily model, Nifty 500 TRI (95% CI)", loc="left")
    _source(fig, f"{FX_SIGN} Newey-West intervals; descriptive. Facts q5.beta.daily.n500_tri.*")
    return _save(fig, "headline_betas.png", out)


def fig_shock_type(store: FactStore, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 3.4))
    _interval_rows(
        ax,
        store,
        [
            (
                "Opposite signs (demand), full sample",
                "h3.corr.daily.brent_usd__n500_tri.demand",
                GOOD,
            ),
            (
                "Same signs (supply / risk-off), full sample",
                "h3.corr.daily.brent_usd__n500_tri.supply",
                BAD,
            ),
            (
                "Opposite signs (demand), holdout",
                H + "shocktype_corr_demand.n500_tri.holdout",
                GOOD,
            ),
            (
                "Same signs (supply / risk-off), holdout",
                H + "shocktype_corr_supply.n500_tri.holdout",
                BAD,
            ),
        ],
    )
    ax.set_xlabel("Correlation of Brent-USD and Nifty 500 daily returns")
    ax.set_title("Crude's correlation by Brent and VIX sign bucket (95% CI)", loc="left")
    _source(
        fig,
        "Buckets sort days by the signs of Brent and the US-close VIX, known only after the NSE "
        "close: a descriptive proxy, not identified oil shocks or a real-time signal. "
        "Facts h3.corr.*, decision.holdout.shocktype_corr_*",
    )
    return _save(fig, "shock_type.png", out)


def fig_vol_regime(store: FactStore, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 2.8))
    _interval_rows(
        ax,
        store,
        [
            ("High-volatility days", "q5.beta.daily.n500_tri.usdinr_two_factor__vol_1", USDINR),
            ("Low-volatility days", "q5.beta.daily.n500_tri.usdinr_two_factor__vol_0", INK3),
            ("High minus low", "regime.diff.vol.usdinr__n500.beta", ACCENT),
        ],
    )
    ax.set_xlabel("Nifty 500 move per 1% rupee weakening (%)")
    ax.set_title("The rupee association is stronger on high-volatility days (95% CI)", loc="left")
    _source(fig, f"{FX_SIGN} Regime flag uses volatility known the day before. Descriptive.")
    return _save(fig, "vol_regime.png", out)


def fig_n500_vs_n50(store: FactStore, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 2.6))
    _interval_rows(
        ax,
        store,
        [
            ("USD/INR slope, N500 minus N50", "q4.beta_diff.daily.n500_minus_n50.usdinr", USDINR),
            (
                "Brent-USD slope, N500 minus N50",
                "q4.beta_diff.daily.n500_minus_n50.brent_usd",
                BRENT_USD,
            ),
        ],
    )
    ax.set_xlabel("Difference in slope, Nifty 500 minus Nifty 50 (paired daily spread)")
    ax.set_title(
        "No detected difference between the broad market and large caps (95% CI includes zero)",
        loc="left",
    )
    _source(fig, f"{FX_SIGN} Joint-date bootstrap. Facts q4.beta_diff.daily.*")
    return _save(fig, "n500_vs_n50.png", out)


def fig_conditional_loss(store: FactStore, out: Path) -> Path:
    triggers = [
        ("Brent-INR\n(primary, gated)", "primary"),
        ("Brent-USD", "brent_usd"),
        ("USD/INR\n(rupee weakening)", "usdinr"),
    ]
    fig, ax = plt.subplots(figsize=(7.5, 3.2))
    width = 0.36
    for i, (_label, key) in enumerate(triggers):
        pt = float(store.get(f"{H}shock_p_trig.n500.{key}")) * 100
        pb = float(store.get(f"{H}shock_p_base.n500.{key}")) * 100
        ax.bar(i - width / 2, pt, width, color=BRENT_INR if key == "primary" else AXIS)
        ax.bar(i + width / 2, pb, width, color=HAIR, edgecolor=AXIS)
        ax.text(
            i - width / 2,
            pt + 0.4,
            store.display(f"{H}shock_p_trig.n500.{key}"),
            ha="center",
            fontsize=9,
            color=INK,
        )
        ax.text(
            i + width / 2,
            pb + 0.4,
            store.display(f"{H}shock_p_base.n500.{key}"),
            ha="center",
            fontsize=9,
            color=INK2,
        )
    ax.set_xticks(
        range(len(triggers)),
        [t[0] + "\nRD " + store.display(H + "shock_rd.n500." + t[1]) for t in triggers],
    )
    ax.set_ylabel("Share of days followed by a\nnext-week loss of 2% or more (%)")
    ax.set_ylim(0, None)
    ax.grid(axis="x", visible=False)
    ax.legend(
        handles=[
            Rectangle((0, 0), 1, 1, color=BRENT_INR),
            Rectangle((0, 0), 1, 1, color=AXIS),
            Rectangle((0, 0), 1, 1, facecolor=HAIR, edgecolor=AXIS),
        ],
        labels=["after a gated trigger day", "after a comparison trigger day", "ordinary days"],
        frameon=False,
        loc="lower left",
        bbox_to_anchor=(0.0, 1.0),
        ncol=3,
        fontsize=8.5,
    )
    ax.set_title("Unseen data: shocks were not followed by more losses", loc="left", pad=24)
    _source(
        fig,
        "Holdout, Nifty 500 price index, next NSE open to the close five sessions later. "
        "RD = risk difference. Facts decision.holdout.shock_*",
    )
    return _save(fig, "conditional_loss.png", out)


def fig_decision_tests(store: FactStore, out: Path) -> Path:
    fig, axes = plt.subplots(1, 3, figsize=(11, 2.9))
    panels = [
        (
            "Shock study: risk difference (pp)",
            H + "shock_rd.n500.primary",
            float(store.get("protocol.gate_min_rd.holdout.n500.primary")),
            "lower bound must clear",
        ),
        (
            "Hedge: tail loss, conditioned minus static (pp)",
            H + "hedge_cvar_c_minus_s.n500_tri.base",
            0.0,
            "supported only if below",
        ),
        (
            "Model: Brier skill vs volatility-only (%)",
            H + "downside_bss_vs_vol_pct.n500.holdout",
            0.0,
            "skill only if above",
        ),
    ]
    for ax, (title, fid, line, rule) in zip(axes, panels, strict=True):
        v, lo, hi = _ci(store, fid)
        ax.plot([lo, hi], [0, 0], color=BAD, lw=4, solid_capstyle="round")
        ax.plot([v], [0], "o", color=BAD, ms=9, mec="white", mew=1.5)
        ax.axvline(line, color=GOOD, lw=1.5, ls="--")
        ax.text(line, 0.32, f" {rule}", color=GOOD, fontsize=8, va="bottom")
        ax.text(
            v,
            -0.3,
            store.display(fid),
            ha="center",
            va="top",
            fontsize=10,
            fontweight="bold",
            color=INK,
        )
        ax.set_ylim(-0.7, 0.7)
        ax.set_yticks([])
        ax.grid(axis="y", visible=False)
        ax.set_title(title, loc="left", fontsize=10)
    fig.suptitle(
        "All three pre-registered tests failed their gates on unseen data (95% CI)",
        x=0.01,
        ha="left",
        fontsize=12,
        fontweight="bold",
        color=INK,
    )
    fig.tight_layout()
    _source(
        fig,
        "Holdout 2024-01-01 to the analytical cutoff; thresholds frozen beforehand. "
        "Facts decision.holdout.*",
    )
    return _save(fig, "decision_tests.png", out)


def fig_leadlag(store: FactStore, out: Path, results_dir: Path | None = None) -> Path | None:
    table = (results_dir or paths.RESULTS_DIR) / "q3" / "leadlag.parquet"
    if not table.exists():
        return None
    d = pd.read_parquet(table)
    d = d[(d["freq"] == "daily") & (d["y"] == "n500") & (d["y_return"] == "close_to_close")]
    fig, axes = plt.subplots(1, 2, figsize=(10, 2.9), sharey=True)
    for ax, (x, colour, label) in zip(
        axes,
        [("brent_usd", BRENT_USD, "Brent-USD leads"), ("usdinr", USDINR, "USD/INR leads")],
        strict=True,
    ):
        s = d[d["x"] == x].sort_values("k")
        band = float(s["band_maxstat"].iloc[0])
        ax.bar(s["k"], s["rho"], color=[colour if k > 0 else AXIS for k in s["k"]], width=0.8)
        ax.axhspan(-band, band, color=GRID, zorder=0)
        ax.axhline(0, color=INK3, lw=0.8)
        ax.set_title(f"{label} Nifty 500 (k > 0)", loc="left", fontsize=10)
        ax.set_xlabel("lag k in common sessions: corr(x at t, Nifty 500 at t+k)")
    axes[0].set_ylabel("correlation")
    fig.suptitle(
        "No usable multi-day lead: lag +1 fits the asynchronous clocks and is not a trade",
        x=0.01,
        ha="left",
        fontsize=12,
        fontweight="bold",
        color=INK,
    )
    fig.tight_layout()
    _source(
        fig,
        f"{FX_SIGN} Grey band: family-wise max-statistic band across all lags. "
        "Table build/results/q3/leadlag.parquet; facts q3.leadlag*",
    )
    return _save(fig, "leadlag.png", out)


def fig_three_clocks(store: FactStore, out: Path) -> Path:
    """When each daily observation is set, on the IST clock (docs/source_timing.md)."""
    fig, ax = plt.subplots(figsize=(10, 2.8))
    rows = [
        (
            "FBIL USD/INR fixing",
            11.5,
            12.5,
            USDINR,
            "random window 11:30-12:30, published about 13:00",
        ),
        ("NSE cash session", 9.25, 15.5, N500, "close 15:30: Nifty TRI and PRI"),
        (
            "Brent (EIA, London close)",
            19.0,
            23.0,
            BRENT_USD,
            "European evening; exact time unverified",
        ),
        ("Cboe VIX (US close)", 25.5, 26.5, INK3, "next IST morning"),
    ]
    for i, (_label, a, b, colour, note) in enumerate(rows):
        y = len(rows) - 1 - i
        ax.add_patch(Rectangle((a, y - 0.3), b - a, 0.6, color=colour, alpha=0.85))
        ax.text(
            b + 0.2,
            y,
            note,
            va="center",
            fontsize=8.5,
            color=INK2,
            zorder=5,
            bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5},
        )
    ax.set_yticks(range(len(rows)), [r[0] for r in reversed(rows)])
    ticks = [9, 12, 15, 18, 21, 24, 27]
    ax.set_xticks(ticks, [f"{t % 24:02d}:00" for t in ticks])
    ax.set_xlim(8.5, 31)
    ax.set_ylim(-0.6, len(rows) - 0.4)
    ax.plot([15.5, 15.5], [-0.6, 2.4], color=INK, lw=1, ls="--")  # NSE close, below the FBIL row
    ax.set_axisbelow(True)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("India Standard Time on trading date t (right of 24:00 = next morning)")
    ax.set_title(
        "Three clocks: day t's Brent close is set after the NSE close of day t", loc="left"
    )
    _source(
        fig,
        "Same-date returns are not simultaneous. Sources: NSE, RBI, FBIL, EIA, Cboe "
        "(docs/source_timing.md).",
    )
    return _save(fig, "three_clocks.png", out)


FIGURES = (
    fig_headline,
    fig_shock_type,
    fig_vol_regime,
    fig_n500_vs_n50,
    fig_conditional_loss,
    fig_decision_tests,
    fig_three_clocks,
)


def render_all(store: FactStore, out_dir: Path | None = None) -> list[Path]:
    _style()
    out = out_dir or OUT_DIR
    written = [fn(store, out) for fn in FIGURES]
    ll = fig_leadlag(store, out)
    if ll is not None:
        written.append(ll)
    return written
