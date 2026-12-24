"""Agreement with scipy, statsmodels and, where neither covers a function, with formulas.py."""

import itertools
import warnings

import formulas as f
import numpy as np
import plan
import statsmodels.api as sm
from common import rel_gap, rng, row
from scipy import stats
from statsmodels.sandbox.regression.gmm import IV2SLS
from statsmodels.stats import power as smpower
from statsmodels.stats.proportion import confint_proportions_2indep, proportions_ztest
from statsmodels.stats.weightstats import CompareMeans, DescrStatsW

from explab.stats import adjust, balance, iv, power, proportions, ratio, srm
from explab.stats.moments import Moments

GROUP = "reference"


def _row(code, description, gap, grid_size, passed=None):
    passed = gap < plan.REL_TOL if passed is None else passed
    return row(
        code, GROUP, description, float(f"{gap:.1e}"), f"< {plan.REL_TOL:g}", grid_size, "", passed
    )


def srm_and_proportions():
    gaps, cases = [], 0
    for observed, shares in [
        ((5000, 5000), (0.5, 0.5)),
        ((5100, 4900), (0.5, 0.5)),
        ((8450, 1550), (0.85, 0.15)),
        ((60_000, 40_000), (0.5, 0.5)),
        ((333, 333, 390), (1 / 3, 1 / 3, 1 / 3)),
        ((11_882_655, 2_096_937), (0.85, 0.15)),
        ((7, 13), (0.5, 0.5)),
        ((1000, 2500, 6500), (0.1, 0.25, 0.65)),
    ]:
        got = srm.srm_test(observed, shares)
        ref = stats.chisquare(observed, np.array(shares) * sum(observed))
        gaps.append(rel_gap([got.statistic, got.p_value], [ref.statistic, ref.pvalue]))
        cases += 1
    rows = [_row("R-SRM", "SRM so với scipy.stats.chisquare (thống kê và p)", max(gaps), cases)]

    grid = [
        (c, nc, t, nt)
        for c, nc, t, nt in [
            (50, 1000, 70, 1000),
            (500, 10_000, 480, 10_000),
            (330, 15_000, 2100, 85_000),
            (12, 200, 40, 210),
            (10, 50_000, 30, 50_000),
            (900, 1000, 870, 1000),
            (100, 5000, 600, 5000),
            (21_983, 983_259, 139_410, 5_571_799),
            (40, 400, 41, 4000),
            (2500, 5000, 2600, 5100),
        ]
    ]
    keys = ("ci", "se", "p", "p_raw", "log", "lift")
    worst = {k: 0.0 for k in keys}
    p_unpooled = 0.0
    for (c, nc, t, nt), alpha in itertools.product(grid, (0.05, 0.01, 0.2)):
        got = proportions.compare_proportions(
            control_conversions=c,
            control_users=nc,
            treatment_conversions=t,
            treatment_users=nt,
            alpha=alpha,
        )
        wald = confint_proportions_2indep(
            t, nt, c, nc, method="wald", compare="diff", alpha=alpha, correction=False
        )
        logci = confint_proportions_2indep(
            t, nt, c, nc, method="log", compare="ratio", alpha=alpha, correction=False
        )
        z, p = proportions_ztest([t, c], [nt, nc])
        mine = f.two_proportions(c, nc, t, nt, stats.norm.isf(alpha / 2))
        worst["ci"] = max(worst["ci"], rel_gap(got.difference_ci, wald))
        worst["se"] = max(
            worst["se"],
            rel_gap(
                [got.difference, got.standard_error], [mine["difference"], mine["standard_error"]]
            ),
        )
        pooled = (c + t) / (nc + nt)
        se0 = np.sqrt(pooled * (1 - pooled) * (1 / nc + 1 / nt))
        converted = z * se0 / mine["standard_error"]
        worst["p"] = max(
            worst["p"],
            rel_gap([got.z, got.p_value], [converted, 2 * stats.norm.sf(abs(converted))]),
        )
        worst["p_raw"] = max(worst["p_raw"], rel_gap(got.p_value, p))
        p_unpooled = max(p_unpooled, rel_gap(got.p_value, mine["p_unpooled"]))
        worst["log"] = max(worst["log"], rel_gap(np.array(got.relative_lift_ci) + 1, logci))
        worst["lift"] = max(
            worst["lift"],
            rel_gap(
                [got.relative_lift, got.log_ratio_se], [mine["relative_lift"], mine["log_ratio_se"]]
            ),
        )
    n = len(grid) * 3
    rows += [
        _row("R-PROP-CI", "Khoảng của hiệu hai tỷ lệ so với statsmodels (Wald)", worst["ci"], n),
        _row("R-PROP-SE", "Hiệu và sai số chuẩn so với công thức viết lại", worst["se"], n),
        _row(
            "R-PROP-P",
            "z và p so với statsmodels proportions_ztest sau quy đổi z x SE gộp / SE không gộp",
            worst["p"],
            n,
        ),
        row(
            "R-PROP-PRAW",
            GROUP,
            "Sai lệch tương đối lớn nhất của p trước quy đổi",
            float(f"{worst['p_raw']:.2g}"),
            "",
            n,
        ),
        _row("R-PROP-REL", "Khoảng mức tăng tương đối so với statsmodels (log)", worst["log"], n),
        _row("R-PROP-LIFT", "Mức tăng và sai số log so với công thức viết lại", worst["lift"], n),
        row(
            "R-PROP-PU",
            GROUP,
            "Sai lệch tương đối lớn nhất nếu so p với kiểm định phương sai không gộp",
            float(f"{p_unpooled:.1e}"),
            "",
            n,
        ),
    ]
    return rows


