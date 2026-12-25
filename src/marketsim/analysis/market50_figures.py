"""Directed paths, complete signed adjacency and paired outcomes for the Polish report."""

from __future__ import annotations

import json
import zipfile

import matplotlib
import numpy as np
import pandas as pd

from marketsim import paths
from marketsim.analysis.market50 import OUT, distances, estimate
from marketsim.graph.api import load_graph

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Patch

INK, BLUE, TEAL, ORANGE, GRAY = "#102f46", "#255796", "#007b74", "#c64925", "#637887"
DEST = paths.PROJECT_ROOT / "docs/figures"
LABELS = {"clustered": "Pięć grup", "shuffled": "Po zamianach"}
plt.rcParams.update(
    {
        "font.size": 11,
        "text.color": INK,
        "axes.labelcolor": INK,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": False,
        "axes.edgecolor": "#9faebb",
        "xtick.color": INK,
        "ytick.color": INK,
        "ytick.major.size": 0,
        "pdf.fonttype": 42,
    }
)


def save(fig: plt.Figure, name: str) -> None:
    fig.savefig(DEST / f"market50_{name}.png", dpi=210, bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)


def label(c: str) -> str:
    return c.removeprefix("FF_")


def topology() -> None:
    graph = load_graph("pilot50")
    d = distances(graph)
    # Within each depth, arrange siblings next to each other for legible arrows.
    layers = [
        ["NVDA"],
        ["GOOGL", "META", "FF_ElcEq", "FF_Aero", "FF_Telcm"],
        ["FF_Mach"],
        ["COP", "EOG", "FF_Autos", "NEM", "FCX"],
        ["VLO", "MPC", "FF_BldMt"],
        ["FF_Trans", "DAL", "UAL", "ODFL", "FF_Cnstr"],
        ["FF_Food", "FF_Agric", "FF_Soda", "FF_Beer"],
        ["FF_Meals", "FF_Txtls"],
        ["FF_Hlth", "FF_Clths"],
    ]
    if {n: i for i, layer in enumerate(layers) for n in layer} != {n: v for n, v in d.items() if v >= 0}:
        raise ValueError("Unexpected distance from NVDA")
    fig, ax = plt.subplots(figsize=(10.2, 9.5))
    ax.set(xlim=(-1.1, 10.5), ylim=(12.35, -0.65))
    ax.axis("off")
    pos = {}
    for i, layer in enumerate(layers):
        ax.text(-0.7, i, str(i), va="center", ha="center", color=GRAY, fontweight="bold")
        if i % 2 == 1:
            ax.axhspan(i - 0.39, i + 0.39, color="#f2f6f9", zorder=-3)
        for j, c in enumerate(layer):
            pos[c] = (5.05 + 2.06 * (j - (len(layer) - 1) / 2), i)
    for e in graph.edges:
        if e.parent in pos and d[e.child] == d[e.parent] + 1:
            x, y = pos[e.parent]
            a, b = pos[e.child]
            ax.annotate(
                "",
                xy=(a, b - 0.26),
                xytext=(x, y + 0.26),
                arrowprops={"arrowstyle": "-|>", "lw": 1.2, "color": "#7091a7", "shrinkA": 0, "shrinkB": 0},
            )
    ax.text(-0.95, 9, "Bez ścieżki od NVDA   /   22 aktywa", va="center", fontweight="bold", fontsize=13)
    for j, c in enumerate(n for n, v in d.items() if v == -1):
        pos[c] = (-0.28 + (j % 8) * 1.41, 9.94 + (j // 8) * 0.83)
    for c, (x, y) in pos.items():
        color = ORANGE if c == "NVDA" else TEAL if c.startswith("FF_") else BLUE
        width = 1.28 if d[c] < 0 else 1.65
        ax.add_patch(
            FancyBboxPatch(
                (x - width / 2, y - 0.23),
                width,
                0.46,
                boxstyle="round,pad=0.02,rounding_size=0.09",
                fc=color,
                ec="none",
                zorder=3,
            )
        )
        ax.text(
            x, y, label(c), ha="center", va="center", color="white", fontweight="bold", fontsize=10, zorder=4
        )
    ax.legend(
        handles=[
            Patch(color=c, label=t)
            for c, t in [(ORANGE, "Źródło"), (BLUE, "Akcja"), (TEAL, "Portfel branżowy FF49")]
        ],
        loc="upper right",
        bbox_to_anchor=(1, 1.10),
        ncol=3,
        frameon=False,
    )
    ax.text(-0.7, -0.95, "Kroki", color=GRAY, ha="center")
    save(fig, "paths")

    names, w = graph.company_weight_matrix()
    order = list(pos)
    ix = [names.index(c) for c in order]
    a = w.T[np.ix_(ix, ix)]
    fig, ax = plt.subplots(figsize=(10, 10))
    ax.set_aspect("equal")
    ax.set(xlim=(-0.5, 49.5), ylim=(49.5, -0.5))
    ax.set_xticks(range(50), list(map(label, order)), rotation=90, fontsize=9)
    ax.set_yticks(range(50), list(map(label, order)), fontsize=9)
    ax.xaxis.tick_top()
    ax.tick_params(length=0)
    ax.set_xticks(np.arange(-0.5, 50), minor=True)
    ax.set_yticks(np.arange(-0.5, 50), minor=True)
    ax.tick_params(which="minor", length=0)
    ax.grid(which="minor", color="#dce6eb", lw=0.46)
    for v in [0.5, 5.5, 27.5]:
        ax.axhline(v, color=GRAY, lw=1)
        ax.axvline(v, color=GRAY, lw=1)
    for c, y, x in zip(order, ax.get_yticklabels(), ax.get_xticklabels(), strict=True):
        color = ORANGE if c == "NVDA" else TEAL if c.startswith("FF_") else BLUE
        y.set_color(color)
        x.set_color(color)
    rows, cols = np.nonzero(a)
    for positive, color, text in [(True, BLUE, "Waga dodatnia"), (False, ORANGE, "Waga ujemna")]:
        mask = (a[rows, cols] > 0) == positive
        ax.scatter(cols[mask], rows[mask], c=color, s=42, marker="s", label=text, zorder=3)
    ax.set_ylabel("Źródło sygnału", labelpad=9)
    ax.set_title("Odbiorca sygnału", pad=12, fontweight="bold")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 0), frameon=False, ncol=2)
    save(fig, "matrix")


