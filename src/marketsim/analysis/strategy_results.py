"""Figures with the results of the strategy study (English labels).

``python -m marketsim.analysis.strategy_results`` reads runs/strategies: main_*.csv, knowledge.csv, links.csv,
stability.csv, replication.csv, commission.csv, young.csv, rich_makers.csv, calibration.csv (marketsim.analysis.strategies), details_*.csv
(marketsim.analysis.strategy_details) and the series added after the review (marketsim.analysis.strategy_checks).
"""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache

import numpy as np
import pandas as pd
import yaml
from matplotlib.colors import LinearSegmentedColormap

from marketsim import paths
from marketsim.analysis.figures import BLUE, GREEN, GREY, ORANGE
from marketsim.analysis.strategies import interval, market, windows
from marketsim.analysis.strategy_figures import INK, plt, save

RUNS = paths.runs_dir() / "strategies"
LABELS = {"graph": "Know the graph", "news": "Follow news only", "wrong_graph": "Relabelled graph", "trend": "Trend",
          "market_maker": "Market makers", "constant_mix": "Constant mix", "contrarian": "Contrarian", "noise": "Random"}
SIZE = {"graph": 50, "wrong_graph": 50, "news": 150, "trend": 50, "contrarian": 50, "noise": 100, "constant_mix": 50}
COLORS = {"graph": BLUE, "wrong_graph": ORANGE, "trend": GREEN}
SPEED = {1: "diffusion_1", 2: "diffusion_2", 5: "base", 10: "diffusion_10", 20: "diffusion_20"}
TIME = {0: "processing_0", 0.5: "base", 1: "processing_1", 2: "processing_2", 3: "processing_3"}
SHARE = {2: "share_2", 10: "base", 20: "share_20", 30: "share_30", 38: "share_38"}
HISTORY = (20, 60, 250, 1250)  # days of prices before the run
LINKS_ALONE = HISTORY[:2]  # lengths with a control that has the same correction and no links
FEES = {0: "fee_00", 0.05: "fee_05", 0.1: "fee_10", 0.2: "fee_20", 0.4: "fee_40"}  # % of the value of a trade
TREND = {5: "trend_5", 10: "base", 12: "trend_12", 14: "trend_14", 16: "trend_16", 18: "trend_18", 20: "trend_100",
         25: "trend_25", 30: "trend_150"}
RICH = {x: "rich_base" if c == "base" else f"rich_{c}" for x, c in TREND.items()}  # the same with the second scenario
# Gain over news only (pp), written in the protocol before the runs: 0.59 pp of version 2 times the share uncovered.
PREDICTED = {"base": 5.8, "reports": 0.1, "disclosed": 2.6, "hidden": 4.1, "industry": 5.1, "both": 6.7,
             "history_20": 2.5, "history_60": 5.1, "history_250": 7.2, "history_1250": 8.0,
             "graph_history_20": 4.8, "graph_history_60": 6.2, "graph_history_250": 7.6, "graph_history_1250": 8.0,
             "empty_history_20": 2.8, "empty_history_60": 5.1, "other_companies": 2.7,
             "other_industry": 2.3, "other_history_20": 0.9, "other_history_60": 3.0, "other_history_250": 4.6,
             "other_history_1250": 5.0, "other_graph_history_60": 3.1, "other_empty_history_60": 3.3,
             "young_prices": 4.4, "young_graph": 5.7}
CHOSEN_SPREAD = 40  # ticks of a stock at 100 USD, from the calibration
UNSTABLE, IN_A_ROW = 10.0, 5  # prices are on average more than 10% away from values for five sessions in a row
AGAINST = {"news": ("against news only", BLUE), "wrong_graph": ("against relabelled graph", ORANGE)}
LIGHT_BLUE = "#7fa8d9"
BLUES = LinearSegmentedColormap.from_list("blues", ["#f4f8fc", "#9ec5e6", BLUE])
SIGNED = LinearSegmentedColormap.from_list("signed", ["#e07a1f", "#f7d3b0", "#f7f7f7", "#b5d3ec", BLUE])


@lru_cache(maxsize=1)
def cells() -> dict[str, pd.DataFrame]:
    """Every cell of every file; the main study (three seeds) wins over the extra measurements (one seed)."""
    details = pd.read_csv(RUNS / "details_runs.csv")
    main = [*sorted(RUNS.glob("main_10?.csv")), *(RUNS / f"{n}.csv" for n in ("knowledge", "links", "stability", "replication", "commission", "young", "rich_makers"))]
    main = pd.concat([pd.read_csv(f) for f in main], ignore_index=True)
    return {c: f for c, f in details.groupby("cell")} | {c: f for c, f in main.groupby("cell")}


def detail(table: str, cell: str | None = "base") -> pd.DataFrame:
    frame = pd.read_csv(RUNS / f"details_{table}.csv")
    return frame if cell is None else frame[frame.cell == cell]


def gain(cell: str, other: str = "news", who: str = "graph") -> tuple:
    f = cells()[cell]
    return interval(f, f[f"profit_{who}"] - f[f"profit_{other}"])


def paired(cell: str, who: str, other_cell: str, other: str) -> tuple:
    """Difference of two gains over news only, measured in the same windows with the same seeds."""
    a, b = (cells()[c].set_index(["window", "seed"]).sort_index() for c in (cell, other_cell))
    d = (a[f"profit_{who}"] - a.profit_news) - (b[f"profit_{other}"] - b.profit_news)
    return interval(d.reset_index(), d.reset_index(drop=True))


def known() -> pd.DataFrame:
    """(cell, window): who has the knowledge, how far its owner and an investor who only follows the news are from the
    value (``unknown``, ``unknown_news``), and how far its estimates go in the right direction (``useful``), all in %. A
    cell of knowledge.yaml, links.yaml, replication.yaml or young.yaml measures its control group if it has one, any
    other cell the investors who know the graph."""
    folder = paths.PROJECT_ROOT / "configs" / "strategies"
    controls = {c: o for name in ("knowledge", "links", "replication", "young") for c, o in yaml.safe_load((folder / f"{name}.yaml").read_text(encoding="utf-8")).items()}
    k = pd.read_csv(RUNS / "details_known.csv").groupby(["cell", "window"], sort=False)[["unknown_news", "unknown_graph", "unknown_control", "useful_graph", "useful_control"]].mean()
    k = k.reset_index()
    k["who"] = [controls.get(c, {}).get("news", {}).get("control", "graph") for c in k.cell]
    for x in ("unknown", "useful"):
        k[x] = np.where(k.who == "graph", k[f"{x}_graph"], k[f"{x}_control"])
    return k.set_index(["cell", "window"])[["who", "unknown_news", "unknown", "useful"]]


def by_age() -> dict[tuple[str, str], tuple]:
    """Gain on "young" and "old" companies and the "difference" of the two, in the same windows with the same seeds: from
    the "best" estimate that uses prices alone, from the formula used with the graph but without links ("prices"), from
    prices and the "graph", and what the graph has "added" to the best estimate and to its own formula ("links")."""
    who = {"best": "history", "prices": "empty_history", "graph": "graph_history"}
    runs = {k: cells()[f"young_{k}"].set_index(["window", "seed"]).sort_index() for k in who}
    d = {(age, k): runs[k][f"{age}_{who[k]}"] - runs[k][f"{age}_news"] for age in ("young", "old") for k in who}
    d |= {("difference", k): d["young", k] - d["old", k] for k in who}
    d |= {(age, new): d[age, "graph"] - d[age, k] for age in ("young", "old", "difference") for new, k in (("added", "best"), ("links", "prices"))}
    return {k: interval(v.reset_index(), v.reset_index(drop=True)) for k, v in d.items()}


def predictions() -> pd.DataFrame:
    """Gain of every kind of knowledge: written down before the runs (PREDICTED, never fitted again) and measured."""
    k = known()
    rows = []
    for cell, predicted in PREDICTED.items():
        f, who = k.loc[cell], k.loc[cell].who.iloc[0]
        rows.append((cell, who, 100 * (1 - f.unknown.mean() / f.unknown_news.mean()), predicted, *gain(cell, who=who)))
    out = pd.DataFrame(rows, columns=["cell", "who", "uncovered", "predicted", "mean", "low", "high", "positive", "windows"]).set_index("cell")
    return out.assign(useful=k.useful.groupby("cell").mean())


def new_window() -> pd.DataFrame:
    """The slope fitted on seven windows, tested on the eighth: predicted and measured gain of every cell and window."""
    k = known().loc[list(PREDICTED)]
    share = (100 * (1 - k.unknown / k.unknown_news)).unstack()
    who = k.who.groupby("cell").first()
    value = pd.DataFrame({c: (cells()[c][f"profit_{who[c]}"] - cells()[c].profit_news).groupby(cells()[c].window).mean() for c in share.index}).T
    out = []
    for w in share:
        x, y = share.drop(columns=w).mean(axis=1), value.drop(columns=w).mean(axis=1)
        out.append(pd.DataFrame({"window": w, "slope": (x @ y) / (x @ x), "predicted": (x @ y) / (x @ x) * share[w], "measured": value[w]}))
    return pd.concat(out)


def uncovered() -> dict[tuple[int, float], float]:
    """(news speed, analysis time): % of the moves unknown to others that the graph uncovers."""
    k = pd.read_csv(RUNS / "details_knowledge.csv").groupby(["diffusion", "processing"])[["unknown_news", "unknown_graph"]].mean()
    return {(int(z), float(t)): 100 * (1 - r.unknown_graph / r.unknown_news) if r.unknown_news else 0.0
            for (z, t), r in k.iterrows()}


