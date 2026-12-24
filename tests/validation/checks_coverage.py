"""Coverage of 95% intervals. Every data generator here is written for this validation."""

import numpy as np
import plan
from common import binary_moments, rng
from scipy.stats import norm

from explab.stats import adjust, iv, proportions, ratio, sequential
from explab.stats.moments import Moments

CHUNKS = 4
PER_CHUNK = plan.COVERAGE_RUNS // CHUNKS


def _inside(interval, truth):
    return interval[0] <= truth <= interval[1]


def proportion_chunk(name, chunk):
    cfg = plan.PROPORTION_CONFIGS[name]
    g = rng(100 + list(plan.PROPORTION_CONFIGS).index(name), chunk)
    cc = g.binomial(cfg["nc"], cfg["pc"], PER_CHUNK)
    ct = g.binomial(cfg["nt"], cfg["pt"], PER_CHUNK)
    hits = {"DIFF": 0, "LIFT": 0}
    for c, t in zip(cc, ct, strict=True):
        got = proportions.compare_proportions(
            control_conversions=int(c),
            control_users=cfg["nc"],
            treatment_conversions=int(t),
            treatment_users=cfg["nt"],
        )
        hits["DIFF"] += _inside(got.difference_ci, cfg["pt"] - cfg["pc"])
        hits["LIFT"] += _inside(got.relative_lift_ci, cfg["pt"] / cfg["pc"] - 1)
    return hits


def iv_chunk(name, chunk):
    cfg = plan.IV_CONFIGS[name]
    g = rng(120 + list(plan.IV_CONFIGS).index(name), chunk)
    s, pn, pk, effect = cfg["exposed"], cfg["p_never"], cfg["p_complier"], cfg["effect"]
    nt = round(cfg["n"] * cfg["share_t"])
    nc = cfg["n"] - nt
    control = g.binomial(nc, (1 - s) * pn + s * pk, PER_CHUNK)
    cells = g.multinomial(
        nt, [(1 - s) * (1 - pn), (1 - s) * pn, s * (1 - pk - effect), s * (pk + effect)], PER_CHUNK
    )
    hits = {"ITT": 0, "CACE": 0}
    for yc, (u0, u1, e0, e1) in zip(control, cells, strict=True):
        mc = binary_moments(nc, yc)
        exposed, unexposed = binary_moments(e0 + e1, e1), binary_moments(u0 + u1, u1)
        itt = iv.intention_to_treat(binary_moments(nt, e1 + u1), mc, "visit")
        cace = iv.complier_effect(
            treatment_exposed=exposed,
            treatment_unexposed=unexposed,
            control_unexposed=mc,
            outcome="visit",
        )
        hits["ITT"] += _inside(itt.ci, s * effect)
        hits["CACE"] += _inside(cace.ci, effect)
    return hits


def _sigmoid(v):
    return 1 / (1 + np.exp(-v))


def _binary_probability(x1, x2, treated):
    return _sigmoid((-2.6 + 1.2 * x1 if treated else -3.0 + x1) + 0.3 * x2)


def adjust_truth(kind):
    if kind == "continuous":
        return 0.5
    nodes, weights = np.polynomial.hermite_e.hermegauss(80)
    weights = weights / weights.sum()
    x1, x2 = np.meshgrid(nodes, nodes, indexing="ij")
    gap = _binary_probability(x1, x2, True) - _binary_probability(x1, x2, False)
    return float(weights @ gap @ weights)


def adjust_arm(g, kind, n, treated):
    """Columns x1, x2, y with effects that differ between people."""
    if kind == "continuous":
        x1, x2 = g.exponential(size=n) - 1, g.normal(size=n)
        y = 1 + x1 + 0.5 * x2**2 + treated * (0.5 + 0.8 * x1) + g.normal(size=n)
    else:
        x1, x2 = g.normal(size=n), g.normal(size=n)
        y = (g.random(n) < _binary_probability(x1, x2, treated)).astype(float)
    return np.column_stack([x1, x2, y])


def adjust_chunk(name, chunk):
    cfg = plan.ADJUST_CONFIGS[name]
    g = rng(140 + list(plan.ADJUST_CONFIGS).index(name), chunk)
    nt = round(cfg["n"] * cfg["share_t"])
    nc = cfg["n"] - nt
    truth = adjust_truth(cfg["kind"])
    z = norm.isf(0.025)
    hits = {"CUPED": 0, "LIN": 0, "LINFIXED": 0}
    columns = ("x1", "x2", "y")
    for _ in range(PER_CHUNK):
        mt = Moments.from_array(adjust_arm(g, cfg["kind"], nt, True), columns)
        mc = Moments.from_array(adjust_arm(g, cfg["kind"], nc, False), columns)
        cup = adjust.cuped(mt, mc, "y", "x1")
        lin = adjust.lin_regression(mt, mc, "y", ["x1", "x2"])
        hits["CUPED"] += _inside(cup.ci, truth)
        hits["LIN"] += _inside(lin.ci, truth)
        hits["LINFIXED"] += abs(lin.estimate - truth) <= z * lin.standard_error_fixed_mean
    return hits


