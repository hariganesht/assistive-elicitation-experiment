# %%
# study 1 model - notebook version
# same maths as study1model.py, written out step by step so it can be read top to bottom
# run the cells in order (shift + enter)

# what this notebook does
# 1. rooms, options, and how many options two rooms share
# 2. the person's belief: one gaussian over all rooms (the kernel)
# 3. how a range on the slider is read
# 4. what one look at a room does to the belief (bayes' rule)
# 5. what is on screen in each kind of round
# 6. the data: one participant's answers
# 7. the models and their settings
# 8. the likelihood: how probable a person's answers are under a model
# 9. the order-only model (m7)
# 10. the person's prior: size from all ranges, mean integrated out
# 11. simulating a participant
# 12. fitting, cross-validation, picking a model
# 13. checking this notebook against study1model.py

# %%
# imports

import math
import json
import itertools
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import log_ndtr

# %%
# constants

features = ["furniture", "lighting", "wall", "decor"]

# a range is read as the guess +- 2 sd, so width = 4 sd
z = 2.0

# a single point on the slider is read as a range 1 point wide
width_floor = 1.0

log_2pi = math.log(2 * math.pi)

# %%
# 1. rooms and options

# a room is a 4 character code, one digit per feature, each digit an option 1 to 4
# "1234" = furniture option 1, lighting option 2, wall option 3, decor option 4

room = "1234"

for feature, option in zip(features, room):
    print(feature, option)

# %%
# how many options two rooms share (0 to 4)

def n_shared(room_a, room_b):
    count = 0
    for option_a, option_b in zip(room_a, room_b):
        if option_a == option_b:
            count += 1
    return count

n_shared("1234", "1234") # 4
n_shared("1234", "1244") # 3
n_shared("1234", "4321") # 0

# %%
# change some features of a room by moving each option on by `step` (4 wraps round to 1)
# used to make neighbours and alternatives

def change(room, features_to_change, step):
    new_room = ""
    for f, digit in enumerate(room):
        if f in features_to_change:
            new_option = (int(digit) - 1 + step) % 4 + 1
            new_room += str(new_option)
        else:
            new_room += digit
    return new_room

change("1234", [0], 1) # "2234"
change("1234", [0, 1, 2, 3], 2) # "3412"

# %%
# 2. the person's belief: the kernel

# how much a person likes room x is U(x), which they don't know exactly
# their belief about all rooms is one gaussian (a gaussian process over rooms)

# U(x) is built from independent parts:
#   U(x) = c0 + g_furniture(x) + g_lighting(x) + g_wall(x) + g_decor(x) + d(x)
#   c0       shared by every room              variance size * c
#   g_f(v)   one per option of each feature    variance size * w_f
#   d(x)     specific to the room              variance size * d
# with c + w_1 + w_2 + w_3 + w_4 + d = 1, so size is the variance of any one room

# so the covariance of two rooms is
#   size * (c + sum over f of w_f [same option of f] + d [same room])

# the belief also carries the 16 option parts g_f(v),
# because task 3 shows options on their own

# %%
# the layout: where each room and each option part sits in the belief vector
# first the person's rooms, then the 16 option parts (4 features x 4 options)

def make_layout(rooms):
    layout = {}

    layout["rooms"] = list(rooms)
    layout["n_rooms"] = len(rooms)
    layout["size"] = len(rooms) + 16

    layout["index"] = {}
    for i, r in enumerate(rooms):
        layout["index"][r] = i

    # options as numbers 0 to 3, one row per room
    codes = np.zeros((len(rooms), 4), dtype=int)
    for i, r in enumerate(rooms):
        for f in range(4):
            codes[i, f] = int(r[f]) - 1
    layout["codes"] = codes

    # same[f][i, j] = 1 if rooms i and j have the same option of feature f
    same = []
    for f in range(4):
        same_f = (codes[:, f][:, None] == codes[:, f][None, :]).astype(float)
        same.append(same_f)
    layout["same"] = same

    # has[i, k] = 1 if room i has option part k (k = 4 f + v)
    has = np.zeros((len(rooms), 16))
    for i in range(len(rooms)):
        for f in range(4):
            has[i, 4 * f + codes[i, f]] = 1.0
    layout["has"] = has

    return layout

# position of option part g_f(v) in the belief vector

def option_index(layout, f, v):
    return layout["n_rooms"] + 4 * f + v

# %%
# the prior covariance of the whole belief vector [U(rooms), g]

def prior_covariance(layout, settings, size):
    n = layout["n_rooms"]
    c = settings["c"]
    w = settings["w"]
    d = settings["d"]

    K = np.zeros((layout["size"], layout["size"]))

    # rooms with rooms
    shared_options = 0
    for f in range(4):
        shared_options = shared_options + w[f] * layout["same"][f]
    rooms_block = c + shared_options + d * np.eye(n)
    K[:n, :n] = rooms_block

    # rooms with option parts: room i shares g_f(v) if it has that option
    w_per_part = np.repeat(w, 4)
    K[:n, n:] = layout["has"] * w_per_part
    K[n:, :n] = K[:n, n:].T

    # option parts with each other: independent
    K[n:, n:] = np.diag(w_per_part)

    return size * K

# %%
# small example: three rooms

example_settings = {"c": 0.2, "w": np.array([0.08, 0.08, 0.08, 0.08]), "d": 0.48}

