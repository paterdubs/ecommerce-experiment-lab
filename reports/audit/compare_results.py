"""Cell by cell: every table in `reports/results/` against our own recomputation.

Writes `out/cells.csv` (one row per table: cells checked, equal, different, not checked)
and `out/differences.csv`. Simulated cells are accepted within their Monte Carlo error.
"""

from __future__ import annotations

import filecmp

import numpy as np
import pandas as pd
from common import OUT, ROOT, load
from criteo_stats import (
    OUTCOMES,
    SEGMENTS,
    adjustment,
    arms,
    control_missing,
    effects,
    lambda_of,
    smd,
)
from sequential import equal_looks, spent_obf, spent_pocock, walk

RESULTS = ROOT / "reports" / "results"
C, G, A, P = load("criteo"), load("ga4"), load("asos"), load("placebo")
T = load("ga4_totals")
SEQ = load("sequential")
NAMES = ["session_start", "view_item", "add_to_cart", "begin_checkout", "purchase"]
RULE_SPENDING = {"obrien_fleming": spent_obf, "pocock": spent_pocock}

differences: list[dict] = []
tally: dict[str, list[int]] = {}


def read(name: str, **kwargs) -> pd.DataFrame:
    return pd.read_csv(RESULTS / f"{name}.csv", **kwargs)


records: list[tuple] = []


def check(table: str, label: str, published, mine, tol: float = 1e-6) -> None:
    """`tol` is relative, with an absolute floor of 1e-9."""
    counts = tally.setdefault(table, [0, 0, 0])
    if isinstance(published, (bool, np.bool_, str)) or isinstance(mine, (bool, np.bool_, str)):
        same = str(published) == str(mine)
    elif pd.isna(published):
        same = mine is None or not np.isfinite(mine)
    elif mine is None:
        same = False
    else:
        a, b = float(published), float(mine)
        same = (a == b) or abs(a - b) <= max(1e-9, tol * abs(b))
    counts[0 if same else 1] += 1
    records.append((table, label, published, mine, "khớp" if same else "lệch"))
    if not same:
        differences.append(
            {"table": table, "cell": label, "published": published, "recomputed": mine}
        )


def skip(table: str, cells: int) -> None:
    tally.setdefault(table, [0, 0, 0])[2] += cells


def monte(
    table: str, label: str, published: float, mine: float, runs: int, exact: bool = False
) -> None:
    """Accept within three standard errors (of the difference when both are simulated)."""
    se = np.sqrt(mine * (1 - mine) / runs * (1 if exact else 2))
    check(table, label, published, mine, tol=3 * se / max(abs(mine), 1e-12))


def interval(rate: float, n: float) -> tuple[float, float]:
    """95% interval of a proportion with the sample variance, p (1 - p) / (n - 1)."""
    half = 1.959963984540054 * np.sqrt(rate * (1 - rate) / (n - 1))
    return rate - half, rate + half


def part(segment: str) -> dict:
    return C["all"] if segment == "ALL" else C["segments"][segment]


def segs(segment: str) -> str:
    return SEGMENTS if segment == "ALL" else segment


# --- Criteo --------------------------------------------------------------------------------


def criteo_balance() -> None:
    t = "a_balance"
    for r in read(t).itertuples():
        m = part(r.segment)
        for name, mine in {
            "n_treatment": m["n_t"],
            "n_control": m["n_c"],
            "treatment_share": m["share_t"],
            "n_exposed": m["n_e"],
            "exposed_share_of_treatment": m["exposed_share"],
            "max_smd": m["max_smd"],
            "max_smd_feature": m["max_smd_feature"],
            "balance_statistic": m["balance"][0],
            "balance_p": m["balance"][1],
            "control_vs_unexposed_max_smd": m["cu_max_smd"],
            "control_vs_unexposed_feature": m["cu_max_feature"],
            "control_vs_unexposed_p": m["cu_p"],
            "srm_statistic": m["srm_statistic"],
            "srm_p": m["srm_p"],
        }.items():
            check(t, f"{r.segment}.{name}", getattr(r, name), mine, 1e-4)
        check(t, f"{r.segment}.dof", r.dof, 12)
        check(t, f"{r.segment}.srm_mismatch", r.srm_mismatch, m["srm_p"] < 0.001)
        placebo = P["segments"][r.segment]
        # simulated with another seed: the typical value is stable, the maximum is not
        check(
            t,
            f"{r.segment}.random_max_smd_median",
            r.random_max_smd_median,
            placebo["median_max_smd"],
            0.2,
        )
        skip(t, 1)  # random_max_smd_q99


def criteo_placebo() -> None:
    t = "a_placebo"
    for r in read(t).itertuples():
        m = P["segments"][r.segment]
        check(t, f"{r.segment}.real_max_smd", r.real_max_smd, part(r.segment)["max_smd"], 1e-6)
        check(t, f"{r.segment}.median_max_smd", r.median_max_smd, m["median_max_smd"], 0.2)
        check(t, f"{r.segment}.largest_max_smd", r.largest_max_smd, m["largest_max_smd"], 0.35)
        check(t, f"{r.segment}.median_balance_p", r.median_balance_p, m["median_balance_p"], 0.25)
        count, mine = r.splits_with_max_smd_at_least_real, m["splits_at_least_real"]
        # two independent sets of 200 splits: three standard errors with the pooled share
        pooled = (count + mine) / 400
        spread = 3 * np.sqrt(max(pooled * (1 - pooled), 1 / 200) * 400)
        check(t, f"{r.segment}.splits_at_least_real", count, mine, spread / max(mine, 1))
        skip(t, len(r._fields) - 6)


def criteo_lambda() -> None:
    t = "a_lambda"
    for r in read(t).to_dict("records"):
        m = part(r["segment"])
        lam = m["lambda"]
        cells = {
            "n_exposed": m["n_e"],
            "n_unexposed": m["n_u"],
            "n_control": m["n_c"],
            "lambda": lam["lambda"],
            "ci95_low": lam["ci95"][0],
            "ci95_high": lam["ci95"][1],
            "ci99_low": lam["ci99"][0],
            "ci99_high": lam["ci99"][1],
            "diagnosis": lam["diagnosis"],
            "common_lambda_statistic": lam["common_statistic"],
            "common_lambda_p": lam["common_p"],
            "common_lambda_dof": 11,
        }
        for name, mine in cells.items():
            check(t, f"{r['segment']}.{name}", r[name], mine, 3e-3)
        skip(t, 2)  # the printed sets repeat the end points


