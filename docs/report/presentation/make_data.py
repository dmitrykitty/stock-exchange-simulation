"""Numbers, chart tables and the graph drawing of the slides, taken from the results of the strategy study.

``python docs/report/presentation/make_data.py`` rewrites ``data/``. Run it after the simulations.
"""

import re
from pathlib import Path

import numpy as np
import pandas as pd

from marketsim import paths
from marketsim.analysis import strategy_results as results
from marketsim.analysis.strategies import interval
from marketsim.analysis.strategy_checks import clustered
from marketsim.analysis.strategy_figures import BLOCKS, _graph, _known_share
from marketsim.graph.report50 import slopes

DATA = Path(__file__).resolve().parent / "data"
RUNS = paths.runs_dir() / "strategies"
SIZE = {"graph": 50, "news": 150, "wrong_graph": 50, "trend": 50, "contrarian": 50, "noise": 100, "constant_mix": 50}
LABEL = {"graph": "Znający graf", "news": "Tylko wiadomości", "wrong_graph": "Błędny graf", "trend": "Trend",
         "contrarian": "Kontrarianie", "noise": "Losowa", "constant_mix": "Stałe udziały", "market_maker": "Animatorzy rynku"}
KIND = {"graph": 1, "wrong_graph": 2}  # colour of a bar: 1 graph, 2 relabelled graph, 0 the rest
SWEEPS = {
    "processing": {0: "processing_0", 0.5: "base", 1: "processing_1", 2: "processing_2", 3: "processing_3"},
    "share": {2: "share_2", 10: "base", 20: "share_20", 30: "share_30", 38: "share_38"},
    "diffusion": {1: "diffusion_1", 2: "diffusion_2", 5: "base", 10: "diffusion_10", 20: "diffusion_20"},
}
TITLES = {"Aircraft and defence": "Lotnictwo i obronność", "Cars": "Samochody", "Chips": "Układy scalone",
          "Supermarket": "Sklepy i żywność", "Flights": "Loty", "Campers": "Kampery", "Trucks": "Ciężarówki",
          "Medicines": "Leki", "Home": "Dom"}
numbers: dict[str, str] = {}


def pl(value: float, digits: int = 1, sign: bool = False) -> str:
    """Polish number for running text: decimal comma, real minus sign."""
    text = f"{abs(value):.{digits}f}".replace(".", ",")
    if round(abs(value), digits) == 0:
        return text
    return ("\\textminus{}" if value < 0 else "+" if sign else "") + text


def put(key: str, result: tuple, digits: int = 1) -> None:
    """Mean with and without sign, interval and number of positive windows of one quantity."""
    mean, low, high, positive, _ = result
    numbers[key] = pl(mean, digits)
    numbers[key + "+"] = pl(mean, digits, True)
    numbers[key + "-ci"] = f"od {pl(low, digits)} do {pl(high, digits)}"
    numbers[key + "-n"] = str(positive)