example_layout = make_layout(["1234", "1244", "4321"])

K = prior_covariance(example_layout, example_settings, size=1.0)

# the rooms block: 1 on the diagonal, more covariance for rooms sharing more options
np.round(K[:3, :3], 3)

# "1234" and "1244" share 3 options: 0.2 + 3 * 0.08 = 0.44
# "1234" and "4321" share none: just c = 0.2

# %%
# 3. reading a range on the slider

# a range (low, high): the middle is the person's guess, the width is 4 sd

def mid(rng):
    return (rng[0] + rng[1]) / 2

def width(rng):
    return max(rng[1] - rng[0], width_floor)

example_range = (10, 30)

mid(example_range) # 20
width(example_range) # 20, so sd = 5

# %%
# a reported width is noisy: log width ~ normal(log of 4 * the model's sd, omega^2)
# this is the log density of one reported width

def log_density_width(w, model_sd, omega):
    z_score = (math.log(w) - math.log(2 * z * model_sd)) / omega
    return -0.5 * z_score ** 2 - math.log(omega) - 0.5 * log_2pi

# %%
# log density of a multivariate normal with mean 0 and covariance C
# (via the cholesky factor, which also fails safely if C is not valid)

def log_density_mvn(x, C):
    try:
        L = np.linalg.cholesky(C)
    except np.linalg.LinAlgError:
        return -1e10
    y = np.linalg.solve(L, x)
    return float(-0.5 * y @ y - np.log(np.diag(L)).sum() - 0.5 * len(x) * log_2pi)

# %%
# 4. what one look does to the belief

# a look at room x gives an impression o = U(x) + noise, noise variance sigma^2
# bayes' rule for gaussians:
#   every element moves by (its covariance with x) / (variance of x + noise) * (o - expected)
#   every variance shrinks by (its covariance with x)^2 / (variance of x + noise)

# example: see room "1234", impression 10 above what was expected

# just the three rooms (leave out the 16 option parts for now)
mean = np.zeros(3)
cov = prior_covariance(example_layout, example_settings, size=100.0)[:3, :3]
noise = 25.0

seen = 0
surprise = 10.0

gain = cov[:, seen] / (cov[seen, seen] + noise)

new_mean = mean + gain * surprise
new_cov = cov - np.outer(gain, cov[seen, :])

for r, m in zip(example_layout["rooms"], new_mean):
    print(r, round(m, 2))

# the seen room moves most, the room sharing 3 options next, the room sharing none least

# %%
# with several things on screen at once the same rule works with matrices:
#   H = what is seen, C = cov[H, H] + noise
#   gain G = cov[:, H] C^-1
#   mean moves by G (o - mean[H]), cov shrinks by G cov[H, :]

# %%
# 5. what is on screen in each kind of round

# the four kinds of screen
#   single      read a room -> see it -> rate it again + 3 similar rooms from text
#   base        see a room (first step of a comparison or feature round)
#   preference  read 1-2 other rooms -> see them, with the first room again
#   feature     read 3 versions (one feature changed) -> see the 3 options on their own, with the first room again

# noise with n things on screen: sigma^2 (1 + gamma (n - 1))
# a second look at the first room: noise / r (r = 0 means it adds nothing)

# returns: what is seen (indices into the belief), their noise variances,
# and the things whose order is compared in the order-only model

def on_screen(event, layout, settings):
    sigma = settings["sigma"]
    gamma = settings["gamma"]
    r = settings["r"]
    index = layout["index"]

    if event["kind"] == "single" or event["kind"] == "base":
        room = event["ratings"][0]["room"]
        return [index[room]], np.array([sigma ** 2]), None

    if event["kind"] == "preference":
        alternatives = []
        for rating in event["ratings"]:
            if rating["role"] == "shown":
                alternatives.append(rating["room"])

        n = 1 + len(alternatives)
        noise_each = sigma ** 2 * (1 + gamma * (n - 1))

        seen = []
        noise = []
        for a in alternatives:
            seen.append(index[a])
            noise.append(noise_each)

        # the first room again
        if r > 1e-6:
            seen = [index[event["original"]]] + seen
            noise = [noise_each / r] + noise

        order_items = [index[event["original"]]]
        for a in alternatives:
            order_items.append(index[a])

        return seen, np.array(noise), order_items

    if event["kind"] == "feature":
        f = event["feature"]

        # 4 things on screen: the first room and 3 option pictures
        noise_each = sigma ** 2 * (1 + gamma * 3)

        # each option picture shows that option's own part g_f(v)
        options = []
        for rating in event["ratings"]:
            v = int(rating["room"][f]) - 1
            options.append(option_index(layout, f, v))

        seen = list(options)
        noise = [noise_each] * 3

        if r > 1e-6:
            seen = [index[event["original"]]] + seen
            noise = [noise_each / r] + noise

        original_option = int(event["original"][f]) - 1
        order_items = [option_index(layout, f, original_option)] + options

        return seen, np.array(noise), order_items

    raise ValueError(event["kind"])

# %%
# 6. the data

# one participant = a list of events (one per screen where something is seen)
# each event has ratings: one per room rated on that screen

# a rating
#   room     the room's code
#   role     "shown", "neighbour" or "original" (the first room, on screen again)
#   before   (low, high) given from text before seeing, or None
#   after    (low, high) after this screen