def criteo_f3() -> None:
    t = "a_f3"
    for r in read(t).to_dict("records"):
        f = part(r["segment"])["f3"]
        cells = {
            "f3_mean_treatment": f["mean_t"],
            "f3_mean_unexposed": f["mean_u"],
            "f3_mean_control": f["mean_c"],
            "u_minus_c_expected": f["expected_gap"],
            "u_minus_c_observed": f["observed_gap"],
            "u_minus_c_expected_smd": f["expected_smd"],
            "u_minus_c_observed_smd": f["observed_smd"],
        }
        for name, mine in cells.items():
            check(t, f"{r['segment']}.{name}", r[name], mine, 1e-5)


def grid_row(segment: str, weight: float):
    g = arms(segs(segment), weight)
    t, c = g["T"], g["C"]
    spread = (np.diag(t[2])[:12] * (t[0] - 1) / t[0] + np.diag(c[2])[:12] * (c[0] - 1) / c[0]) / 2
    d = (t[1][:12] - c[1][:12]) / np.sqrt(spread)
    return (g["T"][1][3] - g["C"][1][3]), d[3], np.abs(d).max()


def criteo_label_grid() -> None:
    t = "a_label_sampling_grid"
    table = read(t)
    for segment, group in table.groupby("segment"):
        group = group.reset_index(drop=True)
        for i in range(len(group)):
            row = group.iloc[i]
            gap, f3, worst = grid_row(segment, row.weight_visit0)
            label = f"{segment}.w={row.weight_visit0:.4g}"
            check(t, label + ".gap", row.f3_gap_t_minus_c, gap, 1e-5)
            if np.isnan(f3):  # a single control person: no variance to standardise by
                skip(t, 2)
                continue
            check(t, label + ".smd", row.f3_smd, f3, 5e-5)
            check(t, label + ".max", row.max_abs_smd, worst, 5e-5)
    t = "a_label_sampling"
    for r in read(t).to_dict("records"):
        m = C["label_sampling"].get(r["segment"])
        if m is None:
            m_f3 = m_max = None
        else:
            m_f3, m_max = m["f3_smallest"], m["max_smallest"]
        base = grid_row(r["segment"], 1.0)
        check(t, f"{r['segment']}.f3_smd_unweighted", r["f3_smd_unweighted"], base[1], 1e-6)
        check(t, f"{r['segment']}.max_smd_unweighted", r["max_smd_unweighted"], base[2], 1e-6)
        if m is not None:
            # our grid is twice as fine: the minimum agrees to the grid step
            if m_f3 > 1e-3:
                check(t, f"{r['segment']}.f3_smallest", r["f3_smd_smallest_abs"], m_f3, 0.01)
            check(t, f"{r['segment']}.max_smallest", r["max_smd_smallest"], m_max, 0.01)
        skip(t, 4)  # best weights, sign flag, number of weights


def criteo_reweighted() -> None:
    t = "a_reweighted_lambda"
    for r in read(t).to_dict("records"):
        g = arms("A", r["weight_visit0"])
        check(
            t,
            f"w={r['weight_visit0']:.3g}.lambda",
            r["lambda"],
            lambda_of(g, full=False)["lambda"],
            1e-5,
        )
        check(
            t,
            f"w={r['weight_visit0']:.3g}.max_smd",
            r["max_smd"],
            np.abs(smd(g["T"], g["C"])).max(),
            1e-6,
        )


def criteo_visit_and_rates() -> None:
    groups = {
        "control": "C",
        "unexposed": "U",
        "exposed": "E",
        "treatment": "T",
        "unexposed_treatment": "U",
        "not_exposed_incl_control": "not_E",
    }
    for t, cols in (
        ("a_visit", ("n", "visits", "visit_rate", "ci95_low", "ci95_high")),
        ("b_rates", ("n", "events", "rate", "rate_ci95_low", "rate_ci95_high")),
    ):
        for r in read(t).to_dict("records"):
            y = OUTCOMES[r.get("outcome", "visit")]
            g = arms(segs(r["segment"]))[groups[r["group"]]]
            rate = g[1][y]
            mine = [g[0], g[0] * rate, rate, *interval(rate, g[0])]
            for name, value in zip(cols, mine, strict=False):
                if pd.isna(r[name]) and g[1][y] == 0:
                    skip(t, 1)  # no events: no interval is published
                    continue
                check(
                    t,
                    f"{r['segment']}.{r.get('outcome', 'visit')}.{r['group']}.{name}",
                    r[name],
                    value,
                    1e-6,
                )


EFFECT_COLUMNS = {
    "control_rate": "control_rate",
    "treatment_rate": "treatment_rate",
    "diff_t_minus_c": "itt",
    "diff_ci95_low": "itt_low",
    "diff_ci95_high": "itt_high",
    "relative_lift": "relative_lift",
    "relative_lift_ci95_low": "relative_lift_low",
    "relative_lift_ci95_high": "relative_lift_high",
    "diff_over_exposed_share": "cace",
    "diff_over_exposed_share_ci95_low": "cace_low",
    "diff_over_exposed_share_ci95_high": "cace_high",
    "naive": "naive",
    "naive_ci95_low": "naive_low",
    "naive_ci95_high": "naive_high",
    "naive_over_cace": "naive_over_cace",
    "exposed_rate": "exposed_rate",
    "would_see_rate_without_ad": "would_see_rate",
    "would_see_over_control": "would_see_over_control",
    "exposed_share_of_treatment": "exposed_share",
}
RANGE_COLUMNS = {
    "itt": "itt",
    "cace": "cace",
    "relative_lift": "relative_lift",
    "naive_over_cace": "naive_over_cace",
    "would_see_rate_without_ad": "would_see_rate",
}


