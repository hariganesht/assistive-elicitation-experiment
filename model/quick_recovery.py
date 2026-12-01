import sys, time, json
import numpy as np
import study1model as sm
truth = sm.Params(c=0.2, w=np.full(4, 0.08), d=0.48, lam=1.0, sigma=5.8, gamma=0.5, r=0.5, kappa=1.0, rep=3.0, omega=0.3, tau=8.0)
key = sys.argv[1] if len(sys.argv) > 1 else "M4"
people = sm.simulate_group(sm.MODELS[key], truth, 40, seed=7)
t = time.time()
res = sm.fit(sm.MODELS[key], people)
print(key, "fit in", round(time.time() - t), "s; converged", res["converged"], "loglik", round(res["loglik"], 1))
for k, v in res["params"].items():
    tv = truth.as_dict()[k]
    print(f"  {k:12s} fitted {v:7.3f}   true {tv:7.3f}")
print("  checks:", json.dumps({k: round(v, 3) for k, v in sm.checks(people).items()}))