example_rating = {
    "room": "1234",
    "role": "shown",
    "before": (0, 20),
    "after": (5, 15)
}

# %%
# every room a person meets, in the order they first appear

def rooms_of(events):
    rooms = []
    for event in events:
        rooms_here = []
        for rating in event["ratings"]:
            rooms_here.append(rating["room"])
        if event["original"] is not None:
            rooms_here.append(event["original"])
        for r in rooms_here:
            if r not in rooms:
                rooms.append(r)
    return rooms

def make_person(pid, events):
    return {"pid": pid, "events": events, "rooms": rooms_of(events)}

# %%
# read one participant's file, as saved by the task page

def read_range(x):
    if x is None:
        return None
    return (float(x[0]), float(x[1]))

def load_page_file(path):
    data = json.loads(Path(path).read_text())

    events = []
    for page_event in data["events"]:
        ratings = []
        for row in page_event["rows"]:
            ratings.append({
                "room": row["room"],
                "role": row["role"],
                "before": read_range(row.get("before")),
                "after": read_range(row["after"])
            })

        event = {
            "kind": page_event["kind"],
            "block": page_event.get("block", page_event["kind"]),
            "ratings": ratings,
            "feature": None,
            "original": None
        }

        if event["kind"] == "preference":
            for rating in ratings:
                if rating["role"] == "original":
                    event["original"] = rating["room"]

        if event["kind"] == "feature":
            # the first room is the previous screen's room
            previous = events[-1]
            assert previous["kind"] == "base"
            event["original"] = previous["ratings"][0]["room"]

            # the changed feature is where the versions differ from it
            for f in range(4):
                if ratings[0]["room"][f] != event["original"][f]:
                    event["feature"] = f
                    break

        events.append(event)

    pid = data.get("participant", Path(path).stem)
    return make_person(pid, events)

def load_folder(folder):
    people = []
    for path in sorted(Path(folder).glob("*.json")):
        people.append(load_page_file(path))
    return people

# %%
# 7. the models

# the models differ in three ways
#   kernel  how learning spreads between rooms
#   order   m7 only takes in which impression was bigger, not by how much
#   gamma   m8 sets gamma = 0 (several rooms on screen are as clear as one)

models = {
    "M1": {"name": "M1 no spread", "kernel": "none", "order": False, "gamma": True},
    "M2": {"name": "M2 flat", "kernel": "flat", "order": False, "gamma": True},
    "M3": {"name": "M3 linear additive", "kernel": "linear", "order": False, "gamma": True},
    "M4": {"name": "M4 additive", "kernel": "additive", "order": False, "gamma": True},
    "M5": {"name": "M5 per-feature", "kernel": "perfeature", "order": False, "gamma": True},
    "M7": {"name": "M7 order only", "kernel": "additive", "order": True, "gamma": True},
    "M8": {"name": "M8 constant noise", "kernel": "additive", "order": False, "gamma": False}
}

# kernels
#   none        d only (c = 0, w = 0, d = 1)
#   flat        c only (c = 1)
#   linear      c + 4 equal w = 1, no room part
#   additive    c + 4 equal w + d = 1
#   perfeature  c + w_1 + w_2 + w_3 + w_4 + d = 1

# %%
# the settings (one set shared by everyone)

#   c, w, d   shares of the prior variance (sum to 1)
#   lam       scales each person's prior size
#   sigma     sd of one look at one room on its own
#   gamma     how much more noise with more things on screen
#   r         what a second look at the same room adds
#   kappa     surprises are kappa times the size the person's own belief expects
#   rep       sd of reporting a middle on the slider
#   omega     sd of log width of a reported range
#   tau       sd of how much a person's expectations differ between rooms before learning

default_settings = {
    "c": 0.15, "w": np.full(4, 0.1), "d": 0.45,
    "lam": 1.0, "sigma": 6.0, "gamma": 0.5, "r": 0.5,
    "kappa": 1.0, "rep": 3.0, "omega": 0.3, "tau": 8.0
}

# %%
# the optimiser works with numbers that can be anything (-inf to inf)
# so each setting is stored transformed:
#   positive settings as their log
#   r (between 0 and 1) as its logit
#   shares via a softmax, so they stay positive and sum to 1

def names_of_free_settings(model):
    shares = {
        "none": [],
        "flat": [],
        "linear": ["lin"],
        "additive": ["s1", "s2"],
        "perfeature": ["s1", "s2", "s3", "s4", "s5"]
    }[model["kernel"]]

    rest = ["log_lambda", "log_sigma"]
    if model["gamma"]:
        rest.append("log_gamma")
    if not model["order"]:
        rest.append("logit_r")
    rest += ["log_kappa", "log_rep", "log_omega", "log_tau"]

    return shares + rest

def softmax(values):
    values = np.asarray(values, float)
    e = np.exp(values - values.max())
    return e / e.sum()

def sigmoid(x):
    return 1 / (1 + math.exp(-x))

def logit(q):
    return math.log(q / (1 - q))

# %%
# from the optimiser's numbers to settings

