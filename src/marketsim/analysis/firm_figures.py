"""Vector figures for the company-only article. Styles follow the original shock study."""

from __future__ import annotations

import json
import zipfile

import matplotlib
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, FancyArrowPatch

from marketsim import paths
from marketsim.analysis.figures import BLUE, GREEN, GREY, ORANGE, RED, _decimal, _plt
from marketsim.analysis.firm50 import OUT
from marketsim.analysis.market50 import distances
from marketsim.graph.api import load_graph

plt = _plt()
plt.rcParams.update(
    {
        "pdf.fonttype": 42,
        "font.size": 8.4,
        "axes.linewidth": 0.6,
        "lines.linewidth": 1.25,
        "xtick.labelsize": 7.6,
        "ytick.labelsize": 7.6,
    }
)
DEST = paths.PROJECT_ROOT / "docs" / "figures"
REPORT = DEST.parent / "report"
LABELS = {"clustered": "Portfele w grupach", "shuffled": "Po zamianach"}


def save(fig: plt.Figure, name: str) -> None:
    fig.savefig(DEST / f"firm_{name}.pdf", bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)


def signed(v: float) -> str:
    return f"{v:+.3f}".replace(".", ",").replace("-", "−")


def routes() -> None:
    """Draw all shortest paths, with no change of scale between the four hops."""
    graph = load_graph("firm50")
    d = distances(graph)
    beta = {e.child: e.w_full for e in graph.edges if e.parent == "sp500"}
    layers = [
        {"NVDA": 4.65},
        {"QCOM": 0.1, "AMD": 1.8, "ALGN": 3.8, "MSFT": 6.35, "TSLA": 8.3, "GNRC": 9.95},
        {"NFLX": 0.4, "EPAM": 2.2, "ZTS": 3.8, "GOOGL": 5.2, "CMG": 6.6, "META": 8, "AMZN": 9.4},
        {"SBUX": 6.6},
        {"NEM": 6.6},
    ]
    pos = {c: np.array([3.78 * i, y]) for i, layer in enumerate(layers) for c, y in layer.items()}
    assert set(pos) == {c for c in d if d[c] >= 0}
    fig, ax = plt.subplots(figsize=(7.1, 5.38))
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.08)
    ax.axis("off")
    ax.set(xlim=(-0.77, 16.02), ylim=(10.61, -1.15), aspect="equal")
    for i, layer in enumerate(layers):
        assert all(d[c] == i for c in layer)
        ax.text(
            3.78 * i, -0.84, "Źródło" if i == 0 else f"Krok {i}", ha="center", fontsize=8.5, fontweight="bold"
        )
    for e in graph.edges:
        u, v = e.parent, e.child
        if u not in pos or d[v] != d[u] + 1:
            continue
        a, b = pos[u], pos[v]
        diff = b - a
        unit = diff / np.linalg.norm(diff)
        color = BLUE if e.w_full >= 0 else RED
        style = "-" if abs(e.t_stat_full) >= 2 else (0, (3, 2))
        ax.add_patch(
            FancyArrowPatch(
                a + 0.56 * unit,
                b - 0.56 * unit,
                arrowstyle="-|>",
                mutation_scale=8,
                linewidth=1.03,
                linestyle=style,
                color=color,
                shrinkA=0,
                shrinkB=0,
            )
        )
        frac = 0.65 if u in {"NVDA", "MSFT"} else 0.45
        xy = a + frac * diff
        ax.text(
            *xy,
            signed(e.w_full),
            fontsize=7.6,
            color="#242424",
            ha="center",
            va="center",
            bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.72},
            zorder=4,
        )
    for c, (x, y) in pos.items():
        val = np.clip((beta[c] + 0.4) / 3, 0, 1)
        fc = matplotlib.colormaps["Greens"](0.12 + 0.48 * val)
        ax.add_patch(
            Circle(
                (x, y),
                0.535,
                fc=fc,
                ec="#176638" if c == "NVDA" else "#6c9e76",
                lw=1.3 if c == "NVDA" else 0.55,
                zorder=5,
            )
        )
        ax.text(x, y - 0.10, c, fontsize=7.15, fontweight="bold", ha="center", va="center", zorder=6)
        ax.text(
            x, y + 0.16, f"{beta[c]:.2f}".replace(".", ","), fontsize=6.9, ha="center", va="center", zorder=6
        )
    # Use the empty top right to show the actual upstream signals at the source.
    ax.text(10.3, 0.75, "Co wpływa na wycenę NVDA?", fontsize=8.15, fontweight="bold")
    for i, e in enumerate(e for e in graph.edges if e.child == "NVDA" and e.parent in d):
        ax.text(10.3, 1.6 + i * 0.66, e.parent + "  →  NVDA", fontsize=8)
        ax.text(15.15, 1.6 + i * 0.66, signed(e.w_full), ha="right", fontsize=8, color=BLUE)
    ax.text(
        10.3,
        3.92,
        "Te trzy połączenia zwrotne\nnie skracają ścieżek od NVDA.",
        fontsize=7.8,
        color="#444444",
        linespacing=1.45,
    )
    fig.legend(
        handles=[
            Line2D([], [], color=BLUE, lw=1.2, label="Waga regresji"),
            Line2D([], [], color=GREY, lw=1.2, ls="--", label="|t| < 2"),
            Line2D([], [], marker="o", color="#a6dba0", ls="", label="Pod symbolem: beta względem S&P 500"),
        ],
        loc="lower center",
        frameon=False,
        ncol=3,
        fontsize=7.7,
    )
    save(fig, "routes")