def speed_map() -> dict[tuple[int, float], tuple]:
    """(news speed, analysis time): gain from the graph with its interval."""
    names = {(5, t): c for t, c in TIME.items()} | {(z, 0.5): c for z, c in SPEED.items()}
    names |= {(z, t): f"map_{z}_{t}" for z, ts in {2: (1,), 10: (1, 2, 3, 5), 20: (1, 2, 3, 5)}.items() for t in ts}
    return {key: gain(c) for key, c in names.items()}


def slope(keys: list, share: dict, value: dict) -> float:
    """Gain per 1% uncovered, line through zero."""
    x, y = np.array([share[k] for k in keys]), np.array([value[k][0] for k in keys])
    return float(x @ y / (x @ x))


# ----- added after the review ----------------------------------------------------------------------------------
def added(table: str, *names: str) -> pd.DataFrame:
    """Runs of the cells ``names`` (all if none is given) in a table of ``strategy_checks``."""
    frame = pd.read_csv(RUNS / f"{table}.csv")
    return frame[frame.cell.isin(names)] if names else frame


def rivals(prefix: str = "") -> dict[str, tuple]:
    """The graph against as many companies chosen from prices, on one market; half of the runs with the two groups of
    investors exchanged. ``prefix`` other_ are the 47 other companies. Gains over news only and their difference."""
    f = added("information", f"{prefix}peers", f"{prefix}peers_swap")
    return {"graph": interval(f, f.profit_graph - f.profit_news), "peers": interval(f, f.profit_peers - f.profit_news),
            "difference": interval(f, f.profit_graph - f.profit_peers), "real": interval(f, f.real_graph - f.real_peers)}


def quicker(few: str, many: str, part: str = "graph", table: str = "response_information") -> pd.DataFrame:
    """(window, sessions): change of the response coefficients (pp) from the market ``few`` to ``many``, runs paired by
    seed: of prices to the moves that the network ``part`` can infer, to the ``rest``, and their ``difference``."""
    f = added(table, few, many)
    f = f[f.part == part] if "part" in f else f
    f = f.set_index(["cell", "window", "seed", "sessions"])[["inferred", "rest"]]
    out = 100 * (f.loc[many] - f.loc[few]).dropna().groupby(["window", "sessions"]).mean()
    return out.assign(difference=out.inferred - out.rest)


def over_windows(frame: pd.DataFrame, column: str, session: float) -> tuple:
    f = frame.xs(session, level="sessions").reset_index()
    return interval(f, f[column])


def lost(path: pd.DataFrame, first: int = 0) -> pd.Series:
    """By run: more than ``UNSTABLE``% away from values for five sessions in a row, starting after session ``first``."""
    return pd.Series(_five(path.iloc[:, first:] > UNSTABLE).any(axis=1), index=path.index)


def paths_of(table: str) -> pd.DataFrame:
    """Distances of prices from values in a table of ``strategy_checks``, one column per session."""
    f = added(table)
    keys = [k for k in ("cell", "window", "seed", "arm") if k in f]
    return f.set_index(keys)[[c for c in f if c[0] == "s" and c[1:].isdigit()]]


def number_or_wealth() -> dict[tuple[str, int, int], int]:
    """(market, number of trend followers in %, their share of the wealth in %): runs of 24 that lose their balance."""
    out, state, new = {}, instability(), lost(paths_of("capital"))
    for prefix in ("", "rich_"):
        out[prefix, 10, 10] = int(state.loc[RICH[10] if prefix else TREND[10]].unstable.sum())
        out[prefix, 16, 16] = int(state.loc[RICH[16] if prefix else TREND[16]].unstable.sum())
        out[prefix, 16, 10], out[prefix, 10, 16] = (int(new.loc[f"{prefix}{c}"].sum()) for c in ("many_poor", "few_rich"))
    return out


def second_loss(window: int = 1978) -> pd.DataFrame:
    """By what was done at session 90 (``arm``): runs, and how many lost their balance after it."""
    path = paths_of("details_transfer").xs(window, level="window")
    return lost(path, 90).groupby("arm").agg(["size", "sum"]).set_axis(["runs", "lost"], axis=1)


def _start(day: int) -> str:
    return pd.Timestamp(market()[1].days[day]).strftime("%b\n%Y")


def _signed(value: float, digits: int = 1) -> str:
    """Number with a sign; a rounded zero has none."""
    text = f"{value:+.{digits}f}"
    return text[1:] if float(text) == 0 else text.replace("-", "−")


def _band(ax, x, rows, color, label, **style) -> None:
    """Line through the means with 95% intervals."""
    mean, low, high = (np.array([r[k] for r in rows]) for k in (0, 1, 2))
    ax.errorbar(x, mean, yerr=[mean - low, high - mean], color=color, marker="o", ms=5, capsize=3, elinewidth=1,
                label=label, **{"lw": 1.8, **style})


def _bars(ax, rows: list[tuple[str, tuple, str]], unit: str, gap: float) -> None:
    """Horizontal bars from the bottom up: label, (mean, low, high, ...), colour."""
    for y, (_, (mean, low, high, *_), color) in enumerate(rows):
        ax.barh(y, mean, height=0.6, color=color)
        ax.plot([low, high], [y, y], color=INK, lw=1.2)
        ax.text(max(high, 0) + gap, y, _signed(mean) + unit, va="center", color=INK)
    ax.axvline(0, color=INK, lw=0.8)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows])
    ax.margins(x=0.13)


def _zero(ax, x: bool = False) -> None:
    (ax.axvline if x else ax.axhline)(0, color=INK, lw=0.8, zorder=0)


def _log_speed(ax) -> None:
    ax.set_xscale("log")
    ax.set_xticks(list(SPEED), [str(z) for z in SPEED])
    ax.minorticks_off()
    ax.set_xlabel("Sessions until everybody knows the news")


def design() -> None:
    """How the years are split and how the spread was chosen."""
    _, h = market()
    fig, (ax, right) = plt.subplots(1, 2, figsize=(11, 3.6), gridspec_kw={"width_ratios": [2, 1]})
    days = pd.to_datetime(h.days)
    level = 100 * np.exp(np.cumsum(h.market))
    ax.plot(days, level, color=INK, lw=1.2)
    top = level.max() * 1.16
    for calibration, color in ((True, GREY), (False, BLUE)):
        for k, w in enumerate(windows(h, 120, calibration)):
            ax.axvspan(days[w], days[w + 119], color=color, alpha=0.28 if k % 2 else 0.16, lw=0)
            ax.text(days[w + 60], top * 0.985, str(k + 1), ha="center", va="top", fontsize=8, color=INK)
    cut = days[int(np.flatnonzero(~h.build)[0])]
    ax.axvline(cut, color=INK, lw=1.2, ls="--")
    ax.text(cut, 62, "graph and model fixed ", ha="right", va="bottom", fontsize=8.5, color=INK)
    ax.text(cut, 62, " only results", ha="left", va="bottom", fontsize=8.5, color=INK)
    ax.set(ylim=(58, top), ylabel="S&P 500 fund (start = 100)", xlim=(days[0], days[-1]))
    ax.set_title("(a) Ten windows to build the model (grey), eight to measure (blue)")
    f = pd.read_csv(RUNS / "calibration.csv")
    f["spread"] = f.cell.str.removeprefix("spread_").astype(int) / 100  # a stock at 100 USD has 100 ticks per 1%
    rows = {s: g for s, g in f.groupby("spread")}
    _band(right, list(rows), [interval(g, g.profit_market_maker) for g in rows.values()], GREY, "profit of market makers (%)")
    _band(right, list(rows), [interval(g, g.profit_graph - g.profit_news) for g in rows.values()], BLUE, "gain from the graph (pp)")
    _zero(right)
    chosen = CHOSEN_SPREAD / 100
    right.axvspan(chosen - 0.03, chosen + 0.03, color=GREEN, alpha=0.2, lw=0)
    right.text(chosen, 0.02, "chosen", ha="center", va="bottom", fontsize=8.5, color=INK, transform=right.get_xaxis_transform())
    right.set(xlabel="Bid-ask spread (% of the starting price)", xticks=list(rows))
    right.set_ylim(-5, 15)
    right.legend(frameon=False, fontsize=8.5, loc="upper left")
    right.set_title("(b) Choice of the spread, 2018–2022")
    fig.tight_layout(w_pad=2)
    save(fig, "design")


def run(window: int = 5) -> None:
    """What one simulated market looks like."""
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.6), gridspec_kw={"width_ratios": [1.25, 1, 1]})
    p = detail("prices")
    day = sorted(p.window.unique())[window]
    one = p[p.window == day]
    ax = axes[0]
    ax.plot(one.session, one.example_value, color=INK, lw=1.4, label="value (real price)")
    ax.plot(one.session, one.example_price, color=BLUE, lw=1.6, label="simulated price")
    ax.set(xlabel=f"Session (1 = {pd.Timestamp(market()[1].days[day]):%d %b %Y})", ylabel="Aptiv (USD)")
    ax.legend(frameon=False, fontsize=8.5)
    ax.set_title("(a) One company in one run")
    gaps = p.pivot(index="session", columns="window", values="gap_pct")
    axes[1].fill_between(gaps.index, gaps.min(axis=1), gaps.max(axis=1), color=BLUE, alpha=0.2, lw=0, label="range of 8 windows")
    axes[1].plot(gaps.index, gaps.mean(axis=1), color=BLUE, lw=1.6, label="average")
    axes[1].set(xlabel="Session", ylabel="Distance of price from value (%)", ylim=(0, None))
    axes[1].legend(frameon=False, fontsize=8.5)
    axes[1].set_title("(b) Prices follow values")
    r = 100 * detail("response").groupby("sessions")[["inferred", "rest"]].mean()
    axes[2].step([0, 1, 2, 3, 4, 10], [20, 40, 60, 80, 100, 100], where="post", color=GREY, lw=1.4, ls="--",
                 label="investors who know the news")
    axes[2].plot(r.index, r.inferred, color=BLUE, lw=1.8, label="in the price: part the graph predicts")
    axes[2].plot(r.index, r.rest, color=ORANGE, lw=1.8, label="in the price: the rest")
    axes[2].set(xlabel="Sessions after the news", ylabel="%", ylim=(-30, 112), yticks=range(0, 101, 20))
    axes[2].legend(frameon=False, fontsize=8.5, loc="lower right")
    axes[2].set_title("(c) How news enters the price")
    fig.tight_layout(w_pad=1.5)
    save(fig, "run")