def unpack(model, theta):
    t = dict(zip(names_of_free_settings(model), np.asarray(theta, float)))
    kernel = model["kernel"]

    if kernel == "none":
        c, w, d = 0.0, np.zeros(4), 1.0
    elif kernel == "flat":
        c, w, d = 1.0, np.zeros(4), 0.0
    elif kernel == "linear":
        p = sigmoid(t["lin"])
        c, w, d = p, np.full(4, (1 - p) / 4), 0.0
    elif kernel == "additive":
        s = softmax([0.0, t["s1"], t["s2"]])
        c, w, d = s[0], np.full(4, s[1] / 4), s[2]
    else:
        s = softmax([0.0, t["s1"], t["s2"], t["s3"], t["s4"], t["s5"]])
        c, w, d = s[0], s[1:5].copy(), s[5]

    settings = {
        "c": float(c), "w": np.asarray(w, float), "d": float(d),
        "lam": math.exp(t["log_lambda"]),
        "sigma": math.exp(t["log_sigma"]),
        "gamma": math.exp(t["log_gamma"]) if model["gamma"] else 0.0,
        "r": sigmoid(t["logit_r"]) if "logit_r" in t else 0.0,
        "kappa": math.exp(t["log_kappa"]),
        "rep": math.exp(t["log_rep"]),
        "omega": math.exp(t["log_omega"]),
        "tau": math.exp(t["log_tau"])
    }
    return settings

# %%
# from settings to the optimiser's numbers (for starting points and simulated truths)

def pack(model, s):
    out = {}
    eps = 1e-6
    kernel = model["kernel"]

    if kernel == "linear":
        q = s["c"] / max(s["c"] + s["w"].sum(), eps)
        q = min(max(q, eps), 1 - eps)
        out["lin"] = logit(q)
    elif kernel == "additive":
        base = max(s["c"], eps)
        out["s1"] = math.log(max(s["w"].sum(), eps) / base)
        out["s2"] = math.log(max(s["d"], eps) / base)
    elif kernel == "perfeature":
        base = max(s["c"], eps)
        for i in range(4):
            out[f"s{i + 1}"] = math.log(max(s["w"][i], eps) / base)
        out["s5"] = math.log(max(s["d"], eps) / base)

    out["log_lambda"] = math.log(s["lam"])
    out["log_sigma"] = math.log(s["sigma"])
    if model["gamma"]:
        out["log_gamma"] = math.log(max(s["gamma"], 1e-3))
    if not model["order"]:
        q = min(max(s["r"], 1e-3), 1 - 1e-3)
        out["logit_r"] = logit(q)
    out["log_kappa"] = math.log(s["kappa"])
    out["log_rep"] = math.log(s["rep"])
    out["log_omega"] = math.log(s["omega"])
    out["log_tau"] = math.log(s["tau"])

    return np.array([out[name] for name in names_of_free_settings(model)])

# %%
# round trip: pack then unpack gives the same settings back

theta = pack(models["M4"], default_settings)
unpack(models["M4"], theta)

# %%
# 8. the likelihood

# how probable are a person's answers, given a model and settings?
# go through their screens in order, keeping track of their belief (mean m, covariance S)

# on each screen
#   a. ranges given from text (before seeing)
#      the middle is scored against the current expectation for that room
#        (sd tau for how room expectations differ, plus slider noise rep)
#      the width is scored against the current sd
#      then the reported middle is taken as the person's expectation ("face value")
#   b. what is seen, and the ratings after it
#      the impressions are never reported
#      each rating moves by (gain) x (surprise), and the surprises are gaussian with
#        kappa^2 times the size the person's own belief expects
#      so the moves of all rooms rated on the screen are jointly gaussian: that density is the score
#      then the belief is updated with the most likely surprises given the ratings,
#        and the reported middles are taken at face value
#      the widths after are scored against the updated sd

# %%
# a and b for the number models (everything except m7)

def score_text_ranges(event, layout, settings, mean, cov, reported, M, size, texts, widths):
    ll = 0.0
    for rating in event["ratings"]:
        if rating["before"] is None or rating["role"] == "original":
            continue

        i = layout["index"][rating["room"]]
        before = rating["before"]

        # the middle, only the first time this room is rated
        if not reported[i]:
            texts.append((mid(before), mean[i] - M, cov[i, i] / size))
            diff = mid(before) - mean[i]
            var = settings["tau"] ** 2 + settings["rep"] ** 2
            ll += -0.5 * diff ** 2 / var - 0.5 * math.log(var) - 0.5 * log_2pi

        # the width
        model_sd = math.sqrt(max(cov[i, i], 1e-9))
        ll += log_density_width(width(before), model_sd, settings["omega"])
        widths.append((width(before), cov[i, i] / size))

        # face value
        mean[i] = mid(before)
        reported[i] = True

    return ll