def sensitivity_columns(t: str, r: dict, label: str) -> None:
    """The columns repeated next to every number of segment A."""
    if r["segment"] != "A" or "segment_lambda" not in r:
        return
    lam = C["segments"]["A"]["lambda"]
    check(t, label + ".segment_lambda", r["segment_lambda"], lam["lambda"], 1e-5)
    check(t, label + ".lambda_low", r["segment_lambda_ci99_low"], lam["ci99"][0], 1e-4)
    check(t, label + ".lambda_high", r["segment_lambda_ci99_high"], lam["ci99"][1], 1e-4)
    outcome = r.get("outcome")
    if outcome is None or "itt_sensitivity_low" not in r:
        return
    ranges = C["scenarios"]["ranges"][outcome]
    for column, key in RANGE_COLUMNS.items():
        for i, end in enumerate(("low", "high")):
            name = f"{column}_sensitivity_{end}"
            if name in r and not pd.isna(r[name]):
                check(t, label + "." + name, r[name], ranges[key][i], 1e-4)


def criteo_effects() -> None:
    t = "b_effects"
    for r in read(t).to_dict("records"):
        m = effects(arms(segs(r["segment"])), OUTCOMES[r["outcome"]])
        label = f"{r['segment']}.{r['outcome']}"
        for column, key in EFFECT_COLUMNS.items():
            if column in r and not pd.isna(r[column]):
                check(t, f"{label}.{column}", r[column], m[key], 1e-5)
        sensitivity_columns(t, r, label)


def criteo_pooling() -> None:
    t = "b_pooling"
    total = sum(s["n_t"] + s["n_c"] for s in C["segments"].values())
    for r in read(t).to_dict("records"):
        y = r["outcome"]
        names = [s for s in r["segment"].replace("ALL", "+".join(SEGMENTS)).split("+")]
        n = sum(C["segments"][s]["n_t"] + C["segments"][s]["n_c"] for s in names)
        contribution = sum(C["pooling"][y]["contribution"][s] for s in names)
        label = f"{y}.{r['segment']}"
        check(t, label + ".n", r["n"], n)
        check(t, label + ".share", r["share_of_people"], n / total, 1e-6)
        check(t, label + ".contribution", r["weighted_contribution"], contribution, 1e-6)
        check(t, label + ".pooled", r["pooled_diff"], C["pooling"][y]["pooled"], 1e-6)
        check(t, label + ".diff", r["diff_t_minus_c"], contribution / (n / total), 1e-6)
        sensitivity_columns(t, r, label)


def criteo_sensitivity() -> None:
    t = "b_sensitivity_control"
    lam = C["segments"]["A"]["lambda"]
    g = arms("A")
    for r in read(t).to_dict("records"):
        y = OUTCOMES[r["outcome"]]
        m = control_missing(g, y, r["lambda"])
        label = f"{r['outcome']}.lambda={r['lambda']:.4f}"
        for column in ("itt", "relative_lift", "cace", "naive", "naive_over_cace"):
            check(t, f"{label}.{column}", r[column], m[column], 1e-5)
        check(t, label + ".would_see", r["would_see_rate_without_ad"], m["would_see_rate"], 1e-5)
        check(
            t,
            label + ".zero",
            r["lambda_at_zero_effect"],
            C["scenarios"]["ranges"][r["outcome"]]["lambda_at_zero"],
            1e-5,
        )
        known = min(abs(r["lambda"] - v) for v in (1, lam["lambda"], *lam["ci99"]))
        check(t, label + ".lambda_is_a_stated_value", True, bool(known < 1e-4))
        sensitivity_columns(t, r, label)
    t = "b_sensitivity_sampling"
    for r in read(t).to_dict("records"):
        g = arms("A", r["weight_visit0"])
        m = effects(g, OUTCOMES[r["outcome"]])
        label = f"{r['outcome']}.w={r['weight_visit0']:.3g}"
        check(t, label + ".lambda", r["lambda"], lambda_of(g, full=False)["lambda"], 1e-5)
        for column, key in (
            ("exposed_share_of_treatment", "exposed_share"),
            ("control_rate", "control_rate"),
            ("treatment_rate", "treatment_rate"),
            ("itt", "itt"),
            ("relative_lift", "relative_lift"),
            ("cace", "cace"),
            ("would_see_rate_without_ad", "would_see_rate"),
            ("naive", "naive"),
            ("naive_over_cace", "naive_over_cace"),
        ):
            check(t, f"{label}.{column}", r[column], m[key], 1e-5)
        sensitivity_columns(t, r, label)


def criteo_adjustment() -> None:
    cache = {}

    def get(segment, outcome):
        if (segment, outcome) not in cache:
            cache[segment, outcome] = adjustment(segs(segment), OUTCOMES[outcome])
        return cache[segment, outcome]

    t = "b_adjustment"
    for r in read(t).to_dict("records"):
        m = get(r["segment"], r["outcome"])
        e = m[r["method"]]
        label = f"{r['segment']}.{r['outcome']}.{r['method']}"
        check(t, label + ".estimate", r["estimate"], e["estimate"], 1e-5)
        check(t, label + ".se", r["standard_error"], e["se"], 1e-4)
        check(t, label + ".low", r["estimate_ci95_low"], e["low"], 1e-4)
        check(t, label + ".high", r["estimate_ci95_high"], e["high"], 1e-4)
        check(
            t, label + ".reduction", r["variance_reduction"], e.get("variance_reduction", 0.0), 1e-3
        )
        check(t, label + ".saved", r["people_saved_share"], e.get("variance_reduction", 0.0), 1e-3)
        check(
            t,
            label + ".change",
            r["change_vs_unadjusted"],
            e["estimate"] / m["unadjusted"]["estimate"] - 1,
            1e-4,
        )
        if r["method"] == "cuped":
            check(t, label + ".feature", r["features_used"], m["cuped_feature"])
        sensitivity_columns(t, r, label)
    t = "b_cuped_candidates"
    for r in read(t).to_dict("records"):
        m = get(r["segment"], r["outcome"])
        x = int(r["feature"][1:])
        e = m["candidates"][r["feature"]]
        label = f"{r['segment']}.{r['outcome']}.{r['feature']}"
        check(t, label + ".corr", r["correlation_in_control"], m["correlation"][x], 1e-5)
        order = list(np.argsort(-np.abs(m["correlation"])))
        check(t, label + ".rank", r["rank"], order.index(x) + 1)
        check(t, label + ".chosen", r["chosen"], r["feature"] == m["cuped_feature"])
        check(t, label + ".estimate", r["estimate"], e["estimate"], 1e-5)
        check(t, label + ".se", r["standard_error"], e["se"], 1e-4)
        check(
            t,
            label + ".reduction",
            r["variance_reduction"],
            1 - (e["se"] / m["unadjusted"]["se"]) ** 2,
            1e-3,
        )


