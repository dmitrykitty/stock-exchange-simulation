"""Reproducible Polish figures and summary archive for the risk chapter."""

from __future__ import annotations

import zipfile
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

from marketsim import paths

matplotlib.use("Agg")
import matplotlib.pyplot as plt

BLUE, TEAL, RED = "#244D76", "#008577", "#C64F30"
INK = "#162E40"
POLICIES = [("off", "Bez limitów", BLUE), ("common", "Próg 5%", RED), ("spread", "Progi 3–7%", TEAL)]
LABELS = {"clustered": "Portfele w trzech grupach", "shuffled": "Portfele przemieszane"}
plt.rcParams.update(
    {
        "font.size": 10.5,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": False,
        "axes.edgecolor": "#92A4AE",
        "axes.labelcolor": INK,
        "text.color": INK,
        "xtick.color": INK,
        "ytick.color": INK,
        "ytick.major.size": 0,
    }
)


def save(fig: plt.Figure, dest: Path, name: str) -> None:
    fig.savefig(dest / f"risk_{name}.png", dpi=210, bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)


def stability_chart(src: Path, dest: Path) -> None:
    df = pd.read_csv(src / "stability_seeds.csv")
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), layout="constrained", sharey=True)
    for ax, capital in zip(axes, [0.5, 0.8], strict=True):
        ax.set_title(f"Fundusze kontrolują {int(capital * 100)}% kapitału", fontweight="bold", loc="left")
        ax.grid(axis="y", color="#e2e8eb")
        ax.set_axisbelow(True)
        for h, color, marker in [(0, BLUE, "o"), (0.6, RED, "s")]:
            part = df[(df.capital == capital) & (df.h == h)]
            for k, style in [(1, "--"), (18, "-")]:
                values = part.groupby("trend")[f"mdd{k}"].mean()
                ax.plot(
                    [20, 30, 40],
                    values,
                    marker=marker,
                    color=color,
                    ls=style,
                    lw=2,
                    label=f"h = {str(h).replace('.', ',')}  ·  " + ("1 akcja" if k == 1 else "18 akcji"),
                )
        ax.set_xticks([20, 30, 40], ["20%", "30%", "40%"])
        ax.set_xlabel("Udział inwestorów trendowych")
        ax.set_ylim(0, 17)
    axes[0].set_ylabel("Średnie maksymalne obsunięcie (%)")
    axes[0].legend(frameon=False, fontsize=9, loc="upper left")
    save(fig, dest, "stability")


def portfolio_chart(src: Path, dest: Path) -> None:
    data = pd.read_csv(src / "baskets.csv")
    choices = pd.read_csv(src / "selection.csv").set_index("strategy")
    controls = pd.read_csv(src / "rewired_residual.csv").rank_corr
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 3.4), layout="constrained")
    a.set_title("Ryzyko 3060 portfeli", loc="left", fontweight="bold")
    a.scatter(data.vol, data.mdd, s=7, alpha=0.25, color=BLUE, edgecolors="none")
    for key, label, color, marker in [("historical", "Kowariancja", TEAL, "s"), ("full", "Graf", RED, "D")]:
        item = choices.loc[key]
        a.scatter(item.vol, item.mdd, s=60, c=color, marker=marker, label=label, edgecolors="white")
    a.legend(frameon=False, loc="upper left", fontsize=9)
    a.set_xlabel("Zmienność roczna (%)")
    a.set_ylabel("Maksymalne obsunięcie (%)")
    b.set_title("Ranking ryzyka po zmianie powiązań", loc="left", fontweight="bold")
    b.hist(controls, bins=22, color="#8BAFC7", edgecolor="white", label="200 zmian grafu")
    b.axvline(choices.loc["full_residual", "rank_corr"], color=RED, lw=2, label="Graf bazowy")
    b.set_xlabel("Korelacja rang Spearmana")
    b.set_ylabel("Liczba grafów")
    b.legend(frameon=False, loc="upper left", fontsize=9)
    save(fig, dest, "selection")


def ownership_chart(src: Path, dest: Path) -> None:
    data = pd.read_csv(src / "paths.csv")
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6), layout="constrained", sharey=True)
    rng = np.random.default_rng(7201)
    for ax, (topology, label) in zip(axes, LABELS.items(), strict=True):
        ax.set_title(label, fontweight="bold", loc="left")
        ax.grid(axis="y", color="#e2e8eb")
        ax.axvline(5, ls=":", color=INK, alpha=0.6)
        for policy, desc, color in POLICIES:
            frame = data[(data.topology == topology) & (data.policy == policy)].pivot(
                index="seed", columns="day", values="spill"
            )
            x = frame.columns.to_numpy() - 9
            y = frame.to_numpy()
            boot = y[rng.integers(len(y), size=(5000, len(y)))].mean(axis=1)
            lo, hi = np.quantile(boot, [0.025, 0.975], axis=0)
            ax.fill_between(x, lo, hi, color=color, alpha=0.15)
            ax.plot(x, y.mean(axis=0), color=color, lw=2, label=desc)
        ax.set_xticks(range(0, 11, 2))
        ax.set_xlabel("Kolejne zamknięcia od wiadomości")
    axes[0].set_ylabel("Różnica stóp zwrotu (p.p.)")
    axes[0].legend(frameon=False, loc="lower left", fontsize=8)
    save(fig, dest, "ownership")