def profits() -> None:
    """Profit of every strategy and its spread between investors."""
    base = cells()["base"]
    order = sorted(LABELS, key=lambda k: base[f"profit_{k}"].mean())
    fig, (ax, right) = plt.subplots(1, 2, figsize=(11, 4.1), sharey=True)
    _bars(ax, [(LABELS[k], interval(base, base[f"profit_{k}"]), COLORS.get(k, GREY)) for k in order], "%", 0.4)
    ax.set(xlabel="Profit against not trading, 120 sessions (% of wealth)")
    ax.set_title("(a) Average of a strategy, 95% interval")
    q = detail("people").groupby("strategy")[["q05", "q25", "q50", "q75", "q95", "positive_pct"]].mean()
    for y, k in enumerate(order):
        r, color = q.loc[k], COLORS.get(k, GREY)
        right.plot([r.q05, r.q95], [y, y], color=color, lw=1.6)
        right.barh(y, r.q75 - r.q25, left=r.q25, height=0.5, color=color)
        right.plot([r.q50, r.q50], [y - 0.25, y + 0.25], color="white", lw=2)
        share = ">99%" if 99.5 <= r.positive_pct < 100 else f"{r.positive_pct:.0f}%"
        right.text(1.0, y, share, va="center", ha="right", transform=right.get_yaxis_transform(), color=INK)
    right.text(1.0, len(order) - 0.45, "with a profit", ha="right", va="bottom", transform=right.get_yaxis_transform(),
               fontsize=8.5, color=INK)
    _zero(right, x=True)
    right.margins(x=0.14)
    right.set(xlabel="Profit of single investors (% of wealth)", ylim=(-0.6, len(order) - 0.1))
    right.tick_params(axis="y", length=0)
    right.set_title("(b) Spread between investors: middle 50% and 90%")
    fig.tight_layout(w_pad=2)
    save(fig, "profits")


def profit_windows() -> None:
    """Profit over time and in every window."""
    base = cells()["base"]
    fig, (ax, right) = plt.subplots(1, 2, figsize=(11, 4.0), gridspec_kw={"width_ratios": [1, 1.35]})
    path = detail("paths").groupby(["session", "strategy"]).profit.mean().unstack()
    for k, dy in (("graph", 0.9), ("trend", -0.9), ("news", 0.8), ("wrong_graph", -0.8), ("noise", 0), ("contrarian", 0)):
        color = COLORS.get(k, GREY)
        ax.plot(path.index, path[k], color=color, lw=2 if k == "graph" else 1.4, ls="-" if k in COLORS else "--" if k == "news" else ":")
        ax.text(122, path[k].iloc[-1] + dy, LABELS[k], va="center", fontsize=8.5, color=INK)
    _zero(ax)
    ax.set(xlabel="Session", ylabel="Profit (% of wealth)", xlim=(0, 176), xticks=[0, 30, 60, 90, 120])
    ax.set_title("(a) Profit during the run, average of 8 windows")
    order = sorted(LABELS, key=lambda k: -base[f"profit_{k}"].mean())
    table = base.groupby("window")[[f"profit_{k}" for k in order]].mean()
    right.imshow(table.T, cmap=SIGNED, vmin=-25, vmax=25, aspect="auto")
    for (x, y), v in np.ndenumerate(table.to_numpy()):
        right.text(x, y, _signed(v, 0 if abs(v) >= 9.95 else 1), ha="center", va="center", fontsize=8.5,
                   color="white" if abs(v) > 17 else INK)
    right.set_xticks(range(len(table)), [_start(w) for w in table.index])
    right.set_yticks(range(len(order)), [LABELS[k] for k in order])
    right.tick_params(length=0)
    right.spines[:].set_visible(False)
    right.set_title("(b) Profit in every window (% of wealth), by its first month")
    fig.tight_layout(w_pad=1.5)
    save(fig, "windows")


def company_gain() -> pd.DataFrame:
    """Per company: gain from the graph (pp of wealth, average window), partners, and how well the graph predicts it."""
    graph, h = market()
    c = detail("companies").pivot_table(index="company", columns="strategy", values="profit").loc[graph.companies()]
    linked, cov = graph.company_weight_matrix("full")[1] != 0, np.cov(h.own[h.build].T)
    test = ~h.build
    own, report = h.own[test], h.report[test]
    scaled = own * np.where(report, float(graph.meta["transfer"]), 1.0)
    out = pd.DataFrame({"gain": c.graph - c.news, "partners": linked.sum(1)})
    size = []
    for i in range(len(out)):
        j = np.flatnonzero(linked[i])
        size.append(100 * np.abs(scaled[~report[:, i]][:, j] @ np.linalg.solve(cov[np.ix_(j, j)], cov[i, j])).mean())
    return out.assign(inferred=size)


def gain_sources() -> None:
    """Where the gain from the graph comes from: windows, size of the moves, companies."""
    base, (_, h) = cells()["base"], market()
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.7), gridspec_kw={"width_ratios": [1.45, 1, 1]})
    first, ax = sorted(base.window.unique()), axes[0]
    for k, (other, (label, color)) in enumerate(AGAINST.items()):
        v = (base.profit_graph - base[f"profit_{other}"]).groupby(base.window).mean().loc[first]
        ax.bar(np.arange(len(first)) + 0.4 * (k - 0.5), v, 0.37, color=color, label=label)
        for x, y in enumerate(v):
            ax.text(x + 0.4 * (k - 0.5), y + 0.2, f"{y:.0f}" if y >= 9.95 else f"{y:.1f}", ha="center", fontsize=7, color=INK)
    _zero(ax)
    ax.set_xticks(range(len(first)), [_start(w) for w in first], fontsize=8)
    ax.set(ylabel="Gain from the graph (pp)")
    ax.margins(y=0.2)
    ax.legend(frameon=False, loc="upper left", fontsize=8.5)
    ax.set_title("(a) Every window")
    size = [100 * np.abs(h.own[w:w + 120]).mean() for w in first]
    value = (base.profit_graph - base.profit_news).groupby(base.window).mean().loc[first]
    axes[1].scatter(size, value, color=BLUE, s=34, zorder=3)
    for x, y, w in zip(size, value, first):
        spot, side = {0: ((-5, -3), "right"), 5: ((0, 6), "center")}.get(first.index(w), ((5, -3), "left"))  # no overlaps
        axes[1].annotate(pd.Timestamp(h.days[w]).strftime("%b %y"), (x, y), xytext=spot, fontsize=7.5, ha=side,
                         textcoords="offset points", color=INK)
    axes[1].set(xlabel="Average own move of a company (% a day)", ylabel="Gain from the graph (pp)", ylim=(0, None))
    axes[1].margins(x=0.2, y=0.12)
    axes[1].set_title("(b) More happens, more to gain")
    c = company_gain()
    axes[2].scatter(c.inferred, c.gain, color=BLUE, s=20, zorder=3)
    for name in c.gain.nlargest(5).index:
        left = name in ("UCTT", "MKSI")  # no overlaps
        axes[2].annotate(name, (c.inferred[name], c.gain[name]), xytext=(-4 if left else 4, -7 if name == "AMAT" else 1),
                         ha="right" if left else "left", textcoords="offset points", fontsize=7.5, color=INK)
    _zero(axes[2])
    axes[2].set(xlabel="Average move read from the graph (% a day)", ylabel="Gain on this company (pp of wealth)")
    axes[2].margins(x=0.12)
    axes[2].set_title("(c) Every company")
    fig.tight_layout(w_pad=1.2)
    save(fig, "gain")


def analysis_time() -> None:
    """Time of the analysis, what the graph still uncovers after it, and who pays."""
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.7), gridspec_kw={"width_ratios": [1, 1, 1.25]})
    for other, (label, color) in AGAINST.items():
        _band(axes[0], list(TIME), [gain(c, other) for c in TIME.values()], color, label)
    _zero(axes[0])
    axes[0].set(xlabel="Time needed for the analysis (sessions)", ylabel="Gain from the graph (pp)", xticks=[0, 1, 2, 3])
    axes[0].legend(frameon=False, fontsize=8.5)
    axes[0].set_title("(a) Knowledge gets old quickly")
    share = uncovered()
    v = [share[5, t] for t in TIME]
    axes[1].bar(range(len(TIME)), v, 0.6, color=BLUE)
    for x, y in enumerate(v):
        axes[1].text(x, y + 0.2, f"{y:.1f}%", ha="center", color=INK)
    axes[1].set_xticks(range(len(TIME)), [f"{t:g}" for t in TIME])
    axes[1].set(xlabel="Time needed for the analysis (sessions)", ylabel="Unknown moves uncovered (%)")
    axes[1].margins(y=0.12)
    axes[1].set_title("(b) What the graph still uncovers")
    base, slow, ax = cells()["base"], cells()["processing_3"], axes[2]
    change = {k: n * (base[f"profit_{k}"].mean() - slow[f"profit_{k}"].mean()) for k, n in SIZE.items()}
    order = sorted(SIZE, key=change.get)
    for y, k in enumerate(order):
        x = 100 * change[k] / change["graph"]
        ax.barh(y, x, height=0.6, color=COLORS.get(k, GREY))
        ax.text(x + (4 if x >= 0 else -4), y, _signed(x, 0), va="center", ha="left" if x >= 0 else "right", color=INK)
    _zero(ax, x=True)
    ax.set_yticks(range(len(order)), [LABELS[k] for k in order])
    ax.set(xlim=(-115, 130), xlabel="Change of the group's profit\n(gain of those who know the graph = 100)")
    ax.set_title("(c) Whose profit falls when the graph works")
    fig.tight_layout(w_pad=1.2)
    save(fig, "time")


