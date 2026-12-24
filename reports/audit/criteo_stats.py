"""Every Criteo estimate, recomputed from the moments with numpy/scipy only."""

from __future__ import annotations

import numpy as np
from common import WORK, load, save
from scipy import integrate, optimize, special, stats

SEGMENTS = "ABCDEFGH"
VISIT, CONV, EXPOSED = 12, 13, 14
OUTCOMES = {"visit": VISIT, "conversion": CONV}
Z = stats.norm.isf(0.025)

_DATA = np.load(WORK / "moments.npz")
COUNT, TOTAL, CROSS, OFFSET = (_DATA[k] for k in ("count", "total", "cross", "offset"))


def cell(segs, groups, weight: float = 1.0):
    """n, means and sample covariance; a non-visitor counts `weight` times."""
    idx = [SEGMENTS.index(s) for s in segs]
    # an infinite weight keeps only non-visitors, each counted once
    w = np.array([1.0, 0.0]) if np.isinf(weight) else np.array([weight, 1.0])
    n = sum(COUNT[s, g, y] * w[y] for s in idx for g in groups for y in range(2))
    t = sum(TOTAL[s, g, y] * w[y] for s in idx for g in groups for y in range(2))
    c = sum(CROSS[s, g, y] * w[y] for s in idx for g in groups for y in range(2))
    mean = t / n
    cov = (c - n * np.outer(mean, mean)) / (n - 1)
    full = mean.copy()
    full[:12] += OFFSET
    return n, full, cov


def arms(segs, weight: float = 1.0):
    return {
        "C": cell(segs, [0], weight),
        "U": cell(segs, [1], weight),
        "E": cell(segs, [2], weight),
        "T": cell(segs, [1, 2], weight),
        "not_E": cell(segs, [0, 1], weight),
    }


def smd(a, b):
    va, vb = np.diag(a[2])[:12], np.diag(b[2])[:12]
    return (a[1][:12] - b[1][:12]) / np.sqrt((va + vb) / 2)


def balance(a, b):
    d = a[1][:12] - b[1][:12]
    v = a[2][:12, :12] / a[0] + b[2][:12, :12] / b[0]
    q = float(d @ np.linalg.solve(v, d))
    return q, float(stats.chi2.sf(q, np.linalg.matrix_rank(v)))


def wald(p, n):
    half = Z * np.sqrt(p * (1 - p) / n)
    return [p, p - half, p + half]


# --- lambda: minimum-distance estimate and the conditional likelihood ratio set -----------


def lambda_parts(groups):
    (ne, xe, se), (nu, xu, su), (nc, xc, sc) = groups["E"], groups["U"], groups["C"]
    p = ne / (ne + nu)
    vp = p * (1 - p) / (ne + nu)
    ve, vu, vc = se[:12, :12] / ne, su[:12, :12] / nu, sc[:12, :12] / nc
    a, b = (xc - xu)[:12], (xe - xc)[:12]
    g0, h = (1 - p) * a, p * b
    s00 = (1 - p) ** 2 * (vc + vu) + vp * np.outer(a, a)
    s11 = p**2 * (ve + vc) + vp * np.outer(b, b)
    s01 = -p * (1 - p) * vc - vp * np.outer(a, b)
    return g0, h, s00, s01, s11


def ar_stat(lam, parts):
    g0, h, s00, s01, s11 = parts
    f = g0 - lam * h
    omega = s00 - lam * (s01 + s01.T) + lam**2 * s11
    return float(f @ np.linalg.solve(omega, f))


def clr_p(lam, parts):
    g0, h, s00, s01, s11 = parts
    k = len(g0)
    f = g0 - lam * h
    omega = s00 - lam * (s01 + s01.T) + lam**2 * s11
    cov_qf = -s01.T + lam * s11  # Cov(-h, g0 - lam h)
    wf = np.linalg.solve(omega, f)
    d = -h - cov_qf @ wf
    var_d = s11 - cov_qf @ np.linalg.solve(omega, cov_qf.T)
    ar = float(f @ wf)
    k_stat = float(d @ wf) ** 2 / float(d @ np.linalg.solve(omega, d))
    rk = float(d @ np.linalg.solve(var_d, d))
    j = ar - k_stat
    lr = 0.5 * (ar - rk + np.sqrt(max((ar + rk) ** 2 - 4 * j * rk, 0.0)))
    if lr <= 0:
        return 1.0
    const = np.exp(special.gammaln(k / 2) - special.gammaln((k - 1) / 2)) / np.sqrt(np.pi)

    def inner(s):
        arg = (rk + lr) / (1 + rk * s * s / lr)
        return stats.chi2.sf(arg, k) * (1 - s * s) ** ((k - 3) / 2)

    # 1 - 2K int F = 2K int (1 - F) because the weight integrates to 1/(2K)
    value = integrate.quad(inner, 0, 1, limit=200, points=[min(np.sqrt(lr / max(rk, lr)), 0.999)])
    return float(2 * const * value[0])