def simulations() -> None:
    frame = pd.concat([pd.read_csv(f) for f in sorted(RUNS.glob("main_*.csv"))], ignore_index=True)
    cells = {c: f for c, f in frame.groupby("cell", sort=False)}

    def profit(cell: str, who: str) -> tuple:
        return interval(cells[cell], cells[cell][f"profit_{who}"])

    def gain(cell: str, other: str) -> tuple:
        return interval(cells[cell], cells[cell].profit_graph - cells[cell][f"profit_{other}"])

    for cell, runs in cells.items():
        for who in LABEL:
            if runs[f"profit_{who}"].notna().all():
                put(f"{cell}/{who}", profit(cell, who))
                numbers[f"{cell}/{who}/0"] = pl(profit(cell, who)[0], 0, True)
        put(f"{cell}/gain", gain(cell, "news"))
        put(f"{cell}/gain-wrong", gain(cell, "wrong_graph"))
        for column, digits in (("gap_pct", 2), ("vol_ratio", 2), ("excess_kurtosis", 1), ("autocorr1", 2)):
            numbers[f"{cell}/{column}"] = pl(runs[column].mean(), digits)
        numbers[f"{cell}/gap0"] = pl(runs.gap_pct.mean(), 0)

    order = sorted(LABEL, key=lambda k: profit("base", k)[0])
    rows = [(y, *profit("base", k)[:3], KIND.get(k, 0), LABEL[k]) for y, k in enumerate(order)]
    table = pd.DataFrame([{"y": y, "mean": m, "err": h - m, "kind": kind, "at": max(h, 0), "text": pl(m, 1, True) + "\\%",
                           "name": name} for y, m, _, h, kind, name in rows])
    table.to_csv(DATA / "profits.csv", index=False, sep=";", float_format="%.4f")

    base = cells["base"]
    by_window = base.groupby("window")[["profit_graph", "profit_news", "profit_wrong_graph"]].mean()
    months = ["I~23", "VI~23", "XII~23", "VI~24", "XI~24", "V~25", "XI~25", "V~26"]
    windows = pd.DataFrame({"x": range(len(by_window)), "news": (by_window.profit_graph - by_window.profit_news).to_numpy(),
                            "wrong": (by_window.profit_graph - by_window.profit_wrong_graph).to_numpy(), "name": months})
    windows.to_csv(DATA / "windows.csv", index=False, sep=";", float_format="%.4f")
    trend = base.groupby("window").profit_trend.mean()
    numbers["trend-min"], numbers["trend-max"] = pl(trend.min()), pl(trend.max())

    for name, sweep in SWEEPS.items():
        rows = [(x, *gain(c, "news")[:3], *gain(c, "wrong_graph")[:3]) for x, c in sweep.items()]
        pd.DataFrame([{"x": x, "news": m, "newserr": h - m, "wrong": w, "wrongerr": wh - w} for x, m, _, h, w, _, wh in rows]
                     ).to_csv(DATA / f"{name}.csv", index=False, sep=";", float_format="%.4f")

    change = {k: n * (profit("base", k)[0] - profit("processing_3", k)[0]) for k, n in SIZE.items()}
    order = sorted(SIZE, key=change.get)
    table = pd.DataFrame([{"y": y, "value": 100 * change[k] / change["graph"], "kind": KIND.get(k, 0),
                           "text": pl(100 * change[k] / change["graph"], 0, True), "name": LABEL[k]} for y, k in enumerate(order)])
    table["at"] = table.value.clip(lower=0)
    table.to_csv(DATA / "payers.csv", index=False, sep=";", float_format="%.4f")
    for k in SIZE:
        numbers[f"pays/{k}"] = pl(abs(100 * change[k] / change["graph"]), 0)

    more = results.cells()
    for name in ("disclosed", "hidden", "industry", "both", "reports"):
        put(f"{name}/over-news", results.gain(name, who=name))
    put("industry/gain", results.gain("industry", "industry"))
    # the same windows and seeds: what the graph adds to the industries
    put("both/added", results.paired("both", "both", "industry", "industry"))
    put("other/gain", results.gain("other_companies"))
    put("other/industry", results.gain("other_industry", who="industry"))
    for n in results.HISTORY:
        put(f"other/history/{n}", results.gain(f"other_history_{n}", who="history"))
    ages, rows = results.by_age(), []
    for x, (age, name) in enumerate((("young", "20 dni notowań"), ("old", "250 dni notowań"))):
        for what in ("best", "graph", "added"):
            put(f"{age}/{what}", ages[age, what])
        rows.append({"x": x, "name": name, **{k: ages[age, k][0] for k in ("best", "graph")}, **{f"{k}err": ages[age, k][2] - ages[age, k][0] for k in ("best", "graph")}})
    put("difference/added", ages["difference", "added"])
    pd.DataFrame(rows).to_csv(DATA / "ages.csv", index=False, sep=";", float_format="%.4f")
    rows = [("błędny graf (105 par)", results.gain("base", who="wrong_graph"), 2),
            ("powiązania ujawnione (45)", results.gain("disclosed", who="disclosed"), 1),
            ("powiązania ukryte (60)", results.gain("hidden", who="hidden"), 1),
            ("cały graf (105 par)", results.gain("base"), 1),
            ("branże (234 pary)", results.gain("industry", who="industry"), 0),
            ("graf i branże (281 par)", results.gain("both", who="both"), 1)]
    pd.DataFrame([{"y": y, "value": r[0], "err": r[2] - r[0], "kind": kind, "at": max(r[2], 0), "text": pl(r[0], 1, True),
                   "name": name} for y, (name, r, kind) in enumerate(rows)]
                 ).to_csv(DATA / "sources.csv", index=False, sep=";", float_format="%.4f")
    rows = []
    for x, n in enumerate(results.HISTORY):
        alone, joint = results.gain(f"history_{n}", who="history"), results.gain(f"graph_history_{n}", who="graph_history")
        put(f"history/{n}", alone)
        put(f"graph-history/{n}", joint)
        put(f"history-added/{n}", results.paired(f"graph_history_{n}", "graph_history", f"history_{n}", "history"))
        f = more[f"history_{n}"]
        put(f"history-lead/{n}", interval(f, f.profit_history - f.profit_graph))
        rows.append({"x": x, "history": alone[0], "historyerr": alone[2] - alone[0], "joint": joint[0], "jointerr": joint[2] - joint[0]})
    pd.DataFrame(rows).to_csv(DATA / "history.csv", index=False, sep=";", float_format="%.4f")
    (DATA / "graphgain.tex").write_text(f"\\newcommand{{\\graphgain}}{{{gain('base', 'news')[0]:.4f}}}\n", encoding="utf-8")

    rows = []
    for x, c in results.FEES.items():
        f = more[c]
        after = {k: interval(f, f[f"net_{k}"] if x else f[f"profit_{k}"]) for k in ("graph", "news", "trend")}
        rows.append({"x": x, **{k: v[0] for k, v in after.items()}, **{k + "err": v[2] - v[0] for k, v in after.items()}})
        for k, v in after.items():
            put(f"fee/{x:g}/{k}", v)
        put(f"fee-gain/{x:g}", interval(f, f.net_graph - f.net_news))
    pd.DataFrame(rows).to_csv(DATA / "fees.csv", index=False, sep=";", float_format="%.4f")

    state = results.instability()
    rows = []
    for x, c in results.TREND.items():
        f, g = more[c], more[results.RICH[x]]
        away, away2 = (int(state.loc[k].unstable.sum()) for k in (c, results.RICH[x]))
        numbers[f"lost/{x}"], numbers[f"lost2/{x}"], numbers[f"gap/{x}"] = str(away), str(away2), pl(f.gap_pct.mean(), 1 if f.gap_pct.mean() < 10 else 0)
        put(f"real-trend2/{x}", interval(g, g.real_trend))
        put(f"real-trend/{x}", interval(f, f.real_trend))
        put(f"trend/{x}", interval(f, f.profit_trend))
        put(f"news/{x}", interval(f, f.profit_news))
        put(f"real-news/{x}", interval(f, f.real_news))
        rows.append({"x": x, "unstable": away, "unstable2": away2, "gap": f.gap_pct.mean(), "trend": f.profit_trend.mean(), "real": f.real_trend.mean(),
                     "news": f.profit_news.mean(), "graph": f.profit_graph.mean()})
    pd.DataFrame(rows).to_csv(DATA / "trend.csv", index=False, sep=";", float_format="%.4f")
    gaps = results.gap_paths().groupby("cell").mean().T
    pd.DataFrame({"session": range(1, len(gaps) + 1), "calm": gaps["base"].to_numpy(), "small": gaps["pulse_20"].to_numpy(),
                  "big": gaps["pulse_30"].to_numpy(), "calm2": gaps["rich_base"].to_numpy(), "small2": gaps["rich_pulse_20"].to_numpy(),
                  "big2": gaps["rich_pulse_30"].to_numpy()}).to_csv(DATA / "pulse.csv", index=False, sep=";", float_format="%.3f")
    total = [0, 0, 0, 0, 0]
    for key, c, calm in (("wave/20", "pulse_20", "base"), ("wave/30", "pulse_30", "base"), ("wave2/20", "rich_pulse_20", "rich_base"), ("wave2/30", "rich_pulse_30", "rich_base")):
        f = results.recovery(c, 60, calm)
        numbers[f"{key}/lost"], numbers[f"{key}/back"], numbers[f"{key}/last"] = str(int(f.lost.sum())), str(int(f.back.notna().sum())), pl(f.back.max(), 0)
        total = [t + int(x.sum()) for t, x in zip(total, (f.lost, f.end & f.lost, f.calm_end & f.lost, f.stayed & f.lost, f.again & f.lost))]
    numbers["wave/lost"], numbers["wave/end"], numbers["wave/calm-end"], numbers["wave/stayed"], numbers["wave/again"] = map(str, total)
    size = {c: len(f) for c, f in more.items()}
    numbers["runs"], numbers["cells/3"], numbers["cells/1"] = str(sum(size.values())), str(sum(n == 24 for n in size.values())), str(sum(n == 8 for n in size.values()))
    p, window = results.predictions(), results.new_window()
    numbers["known/count"], numbers["known/error"] = str(len(p)), pl((p["mean"] - p.predicted).abs().mean())
    numbers["window/error"] = pl((window.measured - window.predicted).abs().mean())