def sources() -> None:
    """The graph and its layers against industries, other companies, and other values of the chosen parameters."""
    fig, (ax, middle, right) = plt.subplots(1, 3, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1, 0.85, 1.15]})
    _bars(ax, [("Relabelled graph\n(105 pairs)", gain("base", who="wrong_graph"), ORANGE),
               ("Published links\n(45 pairs)", gain("disclosed", who="disclosed"), LIGHT_BLUE),
               ("Hidden links\n(60 pairs)", gain("hidden", who="hidden"), LIGHT_BLUE),
               ("Whole graph\n(105 pairs)", gain("base"), BLUE),
               ("Same industry\n(234 pairs)", gain("industry", who="industry"), GREY),
               ("Graph and industry\n(281 pairs)", gain("both", who="both"), BLUE)], "", 0.3)
    ax.set(xlabel="Gain over following news only (pp)")
    ax.set_title("(a) What the investor knows")
    sets = {"base": ("50 from\nthe study", BLUE), "other_companies": ("47 other", GREEN)}
    for x, (cell, (_, color)) in enumerate(sets.items()):
        f = cells()[cell]
        v = (f.profit_graph - f.profit_news).groupby(f.window).mean()
        middle.scatter(np.full(len(v), x - 0.12), v, color=color, s=26, alpha=0.55, lw=0)
        mean, lo, hi, *_ = gain(cell)
        middle.errorbar(x + 0.12, mean, yerr=[[mean - lo], [hi - mean]], color=color, marker="s", ms=7, capsize=4)
        middle.text(x + 0.22, mean, _signed(mean), va="center", color=INK)
    _zero(middle)
    middle.set_xticks(range(len(sets)), [t for t, _ in sets.values()])
    middle.tick_params(axis="x", labelsize=8.5)
    middle.set(xlim=(-0.5, 1.75), ylabel="Gain from the graph (pp)")
    middle.set_title("(b) Other companies")
    rows = [("Strength of reaction $\\gamma$", "gamma", "0.01", "0.02", "0.04"), ("Weight of a strong signal", "weight", "5%", "10%", "20%"),
            ("Error of valuation", "error", "0.5%", "1%", "2%"), ("Spread", "spread", "0.2%", "0.4%", "0.8%"),
            ("Decisions per session", "rate", "1", "2", "4")]
    base = gain("base")
    right.axvspan(base[1], base[2], color=BLUE, alpha=0.12, lw=0)
    right.axvline(base[0], color=BLUE, lw=1.2, ls="--")
    for y, (_, key, low, _, high) in enumerate(reversed(rows)):
        for name, text, dy in ((f"{key}_low", low, 0.17), (f"{key}_high", high, -0.17)):
            mean, lo, hi, *_ = gain(name)
            right.plot([lo, hi], [y + dy, y + dy], color=INK, lw=1.1)
            right.scatter(mean, y + dy, color=BLUE, s=34, zorder=3)
            right.text(hi + 0.15, y + dy, text, va="center", fontsize=8.5, color=INK,
                       bbox={"facecolor": "#e4eef5" if hi < base[2] else "white", "edgecolor": "none", "pad": 0.8})
    _zero(right, x=True)
    right.set_yticks(range(len(rows)), [f"{r[0]}\n(base {r[3]})" for r in reversed(rows)])
    right.margins(x=0.1)
    right.set(xlabel="Gain from the graph (pp); dashed line and band: base market")
    right.set_title("(c) Half and double of a parameter")
    fig.tight_layout(w_pad=1.5)
    save(fig, "sources")


def history_or_graph() -> None:
    """Can a history of prices replace the graph?"""
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.9), gridspec_kw={"width_ratios": [1.15, 1, 1]})
    ax, x = axes[0], np.arange(len(HISTORY))
    base = gain("base")
    ax.axhspan(base[1], base[2], color=BLUE, alpha=0.08, lw=0)
    ax.axhline(base[0], color=BLUE, lw=1.4, ls="--", label="the graph of the study")
    _band(ax, x + 0.06, [gain(f"graph_history_{n}", who="graph_history") for n in HISTORY], BLUE, "graph and history")
    _band(ax, x - 0.06, [gain(f"history_{n}", who="history") for n in HISTORY], GREY, "history only")
    ax.set(ylabel="Gain over following news only (pp)", ylim=(0, None))
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    ax.set_title("(a) Gain by length of the history")
    ax = axes[1]
    added = {k - 0.2 * (n in LINKS_ALONE): paired(f"graph_history_{n}", "graph_history", f"history_{n}", "history") for k, n in enumerate(HISTORY)}
    links = {k + 0.2: paired(f"graph_history_{n}", "graph_history", f"empty_history_{n}", "empty_history") for k, n in enumerate(LINKS_ALONE)}
    for rows, color, label in ((added, BLUE, "against the best use of prices"), (links, LIGHT_BLUE, "against the same formula without links")):
        ax.bar(list(rows), [r[0] for r in rows.values()], 0.38, color=color, label=label)
        for at, (mean, lo, hi, *_) in rows.items():
            ax.plot([at, at], [lo, hi], color=INK, lw=1.2)
            ax.text(at, max(hi, 0) + 0.08, _signed(mean), ha="center", fontsize=8.5, color=INK)
    _zero(ax)
    ax.legend(frameon=False, fontsize=8.5, loc="upper right")
    ax.set(ylabel="Added by the graph (pp)", ylim=(-0.5, 6.3))
    ax.set_title("(b) What the graph adds to it")
    for a in axes[:2]:
        a.set_xticks(x, [str(n) for n in HISTORY])
        a.set_xlabel("Days of prices known before the run")
    ax, p = axes[2], predictions()
    top = 1.08 * max(p.predicted.max(), p["mean"].max())
    ax.plot([0, top], [0, top], color=GREY, lw=1.2, ls="--")
    for group, color, label in ((p.who.isin(["history", "empty_history"]), GREY, "history only"), (p.who.eq("graph_history"), BLUE, "graph and history"),
                                (p.who.isin(["reports", "disclosed", "hidden", "industry", "both"]), ORANGE, "layers, industries"),
                                (p.who.eq("graph"), GREEN, "whole graph")):
        ax.scatter(p.predicted[group], p["mean"][group], color=color, s=34, zorder=3, label=label)
    ax.set(xlabel="Predicted before the runs (pp)", ylabel="Measured (pp)", xlim=(0, top), ylim=(0, 1.25 * top), yticks=range(0, 9, 2))
    ax.legend(frameon=False, fontsize=8.5, loc="upper left", borderaxespad=0.1)
    ax.set_title("(c) Predicted and measured gain")
    fig.tight_layout(w_pad=1.2)
    save(fig, "history")


def other_companies() -> None:
    """The graph against prices and industries on two sets of companies that share none, and one number behind all gains."""
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.9))
    x = np.arange(len(HISTORY))
    for ax, prefix, graph, title in ((axes[0], "", "base", "(a) 50 companies of the study"), (axes[1], "other_", "other_companies", "(b) 47 other companies")):
        for row, color, label in ((gain(graph), BLUE, "the graph"), (gain(f"{prefix}industry", who="industry"), ORANGE, "industries")):
            ax.axhline(row[0], color=color, lw=1.4, ls="--", label=f"{label}: {_signed(row[0])}")
        _band(ax, x, [gain(f"{prefix}history_{n}", who="history") for n in HISTORY], GREY, "prices of the last days")
        ax.set_xticks(x, [str(n) for n in HISTORY])
        ax.set(xlabel="Days of prices known before the run", ylim=(0, 16), yticks=range(0, 13, 3))
        ax.legend(frameon=False, fontsize=8.5, loc="upper left")
        ax.set_title(title)
    axes[0].set(ylabel="Gain over following news only (pp)")
    ax, p = axes[2], predictions()
    first = ~p.index.str.startswith(("other", "young"))
    b = useful_slope()
    ax.plot([0, 26], [0, 26 * b], color=GREY, lw=1.4, ls="--", label=f"line through the grey points: {b:.2f} pp per 1%")
    for part, color, label in ((first, GREY, "50 companies"), (~first, BLUE, "not used for the line")):
        ax.scatter(p.useful[part], p["mean"][part], color=color, s=34, zorder=3, label=label)
    ax.set(xlabel="Move of the estimate in the right direction\n(% of the unknown move)", ylabel="Measured gain (pp)", xlim=(0, 26), ylim=(0, 13), yticks=range(0, 10, 3))
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    ax.set_title("(c) What the gain depends on")
    fig.tight_layout(w_pad=1.5)
    save(fig, "other")