# --- peeking ---------------------------------------------------------------------------------


def peeking() -> None:
    mine = load("criteo_aa")
    paths = {}

    def crossing(looks, rule):
        if (looks, rule) not in paths:
            times = equal_looks(looks)
            if rule == "every_look_1_96":
                bounds = [1.959963984540054] * looks
            elif rule == "final_look_only":
                bounds = [40.0] * (looks - 1) + [1.959963984540054]
            else:
                bounds = walk(times, spending=RULE_SPENDING[rule])[2]
            up, down, _ = walk(times, bounds=bounds)
            paths[looks, rule] = (np.cumsum(up + down), bounds)
        return paths[looks, rule]

    t = "c_aa"
    for r in read(t).itertuples():
        own = mine[f"{r.outcome}_{r.looks}"][r.rule]
        label = f"{r.outcome}.{r.looks}.{r.rule}"
        monte(t, label + ".rate", r.false_alarm_rate, own, r.runs)
        check(t, label + ".exact", r.exact_rate, float(crossing(r.looks, r.rule)[0][-1]), 1e-3)
        check(t, label + ".people", r.people, mine["people"])
        check(t, label + ".successes", r.successes, mine[f"{r.outcome}_{r.looks}"]["successes"])
    t = "c_aa_by_look"
    for r in read(t).itertuples():
        total, bounds = crossing(r.looks, r.rule)
        label = f"{r.outcome}.{r.looks}.{r.rule}.{r.look}"
        z = 1.959963984540054 if r.rule == "final_look_only" else bounds[r.look - 1]
        if pd.isna(r.z_bound) and r.rule == "final_look_only" and r.look < r.looks:
            skip(t, 1)  # no boundary before the last look
        else:
            check(t, label + ".z_bound", r.z_bound, float(z), 1e-3)
        exact = float(total[r.look - 1])
        if r.rule == "final_look_only" and r.look < r.looks:
            exact = 0.0
        if exact * r.runs < 5:
            check(
                t,
                label + ".rate",
                r.false_alarm_rate_so_far,
                exact,
                max(5 / r.runs, 1e-9) / max(exact, 1e-9),
            )
        else:
            monte(t, label + ".rate", r.false_alarm_rate_so_far, exact, r.runs, exact=True)
    t = "c_design"
    for r in read(t).itertuples():
        m = SEQ["prices"][f"{r.looks}_{r.rule}"]
        for column, key in (
            ("inflation_factor", "inflation"),
            ("final_z_bound", "final_z"),
            ("average_share_of_maximum_with_effect", "share_max_effect"),
            ("average_share_of_maximum_no_effect", "share_max_null"),
            ("average_vs_single_look_with_effect", "vs_single_effect"),
            ("average_vs_single_look_no_effect", "vs_single_null"),
        ):
            check(t, f"{r.looks}.{r.rule}.{column}", getattr(r, column), m[key], 1e-3)


def asos() -> None:
    pairs = pd.DataFrame(A["pairs_table"])
    pairs = pairs.set_index(["metric_id", "experiment_id", "variant_id"])
    looks = load("asos_looks")
    t = "c_asos_pairs"
    table = read(t, dtype={"experiment_id": str})
    for r in table.to_dict("records"):
        m = pairs.loc[(r["metric_id"], r["experiment_id"], r["variant_id"])]
        label = f"m{r['metric_id']}.{r['experiment_id']}.{r['variant_id']}"
        for column, key in (
            ("rows", "rows"),
            ("bad_rows", "bad_rows"),
            ("valid_rows", "valid_rows"),
        ):
            check(t, f"{label}.{column}", r[column], m[key])
        if not m["valid_rows"] > 0:
            continue
        for column, key in (
            ("final_z", "final_z"),
            ("final_people", "final_people"),
            ("naive_ever", "naive_ever"),
            ("naive_final", "naive_final"),
            ("naive_lost", "naive_lost"),
            ("new_data_ever", "new_ever"),
            ("new_data_lost", "new_lost"),
            ("obf_ever", "obf_ever"),
            ("naive_first_fraction", "first_fraction"),
        ):
            value = m[key]
            if column.endswith(("ever", "lost", "final")) and column != "final_people":
                value = bool(value) if column != "final_z" else value
            if column == "naive_first_fraction" and (value is None or pd.isna(value)):
                value = None
            check(t, f"{label}.{column}", r[column], value, 1e-6)
    skip(t, len(table) * 10)  # schedule, max |z|, sign flips, bound-crossing details
    t = "c_asos_looks"
    total = looks["rows"]
    gaps = looks["largest_gap"]
    for column, tol in (
        ("time_since_start", 1e-9),
        ("information_fraction", 1e-8),
        ("z", 1e-8),
        ("obf_bound", 1e-3),
    ):
        counts = tally.setdefault(t, [0, 0, 0])
        counts[0 if gaps[column] <= tol else 1] += total
    asos_summary(pairs)