# %%
def score_seen_numbers(event, layout, settings, mean, cov, reported, size, widths):
    seen, noise, _ = on_screen(event, layout, settings)

    rated = []
    for rating in event["ratings"]:
        rated.append(layout["index"][rating["room"]])

    ratings_after = []
    for rating in event["ratings"]:
        ratings_after.append(mid(rating["after"]))
    ratings_after = np.array(ratings_after)

    # noise on each reported middle:
    # twice the slider noise if the room's expectation was itself a reported middle,
    # otherwise tau^2 + slider noise
    report_noise = []
    for a in rated:
        if reported[a]:
            report_noise.append(2 * settings["rep"] ** 2)
        else:
            report_noise.append(settings["tau"] ** 2 + settings["rep"] ** 2)
    report_noise = np.array(report_noise)

    residuals = ratings_after - mean[rated]

    # C = variance of the impressions, gain = cov[:, seen] C^-1
    H = np.array(seen)
    C = cov[np.ix_(H, H)] + np.diag(noise)
    C_inv = np.linalg.inv(C)
    cov_rated_seen = cov[np.ix_(rated, H)]

    # the moves of the rated rooms are jointly gaussian with covariance V
    kappa = settings["kappa"]
    V = kappa ** 2 * cov_rated_seen @ C_inv @ cov_rated_seen.T + np.diag(report_noise)
    ll = log_density_mvn(residuals, V)

    # update the belief with the most likely surprises given the ratings
    gain = cov[:, H] @ C_inv
    likely_surprise = kappa ** 2 * cov_rated_seen.T @ np.linalg.solve(V, residuals)
    new_mean = mean + gain @ likely_surprise
    new_cov = cov - gain @ cov[H, :]

    # the widths after
    for a, rating in zip(rated, event["ratings"]):
        model_sd = math.sqrt(max(new_cov[a, a], 1e-9))
        ll += log_density_width(width(rating["after"]), model_sd, settings["omega"])
        widths.append((width(rating["after"]), new_cov[a, a] / size))

    return ll, new_mean, new_cov

# %%
# 9. the order-only model (m7)

# the person learns only which impression was bigger on each screen
# for one order (best first), the belief is updated one pair at a time:
# "a beat b" is a probit observation, and the gaussian is replaced by the gaussian
# with the same mean and covariance (moment matching, as in trueskill / chu and ghahramani 2005)

def order_update(mean, cov, items, noise, kappa, order):
    log_prob = 0.0

    for a, b in zip(order[:-1], order[1:]):
        # item a beat item b
        i = items[a]
        j = items[b]

        u = cov[:, i] - cov[:, j]
        var_diff = u[i] - u[j] + noise[a] + noise[b]
        sd_diff = math.sqrt(max(var_diff, 1e-9))
        z_score = (mean[i] - mean[j]) / sd_diff

        # probability of this pair's order, allowing surprises kappa times bigger
        log_prob += float(log_ndtr((mean[i] - mean[j]) / (kappa * sd_diff)))

        # phi(z) / Phi(z)
        ratio = math.exp(-0.5 * z_score ** 2 - 0.5 * log_2pi - float(log_ndtr(z_score)))

        mean = mean + u * (ratio / sd_diff)
        cov = cov - np.outer(u, u) * (ratio * (ratio + z_score) / var_diff)

    return mean, cov, log_prob

# %%
# the order isn't reported, so average over every possible order, weighted by its probability
# one room on screen: no order, nothing learned

def score_seen_order(event, layout, settings, mean, cov, reported, size, widths):
    _, _, order_items = on_screen(event, layout, settings)

    rated = []
    for rating in event["ratings"]:
        rated.append(layout["index"][rating["room"]])

    report_noise = []
    for a in rated:
        if reported[a]:
            report_noise.append(2 * settings["rep"] ** 2)
        else:
            report_noise.append(settings["tau"] ** 2 + settings["rep"] ** 2)

    # every possible outcome: (log probability, mean after, cov after)
    outcomes = []
    if order_items is None:
        outcomes.append((0.0, mean, cov))
    else:
        k = len(order_items)
        noise = [settings["sigma"] ** 2 * (1 + settings["gamma"] * (k - 1))] * k
        for order in itertools.permutations(range(k)):
            m_after, S_after, log_prob = order_update(mean, cov, order_items, noise, settings["kappa"], order)
            outcomes.append((log_prob, m_after, S_after))

    # score the ratings after under each outcome
    logs = []
    for log_prob, m_after, S_after in outcomes:
        log_ratings = 0.0
        for a, rating, var in zip(rated, event["ratings"], report_noise):
            diff = mid(rating["after"]) - m_after[a]
            log_ratings += -0.5 * diff ** 2 / var - 0.5 * math.log(var) - 0.5 * log_2pi
            model_sd = math.sqrt(max(S_after[a, a], 1e-9))
            log_ratings += log_density_width(width(rating["after"]), model_sd, settings["omega"])
        logs.append(log_prob + log_ratings)
    logs = np.array(logs)

    # log of the sum of probabilities (done safely)
    top = logs.max()
    ll = float(top + math.log(np.exp(logs - top).sum()))

    # the belief after: the mixture of outcomes, matched by one gaussian
    weights = np.exp(logs - top)
    weights = weights / weights.sum()

    new_mean = 0
    for weight, (_, m_after, _) in zip(weights, outcomes):
        new_mean = new_mean + weight * m_after

    new_cov = 0
    for weight, (_, m_after, S_after) in zip(weights, outcomes):
        spread = np.outer(m_after - new_mean, m_after - new_mean)
        new_cov = new_cov + weight * (S_after + spread)

    for a, rating in zip(rated, event["ratings"]):
        widths.append((width(rating["after"]), new_cov[a, a] / size))

    return ll, new_mean, new_cov

# %%
# one pass over a person's screens, for a given prior mean M and prior size

