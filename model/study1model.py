"""Study 1: models of how people learn their own taste in rooms (version 7, 2 Dec 2026).

Rewritten for the task page as it is on 2 Dec 2026 (4-4-4 rounds, no "pick the best", Task 3 showing the
option pictures with the initial room on screen). The maths follows model v6 (project doc
`study-1-model-v6`, notes `notes-prior-sigma`, `notes-m2-order`); differences from v6 are listed in README.md.

Everything a person does is a sequence of *events* (one per screen where something is seen):

    single      read a room -> see it -> rate 3 rooms from text that share 3, 2, 0 options with it
    base        see a room (first step of a comparison or feature round)
    preference  read 1-2 other rooms -> see them, with the first room again
    feature     read 3 versions (one feature changed) -> see the 3 options on their own, with the first room again

The person's belief about how much they like every room is a Gaussian (a Gaussian process over rooms).
Seeing gives a noisy impression; the belief is updated by Bayes' rule. The models differ in how learning
spreads between rooms (the kernel), in whether people take in amounts or only an order, and in whether
several rooms on screen blur each impression.
"""
from __future__ import annotations

import itertools
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import log_ndtr, ndtr

FEATURES = ["furniture", "lighting", "wall", "decor"]
Z = 2.0            # a range is read as the guess +- Z sd (width = 2 Z sd); assumption, see README
WIDTH_FLOOR = 1.0  # a single point is read as a range 1 point wide (the slider moves in whole points)
LOG2PI = math.log(2 * math.pi)


# ----------------------------------------------------------------------------- the models
@dataclass(frozen=True)
class ModelSpec:
    name: str
    kernel: str              # "none" (M1), "flat" (M2), "linear" (M3), "additive" (M4), "perfeature" (M5)
    order: bool = False      # M7: only the order of impressions on one screen is taken in
    gamma: bool = True       # False for M8: several rooms on screen are as clear as one

    def labels(self) -> list[str]:
        """Free settings, in the order of the unconstrained vector."""
        shares = {"none": [], "flat": [], "linear": ["lin"], "additive": ["s1", "s2"],
                  "perfeature": ["s1", "s2", "s3", "s4", "s5"]}[self.kernel]
        rest = ["log_lambda", "log_sigma"] + (["log_gamma"] if self.gamma else []) + \
               ([] if self.order else ["logit_r"]) + ["log_kappa", "log_rep", "log_omega", "log_tau"]
        return shares + rest


MODELS = {
    "M1": ModelSpec("M1 no spread", "none"),
    "M2": ModelSpec("M2 flat", "flat"),
    "M3": ModelSpec("M3 linear additive", "linear"),
    "M4": ModelSpec("M4 additive", "additive"),
    "M5": ModelSpec("M5 per-feature", "perfeature"),
    "M7": ModelSpec("M7 order only", "additive", order=True),
    "M8": ModelSpec("M8 constant noise", "additive", gamma=False),
}


@dataclass
class Params:
    c: float            # share of the prior variance common to all rooms
    w: np.ndarray       # share per feature (4), carried by the option
    d: float            # share specific to the room itself
    lam: float          # prior size = lam * (the person's average-precision variance of their text ranges)
    sigma: float        # sd of one look at one room on its own
    gamma: float        # noise grows as sigma^2 (1 + gamma (n - 1)) with n things on screen
    r: float            # a second look at the same room: noise sigma^2 / r (0 = nothing new)
    kappa: float        # surprises are kappa times the size the person's own belief expects
    rep: float          # sd of reporting a middle on the slider
    omega: float        # sd of log width of a reported range around the model's
    tau: float          # sd of room-specific expectations for rooms never rated (around the person's mean)

    def as_dict(self) -> dict:
        return {"c": self.c, **{f"w_{f}": float(x) for f, x in zip(FEATURES, self.w)}, "d": self.d,
                "lambda": self.lam, "sigma": self.sigma, "gamma": self.gamma, "r": self.r,
                "kappa": self.kappa, "rep": self.rep, "omega": self.omega, "tau": self.tau}


def _softmax(v):
    v = np.asarray(v, float)
    e = np.exp(v - v.max())
    return e / e.sum()


