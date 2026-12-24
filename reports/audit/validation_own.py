"""Independent re-simulation of headline validation figures, with seeds of our own.

Population settings come from the published descriptions; every estimator and interval is
written here with numpy/scipy (the conditional likelihood ratio test is the one used for the
Criteo segments). Exact cell counts or sufficient statistics replace row-level draws where
that is equivalent.
"""

from __future__ import annotations

import sys

import numpy as np
from common import load, save
from criteo_stats import clr_p, lambda_parts
from scipy import stats
from scipy.special import expit
from sequential import equal_looks, spent_obf, walk

SEED = 909_113
Z = stats.norm.isf(0.025)


def covered(estimate, se, truth) -> float:
    return float(np.mean(np.abs(estimate - truth) <= Z * se))


# --- coverage of fixed-sample intervals ------------------------------------------------------


def proportions(rng, runs: int) -> dict:
    out = {}
    for name, pc, pt, nc, nt in (
        ("balanced", 0.05, 0.055, 20_000, 20_000),
        ("rare_85_15", 0.022, 0.0245, 15_000, 85_000),
    ):
        xc, xt = rng.binomial(nc, pc, runs), rng.binomial(nt, pt, runs)
        a, b = xc / nc, xt / nt
        se = np.sqrt(a * (1 - a) / nc + b * (1 - b) / nt)
        out[f"difference_{name}"] = covered(b - a, se, pt - pc)
    for name, share in (("balanced", 0.5), ("85_15", 0.85)):
        total = 40_000 if share == 0.5 else 100_000
        nt = int(total * share)
        nc = total - nt
        pc, pt = (0.05, 0.055) if share == 0.5 else (0.022, 0.0245)
        xc, xt = rng.binomial(nc, pc, runs), rng.binomial(nt, pt, runs)
        a, b = xc / nc, xt / nt
        se = np.sqrt((1 - a) / xc + (1 - b) / xt)
        out[f"relative_lift_{name}"] = covered(np.log(b / a), se, np.log(pt / pc))
    return out


def instrument(rng, runs: int) -> dict:
    """ITT and CACE; only treated compliers see the ad."""
    out = {}
    for name, n, share_t, q, p_never, p_comp, effect in (
        ("rare_85_15", 200_000, 0.85, 0.04, 0.02, 0.25, 0.10),
        ("balanced", 20_000, 0.5, 0.3, 0.05, 0.20, 0.05),
    ):
        nt = int(round(n * share_t))
        nc = n - nt
        # treatment cells: (seen, converted)
        cells = [
            q * (p_comp + effect),
            q * (1 - p_comp - effect),
            (1 - q) * p_never,
            (1 - q) * (1 - p_never),
        ]
        t = rng.multinomial(nt, cells, size=runs).astype(float)
        y_t = (t[:, 0] + t[:, 2]) / nt
        d_t = (t[:, 0] + t[:, 1]) / nt
        xc = rng.binomial(nc, q * p_comp + (1 - q) * p_never, runs)
        y_c = xc / nc
        itt = y_t - y_c
        var_y = y_t * (1 - y_t) / (nt - 1) + y_c * (1 - y_c) / (nc - 1)
        var_d = d_t * (1 - d_t) / (nt - 1)
        cov = (t[:, 0] / nt - y_t * d_t) / (nt - 1)
        cace = itt / d_t
        cace_se = np.sqrt(var_y - 2 * cace * cov + cace**2 * var_d) / d_t
        out[f"itt_{name}"] = covered(itt, np.sqrt(var_y), q * effect)
        out[f"cace_{name}"] = covered(cace, cace_se, effect)
    return out


def repeated_intervals(rng, runs: int) -> dict:
    out = {}
    for looks, per_look in ((5, 4_000), (14, 1_500)):
        bounds = np.asarray(walk(equal_looks(looks), spending=spent_obf)[2])
        half = per_look // 2
        xc = rng.binomial(half, 0.10, (runs, looks)).cumsum(axis=1)
        xt = rng.binomial(half, 0.11, (runs, looks)).cumsum(axis=1)
        n = half * np.arange(1, looks + 1)
        a, b = xc / n, xt / n
        gap = np.abs(b - a - 0.01) / np.sqrt(a * (1 - a) / n + b * (1 - b) / n)
        out[f"obrien_fleming_{looks}"] = float((gap <= bounds).all(axis=1).mean())
        out[f"fixed_1_96_{looks}"] = float((gap <= Z).all(axis=1).mean())
    return out


