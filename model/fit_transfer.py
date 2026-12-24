import argparse
import json
import math
from pathlib import Path

import numpy as np
from scipy import stats
from scipy.optimize import minimize

import study1model as sm

TASK1_MODELS = ["M1", "M2", "M3", "M4", "M5"]
BASE_MODEL = "M4"
OBSERVATION = ("log_gamma", "logit_r")
LIMITS = {"log_sigma": (0.0, math.log(100)), "log_gamma": (-7.0, math.log(10)), "log_rep": (-3.0, 3.5),
          "log_kappa": (-1.0, 3.0), "log_tau": (0.0, 4.0), "log_omega": (-3.0, 1.0), "log_lambda": (-2.0, 2.0)}
TASK1_STARTS = [dict(), dict(sigma=15.0, rep=10.0, tau=16.0), dict(sigma=8.0, rep=5.0, tau=18.0, kappa=4.0)]
TRANSFER_STARTS = [dict(sigma=6.0, gamma=0.3, r=0.5), dict(sigma=20.0, gamma=0.05, r=0.9),
                   dict(sigma=6.0, gamma=3.0, r=0.1)]


def split(people):
    parts = {}
    for block in ["single", "preference", "feature"]:
        parts[block] = []
        for p in people:
            events = [e for e in p.events if e.block == block]
            if events:
                parts[block].append(sm.Person(pid=p.pid, events=events))
    return parts


def with_(p, **kw):
    d = dict(c=p.c, w=p.w.copy(), d=p.d, lam=p.lam, sigma=p.sigma, gamma=p.gamma, r=p.r,
             kappa=p.kappa, rep=p.rep, omega=p.omega, tau=p.tau)
    d.update(kw)
    return sm.Params(**d)


def fit_some(spec, people, base, free, starts):
    if not free:
        return base
    labels = spec.labels()
    idx = [labels.index(f) for f in free]
    bounds = [LIMITS.get(f, (-6.0, 6.0)) for f in free]
    fixed = sm.pack(spec, base)

    def full(x):
        theta = fixed.copy()
        theta[idx] = x
        return theta

    def loss(x):
        try:
            v = -sm.group_loglik(spec, full(x), people)
            return v if np.isfinite(v) else 1e12
        except (OverflowError, ValueError, np.linalg.LinAlgError):
            return 1e12

    best = None
    for s in starts:
        x0 = sm.pack(spec, with_(base, **s))[idx]
        x0 = [min(max(v, lo + 1e-3), hi - 1e-3) for v, (lo, hi) in zip(x0, bounds)]
        res = minimize(loss, x0, method="L-BFGS-B", bounds=bounds, options={"maxiter": 200, "eps": 1e-4})
        if best is None or res.fun < best.fun:
            best = res
    return sm.unpack(spec, full(best.x))


def leave_one_out(spec, people, base, free, starts):
    out = []
    for i, x in enumerate(people):
        p = fit_some(spec, people[:i] + people[i + 1:], base, free, starts)
        out.append(sm.person_loglik(spec, p, x))
    return np.array(out)


def difference(a, b):
    """Summed difference over people, its standard error, and a 95% t interval."""
    d = np.asarray(a) - np.asarray(b)
    n = len(d)
    se = d.std(ddof=1) * math.sqrt(n)
    half = stats.t.ppf(0.975, n - 1) * se
    return dict(diff=float(d.sum()), se=float(se), low=float(d.sum() - half), high=float(d.sum() + half),
                better=int((d > 0).sum()), n=n)


def show(g):
    return f"{g['diff']:+.1f} | {g['se']:.1f} | [{g['low']:.1f}, {g['high']:.1f}] | {g['better']}/{g['n']}"


def rerating_noise(people):
    """Slider noise if nothing is learned between the two ratings of the first room in Task 2 (an upper limit)."""
    moves = [sm.mid(r.after) - sm.mid(r.before) for p in people for e in p.events for r in e.ratings
             if r.role == "original"]
    return math.sqrt(np.mean(np.square(moves)) / 2)