def unpack(spec: ModelSpec, theta) -> Params:
    th = dict(zip(spec.labels(), np.asarray(theta, float)))
    if spec.kernel == "none":
        c, w, d = 0.0, np.zeros(4), 1.0
    elif spec.kernel == "flat":
        c, w, d = 1.0, np.zeros(4), 0.0
    elif spec.kernel == "linear":           # c + 4w = 1, no room-specific part
        p = 1 / (1 + math.exp(-th["lin"]))
        c, w, d = p, np.full(4, (1 - p) / 4), 0.0
    elif spec.kernel == "additive":         # c + 4w + d = 1, equal w
        s = _softmax([0.0, th["s1"], th["s2"]])
        c, w, d = s[0], np.full(4, s[1] / 4), s[2]
    else:                                   # c + sum w_f + d = 1
        s = _softmax([0.0, th["s1"], th["s2"], th["s3"], th["s4"], th["s5"]])
        c, w, d = s[0], s[1:5].copy(), s[5]
    return Params(c=float(c), w=np.asarray(w, float), d=float(d), lam=math.exp(th["log_lambda"]),
                  sigma=math.exp(th["log_sigma"]),
                  gamma=math.exp(th["log_gamma"]) if spec.gamma else 0.0,
                  r=1 / (1 + math.exp(-th["logit_r"])) if "logit_r" in th else 0.0,
                  kappa=math.exp(th["log_kappa"]), rep=math.exp(th["log_rep"]),
                  omega=math.exp(th["log_omega"]), tau=math.exp(th["log_tau"]))


def pack(spec: ModelSpec, p: Params) -> np.ndarray:
    """Inverse of unpack (for starting points and for simulated truths)."""
    out = {}
    eps = 1e-6
    if spec.kernel == "linear":
        q = min(max(p.c / max(p.c + p.w.sum(), eps), eps), 1 - eps)
        out["lin"] = math.log(q / (1 - q))
    elif spec.kernel == "additive":
        base = max(p.c, eps)
        out["s1"] = math.log(max(p.w.sum(), eps) / base)
        out["s2"] = math.log(max(p.d, eps) / base)
    elif spec.kernel == "perfeature":            # softmax([0, s1..s5]) = (c, w1..w4, d)
        base = max(p.c, eps)
        for i in range(4):
            out[f"s{i + 1}"] = math.log(max(p.w[i], eps) / base)
        out["s5"] = math.log(max(p.d, eps) / base)
    out["log_lambda"] = math.log(p.lam)
    out["log_sigma"] = math.log(p.sigma)
    if spec.gamma:
        out["log_gamma"] = math.log(max(p.gamma, 1e-3))
    if not spec.order:
        q = min(max(p.r, 1e-3), 1 - 1e-3)
        out["logit_r"] = math.log(q / (1 - q))
    out["log_kappa"] = math.log(p.kappa)
    out["log_rep"] = math.log(p.rep)
    out["log_omega"] = math.log(p.omega)
    out["log_tau"] = math.log(p.tau)
    return np.array([out[k] for k in spec.labels()])


# ----------------------------------------------------------------------------- data
@dataclass
class Rating:
    room: str
    role: str                         # shown, neighbour, original
    before: tuple | None              # (low, high) from text, or the earlier rating for "original"
    after: tuple                      # (low, high) after this screen


@dataclass
class Event:
    kind: str                         # single, base, preference, feature
    block: str
    ratings: list[Rating]
    feature: int | None = None        # feature tasks: which feature changes (0-3)
    original: str | None = None       # comparison and feature tasks: the first room, on screen again


@dataclass
class Person:
    pid: str
    events: list[Event]
    rooms: list[str] = field(default_factory=list)   # every room that appears, in a fixed order

    def __post_init__(self):
        seen = []
        for e in self.events:
            for r in [x.room for x in e.ratings] + ([e.original] if e.original else []):
                if r not in seen:
                    seen.append(r)
        self.rooms = seen

    def text_ranges(self):
        """(middle, width) of every range given from text before seeing (the person's prior)."""
        out = []
        for e in self.events:
            for r in e.ratings:
                if r.before is not None and r.role != "original":
                    out.append(r.before)
        return out


def _rng(x):
    return None if x is None else (float(x[0]), float(x[1]))