# --- verdict rules under no effect -----------------------------------------------------------


def verdicts(rng, runs: int) -> dict:
    out = {}
    for looks, share in ((1, 0.5), (1, 0.85), (14, 0.5), (14, 0.85)):
        day = 42_000 // looks
        nt = rng.binomial(day, share, (runs, looks))
        nc = day - nt
        xt, xc = rng.binomial(nt, 0.05), rng.binomial(nc, 0.05)
        nt, nc, xt, xc = (v.cumsum(axis=1) for v in (nt, nc, xt, xc))
        a, b = xc / nc, xt / nt
        z = (b - a) / np.sqrt(a * (1 - a) / nc + b * (1 - b) / nt)
        bounds = (
            np.array([Z])
            if looks == 1
            else np.asarray(walk(equal_looks(looks), spending=spent_obf)[2])
        )
        total = nt + nc
        srm = (nt - share * total) ** 2 / (total * share * (1 - share))
        alarm = (np.abs(z) > bounds) & (stats.chi2.sf(srm, 1) >= 0.001)
        first = alarm.argmax(axis=1)
        sign = z[np.arange(runs), first] > 0
        any_alarm = alarm.any(axis=1)
        out[f"looks{looks}_share{int(share * 100)}"] = {
            "either": float(any_alarm.mean()),
            "ship": float((any_alarm & sign).mean()),
            "harm": float((any_alarm & ~sign).mean()),
        }
    return out


# --- sessions analysed per session while people are randomised --------------------------------


def session_cells(mean_sessions, low, high, kappa):
    """Joint probability of (sessions, converting sessions) for one person."""
    largest = int(np.ceil(np.log(1e-12) / np.log1p(-1 / mean_sessions)))
    sessions, converting, weight = [], [], []
    for s in range(1, largest + 1):
        mu = low + (high - low) * (1 - np.exp(-(s - 1) / 5))
        x = np.arange(s + 1)
        p = stats.betabinom.pmf(x, s, mu * kappa, (1 - mu) * kappa)
        keep = p > 1e-13
        sessions.append(np.full(keep.sum(), s))
        converting.append(x[keep])
        weight.append((1 / mean_sessions) * (1 - 1 / mean_sessions) ** (s - 1) * p[keep])
    s, x, w = (np.concatenate(v) for v in (sessions, converting, weight))
    return s.astype(float), x.astype(float), w / w.sum()


def session_alarms(rng, runs: int) -> dict:
    out = {}
    for name, cells in (("default", (4.0, 0.02, 0.12, 5.0)), ("mild", (2.0, 0.06, 0.08, 20.0))):
        s, x, w = session_cells(*cells)
        hits = np.zeros(2)
        done = 0
        while done < runs:
            m = min(2_000, runs - done)
            done += m
            n_t = rng.binomial(10_000, 0.5, m)
            arms = []
            for n in (n_t, 10_000 - n_t):
                counts = rng.multinomial(n, w).astype(float)
                total_s, total_x = counts @ s, counts @ x
                ratio = total_x / total_s
                squares = (
                    counts @ x**2 - 2 * ratio * (counts @ (x * s)) + ratio**2 * (counts @ s**2)
                )
                delta = squares / (n - 1) * n / total_s**2
                naive = ratio * (1 - ratio) / total_s
                arms.append((ratio, delta, naive))
            (a, va, na), (b, vb, nb) = arms
            hits[0] += (np.abs(a - b) > Z * np.sqrt(va + vb)).sum()
            hits[1] += (np.abs(a - b) > Z * np.sqrt(na + nb)).sum()
        out[name] = {"delta": float(hits[0] / runs), "session": float(hits[1] / runs)}
    return out


# --- the two failing diagnosis cases ----------------------------------------------------------

SHIFT = np.array([0.6, 0.4, 0.3, 0.1, 0.0])
WEIGHT = np.array([0.5, 0.3, 0.0, 0.0, 0.6])
NODES, WEIGHTS = np.polynomial.hermite_e.hermegauss(120)
WEIGHTS = WEIGHTS / WEIGHTS.sum()


