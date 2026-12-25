"""Market with company news: who learns what, and when (strategy study, graph ``supply50``).

Fundamentals are real. The value of company i moves by its actual daily log return, split into a market part
(known to everybody at once) and the company's own move U_i(s). What differs between investors is when they learn
U_i(s):

- on a day when company i publishes its own quarterly results, everybody learns U_i(s) at once;
- on any other day the news diffuses gradually (Hong and Stein 1999): investors form ``diffusion`` equal groups, one
  group learns U_i(s) per session, and the order is drawn anew for every day and company, so no group is always first.

Investors that know the dependency graph receive the same news at the same times. In addition they infer the move of
a company they have not heard about from the moves of its partners they already know, after ``processing`` sessions
of analysis, and drop the estimate once the news itself reaches them. The rule (a regression on the known partners)
is estimated before 2023; whether it is right is decided by the real returns, not by the model. The control group
does the same with other knowledge about the companies (``CONTROLS``): a graph whose companies are relabelled, one
layer of the graph, all pairs of one industry, or no links at all but a history of prices. As a placebo it can also
use the true graph on what the partners did long ago (``old_graph``).

With a ``commission`` investors that expect something from a trade leave out trades that promise less than it costs.
The commission itself is charged in the accounts (``analysis.strategies``); with ``charged`` it is also taken from the
simulated wallets after every trade, and without ``thrifty`` nobody leaves out trades because of it.

A company starts at its real price of the day before the run. Two price-based rules are added to the noise traders and constant-mix funds of ``NetworkSimulation``: trend followers
(past return over ``trend_lookback``) and contrarians (minus the return over ``contrarian_lookback``).
"""

from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass, replace

import numpy as np

from marketsim.agents.strategies import OrderIntent, target_order
from marketsim.graph.api import DependencyGraph
from marketsim.graph.report50 import HALF, History, _correlation
from marketsim.graph.supply50 import layers, same_industry
from marketsim.market.api import Report
from marketsim.sim.network import NetworkSimulation

CONTROLS = {
    "wrong_graph": "the graph with relabelled companies",
    "reports": "the graph, but only what partners say on the days of their own results",
    "no_reports": "the graph, but without what partners say on the days of their own results",
    "old_graph": "the graph and the usual times, but moves the partners made ``OLD`` sessions earlier, long known to all",
    "peers": "no links; for every company as many others as the graph links to it, those with the strongest correlation",
    "disclosed": "only the links published by the suppliers",
    "hidden": "only the pairs with a common customer or supplier",
    "industry": "all pairs of one industry",
    "both": "the graph and all pairs of one industry",
    "history": "no links; covariance of all companies from the last ``history`` days before the run",
    "empty_history": "prices of the last ``history`` days, corrected as in graph_history but without the links",
    "graph_history": "the same history and the graph",
}
# Correlation of linked companies the graph stands for, and how many days of history it weighs as much as. Chosen on
# 2018-2022: covariances from the days before mid-2020, tested on the days after.
LINK_CORRELATION, GRAPH_DAYS = 0.35, 150
OLD = (20, 250)  # sessions; one number is drawn for every run


@dataclass(frozen=True)
class NewsSettings:
    wrong_graph: int = 50          # of agents.valuers_network: the control group
    control: str = "wrong_graph"   # what it knows instead, a key of ``CONTROLS``
    swap: bool = False             # the investors of the graph group and of the control group change places
    history: int = 1250             # days of prices known to the controls "history" and "graph_history"
    young: int = 0                  # companies with only ``young_history`` days of prices, drawn for every run
    young_history: int = 20         # (controls "history", "empty_history" and "graph_history")
    commission: float = 0.0         # share of the value of every trade
    thrifty: bool = True            # investors with a view leave out trades that promise less than the commission
    charged: bool = False           # the commission leaves the wallets during the run (market makers do not pay it)
    switchers: int = 0              # of agents.noise: follow the trend during sessions [switch_on, switch_off)
    switch_on: int = 0
    switch_off: int = 0
    contrarian: int = 50           # of agents.trend: contrarians
    trend_horizons: tuple = ()     # sessions trend followers look back, in turns; empty: all agents.trend_lookback
    diffusion: int = 5              # sessions until everybody knows a company's own news
    processing: float = 0.5         # sessions a graph investor needs to analyse a partner's results
    contrarian_lookback: float = 5.0
    contrarian_scale: float = 0.05
    max_weight: float = 0.10        # largest share of an investor's wealth in one company
    noise_choices: int = 10         # companies a noise trader looks at when it wakes up