def load_page_file(path) -> Person:
    """One participant's file as saved by study1.html (data version 6)."""
    d = json.loads(Path(path).read_text())
    events = []
    for ev in d["events"]:
        rows = [Rating(r["room"], r["role"], _rng(r.get("before")), _rng(r["after"])) for r in ev["rows"]]
        kind = ev["kind"]
        e = Event(kind=kind, block=ev.get("block", kind), ratings=rows)
        if kind == "preference":
            e.original = next(r.room for r in rows if r.role == "original")
        if kind == "feature":
            # the original is the previous base room; the changed feature is where versions differ from it
            prev = events[-1]
            assert prev.kind == "base"
            e.original = prev.ratings[0].room
            e.feature = next(i for i in range(4) if rows[0].room[i] != e.original[i])
        events.append(e)
    return Person(pid=d.get("participant", Path(path).stem), events=events)


def load_folder(folder) -> list[Person]:
    return [load_page_file(p) for p in sorted(Path(folder).glob("*.json"))]


# ----------------------------------------------------------------------------- the person's belief
def mid(x):
    return (x[0] + x[1]) / 2


def width(x):
    return max(x[1] - x[0], WIDTH_FLOOR)


class Layout:
    """Indices into the belief vector: the person's rooms, then 16 option parts g[f, v]."""

    def __init__(self, rooms: list[str]):
        self.rooms = list(rooms)
        self.idx = {r: i for i, r in enumerate(self.rooms)}
        self.nr = len(self.rooms)
        self.D = self.nr + 16
        codes = np.array([[int(ch) - 1 for ch in r] for r in self.rooms])        # nr x 4, options 0-3
        self.codes = codes
        self.same = [(codes[:, None, f] == codes[None, :, f]).astype(float) for f in range(4)]
        self.eye = np.eye(self.nr)
        # room x has option v of feature f: nr x 16
        self.has = np.zeros((self.nr, 16))
        for i in range(self.nr):
            for f in range(4):
                self.has[i, 4 * f + codes[i, f]] = 1.0

    def comp(self, f: int, v: int) -> int:
        return self.nr + 4 * f + v


def prior_cov(L: Layout, p: Params, size: float) -> np.ndarray:
    """Covariance of [U(rooms); g] before anything is seen: size * (c + sum_f w_f [same f] + d [same room])."""
    K = np.empty((L.D, L.D))
    UU = p.c + sum(p.w[f] * L.same[f] for f in range(4)) + p.d * L.eye
    wcol = np.repeat(p.w, 4)                                 # w_f for each of the 16 parts
    K[:L.nr, :L.nr] = UU
    K[:L.nr, L.nr:] = L.has * wcol
    K[L.nr:, :L.nr] = K[:L.nr, L.nr:].T
    K[L.nr:, L.nr:] = np.diag(wcol)
    return size * K


def person_prior(person: Person):
    """The person's mean and average-precision variance from their text ranges (Zhi-Xuan's baseline, 22 Oct)."""
    tr = person.text_ranges()
    mids = np.array([mid(x) for x in tr])
    sds = np.array([width(x) / (2 * Z) for x in tr])
    return float(mids.mean()), float(1 / np.mean(1 / sds ** 2))


def screen(e: Event, L: Layout, p: Params):
    """What is seen on this screen: rows of H (indices into the belief) and their noise variances."""
    if e.kind in ("single", "base"):
        shown = [e.ratings[0].room]
        return [L.idx[shown[0]]], np.array([p.sigma ** 2]), None
    if e.kind == "preference":
        alts = [r.room for r in e.ratings if r.role == "shown"]
        n = 1 + len(alts)
        v = p.sigma ** 2 * (1 + p.gamma * (n - 1))
        idx, noise = [L.idx[a] for a in alts], [v] * len(alts)
        if p.r > 1e-6:
            idx = [L.idx[e.original]] + idx
            noise = [v / p.r] + noise
        order_items = [L.idx[e.original]] + [L.idx[a] for a in alts]
        return idx, np.array(noise), order_items
    if e.kind == "feature":
        f = e.feature
        v = p.sigma ** 2 * (1 + p.gamma * 3)                 # 4 things on screen: the room and 3 option pictures
        opts = [L.comp(f, int(r.room[f]) - 1) for r in e.ratings]
        idx, noise = list(opts), [v] * 3
        if p.r > 1e-6:
            idx = [L.idx[e.original]] + idx
            noise = [v / p.r] + noise
        order_items = [L.comp(f, int(e.original[f]) - 1)] + opts
        return idx, np.array(noise), order_items
    raise ValueError(e.kind)


