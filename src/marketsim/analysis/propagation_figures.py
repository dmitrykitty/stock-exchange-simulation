"""Figures of the shock-propagation study, drawn from the tables of ``marketsim.analysis.propagation`` alone.

    python -m marketsim.analysis.propagation_figures --tables runs/shock/analysis --out docs/figures

A figure whose scenarios have no runs yet is not drawn (the script says which); nothing is filled in.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from marketsim.analysis.figures import BLUE, GREEN, GREY, ORANGE, RED, _decimal, _plt, _save
from marketsim.analysis.propagation import MAIN_HORIZONS, NO_PATH

PURPLE = "#9467bd"
SIGNALS = {"wti": "Ropa WTI", "henry_hub": "Gaz Henry Hub", "copper": "Miedź", "gold": "Złoto",
           "sp500": "S&P 500"}
ORDER = ["COP", "EOG", "VLO", "MPC", "DAL", "UAL", "ODFL", "NEE", "DUK", "FCX", "NUE", "AA", "NEM", "NVDA", "AMD",
         "GOOGL", "META", "JPM"]
HORIZON_LABEL = {0: "sesja szoku", 1: "po 1 sesji", 5: "po 5 sesjach"}
GROUP_LABEL = {"źródło": "źródło (NVDA)", "1 kraw.": "ścieżka 1 krawędź", "2 kraw.": "ścieżka 2 krawędzie",
               "3 kraw.": "ścieżka 3 krawędzie", NO_PATH: "brak ścieżki"}


def _cell(value: float, path: bool) -> str:
    if not path:
        return "–"
    text = f"{value:.1f}" if abs(value) >= 0.095 else f"{value:.2f}"
    if float(text) == 0:
        text = text.lstrip("-")
    return text.replace(".", ",").replace("-", "−")


def p1_map(tables: Path, out: Path) -> Path | None:
    """Graph reaction and mean trading reaction of the 18 companies to +5% of each signal, on one colour scale."""
    from matplotlib.colors import SymLogNorm

    c = pd.read_csv(tables / "p1_companies.csv") if (tables / "p1_companies.csv").stat().st_size > 2 else None
    if c is None or c.empty:
        return None
    signals = [s for s in SIGNALS if s in set(c.source)]
    plt = _plt()
    norm = SymLogNorm(linthresh=0.5, vmin=-12, vmax=12, base=10)
    panels = [("Reakcja wynikająca z grafu", None)] + [(f"Reakcja cen: {HORIZON_LABEL[h]}", h) for h in MAIN_HORIZONS]
    fig, axes = plt.subplots(2, 2, figsize=(7.0, 9.2), sharey=True, layout="constrained")
    for ax, (title, horizon) in zip(axes.ravel(), panels):
        part = c.loc[c.horizon == (MAIN_HORIZONS[0] if horizon is None else horizon)]
        value = part.pivot(index="company", columns="source", values="reference" if horizon is None else "mean")
        path = part.pivot(index="company", columns="source", values="path_length").notna()
        value, path = value.loc[ORDER, signals], path.loc[ORDER, signals]
        shown = value.where(path)
        image = ax.imshow(shown.to_numpy(dtype=float), cmap="RdBu_r", norm=norm, aspect="auto")
        ax.imshow(np.where(path.to_numpy(), np.nan, 1.0), cmap="Greys", vmin=0, vmax=4, aspect="auto")
        flags = None
        if horizon is not None:
            flags = part.pivot(index="company", columns="source", values="label").loc[ORDER, signals]
        for i in range(len(ORDER)):
            for j in range(len(signals)):
                v = float(value.iat[i, j])
                text = _cell(v, bool(path.iat[i, j]))
                if flags is not None and flags.iat[i, j] == "reakcja bez ścieżki":
                    text = _cell(v, True) + "†"
                strong = abs(v) > 3 and bool(path.iat[i, j])
                ax.text(j, i, text, ha="center", va="center", fontsize=6.2, color="white" if strong else "black")
        ax.set_xticks(range(len(signals)), [SIGNALS[s] for s in signals], rotation=30, ha="right", fontsize=6.8)
        ax.set_yticks(range(len(ORDER)), ORDER, fontsize=6.8)
        ax.set_title(title, fontsize=8, loc="left")
        ax.tick_params(length=0)
    bar = fig.colorbar(image, ax=axes, orientation="horizontal", shrink=0.6, pad=0.02, aspect=40,
                       ticks=[-10, -3, -1, 0, 1, 3, 10])
    bar.ax.xaxis.set_major_formatter(lambda v, _p: _decimal(v).replace("-", "−"))
    bar.set_label("Zmiana w punktach logarytmicznych", fontsize=7)
    bar.ax.tick_params(labelsize=6.5)
    return _save(fig, out / "shock_p1_map.png")


def p2_scale(tables: Path, out: Path) -> Path | None:
    """Normalized reaction (per 1 log point of shock) by graph group and horizon, small against large shock."""
    path = tables / "p2.csv"
    if not path.exists() or path.stat().st_size < 3:
        return None
    t = pd.read_csv(path)
    t = t.loc[t["size"].isin(["small", "large"])]
    sources = [s for s in ("wti", "NVDA") if s in set(t.source)]
    if not sources:
        return None
    plt = _plt()
    rows = {"wti": ["1 kraw.", "2 kraw.", "3 kraw.", NO_PATH], "NVDA": ["źródło", "1 kraw.", NO_PATH]}
    size_label = {("wti", "small"): "WTI +5%", ("wti", "large"): "WTI +15%",
                  ("NVDA", "small"): "NVDA −25%", ("NVDA", "large"): "NVDA −50%"}
    fig, axes = plt.subplots(len(sources), 4, figsize=(7.0, 2.1 * len(sources)), squeeze=False, layout="constrained")
    for r, source in enumerate(sources):
        for col in range(4):
            ax = axes[r, col]
            if col >= len(rows[source]):
                ax.axis("off")
                continue
            group = rows[source][col]
            for size, color, style in (("small", BLUE, "-"), ("large", ORANGE, "--")):
                p = t.loc[(t.source == source) & (t["size"] == size) & (t.group == group)].sort_values("horizon")
                if p.empty:
                    continue
                x = np.arange(len(p))
                ax.plot(x, p["mean"], style, color=color, marker="o", ms=2.2, lw=1.1, label=size_label[(source, size)])
                ax.fill_between(x, p.ci_low, p.ci_high, color=color, alpha=0.18, lw=0)
                ax.set_xticks(x, p.horizon.astype(int))
            graph = t.loc[(t.source == source) & (t.group == group), "graph"]
            if "graph" in t and graph.notna().any():
                ax.axhline(float(graph.mean()), color="k", ls=":", lw=1, label="reakcja grafu")
                valuers = float(t.loc[(t.source == source) & (t.group == group), "valuers"].mean())
                if abs(valuers - float(graph.mean())) > 0.005:
                    ax.axhline(valuers, color=GREY, ls="-.", lw=1, label="reakcja wyceniających")
            ax.axhline(0, color=GREY, lw=0.6)
            ax.set_title(GROUP_LABEL[group], fontsize=7, loc="left")
            ax.yaxis.set_major_formatter(_decimal)
            ax.tick_params(labelsize=6)
            if r == len(sources) - 1:
                ax.set_xlabel("Sesje po szoku", fontsize=6.5)
            if col == 0:
                ax.set_ylabel("Reakcja na 1 pkt log. szoku", fontsize=6.5)
            if col == 0 or (source == "NVDA" and group == "1 kraw."):
                ax.legend(frameon=False, fontsize=5.6, loc="lower left" if source == "wti" else "upper right")
    return _save(fig, out / "shock_p2_scale.png")


def p3_herding(tables: Path, out: Path) -> Path | None:
    """NVDA news at h = 0 and 0.6: the reaction of NVDA, of its recipients and of the other 15 companies (signed
    and absolute), against the -1% placebo and two independent runs; and every company after 5 sessions."""
    if not (tables / "p3.csv").exists():
        return None
    t = pd.read_csv(tables / "p3.csv")
    companies = pd.read_csv(tables / "p3_companies.csv")
    t = t.loc[t.h.isin(["0.0", "0.6"])].assign(h=lambda x: x.h.astype(float))
    news = t.loc[np.isclose(t.change, -0.5)]
    placebo = t.loc[np.isclose(t.change, -0.01)]
    independent = pd.read_csv(tables / "p3_independent.csv") if (tables / "p3_independent.csv").exists() else None
    plt = _plt()
    fig = plt.figure(figsize=(7.0, 5.6), layout="constrained")
    grid = fig.add_gridspec(2, 3, height_ratios=(1, 1.05))
    colors = {0.0: BLUE, 0.6: ORANGE}
    panels = [("NVDA", "NVDA: reakcja ze znakiem"), ("odbiorcy", "GOOGL i META: reakcja ze znakiem"),
              ("pozostałe |·|", "Pozostałe 15 spółek: średni moduł")]
    for k, (measure, title) in enumerate(panels):
        ax = fig.add_subplot(grid[0, k])
        for h in (0.0, 0.6):
            p = news.loc[(news.measure == measure) & (news.h == h)].sort_values("horizon")
            x = np.arange(len(p))
            ax.plot(x, p["mean"], "-o", ms=2.2, lw=1.1, color=colors[h], label=f"wiadomość −50%, h = {_decimal(h)}")
            ax.fill_between(x, p.ci_low, p.ci_high, color=colors[h], alpha=0.18, lw=0)
            ax.set_xticks(x, p.horizon.astype(int))
            if measure == "pozostałe |·|":
                q = placebo.loc[(placebo.measure == measure) & (placebo.h == h)].sort_values("horizon")
                if not q.empty:
                    ax.plot(np.arange(len(q)), q["mean"], ":", color=colors[h], marker="s", ms=2,
                            label=f"placebo −1%, h = {_decimal(h)}")
                if independent is not None:
                    ind = independent.loc[np.isclose(independent.h, h)].set_index("horizon")["mean"]
                    xs = [list(p.horizon.astype(int)).index(hz) for hz in ind.index if hz in set(p.horizon.astype(int))]
                    ax.scatter(xs, ind.loc[[int(p.horizon.iloc[i]) for i in xs]], marker="x", color=colors[h],
                               s=14, label=f"niezależne przebiegi, h = {_decimal(h)}")
        ax.axhline(0, color=GREY, lw=0.6)
        if measure == "pozostałe |·|":
            ax.set_ylim(0, ax.get_ylim()[1] * 1.55)
        ax.set_title(title, fontsize=7, loc="left")
        ax.set_xlabel("Sesje po wiadomości", fontsize=6.5)
        ax.yaxis.set_major_formatter(_decimal)
        ax.tick_params(labelsize=6)
        if k == 0:
            ax.set_ylabel("Punkty logarytmiczne", fontsize=6.5)
        ax.legend(frameon=False, fontsize=5, loc="upper left", ncol=2 if measure == "pozostałe |·|" else 1)
    ax = fig.add_subplot(grid[1, :])
    others = companies.loc[np.isclose(companies.change, -0.5) & (companies.group == NO_PATH)]
    order = others.loc[others.h == 0.6].sort_values("mean_abs", ascending=False).company.tolist()
    x = np.arange(len(order))
    for offset, h in ((-0.2, 0.0), (0.2, 0.6)):
        p = others.loc[others.h == h].set_index("company").loc[order]
        ax.bar(x + offset, p.mean_abs, width=0.38, color=colors[h], label=f"średni moduł, h = {_decimal(h)}",
               yerr=[p.mean_abs - p.abs_low, p.abs_high - p.mean_abs], capsize=1.5, error_kw={"lw": 0.8})
        ax.plot(x + offset, p["mean"], "k_", ms=5)
    ax.axhline(0, color=GREY, lw=0.6)
    ax.set_xticks(x, order, fontsize=6.3)
    ax.set_ylabel("Punkty logarytmiczne", fontsize=6.5)
    ax.set_title("Pozostałe spółki po 5 sesjach: moduł reakcji (słupki) i reakcja ze znakiem (kreski)",
                 fontsize=7, loc="left")
    ax.yaxis.set_major_formatter(_decimal)
    ax.tick_params(labelsize=6)
    ax.legend(frameon=False, fontsize=6)
    return _save(fig, out / "shock_p3_herding.png")


def p4_market(tables: Path, out: Path) -> Path | None:
    """Question P4: share of the graph reaction after WTI +5% over the horizons, producers (top) and refiners
    (bottom), along three axes: trend followers, network valuers, herding. The mixed market at h = 0 is in every
    column; the trend axis has its own scale, the other two share one."""
    path = tables / "p4.csv"
    if not path.exists() or path.stat().st_size < 3:
        return None
    t = pd.read_csv(path)
    t = t.loc[~t.contrast.astype(bool)]
    base = "mieszany, h = 0"
    columns = [("Inwestorzy trendowi", [base, "bez trendowych", "40% trendowych"]),
               ("Wyceniający sieciowi", [base, "bez sieciowych", "45% sieciowych"]),
               ("Naśladowanie", [base, "h = 0,3", "h = 0,6"])]
    colors = {base: "k", "bez trendowych": GREEN, "40% trendowych": RED, "bez sieciowych": ORANGE,
              "45% sieciowych": BLUE, "h = 0,3": ORANGE, "h = 0,6": PURPLE}
    labels = {base: "mieszany 30/30/20/20, h = 0", "bez trendowych": "bez trendowych (40/40/0/20)",
              "40% trendowych": "40% trendowych (20/20/40/20)", "bez sieciowych": "bez sieciowych (60/0/20/20)",
              "45% sieciowych": "45% sieciowych (15/45/20/20)"}
    groups = list(dict.fromkeys(t.group))
    plt = _plt()
    fig, axes = plt.subplots(len(groups), 3, figsize=(7.0, 2.25 * len(groups)), sharex=True, squeeze=False,
                             layout="constrained")
    for r, group in enumerate(groups):
        for c, (title, cells) in enumerate(columns):
            ax = axes[r, c]
            for cell in cells:
                q = t.loc[(t.group == group) & (t.cell == cell)].sort_values("horizon")
                if q.empty:
                    continue
                x = np.arange(len(q))
                ax.plot(x, q["mean"], "-o", ms=2, lw=1.1, color=colors[cell], label=labels.get(cell, cell))
                ax.fill_between(x, q.ci_low, q.ci_high, color=colors[cell], alpha=0.15, lw=0)
                ax.set_xticks(x, q.horizon.astype(int))
            ax.axhline(1, color=GREY, ls=":", lw=1)
            ax.set_title(f"{title}: {group}", fontsize=6.8, loc="left")
            ax.yaxis.set_major_formatter(_decimal)
            ax.tick_params(labelsize=6)
            if c == 0:
                ax.set_ylabel("Reakcja cen / reakcja grafu", fontsize=6.5)
            if r == len(groups) - 1:
                ax.set_xlabel("Sesje po szoku", fontsize=6.5)
            if r == 0:
                ax.legend(frameon=False, fontsize=5.2, loc="upper right")
        lo = min(axes[r, c].get_ylim()[0] for c in (1, 2))
        hi = max(axes[r, c].get_ylim()[1] for c in (1, 2))
        for c in (1, 2):
            axes[r, c].set_ylim(lo, hi + 0.25 * (hi - lo))
    return _save(fig, out / "shock_p4_market.png")


def p5_stress(tables: Path, out: Path) -> Path | None:
    """Question P5: level difference against the unchanged year (producers, refiners, other companies) for the
    three shock sizes, and the mean distance of prices from their reference; grey bands are the shock windows."""
    path = tables / "stress_paths.csv"
    if not path.exists():
        return None
    t = pd.read_csv(path)
    schedule = pd.read_csv(tables / "stress_schedule.csv")
    sizes = sorted(s for s in t["size"].unique() if s > 0)
    colors = dict(zip(sizes, ["#9ecae1", "#3182bd", "#08306b"]))
    plt = _plt()
    fig, axes = plt.subplots(2, 2, figsize=(7.0, 4.6), sharex=True, layout="constrained")
    panels = [("różnica poziomu", "wydobywcy", "Wydobywcy (COP, EOG): różnica poziomu"),
              ("różnica poziomu", "rafinerie", "Rafinerie (VLO, MPC): różnica poziomu"),
              ("różnica poziomu", "pozostałe 11 spółek", "Pozostałe 11 spółek: różnica poziomu"),
              ("odchylenie od R", "wszystkie", "Średni moduł odchylenia ceny od $R$, 18 spółek")]
    for ax, (measure, group, title) in zip(axes.ravel(), panels):
        for _, w in schedule.iterrows():
            ax.axvspan(w.start, w.end + 1, color="#d9d9d9" if w.sign > 0 else "#f0f0f0", lw=0)
        levels = ([0.0] if measure == "odchylenie od R" else []) + sizes
        for size in levels:
            q = t.loc[(t.measure == measure) & (t.group == group) & np.isclose(t["size"], size)].sort_values("session")
            if q.empty:
                continue
            color = "k" if size == 0 else colors[size]
            label = "bez szoków" if size == 0 else f"szoki ±{round(size * 100)}%"
            ax.plot(q.session, q["mean"], color=color, lw=0.9, label=label)
            ax.fill_between(q.session, q.ci_low, q.ci_high, color=color, alpha=0.15, lw=0)
        if measure != "odchylenie od R":
            ax.axhline(0, color=GREY, lw=0.6)
        ax.set_title(title, fontsize=7, loc="left")
        ax.yaxis.set_major_formatter(_decimal)
        ax.tick_params(labelsize=6)
        ax.set_ylabel("Punkty logarytmiczne", fontsize=6.5)
        ax.legend(frameon=False, fontsize=5.6, loc="upper right")
    for ax in axes[-1]:
        ax.set_xlabel("Sesja 2024 r.", fontsize=6.5)
    return _save(fig, out / "shock_p5_stress.png")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Figures of the shock-propagation study.")
    parser.add_argument("--tables", type=Path, default=Path("runs/shock/analysis"))
    parser.add_argument("--out", type=Path, default=Path("docs/figures"))
    args = parser.parse_args(argv)
    for name, draw in (("P1", p1_map), ("P2", p2_scale), ("P3", p3_herding), ("P4", p4_market), ("P5", p5_stress)):
        path = draw(args.tables, args.out)
        print(path if path else f"{name}: no runs yet, figure not drawn")


if __name__ == "__main__":
    main()
