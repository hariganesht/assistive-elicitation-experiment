# Study 1 model code (version 7, 2 Dec 2026)

Models of how people learn their own taste in rooms, fitted to the data the task page (`../study1.html`) saves.
The site gives each participant all three tasks, 4 rounds each, in a random order; no room is repeated. The
simulator (`design()` in `study1model.py`) simulates this design (it uses a fixed task order, which doesn't change
the model). The site can instead give one task of 8 rounds per person (`onePart` in `study1.js`); fitting works on
that as it is, but the simulator would need updating for recovery runs. Python (numpy, scipy). The maths follows model v6 (project docs `study-1-model-v6`,
`notes-prior-sigma`, `notes-m2-order`); what changed is listed at the end.

## Files

| File | What it is |
|---|---|
| `study1model.py` | Everything: reading the page's files, the learner, the likelihood, fitting, cross-validation, the simulator, the checks |
| `fit_data.py` | Fit real participants: `python3 fit_data.py FOLDER` (a folder of the page's `.json` files) → `FOLDER/report.md` |
| `fit_transfer.py` | Fits Task 1 only, then predicts Tasks 2 and 3 with those settings unchanged, against refitted settings, the order-only model and a learner that learns nothing. `python3 fit_transfer.py FOLDER --noise kappa1` (kappa 1, slider noise fitted) or `--noise rerating` (slider noise from rooms seen twice, kappa fitted) → `FOLDER/transfer_*.md` |
| `pilot_checks.py` | How far ratings moved, whether slider noise can explain it, and which ranges Task 1's model gets wrong. Run after both `fit_transfer.py` settings: `python3 pilot_checks.py FOLDER` |
| `run_recovery.py` | Model and parameter recovery on simulated people → `results/recovery.md` |
| `check_plain.py` | A second, plainly written likelihood (all 256 rooms, the kernel built part by part, the prior mean integrated numerically). Must agree with `study1model.py` |
| `check_order.py` | The order-only update against brute-force sampling |

## The model in one page

**What the person believes.** For every room x, how much they would like it, U(x), is uncertain to them. Their
belief is one Gaussian over all rooms (a Gaussian process), with mean M for rooms they haven't thought about and
covariance

    size × ( c  +  Σ_f w_f [x and y share feature f's option]  +  d [x = y] ),      c + Σ w_f + d = 1

- c: the part of their taste shared by all rooms ("I like rooms more than I thought");
- w_f: the part carried by each option of feature f ("I like brick walls");
- d: the part specific to the one room.

The 16 option parts g_f(v) are carried in the belief too, because Task 3 shows options on their own.

**What seeing does.** A look at a room gives an impression o = U(x) + noise. The noise is σ² for one thing on
screen and σ²(1 + γ(n − 1)) with n things on screen. The first room, seen again, gives noise σ²/r (r = 0: a
second look adds nothing). An option picture gives an impression of that option's part g_f(v). The belief is
updated by Bayes' rule: every room moves by its covariance with what was seen, divided by (variance + noise),
times the surprise.

**What the person reports.** The middle of a range is their current expectation, plus slider noise (sd `rep`).
The width is 2Z × their current sd, with log-normal noise (sd ω); Z = 2, so a range is read as ± 2 sd.

**What we fit** (one set of settings shared by everyone): the shares c, w, d; λ (scales each person's prior
size); σ, γ, r; κ (surprises κ times the size the person's own belief expects); rep, ω; τ (how much a person's
expectations differ between rooms before any learning).

**The models**

| Model | Kernel | Takes in | Several rooms blur? |
|---|---|---|---|
| M1 no spread | d only | amounts | yes |
| M2 flat | c only | amounts | yes |
| M3 linear additive | c + w (equal) | amounts | yes |
| M4 additive | c + w (equal) + d | amounts | yes |
| M5 per-feature | c + w_f + d | amounts | yes |
| M7 order only | as M4 | only the order of the impressions on one screen | yes |
| M8 constant noise | as M4 | amounts | no (γ = 0) |

## How the likelihood works, screen by screen

1. **Ranges given from text** (before seeing): the middle is scored against the model's current expectation for
   that room (sd τ for room-specific expectations, plus slider noise), the width against the model's current sd.
   Then the reported middle is taken as the person's expectation for that room ("face value").
2. **What is seen** (rooms, the first room again, option pictures) and **the ratings after it**: the impressions
   are never reported. Under the model, the ratings after the screen move by (covariance with what was seen) ×
   (inverse of variance + noise) × (surprise), and the surprises are Gaussian with the person's own predicted
   size times κ². So the moves of all rooms rated on the screen are jointly Gaussian; that density is the score.
   The belief is then updated with the most likely surprises given the ratings, and the reported middles are
   taken at face value. The widths after are scored against the updated sd.
3. **Order only (M7)**: the person learns only which impression was bigger. The update for each possible order
   is moment-matched (the Gaussian with the same mean and covariance, as in TrueSkill and Chu & Ghahramani 2005);
   the order isn't reported, so the likelihood averages over all orders, weighted by their probability. A screen
   with one room teaches nothing under M7.

**The person's prior mean and size.** Zhi-Xuan's baseline (22 Oct) reads both off the text ranges: the mean of
the text middles and the average precision of the text widths. Simulations showed that, used as they are, both
bias the fit: c fits as 0 even when it is 0.2. Two reasons: most text ranges come after some learning, and a
wrong mean shifts every unrated room by the same amount, which is exactly what c does. So:
- **size**: fitted from all the person's ranges, before and after seeing, each divided by the share of prior
  variance the learner says was left at that moment, on the log scale (29 Oct: "fit the prior size from all the
  ranges" rather than correcting an average);
- **mean**: integrated out (a flat prior per person). The log likelihood is exactly quadratic in it, so this is
  exact and cheap.

With the true mean and size given to the model, c comes back (0.17 for a true 0.2), and the fitted settings
are no better than the true ones, so no bias is left from these two.

## Checks run

- `check_plain.py`: the two likelihoods agree to 10⁻¹³ for M1–M5 and M8 on simulated people.
- `check_order.py`: the order update's probability, mean and covariance match 2 million samples.
- Round trip: simulated people written in the page's format and read back give the same likelihood.
- The page's own file (a full scripted run of the site) loads: 20 screens, 42 rooms.
- Recovery (40 simulated people per model, 3-fold cross-validation by person; `results/recovery.md`):
  the one-standard-error rule picks the right model for 5 of the 6 number models. The miss: data made with
  M2 (flat) picks M3, which contains M2 and fits it 5 points better held out. Settings come back close
  (σ, γ, κ, rep, ω, τ within about 10%); c comes back a little low (0.14 for 0.2, 0.21 for 0.3) and r low
  (0.37 for 0.5). The order-only model M7 is slow to fit and its 22 fits are not done yet; rerun
  `python3 run_recovery.py` to add them (it continues where it stopped).

## What changed from v6

- The task: 4-4-4 rounds; no "pick the best" (the order model now learns from the order of impressions on
  screen, which is never reported, instead of from picks); Task 3's option pictures with the first room on
  screen again (a second look at it, noise σ²/r).
- The prior: v6 corrected the average precision of the text ranges by two factors; here the size is fitted from
  all ranges and the mean is integrated out (see above).
- Not carried over: the "imagined rooms" alternative for option pictures, per-person σ as a second stage, and
  the "hard to picture" extra noise. Each is a few lines if needed.

## Open choices (to confirm with Zhi-Xuan)

- Z = 2: a range is read as ± 2 sd. σ in rating points depends on it; λ absorbs part of a different coverage.
- One set of settings for everyone (no per-person σ).
- Text ratings at face value for the room's own expectation.
- Single-room screens teach nothing under M7 (there is no order to learn from one room).