def _lognorm_width(w, sd_model, omega):
    """log density of a reported width given the model's sd (log width ~ N(log 2 Z sd, omega^2)), in log w."""
    zz = (math.log(w) - math.log(2 * Z * sd_model)) / omega
    return -0.5 * zz * zz - math.log(omega) - 0.5 * LOG2PI


def _mvn_logpdf(x, C):
    try:
        Lc = np.linalg.cholesky(C)
    except np.linalg.LinAlgError:
        return -1e10
    y = np.linalg.solve(Lc, x)
    return float(-0.5 * y @ y - np.log(np.diag(Lc)).sum() - 0.5 * len(x) * LOG2PI)


def _order_update(m, S, items, noise, kappa, perm):
    """Moment-matched belief after learning that the impressions of `items` came in order `perm` (best first).
    Returns the new mean, covariance and log probability of that order (sequential probit, Chu & Ghahramani).
    The person updates with their own belief; the probability of the order allows surprises kappa times bigger."""
    logp = 0.0
    for a, b in zip(perm[:-1], perm[1:]):                    # item a beat item b
        i, j = items[a], items[b]
        u = S[:, i] - S[:, j]
        s2 = u[i] - u[j] + noise[a] + noise[b]
        s = math.sqrt(max(s2, 1e-9))
        zz = (m[i] - m[j]) / s
        logp += float(log_ndtr((m[i] - m[j]) / (kappa * s)))
        lam = math.exp(-0.5 * zz * zz - 0.5 * LOG2PI - float(log_ndtr(zz)))   # phi(z) / Phi(z)
        m = m + u * (lam / s)
        S = S - np.outer(u, u) * (lam * (lam + zz) / s2)
    return m, S, logp


def person_loglik(spec: ModelSpec, p: Params, person: Person, detail: bool = False):
    """log p(this person's answers | model, settings). With detail=True also returns per-event parts.

    The person's prior: a mean M (the same for every room they have not rated) and a size (the variance of any
    room before anything is seen). Zhi-Xuan's baseline (22 Oct) reads both off the text ranges: M = the mean of
    the text middles, size = the average precision of the text widths. Used as they are, both are biased: most
    text ranges come after some rooms have been seen, so they are already shifted and narrowed by learning,
    and a wrong M shifts every unrated room by the same amount, which the model mistakes for the shared part c
    (in simulation c then fits as 0). So:
      * size: fitted from *all* the person's ranges (before and after seeing), each divided by the share of
        prior variance the learner says was left at that moment, on the log scale where width noise is
        symmetric (29 Oct: "fit the prior size from all the ranges"). lambda scales it for everyone (it absorbs
        ranges covering more or less than +- Z sd).
      * M: not estimated at all but integrated out (a flat prior per person). The log likelihood is exactly
        quadratic in M, so three passes give the parabola and the integral is closed-form.
    """
    if not hasattr(person, "_cache"):
        person._cache = (Layout(person.rooms), person_prior(person))
    L, (M0, s2bar) = person._cache
    if getattr(person, "oracle", None) is not None:        # simulation only: the true prior mean and size
        total, parts, _ = _run(spec, p, person, L, person.oracle[0], p.lam * person.oracle[1], score=True)
        return (total, parts) if detail else total
    _, _, (_, widths) = _run(spec, p, person, L, M0, p.lam * s2bar, score=False)
    logsize = float(np.mean([2 * math.log(w / (2 * Z)) - math.log(max(u, 1e-6)) for w, u in widths]))
    size1 = p.lam * math.exp(logsize)
    h = 10.0
    ys = [_run(spec, p, person, L, M0 + k * h, size1, score=True)[0] for k in (-1, 0, 1)]
    qa = (ys[0] + ys[2] - 2 * ys[1]) / (2 * h * h)           # log lik = qa (M - M0)^2 + qb (M - M0) + ys[1]
    qb = (ys[2] - ys[0]) / (2 * h)
    if qa >= -1e-12:                                          # no information about M (should not happen)
        return (ys[1], None) if detail else ys[1]
    top = ys[1] - qb * qb / (4 * qa)
    total = top + 0.5 * math.log(math.pi / -qa)
    if detail:
        Mstar = M0 - qb / (2 * qa)
        _, parts, _ = _run(spec, p, person, L, Mstar, size1, score=True)
        return total, {"parts": parts, "M": Mstar, "size": size1}
    return total


