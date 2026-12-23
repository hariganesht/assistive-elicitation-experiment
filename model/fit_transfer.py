"""fit on task 1 (single rooms), test on tasks 2 and 3 (zhi-xuan's plan)

  python3 fit_transfer.py FOLDER            (a folder of the page's .json files, e.g. from tools/fetch_pilot.py)
  -> FOLDER/transfer_report.md

1. task 1 only: fit the spread models (m1-m5) on the single-room rounds; compare them by leaving one person out.
   this gives the prior (lambda, tau), the observation noise (sigma, kappa), the kernel (c, w, d), slider noise.
2. transfer: take task 1's fitted settings and score tasks 2 and 3 without refitting anything.
   null: people observe the same way in every task: each thing on screen is one look with noise sigma^2
   (gamma = 0: no extra noise with more on screen; r = 1: a second look at the first room is as good as a new one).
3. alternatives, each scored on people left out of the fit (so extra settings must earn their keep):
   task 2 (comparisons): refit gamma and r; refit sigma, gamma and r; order only (m7) with task 1's settings;
                         order only with sigma and gamma refit
   task 3 (features):    refit sigma; refit sigma, gamma and r
each task is scored as its own sequence (the person's prior estimated from that task's own ranges), so the tasks
don't leak into each other whatever order the person did them in.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

import study1model as sm

TASK1_MODELS = ["M1", "M2", "M3", "M4", "M5"]
BASE_MODEL = "M4"          # the task 1 model carried to tasks 2 and 3 (additive kernel)
NULL = dict(gamma=0.0, r=1.0)


# ----------------------------------------------------------------------------- splitting people by task
def task_part(person, block):
    events = [e for e in person.events if e.block == block]
    return sm.Person(pid=person.pid, events=events) if events else None


def split(people):
    parts = {}
    for block in ["single", "preference", "feature"]:
        parts[block] = [x for x in (task_part(p, block) for p in people) if x is not None]
    return parts


# ----------------------------------------------------------------------------- fitting some settings, holding others
START = dict(gamma=0.3, r=0.5)   # refits start here, not at the null's edge values (gamma 0, r 1), where the optimiser stalls


def fit_some(spec, people, base, free, maxiter=150):
    """fit only the settings named in `free` (labels of spec.labels()), the rest held at `base` (Params)"""
    theta0 = sm.pack(spec, base)
    labels = spec.labels()
    idx = [labels.index(f) for f in free]
    start = sm.pack(spec, with_(base, **START))

    def full(x):
        th = theta0.copy()
        th[idx] = x
        return th

    if not idx:
        return base
    def f(x):
        try:
            v = -sm.group_loglik(spec, full(x), people)
            return v if np.isfinite(v) else 1e12
        except (OverflowError, ValueError, np.linalg.LinAlgError):
            return 1e12

    # every free setting is a log, logit or share: keep them in a sane range
    limits = {"log_sigma": (0.0, 4.6), "log_gamma": (-7.0, 2.3)}   # sigma 1-100 points, gamma at most 10
    bounds = [limits.get(f, (-8.0, 8.0)) for f in free]
    x0 = np.array([min(max(v, lo + 1e-3), hi - 1e-3) for v, (lo, hi) in zip(start[idx], bounds)])
    res = minimize(f, x0, method="L-BFGS-B", bounds=bounds, options={"maxiter": maxiter, "eps": 1e-4})
    return sm.unpack(spec, full(res.x))


def with_(p, **kw):
    d = dict(c=p.c, w=p.w.copy(), d=p.d, lam=p.lam, sigma=p.sigma, gamma=p.gamma, r=p.r,
             kappa=p.kappa, rep=p.rep, omega=p.omega, tau=p.tau)
    d.update(kw)
    return sm.Params(**d)


def score(spec, p, people):
    return np.array([sm.person_loglik(spec, p, x) for x in people])


def leave_one_out(spec, people, base, free):
    """each person scored with settings fitted on everyone else"""
    if not free:
        return score(spec, base, people)
    out = []
    for i, x in enumerate(people):
        rest = people[:i] + people[i + 1:]
        p = fit_some(spec, rest, base, free)
        out.append(sm.person_loglik(spec, p, x))
    return np.array(out)


def n_screens(people):
    return sum(len(x.events) for x in people)


# ----------------------------------------------------------------------------- the analysis
def main(folder):
    folder = Path(folder)
    # participants' files only (skips this script's own report and anything else that isn't a page file)
    files = [f for f in sorted(folder.glob("*.json")) if "events" in json.loads(f.read_text())]
    people = [sm.load_page_file(f) for f in files]
    parts = split(people)
    lines = [f"# Fit on Task 1, test on Tasks 2 and 3 ({len(people)} participants)", ""]
    lines += ["Data: " + ", ".join(f"{k}: {len(v)} people, {n_screens(v)} screens" for k, v in parts.items()), ""]

    # 1. task 1
    t1 = parts["single"]
    lines += ["## 1. Task 1 (single rooms) only", "",
              "Each model fitted on Task 1; held-out score = each person scored with settings fitted on the others.", "",
              "| Model | held-out log lik | behind best | fitted on everyone: sigma, kappa, c, w (mean), d, lambda, tau |",
              "|---|---|---|---|"]
    t1_fits, t1_held = {}, {}
    for key in TASK1_MODELS:
        spec = sm.MODELS[key]
        free = [l for l in spec.labels() if l not in ("log_gamma", "logit_r")]   # gamma, r: nothing in task 1 informs them
        base = sm.unpack(spec, sm.pack(spec, sm.DEFAULT))
        t1_fits[key] = fit_some(spec, t1, base, free)
        t1_held[key] = leave_one_out(spec, t1, base, free)
        print("task 1", key, round(t1_held[key].sum(), 1), flush=True)
    best = max(t1_held, key=lambda k: t1_held[k].sum())
    for key in TASK1_MODELS:
        p = t1_fits[key]
        lines.append(f"| {sm.MODELS[key].name} | {t1_held[key].sum():.1f} | {t1_held[key].sum() - t1_held[best].sum():.1f} | "
                     f"{p.sigma:.1f}, {p.kappa:.2f}, {p.c:.2f}, {np.mean(p.w):.2f}, {p.d:.2f}, {p.lam:.2f}, {p.tau:.1f} |")

    # 2-3. transfer
    p1 = t1_fits[BASE_MODEL]
    null = with_(p1, **NULL)
    m4, m7 = sm.MODELS["M4"], sm.MODELS["M7"]
    p1_order = sm.unpack(m7, sm.pack(m7, with_(p1, gamma=1e-3)))

    variants = {
        "preference": [
            ("Null: Task 1's settings, gamma 0, r 1", m4, null, []),
            ("Refit gamma and r", m4, null, ["log_gamma", "logit_r"]),
            ("Refit sigma, gamma and r", m4, null, ["log_sigma", "log_gamma", "logit_r"]),
            ("Order only (M7), Task 1's settings", m7, p1_order, []),
            ("Order only (M7), refit sigma and gamma", m7, p1_order, ["log_sigma", "log_gamma"]),
        ],
        "feature": [
            ("Null: Task 1's settings, gamma 0, r 1", m4, null, []),
            ("Refit sigma", m4, null, ["log_sigma"]),
            ("Refit sigma, gamma and r", m4, null, ["log_sigma", "log_gamma", "logit_r"]),
        ],
    }
    titles = {"preference": "## 2. Task 2 (comparisons) with Task 1's model",
              "feature": "## 3. Task 3 (features) with Task 1's model"}
    results = {}
    for block, vs in variants.items():
        ppl = parts[block]
        if not ppl:
            continue
        held = {}
        for name, spec, base, free in vs:
            held[name] = leave_one_out(spec, ppl, base, free)
            print(block, name, round(held[name].sum(), 1), flush=True)
        top = max(held, key=lambda k: held[k].sum())
        lines += ["", titles[block], "",
                  "Held-out log likelihood (each person scored with settings fitted on the others; the null fits nothing here).", "",
                  "| Version | held-out log lik | vs null | refitted on everyone |", "|---|---|---|---|"]
        null_sum = held[vs[0][0]].sum()
        for name, spec, base, free in vs:
            refit = ""
            if free:
                p = fit_some(spec, ppl, base, free)
                refit = ", ".join(f"{k} {v:.2f}" for k, v in [("sigma", p.sigma), ("gamma", p.gamma), ("r", p.r)]
                                  if any(k in f for f in free))
            mark = " **best**" if name == top else ""
            lines.append(f"| {name}{mark} | {held[name].sum():.1f} | {held[name].sum() - null_sum:+.1f} | {refit} |")
        results[block] = {k: v.tolist() for k, v in held.items()}

    lines += ["", "## Per person (held-out log likelihood)", "",
              "| Person | Task 1 (" + BASE_MODEL + ") | Task 2 null | Task 3 null |", "|---|---|---|---|"]
    pid_t2 = {x.pid: i for i, x in enumerate(parts["preference"])}
    pid_t3 = {x.pid: i for i, x in enumerate(parts["feature"])}
    n2 = variants["preference"][0][0]
    for i, x in enumerate(t1):
        a = results.get("preference", {}).get(n2, [])
        b = results.get("feature", {}).get(n2, [])
        v2 = f"{a[pid_t2[x.pid]]:.1f}" if x.pid in pid_t2 and a else "-"
        v3 = f"{b[pid_t3[x.pid]]:.1f}" if x.pid in pid_t3 and b else "-"
        lines.append(f"| {x.pid} | {t1_held[BASE_MODEL][i]:.1f} | {v2} | {v3} |")

    lines += ["", "## How to read this", "",
              "- Higher log likelihood is better. Differences under about 2 are not meaningful; with few people, "
              "treat everything as a first look.",
              "- Task 2: if 'refit gamma and r' clearly beats the null, comparisons are observed differently from "
              "single rooms (noise grows with more on screen, or the second look counts differently). If an order-only "
              "version wins, people take in which room is better rather than by how much.",
              "- Task 3: the refitted sigma says whether judging an option on its own is noisier (larger sigma) or "
              "clearer (smaller) than seeing a whole room in Task 1.",
              "- Task 1: the kernel row (c, w, d) says how learning spreads; M1 winning would mean it doesn't spread at all."]
    (folder / "transfer_report.md").write_text("\n".join(lines) + "\n")
    (folder / "transfer_report.json").write_text(json.dumps({"task1": {k: v.tolist() for k, v in t1_held.items()},
                                                             "task1_params": {k: v.as_dict() for k, v in t1_fits.items()},
                                                             "transfer": results}, indent=1))
    print("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1])