def clr_set(parts, centre, level):
    """End points of the accepted set around the estimate."""
    alpha = 1 - level
    ends = []
    for direction in (-1.0, 1.0):
        step, inside = 0.005, centre
        while True:
            probe = inside + direction * step
            if clr_p(probe, parts) < alpha:
                break
            inside, step = probe, step * 1.5
            if abs(inside) > 1e4:
                return [None, None]
        ends.append(optimize.brentq(lambda v: clr_p(v, parts) - alpha, inside, probe, xtol=1e-8))
    return sorted(ends)


def lambda_of(groups, full=True):
    parts = lambda_parts(groups)
    grid = np.linspace(-3, 3, 1201)
    best = grid[np.argmin([ar_stat(v, parts) for v in grid])]
    fit = optimize.minimize_scalar(
        ar_stat, bracket=(best - 0.01, best, best + 0.01), args=(parts,), tol=1e-12
    )
    out = {
        "lambda": float(fit.x),
        "common_statistic": float(fit.fun),
        "common_p": float(stats.chi2.sf(fit.fun, 11)),
    }
    if full:
        out["ci95"] = clr_set(parts, fit.x, 0.95)
        out["ci99"] = clr_set(parts, fit.x, 0.99)
        lo, hi = out["ci99"]
        has0, has1 = lo <= 0 <= hi, lo <= 1 <= hi
        small = min(groups["E"][0], groups["U"][0], groups["C"][0]) < 30
        if small or (has0 and has1):
            out["diagnosis"] = "not_distinguishable"
        elif has1:
            out["diagnosis"] = "consistent_with_random_assignment"
        elif has0:
            out["diagnosis"] = "control_missing_exposed"
        else:
            out["diagnosis"] = "anomalous"
    return out


# --- effects -------------------------------------------------------------------------------


def mean_diff(a, b, y):
    d = a[1][y] - b[1][y]
    se = np.sqrt(a[2][y, y] / a[0] + b[2][y, y] / b[0])
    return d, se


def effects(groups, y):
    t, c, e, rest = groups["T"], groups["C"], groups["E"], groups["not_E"]
    itt, se = mean_diff(t, c, y)
    share = t[1][EXPOSED]  # nobody in control is exposed
    v = t[2] / t[0] + c[2] / c[0]
    cace = itt / share
    cace_se = np.sqrt(v[y, y] - 2 * cace * v[y, EXPOSED] + cace**2 * v[EXPOSED, EXPOSED]) / share
    naive, naive_se = mean_diff(e, rest, y)
    yc, yt = c[1][y], t[1][y]
    xc, xt = yc * c[0], yt * t[0]
    log_se = np.sqrt((1 - yt) / xt + (1 - yc) / xc)
    rel = yt / yc - 1
    out = {
        "control_rate": yc,
        "treatment_rate": yt,
        "exposed_rate": e[1][y],
        "unexposed_rate": groups["U"][1][y],
        "itt": itt,
        "itt_low": itt - Z * se,
        "itt_high": itt + Z * se,
        "itt_se": se,
        "exposed_share": share,
        "relative_lift": rel,
        "relative_lift_low": np.exp(np.log(yt / yc) - Z * log_se) - 1,
        "relative_lift_high": np.exp(np.log(yt / yc) + Z * log_se) - 1,
        "cace": cace,
        "cace_low": cace - Z * cace_se,
        "cace_high": cace + Z * cace_se,
        "naive": naive,
        "naive_low": naive - Z * naive_se,
        "naive_high": naive + Z * naive_se,
        "naive_over_cace": naive / cace,
        "naive_over_itt": naive / itt,
        "would_see_rate": e[1][y] - cace,
        "would_see_over_control": (e[1][y] - cace) / yc,
    }
    return out


def control_missing(groups, y, lam):
    """Control keeps only a share `lam` of the would-be exposed (rates per METHODS section 11)."""
    p = groups["T"][1][EXPOSED]
    ye, yu, yc = groups["E"][1][y], groups["U"][1][y], groups["C"][1][y]
    y0e = (yc * (1 - p + lam * p) - (1 - p) * yu) / (lam * p)
    cace = ye - y0e
    itt = p * cace
    yt = groups["T"][1][y]
    naive = effects(groups, y)["naive"]
    # naive also compares against the pooled unexposed, which does not move with the scenario
    return {
        "lambda": lam,
        "itt": itt,
        "cace": cace,
        "would_see_rate": y0e,
        "relative_lift": itt / (yt - itt),
        "naive": naive,
        "naive_over_cace": naive / cace,
    }