def one_pass(model, settings, person, layout, M, size):
    cov = prior_covariance(layout, settings, size)
    mean = np.zeros(layout["size"])
    mean[:layout["n_rooms"]] = M

    # rooms whose current expectation is a reported middle
    reported = np.zeros(layout["n_rooms"], dtype=bool)

    total = 0.0
    parts = []
    texts = []
    widths = []

    for event in person["events"]:
        ll = score_text_ranges(event, layout, settings, mean, cov, reported, M, size, texts, widths)

        if model["order"]:
            ll_seen, mean, cov = score_seen_order(event, layout, settings, mean, cov, reported, size, widths)
        else:
            ll_seen, mean, cov = score_seen_numbers(event, layout, settings, mean, cov, reported, size, widths)
        ll += ll_seen

        # the reported middles after, at face value
        for rating in event["ratings"]:
            a = layout["index"][rating["room"]]
            mean[a] = mid(rating["after"])
            reported[a] = True

        total += ll
        parts.append(ll)

    return total, parts, texts, widths

# %%
# 10. the person's prior

# zhi-xuan's baseline (22 oct): mean of the text middles, average precision of the text widths
# used as they are, both bias the fit (c fits as 0 when it is really 0.2):
#   most text ranges come after some learning, so they are already narrower and shifted
#   a wrong mean shifts every unrated room by the same amount, which looks exactly like c
# so instead
#   size: fitted from all the person's ranges, each divided by the share of prior variance
#         left at that moment (on the log scale), times lam
#   mean M: integrated out (flat prior per person)

def text_ranges(person):
    ranges = []
    for event in person["events"]:
        for rating in event["ratings"]:
            if rating["before"] is not None and rating["role"] != "original":
                ranges.append(rating["before"])
    return ranges

def baseline_prior(person):
    middles = []
    precisions = []
    for rng in text_ranges(person):
        middles.append(mid(rng))
        sd = width(rng) / (2 * z)
        precisions.append(1 / sd ** 2)
    return float(np.mean(middles)), float(1 / np.mean(precisions))

# %%
# the log likelihood is exactly quadratic in M (everything is gaussian and linear in M)
# so three passes at M0 - h, M0, M0 + h give the parabola  a (M - M0)^2 + b (M - M0) + y0
# and the integral over M of exp(parabola) is closed form:
#   peak + 0.5 log(pi / -a)

def person_loglik(model, settings, person, detail=False):
    layout = make_layout(person["rooms"])
    M0, baseline_size = baseline_prior(person)

    # size: one pass to get the share of prior variance left at each range
    _, _, _, widths = one_pass(model, settings, person, layout, M0, settings["lam"] * baseline_size)

    logs = []
    for w, share_left in widths:
        logs.append(2 * math.log(w / (2 * z)) - math.log(max(share_left, 1e-6)))
    size = settings["lam"] * math.exp(np.mean(logs))

    # the parabola in M
    h = 10.0
    y_low = one_pass(model, settings, person, layout, M0 - h, size)[0]
    y_mid = one_pass(model, settings, person, layout, M0, size)[0]
    y_high = one_pass(model, settings, person, layout, M0 + h, size)[0]

    a = (y_low + y_high - 2 * y_mid) / (2 * h * h)
    b = (y_high - y_low) / (2 * h)

    if a >= -1e-12:
        # no information about M (shouldn't happen)
        return y_mid

    peak = y_mid - b ** 2 / (4 * a)
    total = peak + 0.5 * math.log(math.pi / -a)

    if detail:
        best_M = M0 - b / (2 * a)
        _, parts, _, _ = one_pass(model, settings, person, layout, best_M, size)
        return total, {"parts": parts, "M": best_M, "size": size}

    return total

def group_loglik(model, theta, people):
    settings = unpack(model, theta)
    total = 0.0
    for person in people:
        total += person_loglik(model, settings, person)
    return total

# %%
# 11. simulating a participant

# the rooms used in the task

single_rooms = ["1234", "2311", "4122", "3443"]
preference_rooms = ["4232", "3313", "1141", "2424"]
feature_rooms = ["1223", "2431", "3312", "4144", "1442", "2214", "3133", "4321"]

# comparison rounds: 2 with one alternative, 2 with two
preference_alternatives = [1, 1, 2, 2]

# similar rooms in task 1 share 3, 2 and 0 options with the room seen
similar = [3, 2, 0]

# %%
# the rounds one participant gets (blocks in order: single, comparison, feature)

def design(rng):
    rounds = []

    # task 1: single rooms
    for t in rng.permutation(4):
        room = single_rooms[t]
        f = t % 4
        g1 = (f + 1) % 4
        g2 = (f + 2) % 4
        candidates = [
            change(room, [f], 1),
            change(room, [g1, g2], 2),
            change(room, [f, g1, g2], 3),
            change(room, [0, 1, 2, 3], 2)
        ]
        neighbours = []
        for n in candidates:
            if n_shared(n, room) in similar:
                neighbours.append(n)
        shuffled = []
        for i in rng.permutation(len(neighbours)):
            shuffled.append(neighbours[i])
        rounds.append(("single", room, shuffled))

    # task 2: comparisons
    for t in rng.permutation(4):
        room = preference_rooms[t]
        f = t % 4
        g1 = (f + 1) % 4
        g2 = (f + 2) % 4
        g3 = (f + 3) % 4
        alternatives = [change(room, [f, g1], 1), change(room, [g2, g3], 1)]
        alternatives = alternatives[:preference_alternatives[t]]
        rounds.append(("preference", room, alternatives))

    # task 3: features (one of two balanced sets of rooms)
    room_set = int(rng.integers(2))
    for t in rng.permutation(4):
        room = feature_rooms[4 * room_set + t]
        f = t
        versions = []
        for v in range(1, 5):
            if str(v) != room[f]:
                versions.append(room[:f] + str(v) + room[f + 1:])
        shuffled = []
        for i in rng.permutation(3):
            shuffled.append(versions[i])
        rounds.append(("feature", room, shuffled))

    return rounds