def power_functions():
    gap_n = gap_total = gap_power = gap_mde = gap_raw = 0.0
    cases = 0
    for pc, rel, alpha, pw, share in itertools.product(
        (0.005, 0.02236, 0.1, 0.4),
        (-0.1, 0.05, 0.1, 0.3),
        (0.05, 0.01),
        (0.8, 0.9),
        (0.5, 0.85, 0.2),
    ):
        pt, k = pc * (1 + rel), share / (1 - share)
        sigma = np.sqrt(pc * (1 - pc) + pt * (1 - pt) / k)
        ref = smpower.normal_sample_size_one_tail(pt - pc, pw, alpha / 2, sigma, sigma)
        got = power.sample_size(
            baseline_rate=pc, relative_mde=rel, alpha=alpha, power=pw, treatment_share=share
        )
        gap_n = max(
            gap_n,
            rel_gap(got.exact_control_users, ref),
            rel_gap(got.exact_control_users, f.control_size(pc, pt, alpha, pw, k)),
        )
        ceil_c = int(np.ceil(ref - 1e-9))
        ceil_t = int(np.ceil(k * ref - 1e-9))
        gap_total = max(
            gap_total,
            abs(got.control_users - ceil_c),
            abs(got.treatment_users - ceil_t),
            abs(got.total_users - ceil_c - ceil_t),
        )

        nc, nt = got.control_users, got.treatment_users
        achieved = power.achieved_power(
            baseline_rate=pc, control_users=nc, treatment_users=nt, relative_mde=rel, alpha=alpha
        )
        se = np.sqrt(pc * (1 - pc) / nc + pt * (1 - pt) / nt)
        both = smpower.normal_power_het(pt - pc, 1.0, alpha, se, se, alternative="two-sided")
        far_tail = stats.norm.cdf(-stats.norm.isf(alpha / 2) - abs(pt - pc) / se)
        gap_raw = max(gap_raw, rel_gap(achieved.power, both))
        gap_power = max(gap_power, rel_gap(achieved.power, both - far_tail))

        sign = 1 if rel > 0 else -1
        smallest = power.minimum_detectable_effect(
            baseline_rate=pc,
            control_users=nc,
            treatment_users=nt,
            alpha=alpha,
            power=pw,
            direction="increase" if sign > 0 else "decrease",
        )
        mine = f.mde(pc, nc, nt, alpha, pw, sign)
        gap_mde = max(gap_mde, rel_gap(abs(smallest.absolute_mde), mine))
        cases += 1
    return [
        _row(
            "R-POW-N",
            "Cỡ mẫu (số thực) so với statsmodels normal_sample_size_one_tail",
            gap_n,
            cases,
        ),
        _row(
            "R-POW-CEIL",
            "Cỡ mẫu làm tròn lên: chênh lệch lớn nhất (người)",
            float(gap_total),
            cases,
            passed=gap_total == 0,
        ),
        _row(
            "R-POW-PW",
            "Công suất so với statsmodels normal_power_het sau khi trừ đuôi ngược chiều",
            gap_power,
            cases,
        ),
        row(
            "R-POW-PWRAW",
            GROUP,
            "Sai lệch tương đối lớn nhất của công suất trước quy đổi",
            float(f"{gap_raw:.2g}"),
            "",
            cases,
        ),
        _row(
            "R-POW-MDE",
            "MDE so với nghiệm giải độc lập (statsmodels không có hàm này)",
            gap_mde,
            cases,
        ),
    ]


