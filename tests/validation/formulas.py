"""Reference formulas written from the design document and primary sources.

Nothing here imports the library under test. Sources:
  - chi-square goodness of fit (Pearson 1900) for sample ratio mismatch;
  - Wald / pooled score tests and the Katz log interval for two proportions;
  - Imbens & Angrist (1994) Wald estimator with delta-method variance;
  - Deng, Xu, Kohavi & Walker (2013) for CUPED; Lin (2013) for interacted regression;
  - Deng, Knoblich & Lu (2018) delta method for ratio metrics;
  - Lan & DeMets (1983) alpha spending with Armitage-McPherson-Rowe recursion.
"""

import numpy as np
from scipy.optimize import brentq, minimize_scalar
from scipy.stats import chi2, norm


# ---------------------------------------------------------------- SRM, proportions
def srm(observed, shares):
    observed = np.asarray(observed, float)
    expected = observed.sum() * np.asarray(shares, float)
    stat = float(np.sum((observed - expected) ** 2 / expected))
    return stat, float(chi2.sf(stat, len(observed) - 1))


def two_proportions(cc, nc, ct, nt, crit):
    pc, pt = cc / nc, ct / nt
    d = pt - pc
    se = np.sqrt(pc * (1 - pc) / nc + pt * (1 - pt) / nt)
    pooled = (cc + ct) / (nc + nt)
    se0 = np.sqrt(pooled * (1 - pooled) * (1 / nc + 1 / nt))
    se_log = np.sqrt((1 - pc) / cc + (1 - pt) / ct)
    log_ratio = np.log(pt / pc)
    return {
        "difference": d,
        "standard_error": se,
        "z_pooled": d / se0,
        "p_pooled": 2 * norm.sf(abs(d / se0)),
        "z_unpooled": d / se,
        "p_unpooled": 2 * norm.sf(abs(d / se)),
        "ci": (d - crit * se, d + crit * se),
        "relative_lift": pt / pc - 1,
        "log_ratio_se": se_log,
        "relative_ci": (np.expm1(log_ratio - crit * se_log), np.expm1(log_ratio + crit * se_log)),
    }


# ---------------------------------------------------------------- power (design 7.4)
def control_size(pc, pt, alpha, power, k):
    z = norm.isf(alpha / 2) + norm.isf(1 - power)
    return z**2 / (pt - pc) ** 2 * (pc * (1 - pc) + pt * (1 - pt) / k)


def two_sided_power(pc, pt, nc, nt, alpha):
    se = np.sqrt(pc * (1 - pc) / nc + pt * (1 - pt) / nt)
    z, drift = norm.isf(alpha / 2), (pt - pc) / se
    return float(norm.sf(z - drift) + norm.cdf(-z - drift))


def mde(pc, nc, nt, alpha, power, sign=1):
    z = norm.isf(alpha / 2) + norm.isf(1 - power)

    def gap(delta):
        pt = pc + sign * delta
        return delta - z * np.sqrt(pc * (1 - pc) / nc + pt * (1 - pt) / nt)

    top = (1 - pc if sign > 0 else pc) - 1e-15
    return brentq(gap, 1e-15, top, xtol=1e-16, rtol=1e-15)


# ---------------------------------------------------------------- means, ITT, CACE
def welch(a, b):
    """Difference mean(a) - mean(b) with unbiased variances."""
    return a.mean() - b.mean(), np.sqrt(a.var(ddof=1) / a.size + b.var(ddof=1) / b.size)


def wald_iv(y_t, e_t, y_c, e_c, ddof=1):
    first = e_t.mean() - e_c.mean()
    tau = (y_t.mean() - y_c.mean()) / first
    var = (y_t - tau * e_t).var(ddof=ddof) / y_t.size + (y_c - tau * e_c).var(ddof=ddof) / y_c.size
    return tau, np.sqrt(var) / abs(first), first


# ---------------------------------------------------------------- variance reduction
def cuped(y_t, x_t, y_c, x_c, theta_mode):
    """theta_mode: 'total' (all users together) or 'within' (pooled within-arm)."""
    x, y = np.concatenate([x_t, x_c]), np.concatenate([y_t, y_c])
    if theta_mode == "total":
        theta = np.cov(x, y)[0, 1] / x.var(ddof=1)
    else:
        dx = np.concatenate([x_t - x_t.mean(), x_c - x_c.mean()])
        dy = np.concatenate([y_t - y_t.mean(), y_c - y_c.mean()])
        theta = dx @ dy / (dx @ dx)
    adj_t, adj_c = y_t - theta * (x_t - x.mean()), y_c - theta * (x_c - x.mean())
    return welch(adj_t, adj_c)


def lin(y_t, x_t, y_c, x_c):
    """Separate OLS per arm, evaluated at the overall covariate mean."""
    centre = np.vstack([x_t, x_c]).mean(axis=0)
    fits = []
    for y, x in ((y_t, x_t), (y_c, x_c)):
        design = np.column_stack([np.ones(y.size), x - centre])
        beta = np.linalg.lstsq(design, y, rcond=None)[0]
        resid = y - design @ beta
        bread = np.linalg.inv(design.T @ design)
        hc0 = bread @ (design.T * resid**2) @ design @ bread
        dof = y.size - design.shape[1]
        fits.append((beta, hc0[0, 0], (resid @ resid) / dof / y.size))
    estimate = fits[0][0][0] - fits[1][0][0]
    slope_gap = fits[0][0][1:] - fits[1][0][1:]
    mean_term = slope_gap @ np.atleast_2d(np.cov(np.vstack([x_t, x_c]).T)) @ slope_gap
    return estimate, fits, mean_term / (y_t.size + y_c.size)


