"""Checks the order-only (M7) update against brute-force sampling.

One comparison "i beat j": the moment-matched mean and covariance are exact, so they must match the mean and
covariance of prior samples whose impressions came in that order, and the order's probability must match
the share of such samples. Run: python3 check_order.py
"""
import itertools
import math

import numpy as np

import study1model as sm

rng = np.random.default_rng(1)
D = 5
A = rng.normal(size=(D, D))
S = A @ A.T * 20 + np.eye(D) * 10
m = rng.normal(0, 5, D)
noise = [30.0, 30.0]
items = [1, 3]
m1, S1, logp = sm._order_update(m, S, items, noise, 1.0, [0, 1])      # item 1's impression beat item 3's
n = 2_000_000
U = rng.multivariate_normal(m, S, size=n)
o = U[:, items] + rng.normal(0, np.sqrt(noise), size=(n, 2))
keep = o[:, 0] > o[:, 1]
print("probability of the order: update", round(math.exp(logp), 4), " sampling", round(keep.mean(), 4))
print("largest gap in the mean:", float(np.abs(U[keep].mean(0) - m1).max()))
print("largest gap in the covariance:", float(np.abs(np.cov(U[keep].T) - S1).max()), "(entries of size", float(np.abs(S1).max()), ")")

# three rooms: every order's probability against sampling, and their sum
items, noise = [0, 1, 3], [30.0] * 3
o = U[:, items] + rng.normal(0, np.sqrt(noise), size=(n, 3))
rank = np.argsort(-o, axis=1)
total = 0.0
for order in itertools.permutations(range(3)):
    p = math.exp(sm._order_update(m, S, items, noise, 1.0, order)[2])
    total += p
    print("order", order, "update", round(p, 3), " sampling", round((rank == order).all(axis=1).mean(), 3))
print("sum over orders:", round(total, 3))