def _sample(stream, chunk, n_t, n_c, exposed=0.2):
    g = rng(stream, chunk)

    def arm(n, treated):
        x1, x2 = g.normal(size=n), g.exponential(size=n)
        e = (g.random(n) < exposed * (1 + 0.5 * np.tanh(x1))) if treated else np.zeros(n, bool)
        y = (g.random(n) < 1 / (1 + np.exp(-(-2 + 0.8 * x1 + 0.3 * x2 + 0.6 * e)))).astype(float)
        return np.column_stack([x1, x2, e.astype(float), y])

    return arm(n_t, True), arm(n_c, False)


NAMES = ("x1", "x2", "saw", "y")


def means_and_adjustment():
    out = {
        k: 0.0
        for k in (
            "mom",
            "itt",
            "cace",
            "cace_se",
            "naive",
            "cuped",
            "lin",
            "lin_se",
            "lin_full",
            "bal",
            "ratio",
            "ratio_se",
            "session",
        )
    }
    factors = {}
    sizes = [(400, 400), (3000, 1000), (8500, 1500), (1200, 5000), (50_000, 50_000)]
    for chunk, (nt, nc) in enumerate(sizes):
        t, c = _sample(11, chunk, nt, nc)
        mt, mc = Moments.from_array(t, NAMES), Moments.from_array(c, NAMES)
        d = DescrStatsW(t, ddof=1)
        out["mom"] = max(out["mom"], rel_gap(mt.mean(), d.mean), rel_gap(mt.cov(), d.cov))

        got = iv.intention_to_treat(mt, mc, "y")
        cm = CompareMeans(DescrStatsW(t[:, 3]), DescrStatsW(c[:, 3]))
        ci = cm.zconfint_diff(usevar="unequal")
        out["itt"] = max(
            out["itt"], rel_gap(got.ci, ci), rel_gap(got.estimate, t[:, 3].mean() - c[:, 3].mean())
        )

        e, y = t[:, 2], t[:, 3]
        me = Moments.from_array(t[e == 1], NAMES)
        mu = Moments.from_array(t[e == 0], NAMES)
        cace = iv.complier_effect(
            treatment_exposed=me, treatment_unexposed=mu, control_unexposed=mc, outcome="y"
        )
        z = np.r_[np.ones(nt), np.zeros(nc)]
        endog = sm.add_constant(np.r_[t[:, 2], c[:, 2]])
        fit = IV2SLS(np.r_[t[:, 3], c[:, 3]], endog, sm.add_constant(z)).fit()
        out["cace"] = max(out["cace"], rel_gap(cace.estimate, fit.params[1]))
        _, se_ddof1, _ = f.wald_iv(y, e, c[:, 3], c[:, 2])
        out["cace_se"] = max(out["cace_se"], rel_gap(cace.standard_error, se_ddof1))
        _, se_ddof0, _ = f.wald_iv(y, e, c[:, 3], c[:, 2], ddof=0)
        resid = np.r_[t[:, 3], c[:, 3]] - endog @ fit.params
        design = sm.add_constant(z)
        bread = np.linalg.inv(design.T @ endog)
        hc0 = bread @ (design.T * resid**2) @ design @ bread.T
        factors.setdefault("iv_hc0", []).append(rel_gap(np.sqrt(hc0[1, 1]), se_ddof0))
        factors.setdefault("iv_ratio", []).append(cace.standard_error / np.sqrt(hc0[1, 1]))

        naive = iv.naive_comparison(
            treatment_exposed=me, treatment_unexposed=mu, control_unexposed=mc, outcome="y"
        )
        a, b = y[e == 1], np.r_[y[e == 0], c[:, 3]]
        cmn = CompareMeans(DescrStatsW(a), DescrStatsW(b))
        out["naive"] = max(out["naive"], rel_gap(naive.ci, cmn.zconfint_diff(usevar="unequal")))

        cup = adjust.cuped(mt, mc, "y", "x1")
        x_all, y_all = np.r_[t[:, 0], c[:, 0]], np.r_[t[:, 3], c[:, 3]]
        for mode in ("total", "within"):
            est, se = f.cuped(t[:, 3], t[:, 0], c[:, 3], c[:, 0], mode)
            factors.setdefault("cuped_" + mode, []).append(
                rel_gap([cup.estimate, cup.standard_error], [est, se])
            )
        theta = sm.OLS(y_all, sm.add_constant(np.column_stack([z, x_all]))).fit().params[2]
        adj = sm.OLS(y_all - theta * (x_all - x_all.mean()), sm.add_constant(z)).fit(cov_type="HC2")
        factors.setdefault("cuped_sm", []).append(
            rel_gap([cup.estimate, cup.standard_error], [adj.params[1], adj.bse[1]])
        )

        lin = adjust.lin_regression(mt, mc, "y", ["x1", "x2"])
        xs = np.vstack([t[:, :2], c[:, :2]])
        xc = xs - xs.mean(axis=0)
        design = np.column_stack([np.ones(nt + nc), z, xc, z[:, None] * xc])
        ols = sm.OLS(y_all, design).fit()
        out["lin"] = max(out["lin"], rel_gap(lin.estimate, ols.params[1]))
        for kind in ("nonrobust", "HC0", "HC1", "HC2", "HC3"):
            res = ols if kind == "nonrobust" else sm.OLS(y_all, design).fit(cov_type=kind)
            factors.setdefault("lin_" + kind, []).append(
                rel_gap(lin.standard_error_fixed_mean, res.bse[1])
            )
        per_arm = []
        for arm in (t, c):
            x_arm = np.column_stack([np.ones(len(arm)), arm[:, :2] - xs.mean(axis=0)])
            per_arm.append(sm.OLS(arm[:, 3], x_arm).fit().bse[0])
        factors.setdefault("lin_per_arm", []).append(
            rel_gap(lin.standard_error_fixed_mean, np.hypot(*per_arm))
        )
        hc2 = sm.OLS(y_all, design).fit(cov_type="HC2").bse[1]
        factors.setdefault("lin_hc2_gap", []).append(abs(lin.standard_error_fixed_mean / hc2 - 1))
        _, _, mean_term = f.lin(t[:, 3], t[:, :2], c[:, 3], c[:, :2])
        added = lin.standard_error**2 - lin.standard_error_fixed_mean**2
        factors.setdefault("lin_mean", []).append(rel_gap(added, mean_term))

        bal = balance.compare_groups(mt, mc, ["x1", "x2"])
        sa = f.arm_stats(nt, t[:, :2].sum(0), t[:, :2].T @ t[:, :2])
        sb = f.arm_stats(nc, c[:, :2].sum(0), c[:, :2].T @ c[:, :2])
        gap = sa[1] - sb[1]
        stat = gap @ np.linalg.solve(np.cov(t[:, :2].T) / nt + np.cov(c[:, :2].T) / nc, gap)
        out["bal"] = max(
            out["bal"],
            rel_gap(bal.smd, f.smd(sa, sb)),
            rel_gap([bal.statistic, bal.p_value], [stat, stats.chi2.sf(stat, 2)]),
        )

    for chunk, users in enumerate((300, 2000, 20_000)):
        g = rng(12, chunk)
        s = 1 + g.poisson(3, users)
        y = g.binomial(s, g.beta(1, 8, users))
        got = ratio.ratio_from_users(sessions=s, converting_sessions=y)
        ids = np.repeat(np.arange(users), s)
        flat = np.concatenate(
            [np.r_[np.ones(k), np.zeros(n - k)] for n, k in zip(s, y, strict=True)]
        )
        cl = sm.OLS(flat, np.ones(flat.size)).fit(cov_type="cluster", cov_kwds={"groups": ids})
        out["ratio"] = max(out["ratio"], rel_gap(got.ratio, cl.params[0]))
        out["ratio_se"] = max(out["ratio_se"], rel_gap(got.standard_error, cl.bse[0]))
        factors.setdefault("ratio_cluster", []).append(got.standard_error / cl.bse[0])
        factors.setdefault("ratio_own", []).append(
            rel_gap([got.ratio, got.standard_error], f.ratio_delta(s, y))
        )
        table, counts = np.unique(np.column_stack([s, y]), axis=0, return_counts=True)
        tab = ratio.ratio_from_table(
            sessions=table[:, 0], converting_sessions=table[:, 1], users=counts
        )
        out["ratio"] = max(
            out["ratio"], rel_gap([tab.ratio, tab.standard_error], [got.ratio, got.standard_error])
        )
        other = ratio.ratio_from_users(sessions=s, converting_sessions=g.binomial(s, 0.12))
        naive = ratio.compare_sessions_as_independent(got, other)
        c1, n1 = got.total_converting_sessions, got.total_sessions
        c2, n2 = other.total_converting_sessions, other.total_sessions
        z_sm, _ = proportions_ztest([c2, c1], [n2, n1])
        both = (c1 + c2) / (n1 + n2)
        unpooled = f.two_proportions(c1, n1, c2, n2, 1.96)["standard_error"]
        z_conv = z_sm * np.sqrt(both * (1 - both) * (1 / n1 + 1 / n2)) / unpooled
        out["session"] = max(out["session"], rel_gap(naive.p_value, 2 * stats.norm.sf(abs(z_conv))))
        diff = ratio.compare_ratios(got, other)
        se = np.hypot(got.standard_error, other.standard_error)
        factors.setdefault("ratio_diff", []).append(
            rel_gap([diff.difference, diff.standard_error], [other.ratio - got.ratio, se])
        )

    worst = {k: max(v) for k, v in factors.items() if not k.endswith("_ratio")}
    n = len(sizes)
    best_cuped = min(("total", "within", "sm"), key=lambda m: worst["cuped_" + m])
    cuped_text = {
        "total": "công thức viết lại, theta tính trên toàn bộ người",
        "within": "công thức viết lại, theta gộp trong từng nhóm",
        "sm": "statsmodels OLS, theta từ hồi quy có biến nhóm, sai số HC2",
    }[best_cuped]
    rows = [
        _row(
            "R-MOM", "Trung bình và hiệp phương sai so với statsmodels DescrStatsW", out["mom"], n
        ),
        _row(
            "R-ITT",
            "Khoảng ITT so với statsmodels CompareMeans (phương sai không gộp)",
            out["itt"],
            n,
        ),
        _row("R-CACE", "CACE so với statsmodels IV2SLS (ước lượng)", out["cace"], n),
        _row("R-CACE-SE", "Sai số chuẩn CACE so với công thức delta viết lại", out["cace_se"], n),
        _row(
            "R-CACE-HC0",
            "Công thức delta (chia n) so với sandwich HC0 của 2SLS",
            worst["iv_hc0"],
            n,
        ),
        row(
            "R-CACE-HS",
            GROUP,
            "Thừa số lớn nhất: sai số CACE chia sandwich HC0",
            float(max(factors["iv_ratio"])),
            "",
            n,
        ),
        _row("R-NAIVE", "So sánh ngây thơ với statsmodels CompareMeans", out["naive"], n),
        _row("R-CUPED", f"CUPED so với {cuped_text}", worst["cuped_" + best_cuped], n),
        _row("R-LIN", "Lin: ước lượng so với statsmodels OLS có tương tác", out["lin"], n),
        _row(
            "R-LIN-SE",
            "Lin: sai số (trung bình cố định) so với statsmodels OLS cổ điển khớp riêng từng nhóm",
            worst["lin_per_arm"],
            n,
        ),
        row(
            "R-LIN-HC2",
            GROUP,
            "Lin: chênh lệch tương đối lớn nhất so với sai số sandwich HC2",
            float(f"{worst['lin_hc2_gap']:.2g}"),
            "",
            n,
        ),
        _row(
            "R-LIN-MEAN",
            "Lin: phần cộng thêm do ước lượng trung bình, so với công thức viết lại",
            worst["lin_mean"],
            n,
        ),
        _row("R-BAL", "SMD, thống kê Mahalanobis, p so với công thức viết lại", out["bal"], n),
        _row(
            "R-RATIO",
            "Tỷ lệ so với OLS theo phiên, và bảng gộp so với dữ liệu từng người",
            out["ratio"],
            3,
        ),
        row(
            "R-RATIO-F",
            GROUP,
            "Thừa số lớn nhất: sai số delta chia sai số cụm (CR1) của statsmodels",
            float(max(factors["ratio_cluster"])),
            "",
            3,
        ),
        _row(
            "R-RATIO-CR", "Sai số delta so với sai số cụm (CR1) của statsmodels", out["ratio_se"], 3
        ),
        _row("R-RATIO-DLT", "Sai số delta so với công thức viết lại", worst["ratio_own"], 3),
        _row("R-RATIO-CMP", "compare_ratios so với công thức viết lại", worst["ratio_diff"], 3),
        _row(
            "R-SESSION",
            "Cách theo phiên so với statsmodels proportions_ztest sau cùng quy đổi như trên",
            out["session"],
            3,
        ),
    ]
    return rows


def run():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return srm_and_proportions() + power_functions() + means_and_adjustment()