def ownership() -> None:
    networks = {key: pd.read_csv(OUT / f"owners_{key}.csv", index_col=0) for key in LABELS}
    original = networks["clustered"]
    order = []
    for c in ["NVDA", *original.index]:
        if c in order:
            continue
        # The cyclic assignment can leave zero overlap inside a block. Use connected components.
        block = {c}
        for _ in range(10):
            block.update(original.columns[(original.loc[sorted(block)] > 0).any()])
        if len(block) != 10:
            raise ValueError("Expected five groups of ten")
        order.extend([c, *sorted(block - {c})])
    graph = load_graph("pilot50")
    unreachable = [c for c in order if distances(graph)[c] < 0]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.9), layout="constrained")
    for ax, (key, title) in zip(axes, LABELS.items(), strict=True):
        a = 100 * networks[key].loc[order, order].to_numpy()
        np.fill_diagonal(a, np.nan)
        im = ax.imshow(a, cmap="GnBu", vmin=0, vmax=80, interpolation="nearest")
        ax.set_title(title, loc="left", fontweight="bold")
        ax.set_xticks([0, 9, 19, 29, 39, 49], ["1", "10", "20", "30", "40", "50"])
        ax.set_yticks([0, 9, 19, 29, 39, 49], ["NVDA", "10", "20", "30", "40", "50"])
        ax.add_patch(plt.Rectangle((-0.5, -0.5), 50, 1, fill=False, color=ORANGE, clip_on=False, lw=1.5))
        n = (networks[key].loc["NVDA", unreachable] > 0).sum()
        ax.set_xlabel(f"Wspólny właściciel z NVDA w {n} z 22 aktywów")
    fig.colorbar(im, ax=axes, shrink=0.75, label="Wspólni właściciele (%)")
    save(fig, "ownership")


def history() -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.55), layout="constrained")
    for lag, ax in enumerate(axes):
        frame = pd.read_csv(OUT / f"edges_pilot50_matched_{lag}.csv", index_col=0)
        values = frame.mean(axis=1)
        ax.hist(values.iloc[1:], bins=16, color="#78a7c7", edgecolor="white")
        ax.axvline(0, color=GRAY, lw=1)
        ax.axvline(values.iloc[0], color=ORANGE, lw=2.3)
        ax.set_title(["Ta sama sesja", "Poprzednia sesja"][lag], fontweight="bold", loc="left")
        ax.set_ylabel("Liczba grafów kontrolnych")
        ax.set_xlabel("Redukcja błędu względem modelu bazowego (%)")
        ax.text(
            0.96,
            0.95,
            f"{values.iloc[0]:+.2f}%".replace(".", ","),
            transform=ax.transAxes,
            color=ORANGE,
            ha="right",
            va="top",
            fontweight="bold",
            bbox={"facecolor": "white", "edgecolor": "none"},
        )
    save(fig, "history")