def asos_summary(pairs: pd.DataFrame) -> None:
    """Every column of the summary, subsets included, recomputed from the pairs."""
    t = "c_asos_summary"
    # both subsets count looks on the published schedule (points at least 1e-4 apart)
    schedule = {
        (r.metric_id, r.experiment_id, r.variant_id): r.schedule_looks
        for r in read("c_asos_pairs", dtype={"experiment_id": str}).itertuples()
    }
    for r in read(t).to_dict("records"):
        frame = pairs.loc[r["metric_id"]]
        if r["subset"] != "all":
            looks = np.array([schedule[(r["metric_id"], *k)] for k in frame.index])
            frame = frame[looks >= 14 if r["subset"] == "at_least_14_looks" else looks < 5]
        usable = frame[frame.valid_rows > 0]
        looks = np.array([schedule[(r["metric_id"], *k)] for k in usable.index])
        flag = {
            k: usable[k].astype(bool)
            for k in (
                "naive_ever",
                "naive_final",
                "naive_lost",
                "obf_ever",
                "obf_final",
                "new_ever",
                "new_lost",
                "both_directions",
            )
        }
        early = usable.first_fraction.astype(float) < 0.5
        mine = {
            "binary": r["metric_id"] == 1,
            "comparisons": len(usable),
            "comparisons_without_usable_rows": len(frame) - len(usable),
            "rows": int(frame.rows.sum()),
            "bad_rows": int(frame.bad_rows.sum()),
            "comparisons_last_row_left_out": int(usable.last_row_left_out.astype(bool).sum()),
            "looks_min": int(looks.min()),
            "looks_median": float(np.median(looks)),
            "looks_max": int(looks.max()),
            "naive_ever": int(flag["naive_ever"].sum()),
            "naive_final": int(flag["naive_final"].sum()),
            "naive_lost": int(flag["naive_lost"].sum()),
            "obf_ever": int(flag["obf_ever"].sum()),
            "obf_final": int(flag["obf_final"].sum()),
            "obf_lost": int((flag["obf_ever"] & ~flag["obf_final"]).sum()),
            "new_data_ever": int(flag["new_ever"].sum()),
            "new_data_lost": int(flag["new_lost"].sum()),
            "both_directions": int(flag["both_directions"].sum()),
            "naive_lost_first_before_half": int((flag["naive_lost"] & early).sum()),
            "obf_ever_but_final_not_1_96": int((flag["obf_ever"] & ~flag["naive_final"]).sum()),
            "final_1_96_but_obf_never": int((flag["naive_final"] & ~flag["obf_ever"]).sum()),
        }
        label = f"m{r['metric_id']}.{r['subset']}"
        for column, value in r.items():
            if column in mine:
                check(t, f"{label}.{column}", value, mine[column])
            elif column not in ("metric_id", "subset"):
                skip(t, 1)


# --- GA4 -------------------------------------------------------------------------------------


