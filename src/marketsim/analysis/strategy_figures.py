"""Figures of the strategy study (English labels): the graph and its test on report days.

``python -m marketsim.analysis.strategy_figures``; the simulation results are drawn by ``strategy_results``.
"""

from __future__ import annotations

import matplotlib
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

from marketsim import paths
from marketsim.analysis.figures import BLUE, GREY, ORANGE, _plt
from marketsim.graph.api import load_graph
from marketsim.graph.report50 import history, report_day_test, slopes, summary
from marketsim.graph.supply50 import available, disclosed_links, layers, same_industry
from marketsim.sim.news import arrival, graph_estimates, known_values, relabel

plt = _plt()  # the look of the first version of the report: filled nodes, blue/orange/green, values on the bars
plt.rcParams.update({"pdf.fonttype": 42, "font.size": 9, "axes.titlesize": 10})
INK, LIGHT, FRAME = "#222222", "#d9d9d9", "#2e8b57"
LINK, CROSS = "#2f6fba", "#e08a1e"  # line colours of the first dependency graph
NAMES = {
    "BA": "Boeing", "RTX": "RTX (Raytheon)", "GE": "General Electric", "LMT": "Lockheed Martin", "HXL": "Hexcel",
    "ATRO": "Astronics", "MOG-A": "Moog", "DCO": "Ducommun", "HWM": "Howmet Aerospace", "WWD": "Woodward",
    "MRCY": "Mercury Systems", "GM": "General Motors", "F": "Ford", "APTV": "Aptiv", "GNTX": "Gentex", "LEA": "Lear",
    "CPS": "Cooper-Standard", "THRM": "Gentherm", "BWA": "BorgWarner", "DAN": "Dana", "INTC": "Intel",
    "AMAT": "Applied Materials", "LRCX": "Lam Research", "MU": "Micron", "MKSI": "MKS", "UCTT": "Ultra Clean",
    "ICHR": "Ichor", "FORM": "FormFactor", "RMBS": "Rambus", "WMT": "Walmart", "PEP": "PepsiCo",
    "CHD": "Church & Dwight", "PG": "Procter & Gamble", "HRL": "Hormel Foods", "MKC": "McCormick",
    "CL": "Colgate-Palmolive", "CLX": "Clorox", "UAL": "United Airlines", "DAL": "Delta Air Lines", "SKYW": "SkyWest",
    "THO": "Thor Industries", "LCII": "LCI Industries", "PATK": "Patrick Industries", "PCAR": "Paccar",
    "ALSN": "Allison Transmission", "CVS": "CVS Health", "CAH": "Cardinal Health", "MCK": "McKesson",
    "LOW": "Lowe's", "FBIN": "Fortune Brands",
}
# Title of a block, x and y of its first node, customers with their x, suppliers from left to right.
BLOCKS = [
    ("Aircraft and defence", 0.0, 0.0, {"BA": 1.0, "RTX": 3.4, "GE": 4.9, "LMT": 6.2},
     ["HXL", "ATRO", "MOG-A", "DCO", "HWM", "WWD", "MRCY"]),
    ("Cars", 8.6, 0.0, {"GM": 1.7, "F": 4.3}, ["APTV", "GNTX", "LEA", "CPS", "THRM", "BWA", "DAN"]),
    ("Chips", 0.0, -4.6, {"LRCX": 0.55, "AMAT": 2.2, "INTC": 3.7, "MU": 5.5}, ["MKSI", "UCTT", "ICHR", None, "RMBS", "FORM"]),
    ("Supermarket", 8.6, -4.6, {"WMT": 2.6, "PEP": 5.9}, ["CHD", "PG", "HRL", "CL", "CLX", "MKC"]),
    ("Flights", 0.0, -9.2, {"UAL": 0.0, "DAL": 1.3}, [None, "SKYW"]),
    ("Campers", 3.5, -9.2, {"THO": 0.6}, ["LCII", "PATK"]),
    ("Trucks", 7.0, -9.2, {"PCAR": 0.0}, ["ALSN"]),
    ("Medicines", 9.7, -9.2, {"CVS": 0.6}, ["CAH", "MCK"]),
    ("Home", 13.3, -9.2, {"LOW": 0.0}, ["FBIN"]),
]
DEST = paths.PROJECT_ROOT / "docs" / "figures"