def useful_slope() -> float:
    """Gain (pp) per 1% of ``useful``, line through zero and the cells of the first 50 companies."""
    p = predictions()
    p = p[~p.index.str.startswith(("other", "young"))]
    return float(p.useful @ p["mean"] / (p.useful @ p.useful))


def new_companies() -> None:
    """Companies with a short history of prices next to companies with a long one, in the same runs."""
    fig, (ax, right) = plt.subplots(1, 2, figsize=(11, 3.7), gridspec_kw={"width_ratios": [1.3, 1]})
    g, ages = by_age(), {"young": "25 companies with\n20 days of prices", "old": "25 companies with\n250 days of prices"}
    for k, (what, color, label) in enumerate((("best", GREY, "best use of prices"), ("graph", BLUE, "prices and the graph"))):
        for x, age in enumerate(ages):
            mean, lo, hi, *_ = g[age, what]
            at = x + 0.36 * (k - 0.5)
            ax.bar(at, mean, 0.34, color=color, label=label if x == 0 else None)
            ax.plot([at, at], [lo, hi], color=INK, lw=1.2)
            ax.text(at, hi + 0.08, _signed(mean), ha="center", color=INK)
    _zero(ax)
    ax.set_xticks(range(2), list(ages.values()))
    ax.set(ylabel="Gain on these companies (pp of wealth)")
    ax.margins(y=0.3)
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    ax.set_title("(a) Gain over following news only")
    rows = {"young": "Short history", "old": "Long history", "difference": "Difference"}
    for y, age in enumerate(reversed(rows)):
        for what, color, dy, label in (("added", BLUE, 0.14, "to the best use of prices"), ("links", LIGHT_BLUE, -0.14, "to the same formula without links")):
            mean, lo, hi, *_ = g[age, what]
            right.plot([lo, hi], [y + dy, y + dy], color=color, lw=1.6)
            right.scatter(mean, y + dy, color=color, s=40, zorder=3, label=label if y == 0 else None)
            right.text(hi + 0.06, y + dy, _signed(mean), va="center", fontsize=8.5, color=INK)
    _zero(right, x=True)
    right.set_yticks(range(3), list(reversed(rows.values())))
    right.set(xlabel="Added by the graph (pp of wealth)", ylim=(-0.5, 3.1))
    right.margins(x=0.12)
    right.legend(frameon=False, fontsize=8.5, loc="upper right")
    right.set_title("(b) What the graph adds")
    fig.tight_layout(w_pad=2)
    save(fig, "new")


def net(cell: str, who: str, fee: float | None = None) -> tuple:
    """Profit after the commission; with ``fee`` (%) charged on trades made as if there was none."""
    f = cells()[cell]
    return interval(f, f[f"net_{who}"] if fee is None else f[f"profit_{who}"] - fee * f[f"turnover_{who}"])


def commissions() -> None:
    """A commission on every trade, ignored or taken into account."""
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.8))
    fees = list(FEES)
    for ax, who, color, title in ((axes[0], "graph", BLUE, "(a) Investors who know the graph"), (axes[1], "news", GREY, "(b) Investors who follow news only")):
        _band(ax, fees, [net(c, who) for c in FEES.values()], color, "trade only when it pays")
        ax.plot(fees, [net("base", who, x)[0] for x in fees], color=color, lw=1.4, ls=":", marker="o", ms=4, mfc="white", label="ignore the commission")
        _zero(ax)
        ax.set(ylabel="Profit after the commission (% of wealth)")
        ax.set_title(title)
        ax.legend(frameon=False, fontsize=8.5, loc="lower left")
    low, high = min(a.get_ylim()[0] for a in axes[:2]), max(a.get_ylim()[1] for a in axes[:2])
    for a in axes[:2]:
        a.set_ylim(low, high)
    for who, color in (("graph", BLUE), ("news", GREY), ("noise", ORANGE)):
        axes[2].plot(fees, [cells()[c][f"turnover_{who}"].mean() for c in FEES.values()], color=color, marker="o", ms=5, lw=1.8, label=LABELS[who])
    axes[2].set(ylabel="Turnover (multiples of wealth)", ylim=(0, None))
    axes[2].legend(frameon=False, fontsize=8.5)
    axes[2].set_title("(c) How much they trade")
    for a in axes:
        a.set_xlabel("Commission (% of the value of a trade)")
    fig.tight_layout(w_pad=1.5)
    save(fig, "commission")


def crowd() -> None:
    """More and more investors know the graph."""
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.0))
    ax = axes[0, 0]
    for other, (label, color) in AGAINST.items():
        _band(ax, list(SHARE), [gain(c, other) for c in SHARE.values()], color, label)
    ax.set(ylabel="Gain from the graph (pp)", ylim=(0, None))
    ax.legend(frameon=False, fontsize=8.5)
    ax.set_title("(a) Gain of one investor who knows the graph")
    ax = axes[0, 1]
    pot = [5 * s * gain(c)[0] / 100 for s, c in SHARE.items()]
    ax.bar(range(len(SHARE)), pot, 0.6, color=BLUE)
    for x, y in enumerate(pot):
        ax.text(x, y + 0.12, f"{y:.1f}", ha="center", color=INK)
    ax.set_xticks(range(len(SHARE)), [f"{s}\n({5 * s} people)" for s in SHARE])
    ax.margins(y=0.12)
    ax.set(ylabel="Gain of all of them together\n(1 = wealth of one investor)")
    ax.set_title("(b) Gain of the whole group")
    ax = axes[1, 0]
    for cell, label, style in (("share_38", "38% know the graph", "-"), ("base", "10% know the graph", "--"), ("share_2", "2% know the graph", ":")):
        r = detail("response", cell).groupby("sessions").inferred.mean() * 100
        ax.plot(r.index, r, color=BLUE, lw=1.8, ls=style, label=label)
    r = 100 * detail("response", None).query("cell in ('share_2', 'base', 'share_38')").groupby("sessions").rest.mean()
    ax.plot(r.index, r, color=ORANGE, lw=1.4, label="rest of the news, all three markets")
    ax.set(xlabel="Sessions after the news", ylabel="Already in the price (%)", xlim=(0, 8), ylim=(0, 100))
    ax.legend(frameon=False, fontsize=8.5, loc="lower right")
    ax.set_title("(c) How fast the predictable part enters the price")
    ax = axes[1, 1]
    for z, color, names in ((10, GREEN, ("crowd_10_2", "diffusion_10", "crowd_10_38")), (5, BLUE, ("share_2", "base", "share_38")),
                            (2, GREY, ("crowd_2_2", "diffusion_2", "crowd_2_38"))):
        _band(ax, [2, 10, 38], [gain(c) for c in names], color, f"news needs {z} sessions")
    ax.set(ylabel="Gain from the graph (pp)", ylim=(0, None))
    ax.legend(frameon=False, fontsize=8.5)
    ax.set_title("(d) The same with faster and slower news")
    for a in (axes[0, 0], axes[0, 1], axes[1, 1]):
        a.set_xlabel("Investors who know the graph (%)")
    axes[0, 0].set_xticks(list(SHARE))
    axes[1, 1].set_xticks([2, 10, 38])
    fig.tight_layout(w_pad=2, h_pad=2)
    save(fig, "crowd")


def speed() -> None:
    """How quickly news spreads."""
    share, value = uncovered(), speed_map()
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.2))
    ax = axes[0, 0]
    for other, (label, color) in AGAINST.items():
        _band(ax, list(SPEED), [gain(c, other) for c in SPEED.values()], color, label)
    _zero(ax)
    _log_speed(ax)
    ax.set(ylabel="Gain from the graph (pp)")
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    ax.set_title("(a) Gain from the graph")
    ax = axes[0, 1]
    v = [share[z, 0.5] for z in SPEED]
    ax.bar(range(len(SPEED)), v, 0.6, color=BLUE)
    for x, y in enumerate(v):
        ax.text(x, y + 0.2, f"{y:.1f}%", ha="center", color=INK)
    ax.set_xticks(range(len(SPEED)), [str(z) for z in SPEED])
    ax.margins(y=0.12)
    ax.set(xlabel="Sessions until everybody knows the news", ylabel="Unknown moves uncovered (%)")
    ax.set_title("(b) What share of unknown moves the graph uncovers")
    ax = axes[1, 0]
    speeds, times = [2, 5, 10, 20], [0.5, 1, 2, 3, 5]
    grid = np.array([[value[z, t][0] if (z, t) in value else np.nan for t in times] for z in speeds])
    ax.imshow(np.ma.masked_invalid(grid), cmap=BLUES, vmin=0, vmax=7, aspect="auto", origin="lower")
    for (y, x), g in np.ndenumerate(grid):
        text = "–" if np.isnan(g) else _signed(g).lstrip("+")  # not run: the news is everywhere before the analysis ends
        ax.text(x, y, text, ha="center", va="center", color="white" if g > 4.5 else GREY if np.isnan(g) else INK)
    ax.set_xticks(range(len(times)), [f"{t:g}" for t in times])
    ax.set_yticks(range(len(speeds)), [str(z) for z in speeds])
    ax.set(xlabel="Time needed for the analysis (sessions)", ylabel="Sessions until everybody knows")
    ax.tick_params(length=0)
    ax.spines[:].set_visible(False)
    ax.set_title("(c) Gain for both times together (pp)")
    ax = axes[1, 1]
    old = [k for k in value if not (k[0] in (2, 10, 20) and k[1] >= 1)]
    new = [k for k in value if k not in old]
    b = slope(old, share, value)
    ax.plot([0, 13.6], [0, 13.6 * b], color=GREY, lw=1.4, ls="--", label=f"line through the grey points: {b:.2f} pp per 1%")
    for keys, color, label in ((old, GREY, "main study"), (new, BLUE, "not used for the line")):
        x, rows = np.array([share[k] for k in keys]), np.array([value[k][:3] for k in keys])
        ax.vlines(x, rows[:, 1], rows[:, 2], color=color, lw=0.9, alpha=0.6)
        ax.scatter(x, rows[:, 0], color=color, s=34, zorder=3, label=label)
    _zero(ax)
    ax.set(xlabel="Unknown moves uncovered by the graph (%)", ylabel="Gain from the graph (pp)")
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    ax.set_title("(d) One number explains the gain")
    fig.tight_layout(w_pad=2, h_pad=2)
    save(fig, "speed")