def cuped(groups, y, x):
    t, c = groups["T"], groups["C"]
    theta = ((t[0] - 1) * t[2][x, y] + (c[0] - 1) * c[2][x, y]) / (
        (t[0] - 1) * t[2][x, x] + (c[0] - 1) * c[2][x, x]
    )
    est = (t[1][y] - c[1][y]) - theta * (t[1][x] - c[1][x])
    var = sum((g[2][y, y] - 2 * theta * g[2][x, y] + theta**2 * g[2][x, x]) / g[0] for g in (t, c))
    return est, np.sqrt(var)


def lin(groups, y, pooled):
    t, c = groups["T"], groups["C"]
    n, xbar, sxx = pooled[0], pooled[1][:12], pooled[2][:12, :12]
    mu, v_fixed, slopes = [], 0.0, []
    for g in (t, c):
        s, sxy = g[2][:12, :12], g[2][:12, y]
        b = np.linalg.solve(s, sxy)
        slopes.append(b)
        resid = (g[2][y, y] - 2 * b @ sxy + b @ s @ b) * (g[0] - 1) / (g[0] - 13)
        gap = xbar - g[1][:12]
        mu.append(g[1][y] - b @ (g[1][:12] - xbar))
        v_fixed += resid * (1 / g[0] + gap @ np.linalg.solve((g[0] - 1) * s, gap))
    delta = slopes[0] - slopes[1]
    v_mean = delta @ sxx @ delta / n
    return mu[0] - mu[1], np.sqrt(v_fixed + v_mean)


def estimate(value, se):
    return {"estimate": value, "se": se, "low": value - Z * se, "high": value + Z * se}


def adjustment(segs, y):
    groups = arms(segs)
    pooled = cell(segs, [0, 1, 2])
    plain = mean_diff(groups["T"], groups["C"], y)
    c = groups["C"]
    corr = [c[2][x, y] / np.sqrt(c[2][x, x] * c[2][y, y]) for x in range(12)]
    best = int(np.argmax(np.abs(corr)))
    out = {
        "unadjusted": estimate(*plain),
        "cuped": estimate(*cuped(groups, y, best)),
        "lin": estimate(*lin(groups, y, pooled)),
        "cuped_feature": f"f{best}",
        "correlation": corr,
    }
    for name in ("cuped", "lin"):
        out[name]["variance_reduction"] = 1 - (out[name]["se"] / plain[1]) ** 2
    out["candidates"] = {f"f{x}": estimate(*cuped(groups, y, x)) for x in range(12)}
    return out


# --- per segment ---------------------------------------------------------------------------


def segment_block(segs):
    g = arms(segs)
    t, c, u, e = g["T"], g["C"], g["U"], g["E"]
    n = t[0] + c[0]
    expected = np.array([0.85 * n, 0.15 * n])
    chi = float((((np.array([t[0], c[0]]) - expected) ** 2) / expected).sum())
    d = smd(t, c)
    cu = smd(c, u)
    f3 = 3
    expected_gap = u[1][f3] - t[1][f3]
    observed_gap = u[1][f3] - c[1][f3]
    pooled_sd = np.sqrt((u[2][f3, f3] + c[2][f3, f3]) / 2)
    out = {
        "n_t": t[0],
        "n_c": c[0],
        "n_e": e[0],
        "n_u": u[0],
        "share_t": t[0] / n,
        "srm_statistic": chi,
        "srm_p": float(stats.chi2.sf(chi, 1)),
        "exposed_share": e[0] / t[0],
        "events": {
            name: {k: g[k][0] * g[k][1][y] for k in ("T", "C", "E", "U")}
            for name, y in OUTCOMES.items()
        },
        "max_smd": float(np.abs(d).max()),
        "max_smd_feature": f"f{np.abs(d).argmax()}",
        "smd": d,
        "balance": balance(t, c),
        "cu_max_smd": float(np.abs(cu).max()),
        "cu_max_feature": f"f{np.abs(cu).argmax()}",
        "cu_p": balance(c, u)[1],
        "f3": {
            "mean_t": t[1][f3],
            "mean_u": u[1][f3],
            "mean_c": c[1][f3],
            "expected_gap": expected_gap,
            "observed_gap": observed_gap,
            "expected_smd": expected_gap / pooled_sd,
            "observed_smd": observed_gap / pooled_sd,
        },
        "visit_rates": {k: wald(g[k][1][VISIT], g[k][0]) for k in ("C", "U", "E")},
        "lambda": lambda_of(g),
        "effects": {name: effects(g, y) for name, y in OUTCOMES.items()},
    }
    return out