def sensitivity_chart(src: Path, dest: Path) -> None:
    data = pd.read_csv(src / "robustness_seeds.csv")
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.1), layout="constrained")
    for ax, metric, title in zip(
        axes,
        ["spill", "secondary"],
        ["Pozostałe 15 spółek (p.p.)", "Limity poza grupą właścicieli NVDA"],
        strict=True,
    ):
        ax.set_title(title, loc="left", fontweight="bold")
        ax.grid(axis="y", color="#e2e8eb")
        x = [0, 25, 50, 75, 100]
        for (topology, label), color in zip(LABELS.items(), [BLUE, RED], strict=True):
            part = data[(data.topology == topology) & (data.shock == -0.5)].pivot(
                index="seed", columns="share", values=metric
            )
            ax.plot(x, part.to_numpy().T, color=color, lw=0.8, alpha=0.19)
            ax.plot(x, part.mean().to_numpy(), color=color, lw=2.4, marker="o", label=label)
        if metric == "secondary":
            ax.legend(frameon=False, fontsize=8, loc="upper left")
        ax.set_xticks(x, [f"{val}%" for val in x])
        ax.set_xlabel("Udział inwestorów z limitem")
    save(fig, dest, "sensitivity")


def edge_chart(src: Path, dest: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.3), layout="constrained")
    for ax, key, title in zip(
        axes,
        ["real_v1", "pilot50_matched"],
        ["18 akcji · 7 odbiorców", "50 aktywów · 33 odbiorców"],
        strict=True,
    ):
        values = pd.read_csv(src / f"edges_{key}_0.csv", index_col=0).mean(axis=1)
        ax.hist(values.iloc[1:], bins=17, color="#8BAFC7", edgecolor="white")
        ax.axvline(values.iloc[0], color=RED, lw=2.3)
        ax.set_title(title, loc="left", fontweight="bold")
        ax.set_ylabel("Liczba grafów kontrolnych")
        ax.set_xlabel("Redukcja błędu względem pięciu czynników (%)")
        ax.set_xlim(0, 25)
        ax.text(
            values.iloc[0] + 0.5,
            ax.get_ylim()[1] * 0.92,
            f"{values.iloc[0]:.2f}%".replace(".", ","),
            color=RED,
            fontweight="bold",
        )
    save(fig, dest, "edges")


def network_chart(src: Path, dest: Path) -> None:
    networks = {key: pd.read_csv(src / f"network_{key}.csv", index_col=0) for key in LABELS}
    clustered = networks["clustered"]
    order = []
    for ticker in ["NVDA", *clustered.index]:
        if ticker not in order:
            order.extend(clustered.loc[ticker][clustered.loc[ticker] > 0].sort_values(ascending=False).index)
    if len(set(order)) != len(clustered) or len(order) != len(clustered):
        raise ValueError("Expected three disjoint groups")
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.7), layout="constrained")
    for ax, (key, label) in zip(axes, LABELS.items(), strict=True):
        values = networks[key].loc[order, order].to_numpy() * 100
        np.fill_diagonal(values, np.nan)
        heat = ax.imshow(values, cmap="GnBu", vmin=0, vmax=100, interpolation="nearest")
        ax.set_xticks(range(len(order)), order, rotation=90, fontsize=8)
        ax.set_yticks(range(len(order)), order, fontsize=8)
        ax.set_title(label, fontweight="bold", loc="left")
        ax.add_patch(plt.Rectangle((-0.5, -0.5), len(order), 1, fill=False, color=RED, lw=1.6, clip_on=False))
    fig.colorbar(heat, ax=axes, shrink=0.8, label="Udział wspólnych właścicieli (%)")
    save(fig, dest, "network")


def confirmation_chart(src: Path, dest: Path) -> None:
    data = pd.read_csv(src / "confirmation_seeds.csv")
    wide = data.pivot(index="seed", columns=["topology", "share"], values="spill")
    diff = wide["clustered"] - wide["shuffled"]
    fig, ax = plt.subplots(figsize=(9.5, 2.95), layout="constrained")
    ax.axhline(0, color=INK, lw=1)
    ax.grid(axis="y", color="#e2e8eb")
    ax.set_axisbelow(True)
    for share, offset, color, label in [
        (0.5, -0.17, TEAL, "50% inwestorów z limitem"),
        (1.0, 0.17, RED, "100% inwestorów z limitem"),
    ]:
        ax.bar(np.arange(1, len(diff) + 1) + offset, diff[share], width=0.33, color=color, label=label)
    ax.set_xticks(np.arange(1, len(diff) + 1))
    ax.set_xlabel("Numer pary porównań na nowych ziarnach")
    ax.set_ylabel("Grupy − przemieszane (p.p.)")
    ax.legend(ncol=2, frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0))
    save(fig, dest, "confirmation")


def main() -> None:
    src = paths.runs_dir() / "risk" / "analysis"
    dest = paths.PROJECT_ROOT / "docs" / "figures"
    for chart in (
        stability_chart,
        portfolio_chart,
        ownership_chart,
        sensitivity_chart,
        edge_chart,
        confirmation_chart,
        network_chart,
    ):
        chart(src, dest)
    with zipfile.ZipFile(dest.parent / "report" / "risk_tables.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(src.glob("*.csv")):
            archive.write(path, path.name)


if __name__ == "__main__":
    main()