@lru_cache(maxsize=1)
def gap_paths() -> pd.DataFrame:
    """Distance of prices from values (%): one row per run, one column per session."""
    files = [*sorted(RUNS.glob("gaps_main_10?.csv")), RUNS / "gaps_stability.csv", RUNS / "gaps_rich_makers.csv"]
    return pd.concat([pd.read_csv(f) for f in files], ignore_index=True).set_index(["cell", "window", "seed"])


def instability(limit: float = UNSTABLE) -> pd.DataFrame:
    """Per run: did the market leave its values, in which session, and the largest distance."""
    path = gap_paths()
    above = (path > limit).T.rolling(IN_A_ROW).sum().T == IN_A_ROW
    first = np.where(above.any(axis=1), above.to_numpy().argmax(axis=1) + 2 - IN_A_ROW, np.nan)
    return pd.DataFrame({"unstable": above.any(axis=1), "first": first, "largest": path.max(axis=1)}, index=path.index)


def _five(state: pd.DataFrame) -> np.ndarray:
    """(runs, sessions): do five sessions in a row with this ``state`` begin here?"""
    x = state.to_numpy()
    return np.array([[row[k:k + IN_A_ROW].all() for k in range(len(row) - IN_A_ROW + 1)] for row in x])


def recovery(cell: str, off: int, calm: str = "base", on: int = 30) -> pd.DataFrame:
    """Per run with a wave in sessions ``on`` + 1 to ``off``: did the market start to leave its values in them (``lost``),
    after how many sessions did five calm ones in a row begin (``back``, nan if never), were all sessions from then on
    calm (``stayed``), did it leave its values ``again``, and are the last five sessions of the run calm (``end``;
    ``calm_end``: without the wave). A session is calm if the distance is at most twice the average of the same market
    without the wave, ``calm``, after ``off``."""
    wave, base = gap_paths().loc[cell], gap_paths().loc[calm]
    base = base.loc[wave.index]
    limit = 2 * base.iloc[:, off:].mean(axis=1)
    away, quiet = _five(wave > UNSTABLE), _five(wave.iloc[:, off:].le(limit, axis=0))
    above = (wave > UNSTABLE).to_numpy()
    starts = away & ~np.pad(above, ((0, 0), (1, 0)))[:, :away.shape[1]]  # and the session before was not away yet
    lost = starts[:, on:off].any(axis=1)
    back = np.where(lost & quiet.any(axis=1), quiet.argmax(axis=1) + 1.0, np.nan)
    again = [bool(a[off + int(b) - 1 + IN_A_ROW:].any()) if b > 0 else False for a, b in zip(away, back)]
    after = wave.iloc[:, off:].le(limit, axis=0).to_numpy()
    stayed = [bool(a[int(b) - 1:].all()) if b > 0 else False for a, b in zip(after, back)]
    calm_end = _five(base.iloc[:, off:].le(limit, axis=0))[:, -1]
    return pd.DataFrame({"lost": lost, "back": back, "stayed": stayed, "again": again, "end": quiet[:, -1], "calm_end": calm_end},
                        index=wave.index)


def excess(cell: str, off: int, calm: str = "base") -> tuple:
    """Average distance of prices from values after session ``off`` over the same market without the wave (pp)."""
    wave, base = (gap_paths().loc[c].iloc[:, off:].mean(axis=1) for c in (cell, calm))
    d = (wave - base).loc[wave.index]
    return interval(d.reset_index(), d.reset_index(drop=True))


def owners(cell: str, side: str) -> pd.DataFrame:
    """Companies whose price is far ``above`` or ``below`` their value, by session: their number, and who owns them
    (% of their shares, average of the runs that have such companies; nan if none has)."""
    h = pd.read_csv(RUNS / "details_holders.csv")
    h = h[(h.cell == cell) & (h.side == side)].fillna(0)
    out = pd.DataFrame({"informed": h.graph + h.news + h.wrong_graph, "trend": h.trend, "wave": h.switcher})
    out["others"] = 100 - out.sum(axis=1)
    companies = h.groupby("session").companies.mean()
    return out[h.companies > 0].groupby(h.session).mean().reindex(companies.index).assign(companies=companies)


def bubble() -> None:
    """More trend followers: when the market leaves its values and who gains, with two rules for the price."""
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.0))
    c, x, state = cells(), np.array(list(TREND)), instability()
    (ax, right), (left, example) = axes
    for k, (names, color, label) in enumerate(((TREND, LIGHT_BLUE, "base market"), (RICH, GREY, "second scenario"))):
        lost = [int(state.loc[n].unstable.sum()) for n in names.values()]
        ax.bar(np.arange(len(x)) + 0.4 * (k - 0.5), lost, 0.38, color=color, label=label)
        for at, v in enumerate(lost):
            ax.text(at + 0.4 * (k - 0.5), v + 0.3, str(v), ha="center", fontsize=8, color=INK)
        _band(right, x, [interval(c[n], c[n].gap_pct) for n in names.values()], INK if k == 0 else GREY, label)
    ax.set_xticks(range(len(x)), [str(v) for v in x])
    ax.set(ylabel="Runs (of 24)", ylim=(0, 31), yticks=range(0, 25, 6), xlabel="Trend followers among investors (%)")
    ax.legend(frameon=False, fontsize=8.5, loc="upper left", borderaxespad=0.1)
    ax.set_title("(a) Runs in which the market loses its balance")
    right.set(ylabel="Distance of price from value (%)", ylim=(0, None))
    right.set_title("(b) How far prices are from values")
    for names, color, label in ((TREND, GREEN, "base market"), (RICH, GREY, "second scenario")):
        left.plot(x, [c[n].profit_trend.mean() for n in names.values()], color=color, marker="o", ms=5, lw=1.8, label=f"{label}, at the price")
        left.plot(x, [c[n].real_trend.mean() for n in names.values()], color=color, marker="o", ms=5, mfc="white", lw=1.4, ls=":", label=f"{label}, at the value")
    _zero(left)
    left.set(ylabel="Profit of trend followers (% of wealth)")
    left.set_title("(c) Paper profit and real profit")
    for a in (right, left):
        a.set_xticks([5, 10, 14, 18, 25, 30])
        a.set_xlabel("Trend followers among investors (%)")
        a.legend(frameon=False, fontsize=8.5, loc="upper left")
    p = detail("prices", "trend_100")
    one = p[p.window == sorted(p.window.unique())[5]]
    example.plot(one.session, one.example_price, color=GREEN, lw=1.6, label="simulated price")
    example.plot(one.session, one.example_value, color=INK, lw=1.4, label="value (real price)")
    example.set(xlabel="Session", ylabel="Aptiv (USD)", ylim=(0, None))
    example.legend(frameon=False, fontsize=8.5, loc="lower left")
    example.set_title("(d) One company, 20% trend followers")
    fig.tight_layout(w_pad=2, h_pad=2)
    save(fig, "bubble")


def wave() -> None:
    """New trend followers come for thirty sessions and leave: do the prices come back?"""
    fig, grid = plt.subplots(2, 2, figsize=(11, 7.2))
    axes, last = grid.flat[:3], grid.flat[3]
    by_run = gap_paths()
    for ax, prefix, calm, title in ((axes[0], "", "base", "(a) Base market"), (axes[1], "rich_", "rich_base", "(b) Second scenario")):
        for cell, color, label in ((f"{prefix}pulse_30", ORANGE, "10%, wave to 30%"), (f"{prefix}pulse_20", GREEN, "10%, wave to 20%"), (calm, BLUE, "10% all the time")):
            by_window = by_run.loc[cell].groupby("window").mean()
            t = np.arange(1, by_window.shape[1] + 1)
            ax.fill_between(t, by_window.min(), by_window.max(), color=color, alpha=0.15, lw=0)
            ax.plot(t, by_window.mean(), color=color, lw=1.8, label=label)
        ax.set(ylabel="Distance of price from value (%)")
        ax.set_title(title)
    for a in axes[:2]:
        a.set_ylim(0, 65)  # the range goes up to about 150% in one window
    for side, color, label in (("above", ORANGE, "more than 10% above their value"), ("below", BLUE, "more than 10% below their value")):
        companies = owners("pulse_30", side).companies
        axes[2].plot(companies.index, companies, color=color, lw=1.8, label=label)
    axes[2].set(ylabel="Number of companies (of 50)")
    axes[2].set_ylim(0, 1.3 * axes[2].get_ylim()[1])
    axes[2].set_title("(c) Companies far from value, wave to 30%")
    for a in axes:
        a.legend(frameon=False, fontsize=8.5, loc="upper left", borderaxespad=0.1)
        a.axvspan(30.5, 60.5, color=GREY, alpha=0.18, lw=0, zorder=0)
        a.set(xlabel="Session (grey: the wave)", xlim=(0, 120), xticks=range(0, 121, 30))
    for k, (prefix, calm, color, label) in enumerate((("", "base", BLUE, "base market"), ("rich_", "rich_base", GREY, "second scenario"))):
        after = (by_run.loc[f"{prefix}pulse_30"] - by_run.loc[calm]).iloc[:, 60:].mean(axis=1).groupby("window").mean()
        last.bar(np.arange(len(after)) + 0.36 * (k - 0.5), after, 0.34, color=color, label=label)
    _zero(last)
    last.set_xticks(range(len(after)), [_start(d) for d in after.index], fontsize=8.5)
    last.set(ylabel="Distance added by the wave (pp)")
    last.set_title("(d) Sessions 61–120, wave to 30%, by window")
    last.legend(frameon=False, fontsize=8.5, loc="upper left")
    fig.tight_layout(w_pad=1.5, h_pad=1.5)
    save(fig, "wave")