def _run(spec, p, person, L, M, size, score=True):
    """One pass of the learner over the person's screens. Returns the log likelihood, per-event parts, and for
    every text range (middle reported, expected shift from M at that time, share of prior variance left)."""
    S = prior_cov(L, p, size)
    m = np.zeros(L.D)
    m[:L.nr] = M
    reported = np.zeros(L.nr, bool)          # rooms whose current mean is a reported middle (face value)
    total, parts, texts, widths = 0.0, [], [], []
    for e in person.events:
        ll = 0.0
        # 1. ranges given from text on this screen (before anything new is seen)
        for rt in e.ratings:
            if rt.before is None or rt.role == "original":
                continue
            i = L.idx[rt.room]
            if not reported[i]:
                texts.append((mid(rt.before), m[i] - M, S[i, i] / size))
                dv = mid(rt.before) - m[i]
                var = p.tau ** 2 + p.rep ** 2
                ll += -0.5 * dv * dv / var - 0.5 * math.log(var) - 0.5 * LOG2PI
            ll += _lognorm_width(width(rt.before), math.sqrt(max(S[i, i], 1e-9)), p.omega)
            widths.append((width(rt.before), S[i, i] / size))
            m[i] = mid(rt.before)
            reported[i] = True
        # 2. what is seen, and the ratings after it
        idx, noise, order_items = screen(e, L, p)
        A = [L.idx[rt.room] for rt in e.ratings]
        y = np.array([mid(rt.after) for rt in e.ratings])
        v = np.array([2 * p.rep ** 2 if reported[a] else p.tau ** 2 + p.rep ** 2 for a in A])
        resid = y - m[A]
        if not spec.order:
            H = np.array(idx)
            C = S[np.ix_(H, H)] + np.diag(noise)
            Ci = np.linalg.inv(C)
            SAH = S[np.ix_(A, H)]
            V = p.kappa ** 2 * SAH @ Ci @ SAH.T + np.diag(v)
            ll += _mvn_logpdf(resid, V)
            G = S[:, H] @ Ci                                  # D x k
            S_new = S - G @ S[H, :]
            dhat = p.kappa ** 2 * SAH.T @ np.linalg.solve(V, resid)   # E[impression - expected | ratings]
            m = m + G @ dhat
            S = S_new
            for a, rt in zip(A, e.ratings):
                ll += _lognorm_width(width(rt.after), math.sqrt(max(S[a, a], 1e-9)), p.omega)
                widths.append((width(rt.after), S[a, a] / size))
        else:
            if order_items is None:                           # one room on screen: no order to learn
                comps = [(0.0, m, S)]
            else:
                k = len(order_items)
                onoise = [p.sigma ** 2 * (1 + p.gamma * (k - 1))] * k
                comps = [_order_update(m, S, order_items, onoise, p.kappa, perm)
                         for perm in itertools.permutations(range(k))]
                comps = [(lp, mm, SS) for mm, SS, lp in comps]
            logs, means, covs = [], [], []
            for lp, mm, SS in comps:
                lr = 0.0
                for a, rt, va in zip(A, e.ratings, v):
                    dv = mid(rt.after) - mm[a]
                    lr += -0.5 * dv * dv / va - 0.5 * math.log(va) - 0.5 * LOG2PI
                    lr += _lognorm_width(width(rt.after), math.sqrt(max(SS[a, a], 1e-9)), p.omega)
                logs.append(lp + lr)
                means.append(mm)
                covs.append(SS)
            logs = np.array(logs)
            top = logs.max()
            ll += float(top + math.log(np.exp(logs - top).sum()))
            wts = np.exp(logs - top)
            wts /= wts.sum()
            m = sum(wt * mm for wt, mm in zip(wts, means))
            S = sum(wt * (SS + np.outer(mm - m, mm - m)) for wt, mm, SS in zip(wts, means, covs))
            for a, rt in zip(A, e.ratings):
                widths.append((width(rt.after), S[a, a] / size))
        for a, rt in zip(A, e.ratings):                       # the reported middles, taken at face value
            m[a] = mid(rt.after)
            reported[a] = True
        total += ll
        parts.append(ll)
    return total, parts, (texts, widths)