def topology() -> None:
    """Full directed graph in matrix form, grouping by broad line of business."""
    g = load_graph("firm50")
    groups = [
        "COP EOG VLO MPC NEE DUK",
        "FCX NEM NUE AA DOW CE PKG",
        "NVR KBH MLM IR XYL HUBB GNRC",
        "GM TSLA TDG DAL UAL ODFL UPS",
        "NVDA AMD QCOM DELL MSFT EPAM GOOGL META AMZN NFLX",
        "JPM MET GS",
        "ALGN HCA ABBV ZTS",
        "CALM CMG SBUX RL DG ORLY",
    ]
    names = " ".join(groups).split()
    if len(names) != 50 or set(names) != set(g.companies()):
        raise ValueError("Incomplete matrix")
    fig, ax = plt.subplots(figsize=(7.1, 7.24))
    fig.subplots_adjust(left=0.077, right=0.996, top=0.92, bottom=0.016)
    ax.set(xlim=(-0.5, 49.5), ylim=(49.5, -0.5), aspect="equal")
    ax.set_xticks(range(50), names, rotation=90, fontsize=6.9)
    ax.set_yticks(range(50), names, fontsize=6.9)
    ax.xaxis.tick_top()
    ax.tick_params(length=0, pad=2)
    for i in range(50):
        if i % 2 == 0:
            ax.axhspan(i - 0.5, i + 0.5, color="#f2f5f7", zorder=-5)
    for x in np.cumsum([len(group.split()) for group in groups])[:-1]:
        ax.axhline(x - 0.5, lw=0.43, color="#aab3ba")
        ax.axvline(x - 0.5, lw=0.43, color="#aab3ba")
    ax.scatter(range(50), range(50), marker="x", c="#bbb", lw=0.4, s=10)
    for e in g.edges:
        if e.parent not in names:
            continue
        x, y = names.index(e.parent), names.index(e.child)
        ax.scatter(
            x,
            y,
            s=8 + 41 * min(1, abs(e.w_full)),
            marker="o" if e.w_full > 0 else "v",
            lw=0,
            c=BLUE if e.w_full > 0 else RED,
        )
    for tick in [*ax.get_xticklabels(), *ax.get_yticklabels()]:
        if tick.get_text() == "NVDA":
            tick.set_weight("bold")
            tick.set_color(RED)
    save(fig, "matrix")


def quartet_plot() -> None:
    data = pd.read_csv(OUT / "pair_risk.csv", dtype={"period": str})
    fig, axes = plt.subplots(1, 3, figsize=(7.05, 2.45), layout="constrained")
    rng = np.random.default_rng(7404)
    for ax, period in zip(axes, ["2024", "2025", "2026"], strict=True):
        frame = data[data.period == period]
        baseline = frame[frame.kind == "degree"].quartet.mean()
        for i, (k, color) in enumerate(zip(["degree", "sector"], [GREY, BLUE], strict=True)):
            x = frame[frame.kind == k].quartet.to_numpy() - baseline
            ax.scatter(x, i + rng.uniform(-0.19, 0.19, len(x)), s=3, lw=0, color=color, alpha=0.56)
            ax.plot(x.mean(), i, marker="D", color="black", ms=3.3)
        v = float(frame[frame.kind == "peer"].quartet.iloc[0]) - baseline
        ax.plot(v, 2, marker="o", color=RED, ms=5)
        ax.text(v - 0.2, 2, signed(v), ha="right", va="center", fontsize=8, color=RED)
        ax.set_title("I–XI 2026" if period == "2026" else period, loc="left", fontsize=9)
        ax.set(xlim=(-1, 4.65), ylim=(-0.45, 2.45), xticks=[0, 1, 2, 3, 4])
        ax.set_yticks([0, 1, 2], ["Stopnie", "Stopnie i branże", "Graf badany"] if ax is axes[0] else [])
        ax.grid(axis="x", lw=0.4, color="#ddd")
        ax.set_xlabel("Różnica (p.p.)")
    save(fig, "quartets")


