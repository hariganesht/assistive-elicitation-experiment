"""Fit the models to real participants' files (as saved by study1.html) and run the checks.

Usage:  python3 fit_data.py FOLDER [--models M1,M2,M3,M4,M5,M7,M8] [--folds K]
Writes FOLDER/report.md (and report.json). With 10 people or fewer, cross-validation leaves one person out at
a time; otherwise K folds (default 5).

What to look for in a small pilot (5-10 people): not which model wins (too few people for that), but whether
the data look like learning at all, and whether the fitted settings are sensible:
  * do ranges usually get narrower after seeing a room, and do ratings move?
  * how often do ranges get wider, and does that go with big surprises? (the model treats it as noise)
  * do similar rooms move with the seen room, more when they share more options?
  * is sigma (how noisy one look is, in rating points) plausible; is gamma (blur from several rooms) >= 0?
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

import study1model as sm


def describe_person(x):
    tr = x.text_ranges()
    mids = [sm.mid(r) for r in tr]
    allr = [r.after for e in x.events for r in e.ratings]
    same = len({tuple(r) for r in allr}) == 1
    return {"pid": x.pid, "events": len(x.events), "text_mean": float(np.mean(mids)),
            "text_width_mean": float(np.mean([sm.width(r) for r in tr])),
            "flag_all_answers_identical": same}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--models", default="M1,M2,M3,M4,M5,M7,M8")
    ap.add_argument("--folds", type=int, default=5)
    a = ap.parse_args()
    folder = Path(a.folder)
    people = [sm.load_page_file(p) for p in sorted(folder.glob("*.json")) if p.name not in ("report.json",)]
    if not people:
        sys.exit(f"no .json files in {folder}")
    n = len(people)
    lines = [f"# Study 1 data: {n} participants", ""]
    lines += ["## Participants", "", "| id | screens | mean text rating | mean text range width | all answers identical |",
              "|---|---|---|---|---|"]
    for x in people:
        d = describe_person(x)
        lines.append(f"| {d['pid']} | {d['events']} | {d['text_mean']:.1f} | {d['text_width_mean']:.1f} | "
                     f"{'**yes**' if d['flag_all_answers_identical'] else 'no'} |")
    ch = sm.checks(people)
    lines += ["", "## Checks", "", "| Check | Value | What the models say |", "|---|---|---|"]
    notes = {
        "ranges_narrower_after_seeing": "learning: most ranges should narrow after seeing",
        "ranges_wider_after_seeing": "under the model, widening is only noise in stated widths",
        "mean_abs_move": "how far ratings move after seeing (rating points)",
        "spread_slope_shares_3": "similar room's rating per point the seen room moved; additive models: highest",
        "spread_slope_shares_2": "lower than shares 3 under the additive models",
        "spread_slope_shares_0": "only the shared part c; flat model (M2): equal to the others; no spread (M1): 0",
        "comparison_corr_original_vs_others": "order only (M7): negative (the loser goes down); number models: >= 0",
        "widening_vs_surprise_corr": "noise only (the model): slightly negative in simulation; clearly positive would mean surprises make people less sure",
    }
    for k, v in ch.items():
        lines.append(f"| {k.replace('_', ' ')} | {v:.3f} | {notes.get(k, '')} |")
    models = a.models.split(",")
    fits = {}
    for m in models:
        spec = sm.MODELS[m]
        res = sm.fit(spec, people)
        fits[m] = res
        print("fitted", m, round(res["loglik"], 1), flush=True)
    lines += ["", "## Settings fitted to everyone", "", "| Model | log lik | c | w (furn, light, walls, decor) | d | λ | σ | γ | r | κ | rep | ω | τ |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for m, r in fits.items():
        p = r["params"]
        w = ", ".join(f"{p['w_' + f]:.2f}" for f in sm.FEATURES)
        lines.append(f"| {sm.MODELS[m].name} | {r['loglik']:.1f} | {p['c']:.2f} | {w} | {p['d']:.2f} | {p['lambda']:.2f} | "
                     f"{p['sigma']:.1f} | {p['gamma']:.2f} | {p['r']:.2f} | {p['kappa']:.2f} | {p['rep']:.1f} | {p['omega']:.2f} | {p['tau']:.1f} |")
    folds = n if n <= 10 else a.folds
    held = {}
    for m in models:
        held[m] = list(sm.cross_validate(sm.MODELS[m], people, folds=folds))
        print("cross-validated", m, flush=True)
    rows, best, pick = sm.compare(held)
    lines += ["", f"## Held-out prediction ({folds}-fold cross-validation by person)", "",
              "| Model | held-out log lik | behind best | se |", "|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: -r["heldout"]):
        lines.append(f"| {sm.MODELS[r['model']].name} | {r['heldout']:.1f} | {r['behind_best']:.1f} | {r['se']:.1f} |")
    lines += ["", f"Best: {sm.MODELS[best].name}. Picked by the one-standard-error rule: {sm.MODELS[pick].name}.",
              "With a handful of people these differences are not reliable; see the module docstring."]
    (folder / "report.md").write_text("\n".join(lines) + "\n")
    (folder / "report.json").write_text(json.dumps({"checks": ch, "fits": {m: {k: v for k, v in r.items() if k != "theta"} for m, r in fits.items()},
                                                    "heldout": held}, indent=1, default=float))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