def _session_rate(sessions):
    return 0.02 + 0.10 * (1 - np.exp(-(sessions - 1) / 5))


def ratio_truth():
    """Exact ratio for sessions = 1 + geometric failures (p = 0.25)."""
    s = np.arange(1, 600)
    weight = 0.25 * 0.75 ** (s - 1)
    return float(np.sum(weight * s * _session_rate(s)) / np.sum(weight * s))


def ratio_arm(g, n, lift):
    sessions = 1 + g.negative_binomial(1, 0.25, n)
    mean = _session_rate(sessions) * (1 + lift)
    converting = g.binomial(sessions, g.beta(5 * mean, 5 * (1 - mean)))
    return sessions, converting


def ratio_chunk(name, chunk):
    cfg = plan.RATIO_CONFIGS[name]
    g = rng(160 + list(plan.RATIO_CONFIGS).index(name), chunk)
    base = ratio_truth()
    hits = {"RARM": 0, "RDIFF": 0, "RLIFT": 0}
    for _ in range(PER_CHUNK):
        arms = []
        for n, lift in ((cfg["nc"], 0.0), (cfg["nt"], cfg["lift"])):
            s, y = ratio_arm(g, n, lift)
            arms.append(ratio.ratio_from_users(sessions=s, converting_sessions=y))
        got = ratio.compare_ratios(*arms)
        hits["RARM"] += _inside(arms[0].ci, base)
        hits["RDIFF"] += _inside(got.difference_ci, base * cfg["lift"])
        hits["RLIFT"] += _inside(got.relative_lift_ci, cfg["lift"])
    return hits


def rci_chunk(name, chunk):
    cfg = plan.RCI_CONFIGS[name]
    g = rng(180 + list(plan.RCI_CONFIGS).index(name), chunk)
    looks, m, pc, pt = cfg["looks"], cfg["per_look"], cfg["pc"], cfg["pt"]
    bounds = sequential.sequential_boundaries([(i + 1) / looks for i in range(looks)])
    users = m * np.arange(1, looks + 1)
    rc = g.binomial(m, pc, (PER_CHUNK, looks)).cumsum(axis=1) / users
    rt = g.binomial(m, pt, (PER_CHUNK, looks)).cumsum(axis=1) / users
    estimate = rt - rc
    se = np.sqrt(rc * (1 - rc) / users + rt * (1 - rt) / users)
    hits = {
        "RCI": 0,
        "NAIVECI": int(np.all(np.abs(estimate - (pt - pc)) <= 1.959964 * se, axis=1).sum()),
    }
    for est, err in zip(estimate, se, strict=True):
        intervals = sequential.repeated_confidence_intervals(est, err, bounds)
        hits["RCI"] += all(i.lower <= pt - pc <= i.upper for i in intervals)
    return hits


FAMILIES = {
    "proportion": (proportion_chunk, plan.PROPORTION_CONFIGS),
    "iv": (iv_chunk, plan.IV_CONFIGS),
    "adjust": (adjust_chunk, plan.ADJUST_CONFIGS),
    "ratio": (ratio_chunk, plan.RATIO_CONFIGS),
    "rci": (rci_chunk, plan.RCI_CONFIGS),
}
# code suffix -> (description, has the section 9 threshold)
LABELS = {
    "DIFF": ("Hiệu hai tỷ lệ", True),
    "LIFT": ("Mức tăng tương đối", True),
    "ITT": ("ITT", True),
    "CACE": ("CACE", True),
    "CUPED": ("CUPED", True),
    "LIN": ("Hồi quy Lin", True),
    "LINFIXED": ("Lin, bỏ phần sai số do ước lượng trung bình (đối chứng)", False),
    "RARM": ("Chỉ số tỷ lệ, một nhóm", True),
    "RDIFF": ("Chỉ số tỷ lệ, hiệu hai nhóm", True),
    "RLIFT": ("Chỉ số tỷ lệ, mức tăng tương đối", True),
    "RCI": ("Khoảng lặp của biên tuần tự, phủ đồng thời mọi lần nhìn", True),
    "NAIVECI": ("Khoảng 1,96 ở mọi lần nhìn, phủ đồng thời (đối chứng)", False),
}