def analyse(people, noise):
    """noise = "kappa1": kappa fixed at 1, slider noise fitted.  "rerating": slider noise fixed, kappa fitted."""
    parts = split(people)
    if noise == "kappa1":
        start, held_fixed = with_(sm.DEFAULT, kappa=1.0), ("log_kappa",)
    else:
        start, held_fixed = with_(sm.DEFAULT, rep=rerating_noise(people), kappa=3.0), ("log_rep",)
    starts1 = [{k: v for k, v in s.items() if f"log_{k}" not in held_fixed} for s in TASK1_STARTS]
    t1 = parts["single"]
    out = {"task1": {}, "task1_params": {}, "transfer": {}, "refits": {}}

    for key in TASK1_MODELS:
        spec = sm.MODELS[key]
        free = [l for l in spec.labels() if l not in OBSERVATION + held_fixed]
        base = sm.unpack(spec, sm.pack(spec, start))
        p = fit_some(spec, t1, base, free, starts1)
        out["task1_params"][key] = p.as_dict()
        out["task1"][key] = leave_one_out(spec, t1, base, free, starts1).tolist()
        if key == BASE_MODEL:
            fitted = p
    m4, m7 = sm.MODELS["M4"], sm.MODELS["M7"]
    blind = with_(start, sigma=1000.0)
    free = [l for l in m4.labels() if l not in OBSERVATION + held_fixed + ("log_sigma", "s1", "s2")]
    starts0 = [{k: v for k, v in s.items() if k != "sigma"} for s in starts1]
    out["task1"]["nothing"] = leave_one_out(m4, t1, blind, free, starts0).tolist()

    null = with_(fitted, gamma=0.0, r=1.0)
    order = sm.unpack(m7, sm.pack(m7, with_(fitted, gamma=1e-3)))
    versions = {"unchanged": (m4, null, []), "nothing": (m4, with_(null, sigma=1000.0), []),
                "sigma": (m4, null, ["log_sigma"]), "gamma, r": (m4, null, ["log_gamma", "logit_r"]),
                "sigma, gamma, r": (m4, null, ["log_sigma", "log_gamma", "logit_r"])}
    ordinal = {"ordinal": (m7, order, []), "ordinal: sigma, gamma": (m7, order, ["log_sigma", "log_gamma"])}
    for block, vs in {"preference": {**versions, **ordinal}, "feature": versions}.items():
        out["transfer"][block], out["refits"][block] = {}, {}
        for name, (spec, base, free) in vs.items():
            p = fit_some(spec, parts[block], base, free, TRANSFER_STARTS)
            out["transfer"][block][name] = leave_one_out(spec, parts[block], base, free, TRANSFER_STARTS).tolist()
            out["refits"][block][name] = dict(sigma=p.sigma, gamma=p.gamma, r=p.r)
            print(noise, block, name, round(sum(out["transfer"][block][name]), 1), flush=True)
    return out


def report(out, noise):
    lines = [f"# Fit on Task 1, test on Tasks 2 and 3 ({noise})", "",
             "Held-out log likelihood: each person scored with settings fitted on the others.", "",
             "## Task 1", "", "| Learner | log lik | vs no spread | SE | 95% interval | better for |",
             "|---|---|---|---|---|---|"]
    for k, v in out["task1"].items():
        gap = show(difference(v, out["task1"]["M1"])) if k != "M1" else " | | | "
        lines.append(f"| {k} | {sum(v):.1f} | {gap} |")
    p = out["task1_params"][BASE_MODEL]
    lines += ["", f"{BASE_MODEL} fitted to everyone: " + ", ".join(f"{k} {v:.2f}" for k, v in p.items()
                                                                if k not in ("gamma", "r"))]
    for block, title in [("preference", "Task 2"), ("feature", "Task 3")]:
        res = out["transfer"][block]
        for ref in ["unchanged", "nothing"]:
            lines += ["", f"## {title}, against '{ref}'", "",
                      "| Version | log lik | difference | SE | 95% interval | better for | sigma, gamma, r |",
                      "|---|---|---|---|---|---|---|"]
            for name, v in res.items():
                s = out["refits"][block][name]
                gap = show(difference(v, res[ref])) if name != ref else " | | | "
                lines.append(f"| {name} | {sum(v):.1f} | {gap} | {s['sigma']:.1f}, {s['gamma']:.2f}, {s['r']:.2f} |")
    g = difference(out["transfer"]["preference"]["ordinal"], out["transfer"]["preference"]["sigma, gamma, r"])
    lines += ["", f"Task 2, ordinal against 'sigma, gamma, r': | {show(g)} |"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--noise", choices=["kappa1", "rerating"], default="kappa1")
    ap.add_argument("--without", default="", help="leave out files whose name contains this")
    a = ap.parse_args()
    folder = Path(a.folder)
    files = [f for f in sorted(folder.glob("*.json")) if "events" in json.loads(f.read_text())]
    people = [sm.load_page_file(f) for f in files if not (a.without and a.without in f.name)]
    out = analyse(people, a.noise)
    name = f"transfer_{a.noise}" + ("_subset" if a.without else "")
    (folder / f"{name}.json").write_text(json.dumps(out, indent=1))
    (folder / f"{name}.md").write_text(report(out, a.noise))
    print(report(out, a.noise))
