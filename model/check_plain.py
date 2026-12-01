"""An independent, deliberately plain version of the number-model likelihood, to check study1model.py.

Written separately: the belief covers all 256 rooms (not just the person's), the kernel is built from the
definition U(x) = c0 + sum_f g_f(x_f) + d_x room by room, and each screen's ratings are scored by writing out
the joint Gaussian of (impressions, ratings) and conditioning it, instead of using the update formulas.
Run:  python3 check_plain.py   (prints the two log likelihoods for simulated people; they should agree)
"""
import itertools
import math

import numpy as np

import study1model as sm

ROOMS = ["".join(map(str, r)) for r in itertools.product([1, 2, 3, 4], repeat=4)]
IDX = {r: i for i, r in enumerate(ROOMS)}
NC = 16


def full_prior(p, size):
    # loading matrix: every variable as a sum of independent parts c0, g[f,v], d[x]
    n_parts = 1 + 16 + 256
    var = np.concatenate([[p.c], np.repeat(p.w, 4), np.full(256, p.d)]) * size
    Lr = np.zeros((256 + 16, n_parts))
    for x, r in enumerate(ROOMS):
        Lr[x, 0] = 1
        for f in range(4):
            Lr[x, 1 + 4 * f + int(r[f]) - 1] = 1
        Lr[x, 17 + x] = 1
    for k in range(16):
        Lr[256 + k, 1 + k] = 1
    return Lr @ np.diag(var) @ Lr.T


def logpdf(x, mu, C):
    d = x - mu
    sign, logdet = np.linalg.slogdet(C)
    return -0.5 * (d @ np.linalg.solve(C, d) + logdet + len(x) * math.log(2 * math.pi))


def loglik(spec, p, person):
    M0, s2 = sm.person_prior(person)
    _, texts, widths = run(p, person, M0, p.lam * s2)
    size = p.lam * np.exp(np.mean([np.log((w / 4) ** 2 / u) for w, u in widths]))
    # integrate the prior mean out numerically (the model code does it in closed form)
    grid = np.linspace(M0 - 60, M0 + 60, 241)
    ll = np.array([run(p, person, M, size)[0] for M in grid])
    top = ll.max()
    return top + math.log(np.trapezoid(np.exp(ll - top), grid))


def run(p, person, M, size):
    S = full_prior(p, size)
    texts, widths = [], []
    m = np.concatenate([np.full(256, M), np.zeros(16)])
    rep = {}
    total = 0.0
    for e in person.events:
        for rt in e.ratings:
            if rt.before is None or rt.role == "original":
                continue
            i = IDX[rt.room]
            if i not in rep:
                texts.append((sm.mid(rt.before), m[i] - M, S[i, i] / size))
                v = p.tau ** 2 + p.rep ** 2
                total += -0.5 * (sm.mid(rt.before) - m[i]) ** 2 / v - 0.5 * math.log(2 * math.pi * v)
            total += sm._lognorm_width(sm.width(rt.before), math.sqrt(S[i, i]), p.omega)
            widths.append((sm.width(rt.before), S[i, i] / size))
            m[i] = sm.mid(rt.before)
            rep[i] = True
        # what is seen
        if e.kind in ("single", "base"):
            H, N = [IDX[e.ratings[0].room]], [p.sigma ** 2]
        elif e.kind == "preference":
            alts = [r.room for r in e.ratings if r.role == "shown"]
            v = p.sigma ** 2 * (1 + p.gamma * len(alts))
            H, N = [IDX[a] for a in alts], [v] * len(alts)
            if p.r > 1e-6:
                H, N = [IDX[e.original]] + H, [v / p.r] + N
        else:
            v = p.sigma ** 2 * (1 + p.gamma * 3)
            H = [256 + 4 * e.feature + int(r.room[e.feature]) - 1 for r in e.ratings]
            N = [v] * 3
            if p.r > 1e-6:
                H, N = [IDX[e.original]] + H, [v / p.r] + N
        A = [IDX[r.room] for r in e.ratings]
        y = np.array([sm.mid(r.after) for r in e.ratings])
        noise = np.array([2 * p.rep ** 2 if a in rep else p.tau ** 2 + p.rep ** 2 for a in A])
        # joint of (delta = impression surprise, rating residuals):
        #   delta ~ N(0, kappa^2 C),  resid = B delta + noise,  B = S_AH C^-1
        C = S[np.ix_(H, H)] + np.diag(N)
        B = S[np.ix_(A, H)] @ np.linalg.inv(C)
        J11 = p.kappa ** 2 * C
        J21 = B @ J11
        J22 = B @ J11 @ B.T + np.diag(noise)
        total += logpdf(y, m[A], J22)
        dhat = J21.T @ np.linalg.solve(J22, y - m[A])
        G = S[:, H] @ np.linalg.inv(C)
        m = m + G @ dhat
        S = S - G @ S[H, :]
        for a, r in zip(A, e.ratings):
            total += sm._lognorm_width(sm.width(r.after), math.sqrt(S[a, a]), p.omega)
            widths.append((sm.width(r.after), S[a, a] / size))
            m[a] = sm.mid(r.after)
            rep[a] = True
    return total, texts, widths


if __name__ == "__main__":
    for key in ["M1", "M2", "M3", "M4", "M5", "M8"]:
        spec = sm.MODELS[key]
        p = sm.Params(c=0.2, w=np.array([0.15, 0.1, 0.08, 0.05]), d=0.32, lam=1.1, sigma=5.5, gamma=0.6, r=0.4,
                      kappa=1.1, rep=2.5, omega=0.35, tau=7.0)
        p = sm.unpack(spec, sm.pack(spec, p))            # the same settings as that model can express them
        people = sm.simulate_group(sm.MODELS["M4"], p, 2, seed=3)
        a = sum(sm.person_loglik(spec, p, x) for x in people)
        b = sum(loglik(spec, p, x) for x in people)
        print(f"{key}: model code {a:.8f}   plain {b:.8f}   difference {a - b:.2e}")