def ga4_funnel() -> None:
    t = "d_period_totals"
    for r in read(t).to_dict("records"):
        counts = G["counts"][r["period"]]
        label = f"{r['period']}.{r['funnel']}.{r['step_name']}"
        check(t, label + ".sessions", r["sessions"], counts[r["funnel"]][r["step_number"] - 1])
        check(t, label + ".all", r["all_sessions"], counts["all"])
    for t, table in (
        ("d_funnel_rates", read("d_funnel_rates")),
        ("d_segments", read("d_segments")),
    ):
        for r in table.to_dict("records"):
            key = f"{r['step_from']}{r['step_to']}"
            label = f"{r['period']}.{r['funnel']}.{r['value']}.{key}"
            if r["funnel"] == "closed":
                if r["dimension"] == "all":
                    m = G["closed"][r["period"]][key]
                else:
                    source = "segments" if r["period"] == "main" else "segments_full"
                    m = G[source][r["dimension"]][r["value"]][key]
            elif r["dimension"] == "all":
                m = G["open"][r["period"]][r["step_to_name"]]
            else:
                skip(t, 8)
                continue
            columns = {
                "sessions_from": "sessions_from",
                "sessions_to": "sessions_to",
                "n_users": "n_users",
                "rate": "rate",
                "ci_low": "low",
                "ci_high": "high",
                "se": "se",
                "session_se": "session_se",
                "design_effect": "deff",
                "sessions_lost": "lost",
                "share_of_sessions_from": "share_from",
                "share_of_sessions_lost": "share_lost",
            }
            for column, name in columns.items():
                if column in r and not pd.isna(r[column]) and name in m:
                    check(t, f"{label}.{column}", r[column], m[name], 1e-6)
            if "ci_width_ratio" in r:
                check(t, label + ".width", r["ci_width_ratio"], np.sqrt(m["deff"]), 1e-6)
            if "overlap_share" in r and r["dimension"] != "all" and key in ("12", "23"):
                check(
                    t,
                    label + ".overlap",
                    r["overlap_share"],
                    G[source]["overlap"][f"{r['dimension']}_{key}"],
                    1e-6,
                )
    t = "d_segment_compare"
    for r in read(t).to_dict("records"):
        key = f"{NAMES.index(r['step_from_name']) + 1}{NAMES.index(r['step_to_name']) + 1}"
        m = G["segments"][r["dimension"]][r["value"]][key]
        base = G["segments"][r["dimension"]][r["reference"]][key]
        label = f"{r['value']}.{key}"
        for column, value in (
            ("rate", m["rate"]),
            ("n_users", m["n_users"]),
            ("reference_rate", base["rate"]),
            ("reference_n_users", base["n_users"]),
            ("difference", m["difference"]),
            ("ci_low", m["difference_low"]),
            ("ci_high", m["difference_high"]),
        ):
            check(t, f"{label}.{column}", r[column], value, 1e-6)
        check(
            t,
            label + ".excludes_zero",
            r["ci_excludes_zero"],
            bool(m["difference_low"] > 0 or m["difference_high"] < 0),
        )
    t = "d_weekly"
    weeks = {w["week"]: w for w in G["weekly"]}
    for r in read(t).to_dict("records"):
        key = f"{NAMES.index(r['step_from_name']) + 1}{NAMES.index(r['step_to_name']) + 1}"
        m = weeks[r["week"]][key]
        p, n = m["rate"], m["from"]
        low, high = interval(p, n)
        label = f"w{r['week']}.{key}"
        for column, value in (
            ("days", weeks[r["week"]]["days"]),
            ("sessions_from", n),
            ("sessions_to", m["to"]),
            ("rate", p),
            ("ci_low_session_level", low),
            ("ci_high_session_level", high),
        ):
            check(t, f"{label}.{column}", r[column], value, 1e-6)
    t = "d_dropoff"
    for r in read(t).to_dict("records"):
        key = f"{r['step_from']}{r['step_to']}"
        m = G["dropoff"][r["period"]][key]
        label = f"{r['period']}.{key}"
        check(t, label + ".lost", r["sessions_lost"], m["lost"])
        check(t, label + ".people", r["people_reached"], m["people"])
        check(t, label + ".never", r["people_never_passed"], m["never"])
        check(t, label + ".share", r["share_of_all_lost_sessions"], m["share_of_lost"], 1e-6)
        eligible = [v["lost"] for k, v in G["dropoff"][r["period"]].items() if k != "12"]
        check(t, label + ".eligible", r["eligible"], key != "12")
        if key != "12":
            check(
                t,
                label + ".rank",
                r["rank_by_sessions_lost"],
                sorted(eligible, reverse=True).index(m["lost"]) + 1,
            )
        check(t, label + ".chosen", r["chosen"], key == "23" and r["period"] == "main")
    t = "d_robustness"
    rob = G["robustness"]
    groups = [G["segments"][d][v] for d in ("device", "channel") for v in G["segments"][d]]
    same = sum(max(("23", "34", "45"), key=lambda k, g=g: g[k]["lost"]) == "23" for g in groups)
    outside = rob["checkout_outside"] + rob["purchase_outside"]
    # the bounds must enclose the counts that take each session once
    assert G["dropoff"]["main"]["23"]["lost"] - outside <= rob["lost_after_adding"]
    mine = {
        "days_where_chosen_step_loses_most_of_eligible": (rob["days_won"], rob["days"]),
        "sessions_lost_without_people_above_5_sessions": (
            rob["without_heavy"]["23"],
            max(rob["without_heavy"]["34"], rob["without_heavy"]["45"]),
        ),
        # published as bounds: a session with both a checkout and a purchase outside the
        # closed funnel is counted twice, which is against the chosen step
        "sessions_lost_bound_if_unrecorded_carts_added": (
            G["dropoff"]["main"]["23"]["lost"] - outside,
            max(G["dropoff"]["main"]["34"]["lost"] + outside, G["dropoff"]["main"]["45"]["lost"]),
        ),
        "unrecorded_carts_needed_to_change_choice": (
            rob["needed_to_change"],
            G["counts"]["main"]["closed"][2],
        ),
        "device_and_channel_groups_with_the_same_choice": (same, len(groups)),
    }
    for r in read(t).to_dict("records"):
        first, second = mine[r["check"]]
        check(t, r["check"] + ".value", r["chosen_step_value"], first)
        check(t, r["check"] + ".compared", r["compared_value"], second)
    t = "d_data_quality"
    q = G["quality"]
    for r in read(t).to_dict("records"):
        period, issue = r["period"], r["issue"]
        counts = G["counts"][period]
        if issue == "sessions_with_unknown_device":
            mine_count, of = q["device_missing"], counts["all"]
        elif issue == "sessions_with_unknown_channel":
            mine_count, of = q["unknown_channel"][period], counts["all"]
        elif issue == "sessions_without_session_start":
            mine_count, of = counts["all"] - counts["open"][0], counts["all"]
        elif issue.startswith("begin_checkout"):
            of = counts["open"][3]
            mine_count = of - counts["closed"][3]
        elif issue.startswith("purchase_sessions"):
            of = counts["open"][4]
            mine_count = of - counts["closed"][4]
        elif issue == "users_with_several_traffic_source_values":
            mine_count, of = int(T["users_multi_source"]), int(T["users"])
        else:
            mine_count, of = int(T["purchase_events_without_id"]), int(T["purchase_events"])
        label = f"{period}.{issue}"
        check(t, label + ".count", r["count"], mine_count)
        check(t, label + ".of", r["of"], of)
        check(t, label + ".share", r["share"], mine_count / of, 1e-6)
    t = "d_aa"
    keys = {
        "purchase_per_session": "purchase_per_session",
        "session_start_to_view_item": "12",
        "view_item_to_add_to_cart": "23",
        "add_to_cart_to_begin_checkout": "34",
        "begin_checkout_to_purchase": "45",
    }
    for r in read(t).to_dict("records"):
        key = keys[r["metric"]]
        method = "delta" if r["method"] == "delta_method" else "naive"
        own = G["aa"][key][method]
        label = f"{r['metric']}.{method}"
        monte(t, label + ".rate", r["false_alarm_rate"], own["false_alarm"], r["runs"])
        check(t, label + ".z_sd", r["z_standard_deviation"], own["z_sd"], 0.025)
        deff = load("ga4")["closed"]["main"][key]["deff"] if key != "purchase_per_session" else None
        if deff is None:
            deff = G["open"]["main"]["purchase"]["deff"]
        check(t, label + ".deff", r["design_effect"], deff, 1e-6)