# %%
# a range on the slider: middle with noise, width 4 sd with log-normal noise
# whole points, between -50 and 50

def report(rng, expected, sd, settings):
    middle = expected + rng.normal(0, settings["rep"])
    w = 2 * z * sd * math.exp(rng.normal(0, settings["omega"]))
    low = round(middle - w / 2)
    high = round(middle + w / 2)
    low = max(-50, min(50, low))
    high = max(-50, min(50, high))
    return (float(min(low, high)), float(max(low, high)))

# %%
# one simulated participant
# their prior: mean M (varies across people) plus room-specific expectations (sd tau)
# prior size prior_sd^2 (varies across people)
# their true liking is drawn from their own prior

def simulate_person(model, settings, rng, pid="sim", mean_sd=10.0, prior_sd=12.0, prior_sd_spread=0.2):
    rounds = design(rng)

    rooms = []
    for kind, room, others in rounds:
        for r in [room] + others:
            if r not in rooms:
                rooms.append(r)
    layout = make_layout(rooms)

    M = rng.normal(5.0, mean_sd)
    size = (prior_sd * math.exp(rng.normal(0, prior_sd_spread))) ** 2

    state = {}
    state["cov"] = prior_covariance(layout, settings, size)
    state["mean"] = np.zeros(layout["size"])
    state["mean"][:layout["n_rooms"]] = M + rng.normal(0, settings["tau"], layout["n_rooms"])

    # the true liking of every room (and option part)
    truth = rng.multivariate_normal(state["mean"], state["cov"] + 1e-9 * np.eye(layout["size"]))

    def see(event, n_on_screen):
        seen, noise, order_items = on_screen(event, layout, settings)
        mean = state["mean"]
        cov = state["cov"]

        if not model["order"]:
            H = np.array(seen)
            impressions = truth[H] + rng.normal(0, np.sqrt(noise))
            C = cov[np.ix_(H, H)] + np.diag(noise)
            gain = cov[:, H] @ np.linalg.inv(C)
            state["mean"] = mean + gain @ (impressions - mean[H])
            state["cov"] = cov - gain @ cov[H, :]
        elif order_items is not None:
            noise_order = [settings["sigma"] ** 2 * (1 + settings["gamma"] * (n_on_screen - 1))] * len(order_items)
            impressions = truth[order_items] + rng.normal(0, np.sqrt(noise_order))
            order = list(np.argsort(-impressions))
            state["mean"], state["cov"], _ = order_update(mean, cov, order_items, noise_order, 1.0, order)

    def rate(room):
        i = layout["index"][room]
        sd = math.sqrt(max(state["cov"][i, i], 1e-9))
        return report(rng, state["mean"][i], sd, settings)

    def new_event(kind, block, ratings, feature=None, original=None):
        return {"kind": kind, "block": block, "ratings": ratings, "feature": feature, "original": original}

    events = []
    for kind, room, others in rounds:
        if kind == "single":
            before = rate(room)
            see(new_event("single", "single", [{"room": room}]), 1)
            ratings = [{"room": room, "role": "shown", "before": before, "after": rate(room)}]
            for n in others:
                ratings.append({"room": n, "role": "neighbour", "before": None, "after": rate(n)})
            events.append(new_event("single", "single", ratings))
            continue

        # first step of comparison and feature rounds: see the room
        base = new_event("base", kind, [{"room": room, "role": "shown", "before": None, "after": None}])
        see(base, 1)
        first = rate(room)
        base["ratings"][0]["after"] = first
        events.append(base)

        if kind == "preference":
            befores = []
            for a in others:
                befores.append(rate(a))
            ratings = [{"room": room, "role": "original", "before": first, "after": None}]
            for a, b in zip(others, befores):
                ratings.append({"room": a, "role": "shown", "before": b, "after": None})
            event = new_event("preference", kind, ratings, original=room)
            see(event, 1 + len(others))
            for rating in event["ratings"]:
                rating["after"] = rate(rating["room"])
            events.append(event)
        else:
            for i in range(4):
                if others[0][i] != room[i]:
                    f = i
                    break
            befores = []
            for v in others:
                befores.append(rate(v))
            ratings = []
            for v, b in zip(others, befores):
                ratings.append({"room": v, "role": "shown", "before": b, "after": None})
            event = new_event("feature", kind, ratings, feature=f, original=room)
            see(event, 4)
            for rating in event["ratings"]:
                rating["after"] = rate(rating["room"])
            events.append(event)

    person = make_person(pid, events)
    person["true_prior"] = (M, size)
    return person

def simulate_group(model, settings, n, seed=0):
    rng = np.random.default_rng(seed)
    people = []
    for i in range(n):
        people.append(simulate_person(model, settings, rng, pid=f"sim{i}"))
    return people