# ---------------------------------------------------------------- ratio metric
def ratio_delta(sessions, converting):
    n = sessions.size
    r = converting.sum() / sessions.sum()
    resid = converting - r * sessions
    return r, np.sqrt(resid.var(ddof=1) / n) / sessions.mean()


# ---------------------------------------------------------------- group sequential
def obf_spent(t, alpha=0.05):
    return float(4 * norm.sf(norm.isf(alpha / 4) / np.sqrt(t)))


def pocock_spent(t, alpha=0.05):
    return float(alpha * np.log1p((np.e - 1) * t))


_GL_NODES, _GL_WEIGHTS = np.polynomial.legendre.leggauss(20)


def _grid(half_width, step_sd):
    panels = max(8, int(np.ceil(2 * half_width / step_sd)))
    edges = np.linspace(-half_width, half_width, panels + 1)
    mid, half = (edges[1:] + edges[:-1]) / 2, np.diff(edges) / 2
    return (mid[:, None] + half[:, None] * _GL_NODES).ravel(), (half[:, None] * _GL_WEIGHTS).ravel()


def boundaries(fractions, alpha=0.05, spent=obf_spent, cap=10.0):
    """Symmetric z boundaries on the Brownian scale S(t) = Z(t) * sqrt(t)."""
    t = np.asarray(fractions, float)
    bounds, used = [], 0.0
    nodes = mass = None
    for k, tk in enumerate(t):
        step = np.sqrt(tk - (t[k - 1] if k else 0.0))
        target = spent(tk, alpha) - used

        def exit_prob(c, step=step, tk=tk, nodes=nodes, mass=mass):
            edge = c * np.sqrt(tk)
            if nodes is None:
                return 2 * norm.sf(edge / step)
            return float(mass @ (norm.sf((edge - nodes) / step) + norm.cdf((-edge - nodes) / step)))

        if exit_prob(cap) >= target:
            c = cap
        else:
            c = brentq(lambda v, goal: exit_prob(v) - goal, 0.0, cap, args=(target,), xtol=1e-12)
        bounds.append(c)
        used += exit_prob(c)
        if k == len(t) - 1:
            break
        next_step = np.sqrt(t[k + 1] - tk)
        new_nodes, weights = _grid(c * np.sqrt(tk), min(step, next_step))
        if nodes is None:
            density = norm.pdf(new_nodes / step) / step
        else:
            density = norm.pdf((new_nodes[:, None] - nodes[None, :]) / step) @ mass / step
        nodes, mass = new_nodes, weights * density
    return np.array(bounds), used


# ---------------------------------------------------------------- lambda diagnostic
def arm_stats(n, total, cross):
    mean = total / n
    cov = (cross - n * np.outer(mean, mean)) / (n - 1)
    return n, mean, cov


def smd(a, b):
    """a, b are (n, mean, cov). Returns signed standardised mean differences a - b."""
    var = (np.diag(a[2]) + np.diag(b[2])) / 2
    out = np.zeros_like(var)
    ok = var > 0
    out[ok] = (a[1] - b[1])[ok] / np.sqrt(var[ok])
    return out


def lambda_objective(exposed, unexposed, control, lam, keep):
    """GMM criterion for H(lam): control = mixture of U and lam-weighted E.

    g = mean_C - (1 - w) mean_U - w mean_E with w = lam n_E / (n_U + lam n_E).
    The variance includes the sampling error of the exposed share in the treatment arm.
    """
    (ne, me, se), (nu, mu, su), (nc, mc, sc) = exposed, unexposed, control
    idx = np.ix_(keep, keep)
    denom = nu + lam * ne
    w = lam * ne / denom
    g = (mc - (1 - w) * mu - w * me)[keep]
    share = ne / (ne + nu)
    dw = lam / (lam * share + 1 - share) ** 2
    gap = (me - mu)[keep]
    var = (
        sc[idx] / nc
        + (1 - w) ** 2 * su[idx] / nu
        + w**2 * se[idx] / ne
        + dw**2 * share * (1 - share) / (ne + nu) * np.outer(gap, gap)
    )
    scale = np.sqrt(np.diag(var))
    corr = var / np.outer(scale, scale)
    vals, vecs = np.linalg.eigh(corr)
    good = vals > 1e-10 * vals.max()
    proj = vecs[:, good].T @ (g / scale)
    return float(np.sum(proj**2 / vals[good]))


def lambda_fit(exposed, unexposed, control, levels=(0.95, 0.99), lo=-0.5, hi=3.0):
    """Continuously-updated GMM estimate and test-inversion intervals."""
    keep = np.flatnonzero(np.diag(control[2]) > 0)

    def q(lam):
        return lambda_objective(exposed, unexposed, control, lam, keep)

    grid = np.linspace(lo, hi, 351)
    values = np.array([q(v) for v in grid])
    i = int(values.argmin())
    best = minimize_scalar(
        q,
        bounds=(grid[max(i - 1, 0)], grid[min(i + 1, grid.size - 1)]),
        method="bounded",
        options={"xatol": 1e-10},
    )
    out = {"estimate": float(best.x), "min_q": float(best.fun), "dof": keep.size - 1}
    out["p_common"] = float(chi2.sf(best.fun, keep.size - 1))
    for level in levels:
        cut = best.fun + chi2.isf(1 - level, 1)
        ends = []
        for edge in (lo, hi):
            if q(edge) <= cut:
                ends.append(-np.inf if edge == lo else np.inf)
            else:
                bracket = sorted((edge, best.x))
                ends.append(brentq(lambda v, goal: q(v) - goal, *bracket, args=(cut,), xtol=1e-10))
        out[level] = tuple(float(v) for v in ends)
    return out