def ga4_sizes() -> None:
    base, traffic = G["baselines"], G["traffic"]
    k_of = {name: i for i, name in enumerate(NAMES, 1)}
    t = "d_baseline"
    for r in read(t).to_dict("records"):
        k = k_of[r["step_name"]]
        metric = {
            "purchase_14d": "purchase_14d",
            "next_step": "next_step",
            "next_step_per_session": "per_session",
        }[r["metric"]]
        m = base[f"{metric}_{r['scenario']}_{k}"]
        label = f"{r['metric']}.{r['scenario']}.{k}"
        n = m["n_users"] if metric == "per_session" and r["unit"] == "person" else m.get("n")
        if metric == "per_session":
            n = m["sessions_from"] if r["n"] == m["sessions_from"] else m["n_users"]
            success = m["sessions_to"]
        else:
            success = m["success"]
        check(t, label + ".n", r["n"], n)
        check(t, label + ".success", r["n_success"], success)
        check(t, label + ".rate", r["rate"], m["rate"], 1e-6)
        # per person rows: binomial interval; per session rows: our interval clusters by person
        low, high = (m["low"], m["high"]) if metric == "per_session" else interval(m["rate"], n)
        check(t, label + ".low", r["ci_low"], low, 1e-6)
        check(t, label + ".high", r["ci_high"], high, 1e-6)
        skip(t, 1)  # variance_per_unit
    t = "d_traffic"
    for r in read(t).to_dict("records"):
        m = traffic[f"{r['scenario']}_{k_of[r['step_name']]}"]
        label = f"{r['scenario']}.{r['step_name']}"
        for column in ("days", "sessions", "new_users", "sessions_per_day", "new_users_per_day"):
            check(t, f"{label}.{column}", r[column], m[column], 1e-6)
    t = "d_sample_size"
    for r in read(t).to_dict("records"):
        k = k_of[r["step_name"]]
        metric = {
            "purchase_14d": "purchase_14d",
            "next_step": "next_step",
            "next_step_per_session": "per_session",
        }[r["metric"]]
        rate = base[f"{metric}_{r['scenario']}_{k}"]["rate"]
        m = G["sizes"][f"{metric}_{r['scenario']}_{k}_{round(r['relative_mde'] * 100)}"]
        label = f"{r['metric']}.{r['scenario']}.{k}.{r['relative_mde']}"
        check(t, label + ".rate", r["baseline_rate"], rate, 1e-6)
        check(t, label + ".absolute", r["absolute_mde"], rate * r["relative_mde"], 1e-6)
        check(t, label + ".total", r["total_users"], m["total"])
        check(t, label + ".group", r["users_per_group"], m["total"] // 2)
        follow = 2 if metric == "purchase_14d" else 0
        check(t, label + ".weeks", r["weeks_including_follow_up"], m["weeks"])
        if "enrolment_weeks" in r and not pd.isna(r["enrolment_weeks"]):
            check(t, label + ".enrol", r["enrolment_weeks"], m["weeks"] - follow)
        at = traffic[f"{r['scenario']}_{k}"]
        per = "sessions_per_day" if metric == "per_session" else "new_users_per_day"
        check(t, label + ".new_users_per_day", r["new_users_per_day"], at["new_users_per_day"])
        check(t, label + ".units_per_day", r["units_per_day"], at[per])


def ga4_plan() -> None:
    plan = G["plan"]
    base, traffic = G["baselines"], G["traffic"]
    t = "d_plan"
    values = {
        "baseline_rate": base["per_session_january_2"]["rate"],
        "relative_mde": 0.1,
        "absolute_mde": 0.1 * base["per_session_january_2"]["rate"],
        "design_effect": plan["deff"],
        "sequential_inflation": plan["inflation"],
        "required_sessions": plan["sizes"]["january_0.1"]["total"],
        # the published plan rounds the four weeks of traffic down
        "planned_max_sessions": int(traffic["january_2"]["sessions_per_day"] * 28),
        "enrolment_weeks": 4,
        "people_expected": int(traffic["january_2"]["new_users_per_day"] * 28),
        "extra_cart_sessions_per_week_at_mde": plan["extra_cart_sessions_per_week"],
    }
    for r in read(t).itertuples():
        check(t, r.item, r.value, values[r.item], 1e-4)
    t = "d_plan_sizes"
    for r in read(t).itertuples():
        m = plan["sizes"][f"{r.scenario}_{r.relative_mde}"]
        label = f"{r.scenario}.{r.relative_mde}"
        # our own integration of the look inflation can move a ceiling by one person a group
        check(t, label + ".total", r.total_sessions, m["total"], 1e-4)
        check(t, label + ".weeks", r.weeks, m["weeks"])
        rate = (
            plan["lowest_week_rate"]
            if r.scenario == "lowest_week"
            else base[f"per_session_{r.scenario}_2"]["rate"]
        )
        check(t, label + ".rate", r.baseline_rate, rate, 1e-6)
        check(t, label + ".deff", r.design_effect, plan["deff"], 1e-6)
        check(t, label + ".inflation", r.sequential_inflation, plan["inflation"], 1e-4)
    t = "d_plan_looks"
    for r in read(t).itertuples():
        i = r.look - 1
        check(
            t,
            f"{r.look}.sessions",
            r.expected_sessions,
            int(np.ceil(20323 * r.information_fraction - 1e-9)),
        )
        check(
            t,
            f"{r.look}.z",
            r.z_bound,
            plan["bounds"][i] if isinstance(plan["bounds"], list) else float(plan["bounds"][i]),
            1e-5,
        )
        check(t, f"{r.look}.alpha", r.alpha_spent, float(spent_obf(r.information_fraction)), 1e-6)
    t = "d_plan_power"
    from scipy import optimize, stats

    factor = plan["deff"] * plan["inflation"]

    def power(p, pt, units, design):
        half = units / 2
        se = np.sqrt(design * (p * (1 - p) + pt * (1 - pt)) / half)
        return float(stats.norm.sf(1.959963984540054 - abs(pt - p) / se))

    for r in read(t).itertuples():
        p = (
            plan["lowest_week_rate"]
            if r.scenario == "lowest_week"
            else base[f"per_session_{r.scenario}_2"]["rate"]
        )
        mde = optimize.brentq(lambda d, p=p: power(p, p * (1 + d), 20323, factor) - 0.8, 1e-4, 1)
        check(t, r.scenario + ".power", r.power, power(p, p * 1.1, r.max_sessions, factor), 1e-4)
        check(t, r.scenario + ".mde80", r.relative_mde_at_80_power, mde, 1e-4)
        check(t, r.scenario + ".abs", r.absolute_mde_at_80_power, mde * p, 1e-4)
    t = "d_plan_guardrails"
    for r in read(t).to_dict("records"):
        name = "purchase_14d" if r["metric"] == "purchase_14d" else "checkout_per_session"
        p = plan["guardrails"][name]["baseline"]
        units = 16422 if r["unit"] == "person" else 20323
        design = r["inflation"]
        label = f"{r['metric']}.{r['relative_drop']}"
        check(t, label + ".baseline", r["baseline_rate"], p, 1e-6)
        check(t, label + ".units", r["total_units"], units)
        check(t, label + ".design", design, 1.0 if r["unit"] == "person" else plan["deff"], 1e-5)
        check(
            t,
            label + ".power",
            r["power_to_detect"],
            power(p, p * (1 - r["relative_drop"]), units, design),
            1e-4,
        )
        check(
            t,
            label + ".drop80",
            r["relative_drop_at_80_power"],
            optimize.brentq(
                lambda d, p=p, u=units, f=design: power(p, p * (1 - d), u, f) - 0.8, 1e-4, 0.99
            ),
            1e-4,
        )
    t = "d_plan_srm"
    for r in read(t).itertuples():
        k = int(r.people) // 2
        while stats.chisquare([k, r.people - k]).pvalue >= 0.001:
            k += 1
        check(t, f"{r.people}.from", r.larger_group_flagged_from, k)
        check(t, f"{r.people}.share", r.larger_group_share, k / r.people, 1e-6)
        people = traffic["january_2"]["new_users_per_day"] * 7 * r.end_of_week
        check(t, f"{r.people}.people", r.people, round(people))


def ga4_control_tables() -> None:
    t = "ga4_control"
    full = G["counts"]["full"]
    values = {
        "events": T["events"],
        "users": T["users"],
        "days": T["days"],
        "sessions": T["sessions"],
        "valid_orders": T["orders"],
    }
    for r in read(t).to_dict("records"):
        if r["metric"] in values:
            mine = values[r["metric"]]
        else:
            kind = r["metric"].split("_")[0]
            mine = full[kind][NAMES.index(r["dimension"])]
        label = f"{r['metric']}.{r['dimension']}"
        check(t, label + ".first", r["n_first"], mine)
        check(t, label + ".second", r["n_second"], mine)
        if not pd.isna(r["revenue_first"]):
            check(t, label + ".revenue", r["revenue_first"], T["order_revenue"])
    t = "ga4_traps"
    quality = G["quality"]
    known = {
        ("K14", "users_with_several_first_acquisitions", None): T["users_multi_source"],
        ("K16", "sessions", None): T["sessions"],
        ("K16", "sessions_if_keyed_by_ga_session_id_only", None): T["session_ids_alone"],
        ("K16", "sessions_without_session_start", None): quality["no_session_start"]["full"],
        ("K17", "sessions_with_purchase_outside_closed_funnel", None): quality["purchase_outside"][
            "full"
        ][0],
        ("K18", "purchase_events", None): T["purchase_events"],
        ("K18", "events_without_valid_transaction_id", None): T["purchase_events_without_id"],
        ("K18", "distinct_valid_transaction_ids", None): T["orders"],
        ("K18", "transaction_ids_of_several_users", None): T["orders_two_users"],
        ("K18", "duplicate_events", None): T["order_events"] - T["orders"],
    }
    for name in NAMES:
        known["K17", "closed_funnel", name] = full["closed"][NAMES.index(name)]
        known["K17", "open_funnel", name] = full["open"][NAMES.index(name)]
    amounts = {
        "distinct_valid_transaction_ids": T["order_revenue"],
        "purchase_events": T["revenue_all_events"],
        "events_without_valid_transaction_id": T["revenue_without_id"],
        "duplicate_events": T["order_revenue_all_events"] - T["order_revenue"],
    }
    for r in read(t).to_dict("records"):
        dimension = None if pd.isna(r["dimension"]) else r["dimension"]
        key = (r["trap"], r["metric"], dimension)
        if key in known:
            check(t, ".".join(str(k) for k in key), r["n"], known[key])
            if r["metric"] in amounts:
                check(t, r["metric"] + ".amount", r["amount"], amounts[r["metric"]])
        else:
            skip(t, 1)


def published_copies() -> dict:
    """The web reads `data/published/`: same values as `reports/results/`?"""
    out = {"files": 0, "columns_compared": 0, "columns_different": [], "rows_different": []}
    for copy in sorted((ROOT / "data" / "published").glob("*.csv")):
        source = RESULTS / copy.name
        out["files"] += 1
        if filecmp.cmp(source, copy, shallow=False):
            out["columns_compared"] += len(pd.read_csv(copy).columns)
            continue
        a, b = pd.read_csv(source), pd.read_csv(copy)
        if len(a) != len(b):
            out["rows_different"].append(f"{copy.name}: {len(a)} and {len(b)}")
            a = a[a.code.isin(b.code)].reset_index(drop=True)
        for column in [c for c in b.columns if c in a.columns]:
            out["columns_compared"] += 1
            if not a[column].astype(str).equals(b[column].astype(str)):
                out["columns_different"].append(f"{copy.name}.{column}")
    return out


def main() -> None:
    for step in (
        criteo_balance,
        criteo_placebo,
        criteo_lambda,
        criteo_f3,
        criteo_label_grid,
        criteo_reweighted,
        criteo_visit_and_rates,
        criteo_effects,
        criteo_pooling,
        criteo_sensitivity,
        criteo_adjustment,
        peeking,
        asos,
        ga4_funnel,
        ga4_sizes,
        ga4_plan,
        ga4_control_tables,
    ):
        step()
        print(step.__name__, "done", flush=True)
    for name, cells in (
        ("a_limits", 6),
        ("a_literature", 10),
        ("validation_segments", 0),
        ("validation_checks", 0),
    ):
        if cells:
            skip(name, cells)
    table = pd.DataFrame(
        [
            {"table": k, "equal": v[0], "different": v[1], "not_checked": v[2]}
            for k, v in sorted(tally.items())
        ]
    )
    table.to_csv(OUT / "cells.csv", index=False, lineterminator="\n")
    pd.DataFrame(differences).to_csv(OUT / "differences.csv", index=False, lineterminator="\n")
    print(table.to_string(index=False))
    print(published_copies())
    print(pd.DataFrame(differences).head(80).to_string(index=False) if differences else "none")
    # one row per compared cell (the per-look ASOS table is summarised in asos_looks.json)
    detail = pd.DataFrame(records, columns=["table", "cell", "published", "recomputed", "verdict"])
    detail.to_csv(
        OUT / "cells_detail.csv.gz", index=False, compression={"method": "gzip", "mtime": 0}
    )


if __name__ == "__main__":
    main()