def historical() -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7.05, 2.62), layout="constrained")
    for lag, ax in enumerate(axes):
        df = pd.read_csv(OUT / f"edges_{lag}.csv", index_col=0)
        values = df.mean(axis=1)
        ax.hist(values.iloc[1:], bins=17, color=BLUE, edgecolor="white", alpha=0.7)
        ax.axvline(0, color="black", ls=":", lw=0.75)
        ax.axvline(values.iloc[0], color=RED, lw=1.4, label="Graf badany (" + signed(values.iloc[0]) + "%)")
        ax.set_title(
            ["(a) Kursy z tej samej sesji", "(b) Kursy opóźnione o sesję"][lag], loc="left", fontsize=9
        )
        ax.xaxis.set_major_formatter(_decimal)
        ax.set_xlabel("Zmniejszenie błędu (%)")
        ax.set_ylabel("Liczba grafów kontrolnych")
        ax.margins(y=0.34)
        ax.legend(loc="upper left", frameon=False, fontsize=7.3)
    save(fig, "controls")


def price_graph() -> None:
    """Plot all 50 companies in a compact grouped adjacency list with signed weights."""
    graph = load_graph("firm50")
    d = distances(graph)
    nodes = sorted(d, key=lambda c: (d[c] if d[c] >= 0 else 10, c))
    full_names = dict(
        zip(
            graph.companies(),
            [
                "ConocoPhillips",
                "EOG Resources",
                "Valero Energy",
                "Marathon Petroleum",
                "NextEra Energy",
                "Duke Energy",
                "Delta Air Lines",
                "United Airlines",
                "Old Dominion Freight Line",
                "Freeport-McMoRan",
                "Newmont",
                "Nucor",
                "Alcoa",
                "NVIDIA",
                "Advanced Micro Devices",
                "Alphabet",
                "Meta Platforms",
                "JPMorgan Chase",
                "Dow",
                "Celanese",
                "Ingersoll Rand",
                "Xylem",
                "Generac",
                "Hubbell",
                "General Motors",
                "Tesla",
                "TransDigm",
                "NVR",
                "KB Home",
                "Martin Marietta Materials",
                "Packaging Corp. of America",
                "Cal-Maine Foods",
                "Chipotle Mexican Grill",
                "Starbucks",
                "Microsoft",
                "EPAM Systems",
                "MetLife",
                "Goldman Sachs",
                "Align Technology",
                "HCA Healthcare",
                "AbbVie",
                "Zoetis",
                "Ralph Lauren",
                "Dollar General",
                "Amazon",
                "Netflix",
                "Dell Technologies",
                "Qualcomm",
                "United Parcel Service",
                "O’Reilly Automotive",
            ],
            strict=True,
        )
    )
    fig, ax = plt.subplots(figsize=(7.1, 9.3))
    ax.set(xlim=(0, 12.9), ylim=(49.9, -2))
    ax.axis("off")
    for x, title in [
        (0.02, "d"),
        (0.61, "Spółka"),
        (1.7, "Nazwa"),
        (5.33, "Sygnały od innych spółek i wagi regresji"),
    ]:
        ax.text(x, -1.34, title, va="center", fontweight="bold", fontsize=7.6)
    count = 0
    for i, c in enumerate(nodes):
        if i % 2 == 0:
            ax.axhspan(i - 0.5, i + 0.5, color="#f1f5f8", zorder=-2)
        if not i or d[c] != d[nodes[i - 1]]:
            ax.axhline(i - 0.5, color="#858585", lw=0.48)
        ax.text(0.05, i, d[c] if d[c] >= 0 else "–", va="center", fontsize=7.1)
        ax.text(0.61, i, c, va="center", fontweight="bold", fontsize=7.1)
        ax.text(1.7, i, full_names[c], va="center", fontsize=7.1)
        edges = [e for e in graph.edges if e.parent in d and e.child == c]
        if not edges:
            ax.text(5.33, i, "–", va="center", fontsize=7.1, color=GREY)
        for j, e in enumerate(edges):
            count += 1
            x = 5.33 + j * 2.45
            ax.text(x, i, e.parent, va="center", fontsize=7.1)
            ax.text(
                x + 2.14,
                i,
                signed(e.w_full),
                ha="right",
                va="center",
                color=BLUE if e.w_full >= 0 else RED,
                fontsize=7.1,
            )
    if count != 150:
        raise ValueError("Unexpected number of company edges")
    ax.axhline(49.5, color="#585858", lw=0.7)
    save(fig, "register")