def arrival(report: np.ndarray, diffusion: int, rng: np.random.Generator) -> np.ndarray:
    """(groups, days, companies): sessions until a diffusion group learns a company's own move of that day.

    Every session one group learns it. The order is random and independent between days and companies.
    """
    order = rng.random((diffusion, *report.shape)).argsort(axis=0)
    return np.where(report, 0, order)


def shrunk(own: np.ndarray) -> np.ndarray:
    """Covariance with correlations shrunk towards zero, the more the shorter the history (Schaefer, Strimmer 2005)."""
    n, sd = len(own), own.std(axis=0)
    z = (own - own.mean(axis=0)) / sd
    r, off = z.T @ z / n, ~np.eye(own.shape[1], dtype=bool)
    noise = ((z ** 2).T @ (z ** 2) / n - r ** 2) / n
    keep = 1 - min(1.0, noise[off].sum() / (r[off] ** 2).sum())
    return np.where(off, keep * r, 1.0) * np.outer(sd, sd)


def with_graph(own: np.ndarray, linked: np.ndarray) -> np.ndarray:
    """Covariance from a history and the graph, which counts as ``GRAPH_DAYS`` days on which linked companies correlate."""
    n, sd, one = len(own), own.std(axis=0), np.eye(len(linked))
    z = (own - own.mean(axis=0)) / sd
    values, vectors = np.linalg.eigh(np.where(linked, LINK_CORRELATION, one))
    prior = (vectors * np.maximum(values, 0.05)) @ vectors.T  # a valid correlation matrix again
    prior /= np.sqrt(np.outer(np.diag(prior), np.diag(prior)))
    return (z.T @ z + GRAPH_DAYS * prior) / (n + GRAPH_DAYS) * np.outer(sd, sd)


def with_young(young: np.ndarray, short: np.ndarray, long: np.ndarray) -> np.ndarray:
    """Covariance when the ``young`` companies have only the ``short`` history and the others the ``long`` one.

    How young companies depend on the others comes from the short history, everything else about the others from the
    long one (Anderson 1957). ``long`` is not read for young companies."""
    old, out = ~young, long.copy()
    depend = np.linalg.solve(short[np.ix_(old, old)], short[np.ix_(old, young)])
    out[np.ix_(old, young)] = long[np.ix_(old, old)] @ depend
    out[np.ix_(young, old)] = out[np.ix_(old, young)].T
    out[np.ix_(young, young)] = short[np.ix_(young, young)] + depend.T @ (long - short)[np.ix_(old, old)] @ depend
    return out


def graph_estimates(cov: np.ndarray, linked: np.ndarray, own: np.ndarray, lag: np.ndarray, wait: int,
                    transfer: np.ndarray, like: np.ndarray | None = None, useful: np.ndarray | None = None) -> np.ndarray:
    """(sessions, companies): what a graph investor adds for moves it has not heard about yet.

    A move of company i on day d that is still unknown in session s is replaced by its expectation given the moves of
    the partners on day d that the investor has known for at least ``wait`` sessions. ``transfer`` scales a partner's
    move (below 1 on the partner's report day). With ``like`` company i is treated as company ``like[i]``. Moves of
    partners that are not ``useful`` (sessions, companies) are left out.
    """
    sessions, n = own.shape
    like = np.arange(n) if like is None else like
    news, out = own * transfer, np.zeros((sessions, n))
    everybody = linked.sum() == n * (n - 1)  # no links to choose from: one regression a day serves all companies
    for age in range(wait, min(int(lag.max()), sessions)):  # sessions since the move
        days = sessions - age
        known, unknown = lag[:days] + wait <= age, lag[:days] > age
        if useful is not None:
            known &= useful[:days]
        if everybody:
            for d in range(days):
                j, i = np.flatnonzero(known[d]), np.flatnonzero(unknown[d])
                out[d + age, i] += news[d, j] @ np.linalg.solve(cov[np.ix_(j, j)], cov[np.ix_(j, i)])
            continue
        for i in range(n):
            j = np.flatnonzero(linked[like[i]])
            rows = np.flatnonzero(unknown[:, i] & known[:, j].any(axis=1))
            if not rows.size:
                continue
            cases, case = np.unique(known[np.ix_(rows, j)], axis=0, return_inverse=True)  # one regression per case
            weights = np.zeros((len(cases), len(j)))
            for w, use in zip(weights, cases):
                w[use] = np.linalg.solve(cov[np.ix_(j[use], j[use])], cov[like[i], j[use]])
            out[rows + age, i] += (weights[case.reshape(-1)] * news[np.ix_(rows, j)]).sum(axis=1)
    return out