def richer() -> None:
    """Why some markets leave their values again after the wave: it made the permanent trend followers richer."""
    fig, (ax, right) = plt.subplots(1, 2, figsize=(11, 3.7))
    window = 1978  # the only one with a second loss of balance
    share = detail("wealth", None).pivot_table(index="session", columns=["cell", "window"], values="price_trend")
    for other in share["pulse_30"].columns.drop(window):
        ax.plot(share.index, share["pulse_30", other], color=GREY, lw=0.9, alpha=0.7, label="wave, seven other windows" if other == 1258 else None)
    ax.plot(share.index, share["pulse_30", window], color=ORANGE, lw=2, label="wave, window from November 2025")
    ax.plot(share.index, share["base", window], color=BLUE, lw=2, label="the same window without the wave")
    ax.axvspan(30.5, 60.5, color=GREY, alpha=0.18, lw=0, zorder=0)
    ax.set(ylabel="Share of investors' wealth (%)", ylim=(0, 1.45 * share["pulse_30", window].max()))
    ax.set_title("(a) Permanent trend followers")
    moved = detail("transfer", None).query("window == @window").set_index(["cell", "window", "seed"])
    days = [f"s{k}" for k in range(1, 121)]
    for label, path, color in (("nothing done", moved[moved.arm == "none"][days], ORANGE), ("taken from noise traders", moved[moved.arm == "switcher"][days], GREY),
                               ("taken from trend followers", moved[moved.arm == "trend"][days], GREEN)):
        right.plot(range(1, 121), path.mean(), color=color, lw=2, label=label)
    right.axvline(90, color=INK, lw=0.9, ls=":")
    right.set(ylabel="Distance of price from value (%)", ylim=(0, 24))
    right.set_title("(b) The surplus is taken away at session 90")
    for a in (ax, right):
        a.legend(frameon=False, fontsize=8.5, loc="upper left")
        a.set_xlabel("Session")
    ax.set(xlim=(0, 120), xticks=range(0, 121, 30))
    right.set(xlim=(70, 120))
    fig.tight_layout(w_pad=2)
    save(fig, "richer")


def one_run(cell: str) -> tuple[pd.DataFrame, pd.DataFrame, list[int | None]]:
    """The uninterrupted run over all windows (``strategy_checks horizon``), one column per seed: distance of prices from
    values; share of the investors' wealth by strategy, average of the seeds; first session of the first loss of balance."""
    frame = added("horizon", cell)
    gap = frame.pivot(index="session", columns="seed", values="gap")
    share = frame.filter(regex="^price_|^session$").groupby("session").mean().rename(columns=lambda c: c.removeprefix("price_"))
    away = _five((gap > UNSTABLE).T)
    first = [int(gap.index[np.argmax(row)]) if row.any() else None for row in away]
    return gap, share, first


def horizon() -> None:
    """What happens when the market does not start again every 120 sessions."""
    fig, (ax, right) = plt.subplots(1, 2, figsize=(11, 3.7))
    first, days = windows(market()[1], 120, False), range(1, 121)
    again = pd.concat([pd.read_csv(f) for f in sorted(RUNS.glob("gaps_main_10?.csv"))]).query("cell == 'base'")
    again = again.groupby("window")[[f"s{k}" for k in days]].mean()
    for k, window in enumerate(first):
        ax.plot([120 * k + d for d in days], again.loc[window], color=GREY, lw=1.6, label=None if k else "new start every 120 sessions, 10%")
    for cell, color, label in (("trend_5", GREEN, "one run, 5% trend followers"), ("base", ORANGE, "one run, 10% trend followers")):
        gap = one_run(cell)[0]
        ax.fill_between(gap.index, gap.min(axis=1), gap.max(axis=1), color=color, alpha=0.2, lw=0)
        ax.plot(gap.index, gap.mean(axis=1), color=color, lw=1.8, label=label)
    ax.axhline(UNSTABLE, color=INK, lw=0.9, ls=":")
    ax.set(ylabel="Distance of price from value (%)", ylim=(0, None))
    ax.set_title("(a) Prices leave the values")
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    share = one_run("base")[1]
    names = {"graph": BLUE, "trend": GREEN, "market_maker": GREY, "contrarian": ORANGE}
    for name, color in names.items():
        right.plot(share.index, share[name], color=color, lw=1.8)
        right.text(968, share[name].iloc[-1], LABELS[name], color=color, va="center", fontsize=8.5)
    right.set(ylabel="Wealth (% of all investors' wealth)", ylim=(0, None))
    right.set_title("(b) Who has the money, 10% trend followers")
    for a, end in ((ax, 960), (right, 1190)):
        a.set_xticks([120 * k for k in range(0, 8, 2)] + [960], [_start(w) for w in first[::2]] + ["Oct\n2026"])
        a.set_xlim(0, end)
    fig.tight_layout(w_pad=2)
    save(fig, "horizon")


def _curve(ax, frame: pd.DataFrame, column: str, color: str, label: str) -> None:
    """Mean over windows with its 95% band, by session."""
    t = np.unique(frame.index.get_level_values("sessions"))
    rows = [over_windows(frame, column, x) for x in t]
    ax.fill_between(t, [r[1] for r in rows], [r[2] for r in rows], color=color, alpha=0.18, lw=0)
    ax.plot(t, [r[0] for r in rows], color=color, lw=1.8, label=label)


def faster() -> dict[tuple[str, str], tuple]:
    """How much more the response to the inferable moves rises than to the rest, two sessions after the news (pp).
    The second row compares markets with the same number of investors who use some network; in the rows with a second
    network next to the first one, each network is measured on the moves that it can infer itself."""
    compared = (("graph:\n10 to 190 investors", "few", "many", "graph"),
                ("graph instead of relabelled,\n190 investors", "many_wrong", "many", "graph"),
                ("graph: 50 to 190,\n50 use partners from prices", "peers", "many_graph", "graph"),
                ("partners from prices: 50 to 190,\n50 use the graph", "peers_swap", "many_peers", "peers"),
                ("relabelled graph:\n50 to 190", "base", "many_wrong", "graph"))
    return {(label, name): over_windows(quicker(prefix + few, prefix + many, part), "difference", 2.0)
            for prefix, name in (("", "50 companies"), ("other_", "47 other companies")) for label, few, many, part in compared}


def tempo(prefix: str = "") -> dict[int, pd.DataFrame]:
    """By the number of sessions within which everybody knows the news: ``quicker`` for 2 to 38% who know the graph."""
    return {z: quicker(f"{prefix}few_{z}", f"{prefix}many_{z}", table="response_tempo") for z in (2, 5, 10)}


def shift(prefix: str = "") -> dict[tuple[int, int], tuple]:
    """Does the speed-up come later when the news is slower? For two speeds z: by how much more it still grows between
    two moments (sessions) with the slower news (pp). Both contrasts were fixed before the runs of ``tempo``."""
    extra = {z: f.difference.unstack() for z, f in tempo(prefix).items()}
    out = {}
    for fast, slow, early, late in ((2, 5, 1, 2), (5, 10, 2, 4)):
        value = (extra[slow][late] - extra[slow][early]) - (extra[fast][late] - extra[fast][early])
        frame = value.rename("value").reset_index()
        out[fast, slow] = interval(frame, frame.value)
    return out


def matched(minuend: pd.DataFrame, subtrahend: pd.DataFrame, value: Callable[[pd.DataFrame], pd.Series]) -> tuple:
    """Interval of the difference of a measure between two cells, runs paired by window and seed."""
    a, b = (value(f.set_index(["window", "seed"])) for f in (minuend, subtrahend))
    d = (a - b).dropna().rename("value").reset_index()
    return interval(d, d.value)


def placebo(prefix: str = "") -> dict[str, tuple]:
    """Do prices follow the graph because it is right, or because many trade alike? 190 investors use it on today's moves
    or on moves long known; the measures were fixed before the runs. Responses (pp) after 2 sessions unless noted."""
    few, true, old = (f"{prefix}{c}" for c in ("old", "old_many_graph", "old_many"))
    table = "response_placebo"
    pressure = quicker(few, old, "old_graph", table)
    runs = {c: added("placebo", c) for c in (few, true, old)}
    return {"true instead of old hints": over_windows(quicker(old, true, table=table), "difference", 2.0),
            "true hints, more old ones": over_windows(quicker(few, old, table=table), "difference", 2.0),
            "pressure of old hints": over_windows(pressure, "difference", 2.0),
            "pressure after 6 sessions": over_windows(pressure, "difference", 6.0),
            "distance from values": matched(runs[true], runs[old], lambda f: f.gap_pct),
            "gain of old hints": interval(runs[few], runs[few].profit_old_graph - runs[few].profit_news)}