def cell(x: float, y: float, value: float, limit: float, text: str) -> str:
    """One field of a table: the larger the value, the deeper the blue."""
    depth = min(100, 100 * abs(value) / limit)
    ink = "white" if depth > 62 else "aghdark"
    return (f"\\fill[cgraph!{0.85 * depth:.0f}, draw=white, line width=0.8pt] ({x},{y}) rectangle ({x + 1},{y + 1});"
            f"\\node[font=\\tiny, text={ink}] at ({x + 0.5},{y + 0.5}) {{{text}}};")


def details() -> None:
    """Inside the runs: prices, news in the price, single windows, and what decides about the gain."""
    prices, response = results.detail("prices"), results.detail("response", None)
    window = sorted(prices.window.unique())[5]
    prices[prices.window == window][["session", "example_price", "example_value"]].rename(
        columns={"example_price": "price", "example_value": "value"}).to_csv(DATA / "price.csv", index=False, sep=";", float_format="%.3f")
    mean = 100 * response.groupby(["cell", "sessions"])[["inferred", "rest"]].mean()
    table = mean.loc["base"].copy()
    for name in ("share_2", "share_38"):
        table[name.replace("_", "")] = mean.loc[name].inferred
    table.reset_index().to_csv(DATA / "response.csv", index=False, sep=";", float_format="%.2f")
    for when in (5, 10):
        numbers[f"in-price/{when}"] = pl(mean.loc[("base", when)].mean(), 0)
    for name in ("share_2", "base", "share_38"):
        numbers[f"in-price/{name}"] = pl(mean.loc[(name, 2)].inferred, 0)
    people = results.detail("people").groupby("strategy").positive_pct.mean()
    for who in LABEL:
        numbers[f"people/{who}"] = pl(people[who], 0)
    counts = results.detail("runs")
    for what in ("orders", "trades"):
        numbers[f"count/{what}"] = pl(counts[f"n_{what}"].mean() / 1e6)

    companies = results.company_gain().gain.sort_values(ascending=False)
    numbers["companies/positive"], numbers["companies/top5"] = str(int((companies > 0).sum())), pl(100 * companies.head(5).sum() / companies.sum(), 0)

    share, value = results.uncovered(), results.speed_map()
    for (z, t), v in share.items():
        numbers[f"uncovered/{z}/{t:g}"] = pl(v, 0)
    pd.DataFrame([{"x": x, "value": share[z, 0.5], "text": pl(share[z, 0.5], 0) + "\\%", "name": str(z)} for x, z in enumerate(results.SPEED)]
                 ).to_csv(DATA / "uncovered_speed.csv", index=False, sep=";", float_format="%.4f")
    old = [k for k in value if k[0] == 5 or k[1] == 0.5]
    slope = results.slope(old, share, value)
    numbers["slope"] = pl(slope, 2)
    (DATA / "slope.tex").write_text(f"\\newcommand{{\\slopevalue}}{{{slope:.4f}}}\n", encoding="utf-8")
    new = [k for k in value if k not in old]
    pd.DataFrame([{"x": share[k], "value": value[k][0], "err": value[k][2] - value[k][0], "kind": int(k in new)} for k in value]
                 ).to_csv(DATA / "scatter.csv", index=False, sep=";", float_format="%.4f")
    for z, t in value:
        numbers[f"map/{z}/{t:g}"] = pl(value[z, t][0])
    speeds, times = [2, 5, 10, 20], [0.5, 1, 2, 3, 5]
    out = [cell(x, y, value[z, t][0], 7.5, pl(value[z, t][0])) if (z, t) in value else
           f"\\node[font=\\tiny, text=textsec] at ({x + 0.5},{y + 0.5}) {{--}};" for y, z in enumerate(speeds) for x, t in enumerate(times)]
    out += [f"\\node[font=\\scriptsize, text=textsec] at ({x + 0.5},-0.35) {{{pl(t, 1).removesuffix(',0')}}};" for x, t in enumerate(times)]
    out += [f"\\node[font=\\scriptsize, text=textsec, anchor=east] at (-0.05,{y + 0.5}) {{{z}}};" for y, z in enumerate(speeds)]
    (DATA / "map.tex").write_text("\n".join(out) + "\n", encoding="utf-8")
    robust = [results.gain(f"{key}_{side}") for key in ("gamma", "weight", "error", "spread", "rate") for side in ("low", "high")]
    numbers["robust/min"], numbers["robust/max"] = pl(min(v[0] for v in robust)), pl(max(v[0] for v in robust))
    numbers["robust/low"] = pl(min(v[1] for v in robust))