def plot_series(ax, values, color, name, style, marker) -> None:
    a = values.to_numpy()
    rng = np.random.default_rng(8101)
    lo, hi = np.percentile(a[rng.integers(len(a), size=(10000, len(a)))].mean(axis=1), [2.5, 97.5], axis=0)
    ax.fill_between(values.columns, lo, hi, color=color, alpha=0.16, lw=0)
    ax.plot(values.columns, a.mean(axis=0), marker=marker, ms=2.7, lw=1.1, color=color, ls=style, label=name)
    ax.set_xticks([1, 3, 5, 7, 10])
    ax.axhline(0, color="black", ls=":", lw=0.6, zorder=-2)
    ax.yaxis.set_major_formatter(_decimal)
    ax.grid(axis="y", lw=0.34, color="#d8d8d8")
    ax.set_xlim(0.8, 10.2)


def ownership() -> None:
    """Compare the same pairs of issuers in the two initial allocations."""
    matrices = [pd.read_csv(OUT / f"owners_{key}.csv", index_col=0) for key in LABELS]
    # Walk the five cycles along their strongest overlaps, starting with NVDA.
    order = []
    remaining = set(matrices[0].index)
    while remaining:
        c = "NVDA" if not order else min(remaining)
        for _ in range(10):
            order.append(c)
            remaining.remove(c)
            if remaining:
                c = max(sorted(remaining), key=lambda x: matrices[0].loc[c, x])
    fig, axes = plt.subplots(1, 2, figsize=(7.1, 3.19), layout="constrained")
    for ax, frame, title in zip(axes, matrices, ["(a) Portfele w grupach", "(b) Po zamianach"], strict=True):
        values = frame.loc[order, order].to_numpy() * 100
        np.fill_diagonal(values, np.nan)
        mesh = ax.imshow(values, cmap="Blues", vmin=0, vmax=80, interpolation="none")
        ax.set_title(title, fontsize=9, loc="left")
        ax.set_xticks(range(0, 50, 10), order[::10])
        ax.set_yticks(range(0, 50, 10), order[::10])
        for i in range(10, 50, 10):
            ax.axvline(i - 0.5, color="#888888", lw=0.36)
            ax.axhline(i - 0.5, color="#888888", lw=0.36)
    fig.colorbar(mesh, ax=axes, shrink=0.88, label="Wspólni właściciele (%)")
    save(fig, "owners")


def wave() -> None:
    data = pd.read_csv(OUT / "pairs.csv")
    no = data[data.share == 0].groupby(["seed", "day"]).mean(numeric_only=True).reset_index()
    fig, axes = plt.subplots(1, 2, figsize=(7.15, 2.95), layout="constrained")
    for i, (ax, series, title) in enumerate(
        zip(
            axes,
            [["abs_near", "abs_far", "abs_spill"], ["abs_far", "abs_spill"]],
            ["(a) Wszystkie grupy", "(b) Powiększenie dwóch słabszych reakcji"],
            strict=True,
        )
    ):
        for metric in series:
            k = ["abs_near", "abs_far", "abs_spill"].index(metric)
            plot_series(
                ax,
                no.pivot(index="seed", columns="day", values=metric),
                [BLUE, ORANGE, GREEN][k],
                ["Jeden krok", "2–4 kroki", "Brak ścieżki"][k],
                ["-", "--", "-."][k],
                ["o", "s", "^"][k],
            )
        ax.set_title(title, fontsize=8.4, loc="left")
        ax.set_xlabel("Zamknięcie od wiadomości")
        ax.set_ylabel("Średni moduł różnicy (p.p.)")
        ax.margins(y=0.1)
        ax.set_ylim(bottom=0, top=ax.get_ylim()[1] * 1.3)
        ax.legend(fontsize=7.2, loc="upper left", frameon=False, ncol=1 if i == 0 else 2)
    save(fig, "wave")