def lines(stats: pd.DataFrame, metric: str, axis: str, filename: str) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.75), sharey=True, layout="constrained")
    for ax, share in zip(axes, [0, 0.5, 1], strict=True):
        ax.axhline(0, color=GRAY, lw=0.8)
        ax.grid(axis="y", color="#e2e8eb")
        ax.axvline(5, color=GRAY, ls=":", lw=1)
        for (key, name), color in zip(LABELS.items(), [BLUE, ORANGE], strict=True):
            f = stats[(stats.metric == metric) & (stats.share == share) & (stats.network == key)].sort_values(
                "day"
            )
            ax.fill_between(f.day, f.lo, f.hi, color=color, alpha=0.13)
            ax.plot(f.day, f["mean"], color=color, lw=2, marker="o", ms=3, label=name)
        ax.set_xticks([1, 3, 5, 7, 10])
        ax.set_xlabel("Zamknięcie od wiadomości")
        ax.set_title(f"Z limitem   {share:.0%}", fontweight="bold", loc="left")
    axes[0].set_ylabel(axis)
    axes[1].legend(loc="lower center", bbox_to_anchor=(0.5, 1.12), ncol=2, frameon=False)
    save(fig, filename)


def by_seed() -> None:
    data = pd.read_csv(OUT / "pairs.csv")
    f = data[data.day == 5].pivot(index="seed", columns=["network", "share"], values="spill")
    diff = f["clustered"] - f["shuffled"]
    fig, ax = plt.subplots(figsize=(10, 3.6), layout="constrained")
    ax.axhline(0, color=INK, lw=1)
    ax.grid(axis="y", color="#e2e8eb")
    ax.set_axisbelow(True)
    for k, color in enumerate([GRAY, TEAL, ORANGE]):
        ax.bar(
            np.arange(12) + (k - 1) * 0.25,
            diff[k / 2],
            width=0.24,
            label=f"{k / 2:.0%} z limitem",
            color=color,
        )
    ax.set_xticks(np.arange(12), diff.index)
    ax.set_xlabel("Ziarno symulacji")
    ax.set_ylabel("Grupy minus zamiany (p.p.)")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1), ncol=3, frameon=False)
    save(fig, "seeds")


def portfolios(stats: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6), layout="constrained", sharey=True)
    for ax, (key, name) in zip(axes, LABELS.items(), strict=True):
        sub = stats[(stats.day == 5) & (stats.network == key)].sort_values("share")
        for i, (metric, title, color) in enumerate(
            [("tail1", "1 aktywo", BLUE), ("tail4", "4 aktywa", TEAL), ("spill", "22 aktywa", ORANGE)]
        ):
            f = sub[sub.metric == metric]
            ax.bar(np.arange(3) + 0.24 * (i - 1), f["mean"], width=0.23, color=color, label=title)
        ax.axhline(0, color=INK, lw=0.9)
        ax.set_title(name, fontweight="bold", loc="left")
        ax.set_xticks(range(3), ["0%", "50%", "100%"])
        ax.set_xlabel("Udział inwestorów z limitem")
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#e2e8eb")
    axes[0].set_ylabel("Piąty percentyl różnicy (p.p.)")
    axes[1].legend(loc="lower right", bbox_to_anchor=(1, 1.09), frameon=False, ncol=3)
    save(fig, "portfolios")


def asset_map() -> None:
    """Connect all reported price contrasts to their signed graph distances."""
    from matplotlib.colors import SymLogNorm

    frame = pd.read_csv(OUT / "assets.csv")
    f = frame[frame.day == 5].pivot_table(
        index=["asset", "distance"], columns=["share", "network"], values="gap"
    )
    order = sorted(f.index, key=lambda x: (x[1] if x[1] >= 0 else 99, x[0]))
    values = f.loc[order].to_numpy()
    if values.shape != (50, 6) or not np.isfinite(values).all():
        raise ValueError("Missing asset responses")
    fig, ax = plt.subplots(figsize=(8, 11.3))
    norm = SymLogNorm(linthresh=1, vmin=-100, vmax=100, base=10)
    ax.imshow(values, cmap="RdBu", norm=norm, aspect="auto", interpolation="nearest")
    for row, (c, d) in enumerate(order):
        ax.text(
            -0.99,
            row,
            label(c),
            ha="right",
            va="center",
            fontsize=9,
            color=TEAL if c.startswith("FF_") else BLUE,
            fontweight="bold",
        )
        ax.text(-0.74, row, d if d >= 0 else "–", ha="center", va="center", color=GRAY, fontsize=9)
        for col, v in enumerate(values[row]):
            text = f"{v:.2f}" if abs(v) >= 0.005 else "0,00"
            ax.text(
                col,
                row,
                text.replace(".", ","),
                ha="center",
                va="center",
                fontsize=9,
                color="white" if abs(v) > 6 else INK,
            )
        if row and d != order[row - 1][1]:
            ax.axhline(row - 0.5, color=GRAY, lw=0.7)
    for x in [1.5, 3.5]:
        ax.axvline(x, color="white", lw=3)
    for i, share in enumerate([0, 50, 100]):
        ax.text(2 * i + 0.5, -2.62, f"Z limitem   {share}%", fontsize=11, fontweight="bold", ha="center")
    for i in range(6):
        ax.text(i, -1.16, "Grupy" if i % 2 == 0 else "Zamiany", ha="center", fontsize=9)
    ax.text(-0.99, -1.16, "Aktywo", ha="right", fontsize=9)
    ax.text(-0.74, -1.16, "d", ha="center", fontsize=9)
    ax.axis("off")
    save(fig, "assets")


