"""Quick independent checks; the full plan runs with run_validation.py."""

import csv

import checks_coverage
import formulas as f
import numpy as np
import plan
import render_report
from common import binary_moments

from explab.decision import apply_rules
from explab.stats import balance, proportions, sequential, srm
from explab.stats.moments import Moments


def test_srm_and_proportions_match_the_rewritten_formulas():
    got = srm.srm_test((8450, 1550), (0.85, 0.15))
    assert np.allclose((got.statistic, got.p_value), f.srm((8450, 1550), (0.85, 0.15)))

    result = proportions.compare_proportions(
        control_conversions=330,
        control_users=15_000,
        treatment_conversions=2100,
        treatment_users=85_000,
    )
    mine = f.two_proportions(330, 15_000, 2100, 85_000, 1.959963984540054)
    assert np.allclose(result.difference_ci, mine["ci"], rtol=1e-10, atol=0)
    assert np.allclose(result.relative_lift_ci, mine["relative_ci"], rtol=1e-10, atol=0)
    assert np.isclose(result.p_value, mine["p_unpooled"], rtol=1e-10, atol=0)


def test_boundaries_match_the_published_table_and_own_integration():
    library = sequential.sequential_boundaries(plan.PUBLISHED_FRACTIONS).z_bounds
    own, _ = f.boundaries(plan.PUBLISHED_FRACTIONS)
    assert np.max(np.abs(np.subtract(library, plan.PUBLISHED_BOUNDS))) < plan.BOUNDARY_TOL
    assert np.max(np.abs(np.subtract(own, plan.PUBLISHED_BOUNDS))) < plan.BOUNDARY_TOL


def test_moments_built_from_counts_equal_moments_from_rows():
    rows = np.r_[np.ones(3), np.zeros(7)][:, None]
    direct, built = Moments.from_array(rows, ("visit",)), binary_moments(10, 3)
    assert built.n == direct.n
    assert np.array_equal(built.total, direct.total)
    assert np.array_equal(built.cross, direct.cross)


def test_lambda_matches_the_rewritten_estimator():
    g = np.random.default_rng([plan.SEED, 999])
    shift = np.array([0.6, 0.3, 0.0])
    exposed = g.standard_normal((3_000, 3)) + shift
    unexposed = g.standard_normal((57_000, 3)) - 0.05 * shift / 0.95
    control = np.vstack(
        [g.standard_normal((500, 3)) + shift, g.standard_normal((9_500, 3)) - 0.05 * shift / 0.95]
    )
    groups = [Moments.from_array(x, ("a", "b", "c")) for x in (exposed, unexposed, control)]
    library = balance.estimate_lambda(*groups)
    mine = f.lambda_fit(*(f.arm_stats(m.n, m.total, m.cross) for m in groups))
    assert abs(library.pooled.estimate - mine["estimate"]) < 0.01


def test_verdict_order():
    assert apply_rules(0.0001, (0.01, 0.02), 0.005).value == "do_not_use_srm"
    assert apply_rules(0.5, (-0.02, -0.01), 0.005).value == "do_not_ship_harm"
    assert apply_rules(0.5, (0.001, 0.002), 0.005).value == "ship"
    assert apply_rules(0.5, (-0.01, 0.004), 0.005).value == "do_not_ship_below_mde"
    assert apply_rules(0.5, (-0.01, 0.01), 0.005).value == "inconclusive"


def test_ratio_truth_is_the_population_ratio():
    g = np.random.default_rng([plan.SEED, 998])
    sessions, converting = checks_coverage.ratio_arm(g, 400_000, 0.0)
    ratio, se = f.ratio_delta(sessions, converting)
    assert abs(ratio - checks_coverage.ratio_truth()) < 5 * se


def _checks():
    path = render_report.RESULTS / "validation_checks.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_every_threshold_row_of_the_design_has_a_measurement():
    rows = _checks()
    for prefix in ("R-", "C-", "T-", "B-", "L-", "G-"):
        assert any(r["code"].startswith(prefix) and r["verdict"] != "ghi nhận" for r in rows)
    for row in rows:
        if row["code"].startswith(("C-", "T-", "L-")) and row["verdict"] != "ghi nhận":
            assert row["runs"] and row["mc_error"] != "", row["code"]


def test_report_is_exactly_what_the_result_files_render():
    assert render_report.REPORT.read_text(encoding="utf-8") == render_report.render()