def spillover() -> None:
    data = pd.read_csv(OUT / "pairs.csv")
    fig, axes = plt.subplots(2, 3, figsize=(7.15, 4.62), layout="constrained")
    for col, share in enumerate([0, 0.5, 1.0]):
        for row, metric in enumerate(["spill", "secondary"]):
            ax = axes[row, col]
            if metric == "secondary" and share == 0:
                ax.axis("off")
                handles, labels = axes[0, 0].get_legend_handles_labels()
                ax.legend(handles, labels, frameon=False, loc="center left", fontsize=8)
                ax.text(
                    0.04,
                    0.18,
                    "Bez limitów próg nie może\nzostać przekroczony.",
                    transform=ax.transAxes,
                    fontsize=7.5,
                )
                continue
            for k, (key, name) in enumerate(LABELS.items()):
                part = data[(data.share == share) & (data.network == key)]
                plot_series(
                    ax,
                    part.pivot(index="seed", columns="day", values=metric),
                    [BLUE, ORANGE][k],
                    name,
                    ["-", "--"][k],
                    ["o", "s"][k],
                )
            ax.axvline(5, color=GREY, ls=":", lw=0.75)
            if row == 0:
                ax.set_title(f"Z limitem strat: {share:.0%}", fontsize=8.7, loc="left")
            else:
                ax.set_xlabel("Zamknięcie od wiadomości", fontsize=7.6)
            if row == 0 and col == 0:
                ax.set_ylabel("Różnica stóp zwrotu (p.p.)")
            if row == 1 and col == 1:
                ax.set_ylabel("Dodatkowe osoby")
    save(fig, "cascade")


def portfolios() -> None:
    frame = pd.read_csv(OUT / "pairs.csv")
    fig, axes = plt.subplots(1, 2, figsize=(7.1, 3.35), layout="constrained", sharey=True)
    for ax, key in zip(axes, ["tail1", "tail4"], strict=True):
        ax.set_title({"tail1": "(a) Jedna spółka", "tail4": "(b) Cztery spółki"}[key], fontsize=9, loc="left")
        for i, share in enumerate([0, 0.5, 1.0]):
            sub = frame[(frame.share == share) & (frame.day == 5)]
            values = sub.pivot(index="seed", columns="network", values=key)[list(LABELS)]
            y = 2 - i
            for j, (_, r) in enumerate(values.iterrows()):
                jitter = (j - 5.5) * 0.043
                ax.plot(
                    r.to_numpy(), [y + jitter + 0.045, y + jitter - 0.045], color="#b6b6b6", lw=0.55, zorder=0
                )
                ax.scatter(
                    r.to_numpy(),
                    [y + jitter + 0.045, y + jitter - 0.045],
                    color=[BLUE, ORANGE],
                    s=7,
                    zorder=1,
                )
        ax.set_yticks([0, 1, 2], ["100%", "50%", "0%"])
        ax.set_ylim(-0.48, 2.48)
        ax.grid(axis="x", lw=0.4, color="#d8d8d8")
        ax.set_xlabel("Piąty percentyl różnicy (p.p.)")
        ax.xaxis.set_major_formatter(_decimal)
    axes[0].set_ylabel("Udział inwestorów z limitem")
    axes[0].legend(
        handles=[
            Line2D([], [], ls="", color=c, marker="o", ms=4, label=t)
            for c, t in zip([BLUE, ORANGE], LABELS.values(), strict=True)
        ],
        loc="upper left",
        frameon=False,
        fontsize=7.2,
    )
    save(fig, "portfolio")


def fmt(x: float, places: int = 2) -> str:
    if abs(x) < 0.5 * 10 ** (-places):
        x = 0
    return "$" + f"{x:.{places}f}".replace(".", "{,}") + "$"