def tables(stats: pd.DataFrame) -> None:
    """Render the three numerical tables from the same seed summaries as the plots."""

    def number(x: float) -> str:
        value = f"{x:.2f}" if abs(x) >= 0.005 else "0.00"
        return "$" + value.replace(".", "{,}") + "$"

    lookup = stats[stats.day == 5].set_index(["network", "share", "metric"]).sort_index()
    rows = {"contrasts": [], "channels": [], "baskets": []}
    for share in [0, 0.5, 1.0]:
        label = f"{share:.0%}".replace("%", r"\%")
        contrast = lookup.loc[("difference", share, "spill"), :]
        rows["contrasts"].append(
            [
                label,
                *[number(lookup.loc[(k, share, "spill"), "mean"]) for k in LABELS],
                number(contrast["mean"]),
                f"[{number(contrast.lo)}; {number(contrast.hi)}]",
            ]
        )
        for key, name in zip(LABELS, ["Grupy", "Zamiany"], strict=True):
            sub = lookup.loc[(key, share), "mean"]
            rows["channels"].append(
                [name, label, *[number(sub[m]) for m in ["exposed", "secondary", "breadth", "floor"]]]
            )
            rows["baskets"].append(
                [name, label, number(sub.tail1), number(sub.tail4), number(sub.loss10) + r"\%"]
            )
    for kind, body in rows.items():
        dest = DEST.parent / "report" / f"market50_{kind}.tex"
        dest.write_text("".join(" & ".join(line) + r"\\" + "\n" for line in body), encoding="utf-8")


def interactions() -> None:
    """Preserve the pairing across limit policies and the two networks."""
    pairs = pd.read_csv(OUT / "pairs.csv")
    rng = np.random.default_rng(8101)
    results = []
    for day in (3, 5, 10):
        frame = pairs[pairs.day == day]
        pivot = frame.pivot(index="seed", columns=["network", "share"], values="spill")
        gaps = pivot["clustered"] - pivot["shuffled"]
        for low, high in ((0, 0.5), (0.5, 1), (0, 1)):
            values = (gaps[high] - gaps[low]).to_numpy()
            results.append({"day": day, "low": low, "high": high, **estimate(values, rng)})
    pd.DataFrame(results).to_csv(OUT / "interactions.csv", index=False)


def interactive() -> None:
    """Embed the exact 50-node graph and six fifth-close contrasts in an offline viewer."""
    graph = load_graph("pilot50")
    d = distances(graph)
    frame = pd.read_csv(OUT / "assets.csv")
    f = frame[frame.day == 5].pivot_table(index="asset", columns=["share", "network"], values="gap")
    if list(f.columns) != [(share, name) for share in [0, 0.5, 1] for name in LABELS]:
        raise ValueError("Unexpected scenario order")
    nodes = {
        name: {"d": d[name], "values": f.loc[name].round(6).tolist()}
        for name in sorted(d, key=lambda c: d[c] if d[c] >= 0 else 99)
    }
    edges = [(e.parent, e.child, e.w_full) for e in graph.edges if e.parent in d]
    data = json.dumps({"nodes": nodes, "edges": edges}, allow_nan=False)
    report = DEST.parent / "report"
    page = (report / "market50_template.html").read_text(encoding="utf-8")
    (report / "market50.html").write_text(page.replace("__STUDY_DATA__", data), encoding="utf-8")


def main() -> None:
    stats = pd.read_csv(OUT / "summary.csv")
    topology()
    ownership()
    history()
    lines(stats, "spill", "Różnica stóp zwrotu (p.p.)", "spill")
    lines(stats, "secondary", "Dodatkowi inwestorzy", "secondary")
    asset_map()
    by_seed()
    portfolios(stats)
    tables(stats)
    interactions()
    interactive()
    with zipfile.ZipFile(DEST.parent / "report/market50_tables.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(OUT.glob("*.csv")):
            z.write(path, path.name)
        for path in sorted((paths.graph_dir() / "pilot50").iterdir()):
            if path.name in {"edges.csv", "nodes.csv", "meta.json"}:
                z.write(path, "graph/" + path.name)
        z.write(paths.PROJECT_ROOT / "configs/market50/cascade50.yaml", "cascade50.yaml")


if __name__ == "__main__":
    main()