def label_sampling(seg):
    weights = np.concatenate(([0.0], np.logspace(-4, 4, 1601), [np.inf]))
    rows = []
    for w in weights:
        g = arms(seg, w)
        d = smd(g["T"], g["C"])
        rows.append((w, d[3], np.abs(d).max()))
    rows = np.array(rows)
    # weights that leave one control person have no variance: ignore them
    i, j = np.nanargmin(np.abs(rows[:, 1])), np.nanargmin(rows[:, 2])
    return {
        "f3_smallest": float(abs(rows[i, 1])),
        "f3_best_weight": float(rows[i, 0]),
        "max_smallest": float(rows[j, 2]),
        "max_best_weight": float(rows[j, 0]),
    }


def reweighted(seg, w):
    g = arms(seg, w)
    out = {
        "weight": w,
        "max_smd": float(np.abs(smd(g["T"], g["C"])).max()),
        "lambda": lambda_of(g, full=False)["lambda"],
    }
    for name, y in OUTCOMES.items():
        out[name] = effects(g, y)
    return out


def scenarios(lambda_a):
    g = arms("A")
    grid = {
        "one": 1.0,
        "estimate": lambda_a["lambda"],
        "ci99_high": lambda_a["ci99"][1],
        "ci99_low": lambda_a["ci99"][0],
    }
    control = {
        name: {k: control_missing(g, y, v) for k, v in grid.items()} for name, y in OUTCOMES.items()
    }
    weights = {"1.0": 1.0, "1.333": 4 / 3, "1.5": 1.5, "2.0": 2.0}
    sampling = {k: reweighted("A", w) for k, w in weights.items()}
    ranges = {}
    for name, y in OUTCOMES.items():
        rows = list(control[name].values()) + [s[name] for s in sampling.values()]
        ranges[name] = {
            key: [min(r[key] for r in rows), max(r[key] for r in rows)]
            for key in ("itt", "cace", "relative_lift", "naive_over_cace", "would_see_rate")
        }
        p = g["T"][1][EXPOSED]
        ye, yu, yc = g["E"][1][y], g["U"][1][y], g["C"][1][y]
        ranges[name]["lambda_at_zero"] = (1 - p) * (yc - yu) / (p * (ye - yc))
    return {"control": control, "sampling": sampling, "ranges": ranges}


def pooling(segments):
    total = sum(s["n_t"] + s["n_c"] for s in segments.values())
    out = {}
    for name, y in OUTCOMES.items():
        share = {k: (s["n_t"] + s["n_c"]) / total for k, s in segments.items()}
        part = {k: share[k] * segments[k]["effects"][name]["itt"] for k in segments}
        g = arms(SEGMENTS)
        d, se = mean_diff(g["T"], g["C"], y)
        stratified = sum(part.values())
        stratified_se = np.sqrt(
            sum((share[k] * segments[k]["effects"][name]["itt_se"]) ** 2 for k in segments)
        )
        out[name] = {
            "pooled": d,
            "pooled_low": d - Z * se,
            "pooled_high": d + Z * se,
            "stratified": stratified,
            "stratified_low": stratified - Z * stratified_se,
            "stratified_high": stratified + Z * stratified_se,
            "bcdh_share": sum(share[k] for k in "BCDH"),
            "bcdh_contribution": sum(part[k] for k in "BCDH"),
            "share": share,
            "contribution": part,
        }
    return out


def main() -> None:
    segments = {s: segment_block(s) for s in SEGMENTS}
    everyone = segment_block(SEGMENTS)
    sizes = load("criteo_base")
    out = {
        "segments": segments,
        "all": everyone,
        "adjustment": {
            s: {name: adjustment(s if s != "ALL" else SEGMENTS, y) for name, y in OUTCOMES.items()}
            for s in ("A", "ALL")
        },
        "label_sampling": {s: label_sampling(s) for s in SEGMENTS},
        "reweighted_a": {
            k: reweighted("A", w)
            for k, w in {"1.25": 1.25, "1.333": 4 / 3, "1.5": 1.5, "2.0": 2.0}.items()
        },
        "scenarios": scenarios(segments["A"]["lambda"]),
        "pooling": pooling(segments),
        "rows": sizes["rows"],
    }
    save("criteo", out)
    for s in SEGMENTS:
        lam = segments[s]["lambda"]
        print(
            s,
            round(segments[s]["max_smd"], 4),
            round(lam["lambda"], 4),
            [round(v, 4) for v in lam["ci95"]],
            [round(v, 4) for v in lam["ci99"]],
            lam["diagnosis"],
            round(lam["common_p"], 4),
        )
    lam = everyone["lambda"]
    print("ALL", lam["lambda"], lam["ci99"], lam["diagnosis"])


if __name__ == "__main__":
    main()
