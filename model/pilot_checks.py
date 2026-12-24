"""Pilot numbers that need no transfer fits: how far ratings moved, whether slider noise can explain it,
and which ratings Task 1's model gets wrong in Tasks 2 and 3.
Run after fit_transfer.py (both --noise settings):  python3 pilot_checks.py FOLDER
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

import fit_transfer as ft
import study1model as sm

M4 = sm.MODELS["M4"]


def pairs(people, kind, role):
    return [(r.before, r.after) for p in people for e in p.events if e.kind == kind
            for r in e.ratings if r.role == role]


def moves(x):
    return np.array([sm.mid(a) - sm.mid(b) for b, a in x])


def rms(v):
    return float(np.sqrt(np.mean(np.square(v))))


def narrowing(people, kind, role):
    """Ratio of widths, after / before: mean over people of the mean log ratio, with a 95% t interval."""
    v = np.array([np.mean([math.log(sm.width(a) / sm.width(b)) for b, a in pairs([p], kind, role)]) for p in people])
    half = ft.stats.t.ppf(0.975, len(v) - 1) * v.std(ddof=1) / math.sqrt(len(v))
    return np.exp([v.mean(), v.mean() - half, v.mean() + half]).round(2)


def params(d, **kw):
    p = sm.Params(c=d["c"], w=np.array([d[f"w_{f}"] for f in sm.FEATURES]), d=d["d"], lam=d["lambda"],
                  sigma=d["sigma"], gamma=0.0, r=1.0, kappa=d["kappa"], rep=d["rep"], omega=d["omega"], tau=d["tau"])
    return ft.with_(p, **kw)


def width_scores(p, person):
    """For each range, in the model's order: its label, its log density, and log(reported / predicted width)."""
    log, keep = [], sm._lognorm_width

    def spy(w, sd, omega):
        v = keep(w, sd, omega)
        log.append((v, math.log(w / (2 * sm.Z * sd))))
        return v

    sm._lognorm_width = spy
    try:
        sm.person_loglik(M4, p, person)
    finally:
        sm._lognorm_width = keep
    labels = []
    for e in person.events:
        labels += [("text", e.kind, r.role) for r in e.ratings if r.before is not None and r.role != "original"]
        labels += [("seen", e.kind, r.role) for r in e.ratings]
    return list(zip(labels, log[-len(labels):]))


folder = Path(sys.argv[1])
files = [f for f in sorted(folder.glob("*.json")) if "events" in json.loads(f.read_text())]
people = [sm.load_page_file(f) for f in files]
fits = {k: json.loads((folder / f"transfer_{k}.json").read_text())["task1_params"]["M4"] for k in ["kappa1", "rerating"]}

print("How far ratings moved")
for name, kind, role in [("Task 1, read then seen", "single", "shown"), ("Task 2, first room again", "preference", "original"),
                         ("Task 2, alternatives", "preference", "shown"), ("Task 3, versions", "feature", "shown")]:
    x = pairs(people, kind, role)
    out = sum(not (b[0] <= sm.mid(a) <= b[1]) for b, a in x)
    print(f"  {name}: moved {rms(moves(x)):.1f} (rms), outside {out}/{len(x)}, width ratio", *narrowing(people, kind, role))
first, again = [[rms(moves(pairs([p], k, r))) for p in people] for k, r in [("single", "shown"), ("preference", "original")]]
print("  first look against second, per person:", ft.stats.ttest_rel(np.log(first), np.log(again)))

noise = ft.rerating_noise(people)
belief = rms([sm.width(b) / (2 * sm.Z) for b, _ in pairs(people, "single", "shown")])
print(f"\nSlider noise from re-rating {noise:.2f}, sd implied by ranges {belief:.2f}, "
      f"largest move they allow {math.sqrt(belief ** 2 + 2 * noise ** 2):.2f}")

rng = np.random.default_rng(5)
size = float(np.median([math.sqrt(sm.person_prior(p)[1]) for p in people]))
ratios = []
for _ in range(1500):
    group = [sm.simulate_person(M4, params(fits["kappa1"], lam=1.0), rng, prior_sd=size) for _ in people]
    ratios.append(rms(moves(pairs(group, "single", "shown"))) / rms(moves(pairs(group, "preference", "original"))))
seen = rms(moves(pairs(people, "single", "shown"))) / rms(moves(pairs(people, "preference", "original")))
print(f"First / second look: observed {seen:.2f}, simulated with kappa 1 {np.mean(ratios):.2f}",
      np.percentile(ratios, [2.5, 97.5]).round(2), f"as large as observed: {sum(r >= seen for r in ratios)} of 1500")

print("\nWidths: 'learns nothing' against 'unchanged'")
for k, d in fits.items():
    for block in ["preference", "feature"]:
        part = ft.split(people)[block]
        gain, ratio = {}, {}
        for i, x in enumerate(part):
            for (lab, a), (_, b) in zip(width_scores(params(d), x), width_scores(params(d, sigma=1000.0), x)):
                gain.setdefault(lab, np.zeros(len(part)))[i] += b[0] - a[0]
                ratio.setdefault(lab, []).append(a[1])
        g = ft.difference(sum(gain.values()), np.zeros(len(part)))
        print(f"  {k}, {block}: {g['diff']:+.1f} [{g['low']:.1f}, {g['high']:.1f}]")
        for lab in gain:
            g = ft.difference(gain[lab], np.zeros(len(part)))
            print(f"    {' '.join(lab)}: {g['diff']:+.1f} [{g['low']:.1f}, {g['high']:.1f}], "
                  f"reported / predicted width {math.exp(np.mean(ratio[lab])):.2f}")
