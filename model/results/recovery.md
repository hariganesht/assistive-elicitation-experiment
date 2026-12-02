# Model recovery on simulated people (cross-validation by person)

Each column: data made with that model. Each row: a fitted model's summed held-out log likelihood,
behind the best for that column (paired standard error over people in brackets). **best** = highest;
✓ = the model picked by the one-standard-error rule (the simplest model within one standard error of
the best). Complete columns only.

| Fitted \ made with | M1 | M2 | M3 | M4 | M5 | M8 |
|---|---|---|---|---|---|---|
| M1 no spread | **best** ✓ | -1592.9 (46.9) | -994.6 (92.1) | -139.1 (23.1) | -149.4 (22.3) | -176.6 (27.9) |
| M2 flat | -1420.4 (111.3) | -5.4 (2.8) | -834.8 (93.3) | -1420.7 (70.9) | -1287.5 (83.8) | -1430.1 (80.0) |
| M3 linear additive | -1178.1 (106.9) | **best** ✓ | **best** ✓ | -923.9 (51.9) | -806.0 (58.6) | -936.8 (64.9) |
| M4 additive | -2.5 (1.9) | -7.5 (3.8) | -0.3 (1.2) | -3.1 (3.3) ✓ | -10.8 (7.6) | -0.6 (0.6) |
| M5 per-feature | -2.9 (2.4) | -408.0 (54.9) | -1.1 (2.7) | **best** | **best** ✓ | -3.6 (2.6) |
| M8 constant noise | -47.9 (8.5) | -44.8 (20.6) | -31.0 (9.5) | -46.7 (10.1) | -46.4 (12.0) | **best** ✓ |

Right model picked: 5 of 6 complete columns.

Not yet fitted everywhere, so left out of this table (rows and columns): M7.

## Settings of the true model, fitted to everyone (truth in brackets)

| Made with | c | w (furniture, lighting, walls, decor) | d | λ | σ | γ | r | κ | rep | ω | τ |
|---|---|---|---|---|---|---|---|---|---|---|---|
| M1 | 0.00 (0.00) | 0.00, 0.00, 0.00, 0.00 (0.00, 0.00, 0.00, 0.00) | 1.00 (1.00) | 1.04 | 5.50 (5.80) | 0.54 (0.50) | 0.45 (0.50) | 0.93 (1.00) | 3.41 (3.00) | 0.32 (0.30) | 7.33 (8.00) |
| M2 | 1.00 (1.00) | 0.00, 0.00, 0.00, 0.00 (0.00, 0.00, 0.00, 0.00) | 0.00 (0.00) | 6.88 | 5.74 (5.80) | 0.59 (0.50) | 0.49 (0.50) | 0.92 (1.00) | 2.83 (3.00) | 0.32 (0.30) | 8.42 (8.00) |
| M3 | 0.21 (0.30) | 0.20, 0.20, 0.20, 0.20 (0.17, 0.17, 0.17, 0.17) | 0.00 (0.00) | 1.64 | 5.76 (5.80) | 0.55 (0.50) | 0.54 (0.50) | 1.10 (1.00) | 3.04 (3.00) | 0.33 (0.30) | 8.51 (8.00) |
| M4 | 0.14 (0.20) | 0.09, 0.09, 0.09, 0.09 (0.08, 0.08, 0.08, 0.08) | 0.50 (0.48) | 1.09 | 5.70 (5.80) | 0.50 (0.50) | 0.37 (0.50) | 1.01 (1.00) | 3.11 (3.00) | 0.30 (0.30) | 7.79 (8.00) |
| M5 | 0.13 (0.15) | 0.21, 0.07, 0.10, 0.01 (0.20, 0.10, 0.08, 0.04) | 0.48 (0.43) | 1.10 | 5.67 (5.80) | 0.45 (0.50) | 0.39 (0.50) | 1.04 (1.00) | 3.05 (3.00) | 0.31 (0.30) | 7.82 (8.00) |
| M8 | 0.17 (0.20) | 0.09, 0.09, 0.09, 0.09 (0.08, 0.08, 0.08, 0.08) | 0.46 (0.48) | 1.11 | 5.69 (5.80) | 0.00 (0.00) | 0.37 (0.50) | 1.02 (1.00) | 2.96 (3.00) | 0.31 (0.30) | 7.79 (8.00) |

λ has no true value: it rescales each person's prior size estimated from their ranges.
In M7 (order only) r is not a setting, and σ, γ are only weakly determined.