def group_loglik(spec, theta, people):
    p = unpack(spec, theta)
    return sum(person_loglik(spec, p, x) for x in people)


# ----------------------------------------------------------------------------- fitting
DEFAULT = Params(c=0.15, w=np.full(4, 0.1), d=0.45, lam=1.0, sigma=6.0, gamma=0.5, r=0.5, kappa=1.0,
                 rep=3.0, omega=0.3, tau=8.0)


def fit(spec: ModelSpec, people, starts=None, maxiter=200):
    """Maximum likelihood of one set of settings shared by everyone. L-BFGS from a few starting points."""
    if starts is None:
        starts = [pack(spec, DEFAULT),
                  pack(spec, Params(c=0.3, w=np.full(4, 0.05), d=0.5, lam=1.5, sigma=4.0, gamma=0.2, r=0.3,
                                    kappa=1.0, rep=2.0, omega=0.4, tau=10.0))]
    f = lambda th: -group_loglik(spec, th, people)
    best = None
    for x0 in starts:
        try:
            res = minimize(f, x0, method="L-BFGS-B", options={"maxiter": maxiter, "eps": 1e-4})
        except Exception:
            continue
        if best is None or res.fun < best.fun:
            best = res
    return {"model": spec.name, "theta": best.x, "params": unpack(spec, best.x).as_dict(),
            "loglik": -float(best.fun), "n_params": len(best.x), "converged": bool(best.success)}


def cross_validate(spec, people, folds=5, seed=0):
    """Held-out log likelihood of each person, from a fit that never saw them (k-fold by person)."""
    rng = np.random.default_rng(seed)
    order = rng.permutation(len(people))
    groups = np.array_split(order, folds)
    held = np.zeros(len(people))
    for g in groups:
        train = [people[i] for i in order if i not in set(g)]
        res = fit(spec, train)
        p = unpack(spec, res["theta"])
        for i in g:
            held[i] = person_loglik(spec, p, people[i])
    return held


def compare(held: dict):
    """Rank models by summed held-out log likelihood; margin and paired standard error against the best;
    the simplest model within one standard error of the best is picked (one-standard-error rule)."""
    names = list(held)
    tot = {k: float(np.sum(v)) for k, v in held.items()}
    best = max(tot, key=tot.get)
    rows = []
    for k in names:
        diff = np.asarray(held[k]) - np.asarray(held[best])
        se = float(np.std(diff, ddof=1) * math.sqrt(len(diff))) if len(diff) > 1 else float("nan")
        rows.append({"model": k, "heldout": tot[k], "behind_best": float(diff.sum()), "se": se})
    simplicity = ["M1", "M2", "M3", "M8", "M4", "M5", "M7"]   # fewest settings first (M7 is not nested)
    within = [r["model"] for r in rows if r["model"] != "M7" and -r["behind_best"] <= (r["se"] if r["se"] == r["se"] else 0)]
    pick = best if best == "M7" else min(within or [best], key=lambda k: simplicity.index(k) if k in simplicity else 99)
    return rows, best, pick


# ----------------------------------------------------------------------------- the task, for simulation
SINGLE_ROOMS = ["1234", "2311", "4122", "3443"]
PREF_ROOMS = ["4232", "3313", "1141", "2424"]
FEATURE_ROOMS = ["1223", "2431", "3312", "4144", "1442", "2214", "3133", "4321"]
PREF_ALTERNATIVES = [1, 1, 2, 2]
SIMILAR = [3, 2, 0]


def change(code, feats, step):
    return "".join(str(((int(d) - 1 + step) % 4) + 1) if f in feats else d for f, d in enumerate(code))


def n_shared(a, b):
    return sum(x == y for x, y in zip(a, b))