def after_review() -> None:
    """The series added after the review: substitutes on one market, what speeds up, wealth of the trend followers."""
    more = results.cells()
    runs = [more[c].set_index(["window", "seed"]).sort_index() for c in ("both", "industry")]
    direct = (runs[0].profit_both - runs[1].profit_industry).reset_index(name="d")
    put("both/direct", interval(direct, direct.d))
    pairs = [(r"branże\\(50 spółek)", results.gain("industry"), results.gain("industry", who="industry"))]
    put("same/graph", pairs[0][1])
    put("same/industry", pairs[0][2])
    for prefix, key, name in (("", "peers", r"z kursów\\(50 spółek)"), ("other_", "peers-other", r"z kursów\\(47 innych)")):
        found = results.rivals(prefix)
        for k, v in found.items():
            put(f"{key}/{k}", v)
        pairs.append((name, found["graph"], found["peers"]))
    pd.DataFrame([{"x": x, "name": n, "graph": a[0], "grapherr": a[2] - a[0], "other": b[0], "othererr": b[2] - b[0]}
                  for x, (n, a, b) in enumerate(pairs)]).to_csv(DATA / "competitors.csv", index=False, sep=";", float_format="%.4f")
    rows = {}
    for prefix, tail in (("", ""), ("other_", "2")):
        frame = results.quicker(prefix + "few", prefix + "many")
        for column in ("inferred", "rest"):
            for t in range(1, 9):
                mean, _, high, *_ = results.over_windows(frame, column, float(t))
                rows.setdefault(t, {"session": t}).update({column + tail: mean, f"{column}{tail}err": high - mean})
        for t in (0.5, 5.0):
            put(f"faster-at/{t:g}{tail}", results.over_windows(frame, "difference", t))
    pd.DataFrame(rows.values()).to_csv(DATA / "faster.csv", index=False, sep=";", float_format="%.4f")
    found, names = results.faster(), ("graph", "true-or-wrong", "more-graph", "more-peers", "more-wrong")  # in the order of faster()
    for name, label in zip(names, dict.fromkeys(k for k, _ in found), strict=True):
        put(f"faster/{name}", found[label, "50 companies"])
        put(f"faster/{name}2", found[label, "47 other companies"])
    for prefix, tail in (("", ""), ("other_", "2")):
        old = results.placebo(prefix)
        put(f"old/pressure{tail}", old["pressure of old hints"])
        put(f"old/distance{tail}", tuple(-v for v in old["distance from values"]), 2)
        for z, frame in results.tempo(prefix).items():
            numbers[f"peak/{z}{tail}"] = pl(frame.difference.groupby("sessions").mean().idxmax(), 0)
        for (_, slow), value in results.shift(prefix).items():
            put(f"shift/{slow}{tail}", value)
    pd.DataFrame([{"session": t, **{f"z{z}": frame.difference.xs(t, level="sessions").mean() for z, frame in results.tempo().items()}}
                  for t in (0.5, *range(1, 11))]).to_csv(DATA / "tempo.csv", index=False, sep=";", float_format="%.4f")
    for name, cell in (("wrong", "base"), ("wrong2", "other_companies")):
        put(name, results.gain(cell, who="wrong_graph"))
    f = results.added("information")
    mix, horizon = pd.read_csv(RUNS / "composition.csv"), pd.read_csv(RUNS / "horizon.csv")
    numbers["added"] = str(sum(len(pd.read_csv(RUNS / f"{t}.csv")) for t in ("information", "tempo", "placebo", "fees", "capital", "horizons", "long", "details_transfer"))
                           + len(mix) + len(horizon[["cell", "seed"]].drop_duplicates()))
    for cell in ("no_contrarian", "no_trend"):
        m = mix[mix.cell == cell]
        put(f"{cell}/news", interval(m, m.profit_news))
        put(f"{cell}/gain", interval(m, m.profit_graph - m.profit_news))
    starts = [s for cell in ("base", "trend_5") for s in results.one_run(cell)[2]]
    numbers["horizon/first"], numbers["horizon/last"] = str(min(starts)), str(max(starts))
    contrarian = more["diffusion_1"]
    put("contrarian/at-once", interval(contrarian, contrarian.profit_contrarian))
    for name, cell in (("history-60", "history_60"), ("history-20-other", "other_history_20"), ("history-60-other", "other_history_60")):
        put(name, interval(more[cell], more[cell].profit_history - more[cell].profit_graph))
    for name, (a, b) in {"no-reports": ("no_reports", "no_reports"), "alone": ("alone", "alone_slow")}.items():
        x, y = (f[f.cell == c].set_index(["window", "seed"]).sort_index() for c in (a, b))
        if name == "alone":
            size = {**SIZE, "news": 200}
            change = {k: n * (x[f"profit_{k}"] - y[f"profit_{k}"]).mean() for k, n in size.items() if k != "wrong_graph"}
            change["market_maker"] = -sum(change.values())  # the profits of all sum to zero
            table = []
            for y, (k, v) in enumerate(sorted(change.items(), key=lambda kv: kv[1])):
                numbers[f"alone/{k}"] = pl(100 * v / change["graph"], 0, True)
                table.append({"y": y, "value": 100 * v / change["graph"], "kind": KIND.get(k, 0), "at": max(100 * v / change["graph"], 0),
                              "text": numbers[f"alone/{k}"], "name": LABEL[k]})
            pd.DataFrame(table).to_csv(DATA / "alone.csv", index=False, sep=";", float_format="%.4f")
        else:
            put(name, interval(x.reset_index(), (x.profit_graph - x.profit_no_reports).reset_index(drop=True)))
    for prefix, tail in (("", ""), ("other_", "2")):
        for cell in ("few_fee", "many_fee"):
            g = f[f.cell == prefix + cell]
            put(f"{cell}{tail}", interval(g, g.net_graph - g.net_news))
    for (market, count, share), v in results.number_or_wealth().items():
        numbers[f"capital/{market}{count}/{share}"] = str(v)
    for arm, r in results.second_loss().iterrows():
        numbers[f"second/{arm}"], numbers[f"second/{arm}/of"] = str(int(r.lost)), str(int(r.runs))
    for name, tail in (("supply50", ""), ("supply50b", "-other"), (None, "-all")):
        cases = pd.read_csv(RUNS / "opening.csv")
        cases = cases if name is None else cases[cases.graph == name]
        for part in ("night", "session"):
            mean, se = clustered(cases, part)
            numbers[f"open{tail}/{part}"] = pl(mean, 2, True)
            numbers[f"open{tail}/{part}-ci"] = f"od {pl(mean - 1.98 * se, 2)} do {pl(mean + 1.98 * se, 2)}"