def wallets(prefix: str = "") -> dict[str, tuple]:
    """A commission of 0.4% taken from the wallets during the run against the same one subtracted afterwards, for investors
    who ignore it (blind) and who leave out trades that do not pay (thrifty): premium of the graph over news only."""
    def after(f: pd.DataFrame) -> pd.Series:
        return f.profit_graph - f.profit_news - 0.4 * (f.turnover_graph - f.turnover_news)

    out = {}
    for name, during, afterwards in (("blind", "charged", ""), ("thrifty", "both", "_fee")):
        pair = {c: added("fees", f"{prefix}{c}_{during}") for c in ("few", "many")}
        for c, f in pair.items():
            out[f"{name}, {c}: during - afterwards"] = matched(f, added("information", f"{prefix}{c}{afterwards}"), after)
        out[f"{name}: premium, many - few"] = matched(pair["many"], pair["few"], after)
        out[f"{name}: response"] = over_windows(quicker(f"{prefix}few_{during}", f"{prefix}many_{during}", table="response_fees"), "difference", 2.0)
    return out


def mechanism() -> None:
    """More investors know the graph: which part of the news gets into prices faster, why, and when."""
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.6), layout="constrained")
    for ax, prefix, name in ((axes[0, 0], "", "(a) 50 companies"), (axes[0, 1], "other_", "(b) 47 other companies")):
        both = quicker(prefix + "few", prefix + "many")
        both = both[both.index.get_level_values("sessions") <= 8]
        _curve(ax, both, "inferred", BLUE, "moves the graph can infer")
        _curve(ax, both, "rest", ORANGE, "the rest of the news")
        _zero(ax)
        ax.set(xlabel="Sessions after the news", xlim=(0, 8), ylim=(-8, 40))
        ax.set_title(name)
        ax.legend(frameon=False, fontsize=8.5, loc="upper right")
    axes[0, 0].set_ylabel("Change of the response of prices (pp)")
    ax, value = axes[1, 0], faster()
    labels = list(dict.fromkeys(k for k, _ in value))[::-1]
    for k, (name, color) in enumerate((("47 other companies", LIGHT_BLUE), ("50 companies", BLUE))):
        rows = [value[label, name] for label in labels]
        at = np.arange(len(labels)) + 0.38 * (k - 0.5)
        ax.barh(at, [r[0] for r in rows], 0.36, color=color, label=name)
        for y, r in zip(at, rows):
            ax.plot(r[1:3], [y, y], color=INK, lw=1)
    _zero(ax, x=True)
    ax.set_yticks(range(len(labels)), labels, fontsize=8.5)
    ax.set(xlabel="Response to inferable moves minus response to the rest, after 2 sessions (pp)", ylim=(-0.6, len(labels) - 0.4))
    handles, names = ax.get_legend_handles_labels()
    ax.legend(handles[::-1], names[::-1], frameon=False, fontsize=8.5, loc="lower right")
    ax.set_title("(c) What more investors use")
    ax = axes[1, 1]
    other = tempo("other_")
    for (z, frame), color in zip(tempo().items(), (LIGHT_BLUE, BLUE, INK)):
        _curve(ax, frame, "difference", color, f"everybody knows within {z} sessions")
        ax.plot(other[z].groupby("sessions").difference.mean(), color=color, lw=1.2, ls="--")
    ax.plot([], [], color=GREY, lw=1.2, ls="--", label="47 other companies")
    _zero(ax)
    ax.set(xlabel="Sessions after the news", ylabel="Inferable moves minus the rest (pp)", xlim=(0, 10), ylim=(-8, 40))
    ax.legend(frameon=False, fontsize=8.5, loc="upper right")
    ax.set_title("(d) Faster and slower news")
    save(fig, "mechanism")


def competitors() -> None:
    """The graph and its cheaper substitutes, both on the same market."""
    fig, ax = plt.subplots(figsize=(7.6, 3.2))
    pairs = [("industries\n50 companies", gain("industry"), gain("industry", who="industry")),
             *((f"as many partners\nchosen from prices\n{n} companies", *(rivals(p)[k] for k in ("graph", "peers"))) for p, n in (("", 50), ("other_", 47)))]
    for k, (name, color) in enumerate((("know the graph", BLUE), ("use the substitute", GREY))):
        rows = [pair[k + 1] for pair in pairs]
        at = np.arange(len(pairs)) + 0.36 * (k - 0.5)
        ax.bar(at, [r[0] for r in rows], 0.34, color=color, label=name)
        for x, r in zip(at, rows):
            ax.plot([x, x], r[1:3], color=INK, lw=1)
            ax.text(x, r[2] + 0.15, f"{r[0]:.1f}", ha="center", fontsize=8.5, color=INK)
    ax.set_xticks(range(len(pairs)), [pair[0] for pair in pairs])
    ax.set(ylabel="Gain over news only (pp)", ylim=(0, None))
    ax.margins(y=0.1)
    ax.legend(frameon=False, fontsize=8.5)
    fig.tight_layout()
    save(fig, "competitors")


def capital() -> None:
    """What makes the market lose its balance: number or wealth, equal or mixed horizons, and what happens later."""
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.2))
    (ax, cure), (mixed, later) = axes
    lost_runs = number_or_wealth()
    groups = [(10, 10), (16, 10), (10, 16), (16, 16)]
    for k, (prefix, color, label) in enumerate((("", LIGHT_BLUE, "base market"), ("rich_", GREY, "second scenario"))):
        rows = [lost_runs[prefix, n, w] for n, w in groups]
        at = np.arange(4) + 0.4 * (k - 0.5)
        ax.bar(at, rows, 0.38, color=color, label=label)
        for x, v in zip(at, rows):
            ax.text(x, v + 0.3, str(v), ha="center", fontsize=8.5, color=INK)
    ax.set_xticks(range(4), [f"{n}% of investors\n{w}% of wealth" for n, w in groups], fontsize=8.5)
    ax.set(ylabel="Runs that lose balance (of 24)", ylim=(0, 30), yticks=range(0, 25, 6))
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    ax.set_title("(a) Trend followers: their number or their wealth?")
    second, names = second_loss(), {"none": "nothing", "cancel": "orders\nwithdrawn", "switcher": "wealth taken from\nnoise traders", "trend": "wealth taken from\ntrend followers"}
    values = [100 * second.lost[k] / second.runs[k] for k in names]
    cure.bar(range(4), values, 0.6, color=[GREY, GREY, GREY, GREEN])
    for x, k in enumerate(names):
        cure.text(x, values[x] + 1.5, f"{second.lost[k]} of {second.runs[k]}", ha="center", fontsize=8.5, color=INK)
    cure.set_xticks(range(4), list(names.values()), fontsize=8.5)
    cure.set(ylabel="Runs with a second loss (%)", ylim=(0, 100), xlabel="What is done at session 90")
    cure.set_title("(b) Window from November 2025, after the wave")
    seeds, state = [101], instability()
    mixed_lost = lost(paths_of("horizons"))
    for k, (label, color) in enumerate((("all look back 20 sessions", LIGHT_BLUE), ("10, 20 or 40 sessions", GREEN))):
        for prefix, offset, hatch in (("", 0, ""), ("rich_", 4, "")):
            rows = [int((state.loc[f"{prefix}trend_{x}" if x != 20 else f"{prefix}trend_100"].unstable.loc[pd.IndexSlice[:, seeds]] if k == 0
                         else mixed_lost.loc[f"{prefix}horizons_{x}"]).sum()) for x in (16, 20, 25)]
            at = np.arange(3) + offset + 0.4 * (k - 0.5)
            mixed.bar(at, rows, 0.38, color=color, label=label if not offset else None, hatch=hatch)
            for x, v in zip(at, rows):
                mixed.text(x, v + 0.12, str(v), ha="center", fontsize=8.5, color=INK)
    mixed.set_xticks([0, 1, 2, 4, 5, 6], ["16%", "20%", "25%"] * 2)
    mixed.set(ylabel="Runs that lose balance (of 8)", ylim=(0, 10.5), yticks=range(0, 9, 2),
              xlabel="Trend followers among investors: base market (left), second scenario (right)")
    mixed.legend(frameon=False, fontsize=8.5, loc="upper left", ncols=2)
    mixed.set_title("(c) Equal and mixed horizons")
    path = paths_of("long").groupby("cell").mean()
    for cell, label, color, style in (("long_pulse_30", "wave to 30%, base market", ORANGE, "-"), ("long_base", "no wave, base market", BLUE, "-"),
                                      ("long_rich_pulse_30", "wave to 30%, second scenario", ORANGE, ":"), ("long_rich_base", "no wave, second scenario", BLUE, ":")):
        later.plot(range(1, path.shape[1] + 1), path.loc[cell], color=color, ls=style, lw=1.6, label=label)
    later.axvspan(30.5, 60.5, color=GREY, alpha=0.18, lw=0, zorder=0)
    later.set(xlabel="Session (grey: the wave)", ylabel="Distance of price from value (%)", ylim=(0, None), xlim=(0, 240), xticks=range(0, 241, 30))
    later.legend(frameon=False, fontsize=8.5, loc="upper right")
    later.set_title("(d) The same wave followed for a year")
    fig.tight_layout(w_pad=2, h_pad=2)
    save(fig, "capital")


FIGURES = (design, run, profits, profit_windows, gain_sources, analysis_time, sources, history_or_graph, other_companies, new_companies, commissions, crowd, speed, bubble, wave, richer, horizon, competitors, mechanism, capital)


def main() -> None:
    for draw in FIGURES:
        draw()


if __name__ == "__main__":
    main()