def design(rng):
    """The rounds one participant gets, in the page's order (blocks fixed: single, comparison, feature)."""
    rounds = []
    for t in rng.permutation(4):
        code = SINGLE_ROOMS[t]
        f = t % 4
        g = lambda k: (f + k) % 4
        cand = [change(code, [f], 1), change(code, [g(1), g(2)], 2), change(code, [f, g(1), g(2)], 3),
                change(code, [0, 1, 2, 3], 2)]
        neigh = [n for n in cand if n_shared(n, code) in SIMILAR]
        rounds.append(("single", code, [neigh[i] for i in rng.permutation(len(neigh))]))
    for t in rng.permutation(4):
        code = PREF_ROOMS[t]
        f = t % 4
        g = lambda k: (f + k) % 4
        alts = [change(code, [f, g(1)], 1), change(code, [g(2), g(3)], 1)][:PREF_ALTERNATIVES[t]]
        rounds.append(("preference", code, alts))
    s = int(rng.integers(2))
    for t in rng.permutation(4):
        code = FEATURE_ROOMS[4 * s + t]
        f = t
        variants = [code[:f] + str(v) + code[f + 1:] for v in range(1, 5) if str(v) != code[f]]
        rounds.append(("feature", code, [variants[i] for i in rng.permutation(3)]))
    return rounds


def _report(rng, mu, sd, p):
    """A range on the slider: middle with noise, width 2 Z sd with log-normal noise; whole points, -50..50."""
    mm = mu + rng.normal(0, p.rep)
    w = 2 * Z * sd * math.exp(rng.normal(0, p.omega))
    lo, hi = round(mm - w / 2), round(mm + w / 2)
    lo, hi = max(-50, min(50, lo)), max(-50, min(50, hi))
    return (float(min(lo, hi)), float(max(lo, hi)))


def simulate_person(spec: ModelSpec, p: Params, rng, pid="sim", mean_sd=10.0, prior_sd=12.0, prior_sd_spread=0.2):
    """One simulated participant doing the current task, learning as `spec` says, with settings `p`.
    The person's prior: mean M (varies across people) + a room-specific expectation h (sd tau); prior size
    prior_sd^2 (varies across people); true liking drawn from their own prior (calibrated)."""
    rounds = design(rng)
    rooms = []
    for kind, code, others in rounds:
        for r in [code] + others:
            if r not in rooms:
                rooms.append(r)
    L = Layout(rooms)
    M = rng.normal(5.0, mean_sd)
    size = (prior_sd * math.exp(rng.normal(0, prior_sd_spread))) ** 2
    S = prior_cov(L, p, size)
    m = np.zeros(L.D)
    m[:L.nr] = M + rng.normal(0, p.tau, L.nr)
    X = rng.multivariate_normal(m, S + 1e-9 * np.eye(L.D))           # the true liking (and option parts)
    events = []

    def see(idx, noise, order_items, k_on_screen):
        nonlocal m, S
        if not spec.order:
            H = np.array(idx)
            o = X[H] + rng.normal(0, np.sqrt(noise))
            C = S[np.ix_(H, H)] + np.diag(noise)
            G = S[:, H] @ np.linalg.inv(C)
            m = m + G @ (o - m[H])
            S = S - G @ S[H, :]
        elif order_items is not None:
            on = [p.sigma ** 2 * (1 + p.gamma * (k_on_screen - 1))] * len(order_items)
            o = X[order_items] + rng.normal(0, np.sqrt(on))
            perm = list(np.argsort(-o))
            m, S, _ = _order_update(m, S, order_items, on, 1.0, perm)

    def rate(room):
        i = L.idx[room]
        return _report(rng, m[i], math.sqrt(max(S[i, i], 1e-9)), p)

    for kind, code, others in rounds:
        if kind == "single":
            before = rate(code)
            e = Event("single", "single", [])
            idx, noise, oi = screen(Event("single", "single", [Rating(code, "shown", None, (0, 0))]), L, p)
            see(idx, noise, oi, 1)
            e.ratings = [Rating(code, "shown", before, rate(code))] + [Rating(n, "neighbour", None, rate(n)) for n in others]
            events.append(e)
            continue
        base = Event("base", kind, [Rating(code, "shown", None, (0, 0))])
        idx, noise, oi = screen(base, L, p)
        see(idx, noise, oi, 1)
        first = rate(code)
        base.ratings[0].after = first
        events.append(base)
        if kind == "preference":
            befores = [rate(a) for a in others]
            e = Event("preference", kind, [Rating(code, "original", first, (0, 0))] +
                      [Rating(a, "shown", b, (0, 0)) for a, b in zip(others, befores)], original=code)
            idx, noise, oi = screen(e, L, p)
            see(idx, noise, oi, 1 + len(others))
            for rt in e.ratings:
                rt.after = rate(rt.room)
            events.append(e)
        else:
            f = next(i for i in range(4) if others[0][i] != code[i])
            befores = [rate(v) for v in others]
            e = Event("feature", kind, [Rating(v, "shown", b, (0, 0)) for v, b in zip(others, befores)],
                      feature=f, original=code)
            idx, noise, oi = screen(e, L, p)
            see(idx, noise, oi, 4)
            for rt in e.ratings:
                rt.after = rate(rt.room)
            events.append(e)
    person = Person(pid=pid, events=events)
    person.true_prior = (M, size)
    return person