def save(fig, name: str) -> None:
    """PDF for the paper, PNG for a quick look."""
    fig.savefig(DEST / f"strategy_{name}.pdf", bbox_inches="tight", pad_inches=0.05)
    fig.savefig(DEST / f"strategy_{name}.png", bbox_inches="tight", pad_inches=0.05, dpi=220)
    plt.close(fig)


# ----- graph -------------------------------------------------------------------------------------------------
def network() -> None:
    """Fifty companies: arrows from a customer to the supplier that names it in its annual report."""
    graph = load_graph("supply50")
    names, links = graph.companies(), graph.meta["links"]
    beta = {e.child: e.w_full for e in graph.edges if e.parent == "sp500"}
    layer = layers(names, links)
    pos, spots = {}, []
    fig, ax = plt.subplots(figsize=(14.2, 14.0))
    fig.subplots_adjust(0, 0, 1, 1)
    ax.axis("off")
    ax.set_aspect("equal")
    ax.set(xlim=(-4.0, 16.0), ylim=(-18.5, 1.5))
    ax.add_patch(FancyBboxPatch((-0.75, -12.5), 16.3, 13.5, boxstyle="round,pad=0.1,rounding_size=0.5", fc="white",
                                ec=FRAME, lw=3, zorder=0))
    ax.add_patch(plt.Circle((-3.05, -5.8), 0.72, fc=FRAME, ec="none"))
    ax.text(-3.05, -5.8, "S&P 500", color="white", ha="center", va="center", fontsize=12, fontweight="bold")
    ax.add_patch(FancyArrowPatch((-2.3, -5.8), (-0.9, -5.8), arrowstyle="-|>", mutation_scale=26, lw=3.4, color=FRAME))
    ax.text(-1.62, -5.45, "every\ncompany", color=FRAME, ha="center", va="bottom", fontsize=10.5)
    for title, x0, y0, customers, suppliers in BLOCKS:
        ax.text(x0 - 0.4, y0 + 0.58, title, fontsize=13, color="#555555")
        for k, n in enumerate(suppliers):
            if n:
                pos[n] = (x0 + 1.08 * k, y0 - 2.55)
        for n, x in customers.items():
            pos[n] = (x0 + x, y0 - 0.25)
    for kind, side in (("customer", -1), ("supplier", 1)):  # arcs below the suppliers and above the customers
        for i, j in np.argwhere(np.tril(layer[kind])):
            (xa, ya), (xb, yb) = sorted((pos[names[i]], pos[names[j]]))
            if ya == yb:  # PepsiCo stands in the upper row: it buys from McCormick and sells to Walmart
                ax.add_patch(FancyArrowPatch((xa, ya + side * 0.36), (xb, yb + side * 0.36), arrowstyle="-", color=CROSS,
                                             lw=1.1, alpha=0.75, connectionstyle=f"arc3,rad={-side * 0.28}", zorder=1))
    for r in links:
        a, b = np.array(pos[r["customer"]]), np.array(pos[r["supplier"]])
        share = float(r["share_pct"]) if r["share_pct"] else None
        ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=14, shrinkA=29, shrinkB=29,
                                     lw=1.2 + (share or 20) / 11, color=LINK, alpha=0.85, zorder=2))
        if share:
            tries = [a + t * (b - a) for t in (0.6, 0.5, 0.7, 0.42, 0.36, 0.3, 0.75)] if a[1] != b[1] else [
                (a + b) / 2 + [0, 0.17]]
            room = [min((np.hypot((q - o)[0] / 1.6, (q - o)[1]) for o in spots), default=9) for q in tries]
            spot = next((q for q, d in zip(tries, room) if d > 0.36), tries[int(np.argmax(room))])
            spots.append(spot)
            ax.text(*spot, f"{share:.0f}%", fontsize=9.3, ha="center", va="center", color="#1d4477", zorder=3,
                    bbox={"boxstyle": "round,pad=0.1", "fc": "white", "ec": "none", "alpha": 0.95})
    greens = LinearSegmentedColormap.from_list("beta", matplotlib.colormaps["Greens"](np.linspace(0.05, 0.62, 256)))
    for n, (x, y) in pos.items():
        ax.add_patch(plt.Circle((x, y), 0.43, fc=greens(beta[n] / 2), ec="white", lw=1.4, zorder=4))
        size = 10.6 if len(n) < 5 else 9.4
        ax.text(x, y + 0.09, n, ha="center", va="center", fontsize=size, fontweight="bold", zorder=5)
        ax.text(x, y - 0.17, f"β {beta[n]:.2f}", ha="center", va="center", fontsize=8.8, zorder=5)
    if set(pos) != set(names):
        raise ValueError(f"layout and graph differ: {set(pos) ^ set(names)}")
    for k, n in enumerate(sorted(names)):
        x, y = -3.7 + 4.0 * (k // 10), -13.2 - 0.27 * (k % 10)
        ax.text(x, y, n, fontsize=10, fontweight="bold")
        ax.text(x + 0.95, y, NAMES[n], fontsize=10)
    y = -16.35
    ax.text(-3.7, y, "Lines", fontsize=12.5, fontweight="bold")
    ax.add_patch(FancyArrowPatch((-3.7, y - 0.45), (-2.8, y - 0.45), arrowstyle="-|>", mutation_scale=14, lw=2.6, color=LINK))
    ax.text(-2.6, y - 0.52, f"customer to supplier ({len(links)});", fontsize=10.5)
    ax.text(-2.6, y - 0.87, "% = customer's share of the supplier's sales", fontsize=10.5)
    ax.text(-2.6, y - 1.22, "no % = published only jointly with another buyer", fontsize=10.5)
    ax.plot([-3.7, -2.85], [y - 1.62] * 2, color=CROSS, lw=1.6)
    ax.text(-2.6, y - 1.72, f"two suppliers of the same customer ({layer['customer'].sum() // 2}, PEP's not drawn)", fontsize=10.5)
    ax.text(-2.6, y - 2.02, f"or two customers of the same supplier ({layer['supplier'].sum() // 2})", fontsize=10.5)
    ax.text(5.6, y, "Rows", fontsize=12.5, fontweight="bold")
    ax.text(5.6, y - 0.52, "upper row: customers", fontsize=10.5)
    ax.text(5.6, y - 0.87, "lower row: suppliers", fontsize=10.5)
    ax.text(10.0, y, "Node colour: β to S&P 500", fontsize=12.5, fontweight="bold")
    ax.text(10.0, y - 0.45, "1 = moves with the market, 2 = twice as strongly", fontsize=10.5)
    bar = ax.inset_axes([10.0, y - 0.95, 5.3, 0.25], transform=ax.transData)
    fig.colorbar(matplotlib.cm.ScalarMappable(matplotlib.colors.Normalize(0, 2), greens), cax=bar,
                 orientation="horizontal", ticks=[0, 0.5, 1, 1.5, 2]).ax.tick_params(labelsize=10)
    save(fig, "graph")


def _graph() -> tuple:
    graph = load_graph("supply50")
    names = graph.companies()
    return graph, names, history(names), layers(names, graph.meta["links"])


def _known_share(graph, h, t: int, child: int, diffusion: int = 5, processing: float = 0.5, draws: int = 40) -> tuple:
    """Average over groups and orders of the news: what investors know about one company's move of day t, by half sessions."""
    span = 8
    own, report = np.zeros((span, len(h.names))), h.report[t:t + span].copy()
    own[0] = h.own[t]
    linked, cov = graph.company_weight_matrix("full")[1] != 0, np.cov(h.own[h.build].T)
    transfer = np.where(report, float(graph.meta["transfer"]), 1.0)
    news, extra = np.zeros(2 * span), np.zeros(2 * span)
    rng = np.random.default_rng(1)
    for lag in np.concatenate([arrival(report, diffusion, rng) for _ in range(draws)]):
        known = known_values(np.zeros_like(own), own, lag)[:, child]
        for half in (0, 1):  # in the first half of a session the analysis of today's news is not finished yet
            wait = int(processing) + (half / 2 < processing % 1)
            news[half::2] += known / diffusion / draws
            extra[half::2] += graph_estimates(cov, linked, own, lag, wait, transfer)[:, child] / diffusion / draws
    return np.arange(2 * span) / 2, 100 * news, 100 * (news + extra)


def example(day: str = "2025-10-21", parent: str = "GM", child: str = "APTV") -> None:
    """One real report: what the graph says about the silent suppliers, and who knows it when in the model."""
    graph, names, h, layer = _graph()
    t, p = int(np.flatnonzero(h.days == day)[0]), names.index(parent)
    estimate, actual = 100 * float(graph.meta["transfer"]) * slopes(h)[:, p] * h.own[t, p], 100 * h.own[t]
    suppliers = [n for n in names if layer["sells"][names.index(n), p] and not h.report[t, names.index(n)]]
    fig, (ax, right) = plt.subplots(1, 2, figsize=(11, 4.6), gridspec_kw={"width_ratios": [1.12, 1]})
    ax.axis("off")
    ax.set_aspect("equal")
    ax.set(xlim=(-1.35, 6.9), ylim=(-0.65, 5.4))
    greens = matplotlib.colormaps["Greens"]
    where = {parent: (0.0, 2.2)} | {n: (3.1, 4.4 - 1.1 * k) for k, n in enumerate(suppliers)}
    for n in suppliers:
        ax.add_patch(FancyArrowPatch(where[parent], where[n], arrowstyle="-|>", mutation_scale=15, shrinkA=30,
                                     shrinkB=27, lw=2, color=LINK))
    for n, (x, y) in where.items():
        ax.add_patch(plt.Circle((x, y), 0.6 if n == parent else 0.47, fc=greens(0.62 if n == parent else 0.3), ec="none",
                                zorder=3))
        ax.text(x, y, n, ha="center", va="center", fontsize=11, fontweight="bold", zorder=4)
        if n != parent:
            k = names.index(n)
            ax.text(4.5, y, f"{estimate[k]:+.1f}%", ha="center", va="center", fontsize=12, color=LINK, fontweight="bold")
            ax.text(6.1, y, f"{actual[k]:+.1f}%", ha="center", va="center", fontsize=12)
    ax.text(0, 3.2, f"reports results\n{actual[p]:+.1f}%", ha="center", va="center", fontsize=10.5)
    ax.text(4.5, 5.05, "graph says", ha="center", fontsize=10.5, color=LINK)
    ax.text(6.1, 5.05, "real move", ha="center", fontsize=10.5)
    ax.set_title(f"(a) {NAMES[parent]} reports, its suppliers are silent", loc="left", fontsize=10.5)
    k = names.index(child)
    time, news, knows = _known_share(graph, h, t, k)
    right.axhline(actual[k], color=GREY, lw=1, ls="--")
    right.text(6.5, actual[k] + 0.05, f"real move of {NAMES[child]}", ha="right", va="bottom", color="#555555", fontsize=9.5)
    time, news, knows = np.r_[-1, time], np.r_[0, news], np.r_[0, knows]
    right.step(time, knows, where="post", color=BLUE, lw=2.4, label="investors who know the graph")
    right.step(time, news, where="post", color=ORANGE, lw=2.4, label="investors who wait for the news")
    right.set(xlim=(-1, 6.5), ylim=(0, 1.42 * max(actual[k], knows.max())), xlabel="Sessions after the report of the customer",
              ylabel=f"Move of {NAMES[child]} they know about (%, average)")
    right.legend(frameon=False, loc="upper left", fontsize=9.5)
    right.set_title("(b) Who knows it when, in the model", loc="left", fontsize=10.5)
    fig.tight_layout(w_pad=2)
    save(fig, "example")


def _inference(h, linked: np.ndarray, transfer: float, period: np.ndarray, like: np.ndarray | None = None) -> tuple:
    """Every day and company without results of its own: move estimated from all partners, and the real move."""
    cov, own, report = np.cov(h.own[h.build].T), h.own[period], h.report[period]
    scaled, x, y = own * np.where(report, transfer, 1.0), [], []
    for i in range(len(h.names)):
        c = i if like is None else like[i]
        j = np.flatnonzero(linked[c])
        silent = ~report[:, i]
        x.append(scaled[np.ix_(silent, j)] @ np.linalg.solve(cov[np.ix_(j, j)], cov[c, j]))
        y.append(own[silent, i])
    return 100 * np.concatenate(x), 100 * np.concatenate(y)


def unused_links(period_from: str, min_move: float) -> dict[str, float]:
    """The same test for the disclosed links that did not get into the graph."""
    used = {(r["customer"], r["supplier"]) for r in load_graph("supply50").meta["links"]}
    links = [r for r in disclosed_links() if (r["customer"], r["supplier"]) not in used]
    names = available(sorted({r[k] for r in links for k in ("customer", "supplier")}))
    links = [r for r in links if r["customer"] in names and r["supplier"] in names]
    h = history(names)
    return {"links": len(links)} | summary(report_day_test(h, layers(names, links)["sells"], h.days >= period_from, min_move))


def within_industry(h, names: list[str], links: dict[str, np.ndarray], period: np.ndarray, min_move: float, draws: int = 10_000) -> pd.DataFrame:
    """Is it enough to know the industry? Companies change places only inside their two-digit SIC code: correct
    directions (%) with the real links, average of the draws, and the number of draws that are at least as good."""
    n, rng = len(names), np.random.default_rng(50)
    test = report_day_test(h, ~np.eye(n, dtype=bool), period, min_move)
    cases, hits = np.zeros((n, n)), np.zeros((n, n))
    np.add.at(cases, (test.child, test.parent), 1)
    np.add.at(hits, (test.child, test.parent), np.sign(test.predicted) == np.sign(test.actual))
    industry = same_industry(names) | np.eye(n, dtype=bool)
    groups = [np.flatnonzero(row) for row in np.unique(industry, axis=0)]
    drawn = {name: np.zeros(draws) for name in links}
    for k in range(draws):
        q = np.arange(n)
        for g in groups:
            q[g] = rng.permutation(g)
        for name, edges in links.items():
            e = edges[np.ix_(q, q)]
            drawn[name][k] = 100 * hits[e].sum() / cases[e].sum()
    real = {name: 100 * hits[e].sum() / cases[e].sum() for name, e in links.items()}
    return pd.DataFrame({"real": real, "mean": {k: v.mean() for k, v in drawn.items()},
                         "as_good": {k: int((v >= real[k] - 1e-9).sum()) for k, v in drawn.items()}, "draws": draws})


def report_days(relabelled: int = 100, min_move: float = 0.03) -> None:
    """Does the graph tell the truth? Report days by kind of link and by year, and the estimate on every day."""
    graph, names, h, layer = _graph()
    later, n = ~h.build, len(names)
    sells, hidden = layer["sells"], layer["hidden"]
    related = sells | sells.T | hidden
    rng = np.random.default_rng(50)

    def test(edges, period=later):
        return summary(report_day_test(h, edges, period, min_move))

    control = []
    for _ in range(relabelled):
        q = relabel(related, rng)
        control.append(test(sells[np.ix_(q, q)] & ~np.eye(n, dtype=bool))["direction_pct"])
    rows = [("Customer reports,\nsupplier is silent", sells, BLUE), ("Hidden link", hidden, BLUE),
            ("Supplier reports,\ncustomer is silent", sells.T, BLUE), ("No link", ~related & ~np.eye(n, dtype=bool), GREY)]
    results = [(label, test(e), color) for label, e, color in rows]
    other = unused_links("2023-01-01", min_move)
    results.insert(1, (f"The same, {other.pop('links')} links\nnot used in the graph", other, "#7fa8d9"))
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.8), gridspec_kw={"width_ratios": [1.15, 1, 1.1]})
    ax = axes[0]
    y = np.arange(len(results) + 1)[::-1]
    values = [r["direction_pct"] for _, r, _ in results] + [float(np.mean(control))]
    ax.barh(y, np.array(values) - 50, left=50, height=0.58, color=[c for *_, c in results] + [ORANGE])
    ax.plot([min(control), max(control)], [0, 0], color=INK, lw=1)
    for k, v in zip(y, values):
        ax.text(max(v, max(control) if k == 0 else 0) + 0.4, k, f"{v:.0f}%", va="center", color=INK)
    ax.set_yticks(y, [r[0] for r in results] + ["Relabelled graph\n(100 draws)"])
    ax.set(xlim=(min(49, min(control) - 1), 70), xlabel="Correct direction (%)")
    ax.axvline(50, color=INK, lw=0.8)
    ax.set_title("(a) Report days, 2023–2026")
    ax = axes[1]
    years = np.arange(2018, 2027)
    by_year = [test(sells, np.char.startswith(h.days, str(k)))["direction_pct"] for k in years]
    ax.axvspan(2017.5, 2022.5, color="#f1f1f1", lw=0)
    ax.axhline(50, color=GREY, lw=0.8, ls=(0, (3, 2)))
    ax.plot(years, by_year, color=BLUE, lw=1.6, marker="o", ms=5)
    ax.text(2020, 86.5, "graph built", ha="center", color="#555555", fontsize=9)
    ax.text(2024.6, 86.5, "test", ha="center", color="#555555", fontsize=9)
    ax.text(2026.4, 50.6, "chance", ha="right", color="#555555", fontsize=9)
    ax.set(ylim=(45, 90), xlim=(2017.5, 2026.6), xticks=[2018, 2020, 2022, 2024, 2026], ylabel="Correct direction (%)")
    ax.set_title("(b) Customer to supplier, by year")
    ax = axes[2]
    k = float(graph.meta["transfer"])
    ax.axhline(0, color=LIGHT, lw=0.8)
    ax.axvline(0, color=LIGHT, lw=0.8)
    ax.plot([-6, 6], [-6, 6], color=GREY, lw=0.9, ls=(0, (3, 2)), label="estimate = real move")
    inferred = {}
    for label, q, color in (("graph", None, BLUE), ("relabelled graph", relabel(related, rng), ORANGE)):
        x, a = _inference(h, related, k, later, q)
        big = np.abs(x) > 1
        inferred[label] = (len(x), float(np.corrcoef(x, a)[0, 1]), int(big.sum()), 100 * float(np.mean(np.sign(x[big]) == np.sign(a[big]))))
        cut = np.quantile(x, np.linspace(0, 1, 21))
        b = np.clip(np.digitize(x, cut) - 1, 0, 19)
        ax.plot([x[b == m].mean() for m in range(20)], [a[b == m].mean() for m in range(20)], color=color, lw=1.6,
                marker="o", ms=4, label=label)
    ax.set(xlim=(-6, 6), ylim=(-6, 6), xlabel="Move estimated from partners (%)", ylabel="Average real move (%)")
    ax.legend(frameon=False, fontsize=8.5, loc="upper left", handlelength=1.6, borderaxespad=0.1)
    ax.set_title("(c) Every day, 2023–2026")
    fig.tight_layout(w_pad=1.2)
    save(fig, "report_days")
    out = pd.DataFrame([{"evidence": label.replace("\n", " "), **r} for label, r, _ in results])
    for label, v in (("mean", np.mean(control)), ("best", max(control))):
        out.loc[len(out)] = {"evidence": f"Relabelled graph, {label}", "direction_pct": v}
    table = paths.runs_dir() / "strategies" / "report_day_test.csv"
    table.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(table, index=False)
    print(out.round(2).to_string(index=False))
    other = load_graph("supply50b")
    swapped = []
    for g in (graph, other):  # the companies of the study and the 47 others
        own, links = history(g.companies()), layers(g.companies(), g.meta["links"])
        table_of = within_industry(own, g.companies(), {"customer to supplier": links["sells"], "hidden": links["hidden"]}, ~own.build, min_move)
        swapped.append(table_of.assign(companies=len(g.companies())))
    swapped = pd.concat(swapped)
    swapped.to_csv(table.with_name("report_day_industry.csv"), index_label="link")
    print(swapped.round(2).to_string())
    print("by year", dict(zip(years.tolist(), np.round(by_year, 1).tolist())))
    print("every day: cases, correlation, cases above 1%, direction", inferred)


def main() -> None:
    network()
    example()
    report_days()


if __name__ == "__main__":
    main()