def report_days() -> None:
    table = pd.read_csv(RUNS / "report_day_test.csv").set_index("evidence")
    rows = [("Graf z pozamienianymi spółkami", "Relabelled graph, mean", 2), ("Brak powiązania", "No link", 0),
            ("Dostawca ogłasza, klient milczy", "Supplier reports, customer is silent", 1),
            ("Powiązanie ukryte", "Hidden link", 1),
            ("Klient ogłasza, dostawca milczy", "Customer reports, supplier is silent", 1)]
    pd.DataFrame([{"y": y, "value": table.direction_pct[key], "kind": kind, "text": pl(table.direction_pct[key], 0) + "\\%",
                   "name": name} for y, (name, key, kind) in enumerate(rows)]).to_csv(DATA / "test.csv", index=False, sep=";", float_format="%.4f")


def example(day: str = "2025-10-21", parent: str = "GM", child: str = "APTV") -> None:
    graph, names, h, layer = _graph()
    t, p = int(np.flatnonzero(h.days == day)[0]), names.index(parent)
    estimate, actual = 100 * float(graph.meta["transfer"]) * slopes(h)[:, p] * h.own[t, p], 100 * h.own[t]
    numbers[f"{parent}/real"] = pl(actual[p], 1, True)
    for k, n in enumerate(names):
        if layer["sells"][k, p] and not h.report[t, k]:
            numbers[f"{n}/graph"], numbers[f"{n}/real"] = pl(estimate[k], 1, True), pl(actual[k], 1, True)
    time, news, knows = _known_share(graph, h, t, names.index(child))
    pd.DataFrame({"t": np.r_[-1, time], "news": np.r_[0, news], "graph": np.r_[0, knows]}).to_csv(
        DATA / "known.csv", index=False, sep=";", float_format="%.4f")