def kept_moments(mean, extra: float, keep_negative: float = 0.1):
    """P(kept), E[x | kept], Cov[x | kept] for x ~ N(mean, I), kept if y=1 or by luck."""
    length = np.linalg.norm(WEIGHT)
    unit = WEIGHT / length
    outcome = expit(-3 + mean @ WEIGHT + length * NODES) + extra
    k = keep_negative + (1 - keep_negative) * outcome
    m0, m1, m2 = WEIGHTS @ k, WEIGHTS @ (k * NODES), WEIGHTS @ (k * NODES**2)
    shift = unit * m1 / m0
    second = (np.eye(5) - np.outer(unit, unit)) + np.outer(unit, unit) * m2 / m0
    return m0, mean + shift, second - np.outer(shift, shift)


def verdict_of(groups) -> str:
    parts = lambda_parts(groups)
    has_zero, has_one = clr_p(0.0, parts) >= 0.01, clr_p(1.0, parts) >= 0.01
    if min(g[0] for g in groups.values()) < 30 or (has_zero and has_one):
        return "not_distinguishable"
    if has_one:
        return "consistent"
    return "control_missing" if has_zero else "anomalous"


def label_sampled(rng, runs: int, share: float = 0.02) -> dict:
    exposed_mean, other_mean = SHIFT, -share * SHIFT / (1 - share)
    treated_e = kept_moments(exposed_mean, 0.1)
    treated_u = kept_moments(other_mean, 0.0)
    control_e = kept_moments(exposed_mean, 0.0)
    control_u = treated_u
    tally: dict[str, int] = {}
    for _ in range(runs):
        n_exposed = rng.binomial(7_000_000, share)
        sizes = (
            rng.binomial(n_exposed, treated_e[0]),
            rng.binomial(7_000_000 - n_exposed, treated_u[0]),
        )
        groups = {}
        for key, n, (_, mean, cov) in zip("EU", sizes, (treated_e, treated_u), strict=False):
            groups[key] = (n, rng.multivariate_normal(mean, cov / n), cov)
        c_exposed = rng.binomial(1_400_000, share)
        n_ce = rng.binomial(c_exposed, control_e[0])
        n_cu = rng.binomial(1_400_000 - c_exposed, control_u[0])
        n = n_ce + n_cu
        m_e = rng.multivariate_normal(control_e[1], control_e[2] / n_ce)
        m_u = rng.multivariate_normal(control_u[1], control_u[2] / n_cu)
        a = n_ce / n
        gap = control_e[1] - control_u[1]
        cov = a * control_e[2] + (1 - a) * control_u[2] + a * (1 - a) * np.outer(gap, gap)
        groups["C"] = (n, a * m_e + (1 - a) * m_u, cov)
        verdict = verdict_of(groups)
        tally[verdict] = tally.get(verdict, 0) + 1
    return {k: v / runs for k, v in tally.items()}


def small_sample(rng, runs: int) -> dict:
    """20,000 people, correct assignment, 3% of treatment exposed."""
    shift = np.array([0.8, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1, 0.05, 0.0, 0.0, 0.0, 0.0])
    tally: dict[str, int] = {}
    for _ in range(runs):
        treated = rng.random(20_000) < 0.85
        would_see = rng.random(20_000) < 0.03
        x = rng.standard_normal((20_000, 12))
        x[would_see] += shift
        groups = {}
        masks = (treated & would_see, treated & ~would_see, ~treated)
        for key, mask in zip("EUC", masks, strict=False):
            part = x[mask]
            groups[key] = (len(part), part.mean(axis=0), np.cov(part.T))
        verdict = verdict_of(groups)
        tally[verdict] = tally.get(verdict, 0) + 1
    return {k: v / runs for k, v in tally.items()}


def main(only: tuple[str, ...] = ()) -> None:
    streams = [np.random.default_rng([SEED, i]) for i in range(7)]
    out = load("validation_own") if only else {}
    jobs = (
        ("proportions", proportions, 200_000),
        ("instrument", instrument, 200_000),
        ("repeated_intervals", repeated_intervals, 100_000),
        ("verdicts", verdicts, 100_000),
        ("sessions", session_alarms, 40_000),
        ("label_sampled", label_sampled, 2_000),
        ("small_sample", small_sample, 2_000),
    )
    for (name, job, runs), rng in zip(jobs, streams, strict=False):
        if only and name not in only:
            continue
        out[name] = {"runs": runs, "result": job(rng, runs)}
        print(name, out[name], flush=True)
        save("validation_own", out)


if __name__ == "__main__":
    main(tuple(sys.argv[1:]))