def export_tables() -> None:
    stats = pd.read_csv(OUT / "summary.csv")
    f = stats[stats.day == 5].set_index(["network", "share", "metric"]).sort_index()

    def write(name: str, rows: list[list[str]]) -> None:
        text = "".join(" & ".join(r) + r"\\" + "\n" for r in rows)
        (REPORT / f"firm_{name}.tex").write_text(text, encoding="utf-8")

    real = pd.read_csv(OUT / "pair_risk.csv", dtype={"period": str})
    rows = []
    for period, name in [("2024", "2024"), ("2025", "2025"), ("both", "2024--2025"), ("2026", "I--XI 2026")]:
        result = real[real.period == period].groupby("kind")[["risk", "quartet"]].mean()
        rows.append(
            [
                name,
                *[
                    fmt(result.loc[k, metric])
                    for metric in ["risk", "quartet"]
                    for k in ["peer", "degree", "sector"]
                ],
            ]
        )
    write("real", rows)
    rows = []
    channels = []
    baskets = []
    for share in [0, 0.5, 1.0]:
        label = f"{share:.0%}".replace("%", r"\%")
        c = f.loc[("difference", share, "spill"), :]
        rows.append(
            [
                label,
                *[fmt(f.loc[(k, share, "spill"), "mean"], 3) for k in LABELS],
                fmt(c["mean"], 3),
                f"[{fmt(c.lo, 3)}; {fmt(c.hi, 3)}]",
            ]
        )
        for k, name in zip(LABELS, ["Grupy", "Zamiany"], strict=True):
            s = f.loc[(k, share), "mean"]
            channels.append([name, label, *[fmt(s[m]) for m in ["exposed", "secondary", "breadth", "floor"]]])
            baskets.append([name, label, fmt(s.tail1), fmt(s.tail4), fmt(s.spill), fmt(s.loss10) + r"\%"])
    write("contrasts", rows)
    write("channels", channels)
    write("baskets", baskets)
    no = stats[(stats.share == 0) & (stats.network != "difference")].groupby(["metric", "day"])["mean"].mean()
    write(
        "distance",
        [
            [title, str(n), *[fmt(abs(no.loc[key, day]), 3) for day in [1, 3, 5, 10]]]
            for title, key, n in [
                ("NVDA", "origin", 1),
                ("Jeden krok", "abs_near", 6),
                ("Dwa do czterech kroków", "abs_far", 9),
                ("Bez ścieżki", "abs_spill", 34),
            ]
        ],
    )
    data = pd.read_csv(OUT / "assets.csv")
    g = load_graph("firm50")
    peak = data[(data.day == 5) & (data.share == 0)].groupby("asset").gap.mean()
    write(
        "direct",
        [
            [e.child, fmt(e.w_full, 3), fmt(e.t_stat_full), fmt(peak[e.child])]
            for e in g.edges
            if e.parent == "NVDA"
        ],
    )
    wide = data[data.day == 5].pivot_table(index="asset", columns=["share", "network"], values="gap")
    dist = distances(g)
    payload = {
        "nodes": {
            name: {"d": dist[name], "values": wide.loc[name].round(6).tolist()}
            for name in sorted(dist, key=lambda c: dist[c] if dist[c] >= 0 else 99)
        },
        "edges": [(e.parent, e.child, e.w_full) for e in g.edges if e.parent in dist],
    }
    page = (REPORT / "firm_template.html").read_text(encoding="utf-8")
    (REPORT / "firm50.html").write_text(
        page.replace("__STUDY_DATA__", json.dumps(payload, allow_nan=False)), encoding="utf-8"
    )
    with zipfile.ZipFile(REPORT / "firm50_tables.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(OUT.glob("*.csv")):
            z.write(path, path.name)
        for file in ["nodes.csv", "edges.csv", "meta.json"]:
            z.write(paths.graph_dir() / "firm50" / file, "graph/" + file)
        z.write(paths.PROJECT_ROOT / "configs/firm50/cascade50.yaml", "cascade50.yaml")
        z.write(paths.mapping_dir() / "firm50_sources.json", "firm50_sources.json")
        z.write(paths.mapping_dir() / "firm50_holdout.json", "firm50_holdout.json")
        z.write(paths.PROJECT_ROOT / "docs/plans/firm50_validation.md", "firm50_validation.md")
        z.write(paths.PROJECT_ROOT / "scripts/check_firm50.py", "check_firm50.py")


def main() -> None:
    routes()
    price_graph()
    historical()
    topology()
    quartet_plot()
    ownership()
    wave()
    spillover()
    portfolios()
    export_tables()


if __name__ == "__main__":
    main()