# %%
# look at one simulated person

true_settings = {
    "c": 0.2, "w": np.full(4, 0.08), "d": 0.48,
    "lam": 1.0, "sigma": 5.8, "gamma": 0.5, "r": 0.5,
    "kappa": 1.0, "rep": 3.0, "omega": 0.3, "tau": 8.0
}

people = simulate_group(models["M4"], true_settings, 4, seed=1)

for event in people[0]["events"][:5]:
    print(event["kind"])
    for rating in event["ratings"]:
        print("   ", rating["room"], rating["role"], rating["before"], rating["after"])

# %%
# its log likelihood under each model, at the true settings

for key in ["M1", "M2", "M3", "M4", "M5", "M7", "M8"]:
    model = models[key]
    settings = unpack(model, pack(model, true_settings)) # as close as that model can get
    print(key, round(person_loglik(model, settings, people[0]), 2))

# %%
# 12. fitting

# one set of settings for everyone, by maximum likelihood
# l-bfgs from a starting point

def fit(model, people, starts=None, maxiter=200):
    if starts is None:
        second_start = {
            "c": 0.3, "w": np.full(4, 0.05), "d": 0.5,
            "lam": 1.5, "sigma": 4.0, "gamma": 0.2, "r": 0.3,
            "kappa": 1.0, "rep": 2.0, "omega": 0.4, "tau": 10.0
        }
        starts = [pack(model, default_settings), pack(model, second_start)]

    def negative_loglik(theta):
        return -group_loglik(model, theta, people)

    best = None
    for start in starts:
        try:
            result = minimize(negative_loglik, start, method="L-BFGS-B", options={"maxiter": maxiter, "eps": 1e-4})
        except Exception:
            continue
        if best is None or result.fun < best.fun:
            best = result

    return {
        "model": model["name"],
        "theta": best.x,
        "settings": unpack(model, best.x),
        "loglik": -float(best.fun),
        "converged": bool(best.success)
    }

# %%
# cross-validation by person
# fit on everyone except one group, score the held-out group, for every group

def cross_validate(model, people, folds=5, seed=0):
    rng = np.random.default_rng(seed)
    order = rng.permutation(len(people))
    groups = np.array_split(order, folds)

    held_out = np.zeros(len(people))
    for group in groups:
        test = set(group)
        train = []
        for i in order:
            if i not in test:
                train.append(people[i])

        result = fit(model, train)

        for i in group:
            held_out[i] = person_loglik(model, result["settings"], people[i])

    return held_out

# %%
# picking a model
# rank by summed held-out log likelihood
# standard error of each model's gap to the best, paired over people
# pick the simplest model within one standard error of the best

simplicity = ["M1", "M2", "M3", "M8", "M4", "M5"] # fewest settings first; m7 isn't nested in these

def compare(held_out):
    totals = {}
    for key, values in held_out.items():
        totals[key] = float(np.sum(values))
    best = max(totals, key=totals.get)

    rows = []
    for key in held_out:
        gap = np.asarray(held_out[key]) - np.asarray(held_out[best])
        se = float(np.std(gap, ddof=1) * math.sqrt(len(gap)))
        rows.append({"model": key, "held_out": totals[key], "behind_best": float(gap.sum()), "se": se})

    if best == "M7":
        return rows, best, best

    within = []
    for row in rows:
        if row["model"] != "M7" and -row["behind_best"] <= row["se"]:
            within.append(row["model"])

    pick = min(within, key=simplicity.index)
    return rows, best, pick

# %%
# 13. checking this notebook against study1model.py
# same people, same settings: the log likelihoods should agree

import study1model as sm

def to_sm_person(person):
    events = []
    for event in person["events"]:
        ratings = []
        for rating in event["ratings"]:
            ratings.append(sm.Rating(rating["room"], rating["role"], rating["before"], rating["after"]))
        events.append(sm.Event(event["kind"], event["block"], ratings, event["feature"], event["original"]))
    return sm.Person(person["pid"], events)

for key in ["M1", "M2", "M3", "M4", "M5", "M7", "M8"]:
    model = models[key]
    settings = unpack(model, pack(model, true_settings))
    sm_params = sm.unpack(sm.MODELS[key], pack(model, true_settings))

    biggest_gap = 0.0
    for person in people:
        mine = person_loglik(model, settings, person)
        theirs = sm.person_loglik(sm.MODELS[key], sm_params, to_sm_person(person))
        biggest_gap = max(biggest_gap, abs(mine - theirs))
    print(key, "biggest difference:", biggest_gap)

# %%
# the simulator too: same seed, same people

sm_true = sm.Params(c=0.2, w=np.full(4, 0.08), d=0.48, lam=1.0, sigma=5.8, gamma=0.5, r=0.5,
                    kappa=1.0, rep=3.0, omega=0.3, tau=8.0)
sm_people = sm.simulate_group(sm.MODELS["M4"], sm_true, 4, seed=1)

same = True
for mine, theirs in zip(people, sm_people):
    for my_event, their_event in zip(mine["events"], theirs.events):
        for my_rating, their_rating in zip(my_event["ratings"], their_event.ratings):
            if my_rating["before"] != their_rating.before or my_rating["after"] != their_rating.after:
                same = False

same
