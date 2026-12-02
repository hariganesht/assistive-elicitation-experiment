"""Model recovery on simulated people: can the current task tell the models apart, and do the settings come back?

For each true model: simulate N people doing the current task, fit every model by cross-validation by person
(k folds), and record each person's held-out log likelihood; also fit the true model on everyone and compare
its settings with the truth. Results are saved after every fit to results/recovery.json, so a stopped run
can be continued. Then:  python3 run_recovery.py --report   writes results/recovery.md

Usage:  python3 run_recovery.py [--people 40] [--folds 3] [--workers 2] [--truths M1,M2,M4,M5,M7,M8]
"""
import argparse
import json
import math
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

import study1model as sm

OUT = Path(__file__).parent / "results"
FITTED = ["M1", "M2", "M3", "M4", "M5", "M7", "M8"]

BASE = dict(lam=1.0, sigma=5.8, gamma=0.5, r=0.5, kappa=1.0, rep=3.0, omega=0.3, tau=8.0)
TRUTHS = {
    "M1": sm.Params(c=0.0, w=np.zeros(4), d=1.0, **BASE),
    "M2": sm.Params(c=1.0, w=np.zeros(4), d=0.0, **BASE),
    "M3": sm.Params(c=0.3, w=np.full(4, 0.175), d=0.0, **BASE),
    "M4": sm.Params(c=0.2, w=np.full(4, 0.08), d=0.48, **BASE),
    "M5": sm.Params(c=0.15, w=np.array([0.2, 0.1, 0.08, 0.04]), d=0.43, **BASE),
    "M7": sm.Params(c=0.2, w=np.full(4, 0.08), d=0.48, **BASE),
    "M8": sm.Params(c=0.2, w=np.full(4, 0.08), d=0.48, **{**BASE, "gamma": 0.0}),
}


def people_for(truth, n, seed):
    return sm.simulate_group(sm.MODELS[truth], TRUTHS[truth], n, seed=seed)


def job(args):
    truth, model, fold, n, folds, seed = args
    people = people_for(truth, n, seed)
    spec = sm.MODELS[model]
    t0 = time.time()
    if fold == "all":
        res = sm.fit(spec, people, starts=[sm.pack(spec, sm.DEFAULT)])
        return {"truth": truth, "model": model, "fold": "all", "params": res["params"], "loglik": res["loglik"],
                "seconds": round(time.time() - t0)}
    order = np.random.default_rng(seed + 1).permutation(n)
    test = set(np.array_split(order, folds)[fold].tolist())
    train = [people[i] for i in range(n) if i not in test]
    res = sm.fit(spec, train, starts=[sm.pack(spec, sm.DEFAULT)])
    p = sm.unpack(spec, res["theta"])
    held = {int(i): sm.person_loglik(spec, p, people[i]) for i in sorted(test)}
    return {"truth": truth, "model": model, "fold": fold, "heldout": held, "seconds": round(time.time() - t0)}


def run(args):
    OUT.mkdir(exist_ok=True)
    path = OUT / "recovery.json"
    done = json.loads(path.read_text()) if path.exists() else []
    key = lambda r: (r["truth"], r["model"], str(r["fold"]))
    have = {key(r) for r in done}
    jobs = []
    for t_i, truth in enumerate(args.truths.split(",")):
        seed = 1000 + 17 * t_i
        jobs.append((truth, truth, "all", args.people, args.folds, seed))
        for model in FITTED:
            for fold in range(args.folds):
                jobs.append((truth, model, fold, args.people, args.folds, seed))
    jobs = [j for j in jobs if (j[0], j[1], str(j[2])) not in have]
    jobs.sort(key=lambda j: j[1] == "M7")          # the slow order-only fits last
    print(f"{len(jobs)} fits to do", flush=True)
    with ProcessPoolExecutor(args.workers) as ex:
        for r in ex.map(job, jobs):
            done.append(r)
            path.write_text(json.dumps(done, indent=1))
            print(r["truth"], r["model"], r["fold"], f"{r['seconds']} s", flush=True)
    report()


def report():
    done = json.loads((OUT / "recovery.json").read_text())
    have = {(r["truth"], r["model"]) for r in done if r["fold"] != "all"}
    fitted = [m for m in FITTED if all((t, m) in have for t in TRUTHS)]   # models with results everywhere
    missing = [m for m in FITTED if m not in fitted]
    truths = [t for t in TRUTHS if t in fitted]       # a column is only meaningful if its true model is a row
    lines = ["# Model recovery on simulated people (cross-validation by person)", "",
             "Each column: data made with that model. Each row: a fitted model's summed held-out log likelihood,",
             "behind the best for that column (paired standard error over people in brackets). **best** = highest;",
             "✓ = the model picked by the one-standard-error rule (the simplest model within one standard error of",
             "the best). Complete columns only.", ""]
    header = "| Fitted \\ made with | " + " | ".join(truths) + " |"
    lines += [header, "|---" * (len(truths) + 1) + "|"]
    table, picks = {}, {}
    for t in truths:
        held = {}
        for m in fitted:
            parts = {}
            for r in done:
                if r["truth"] == t and r["model"] == m and r["fold"] != "all":
                    parts.update({int(k): v for k, v in r["heldout"].items()})
            if parts:
                held[m] = [parts[i] for i in sorted(parts)]
        n = max((len(v) for v in held.values()), default=0)
        held = {m: v for m, v in held.items() if len(v) == n and n > 0}
        if len(held) == len(fitted):
            rows, best, pick = sm.compare(held)
            table[t] = {r["model"]: r for r in rows}
            picks[t] = (best, pick)
    for m in fitted:
        cells = []
        for t in truths:
            if t not in table:
                cells.append("…")
                continue
            r = table[t][m]
            best, pick = picks[t]
            mark = " ✓" if m == pick else ""
            cells.append(("**best**" if m == best else f"{r['behind_best']:.1f} ({r['se']:.1f})") + mark)
        lines.append(f"| {sm.MODELS[m].name} | " + " | ".join(cells) + " |")
    right = sum(1 for t, (b, p) in picks.items() if p == t)
    lines += ["", f"Right model picked: {right} of {len(picks)} complete columns."]
    if missing:
        lines += ["", f"Not yet fitted everywhere, so left out of this table (rows and columns): {', '.join(missing)}."]
    lines += ["",
              "## Settings of the true model, fitted to everyone (truth in brackets)", "",
              "| Made with | c | w (furniture, lighting, walls, decor) | d | λ | σ | γ | r | κ | rep | ω | τ |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in done:
        if r["fold"] != "all":
            continue
        p, tr = r["params"], TRUTHS[r["truth"]].as_dict()
        f = lambda k: f"{p[k]:.2f} ({tr[k]:.2f})"
        w = ", ".join(f"{p['w_' + x]:.2f}" for x in sm.FEATURES) + " (" + ", ".join(f"{tr['w_' + x]:.2f}" for x in sm.FEATURES) + ")"
        lines.append(f"| {r['truth']} | {f('c')} | {w} | {f('d')} | {p['lambda']:.2f} | {f('sigma')} | {f('gamma')} | "
                     f"{f('r')} | {f('kappa')} | {f('rep')} | {f('omega')} | {f('tau')} |")
    lines += ["", "λ has no true value: it rescales each person's prior size estimated from their ranges.",
              "In M7 (order only) r is not a setting, and σ, γ are only weakly determined."]
    (OUT / "recovery.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--people", type=int, default=40)
    ap.add_argument("--folds", type=int, default=3)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--truths", default="M1,M2,M3,M4,M5,M7,M8")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    report() if a.report else run(a)