def relabel(linked: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """A permutation q: company i gets the partners of company q[i], and none of them is a real partner of i."""
    near = linked | linked.T | np.eye(len(linked), dtype=bool)
    clash = near.astype(int) @ near.astype(int) > 0  # i and k share a partner, or are partners, or are the same
    q = rng.permutation(len(linked))
    while (bad := np.flatnonzero(clash[np.arange(len(q)), q])).size:
        i = rng.choice(bad)
        fits = np.flatnonzero(~clash[i, q] & ~clash[np.arange(len(q)), q[i]])
        k = rng.choice(fits) if fits.size else rng.integers(len(q))
        q[i], q[k] = q[k], q[i]
    return q


def known_values(base: np.ndarray, own: np.ndarray, lag: np.ndarray) -> np.ndarray:
    """(sessions, companies): log value known to a group whose news arrive with delays ``lag``."""
    sessions, n = own.shape
    out = np.zeros((sessions + int(lag.max()) + 1, n))
    for i in range(n):
        np.add.at(out[:, i], np.arange(sessions) + lag[:, i], own[:, i])
    return np.cumsum(base + out[:sessions], axis=0)


class NewsSimulation(NetworkSimulation):
    """``NetworkSimulation`` whose valuers follow news instead of external signals."""

    def __init__(self, config, settings, seed: int, graph: DependencyGraph, news: NewsSettings, h: History,
                 first_day: int) -> None:
        t = config.n_sessions
        days = np.arange(first_day, first_day + t)
        base, own = np.outer(h.market[days], h.beta), h.own[days]
        true = np.cumsum(base + own, axis=0)
        start = h.price[max(first_day - 1, 0)]
        nodes = {c: replace(graph.nodes[c], start_price=round(float(p), 2)) for c, p in zip(graph.companies(), start)}
        graph = DependencyGraph({**graph.nodes, **nodes}, graph.edges, graph.meta)
        reference = np.exp(true) * start * 100
        super().__init__(config, settings, seed, graph, np.ones((t, 1)), graph.externals(), reference)
        self.news, self.true_ln = news, true
        s = settings
        if not (0 <= news.wrong_graph <= s.valuers_network and 0 <= news.contrarian <= s.trend
                and 0 <= news.switchers <= s.noise):
            raise ValueError("control groups cannot be larger than the groups they are taken from")
        if news.control not in CONTROLS:
            raise ValueError(f"unknown control group {news.control!r}")
        if news.young and news.control not in ("history", "empty_history", "graph_history"):
            raise ValueError("young companies need a control that knows a history of prices")
        self.young = np.zeros(len(self.assets), dtype=bool)
        chosen = np.random.default_rng(np.random.SeedSequence([seed, 52, first_day]))
        self.young[chosen.choice(len(self.assets), news.young, replace=False)] = True
        first, second = (news.control, "graph") if news.swap else ("graph", news.control)
        self.strategy = (["news"] * s.valuers_myopic + [first] * (s.valuers_network - news.wrong_graph)
                         + [second] * news.wrong_graph + ["trend"] * (s.trend - news.contrarian)
                         + ["contrarian"] * news.contrarian + ["noise"] * (s.noise - news.switchers)
                         + ["switcher"] * news.switchers + ["constant_mix"] * s.rebalancers
                         + ["market_maker"] * len(self.population.maker_asset))
        linked = graph.company_weight_matrix("full")[1] != 0
        cov = np.cov(h.own[h.build].T)
        transfer = np.where(h.report[days], float(graph.meta["transfer"]), 1.0)
        rng = np.random.default_rng(np.random.SeedSequence([seed, 50]))
        rules = {"graph": (linked, cov, None), news.control: self._control(graph, linked, cov, h, first_day, rng)}
        self.linked = {kind: links for kind, (links, _, _) in rules.items()}
        self.back = int(np.random.default_rng(np.random.SeedSequence([seed, 53])).integers(OLD[0], OLD[1] + 1))
        past = days - self.back if news.control == "old_graph" else days
        if past[0] < 0:
            raise ValueError("not enough days before the run")
        moves = {"old_graph": (h.own[past], np.where(h.report[past], float(graph.meta["transfer"]), 1.0))}
        useful = {"reports": h.report[days], "no_reports": ~h.report[days]}.get(news.control)
        # A decision at time x in session s uses news heard in session k if x - processing >= k; within a session
        # the wait is therefore floor or ceil of ``processing``.
        self._whole = math.floor(news.processing)
        self._fraction = news.processing - self._whole
        self._known = {}
        order = np.random.default_rng(np.random.SeedSequence([seed, 51]))
        for g, lag in enumerate(arrival(h.report[days], news.diffusion, order)):
            known = known_values(base, own, lag)
            for wait in (self._whole, self._whole + 1):
                self._known["news", g, wait] = known
                for kind, (links, c, q) in rules.items():
                    seen, scale = moves.get(kind, (own, transfer))
                    self._known[kind, g, wait] = known + graph_estimates(
                        c, links, seen, lag, wait, scale, q, None if kind == "graph" else useful)
        shares = self.population.shares[: self.investors] * np.array(self.start_ticks)
        self._neutral = shares / (shares.sum(axis=1) + self.population.cash[: self.investors])[:, None]
        self.fees = np.zeros(len(self.strategy), dtype=np.int64)  # cents taken from every participant
        self._due, self._billed = np.zeros_like(self.fees), 0
        self._error = np.array([[self._ln_v0.get((a, i), 0.0) for i in range(len(self.assets))]
                                for a in range(self.investors)])

    def _control(self, graph: DependencyGraph, linked: np.ndarray, cov: np.ndarray, h: History, first_day: int,
                 rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
        """Links, covariance and relabelling used by the control group."""
        kind, names = self.news.control, graph.companies()
        if kind == "wrong_graph":
            return linked, cov, relabel(linked, rng)
        if kind in ("history", "empty_history", "graph_history"):
            past = h.own[first_day - self.news.history:first_day]
            if first_day < self.news.history:
                raise ValueError("not enough days before the run")
            everybody = ~np.eye(len(names), dtype=bool)
            links = linked if kind == "graph_history" else np.zeros_like(linked)
            def estimate(days: np.ndarray) -> np.ndarray:
                return shrunk(days) if kind == "history" else with_graph(days, links)

            c = estimate(past)
            if self.news.young:
                if kind == "history":  # one factor shrinks all correlations: fit it without the hidden days
                    c[np.ix_(~self.young, ~self.young)] = shrunk(past[:, ~self.young])
                c = with_young(self.young, estimate(past[-self.news.young_history:]), c)
            return everybody, c, None
        if kind in ("reports", "no_reports", "old_graph"):
            return linked, cov, None
        if kind == "peers":  # the rule that chose the links of the graph: the weaker correlation of two periods
            lasting = np.minimum(_correlation(h, h.days < HALF), _correlation(h, h.build & (h.days >= HALF)))
            np.fill_diagonal(lasting, -np.inf)
            return (-lasting).argsort(axis=1).argsort(axis=1) < linked.sum(axis=1)[:, None], cov, None
        layer = layers(names, graph.meta["links"])
        links = {"disclosed": layer["sells"] | layer["sells"].T, "hidden": layer["hidden"]}
        if kind in ("industry", "both"):
            industry = same_industry(names)
            links = {"industry": industry, "both": industry | linked}
        return links[kind], cov, None

    def _views(self, agent: int, price: np.ndarray, now: float) -> np.ndarray:
        """Expected relative change of every price; the only thing in which the strategies differ."""
        s, n, strategy = self.settings, self.news, self.strategy[agent]
        if strategy == "news" or strategy == "graph" or strategy in CONTROLS:
            session = self._session_of_run(now)
            wait = self._whole + (now - session < self._fraction)
            return self._error[agent] + self._known[(strategy, agent % n.diffusion, wait)][session] - np.log(price)
        back, scale, sign = ((s.trend_lookback, s.trend_scale, 1) if strategy in ("trend", "switcher")
                             else (n.contrarian_lookback, n.contrarian_scale, -1))
        if sign > 0 and n.trend_horizons:  # returns grow with the square root of time
            back = n.trend_horizons[agent % len(n.trend_horizons)]
            scale *= math.sqrt(back / s.trend_lookback)
        index = max(0, bisect_right(self._history_times, now - back) - 1)
        past = np.array([h[index] for h in self._history_prices], dtype=float)
        return sign * s.gamma / scale * np.log(price / past)

    def _target(self, agent: int, weight: np.ndarray, price: np.ndarray, now: float) -> tuple[np.ndarray, ...]:
        """Signals, target weights and which trades pay: first the share of stocks, then the choice of companies."""
        neutral, cap = self._neutral[agent], self.news.max_weight
        kind = self.strategy[agent]
        if kind == "switcher" and not self.news.switch_on <= now < self.news.switch_off:
            kind = "noise"
        if kind == "constant_mix":
            return np.zeros(len(price)), neutral.copy(), np.ones(len(price), dtype=bool)

        def tilt(signal: np.ndarray, base: np.ndarray) -> np.ndarray:
            return np.where(signal > 0, base + signal * (cap - base), base * (1 + signal))

        if kind == "noise":  # shuffles money between a few companies without any reason
            rng, signal, target = self._decision_rng[agent], np.zeros(len(price)), weight.copy()
            chosen = rng.choice(len(price), self.news.noise_choices, replace=False)
            signal[chosen] = rng.uniform(-1, 1, len(chosen))
            raw = tilt(signal[chosen], neutral[chosen])
            target[chosen] = raw * weight[chosen].sum() / raw.sum()
            return signal, target, np.ones(len(price), dtype=bool)
        view, gamma = self._views(agent, price, now), self.settings.gamma
        edge = view - view.mean()
        signal = np.clip(edge / gamma, -1, 1)
        stocks = neutral.sum() * (1 + np.clip(view.mean() / gamma, -1, 1))
        raw = tilt(signal, neutral)
        target = raw * min(stocks, 1.0) / raw.sum()
        return signal, target, np.where(target > weight, edge, -edge) >= self.news.commission

    def _wake(self, agent: int, now: float) -> None:
        """Every investor holds the same portfolio at the start and turns its signals into target weights alike."""
        kind = self.population.kinds[agent]
        if kind == "market_maker":
            return super()._wake(agent, now)
        for order_id in sorted(self._open[agent]):
            self._withdraw(agent, order_id, now, "order_cancelled")
        s = self.settings
        price = np.array([self._price(j) for j in range(len(self.assets))], dtype=float)
        portfolio = self.gateway.portfolio(agent)
        held = (np.asarray(portfolio.shares_available) + np.asarray(portfolio.shares_reserved)) * price
        wealth = portfolio.cash_available + portfolio.cash_reserved + held.sum()
        signal, target, pays = self._target(agent, held / wealth, price, now)
        band = s.rebalance_band * self._neutral[agent]
        if self.strategy[agent] != "constant_mix":  # its target is the starting weight, about 1%: any wider band stops it
            band = np.maximum(s.threshold * self.news.max_weight, band)
        gap = target * wealth - held
        trade = np.flatnonzero((np.abs(gap) > band * wealth) & (pays | (self.news.commission == 0) | (not self.news.thrifty)))
        for asset in trade[np.argsort(gap[trade], kind="stable")]:  # sales first: they pay for the purchases
            asset = int(asset)
            intent = target_order(float(gap[asset]), max(s.rho * wealth, price[asset]), int(price[asset]),
                                  self._top(asset), self.gateway.portfolio(agent), self.asset_settings[asset],
                                  self._decision_rng[agent], asset)
            own = float(signal[asset])
            self.recorder.rows["signals"].add(now, agent, asset, own, 0.0, own)
            if intent is not None:
                self._place(agent, asset, intent, now)
        self._next_wake(agent, now)

    def _place(self, agent: int, asset: int, intent: OrderIntent, now: float) -> Report:
        report = super()._place(agent, asset, intent, now)
        if self.news.charged:
            self._charge()
        return report

    def _charge(self) -> None:
        """Take the commission on the new trades from the available cash of both sides; what is missing stays due."""
        trades, gateway = self.recorder.rows["trades"].columns, self.gateway
        for k in range(self._billed, len(trades["price"])):
            fee = round(self.news.commission * trades["price"][k] * trades["qty"][k])
            for owner in (trades["taker_owner"][k], trades["maker_owner"][k]):
                if self.strategy[owner] == "market_maker":
                    continue
                self._due[owner] += fee
                paid = min(self._due[owner], gateway._cash_avail[owner])
                self._due[owner] -= paid
                self.fees[owner] += paid
                gateway._cash_avail[owner] -= paid
                gateway._cash_total -= int(paid)
        self._billed = len(trades["price"])

    def _session_of_run(self, now: float) -> int:
        return min(int(now), self.config.n_sessions - 1)