def drawing(sx: float = 0.655, sy: float = 0.49) -> None:
    """The graph as TikZ: the layout of the figure in the paper, squeezed to the height of a slide."""
    graph, names, _, layer = _graph()
    beta = {e.child: e.w_full for e in graph.edges if e.parent == "sp500"}
    pos, out, shares, spots = {}, [], [], []  # shares are drawn last, over the arrows
    for title, x0, y0, customers, suppliers in BLOCKS:
        y0 -= 0.5 * (y0 < -9)  # room for the long arcs above the last row
        out.append(f"\\node[gtitle] at ({(x0 - 0.45) * sx:.3f},{(y0 + 0.72) * sy:.3f}) {{{TITLES[title]}}};")
        pos |= {n: (x0 + 1.08 * k, y0 - 2.55) for k, n in enumerate(suppliers) if n}
        pos |= {n: (x0 + x, y0 - 0.35) for n, x in customers.items()}
    at = {n: np.array([x * sx, y * sy]) for n, (x, y) in pos.items()}
    for n, (x, y) in at.items():
        out.append(f"\\node[gnode, fill=aghgreen!{12 + 24 * beta[n]:.0f}] ({n}) at ({x:.3f},{y:.3f}) {{{n}}};")
    for i, j in np.argwhere(np.tril(layer["hidden"])):
        a, b = sorted((names[i], names[j]), key=lambda n: at[n][0])
        if pos[a][1] == pos[b][1]:
            bend = min(26, 44 / (pos[b][0] - pos[a][0]) ** 0.8)
            side, turn = ("north", "left") if layer["supplier"][i, j] else ("south", "right")  # customers above, suppliers below
            out.append(f"\\draw[gshared] ({a}.{side}) to[bend {turn}={bend:.0f}] ({b}.{side});")
    for r in graph.meta["links"]:
        a, b = at[r["customer"]], at[r["supplier"]]
        share = float(r["share_pct"]) if r["share_pct"] else None
        out.append(f"\\draw[glink, line width={0.45 + (share or 20) / 45:.2f}pt] ({r['customer']}) -- ({r['supplier']});")
        if share:
            tries = [a + s * (b - a) for s in (0.56, 0.5, 0.62, 0.45, 0.4, 0.35, 0.67)] if a[1] != b[1] else [(a + b) / 2 + [0, 0.12]]
            room = [min((np.hypot((q - o)[0], 1.7 * (q - o)[1]) for o in spots), default=9) for q in tries]
            spot = next((q for q, d in zip(tries, room) if d > 0.36), tries[int(np.argmax(room))])
            spots.append(spot)
            shares.append(f"\\node[gshare] at ({spot[0]:.3f},{spot[1]:.3f}) {{{share:.0f}\\%}};")
    block = {n for title, _, _, customers, suppliers in BLOCKS if title == "Cars" for n in (*customers, *suppliers) if n}
    kept = [line for line in out + shares if (found := set(re.findall(r"\(([A-Z-]+)(?:\.\w+)?\)", line))) and found <= block]
    texts = [s for r, s in zip([r for r in graph.meta["links"] if r["share_pct"]], shares) if r["supplier"] in block]
    (DATA / "cars.tex").write_text("\n".join(kept + texts) + "\n", encoding="utf-8")
    (DATA / "graph.tex").write_text("\n".join(out + shares) + "\n", encoding="utf-8")


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    simulations()
    details()
    after_review()
    report_days()
    example()
    drawing()
    lines = [f"\\expandafter\\def\\csname N@{key}\\endcsname{{{value}}}" for key, value in numbers.items()]
    (DATA / "numbers.tex").write_text("% Written by make_data.py\n" + "\n".join(lines) + "\n", encoding="utf-8")
    print(len(numbers), "numbers")