def simulate_group(spec, p, n, seed=0, **kw):
    rng = np.random.default_rng(seed)
    return [simulate_person(spec, p, rng, pid=f"sim{i}", **kw) for i in range(n)]


# ----------------------------------------------------------------------------- checks on data
def checks(people) -> dict:
    """Summaries of the data that the models disagree about, and that say whether the task works at all."""
    shrink, widen, moves_seen, abs_moves = [], [], [], []
    spread = {3: ([], []), 2: ([], []), 0: ([], [])}          # (seen room's move, neighbour - person mean)
    pref_orig, pref_alt = [], []
    surprise_widen = []
    for x in people:
        M, _ = person_prior(x)
        for e in x.events:
            for rt in e.ratings:
                if rt.before is not None:
                    dw = width(rt.after) - width(rt.before)
                    shrink.append(dw < 0)
                    widen.append(dw > 0)
                    mv = mid(rt.after) - mid(rt.before)
                    abs_moves.append(abs(mv))
                    surprise_widen.append((abs(mv), dw > 0))
            if e.kind == "single":
                seen = e.ratings[0]
                mv = mid(seen.after) - mid(seen.before)
                moves_seen.append(mv)
                for rt in e.ratings[1:]:      # against the seen room's text rating: the person's level then
                    k = n_shared(rt.room, seen.room)
                    if k in spread:
                        spread[k][0].append(mv)
                        spread[k][1].append(mid(rt.after) - mid(seen.before))
            if e.kind == "preference":
                o = next(r for r in e.ratings if r.role == "original")
                om = mid(o.after) - mid(o.before)
                for r in e.ratings:
                    if r.role == "shown":
                        pref_orig.append(om)
                        pref_alt.append(mid(r.after) - mid(r.before))

    def slope(a, b):
        a, b = np.asarray(a), np.asarray(b)
        return float(np.polyfit(a, b, 1)[0]) if len(a) > 2 and a.std() > 0 else float("nan")

    sw = np.array(surprise_widen, float) if surprise_widen else np.zeros((0, 2))
    return {
        "ranges_narrower_after_seeing": float(np.mean(shrink)) if shrink else float("nan"),
        "ranges_wider_after_seeing": float(np.mean(widen)) if widen else float("nan"),
        "mean_abs_move": float(np.mean(abs_moves)) if abs_moves else float("nan"),
        "spread_slope_shares_3": slope(*spread[3]),
        "spread_slope_shares_2": slope(*spread[2]),
        "spread_slope_shares_0": slope(*spread[0]),
        "comparison_corr_original_vs_others": float(np.corrcoef(pref_orig, pref_alt)[0, 1]) if len(pref_orig) > 2 else float("nan"),
        "widening_vs_surprise_corr": float(np.corrcoef(sw[:, 0], sw[:, 1])[0, 1]) if len(sw) > 2 and sw[:, 1].std() > 0 else float("nan"),
    }


def save_page_file(person: Person, path):
    """Write a (simulated) person in the page's data format, so they can go through load_page_file. Only the
    parts the model reads are filled in."""
    events = []
    for k, e in enumerate(person.events):
        rows = [{"room": r.room, "role": r.role, "shared": n_shared(r.room, e.ratings[0].room),
                 "read": r.role != "original", "before": list(r.before) if r.before else None, "after": list(r.after)}
                for r in e.ratings]
        n = {"single": 1, "base": 1, "feature": 4}.get(e.kind, len(e.ratings))
        events.append({"event": k + 1, "block": e.block, "kind": e.kind, "rows": rows, "picked": None, "onScreen": n})
    Path(path).write_text(json.dumps({"study": "study1", "version": 6, "participant": person.pid, "events": events}))
